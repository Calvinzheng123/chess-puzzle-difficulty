"""SQLite player skill state and append-only attempt snapshots."""

import json
import math
from datetime import datetime, timezone

DEFAULT_ELO = 1500
REAL = "real"
SIMULATED = "simulated"


def init_history(db):
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(
        """
    CREATE TABLE IF NOT EXISTS profiles (
        player TEXT NOT NULL CHECK(length(trim(player)) > 0),
        source TEXT NOT NULL CHECK(source IN ('real','simulated')),
        initial_elo REAL NOT NULL CHECK(initial_elo > 0),
        elo REAL NOT NULL CHECK(elo > 0),
        PRIMARY KEY(player,source)
    );
    CREATE TABLE IF NOT EXISTS skills (
        player TEXT NOT NULL, source TEXT NOT NULL, theme TEXT NOT NULL,
        elo REAL NOT NULL CHECK(elo > 0),
        attempts INTEGER NOT NULL, solved INTEGER NOT NULL,
        PRIMARY KEY(player,source,theme),
        FOREIGN KEY(player,source) REFERENCES profiles
    );
    CREATE TABLE IF NOT EXISTS interactions (
        event_id INTEGER PRIMARY KEY,
        player TEXT NOT NULL, source TEXT NOT NULL, puzzle TEXT NOT NULL,
        attempted_at TEXT NOT NULL,
        solved INTEGER NOT NULL CHECK(solved IN (0,1)),
        puzzle_rating INTEGER NOT NULL CHECK(puzzle_rating > 0),
        elo_before REAL NOT NULL, elo_after REAL NOT NULL,
        themes_before TEXT NOT NULL,
        FOREIGN KEY(player,source) REFERENCES profiles
    );
    CREATE INDEX IF NOT EXISTS interaction_history
        ON interactions(player,source,attempted_at,event_id);
    """
    )

    existing = {r[1] for r in db.execute("PRAGMA table_info(interactions)")}
    for name, kind in dict(
        presented_at="TEXT",
        decision_at="TEXT",
        session_id="TEXT",
        duration="REAL",
        hints="INTEGER DEFAULT 0",
        tries="INTEGER DEFAULT 1",
    ).items():
        if name not in existing:
            db.execute(f"ALTER TABLE interactions ADD COLUMN {name} {kind}")


def create_profile(db, player, rating=DEFAULT_ELO, source=REAL):
    if (
        not player.strip()
        or not math.isfinite(rating)
        or rating <= 0
        or source not in (REAL, SIMULATED)
    ):
        raise ValueError("Invalid player, source or initial rating")
    db.execute(
        """INSERT INTO profiles VALUES (?,?,?,?)
               ON CONFLICT(player,source) DO NOTHING""",
        (player, source, rating, rating),
    )


def profile(db, player, source=REAL):
    row = db.execute(
        "SELECT initial_elo,elo FROM profiles WHERE player=? AND source=?",
        (player, source),
    ).fetchone()
    if row is None:
        raise ValueError("Unknown player")
    skills = db.execute(
        "SELECT theme,elo,attempts,solved FROM skills WHERE player=? AND source=? ORDER BY theme",
        (player, source),
    )
    return dict(
        player=player,
        source=source,
        initial_elo=row[0],
        elo=row[1],
        skills={t: dict(elo=e, attempts=n, solved=s) for t, e, n, s in skills},
    )


def expected_score(elo, opponent):
    exponent = min(300, max(-300, (opponent - elo) / 400))
    return 1 / (1 + 10**exponent)


def update_elo(elo, opponent, solved):
    return max(1.0, elo + 32 * (int(solved) - expected_score(elo, opponent)))


def record(db, *args, **kwargs):
    with db:
        return append_result(db, *args, **kwargs)


def append_result(
    db,
    catalog,
    player,
    puzzle,
    solved,
    *,
    source=REAL,
    simulated_at=None,
    session_id=None,
    presented_at=None,
    decision_at=None,
    duration=None,
    hints=0,
    tries=1,
):
    """Commit a result and all its skill changes together. Real time comes from the clock."""
    if puzzle not in catalog or type(solved) is not bool:
        raise ValueError("Unknown puzzle or invalid outcome")
    if (source == SIMULATED) != (simulated_at is not None):
        raise ValueError("Only simulated events require an explicit time")
    item = catalog[puzzle]
    if hints < 0 or tries < 1 or (duration is not None and duration < 0):
        raise ValueError("Invalid telemetry")
    # The initial write takes SQLite's writer lock before reading current skill.
    create_profile(db, player, source=source)
    when = simulated_at or datetime.now(timezone.utc)
    if when.utcoffset() is None:
        raise ValueError("Expected timezone-aware event time")
    stamp = when.astimezone(timezone.utc).isoformat(timespec="microseconds")
    if presented_at is not None and (
        presented_at.utcoffset() is None or presented_at > when
    ):
        raise ValueError("Presentation must precede completion")
    if decision_at and (
        decision_at.utcoffset() is None or decision_at > (presented_at or when)
    ):
        raise ValueError("Decision must precede exposure")
    last = db.execute(
        "SELECT max(attempted_at) FROM interactions WHERE player=? AND source=?",
        (player, source),
    ).fetchone()[0]
    if last and stamp < last:
        raise ValueError("Attempt precedes existing history")
    state = profile(db, player, source)
    before = state["elo"]
    after = update_elo(before, item.rating, solved)
    themes = {}
    for theme in sorted(item.motifs):
        old = state["skills"].get(theme, {}).get("elo", before)
        themes[theme] = old
        db.execute(
            """INSERT INTO skills VALUES (?,?,?,?,1,?)
            ON CONFLICT(player,source,theme) DO UPDATE SET
            elo=excluded.elo, attempts=attempts+1, solved=solved+excluded.solved""",
            (player, source, theme, update_elo(old, item.rating, solved), solved),
        )
    db.execute(
        "UPDATE profiles SET elo=? WHERE player=? AND source=?",
        (after, player, source),
    )
    db.execute(
        """INSERT INTO interactions
        (player,source,puzzle,attempted_at,solved,puzzle_rating,elo_before,elo_after,themes_before,session_id,duration,hints,tries,presented_at,decision_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            player,
            source,
            puzzle,
            stamp,
            solved,
            item.rating,
            before,
            after,
            json.dumps(themes),
            session_id,
            duration,
            hints,
            tries,
            presented_at.isoformat() if presented_at else None,
            decision_at.isoformat() if decision_at else None,
        ),
    )
    return after
