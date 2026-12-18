"""All player events here are temporary test fixtures."""

from contextlib import closing
import json
from hashlib import sha256
import sqlite3
import pytest

from src.catalog import sample_catalog, catalog_stats
from src.practice import init_history, profile, record, expected_score, create_profile
from src.recommend import load_catalog, recommend
from src.simulate import simulate


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "puzzles.csv"
    path.write_text(
        "PuzzleId,FEN,Moves,Rating,Themes\n"
        + "".join(
            f"00{i},3qk3/8/8/8/8/8/8/R3K3 b - - 0 1,d8d1 a1d1,{rating},{tags}\n"
            for i, (rating, tags) in enumerate(
                [
                    (1500, "fork pin"),
                    (1499, "skewer"),
                    (1520, "fork"),
                    (1650, "pin"),
                    (1900, ""),
                    (1000, "mate"),
                ]
            )
        )
    )
    return path


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        init_history(conn)
        yield conn


def test_sample_replay_and_queries(source, tmp_path):
    out = tmp_path / "sample.parquet"
    sample_catalog(source, out, 4, 7)
    first = load_catalog(out)
    lines = source.read_text().splitlines()
    source.write_text("\n".join([lines[0], *reversed(lines[1:])]))
    sample_catalog(source, out, 4, 7)
    assert first == load_catalog(out) and len(first) == 4
    sample_catalog(source, out, 4, 8)
    # Different seeds can pick the same subset. Verify the exact seeded ordering.
    for seed, sample in [(7, first), (8, load_catalog(out))]:
        ordered = sorted(
            load_catalog(source),
            key=lambda pid: sha256(f"{seed}:{pid}".encode()).digest(),
        )
        assert list(sample) == ordered[:4]
    sample_catalog(source, out, 6)
    assert load_catalog(out) == load_catalog(source)
    stats = catalog_stats(out)
    assert stats["themes"] == {"fork": 2, "pin": 2, "skewer": 1, "mate": 1}
    assert (stats["count"], stats["min_rating"], stats["max_rating"]) == (6, 1000, 1900)
    with pytest.raises(ValueError):
        sample_catalog(source, out, 7)
    assert len(load_catalog(out)) == 6


def test_skill_snapshots_and_cold_start(db, source):
    catalog = load_catalog(source)
    assert expected_score(1500, 1500) == 0.5
    assert expected_score(1900, 1500) == pytest.approx(10 / 11)
    assert recommend(db, catalog, "p")[0]["puzzle_id"] == "000"
    assert profile(db, "p")["skills"] == {}
    assert record(db, catalog, "p", "000", False) == 1484
    state = profile(db, "p")
    assert state["skills"]["fork"]["elo"] == state["skills"]["pin"]["elo"] == 1484
    before = json.loads(
        db.execute("SELECT themes_before FROM interactions").fetchone()[0]
    )
    assert before == {"fork": 1500, "pin": 1500}
    assert recommend(db, catalog, "p", 1500, baseline="rating")[0]["puzzle_id"] == "001"
    assert (
        recommend(db, catalog, "p", 1500, baseline="history")[0]["puzzle_id"] == "002"
    )
    record(db, catalog, "p", "002", True)
    new = profile(db, "p")
    assert new["elo"] > 1484 and new["skills"]["fork"]["elo"] > 1484
    assert new["skills"]["pin"] == state["skills"]["pin"]
    assert db.execute(
        "SELECT elo_before FROM interactions WHERE event_id=2"
    ).fetchone() == (1484,)
    assert recommend(db, catalog, "new", 1900)[0]["puzzle_id"] == "004"
    assert profile(db, "new")["elo"] == 1900


def test_rollback(db, source):
    with db:
        create_profile(db, "p")
    db.execute(
        """CREATE TRIGGER fail BEFORE INSERT ON interactions BEGIN
        SELECT RAISE(ABORT, 'failure'); END"""
    )
    with pytest.raises(sqlite3.IntegrityError):
        record(db, load_catalog(source), "p", "000", True)
    assert profile(db, "p")["elo"] == 1500
    assert profile(db, "p")["skills"] == {}


def test_simulation_reproducible_and_isolated(db, source):
    catalog = load_catalog(source)
    params = dict(
        users=2, attempts=4, seed=9, min_skill=1200, max_skill=1400, theme_spread=100
    )
    result = simulate(db, catalog, **params)
    assert result["source"] == "simulated" and result["interactions"] == 8
    query = "SELECT * FROM interactions ORDER BY event_id"
    rows = db.execute(query).fetchall()
    assert len(rows) == 8 and all(r[2] == "simulated" for r in rows)
    assert rows[0][4] < rows[1][4]
    with closing(sqlite3.connect(":memory:")) as replay:
        init_history(replay)
        simulate(replay, dict(reversed(list(catalog.items()))), **params)
        assert rows == replay.execute(query).fetchall()
    with pytest.raises(ValueError):
        simulate(db, catalog, **params)
    with pytest.raises(ValueError):
        simulate(db, catalog, attempts=7)
    player = "sim-9-0"
    assert len(recommend(db, catalog, player, limit=10, source="simulated")) == 2
    assert len(recommend(db, catalog, player, limit=10)) == 6
    simulated = profile(db, player, "simulated")
    record(db, catalog, player, "000", True)
    assert profile(db, player)["elo"] == 1516
    assert profile(db, player, "simulated") == simulated
    assert db.execute(
        "SELECT count(*) FROM interactions WHERE source='real'"
    ).fetchone() == (1,)


def test_event_time_and_source_guards(db, source):
    from datetime import datetime, timezone

    catalog = load_catalog(source)
    when = datetime(2020, 1, 1, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        record(db, catalog, "a", "000", True, simulated_at=when)
    with pytest.raises(ValueError):
        record(db, catalog, "a", "000", True, source="simulated")
    record(db, catalog, "a", "000", True, source="simulated", simulated_at=when)
    with pytest.raises(ValueError, match="precedes"):
        record(
            db,
            catalog,
            "a",
            "001",
            False,
            source="simulated",
            simulated_at=when.replace(year=2019),
        )
    assert db.execute(
        "SELECT source, count(*) FROM interactions GROUP BY source"
    ).fetchall() == [("simulated", 1)]
    assert profile(db, "a", "simulated")["elo"] == 1516
