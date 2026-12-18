"""Generate explicitly simulated practice events without modifying real profiles."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import random
import sqlite3
from pathlib import Path

from src.practice import SIMULATED, expected_score, init_history, record
from src.catalog import load_catalog


def simulate(
    db,
    catalog,
    *,
    users=10,
    attempts=50,
    seed=42,
    min_skill=900,
    max_skill=2100,
    theme_spread=200,
    scenario="legacy",
    distribution="uniform",
    policy="random",
    session_length=10,
    activity="fixed",
    noise=0.05,
    single_player=None,
):
    """Draw latent skills per player and motif. Estimated profiles start at 1500."""
    if (
        users < 1
        or not 1 <= attempts <= len(catalog)
        or not 0 < min_skill <= max_skill
        or theme_spread < 0
    ):
        raise ValueError("Invalid user count, attempts, skill range or spread")
    rng = random.Random(seed)
    ids = sorted(catalog)
    themes = sorted({t for p in catalog.values() for t in p.motifs})
    if single_player and users != 1:
        raise ValueError("Named run requires exactly one player")
    players = [single_player or f"sim-{seed}-{i}" for i in range(users)]
    existing = {
        p
        for (p,) in db.execute(
            "SELECT player FROM profiles WHERE source=?", (SIMULATED,)
        )
    }
    if existing.intersection(players):
        raise ValueError("Simulation already exists. Choose a fresh database or seed.")
    if scenario != "legacy":
        from src.environment import generate

        return generate(
            db,
            catalog,
            users,
            attempts,
            seed,
            min_skill,
            max_skill,
            theme_spread,
            scenario,
            distribution,
            policy,
            session_length,
            activity,
            noise,
            single_player,
        )
    start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    for player in players:
        skill = rng.randint(min_skill, max_skill)
        offsets = {t: rng.randint(-theme_spread, theme_spread) for t in themes}
        for idx, pid in enumerate(rng.sample(ids, attempts)):
            puzzle = catalog[pid]
            offset = sum(offsets[t] for t in puzzle.motifs) / max(1, len(puzzle.motifs))
            solved = rng.random() < expected_score(skill + offset, puzzle.rating)
            record(
                db,
                catalog,
                player,
                pid,
                solved,
                source=SIMULATED,
                simulated_at=start + timedelta(minutes=idx),
            )
    return dict(source=SIMULATED, seed=seed, users=users, interactions=users * attempts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--db", type=Path, default=Path("data/simulation.sqlite"))
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--attempts", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-skill", type=int, default=900)
    parser.add_argument("--max-skill", type=int, default=2100)
    parser.add_argument("--theme-spread", type=int, default=200)
    for key, default in dict(
        scenario="legacy",
        distribution="uniform",
        policy="random",
        session_length=10,
        activity="fixed",
        noise=0.05,
    ).items():
        parser.add_argument(
            "--" + key.replace("_", "-"), default=default, type=type(default)
        )
    args = vars(parser.parse_args())
    catalog = load_catalog(args.pop("catalog"))
    path = args.pop("db")
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        init_history(db)
        try:
            print(json.dumps(simulate(db, catalog, **args)))
        except ValueError as exc:
            parser.error(str(exc))
