"""Stage 2: Feature-level hybrid stacking with Ridge, XGBRegressor, and MLPRegressor."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import nnls
from sklearn.linear_model import Ridge
from sklearn.model_selection import StratifiedKFold
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from src.data import assign_elo_band


@dataclass
class Stage2Result:
    """Outputs and blend weights from Stage 2 hybrid stacking."""

    oof_blend: np.ndarray
    cal_blend: np.ndarray
    test_blend: np.ndarray
    oof_meta: np.ndarray
    cal_meta: np.ndarray
    test_meta: np.ndarray
    blend_weights: np.ndarray
    meta_names: tuple[str, ...] = ("Ridge", "XGBRegressor", "MLPRegressor")


def build_meta_features(X: pd.DataFrame, s1_preds: np.ndarray) -> np.ndarray:
    """Concatenate Stage-1 band predictions, central tendency/spread, and structural features."""
    p_median = np.median(s1_preds, axis=1, keepdims=True)
    p_std = np.sqrt(np.mean((s1_preds - p_median) ** 2, axis=1, keepdims=True))
    return np.hstack([s1_preds, p_median, p_std, X.to_numpy(dtype=np.float64)])


def _fit_non_negative_blend_weights(
    oof_meta: np.ndarray, y_true: np.ndarray
) -> np.ndarray:
    """Fit non-negative weights summing to 1 strictly on Stage-2 OOF predictions."""
    weights, _ = nnls(oof_meta, y_true)
    weight_sum = float(np.sum(weights))
    if weight_sum <= 1e-12:
        # Fallback to inverse residual variance (paper Eq. 6)
        mses = np.mean((oof_meta - y_true[:, None]) ** 2, axis=0)
        inv = 1.0 / np.clip(mses, 1e-6, None)
        return inv / np.sum(inv)
    return weights / weight_sum


def train_stage2_stacking(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    s1_oof: np.ndarray,
    X_cal: pd.DataFrame,
    s1_cal: np.ndarray,
    X_test: pd.DataFrame,
    s1_test: np.ndarray,
    n_splits: int = 5,
    seed: int = 42,
) -> Stage2Result:
    """Train 3 heterogeneous meta-learners and blend via OOF non-negative weights."""
    Z_train = build_meta_features(X_train, s1_oof)
    Z_cal = build_meta_features(X_cal, s1_cal)
    Z_test = build_meta_features(X_test, s1_test)
    y_tr_arr = np.asarray(y_train, dtype=np.float64)

    n_train = len(Z_train)
    n_meta = 3
    oof_meta = np.zeros((n_train, n_meta), dtype=np.float64)
    cal_meta_acc = np.zeros((len(Z_cal), n_meta), dtype=np.float64)
    test_meta_acc = np.zeros((len(Z_test), n_meta), dtype=np.float64)

    bands = assign_elo_band(y_tr_arr)
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)

    for fold_idx, (tr_idx, val_idx) in enumerate(cv.split(Z_train, bands)):
        scaler = StandardScaler()
        Z_f_tr = scaler.fit_transform(Z_train[tr_idx])
        Z_f_val = scaler.transform(Z_train[val_idx])
        Z_f_cal = scaler.transform(Z_cal)
        Z_f_te = scaler.transform(Z_test)
        y_f_tr = y_tr_arr[tr_idx]

        # 1. Ridge meta-learner
        ridge = Ridge(alpha=10.0, random_state=seed + fold_idx)
        ridge.fit(Z_f_tr, y_f_tr)
        oof_meta[val_idx, 0] = ridge.predict(Z_f_val)
        cal_meta_acc[:, 0] += ridge.predict(Z_f_cal) / n_splits
        test_meta_acc[:, 0] += ridge.predict(Z_f_te) / n_splits

        # 2. XGBoost meta-learner (uses unscaled Z or scaled Z; tree-invariant)
        xgb = XGBRegressor(
            n_estimators=400,
            max_depth=6,
            learning_rate=0.03,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=1.0,
            tree_method="hist",
            n_jobs=-1,
            random_state=seed + fold_idx,
        )
        xgb.fit(Z_train[tr_idx], y_f_tr)
        oof_meta[val_idx, 1] = xgb.predict(Z_train[val_idx])
        cal_meta_acc[:, 1] += xgb.predict(Z_cal) / n_splits
        test_meta_acc[:, 1] += xgb.predict(Z_test) / n_splits

        # 3. MLP meta-learner
        use_es = len(Z_f_tr) >= 30
        mlp = MLPRegressor(
            hidden_layer_sizes=(128, 64),
            activation="relu",
            solver="adam",
            alpha=1e-3,
            batch_size=min(256, max(16, len(Z_f_tr) // 4)),
            learning_rate_init=1e-3,
            max_iter=40,
            early_stopping=use_es,
            validation_fraction=0.1,
            n_iter_no_change=5,
            random_state=seed + fold_idx,
        )
        mlp.fit(Z_f_tr, y_f_tr)
        oof_meta[val_idx, 2] = mlp.predict(Z_f_val)
        cal_meta_acc[:, 2] += mlp.predict(Z_f_cal) / n_splits
        test_meta_acc[:, 2] += mlp.predict(Z_f_te) / n_splits

    blend_weights = _fit_non_negative_blend_weights(oof_meta, y_tr_arr)
    oof_blend = oof_meta @ blend_weights
    cal_blend = cal_meta_acc @ blend_weights
    test_blend = test_meta_acc @ blend_weights

    return Stage2Result(
        oof_blend=oof_blend,
        cal_blend=cal_blend,
        test_blend=test_blend,
        oof_meta=oof_meta,
        cal_meta=cal_meta_acc,
        test_meta=test_meta_acc,
        blend_weights=blend_weights,
    )
