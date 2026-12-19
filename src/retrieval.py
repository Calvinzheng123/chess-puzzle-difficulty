"""Static catalog index. Ratings and posting lists use binary search."""

from bisect import bisect_left
from collections import defaultdict
import math
import time
import random
import joblib
import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler, normalize
from src.user_features import describe


def search_neighbors(index, query, count):
    """Limit native parallelism for single-query searches on API worker threads."""
    import faiss

    previous = faiss.omp_get_max_threads()
    try:
        faiss.omp_set_num_threads(1)
        return index.search(query[None, :], count)[1][0]
    finally:
        faiss.omp_set_num_threads(previous)


def target_rating(elo, p):
    if not 0 < p < 1:
        raise ValueError("target must be between zero and one")
    return elo + 400 * math.log10((1 - p) / p)


def nearest(items, r, excluded, limit):
    i = bisect_left(items, (r, ""))
    j = i - 1
    while limit and (j >= 0 or i < len(items)):
        if i == len(items) or (j >= 0 and r - items[j][0] <= items[i][0] - r):
            pid = items[j][1]
            j -= 1
        else:
            pid = items[i][1]
            i += 1
        if pid not in excluded:
            yield pid
            limit -= 1


class Index:
    def __init__(self, catalog, backend="auto", engine=None):
        start = time.perf_counter()
        self.catalog = catalog
        self.ids = sorted(catalog)
        self.lookup = {pid: i for i, pid in enumerate(self.ids)}
        self.desc = describe(catalog, engine)
        keys = sorted(set.intersection(*(set(r) for r in self.desc.values())))
        raw = np.array(
            [[self.desc[i][k] for k in keys] for i in self.ids], dtype=np.float32
        )
        tags = np.array([k.startswith("tag_") for k in keys])
        blocks = [normalize(raw[:, tags]) * 1.4]
        if (~tags).any():
            blocks.append(normalize(StandardScaler().fit_transform(raw[:, ~tags])))
        self.matrix = np.ascontiguousarray(
            normalize(np.hstack(blocks)), dtype="float32"
        )
        self.ratings = sorted((p.rating, i) for i, p in catalog.items())
        self.by_theme = defaultdict(list)
        for r, pid in self.ratings:
            for t in sorted(catalog[pid].motifs):
                self.by_theme[t].append((r, pid))
        self.centers = {
            t: self.matrix[[self.lookup[i] for r, i in items]].mean(axis=0)
            for t, items in self.by_theme.items()
        }
        self.build(backend)
        self.seconds = time.perf_counter() - start

    def build(self, backend):
        if backend != "sklearn":
            try:
                import faiss

                self.nn = faiss.IndexFlatIP(self.matrix.shape[1])
                self.nn.add(self.matrix)
                self.backend = "faiss"
                return
            except ImportError:
                if backend == "faiss":
                    raise
        self.nn = NearestNeighbors(metric="cosine", algorithm="brute").fit(self.matrix)
        self.backend = "sklearn"

    def save(self, path):
        joblib.dump(self, path)

    def vector(self, pid):
        return self.matrix[self.lookup[pid]]

    def query(self, state):
        vec = [self.vector(x[-1]) for x in state.recent if x[-1] in self.lookup]
        v = (
            np.mean(vec, axis=0)
            if vec
            else np.zeros(self.matrix.shape[1], dtype=np.float32)
        )
        for t in sorted(state.count):
            if t in self.centers:
                v += self.centers[t] * state.weakness(t)
        return v / max(1e-8, float(np.linalg.norm(v)))

    def candidates(self, state, target=0.70, quotas=(200, 150, 100, 50), seed=42):
        start = time.perf_counter()
        r = target_rating(state.elo, target)
        seen = state.seen
        d, c, w, x = quotas
        pools = dict(
            difficulty=list(nearest(self.ratings, r, seen, d)),
            content=[],
            weakness=[],
            explore=[],
        )
        v = self.query(state)
        if c and np.linalg.norm(v):
            k = min(len(self.ids), c + len(seen))
            indices = (
                search_neighbors(self.nn, v, k)
                if self.backend == "faiss"
                else self.nn.kneighbors(v[None, :], k, return_distance=False)[0]
            )
            pools["content"] = [
                self.ids[i] for i in indices if self.ids[i] not in seen
            ][:c]
        rng = random.Random(seed + state.n)
        for name, budget in [("weakness", w), ("explore", x)]:
            if not budget:
                continue
            themes = sorted(
                self.by_theme,
                key=lambda t: (
                    -state.weakness(t)
                    if name == "weakness"
                    else (state.count[t], rng.random())
                ),
            )
            if name == "weakness":
                themes = [t for t in themes if state.weakness(t) > 0]
            chosen = {}
            from itertools import zip_longest

            for row in zip_longest(
                *(nearest(self.by_theme[t], r, seen, budget) for t in themes)
            ):
                for pid in row:
                    if pid:
                        chosen[pid] = 1
                    if len(chosen) >= budget:
                        break
                if len(chosen) >= budget:
                    break
            pools[name] = list(chosen)
        merged = defaultdict(list)
        for name, ids in pools.items():
            for pid in ids:
                merged[pid].append(name)
        return dict(merged), dict(
            counts={k: len(v) for k, v in pools.items()},
            unique=len(merged),
            overlap=sum(map(len, pools.values())) - len(merged),
            coverage=len(merged) / len(self.ids),
            ms=(time.perf_counter() - start) * 1000,
        )
