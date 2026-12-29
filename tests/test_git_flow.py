"""Black-box checks for worktrees.sh. Run with python3 -B -m unittest discover -s tests."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


CLI = Path(__file__).resolve().parents[1] / "outcome/worktrees.sh"
RUN = "trial"
PREFIX = f"codex/{RUN}/"
INTEGRATE = PREFIX + "integrate"
SLOTS = ("ui", "core")  # Intentionally opposite to lexical order.
REMOTE = "fixture"


class GitFixture(unittest.TestCase):
    def setUp(self):
        if not CLI.is_file():
            self.fail(f"Missing executable script: {CLI}")
        temp = tempfile.TemporaryDirectory(prefix="git flow ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.main = self.root / "working copy"
        self.bare = self.root / "local remote.git"
        self.nested = self.main / "nested folder"
        self.nested.mkdir(parents=True)
        home = self.root / "home"
        home.mkdir()
        # Drop inherited repository, credentials, hooks and global configuration.
        self.env = dict(
            BASH_COMPAT="3.2", PATH=os.environ["PATH"], HOME=str(home), TMPDIR=str(self.root),
            LC_ALL="C", GIT_CEILING_DIRECTORIES=str(self.root),
            GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0",
            GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
            GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
            GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid",
            GIT_MERGE_AUTOEDIT="no", GIT_EDITOR="true",
        )
        self.git(self.main, "init", "-b", "main")
        self.base = self.commit(self.main, "shared.txt", "base")
        self.git(self.root, "init", "--bare", "-b", "main", str(self.bare))
        self.git(self.main, "remote", "add", REMOTE, str(self.bare))
        self.git(self.main, "push", REMOTE, "main", "main:refs/heads/unrelated")
        self.before = self.refs(self.bare)
        # The user's staged edit, unstaged edit and untracked file must survive.
        (self.main / "shared.txt").write_text("staged\n")
        self.git(self.main, "add", "shared.txt")
        (self.main / "shared.txt").write_text("unstaged\n")
        (self.nested / "notes").write_text("private\n")
        self.original = self.user_state()

    def invoke(self, cwd, *args, success=True, **env):
        self.assertTrue(cwd.resolve().is_relative_to(self.root), str(cwd))
        proc = subprocess.run(args, cwd=cwd, env={**self.env, **env},
                              stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode == 0, success,
                         f"{args!r} returned {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
        return proc.stdout

    def git(self, cwd, *args):
        return self.invoke(cwd, "git", *args).strip()

    def flow(self, command, *args, success=True, **env):
        output = self.invoke(self.nested, "bash", str(CLI), command, RUN, *args,
                             success=success, **env)
        self.assertEqual(self.user_state(), self.original)
        return output

    def user_state(self):
        return (self.git(self.main, "symbolic-ref", "HEAD"), self.head(self.main),
                self.git(self.main, "status", "--porcelain", "-uall"),
                self.git(self.main, "diff", "--cached"),
                (self.main / "shared.txt").read_bytes(), (self.nested / "notes").read_bytes())

    def head(self, tree):
        return self.git(tree, "rev-parse", "HEAD")

    def commit(self, tree, filename, content):
        (tree / filename).write_text(content + "\n")
        self.git(tree, "add", "--", filename)
        self.git(tree, "commit", "-m", content)
        return self.head(tree)

    def refs(self, repo):
        return dict(row.split() for row in self.git(
            repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads"
        ).splitlines())

    def trees(self):
        result = {}
        for block in self.git(self.main, "worktree", "list", "--porcelain").split("\n\n"):
            fields = dict(line.split(" ", 1) for line in block.splitlines() if " " in line)
            tree = Path(fields["worktree"]).resolve()
            self.assertTrue(tree.is_relative_to(self.root), str(tree))
            result[fields["branch"].removeprefix("refs/heads/")] = tree
        return result

    def start(self):
        self.flow("init", "main", *SLOTS)
        trees = self.trees()
        self.assertEqual(set(trees), {"main", INTEGRATE, PREFIX+"ui", PREFIX+"core"})
        self.target, self.ui, self.core = (trees[PREFIX+s] for s in ("integrate", *SLOTS))
        for tree in (self.target, self.ui, self.core):
            self.assertEqual(self.head(tree), self.base)
            self.assertEqual(self.git(tree, "status", "--porcelain"), "")

    def publish(self, sha, success=False, **env):
        self.flow("publish", sha, REMOTE, "main", success=success, **env)

    def gate(self, sha, report_sha=None, tests="PASS", outcome="PASS", success=True):
        report = self.root / "acceptance report.txt"
        report.write_text(f"sha={report_sha or sha}\ntests={tests}\noutcome={outcome}\n"
                          "evidence=local fixture only\n")
        self.flow("gate", sha, str(report), success=success)

    def complete(self):
        self.start()
        for slot, tree in zip(SLOTS, (self.ui, self.core)):
            sha = self.commit(tree, slot, slot)
            self.flow("integrate", slot, sha)
        return self.head(self.target)

    def first_release(self):
        tip = self.complete()
        self.flow("verify", tip)
        self.gate(tip)
        self.publish(tip, success=True)
        self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})
        return tip

class GitFlow(GitFixture):
    def test_parallel_commits_follow_dependency_order(self):
        from concurrent.futures import ThreadPoolExecutor
        self.start()
        with ThreadPoolExecutor(max_workers=2) as pool:
            one = pool.submit(self.commit, self.ui, "screen", "UI commit")
            two = pool.submit(self.commit, self.core, "engine", "Engine commit")
            u,c = one.result(), two.result()
        self.flow("integrate", "core", c, success=False)
        self.flow("integrate", "ui", u)
        self.flow("integrate", "core", c)
        tip = self.head(self.target)
        self.assertEqual(self.git(self.target, "show", "-s", "--format=%P", tip).split()[1], c)
        self.flow("verify", tip)
        self.assertEqual(self.refs(self.bare), self.before)

    def test_plan_status_and_duplicate_init(self):
        inventory = set(self.root.rglob("*"))
        refs = self.refs(self.main)
        self.flow("plan", "main", *SLOTS)
        self.assertEqual(set(self.root.rglob("*")), inventory)
        self.assertEqual(self.refs(self.main), refs)
        self.start()
        self.flow("status")
        orig = self.refs(self.main), self.trees()
        self.flow("init", "main", *SLOTS, success=False)
        self.assertEqual((self.refs(self.main), self.trees()), orig)

    def test_late_branch_collision_has_no_partial_effect(self):
        self.git(self.main, "branch", PREFIX+"core")
        orig = self.refs(self.main), self.trees()
        self.flow("init", "main", *SLOTS, success=False)
        self.assertEqual((self.refs(self.main), self.trees()), orig)

    def test_exact_order_and_clean_slot_required(self):
        self.start()
        old = self.commit(self.ui, "ui", "v1")
        ui = self.commit(self.ui, "ui", "v2")
        core = self.commit(self.core, "core", "core")
        dirty = self.ui / "untracked"
        for slot, sha in (("core", core), ("ui", old), ("ui", ui[:12]), ("ui", ui)):
            with self.subTest(slot=slot, sha=sha):
                if sha == ui:
                    dirty.write_text("pending")
                before = self.refs(self.main)
                self.flow("integrate", slot, sha, success=False)
                self.assertEqual(self.refs(self.main), before)
                self.assertEqual(self.git(self.target, "status", "--porcelain"), "")
        self.assertEqual(dirty.read_text(), "pending")
        dirty.unlink()
        self.flow("integrate", "ui", ui)
        self.assertEqual((self.target / "ui").read_text(), "v2\n")
        self.assertFalse((self.target / "core").exists())
        partial = self.head(self.target)
        self.flow("verify", partial, success=False)
        self.publish(partial)
        self.assertEqual(self.refs(self.bare), self.before)
        self.flow("integrate", "core", core)
        self.assertEqual((self.target / "core").read_text(), "core\n")
        self.assertEqual((self.target / "ui").read_text(), "v2\n")
        self.flow("verify", self.head(self.target))

    def test_conflict_is_preserved(self):
        self.start()
        first = self.commit(self.ui, "shared.txt", "ui edit")
        second = self.commit(self.core, "shared.txt", "core edit")
        self.flow("integrate", "ui", first)
        tip = self.head(self.target)
        self.flow("integrate", "core", second, success=False)
        unresolved = self.git(self.target, "ls-files", "-u")
        self.assertIn("shared.txt", unresolved)
        self.flow("verify", tip, success=False)
        self.publish(tip)
        self.assertEqual(self.head(self.target), tip)
        self.assertEqual(self.git(self.target, "ls-files", "-u"), unresolved)
        self.assertEqual(self.refs(self.bare), self.before)
        resolved = self.commit(self.target, "shared.txt", "manual resolution")
        parents = self.git(self.target, "rev-list", "--parents", "-1", "HEAD").split()
        self.assertEqual(parents, [resolved, tip, second])
        self.flow("integrate", "core", second)
        self.assertEqual(self.head(self.target), resolved)
        self.flow("verify", resolved)

    def test_gate_rejects_missing_stale_or_failed_evidence(self):
        tip = self.complete()
        self.flow("verify", tip)
        self.publish(tip)
        for bad in ({"report_sha": self.base}, {"tests": "FAIL"}, {"outcome": "FAIL"}):
            with self.subTest(bad=bad):
                self.gate(tip, **bad, success=False)
                self.publish(tip)
                self.assertEqual(self.refs(self.bare), self.before)

    def test_verify_offline_and_publish_only_approved_commit(self):
        tip = self.complete()
        trace = self.root / "verify.jsonl"
        self.flow("verify", tip, GIT_ALLOW_PROTOCOL="", GIT_TRACE2_EVENT=str(trace))
        events = [json.loads(line) for line in trace.read_text().splitlines()]
        commands = {e["name"] for e in events if e["event"] == "cmd_name"}
        self.assertFalse(commands & {"push", "pull", "fetch", "ls-remote", "upload-pack", "receive-pack"})
        self.assertEqual(self.refs(self.bare), self.before)
        self.gate(tip)
        for bad in (self.base, tip[:12]):
            self.flow("verify", bad, success=False)
            self.publish(bad)
        dirty = self.target / "ui"
        dirty.write_text("unfinished\n")
        self.flow("verify", tip, success=False)
        self.publish(tip)
        self.assertEqual(dirty.read_text(), "unfinished\n")
        dirty.write_text("ui\n")
        self.assertEqual(self.refs(self.bare), self.before)

        for _ in range(2):
            self.publish(tip, success=True)
            self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})

    def test_remote_main_advances_after_verification(self):
        tip = self.complete()
        self.flow("verify", tip)
        self.gate(tip)
        peer = self.root / "second clone"
        self.git(self.root, "clone", str(self.bare), str(peer))
        advanced = self.commit(peer, "other", "new upstream change")
        self.git(peer, "push", "origin", "main")
        self.publish(tip)
        self.assertEqual(self.refs(self.bare), {**self.before, "main": advanced})
        self.assertEqual(self.head(self.target), tip)

    def test_publish_does_not_overwrite_diverged_remote_branch(self):
        tip = self.complete()
        self.flow("verify", tip)
        self.gate(tip)
        peer = self.root / "second clone"
        self.git(self.root, "clone", str(self.bare), str(peer))
        other = self.commit(peer, "other", "independent work")
        self.git(peer, "push", "origin", "HEAD:refs/heads/" + INTEGRATE)
        self.publish(tip)
        self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: other})

    def test_revision_without_latest_integration_is_rejected(self):
        tip = self.first_release()
        outdated = self.commit(self.ui, "ui", "made without core")
        before = self.refs(self.main)
        self.flow("revise", "ui", outdated, success=False)
        self.assertEqual(self.refs(self.main), before)
        self.flow("verify", tip, success=False)
        self.publish(tip)
        self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})

    def test_successive_revisions_need_fresh_gate_and_fast_forward(self):
        previous = self.first_release()
        for slot, tree in (("ui", self.ui), ("core", self.core), ("ui", self.ui)):
            with self.subTest(slot=slot, base=previous):
                self.git(tree, "merge", "--ff-only", previous)
                self.assertEqual(self.head(tree), previous)
                revision = self.commit(tree, slot, f"updated {slot} after {previous}")
                self.flow("revise", slot, revision)
                tip = self.head(self.target)
                self.assertEqual(self.git(self.target, "show", "-s", "--format=%P", tip),
                                 f"{previous} {revision}")
                self.assertEqual((self.target / slot).read_bytes(), (tree / slot).read_bytes())
                self.flow("verify", tip)
                self.publish(previous)
                self.publish(tip)
                self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: previous})
                self.gate(tip)
                self.publish(tip, success=True)
                self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})
                self.git(self.bare, "merge-base", "--is-ancestor", previous, tip)
                previous = tip

    def test_failed_reassessment_revokes_previous_approval(self):
        tip = self.complete()
        self.flow("verify", tip)
        for bad in ({"tests": "FAIL"}, {"outcome": "FAIL"}):
            with self.subTest(bad=bad):
                self.gate(tip)
                self.gate(tip, **bad, success=False)
                self.publish(tip)
                self.assertEqual(self.refs(self.bare), self.before)
        self.gate(tip)
        self.publish(tip, success=True)
        self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})

    def test_live_writer_excludes_second_writer_but_allows_status(self):
        tip = self.complete()
        self.flow("verify", tip)
        self.gate(tip)
        # Pause the real publisher at the pre-push hook while it holds its lock.
        hook = self.main / ".git/hooks/pre-push"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("""#!/bin/sh
