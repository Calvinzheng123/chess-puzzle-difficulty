"""Position and solution features computed without engine searches."""

import chess

TACTICAL_FEATURE_NAMES = (
    "solver_pins",
    "opponent_pins",
    "solver_hanging",
    "opponent_hanging",
    "solver_king_pressure",
    "opponent_king_pressure",
    "solver_control",
    "opponent_control",
    "first_move_capture",
    "first_move_check",
    "solver_quiet_moves",
    "solver_underpromotions",
    "solver_forks",
    "solver_discovered_checks",
    "forced_solver_moves",
    "forced_replies",
    "mean_solver_choices",
    "max_solver_choices",
    "mean_reply_choices",
)


def position_features(board):
    """Count geometric attacks, including those of pinned defenders."""
    features = {}
    for label, color in (("solver", board.turn), ("opponent", not board.turn)):
        pieces = board.occupied_co[color]
        king = board.king(color)
        targets = pieces & ~board.kings
        features[label + "_pins"] = sum(
            board.is_pinned(color, sq) for sq in chess.scan_forward(targets)
        )
        features[label + "_hanging"] = sum(
            board.is_attacked_by(not color, sq) and not board.is_attacked_by(color, sq)
            for sq in chess.scan_forward(targets)
        )
        features[label + "_king_pressure"] = (
            sum(
                board.is_attacked_by(not color, sq)
                for sq in chess.scan_forward(chess.BB_KING_ATTACKS[king])
            )
            if king is not None
            else 0
        )
        control = 0
        for sq in chess.scan_forward(pieces):
            control |= board.attacks_mask(sq)
        features[label + "_control"] = chess.popcount(control)
    return features


class SolutionStats:
    def __init__(self, board):
        self.values = dict.fromkeys(TACTICAL_FEATURE_NAMES, 0)
        self.values.update(position_features(board))
        self.choices = []
        self.replies = []

    def before_move(self, board, solver_turn):
        counts = self.choices if solver_turn else self.replies
        counts.append(board.legal_moves.count())

    def after_solver_move(self, board, move, capture, castling):
        check = board.is_check()
        if len(self.choices) == 1:
            self.values.update(
                first_move_capture=int(capture), first_move_check=int(check)
            )
        self.values["solver_quiet_moves"] += int(
            not (capture or check or move.promotion)
        )
        self.values["solver_underpromotions"] += int(
            move.promotion in (chess.KNIGHT, chess.BISHOP, chess.ROOK)
        )
        # A fork here means attacking two or more opposing non-pawns, including the king.
        targets = (
            board.attacks_mask(move.to_square)
            & board.occupied_co[board.turn]
            & ~board.pawns
        )
        self.values["solver_forks"] += int(chess.popcount(targets) >= 2)
        if (
            check
            and not castling
            and board.checkers_mask() & ~chess.BB_SQUARES[move.to_square]
        ):
            self.values["solver_discovered_checks"] += 1

    def finish(self):
        self.values.update(
            forced_solver_moves=self.choices.count(1),
            forced_replies=self.replies.count(1),
            mean_solver_choices=sum(self.choices) / len(self.choices),
            max_solver_choices=max(self.choices),
            mean_reply_choices=sum(self.replies) / max(1, len(self.replies)),
        )
        return self.values
