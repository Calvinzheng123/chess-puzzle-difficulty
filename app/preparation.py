"""Local tournament plans and optional matched assessment sets."""

from datetime import date, timedelta, datetime, timezone
from statistics import median
import json
from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from src.personalization import priorities, snapshot


class Plan(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    event: date
    control: str = Field(min_length=1, max_length=40)
    minutes: int = Field(ge=5, le=240)
    days: list[int] = Field(min_length=1, max_length=7)
    objective: Literal["defense", "calculation", "endgame", "otb", "mistakes"]


class Change(BaseModel):
    action: Literal["rest", "move", "done", "undo"]
    to: date | None = None


def owner(db, player):
    row = db.execute(
        "SELECT elo FROM profiles WHERE player=? AND source='real'", (player,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Create a real profile first")
    return row[0]


def assessment(db, player, catalog, used):
    rows = db.execute(
        "SELECT puzzle,slot,exercise FROM assessment_pool WHERE player=? ORDER BY slot",
        (player,),
    ).fetchall()
    if not rows:
        center = owner(db, player)
        # Reserve four weeks of three positions each on explicit opt-in.
        available = set(catalog) - used
        for band, offset in enumerate([-200, 0, 200]):
            picks = sorted(
                available, key=lambda k: (abs(catalog[k].rating - center - offset), k)
            )[:4]
            if len(picks) < 4 or any(
                abs(catalog[k].rating - center - offset) > 150 for k in picks
            ):
                raise HTTPException(
                    409, "Insufficient fresh positions in the assessment bands"
                )
            for week, k in enumerate(picks):
                db.execute(
                    "INSERT INTO assessment_pool VALUES(?,?,?,NULL)",
                    (player, k, week * 3 + band),
                )
                available.remove(k)
        return assessment(db, player, catalog, used)
    week = date.today() - timedelta(days=date.today().weekday())
    count = db.execute(
        "SELECT count(*) FROM assessment_pool a JOIN calculations c ON a.exercise=c.id WHERE a.player=? AND c.started>=?",
        (player, week.isoformat()),
    ).fetchone()[0]
    if count >= 3:
        raise HTTPException(409, "Weekly set issued. Return next week.")
    for k, slot, exercise in rows:
        if not exercise and k in catalog and k not in used:
            return k
    raise HTTPException(409, "No unseen assessment positions remain")


def routes(api, connect):
    root = "/preparation/{player}"

    @api.post(root)
    def save(player: str, p: Plan):
        today = date.today()
        if (
            any(d not in range(7) for d in p.days)
            or not 1 <= (p.event - today).days <= 365
        ):
            raise HTTPException(
                422, "Choose training days and a future tournament within one year"
            )
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            owner(db, player)
            now = datetime.now(timezone.utc)
            profile = priorities(snapshot(db, player, now, "otb"))
            tasks = []
            if db.execute(
                "SELECT 1 FROM reviews WHERE player=? AND source='real' AND next_at<=?",
                (player, now.isoformat()),
            ).fetchone():
                tasks.append(
                    ("review", "Spaced reviews were due when the plan was built")
                )
            if profile and profile[0]["proficiency"] < 0.5:
                tasks.append(("weakness", "Current priority · " + profile[0]["theme"]))
            acc = db.execute(
                "SELECT avg(hit) FROM (SELECT json_extract(grade,'$.first') hit FROM calculations WHERE player=? AND source='real' AND submitted IS NOT NULL ORDER BY submitted DESC LIMIT 10)",
                (player,),
            ).fetchone()[0]
            if acc is not None and acc < 0.7:
                tasks.append(
                    (
                        "calculation",
                        "First moves in recent calculation practice need attention",
                    )
                )
            tasks.append((p.objective, "Your focus for " + p.control))
            if any(r["missed"] for r in profile):
                tasks.append(("mistakes", "Revisit patterns missed in analyzed games"))
            if db.execute(
                "SELECT 1 FROM game_positions p JOIN history_games g ON g.id=p.game_id JOIN analysis_jobs j ON j.game_id=g.id WHERE g.player=? AND p.depth>=10 AND j.status='complete' AND json_extract(evidence,'$.stable')=1 AND json_extract(evidence,'$.legal')>1",
                (player,),
            ).fetchone():
                tasks.append(("mixed", "Choose a move from your own games"))
            tasks.extend(
                [
                    ("calculation", "Calculate both sides before moving"),
                    ("endgame", "Practice reduced material"),
                    ("defense", "Look for defensive resources"),
                ]
            )
            db.execute(
                "INSERT OR REPLACE INTO preparation VALUES(?,?)",
                (player, p.model_dump_json()),
            )
            db.execute(
                "DELETE FROM plan_days WHERE player=? AND day>=? AND done=0",
                (player, today.isoformat()),
            )
            i = 0
            for d in range((p.event - today).days):
                day = today + timedelta(days=d)
                if day.weekday() not in p.days:
                    continue
                task, why = (
                    tasks[i % len(tasks)]
                    if (p.event - day).days > 1
                    else ("balanced", "Light tactical maintenance before the event")
                )
                db.execute(
                    "INSERT OR IGNORE INTO plan_days VALUES (?,?,?,?,0)",
                    (player, day.isoformat(), task, why),
                )
                i += 1
            if not i:
                raise HTTPException(422, "No selected days before the event")
            return {"scheduled": i}

    @api.post(root + "/{day}")
    def change(player: str, day: date, p: Change):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            owner(db, player)
            args = (player, day.isoformat())
            if p.action == "move":
                event = db.execute(
                    "SELECT json_extract(settings,'$.event') FROM preparation WHERE player=?",
                    (player,),
                ).fetchone()
                if (
                    not p.to
                    or p.to < date.today()
                    or not event
                    or p.to.isoformat() >= event[0]
                ):
                    raise HTTPException(422, "Choose an open day before the tournament")
                result = db.execute(
                    "UPDATE OR IGNORE plan_days SET day=? WHERE player=? AND day=? AND done=0",
                    (p.to.isoformat(), *args),
                )
            elif p.action == "rest":
                result = db.execute(
                    "UPDATE plan_days SET task='rest',reason='Planned recovery' WHERE player=? AND day=? AND done=0",
                    args,
                )
            else:
                result = db.execute(
                    "UPDATE plan_days SET done=? WHERE player=? AND day=?",
                    (int(p.action == "done"), *args),
                )
            if not result.rowcount:
                raise HTTPException(409, "Day unavailable or already occupied")
            return {"updated": True}

    @api.get(root)
    def read(player: str, days: Literal["7", "30", "90", "all"] = "30"):
        with connect() as db:
            owner(db, player)
            config = db.execute(
                "SELECT settings FROM preparation WHERE player=?", (player,)
            ).fetchone()
            cutoff = (
                ""
                if days == "all"
                else (
                    datetime.now(timezone.utc) - timedelta(days=int(days))
                ).isoformat()
            )
            grades = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT grade FROM calculations c JOIN assessment_pool a ON a.exercise=c.id WHERE a.player=? AND c.submitted>=?",
                    (player, cutoff),
                )
            ]
            attempts = db.execute(
                "SELECT count(*),avg(solved) FROM interactions WHERE player=? AND source='real' AND attempted_at>=?",
                (player, cutoff),
            ).fetchone()
            # First repeat in each elapsed-day bucket. Use all history to find
            # the initial exposure, then restrict the measured outcome window.
            repeats = {d: {} for d in (7, 14, 30)}
            starts = {}
            for key, when, solved in db.execute(
                "SELECT puzzle,attempted_at,solved FROM interactions WHERE player=? AND source='real' ORDER BY attempted_at,event_id",
                (player,),
            ):
                t = datetime.fromisoformat(when)
                lag = (t - starts.setdefault(key, t)).days
                if lag in repeats and when >= cutoff:
                    repeats[lag].setdefault(key, solved)
            # A later opportunity requires a strictly later known game date.
            missed = {}
            conversion = []
            for played, kind, motifs in db.execute(
                """SELECT h.played_at,m.kind,m.motifs FROM history_games h JOIN analysis_jobs a ON h.id=a.game_id JOIN game_positions p ON h.id=p.game_id JOIN mistakes m ON m.position_id=p.id WHERE h.player=? AND a.status='complete' AND m.kind!='unknown' AND h.played_at NOT LIKE '%?%' ORDER BY h.played_at,p.ply""",
                (player,),
            ):
                tags = json.loads(motifs)
                if not played or len(played) < 10:
                    continue
                if played >= cutoff and any(
                    t in missed and missed[t] < played for t in tags
                ):
                    conversion.append(kind == "executed")
                if kind != "executed":
                    for t in tags:
                        missed.setdefault(t, played)
            observed = [r["first"] for r in grades if r["first"] is not None]

            def rate(rows):
                return sum(rows) / len(rows) if rows else None

            themes = {
                t: rate(
                    [
                        g["first"]
                        for g in grades
                        if t in g["themes"] and g["first"] is not None
                    ]
                )
                for t in sorted({t for g in grades for t in g["themes"]})
            }
            return dict(
                retention={
                    d: dict(n=len(v), rate=rate(v.values())) for d, v in repeats.items()
                },
                later=dict(
                    opportunities=len(conversion),
                    misses=len(conversion) - sum(conversion),
                    conversion=rate(conversion),
                ),
                today=date.today(),
                settings=json.loads(config[0]) if config else None,
                schedule=[
                    dict(r)
                    for r in db.execute(
                        "SELECT day,task,reason,done FROM plan_days WHERE player=? ORDER BY day",
                        (player,),
                    )
                ],
                attempts=attempts[0],
                success=attempts[1],
                assessment=len(grades),
                first=rate(observed),
                seconds=median([r["elapsed"] for r in grades]) if grades else None,
                depth=median([r["prefix"] for r in grades]) if grades else None,
                themes=themes,
            )
