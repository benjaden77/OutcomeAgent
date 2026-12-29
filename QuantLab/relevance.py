"""Univariate diagnostics on an already purged *training* fold. Never fit on a final test.

MF: compute pairwise-complete Spearman Rank IC inside each synchronous (ts,
available_at) slice, then average valid slices per ts. Average those ts equally.
HF: compute Spearman on the ordinal target (down=0, flat=1, up=2) within each
symbol/session/local-day/time-block, then average valid group ICs per block.
The extra movement indicator diagnostic is descriptive only.

Time blocks are consecutive non-overlapping groups of 'block' distinct market
timestamps. Every instrument shares that grid. HF restarts the grid each local
day (TW and US exchange zones; UTC for other market codes). Keep incomplete
tails in the description and bootstrap, but require >=8 complete blocks with
valid scores. n_eff counts such blocks; it is NOT an independence guarantee.
Fixed-block bootstrap samples blocks jointly across columns, gives a percentile
95% interval and an approximate centered, two-sided zero-effect test. The BY
adjustment includes all declared keys in this invocation. Missing or unreliable
tests contribute p=1, never evidence for the null. Varying horizons or universes
requires a joint family defined upstream. No automatic deletion or trading.
"""
import numpy as np
import pandas as pd

_BASE = ['market', 'symbol', 'session', 'ts', 'available_at', 'target']
_RESERVED = set(_BASE + ['label_end', 'outcome_at', 'prediction', 'model', 'fold',
                        'p_down', 'p_flat', 'p_up'])


def adjust_by(values):
    """Benjamini-Yekutieli adjusted p for one predeclared family, including NAs."""
    p = np.asarray(values, dtype=float)
    if p.ndim != 1 or np.isinf(p).any() or np.any((p < 0) | (p > 1)):
        raise ValueError('p 应为 [0,1] 或未估计')
    p = np.where(np.isnan(p), 1., p)
    order = np.argsort(p, kind='stable')
    ranks = np.arange(1, len(p) + 1, dtype=float)
    raw = p[order] * len(p) * (1. / ranks).sum() / ranks
    q = np.empty_like(p)
    q[order] = np.minimum(1., np.minimum.accumulate(raw[::-1])[::-1])
    return q


def _ratio(a, b):
    return np.divide(a, b, out=np.full_like(a, np.nan, dtype=float), where=b > 0)


def _mean_by(values, index, n):
    ok = np.isfinite(values)
    return _ratio(np.bincount(index[ok], weights=values[ok], minlength=n),
                  np.bincount(index[ok], minlength=n))


def _rank_ic(x, y, group, ng, minimum, hf):
    valid = np.isfinite(x) & np.isfinite(y)
    g = group[valid]
    count = np.bincount(g, minlength=ng)
    data = dict(x=x[valid], y=y[valid])
    if hf:
        data['move'] = (y[valid] != 1).astype(float)
    ranks = pd.DataFrame(data).groupby(g, sort=False).rank(method='average').to_numpy()
    ranks -= (1. + count[g, None]) / 2.
    v = ranks[:, 0]
    xx = np.bincount(g, weights=v*v, minlength=ng)
    def corr(w):
        den = np.sqrt(xx*np.bincount(g, weights=w*w, minlength=ng))
        den[count < minimum] = 0.
        return _ratio(np.bincount(g, weights=v*w, minlength=ng), den).clip(-1., 1.)
    return corr(ranks[:, 1]), corr(ranks[:, 2]) if hf else None


