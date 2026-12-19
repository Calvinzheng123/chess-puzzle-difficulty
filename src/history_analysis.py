"""Historical engine evidence. Never accept arbitrary live positions from the API."""

from pathlib import Path
import hashlib
import json
import os
import threading
import shutil
import chess
import chess.engine
from src.tactics import continuation_evidence
from src.features import _material_diff
from src.integrations.pgn import stamp

CONFIG = json.loads(
    (Path(__file__).resolve().parents[1] / "configs/analysis.json").read_text()
)
ENGINE_LOCK = threading.Lock()


def executable():
    return shutil.which(os.getenv("STOCKFISH", "stockfish"))


def score(info, side):
    value = info["score"].pov(side)
    return dict(
        cp=value.score(mate_score=10000),
        mate=value.mate(),
        line=[m.uci() for m in info["pv"][:12]],
    )


def search(engine, b, depth, move=None):
    return [
        score(info, b.turn)
        for info in engine.analyse(
            b,
            chess.engine.Limit(depth=depth),
            multipv=1 if move else CONFIG["multipv"],
            root_moves=[move] if move else None,
            game=object(),
        )
    ]


def expected(cp):
    return 1 / (1 + 10 ** (-cp / 400))


def analyze(engine, b, played, depth):
    screen = search(engine, b, min(CONFIG["screen"], depth))
    quick = next((x for x in screen if x["line"][0] == played.uci()), None)
    critical = (
        not quick
        or screen[0]["cp"] - quick["cp"] >= 35
        or screen[0]["mate"] is not None
    )
    actual = depth if critical or depth != CONFIG["standard"] else CONFIG["screen"]
    lines = search(engine, b, actual) if actual > CONFIG["screen"] else screen
    best = lines[0]
    chosen = (
        next((x for x in lines if x["line"][0] == played.uci()), None)
        or search(engine, b, actual, played)[0]
    )
    loss = max(0, best["cp"] - chosen["cp"])
    drop = max(0, expected(best["cp"]) - expected(chosen["cp"]))
    severity = ["none", "inaccuracy", "mistake", "blunder"][
        sum(drop >= t for t in CONFIG["thresholds"])
    ]
    stable = screen[0]["line"][0] == best["line"][0] and actual > CONFIG["screen"]
    motifs = continuation_evidence(b, best["line"])
    kind = "unknown"
    if best["line"][0] == played.uci() and motifs:
        kind = "executed"
    elif severity != "none":
        after = b.copy()
        after.push(played)
        allowed = continuation_evidence(after, chosen["line"][1:])
        if allowed and not motifs:
            kind = "allowed"
            motifs = allowed
        elif motifs:
            kind = "missed"
        elif (
            best["cp"] > -80 and chosen["cp"] < -150 and best["line"][0] != played.uci()
        ):
            kind = "defensive"
            motifs = {
                "defensiveMove": "Best defense holds a playable score while the chosen line loses it"
            }
    if kind == "unknown":
        motifs = {}
    return dict(
        best=best["line"][0],
        before_cp=best["cp"],
        after_cp=chosen["cp"],
        loss=loss,
        expected_loss=drop,
        depth=actual,
        kind=kind,
        severity=severity,
        confidence=(0.85 if stable else 0.5) if motifs else 0,
        evidence=dict(
            lines=lines,
            chosen=chosen,
            motifs=motifs,
            stable=stable,
            delta=best["cp"] - lines[1]["cp"] if len(lines) > 1 else None,
            material=_material_diff(b, b.turn),
            legal=b.legal_moves.count(),
        ),
    )


