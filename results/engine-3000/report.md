# Chess Puzzle Difficulty Prediction — Experiment Report

Implementation of the 3-stage stacking pipeline from Liang et al. (FedCSIS 2025), *"A Stacking-Based Ensemble Approach for Predicting Chess Puzzle Difficulty"*.

## Dataset & Split Summary
- **Configuration:** engine, seed 42, Stockfish 19 depth 5
- **Total valid puzzles:** 3,000
- **Splits (70% / 15% / 15% stratified):** Train = 2,100, Calibration = 450, Test = 450
- **Extracted features (39):** `solution_len, total_plies, side_to_move, piece_count, material_diff, legal_moves_start, in_check_start, capture_ratio, check_ratio, has_promotion, ends_in_mate, queen_sac_or_material_swing, solver_pins, opponent_pins, solver_hanging, opponent_hanging, solver_king_pressure, opponent_king_pressure, solver_control, opponent_control, first_move_capture, first_move_check, solver_quiet_moves, solver_underpromotions, solver_forks, solver_discovered_checks, forced_solver_moves, forced_replies, mean_solver_choices, max_solver_choices, mean_reply_choices, sf_first_eval_cp, sf_first_gap_cp, sf_min_gap_cp, sf_mean_candidates, sf_mean_best_changes, sf_max_stable_depth, sf_solution_match_rate, sf_eval_range_cp`
- **Stage 2 OOF non-negative blend weights:** Ridge = `0.3495`, XGBRegressor = `0.6342`, MLPRegressor = `0.0164`

## Overall Test Performance

| Model / Stage | Test MSE | Test RMSE |
|---|---:|---:|
| Global XGBoost Baseline | 134,101.00 | 366.20 |
| Stage 2 Hybrid Stack | 122,840.19 | 350.49 |
| Stage 3 (+ Residual Correction) | 123,263.44 | 351.09 |
| Stage 3 (90% Unmasked) | 117,918.55 | 343.39 |

- **Oracle 90% Unmasked MSE (theoretical perfect 10% mask on Stage 3):** 74,116.76
- **Uncertainty Mask Ratio (Stage 3 90% Unmasked MSE / Oracle 90% MSE):** 1.5910

## Per-Elo-Band MSE Breakdown (Baseline vs. Stage 3)

| Elo Band | Test N | Global XGB Baseline MSE | Stage 3 MSE | Delta MSE | Rel. Change |
|---|---:|---:|---:|---:|---:|
| <1300 | 196 | 118,639.40 | 115,183.39 | -3,456.01 | -2.91% |
| 1300-1499 | 54 | 114,823.20 | 90,939.31 | -23,883.89 | -20.80% |
| 1500-1699 | 55 | 120,192.64 | 89,072.13 | -31,120.51 | -25.89% |
| >=1700 | 145 | 167,455.72 | 159,192.52 | -8,263.20 | -4.93% |

## Diagnostic Plot

![Predicted vs. Actual and Residual Profile](pred_vs_actual.png)
