import io
import json
import hashlib
import re
import chess.pgn
from datetime import datetime, timezone


def stamp():
    return datetime.now(timezone.utc).isoformat()


class StrictGame(chess.pgn.GameBuilder):
    def handle_error(self, error):
        raise ValueError("Illegal or ambiguous move in PGN") from error


def normalize(raw, aliases=(), side=None, corrections=None):
    if not raw.strip():
        raise ValueError("Paste a completed PGN")
    game = chess.pgn.read_game(io.StringIO(raw), Visitor=StrictGame)
    if not game or not game.mainline():
        raise ValueError("Missing game moves")
    h = dict(game.headers)
    if h.get("Result") not in ("1-0", "0-1", "1/2-1/2") or not re.search(
        r"(?:^|\s)" + re.escape(h["Result"]) + r"\s*$", raw
    ):
        raise ValueError("Only completed games with a result are supported")
    if h.get("Variant", "Standard").lower() not in ("standard", "chess", "normal"):
        raise ValueError("Use standard chess")
    for k, v in (corrections or {}).items():
        if (
            k
            in (
                "White",
                "Black",
                "Event",
                "Date",
                "Round",
                "WhiteElo",
                "BlackElo",
                "Opening",
                "ECO",
                "Site",
                "TimeControl",
                "Termination",
            )
            and v
        ):
            h[k] = v
    names = {n.strip().casefold() for n in aliases if n.strip() and n.strip() != "?"}
    matches = [c for c in ("White", "Black") if h[c].strip().casefold() in names]
    if not side:
        if len(matches) != 1:
            raise ValueError(
                "Match exactly one player by alias or select White or Black"
            )
        side = matches[0]
    if side not in ("White", "Black"):
        raise ValueError("Invalid color")
    board = game.board()
    if not board.is_valid():
        raise ValueError("Invalid starting board")
    start = board.fen()
    moves = []
    clocks = []
    for node in game.mainline():
        if node.move not in board.legal_moves or board.is_game_over():
            raise ValueError("Invalid move sequence")
        moves.append(node.move.uci())
        clocks.append(node.clock())
        board.push(node.move)
    if not moves:
        raise ValueError("Missing legal moves")
    if board.is_game_over() and board.result() != h["Result"]:
        raise ValueError("Result conflicts with terminal position")
    fields = [start, moves] + [
        " ".join(h.get(k, "").casefold().split())
        for k in ("White", "Black", "Date", "Event")
    ]
    key = hashlib.sha256(json.dumps(fields).encode()).hexdigest()
    return dict(headers=h, start=start, moves=moves, clocks=clocks, side=side, key=key)


def split_games(text):
    stream = io.StringIO(text)
    while True:
        start = stream.tell()
        try:
            g = chess.pgn.read_game(stream, Visitor=StrictGame)
        except ValueError:
            while True:
                pos = stream.tell()
                line = stream.readline()
                if not line:
                    break
                if line.startswith("[Event "):
                    stream.seek(pos)
                    break
            g = True
        if not g:
            return
        yield text[start : stream.tell()]


def save(
    db,
    player,
    platform,
    raw,
    category,
    aliases=(),
    side=None,
    corrections=None,
    external=None,
    account=None,
    played=None,
):
    game = normalize(raw, aliases, side, corrections)
    h = game["headers"]
    played = played or h.get("Date", "").replace(".", "-")
    cur = db.execute(
        """INSERT INTO history_games(player,platform,external_id,account_id,played_at,category,time_control,color,result,original_pgn,record,game_hash,imported_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
        (
            player,
            platform,
            external,
            account,
            played,
            category,
            h.get("TimeControl"),
            game["side"],
            h["Result"],
            raw,
            json.dumps(game),
            game["key"],
            stamp(),
        ),
    )
    return cur.rowcount
