"""Synthetic ground truth. Never imported by training or serving."""

from datetime import datetime, timedelta, timezone
from math import exp, log1p
from random import Random
import json
from src.practice import append_result, expected_score

SCENARIOS = ("static", "specialist", "learning", "fatigue", "decay", "mixed")


class Learner:
    def __init__(
        self, rng, scenario, themes, lo=900, hi=2100, spread=200, distribution="uniform"
    ):
        self.scenario = scenario
        self.base = (
            rng.randint(lo, hi)
            if distribution == "uniform"
            else round(min(hi, max(lo, rng.gauss((lo + hi) / 2, (hi - lo) / 6))))
        )
        self.offset = {
            m: rng.randint(-spread, spread) if scenario != "static" else 0
            for m in sorted(themes)
        }
        self.preference = rng.choice(sorted(themes)) if themes else None
        self.rate = rng.uniform(3, 18)
        self.pace = rng.uniform(0.6, 1.6)
        self.last = {}

    def play(self, p, now, pos, rng, noise=0.05):
        mixed = self.scenario == "mixed"
        tags = sorted(p.motifs)
        if mixed or self.scenario == "decay":
            for t in tags:
                gap = (now - self.last.get(t, now)).days
                self.offset[t] -= min(80, 8 * log1p(gap))
        skill = self.base + sum(self.offset[t] for t in tags) / max(1, len(tags))
        if mixed or self.scenario == "fatigue":
            skill -= max(0, pos - 4) ** 1.4 * 7
        diff = p.rating - skill
        hint = int(rng.random() < min(0.65, max(0.02, 0.13 + diff / 1500)))
        chance = (
            expected_score(skill, p.rating)
            if self.scenario == "static"
            else 0.03 + 0.94 / (1 + exp(max(-40, min(40, (diff - 85 * hint) / 165))))
        )
        solved = rng.random() < (1 - noise) * chance + noise * 0.5
        duration = round(
            max(
                2,
                min(
                    600,
                    rng.lognormvariate(3.3, 0.55)
                    * self.pace
                    * (1 + min(3, max(0, diff / 400))),
                ),
            ),
            2,
        )
        for t in tags:
            self.last[t] = now
            if mixed or self.scenario == "learning":
                self.offset[t] += self.rate * (0.5 if solved else 1)
        if mixed or self.scenario == "learning":
            self.base += self.rate / 10
        return dict(
            solved=solved,
            hints=hint,
            tries=1 + int(not solved) + int(rng.random() < 0.15),
            duration=duration,
        )


def generate(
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
    single_player=None,
):
    if (
        scenario not in SCENARIOS
        or policy not in ("random", "near", "preferred")
        or distribution not in ("uniform", "normal")
        or not 0 <= noise <= 1
        or session_length < 1
        or activity not in ("fixed", "variable")
    ):
        raise ValueError("Invalid simulation configuration")
    db.execute(
        "CREATE TABLE IF NOT EXISTS simulation_truth(player TEXT PRIMARY KEY, scenario TEXT, latent TEXT)"
    )
    rng = Random(seed)
    ids = sorted(catalog)
    themes = {t for p in catalog.values() for t in p.motifs}
    count = 0
    with db:
        for i in range(users):
            name = single_player or f"sim-{seed}-{i}"
            user = Learner(
                rng, scenario, themes, min_skill, max_skill, theme_spread, distribution
            )
            db.execute(
                "INSERT INTO simulation_truth VALUES (?,?,?)",
                (name, scenario, json.dumps(vars(user))),
            )
            now = datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(
                minutes=rng.randrange(43200)
            )
            n = (
                attempts
                if activity == "fixed"
                else rng.randint(max(1, attempts // 5), attempts)
            )
            pool = rng.sample(ids, min(len(ids), n * (1 if policy == "random" else 6)))
            if policy != "random":
                pool.sort(
                    key=lambda pid: (
                        abs(catalog[pid].rating - user.base)
                        + rng.gauss(0, 180)
                        - 300
                        * (
                            policy == "preferred"
                            and user.preference in catalog[pid].motifs
                        )
                    )
                )
                pool = pool[:n]
                rng.shuffle(pool)
            remaining = 0
            for j, pid in enumerate(pool):
                if not remaining:
                    remaining = rng.randint(max(1, session_length // 2), session_length)
                    now += timedelta(hours=rng.randint(4, 96))
                    sid = f"{name}-{j}"
                    pos = 0
                result = user.play(catalog[pid], now, pos, rng, noise)
                presented = now + timedelta(seconds=rng.randint(2, 30))
                now = presented + timedelta(seconds=result["duration"])
                append_result(
                    db,
                    catalog,
                    name,
                    pid,
                    source="simulated",
                    simulated_at=now,
                    presented_at=presented,
                    session_id=sid,
                    **result,
                )
                remaining -= 1
                pos += 1
                count += 1
    return dict(
        source="simulated",
        scenario=scenario,
        seed=seed,
        users=users,
        interactions=count,
    )
