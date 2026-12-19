# Local recommendation measurements

Synthetic test profiles exercised the FastAPI route through TestClient. The private temporary database was discarded. Each synthetic game has one constructed mistake record, not an engine-derived observation. The benchmark uses actual catalog positions, global Elo inference, SQLite, snapshot building, historical retrieval, ranking, MMR, and response parsing. It excludes network transit, browser work and Stockfish analysis. Times are milliseconds over 30 warm calls plus a single cold call.

| 10k puzzles | Cold | p50 | p95 | p99 | Process peak MiB |
|---|---:|---:|---:|---:|---:|
| [Before](study/v2/serving-before.json), 1,000 attempts and 500 games | 1363.56 | 47.60 | 51.85 | 74.72 | 362.73 |
| [After](study/v2/serving-after.json), same counts | 1331.38 | 42.45 | 43.38 | 44.01 | 419.02 |
| [Confidence](study/v2/serving-confidence.json), 100 attempts and 50 games | 1293.48 | 30.16 | 31.08 | 32.02 | 412.28 |

The original reranker selected ten items for a dynamic request returning one. Returning immediately after the same first choice reduced median reranking from 5.73 to 0.24 ms. The historical feature transform now batches vectors. FAISS searches remain single-query because the local multi-query experiment failed to complete. No user profile cache was introduced. Snapshot reads reflect new inputs on each request. The catalog index belongs to the app instance and rebuilding the app refreshes it. Cold requests still construct the geometry index. Peak memory increased and tail estimates from 30 runs are noisy.

Run `.venv/bin/python -m src.serving_study --size 10000 --attempts 1000 --games 500 --runs 30 --output artifacts/local-latency.json` in a fresh process. Use --catalog for a larger local CSV or Parquet. Only 50,000 sampled positions were locally available. 100k and 500k tests are outstanding. Future measurements should isolate SQL, individual feature extraction, learned-model inference and serialization. Stage timings in JSON overlap and should not be summed.

## Final verification and longer histories

The default 12,000-puzzle probe with 10,000 previous attempts and 2,000 synthetic games exited with a native segmentation fault (139) on this Mac. A [single-thread diagnostic](study/v2/serving-long.json) completed with OMP_NUM_THREADS=1. The retrieval helper now temporarily limits FAISS single-query searches to one thread and restores the previous setting even on errors. No environment setting is required. This isolates a working mitigation. It does not identify the underlying native library defect.

The [same longer workload](study/v2/serving-long-default.json) completed with the default environment after the fix and also passed a five-request repeat. It measured 1,642.44 ms cold and 139.44 / 288.65 / 332.73 ms warm p50 / p95 / p99, with 433.31 MiB peak. The [final 10k rerun](study/v2/serving-final.json) at the original 1,000 attempts and 500 games measured 1,414.32 ms cold and 40.91 / 42.10 / 43.12 ms warm with 403 MiB peak. Cold latency and memory did not improve over the original baseline. Benchmark variance is not a confidence interval.
