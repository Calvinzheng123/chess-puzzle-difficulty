"""Matched difficulty experiment and native XGBoost TreeSHAP diagnostics."""

import argparse
import json
import shutil
import sqlite3
import time
import hashlib
from pathlib import Path
from contextlib import nullcontext, ExitStack
from unittest.mock import patch
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
import xgboost as xgb
from src.catalog import load_catalog
from src.features import STRUCTURAL_FEATURE_NAMES
from src.engine_features import stockfish
from src.user_features import describe, replay
from src.stage1_banded import train_stage1_banded_models
from src.stage2_stacking import train_stage2_stacking
from src.stage3_calibration import fit_and_apply_stage3
from src.data import split_train_cal_test, assign_elo_band, ELO_BAND_NAMES
from src.solve_model import load, chronological

OUT = Path("reports/dev")


def explain(est, X, values, name):
    booster = est.get_booster()
    data = xgb.DMatrix(X, feature_names=booster.feature_names)
    shap = booster.predict(data, pred_contribs=True)
    np.testing.assert_allclose(
        shap.sum(axis=1),
        booster.predict(data, output_margin=True),
        rtol=0.001,
        atol=0.005,
    )
    scores = np.abs(shap[:, :-1]).mean(axis=0)
    order = np.argsort(-scores)
    rank = {values.columns[j]: float(scores[j]) for j in order}
    fig, axes = plt.subplots(1, 3, figsize=(14, 5), layout="constrained")
    rng = np.random.default_rng(42)
    for i, j in enumerate(order[:12]):
        axes[0].scatter(
            shap[:, j],
            rng.normal(i, 0.1, len(values)),
            c=values.iloc[:, j],
            cmap="coolwarm",
            alpha=0.6,
            s=7,
        )
    axes[0].set_yticks(range(12), list(rank)[:12])
    axes[0].invert_yaxis()
    axes[0].set(title="Blue low → red high", xlabel="SHAP contribution")
    for ax, j in zip(axes[1:], order):
        ax.scatter(values.iloc[:, j], shap[:, j], s=9, c="#177f74", alpha=0.55)
        ax.set(xlabel=values.columns[j], ylabel="SHAP contribution")
    fig.suptitle(
        "Simulated solve • uncalibrated log odds"
        if name == "solve"
        else "Lichess difficulty • rating points"
    )
    fig.savefig(OUT / (name + "-shap.png"), dpi=155)
    plt.close(fig)
    return rank, dict(
        base=float(shap[0, -1]),
        contributions=dict(zip(values.columns, shap[0, :-1].tolist())),
        margin=float(shap[0].sum()),
    )


def stats(y, p, seed):
    sq = (y - p) ** 2
    boot = np.random.default_rng(seed).choice(sq, (500, len(sq))).mean(axis=1) ** 0.5
    return dict(
        n=len(y),
        rmse=float(sq.mean() ** 0.5),
        mae=float(mean_absolute_error(y, p)),
        r2=float(r2_score(y, p)) if len(y) > 1 else None,
        ci=np.quantile(boot, [0.025, 0.975]).tolist(),
    )


