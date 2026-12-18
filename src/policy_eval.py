"""Matched, simulated rollouts. No unobserved relevance labels."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import random
import time
import math
import numpy as np
import pandas as pd
from src.catalog import load_catalog
from src.retrieval import Index
from src.user_features import State
from src.solve_model import load
from src.ranking import rank, ALGORITHMS, DEFAULT
from src.environment import SCENARIOS
from src.reviews import schedule, init_reviews
import sqlite3


def rollout(index, bundle, algorithm, scenario, seed):
    rng = random.Random(seed)
    skill = rng.uniform(1200, 1850)
    offset = {t: rng.gauss(0, 150) for t in index.by_theme}
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    state = State(round(skill + rng.gauss(0, 120)))
    db = sqlite3.connect(":memory:")
    init_reviews(db)

    def play(pid, pos):
        nonlocal now
        p = index.catalog[pid]
        bonus = (
            sum(offset[t] for t in sorted(p.motifs)) / max(1, len(p.motifs))
            if scenario != "static"
            else 0
        )
        if scenario in ("fatigue", "mixed"):
            bonus -= 9 * pos
        if scenario in ("decay", "mixed"):
            bonus -= min(120, 7 * (now.day - 1))
        # Independent probit response with a lapse floor. No classifier queried here.
        solved = rng.random() < 0.48 + 0.46 * math.erf((skill + bonus - p.rating) / 415)
        if scenario in ("learning", "mixed"):
            for t in p.motifs:
                offset[t] += 14
        state.observe(
            dict(
                solved=solved,
                puzzle_rating=p.rating,
                puzzle=pid,
                session_id=str(now.day),
                time=now,
                hints=0,
                duration=None,
            ),
            p.motifs,
        )
        schedule(db, "policy", "simulated", pid, now, solved, 0)
        now += timedelta(minutes=1)
        return int(solved)

    for j, pid in enumerate(rng.sample(index.ids, 12)):
        play(pid, j)
    now += timedelta(days=6)
    due = [
        r[0]
        for r in db.execute(
            "SELECT puzzle FROM reviews WHERE next_at<=?", (now.isoformat(),)
        )
    ]
    opts = {}
    if algorithm == "no_review":
        due = []
    if algorithm == "no_weakness":
        opts = dict(
            weights={**DEFAULT["weights"], "weakness": 0}, quotas=(200, 150, 0, 50)
        )
    if algorithm == "no_content":
        opts = dict(
            weights={**DEFAULT["weights"], "relevance": 0}, quotas=(200, 0, 100, 50)
        )
    if algorithm == "no_mmr":
        opts = dict(diversity=0)
    start = time.perf_counter()
    rows, stats = rank(
        index,
        state,
        now,
        bundle,
        algorithm=algorithm if algorithm in ALGORITHMS else "mmr",
        seed=seed,
        due=due,
        session=str(now.day),
        **opts,
    )
    elapsed = (time.perf_counter() - start) * 1000
    ids = [r["id"] for r in rows]
    vectors = np.stack([index.vector(pid) for pid in ids])
    outcomes = [play(pid, i) for i, pid in enumerate(ids)]
    db.close()
    return dict(
        algorithm=algorithm,
        scenario=scenario,
        seed=seed,
        ids=" ".join(ids),
        solved=sum(outcomes),
        n=len(ids),
        rate=float(np.mean(outcomes)),
        diversity=float((1 - vectors @ vectors.T)[np.triu_indices(len(ids), 1)].mean()),
        novelty=float(np.mean([r["components"]["novelty"] for r in rows])),
        theme_coverage=len({t for r in rows for t in r["themes"]})
        / len(index.by_theme),
        review_count=sum(r["review"] for r in rows),
        latency_ms=elapsed,
        retrieval_ms=stats["ms"],
    )


def evaluate(index, bundle, out, seeds=(17, 29, 61)):
    out.mkdir(exist_ok=True, parents=True)
    policies = ALGORITHMS + ("no_weakness", "no_content", "no_mmr", "no_review")
    records = pd.DataFrame(
        [
            rollout(index, bundle, a, s, k)
            for k in seeds
            for s in SCENARIOS
            for a in policies
        ]
    )
    records.to_csv(out / "rollouts.csv", index=False)
    summary = {}
    for name, g in records.groupby("algorithm"):
        player = g.groupby("seed").rate.mean().values
        boot = (
            np.random.default_rng(42).choice(player, (1000, len(player))).mean(axis=1)
        )
        summary[name] = {
            **g.mean(numeric_only=True).drop(["seed", "n", "solved"]).to_dict(),
            "deviation": abs(float(g.rate.mean()) - 0.7),
            "coverage": len(set(" ".join(g.ids).split())) / len(index.ids),
            "ci": np.quantile(boot, [0.025, 0.975]).tolist(),
        }
    result = dict(
        source="simulated",
        seeds=seeds,
        scenarios=SCENARIOS,
        model=bundle["report"]["version"],
        catalog=len(index.ids),
        config=DEFAULT,
        policies=summary,
    )
    (out / "policy.json").write_text(json.dumps(result, indent=2))
    print({k: round(v["rate"], 3) for k, v in summary.items()})
    return result


if __name__ == "__main__":
    index = Index(load_catalog(Path("artifacts/dev.parquet")))
    index.save("artifacts/index.joblib")
    evaluate(index, load("artifacts/run/model.joblib"), Path("reports/dev"))
