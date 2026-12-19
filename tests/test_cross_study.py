from pathlib import Path
from src.cross_study import observed, experiment
from app.api import create_app
from fastapi.testclient import TestClient


def test_protocol():
    a = experiment(Path("fixtures/demo.csv"), users=2, horizon=3)
    assert a["source"] == "simulated" and len(a["rows"]) == 50
    assert {r["history"] for r in a["rows"]} == {0, 10, 50, 100, 250}
    assert all(r["n"] == 6 and 0 <= r["deviation"] <= 0.7 for r in a["rows"])


def test_observations(tmp_path):
    path = tmp_path / "db"
    c = TestClient(create_app(path))
    assert observed(path)["native"]["status"] == "insufficient evidence"
    sid = c.post("/sessions", json={"player": "case"}).json()["id"]
    item = c.get("/users/case/recommendations", params={"session": sid}).json()[0]
    game = c.post("/attempts", json={"impression": item["impression"]}).json()
    import chess

    b = chess.Board(game["fen"])
    for i in range(20):
        if game["status"] != "playing":
            break
        game = c.post(
            "/attempts/" + game["id"] + "/moves",
            json={
                "uci": next(iter(b.legal_moves)).uci(),
                "request_id": str(i),
                "ply": game["ply"],
            },
        ).json()
        b = chess.Board(game["fen"])
    assert observed(path, "case")["native"]["n"] == 1
    assert observed(path, "other")["players"] == 0


def test_priors():
    from src.gating import shares

    for mode in ("count", "confidence", "theme"):
        assert shares(mode, 0, 0, 0, 0, 0) == (0, 0, 1)
    assert shares("confidence", 0, 1, 0, 0.1, 0)[0] < 0.04
    assert shares("theme", 50, 1, 20, 1, 20)[1] > shares("theme", 50, 1, 2, 1, 2)[1]
