"""Build and query a reproducible ChessSense Parquet catalog."""

import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb


# Ignore length, game phase and result tags when inferring practice needs.
MOTIFS = frozenset(
    """
    fork pin sacrifice skewer deflection attraction discoveredAttack doubleCheck
    interference quietMove hangingPiece backRankMate promotion advancedPawn
    defensiveMove kingsideAttack queensideAttack exposedKing trappedPiece
    clearance capturingDefender xRayAttack zwischenzug zugzwang discoveredCheck
    intermezzo attackingF2F7 collinearMove enPassant castling underPromotion
    mate mateIn1 mateIn2 mateIn3 mateIn4 mateIn5 smotheredMate
""".split()
)


@dataclass(frozen=True)
class Puzzle:
    rating: int
    motifs: frozenset[str]
    fen: str = ""
    moves: str = ""


def load_catalog(path: Path) -> dict[str, Puzzle]:
    """Keep IDs as text (including leading zeros), outside the training pipeline."""
    if path.suffix == ".parquet":
        with duckdb.connect() as db:
            rows = db.execute(
                "SELECT PuzzleId, Rating, Themes, FEN, Moves FROM read_parquet(?)",
                [str(path)],
            )
            return _catalog(rows.fetchall())
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not {"PuzzleId", "Rating", "Themes"}.issubset(rows.fieldnames or []):
            raise ValueError("Catalog needs PuzzleId, Rating and Themes columns")
        return _catalog(
            (
                r["PuzzleId"],
                r["Rating"],
                r["Themes"],
                r.get("FEN", ""),
                r.get("Moves", ""),
            )
            for r in rows
        )


def _catalog(rows):
    catalog = {}
    for i, (pid, rating, tags, fen, moves) in enumerate(rows, 2):
        pid = (pid or "").strip()
        if not pid.isascii() or not pid.isalnum() or pid in catalog:
            raise ValueError(f"Invalid or repeated PuzzleId on line {i}")
        rating = int(rating or "0")
        if rating <= 0:
            raise ValueError(f"Invalid rating on line {i}")
        catalog[pid] = Puzzle(
            rating, MOTIFS.intersection((tags or "").split()), fen, moves
        )
    return catalog


def sample_catalog(csv_path: Path, output: Path, size: int, seed: int = 42):
    if (
        size < 1
        or output.suffix != ".parquet"
        or csv_path.resolve() == output.resolve()
    ):
        raise ValueError("Choose a positive size and a separate .parquet output")
    output.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db, TemporaryDirectory(dir=output.parent) as tmp:
        db.read_csv(str(csv_path), all_varchar=True).create_view("raw")
        db.execute(
            """CREATE TEMP TABLE puzzles AS
            SELECT PuzzleId, FEN, Moves, try_cast(Rating AS INTEGER) AS Rating,
                   coalesce(Themes, '') AS Themes FROM raw"""
        )
        total, unique, valid = db.execute(
            """
            SELECT count(*), count(distinct PuzzleId), count(*) FILTER (
              WHERE regexp_full_match(PuzzleId, '[A-Za-z0-9]+') AND Rating > 0
              AND trim(FEN) <> '' AND trim(Moves) <> '') FROM puzzles
        """
        ).fetchone()
        if total != unique or total != valid or size > total:
            raise ValueError(
                "Check duplicate IDs, missing puzzle fields, ratings and sample size"
            )
        sample = db.sql(
            """SELECT *, ? AS sample_seed FROM puzzles
            ORDER BY sha256(? || ':' || PuzzleId), PuzzleId LIMIT ?""",
            params=[seed, str(seed), size],
        )
        temp = Path(tmp) / "sample.parquet"
        sample.write_parquet(str(temp), compression="zstd")
        temp.replace(output)


def catalog_stats(path: Path):
    with duckdb.connect() as db:
        db.read_parquet(str(path)).create_view("puzzles")
        count, low, high, avg = db.execute(
            """
            SELECT count(*), min(Rating), max(Rating), avg(Rating) FROM puzzles
        """
        ).fetchone()
        themes = db.execute(
            """
            SELECT theme, count(*) AS n FROM (
              SELECT unnest(string_split(Themes, ' ')) AS theme FROM puzzles
            ) WHERE theme <> '' GROUP BY theme ORDER BY n DESC, theme
        """
        ).fetchall()
        return dict(
            count=count,
            min_rating=low,
            max_rating=high,
            mean_rating=avg,
            themes=dict(themes),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    sample_catalog(args.csv, args.output, args.size, args.seed)
    print(json.dumps(catalog_stats(args.output), indent=2))
