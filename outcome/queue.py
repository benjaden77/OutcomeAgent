#!/usr/bin/env python3
"""Project-local OutcomeAgent ledger. Never launches jobs or evaluates stored text."""
import argparse
import datetime
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import unicodedata

READ = {'allow', 'list', 'status', 'history', 'lessons'}
TAGS = ('PASS', 'FAIL', 'UNKNOWN')
orders = ('lower', 'higher', 'review')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ident(raw):
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,59}', raw):
        raise argparse.ArgumentTypeError('ID 请用 1–60 个小写字母、数字、短横线和下划线，首字符为字母或数字')
    return raw


def note(raw):
    if not raw.strip() or len(raw) > 4096:
        raise argparse.ArgumentTypeError('需要 1–4096 字符的非空摘要')
    return raw.strip()


def normalize(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def arguments():
    cli = argparse.ArgumentParser(description='OutcomeAgent v3 · 项目任务、实验、评审与恢复。仅记录，不运行任务。')
    sub = cli.add_subparsers(dest='op', required=True)

    def action(name, *fields):
        p = sub.add_parser(name)
        if name not in ('list', 'lessons', 'allow'):
            p.add_argument('program', type=ident)
        for field in fields:
            p.add_argument(field, type=ident)
        return p

    def need(p, *fields):
        for f in fields:
            p.add_argument('--' + f, required=True, type=note)

    for name in ('list', 'status', 'history', 'lessons', 'resume'):
        action(name)
    action('allow', 'run').add_argument('version', type=note)
    p = action('init')
    need(p, 'goal', 'criteria')
    p.add_argument('--limit', type=int, default=6)
    p.add_argument('--jobs', type=int)
    p = action('add', 'key')
    need(p, 'title', 'check')
    p.add_argument('--after', type=ident, nargs='+', default=[])
    p.add_argument('--resource', type=ident, nargs='+', default=[])
    p.add_argument('--priority', type=int, default=0)
    p.add_argument('--run', type=ident, help='只用于正式 Git 整合任务，关联 worktrees.sh RUN')
    p.add_argument('--arena', type=ident)
    p.add_argument('--order', choices=orders)
    p = action('claim', 'key')
    need(p, 'owner', 'plan')
    p = action('report', 'key', 'ticket')
    p.add_argument('verdict', choices=('accept', 'retry', 'reject', 'block'))
    need(p, 'version', 'evidence', 'reviewer')
    for f in ('tests', 'outcome'):
        p.add_argument('--' + f, required=True, choices=TAGS)
    p.add_argument('--metric', type=float)
    p.add_argument('--next', type=note)
    need(action('checkpoint', 'key', 'ticket'), 'note')
    need(action('recover', 'key', 'ticket'), 'reason')
    need(action('pause'), 'reason')
    need(action('reopen', 'key'), 'reason')
    need(action('drop', 'key'), 'reason')
    need(action('select', 'arena', 'winner'), 'reason')
    need(action('learn'), 'issue', 'prevent', 'evidence')
    p = action('close')
    p.add_argument('result', choices=TAGS)
    need(p, 'evidence', 'version', 'reviewer')
    return cli.parse_args()


def location():
    """Use a single ledger for all worktrees, or an external ledger keyed by exact cwd."""
    overrides = ['GIT_DIR', 'GIT_COMMON_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_NAMESPACE']
    require(not any(os.environ.get(k) for k in overrides), '请在项目目录运行，先移除 Git 目录覆盖变量')
    wd = Path.cwd().resolve()
    try:
        r = subprocess.run(['git', 'rev-parse', '--git-common-dir'], text=True, capture_output=True,
                           env=dict(os.environ, LC_ALL='C', GIT_OPTIONAL_LOCKS='0'))
    except FileNotFoundError:
        r = None
    if r is not None and not r.returncode:
        common = Path(r.stdout.rstrip('\n')).resolve(strict=True)
        return common / 'outcome-v3', common
    require(not any((p / '.git').exists() for p in [wd, *wd.parents]), 'Git 状态不可用，先核对仓库和权限')
    require(r is None or 'not a git repository' in r.stderr.lower(), 'Git 查询失败，无法确认项目范围')
    home = Path(os.getenv('CODEX_HOME') or Path.home() / '.codex')
    require(home.is_absolute() and home != Path('/') and not home.is_symlink(), 'Codex 主目录不符')
    parent = home / 'outcome-state-v3'
    require(not parent.is_symlink(), '状态父目录不能是链接')
    return parent / hashlib.sha256(os.fsencode(wd)).hexdigest(), None


def save(path, data):
    fd, tmp = tempfile.mkstemp(prefix='.board-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def run_ok(common, run, sha, own_lock=False):
    """Only trust the matching v2-format local gate at the live integration HEAD."""
    if not common or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,59}', run) or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', sha):
        return False
    base = common / 'outcome-v2'
    state = base / run
    gate = state / 'gate'
    if any(p.is_symlink() for p in (base, state, gate)) or not gate.is_file():
        return False
    if (state / 'pending').exists() or (not own_lock and (state / 'lock').exists()):
        return False
    lines = gate.read_text(encoding='utf-8').splitlines()
    if not (len(lines) >= 4 and lines[:3] == ['sha=' + sha, 'tests=PASS', 'outcome=PASS']
            and re.match(r'^evidence=\S', lines[3])):
        return False
    res = subprocess.run(['git', 'rev-parse', '--verify', 'refs/heads/codex/' + run + '/integrate'],
                         capture_output=True, text=True)
    return res.returncode == 0 and res.stdout.strip() == sha


