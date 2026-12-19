"""Matched synthetic policy study. Never writes to the application database."""

from pathlib import Path
import argparse
import hashlib
import json
import time
import sqlite3
import numpy as np
from sklearn.metrics import roc_auc_score, log_loss
from src.gating import shares
from src.catalog import load_catalog, MOTIFS


def metrics(y, p):
    y = np.asarray(y)
    p = np.asarray(p)
    if not len(y):
        return {"status": "insufficient evidence"}
    bins = np.minimum(9, (10 * p).astype(int))
    return dict(
        n=len(y),
        auc=float(roc_auc_score(y, p)) if len(set(y)) > 1 else None,
        log_loss=float(log_loss(y, p, labels=[0, 1])),
        brier=float(np.mean((p - y) ** 2)),
        ece=float(sum(abs((p - y)[bins == b].sum()) for b in range(10)) / len(y)),
        solve=float(y.mean()),
        deviation=float(abs(y.mean() - 0.7)),
    )


def experiment(path, users=100, seed=42, horizon=10, mean=1550, spread=220):
    catalog = load_catalog(path)
    ids = np.random.default_rng(seed).permutation(sorted(catalog))[:1000]
    tags = sorted(MOTIFS)
    x = np.array([[t in catalog[i].motifs for t in tags] for i in ids], float)
    ratings = np.array([catalog[i].rating for i in ids])
    norm = x / np.maximum(1, x.sum(axis=1, keepdims=True))
    levels = [n for n in (0, 10, 50, 100, 250, 500) if n + horizon <= len(ids)]
    if users < 1 or horizon < 2 or not levels:
        raise ValueError("Insufficient study size")
    rows = {}
    for user in range(users):
        rng = np.random.default_rng([seed, user])
        ability = rng.normal(mean, spread)
        rating = ability + rng.normal(0, 80)
        latent = rng.normal(0, 140, len(tags))
        old = rng.normal(0, 140, len(tags))
        game = rng.integers(len(tags), size=80)

        def logistic(delta):
            return 1 / (1 + 10 ** (-delta / 400))

        game_loss = rng.random(80) > logistic(
            np.where(np.arange(80) < 40, old[game], latent[game])
        )
        order = rng.permutation(len(ids))
        truth = logistic(ability - ratings + norm @ latent)
        actual = rng.random(len(ids)) < truth
        prob = logistic(rating - ratings)
        for n in levels:
            past = order[:n]
            eligible = order[n:]
            warm = norm[past]
            for m in range(10):
                rec = rows.setdefault(
                    (n, m),
                    dict(
                        y=[],
                        p=[],
                        items=set(),
                        div=[],
                        weak=[],
                        novel=[],
                        retrieve=[],
                        total=[],
                    ),
                )
                start = time.perf_counter()
                weights = np.exp2((np.arange(80) - 79) / 24) if m >= 5 else np.ones(80)
                g = np.bincount(
                    game, weights * (game_loss - 0.5), minlength=len(tags)
                ) / (3 + np.bincount(game, weights, minlength=len(tags)))
                if m >= 7:
                    g_count = np.bincount(game, minlength=len(tags))
                    game_mass = np.bincount(game, weights * 0.75, minlength=len(tags))
                w = np.exp2((np.arange(n) - n) / 60) if m >= 5 else np.ones(n)
                trials = 3 + w @ warm
                losses = (w * (prob[past] - actual[past])) @ warm
                pool = (
                    eligible
                    if m == 0
                    else eligible[
                        np.argsort(abs(prob[eligible] - 0.7))[: max(150, horizon)]
                    ]
                )
                rec["retrieve"].append((time.perf_counter() - start) * 1000)
                chosen = []
                overlap = np.zeros(len(pool))
                predictions = []
                for j in range(horizon):
                    if not j or m == 6:
                        signal = (
                            losses / trials if m in (2, 4, 5, 6) else np.zeros_like(g)
                        ) + (g if m >= 3 else 0)
                        if m >= 4:
                            signal *= 0.5
                        if m >= 7:
                            wg, wp, _ = shares(
                                ("count", "theme", "confidence")[m - 7],
                                n,
                                g_count,
                                warm.sum(axis=0),
                                game_mass,
                                trials - 3,
                            )
                            signal = wg * g + wp * losses / trials
                        risk = norm[pool] @ signal
                        pred = logistic(rating - ratings[pool] - 400 * risk)
                        scores = (
                            -abs(pred - 0.7) + 0.4 * risk
                            if m
                            else -np.arange(len(pool), dtype=float)
                        )
                    k = int(np.argmax(scores - overlap))
                    i = pool[k]
                    chosen.append(i)
                    predictions.append(pred[k])
                    if m == 6:
                        trials += norm[i]
                        losses += norm[i] * (prob[i] - actual[i])
                        overlap = np.maximum(overlap, 0.12 * (norm[pool] @ x[i]))
                    overlap[k] = 100
                rec["total"].append((time.perf_counter() - start) * 1000)
                rec["items"].update(chosen)
                rec["y"].extend(actual[chosen])
                rec["p"].extend(predictions)
                a = x[chosen]
                shared = a @ a.T
                count = a.sum(1)
                rec["div"].append(
                    np.mean(
                        (1 - shared / np.maximum(1, count[:, None] + count - shared))[
                            np.triu_indices(horizon, 1)
                        ]
                    )
                )
                rec["weak"].append(np.mean(a[:, latent.argsort()[:8]].sum(1) > 0))
                rec["novel"].append(np.mean((a @ (warm.sum(0) == 0)) > 0))
    result = []
    samples = np.random.default_rng([seed, 991]).integers(users, size=(1000, users))
    for (n, m), r in rows.items():
        base = rows[n, 2]

        def paired(delta):
            low, high = np.quantile(delta[samples].mean(axis=1), [0.025, 0.975])
            return [float(delta.mean()), float(low), float(high)]

        def rates(rec):
            return np.array(rec["y"]).reshape(users, horizon).mean(axis=1)

        result.append(
            dict(
                history=n,
                paired_weak_vs_M2=paired(np.subtract(r["weak"], base["weak"])),
                paired_solve_vs_M2=paired(rates(r) - rates(base)),
                policy=f"M{m}",
                **metrics(r["y"], r["p"]),
                coverage=len(r["items"]) / len(ids),
                diversity=float(np.mean(r["div"])),
                weak_exposure=float(np.mean(r["weak"])),
                novel=float(np.mean(r["novel"])),
                retrieval_ms_p50=float(np.median(r["retrieve"])),
                list_ms_p50=float(np.median(r["total"])),
            )
        )
    return dict(
        source="simulated",
        seed=seed,
        users=users,
        mean=mean,
        spread=spread,
        horizon=horizon,
        puzzles=len(ids),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        rows=result,
    )


