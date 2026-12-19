import json
from typing import Literal
import chess
from fastapi import BackgroundTasks, HTTPException
from src import history_analysis as engine


def routes(api, connect):
    root = "/history/{player}/games"
    detail = root + "/{game}"

    def owned(db, player, game):
        row = db.execute(
            "SELECT record FROM history_games WHERE player=? AND id=?", (player, game)
        ).fetchone()
        if not row:
            raise HTTPException(404, "No such game")
        return json.loads(row[0])

    @api.get(root)
    def games(player: str):
        with connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    """SELECT g.id,platform,played_at,category,time_control,color,result,
            json_extract(record,'$.headers.White') white,json_extract(record,'$.headers.Black') black,
            json_extract(record,'$.headers.Event') event,status,progress,total,error,mode,
            count(CASE WHEN severity!='none' THEN 1 END) critical,round(avg(loss)) acpl
            FROM history_games g LEFT JOIN analysis_jobs j ON j.game_id=g.id
            LEFT JOIN game_positions p ON p.game_id=g.id LEFT JOIN mistakes m ON m.position_id=p.id
            WHERE player=? GROUP BY g.id ORDER BY played_at DESC,g.id DESC""",
                    (player,),
                )
            ]

    @api.get(detail)
    def replay(player: str, game: int):
        with connect() as db:
            g = owned(db, player, game)
            b = chess.Board(g["start"])
            frames = [b.fen()]
            san = []
            for u in g["moves"]:
                san.append(b.san(b.parse_uci(u)))
                b.push_uci(u)
                frames.append(b.fen())
            positions = [
                dict(
                    dict(r),
                    evidence=json.loads(r["evidence"]),
                    motifs=json.loads(r["motifs"]),
                )
                for r in db.execute(
                    "SELECT * FROM game_positions p JOIN mistakes m ON p.id=m.position_id WHERE p.game_id=? ORDER BY ply",
                    (game,),
                )
            ]
            return dict(**g, frames=frames, san=san, positions=positions)

    @api.post(detail + "/analyze")
    def queue(
        player: str,
        game: int,
        tasks: BackgroundTasks,
        mode: Literal["quick", "standard", "deep"] = "standard",
    ):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            g = owned(db, player, game)
            if not engine.executable():
                raise HTTPException(503, "Install Stockfish or configure STOCKFISH")
            b = chess.Board(g["start"])
            total = (len(g["moves"]) + int(b.turn == (g["side"] == "White"))) // 2
            if not db.execute(
                """INSERT INTO analysis_jobs VALUES (?,'running',0,?,?,NULL)
            ON CONFLICT(game_id) DO UPDATE SET status='running',progress=0,mode=excluded.mode,error=NULL WHERE status!='running'""",
                (game, total, mode),
            ).rowcount:
                raise HTTPException(409, "Analysis in progress")
        tasks.add_task(engine.run, connect, game, mode)
        return {"queued": True}

    @api.post(detail + "/cancel")
    def cancel(player: str, game: int):
        with connect() as db:
            owned(db, player, game)
            db.execute(
                "UPDATE analysis_jobs SET status='cancelled' WHERE game_id=? AND status='running'",
                (game,),
            )
            return {"ok": True}

    @api.post(detail + "/save/{ply}")
    def save(player: str, game: int, ply: int, saved: bool = True):
        with connect() as db:
            owned(db, player, game)
            if not db.execute(
                "UPDATE game_positions SET saved=? WHERE game_id=? AND ply=?",
                (saved, game, ply),
            ).rowcount:
                raise HTTPException(404, "Analyze this move first")
            return {"saved": saved}
