# ChessSense • local development experiment

All player events and policy outcomes here are simulated. Puzzle ratings come from the local Lichess extract. No educational or engagement outcome was measured.

Model simulated-5c64517a7c-42 used 3668 interactions by 100 synthetic players. Chronological train, tune, sigmoid calibration and test counts were [2200, 367, 367, 734]. Mixed behavior, seed 42, variable activity up to 60 attempts, 1,200 puzzles sampled with seed 42. PR area uses average precision. ECE uses ten equal-width bins.

| Estimator | ROC AUC | AP | Log loss | Brier | ECE |
|---|---:|---:|---:|---:|---:|
| elo | 0.8624 | 0.8699 | 0.5251 | 0.1546 | 0.0796 |
| theme | 0.8522 | 0.8600 | 0.5509 | 0.1620 | 0.0910 |
| logistic | 0.8579 | 0.8681 | 0.4719 | 0.1501 | 0.0357 |
| xgb | 0.8671 | 0.8722 | 0.4538 | 0.1446 | 0.0588 |

![Reliability](reliability.png)

## Simulated policies

Matched seeds [17, 29, 61] across static, specialist, learning, fatigue, decay, mixed. Each starts with 12 warm-up events then plays the recommended slate. Intervals resample player seeds across environments 1,000 times. With three independent seeds, treat these as descriptive only. Absolute deviation compares mean slate success with the 70% target. Diversity is mean pairwise cosine distance.

| Policy | Solved | 95% interval | Deviation | Diversity | Catalog | Mean ms |
|---|---:|---:|---:|---:|---:|---:|
| content | 85.0% | 70.0%–100.0% | 15.0% | 0.304 | 2.3% | 8.26 |
| history | 49.4% | 10.0%–78.3% | 20.6% | 0.830 | 2.8% | 0.40 |
| hybrid | 60.0% | 18.3%–91.7% | 10.0% | 0.791 | 3.3% | 13.69 |
| mmr | 55.6% | 10.0%–88.3% | 14.4% | 1.001 | 2.9% | 17.85 |
| no_content | 60.0% | 13.3%–95.0% | 10.0% | 0.995 | 3.0% | 12.91 |
| no_mmr | 60.6% | 23.3%–88.3% | 9.4% | 0.935 | 2.8% | 15.31 |
| no_review | 55.6% | 10.0%–88.3% | 14.4% | 1.001 | 2.9% | 17.36 |
| no_weakness | 59.4% | 10.0%–96.7% | 10.6% | 1.001 | 2.9% | 16.12 |
| personalized | 61.1% | 10.0%–98.3% | 8.9% | 0.741 | 3.3% | 13.84 |
| random | 59.4% | 41.7%–90.0% | 10.6% | 0.979 | 2.5% | 0.28 |
| rating | 46.7% | 10.0%–75.0% | 23.3% | 0.959 | 3.4% | 0.25 |
| target | 58.3% | 18.3%–80.0% | 11.7% | 0.952 | 3.6% | 0.25 |

![Environments](environments.png)

Ablations in ablation.json refit the solve model. Policy variants disable individual ranking signals. Correlated inputs remain. No unobserved puzzle is labeled a dislike.

## Matched difficulty comparison

1200 Lichess puzzles, Stockfish 19 depth 5. RMSE intervals resample held-out puzzles 500 times per split. Fit and prediction are cumulative estimator-call seconds and milliseconds. Stack timings include out-of-fold and calibration batches and are not online latency.

| Seed | Features | Model | RMSE | 95% interval | MAE | R² | Fit s | Predict ms |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 42 | 12 | XGBoost | 481.78 | 437.4–528.2 | 385.54 | 0.231 | 0.277 | 1.36 |
| 42 | 12 | Stage 2 | 444.93 | 399.4–488.0 | 350.84 | 0.345 | 3.381 | 13.19 |
| 42 | 12 | Stage 3 | 429.75 | 391.4–469.0 | 344.27 | 0.388 | 3.381 | 13.23 |
| 42 | 31 | XGBoost | 442.35 | 397.2–489.6 | 340.74 | 0.352 | 0.198 | 1.10 |
| 42 | 31 | Stage 2 | 404.97 | 361.4–444.3 | 313.66 | 0.457 | 3.228 | 12.51 |
| 42 | 31 | Stage 3 | 402.60 | 362.3–444.4 | 314.52 | 0.463 | 3.229 | 12.55 |
| 42 | 39 | XGBoost | 365.36 | 326.2–404.5 | 287.18 | 0.558 | 0.248 | 1.19 |
| 42 | 39 | Stage 2 | 353.62 | 317.4–387.4 | 284.91 | 0.586 | 3.272 | 12.38 |
| 42 | 39 | Stage 3 | 353.60 | 317.5–387.1 | 285.78 | 0.586 | 3.272 | 12.41 |
| 73 | 12 | XGBoost | 484.60 | 436.2–536.9 | 383.88 | 0.179 | 0.160 | 1.13 |
| 73 | 12 | Stage 2 | 415.68 | 370.5–457.9 | 329.88 | 0.396 | 3.076 | 12.53 |
| 73 | 12 | Stage 3 | 416.37 | 370.6–459.1 | 330.95 | 0.394 | 3.077 | 12.56 |
| 73 | 31 | XGBoost | 410.11 | 363.5–454.9 | 318.84 | 0.412 | 0.194 | 1.08 |
| 73 | 31 | Stage 2 | 382.07 | 338.4–422.1 | 295.73 | 0.490 | 3.160 | 12.46 |
| 73 | 31 | Stage 3 | 380.07 | 336.8–419.3 | 295.40 | 0.495 | 3.160 | 12.49 |
| 73 | 39 | XGBoost | 376.76 | 344.8–412.8 | 308.34 | 0.504 | 0.249 | 1.14 |
| 73 | 39 | Stage 2 | 361.75 | 322.2–395.5 | 291.10 | 0.542 | 3.257 | 12.34 |
| 73 | 39 | Stage 3 | 360.99 | 323.0–394.6 | 290.09 | 0.544 | 3.257 | 12.38 |

See difficulty.json for per-band metrics and split hashes. Small split sizes and MLP convergence warnings limit inference. Native TreeSHAP explains the first seed’s 31-feature XGBoost baseline and raw solve logits before calibration.

![Difficulty contributions](difficulty-shap.png)

![Solve contributions](solve-shap.png)
