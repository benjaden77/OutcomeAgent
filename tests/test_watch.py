"""GitHub is entirely simulated. Real git pushes can only reach a temporary bare repo."""
import json
import shutil
import sys
import unittest
from pathlib import Path
import test_git_flow as git


class RemoteFixture(git.GitFixture):
    def setUp(self):
        super().setUp()
        d = self.root / "mock tools"
        d.mkdir()
        (d / "git").write_text("""#!/bin/bash
if [[ "$1" = remote && "$2" = get-url ]]; then
    echo 'https://github.com/example/sample.git'
    exit 0
fi
exec "$REALGIT" "$@"
""")
        (d / "gh").write_text("""#!/bin/bash
set -eu
case "$1 $2" in
    'repo view') [[ "$3" == github.com/example/sample ]] || exit 90
        printf 'example/sample\\t%s\\tmain\\n' "${VISIBILITY:-PRIVATE}"
        if [ -e "$TMPDIR/concurrent" ]; then
            git --git-dir="$TMPDIR/local remote.git" update-ref "$(cat "$TMPDIR/concurrent")" refs/heads/main
        fi ;;
    'pr list') [[ "$4" == github.com/example/sample ]] || exit 91
        case "$6" in
            codex/trial/integrate) num=17 ;;
            codex/other/integrate) num=21 ;;
            *) exit 95 ;;
        esac
        oid=$(git --git-dir="$TMPDIR/local remote.git" rev-parse "$6")
        echo "$num OPEN main $6 $oid https://github.com/example/sample/pull/$num" ;;
    'pr view') [[ "$5" == github.com/example/sample ]] || exit 92
        cat "$TMPDIR/view-$3" ;;
    'pr checks') [[ "$5" == github.com/example/sample && "$6" == --required ]] || exit 93
        cat "$TMPDIR/checks-$3"
        exit "${RC:-0}" ;;
    *) echo bad > "$TMPDIR/writes"; exit 99 ;;
esac
""")
        for tool in d.iterdir():
            tool.chmod(0o700)
        self.env.update(REALGIT=shutil.which("git"), PATH=str(d)+":"+self.env["PATH"])
        self.state = self.main / ".git/outcome-v2" / git.RUN

    def archive(self, sha, ok=False, outcome="FAIL", tests="PASS", sanitized="YES", flag=True,
                report_sha=None, repo="example/sample", independent="YES", **env):
        path = self.root / "archive report"
        path.write_text(f"sha={report_sha or sha}\ntests={tests}\noutcome={outcome}\n"
                        f"evidence=fixture only\nindependent={independent}\nsanitized={sanitized}\n")
        self.flow("archive", sha, git.REMOTE, "main", repo, str(path),
                  *(["--allow-private-archive"] if flag else []), success=ok, **env)

    def test_nonpass_archive_only(self):
        tip = self.complete()
        self.gate(tip)
        self.archive(tip, ok=True)
        self.publish(tip)
        self.assertFalse((self.state/"pr").exists())
        self.assertFalse((self.state/"pushed").exists())
        self.assertFalse((self.state/"gate").exists())
        self.archive(tip)  # even a duplicate is not a new archive
        self.assertEqual(self.refs(self.bare), {**self.before, "research/trial/"+tip: tip})
        self.assertFalse((self.root / "writes").exists())

    def test_no_concurrent_replacement(self):
        tip = self.complete()
        dest = "research/trial/"+tip
        (self.root/"concurrent").write_text("refs/heads/"+dest)
        self.archive(tip)
        self.assertEqual(self.refs(self.bare), {**self.before, dest: self.base})

    def test_nonpass_archive_rejections(self):
        tip = self.complete()
        for bad in [dict(tests="FAIL"), dict(outcome="PASS"), dict(sanitized="NO"),
                    dict(independent="NO"), dict(flag=False), dict(report_sha=self.base),
                    dict(repo="mistaken/sample"), dict(VISIBILITY="PUBLIC"),
                    dict(VISIBILITY="INTERNAL")]:
            with self.subTest(bad):
                self.archive(tip, **bad)
                self.assertEqual(self.refs(self.bare), self.before)
        self.archive(tip, ok=True, outcome="UNKNOWN")

    def prepare_pr(self):
        tip = self.first_release()
        body = self.root/"demo"
        body.write_text("demo")
        self.flow("pr", tip, git.REMOTE, "main", "example/sample", str(body))
        self.env["GH_CONFIG_DIR"] = str(self.root/"mock-gh-config")
        self.view = dict(number=17, url="https://github.com/example/sample/pull/17",
                         state="OPEN", isDraft=True, isCrossRepository=False,
                         headRefName=git.INTEGRATE, headRefOid=tip, baseRefName="main",
                         baseRefOid=self.base, mergeable="MERGEABLE", mergeStateStatus="DRAFT",
                         reviewDecision="", statusCheckRollup=[{"conclusion":"SUCCESS"}])

    def watch(self, ok=False, checks="pass", rc=0, extra=(), **data):
        (self.root/"view-17").write_text(json.dumps({**self.view, **data}))
        (self.root/"checks-17").write_text(json.dumps([dict(bucket=checks)] if checks else []))
        refs = self.refs(self.bare)
        out = self.invoke(self.nested, sys.executable, "-I", "-B", str(git.CLI.with_name("watch.py")),
                          git.RUN, *extra, success=ok, RC=str(rc))
        self.assertEqual(refs, self.refs(self.bare))
        self.assertFalse((self.root/"writes").exists())
        return json.loads(out)["results"]

    def test_watch_states(self):
        self.prepare_pr()
        row = self.watch(ok=True)[0]
        self.assertEqual(row["ci"], "PASS")
        self.assertTrue(row["draft"])
        for state, bucket, rc, expected in [
            ([dict(status="IN_PROGRESS")], "pending", 8, "PENDING"),
            ([dict(conclusion="CANCELLED")], "cancel", 1, "FAIL"),
            ([dict(state="ERROR")], "fail", 1, "FAIL"),
            ([dict(state="OTHER")], "other", 0, "UNKNOWN"),
            ([dict(conclusion="SKIPPED")], "skipping", 0, "SKIPPED"),
            ([], None, 0, "MISSING")
        ]:
            with self.subTest(state):
                row = self.watch(checks=bucket, rc=rc, statusCheckRollup=state)[0]
                self.assertEqual((row["ci"], row["required"]), (expected, expected))
        self.assertEqual(self.watch(reviewDecision="CHANGES_REQUESTED")[0]["review"], "CHANGES_REQUESTED")
        self.assertEqual(self.watch(mergeable="CONFLICTING")[0]["mergeable"], "CONFLICTING")
        self.assertEqual(self.watch(state="MERGED")[0]["state"], "MERGED")

    def test_watch_drift_and_multi(self):
        self.prepare_pr()
        for bad in [dict(isCrossRepository=True), dict(url="https://github.com/example/other/pull/17"),
                    dict(headRefName="untracked"), dict(headRefOid=self.base), dict(baseRefName="dev")]:
            self.assertEqual(self.watch(**bad)[0]["state"], "UNKNOWN")
        self.assertEqual(self.watch(baseRefOid="a"*40)[0]["base_in_head"], "UNKNOWN")
        rows = self.watch(extra=("missing-task",))
        self.assertEqual([row["state"] for row in rows], ["OPEN", "UNKNOWN"])
        (self.state / "destination").write_text("fixture main invalid")
        self.assertEqual(self.watch()[0]["state"], "UNKNOWN")

    def test_two_independent_tracked_prs(self):
        self.prepare_pr()
        def other(op, *args):
            self.invoke(self.nested, "bash", str(git.CLI), op, "other", *args)
        other("init", self.base, "cache")
        branch = "codex/other/integrate"
        trees = self.trees()
        sha = self.commit(trees["codex/other/cache"], "cache.txt", "cache change")
        other("integrate", "cache", sha)
        tip = self.head(trees[branch])
        report = self.root / "report"
        report.write_text(f"sha={tip}\ntests=PASS\noutcome=PASS\nevidence=demo\n")
        other("gate", tip, str(report))
        other("publish", tip, git.REMOTE, "main")
        other("pr", tip, git.REMOTE, "main", "example/sample", str(self.root/"demo"))
        view = dict(self.view, number=21, url="https://github.com/example/sample/pull/21",
                    headRefName=branch, headRefOid=tip, statusCheckRollup=[dict(state="FAILURE")])
        (self.root/"view-21").write_text(json.dumps(view))
        (self.root/"checks-21").write_text(json.dumps([dict(bucket="fail")]))
        rows = self.watch(extra=("other",))
        self.assertEqual([row["ci"] for row in rows], ["PASS", "FAIL"])
        self.assertEqual(self.refs(self.bare), {**self.before, git.INTEGRATE: self.view["headRefOid"],
                                               branch: tip})
        self.assertEqual(self.user_state(), self.original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
