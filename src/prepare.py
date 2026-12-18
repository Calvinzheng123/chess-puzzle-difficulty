"""Prepare isolated reproducible datasets without modifying live practice."""

import argparse
import json
import sqlite3
from pathlib import Path
from src.catalog import load_catalog, sample_catalog
from src.practice import init_history
from src.simulate import simulate


def prepare(config, source, action):
    cfg = json.loads(config.read_text())
    folder = Path("artifacts")
    folder.mkdir(exist_ok=True)
    stem = folder / ("dev" if config.stem == "development" else config.stem)
    path = stem.with_suffix(".parquet")
    size = cfg.pop("size")
    if action == "data":
        sample_catalog(source, path, size, cfg["seed"])
        print(path)
        return
    dest = stem.with_suffix(".sqlite")
    if dest.exists():
        raise SystemExit(f"{dest} exists. Reuse it or choose a fresh config name.")
    with sqlite3.connect(dest) as db:
        init_history(db)
        print(simulate(db, load_catalog(path), **cfg))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["data", "simulate"])
    p.add_argument("--config", type=Path, default=Path("configs/development.json"))
    p.add_argument("--csv", type=Path, default=Path("data/lichess_sample_50000.csv"))
    args = p.parse_args()
    prepare(args.config, args.csv, args.action)
