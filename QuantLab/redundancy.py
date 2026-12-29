"""Training-fold-only quality profiles and candidate redundancy groups.

analyze(frame, keys, mode, min_coverage=.6, min_pairs=40, rho=.90)
returns (profile, pairs). No target is read and no column is deleted. Thresholds
are engineering settings, not significance tests. All counts refer to rows, not
independent observations. Fit on training data only. The screening workflow freezes the first training profile.

For practical redundancy we require both quality flags to be ok, at least
min_pairs pairwise-complete rows, intersection/union of observed rows >= .80,
and max(abs(Pearson), abs(Spearman)) >= rho. Pooled raw correlations can reflect
levels or extreme observations. scope_rank_corr is a separate diagnostic:
rank each column independently on its observed values within synchronized
MF snapshots or HF symbol/segment groups, center the percentile midranks,
then correlate the overlapping rows. It is neither a mean IC nor a quality
gate. Scoped groups with n<3 or constant features are ignored per feature.
A strong pooled link with weak/negative local agreement warrants review.

Complete linkage uses the weakest pair in a proposed merge. Ties are resolved
in sorted key order. A provisional representative maximizes observed count,
breaking ties by name. Validate the group, representative and alternatives
with out-of-time model ablation before changing any feature set.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_OVERLAP = .80
_PAIR_COLUMNS = ['left', 'right', 'n', 'pearson', 'spearman', 'overlap',
                 'scope_n', 'scope_rank_corr', 'relation', 'candidate',
                 'same_cluster', 'reason']
_RESERVED = frozenset(('market','symbol','session','ts','available_at','target',
                       'label_end','outcome_at','fold','model','prediction',
                       'p_down','p_flat','p_up'))

# Conditional identities on the common domain. They are not deletion rules.
_RULES = (
    (('mf_return_1','mf_gap','mf_body'), '单期对数收益等于跳空加实体，三列线性依赖。'),
    (('hf_weighted_mid_gap','hf_spread_bp','hf_imbalance_l1'),
     '加权中价偏离等于价差乘买一卖一量差比再除以二，属于乘积交互项。'),
    (('hf_mid_velocity','hf_mid_ret_1'), '等间隔 h 秒时速度等于单帧收益除以 h。'),
    (('hf_mid_speed_8','hf_mid_ret_8'), '等间隔 h 秒时八帧速度等于八帧收益除以 8h。'),
    (('hf_spread_speed','hf_spread_change'), '等间隔 h 秒时价差速度等于价差变动除以 h。'),
    (('hf_trade_net','hf_trade_net_speed'), '等间隔 h 秒时净成交速度等于主动净量除以 h。'),
    (('ctx_trailing_yield','ctx_trailing_pe'), '过去十二个月 EPS 为正时互为倒数，亏损期本益比缺失。'),
    (('ctx_forward_yield','ctx_forward_pe'), '预估 EPS 为正时互为倒数，亏损期预估本益比缺失。'),
    (('mf_relative_5','mf_return_5'),'同一时点且基准历史一致，两者相差共同的基准五期对数收益，排序相同。'),
    (('mf_relative_20','mf_mom_20'),'同一时点且基准历史一致，两者相差共同的基准二十期对数收益，排序相同。'),
    (('ctx_theme_attention','ctx_theme_breadth','ctx_attention'),'题材获证度除以 1 加对数关注度，依赖两项原始信息，可能有非线性交互价值。'),
)


def _notes(names):
    notes = {k: [] for k in names}
    for keys, text in _RULES:
        if all(k in notes for k in keys):
            for k in keys:
                notes[k].append(text + ' ' + ', '.join(keys))
    for k in names:
        if k.startswith('xs_') and 'mf_' + k[3:] in notes:
            original = 'mf_' + k[3:]
            text = f'{k} 是 {original} 的同步截面中秩分位，保留相对次序，绝对尺度不同。'
            notes[k].append(text)
            notes[original].append(text)
    return [' '.join(notes[k]) for k in names]


def _group_rank(frame, values, mode):
    by = ['ts','available_at'] if mode == 'mf' else ['symbol','session']
    if not all(k in frame.columns for k in by):
        return pd.DataFrame(np.nan, index=values.index, columns=values.columns)
    groups = values.groupby([frame[k].reset_index(drop=True) for k in by], sort=False)
    n = groups.transform('count')
    r = (groups.rank(method='average') - .5) / n.where(n >= 3) - .5
    return r.where(groups.transform('min') != groups.transform('max'))


def _cluster(scores, names, counts):
    # Similarity of two groups = minimum linkage across all cross-group pairs.
    matrix = scores.copy()
    np.fill_diagonal(matrix, -1.)
    groups = {i: [i] for i in range(len(names))}
    while matrix.max() >= 0.:
        i, j = np.unravel_index(np.argmax(matrix), matrix.shape)
        groups[i].extend(groups.pop(j))
        weakest = np.minimum(matrix[i], matrix[j])
        matrix[i, :] = matrix[:, i] = weakest
        matrix[j, :] = matrix[:, j] = -1.
    representatives = [''] * len(names)
    for members in groups.values():
        rep = names[min(members, key=lambda i: (-int(counts[i]), names[i]))]
        for i in members:
            representatives[i] = rep
    return representatives


def _pair_relation(a, b, p, r, same_mask, rho):
    if not np.isfinite(p) and not np.isfinite(r):
        return 'undefined'
    # Only scan potentially identical/negated pairs. Exact names require
    # equality on every shared row, never an almost-perfect correlation alone.
    if abs(p) >= 1 - 1e-10 or abs(r) >= 1 - 1e-10:
        mask = np.isfinite(a) & np.isfinite(b)
        x, y = a[mask], b[mask]
        if np.array_equal(x, y):
            return 'identical' if same_mask else 'identical_on_overlap'
        if np.array_equal(x, -y):
            return 'negated' if same_mask else 'negated_on_overlap'
    if abs(r) >= 1 - 1e-12:
        return 'monotone_increasing' if r > 0 else 'monotone_decreasing'
    if abs(r) >= rho and abs(p) >= rho:
        return 'both_high'
    if abs(r) >= rho:
        return 'rank_high'
    return 'linear_high' if abs(p) >= rho else 'below_cutoff'


def analyze(frame, keys, mode, min_coverage=.6, min_pairs=40, rho=.90):
    """Inspect explicitly requested numeric features in one market training fold."""
    if mode not in ('mf','hf') or not len(frame) or not frame.columns.is_unique:
        raise ValueError('请提供非空的单市场训练折及有效频率')
    if ('market' in frame and frame['market'].nunique(dropna=False) != 1):
        raise ValueError('不同市场分开检查')
    if (isinstance(min_pairs, (bool, np.bool_)) or not isinstance(min_pairs, (int,np.integer))
            or min_pairs < 3 or not 0 <= min_coverage <= 1 or not 0 < rho <= 1):
        raise ValueError('min_pairs 至少 3，覆盖率在 [0,1]，相关阈值在 (0,1]')
    if isinstance(keys,str):
        raise ValueError('请显式指定特征列表')
    keys = list(keys)
    if (not keys or len(set(keys)) != len(keys)
            or any(not isinstance(k,str) or not k or k in _RESERVED or
                   k.startswith(('target','label_')) or k not in frame for k in keys)):
        raise ValueError('特征为空、重复、缺失或含目标、元数据')
    names = sorted(keys)
    a = frame[names].reset_index(drop=True).apply(pd.to_numeric, errors='raise').astype(float)
    values = a.to_numpy()
    if np.isinf(values).any():
        raise ValueError('请先处理无穷值，不可当成一般缺失')
    mask = np.isfinite(values).astype(np.int64)
    counts = mask.sum(axis=0)
    cover = counts / len(a)
    unique = a.nunique().to_numpy()
    quality = np.select([counts == 0, unique == 1, counts < min_pairs, cover < min_coverage],
                        ['empty','constant','insufficient','low_coverage'], default='ok')
    joint = mask.T @ mask
    union = counts[:,None] + counts[None,:] - joint
    overlap = np.divide(joint, union, out=np.zeros_like(union,dtype=float), where=union>0)
    pear = a.corr(method='pearson', min_periods=3).to_numpy().clip(-1, 1)
    rank = a.corr(method='spearman', min_periods=3).to_numpy().clip(-1, 1)
    local = _group_rank(frame, a, mode)
    scoped = local.corr(min_periods=min_pairs).to_numpy().clip(-1, 1)
    lm = local.notna().to_numpy(dtype=np.int64)
    count_local = lm.T @ lm
    score = np.fmax(np.abs(pear),np.abs(rank))
    # Clip floating round-off near a perfect absolute correlation.
    score[np.abs(score-1.) < 1e-12] = 1.
    ok = quality == 'ok'
    candidate = (ok[:,None] & ok[None,:] & (joint>=min_pairs) &
                 (overlap>=MIN_OVERLAP) & (score>=rho))
    reps = _cluster(np.where(candidate,score,-1.), names, counts)
    profile = pd.DataFrame(dict(key=names, valid=counts, coverage=cover, unique=unique,
                                quality=quality, cluster=['group:'+s for s in reps],
                                representative=reps, formula_notes=_notes(names)))
    profile['cluster_size'] = profile.groupby('cluster').key.transform('size')
    rows = []
    for i, j in zip(*np.triu_indices(len(names),1)):
        same = reps[i] == reps[j]
        if not (ok[i] and ok[j]):
            note = 'quality'
        elif joint[i,j] < min_pairs:
            note = 'few_pairs'
        elif overlap[i,j] < MIN_OVERLAP:
            note = 'different_support'
        elif not np.isfinite(score[i,j]):
            note = 'undefined'
        elif not candidate[i,j]:
            note = 'below_cutoff'
        else:
            note = 'same_cluster' if same else 'complete_link_split'
        relation = _pair_relation(values[:,i], values[:,j], pear[i,j], rank[i,j],
                                  overlap[i,j] == 1, rho)
        rows.append((names[i],names[j],joint[i,j],pear[i,j],rank[i,j],overlap[i,j],
                     count_local[i,j], scoped[i,j], relation, candidate[i,j], same, note))
    return profile, pd.DataFrame(rows,columns=_PAIR_COLUMNS)