def observed(path, player=None):
    """Read-only, aggregate existing predictions and subsequent outcomes, never retrain."""
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        native = db.execute(
            """SELECT i.player,i.puzzle,i.created,i.probability,g.status FROM impressions i JOIN games g ON g.impression=i.id
        WHERE i.source='real' AND g.status IN ('solved','missed') AND i.created<=g.started AND (? IS NULL OR i.player=?) ORDER BY i.created""",
            (player, player),
        ).fetchall()
        outcomes = [int(r[4] == "solved") for r in native]
        seen = {}
        retention = {d: [] for d in (7, 14, 30)}
        from datetime import datetime

        for user, key, when, _, status in native:
            t = datetime.fromisoformat(when)
            previous = seen.setdefault((user, key), t)
            for day in retention:
                if (t - previous).days == day:
                    retention[day].append(status == "solved")
        games = db.execute(
            """SELECT g.category,count(*),sum(m.kind='executed') FROM history_games g JOIN game_positions p ON p.game_id=g.id JOIN mistakes m ON m.position_id=p.id JOIN analysis_jobs j ON j.game_id=g.id WHERE j.status='complete' AND kind!='unknown' AND (? IS NULL OR player=?) GROUP BY g.category""",
            (player, player),
        ).fetchall()
        calc = db.execute(
            """SELECT count(*),avg(json_extract(grade,'$.first')) FROM calculations WHERE source='real' AND submitted IS NOT NULL AND (? IS NULL OR player=?)""",
            (player, player),
        ).fetchone()
        return dict(
            source="observational",
            cohort="individual" if player else "local profiles",
            players=len({r[0] for r in native}),
            native=metrics(outcomes, [r[3] for r in native]),
            retention={
                d: dict(n=len(v), rate=sum(v) / len(v) if v else None)
                for d, v in retention.items()
            },
            game_conversion=[
                dict(category=c, opportunities=n, executed=s) for c, n, s in games
            ],
            calculations=dict(n=calc[0], first_accuracy=calc[1]),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--catalog", type=Path, default=Path("data/lichess_sample_50000.csv")
    )
    parser.add_argument("--database", type=Path)
    parser.add_argument("--player")
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mean", type=float, default=1550)
    parser.add_argument("--spread", type=float, default=220)
    parser.add_argument("--horizon", type=int, default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = (
        observed(args.database, args.player)
        if args.database
        else experiment(
            args.catalog, args.users, args.seed, args.horizon, args.mean, args.spread
        )
    )
    with args.output.open("x") as f:
        json.dump(report, f, indent=2, allow_nan=False)
