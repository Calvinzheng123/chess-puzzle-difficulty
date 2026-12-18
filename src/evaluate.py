"""Baseline comparison, metrics, diagnostic plots, and markdown reporting."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_squared_error
from xgboost import XGBRegressor

from src.data import ELO_BAND_NAMES, assign_elo_band


def train_global_xgb_baseline(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_test: pd.DataFrame,
    seed: int = 42,
) -> np.ndarray:
    """Train a single global XGBRegressor baseline directly on extracted features."""
    model = XGBRegressor(
        n_estimators=500,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        tree_method="hist",
        n_jobs=-1,
        random_state=seed,
    )
    model.fit(X_train.to_numpy(dtype=np.float64), np.asarray(y_train, dtype=np.float64))
    return model.predict(X_test.to_numpy(dtype=np.float64))


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Return MSE and RMSE."""
    mse = float(mean_squared_error(y_true, y_pred))
    return {"mse": mse, "rmse": float(np.sqrt(mse))}


def compute_per_band_breakdown(
    y_true: np.ndarray,
    y_baseline: np.ndarray,
    y_stage3: np.ndarray,
) -> List[Dict[str, float | int | str]]:
    """Compute per-Elo-band MSE/RMSE comparing Global Baseline vs. Stage 3."""
    bands = assign_elo_band(y_true)
    rows: List[Dict[str, float | int | str]] = []
    for band_idx, band_name in enumerate(ELO_BAND_NAMES):
        mask = bands == band_idx
        count = int(np.sum(mask))
        if count == 0:
            rows.append(
                {
                    "band": band_name,
                    "count": 0,
                    "baseline_mse": float("nan"),
                    "stage3_mse": float("nan"),
                    "delta_mse": float("nan"),
                    "rel_change_pct": float("nan"),
                }
            )
            continue

        b_mse = float(mean_squared_error(y_true[mask], y_baseline[mask]))
        s3_mse = float(mean_squared_error(y_true[mask], y_stage3[mask]))
        delta = s3_mse - b_mse
        rel_pct = (delta / b_mse * 100.0) if b_mse > 0 else 0.0
        rows.append(
            {
                "band": band_name,
                "count": count,
                "baseline_mse": b_mse,
                "stage3_mse": s3_mse,
                "delta_mse": delta,
                "rel_change_pct": rel_pct,
            }
        )
    return rows


