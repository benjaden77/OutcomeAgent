from pathlib import Path
import os, unittest, shutil
import test_git_flow as flow
class PrFlow(flow.GitFixture):
    def setUp(self):
        super().setUp()
        d=self.root/'fake tools'
        d.mkdir()
        self.body=self.root/'body'
        self.body.write_text('demo')
        self.answer=self.root/'result'
        self.created=self.root/'count'
        mockgit=d/'git'
        mockgit.write_text("""#!/bin/bash
if [[ "$1" = remote && "$2" = get-url ]]; then
    echo 'https://github.com/example/sample.git'
    exit 0
fi
exec "$REALGIT" "$@"
""")
        mockgit.chmod(0o700)
        gh=d/'gh'
        gh.write_text("""#!/bin/bash
set -eu
[[ "$1" = pr && "$3" = --repo && "$4" = github.com/example/sample ]] || exit 90
branch=codex/trial/integrate
if [ "$2" = list ]; then
    [[ "$5" = --head && "$6" = "$branch" ]] || exit 91
    if [ -e "$TMPDIR/result" ]; then
        oid=$(git --git-dir="$TMPDIR/local remote.git" rev-parse "$branch")
        cat "$TMPDIR/result" | sed "s/HEADSHA/$oid/g"
    fi
elif [ "$2" = create ]; then
    [[ "$5" = --head && "$6" = "$branch" && "$7" = --base && "$8" = main && "$9" = --draft ]] || exit 92
    echo 1 >> "$TMPDIR/count"
    if [ -e "$TMPDIR/failed" ]; then exit 7; fi
    echo "17 OPEN main $branch HEADSHA https://github.com/example/sample/pull/17" > "$TMPDIR/result"
else exit 93; fi
""")
        gh.chmod(0o700)
        self.env.update(REALGIT=shutil.which('git'),PATH=str(d)+':'+os.environ['PATH'])
    def pr(self,oid,success=True,repo='example/sample'):
        self.flow('pr',oid,flow.REMOTE,'main',repo,str(self.body),success=success)
    def test_pr_single_and_refresh(self):
        oid=self.first_release()
        self.pr(oid,False,'example/other')
        self.assertFalse(self.created.exists())
        self.pr(oid)
        self.pr(oid)
        self.git(self.ui,'merge','--ff-only',oid)
        new=self.commit(self.ui,'new','v3')
        self.flow('revise','ui',new)
        newoid=self.head(self.target)
        self.gate(newoid)
        self.publish(newoid,True)
        self.pr(newoid)
        self.assertEqual(self.created.read_text(),'1\n')
        self.assertEqual(self.refs(self.bare),{**self.before,flow.INTEGRATE:newoid})
    def test_pr_conflict_or_closed(self):
        oid=self.first_release()
        r='17 OPEN main codex/trial/integrate HEADSHA https://github.com/example/sample/pull/17\n'
        for bad in [r+r, r.replace('main','wrong'),r.replace('OPEN','CLOSED'),r.replace('HEADSHA','123')]:
            self.answer.write_text(bad)
            self.pr(oid,False)
        self.assertFalse(self.created.exists())
    def test_pr_unknown_receipt(self):
        oid=self.first_release()
        (self.root/'failed').touch()
        self.pr(oid,False)
        self.pr(oid,False)
        self.assertEqual(self.created.read_text(),'1\n')
if __name__=='__main__':
    unittest.main(verbosity=2)
