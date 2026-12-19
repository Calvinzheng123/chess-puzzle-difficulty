import chess
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.api import create_app
from app.calculation import parse, reasonable, grade, Answer
from src import history_analysis as engine


def test_legal():
    assert parse(chess.STARTING_FEN, "1.e4 e5 2. Nf3") == ["e2e4", "e7e5", "g1f3"]
    for s in ["--", "Qh5", "1. e4 e5 e4"]:
        with pytest.raises(HTTPException):
            parse(chess.STARTING_FEN, s)
    assert reasonable(dict(mate=2), dict(mate=3))
    assert not reasonable(dict(mate=1), dict(mate=-2))
    assert reasonable(dict(mate=2), dict(mate=None)) is None
    assert not reasonable(dict(cp=200, mate=None), dict(cp=110, mate=None))


def test_uncertain(monkeypatch):
    monkeypatch.setattr(engine, "executable", lambda: None)
    r = grade(chess.STARTING_FEN, ["e2e4", "e7e5"], Answer(line="d4"), False)
    assert r["first"] is None and r["verdict"] == "Uncertain deviation"
    r = grade(chess.STARTING_FEN, ["e2e4", "e7e5"], Answer(line="e4"), False)
    assert r["credit"] == 0.5 and r["first"]


def test_exercise(tmp_path):
    c = TestClient(create_app(tmp_path / "db", demo=False))
    c.post("/users", json={"player": "test"})
    root = "/calculations/test"
    assert c.post(root, json={"mixed": True}).status_code == 409
    r = c.post(root, json={}).json()
    assert set(r) == {"fen", "started", "seconds", "id"}
    b = chess.Board(r["fen"])
    san = b.san(next(iter(b.legal_moves)))
    url = root + "/" + r["id"]
    assert c.post(url, json={"line": "X"}).status_code == 422
    assert c.post(url.replace("test", "another"), json={"line": san}).status_code == 404
    result = c.post(url, json={"line": san}).json()
    assert result["reference"]["san"] and result["submitted"]["san"] == [san]
    if engine.executable():
        assert result["lines"]
    assert c.post(url, json={"line": "X"}).json() == result
    assert len(c.get(root).json()) == 1


@pytest.mark.parametrize(
    "fen,san,uci",
    [
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "O-O", "e1g1"),
        ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", "exd6", "e5d6"),
        ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a8=N", "a7a8n"),
    ],
)
def test_special_moves(fen, san, uci):
    assert parse(fen, san) == [uci]


def test_later_alternative_not_inferred(monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(engine, "executable", lambda: "engine")
    monkeypatch.setattr(
        chess.engine.SimpleEngine, "popen_uci", lambda _: nullcontext(object())
    )

    def search(e, b, d, move=None):
        return [dict(cp=-300 if move and move.uci() == "f7f6" else 10, mate=None)]

    monkeypatch.setattr(engine, "search", search)
    r = grade(
        chess.STARTING_FEN, ["e2e4", "e7e5", "g1f3"], Answer(line="d4 f6 e4"), False
    )
    assert r["checks"] == [True, False, None] and r["credit"] < 1
