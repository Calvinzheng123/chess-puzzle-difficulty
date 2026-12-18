"""Refit reduced classifiers using the same chronological split."""

from pathlib import Path
import sqlite3
import json
import pandas as pd
from src.catalog import load_catalog
from src.user_features import describe, replay
from src.solve_model import fit, predict, metrics, chronological
from src.tactics import TACTICAL_FEATURE_NAMES


def run(db, catalog):
    rows = list(replay(db, catalog, "simulated", describe(catalog)))
    X = pd.DataFrame([x for e, x in rows])
    y = pd.Series([e["solved"] for e, x in rows]).values
    splits = chronological(len(y), pd.DataFrame([e for e, x in rows]))
    te = splits[-1]
    drops = {
        "full": [],
        "theme_skill": ["theme_delta", "theme_elo"],
        "performance": [
            "accuracy",
            "rolling5",
            "rolling10",
            "rolling20",
            "wins",
            "losses",
            "momentum",
            "similar_accuracy",
            "theme_accuracy",
            "weakness",
            "duration",
            "hints",
        ],
        "tactics": list(TACTICAL_FEATURE_NAMES)
        + [c for c in X if c.startswith("tag_")],
        "similarity": ["similarity"],
        "weakness": ["weakness"],
    }
    return {
        name: metrics(
            y[te], predict(fit(X.drop(columns=cols), y, "xgb", 42, splits), X.iloc[te])
        )
        for name, cols in drops.items()
    }


if __name__ == "__main__":
    with sqlite3.connect("artifacts/dev.sqlite") as db:
        data = run(db, load_catalog(Path("artifacts/dev.parquet")))
        Path("reports/dev/ablation.json").write_text(json.dumps(data, indent=2))
        print({k: round(v["log_loss"], 4) for k, v in data.items()})
