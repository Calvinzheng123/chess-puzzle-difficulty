"""Unit tests for feature parsing, anti-leakage guarantees, and 5-fold Stage 1 OOF."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.data import LEAKY_COLUMNS, drop_leaky_columns, split_train_cal_test
from src.features import (
    STRUCTURAL_FEATURE_NAMES,
    build_feature_matrix,
    extract_puzzle_structural_features,
)
from src.stage1_banded import train_stage1_banded_models
from src.stage2_stacking import train_stage2_stacking
from src.stage3_calibration import fit_and_apply_stage3


def test_moves0_pushed_before_starting_features() -> None:
    """Verify Moves[0] (opponent's blunder) is pushed before extracting start features."""
    # Initial FEN has Black to move, not in check, Queen (9) vs White Rook (5).
    # Moves[0] = d8d1 puts White King on e1 in check with White to move.
    # Moves[1] = a1d1 captures the checking Queen.
    fen = "3qk3/8/8/8/8/8/8/R3K3 b - - 0 1"
    moves = "d8d1 a1d1"

    feats = extract_puzzle_structural_features(fen, moves)

    # After pushing d8d1, White is to move and is in check
    assert feats["side_to_move"] == 1.0
    assert feats["in_check_start"] == 1.0
    # White has only 3 legal responses to the d1 check (Kxd1, Kf2, Rxd1)
    assert feats["legal_moves_start"] == 3.0
    # Solver (White) material 5 minus opponent (Black) material 9 = -4
    assert feats["material_diff"] == -4.0
    assert feats["piece_count"] == 4.0
    assert feats["solution_len"] == 1.0
    assert feats["total_plies"] == 1.0
    assert feats["capture_ratio"] == 1.0
    assert feats["check_ratio"] == 0.0
    assert feats["ends_in_mate"] == 0.0


def test_queen_sac_and_mate_features() -> None:
    """Verify queen sacrifice / material swing and checkmate replay detection."""
    # Back-rank mate with Queen sacrifice on d8:
    # Moves[0] = a7a6 (Black blunder), Moves[1] = d3d8 (Qd8+),
    # Moves[2] = b6d8 (Bxd8), Moves[3] = e1e8 (Re8#)
    fen = "6k1/p4ppp/1b6/8/8/3Q4/5PPP/4R1K1 b - - 0 1"
    moves = "a7a6 d3d8 b6d8 e1e8"
    feats = extract_puzzle_structural_features(fen, moves)

    assert feats["solution_len"] == 2.0
    assert feats["total_plies"] == 3.0
    assert feats["queen_sac_or_material_swing"] >= 9.0
    assert feats["ends_in_mate"] == 1.0
    assert feats["check_ratio"] > 0.0


def test_anti_leakage_and_success_prob_summary() -> None:
    """Verify leaky columns are dropped and success_prob* summary stats are computed."""
    df = pd.DataFrame(
        {
            "PuzzleId": ["p1", "p2"],
            "FEN": [
                "3qk3/8/8/8/8/8/8/R3K3 b - - 0 1",
                "6k1/p4ppp/8/q7/8/3Q4/5PPP/4R1K1 b - - 0 1",
            ],
            "Moves": ["d8d1 a1d1", "a7a6 d3d8 a5d8 e1e8"],
            "Rating": [1100.0, 1850.0],
            "RatingDeviation": [75.0, 80.0],
            "Popularity": [95, 90],
            "NbPlays": [1000, 2000],
            "Themes": ["hangingPiece", "mateIn2"],
            "GameUrl": ["https://lichess.org/1", "https://lichess.org/2"],
            "OpeningTags": ["Sicilian", "French"],
            "success_prob_rapid_1050": [0.8, 0.1],
            "success_prob_rapid_1450": [0.9, 0.3],
            "success_prob_rapid_1850": [1.0, 0.5],
        }
    )

    sanitized = drop_leaky_columns(df)
    for col in LEAKY_COLUMNS:
        assert col not in sanitized.columns

    X, y, _ = build_feature_matrix(sanitized)
    forbidden = LEAKY_COLUMNS | {"Rating", "FEN", "Moves", "PGN"}
    assert forbidden.isdisjoint(set(X.columns))

    for col in STRUCTURAL_FEATURE_NAMES:
        assert col in X.columns

    for stat_col in ("mean_fail_prob", "std_prob", "min_prob", "max_prob"):
        assert stat_col in X.columns

    assert np.isclose(X.loc[0, "mean_fail_prob"], 1.0 - 0.9)
    assert np.isclose(X.loc[0, "min_prob"], 0.8)
    assert np.isclose(X.loc[0, "max_prob"], 1.0)
    assert np.allclose(y, [1100.0, 1850.0])


def test_stage1_oof_zero_overlap_and_end_to_end() -> None:
    """Verify Stage 1 5-fold CV has zero train/val index overlap and runs end-to-end."""
    rng = np.random.default_rng(42)
    n_samples = 160

    # Create synthetic structural features across all 4 Elo bands
    ratings = np.concatenate(
        [
            rng.uniform(800, 1290, size=40),
            rng.uniform(1300, 1495, size=40),
            rng.uniform(1500, 1695, size=40),
            rng.uniform(1700, 2200, size=40),
        ]
    )
    X = pd.DataFrame(
        {
            "solution_len": np.clip(np.round((ratings - 600) / 350), 1, 6),
            "total_plies": np.clip(np.round((ratings - 600) / 180), 1, 11),
            "side_to_move": rng.integers(0, 2, size=n_samples).astype(float),
            "piece_count": rng.integers(6, 28, size=n_samples).astype(float),
            "material_diff": rng.normal(0.0, 3.0, size=n_samples),
            "legal_moves_start": rng.integers(5, 45, size=n_samples).astype(float),
            "in_check_start": rng.integers(0, 2, size=n_samples).astype(float),
            "capture_ratio": rng.uniform(0.0, 1.0, size=n_samples),
            "check_ratio": rng.uniform(0.0, 1.0, size=n_samples),
            "has_promotion": rng.integers(0, 2, size=n_samples).astype(float),
            "ends_in_mate": rng.integers(0, 2, size=n_samples).astype(float),
            "queen_sac_or_material_swing": rng.uniform(0.0, 9.0, size=n_samples),
        }
    )

    X_train, X_cal, X_test, y_train, y_cal, y_test = split_train_cal_test(
        X, ratings, seed=42
    )

    s1 = train_stage1_banded_models(
        X_train=X_train,
        y_train=y_train,
        X_cal=X_cal,
        X_test=X_test,
        n_splits=5,
        seed=42,
    )

    assert len(s1.fold_indices) == 5
    seen_val = []
    for tr_idx, val_idx in s1.fold_indices:
        assert np.intersect1d(tr_idx, val_idx).size == 0
        seen_val.append(val_idx)

    all_val = np.sort(np.concatenate(seen_val))
    assert np.array_equal(all_val, np.arange(len(X_train)))
    assert s1.oof_preds.shape == (len(X_train), 4)
    assert s1.cal_preds.shape == (len(X_cal), 4)
    assert s1.test_preds.shape == (len(X_test), 4)
    assert np.all(np.isfinite(s1.oof_preds))

    s2 = train_stage2_stacking(
        X_train=X_train,
        y_train=y_train,
        s1_oof=s1.oof_preds,
        X_cal=X_cal,
        s1_cal=s1.cal_preds,
        X_test=X_test,
        s1_test=s1.test_preds,
        n_splits=5,
        seed=42,
    )
    assert np.all(s2.blend_weights >= 0.0)
    assert np.isclose(np.sum(s2.blend_weights), 1.0)

    s3 = fit_and_apply_stage3(
        X_train=X_train,
        X_cal=X_cal,
        y_cal=y_cal,
        s1_cal=s1.cal_preds,
        s2_cal_meta=s2.cal_meta,
        s2_cal_blend=s2.cal_blend,
        X_test=X_test,
        y_test=y_test,
        s1_test=s1.test_preds,
        s2_test_meta=s2.test_meta,
        s2_test_blend=s2.test_blend,
        mask_fraction=0.10,
        seed=42,
    )
    assert s3.test_preds.shape == y_test.shape
    assert np.all(np.isfinite(s3.test_preds))
    assert np.sum(~s3.keep_mask) == round(0.10 * len(y_test))
