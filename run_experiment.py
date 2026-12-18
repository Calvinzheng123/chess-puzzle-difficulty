"""End-to-end CLI entrypoint for the 3-stage chess puzzle difficulty pipeline."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import os
import time
from pathlib import Path

import numpy as np

# Ensure Matplotlib uses a writable config/cache directory if default is read-only
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-cache")

from src.data import load_puzzle_dataframe, split_train_cal_test
from src.engine_features import stockfish
from src.evaluate import (
    compute_metrics,
    compute_per_band_breakdown,
    save_diagnostic_plot,
    train_global_xgb_baseline,
    write_markdown_report,
)
from src.features import build_feature_matrix
from src.stage1_banded import train_stage1_banded_models
from src.stage2_stacking import train_stage2_stacking
from src.stage3_calibration import fit_and_apply_stage3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the 3-stage chess puzzle difficulty prediction pipeline (Liang et al., FedCSIS 2025)."
    )
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="Optional path to input puzzle CSV. If omitted, checks data/ or streams Lichess sample.",
    )
    parser.add_argument(
        "--sample-n",
        type=int,
        default=50_000,
        help="Number of puzzle rows to sample/download (default: 50000).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for sampling, splitting, and models (default: 42).",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default="data",
        help="Directory for cached/local CSV files (default: data).",
    )
    parser.add_argument(
        "--results-dir",
        type=str,
        default=None,
        help="Directory to write report.md and plots (default: results/<features>).",
    )
    parser.add_argument(
        "--features",
        choices=["original", "tactical", "engine"],
        default="tactical",
        help="Engine includes all tactical features.",
    )
    parser.add_argument(
        "--stockfish", default="stockfish", help="Stockfish executable path"
    )
    parser.add_argument("--depth", type=int, default=6, help="Stockfish search depth")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    t0 = time.perf_counter()

    print(f"[1/6] Loading puzzle data (sample_n={args.sample_n}, seed={args.seed})...")
    df = load_puzzle_dataframe(
        csv_path=args.csv,
        data_dir=args.data_dir,
        sample_n=args.sample_n,
        seed=args.seed,
    )
    print(f"      Loaded {len(df):,} rows.")

    print("[2/6] Extracting chess structural features via python-chess...")
    context = (
        stockfish(args.stockfish, args.depth, Path(args.data_dir) / "stockfish.sqlite")
        if args.features == "engine"
        else nullcontext()
    )
    with context as engine:
        X, y, _ = build_feature_matrix(
            df, tactical=args.features != "original", engine=engine
        )
        if engine:
            print(
                f"      {engine.name} depth {args.depth}, {engine.searches} new searches"
            )
    print(f"      Extracted {X.shape[1]} features across {len(X):,} valid puzzles.")

    X_train, X_cal, X_test, y_train, y_cal, y_test = split_train_cal_test(
        X, y, seed=args.seed
    )
    print(
        f"      Splits -> Train: {len(X_train):,}, Cal: {len(X_cal):,}, Test: {len(X_test):,}"
    )

    print("[3/6] Training Global XGBoost Baseline...")
    y_pred_baseline = train_global_xgb_baseline(
        X_train, y_train, X_test, seed=args.seed
    )

    print("[4/6] Training Stage 1: 4 Elo-banded MLPs (5-fold strict OOF)...")
    s1 = train_stage1_banded_models(
        X_train=X_train,
        y_train=y_train,
        X_cal=X_cal,
        X_test=X_test,
        n_splits=5,
        seed=args.seed,
    )

    print(
        "[5/6] Training Stage 2: Hybrid Feature-Level Stacking (Ridge + XGB + MLP)..."
    )
    s2 = train_stage2_stacking(
        X_train=X_train,
        y_train=y_train,
        s1_oof=s1.oof_preds,
        X_cal=X_cal,
        s1_cal=s1.cal_preds,
        X_test=X_test,
        s1_test=s1.test_preds,
        n_splits=5,
        seed=args.seed,
    )
    print(
        "      Stage 2 OOF blend weights -> "
        f"Ridge: {s2.blend_weights[0]:.3f}, "
        f"XGB: {s2.blend_weights[1]:.3f}, "
        f"MLP: {s2.blend_weights[2]:.3f}"
    )

    print("[6/6] Fitting Stage 3: Residual Correction & 10% Uncertainty Mask...")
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
        seed=args.seed,
    )

    m_base = compute_metrics(y_test, y_pred_baseline)
    m_s2 = compute_metrics(y_test, s2.test_blend)
    m_s3 = compute_metrics(y_test, s3.test_preds)
    m_s3_unmasked = compute_metrics(y_test[s3.keep_mask], s3.test_preds[s3.keep_mask])
    m_oracle = compute_metrics(
        y_test[s3.oracle_keep_mask], s3.test_preds[s3.oracle_keep_mask]
    )
    mask_ratio = m_s3_unmasked["mse"] / max(m_oracle["mse"], 1e-9)

    stage_metrics = [
        ("Global XGBoost Baseline", m_base),
        ("Stage 2 Hybrid Stack", m_s2),
        ("Stage 3 (+ Residual Correction)", m_s3),
        ("Stage 3 (90% Unmasked)", m_s3_unmasked),
    ]
    band_rows = compute_per_band_breakdown(y_test, y_pred_baseline, s3.test_preds)

    results_dir = (
        Path(args.results_dir) if args.results_dir else Path("results") / args.features
    )
    plot_path = save_diagnostic_plot(
        y_test=y_test,
        y_baseline=y_pred_baseline,
        y_stage3=s3.test_preds,
        keep_mask=s3.keep_mask,
        output_path=results_dir / "pred_vs_actual.png",
    )
    report_path = write_markdown_report(
        report_path=results_dir / "report.md",
        dataset_info={
            "configuration": f"{args.features}, seed {args.seed}"
            + (f", {engine.name} depth {args.depth}" if engine else ""),
            "n_total": len(X),
            "n_train": len(X_train),
            "n_cal": len(X_cal),
            "n_test": len(X_test),
            "n_features": X.shape[1],
            "feature_names": list(X.columns),
        },
        stage_metrics=stage_metrics,
        band_rows=band_rows,
        blend_weights=s2.blend_weights,
        mask_ratio=mask_ratio,
        oracle_mse=m_oracle["mse"],
        plot_rel_path=plot_path.name,
    )

    elapsed = time.perf_counter() - t0
    print("\n=== Test Results ===")
    for name, m in stage_metrics:
        print(f"  {name:34s} | MSE: {m['mse']:9,.2f} | RMSE: {m['rmse']:6.2f}")
    print(f"\nReport saved to: {report_path}")
    print(f"Plot saved to:   {plot_path}")
    print(f"Total runtime:   {elapsed:.1f}s")


if __name__ == "__main__":
    main()
