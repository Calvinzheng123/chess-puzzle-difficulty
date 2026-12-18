# ChessSense implementation plan

ChessSense extends the existing puzzle difficulty experiment with adaptive practice. Keep catalog metadata outside difficulty-model inputs. Preserve event time and source so future models can reconstruct what was known before each attempt.

## Phase 1 — Data infrastructure and user modeling

**Status** Complete and validated on 2026-12-18

**Objective** Make puzzle data, player state and baseline practice reproducible and independently testable.

- [x] Audit the repository and verify existing difficulty features, Stockfish integration and model tests before changes.
- [x] Preserve the difficulty pipeline and its tests across integration.
- [x] Sample puzzles reproducibly and store them in Parquet.
- [x] Query catalog distributions with DuckDB.
- [x] Store user profiles and interaction events in SQLite.
- [x] Update global and theme-specific Elo estimates.
- [x] Generate configurable synthetic interactions and isolate them from real practice.
- [x] Provide rating and history baselines with cold-start handling.
- [x] Add and run automated unit and integration tests.

**Files** src/catalog.py, src/practice.py, src/simulate.py, src/recommend.py, tests/test_recommend.py, tests/test_chesssense.py, requirements.txt and README.md.

**Dependencies** Existing Python environment, local Lichess CSV, DuckDB for Parquet and analytics, standard library SQLite.

**Acceptance** Same seed and catalog reproduce sampled IDs and simulated histories. IDs survive round trips. Each attempt atomically updates the appropriate source and player. Both baselines return unseen puzzles for new and returning users.

**Tests** Check reproducibility, invalid inputs, aggregates, Elo arithmetic, persistence, source separation, ranking, exhaustion and the complete existing suite. Exercise the CLI against the local catalog without inserting test records into real profiles.

### Validation record

- Before changes, all 8 existing tests passed. After integration, `.venv/bin/python -m pytest -q` passed all 18 tests. Both runs emitted 25 existing scikit-learn convergence warnings. No difficulty model or existing test needed changes during Phase 1.
- With DuckDB 1.5.6, seed 42 and the local 50,000-row Lichess CSV, the catalog CLI wrote 10,000 puzzles to data/chesssense.parquet. DuckDB returned ratings from 399 to 3049. Generated catalogs and SQLite databases are ignored by Git.
- A temporary CLI run generated **500 simulated interactions** for 10 simulated profiles. SQLite contained only simulated events. Both baselines returned five unseen puzzles for sim-42-0. Automated checks cover deterministic replay, exact sample order, rollback, chronology, profile isolation and skill updates.
- No real-player effectiveness claim follows from these checks. The next task is Phase 2 puzzle and user features computed from prior events. See [README](README.md) for commands and assumptions.

## Phase 2 — Personalized recommendation engine

**Status** Implemented and validated locally

**Objective** Rank diverse relevant puzzles near a configurable solve probability, initially 70%.

- [x] Engineer puzzle and user features from information available at prediction time.
- [x] Add FAISS content retrieval with a scikit-learn fallback and merge multiple candidate sources.
- [x] Train logistic regression and XGBoost solve probability models.
- [x] Rank by target probability, tactical weaknesses, novelty and relevance.
- [x] Apply maximal marginal relevance (MMR) reranking.
- [x] Compare against both baselines with chronological evaluation and temporal leakage checks.

**Expected files** src/retrieval.py, src/user_features.py, src/solve_model.py, src/ranking.py, src/policy_eval.py, src/ablate.py, src/reviews.py and tests/test_rank.py.

**Dependencies** Phase 1 event snapshots, scikit-learn, XGBoost and optional FAISS.

**Acceptance** Produce reproducible top-k lists and source-labeled held-out comparisons using only earlier interactions. Report calibration, target error and diversity without assuming gains.

**Tests** Verify retrieval fallback, deduplication, target configuration, MMR, time boundaries and invariance to future events.

## Phase 3 — Interactive application

**Status** Implemented and validated locally

