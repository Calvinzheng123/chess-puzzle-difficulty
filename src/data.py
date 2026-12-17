"""Data loading, streaming Lichess download, anti-leakage sanitization, and splitting."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Tuple

import numpy as np
import pandas as pd
import requests
import zstandard as zstd
from sklearn.model_selection import train_test_split

LICHESS_PUZZLE_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"

LICHESS_DEFAULT_COLUMNS = [
    "PuzzleId",
    "FEN",
    "Moves",
    "Rating",
    "RatingDeviation",
    "Popularity",
    "NbPlays",
    "Themes",
    "GameUrl",
    "OpeningTags",
]

LEAKY_COLUMNS: frozenset[str] = frozenset(
    {
        "RatingDeviation",
        "Popularity",
        "NbPlays",
        "Themes",
        "OpeningTags",
        "GameUrl",
        "PuzzleId",
    }
)

ELO_BAND_NAMES: tuple[str, ...] = ("<1300", "1300-1499", "1500-1699", ">=1700")


def assign_elo_band(ratings: np.ndarray | pd.Series) -> np.ndarray:
    """Map continuous Elo ratings to 4 disjoint band indices (0..3)."""
    arr = np.asarray(ratings, dtype=np.float64)
    bands = np.empty(len(arr), dtype=np.int64)
    bands[arr < 1300] = 0
    bands[(arr >= 1300) & (arr < 1500)] = 1
    bands[(arr >= 1500) & (arr < 1700)] = 2
    bands[arr >= 1700] = 3
    return bands


def drop_leaky_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Drop training-only / leaky metadata columns if present."""
    cols_to_drop = [c for c in df.columns if c in LEAKY_COLUMNS]
    if cols_to_drop:
        return df.drop(columns=cols_to_drop)
    return df.copy()


def stream_download_lichess_sample(
    output_csv: Path,
    sample_n: int = 50_000,
    url: str = LICHESS_PUZZLE_URL,
    timeout: int = 60,
) -> Path:
    """Stream-decompress Lichess puzzle CSV.zst and save `sample_n` rows locally."""
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    dctx = zstd.ZstdDecompressor()

    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with dctx.stream_reader(resp.raw) as reader:
            text_stream = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")
            lines_written = 0
            with output_csv.open("w", encoding="utf-8", newline="") as out_f:
                first_line = text_stream.readline()
                if not first_line:
                    raise RuntimeError("Empty stream received from Lichess puzzle URL.")

                if first_line.startswith("PuzzleId,") or "FEN" in first_line:
                    out_f.write(first_line)
                else:
                    out_f.write(",".join(LICHESS_DEFAULT_COLUMNS) + "\n")
                    out_f.write(first_line)
                    lines_written += 1

                while lines_written < sample_n:
                    line = text_stream.readline()
                    if not line:
                        break
                    if line.strip():
                        out_f.write(line)
                        lines_written += 1

    if lines_written == 0:
        raise RuntimeError(f"Failed to download any puzzle rows from {url}")
    return output_csv


def resolve_dataset_path(
    csv_path: str | Path | None,
    data_dir: Path,
    sample_n: int = 50_000,
) -> Path:
    """Locate an explicit CSV, an existing CSV in `data_dir`, or download a sample."""
    if csv_path is not None:
        resolved = Path(csv_path)
        if not resolved.exists():
            raise FileNotFoundError(f"Specified CSV not found: {resolved}")
        return resolved

    data_dir.mkdir(parents=True, exist_ok=True)
    existing_csvs = sorted(data_dir.glob("*.csv"))
    if existing_csvs:
        return existing_csvs[0]

    target = data_dir / f"lichess_sample_{sample_n}.csv"
    return stream_download_lichess_sample(target, sample_n=sample_n)


def load_puzzle_dataframe(
    csv_path: str | Path | None = None,
    data_dir: str | Path = "data",
    sample_n: int | None = 50_000,
    seed: int = 42,
) -> pd.DataFrame:
    """Load puzzle data, sanitize leaky columns, and optionally sample `sample_n` rows."""
    resolved = resolve_dataset_path(
        csv_path=csv_path,
        data_dir=Path(data_dir),
        sample_n=sample_n or 50_000,
    )
    df = pd.read_csv(resolved)
    df = drop_leaky_columns(df)

    if "Rating" not in df.columns:
        raise ValueError("Dataset must contain a 'Rating' column.")
    if "FEN" not in df.columns:
        raise ValueError("Dataset must contain a 'FEN' column.")
    if "Moves" not in df.columns and "PGN" not in df.columns:
        raise ValueError("Dataset must contain either a 'Moves' or 'PGN' column.")

    move_col = "Moves" if "Moves" in df.columns else "PGN"
    df = df.dropna(subset=["FEN", move_col, "Rating"]).reset_index(drop=True)
    df["Rating"] = pd.to_numeric(df["Rating"], errors="coerce")
    df = df.dropna(subset=["Rating"]).reset_index(drop=True)

    if sample_n is not None and len(df) > sample_n:
        df = df.sample(n=sample_n, random_state=seed).reset_index(drop=True)

    return df


def split_train_cal_test(
    X: pd.DataFrame,
    y: np.ndarray,
    seed: int = 42,
    train_frac: float = 0.70,
    cal_frac: float = 0.15,
    test_frac: float = 0.15,
) -> Tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    np.ndarray,
    np.ndarray,
    np.ndarray,
]:
    """Stratified 70% / 15% / 15% split across the 4 Elo bands."""
    if not np.isclose(train_frac + cal_frac + test_frac, 1.0):
        raise ValueError("Split fractions must sum to 1.0.")

    bands = assign_elo_band(y)
    # Use stratification when every band has at least 4 samples; otherwise fall back.
    unique, counts = np.unique(bands, return_counts=True)
    stratify_all = bands if (len(unique) > 1 and counts.min() >= 4) else None

    X_train, X_temp, y_train, y_temp, _, bands_temp = train_test_split(
        X,
        y,
        bands,
        test_size=(cal_frac + test_frac),
        random_state=seed,
        stratify=stratify_all,
    )

    rel_test = test_frac / (cal_frac + test_frac)
    unique_t, counts_t = np.unique(bands_temp, return_counts=True)
    stratify_temp = bands_temp if (len(unique_t) > 1 and counts_t.min() >= 2) else None

    X_cal, X_test, y_cal, y_test = train_test_split(
        X_temp,
        y_temp,
        test_size=rel_test,
        random_state=seed,
        stratify=stratify_temp,
    )

    return (
        X_train.reset_index(drop=True),
        X_cal.reset_index(drop=True),
        X_test.reset_index(drop=True),
        np.asarray(y_train, dtype=np.float64),
        np.asarray(y_cal, dtype=np.float64),
        np.asarray(y_test, dtype=np.float64),
    )
