"""Chess structural feature extraction and FedCSIS success-probability stats."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

import chess
import numpy as np
import pandas as pd

from src.data import LEAKY_COLUMNS
from src.tactics import SolutionStats, TACTICAL_FEATURE_NAMES

PIECE_VALUES: Dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}

STRUCTURAL_FEATURE_NAMES: tuple[str, ...] = (
    "solution_len",
    "total_plies",
    "side_to_move",
    "piece_count",
    "material_diff",
    "legal_moves_start",
    "in_check_start",
    "capture_ratio",
    "check_ratio",
    "has_promotion",
    "ends_in_mate",
    "queen_sac_or_material_swing",
)

_UCI_RE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")
_RATING_SUFFIX_RE = re.compile(r"(\d{3,4})$")


def _material_for_color(board: chess.Board, color: chess.Color) -> int:
    total = 0
    for ptype, val in PIECE_VALUES.items():
        total += val * chess.popcount(board.pieces_mask(ptype, color))
    return total


def _material_diff(board: chess.Board, solver_color: chess.Color) -> int:
    return _material_for_color(board, solver_color) - _material_for_color(
        board, not solver_color
    )


def _parse_moves(board: chess.Board, move_str: str) -> List[chess.Move]:
    """Parse either space-separated UCI moves or SAN/PGN move tokens."""
    tokens = [
        tok.strip()
        for tok in str(move_str).strip().split()
        if tok.strip()
        and not tok.endswith(".")
        and tok not in {"*", "1-0", "0-1", "1/2-1/2"}
    ]
    if not tokens:
        return []

    temp_board = board.copy(stack=False)
    moves: List[chess.Move] = []
    for tok in tokens:
        if _UCI_RE.match(tok):
            move = chess.Move.from_uci(tok)
        else:
            move = temp_board.parse_san(tok)
        if move not in temp_board.legal_moves:
            raise ValueError(f"Illegal move '{tok}' for FEN '{temp_board.fen()}'")
        moves.append(move)
        temp_board.push(move)
    return moves


class InvalidPuzzle(ValueError):
    """A malformed position or an illegal or incomplete line."""


def extract_puzzle_structural_features(
    fen: str, move_str: str, *, tactical=True, engine=None
) -> Dict[str, float]:
    """Extract structural features after pushing Moves[0] onto the FEN board.

    In Lichess/FedCSIS puzzles, Moves[0] is the opponent's blunder leading into
    the puzzle; starting-position features must be computed strictly after
    pushing Moves[0].
    """
    try:
        board = chess.Board(fen)
        moves = _parse_moves(board, move_str)
    except ValueError as exc:
        raise InvalidPuzzle(str(exc)) from exc
    if len(moves) < 2:
        raise InvalidPuzzle(
            f"Puzzle requires at least 2 moves (blunder + 1 solver move), got {len(moves)}"
        )

    # Critical domain rule: push opponent's setup blunder Moves[0] first.
    board.push(moves[0])

    solver_color = board.turn
    side_to_move = 1.0 if solver_color == chess.WHITE else 0.0
    piece_count = float(chess.popcount(board.occupied))
    initial_mat_diff = _material_diff(board, solver_color)
    initial_solver_queens = chess.popcount(board.pieces_mask(chess.QUEEN, solver_color))
    legal_moves_start = float(board.legal_moves.count())
    in_check_start = 1.0 if board.is_check() else 0.0

    solution_moves = moves[1:]
    total_plies = len(solution_moves)
    solution_len = (total_plies + 1) // 2

    n_captures = 0
    n_checks = 0
    has_promotion = 0.0
    min_mat_diff = initial_mat_diff
    queen_sac = False

    stats = SolutionStats(board) if tactical else None
    engine_rows = []
    for move in solution_moves:
        solver_turn = board.turn == solver_color
        capture = board.is_capture(move)
        if stats:
            stats.before_move(board, solver_turn)
            castling = board.is_castling(move)
        if engine is not None and solver_turn:
            engine_rows.append(engine.analyze(board, move))
        if capture:
            n_captures += 1
        if move.promotion is not None:
            has_promotion = 1.0
        board.push(move)
        if stats and solver_turn:
            stats.after_solver_move(board, move, capture, castling)
        if board.is_check():
            n_checks += 1
        curr_mat_diff = _material_diff(board, solver_color)
        if curr_mat_diff < min_mat_diff:
            min_mat_diff = curr_mat_diff
        curr_solver_queens = chess.popcount(
            board.pieces_mask(chess.QUEEN, solver_color)
        )
        if curr_solver_queens < initial_solver_queens:
            queen_sac = True

    mat_drop = float(max(0, initial_mat_diff - min_mat_diff))
    queen_sac_or_material_swing = max(mat_drop, 9.0) if queen_sac else mat_drop

    return {
        **(stats.finish() if stats else {}),
        **(engine.summarize(engine_rows) if engine is not None else {}),
        "solution_len": float(solution_len),
        "total_plies": float(total_plies),
        "side_to_move": side_to_move,
        "piece_count": piece_count,
        "material_diff": float(initial_mat_diff),
        "legal_moves_start": legal_moves_start,
        "in_check_start": in_check_start,
        "capture_ratio": float(n_captures / total_plies),
        "check_ratio": float(n_checks / total_plies),
        "has_promotion": has_promotion,
        "ends_in_mate": 1.0 if board.is_checkmate() else 0.0,
        "queen_sac_or_material_swing": queen_sac_or_material_swing,
    }


def detect_success_prob_columns(df: pd.DataFrame) -> List[str]:
    """Auto-detect FedCSIS-style `success_prob*` columns."""
    return [c for c in df.columns if c.startswith("success_prob")]


def extract_success_prob_features(
    df: pd.DataFrame, prob_cols: List[str]
) -> pd.DataFrame:
    """Compute summary statistics and FedCSIS structural priors from `success_prob*`."""
    probs_df = df[prob_cols].astype(np.float64)
    probs = probs_df.to_numpy()
    fail_probs = 1.0 - probs

    out = probs_df.copy()
    out["mean_fail_prob"] = np.mean(fail_probs, axis=1)
    out["std_prob"] = np.std(probs, axis=1)
    out["min_prob"] = np.min(probs, axis=1)
    out["max_prob"] = np.max(probs, axis=1)

    # Paper Eq. (7)-(8) structural priors when bucket ratings are encoded in column names
    bucket_ratings = []
    for c in prob_cols:
        m = _RATING_SUFFIX_RE.search(c)
        bucket_ratings.append(float(m.group(1)) if m else np.nan)
    ratings_arr = np.asarray(bucket_ratings, dtype=np.float64)
    if not np.isnan(ratings_arr).any() and len(prob_cols) >= 2:
        order = np.argsort(ratings_arr)
        r_sorted = ratings_arr[order]
        p_sorted = probs[:, order]
        f_sorted = 1.0 - p_sorted
        denom = np.clip(np.sum(f_sorted, axis=1), 1e-6, None)
        s_base = np.sum(f_sorted * r_sorted[None, :], axis=1) / denom

        # Inflection rating where success probability changes most sharply
        diffs = np.abs(np.diff(p_sorted, axis=1))
        mid_r = 0.5 * (r_sorted[:-1] + r_sorted[1:])
        r_inf = mid_r[np.argmax(diffs, axis=1)]

        # Skewness of failure distribution across buckets
        centered = f_sorted - np.mean(f_sorted, axis=1, keepdims=True)
        std_f = np.clip(np.std(f_sorted, axis=1, keepdims=True), 1e-6, None)
        fail_skew = np.mean((centered / std_f) ** 3, axis=1)

        out["fail_skew"] = fail_skew
        out["inflection_rating"] = r_inf
        out["structural_prior_s_star"] = (
            0.6 * s_base + 0.2 * r_inf + 0.2 * (1700.0 + 300.0 * fail_skew)
        )

    return out


def build_feature_matrix(
    df: pd.DataFrame,
    *,
    tactical=True,
    engine=None,
) -> Tuple[pd.DataFrame, np.ndarray, pd.Series]:
    """Extract numeric feature matrix X, target array y, and valid row mask.

    Strictly ensures no leaky metadata columns or target values appear in X.
    """
    move_col = "Moves" if "Moves" in df.columns else "PGN"
    records: List[Dict[str, float]] = []
    valid_indices: List[int] = []

    fens = df["FEN"].tolist()
    moves_list = df[move_col].tolist()
    for idx, (fen, move_str) in enumerate(zip(fens, moves_list)):
        try:
            feats = extract_puzzle_structural_features(
                fen, move_str, tactical=tactical, engine=engine
            )
            records.append(feats)
            valid_indices.append(idx)
        except InvalidPuzzle:
            continue

    if not records:
        raise RuntimeError(
            "No valid puzzles remained after structural feature parsing."
        )

    valid_df = df.iloc[valid_indices].reset_index(drop=True)
    columns = list(STRUCTURAL_FEATURE_NAMES)
    if tactical:
        columns.extend(TACTICAL_FEATURE_NAMES)
    if engine is not None:
        columns.extend(engine.feature_names)
    X = pd.DataFrame(records, columns=columns)

    prob_cols = detect_success_prob_columns(valid_df)
    if prob_cols:
        prob_feats = extract_success_prob_features(valid_df, prob_cols)
        X = pd.concat([X, prob_feats.reset_index(drop=True)], axis=1)

    forbidden = LEAKY_COLUMNS | {"Rating", "FEN", "Moves", "PGN"}
    overlap = forbidden.intersection(X.columns)
    if overlap:
        raise AssertionError(f"Leaky/raw columns entered feature matrix: {overlap}")

    y = valid_df["Rating"].to_numpy(dtype=np.float64)
    return X, y, pd.Series(valid_indices)
