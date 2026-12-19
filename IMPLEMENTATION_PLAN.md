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

## Cross-platform extension

The next sequence supersedes the previous continuation queue. Keep previous experiment artifacts immutable.

1. Versioned migrations, generation versus display, outcome-safe skips and session reranking.
2. Completed PGN and provider imports, explicit consent, OAuth and data controls.
3. Historical engine analysis and evidence-based tactical classification.
4. Source-aware proficiency, retrieval and practice plans.
5. Blind OTB calculation and mixed positions.
6. Matched historical and simulated research protocols.
7. Browser checks, documentation and compatibility validation.


### Extension 1 — event infrastructure
Verified Desktop commit 12d5026 against the working tree and ran the baseline (34 passed and Vite built). Added src/migrations.py, tests/test_events.py, dynamic reranking in src/ranking.py, app/api.py and frontend/src. Generation, display and actions now have separate idempotency keys. Skips no longer update skills. Batch remains selectable. 35 tests passed and Vite built. No new performance claims. Continue with provider adapters and PGN storage. Rebuilds a bounded candidate pool per dynamic request.


### Extension 2 — imports
Added src/integrations, app/imports.py, Accounts.tsx, account and history migrations, keyring dependency, access-log exclusions, and test_imports.py. Four mocked import tests passed plus frontend build. Checked Chess.com PubAPI docs and Lichess OpenAPI 2.0.187. No live credentials, personal PGNs or verification against a real account. Continue with completed-only analysis. Remaining hardening includes interrupted sync recovery and provider-specific caching.


### Extension 3 — completed game review
Implemented app/history.py, src/history_analysis.py, src/tactics.py, configs/analysis.json, migration 3, MyGames.tsx and tests/test_history.py. Three tests passed including local Stockfish on a completed Fool's Mate, cache reuse and unavailable-engine handling. Frontend TypeScript and Vite compiled. Depth and confidence are heuristics. Unknown tactics remain unclassified. Cancel then restart interrupted jobs. Continue with cross-platform proficiency, retrieval and plans.


### Extension 4 — personal ranking
Added src/personalization.py, configs/personalization.json, migration 4, Tactical.tsx, test_personalization.py and changes in API, ranking and history tests. Six history/personalization tests passed plus production build. Real MMR uses source-aware, decayed evidence and a lazy FAISS or sklearn geometry index. Baseline algorithms remain available. Profile confidence is an evidence weight, not calibrated accuracy. Daily blocks are suggestions. Unknown dates use downweighted import time. Continue with blind SAN training and reviewed game positions.


### Extension 5 — calculation and mixed practice
Added app/calculation.py, migration 5, Calculation.tsx, test_calculation.py, mixed-position and browser tests. Eight calculation/history tests passed, Vite built, all three Chrome tests passed on loopback with local Stockfish. Stable analyzed game positions are required for mixed practice. The timer flags overtime and the engine checks the first divergent ply only. Personal position variety depends on imported histories. Next run matched synthetic ablations and document evidence requirements.


### Extension 6 — research
Added src/cross_study.py, tests/test_cross_study.py and docs/study. Two protocol tests passed. Generated matched.json and lower.json with two independently seeded synthetic cohorts of 100 users, five history lengths, seven policies and ten recommendations per cell per user. Each file includes 1,000 paired player bootstrap draws summarized as percentile intervals. In the seed 42 cohort M4 minus M2 weak exposure was +6.9 percentage points at zero and −5.0 at 500. The seed 83 cohort had the same direction. No learner outcomes inferred. The synthetic policies approximate the serving components. No fitted model was trained for these ablations. Real-data CLI verified with temporary test profiles only. Continue with end-to-end engineering validation.

### Extension 7 — engineering validation and handoff, 2026-12-18

The following status supersedes the earlier step-by-step continuation notes. The seven milestones now have working local paths. External validation and research gaps are listed below. All changes are local and unstaged.

| Area | Verified outcome | Still open |
|---|---|---|
| 1. Event infrastructure | Dynamic and batch modes, display and completion distinction, skip semantics, additive migrations and reopening tests | Broader load and concurrency tests, independent model training seeds |
| 2. Imports | Local PGN validation, provider mocks, OAuth challenge/state, deduplication, interrupted job recovery on single-process restart, export, manual retention and deletion | Live consent and verification, ETag caching and exhaustive provider error cases |
| 3. Analysis | Stockfish, replay, saved turns, conservative labels, initial and revised fixture audits in docs/study | Independently labeled test games, more ambiguous defenses and rare tactics, broader clock formats |
| 4. Personalization | Real-only time-filtered evidence, decayed estimates, nearest mistakes, normalized MMR, explanations and suggested plans | Calibrate weights, large-catalog memory and latency, automated daily block progression, explicit federation rating records |
| 5. Calculation | Blind SAN, board orientation, timer, replay, first-deviation adjudication, saved and mixed positions | Grade longer alternative branches, diversify mixed pools by strategic category, interrupted exercise resume |
| 6. Research | Matched simulations and read-only observational summary CLI, docs/research.md and docs/evaluation.md | Independent training runs, prospective data, unseen-position transfer and later-game recurrence. No human learning conclusion |
| 7. Engineering | README, docs, Playwright screenshots, local image builds and smoke checks | Full Compose networking and OS-specific keyring validation |

