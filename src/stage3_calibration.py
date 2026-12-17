"""Stage 3: Post-hoc residual correction and 10% uncertainty-aware masking."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BAND_CENTERS = np.array([1100.0, 1400.0, 1600.0, 1850.0], dtype=np.float64)


@dataclass
class Stage3Result:
    """Outputs from Stage 3 calibration and uncertainty masking."""

    cal_preds: np.ndarray
    test_preds: np.ndarray
    test_uncertainty: np.ndarray
    keep_mask: np.ndarray
    oracle_keep_mask: np.ndarray


def _build_residual_features(
    y_hat_s2: np.ndarray, X: pd.DataFrame
) -> np.ndarray:
    """Build [y_hat_s2, y_hat_s2**2, solution_len] (+ structural prior if present)."""
    sol_len = X["solution_len"].to_numpy(dtype=np.float64)
    cols = [
        y_hat_s2,
        y_hat_s2**2,
        sol_len,
    ]
    if "structural_prior_s_star" in X.columns:
        cols.append(X["structural_prior_s_star"].to_numpy(dtype=np.float64))
    return np.column_stack(cols)


def _weighted_stage1_std(
    s1_preds: np.ndarray,
    center_pred: np.ndarray,
    bandwidth: float = 300.0,
) -> np.ndarray:
    """Compute proximity-weighted std across the 4 Stage-1 band predictions."""
    dists = np.abs(center_pred[:, None] - BAND_CENTERS[None, :])
    raw_w = np.exp(-0.5 * (dists / bandwidth) ** 2)
    weights = raw_w / np.clip(np.sum(raw_w, axis=1, keepdims=True), 1e-12, None)
    weighted_mean = np.sum(weights * s1_preds, axis=1, keepdims=True)
    weighted_var = np.sum(weights * (s1_preds - weighted_mean) ** 2, axis=1)
    return np.sqrt(np.clip(weighted_var, 0.0, None))


def compute_uncertainty_score(
    s1_preds: np.ndarray,
    s2_meta_preds: np.ndarray,
    s2_blend: np.ndarray,
    X: pd.DataFrame,
    mat_mean: float,
    mat_std: float,
    alpha: float = 1.0,
    beta: float = 1.0,
    gamma: float = 0.4,
    tau: float = 3.0,
) -> np.ndarray:
    """Compute per-puzzle uncertainty from Stage-2 disagreement, weighted Stage-1 std, and material outlier indicator."""
    s2_std = np.std(s2_meta_preds, axis=1)
    s1_wstd = _weighted_stage1_std(s1_preds, s2_blend)

    if "material_diff" in X.columns and mat_std > 1e-6:
        z_mat = (X["material_diff"].to_numpy(dtype=np.float64) - mat_mean) / mat_std
        extreme_mat = (np.abs(z_mat) > tau).astype(np.float64)
    else:
        extreme_mat = np.zeros(len(s2_blend), dtype=np.float64)

    return alpha * s2_std + beta * s1_wstd + gamma * extreme_mat


def fit_and_apply_stage3(
    X_train: pd.DataFrame,
    X_cal: pd.DataFrame,
    y_cal: np.ndarray,
    s1_cal: np.ndarray,
    s2_cal_meta: np.ndarray,
    s2_cal_blend: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    s1_test: np.ndarray,
    s2_test_meta: np.ndarray,
    s2_test_blend: np.ndarray,
    mask_fraction: float = 0.10,
    seed: int = 42,
) -> Stage3Result:
    """Fit residual corrector on calibration split and generate 10% uncertainty mask on test."""
    cal_residuals = np.asarray(y_cal, dtype=np.float64) - s2_cal_blend

    Z_cal_res = _build_residual_features(s2_cal_blend, X_cal)
    Z_test_res = _build_residual_features(s2_test_blend, X_test)

    corrector = Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            ("ridge", Ridge(alpha=50.0, random_state=seed)),
        ]
    )
    corrector.fit(Z_cal_res, cal_residuals)

    cal_preds = s2_cal_blend + corrector.predict(Z_cal_res)
    test_preds = s2_test_blend + corrector.predict(Z_test_res)

    # Fit material_diff z-score parameters strictly on X_train
    if "material_diff" in X_train.columns:
        mat_vals = X_train["material_diff"].to_numpy(dtype=np.float64)
        mat_mean = float(np.mean(mat_vals))
        mat_std = float(np.std(mat_vals))
    else:
        mat_mean, mat_std = 0.0, 1.0

    test_uncertainty = compute_uncertainty_score(
        s1_preds=s1_test,
        s2_meta_preds=s2_test_meta,
        s2_blend=s2_test_blend,
        X=X_test,
        mat_mean=mat_mean,
        mat_std=mat_std,
    )

    n_test = len(test_uncertainty)
    n_masked = max(1, int(round(mask_fraction * n_test))) if n_test > 1 else 0
    keep_mask = np.ones(n_test, dtype=bool)
    if n_masked > 0:
        worst_idx = np.argsort(test_uncertainty)[-n_masked:]
        keep_mask[worst_idx] = False

    oracle_keep_mask = np.ones(n_test, dtype=bool)
    if n_masked > 0:
        sq_errors = (np.asarray(y_test, dtype=np.float64) - test_preds) ** 2
        oracle_worst = np.argsort(sq_errors)[-n_masked:]
        oracle_keep_mask[oracle_worst] = False

    return Stage3Result(
        cal_preds=cal_preds,
        test_preds=test_preds,
        test_uncertainty=test_uncertainty,
        keep_mask=keep_mask,
        oracle_keep_mask=oracle_keep_mask,
    )
