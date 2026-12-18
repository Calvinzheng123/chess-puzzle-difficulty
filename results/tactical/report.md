# Chess Puzzle Difficulty Prediction — Experiment Report

Implementation of the 3-stage stacking pipeline from Liang et al. (FedCSIS 2025), *"A Stacking-Based Ensemble Approach for Predicting Chess Puzzle Difficulty"*.

## Dataset & Split Summary
- **Total valid puzzles:** 50,000
- **Splits (70% / 15% / 15% stratified):** Train = 35,000, Calibration = 7,500, Test = 7,500
- **Extracted features (31):** `solution_len, total_plies, side_to_move, piece_count, material_diff, legal_moves_start, in_check_start, capture_ratio, check_ratio, has_promotion, ends_in_mate, queen_sac_or_material_swing, solver_pins, opponent_pins, solver_hanging, opponent_hanging, solver_king_pressure, opponent_king_pressure, solver_control, opponent_control, first_move_capture, first_move_check, solver_quiet_moves, solver_underpromotions, solver_forks, solver_discovered_checks, forced_solver_moves, forced_replies, mean_solver_choices, max_solver_choices, mean_reply_choices`
- **Stage 2 OOF non-negative blend weights:** Ridge = `0.0000`, XGBRegressor = `0.9381`, MLPRegressor = `0.0619`

## Overall Test Performance

| Model / Stage | Test MSE | Test RMSE |
|---|---:|---:|
| Global XGBoost Baseline | 119,395.10 | 345.54 |
| Stage 2 Hybrid Stack | 119,570.53 | 345.79 |
| Stage 3 (+ Residual Correction) | 119,615.30 | 345.85 |
| Stage 3 (90% Unmasked) | 112,133.57 | 334.86 |

- **Oracle 90% Unmasked MSE (theoretical perfect 10% mask on Stage 3):** 72,996.12
- **Uncertainty Mask Ratio (Stage 3 90% Unmasked MSE / Oracle 90% MSE):** 1.5362

## Per-Elo-Band MSE Breakdown (Baseline vs. Stage 3)

| Elo Band | Test N | Global XGB Baseline MSE | Stage 3 MSE | Delta MSE | Rel. Change |
|---|---:|---:|---:|---:|---:|
| <1300 | 3,270 | 99,459.07 | 100,872.30 | +1,413.23 | +1.42% |
| 1300-1499 | 918 | 94,542.18 | 94,390.10 | -152.08 | -0.16% |
| 1500-1699 | 843 | 80,859.90 | 83,260.15 | +2,400.26 | +2.97% |
| >=1700 | 2,469 | 168,196.62 | 166,230.84 | -1,965.78 | -1.17% |

## Diagnostic Plot

![Predicted vs. Actual and Residual Profile](pred_vs_actual.png)