def verify_git(common, run, version):
    require(run_ok(common, run, version), 'RUN 当前整合版本尚未登记双项验收')
    cli = str(Path(__file__).with_name('worktrees.sh'))
    res = subprocess.run(['/bin/bash', cli, 'verify', run, version], capture_output=True)
    require(not res.returncode and run_ok(common, run, version), '工作树或验收记录变更，重新核实')


def independent(a, owners):
    empty = ('none', 'unknown', 'self', 'n/a', '自审', '无', '待验证', '未知', '未验证', '-', 'tbd')
    require(normalize(a.reviewer) not in empty and not any(normalize(k) == normalize(a.reviewer)
            for k in owners), '不可自审或缺少独立复核')
    require(not any(normalize(k) in empty for k in (a.version, a.evidence)), '证据或版本不明')


def dispatch(board, common, a):
    programs = board['programs']
    op = a.op
    if op == 'list':
        return {n: {k: p[k] for k in ('goal', 'state', 'limit', 'used')} for n, p in programs.items()}
    if op == 'lessons':
        return board['lessons']
    if op == 'allow':
        matches = [(n, k) for n, p in programs.items() for k, t in p['tasks'].items() if t['run'] == a.run]
        if not matches:
            return {'linked': False}
        require(len(matches) == 1, 'RUN 关联重复')
        name, key = matches[0]
    else:
        name = a.program
    if op == 'init':
        require(name not in programs, '计划已存在，请查 status，勿重置预算')
        if a.jobs is None:
            a.jobs = min(2, a.limit)
        require(0 < a.jobs <= a.limit, '须有 1 ≤ jobs ≤ limit')
        programs[name] = dict(goal=a.goal, criteria=a.criteria, limit=a.limit, used=0, jobs=a.jobs,
                              state='active', tasks={}, arenas={}, history=[])
    require(name in programs, '找不到计划，请在正确的项目目录查 list')
    pg = programs[name]
    tasks = pg['tasks']
    arenas = pg['arenas']
    hist = pg['history']
    if op == 'history':
        return hist

    running = [(n, k, t) for n, p in programs.items() for k, t in p['tasks'].items()
               if t['state'] == 'running']
    occupied = {r for n, k, t in running for r in t['resource']}
    active = sum(n == name for n, k, t in running)
    stale = {k for k, t in tasks.items() if t['state'] == 'verified' and t['run']
             and not run_ok(common, t['run'], t['version'], op == 'allow' and a.run == t['run'])}
    for k, t in tasks.items():  # prerequisites must be older than dependents
        if stale.intersection(t['after']):
            stale.add(k)

    if op == 'allow':
        task = tasks[key]
        require(pg['state'] == 'active' or (pg['state'] == 'closed' and pg['conclusion']['result'] == 'PASS'),
                '队列已暂停或效果未通过')
        require(key not in stale and task['state'] == 'verified' and task['version'] == a.version,
                '队列关联任务或其前提需要重新验收')
        return {'linked': True, 'program': name, 'key': key}

    def reason(k):
        t = tasks[k]
        if pg['state'] != 'active':
            return pg['state']
        if pg['used'] >= pg['limit']:
            return 'budget'
        if active >= pg['jobs']:
            return 'capacity'
        if occupied.intersection(t['resource']):
            return 'resource'
        unmet = [d for d in t['after'] if d in stale or tasks[d]['state'] != 'verified']
        return ('depends:' + ','.join(unmet)) if unmet else ''

    if op == 'status':
        result = {k: v for k, v in pg.items() if k != 'history'}
        waiting = {k: reason(k) for k, t in tasks.items() if t['state'] == 'todo'}
        result['ready'] = sorted((k for k in waiting if not waiting[k]), key=lambda k: -tasks[k]['priority'])
        result['waiting'] = {k: v for k, v in waiting.items() if v}
        result['stale'] = sorted(stale)
        result['remaining'] = pg['limit'] - pg['used']
        result['runs'] = [t['run'] for t in tasks.values() if t['run']]
        return result

    event = dict(vars(a), at=now())
    require(pg['state'] != 'closed' or op == 'learn', '已结案，原始记录冻结')
    if op == 'learn':
        entry = {k: v for k, v in event.items() if k != 'op'}
        require(not any(normalize(x['issue']) == normalize(a.issue) and
                        normalize(x['prevent']) == normalize(a.prevent) for x in board['lessons']), '已有同一条经验')
        board['lessons'].append(entry)
    elif op == 'pause':
        require(pg['state'] == 'active', '计划已暂停')
        pg.update(state='paused', pause=a.reason)
    elif op == 'resume':
        require(pg['state'] == 'paused', '计划没有暂停')
        pg.update(state='active')
        pg.pop('pause')
    elif op == 'init':
        pass
    elif op == 'add':
        require(a.key not in tasks and a.key != 'none', '任务号重复或保留')
        require(all(d in tasks for d in a.after), '前置任务未登记')
        require(all(not tasks[d]['arena'] or arenas[tasks[d]['arena']].get('winner') == d
                    for d in a.after), '只有已选出的获胜候选才能作为前提')
        require(not any(normalize(t['title']) == normalize(a.title) for t in tasks.values()), '重复任务标题')
        require(not (a.arena and a.run), '互斥实验不能直接成为整合任务')
        require(bool(a.arena) == bool(a.order), '同时指定 --arena 和 --order')
        if a.run:
            require(common, '本目录缺少 Git 仓库，无法关联 RUN')
            require(not any(a.run == t['run'] for p in programs.values() for t in p['tasks'].values()),
                    'RUN 已绑定。对原任务使用 reopen，继续同一 PR')
        if a.arena:
            spec = arenas.setdefault(a.arena, dict(check=a.check, order=a.order))
            require(spec == dict(check=a.check, order=a.order), '必须使用相同验收与排序，且仅可加入未裁决组')
        tasks[a.key] = dict(title=a.title, check=a.check, after=a.after, resource=a.resource, priority=a.priority,
                            run=a.run, arena=a.arena, state='todo', count=0)
    elif op == 'select':
        require(a.arena in arenas, '不存在该组')
        group = arenas[a.arena]
        require('winner' not in group, '本组已裁决')
        members = {k: t for k, t in tasks.items() if t['arena'] == a.arena}
        require(len(members) >= 2 and all(t['state'] in ('candidate', 'rejected') for t in members.values()),
                '至少两项且全部已评审或明确放弃')
        require(not stale.intersection(members), '组内存在过期依赖')
        valid = {k: t['metric'] for k, t in members.items() if t['state'] == 'candidate'}
        if a.winner != 'none':
            require(a.winner in valid, '不合格或不存在的候选')
            if group['order'] != 'review':
                best = min if group['order'] == 'lower' else max
                require(valid[a.winner] == best(valid.values()), '未选取预定规则下的最优合格项')
        group.update(winner=a.winner, reason=a.reason, sealed=True)
        if a.winner != 'none':
            for target in tasks.values():
                target['after'] = [a.winner if d in members else d for d in target['after']]
        for k, t in members.items():
            if t['state'] == 'candidate':
                t.update(state='verified' if k == a.winner else 'discarded')
    elif op == 'close':
        require(not active, '还有执行中的任务')
        if a.result == 'PASS':
            require(not stale and any(t['state'] == 'verified' for t in tasks.values()), '尚无有效结果或存在过期版本')
            require(all(t['state'] in ('verified', 'discarded') or
                        (t['arena'] and t['state'] == 'rejected' and 'winner' in arenas[t['arena']])
                        for t in tasks.values()), '存在未达标或待处理的任务，不得标为成功')
            latest = max((i for i, x in enumerate(hist) if x['op'] == 'select'), default=-1)
            require(any(x['op'] == 'report' and x['verdict'] == 'accept' and x['version'] == a.version
                        and not tasks[x['key']]['arena'] and tasks[x['key']]['version'] == a.version
                        for x in hist[latest + 1:]), '最终版本须在选定方案后独立验收')
            independent(a, [t['owner'] for t in tasks.values() if t['state'] == 'verified'])
            for t in tasks.values():
                if t['run']:
                    verify_git(common, t['run'], t['version'])
        pg.update(state='closed', conclusion=event)
    else:
        require(a.key in tasks, '任务不存在')
        t = tasks[a.key]
        if op == 'claim':
            require(t['state'] == 'todo', '任务已领取或未重新开放')
            blocked = reason(a.key)
            require(not blocked, '当前无法领取 ' + blocked)
            plans = [x['plan'] for x in hist if x['op'] == 'claim' and x['key'] == a.key]
            require(len(plans) < 2 or any(normalize(x) != normalize(a.plan) for x in plans[-2:]),
                    '两轮相同方案未解决，换机制或记录受阻')
            pg['used'] += 1
            event.update(ticket=secrets.token_hex(8), round=pg['used'])
            t.update(state='running', owner=a.owner, plan=a.plan, ticket=event['ticket'],
                     started=event['at'], count=t['count'] + 1)
        elif op == 'checkpoint':
            require(t['state'] == 'running' and t['ticket'] == a.ticket, '已交回或过期的领取凭据')
            t.update(checkpoint=a.note, checkpoint_at=event['at'])
        elif op in ('report', 'recover'):
            require(t['state'] == 'running' and t['ticket'] == a.ticket, '已交回或过期的领取凭据')
            t.pop('ticket')
            if op == 'recover':
                t.update(state='todo', followup=a.reason)
            else:
                require(a.metric is None or math.isfinite(a.metric), '指标必须为有限数值')
                if a.verdict == 'accept':
                    require(a.key not in stale, '依赖版本过期')
                    require(a.tests == a.outcome == 'PASS', '双重验收未通过')
                    independent(a, [t['owner']])
                    if t['run']:
                        verify_git(common, t['run'], a.version)
                    if t['arena'] and arenas[t['arena']]['order'] != 'review':
                        require(a.metric is not None, '必须提供同口径指标')
                    state = 'candidate' if t['arena'] else 'verified'
                else:
                    require(a.next, '必须说明下一步或停止理由')
                    state = {'retry': 'todo', 'reject': 'rejected', 'block': 'blocked'}[a.verdict]
                t.update(state=state, tests=a.tests, outcome=a.outcome, version=a.version, evidence=a.evidence,
                         reviewer=a.reviewer, metric=a.metric, followup=a.next)
        elif op == 'drop':
            require(t['state'] in ('blocked', 'todo'), '仅可放弃待处理或已阻塞项')
            t.update(state='rejected', followup=a.reason)
        elif op == 'reopen':
            require(t['state'] in ('verified', 'blocked', 'rejected', 'discarded', 'candidate'), '当前状态不能重开')
            affected = {a.key}
            # An upstream change also invalidates completed dependents and the whole comparison.
            while True:
                before = len(affected)
                groups = {tasks[k]['arena'] for k in affected if tasks[k]['arena']}
                affected.update(k for k, item in tasks.items()
                                if item['arena'] in groups or affected.intersection(item['after']))
                if len(affected) == before:
                    break
            require(not any(tasks[k]['state'] == 'running' for k in affected), '先收回受影响的执行中任务')
            for g in groups:
                arenas[g].pop('winner', None)
                arenas[g].pop('reason', None)
            for k in affected:
                tasks[k].update(state='todo', followup=a.reason)
            event['invalidated'] = sorted(affected)
    hist.append(event)
    return event


