import shutil

import chess
import pandas as pd
import pytest

from src.engine_features import stockfish
from src.features import (
    build_feature_matrix,
    extract_puzzle_structural_features as extract,
)

FEN = "6k1/p4ppp/1b6/8/8/3Q4/5PPP/4R1K1 b - - 0 1"
LINE = "a7a6 d3d8 b6d8 e1e8"


def test_modes_and_solver_turns():
    df = pd.DataFrame({"FEN": [FEN], "Moves": [LINE], "Rating": [1700]})
    original, _, _ = build_feature_matrix(df, tactical=False)
    full, _, _ = build_feature_matrix(df)
    assert original.shape == (1, 12) and full.shape == (1, 31)
    pd.testing.assert_frame_equal(original, full[original.columns])
    row = full.iloc[0]
    assert row.first_move_check == 1 and row.first_move_capture == 0
    assert row.forced_replies == row.mean_reply_choices == 1
    assert row.solver_quiet_moves == 0


def test_black_quiet_move_and_no_reply():
    stats = extract(chess.STARTING_FEN, "e2e4 e7e5")
    assert stats["solver_quiet_moves"] == 1
    assert stats["mean_solver_choices"] == 20
    assert stats["mean_reply_choices"] == stats["forced_replies"] == 0


def test_knight_fork_and_discovery():
    fork = extract("3k3r/p7/8/6N1/8/8/8/4K3 b - - 0 1", "a7a6 g5f7")
    assert fork["solver_forks"] == 1
    discovery = extract("4k3/p7/8/8/8/8/4B3/4R1K1 b - - 0 1", "a7a6 e2d3")
    assert discovery["solver_discovered_checks"] == 1


@pytest.mark.skipif(not shutil.which("stockfish"), reason="Stockfish unavailable")
def test_engine_cache_and_depth(tmp_path):
    cache = tmp_path / "search.sqlite"
    for depth, expected in [(3, 2), (3, 0), (4, 2)]:
        with stockfish("stockfish", depth, cache) as engine:
            result = extract(FEN, LINE, engine=engine)
            assert engine.searches == expected
            assert len(result) == 39
            assert 1 <= result["sf_mean_candidates"] <= 3
            assert 1 <= result["sf_max_stable_depth"] <= depth + 1
