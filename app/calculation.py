"""Only issued catalog or analyzed historical positions may be graded."""

from datetime import datetime
from typing import Literal
import json
import re
import secrets
import chess
import chess.engine
from fastapi import HTTPException
from pydantic import BaseModel, Field
from app.game import position
from src import history_analysis as analysis
from src.integrations.pgn import stamp
from src.retrieval import target_rating


class Start(BaseModel):
    weekly: bool = False
    source: Literal["simulated", "real"] = "real"
    seconds: Literal[0, 60, 180, 300, 600, 900] = 180
    mixed: bool = False
    saved: bool = False


class Answer(BaseModel):
    line: str = Field(min_length=1, max_length=500)
    evaluation: Literal["winning", "equal", "losing", "unsure"] = "unsure"


def parse(fen, line):
    b = chess.Board(fen)
    moves = []
    for token in re.sub(r"\b\d+\.(?:\.\.)?", "", line).split():
        try:
            m = b.parse_san(token)
            if not m or b.is_game_over():
                raise ValueError()
        except ValueError:
            raise HTTPException(
                422,
                f"Illegal or ambiguous SAN at ply {len(moves) + 1}. Include both sides' moves.",
            )
        moves.append(m.uci())
        b.push(m)
    if not 1 <= len(moves) <= 40:
        raise HTTPException(422, "Enter 1 to 40 plies")
    return moves


def reasonable(best, chosen):
    if best["mate"] is not None or chosen["mate"] is not None:
        if chosen["mate"] is None:
            return None
        if best["mate"] is None:
            return chosen["mate"] > 0
        if best["mate"] > 0:
            return 0 < chosen["mate"] <= best["mate"] + 2
        return chosen["mate"] > 0 or chosen["mate"] <= best["mate"]
    return best["cp"] - chosen["cp"] <= analysis.CONFIG["tolerance_cp"]


def replay(fen, moves):
    b = chess.Board(fen)
    frames = [fen]
    san = []
    for m in moves:
        san.append(b.san(b.parse_uci(m)))
        b.push_uci(m)
        frames.append(b.fen())
    return dict(frames=frames, san=san)


def grade(fen, reference, answer, mixed):
    moves = parse(fen, answer.line)
    prefix = 0
    for a, b in zip(reference, moves):
        if a != b:
            break
        prefix += 1
    conflict = prefix < min(len(reference), len(moves))
    checks = [True] * prefix + [None] * (len(moves) - prefix)
    alt = None
    estimate = None
    lines = []
    delta = None
    if analysis.executable():
        try:
            with (
                analysis.ENGINE_LOCK,
                chess.engine.SimpleEngine.popen_uci(analysis.executable()) as engine,
            ):
                b = chess.Board(fen)
                depth = analysis.CONFIG["standard"]
                lines = analysis.search(engine, b, depth)
                cp = lines[0]["cp"]
                estimate = "winning" if cp > 100 else "losing" if cp < -100 else "equal"
                if conflict:
                    for m in moves[:prefix]:
                        b.push_uci(m)
                    best = analysis.search(engine, b, depth)[0] if prefix else lines[0]
                    chosen = analysis.search(
                        engine, b, depth, b.parse_uci(moves[prefix])
                    )[0]
                    alt = reasonable(best, chosen)
                    delta = best["cp"] - chosen["cp"]
                    checks[prefix] = alt
                    b.push_uci(moves[prefix])
                    for i in range(prefix + 1, min(len(moves), prefix + 5)):
                        if checks[i - 1] is not True:
                            break
                        best = analysis.search(engine, b, depth)[0]
                        choice = analysis.search(
                            engine, b, depth, b.parse_uci(moves[i])
                        )[0]
                        checks[i] = reasonable(best, choice)
                        b.push_uci(moves[i])
        except (OSError, chess.engine.EngineError, TimeoutError):
            pass
    first = True if prefix else alt
    complete = prefix >= len(reference)
    verdict = (
        "Reference matched"
        if complete
        else "Partial variation"
        if not conflict
        else "Uncertain deviation"
        if alt is None
        else "Alternative first difference accepted"
        if alt
        else "Outside engine tolerance"
    )
    return dict(
        submitted=replay(fen, moves),
        reference=replay(fen, reference),
        first=first,
        checks=checks,
        prefix=prefix,
        depth=len(moves),
        defense=(prefix >= 2 if prefix != 1 else alt)
        if len(moves) >= 2 and len(reference) >= 2 and prefix
        else None,
        verdict=verdict,
        alternative=alt,
        delta=delta,
        credit=min(
            1, sum(x is True for x in checks) / (1 if mixed else len(reference))
        ),
        estimate=estimate,
        evaluation=answer.evaluation,
        accurate=answer.evaluation == estimate
        if estimate and answer.evaluation != "unsure"
        else None,
        lines=lines,
    )


