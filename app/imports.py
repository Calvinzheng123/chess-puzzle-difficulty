from datetime import date, datetime, timezone, timedelta
from urllib.parse import urlencode
import base64
import hashlib
import json
import os
import secrets
import time
from typing import Literal
from fastapi import BackgroundTasks, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from src.integrations import providers as remote
from src.integrations.pgn import save, stamp, split_games


class Options(BaseModel):
    username: str = ""
    platform: Literal["chess.com", "lichess"] = "chess.com"
    consent: bool = False
    since: date | None = None
    until: date | None = None
    limit: int | None = Field(100, ge=1)
    category: Literal["", "rapid", "blitz", "bullet", "daily", "classical"] = ""
    rated: bool | None = None
    incremental: bool = True


class PGN(BaseModel):
    text: str = Field(max_length=12_000_000)
    aliases: list[str] = []
    side: Literal["White", "Black"] | None = None
    corrections: dict[str, str] = {}
    category: str = "OTB classical"


class Control(BaseModel):
    confirm: bool = False
    days: int | None = Field(None, gt=0)


def secret(key, value=None):
    import keyring

    backend = keyring.get_keyring()
    if not type(backend).__module__.startswith(
        (
            "keyring.backends.macOS",
            "keyring.backends.Windows",
            "keyring.backends.SecretService",
        )
    ):
        raise RuntimeError("An OS credential store is required")
    service = "ChessSense.local"
    if value == "":
        return backend.delete_password(service, key)
    if value:
        return backend.set_password(service, key, value)
    return backend.get_password(service, key)


def register(db, player, platform, identity, verified=False, expires=None):
    name, external, ratings = identity
    return db.execute(
        """INSERT INTO connected_accounts VALUES(?,?,?,?,?,?,?,?,NULL,'ready',?,?)
 ON CONFLICT(player,platform,external_id,kind) DO UPDATE SET username=excluded.username,status='ready',ratings=excluded.ratings,expires=excluded.expires RETURNING id""",
        (
            secrets.token_hex(16),
            player,
            platform,
            name,
            external,
            "oauth" if verified else "public",
            verified,
            stamp(),
            json.dumps(ratings),
            expires,
        ),
    ).fetchone()[0]


