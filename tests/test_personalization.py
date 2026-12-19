import chess
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path
from app.api import create_app
from src.personalization import snapshot, representation, Similar
from src.retrieval import Index
from src.catalog import load_catalog


def test_asof(tmp_path):
    path = tmp_path / "db"
    create_app(path, demo=False)
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        for i, imported in enumerate(["2020", "2022"]):
            db.execute(
                "INSERT INTO external_puzzle_attempts(player,attempted_at,imported_at,solved,themes,puzzle) VALUES ('p','2020-12-31',?,?,?,?)",
                (imported, i, json.dumps(["fork"]), str(i)),
            )
        ctx = snapshot(db, "p", datetime(2021, 1, 1, tzinfo=timezone.utc))
        assert (
            ctx["seen"] == {"0"}
            and ctx["profile"]["fork"]["n"] == 1
            and ctx["profile"]["fork"]["weakness"] > 0.5
        )


def test_geometry():
    b = chess.Board()
    assert representation(b, [], "e2e4") == representation(b.mirror(), [], "e7e5")
    index = Index(load_catalog(Path("fixtures/demo.csv")), backend="sklearn")
    key = index.ids[0]
    p = index.catalog[key]
    b = chess.Board(p.fen)
    m = p.moves.split()
    b.push_uci(m[0])
    matches, excluded = Similar(index).query([(1, b.fen(), p.motifs, m[1])])
    assert key in excluded and matches
