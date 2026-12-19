"""Compare first-turn evidence to incomplete, full-solution Lichess tags."""

from pathlib import Path
import json
from src.catalog import load_catalog, MOTIFS
from src.tactics import continuation_evidence
import chess


def audit(path):
    pairs = []
    for p in load_catalog(path).values():
        board = chess.Board(p.fen)
        line = p.moves.split()
        board.push_uci(line[0])
        pairs.append((p.motifs, set(continuation_evidence(board, line[1:]))))
    counts = {}
    for tag in sorted(MOTIFS.intersection(set().union(*(p for _, p in pairs)))):
        found = sum(tag in p for _, p in pairs)
        marked = sum(tag in y for y, _ in pairs)
        both = sum(tag in p and tag in y for y, p in pairs)
        counts[tag] = dict(
            predicted=found,
            tagged=marked,
            overlap=both,
            precision=both / found,
            recall=both / marked if marked else None,
        )
    return dict(n=len(pairs), source=path.name, first_turn=counts)


if __name__ == "__main__":
    print(json.dumps(audit(Path("fixtures/demo.csv")), indent=2))