#### Final checks

- Initial Desktop baseline at 12d5026 was 34 Python tests passed with 113 warnings and a successful Vite build. Earlier committed results in reports/dev and results remain separate from docs/study.
- Final GitHub Desktop checkout ran make lint successfully across 55 Python files, make test with **54 passed, 373 warnings, 9.07 s**, then TypeScript and Vite production build passed. Warnings included FastAPI TestClient and joblib deprecations and existing short neural-network fit convergence warnings.
- TEST_ENGINE=1 BUILT_DEMO=1 make browser passed **3 of 3** in local Chrome in 10.5 s. The tests use isolated SQLite files, synthetic practice and a completed PGN fixture. Updated screenshots are docs/history.png and docs/calculation.png.
- Docker Compose config validation succeeded. Both local images built with Buildx. Isolated containers with networking disabled initialized the backend with a disposable SQLite database and Stockfish present, and passed nginx -t with a local backend alias. No external deployment.
- The revised detector audit used 256 public fixture puzzles. Pin agreement improved from 0/15 to 9/9 detections covering 9/18 tags on the same development sample. Fork agreement was 13/18 detections covering 13/29 tags. The lower-support rules stay available for inspection. See docs/tactical_classification.md for the ranking allowlist and limitations.
- New implementation files are under app, src/integrations, src, configs, frontend/src and tests. Migration versions 1–5 are in src/migrations.py. Experimental outputs are separate, aggregate files. No live account or personal history was used for validation.

#### Exact continuation

1. Work in the GitHub Desktop checkout. Run `make lint test` and `TEST_ENGINE=1 BUILT_DEMO=1 make browser` with Stockfish on PATH or STOCKFISH set. Use `make install` on a fresh checkout. Keep existing databases and historical experiment directories intact.
2. Address the first remaining integration gap using a disposable database, for example `CHESS_DB=artifacts/consent-check.sqlite make demo`. Only with the owner's consent, follow docs/integrations.md on 127.0.0.1, check a bounded public import, repeat it for deduplication, authorize Lichess puzzle:read, compare returned activity with the user's own account, verify incremental sync, revoke and inspect deletion on that disposable profile. Never commit the database, callback codes, private fixtures or exports. If no consent is available, proceed independently with sanitized provider contract tests.
3. Collect independently annotated completed positions for src/tactics.py and tests/test_history.py. Audit false positives for sacrifice and deflection. Recheck the allowlist in src/personalization.py and bump the analysis cache version when evidence rules change. Preserve both existing motif reports.
4. Run the commands in docs/evaluation.md with new output names. Compare adaptive game-history weights against M2 and M4, especially at 500 attempts. Measure the actual application path including snapshot construction and the lazy index. Separate simulation seeds from fitted model seeds. Use only frozen, consented histories for observational follow-up.
5. Extend tests/test_calculation.py for deeper branching alternatives and complete a loopback-only Compose end-to-end check with temporary volumes before claiming stack compatibility. Record actual results here. Do not push or deploy without a new request.

## Product quality iteration
1. Baseline complete on commit 7748832. All 137 tracked files matched Desktop. 54 tests passed, 373 warnings, TypeScript and Vite built. Exercised the ten routes in Chrome at nine viewport sizes with isolated demo and real-profile fixtures. See docs/ui_audit.md. Continue with responsive layouts and state handling.
2. Design system, board interactions and product refinement.
3. Event chronology, imports and integrity.
4. Adaptive sources and independent annotation audit.
5. Preparation and longitudinal measurement.
6. Serving benchmarks.
7. Visual, functional and container validation with portfolio documentation.


### Quality 2 — visual refinement
Revised frontend/src shell, design tokens, practice, Dashboard, Accounts, My Games, Tactical and Calculation. Hash routes, compact navigation, input guards and keyboard controls. Production build passed. Chrome captured 140 states before and after across nine sizes. At 1366×768 the training document changed from 801 to 762 px. No horizontal body overflow measured in the second matrix. Continue testing focus, account flows and charts. Next verify batch cutoffs in replay and integration boundaries.


### Quality 3 — event and provider verification
Added nullable decision_at, kept legacy rows, corrected presented_at to display and made replay use prediction cutoff. Browser exposure, first action, first submitted move and terminal events are distinct. Added tests/test_events.py batch and dynamic regression, src/public_check.py and disposable Make targets. 55 Python tests passed. Public profile reads and one game export succeeded. Private OAuth remains to be checked with consent. Continue with held-out simulation and independent tactical audit.

### Quality 4 — research
Added src/gating.py, expanded src/cross_study.py, weighted Explorer and ranking options and src/heldout.py. Four versioned reports in docs/study/v2 cross seeds 117 and 241 with means 1250 and 1550. M4 averaged 38.83% weak exposure and M7 38.51%. Keep fixed defaults. The 256-puzzle smoke protocol supports the new 250-history level with horizon three. Corrected the smoke expectation to 50 cells and all three protocol tests passed. The 5,000-position independent annotation run has no manual gold standard. Continue with optional planning and unseen assessments.