**Objective** Deliver playable recommendations and trustworthy real feedback.

- [x] Build FastAPI endpoints and a React and TypeScript interactive chessboard.
- [x] Validate solution moves server-side and record real attempts and recommendation impressions.
- [x] Display performance, tactical weaknesses and personalized explanations.

**Expected files** app/api.py, app/game.py, frontend/src/, tests/test_api.py and frontend/tests/flow.spec.ts.

**Dependencies** Phase 2 ranking, FastAPI, React and TypeScript, python-chess and durable interaction storage.

**Acceptance** A player can request, play and review a puzzle. Impressions and outcomes are attributable to the correct session and user.

**Tests** Exercise legal and illegal moves, duplicate submissions, session isolation, dashboard totals and an end-to-end browser flow.

## Phase 4 — Advanced machine learning

**Status** Partially implemented

**Objective** Evaluate whether richer representations improve personalization.

- [ ] Implement collaborative filtering and Bayesian Knowledge Tracing.
- [ ] Train a PyTorch GRU sequential model.
- [x] Integrate optional Stockfish features from the existing extractor.
- [x] Run ablations and bootstrap comparisons with local file tracking.
- [ ] Verify optional MLflow tracking.

**Expected files** src/collaborative.py, src/knowledge_tracing.py, src/sequential.py, src/engine_features.py, experiments/ablation.py and tests/test_models.py.

**Dependencies** Phase 2 evaluation, sufficient labeled histories, PyTorch and optional Stockfish and MLflow.

**Acceptance** Reproduce controlled comparisons on identical splits with uncertainty estimates and explicit data provenance.

**Tests** Verify sequence masking, skill updates, unseen users, tracking disabled, engine unavailable and repeatable comparisons.

## Phase 5 — Production engineering

**Status** Partially implemented

**Objective** Ship a versioned, measurable and reproducible system.

- [x] Serialize and version models and feature schemas.
- [ ] Package services with Docker and Docker Compose.
- [ ] Automate tests and linting with GitHub Actions.
- [x] Benchmark retrieval and inference latency.
- [x] Write comprehensive technical documentation and a professional README with architecture diagrams, reproducible experiments and verified results.

**Expected files** src/report.py, Dockerfile, compose.yaml, .github/workflows/ci.yml, src/benchmark.py, docs/, README.md and tests/test_solve.py.

**Dependencies** Stable application and model interfaces, Docker, CI runners and representative benchmark inputs.

**Acceptance** A clean checkout builds and serves a compatible model. Documented benchmarks include environment, workload and measured latency distributions.

**Tests** Run artifact round trips, version mismatch rejection, container smoke tests, lint, CI and reproducible benchmarks.

## Milestone ledger

The [expanded scope](docs/expanded-scope.txt) supersedes the earlier Streamlit proposal. All reported predictive and policy results below use synthetic player outcomes. The final values supersede the intermediate runs before presentation times were recorded.

### M1 — Validated

- Changed src/catalog.py, src/practice.py and src/simulate.py. Added src/environment.py, src/user_features.py and tests/test_replay.py.
- The original suite passed 18 tests with 25 convergence warnings before changes. After the initial feature work 24 passed. A separate scale check counted 100,000 simulated interactions across 1,000 users, seed 7, 10,000 puzzles. Six scenarios passed reproducibility checks.
- Store presentation time separately from completion. Overlapping slates consume only earlier completions. Legacy untimed rows are approximate. To reproduce the development data, follow make data and make simulate in [the experiment guide](docs/experiments.md). Never feed simulation_truth to the models.

### M2 — Validated

- Added src/solve_model.py and tests/test_solve.py. At this stage 25 tests passed. Later regression tests cover purging in-flight labels at split boundaries, timestamp ties and shared presentation times.
- Run make train on the frozen dev snapshot. Mixed seed 42 produced 3,668 rows from 100 users. Split counts were 2,200/367/367/734. Corrected test log losses were 0.5251 global Elo, 0.5509 theme Elo, 0.4719 logistic and 0.4538 XGBoost. Only three test events were first attempts. See reports/dev/solve.json for grouped estimates and pipeline fingerprint.

