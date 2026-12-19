"""Temporary synthetic API fixtures. No connection to personal databases."""

import argparse
import json
import resource
import sqlite3
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from contextlib import ExitStack
from collections import defaultdict
import numpy as np
from fastapi.testclient import TestClient
from app import api
from app.game import position
from src import ranking
from src.catalog import load_catalog
from src.retrieval import Index
from src.personalization import Similar


def measure(catalog, size, attempts, games, runs, weighting="fixed"):
    cat = load_catalog(catalog)
    if len(cat) < size or size <= attempts:
        raise ValueError("Supply enough distinct puzzles")
    cat = dict(list(cat.items())[:size])
    times = defaultdict(list)

    def timed(obj, name):
        fn = getattr(obj, name)

        def call(*a, **kw):
            start = time.perf_counter()
            value = fn(*a, **kw)
            times[obj.__name__ + "." + name].append(
                1000 * (time.perf_counter() - start)
            )
            return value

        return patch.object(obj, name, call)

    with TemporaryDirectory() as tmp, ExitStack() as stack:
        path = Path(tmp) / "synthetic-test.sqlite"
        for obj, name in [
            (Index, "__init__"),
            (Index, "candidates"),
            (Similar, "__init__"),
            (Similar, "query"),
            (api, "snapshot"),
            (api, "rank"),
            (ranking, "rerank"),
        ]:
            stack.enter_context(timed(obj, name))
        c = TestClient(api.create_app(path, cat, demo=False, model={}))
        player = "synthetic_benchmark"
        sid = c.post("/sessions", json=dict(player=player)).json()["id"]
        with sqlite3.connect(path) as db:
            for i, (key, p) in enumerate(list(cat.items())[:attempts]):
                api.append_result(db, cat, player, key, bool(i % 2))
            now = api.utc().isoformat()
            for i, p in enumerate(list(cat.values())[:games]):
                b, moves = position(p, 1)
                db.execute(
                    "INSERT INTO history_games(id,player,category,platform,played_at,imported_at) VALUES(?,?,'OTB classical','pgn',?,?)",
                    (i + 1, player, now, now),
                )
                db.execute(
                    "INSERT INTO game_positions(id,game_id,ply,fen,best,loss,analyzed_at,evidence) VALUES(?,?,1,?,?,120,?,?)",
                    (
                        i + 1,
                        i + 1,
                        b.fen(),
                        moves[1],
                        now,
                        json.dumps(dict(time_pressure=False)),
                    ),
                )
                db.execute(
                    "INSERT INTO mistakes VALUES(?,'mistake','missed',?,.85,?)",
                    (i + 1, json.dumps(["fork"]), now),
                )
                db.execute(
                    "INSERT INTO analysis_jobs VALUES(?,'complete',1,1,'test',NULL)",
                    (i + 1,),
                )
        for _ in range(runs + 1):
            start = time.perf_counter()
            response = c.get(
                f"/users/{player}/recommendations",
                params=dict(session=sid, dynamic=True, weighting=weighting),
            )
            response.raise_for_status()
            assert response.json()
            times["http"].append(1000 * (time.perf_counter() - start))
        return dict(
            source="synthetic temporary API fixture",
            size=size,
            attempts=attempts,
            games=games,
            runs=runs,
            weighting=weighting,
            peak_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            / (1048576 if sys.platform == "darwin" else 1024),
            ms={
                k: dict(
                    cold=v[0],
                    warm=np.percentile(v[1:], [50, 95, 99]).tolist()
                    if len(v) > 1
                    else None,
                )
                for k, v in times.items()
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--catalog", type=Path, default=Path("data/lichess_sample_50000.csv")
    )
    for key, n in dict(size=10000, attempts=1000, games=500, runs=30).items():
        p.add_argument("--" + key, type=int, default=n)
    p.add_argument("--weighting", default="fixed")
    p.add_argument("--output", type=Path, required=True)
    args = vars(p.parse_args())
    out = args.pop("output")
    result = measure(**args)
    with out.open("x") as file:
        json.dump(result, file, indent=2)
