"""Internal rankings. Player-facing clients receive only the safe reason."""

from collections import Counter
import random
import math
import json
from pathlib import Path
import pandas as pd
from src.gating import blend
from src.practice import expected_score
from src.solve_model import predict
from src.retrieval import nearest, target_rating

DEFAULT = json.loads(
    (Path(__file__).resolve().parents[1] / "configs/ranking.json").read_text()
)
ALGORITHMS = (
    "random",
    "rating",
    "target",
    "history",
    "content",
    "personalized",
    "hybrid",
    "mmr",
)


def rerank(
    rows, index, size, strength, cap, explore, review_cap, previous=(), first_only=False
):
    chosen = []
    counts = Counter()
    pool = list(rows)
    similarity = Counter()
    for pid in previous:
        if pid in index.lookup:
            for row in pool:
                k = row["id"]
                similarity[k] = max(
                    similarity[k], float(index.vector(k) @ index.vector(pid))
                )
    while pool and len(chosen) < size:
        valid = [
            r
            for r in pool
            if all(counts[t] < cap for t in r["themes"])
            and (review_cap > 0 or not r["review"])
        ]
        if not valid:
            break
        if explore > 0 and size - len(chosen) <= explore:
            valid = [r for r in valid if "explore" in r["sources"]] or valid
        pick = max(
            valid,
            key=lambda r: (1 - strength) * r["score"] - strength * similarity[r["id"]],
        )
        chosen.append(pick)
        if first_only:
            break
        pool.remove(pick)
        counts.update(pick["themes"])
        review_cap -= pick["review"]
        explore -= int("explore" in pick["sources"])
        if strength:
            vec = index.vector(pick["id"])
            for r in pool:
                similarity[r["id"]] = max(
                    similarity[r["id"]], float(vec @ index.vector(r["id"]))
                )
    return chosen