def routes(api, connect, catalog):
    root = "/calculations/{player}"

    @api.post(root)
    def issue(player: str, a: Start):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            args = (player, a.source)
            row = db.execute(
                "SELECT elo FROM profiles WHERE player=? AND source=?", args
            ).fetchone()
            if not row:
                raise HTTPException(404, "Create a profile first")
            pid = None
            key = None
            if a.weekly and (a.mixed or a.source != "real"):
                raise HTTPException(
                    422, "Weekly assessments need real practice and catalog positions"
                )
            if a.mixed:
                if a.source != "real":
                    raise HTTPException(
                        400, "Import your own completed games in a real profile"
                    )
                item = db.execute(
                    """SELECT p.* FROM game_positions p JOIN history_games g ON p.game_id=g.id JOIN analysis_jobs j ON g.id=j.game_id WHERE g.player=? AND j.status='complete' AND p.depth>=? AND json_extract(evidence,'$.stable')=1 AND json_extract(evidence,'$.legal')>1 AND p.saved>=?
                ORDER BY (SELECT count(*) FROM calculations WHERE position_id=p.id),random() LIMIT 1""",
                    (player, analysis.CONFIG["min_training_depth"], int(a.saved)),
                ).fetchone()
                if not item:
                    raise HTTPException(
                        409,
                        "No qualifying positions. Analyze completed games in deep mode or remove the saved filter.",
                    )
                pid = item["id"]
                fen = item["fen"]
                ref = [item["best"]]
            else:
                used = {
                    r[0]
                    for r in db.execute(
                        """SELECT puzzle FROM calculations WHERE player=? AND source=? UNION SELECT puzzle FROM impressions WHERE player=? AND source=? UNION SELECT puzzle FROM external_puzzle_attempts WHERE player=? AND ?='real'""",
                        args * 3,
                    )
                }
                used.update(
                    r[0]
                    for r in db.execute(
                        "SELECT puzzle FROM interactions WHERE player=? AND source=?",
                        args,
                    )
                )
                if a.source == "real" and not a.weekly:
                    used.update(
                        r[0]
                        for r in db.execute(
                            "SELECT puzzle FROM assessment_pool WHERE player=?",
                            (player,),
                        )
                    )
                center = target_rating(row[0], 0.7)
                key = min(
                    (k for k in catalog if k not in used),
                    key=lambda k: abs(catalog[k].rating - center),
                    default=None,
                )
                if a.weekly:
                    from app.preparation import assessment

                    key = assessment(db, player, catalog, used)
                if not key:
                    raise HTTPException(409, "No fresh puzzles left")
                b, moves = position(catalog[key], 1)
                fen = b.fen()
                ref = moves[1:]
            token = secrets.token_urlsafe()
            now = stamp()
            db.execute(
                "INSERT INTO calculations VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL)",
                (token, *args, pid, key, fen, json.dumps(ref), now, a.seconds),
            )
            if a.weekly:
                db.execute(
                    "UPDATE assessment_pool SET exercise=? WHERE player=? AND puzzle=?",
                    (token, player, key),
                )
            return dict(id=token, fen=fen, started=now, seconds=a.seconds)

    @api.post(root + "/{key}")
    def submit(player: str, key: str, a: Answer):
        with connect() as db:
            r = db.execute(
                "SELECT * FROM calculations WHERE player=? AND id=?", (player, key)
            ).fetchone()
            if not r:
                raise HTTPException(404, "Unknown exercise")
            if r["grade"]:
                return json.loads(r["grade"])
            now = stamp()
            elapsed = (
                datetime.fromisoformat(now) - datetime.fromisoformat(r["started"])
            ).total_seconds()
            result = grade(
                r["fen"], json.loads(r["reference"]), a, bool(r["position_id"])
            )
            result.update(
                elapsed=elapsed, overtime=bool(r["seconds"] and elapsed > r["seconds"])
            )
            if r["position_id"]:
                link = db.execute(
                    """SELECT g.platform,g.category,g.id,p.ply,p.played,p.phase FROM game_positions p JOIN history_games g ON g.id=p.game_id WHERE p.id=?""",
                    (r["position_id"],),
                ).fetchone()
                if not link:
                    raise HTTPException(410, "Game removed")
                result["history"] = dict(link)
            else:
                result["themes"] = sorted(catalog[r["puzzle"]].motifs)
            if not db.execute(
                "UPDATE calculations SET submitted=?,grade=? WHERE id=? AND grade IS NULL",
                (now, json.dumps(result), key),
            ).rowcount:
                raise HTTPException(409, "Already submitted or removed")
            return result

    @api.get(root)
    def past(player: str, source: Literal["real", "simulated"] = "real"):
        with connect() as db:
            return [
                dict(date=r[0], **json.loads(r[1]))
                for r in db.execute(
                    "SELECT submitted,grade FROM calculations WHERE player=? AND source=? AND submitted IS NOT NULL ORDER BY submitted DESC LIMIT 20",
                    (player, source),
                )
            ]
