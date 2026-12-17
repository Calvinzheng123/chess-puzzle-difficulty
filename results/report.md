# Chess Puzzle Difficulty Prediction — Experiment Report

Implementation of the 3-stage stacking pipeline from Liang et al. (FedCSIS 2025), *"A Stacking-Based Ensemble Approach for Predicting Chess Puzzle Difficulty"*.

## Dataset & Split Summary
- **Total valid puzzles:** 50,000
- **Splits (70% / 15% / 15% stratified):** Train = 35,000, Calibration = 7,500, Test = 7,500
- **Extracted features (12):** `solution_len, total_plies, side_to_move, piece_count, material_diff, legal_moves_start, in_check_start, capture_ratio, check_ratio, has_promotion, ends_in_mate, queen_sac_or_material_swing`
- **Stage 2 OOF non-negative blend weights:** Ridge = `0.0000`, XGBRegressor = `0.9338`, MLPRegressor = `0.0662`

## Overall Test Performance

| Model / Stage | Test MSE | Test RMSE |
|---|---:|---:|
| Global XGBoost Baseline | 140,260.92 | 374.51 |
| Stage 2 Hybrid Stack | 139,955.58 | 374.11 |
| Stage 3 (+ Residual Correction) | 139,850.66 | 373.97 |
| Stage 3 (90% Unmasked) | 138,828.39 | 372.60 |

- **Oracle 90% Unmasked MSE (theoretical perfect 10% mask on Stage 3):** 87,379.83
- **Uncertainty Mask Ratio (Stage 3 90% Unmasked MSE / Oracle 90% MSE):** 1.5888

## Per-Elo-Band MSE Breakdown (Baseline vs. Stage 3)

| Elo Band | Test N | Global XGB Baseline MSE | Stage 3 MSE | Delta MSE | Rel. Change |
|---|---:|---:|---:|---:|---:|
| <1300 | 3,270 | 121,371.27 | 121,382.06 | +10.79 | +0.01% |
| 1300-1499 | 918 | 96,896.88 | 92,531.87 | -4,365.01 | -4.50% |
| 1500-1699 | 843 | 89,353.02 | 87,216.39 | -2,136.63 | -2.39% |
| >=1700 | 2,469 | 198,783.69 | 199,875.64 | +1,091.96 | +0.55% |

## Diagnostic Plot

![Predicted vs. Actual and Residual Profile](pred_vs_actual.png)
