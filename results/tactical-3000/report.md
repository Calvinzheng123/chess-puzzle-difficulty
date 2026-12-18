# Chess Puzzle Difficulty Prediction — Experiment Report

Implementation of the 3-stage stacking pipeline from Liang et al. (FedCSIS 2025), *"A Stacking-Based Ensemble Approach for Predicting Chess Puzzle Difficulty"*.

## Dataset & Split Summary
- **Total valid puzzles:** 3,000
- **Splits (70% / 15% / 15% stratified):** Train = 2,100, Calibration = 450, Test = 450
- **Extracted features (31):** `solution_len, total_plies, side_to_move, piece_count, material_diff, legal_moves_start, in_check_start, capture_ratio, check_ratio, has_promotion, ends_in_mate, queen_sac_or_material_swing, solver_pins, opponent_pins, solver_hanging, opponent_hanging, solver_king_pressure, opponent_king_pressure, solver_control, opponent_control, first_move_capture, first_move_check, solver_quiet_moves, solver_underpromotions, solver_forks, solver_discovered_checks, forced_solver_moves, forced_replies, mean_solver_choices, max_solver_choices, mean_reply_choices`
- **Stage 2 OOF non-negative blend weights:** Ridge = `0.4194`, XGBRegressor = `0.5806`, MLPRegressor = `0.0000`

## Overall Test Performance

| Model / Stage | Test MSE | Test RMSE |
|---|---:|---:|
| Global XGBoost Baseline | 149,445.55 | 386.58 |
| Stage 2 Hybrid Stack | 135,393.05 | 367.96 |
| Stage 3 (+ Residual Correction) | 136,185.36 | 369.03 |
| Stage 3 (90% Unmasked) | 128,183.71 | 358.03 |

- **Oracle 90% Unmasked MSE (theoretical perfect 10% mask on Stage 3):** 86,652.27
- **Uncertainty Mask Ratio (Stage 3 90% Unmasked MSE / Oracle 90% MSE):** 1.4793

## Per-Elo-Band MSE Breakdown (Baseline vs. Stage 3)

| Elo Band | Test N | Global XGB Baseline MSE | Stage 3 MSE | Delta MSE | Rel. Change |
|---|---:|---:|---:|---:|---:|
| <1300 | 196 | 127,396.80 | 114,191.82 | -13,204.98 | -10.37% |
| 1300-1499 | 54 | 87,061.34 | 74,629.85 | -12,431.49 | -14.28% |
| 1500-1699 | 55 | 112,587.37 | 82,505.22 | -30,082.15 | -26.72% |
| >=1700 | 145 | 216,462.82 | 209,200.10 | -7,262.72 | -3.36% |

## Diagnostic Plot

![Predicted vs. Actual and Residual Profile](pred_vs_actual.png)