### M3 — Validated offline

- Added src/retrieval.py, src/ranking.py, src/reviews.py, src/policy_eval.py, src/ablate.py, configs/ranking.json and tests/test_rank.py. At this stage 27 tests passed.
- Run make evaluate for the 8 policies and 4 ranking variants, 6 environments and 3 matched seeds. Hybrid averaged 60.0% solved, MMR 55.6%, target 70%. Mean pairwise cosine distance increased from 0.791 to 1.001. Removing history features raised classifier log loss from 0.4538 to 0.4589. The small seed count and brief review horizon preclude firm conclusions. No claims about human learning.

### M4 — Validated locally

- Added app/api.py, app/game.py, fixtures/demo.csv and tests/test_api.py. Updated Python dependencies. Verified SQLite migration, hints, game completion, idempotency, castling, promotion and en passant. The suite reached 31 passing tests.
- Run make api. Profile names are local identifiers without authentication. Only recorded moves and immediate alternative mates are accepted. No deployment or real-player experiment was performed.

### M5 — Validated locally

- Added frontend/ with six React views, TypeScript, Vite, Tailwind and Playwright. Captured training, dashboard and mobile screenshots in docs/. npm run build passed. The initial bundle warning was resolved by separating chart and chess code.
- Chrome exercised player creation, recommendations, correct and incorrect moves, replay, updated stats, due reviews and algorithm switching. Inspected 1440×900 and 390×844 layouts. Fixed review-mode inheritance and stale boards on profile switch. Two browser tests passed using the Elo fallback and two passed in the built demo with a trained model. No UX study was conducted.

### M6 — Validated locally except optional MLflow

- Added src/study.py, src/benchmark.py, src/report.py and reports/dev/. Verified all 18 matched result rows and both native TreeSHAP contribution sums. Run make benchmark and make study after make evaluate. The original results/ directory is unchanged.
- 1,200 matched puzzles with seeds 42 and 73 and Stockfish 19 at depth 5 produced mean Stage 3 RMSE of 423.06, 391.33 and 357.30 for 12, 31 and 39 features. Neural network convergence warnings remain. Warm 10k-catalog retrieval p50 was 0.38 ms (FAISS) and 1.29 ms (scikit-learn). Local timestamped artifact snapshots and manifests verified. Optional MLflow execution remains outstanding.

### M7 — Local validation complete, container and hosted checks outstanding

- Added Makefile, app/demo.py, src/prepare.py, configs/, .env.example, pyproject.toml, requirements-dev.txt, Dockerfiles, Compose, nginx configuration, GitHub Actions, README and docs. Git exclusions cover local data, models, secrets and dependencies.
- Final make lint passed. make test passed 34 Python tests with convergence and dependency deprecation warnings, TypeScript checking and Vite production build. BUILT_DEMO=1 make browser passed both Chrome tests. Compose and workflow YAML parsed locally. Docker is absent and no hosted workflow was triggered.
- No new real interaction metrics were collected. The synthetic demo is the only prepopulated profile.

## Next session

1. Run make lint test and BUILT_DEMO=1 make browser. Use make demo on loopback to reproduce the application. See docs/experiments.md before regenerating artifacts.
2. On a Docker-enabled host run docker compose config, docker compose build and docker compose up. Check /api/health through the frontend and persistence after restart. Verify CI only after explicit permission to push.
3. In an optional MLflow environment run CHESS_MLFLOW=1 make report and verify saved parameters, timings, metrics and model artifacts. Keep file tracking as the default.
4. Expand matched seeds, review exposure and cold-start samples. Measure target deviation by player and retune weights on a separate validation simulation. Collect consented real data before assessing retention or human calibration.
5. Keep collaborative filtering, knowledge tracing, GRUs, Transformers, bandits and reinforcement learning deferred. Do not publish or push without authorization.
