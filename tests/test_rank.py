from datetime import datetime, timedelta, timezone
import sqlite3
import joblib
import pytest
from src.retrieval import Index, target_rating
from src.ranking import rank
from src.catalog import Puzzle
from src.user_features import State
from src.reviews import init_reviews, schedule


def test_candidates(tmp_path):
    cat = {
        str(i): Puzzle(1300 + i, frozenset(["pin" if i % 2 else "fork"]))
        for i in range(20)
    }
    state = State()
    now = datetime.now(timezone.utc)
    assert target_rating(1500, 0.7) == pytest.approx(1352.81, abs=0.1)
    with pytest.raises(ValueError):
        target_rating(1, 0)
    for i in ("0", "2", "4"):
        state.observe(
            dict(
                solved=False,
                puzzle_rating=1300,
                puzzle=i,
                session_id="a",
                time=now,
                hints=0,
                duration=2,
            ),
            cat[i].motifs,
        )
    for backend in ("sklearn", "auto"):
        idx = Index(cat, backend)
        idx.save(tmp_path / "index")
        assert joblib.load(tmp_path / "index").ids == idx.ids
        pool, meta = idx.candidates(state)
        assert len(pool) == 17 and not state.seen.keys() & pool.keys()
        assert meta["overlap"] > 0 and meta["counts"]["weakness"] > 0
        rows, _ = rank(idx, state, now, size=4, max_theme=2, diversity=0.9)
        assert len(rows) == 4 and rows[0]["themes"] != rows[1]["themes"]
        assert all(
            0 <= r["score"] <= 1 and all(0 <= v <= 1 for v in r["components"].values())
            for r in rows
        )
        assert rank(idx, state, now, mode="review", due=["0"])[0][0]["id"] == "0"


def test_schedule():
    db = sqlite3.connect(":memory:")
    init_reviews(db)
    now = datetime.now(timezone.utc)
    for days in [1, 2, 5, 14, 30]:
        due = schedule(db, "u", "real", "p", now, days != 1, days == 2)
        assert datetime.fromisoformat(due) == now + timedelta(days=days)
    db.close()
