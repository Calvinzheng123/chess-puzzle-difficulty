# Reproduction guide

Use Python 3.12, Node 22 and a fresh working directory. Run make install first. Optional CPU FAISS can be installed with .venv/bin/python -m pip install faiss-cpu. Use the same source CSV and library versions for strict replay. The archived run used Stockfish 19, XGBoost 3.1.2 and FAISS 1.16.1.

## Catalog and simulation

The demo runs on fixtures/demo.csv without a download. The full research commands expect data/lichess_sample_50000.csv. To acquire a new snapshot if that file is missing, use the existing streaming loader.

```sh
.venv/bin/python -c 'from pathlib import Path; from src.data import resolve_dataset_path; print(resolve_dataset_path(None, Path("data")))'
make data
make simulate
make train
make evaluate
make benchmark
make study
```

The first 50,000 rows of a newer Lichess export may differ. The raw snapshot is excluded from Git. Override CSV for data and benchmark. Simulation refuses to overwrite its database. Reuse an existing run with make train. Development paths are artifacts/dev.parquet and artifacts/dev.sqlite. The original difficulty CLI still accepts --features original, tactical or engine. Always use a fresh --results-dir to retain earlier reports.

For other profiles run make data CONFIG=configs/large.json and make simulate CONFIG=configs/large.json. Then pass --db artifacts/large.sqlite --catalog artifacts/large.parquet --out artifacts/large-run to python -m src.solve_model. Policy evaluation, benchmark and the aggregated report target the development paths. Large simulation was verified separately. Large training is more memory-intensive and was not benchmarked.

The simulator retains the legacy command and supports --scenario, --policy, --distribution, --session-length, --activity, --noise, --theme-spread, --min-skill, --max-skill and --seed. See [scenarios](../configs/scenarios.json). Random policy permits out-of-range puzzles. Near and preferred rerank a larger random pool. The mixed scenario combines preference offsets, fatigue, variable solving speed, forgetting and practice gains. These are modeling assumptions.

## Artifacts

- make train writes a versioned model bundle, metadata and reliability diagram under artifacts/run. Training is separate from API startup.
- make evaluate runs the independent policy simulator and refitted predictive ablations. make benchmark uses 10,000 puzzles and records warm latencies. make study runs the original stack with matched splits and native TreeSHAP. Stockfish is detected on PATH. To omit it, run python -m src.study --depth 0 followed by make report.
- make report regenerates [the development report](../reports/dev/report.md) and snapshots the report, model and SHA-256 manifest under artifacts/runs. Only aggregate results and synthetic rollout files belong in Git. Do not combine outputs from different configurations.
- Optionally install mlflow and run CHESS_MLFLOW=1 make report for a local SQLite tracking store. The optional integration has not been run here.
- Reports preserve the existing results/ tree. Scikit-learn MLP iteration warnings occurred. The experimental timing includes estimator calls across folds. Small changes in processor load can affect comparisons.

