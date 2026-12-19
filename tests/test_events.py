import sqlite3
from fastapi.testclient import TestClient
from app.api import create_app
from src.catalog import load_catalog
from pathlib import Path


def test_display_is_not_generation(tmp_path):
    path = tmp_path / "db"
    c = TestClient(
        create_app(path, load_catalog(Path("fixtures/demo.csv")), demo=False)
    )
    sid = c.post("/sessions", json={"player": "test"}).json()["id"]

    def get():
        return c.get(
            "/users/test/recommendations", params={"session": sid, "dynamic": True}
        ).json()[0]

    rec = get()
    game = c.post("/attempts", json={"impression": rec["impression"]}).json()
    url = "/attempts/" + game["id"]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT event_type FROM practice_events").fetchall() == [
            ("recommendation_generated",)
        ]
        for _ in range(2):
            c.post(url + "/display")
        for _ in range(2):
            assert c.post(
                url + "/moves", json=dict(request_id="k", uci="skip", ply=1)
            ).is_success
        assert db.execute("SELECT count(*) FROM interactions").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM practice_events").fetchone()[0] == 4
        assert get()["id"] != rec["id"]


def test_batch_decision_cutoff_and_display(tmp_path):
    from src.user_features import replay, describe
    from datetime import datetime

    path = tmp_path / "db"
    cat = load_catalog(Path("fixtures/demo.csv"))
    c = TestClient(create_app(path, cat, demo=False))
    sid = c.post("/sessions", json={"player": "timing"}).json()["id"]

    def fetch(dynamic=False):
        return c.get(
            "/users/timing/recommendations", params=dict(session=sid, dynamic=dynamic)
        ).json()

    def solve(row):
        g = c.post("/attempts", json={"impression": row["impression"]}).json()
        url = "/attempts/" + g["id"]
        c.post(url + "/display")
        for ply, move in enumerate(cat[row["id"]].moves.split()[1::2]):
            body = dict(request_id=str(ply), ply=2 * ply + 1, uci=move)
            res = c.post(url + "/moves", json=body)
            assert (
                res.is_success
                and c.post(url + "/moves", json=body).json() == res.json()
            )
            if res.json()["status"] != "playing":
                break

    batch = fetch()
    solve(batch[0])
    solve(batch[1])
    solve(fetch(True)[0])
    with sqlite3.connect(path) as db:
        rows = db.execute(
            "SELECT decision_at,presented_at,attempted_at,duration FROM interactions ORDER BY event_id"
        ).fetchall()
        assert (
            len(rows) == 3
            and rows[0][0] == rows[1][0] < rows[0][2] < rows[1][1] < rows[2][0]
        )
        for decision, shown, done, duration in rows:
            assert decision < shown <= done
            assert (
                abs(
                    (
                        datetime.fromisoformat(done) - datetime.fromisoformat(shown)
                    ).total_seconds()
                    - duration
                )
                < 0.1
            )
        assert [f["attempts"] for _, f in replay(db, cat, "real", describe(cat))] == [
            0,
            0,
            2,
        ]
        assert (
            db.execute(
                "SELECT count(*) FROM practice_events WHERE event_type='first_move'"
            ).fetchone()[0]
            == 3
        )
