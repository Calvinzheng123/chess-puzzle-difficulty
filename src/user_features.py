"""Training and serving share one pre-event state machine."""

from collections import Counter, deque
from datetime import datetime
from statistics import fmean
from src.catalog import MOTIFS
from src.practice import expected_score, update_elo
from src.features import extract_puzzle_structural_features


def describe(catalog, engine=None):
    result = {}
    for pid, p in catalog.items():
        row = (
            extract_puzzle_structural_features(p.fen, p.moves, engine=engine)
            if p.fen
            else {}
        )
        result[pid] = {
            **row,
            **{"tag_" + t: int(t in p.motifs) for t in sorted(MOTIFS)},
        }
    return result


def events(db, source, player=None):
    decision = (
        "decision_at"
        if any(
            r[1] == "decision_at" for r in db.execute("PRAGMA table_info(interactions)")
        )
        else "NULL AS decision_at"
    )
    query = f"""SELECT event_id,player,puzzle,attempted_at,solved,puzzle_rating,elo_before,
        themes_before,session_id,duration,hints,tries,presented_at,{decision} FROM interactions WHERE source=?"""
    params = [source]
    if player is not None:
        query += " AND player=?"
        params.append(player)
    cur = db.execute(query + " ORDER BY attempted_at,event_id", params)
    keys = [x[0] for x in cur.description]
    for row in cur:
        event = dict(zip(keys, row))
        event["time"] = datetime.fromisoformat(event.pop("attempted_at"))
        # Legacy shown is the feature cutoff used in chronological splits.
        shown = event.pop("decision_at") or event.get("presented_at")
        event["shown"] = datetime.fromisoformat(shown) if shown else event["time"]
        yield event


def avg(seq, default=0):
    vals = list(seq)
    return fmean(vals) if vals else default


class State:
    def __init__(self, elo=1500):
        self.elo = elo
        self.n = self.wins = self.streak = self.position = 0
        self.recent = deque(maxlen=20)
        self.seen = Counter()
        self.count = Counter()
        self.success = Counter()
        self.residual = Counter()
        self.skills = {}
        self.last = {}
        self.session = None
        self.time = None

    def weakness(self, t):
        n = self.count[t]
        return min(1, max(0, self.residual[t] / (n + 4)) * 3 * n / (n + 3))

    def observe(self, e, tags):
        y = e["solved"]
        r = e["puzzle_rating"]
        self.seen[e["puzzle"]] += 1
        for t in tags:
            self.skills[t] = update_elo(self.skills.get(t, self.elo), r, y)
            self.residual[t] += expected_score(self.elo, r) - y
            self.count[t] += 1
            self.success[t] += y
            self.last[t] = e["time"]
        self.recent.append(
            (y, r, e["duration"], e["hints"], self.elo, set(tags), e["puzzle"])
        )
        self.elo = update_elo(self.elo, r, y)
        self.n += 1
        self.wins += y
        self.streak = max(0, self.streak) + 1 if y else min(0, self.streak) - 1
        self.position = self.position + 1 if e["session_id"] == self.session else 1
        self.session = e["session_id"]
        self.time = e["time"]

    def features(self, pid, p, now, session=None):
        tags = sorted(p.motifs)
        history = list(self.recent)
        r = p.rating
        skill = avg((self.skills.get(t, self.elo) for t in tags), self.elo)

        def gap(t):
            return (now - t).total_seconds() / 3600 if t else -1

        similar = [
            x for x in history if x[5].intersection(tags) or abs(x[1] - r) <= 100
        ]
        recent = avg((x[1] for x in history), self.elo)
        return dict(
            elo=self.elo,
            rating=r,
            delta=self.elo - r,
            theme_elo=skill,
            theme_delta=skill - r,
            attempts=self.n,
            accuracy=(self.wins + 1) / (self.n + 2),
            **{
                f"rolling{k}": (sum(x[0] for x in history[-k:]) + 1)
                / (min(k, self.n) + 2)
                for k in (5, 10, 20)
            },
            duration=avg(x[2] for x in history if x[2] is not None),
            hints=avg(x[3] for x in history),
            wins=max(0, self.streak),
            losses=max(0, -self.streak),
            recent_rating=recent,
            relative=r - recent,
            momentum=self.elo - history[0][4] if history else 0,
            position=self.position if session == self.session else 0,
            hours=gap(self.time),
            theme_hours=avg((gap(self.last.get(t)) for t in tags), -1),
            **{"since_" + t: gap(self.last.get(t)) for t in sorted(MOTIFS)},
            theme_accuracy=avg(
                ((self.success[t] + 1) / (self.count[t] + 2) for t in tags), 0.5
            ),
            experience=avg(self.count[t] for t in tags),
            similar_accuracy=(1 + sum(x[0] for x in similar)) / (2 + len(similar)),
            similarity=avg(
                len(x[5].intersection(tags)) / max(1, len(x[5].union(tags)))
                for x in history
            ),
            exposures=self.seen[pid],
            weakness=max((self.weakness(t) for t in tags), default=0),
            novelty=avg((1 / (1 + self.count[t]) ** 0.5 for t in tags), 1)
            / (1 + self.seen[pid]),
        )


def replay(db, catalog, source, descriptors):
    import json

    # Keep completed outcomes separate from prediction order. A whole slate can
    # be shown together, and a later puzzle can finish before an earlier one.
    states = {
        player: State(initial)
        for player, initial in db.execute(
            "SELECT player,initial_elo FROM profiles WHERE source=?", (source,)
        )
    }
    completed = list(events(db, source))
    cursor = 0
    for e in sorted(completed, key=lambda r: (r["shown"], r["event_id"])):
        while cursor < len(completed):
            prev = completed[cursor]
            if (prev["time"], prev["event_id"]) >= (e["shown"], e["event_id"]):
                break
            states[prev["player"]].observe(prev, json.loads(prev["themes_before"]))
            cursor += 1
        pid = e["puzzle"]
        if pid not in catalog:
            raise ValueError(f"Missing historical puzzle {pid}")
        p = catalog[pid]
        if p.rating != e["puzzle_rating"] or set(p.motifs) != set(
            json.loads(e["themes_before"])
        ):
            raise ValueError("Use the frozen catalog from event collection")
        state = states[e["player"]]
        yield (
            e,
            {**descriptors[pid], **state.features(pid, p, e["shown"], e["session_id"])},
        )
