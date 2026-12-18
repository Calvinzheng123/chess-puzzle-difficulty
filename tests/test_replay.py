import sqlite3
from contextlib import closing
import pytest
from src.practice import init_history
from src.catalog import Puzzle
from src.simulate import simulate
from src.user_features import replay, describe

CAT = {
    str(i): Puzzle(1000 + 40 * i, frozenset(["fork" if i % 2 else "pin"]))
    for i in range(30)
}


@pytest.mark.parametrize(
    "scenario", ["static", "specialist", "learning", "fatigue", "decay", "mixed"]
)
def test_replay(scenario):
    def sample():
        with closing(sqlite3.connect(":memory:")) as db:
            init_history(db)
            simulate(
                db, CAT, users=2, attempts=20, scenario=scenario, policy="preferred"
            )
            db.execute(
                "UPDATE interactions SET presented_at=NULL,attempted_at='2024-01-01T00:00:00+00:00'"
            )
            rows = list(replay(db, CAT, "simulated", describe(CAT)))
            db.execute("UPDATE interactions SET solved=1-solved WHERE event_id>=10")
            db.execute("UPDATE profiles SET elo=500")
            assert [x for _, x in rows[:10]] == [
                x for _, x in list(replay(db, CAT, "simulated", describe(CAT)))[:10]
            ]
            assert rows[0][1]["attempts"] == 0 and rows[19][1]["attempts"] == 19
            assert all(e["elo_before"] == x["elo"] for e, x in rows)
            return rows

    assert sample() == sample()


def test_shared_impressions_ignore_unfinished_moves():
    with closing(sqlite3.connect(":memory:")) as db:
        init_history(db)
        simulate(db, CAT, scenario="mixed", users=1, attempts=5)
        db.execute(
            "UPDATE interactions SET presented_at=(SELECT min(presented_at) FROM interactions)"
        )
        before = [x for _, x in replay(db, CAT, "simulated", describe(CAT))]
        db.execute("UPDATE interactions SET duration=999,hints=100,solved=1-solved")
        after = [x for _, x in replay(db, CAT, "simulated", describe(CAT))]
        assert before == after
        assert all(x["attempts"] == 0 for x in before)