def compare(X, y, seed, size):
    tr, cal, te, a, b, c = split_train_cal_test(X, y, seed)
    rows = []
    base = xgb.XGBRegressor(
        n_estimators=500,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        tree_method="hist",
        n_jobs=2,
        random_state=seed,
    )
    start = time.perf_counter()
    base.fit(tr, a)
    fit_time = time.perf_counter() - start
    t = time.perf_counter()
    pred = base.predict(te)
    latency = time.perf_counter() - t

    def add(stage, pred):
        bands = assign_elo_band(c)
        rows.append(
            dict(
                stage=stage,
                features=size,
                seed=seed,
                fit_seconds=fit_time,
                predict_batch_ms=latency * 1000,
                **stats(c, pred, seed),
                bands={
                    name: stats(c[bands == i], pred[bands == i], seed)
                    for i, name in enumerate(ELO_BAND_NAMES)
                    if (bands == i).any()
                },
            )
        )

    add("XGBoost", pred)
    # Time estimator calls separately, including the stack's OOF and calibration batches.
    fit_time = latency = 0

    def timed(fn, method):
        def wrapper(*args, **kw):
            nonlocal fit_time, latency
            start = time.perf_counter()
            res = fn(*args, **kw)
            if method == "fit":
                fit_time += time.perf_counter() - start
            else:
                latency += time.perf_counter() - start
            return res

        return wrapper

    with ExitStack() as stack:
        for cls in (MLPRegressor, Ridge, xgb.XGBRegressor):
            for method in ("fit", "predict"):
                stack.enter_context(
                    patch.object(cls, method, timed(getattr(cls, method), method))
                )
        s = train_stage1_banded_models(tr, a, cal, te, seed=seed)
        m = train_stage2_stacking(
            tr, a, s.oof_preds, cal, s.cal_preds, te, s.test_preds, seed=seed
        )
        add("Stage 2", m.test_blend)
        f = fit_and_apply_stage3(
            tr,
            cal,
            b,
            s.cal_preds,
            m.cal_meta,
            m.cal_blend,
            te,
            c,
            s.test_preds,
            m.test_meta,
            m.test_blend,
            seed=seed,
        )
        add("Stage 3", f.test_preds)
    return rows, base, te


def study(path, seeds, depth):
    OUT.mkdir(parents=True, exist_ok=True)
    cat = load_catalog(path)
    engine = shutil.which("stockfish")
    with (
        stockfish(engine, depth, Path("data/stockfish.sqlite"))
        if engine and depth
        else nullcontext() as sf
    ):
        desc = describe(cat, sf)
        version = sf.name if sf else None
    X = pd.DataFrame.from_dict(desc, orient="index")
    X = X.loc[:, ~X.columns.str.startswith("tag_")]
    y = np.array([cat[i].rating for i in X.index], dtype=float)
    split_ids = {}
    rows = []
    importance = {}
    for seed in seeds:
        parts = split_train_cal_test(pd.DataFrame({"id": X.index}), y, seed)
        split_ids[seed] = [
            hashlib.sha256("\n".join(d.id).encode()).hexdigest() for d in parts[:3]
        ]
        for size in [12, 31, 39] if version else [12, 31]:
            cols = (
                list(STRUCTURAL_FEATURE_NAMES)
                if size == 12
                else [c for c in X if size == 39 or not c.startswith("sf_")]
            )
            assert len(cols) == size
            results, base, te = compare(X[cols], y, seed, size)
            rows.extend(results)
            if seed == seeds[0] and size == 31:
                importance["difficulty"], importance["local_difficulty"] = explain(
                    base, te, te, "difficulty"
                )
            print(seed, size, [round(r["rmse"], 2) for r in results], flush=True)
    (OUT / "difficulty.json").write_text(
        json.dumps(
            dict(
                source=str(path),
                n=len(cat),
                splits=split_ids,
                engine=version,
                depth=depth,
                rows=rows,
            ),
            indent=2,
        )
    )
    bundle = load("artifacts/run/model.joblib")
    solver = bundle["models"]["xgb"]["pipe"]
    with sqlite3.connect("artifacts/dev.sqlite") as db:
        source = load_catalog(Path("artifacts/dev.parquet"))
        sx = pd.DataFrame(
            [x for e, x in replay(db, source, "simulated", describe(source))]
        )
        sx = sx.iloc[chronological(len(sx))[-1]]
        importance["solve"], importance["local_solve"] = explain(
            solver[-1], solver[:-1].transform(sx), sx, "solve"
        )
    (OUT / "shap.json").write_text(json.dumps(importance, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("artifacts/dev.parquet"))
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 73])
    parser.add_argument("--depth", type=int, default=5)
    args = parser.parse_args()
    study(args.catalog, args.seeds, args.depth)
