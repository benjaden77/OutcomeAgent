#!/usr/bin/env python3
"""A project-local handoff ledger for a development chat and an independent review chat."""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import sys
import tempfile

CONTROL = ".outcome-control"
HERE = Path(__file__).resolve().parent
ASSETS = ("bridge.py", "DEVELOPER.md", "REVIEWER.md")
DEFAULT_GOAL = ("核对当前项目最近一次真实交付。列出可复核的原始证据、版本、边界和未解决问题，"
                "独立判断哪些验收要求已满足。对证据不足项给出最小补证步骤。不得自动进入新阶段。")
ACTIVE = {"DEVELOPING", "REVIEWING", "FINALIZING"}
STOP = {"BLOCKED", "EXHAUSTED", "APPROVED", "STALE"}
MAX_TEXT = 24000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def public(state):
    return {k: state[k] for k in ("id", "mode", "phase", "round", "limit", "paused", "updated")}


def note(text):
    require(isinstance(text, str) and len(text) <= MAX_TEXT and text.strip(),
            "Provide a nonempty text of at most 24000 characters.")
    return text.strip()


def decode(path):
    require(not path.is_symlink() and path.is_file(), "Expected a regular local file.")
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    data = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".save-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
        parent = os.open(path.parent, os.O_RDONLY)
        try:
            try:
                os.fsync(parent)
            except OSError:
                pass  # Some filesystems do not implement directory fsync.
        finally:
            os.close(parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def digest(path):
    require(not path.is_symlink() and path.is_file(), "Missing or unsafe file: " + path.name)
    result = hashlib.sha256()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        before = os.fstat(src.fileno())
        require(stat.S_ISREG(before.st_mode), "Evidence must be regular files.")
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            result.update(chunk)
        after = path.stat()
        for field in ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns"):
            require(getattr(before, field) == getattr(after, field), "File changed while being read.")
    return result.hexdigest()


def evidence(root, names):
    require(0 < len(names) <= 64, "Supply 1 to 64 source or evidence files.")
    result = {}
    for name in names:
        rel = Path(name)
        require(not rel.is_absolute() and rel.parts and ".." not in rel.parts
                and not any(ord(c) < 32 for c in name), "Expected a project-relative path.")
        p = root
        for part in rel.parts:
            lower = part.casefold()
            require(lower not in (".git", ".ssh", ".gnupg", ".aws", CONTROL,
                                  "auth.json", "credentials", "secrets.json", "id_rsa", "id_ed25519")
                    and not lower.startswith(".env") and not lower.endswith((".key", ".pem", ".p12")),
                    "Protected path: " + part)
            p = p / part
            require(not p.is_symlink(), "Symbolic links are not evidence.")
        resolved = p.resolve(strict=True)
        require(root in resolved.parents and root / CONTROL not in resolved.parents
                and resolved.stat().st_nlink == 1,
                "Evidence must stay in the project outside the control directory.")
        require(rel.as_posix() not in result, "Duplicate evidence path.")
        result[rel.as_posix()] = digest(resolved)
    return result


def install(args):
    root = Path(args.project).expanduser()
    require(root.is_dir() and not root.is_symlink(), "Select the existing project root.")
    root = root.resolve()
    require(root not in (Path.home().resolve(), Path(root.anchor), HERE) and
            ".git" not in root.parts and CONTROL not in root.parts, "Unsafe project root.")
    require(1 <= args.limit <= 10, "Choose 1 to 10 handoffs.")
    goal = note(args.goal)
    control = root / CONTROL
    require(not control.exists() and not control.is_symlink(),
            "Control directory exists. Use status. Never overwrite a running plan.")
    # Reserve the entire destination before writing. An incomplete install never has a ledger.
    control.mkdir(mode=0o700)
    (control / ".gitignore").write_text("*\n", encoding="utf-8")
    for item in ASSETS:
        source = HERE / item
        require(not source.is_symlink() and source.is_file(), "Incomplete package: " + item)
        shutil.copyfile(source, control / item)
    (control / "OBJECTIVE.md").write_text(goal + "\n", encoding="utf-8")
    state = dict(format=1, root=str(root), id=secrets.token_hex(8), phase="READY",
                 paused=False, round=0, limit=args.limit, mode=args.mode,
                 updated=now(), request=goal, history=[], ticket_hash=None,
                 assets={x: digest(control / x) for x in (*ASSETS, "OBJECTIVE.md", ".gitignore")})
    save(control / "journal.json", state)
    return dict(public(state), directory=str(control), schedules_created=False)


def ticket(state):
    code = secrets.token_hex(16)
    state["ticket_hash"] = hashlib.sha256(code.encode()).hexdigest()
    return code


def valid_ticket(state, code):
    require(state["phase"] in ACTIVE and state["ticket_hash"]
            and secrets.compare_digest(state["ticket_hash"], hashlib.sha256(code.encode()).hexdigest()),
            "Stale or invalid ticket. Check status. Do not take the task twice.")


def record(state, kind, **fields):
    state["updated"] = now()
    state["history"].append(dict(event=kind, round=state["round"], time=state["updated"], **fields))


def check_snapshot(state, root):
    try:
        return evidence(root, list(state["evidence"])) == state["evidence"]
    except (ValueError, OSError, RuntimeError):
        return False


def transition(s, args, root, body):
    cmd, phase = args.cmd, s["phase"]
    if cmd == "status":
        return dict(public(s), last_poll=s.get("last_poll", {}))
    if cmd == "report":
        require(phase in STOP, "Report available after the plan stops.")
        return dict(public(s), history=s["history"])
    if cmd in ("pause", "resume"):
        require(phase not in STOP, "Terminal plan. No automatic restart.")
        setting = cmd == "pause"
        if setting != s["paused"]:
            s["paused"] = setting
            record(s, cmd)
        return public(s)
    if cmd == "recover":
        require(s["paused"] and phase in ACTIVE and args.round == s["round"],
                "Pause first, confirm the current active round and check both chats are idle.")
        s["ticket_hash"] = None
        s["phase"] = "READY" if s["round"] < s["limit"] else "EXHAUSTED"
        record(s, "recover", abandoned_phase=phase, reason=body)
        return public(s)
    if cmd == "take":
        if s["paused"] or phase in STOP:
            return dict(public(s), action="STOP")
        pair = (phase, args.role)
        if pair not in {("READY", "developer"), ("READY_FOR_REVIEW", "reviewer")}:
            if phase in ACTIVE:
                age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(s["updated"])
                if age.total_seconds() >= 7200 and not s.get("warning_sent"):
                    s["warning_sent"] = True
                    return dict(public(s), action="WAIT", warning="Check both chats. Do not auto-reassign.")
            return dict(public(s), action="WAIT")
    else:
        valid_ticket(s, args.ticket)
        require(not s["paused"], "Paused. Retain the ticket until the owner resumes.")
        needed = {"submit": "DEVELOPING", "blind": "REVIEWING", "decide": "FINALIZING"}
        require(cmd == "block" or needed.get(cmd) == phase, "Unexpected phase for this operation.")

    if phase in ("READY_FOR_REVIEW", "REVIEWING", "FINALIZING") and not check_snapshot(s, root):
        s["phase"], s["ticket_hash"] = "STALE", None
        record(s, "evidence_changed")
        return dict(public(s), action="STOP", reason="Evidence changed. Approval refused.")

    if cmd == "take":
        if args.role == "developer":
            require(s["round"] < s["limit"], "No handoffs left.")
            s["round"] += 1
            s["phase"], action = "DEVELOPING", "WORK"
        else:
            s["phase"], action = "REVIEWING", "REVIEW"
        record(s, "take", role=args.role)
        s["warning_sent"] = False
        reply = dict(public(s), action=action, ticket=ticket(s),
                     goal=(root / CONTROL / "OBJECTIVE.md").read_text(encoding="utf-8").strip())
        if action == "REVIEW":
            reply.update(evidence=s["evidence"])
        else:
            reply.update(request=s["request"])
        return reply

    if cmd == "submit":
        snapshot = evidence(root, args.evidence)
        s["evidence"] = snapshot
        s["phase"], s["ticket_hash"] = "READY_FOR_REVIEW", None
        record(s, "submit", evidence=snapshot, summary=body)
    elif cmd == "blind":
        s["blind"] = args.verdict
        s["phase"] = "FINALIZING"
        record(s, "blind", verdict=args.verdict, reason=body)
        summary = next(row["summary"] for row in reversed(s["history"]) if row["event"] == "submit")
        return dict(public(s), action="FINALIZE", summary=summary, ticket=ticket(s))
    elif cmd == "decide":
        if args.verdict == "APPROVE":
            require(s["blind"] == "PASS", "An adverse blind review cannot be promoted to approval.")
            s["phase"] = "APPROVED"
        elif args.verdict == "REVISE":
            s["phase"] = "READY" if s["round"] < s["limit"] else "EXHAUSTED"
            s["request"] = body
        else:
            s["phase"] = "BLOCKED"
        s["ticket_hash"] = None
        record(s, "decide", verdict=args.verdict, reason=body)
    elif cmd == "block":
        s["phase"], s["ticket_hash"] = "BLOCKED", None
        record(s, "block", reason=body)
    else:
        raise ValueError("Unknown command.")
    return dict(public(s), action="STOP" if s["phase"] in STOP else "HANDOFF")


def run(args, body):
    if args.cmd == "init":
        return install(args)
    root = HERE.parent
    require(HERE.name == CONTROL and Path.cwd().resolve() == root,
            "Run the installed .outcome-control/bridge.py from the project root.")
    lock = os.open(HERE / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock, "r+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        path = HERE / "journal.json"
        s = decode(path)
        require(s.get("format") == 1 and s["root"] == str(root), "Wrong project or journal version.")
        if args.cmd not in ("status", "report", "pause"):
            for item in (*ASSETS, "OBJECTIVE.md", ".gitignore"):
                require(digest(HERE / item) == s["assets"][item],
                        "Managed file changed. Check the installed copy: " + item)
        old_len = len(s["history"])
        reply = transition(s, args, root, body)
        poll = args.cmd == "take" and reply["action"] != "STOP"
        if poll:
            s.setdefault("last_poll", {})[args.role] = now()
        if len(s["history"]) != old_len or poll:
            save(path, s)
        return reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    init = sub.add_parser("init")
    init.add_argument("--project", required=True)
    init.add_argument("--limit", type=int, default=10)
    init.add_argument("--mode", choices=["inspect", "local"], default="inspect")
    init.add_argument("--goal", default=DEFAULT_GOAL)
    for cmd in ("status", "report", "pause", "resume"):
        sub.add_parser(cmd)
    sub.add_parser("take").add_argument("role", choices=["developer", "reviewer"])
    for cmd in ("submit", "blind", "decide", "block"):
        op = sub.add_parser(cmd)
        op.add_argument("ticket")
        if cmd == "submit":
            op.add_argument("--evidence", action="append", required=True)
        if cmd == "blind":
            op.add_argument("verdict", choices=["PASS", "REVISE", "BLOCKED"])
        if cmd == "decide":
            op.add_argument("verdict", choices=["APPROVE", "REVISE", "BLOCKED"])
    sub.add_parser("recover").add_argument("--round", required=True, type=int)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        body = ""
        if args.cmd in ("submit", "blind", "decide", "block", "recover"):
            body = note(sys.stdin.read(MAX_TEXT + 1))
        print(json.dumps(run(args, body), ensure_ascii=False, indent=2))
        return 0
    except (KeyError, ValueError, TypeError, OSError, RuntimeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