def _bootstrap(totals, counts, draws, seed):
    """Paired, time-block weighted means. Batch to bound the draw matrix."""
    n, k = totals.shape
    rng = np.random.default_rng(seed)
    samples = np.full((draws, k), np.nan)
    width = max(1, min(500, 1000000 // n))
    p = np.full(n, 1./n)
    for start in range(0, draws, width):
        m = min(width, draws-start)
        weights = rng.multinomial(n, p, size=m).astype(float)
        samples[start:start+m] = _ratio(weights @ totals, weights @ counts)
    return samples


def _validate(frame, keys, hf):
    if (not keys or len(keys) != len(set(keys)) or set(keys) & _RESERVED or
            any(k.startswith(('target', 'label_')) for k in keys)):
        raise ValueError('特征键不能为空、重复或含标签及元数据')
    if not frame.columns.is_unique or not set(_BASE+keys).issubset(frame.columns):
        raise ValueError('列缺失或列名重复')
    d = frame[_BASE+keys].copy()
    if d.empty or d[_BASE[:-1]].isna().any().any() or d.market.nunique() != 1:
        raise ValueError('仅支持非空、单市场且主键完整的训练折')
    for k in ['ts', 'available_at']:
        if not isinstance(d[k].dtype, pd.DatetimeTZDtype):
            raise ValueError('ts 与 available_at 须含时区')
        d[k] = d[k].dt.tz_convert('UTC')
    if (d.ts > d.available_at).any() or d.duplicated(['symbol', 'ts']).any():
        raise ValueError('观测早于事件或同一证券时点重复')
    d = d.sort_values(['ts', 'available_at', 'symbol'], kind='stable').reset_index(drop=True)
    vals = d[keys+['target']].to_numpy(dtype=float, na_value=np.nan)
    y = vals[:, -1]
    if np.isinf(vals).any() or (hf and not np.isin(y[np.isfinite(y)], [0, 1, 2]).all()):
        raise ValueError('特征或标签有无穷值，或高频标签不属于下平上三类')
    return d, vals[:, :-1], y


def evaluate(frame, keys, mode, block, draws, seed, min_cross=5):
    """Return a row per supplied feature. Only status='ok' has an estimated p.

    block counts distinct timestamps, not rows. Predeclare block by dependence
    and overlapping label length. HF groups with <5 observations are excluded.
    n_units counts MF timestamps or HF blocks with valid primary scores. icir
    is unannualized mean / sample SD across those units. positive_share includes
    zero correlations in the denominator. A negative association can be useful.
    """
    keys = list(keys)
    if mode not in ('hf', 'mf'):
        raise ValueError('mode 只接受 hf 或 mf')
    hf = mode == 'hf'
    for k, v, low in [('block', block, 1), ('draws', draws, 1),
                      ('seed', seed, 0), ('min_cross', min_cross, 3)]:
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < low:
            raise ValueError(f'{k} 须为不小于 {low} 的整数')
    d, X, y = _validate(frame, keys, hf)
    clock, stamps = pd.factorize(d.ts, sort=False)
    n = len(stamps)
    if hf:
        zone = {'TW':'Asia/Taipei', 'US':'America/New_York'}.get(d.market.iat[0], 'UTC')
        days = stamps.tz_convert(zone).normalize().asi8
        new_day = np.r_[True, days[1:] != days[:-1]]
        ix = np.arange(n)
        local_ix = ix - np.maximum.accumulate(np.where(new_day, ix, 0))
        block_id = np.cumsum(local_ix % block == 0) - 1
        grouping = [block_id[clock], 'symbol', 'session']
    else:
        block_id = np.arange(n) // block
        grouping = ['ts', 'available_at']
    blocks = np.bincount(block_id)
    b = len(blocks)
    group = d.groupby(grouping, sort=False, observed=True).ngroup().to_numpy()
    first = np.flatnonzero(~pd.Series(group).duplicated().to_numpy())
    gid = (block_id[clock] if hf else clock)[first]
    unit_block = np.arange(b) if hf else block_id
    counts = np.zeros((b, len(keys)))
    totals = np.zeros_like(counts)
    records = []
    for j, key in enumerate(keys):
        x = X[:,j]
        ok = np.isfinite(x) & np.isfinite(y)
        ic, aux = _rank_ic(x, y, group, len(gid), 5 if hf else min_cross, hf)
        unit = _mean_by(ic, gid, len(unit_block))
        valid = np.isfinite(unit)
        scores = unit[valid]
        counts[:, j] = np.bincount(unit_block[valid], minlength=b)
        totals[:, j] = np.bincount(unit_block[valid], weights=scores, minlength=b)
        n_eff = int(((blocks == block) & (counts[:, j] > 0)).sum())
        effect = float(scores.mean()) if scores.size else np.nan
        std = float(scores.std(ddof=1)) if scores.size >= 2 else np.nan
        move = np.nan
        if hf and np.isfinite(aux).any():
            move = float(np.nanmean(_mean_by(aux, gid, b)))
        status = 'ok'
        if not ok.any(): status = 'no_pairs'
        elif np.ptp(x[ok]) == 0: status = 'constant'
        elif not scores.size: status = 'no_valid_groups'
        elif n_eff < 8: status = 'insufficient_blocks'
        elif std < 1e-12: status = 'degenerate'
        elif draws < 199: status = 'few_draws'
        records.append(dict(key=key, effect=effect, ci_lo=np.nan, ci_hi=np.nan,
                            p=1., n_eff=n_eff, status=status,
                            n_pairs=int(ok.sum()), n_units=len(scores),
                            icir=effect/std if std >= 1e-12 else np.nan,
                            positive_share=float((scores>0).mean()) if scores.size else np.nan,
                            move_effect=move, valid_draws=0))
    selected = [j for j, r in enumerate(records) if r['status']=='ok']
    if selected:
        sim = _bootstrap(totals[:, selected], counts[:, selected], draws, seed)
        for j, samples in zip(selected, sim.T):
            rec = records[j]
            samples = samples[np.isfinite(samples)]
            rec['valid_draws'] = len(samples)
            if len(samples) < .95*draws:
                rec['status'] = 'unstable_bootstrap'
                continue
            if np.ptp(samples) < 1e-12:
                rec['status'] = 'degenerate'
                continue
            rec['ci_lo'], rec['ci_hi'] = np.quantile(samples, [.025, .975])
            delta = np.abs(samples - rec['effect'])
            exceed = (delta >= abs(rec['effect']) - 1e-14).sum()
            rec['p'] = float((1+exceed)/(1+len(samples)))
    out = pd.DataFrame(records)
    out['q'] = adjust_by(out.p)
    return out
