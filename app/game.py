"""Only this server module advances a recorded solution."""

import chess


def position(puzzle, ply):
    board = chess.Board(puzzle.fen)
    moves = puzzle.moves.split()
    for uci in moves[:ply]:
        board.push_uci(uci)
    return board, moves


def advance(puzzle, ply, uci):
    board, moves = position(puzzle, ply)
    move = board.parse_uci(uci)
    if not move:
        raise ValueError("Null move")
    board.push(move)
    if board.is_checkmate():
        return ply + 1, "solved", board.fen()
    if move.uci() != moves[ply]:
        return ply, "missed", None
    ply += 1
    if ply < len(moves):
        board.push_uci(moves[ply])
        ply += 1
    return ply, "solved" if ply == len(moves) else "playing", board.fen()
