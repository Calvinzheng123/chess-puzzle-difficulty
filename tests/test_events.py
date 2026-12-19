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
