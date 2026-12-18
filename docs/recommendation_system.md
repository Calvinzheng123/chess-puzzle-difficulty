# Recommending a slate

## State before scoring

Start from the player's initial Elo (1500 by default). Replay completed events by UTC completion and event ID. An impression can use only events already completed when it was generated. Outcomes update global and matching motif Elo independently with K = 32. New themes inherit pre-attempt global skill. Scores use a 400-point base-10 Elo scale.

The same State.features function builds training and request vectors. It uses smoothed historical and trailing 5/10/20 success, streaks, prior solve times and hints, rating momentum, prior session count, recency by motif, exposures and rating gaps. Similarity averages Jaccard overlap with the last 20 puzzles. Similar accuracy restricts those outcomes to shared motifs or difficulty within 100 points. Static chess features come from the known solution, separately from the UI. Optional engine descriptors require a matching index and trained schema.

## Retrieval

The default candidate budgets in [ranking.json](../configs/ranking.json) are 200 difficulty, 150 content, 100 weakness and 50 exploration. The target rating is player Elo plus 400 log10((1−p)/p). At p = .70 this is about 147 points below the player.

The catalog index concatenates a normalized multihot motif block and standardized, normalized board and solution features. The motif block has weight 1.4 before final normalization. A query averages recent item vectors and adds weak-theme centroids. FAISS inner product on unit vectors and sklearn cosine distance provide equivalent retrieval objectives. Ties may differ. Empty queries fall back to other sources. Per-theme posting lists supply difficulty-matched weak or low-exposure motifs. The merge retains all contributing sources.

For n attempts, weakness is the clipped positive part of summed (expected Elo success − outcome), multiplied by 3n / ((n+4)(n+3)). This shrinks small samples and discounts hard losses. Exploration breaks ties with a seeded shuffle. The history baseline instead prioritizes excess misses using a bounded rating-distance bonus.

## Ranking and review

A matching model artifact supplies calibrated probabilities. Missing or different-source models fall back to global Elo. Challenge is exp(−(p−target)²/(2σ²)) with σ = .16. The default weighted mean uses 40% challenge, 25% weakness, 15% nonnegative cosine relevance, 10% inverse-experience novelty and 10% exploration membership. The experimental weights are configurable. The baseline explorer shows rank-normalized ordering scores for rating, target and history, alongside diagnostic components.

MMR selects the highest remaining (1−diversity) × score minus diversity × maximum positive cosine similarity to already selected puzzles. Theme caps, an exploration reservation when feasible and a tolerance around target constrain selection. The review budget is one quarter of the list rounded down. Explicit review mode admits only due puzzles. A short eligible list may produce fewer than requested.

Intervals are 1 day after a miss, 2 after a hinted solve, then 5, 14 and 30 days for consecutive independent successes. Practice modes can emphasize weak or new themes or lower the solve target to at most 50% for challenge. Returned player reasons omit tactical tags. Analysis mode is a separate, potentially spoiler-bearing view.

