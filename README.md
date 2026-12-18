# ChessSense

ChessSense recommends Lichess puzzles from a player's current skill and practice history. The [implementation plan](IMPLEMENTATION_PLAN.md) tracks five phases. The original difficulty experiment remains independently runnable.

## Local practice

Use Python 3.12 and install dependencies with `python -m pip install -r requirements.txt`. The commands assume the local 50,000-row Lichess CSV. To obtain it on a fresh checkout, run `python -c "from src.data import resolve_dataset_path; from pathlib import Path; print(resolve_dataset_path(None, Path('data')))"` in a project with an empty data directory. The upstream file can change. Retain the same input for exact replay.

```sh
python -m src.catalog data/lichess_sample_50000.csv data/chesssense.parquet --size 10000 --seed 42
python -m src.recommend --catalog data/chesssense.parquet --player alex suggest --rating 1500 --baseline rating
```

The catalog command validates required fields, selects the lowest SHA-256 hashes of seed and puzzle ID, writes compressed Parquet and prints DuckDB rating and tag aggregates. The Parquet rows retain FEN, Moves, Themes, Rating, PuzzleId and sample_seed. The practice loader also accepts the original CSV. The two baselines use published ratings. The difficulty experiment still excludes these metadata fields from training inputs.

Open a suggested puzzle link and play it. Record only an actual outcome. Replace PUZZLE_ID with the returned ID and choose `solved` or `missed`.

```sh
python -m src.recommend --catalog data/chesssense.parquet --player alex record PUZZLE_ID solved
python -m src.recommend --player alex profile
python -m src.recommend --catalog data/chesssense.parquet --player alex suggest --baseline history
```

Profiles are local names without authentication. The first suggestion initializes skill from the supplied rating or 1500. On subsequent calls, omit `--rating` to use updated Elo. Supplying it overrides the current query without resetting skill.

- The rating baseline sorts unseen puzzles by absolute distance from skill, then puzzle ID.
- The history baseline uses the same cold start. For each tracked tactical theme with more misses than successes it subtracts 100 × (misses − successes) / (attempts + 2) from rating distance. Only the largest applicable adjustment counts. These are heuristic defaults.
- Each result updates global Elo and each matching tracked theme independently, using K = 32 and expected score 1 / (1 + 10^((puzzle rating − skill) / 400)). New themes start at the pre-attempt global skill. See `MOTIFS` in src/catalog.py for tracked tags.
- SQLite stores profiles, skills and interactions in data/practice.sqlite. Each event includes UTC time, source, puzzle ID and rating, outcome, global ratings before and after, and theme ratings before the attempt. Order events by attempted_at then event_id. Each record command counts as another attempt.

## Synthetic practice

```sh
python -m src.simulate data/chesssense.parquet --db data/simulation.sqlite --users 10 --attempts 50 --seed 42 --min-skill 900 --max-skill 2100 --theme-spread 200
python -m src.recommend --catalog data/chesssense.parquet --db data/simulation.sqlite --source simulated --player sim-42-0 suggest
```

Each simulated player draws a hidden skill and theme offsets. A seeded generator samples distinct puzzles and draws outcomes from the Elo expectation using the average relevant offset. Synthetic timestamps start at 2020-01-01 UTC and advance one minute per attempt. Estimated skills start at 1500. Use a fresh database for an identical replay. The simulator refuses to overwrite prior simulated profiles. Source is part of the profile key, so matching names cannot mix real and simulated histories. Simulation checks software behavior and cannot establish real-player effectiveness.

## Predicting Lichess puzzle ratings

The experiment estimates a puzzle's rating from a position and a known solution. Each CSV row needs a FEN, a Rating and a Moves column. The first move sets up the puzzle. The solver starts on the second move.

## Reproduce the experiments

Use Python 3.12 with the dependencies in requirements.txt. Stockfish mode also needs a Stockfish executable on PATH or a path supplied with `--stockfish`. On macOS you can install it with `brew install stockfish`.

```sh
python -m pip install -r requirements.txt
python run_experiment.py --features original
python run_experiment.py --features tactical
python run_experiment.py --features tactical --sample-n 3000 --results-dir results/tactical-3000
python run_experiment.py --features engine --depth 5 --sample-n 3000 --results-dir results/engine-3000
python -m pytest -q
```

The default run uses tactical features and up to 50,000 puzzles. Supply `--csv` to select a specific file. Otherwise the loader uses the first CSV alphabetically in data/ or downloads the first requested rows from Lichess. For matched comparisons use the same file, sample size and seed. The reports below used lichess_sample_50000.csv and seed 42. Reports and diagnostic plots default to results/<features>/. Use separate output folders to keep multiple runs.

## Results

Test RMSE in rating points, lower is better. Compare rows within each sample size. The test sets contain 7,500 and 450 puzzles respectively.

| Puzzles | Features | XGBoost | Stage 3 stack |
|---:|---|---:|---:|
| 50,000 | [Original 12](results/report.md) | 374.51 | 373.97 |
| 50,000 | [Tactical 31](results/tactical/report.md) | 345.54 | 345.85 |
| 3,000 | [Tactical 31](results/tactical-3000/report.md) | 386.58 | 369.03 |
| 3,000 | [Tactical plus Stockfish 19 at depth 5](results/engine-3000/report.md) | 366.20 | 351.09 |

These are single-seed results. Some neural networks reached the 40-iteration limit before convergence. The engine comparison is a pilot.

## Feature definitions

- Tactical mode adds 19 features. Starting-position features measure absolute pins, attacked and undefended pieces, squares attacked around each king and total squares controlled. Attacks include pinned defenders. Solution features count choices before each recorded move, separating solver turns from replies. A forced move has one legal option. A fork attacks at least two opposing non-pawns with the moved piece. Quiet moves exclude checks, captures and promotions.
- Engine mode adds eight features. Stockfish searches each solver position independently. Scores use the solver's perspective and a mate value of 10,000 adjusted for distance. Features include initial evaluation, variation across positions, first and minimum best-to-second gaps, mean number of candidates within 50 centipawns among the top three, mean best-move changes across depths, maximum depth needed for the solution move to stay best and agreement with the supplied moves. A single legal move gets a zero gap. A final disagreement gets depth plus one.
- Engine searches default to depth 6. The SQLite cache in data/ stores results by engine name, depth, FEN, solution move and feature version. It saves every 100 new searches and on normal exit. Repeat the same command to reuse completed searches.