def sync(connect, account, job, options):
    errors = []
    added = skipped = 0
    status = "complete"
    with connect() as db:
        a = db.execute(
            "SELECT * FROM connected_accounts WHERE id=?", (account,)
        ).fetchone()
        if not a:
            return
        try:
            token = None
            if a["verified"]:
                token = secret(account)
                if not token or time.time() >= a["expires"]:
                    raise remote.ProviderError("Reconnect Lichess")
            identity = remote.identity(a["platform"], a["username"], token)
            if identity[1] != a["external_id"]:
                raise remote.ProviderError("Provider identity changed")
            db.execute(
                "UPDATE connected_accounts SET username=?,ratings=? WHERE id=?",
                (identity[0], json.dumps(identity[2]), account),
            )
            db.commit()
            begin = (
                int(
                    datetime.combine(
                        options.since, datetime.min.time(), timezone.utc
                    ).timestamp()
                    * 1000
                )
                if options.since
                else 0
            )
            end = (
                int(
                    datetime.combine(
                        options.until, datetime.max.time(), timezone.utc
                    ).timestamp()
                    * 1000
                )
                if options.until
                else int(time.time() * 1000)
            )
            if (
                options.incremental
                and not options.since
                and not options.until
                and not options.category
                and options.rated is None
                and a["last_sync"]
            ):
                begin = max(
                    begin,
                    int(
                        (
                            datetime.fromisoformat(a["last_sync"]) - timedelta(days=1)
                        ).timestamp()
                        * 1000
                    ),
                )

            def progress():
                db.execute(
                    "UPDATE sync_jobs SET imported=?,skipped=? WHERE id=?",
                    (added, skipped, job),
                )
                db.commit()

            for ext, raw, category, played in remote.games(
                a["platform"],
                identity[0],
                begin,
                end,
                options.limit,
                options.category,
                options.rated,
            ):
                try:
                    n = save(
                        db,
                        a["player"],
                        a["platform"],
                        raw,
                        category,
                        [identity[0], a["username"]],
                        external=ext,
                        account=account,
                        played=played,
                    )
                    added += n
                    skipped += 1 - n
                except ValueError:
                    skipped += 1
                    errors.append("Game failed PGN or player validation")
                progress()
            if token:
                latest = db.execute(
                    "SELECT max(attempted_at) FROM external_puzzle_attempts WHERE account_id=?",
                    (account,),
                ).fetchone()[0]
                since = (
                    int(datetime.fromisoformat(latest).timestamp() * 1000)
                    if latest and options.incremental and a["last_sync"]
                    else 0
                )
                for row in remote.activity(token, since):
                    p = row["puzzle"]
                    n = db.execute(
                        """INSERT INTO external_puzzle_attempts(account_id,player,platform,puzzle,attempted_at,solved,rating,themes,metadata,imported_at)
                VALUES (?,?,'lichess',?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                        (
                            account,
                            a["player"],
                            p["id"],
                            remote.iso(row["date"]),
                            row["win"],
                            p.get("rating"),
                            json.dumps(p.get("themes")),
                            json.dumps(row),
                            stamp(),
                        ),
                    ).rowcount
                    added += n
                    skipped += 1 - n
                    if (added + skipped) % 100 == 0:
                        progress()
                progress()
        except Exception as exc:
            status = "failed"
            errors.append(
                str(exc)
                if isinstance(exc, remote.ProviderError)
                else "Sync interrupted. Retry or reconnect."
            )
        db.execute(
            "UPDATE sync_jobs SET completed=?,status=?,imported=?,skipped=?,errors=? WHERE id=?",
            (stamp(), status, added, skipped, json.dumps(errors[:25]), job),
        )
        db.execute(
            "UPDATE connected_accounts SET status=?,last_sync=CASE WHEN ?='complete' THEN ? ELSE last_sync END WHERE id=?",
            (
                status,
                status
                if not (
                    options.since
                    or options.until
                    or options.category
                    or options.rated is not None
                    or errors
                )
                else "filtered",
                db.execute(
                    "SELECT started FROM sync_jobs WHERE id=?", (job,)
                ).fetchone()[0],
                account,
            ),
        )


def routes(api, connect):
    pending = {}
    redirect = os.getenv(
        "LICHESS_REDIRECT_URI", "http://127.0.0.1:5173/api/lichess/callback"
    )
    client = os.getenv("LICHESS_CLIENT_ID", "chesssense-local")

    def real(db, player):
        if not db.execute(
            "SELECT 1 FROM profiles WHERE player=? AND source='real'", (player,)
        ).fetchone():
            raise HTTPException(404, "Create a real local profile first")

    def owner(db, player, key):
        row = db.execute(
            "SELECT * FROM connected_accounts WHERE id=? AND player=?", (key, player)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Account not found")
        return row

    @api.post("/history/{player}/pgn")
    def upload(player: str, p: PGN):
        errors = []
        added = skipped = 0
        with connect() as db:
            real(db, player)
            for i, raw in enumerate(split_games(p.text), 1):
                try:
                    n = save(
                        db,
                        player,
                        "pgn",
                        raw,
                        p.category,
                        p.aliases,
                        p.side,
                        p.corrections,
                    )
                    added += n
                    skipped += 1 - n
                except ValueError as exc:
                    errors.append(f"Game {i}: {exc}")
        if not (added or skipped or errors):
            errors.append("No PGN found")
        return dict(imported=added, skipped=skipped, errors=errors)

    @api.get("/history/{player}/accounts")
    def accounts(player: str):
        with connect() as db:
            real(db, player)
            return dict(
                accounts=[
                    dict(r)
                    for r in db.execute(
                        """SELECT a.*,(SELECT count(*) FROM history_games WHERE account_id=a.id) games,(SELECT count(*) FROM external_puzzle_attempts WHERE account_id=a.id) puzzles FROM connected_accounts a WHERE player=?""",
                        (player,),
                    )
                ],
                jobs=[
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM sync_jobs WHERE player=? ORDER BY started DESC LIMIT 8",
                        (player,),
                    )
                ],
            )

    @api.post("/history/{player}/public")
    def public(player: str, p: Options):
        if not p.consent:
            raise HTTPException(400, "Confirm public profile lookup")
        with connect() as db:
            real(db, player)
            try:
                return {
                    "id": register(
                        db, player, p.platform, remote.identity(p.platform, p.username)
                    )
                }
            except remote.ProviderError as e:
                raise HTTPException(422, str(e)) from None
            except Exception:
                raise HTTPException(502, "Invalid provider response") from None

    @api.post("/history/{player}/authorize")
    def authorize(player: str, p: Options, response: Response):
        if not p.consent:
            raise HTTPException(400, "Consent required")
        with connect() as db:
            real(db, player)
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        pending[state] = (player, verifier, time.time() + 600)
        response.set_cookie(
            "chess_state", state, max_age=600, httponly=True, samesite="lax"
        )
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        return {
            "url": remote.LICHESS
            + "/oauth?"
            + urlencode(
                dict(
                    client_id=client,
                    redirect_uri=redirect,
                    response_type="code",
                    scope="puzzle:read",
                    state=state,
                    code_challenge=challenge,
                    code_challenge_method="S256",
                )
            )
        }

    @api.get("/lichess/callback")
    def callback(request: Request, state: str = "", code: str = ""):
        if not secrets.compare_digest(
            state.encode(), request.cookies.get("chess_state", "").encode()
        ):
            raise HTTPException(400, "Session mismatch")
        entry = pending.pop(state, None)
        if not entry or entry[2] < time.time() or not code:
            raise HTTPException(400, "Authorization expired or denied")
        try:
            data = remote.request(
                remote.LICHESS + "/api/token",
                method="POST",
                data=dict(
                    client_id=client,
                    redirect_uri=redirect,
                    code=code,
                    code_verifier=entry[1],
                    grant_type="authorization_code",
                ),
            ).json()
            token = data["access_token"]
            ident = remote.identity("lichess", "", token)
            with connect() as db:
                key = register(
                    db,
                    entry[0],
                    "lichess",
                    ident,
                    True,
                    time.time() + int(data["expires_in"]),
                )
                secret(key, token)
        except Exception:
            raise HTTPException(
                400, "Connection failed. Check consent and OS keyring."
            ) from None
        result = RedirectResponse("/", 303, headers={"Referrer-Policy": "no-referrer"})
        result.delete_cookie("chess_state")
        return result

    @api.post("/history/{player}/sync/{key}")
    def start(player: str, key: str, p: Options, tasks: BackgroundTasks):
        if not p.consent:
            raise HTTPException(400, "Confirm import")
        if p.since and p.until and p.since > p.until:
            raise HTTPException(422, "Invalid date range")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = owner(db, player, key)
            if row["status"] in ("running", "disconnected"):
                raise HTTPException(409, "Busy or disconnected")
            job = secrets.token_hex(12)
            db.execute(
                "INSERT INTO sync_jobs(id,player,platform,account_id,started,status) VALUES (?,?,?,?,?,'running')",
                (job, player, row["platform"], key, stamp()),
            )
            db.execute(
                "UPDATE connected_accounts SET status='running' WHERE id=?", (key,)
            )
            tasks.add_task(sync, connect, key, job, p)
            return {"job": job}

    @api.post("/history/{player}/disconnect/{key}")
    def disconnect(player: str, key: str):
        with connect() as db:
            a = owner(db, player, key)
            if a["status"] == "running":
                raise HTTPException(409, "Sync in progress")
            if a["verified"] and a["status"] != "disconnected":
                token = secret(key)
                if token:
                    try:
                        remote.request(
                            remote.LICHESS + "/api/token", token, method="DELETE"
                        )
                    except remote.ProviderError as exc:
                        if "expired" not in str(exc):
                            raise HTTPException(
                                502, "Revocation failed, retry"
                            ) from None
                    secret(key, "")
            db.execute(
                "UPDATE connected_accounts SET status='disconnected' WHERE id=?", (key,)
            )
        return {"disconnected": True}

    @api.post("/history/{player}/remove/{key}")
    def remove(player: str, key: str, p: Control):
        if not p.confirm:
            raise HTTPException(400, "Confirm removal")
        with connect() as db:
            real(db, player)
            if key == "pgn":
                db.execute(
                    "DELETE FROM history_games WHERE player=? AND platform='pgn'",
                    (player,),
                )
            else:
                if owner(db, player, key)["status"] != "disconnected":
                    raise HTTPException(409, "Disconnect first")
                db.execute(
                    "DELETE FROM connected_accounts WHERE player=? AND id=?",
                    (player, key),
                )
        return {"removed": True}

    @api.post("/history/{player}/retention")
    def retention(player: str, p: Control):
        if not p.confirm or not p.days:
            raise HTTPException(400, "Confirm retention period")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=p.days)).isoformat()
        with connect() as db:
            real(db, player)
            db.execute("INSERT OR REPLACE INTO retention VALUES(?,?)", (player, p.days))
            for table in ("history_games", "external_puzzle_attempts"):
                db.execute(
                    f"DELETE FROM {table} WHERE player=? AND imported_at<?",
                    (player, cutoff),
                )
        return {"days": p.days}

    @api.get("/history/{player}/export")
    def export(player: str):
        with connect() as db:
            real(db, player)
            data = {
                t: [
                    dict(r)
                    for r in db.execute(
                        f"SELECT * FROM {t} WHERE player=?"
                        + (" AND source='real'" if native else ""),
                        (player,),
                    )
                ]
                for native, tables in [
                    (
                        True,
                        (
                            "profiles",
                            "interactions",
                            "skills",
                            "reviews",
                            "impressions",
                            "calculations",
                        ),
                    ),
                    (
                        False,
                        (
                            "connected_accounts",
                            "preparation",
                            "plan_days",
                            "history_games",
                            "external_puzzle_attempts",
                            "sync_jobs",
                        ),
                    ),
                ]
                for t in tables
            }
            for key, sql in {
                "practice_events": "SELECT * FROM practice_events WHERE user_id=? AND data_source='real'",
                "positions": "SELECT p.*,m.* FROM game_positions p JOIN history_games h ON p.game_id=h.id JOIN mistakes m ON p.id=m.position_id WHERE h.player=?",
                "analysis_jobs": "SELECT j.* FROM analysis_jobs j JOIN history_games h ON j.game_id=h.id WHERE h.player=?",
                "recommendation_links": "SELECT l.* FROM recommendation_links l JOIN impressions i ON i.id=l.impression WHERE i.player=? AND i.source='real'",
                "games": "SELECT g.* FROM games g JOIN impressions i ON i.id=g.impression WHERE i.player=? AND i.source='real'",
            }.items():
                data[key] = [dict(r) for r in db.execute(sql, (player,))]
            return data
