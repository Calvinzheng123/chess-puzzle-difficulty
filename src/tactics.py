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


def continuation_evidence(board, line):
    """Require actual actions in a legal principal variation, not static tags."""
    if not line:
        return {}
    b = board.copy()
    first = b.parse_uci(line[0])
    side = b.turn
    captured = b.piece_type_at(first.to_square)
    loose = captured and not b.is_attacked_by(not side, first.to_square)
    quiet = not b.is_capture(first) and not b.gives_check(first) and not first.promotion
    was_check = b.is_check()
    b.push(first)
    evidence = {}
    if first.promotion:
        evidence["promotion"] = "The continuation promotes a pawn"
    if b.is_checkmate():
        evidence["mate"] = "Immediate checkmate"
        king = b.king(b.turn)
        if (
            chess.square_rank(king) == (0 if b.turn else 7)
            and b.piece_type_at(first.to_square) in [chess.ROOK, chess.QUEEN]
            and chess.square_rank(first.to_square) == chess.square_rank(king)
            and all(
                b.piece_at(s) and b.color_at(s) == b.turn
                for s in chess.scan_forward(chess.BB_KING_ATTACKS[king])
                if chess.square_rank(s) != chess.square_rank(king)
            )
        ):
            evidence["backRankMate"] = "Rank checkmate with own pieces blocking escape"
    if (
        not board.is_castling(first)
        and b.checkers_mask() & ~chess.BB_SQUARES[first.to_square]
    ):
        evidence["discoveredCheck"] = "A second piece delivers the revealed check"
    if len(b.checkers()) > 1:
        evidence["doubleCheck"] = "Two simultaneous checking pieces"
    if (
        loose
        and captured != chess.PAWN
        and not b.is_attacked_by(b.turn, first.to_square)
    ):
        evidence["hangingPiece"] = "Captured an undefended non-pawn"

    def pinned_defender(target):
        for square in b.attackers(b.turn, target):
            if b.is_pinned(b.turn, square) and target not in b.pin(b.turn, square):
                evidence["pin"] = (
                    f"Pinned {chess.square_name(square)} cannot capture on {chess.square_name(target)}"
                )

    if b.is_check() or captured:
        pinned_defender(first.to_square)
    if len(line) < 3:
        return evidence
    targets = b.attacks_mask(first.to_square) & b.occupied_co[b.turn] & ~b.pawns
    reply = b.parse_uci(line[1])
    b.push(reply)
    follow = b.parse_uci(line[2])
    won = b.piece_type_at(follow.to_square) if b.is_capture(follow) else None
    if (
        follow.from_square == first.to_square
        and won
        and chess.popcount(targets) >= 2
        and targets & chess.BB_SQUARES[follow.to_square]
    ):
        evidence["fork"] = (
            "The forking piece captures a second target after the response"
        )
    if won and won != chess.PAWN:
        if (
            follow.from_square != first.to_square
            and not board.is_attacked_by(side, follow.to_square)
            and chess.between(follow.from_square, follow.to_square)
            & chess.BB_SQUARES[first.from_square]
        ):
            evidence["discoveredAttack"] = (
                "Vacating a line enabled the subsequent capture"
            )
        if (
            follow.from_square == first.to_square
            and chess.between(first.to_square, follow.to_square)
            & chess.BB_SQUARES[reply.from_square]
            and board.piece_type_at(reply.from_square) in (chess.KING, chess.QUEEN)
        ):
            evidence["skewer"] = "King or queen moved off the line before capture"
        if (
            captured
            and board.attackers(not side, follow.to_square)
            == chess.SquareSet([first.to_square])
            and not b.is_attacked_by(not side, follow.to_square)
        ):
            evidence["capturingDefender"] = (
                "Captured the sole defender before taking its target"
            )
        if (
            board.piece_at(follow.to_square) == b.piece_at(follow.to_square)
            and reply.from_square != follow.to_square
            and board.attackers(not side, follow.to_square)
            == chess.SquareSet([reply.from_square])
            and reply.to_square == first.to_square
            and not b.is_attacked_by(not side, follow.to_square)
        ):
            evidence["deflection"] = (
                "Reply pulled the sole defender onto the offered square"
            )
    if board.move_stack:
        previous = board.peek()
        if (
            board.piece_at(previous.to_square)
            and not captured
            and board.gives_check(first)
            and won
            and follow.to_square == previous.to_square
            and board.is_attacked_by(side, previous.to_square)
        ):
            before = board.copy()
            before.pop()
            if before.is_capture(previous):
                evidence["zwischenzug"] = "Checking move inserted before recapture"
    b.push(follow)
    if b.is_check() or won:
        pinned_defender(follow.to_square)
    if b.is_checkmate():
        evidence["mate"] = "Continuation ends in mate"
        if (
            reply.to_square == first.to_square
            and not captured
            and board.piece_type_at(first.from_square)
            in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
        ):
            evidence["sacrifice"] = "Offered piece accepted before checkmate"
        if quiet:
            evidence["quietMove"] = "Non-checking, non-capturing preparation for mate"
        if reply.to_square == first.to_square and b.king(not side) == first.to_square:
            evidence["attraction"] = "King drawn onto the mating square"
    if was_check and evidence:
        evidence["defensiveMove"] = "Tactical check evasion"
    if evidence and len(board.piece_map()) <= 10:
        evidence["endgame"] = "Tactical continuation with ten or fewer pieces"
    return evidence
