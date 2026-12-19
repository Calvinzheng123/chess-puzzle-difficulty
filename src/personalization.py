"""As-of tactical evidence. No rating conversions between services."""

from collections import defaultdict, Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import chess
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.preprocessing import normalize
from sklearn.neighbors import NearestNeighbors
from src.history_analysis import CONFIG
from src.tactics import position_features
from src.retrieval import search_neighbors
from src.practice import expected_score

PARAM = json.loads(
    Path(__file__).parent.parent.joinpath("configs/personalization.json").read_text()
)


def snapshot(db, player, now, objective="balanced", origin=0):
    buckets = defaultdict(list)
    history = []
    seen = set()

    def add(
        tags,
        date,
        source,
        success,
        quality=1,
        loss=None,
        pressure=None,
        phase=None,
        adjusted=None,
    ):
        try:
            when = datetime.fromisoformat(date.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return
        age = (
            now - (when if when.tzinfo else when.replace(tzinfo=timezone.utc))
        ).total_seconds() / 86400
        if age < 0:
            return
        weight = quality * 2 ** (-age / CONFIG["half_life_days"])
        for t in set(tags or []):
            buckets[t].append(
                dict(
                    source=source,
                    age=age,
                    win=success,
                    weight=weight,
                    loss=loss,
                    pressure=pressure,
                    phase=phase,
                    adjusted=adjusted,
                )
            )

    for e in db.execute(
        "SELECT * FROM interactions WHERE player=? AND source='real'", (player,)
    ):
        add(
            json.loads(e["themes_before"]),
            e["attempted_at"],
            "native",
            e["solved"],
            adjusted=e["solved"] - expected_score(e["elo_before"], e["puzzle_rating"]),
        )
    cutoff = now.isoformat()
    for e in db.execute(
        "SELECT * FROM external_puzzle_attempts WHERE player=? AND imported_at<=? AND attempted_at<=?",
        (player, cutoff, cutoff),
    ):
        seen.add(e["puzzle"])
        add(json.loads(e["themes"]), e["attempted_at"], "lichess puzzles", e["solved"])
    for e in db.execute(
        """SELECT p.*,m.*,g.played_at,g.imported_at,g.platform,g.category FROM game_positions p JOIN history_games g ON p.game_id=g.id JOIN mistakes m ON m.position_id=p.id JOIN analysis_jobs j ON j.game_id=g.id WHERE g.player=? AND g.imported_at<=? AND p.analyzed_at<=? AND m.detected_at<=? AND j.status='complete' AND m.kind!='unknown' ORDER BY g.played_at DESC,p.ply DESC""",
        (player, cutoff, cutoff, cutoff),
    ):
        date = e["played_at"]
        unknown = not date or "?" in date
        if unknown:
            date = e["imported_at"]
        if date > cutoff:
            continue
        pressure = json.loads(e["evidence"])["time_pressure"]
        # Only use labels with positive support and majority agreement on the fixture.
        tags = sorted(
            set(json.loads(e["motifs"]))
            & {
                "mate",
                "backRankMate",
                "fork",
                "pin",
                "skewer",
                "discoveredAttack",
                "hangingPiece",
                "promotion",
                "attraction",
            }
        )
        if origin == e["id"] and e["kind"] != "executed":
            history.append((e["id"], e["fen"], tags, e["best"]))
        if not tags:
            continue
        quality = (
            (0.75 if e["category"] in ("bullet", "blitz", "OTB blitz") else 1)
            * e["confidence"]
            * (0.5 if unknown else 1)
            * (0.75 if pressure else 1)
        )
        if (
            objective == "otb"
            and e["platform"] == "pgn"
            and e["category"].lower() == "otb classical"
        ):
            quality *= CONFIG["otb_multiplier"]
        add(
            tags,
            date,
            e["platform"] + " " + (e["category"] or ""),
            int(e["kind"] == "executed"),
            quality,
            e["loss"],
            pressure,
            e["phase"],
        )
        if not origin and e["kind"] != "executed" and len(history) < PARAM["history"]:
            history.append((e["id"], e["fen"], tags, e["best"]))

    def avg(xs):
        return sum(xs) / len(xs) if xs else None

    def risk(items):
        if not items:
            return None
        return (1 + sum(x["weight"] * (1 - x["win"]) for x in items)) / (
            2 + sum(x["weight"] for x in items)
        )

    profile = {}
    for tag, items in buckets.items():
        recent = avg([x["win"] for x in items if x["age"] <= 30])
        past = avg([x["win"] for x in items if x["age"] > 30])
        mass = sum(x["weight"] for x in items)
        games = [x for x in items if x["loss"] is not None]
        puzzles = [x for x in items if x["loss"] is None]
        profile[tag] = dict(
            n=len(items),
            opportunities=len(games),
            missed=sum(1 - x["win"] for x in games),
            loss=avg([x["loss"] for x in games]),
            puzzle_success=avg([x["win"] for x in puzzles]),
            native_residual=avg(
                [x["adjusted"] for x in puzzles if x["adjusted"] is not None]
            ),
            recent=recent,
            trend=recent - past if recent is not None and past is not None else None,
            days=min(x["age"] for x in items),
            game_mass=sum(x["weight"] for x in games),
            puzzle_mass=sum(x["weight"] for x in puzzles),
            confidence=mass / (2 + mass),
            proficiency=1 - risk(items),
            game=risk(games),
            weakness=risk(puzzles),
            by_source={
                s: 1 - risk([x for x in items if x["source"] == s])
                for s in sorted(set(x["source"] for x in items))
            },
            phases=Counter(x["phase"] for x in games),
            pressure=sum(bool(x["pressure"]) for x in games),
        )
    return dict(profile=profile, history=history, seen=seen, objective=objective)


def representation(board, tags, move):
    b = board if board.turn else board.mirror()
    features = {"t:" + t: PARAM["theme"] for t in tags}
    for square, p in b.piece_map().items():
        features[f"{square}:{p.symbol()}"] = PARAM["square"]
    for k, v in position_features(b).items():
        features[k] = PARAM["structure"] * np.tanh(v / 5)
    for color in chess.COLORS:
        for kind in chess.PIECE_TYPES:
            features[f"{color}-{kind}"] = len(b.pieces(kind, color)) / 4
    m = board.parse_uci(move)
    features.update(
        capture=int(board.is_capture(m)),
        check=int(board.gives_check(m)),
        ending=int(len(b.piece_map()) <= 12),
    )
    return features


class Similar:
    def __init__(self, index):
        self.ids = index.ids
        self.v = DictVectorizer(sparse=False, dtype=np.float32)

        def examples():
            for key in self.ids:
                p = index.catalog[key]
                b = chess.Board(p.fen)
                moves = p.moves.split()
                b.push_uci(moves[0])
                yield representation(b, p.motifs, moves[1])

        self.x = normalize(self.v.fit_transform(examples()))
        self.faiss = index.backend == "faiss"
        if self.faiss:
            import faiss

            self.nn = faiss.IndexFlatIP(self.x.shape[1])
            self.nn.add(self.x)
        else:
            self.nn = NearestNeighbors(metric="cosine").fit(self.x)

    def query(self, history):
        out = {}
        blocked = set()
        if not history:
            return out, blocked
        vec = normalize(
            self.v.transform(
                [
                    representation(chess.Board(fen), tags, move)
                    for _, fen, tags, move in history
                ]
            )
        )
        k = min(PARAM["neighbors"], len(self.ids))
        # Use a single query per FAISS call to avoid nested OpenMP in API threads.
        indices = (
            [search_neighbors(self.nn, v, k) for v in vec]
            if self.faiss
            else self.nn.kneighbors(vec, k, return_distance=False)
        )
        for (pid, *_), neighbors, vector in zip(history, indices, vec):
            for i in neighbors:
                key = self.ids[i]
                s = float(self.x[i] @ vector)
                if s >= 0.985:
                    blocked.add(key)
                elif s > out.get(key, (0, None))[0]:
                    out[key] = (s, pid)
        return out, blocked


def personalize(index, ctx, pools, state, weights):
    matches = {}
    blocked = set(ctx["seen"])
    if ctx["history"]:
        if not hasattr(index, "similar"):
            index.similar = Similar(index)
        matches, duplicates = index.similar.query(ctx["history"])
        blocked.update(duplicates)
        for key in matches:
            if key not in state.seen:
                pools.setdefault(key, []).append("historical")
    for key in blocked:
        pools.pop(key, None)
    weights.update(PARAM["weights"])
    for field in ("game", "weakness"):
        if not any(x[field] is not None for x in ctx["profile"].values()):
            weights.pop(field, None)
    if not matches:
        weights.pop("similarity")
    if not state.n:
        weights.pop("relevance")
    return matches


def priorities(ctx):
    profile = ctx["profile"]
    tags = sorted(
        profile,
        key=lambda t: (0.5 - profile[t]["proficiency"]) * profile[t]["confidence"],
        reverse=True,
    )
    return [dict(theme=t, **profile[t]) for t in tags]
