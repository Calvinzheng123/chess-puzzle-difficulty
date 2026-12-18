"""Chronological classification with disjoint tuning and sigmoid calibration."""

import argparse
import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from contextlib import closing
import joblib
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    roc_auc_score,
    log_loss,
    average_precision_score,
    brier_score_loss,
)
from xgboost import XGBClassifier
from src.catalog import load_catalog
from src.user_features import describe, replay
from src.practice import init_history


def chronological(n, events=None):
    a, b, c = int(0.6 * n), int(0.7 * n), int(0.8 * n)
    bounds = [0, a, b, c, n]
    if events is None:
        return tuple(slice(i, j) for i, j in zip(bounds, bounds[1:]))
    # Purge labels still in flight when the next interval starts.
    return tuple(
        np.array(
            [
                i
                for i in range(lo, hi)
                if hi == n or events.time.iloc[i] < events.shown.iloc[hi]
            ],
            dtype=int,
        )
        for lo, hi in zip(bounds, bounds[1:])
    )


def metrics(y, p):
    p = np.asarray(p)
    y = np.asarray(y)
    bins = np.minimum(9, (10 * p).astype(int))
    curve = [
        dict(
            n=int(sum(bins == i)),
            pred=float(p[bins == i].mean()),
            actual=float(y[bins == i].mean()),
        )
        for i in np.unique(bins)
    ]
    both = len(set(y)) == 2
    return dict(
        n=len(p),
        auc=float(roc_auc_score(y, p)) if both else None,
        pr_auc=float(average_precision_score(y, p)) if both else None,
        log_loss=float(log_loss(y, p, labels=[0, 1])),
        brier=float(brier_score_loss(y, p)),
        ece=sum(x["n"] * abs(x["pred"] - x["actual"]) for x in curve) / len(p),
        curve=curve,
    )


def logits(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def fit(X, y, kind, seed, splits=None):
    train, tune, cal, test = splits or chronological(len(y))
    if any(len(set(y[idx])) < 2 for idx in (train, tune, cal)):
        raise ValueError(
            "Need both outcome classes in training, tuning and calibration"
        )
    trials = []
    for param in [0.05, 1.0] if kind == "logistic" else [2, 5]:
        estimator = (
            LogisticRegression(C=param, max_iter=500)
            if kind == "logistic"
            else XGBClassifier(
                n_estimators=90,
                learning_rate=0.06,
                max_depth=param,
                reg_lambda=3,
                n_jobs=2,
                random_state=seed,
            )
        )
        pipe = make_pipeline(
            SimpleImputer(keep_empty_features=True), StandardScaler(), estimator
        )
        pipe.fit(X.iloc[train], y[train])
        trials.append(
            (
                float(
                    log_loss(y[tune], pipe.predict_proba(X.iloc[tune]), labels=[0, 1])
                ),
                param,
                pipe,
            )
        )
    loss, param, pipe = min(trials, key=lambda row: row[0])

    def raw(idx):
        return pipe.predict_proba(X.iloc[idx])[:, 1]

    calibrator = LogisticRegression(C=10).fit(logits(raw(cal)), y[cal])
    return dict(
        pipe=pipe,
        calibrator=calibrator,
        param=param,
        tune_loss=loss,
        columns=list(X.columns),
    )


def predict(model, X):
    p = model["pipe"].predict_proba(X[model["columns"]])[:, 1]
    return model["calibrator"].predict_proba(logits(p))[:, 1]


def load(path):
    bundle = joblib.load(path)
    if bundle["format"] != 1:
        raise ValueError("Unsupported model schema")
    return bundle


def train(db, catalog, source, out, seed=42, engine=None):
    started = time.perf_counter()
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    desc = describe(catalog, engine)
    rows = list(replay(db, catalog, source, desc))
    if not rows:
        raise ValueError("No events for requested source")
    ev = pd.DataFrame([e for e, x in rows])
    X = pd.DataFrame([x for e, x in rows])
    y = ev.solved.to_numpy()
    tr, tune, cal, te = chronological(len(y), ev)
    digest = hashlib.sha256(
        pd.util.hash_pandas_object(pd.concat([ev, X], axis=1)).values.tobytes()
    ).hexdigest()
    models = {
        name: fit(X, y, name, seed, (tr, tune, cal, te)) for name in ("logistic", "xgb")
    }
    selected = min(models, key=lambda k: models[k]["tune_loss"])

    def elo(delta):
        return 1 / (1 + 10 ** (-delta.iloc[te].to_numpy() / 400))

    probs = {"elo": elo(X.delta), "theme": elo(X.theme_delta)}
    for name, m in models.items():
        probs[name] = predict(m, X.iloc[te])
    test = ev.iloc[te]
    hist = X.iloc[te]
    groups = dict(
        returning=hist.attempts > 0,
        cold_user=hist.attempts == 0,
        cold_puzzle=~test.puzzle.isin(ev.puzzle.iloc[: te[0]]),
        low=hist.attempts < 10,
        medium=(hist.attempts >= 10) & (hist.attempts < 30),
        high=hist.attempts >= 30,
        beginner=hist.elo < 1300,
        intermediate=(hist.elo >= 1300) & (hist.elo < 1700),
        advanced=hist.elo >= 1700,
    )
    report = dict(
        source=source,
        sample=len(y),
        users=ev.player.nunique(),
        seed=seed,
        selected=selected,
        version=f"{source}-{digest[:10]}-{seed}",
        fingerprint=digest,
        created=datetime.now(timezone.utc).isoformat(),
        columns=list(X.columns),
        splits=[len(y[i]) for i in (tr, tune, cal, te)],
        cutoffs=[str(ev.time.iloc[i].max()) for i in (tr, tune, cal, te)],
        config={
            k: dict(
                params={
                    key: val
                    for key, val in m["pipe"][-1].get_params().items()
                    if key != "missing"
                },
                tune_loss=m["tune_loss"],
            )
            for k, m in models.items()
        },
        metrics={k: metrics(y[te], p) for k, p in probs.items()},
        groups={
            g: {k: metrics(y[te][mask], p[mask]) for k, p in probs.items()}
            if mask.any()
            else {}
            for g, mask in groups.items()
        },
    )
    report["seconds"] = time.perf_counter() - started
    bundle = dict(format=1, models=models, report=report)
    joblib.dump(bundle, out / "model.joblib")
    (out / "solve.json").write_text(
        json.dumps(report, indent=2, allow_nan=False, default=str)
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
    ax.plot([0, 1], [0, 1], "--", color="gray")
    for k, m in report["metrics"].items():
        ax.plot(*zip(*[(r["pred"], r["actual"]) for r in m["curve"]]), "o-", label=k)
    ax.set(
        xlabel="Predicted solve probability",
        ylabel="Observed proportion",
        title=f"{source.title()} • chronological test (n={len(test)})",
    )
    ax.legend()
    fig.savefig(out / "reliability.png", dpi=180)
    plt.close(fig)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name, default in dict(
        catalog="artifacts/dev.parquet",
        db="artifacts/dev.sqlite",
        out="artifacts/run",
        source="simulated",
        seed=42,
    ).items():
        parser.add_argument("--" + name, default=default, type=type(default))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as db:
        init_history(db)
        result = train(
            db, load_catalog(Path(args.catalog)), args.source, args.out, args.seed
        )
        print(
            result["splits"],
            result["selected"],
            {k: round(v["log_loss"], 4) for k, v in result["metrics"].items()},
        )
