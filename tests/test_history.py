import chess
import pytest
from src import history_analysis as engine
from src.tactics import continuation_evidence
from fastapi.testclient import TestClient
from app.api import create_app


@pytest.fixture
def imported(tmp_path):
    c = TestClient(create_app(tmp_path / "db", demo=False))
    c.post("/users", json={"player": "test"})
    assert (
        c.post(
            "/history/test/pgn",
            json={
                "text": '[White "Sample"]\n[Black "Other"]\n[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1',
                "side": "White",
            },
        ).json()["imported"]
        == 1
    )
    return c


def test_missing(imported, monkeypatch):
    monkeypatch.setattr(engine, "executable", lambda: None)
    assert imported.post("/history/test/games/1/analyze").status_code == 503
    assert imported.get("/history/other/games/1").status_code == 404


def test_evidence():
    b = chess.Board("3k3r/p7/8/6N1/8/8/8/4K3 w - - 0 1")
    assert "fork" in continuation_evidence(b, ["g5f7", "d8e8", "f7h8"])
    assert not continuation_evidence(chess.Board(), ["e2e4", "e7e5", "g1f3"])


@pytest.mark.skipif(not engine.executable(), reason="requires Stockfish")
def test_analysis(imported):
    c = imported
    root = "/history/test/games"
    url = root + "/1"
    assert c.post(url + "/analyze?mode=quick").is_success
    status = c.get(root).json()[0]
    assert status["status"] == "complete", status
    g = c.get(url).json()
    assert len(g["frames"]) == 5 and g["san"][-1] == "Qh4#"
    p = g["positions"][-1]
    assert (
        p["severity"] == "blunder" and "mate" in p["motifs"] and p["kind"] == "allowed"
    ), p
    assert c.post(url + "/save/2").is_success
    assert c.post(url + "/analyze?mode=quick").is_success
    q = c.get(url).json()["positions"][-1]
    assert q["saved"] and q["analyzed_at"] == p["analyzed_at"]


@pytest.mark.skipif(not engine.executable(), reason="requires Stockfish")
def test_rank_from_history(imported):
    c = imported
    c.post("/history/test/games/1/analyze?mode=quick")
    rows = c.get("/history/test/tactics").json()["themes"]
    assert any(r["theme"] == "mate" and r["game"] > 0.5 for r in rows)
    assert not c.get("/history/other/tactics").json()["themes"]
    sid = c.post("/sessions", json={"player": "test"}).json()["id"]
    recs = c.get(
        "/users/test/recommendations",
        params=dict(session=sid, objective="otb", analysis=True),
    ).json()
    assert recs and "game" in recs[0]["analysis"]["components"]


@pytest.mark.skipif(not engine.executable(), reason="requires Stockfish")
def test_mixed(imported, monkeypatch):
    c = imported
    monkeypatch.setitem(engine.CONFIG, "deep", 11)
    assert c.post("/history/test/games/1/analyze?mode=deep").is_success
    root = "/calculations/test"
    x = c.post(root, json={"mixed": True}).json()
    assert "fen" in x, x
    b = chess.Board(x["fen"])
    grade = c.post(
        root + "/" + x["id"], json={"line": b.san(next(iter(b.legal_moves)))}
    ).json()
    assert grade["history"]["id"] == 1
    c.post("/history/test/remove/pgn", json={"confirm": True})
    assert c.get(root).json() == []


def test_attack_requires_immobilized_defender():
    # The pawn on e7 would take Nd6+, exposing the king to Re1.
    line = ["f5d6"]
    fixed = chess.Board("4k3/4p3/8/5N2/8/8/8/K3R3 w - - 0 1")
    assert fixed.is_valid()
    assert "pin" in continuation_evidence(fixed, line)
    fixed.remove_piece_at(chess.E1)
    assert "pin" not in continuation_evidence(fixed, line)
