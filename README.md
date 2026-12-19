# ChessSense

Personalized chess training through game-history analysis, adaptive recommendations, and tactical skill modeling.

![ChessSense training on a public puzzle with a synthetic profile](docs/quality/training.png)

## Why I built it

I built ChessSense because I wanted to improve my over-the-board chess performance and understand how a recommendation system could identify what I should practice next. A puzzle rating tells me how difficult a position is, but it leaves out what I missed in my last tournament. I wanted to see how game history, tactical weaknesses, content retrieval and adaptive ranking could work together to guide practice.

## Run the demo

Use Python 3.12, Node 22 and Make. The included 256-puzzle fixture works without Stockfish, a network dataset download, a model binary or a GPU.

```sh
make install
make demo
```

Open [ChessSense](http://127.0.0.1:5173) and [interactive API docs](http://127.0.0.1:5173/api/docs). The demo creates a clearly labeled simulated history. Select **Settings → New real profile** for your own practice. The default predictor is Elo unless there is a trained model from the same source. The demo and real profiles have separate event histories even when their names match.

For development, run make api and make frontend in separate terminals. The local-only service assumes a trusted device and has no authentication. See [.env.example](.env.example) for shell variables. Export them before starting. The optional Compose setup uses `docker compose up --build` and binds published ports to loopback.

## Train from your own games

1. Create a real profile. Under Connected Accounts paste a completed standard PGN or link a public Chess.com or Lichess username. Only authorized Lichess access requests private puzzle activity. Bounded public reads succeeded. Private OAuth and puzzle sync have been checked with mocks only. See [setup and consent](docs/integrations.md) and [data controls](docs/privacy.md).
2. Install Stockfish locally or set STOCKFISH to its executable. Open My Games and analyze a completed game. Inspect [engine evidence](docs/game_analysis.md) and [tactical classification](docs/tactical_classification.md).
3. Choose a [Tactical Profile](docs/personalization.md) practice block. Real MMR can draw from past mistakes. Ratings remain separate. Generation, display and completion are logged separately.
4. Try [Calculation](docs/otb_training.md) for blind SAN entry, a configurable timer and post-submission replay. Deep game analysis unlocks eligible personal positions in Find the Best Move.

![Completed fixture replay](docs/quality/history.png)
![Blind SAN training on a public fixture](docs/quality/calculation.png)

In [two matched synthetic cohorts](docs/research.md), adding game evidence increased weak-motif exposure at zero prior puzzle attempts and reduced it at 500. This study measures recommendation behavior under simulation. Human learning remains unmeasured.

## Training plans and evaluation

**Training Plan** builds editable sessions around an upcoming event, available days, daily minutes, time control, review queue and personal evidence. Optional weekly assessments reserve unseen puzzles and report first-move accuracy, matching depth and decision time separately from repeated practice.

[Adaptive weighting study](docs/research.md) · [Serving benchmark](docs/performance.md) · [Provider validation](docs/integration_validation.md) · [Before and after](docs/ui_audit.md)

In four synthetic cohorts, fixed combined history averaged 38.83% weak-theme exposure. Count-based gating averaged 38.51%. Fixed weighting remains the default. On a local 10,000-puzzle benchmark, warm median response time changed from 47.60 to 40.91 ms while peak memory increased. These runs do not measure human learning.

## Architecture

```mermaid
flowchart LR
    U[React chessboard] --> A[FastAPI]
    A --> V[python-chess validator]
    V --> S[(SQLite attempts and reviews)]
    S --> H[Point-in-time player state]
    H --> R[Difficulty, content, weakness and exploration retrieval]
    P[(Puzzle index)] --> R
    R --> F[Calibrated solve model or Elo]
    F --> M[Weighted scoring and MMR]
    M --> A
    A --> I[(Impressions)]
```

**Serving.** Default retrieval budgets are 200 difficulty, 150 content, 100 weakness and 50 exploration candidates. Binary search, tactical posting lists and a FAISS or scikit-learn cosine index produce a deduplicated pool. A higher probability means an easier puzzle for that player. Ranking rewards proximity to 70%, with a configurable diversity penalty and per-theme limits. The target is a design choice, not a demonstrated optimal learning rate.

**Feedback.** Completed attempts update global and theme Elo atomically. Reviews use 1, 2, 5, 14 or 30 days depending on hints, outcome and prior independent successes. A replayable history separates recommendation impressions from observed outcomes. The board hides solution tags and the line until completion. The separate explorer exposes ranking components for analysis.

![Dashboard showing synthetic history](docs/quality/dashboard.png)

[Mobile layout](docs/quality/mobile.png) · [API and architecture](docs/architecture.md) · [Ranking details](docs/recommendation_system.md) · [Data dictionary](docs/data_dictionary.md)

## Data and training

```mermaid
flowchart LR
    L[Lichess CSV] --> D[DuckDB seeded sample]
    D --> P[Parquet catalog]
    P --> C[Static chess features]
    P --> G[Synthetic environments]
    G --> E[(Source-labeled SQLite events)]
    E --> T[Presentation-time replay]
    C --> T
    T --> B[Train and tune]
    B --> K[Held-out calibration]
    K --> Q[Chronological test]
    Q --> A[Versioned artifacts and reports]
```

The [Lichess puzzle database](https://database.lichess.org/#puzzles) is distributed under CC0. The fixture contains selected puzzle fields. The large CSV, local histories, environment files, cached searches and binaries stay outside Git.

With data/lichess_sample_50000.csv available, reproduce the development experiment in a fresh workspace.

```sh
make data
make simulate
make train
make evaluate
make benchmark
make study
```

See [experiment instructions](docs/experiments.md) for input acquisition, optional FAISS, Stockfish, MLflow, larger runs and replay constraints. The original experiment CLI remains available with `python run_experiment.py --features tactical --results-dir artifacts/tactical`. Original [50k baseline](results/report.md), [50k tactical](results/tactical/report.md) and [3k engine pilot](results/engine-3000/report.md) reports are preserved.

## Results and tradeoffs

**Solve probability, simulated users.** The dev run used 3,668 events from 100 simulated players and 1,200 available puzzles. A chronological split reserved 734 outcomes for testing. Training, tuning and calibration used separate earlier segments.

| Predictor | ROC AUC | Log loss ↓ | Brier ↓ | ECE ↓ |
|---|---:|---:|---:|---:|
| Global Elo | 0.8624 | 0.5251 | 0.1546 | 0.0796 |
| Theme Elo | 0.8522 | 0.5509 | 0.1620 | 0.0910 |
| Logistic regression | 0.8579 | 0.4719 | 0.1501 | 0.0357 |
| XGBoost | 0.8671 | 0.4538 | 0.1446 | 0.0588 |

XGBoost had the lowest test log loss. Logistic regression had the smallest binned calibration error. [Reliability diagram](reports/dev/reliability.png) · [TreeSHAP contributions](reports/dev/solve-shap.png) · [Model card](docs/model_card.md)

**Recommendation policy, simulated players.** An independent response simulator played matched slates across six scenarios and three player seeds. Hybrid ranking averaged 60.0% solved. With MMR, mean cosine distance rose from 0.791 to 1.001 while solve rate fell to 55.6%, further from the 70% target. The intervals are wide. These results motivate tuning diversity and difficulty jointly. They do not establish an improvement in real learning or engagement.

**Retrieval.** Across 20 warm requests for 10,000 puzzles, median retrieval was 0.38 ms with FAISS and 1.29 ms with scikit-learn. FAISS retrieval plus ranking took 22.28 ms at the median, excluding network and database overhead. [Benchmark settings and distributions](reports/dev/benchmark.json)

**Puzzle difficulty.** Two matched splits of 1,200 Lichess puzzles produced mean Stage 3 RMSE of 423.06 with 12 original features, 391.33 with 31 tactical features and 357.30 with 39 features including Stockfish 19 at depth 5. On the separate 50,000-puzzle tactical run, single XGBoost slightly outperformed stacking. Data size and the feature set matter when interpreting model complexity.

[Full experiment report](reports/dev/report.md) · [Evaluation methodology](docs/evaluation.md) · [Raw policy outcomes](reports/dev/rollouts.csv)

## Validation and next work

```sh
make lint test
make browser
BUILT_DEMO=1 make browser
```

Browser tests use installed Chrome locally or Playwright Chromium in CI. Standard puzzle practice accepts the recorded line and alternative immediate mates. Other valid continuations may be rejected. Small cold-start groups, assumed synthetic behavior and the lack of human outcomes limit conclusions. Next steps are independent motif validation, prospective testing on consenting players and delayed assessment of learned tactics. See [implementation status](IMPLEMENTATION_PLAN.md).
