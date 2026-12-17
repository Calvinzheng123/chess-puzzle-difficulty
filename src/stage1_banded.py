"""Stage 1: 4 Elo-banded MLP regressors with strict 5-fold out-of-fold predictions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import MinMaxScaler

from src.data import ELO_BAND_NAMES, assign_elo_band


@dataclass
class Stage1Result:
    """Outputs and fold metadata from Stage 1 Elo-banded training."""

    oof_preds: np.ndarray
    cal_preds: np.ndarray
    test_preds: np.ndarray
    band_names: tuple[str, ...]
    fold_indices: List[Tuple[np.ndarray, np.ndarray]]


def _build_band_mlp(n_samples: int, seed: int) -> MLPRegressor:
    use_early_stopping = n_samples >= 30
    return MLPRegressor(
        hidden_layer_sizes=(128, 64),
        activation="relu",
        solver="adam",
        alpha=1e-4,
        batch_size=min(256, max(16, n_samples // 4)),
        learning_rate_init=1e-3,
        max_iter=40,
        early_stopping=use_early_stopping,
        validation_fraction=0.1,
        n_iter_no_change=5,
        random_state=seed,
    )


def train_stage1_banded_models(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_cal: pd.DataFrame,
    X_test: pd.DataFrame,
    n_splits: int = 5,
    seed: int = 42,
) -> Stage1Result:
    """Train 4 Elo-banded MLPs inside a strict 5-fold CV loop.

    MinMaxScaler([0, 1]) is fit strictly inside each fold on that fold's
    training rows. Every training row receives out-of-fold predictions from
    all 4 band models; calibration and test rows receive fold-averaged
    predictions.
    """
    X_tr_arr = X_train.to_numpy(dtype=np.float64)
    X_cal_arr = X_cal.to_numpy(dtype=np.float64)
    X_te_arr = X_test.to_numpy(dtype=np.float64)
    y_tr_arr = np.asarray(y_train, dtype=np.float64)

    n_train = len(X_tr_arr)
    n_bands = len(ELO_BAND_NAMES)
    bands = assign_elo_band(y_tr_arr)

    oof_preds = np.zeros((n_train, n_bands), dtype=np.float64)
    cal_preds_acc = np.zeros((len(X_cal_arr), n_bands), dtype=np.float64)
    test_preds_acc = np.zeros((len(X_te_arr), n_bands), dtype=np.float64)

    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    fold_indices: List[Tuple[np.ndarray, np.ndarray]] = []

    for fold_idx, (tr_idx, val_idx) in enumerate(cv.split(X_tr_arr, bands)):
        if np.intersect1d(tr_idx, val_idx).size > 0:
            raise AssertionError("Train/val index overlap detected in Stage 1 CV.")
        fold_indices.append((tr_idx, val_idx))

        # Fit MinMaxScaler strictly inside the current fold
        scaler = MinMaxScaler(feature_range=(0.0, 1.0))
        X_fold_tr = scaler.fit_transform(X_tr_arr[tr_idx])
        X_fold_val = scaler.transform(X_tr_arr[val_idx])
        X_fold_cal = scaler.transform(X_cal_arr)
        X_fold_te = scaler.transform(X_te_arr)

        y_fold_tr = y_tr_arr[tr_idx]
        fold_bands = bands[tr_idx]

        for band_id in range(n_bands):
            band_mask = fold_bands == band_id
            if np.sum(band_mask) < 2:
                fallback_mean = float(np.mean(y_fold_tr))
                oof_preds[val_idx, band_id] = fallback_mean
                cal_preds_acc[:, band_id] += fallback_mean / n_splits
                test_preds_acc[:, band_id] += fallback_mean / n_splits
                continue

            X_band = X_fold_tr[band_mask]
            y_band = y_fold_tr[band_mask]

            mlp = _build_band_mlp(
                n_samples=len(X_band), seed=seed + fold_idx * 10 + band_id
            )
            mlp.fit(X_band, y_band)

            oof_preds[val_idx, band_id] = mlp.predict(X_fold_val)
            cal_preds_acc[:, band_id] += mlp.predict(X_fold_cal) / n_splits
            test_preds_acc[:, band_id] += mlp.predict(X_fold_te) / n_splits

    return Stage1Result(
        oof_preds=oof_preds,
        cal_preds=cal_preds_acc,
        test_preds=test_preds_acc,
        band_names=ELO_BAND_NAMES,
        fold_indices=fold_indices,
    )