def main():
    os.umask(0o077)
    a = arguments()
    root, common = location()
    require(not root.is_symlink(), '拒绝状态目录链接')
    if not root.exists() and a.op in ('list', 'lessons'):
        print('{}' if a.op == 'list' else '[]')
        return
    if a.op == 'init':
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
    require(root.is_dir(), '尚未建立队列，先用 init 或核对当前项目')
    path = root / 'board.json'
    # Stable regular-file lock for Darwin and Linux. A read never creates a file.
    lock = root / 'board.lock'
    if a.op in READ and not lock.exists() and not path.exists():
        require(a.op in ('list', 'lessons'), '找不到队列记录')
        print('{}' if a.op == 'list' else '[]')
        return
    if lock.exists():
        require(lock.is_file() and lock.stat().st_nlink == 1, '锁文件异常')
    flags = os.O_RDONLY if a.op in READ else (os.O_RDWR | os.O_CREAT)
    fd = os.open(lock, flags | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH if a.op in READ else fcntl.LOCK_EX)
        require(not path.is_symlink(), '拒绝状态文件链接')
        if path.exists():
            require(path.is_file(), '队列路径异常')
            board = json.loads(path.read_text(encoding='utf-8'))
            require(board['schema'] == 3, '队列版本不同')
        else:
            require(a.op in ('init', 'list', 'lessons'), '找不到队列记录')
            board = dict(schema=3, programs={}, lessons=[])
        result = dispatch(board, common, a)
        if a.op not in READ:
            save(path, board)
    finally:
        os.close(fd)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        sys.exit('停止，未自动重试，请核对队列和项目。' + str(exc))