[ -n "$TEST_BARRIER" ] || exit 0
touch "$TEST_BARRIER/ready"
i=0
while [ ! -f "$TEST_BARRIER/release" ]; do
    i=$((i + 1))
    [ "$i" -lt 300 ] || exit 1
    sleep 0.1
done
""")
        hook.chmod(0o700)
        with subprocess.Popen(
            ["bash", str(CLI), "publish", RUN, tip, REMOTE, "main"],
            cwd=self.nested, env={**self.env, "TEST_BARRIER": str(self.root)},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True,
        ) as first:
            try:
                deadline = time.monotonic() + 10
                while not (self.root / "ready").exists():
                    if first.poll() is not None:
                        self.fail(f"Publisher exited before pre-push: {first.communicate()}")
                    self.assertLess(time.monotonic(), deadline, "Timed out waiting for pre-push")
                    time.sleep(0.02)
                self.flow("status")
                self.gate(tip, success=False)
                self.publish(tip)
                self.assertEqual(self.refs(self.bare), self.before)
            finally:
                (self.root / "release").touch()
                out, err = first.communicate(timeout=30)
        self.assertEqual(first.returncode, 0, out + err)
        self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})
        self.publish(tip, success=True)

    def test_same_remote_name_cannot_silently_change_destination(self):
        previous = self.first_release()
        self.git(self.ui, "merge", "--ff-only", previous)
        revision = self.commit(self.ui, "ui", "new release")
        self.flow("revise", "ui", revision)
        tip = self.head(self.target)
        self.flow("verify", tip)
        self.gate(tip)
        other = self.root / "mirror copy.git"
        self.git(self.root, "clone", "--bare", str(self.bare), str(other))
        self.git(self.main, "remote", "set-url", REMOTE, str(other))
        self.publish(tip)
        for repo in (self.bare, other):
            self.assertEqual(self.refs(repo), {**self.before, INTEGRATE: previous})
        self.git(self.main, "remote", "set-url", REMOTE, str(self.bare))
        self.publish(tip, success=True)
        self.assertEqual(self.refs(self.bare), {**self.before, INTEGRATE: tip})
        self.assertEqual(self.refs(other), {**self.before, INTEGRATE: previous})


if __name__ == "__main__":
    unittest.main(verbosity=2)