def save_diagnostic_plot(
    y_test: np.ndarray,
    y_baseline: np.ndarray,
    y_stage3: np.ndarray,
    keep_mask: np.ndarray,
    output_path: Path,
) -> Path:
    """Save predicted-vs-actual scatter and residual comparison plot."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), dpi=150)

    # Panel 1: Predicted vs Actual for Stage 3 (confident 90% vs masked 10%)
    ax0 = axes[0]
    masked = ~keep_mask
    ax0.scatter(
        y_test[keep_mask],
        y_stage3[keep_mask],
        s=8,
        alpha=0.28,
        color="#1f77b4",
        label="Stage 3 (90% Confident)",
    )
    if np.any(masked):
        ax0.scatter(
            y_test[masked],
            y_stage3[masked],
            s=12,
            alpha=0.45,
            color="#d62728",
            label="Top 10% Uncertain (Masked)",
        )

    lims = [
        min(float(np.min(y_test)), float(np.min(y_stage3))) - 50,
        max(float(np.max(y_test)), float(np.max(y_stage3))) + 50,
    ]
    ax0.plot(lims, lims, "k--", linewidth=1.2, label="Ideal (y = x)")
    ax0.set_xlim(lims)
    ax0.set_ylim(lims)
    ax0.set_xlabel("Actual Glicko-2 Rating")
    ax0.set_ylabel("Predicted Rating (Stage 3)")
    ax0.set_title("Stage 3 Predicted vs. Actual Rating")
    ax0.legend(loc="upper left", fontsize=8)
    ax0.grid(alpha=0.25)

    # Panel 2: Mean Residual (y_true - y_pred) by Elo Decile: Baseline vs Stage 3
    ax1 = axes[1]
    res_base = y_test - y_baseline
    res_s3 = y_test - y_stage3

    quantiles = np.quantile(y_test, np.linspace(0, 1, 11))
    bin_centers = []
    mean_res_base = []
    mean_res_s3 = []
    for i in range(10):
        if i == 9:
            in_bin = (y_test >= quantiles[i]) & (y_test <= quantiles[i + 1])
        else:
            in_bin = (y_test >= quantiles[i]) & (y_test < quantiles[i + 1])
        if np.any(in_bin):
            bin_centers.append(float(np.mean(y_test[in_bin])))
            mean_res_base.append(float(np.mean(res_base[in_bin])))
            mean_res_s3.append(float(np.mean(res_s3[in_bin])))

    ax1.axhline(0.0, color="black", linestyle="--", linewidth=1.0)
    ax1.plot(
        bin_centers,
        mean_res_base,
        marker="o",
        linewidth=1.8,
        color="#ff7f0e",
        label="Global XGBoost Baseline",
    )
    ax1.plot(
        bin_centers,
        mean_res_s3,
        marker="s",
        linewidth=1.8,
        color="#1f77b4",
        label="Stage 3 (+ Residual Correction)",
    )
    ax1.set_xlabel("Actual Rating Decile Mean")
    ax1.set_ylabel("Mean Residual (Actual - Predicted)")
    ax1.set_title("Tail Bias Profile Across Rating Deciles")
    ax1.legend(loc="best", fontsize=8)
    ax1.grid(alpha=0.25)

    plt.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)
    return output_path


def write_markdown_report(
    report_path: Path,
    dataset_info: Dict[str, object],
    stage_metrics: List[tuple[str, Dict[str, float]]],
    band_rows: List[Dict[str, float | int | str]],
    blend_weights: np.ndarray,
    mask_ratio: float,
    oracle_mse: float,
    plot_rel_path: str = "pred_vs_actual.png",
) -> Path:
    """Write formatted markdown evaluation summary to `results/report.md`."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Chess Puzzle Difficulty Prediction — Experiment Report",
        "",
        "Implementation of the 3-stage stacking pipeline from Liang et al. (FedCSIS 2025), "
        "*\"A Stacking-Based Ensemble Approach for Predicting Chess Puzzle Difficulty\"*.",
        "",
        "## Dataset & Split Summary",
        f"- **Configuration:** {dataset_info.get('configuration', 'unspecified')}",
        f"- **Total valid puzzles:** {dataset_info['n_total']:,}",
        f"- **Splits (70% / 15% / 15% stratified):** "
        f"Train = {dataset_info['n_train']:,}, "
        f"Calibration = {dataset_info['n_cal']:,}, "
        f"Test = {dataset_info['n_test']:,}",
        f"- **Extracted features ({dataset_info['n_features']}):** "
        f"`{', '.join(dataset_info['feature_names'])}`",
        f"- **Stage 2 OOF non-negative blend weights:** "
        f"Ridge = `{blend_weights[0]:.4f}`, "
        f"XGBRegressor = `{blend_weights[1]:.4f}`, "
        f"MLPRegressor = `{blend_weights[2]:.4f}`",
        "",
        "## Overall Test Performance",
        "",
        "| Model / Stage | Test MSE | Test RMSE |",
        "|---|---:|---:|",
    ]
    for name, m in stage_metrics:
        lines.append(f"| {name} | {m['mse']:,.2f} | {m['rmse']:.2f} |")

    lines.extend(
        [
            "",
            f"- **Oracle 90% Unmasked MSE (theoretical perfect 10% mask on Stage 3):** {oracle_mse:,.2f}",
            f"- **Uncertainty Mask Ratio (Stage 3 90% Unmasked MSE / Oracle 90% MSE):** {mask_ratio:.4f}",
            "",
            "## Per-Elo-Band MSE Breakdown (Baseline vs. Stage 3)",
            "",
            "| Elo Band | Test N | Global XGB Baseline MSE | Stage 3 MSE | Delta MSE | Rel. Change |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in band_rows:
        lines.append(
            f"| {row['band']} | {row['count']:,} | "
            f"{row['baseline_mse']:,.2f} | {row['stage3_mse']:,.2f} | "
            f"{row['delta_mse']:+,.2f} | {row['rel_change_pct']:+.2f}% |"
        )

    lines.extend(
        [
            "",
            "## Diagnostic Plot",
            "",
            f"![Predicted vs. Actual and Residual Profile]({plot_rel_path})",
            "",
        ]
    )

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