def rank(
    index,
    state,
    now,
    bundle=None,
    *,
    size=10,
    algorithm="mmr",
    mode="adaptive",
    due=(),
    session=None,
    seed=42,
    **options,
):
    cfg = {**DEFAULT, **options}
    if algorithm not in ALGORITHMS:
        raise ValueError("Unknown algorithm")
    target = cfg["target"] if mode != "challenge" else min(0.5, cfg["target"])
    weights = dict(cfg["weights"])
    if mode == "weakness":
        weights["weakness"] += 0.7
    if mode == "exploration":
        weights["exploration"] += 0.7
    if min(weights.values()) < 0 or sum(weights.values()) <= 0 or cfg["sigma"] <= 0:
        raise ValueError("Invalid ranking weights")
    catalog = index.catalog
    import time

    start = time.perf_counter()
    r = target_rating(state.elo, target)
    if algorithm in ("random", "rating", "target", "history"):
        if algorithm == "random":
            rng = random.Random(seed + state.n)
            ids = [
                pid
                for pid in rng.sample(
                    index.ids, min(len(index.ids), size + len(state.seen))
                )
                if pid not in state.seen
            ][:size]
        else:
            center = r if algorithm == "target" else state.elo
            ids = list(nearest(index.ratings, center, state.seen, size))
            if algorithm == "history" and ids:
                # The history bonus is strictly below 100, so distant candidates cannot win.
                from itertools import takewhile

                cutoff = abs(catalog[ids[-1]].rating - center) + 100
                ids = list(
                    takewhile(
                        lambda i: abs(catalog[i].rating - center) <= cutoff,
                        nearest(index.ratings, center, state.seen, len(index.ids)),
                    )
                )

                def adjusted(i):
                    bonus = max(
                        [0]
                        + [
                            100
                            * (state.count[t] - 2 * state.success[t])
                            / (state.count[t] + 2)
                            for t in catalog[i].motifs
                        ]
                    )
                    return (
                        abs(catalog[i].rating - center) - bonus,
                        abs(catalog[i].rating - center),
                        i,
                    )

                ids = sorted(ids, key=adjusted)[:size]
        pools = {pid: [algorithm] for pid in ids}
        stats = dict(ms=(time.perf_counter() - start) * 1000)
    else:
        pools, stats = index.candidates(state, target, cfg["quotas"], seed)
    theme = cfg.get("theme")
    if theme and algorithm == "mmr" and mode != "review":
        pools = {
            pid: ["theme"]
            for pid in nearest(index.by_theme.get(theme, []), r, state.seen, 200)
        }
    matches = {}
    ctx = cfg.get("context") if algorithm == "mmr" and mode != "review" else None
    if ctx and (
        ctx["profile"]
        or ctx["history"]
        or ctx["seen"]
        or ctx["objective"] != "balanced"
    ):
        from src.personalization import personalize

        matches = personalize(index, ctx, pools, state, weights)
        if not due:
            weights.pop("retention", None)
        if mode == "weakness":
            weights["game"] = weights.get("game", 0) * 2
            weights["weakness"] = weights.get("weakness", 0) * 2
        if mode == "exploration":
            weights["exploration"] += 0.7
    else:
        ctx = None
    method = cfg.get("weighting", "fixed")
    adaptive = ctx and method != "fixed"
    if adaptive:
        weights["evidence"] = weights.pop("weakness", 0) + weights.pop("game", 0)
    if theme and mode != "review":
        pools = {k: v for k, v in pools.items() if theme in catalog[k].motifs}
        due = [i for i in due if i in catalog and theme in catalog[i].motifs]
    if mode == "review":
        pools = {}
    if algorithm == "mmr" or mode == "review":
        for pid in due:
            if pid in catalog:
                pools[pid] = ["review"]
    if not pools:
        return [], stats
    ids = list(pools)
    feats = [state.features(i, catalog[i], now, session) for i in ids]
    model = bundle and algorithm in ("personalized", "hybrid", "mmr")
    if model:
        info = bundle["report"]
        X = pd.DataFrame([{**index.desc[i], **f} for i, f in zip(ids, feats)])
        probs = predict(bundle["models"][info["selected"]], X)
    else:
        probs = [expected_score(state.elo, catalog[i].rating) for i in ids]
    vec = index.query(state)
    rows = []
    for j, (pid, f, prob) in enumerate(zip(ids, feats, probs)):
        p = catalog[pid]
        sources = pools[pid]
        prob = float(prob)
        if abs(prob - target) > cfg["tolerance"] and mode != "review":
            continue
        comp = dict(
            challenge=math.exp(-0.5 * ((prob - target) / cfg["sigma"]) ** 2),
            weakness=f["weakness"],
            relevance=min(1, max(0, float(vec @ index.vector(pid)))),
            novelty=f["novelty"],
            exploration=float("explore" in sources),
        )
        evidence = {}
        if adaptive:
            for tag in sorted(p.motifs):
                if tag in ctx["profile"]:
                    evidence[tag] = blend(
                        method, state.n + len(ctx["seen"]), ctx["profile"][tag]
                    )
            comp["evidence"] = max((v[0] for v in evidence.values()), default=0.5)
        if ctx:
            for k in ("game", "weakness"):
                comp[k] = max(
                    (ctx["profile"].get(t, {}).get(k) or 0 for t in p.motifs), default=0
                )
            comp["similarity"] = matches.get(pid, (0, None))[0]
            comp["retention"] = float(pid in due)
            objective = ctx["objective"]
            focus = {
                "defense": "defensiveMove",
                "endgame": "endgame",
                "calculation": "long",
            }.get(objective)
            if focus:
                weights["focus"] = 0.35
                comp["focus"] = float(
                    focus in p.motifs
                    or (
                        focus == "endgame"
                        and index.desc[pid].get("piece_count", 64) <= 12
                    )
                    or (focus == "long" and len(p.moves.split()) >= 6)
                )
            if objective == "mistakes" and matches:
                weights["similarity"] = 0.5
        score = sum(weights[k] * comp[k] for k in weights) / sum(weights.values())
        if algorithm == "personalized":
            score = comp["challenge"]
        if algorithm == "content":
            score = comp["relevance"]
        if algorithm in ("random", "rating", "history", "target"):
            score = 1 - j / len(ids)
        review = "review" in sources
        reason = (
            "Scheduled review"
            if review
            else "Close to your target solve rate"
            if abs(prob - target) < 0.08
            else "Practice a less familiar pattern"
            if f["novelty"] > 0.6
            else "Based on your current skill and practice history"
        )
        rows.append(
            dict(
                id=pid,
                rating=p.rating,
                probability=prob,
                target=target,
                score=score,
                weights={tag: v[1] for tag, v in evidence.items()},
                link=matches.get(pid),
                components=comp,
                sources=sources,
                themes=sorted(p.motifs),
                version=info["version"] if model else "elo-v1",
                reason=reason,
                review=review,
            )
        )
    rows.sort(key=lambda row: -row["score"])
    if algorithm == "mmr":
        rows = rerank(
            rows,
            index,
            size,
            cfg["diversity"],
            cfg["max_theme"] if mode != "review" else size,
            cfg["exploration"],
            size if mode == "review" else size // 4,
            cfg.get("previous", ()),
            cfg.get("first_only", False),
        )
    for pos, row in enumerate(rows[:size], 1):
        row["position"] = pos
    return rows[:size], stats
