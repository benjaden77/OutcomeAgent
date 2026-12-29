"""One purged fold, fixed sample, model-specific attribution. No market access.

Positive drop_gain is loss(-feature, refitted) - loss(full); positive perm_gain
is loss(fixed full model, permuted) - loss(full). Loss = MAE for MF, natural
log loss for HF. Average by symbol within event time, then by event time.
MF rank_gain compares full and reduced Rank IC on the same defined cross
sections. These nonadditive diagnostics are not SHAP or causal effects.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
import learn


def explain_linear(fitted, values, keys, mode):
    """Return additive terms in target units (MF) or centered class logits (HF).

    Supply a fitted QuantLab linear pipeline and its ordered training keys.
    Baseline = prediction at mean imputed training covariates. This is a
    model decomposition, not a gain in forecast skill and not conditional SHAP.
    """
    keys=list(keys)
    if (not keys or len(keys)!=len(set(keys)) or
            set(keys).intersection(learn.META+['outcome_at','baseline','sum','class_id','index'])):
        raise ValueError("请提供无重复的纯特征名")
    if mode not in ('mf','hf'):raise ValueError("任务必须是 mf 或 hf")
    if isinstance(values,pd.DataFrame):
        values=values[keys].to_numpy(dtype=float,na_value=np.nan)
    z=fitted[:-1].transform(values)
    end=fitted[-1]
    coef=np.atleast_2d(end.coef_)
    intercept=np.atleast_1d(end.intercept_)
    if coef.shape!=(3 if mode=='hf' else 1,len(keys)):
        raise ValueError("需要完整的线性回归或三类逻辑回归及原始列顺序")
    frames=[]
    for idx,weights in enumerate(coef):
        df=pd.DataFrame(z*weights,columns=keys)
        df['index']=np.arange(len(z))
        df['class_id']=int(end.classes_[idx]) if mode=='hf' else -1
        df['baseline']=intercept[idx]
        df['sum']=intercept[idx]+df[keys].sum(axis=1)
        frames.append(df)
    return pd.concat(frames,ignore_index=True)


def _mappings(frame, mode, block, repeats, seed):
    """Common random numbers across predictors. A group moves as one.

    The HF unit is a complete consecutive block of observed rows. The caller
    must split gaps into distinct sessions upstream. Short tails and groups
    without a second block (MF: second symbol) do not enter permuted loss.
    """
    names = ["market", "ts", "available_at"] if mode == "mf" else ["market", "symbol", "session"]
    step = 1 if mode == "mf" else block
    support = np.zeros(len(frame), bool)
    draws = np.tile(np.arange(len(frame)), (repeats, 1))
    rng = np.random.default_rng(seed)
    for rows in frame.groupby(names, sort=False).indices.values():
        size = len(rows) // step
        if size < 2:
            continue
        rows = rows[:size * step]
        support[rows] = True
        blocks = rows.reshape(size, step)
        for j in range(repeats):
            draws[j, rows] = blocks[rng.permutation(size)].ravel()
    return support, draws


def _loss(y, pred, mode):
    if not np.isfinite(pred).all():
        raise ValueError("模型输出非有限数")
    if mode == "mf":
        return np.abs(y - pred)
    p = pred[np.arange(len(pred)), y.astype(int)]
    return -np.log(np.maximum(1e-15, p))


def _forecast(pipe, X, mode):
    if mode == "mf":
        return pipe.predict(X)
    probs = np.zeros((len(X), 3))
    probs[:, pipe.classes_.astype(int)] = pipe.predict_proba(X)
    return probs


def _by_time(values, time_ids, n):
    ok = np.isfinite(values)
    totals = np.bincount(time_ids[ok], weights=values[ok], minlength=n)
    counts = np.bincount(time_ids[ok], minlength=n)
    return np.divide(totals, counts, out=np.full(n, np.nan), where=counts > 0)


def _mean(v):
    finite = np.isfinite(v)
    return v[finite].mean() if finite.any() else np.nan


def _rank_ic(y, pred, time_ids, valid):
    # Only complete synchronous evaluation sections with at least three names.
    ranks = pd.DataFrame({"y": y, "p": pred}).groupby(time_ids).rank(method="average")
    n = len(valid)
    center = (np.bincount(time_ids) + 1.) / 2
    a, b = (ranks[k].to_numpy() - center[time_ids] for k in ["y", "p"])
    product = np.bincount(time_ids, weights=a*b)
    den = np.sqrt(np.bincount(time_ids, weights=a*a) * np.bincount(time_ids, weights=b*b))
    return np.divide(product, den, out=np.full(n, np.nan), where=valid & (den > 0))


def _check_times(train, test):
    for d in (train, test):
        # learn._prepare validates the three required timezone-aware clocks,
        # label classes, observation order, duplicate rows and feature names.
        if "outcome_at" in d:
            if not isinstance(d.outcome_at.dtype, pd.DatetimeTZDtype):
                raise ValueError("outcome_at 需要时区")
            ok = d.target.notna() & d.label_end.notna()
            if (ok & (d.outcome_at.isna() | (d.outcome_at <= d.available_at)
                      | (d.outcome_at > d.label_end))).any():
                raise ValueError("目标发生时刻须晚于决策且不晚于标签可用时刻")
        seg = d.sort_values(["symbol", "ts"], kind="stable")
        if (seg.groupby("symbol", sort=False).available_at.diff() < pd.Timedelta(0)).any():
            raise ValueError("同一股票的可用时间逆序，须先重建可见历史")
        starts = seg.loc[seg.symbol.ne(seg.symbol.shift()) | seg.session.ne(seg.session.shift())]
        if starts.duplicated(["symbol", "session"]).any():
            raise ValueError("连续交易段标识重复，请先分段")
    if pd.concat([train.market, test.market]).nunique() != 1:
        raise ValueError("一次仅比较一个市场")
    first = test.available_at.min()
    if (train.available_at.max() >= first or train.label_end.max() >= first
            or train.ts.isin(test.ts).any()):
        raise ValueError("折边界重叠。训练标签必须严格早于首个验证决策，不拆分同一事件时点")


def compare(train, test, keys, mode, model="linear", groups=None, block=5, repeats=5, seed=42):
    """Single-feature and extra group effects. Pass pre-purged historical train and later test.

    groups is a mapping from unique group names to key lists. An empty
    complement predicts the training mean/class prior. Point estimates are
    paired at each timestamp; no permutation support is reported as NaN.
    """
    if model not in ("linear", "hist", "extra"):
        raise ValueError("模型仅支持 linear、hist、extra")
    if any(isinstance(k, bool) or not isinstance(k, (int, np.integer)) or k < 1
           for k in (block, repeats)):
        raise ValueError("block 和 repeats 需要正整数")
    if isinstance(keys, str):
        raise ValueError("keys 须为列名列表")
    keys = list(keys)
    if not all(isinstance(k, str) and k for k in keys):
        raise ValueError("列名必须为非空字符串")
    groups = {} if groups is None else groups
    if not isinstance(groups, dict):
        raise ValueError("groups 须为分组字典")
    specs = [(k, "single", [k]) for k in keys]
    for name, members in groups.items():
        if (not isinstance(name, str) or not name or name in keys
                or not isinstance(members, (list, tuple)) or not members
                or len(set(members)) != len(members) or set(members) - set(keys)):
            raise ValueError("组名与列名不可冲突，成员应互异且在白名单中")
        specs.append((name, "group", list(members)))
    tr, X, _ = learn._prepare(train, keys, mode)
    te, Z, _ = learn._prepare(test, keys, mode)
    _check_times(train, test)
    y, target = tr.target.to_numpy(), te.target.to_numpy()
    ids, times = pd.factorize(te.ts, sort=True)
    n = len(times)
    reason = None
    if not len(tr) or not len(te):
        reason = "empty_fold"
    elif mode == "hf" and set(y) != {0., 1., 2.}:
        reason = "missing_train_class"
    elif mode == "mf" and np.ptp(y) == 0:
        reason = "constant_train_target"
    scores, paired = [], []
    abs_terms={}
    prior_loss=np.nan
    missing = np.full(n, np.nan)

    def store(name, kind, state, perm_state, full=missing, gain=missing,
              perm=missing, rank=missing, perm_n=0, reference="refit"):
        scores.append(dict(key=name, kind=kind, status=state, perm_status=perm_state,
                           model=model, reference=reference, train_n=len(tr), test_n=len(te), prior_loss=prior_loss,
                           mean_abs_term=abs_terms.get(name,np.nan),
                           n_times=n, perm_n=perm_n, rank_n=int(np.isfinite(rank).sum()),
                           full_loss=_mean(full), drop_gain=_mean(gain), perm_gain=_mean(perm),
                           rank_gain=_mean(rank)))
        paired.append(pd.DataFrame(dict(key=name, kind=kind, ts=times, full_loss=full,
                                        drop_gain=gain, perm_gain=perm, rank_gain=rank)))

    if reason:
        for name, kind, _ in specs:
            store(name, kind, reason, "not_estimated")
        return pd.DataFrame(scores), pd.concat(paired, ignore_index=True)

    # Keep eligible samples fixed across every ablation. Unsupported training
    # columns cannot be fitted from the holdout, even if later populated.
    active = np.isfinite(X).any(axis=0)
    columns = {k: i for i, k in enumerate(np.array(keys)[active])}
    X, Z = X[:, active], Z[:, active]
    support, draws = _mappings(te, mode, block, repeats, seed)
    rankable = ((np.bincount(ids) >= 3) &
                (te.available_at.groupby(ids).nunique().to_numpy() == 1))
    with threadpool_limits(limits=1):
        pipe = learn._predict(model, mode, X, y, Z, return_model=True)
        pred = _forecast(pipe, Z, mode)
        prior=learn._predict('naive',mode,X,y,Z)
        prior_loss=_mean(_by_time(_loss(target,prior,mode),ids,n))
        if model=='linear':
            z=pipe[:-1].transform(Z)
            weights=np.atleast_2d(pipe[-1].coef_)
            for key,col in columns.items():
                abs_terms[key]=float(np.abs(z[:,col]).mean()*np.abs(weights[:,col]).mean())
        row_loss = _loss(target, pred, mode)
        full = _by_time(row_loss, ids, n)
        if mode == "mf":
            full_ic = _rank_ic(target, pred, ids, rankable)
        work = Z.copy()
        for name, kind, members in specs:
            if any(k not in columns for k in members):
                store(name, kind, "unavailable_in_train", "not_estimated", full)
                continue
            removed = [columns[k] for k in members]
            if not np.isfinite(Z[:, removed]).any():
                store(name, kind, "unavailable_in_test", "not_estimated", full)
                continue
            keep = np.ones(X.shape[1], bool)
            keep[removed] = False
            ref = model if keep.any() else "naive"
            reduced = learn._predict(ref, mode, X[:,keep], y, Z[:,keep])
            gain = _by_time(_loss(target, reduced, mode) - row_loss, ids, n)
            rank = full_ic - _rank_ic(target, reduced, ids, rankable) if mode == "mf" else missing

            perm = missing
            perm_state = "no_exchangeable_rows"
            if support.any():
                original = Z[:, removed]
                changed = False
                difference = np.zeros(len(te))
                for src in draws:
                    shuffled = original[src]
                    if np.array_equal(original, shuffled, equal_nan=True):
                        continue  # identity draws contribute zero, not a refit
                    changed = True
                    work[:, removed] = shuffled
                    difference += _loss(target, _forecast(pipe, work, mode), mode) - row_loss
                work[:, removed] = original
                if changed:
                    difference[~support] = np.nan
                    perm = _by_time(difference / repeats, ids, n)
                    perm_state = "ok"
                else:
                    perm_state = "no_value_change"
            store(name, kind, "ok", perm_state, full, gain, perm, rank,
                  int(support.sum()), "refit" if keep.any() else "prior")
    return pd.DataFrame(scores), pd.concat(paired, ignore_index=True)
