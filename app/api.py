"""Local, single-household API. Profile names are not authentication."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import os
import uuid
import json
import logging
import time
from contextlib import contextmanager
from typing import Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from src.personalization import snapshot, priorities
from src.migrations import migrate, emit
from src.practice import init_history, profile, create_profile, append_result
from src.catalog import load_catalog
from src.user_features import State, events
from src.ranking import rank, ALGORITHMS, DEFAULT
from src.retrieval import Index
from src.reviews import init_reviews, schedule
from src.solve_model import load
from src.simulate import simulate
from app.game import position, advance


def utc():
    return datetime.now(timezone.utc)


def uid():
    return uuid.uuid4().hex


def require(value, detail, status=404):
    if not value:
        raise HTTPException(status, detail)
    return value


class User(BaseModel):
    player: str = Field(min_length=1, max_length=50, pattern=r"^[a-zA-Z0-9_-]+$")
    source: Literal["real", "simulated"] = "real"
    rating: int = Field(default=1500, ge=100, le=4000)


class Profile(BaseModel):
    player: str
    source: str
    initial_elo: float
    elo: float
    skills: dict


class Key(BaseModel):
    id: str


class Start(BaseModel):
    impression: str


class Action(BaseModel):
    request_id: str = Field(min_length=1, max_length=100)
    ply: int = Field(ge=1)
    uci: str = ""


class Game(BaseModel):
    id: str
    fen: str
    ply: int
    status: str
    hint: str | None = None
    last: str | None = None
    started: str


class Result(BaseModel):
    connection: str | None = None
    rating: int
    themes: list[str]
    delta: float
    duration: float
    due: str | None
    frames: list[str]
    solution: list[str]
    reason: str


class Item(BaseModel):
    version: str
    id: str
    impression: str
    probability: float
    target: float
    rating: int
    reason: str
    position: int
    analysis: dict | None = None


class Stats(BaseModel):
    history: list[dict]
    skills: dict
    elo: float
    source: str


class Review(BaseModel):
    puzzle: str
    last_at: str
    next_at: str
    outcome: str
    total: int
    streak: int
    due: bool


def setup(db):
    init_history(db)
    init_reviews(db)
    db.executescript("""
 CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,player TEXT,source TEXT,created TEXT);
 CREATE TABLE IF NOT EXISTS impressions(id TEXT PRIMARY KEY,session TEXT,player TEXT,source TEXT,puzzle TEXT,
 created TEXT,algorithm TEXT,version TEXT,position INTEGER,sources TEXT,score REAL,probability REAL,reason TEXT,outcome TEXT);
 CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY,impression TEXT UNIQUE,started TEXT,ply INTEGER,status TEXT,
 hints INTEGER DEFAULT 0,fen TEXT,delta REAL,duration REAL,due TEXT,last TEXT);
 CREATE TABLE IF NOT EXISTS actions(game TEXT,request TEXT,response TEXT, PRIMARY KEY(game,request));
 """)


def create_app(path=None, catalog=None, model=None, demo=True):
    api = FastAPI(title="ChessSense")
    path = Path(path or os.getenv("CHESS_DB", "data/app.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    catalog = catalog or load_catalog(
        Path(os.getenv("CHESS_CATALOG", "fixtures/demo.csv"))
    )
    index = Index(catalog)
    model_path = Path(os.getenv("CHESS_MODEL", "artifacts/run/model.joblib"))
    if model is None and model_path.exists():
        model = load(model_path)

    @contextmanager
    def connect():
        db = sqlite3.connect(path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    with connect() as db:
        setup(db)
        migrate(db)
        # Single-process local service. A prior process cannot resume background work.
        db.execute(
            "UPDATE sync_jobs SET status='interrupted',completed=? WHERE status='running'",
            (utc().isoformat(),),
        )
        db.execute(
            "UPDATE connected_accounts SET status='interrupted' WHERE status='running'"
        )
        db.execute(
            "UPDATE analysis_jobs SET status='interrupted' WHERE status='running'"
        )
        if (
            demo
            and not db.execute(
                "SELECT 1 FROM profiles WHERE player='demo' AND source='simulated'"
            ).fetchone()
        ):
            simulate(
                db,
                catalog,
                users=1,
                attempts=min(32, max(1, len(catalog) // 4)),
                scenario="mixed",
                seed=731,
                single_player="demo",
            )
            for row in db.execute(
                "SELECT * FROM interactions WHERE source='simulated' AND player='demo'"
            ):
                schedule(
                    db,
                    "demo",
                    "simulated",
                    row["puzzle"],
                    datetime.fromisoformat(row["attempted_at"]),
                    row["solved"],
                    row["hints"],
                )

    @api.middleware("http")
    async def log(request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        logging.getLogger("uvicorn.error").info(
            json.dumps(
                dict(
                    method=request.method,
                    route=str(request.scope.get("route")),
                    status=response.status_code,
                    ms=round(1000 * (time.perf_counter() - start), 2),
                )
            )
        )
        return response

    @api.get("/health")
    def health() -> dict:
        return dict(
            status="ok",
            catalog=len(catalog),
            model=model["report"]["version"] if model else "elo-v1",
        )

    @api.post("/users")
    def user(u: User) -> Profile:
        with connect() as db:
            create_profile(db, u.player, u.rating, u.source)
            return profile(db, u.player, u.source)

    @api.get("/users")
    def users() -> list[dict]:
        with connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT player,source FROM profiles ORDER BY player"
                )
            ]

    @api.post("/sessions")
    def session(u: User) -> Key:
        with connect() as db:
            create_profile(db, u.player, u.rating, u.source)
            key = uid()
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?,?)",
                (key, u.player, u.source, utc().isoformat()),
            )
            return Key(id=key)

    @api.get("/users/{player}/profile")
    def info(player: str, source: str = "real") -> Profile:
        with connect() as db:
            try:
                return profile(db, player, source)
            except ValueError:
                raise HTTPException(404, "Unknown profile")

    @api.get("/users/{player}/statistics")
    def stats(player: str, source: str = "real") -> Stats:
        data = info(player, source)
        with connect() as db:
            return Stats(
                source=source,
                elo=data["elo"],
                skills=data["skills"],
                history=[
                    dict(r)
                    for r in db.execute(
                        "SELECT puzzle,puzzle_rating,attempted_at,solved,duration,hints,elo_after FROM interactions WHERE player=? AND source=? ORDER BY attempted_at,event_id",
                        (player, source),
                    )
                ],
            )

    @api.get("/users/{player}/reviews")
    def reviews(player: str, source: str = "real") -> list[Review]:
        with connect() as db:
            return [
                Review(**dict(row), due=row["next_at"] <= utc().isoformat())
                for row in db.execute(
                    "SELECT * FROM reviews WHERE player=? AND source=? ORDER BY next_at",
                    (player, source),
                )
            ]

    @api.get("/users/{player}/recommendations")
    def suggest(
        player: str,
        session: str,
        source: str = "real",
        algorithm: str = "mmr",
        mode: Literal[
            "adaptive", "review", "weakness", "challenge", "exploration"
        ] = "adaptive",
        target: float = 0.7,
        diversity: float = 0.25,
        exploration: int = 1,
        spaced: bool = True,
        objective: Literal[
            "balanced", "otb", "calculation", "defense", "endgame", "mistakes"
        ] = "balanced",
        weighting: Literal["fixed", "count", "theme", "confidence"] = "fixed",
        origin: int = 0,
        theme: str = "",
        dynamic: bool = False,
        analysis: bool = False,
        size: int = 10,
    ) -> list[Item]:
        require(
            algorithm in ALGORITHMS
            and 0 < target < 1
            and 0 <= diversity <= 1
            and 1 <= size <= 50
            and 0 <= exploration <= 50,
            "Invalid ranking parameters",
            422,
        )
        with connect() as db:
            require(
                db.execute(
                    "SELECT 1 FROM sessions WHERE id=? AND player=? AND source=?",
                    (session, player, source),
                ).fetchone(),
                "Unknown session",
            )
            decision = utc()
            state = State(profile(db, player, source)["initial_elo"])
            for e in events(db, source, player):
                if e["time"] > decision:
                    continue
                state.observe(e, json.loads(e["themes_before"]))
            due = [
                r.puzzle
                for r in (
                    Review(**dict(row), due=True)
                    for row in db.execute(
                        "SELECT * FROM reviews WHERE player=? AND source=? AND next_at<=? ORDER BY next_at",
                        (player, source, decision.isoformat()),
                    )
                )
                if spaced or mode == "review"
            ]
            bundle = model if model and model["report"]["source"] == source else None
            previous = (
                [
                    r[0]
                    for r in db.execute(
                        "SELECT puzzle_id FROM practice_events WHERE session_id=? AND event_type='puzzle_displayed' ORDER BY event_id",
                        (session,),
                    )
                ]
                if not analysis
                else []
            )
            reserved = (
                {
                    r[0]
                    for r in db.execute(
                        "SELECT puzzle FROM assessment_pool WHERE player=?", (player,)
                    )
                }
                if source == "real"
                else set()
            )
            for pid in [*previous, *reserved]:
                state.seen.setdefault(pid, 1)
            rows, _ = rank(
                index,
                state,
                decision,
                bundle,
                theme=theme,
                weighting=weighting,
                first_only=dynamic and not analysis,
                session=session,
                size=size,
                algorithm=algorithm,
                mode=mode,
                target=target,
                diversity=diversity,
                exploration=exploration,
                due=[i for i in due if i not in previous and i not in reserved],
                context=snapshot(db, player, decision, objective, origin)
                if source == "real" and algorithm == "mmr"
                else None,
                previous=previous[-5:],
            )
            result = []
            for r in rows[:1] if dynamic and not analysis else rows:
                key = uid()
                db.execute(
                    "INSERT INTO impressions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                    (
                        key,
                        session,
                        player,
                        source,
                        r["id"],
                        decision.isoformat(),
                        algorithm,
                        r["version"],
                        r["position"],
                        json.dumps(r["sources"]),
                        r["score"],
                        r["probability"],
                        r["reason"],
                    ),
                )
                if r["link"]:
                    similarity, pid = r["link"]
                    db.execute(
                        "INSERT INTO recommendation_links VALUES (?,?,?)",
                        (key, pid, similarity),
                    )
                emit(
                    db,
                    key,
                    "recommendation_generated",
                    analysis=analysis,
                    dynamic=dynamic,
                )
                result.append(
                    Item(**r, impression=key, analysis=r if analysis else None)
                )
            return result

    def find(db, key):
        return require(
            db.execute(
                "SELECT g.*,i.player,i.source,i.puzzle,i.session,i.reason,i.created,i.sources FROM games g JOIN impressions i ON i.id=g.impression WHERE g.id=?",
                (key,),
            ).fetchone(),
            "Unknown attempt",
        )

    def view(g, hint=None):
        return Game(**dict(g), hint=hint)

    @api.post("/attempts")
    def start(a: Start) -> Game:
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = require(
                db.execute(
                    "SELECT puzzle FROM impressions WHERE id=?", (a.impression,)
                ).fetchone(),
                "Unknown impression",
            )
            board, moves = position(catalog[row["puzzle"]], 1)
            db.execute(
                "INSERT OR IGNORE INTO games(id,impression,started,ply,status,fen,last) VALUES (?,?,?,1,'playing',?,?)",
                (uid(), a.impression, utc().isoformat(), board.fen(), moves[0]),
            )
            return view(
                db.execute(
                    "SELECT * FROM games WHERE impression=?", (a.impression,)
                ).fetchone()
            )

    @api.post("/attempts/{key}/display")
    def display(key: str) -> dict:
        with connect() as db:
            g = find(db, key)
            emit(db, g["impression"], "puzzle_displayed")
            shown = db.execute(
                "SELECT timestamp FROM practice_events WHERE recommendation_id=? AND event_type='puzzle_displayed'",
                (g["impression"],),
            ).fetchone()[0]
            return dict(id=key, displayed_at=shown)

    def act(key, a, hint=False):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            g = find(db, key)
            prior = db.execute(
                "SELECT response FROM actions WHERE game=? AND request=?",
                (key, a.request_id),
            ).fetchone()
            if prior:
                return Game.model_validate_json(prior[0])
            require(
                g["status"] == "playing" and g["ply"] == a.ply,
                "Attempt completed or stale move",
                409,
            )
            pid = g["puzzle"]
            p = catalog[pid]
            emit(db, g["impression"], "puzzle_displayed")
            shown = db.execute(
                "SELECT timestamp FROM practice_events WHERE recommendation_id=? AND event_type='puzzle_displayed'",
                (g["impression"],),
            ).fetchone()[0]
            emit(db, g["impression"], "attempt_started")
            kind = (
                "hint_requested"
                if hint
                else "puzzle_skipped"
                if a.uci == "skip"
                else "move_submitted"
            )
            if kind == "move_submitted":
                emit(db, g["impression"], "first_move")
            emit(db, g["impression"], kind, a.request_id, ply=a.ply, uci=a.uci)
            clue = None
            if hint:
                clue = p.moves.split()[a.ply][:2]
                db.execute("UPDATE games SET hints=hints+1 WHERE id=?", (key,))
            else:
                if a.uci == "skip":
                    ply, status, fen = a.ply, "skipped", None
                else:
                    try:
                        ply, status, fen = advance(p, a.ply, a.uci)
                    except ValueError:
                        raise HTTPException(422, "Illegal move")
                db.execute(
                    "UPDATE games SET ply=?,status=?,fen=?,last=? WHERE id=?",
                    (
                        ply,
                        status,
                        fen or g["fen"],
                        p.moves.split()[ply - 1] if status == "playing" else a.uci,
                        key,
                    ),
                )
                if status == "skipped":
                    elapsed = (utc() - datetime.fromisoformat(shown)).total_seconds()
                    db.execute(
                        "UPDATE games SET duration=?,delta=0 WHERE id=?", (elapsed, key)
                    )
                    db.execute(
                        "UPDATE impressions SET outcome='skipped' WHERE id=?",
                        (g["impression"],),
                    )
                elif status != "playing":
                    emit(db, g["impression"], "puzzle_completed", outcome=status)
                    if "review" in json.loads(g["sources"]):
                        emit(db, g["impression"], "review_completed", outcome=status)
                    player, src = g["player"], g["source"]
                    now = utc()
                    duration = (now - datetime.fromisoformat(shown)).total_seconds()
                    solved = status == "solved"
                    before = profile(db, player, src)["elo"]
                    after = append_result(
                        db,
                        catalog,
                        player,
                        pid,
                        solved,
                        source=src,
                        simulated_at=now if src == "simulated" else None,
                        session_id=g["session"],
                        presented_at=datetime.fromisoformat(shown),
                        decision_at=datetime.fromisoformat(g["created"]),
                        duration=duration,
                        hints=g["hints"],
                    )
                    due = schedule(
                        db,
                        player,
                        src,
                        pid,
                        now,
                        solved,
                        g["hints"],
                        DEFAULT["intervals"],
                    )
                    db.execute(
                        "UPDATE games SET delta=?,duration=?,due=? WHERE id=?",
                        (after - before, duration, due, key),
                    )
                    db.execute(
                        "UPDATE impressions SET outcome=? WHERE id=?",
                        (status, g["impression"]),
                    )
            result = view(find(db, key), clue)
            db.execute(
                "INSERT INTO actions VALUES (?,?,?)",
                (key, a.request_id, result.model_dump_json()),
            )
            return result

    @api.post("/attempts/{key}/moves")
    def move(key: str, a: Action) -> Game:
        return act(key, a)

    @api.post("/attempts/{key}/hints")
    def hint(key: str, a: Action) -> Game:
        return act(key, a, True)

    @api.get("/attempts/{key}/review")
    def review(key: str) -> Result:
        with connect() as db:
            g = find(db, key)
            require(g["status"] != "playing", "Finish attempt first", 409)
            p = catalog[g["puzzle"]]
            moves = p.moves.split()
            link = db.execute(
                """SELECT platform,category,ply FROM recommendation_links l JOIN game_positions p ON p.id=l.position_id JOIN history_games h ON h.id=p.game_id WHERE l.impression=?""",
                (g["impression"],),
            ).fetchone()
            return Result(
                connection=f"Similar to ply {link['ply'] + 1} in your {link['platform']} {link['category']} game"
                if link
                else None,
                **dict(g),
                rating=p.rating,
                themes=sorted(p.motifs),
                solution=moves[1:],
                frames=[position(p, i)[0].fen() for i in range(1, len(moves) + 1)],
            )

    @api.get("/history/{player}/tactics")
    def tactics(player: str, otb: bool = False):
        with connect() as db:
            rows = priorities(snapshot(db, player, utc(), "otb" if otb else "balanced"))
            focus = next((r["theme"] for r in rows if r["proficiency"] < 0.5), None)
            return dict(
                themes=rows,
                plan=[
                    dict(count=3, mode="adaptive", objective="balanced"),
                    dict(
                        count=5,
                        mode="weakness" if focus else "adaptive",
                        objective="otb" if otb else "mistakes" if focus else "balanced",
                        focus=focus,
                    ),
                    dict(count=2, mode="review", objective="balanced"),
                ],
            )

    @api.get("/models/metrics")
    def metrics() -> dict:
        return {
            p.stem: json.loads(p.read_text())
            for p in Path("reports/dev").glob("*.json")
        }

    from app.imports import routes

    routes(api, connect)
    from app.history import routes as historical

    historical(api, connect)
    from app.calculation import routes as calculation

    calculation(api, connect, catalog)
    from app.preparation import routes as preparation

    preparation(api, connect)
    return api
