from datetime import timedelta


def init_reviews(db):
    db.execute("""CREATE TABLE IF NOT EXISTS reviews(
 player TEXT,source TEXT,puzzle TEXT,last_at TEXT,next_at TEXT,streak INTEGER,total INTEGER,outcome TEXT,
 PRIMARY KEY(player,source,puzzle))""")


def schedule(db, player, source, pid, now, solved, hints, intervals=(1, 2, 5, 14, 30)):
    prev = db.execute(
        "SELECT streak FROM reviews WHERE player=? AND source=? AND puzzle=?",
        (player, source, pid),
    ).fetchone()
    streak = ((prev or (0,))[0] + 1) if solved and not hints else 0
    outcome = "missed" if not solved else "hinted" if hints else "independent"
    days = intervals[0 if not solved else 1 if hints else min(4, streak + 1)]
    due = (now + timedelta(days=days)).isoformat()
    db.execute(
        """INSERT INTO reviews VALUES (?,?,?,?,?,?,1,?) ON CONFLICT(player,source,puzzle) DO UPDATE SET
 last_at=excluded.last_at,next_at=excluded.next_at,streak=excluded.streak,total=total+1,outcome=excluded.outcome""",
        (player, source, pid, now.isoformat(), due, streak, outcome),
    )
    return due
