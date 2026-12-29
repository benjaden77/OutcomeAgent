"""Read the current GitHub state for tracked OutcomeAgent runs. Never push or merge."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

VIEW = ("number,url,state,isCrossRepository,isDraft,headRefName,headRefOid,"
        "baseRefName,baseRefOid,mergeable,mergeStateStatus,reviewDecision,statusCheckRollup")
SHA = r"[a-f0-9]{40}(?:[a-f0-9]{24})?"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def call(*cmd, data=None, allowed=(0,)):
    result = subprocess.run(cmd, input=data if data is not None else "", text=True,
                            capture_output=True, timeout=25)
    check(result.returncode in allowed, "读取失败 " + " ".join(cmd[:2]))
    return result


def git(*args, data=None):
    return call("git", *args, data=data).stdout.rstrip("\n")


def record(path):
    check(path.is_file() and not path.is_symlink(), "缺少或无法信任 " + path.name)
    value = path.read_text().rstrip("\n")
    check(value and "\n" not in value, "记录异常 " + path.name)
    return value


def identity(run):
    common = Path(git("rev-parse", "--git-common-dir")).resolve()
    state = common / "outcome-v2" / run
    check(not state.parent.is_symlink() and not state.is_symlink(), "无效路径")
    check(not (state / "lock").exists() and not (state / "pr-pending").exists(),
          "本地任务写入中或 PR 未确认")
    receipt = record(state / "destination").split(" ")
    check(len(receipt) == 3, "目的地记录异常")
    remote, target, endpoint = receipt
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", remote), "远端名异常")
    url = git("remote", "get-url", "--all", remote)
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                         r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", url)
    check(match and url == git("remote", "get-url", "--all", "--push", remote)
          and endpoint == git("hash-object", "--stdin", data=url + "\n"), "仓库端点不符")
    repo = match[1].removesuffix(".git")
    pr, head = record(state / "pr"), record(state / "pushed")
    check(re.fullmatch(r"[1-9][0-9]*", pr) and re.fullmatch(SHA, head), "PR 或版本记录异常")
    branch = f"codex/{run}/integrate"
    check(git("rev-parse", "--verify", "refs/heads/" + branch) == head, "本地整合分支与上次推送不符")
    return repo, pr, branch, head, target


def category(buckets):
    if not buckets:
        return "MISSING"
    if "fail" in buckets or "cancel" in buckets:
        return "FAIL"
    if not buckets <= {"pending", "pass", "skipping"}:
        return "UNKNOWN"
    if "pending" in buckets:
        return "PENDING"
    if "skipping" in buckets:
        return "SKIPPED"
    return "PASS"


def summary(rollup):
    if not isinstance(rollup, list):
        return "UNKNOWN"
    lookup = {"SUCCESS": "pass", "PENDING": "pending", "EXPECTED": "pending",
              "FAILURE": "fail", "ERROR": "fail", "CANCELLED": "cancel", "TIMED_OUT": "fail",
              "SKIPPED": "skipping", "NEUTRAL": "skipping", "ACTION_REQUIRED": "fail"}
    buckets = set()
    for entry in rollup:
        if entry.get("status") in ("PENDING", "WAITING", "QUEUED", "IN_PROGRESS", "REQUESTED"):
            buckets.add("pending")
        else:
            buckets.add(lookup.get(entry.get("conclusion") or entry.get("state"), "unknown"))
    return category(buckets)


def required(repo, pr):
    result = call("gh", "pr", "checks", pr, "--repo", "github.com/" + repo,
                  "--required", "--json", "bucket,state", allowed=(0, 1, 8))
    if not result.stdout.strip():
        return "MISSING" if "no required checks" in result.stderr.lower() else "UNKNOWN"
    try:
        rows = json.loads(result.stdout)
        verdict = category({item["bucket"] for item in rows})
    except (ValueError, TypeError, KeyError):
        return "UNKNOWN"
    if result.returncode and verdict not in ("FAIL", "PENDING"):
        return "UNKNOWN"
    return verdict


def inspect(run):
    repo, pr, branch, head, target = identity(run)
    url = f"https://github.com/{repo}/pull/{pr}"

    def read():
        response = call("gh", "pr", "view", pr, "--repo", "github.com/" + repo, "--json", VIEW)
        data = json.loads(response.stdout)
        check(data["number"] == int(pr) and data["url"] == url and data["isCrossRepository"] is False
              and data["headRefName"] == branch and data["headRefOid"] == head
              and data["baseRefName"] == target and re.fullmatch(SHA, data["baseRefOid"]),
              "PR 的仓库、分支或 SHA 与本地记录不符")
        return data

    data = read()
    req = "UNKNOWN"
    if data["state"] == "OPEN":
        req = required(repo, pr)
        updated = read()
        check(updated["state"] == data["state"] and updated["baseRefOid"] == data["baseRefOid"],
              "检查时 PR 或基线已变更，重新核实")
        data = updated
    check(identity(run) == (repo, pr, branch, head, target), "检查时本地状态已变更")
    base = data["baseRefOid"]
    call_base = call("git", "merge-base", "--is-ancestor", base, head, allowed=(0, 1, 128))
    return dict(run=run, url=url, head=head, base=base, state=data["state"], draft=data["isDraft"],
                base_in_head={0: "YES", 1: "NO", 128: "UNKNOWN"}[call_base.returncode],
                mergeable=data["mergeable"], merge_state=data["mergeStateStatus"],
                review=data.get("reviewDecision") or "NONE", ci=summary(data["statusCheckRollup"]),
                required=req)


def poll(run):
    try:
        return inspect(run)
    except (ValueError, TypeError, AttributeError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        reason = str(exc) if type(exc) is ValueError else "检查配置、权限、网络和 gh 版本"
        return dict(run=run, state="UNKNOWN", ci="UNKNOWN", required="UNKNOWN", error=reason)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", nargs="+")
    p.add_argument("--poll", type=int, default=1, metavar="1..12")
    p.add_argument("--interval", type=int, default=30, metavar="5..300")
    args = p.parse_args()
    if not 1 <= args.poll <= 12 or not 5 <= args.interval <= 300:
        p.error("轮询次数 1..12，间隔秒数 5..300")
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", x) for x in args.runs):
        p.error("无效的 RUN")
    if any(os.getenv(k) for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                                   "GIT_INDEX_FILE", "GIT_NAMESPACE")):
        p.error("请勿指定 Git 路径覆盖变量")
    os.environ.update(GIT_OPTIONAL_LOCKS="0", GH_PROMPT_DISABLED="1", GH_PAGER="cat",
                      GH_NO_UPDATE_NOTIFIER="1", GIT_TERMINAL_PROMPT="0")
    for n in range(args.poll):
        rows = [poll(run) for run in dict.fromkeys(args.runs)]
        print(json.dumps(dict(poll=n+1, results=rows), ensure_ascii=False), flush=True)
        if n + 1 == args.poll or not any(
            r["state"] == "OPEN" and ("PENDING" in (r["ci"], r["required"])
                                      or r["mergeable"] == "UNKNOWN") for r in rows
        ):
            break
        time.sleep(args.interval)
    # Passing checks do not imply a merge decision, review approval, or user acceptance.
    return 0 if all(r["state"] == "OPEN" and r["ci"] == r["required"] == "PASS"
                    and r["base_in_head"] == "YES" and r["mergeable"] == "MERGEABLE"
                    and r["review"] != "CHANGES_REQUESTED" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
