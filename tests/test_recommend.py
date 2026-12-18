import json
import sqlite3
from contextlib import closing

import pytest

from src.recommend import init_history, load_catalog, main, recommend, record


@pytest.fixture
def catalog_file(tmp_path):
    path = tmp_path / "catalog.csv"
    path.write_text(
        "PuzzleId,Rating,Themes\n00001,1500,fork short\n00002,1500,pin short\n00003,1520,fork short\n00004,1800,fork\n"
    )
    return path


def test_cli_persistence_and_isolation(catalog_file, tmp_path, capsys):
    def run(player, *args):
        main(
            [
                "--csv",
                str(catalog_file),
                "--db",
                str(tmp_path / "db.sqlite"),
                "--player",
                player,
                *args,
            ]
        )
        return json.loads(capsys.readouterr().out)

    suggest = ("suggest", "--rating", "1500", "--limit", "2")
    initial = run("a", *suggest)
    assert [p["puzzle_id"] for p in initial] == ["00001", "00002"]
    run("a", "record", "00001", "missed")
    changed = run("a", *suggest)
    assert [p["puzzle_id"] for p in changed] == ["00003", "00002"]
    assert "fork" in changed[0]["reason"]
    assert run("b", *suggest) == initial
    run("a", "record", "00001", "solved")
    assert run("a", *suggest)[0]["puzzle_id"] == "00002"
    assert run("b", "suggest", "--rating", "1800")[0]["puzzle_id"] == "00004"


def test_exhaustion_and_invalid_inputs(catalog_file):
    catalog = load_catalog(catalog_file)
    with closing(sqlite3.connect(":memory:")) as db:
        init_history(db)
        with pytest.raises(ValueError, match="Unknown"):
            record(db, catalog, "a", "missing", False)
        for rating, limit in [(0, 5), (1500, -1)]:
            with pytest.raises(ValueError):
                recommend(db, catalog, "a", rating, limit)
        for pid in catalog:
            record(db, catalog, "a", pid, True)
        assert recommend(db, catalog, "a", 1500) == []
        assert len(recommend(db, catalog, "b", 1500)) == 4


@pytest.mark.parametrize(
    "data",
    [
        "Rating\n1500",
        "PuzzleId,Rating,Themes\na,0,pin",
        "PuzzleId,Rating,Themes\na,1000,pin\na,1500,fork",
    ],
)
def test_bad_catalog(tmp_path, data):
    path = tmp_path / "bad.csv"
    path.write_text(data)
    with pytest.raises(ValueError):
        load_catalog(path)
