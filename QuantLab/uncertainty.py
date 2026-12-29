"""Indicative intervals for frozen out-of-fold forecasts, without refitting.

python3 uncertainty.py --predictions RUN/predictions.csv --mode mf --block 20 --out ci.json
Blocks count successive observed timestamps. Use only synchronous samples
with complete predictions from the same models on a common ordered grid.
"""
from pathlib import Path
import argparse
import hashlib
import json

import numpy as np
import pandas as pd


def _draw(stats, folds, block, draws, seed):
    # Circular moving blocks avoid giving the first and last rows less weight.
    # Use identical block choices for all aligned models. The final block is
    # shortened when necessary. Sums use prefix differences for memory economy.
    generator = np.random.default_rng(seed)
    total = np.zeros((draws, stats.shape[1]))
    for fold in np.unique(folds):
        a = stats[folds == fold]
        n = len(a)
        if n < 2*block:
            raise ValueError("每折至少需要两个完整时间块")
        extended = np.concatenate([a, a[:block]])
        prefix = np.vstack([np.zeros(a.shape[1]), extended.cumsum(axis=0)])
        left = n
        while left:
            size = min(block, left)
            starts = generator.integers(0, n, size=draws)
            total += prefix[starts+size] - prefix[starts]
            left -= size
    return np.vstack([stats.sum(axis=0), total])


def _interval(v):
    samples = v[1:][np.isfinite(v[1:])]
    result = dict(point=float(v[0]) if np.isfinite(v[0]) else None,
                  lo=None, hi=None, valid_draws=len(samples))
    if len(samples) >= .95*(len(v)-1) and result["point"] is not None:
        result["lo"], result["hi"] = map(float, np.quantile(samples, [.025, .975]))
    return result


def _ic(d):
    g = d.groupby("ts", sort=True)
    centered = g[["prediction", "target"]].rank(method="average").sub(
        (g.target.transform("size")+1)/2, axis=0)
    x, y = centered.prediction, centered.target
    sums = pd.DataFrame(dict(xx=x*x, yy=y*y, xy=x*y)).groupby(d.ts, sort=True).sum()
    den = np.sqrt(sums.xx*sums.yy)
    ic = sums.xy / den.where((g.size() >= 3) & (den > 0))
    return np.column_stack((ic.fillna(0), ic.notna().astype(float)))


def _loss(d):
    p = d[["p_down", "p_flat", "p_up"]].to_numpy(dtype=float)
    if (not np.isfinite(p).all() or (p < 0).any() or (p > 1).any()
            or not np.allclose(p.sum(axis=1), 1, atol=1e-7, rtol=0)
            or not d.target.isin([0, 1, 2]).all() or not d.prediction.isin([0, 1, 2]).all()):
        raise ValueError("无效类别或概率")
    return -np.log(np.maximum(1e-15, p[np.arange(len(d)), d.target.to_numpy(dtype=int)]))


def estimate(frame, mode, block, draws=2000, seed=42):
    if mode not in ("hf", "mf") or block < 1 or draws < 1:
        raise ValueError("请指定 hf 或 mf、正整数块长度与抽样次数")
    keys = ["ts", "symbol", "fold", "target"]
    d = frame.copy()
    if d.empty or d[keys+["model", "market", "prediction"]].isna().any().any():
        raise ValueError("预测表为空或关键列缺失")
    if d.market.nunique() != 1 or not np.isfinite(d[["target","prediction"]].to_numpy()).all():
        raise ValueError("仅接受单一市场的有限预测值")
    d["ts"] = pd.to_datetime(d.ts, utc=True)
    if d.ts.isna().any():
        raise ValueError("无效时间")
    d = d.sort_values(["ts", "symbol"]).reset_index(drop=True)
    if d.duplicated(["model", "ts", "symbol"]).any():
        raise ValueError("存在重复预测")
    by = {k: v.reset_index(drop=True) for k, v in d.groupby("model")}
    base = next(iter(by.values()))
    if any(not v[keys].equals(base[keys]) for v in by.values()):
        raise ValueError("各模型的样本、目标或折次不一致，不能配对")
    timeline = base[["ts", "fold"]].drop_duplicates()
    if timeline.ts.duplicated().any() or not timeline.fold.is_monotonic_increasing:
        raise ValueError("时间与验证折未严格对齐")
    folds = timeline.fold.to_numpy()
    baseline = _loss(by["naive"]) if mode == "hf" and "naive" in by else None
    out = {}
    for model, v in by.items():
        if mode == "mf":
            stats = _ic(v)
            totals = _draw(stats, folds, block, draws, seed)
            with np.errstate(invalid="ignore", divide="ignore"):
                scores = totals[:, 0]/totals[:, 1]
            out[model] = dict(rank_ic=_interval(scores), valid_timestamps=int(totals[0, 1]))
        else:
            loss = _loss(v)
            classes = np.eye(3)[v.target.to_numpy(dtype=int)]
            correct = classes * (v.target == v.prediction).to_numpy()[:, None]
            delta = loss - baseline if baseline is not None else loss
            a = pd.DataFrame(np.column_stack([classes, correct, delta, np.ones(len(v))]))
            stats = a.groupby(v.ts, sort=True).sum().to_numpy()
            totals = _draw(stats, folds, block, draws, seed)
            with np.errstate(invalid="ignore", divide="ignore"):
                scores = (totals[:, 3:6]/totals[:, :3]).mean(axis=1)
            out[model] = dict(balanced_accuracy=_interval(scores))
            if baseline is not None:
                out[model]["delta_log_loss_vs_naive"] = _interval(totals[:, 6]/totals[:, 7])
    return dict(mode=mode, method="fold_stratified_circular_moving_block_percentile",
                coverage=.95, block=block, draws=draws, seed=seed, rows_per_model=len(base),
                fold_timestamps={str(k):int(n) for k, n in timeline.fold.value_counts().sort_index().items()},
                summary=out, notes=[
                    "每个验证折内对连续观测时点做循环块有放回抽样。允许同折首尾衔接，末块按需截短。时点内保留全部股票，模型共用抽样。",
                    "报告 2.5% 与 97.5% 分位。至少 95% 抽样有效才报告区间。块长度单位为连续观测时点，缺口会影响解释。",
                    ("每次重算三类召回率均值，缺类别的抽样无效。对数损失差为模型减去 naive，负值有利。"
                     if mode=="hf" else "同一时点至少三只、两组秩均有变化才计算 Spearman 相关系数，时点等权。"),
                    "固定预测，未重训，未校正多重比较，不涵盖跨日变化、数据选择及成本。区间只用于诊断，不能据此推断盈利。"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--mode", choices=["hf","mf"], required=True)
    parser.add_argument("--block", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    d = pd.read_csv(args.predictions, dtype={"symbol": str}, float_precision="round_trip")
    result = estimate(d, args.mode, args.block)
    result["predictions_sha256"] = hashlib.sha256(args.predictions.read_bytes()).hexdigest()
    payload = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
    with args.out.open("x", encoding="utf-8") as out:
        out.write(payload)


if __name__ == "__main__":
    main()
