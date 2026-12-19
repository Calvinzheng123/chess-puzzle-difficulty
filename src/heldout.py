"""Offline annotation agreement. Human labels are opt-in and separate."""

import json
import random
import argparse
from pathlib import Path
import chess
from src.catalog import MOTIFS, load_catalog
from src.tactics import continuation_evidence


def evaluate(path, size=1000, seed=93, minimum=1, manual=None):
    if not 1000 <= size <= 5000 or minimum not in (1, 2):
        raise ValueError("Require 1000–5000 examples and evidence threshold 1 or 2")
    dev = load_catalog(Path("fixtures/demo.csv"))
    exclude = {p.fen.split(" ")[0] for p in dev.values()}
    catalog = load_catalog(path)
    keys = random.Random(seed).sample(
        sorted(
            k
            for k, p in catalog.items()
            if k not in dev and p.fen.split(" ")[0] not in exclude
        ),
        size,
    )
    rows = []
    for key in keys:
        p = catalog[key]
        b = chess.Board(p.fen)
        line = p.moves.split()
        b.push_uci(line[0])
        evidence = continuation_evidence(b, line[1:])
        rows.append((key, p.motifs, evidence if len(evidence) >= minimum else {}))

    def report(items):
        result = {}
        for t in sorted(MOTIFS):
            true = sum(t in y and t in pred for _, y, pred in items)
            positive = sum(t in y for _, y, _ in items)
            found = sum(t in pred for _, _, pred in items)
            result[t] = dict(
                labels=positive,
                detected=found,
                overlap=true,
                precision=true / found if found else None,
                recall=true / positive if positive else None,
                f1=2 * true / (positive + found) if positive + found else None,
                coverage=found / len(items),
                fp=[(k, pred[t]) for k, y, pred in items if t in pred and t not in y][
                    :5
                ],
                fn=[k for k, y, pred in items if t in y and t not in pred][:5],
            )
        return dict(
            n=len(items),
            any_detection=sum(bool(r[2]) for r in items) / len(items),
            themes=result,
        )

    adjudicated = [(k, manual[k], p) for k, _, p in rows if manual and k in manual]
    return dict(
        seed=seed,
        min_evidence=minimum,
        annotations=report(rows),
        manual=report(adjudicated) if adjudicated else None,
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--size", type=int, default=1000)
    a.add_argument("--seed", type=int, default=93)
    a.add_argument("--minimum", type=int, default=1)
    a.add_argument("--manual", type=Path)
    a.add_argument("--output", type=Path, required=True)
    args = a.parse_args()
    results = evaluate(
        Path("data/lichess_sample_50000.csv"),
        args.size,
        args.seed,
        args.minimum,
        json.loads(args.manual.read_text()) if args.manual else None,
    )
    with args.output.open("x") as f:
        json.dump(results, f, indent=2)
