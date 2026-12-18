"""Warm local request benchmarks with exact nearest-neighbor backends."""

import argparse
import time
import platform
import sys
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from src.user_features import State
from src.retrieval import Index
from src.catalog import load_catalog
from src.ranking import rank
from src.solve_model import load


def benchmark(path, repeats):
    model = load("artifacts/run/model.joblib")
    cat = load_catalog(path)
    state = State()
    now = datetime.now(timezone.utc)
    for i, pid in enumerate(sorted(cat)[:20]):
        p = cat[pid]
        state.observe(
            dict(
                puzzle=pid,
                puzzle_rating=p.rating,
                solved=i % 2,
                time=now,
                session_id="s",
                duration=None,
                hints=0,
            ),
            p.motifs,
        )
    results = {}
    idx = Index(cat, "sklearn")
    for backend in ("sklearn", "faiss"):
        start = time.perf_counter()
        try:
            idx.build(backend)
        except ImportError:
            continue
        build = time.perf_counter() - start
        save = Path("artifacts") / (backend + ".joblib")
        idx.save(save)
        times = []
        for i in range(repeats + 1):
            t = time.perf_counter()
            rows, stats = rank(idx, state, now, model, seed=i)
            total = (time.perf_counter() - t) * 1000
            if i:
                times.append([stats["ms"], total])
        results[backend] = dict(
            build_seconds=build,
            serialized_bytes=save.stat().st_size,
            matrix_bytes=idx.matrix.nbytes,
            retrieval_ms=np.percentile(times, [50, 95], axis=0)[:, 0].tolist(),
            ranking_inclusive_ms=np.percentile(times, [50, 95], axis=0)[:, 1].tolist(),
            last_request=stats,
        )
    report = dict(
        source="synthetic history",
        model=model["report"]["version"],
        platform=platform.platform(),
        python=sys.version,
        catalog=str(path),
        size=len(cat),
        repeats=repeats,
        initial_index_seconds=idx.seconds,
        backends=results,
    )
    Path("reports/dev/benchmark.json").write_text(json.dumps(report, indent=2))
    print(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("data/chesssense.parquet"))
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args()
    benchmark(args.catalog, args.repeats)
