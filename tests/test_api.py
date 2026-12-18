import sqlite3
from fastapi.testclient import TestClient
from app.api import create_app
from app.game import advance
from src.catalog import Puzzle
from src.practice import init_history
import pytest

P = Puzzle(
    1500,
    frozenset(["pin"]),
    "6k1/p4ppp/1b6/8/8/3Q4/5PPP/4R1K1 b - - 0 1",
    "a7a6 d3d8 b6d8 e1e8",
)


def test_api(tmp_path):
    path = tmp_path / "practice.sqlite"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE interactions(event_id INTEGER PRIMARY KEY,player,source,puzzle,attempted_at,solved,puzzle_rating,elo_before,elo_after,themes_before)"
        )
        init_history(db)
        init_history(db)
        assert "duration" in {
            r[1] for r in db.execute("pragma table_info(interactions)")
        }
    api = TestClient(create_app(path, {"a": P, "b": P}, demo=False))
    assert api.get("/health").status_code == 200
    u = {"player": "t"}
    assert api.post("/users", json=u).json()["elo"] == 1500
    sid = api.post("/sessions", json=u).json()["id"]
    rows = api.get("/users/t/recommendations", params={"session": sid}).json()
    assert len(rows) == 2 and not rows[0]["analysis"]
    assert api.get("/users/t/statistics").json()["history"] == []

    def begin(i):
        res = api.post("/attempts", json={"impression": rows[i]["impression"]}).json()
        assert "solution" not in res and " w " in res["fen"]
        return "/attempts/" + res["id"]

    key = begin(0)
    assert api.get(key + "/review").status_code == 409
    assert (
        api.post(key + "/hints", json={"request_id": "hint", "ply": 1}).json()["hint"]
        == "d3"
    )

    def move(uci, ply=1, request_id="a"):
        return api.post(
            key + "/moves", json=dict(uci=uci, ply=ply, request_id=request_id)
        )

    assert move("a1a8").status_code == 422
    assert move("d3d8").json()["ply"] == 3
    assert move("e1e8", 3, "b").json()["status"] == "solved"
    assert move("e1e8", 3, "b").status_code == 200
    assert move("e1e8", 3, "c").status_code == 409
    assert api.get(key + "/review").json()["delta"] == 16
    key = begin(1)
    assert move("d3d4").json()["status"] == "missed"
    assert len(api.get("/users/t/reviews").json()) == 2
    assert len(api.get("/users/t/statistics").json()["history"]) == 2
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(outcome) FROM impressions").fetchone()[0] == 2
        assert db.execute("SELECT sum(hints) FROM interactions").fetchone()[0] == 1


@pytest.mark.parametrize(
    "fen,setup,move",
    [
        ("4k3/8/8/8/8/8/8/4K2R b K - 0 1", "e8e7", "e1g1"),
        ("4k3/P7/8/8/8/8/8/4K3 b - - 0 1", "e8e7", "a7a8n"),
        ("4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1", "d7d5", "e5d6"),
    ],
)
def test_special(fen, setup, move):
    assert (
        advance(Puzzle(1, frozenset(), fen, setup + " " + move), 1, move)[1] == "solved"
    )


def test_demo_isolated_and_seeded_once(tmp_path):
    path = tmp_path / "demo.sqlite"
    catalog = {str(n): P for n in range(16)}
    for _ in range(2):
        client = TestClient(create_app(path, catalog, demo=True))
        client.post("/users", json={"player": "demo", "source": "real"})
        assert not client.get("/users/demo/statistics").json()["history"]
        assert (
            len(client.get("/users/demo/statistics?source=simulated").json()["history"])
            == 4
        )