### Quality 5 — training
Added app/preparation.py, migration 6, Plan.tsx, weekly pool exclusion, daily controls and tests/test_preparation.py. Seven preparation and game tests passed and production build passed. Completion is manually recorded. Weekly measurement uses a four-week pool. Historical conversion and recurrence remain separate from the in-app summary. Next benchmark the real HTTP route with synthetic fixtures.


### Quality 6 — latency
src/serving_study.py benchmarks the real route with temporary synthetic fixtures. Median warm response 47.60 → 42.45 ms at 10k puzzles, 1k attempts and 500 games. Short-circuited dynamic MMR after the first choice and batched geometry transforms. Multi-query FAISS did not complete reliably in this local worker, so searches stay single-query. Peak memory increased. Larger catalogs need separate inputs. Continue with final visual checks and docs.

### Quality 7 — browser QA and engineering verification, 2026-12-19

This entry supersedes earlier continuation notes. The first remaining product milestone was final quality assurance. Changes are in the local Desktop checkout based on 7748832. No push or deployment.

- Read the existing audit and reran the built application before further frontend work. The first desktop visual check detected a resized analysis board. Inspection confirmed that the smaller board kept its controls in view. Replaced raw UCI and mate sentinels with SAN and mate distances, removed the empty graph, gave graph turns full-height hit areas and added keyboard and touch checks. Corrected duplicate chart dates, mobile drawer focus restoration, count labels and long names. See [before and after](docs/ui_audit.md).
- Final exploratory pass covered 158 screens at nine viewport sizes including Training Plan, game analysis and calculation. No measured horizontal overflow, console errors or failed HTTP responses in that pass. Desktop and phone grids in frontend/tests/visual-*.json cover 22 rendered states. Reviewed the changed screenshots before accepting the baseline. The grids supplement direct inspection. Actual devices, cross-browser rendering and every error state remain unverified.
- Added in-app repeat retention and later game conversion in app/preparation.py and Plan.tsx. Repeated positions and unseen assessments remain separate. Manual completion and limited four-week assessment pools are intentional limitations. No causal claims or private study data.
- Updated README, docs/architecture.md, docs/data_dictionary.md, docs/design_system.md, docs/evaluation.md, docs/integration_validation.md, docs/otb_training.md, docs/performance.md, docs/personalization.md, docs/research.md, docs/ui_audit.md, docs/quality and docs/study/v2. Historical experiment artifacts remain unchanged.
- In the longer 12k puzzle, 10k attempt and 2k synthetic game probe the default native worker exited 139. One OpenMP thread completed. A scoped FAISS single-query limit in src/retrieval.py and src/personalization.py completed the 30-request and five-request repeats with no environment override. tests/test_rank.py checks restoration including failure. The root native-library cause is unconfirmed. The final 10k benchmark median was 40.91 ms warm versus 47.60 before. Cold latency and peak memory rose to 1,414.32 ms and 403 MiB. See the linked raw reports in docs/performance.md.
- Docker Compose configuration passed. Both images built locally. Checked disposable backend startup, Stockfish availability and nginx syntax. An isolated Compose check initially returned 502 during startup. Added health-dependent ordering in compose.yaml, then verified first-request success for the proxied API and frontend with an internal network, no published ports and no mounted personal volume. Test containers were removed.
- Desktop validation ran make lint across 61 Python files. make test passed 63 Python tests in 14.17 s with 413 warnings, including dependency deprecations and existing short neural-network convergence warnings. TypeScript and the Vite production build passed. Local document links checked. TEST_ENGINE=1 BUILT_DEMO=1 make browser passed all six Chrome tests in 24.9 s in the Desktop checkout without updating snapshots.

#### Remaining work in priority order

1. Reproduce from the repository root with `make lint test`, then `TEST_ENGINE=1 BUILT_DEMO=1 make browser` with local Chrome and Stockfish. Inspect frontend/test-results before updating a baseline. For an isolated manual run use `make validate-local`. Verify drag, promotion, long-SAN and drawer focus on physical touch devices and a second browser. Keep screenshot tests independent of personal profiles.
2. Run the consent-only steps in docs/integration_validation.md when authorized. Private OAuth, keyring persistence and real puzzle activity remain mock-verified. Without authorization proceed to the next item.
3. Use `.venv/bin/python -m src.heldout --size 5000 --seed 93 --manual private/labels.json --output artifacts/adjudication.json` after obtaining independent judgments. Keep unsupported themes out of the ranking allowlist. No manually adjudicated results yet.
4. Extend the serving probe with a larger authorized catalog for 100k and 500k and separate SQL, model and serialization timers. Retest native thread handling on Linux and macOS. Preserve all current reports by using fresh output names. Validate real retention, unseen transfer and time-control effects only on consented longitudinal data. No hosted CI result or external deployment is claimed.
