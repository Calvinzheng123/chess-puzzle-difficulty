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

**Status** Pending

**Objective** Rank diverse relevant puzzles near a configurable solve probability, initially 70%.

- [ ] Engineer puzzle and user features from information available at prediction time.
- [ ] Add FAISS content retrieval with a scikit-learn fallback and merge multiple candidate sources.
- [ ] Train logistic regression and XGBoost solve probability models.
- [ ] Rank by target probability, tactical weaknesses, novelty and relevance.
- [ ] Apply maximal marginal relevance (MMR) reranking.
- [ ] Compare against both baselines with chronological evaluation and temporal leakage checks.

**Expected files** src/retrieval.py, src/user_features.py, src/solve_model.py, src/ranking.py, src/chronological_eval.py and tests/test_ranking.py.

**Dependencies** Phase 1 event snapshots, scikit-learn, XGBoost and optional FAISS.

**Acceptance** Produce reproducible top-k lists and source-labeled held-out comparisons using only earlier interactions. Report calibration, target error and diversity without assuming gains.

**Tests** Verify retrieval fallback, deduplication, target configuration, MMR, time boundaries and invariance to future events.

## Phase 3 — Interactive application

**Status** Pending

**Objective** Deliver playable recommendations and trustworthy real feedback.

- [ ] Build FastAPI endpoints and a Streamlit interactive chessboard.
- [ ] Validate solution moves server-side and record real attempts and recommendation impressions.
- [ ] Display performance, tactical weaknesses and personalized explanations.

**Expected files** app/api.py, app/board.py, app/dashboard.py and tests/test_app.py.

**Dependencies** Phase 2 ranking, FastAPI, Streamlit, python-chess and durable interaction storage.

**Acceptance** A player can request, play and review a puzzle. Impressions and outcomes are attributable to the correct session and user.

**Tests** Exercise legal and illegal moves, duplicate submissions, session isolation, dashboard totals and an end-to-end browser flow.

## Phase 4 — Advanced machine learning

**Status** Pending

**Objective** Evaluate whether richer representations improve personalization.

- [ ] Implement collaborative filtering and Bayesian Knowledge Tracing.
- [ ] Train a PyTorch GRU sequential model.
- [ ] Integrate optional Stockfish features from the existing extractor.
- [ ] Run ablations and statistical comparisons with optional MLflow tracking.

**Expected files** src/collaborative.py, src/knowledge_tracing.py, src/sequential.py, src/engine_features.py, experiments/ablation.py and tests/test_models.py.

**Dependencies** Phase 2 evaluation, sufficient labeled histories, PyTorch and optional Stockfish and MLflow.

**Acceptance** Reproduce controlled comparisons on identical splits with uncertainty estimates and explicit data provenance.

**Tests** Verify sequence masking, skill updates, unseen users, tracking disabled, engine unavailable and repeatable comparisons.

## Phase 5 — Production engineering

**Status** Pending

**Objective** Ship a versioned, measurable and reproducible system.

- [ ] Serialize and version models and feature schemas.
- [ ] Package services with Docker and Docker Compose.
- [ ] Automate tests and linting with GitHub Actions.
- [ ] Benchmark retrieval and inference latency.
- [ ] Write comprehensive technical documentation and a professional README with architecture diagrams, reproducible experiments and verified results.

**Expected files** src/artifacts.py, Dockerfile, compose.yaml, .github/workflows/ci.yml, benchmarks/latency.py, docs/, README.md and tests/test_artifacts.py.

**Dependencies** Stable application and model interfaces, Docker, CI runners and representative benchmark inputs.

**Acceptance** A clean checkout builds and serves a compatible model. Documented benchmarks include environment, workload and measured latency distributions.

**Tests** Run artifact round trips, version mismatch rejection, container smoke tests, lint, CI and reproducible benchmarks.
