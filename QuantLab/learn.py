"""Purged expanding-window prediction benchmarks. No portfolio or trade simulation.

run(df, features, 'mf' or 'hf', models=['naive','linear','hist','extra'], folds=3).
Pass only numeric, point-in-time predictors. Input labels and clocks are supplied
by the caller. Never treat these development folds as an untouched final test.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MODELS = ("naive", "linear", "hist", "extra")
META = ["market", "symbol", "session", "ts", "available_at", "label_end", "target"]
PROBS = ["p_down", "p_flat", "p_up"]
SEED = 42


def _prepare(df, features, mode):
    if mode not in ("hf", "mf"):
        raise ValueError("mode 应为 hf 或 mf")
    if not features or len(features) != len(set(features)) or set(features).intersection(META+["outcome_at","prediction","fold","model"]+PROBS):
        raise ValueError("请显式指定不重复的特征名，禁止使用标签和元数据")
    missing = set(META + features).difference(df.columns)
    if missing or not df.columns.is_unique:
        raise ValueError("输入列重复或缺失 " + str(sorted(missing)))
    frame = df[META].copy()
    for key in ("ts", "available_at", "label_end"):
        if not isinstance(frame[key].dtype, pd.DatetimeTZDtype):
            raise ValueError(f"{key} 需要含时区的时间戳")
        frame[key] = frame[key].dt.tz_convert("UTC")
    if frame[META[:5]].isna().any().any() or (frame.available_at < frame.ts).any():
        raise ValueError("主键、时点缺失或观测早于事件发生")
    if frame.duplicated(["market", "symbol", "ts"]).any():
        raise ValueError("同一市场、股票及时间的记录重复")
    y = pd.to_numeric(frame.target, errors="raise").to_numpy(dtype=float, na_value=np.nan)
    if np.isinf(y).any() or (mode == "hf" and not np.isin(y[np.isfinite(y)], [0, 1, 2]).all()):
        raise ValueError("目标值无效，高频目标须为 0、1、2 或缺失")
    frame["target"] = y
    X = df[features].to_numpy(dtype=float, na_value=np.nan)
    if np.isinf(X).any():
        raise ValueError("特征包含无穷值，请先修正数值异常")
    # A stale prediction opportunity may have expired before its data arrived.
    labeled = frame.target.notna() & frame.label_end.notna()
    future = labeled & (frame.label_end > frame.available_at)
    usable = future & np.isfinite(X).any(axis=1)
    audit = dict(rows=len(df), missing_label_or_end=int((~labeled).sum()),
                 expired=int((labeled & ~future).sum()),
                 no_features=int((future & ~usable).sum()), eligible=int(usable.sum()))
    frame = frame.reset_index(drop=True).loc[usable.to_numpy()].sort_values(
        ["available_at", "market", "symbol", "ts"], kind="stable")
    X = X[frame.index.to_numpy()]
    return frame.reset_index(drop=True), X, audit


def _predict(name, mode, train, y, test, return_model=False):
    hf = mode == "hf"
    if name == "naive":
        if hf:
            prior = np.bincount(y.astype(int), minlength=3) / len(y)
            return np.tile(prior, (len(test), 1))
        return np.full(len(test), y.mean())
    from sklearn.pipeline import make_pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.ensemble import (ExtraTreesClassifier, ExtraTreesRegressor,
                                  HistGradientBoostingClassifier, HistGradientBoostingRegressor)

    if name == "linear":
        estimator = (LogisticRegression(C=1., max_iter=1500, random_state=SEED)
                     if hf else Ridge(alpha=10.))
        pipe = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), estimator)
    elif name == "hist":
        estimator = HistGradientBoostingClassifier if hf else HistGradientBoostingRegressor
        # Disable random internal validation. Hist can learn missing-value routing.
        pipe = estimator(max_iter=60, max_leaf_nodes=15, learning_rate=.07,
                         l2_regularization=1., early_stopping=False, random_state=SEED)
    else:
        estimator = ExtraTreesClassifier if hf else ExtraTreesRegressor
        pipe = make_pipeline(SimpleImputer(strategy="median"),
                             estimator(n_estimators=64, min_samples_leaf=5, max_features=.7,
                                       random_state=SEED, n_jobs=1))
    pipe.fit(train, y)
    if return_model:
        return pipe
    if not hf:
        return pipe.predict(test)
    probs = np.zeros((len(test), 3))
    probs[:, pipe.classes_.astype(int)] = pipe.predict_proba(test)
    return probs


def _ranks(rows, universe):
    # Skip incomplete cross sections and ties across the entire group.
    keys = ["market", "ts"]
    v = rows[keys + ["target", "prediction"]].copy()
    grouped = v.groupby(keys, sort=False)
    size = grouped.size()
    ranks = grouped[["target", "prediction"]].rank(method="average")
    centered = ranks.sub(grouped["target"].transform("size").add(1).div(2), axis=0)
    v["xy"] = centered.target * centered.prediction
    v["xx"] = centered.target ** 2
    v["yy"] = centered.prediction ** 2
    sums = v.groupby(keys, sort=False)[["xy", "xx", "yy"]].sum()
    ok = ((size >= 3) & (size == universe.reindex(size.index))
          & (sums.xx > 0) & (sums.yy > 0))
    valid = sums.loc[ok]
    ics = valid.xy / np.sqrt(valid.xx * valid.yy)
    return dict(rank_ic=float(ics.mean()) if len(ics) else None,
                rank_ic_groups=len(ics), rank_ic_skipped=len(size)-len(ics))


def _metrics(rows, mode, universe):
    if rows.empty:
        return dict(n=0, status="no_predictions")
    y, pred = rows.target.to_numpy(), rows.prediction.to_numpy()
    if mode == "mf":
        diff = y - pred
        return dict(n=len(y), mae=float(np.abs(diff).mean()),
                    rmse=float(np.sqrt((diff ** 2).mean())), **_ranks(rows, universe))
    y = y.astype(int)
    p = rows[PROBS].to_numpy()
    recall = [float((pred[y == c] == c).mean()) if (y == c).any() else None
              for c in range(3)]
    return dict(n=len(y), accuracy=float((pred == y).mean()),
                balanced_accuracy=float(np.mean([r for r in recall if r is not None])),
                recall_down_flat_up=recall,
                log_loss=float(-np.log(np.maximum(p[np.arange(len(y)), y], 1e-15)).mean()),
                brier=float(((p - np.eye(3)[y]) ** 2).sum(axis=1).mean()))


def run(df, features, mode, models=None, folds=3):
    """Return JSON-safe diagnostics and a long DataFrame of held-out predictions."""
    from threadpoolctl import threadpool_limits
    from sklearn import __version__ as sklearn_version
    import json

    if isinstance(models, str):
        models = [models]
    models = list(MODELS if models is None else models)
    if not models or len(set(models)) != len(models) or set(models).difference(MODELS):
        raise ValueError("models 可选 " + ", ".join(MODELS) + "，不可重复")
    if isinstance(folds, bool) or not isinstance(folds, int) or folds < 1:
        raise ValueError("folds 必须为正整数")
    features = list(features)
    frame, X, audit = _prepare(df, features, mode)
    times = frame.available_at.drop_duplicates().reset_index(drop=True)
    if len(times) < folds + 1:
        raise ValueError("有效样本的独立可用时点不足，请补数据或减少折数")
    periods = np.array_split(np.arange(len(times)), folds + 1)
    universe = frame.groupby(["market", "ts"], sort=False).size() if mode == "mf" else None
    results, predictions = [], []
    hf = mode == "hf"
    for number, block in enumerate(periods[1:], start=1):
        start, end = times.iloc[block[0]], times.iloc[block[-1]]
        left = frame.available_at < start
        train = left & (frame.label_end < start)
        valid = frame.available_at.between(start, end)
        tr = np.flatnonzero(train)
        cols = np.isfinite(X[tr]).any(axis=0)
        te = np.flatnonzero(valid)
        te = te[np.isfinite(X[np.ix_(te, cols)]).any(axis=1)]
        yy = frame.target.to_numpy()[tr]
        labels = np.unique(yy).astype(int).tolist() if hf else []
        record = dict(fold=number, train_n=len(tr), purged_n=int(left.sum())-len(tr),
                      train_start=frame.available_at[train].min().isoformat() if len(tr) else None,
                      train_end=frame.available_at[train].max().isoformat() if len(tr) else None,
                      train_max_label_end=frame.label_end[train].max().isoformat() if len(tr) else None,
                      test_start=start.isoformat(), test_end=end.isoformat(),
                      test_rows=int(valid.sum()), test_n=len(te), feature_n=int(cols.sum()),
                      unused_features=[key for key, keep in zip(features, cols) if not keep],
                      metrics={})
        if hf:
            record["train_classes"] = labels
            record["test_classes"] = np.unique(frame.target.to_numpy()[te]).astype(int).tolist()
        results.append(record)
        if not len(tr) or not len(te):
            record["status"] = "no_train_after_purge" if not len(tr) else "no_supported_features"
            continue
        trainX, testX = X[np.ix_(tr, cols)], X[np.ix_(te, cols)]
        for name in models:
            if hf and len(labels) < 2 and name != "naive":
                record["metrics"][name] = dict(n=0, status="single_train_class")
                continue
            with threadpool_limits(limits=1):
                pred = _predict(name, mode, trainX, yy, testX)
            if not np.isfinite(pred).all():
                raise ValueError("模型输出异常，请检查数据尺度")
            out = frame.iloc[te].copy()
            out["model"], out["fold"] = name, number
            if hf:
                out[PROBS] = pred
                out["prediction"] = pred.argmax(axis=1)
            else:
                out["prediction"] = pred
            record["metrics"][name] = _metrics(out, mode, universe)
            predictions.append(out)
    columns = META + ["model", "fold", "prediction"] + (PROBS if hf else [])
    pred = (pd.concat(predictions, ignore_index=True)[columns] if predictions
            else pd.DataFrame(columns=columns))
    summary = {name: _metrics(pred[pred.model == name], mode, universe) for name in models}
    report = dict(mode=mode, feature_n=len(features), features=features, models=models,
                  seed=SEED, sklearn_version=sklearn_version, audit=audit, folds=results,
                  summary=summary, status="predicted" if len(pred) else "no_predictions",
                  notes=[
                      "按独立 available_at 等分为初训段及后续验证段。各折只用标签结束早于验证起点的历史。各模型样本数不同时勿直接比较。",
                      "仅评估预测。未建模订单、排队、成交和成本，无法得出交易收益。选参后须另留未触碰的最终测试期。",
                      ("顺序为下、平、上。平衡准确率仅对出现的真值类别平均召回率。三分类 Brier 按类别平方误差求和再取均值。对数损失概率下限 1e-15。"
                       if hf else "误差为小数收益率单位。RankIC 为同市场、同 ts 上全部合格股票的平均秩相关系数，各时点等权。跳过少于三只、缺行或秩无变化的组。异步到达时只作事后诊断。")
                  ])
    json.dumps(report, allow_nan=False)
    return report, pred
