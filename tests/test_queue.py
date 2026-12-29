"""Black-box tests. Runs entirely in temporary Git and non-Git projects."""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import test_git_flow as flow

CLI = Path(__file__).resolve().parents[1] / 'outcome/queue.py'


class Ledger(flow.GitFixture):
    def setUp(self):
        super().setUp()
        self.work = self.main
        self.other = self.root / '非 Git project'
        self.other.mkdir()
        self.env['CODEX_HOME'] = str(self.root / 'local codex')
        self.args = [sys.executable, '-I', '-B', str(CLI)]

    def q(self, *args, ok=True):
        s = self.invoke(self.work, *self.args, *args, success=ok)
        if ok:
            return json.loads(s)

    def begin(self, *args, name='team'):
        self.q('init', name, '--goal', '正确导出', '--criteria', '重新读回并核对 ID', *args)

    def add(self, k, *args, ok=True, title=None):
        self.q('add', 'team', k, '--title', title or k, '--check', '字节一致', *args, ok=ok)

    def claim(self, k, plan='分页', ok=True):
        r = self.q('claim', 'team', k, '--owner', 'dev', '--plan', plan, ok=ok)
        if ok:
            return r['ticket']

    def report(self, k, ticket, *args, decision='accept', reviewer='qa', tests='PASS',
               outcome='PASS', ver='v1', ok=True):
        self.q('report', 'team', k, ticket, decision, '--tests', tests, '--outcome', outcome,
               '--version', ver, '--evidence', 'ID: 1,2,3', '--reviewer', reviewer, *args, ok=ok)

    def close(self, result='PASS', ok=True, ver='v1'):
        self.q('close', 'team', result, '--evidence', 'replay', '--version', ver, '--reviewer', 'audit', ok=ok)

    def status(self):
        return self.q('status', 'team')

    def test_non_git_and_lessons_are_isolated(self):
        self.work = self.other
        self.assertEqual({}, self.q('list'))
        self.assertFalse(Path(self.env['CODEX_HOME']).exists())
        self.begin('--limit', '1')
        self.add('export', '--run', 'trial', ok=False)
        self.add('export')
        self.report('export', self.claim('export'))
        self.close()
        lesson = ['learn', 'team', '--issue', '只导出第一页', '--prevent', '验证跨页', '--evidence', 'case-2']
        self.q(*lesson)
        self.q(*lesson, ok=False)
        self.assertEqual(1, len(self.q('lessons')))
        self.assertEqual([], list(self.other.iterdir()))
        self.work = self.main
        self.assertEqual([], self.q('lessons'))
        self.assertEqual({}, self.q('list'))
        self.assertFalse((self.main / '.git/outcome-v3').exists())

    def test_two_parallel_claims_not_duplicated(self):
        self.begin()
        self.add('download')
        def run(i):
            return subprocess.run([*self.args, 'claim', 'team', 'download', '--owner', str(i), '--plan', 'test'],
                                  cwd=self.main, env=self.env, capture_output=True, timeout=10).returncode
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(run, range(4))).count(0), 1)
        self.assertEqual(1, self.status()['used'])
        self.assertEqual(3, len(self.q('history', 'team')))

    def test_pause_resume_stale_ticket_budget(self):
        self.begin('--limit', '2')
        self.add('first')
        self.add('another')
        ticket = self.claim('first')
        self.q('checkpoint', 'team', 'first', ticket, '--note', 'waiting for replay')
        self.assertEqual('waiting for replay', self.status()['tasks']['first']['checkpoint'])
        self.q('pause', 'team', '--reason', '切换会话')
        self.claim('another', ok=False)
        self.q('recover', 'team', 'first', ticket, '--reason', '确认旧会话已停')
        self.q('resume', 'team')
        fresh = self.claim('first')
        self.assertNotEqual(ticket, fresh)
        self.q('checkpoint', 'team', 'first', ticket, '--note', 'old', ok=False)
        self.report('first', ticket, ok=False)
        self.report('first', fresh, '--next', '无剩余预算', decision='retry', outcome='FAIL')
        self.assertFalse(self.status()['ready'])
        self.claim('another', ok=False)
        self.close(ok=False)
        self.close('FAIL')
        self.add('more', ok=False)
        self.assertEqual(2, self.status()['used'])

    def test_nonpass_self_review_duplicate_plans(self):
        self.begin()
        self.add('a')
        self.add('b', title='Ａ', ok=False)
        ticket = self.claim('a')
        self.report('a', ticket, outcome='UNKNOWN', ok=False)
        self.report('a', ticket, tests='FAIL', ok=False)
        self.report('a', ticket, reviewer='DEV', ok=False)
        self.report('a', ticket, decision='retry', outcome='FAIL', ok=False)
        self.report('a', ticket, '--next', 'check', decision='retry', outcome='FAIL')
        self.report('a', self.claim('a'), '--next', '新思路', decision='retry', outcome='FAIL')
        self.claim('a', ok=False)
        self.report('a', self.claim('a', plan='权限过滤'))
        self.close(ver='v2', ok=False)
        self.close()

    def test_resources_and_invalidations(self):
        self.begin()
        self.add('ui', '--resource', 'lockfile')
        self.add('dep', '--after', 'missing', ok=False)
        self.add('dep', '--after', 'ui')
        self.add('independent', '--priority', '20', '--resource', 'lockfile')
        self.add('more')
        self.assertEqual(self.status()['ready'][0], 'independent')
        x = self.claim('ui')
        self.claim('dep', ok=False)
        self.claim('independent', ok=False)
        self.assertEqual(self.status()['ready'], ['more'])
        y = self.claim('more')
        self.add('third')
        self.claim('third', ok=False)
        self.report('ui', x)
        d = self.claim('dep')
        self.q('reopen', 'team', 'ui', '--reason', 'CI', ok=False)
        self.report('dep', d)
        self.report('more', y)
        result = self.q('reopen', 'team', 'ui', '--reason', 'CI')
        self.assertEqual(result['invalidated'], ['dep', 'ui'])
        self.assertEqual(self.status()['tasks']['more']['state'], 'verified')
        self.claim('dep', ok=False)

    def test_arena_comparable_and_no_fake_winner(self):
        self.begin()
        rule = ['--arena', 'memory', '--order', 'lower']
        self.add('first', *rule)
        self.add('second', '--arena', 'memory', '--order', 'higher', ok=False)
        self.add('second', *rule)
        self.add('third', *rule)
        self.add('fourth', *rule, '--run', 'bad', ok=False)
        ticket = self.claim('first')
        self.report('first', ticket, '--metric', 'nan', ok=False)
        self.report('first', ticket, ok=False)
        self.report('first', ticket, '--metric', '100')
        self.report('second', self.claim('second'), '--metric', '88')
        self.q('select', 'team', 'memory', 'second', '--reason', 'not done', ok=False)
        self.report('third', self.claim('third'), '--metric', '5', '--next', '错误输出',
                    decision='reject', outcome='FAIL')
        for k in ['first', 'third']:
            self.q('select', 'team', 'memory', k, '--reason', '不合格', ok=False)
        self.q('select', 'team', 'memory', 'second', '--reason', '同口径最省内存')
        self.close(ok=False)
        self.add('deliver', '--after', 'second')
        self.report('deliver', self.claim('deliver'))
        self.close()

    def test_arena_no_winner(self):
        self.begin()
        for k in ['left', 'right']:
            self.add(k, '--arena', 'compare', '--order', 'review')
            self.report(k, self.claim(k), '--next', '数据不足', decision='reject', outcome='UNKNOWN')
        self.q('select', 'team', 'compare', 'none', '--reason', '都不行')
        self.close(ok=False)
        self.close('UNKNOWN')

    def test_same_git_project_gate_and_drift(self):
        self.begin()
        self.add('real', '--run', flow.RUN)
        self.add('conflict', '--run', flow.RUN, ok=False)
        self.add('downstream', '--after', 'real')
        t = self.claim('real')
        tip = self.complete()
        self.work = self.target
        self.report('real', t, ver=tip, ok=False)
        self.gate(tip)
        (self.ui / 'dirty').write_text('private')
        self.report('real', t, ver=tip, ok=False)
        (self.ui / 'dirty').unlink()
        self.report('real', t, ver=tip)
        self.assertEqual(self.status()['runs'], [flow.RUN])
        self.assertEqual(self.status()['ready'], ['downstream'])
        self.work = self.main
        self.commit(self.target, 'new', 'drift')
        self.assertIn('real', self.status()['stale'])
        self.claim('downstream', ok=False)
        self.assertEqual(self.user_state(), self.original)

    def test_corrupt_ledger_and_links(self):
        self.begin()
        board = self.main / '.git/outcome-v3/board.json'
        self.assertEqual(0o600, board.stat().st_mode & 0o777)
        board.write_bytes(b'x')
        self.add('other', ok=False)
        self.assertEqual(b'x', board.read_bytes())
        target = board.with_name('other')
        board.rename(target)
        board.symlink_to(target)
        self.q('list', ok=False)
        self.assertEqual(target.read_bytes(), b'x')

    def test_block_reopen_drop(self):
        self.begin()
        self.add('unavailable')
        self.report('unavailable', self.claim('unavailable'), '--next', 'sample',
                    decision='block', outcome='UNKNOWN')
        self.assertEqual([], self.status()['ready'])
        self.q('reopen', 'team', 'unavailable', '--reason', 'check')
        self.assertEqual(['unavailable'], self.status()['ready'])
        self.q('drop', 'team', 'unavailable', '--reason', 'not authorized')
        self.close(ok=False)
        self.close('FAIL')

    def test_reselection_and_old_baseline(self):
        self.begin('--limit', '9')
        self.add('old')
        self.report('old', self.claim('old'))
        rule = ['--arena', 'method', '--order', 'review']
        self.add('a', *rule)
        self.add('early', '--after', 'a', ok=False)
        self.add('b', *rule)
        def choose(winner):
            for key in ['a', 'b']:
                self.report(key, self.claim(key))
            self.q('select', 'team', 'method', winner, '--reason', 'updated')
        choose('a')
        self.close(ok=False)
        self.add('result', '--after', 'a')
        self.q('reopen', 'team', 'a', '--reason', 'updated')
        self.add('indirect', '--after', 'result', *rule, ok=False)
        choose('b')
        self.assertEqual(['b'], self.status()['tasks']['result']['after'])
        self.report('result', self.claim('result'), ver='v2')
        self.q('close', 'team', 'PASS', '--evidence', 'test', '--reviewer', 'dev', '--version', 'v2', ok=False)
        self.close(ver='v2')

    def test_queue_blocks_stale_upload_and_dirty_final(self):
        self.begin()
        self.add('real', '--run', flow.RUN)
        t = self.claim('real')
        tip = self.complete()
        self.gate(tip)
        self.publish(tip, False)
        self.report('real', t, ver=tip)
        self.q('pause', 'team', '--reason', 'check')
        self.publish(tip, False)
        self.q('resume', 'team')
        self.publish(tip, True)
        (self.ui / 'untracked').write_text('change')
        self.close(ok=False, ver=tip)
        (self.ui / 'untracked').unlink()
        self.q('reopen', 'team', 'real', '--reason', 'CI')
        self.publish(tip, False)
