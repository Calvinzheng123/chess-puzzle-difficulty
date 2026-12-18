"""Cached Stockfish searches at solver decision points."""

import json
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path

import chess
import chess.engine
import numpy as np


@contextmanager
def stockfish(path: str, depth: int, cache: Path):
    if depth < 1:
        raise ValueError("Engine depth must be positive")
    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS searches (key TEXT PRIMARY KEY, result TEXT)"
        )
        engine = chess.engine.SimpleEngine.popen_uci(path)
        try:
            engine.configure({"Threads": 1, "Hash": 16})
            yield EngineFeatures(engine, depth, db)
        finally:
            db.commit()
            engine.quit()


class EngineFeatures:
    feature_names = (
        "sf_first_eval_cp",
        "sf_first_gap_cp",
        "sf_min_gap_cp",
        "sf_mean_candidates",
        "sf_mean_best_changes",
        "sf_max_stable_depth",
        "sf_solution_match_rate",
        "sf_eval_range_cp",
    )

    def __init__(self, engine, depth, db):
        self.engine = engine
        self.name = engine.id["name"]
        self.depth = depth
        self.db = db
        self.searches = 0

    def analyze(self, board: chess.Board, move: chess.Move):
        key = json.dumps(
            ["v1", self.name, self.depth, board.fen(), move.uci()]
        )
        cached = self.db.execute(
            "SELECT result FROM searches WHERE key=?", (key,)
        ).fetchone()
        if cached:
            return json.loads(cached[0])
        # Use only the current position, so the cache doesn't depend on game history.
        position = board.copy(stack=False)
        leaders = {}
        with self.engine.analysis(
            position, chess.engine.Limit(depth=self.depth), multipv=3, game=object()
        ) as search:
            for info in search:
                if info.get("multipv", 1) == 1 and info.get("pv") and "depth" in info:
                    leaders[info["depth"]] = info["pv"][0]
            scores = [
                line["score"].pov(board.turn).score(mate_score=10000)
                for line in search.multipv
                if "score" in line
            ]
        if not leaders or not scores:
            raise RuntimeError(f"Stockfish returned no usable lines for {board.fen()}")
        ordered = sorted(leaders.items())
        changes = sum(a[1] != b[1] for a, b in zip(ordered, ordered[1:]))
        # Sentinel when the final best move differs from the supplied solution.
        stable = self.depth + 1
        for depth, leader in reversed(ordered):
            if leader != move:
                break
            stable = depth
        row = [
            scores[0],
            scores[0] - scores[1] if len(scores) > 1 else 0,
            sum(scores[0] - cp <= 50 for cp in scores),
            changes,
            stable,
            int(ordered[-1][1] == move),
        ]
        self.db.execute(
            "INSERT OR REPLACE INTO searches VALUES (?, ?)", (key, json.dumps(row))
        )
        self.searches += 1
        if self.searches % 100 == 0:
            self.db.commit()
        return row

    def summarize(self, rows):
        scores, gaps, candidates, changes, stable, matches = np.asarray(rows).T
        return dict(
            zip(
                self.feature_names,
                (
                    scores[0],
                    gaps[0],
                    gaps.min(),
                    candidates.mean(),
                    changes.mean(),
                    stable.max(),
                    matches.mean(),
                    np.ptp(scores),
                ),
            )
        )