def run(connect, game_id, mode):
    with ENGINE_LOCK, connect() as db:
        row = db.execute(
            "SELECT record FROM history_games WHERE id=?", (game_id,)
        ).fetchone()
        if not row:
            return
        g = json.loads(row[0])
        depth = CONFIG[mode]
        if g["headers"]["Result"] not in ("1-0", "0-1", "1/2-1/2"):
            raise ValueError("Unfinished game")
        b = chess.Board(g["start"])
        side = g["side"] == "White"
        engine = None
        try:
            engine = chess.engine.SimpleEngine.popen_uci(executable(), timeout=30)
            version = engine.id["name"]
            progress = 0
            for i, uci in enumerate(g["moves"]):
                move = b.parse_uci(uci)
                if b.turn == side:
                    check = db.execute(
                        "SELECT status FROM analysis_jobs WHERE game_id=?", (game_id,)
                    ).fetchone()
                    if not check or check[0] == "cancelled":
                        return
                    cache = hashlib.sha256(
                        json.dumps(
                            [
                                "history-2",
                                version,
                                CONFIG,
                                mode,
                                g["start"],
                                g["moves"][: i + 1],
                                b.fen(),
                            ]
                        ).encode()
                    ).hexdigest()
                    if not db.execute(
                        "SELECT 1 FROM game_positions WHERE game_id=? AND ply=? AND cache_key=?",
                        (game_id, i, cache),
                    ).fetchone():
                        data = analyze(engine, b, move, depth)
                        if not db.execute(
                            "SELECT 1 FROM analysis_jobs WHERE game_id=? AND status='running'",
                            (game_id,),
                        ).fetchone():
                            return
                        phase = (
                            "endgame"
                            if len(b.piece_map()) <= 12
                            else "opening"
                            if b.fullmove_number <= 10
                            else "middlegame"
                        )
                        clock = g["clocks"][i - 2] if i >= 2 else None
                        duration = None
                        tc = g["headers"].get("TimeControl", "")
                        if (
                            clock is not None
                            and g["clocks"][i] is not None
                            and tc.replace("+", "").isdigit()
                        ):
                            duration = max(
                                0,
                                clock
                                - g["clocks"][i]
                                + (int(tc.split("+")[1]) if "+" in tc else 0),
                            )
                        data["evidence"]["time_pressure"] = (
                            clock < CONFIG["pressure_seconds"]
                            if clock is not None
                            else None
                        )
                        fields = dict(
                            game_id=game_id,
                            ply=i,
                            fen=b.fen(),
                            played=uci,
                            phase=phase,
                            remaining=clock,
                            duration=duration,
                            engine=version,
                            cache_key=cache,
                            analyzed_at=stamp(),
                            **{
                                k: data[k]
                                for k in (
                                    "best",
                                    "before_cp",
                                    "after_cp",
                                    "loss",
                                    "expected_loss",
                                    "depth",
                                )
                            },
                            evidence=json.dumps(data["evidence"]),
                        )
                        cols = ",".join(fields)
                        updates = ",".join(f"{k}=excluded.{k}" for k in fields)
                        pid = db.execute(
                            f"INSERT INTO game_positions({cols}) VALUES ({','.join('?' for _ in fields)}) ON CONFLICT(game_id,ply) DO UPDATE SET {updates} RETURNING id",
                            tuple(fields.values()),
                        ).fetchone()[0]
                        db.execute(
                            "INSERT OR REPLACE INTO mistakes VALUES (?,?,?,?,?,?)",
                            (
                                pid,
                                data["severity"],
                                data["kind"],
                                json.dumps(sorted(data["evidence"]["motifs"])),
                                data["confidence"],
                                stamp(),
                            ),
                        )
                    progress += 1
                    db.execute(
                        "UPDATE analysis_jobs SET progress=? WHERE game_id=?",
                        (progress, game_id),
                    )
                    db.commit()
                b.push(move)
            db.execute(
                "UPDATE analysis_jobs SET status='complete' WHERE game_id=? AND status='running'",
                (game_id,),
            )
        except Exception as exc:
            db.rollback()
            db.execute(
                "UPDATE analysis_jobs SET status='failed',error=? WHERE game_id=?",
                (type(exc).__name__ + " • resume analysis", game_id),
            )
        finally:
            if engine:
                engine.quit()
