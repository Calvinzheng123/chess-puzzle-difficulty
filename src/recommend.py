"""Local puzzle practice using published ratings and a player's own results."""

import argparse
import csv
import json
import sqlite3
from contextlib import closing
from heapq import nsmallest
from pathlib import Path

import duckdb

from src.catalog import load_catalog
from src.practice import (
    REAL,
    SIMULATED,
    DEFAULT_ELO,
    init_history,
    record,
    create_profile,
    profile,
)


def recommend(
    db, catalog, player, rating=None, limit=5, *, baseline="history", source=REAL
):
    """Default to current Elo and no motif adjustment for a new player."""
    if (
        limit <= 0
        or baseline not in ("rating", "history")
        or (rating is not None and rating <= 0)
    ):
        raise ValueError("Invalid baseline, rating or limit")
    with db:
        create_profile(db, player, DEFAULT_ELO if rating is None else rating, source)
    state = profile(db, player, source)
    if rating is None:
        rating = state["elo"]
    seen = {
        row[0]
        for row in db.execute(
            "SELECT DISTINCT puzzle FROM interactions WHERE player=? AND source=?",
            (player, source),
        )
    }
    skills = state["skills"] if baseline == "history" else {}
    attempts = {m: s["attempts"] for m, s in skills.items()}
    misses = {m: attempts[m] - s["solved"] for m, s in skills.items()}
    bonuses = {m: 100 * (2 * misses[m] - n) / (n + 2) for m, n in attempts.items()}

    def candidates():
        for pid, puzzle in catalog.items():
            if pid in seen:
                continue
            bonus, motif = max(
                ((bonuses[m], m) for m in puzzle.motifs if bonuses.get(m, 0) > 0),
                default=(0, None),
            )
            distance = abs(puzzle.rating - rating)
            yield distance - bonus, distance, pid, motif

    return [
        {
            "puzzle_id": pid,
            "source": source,
            "baseline": baseline,
            "rating": catalog[pid].rating,
            "url": f"https://lichess.org/training/{pid}",
            "reason": (
                f"Practice {motif} (missed {misses[motif]} of {attempts[motif]})"
                if motif
                else "Rating proximity"
            ),
        }
        for _, _, pid, motif in nsmallest(limit, candidates())
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--csv", "--catalog", type=Path, default=Path("data/lichess_sample_50000.csv")
    )
    parser.add_argument("--db", type=Path, default=Path("data/practice.sqlite"))
    parser.add_argument("--player", required=True, type=str.strip)
    parser.add_argument("--source", choices=[REAL, SIMULATED], default=REAL)
    commands = parser.add_subparsers(dest="action", required=True)
    suggest = commands.add_parser("suggest")
    suggest.add_argument("--rating", type=int)
    suggest.add_argument("--baseline", choices=["rating", "history"], default="history")
    commands.add_parser("profile")
    suggest.add_argument("--limit", type=int, default=5)
    log = commands.add_parser("record")
    log.add_argument("puzzle")
    log.add_argument("result", choices=["solved", "missed"])
    args = parser.parse_args(argv)
    if not args.player:
        parser.error("Player cannot be blank")
    try:
        catalog = load_catalog(args.csv) if args.action != "profile" else None
        args.db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(args.db)) as db:
            init_history(db)
            if args.action == "record":
                if args.source != REAL:
                    parser.error("Use src.simulate for simulated attempts")
                record(db, catalog, args.player, args.puzzle, args.result == "solved")
                print(
                    json.dumps(
                        {"source": REAL, "recorded": args.puzzle, "result": args.result}
                    )
                )
            elif args.action == "profile":
                print(json.dumps(profile(db, args.player, args.source), indent=2))
            else:
                print(
                    json.dumps(
                        recommend(
                            db,
                            catalog,
                            args.player,
                            args.rating,
                            args.limit,
                            baseline=args.baseline,
                            source=args.source,
                        ),
                        indent=2,
                    )
                )
    except (OSError, ValueError, sqlite3.Error, duckdb.Error, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
