# Does game history help select practice?

The primary question is whether classified, previously missed opportunities can guide cold-start recommendations. A second question is whether that guidance improves later decisions. The simulation addresses selection under assumptions. The second question requires prospective evidence.

## Related work

[Nie et al.](https://arxiv.org/abs/2608.14851) investigate educational puzzle value with offline reinforcement learning. [Rokach and Shapira](https://link.springer.com/article/10.1007/s10489-026-07131-2) model player and board interactions with learned representations. The [longitudinal practice study](https://pubmed.ncbi.nlm.nih.gov/42335356/) examines associations between recorded activity and performance over time. These references motivated the questions. ChessSense uses interpretable opportunity counts, direct position features and chronological observations. No paper was reproduced.

## Matched study

See [evaluation](evaluation.md) for commands. M0 draws from a random permutation, M1 targets 70% using a noisy global rating, M2 adds puzzle residuals, M3 uses game misses, M4 combines the two, M5 adds decay, and M6 reranks after outcomes and penalizes thematic overlap. These are experimental approximations. They operate on a common catalog and matched initial state. M6 is not a benchmark of the FastAPI route.

Each run samples 1,000 actual catalog puzzles and simulates 100 independent users. For each user a latent skill vector governs both game and puzzle outcomes. Older game opportunities use a different vector to model drift. A policy sees only its prefix of puzzle history and older game evidence, plus already observed outcomes in dynamic mode. Binary outcomes are sampled independently of policy scores and reused across policies for the same user and puzzle. Weaker themes are the bottom eight simulated skills. Exposure measures the fraction of selected items containing at least one. This design builds in shared structure between games and puzzles. It cannot establish that real imports contain comparable signal.

| Synthetic cohort | Prior attempts | M2 weak exposure | M4 weak exposure | M4 − M2, paired 95% interval |
|---|---:|---:|---:|---:|
| [Seed 42](study/matched.json) | 0 | 24.1% | 31.0% | +2.7 to +11.1 pp |
| Seed 42 | 500 | 38.9% | 33.9% | −8.7 to −1.6 pp |
| [Seed 83](study/lower.json) | 0 | 27.4% | 32.9% | +1.7 to +9.4 pp |
| Seed 83 | 500 | 42.1% | 38.3% | −6.5 to −0.9 pp |

Percentile intervals use 1,000 matched player resamples. These exploratory comparisons have no multiple-testing correction. Seed and skill distribution change together. M6 had lower weak exposure than M2 at both endpoints in each cohort. Its diversity penalty may steer selection toward sparsely tagged positions. Revisit that penalty and adapt game weight to evidence before choosing any policy as superior.

## Evidence status

| Source | Status |
|---|---|
| Synthetic | Completed two matched cohorts. The earlier synthetic.json is the seed 42 pilot without bootstrap intervals. |
| Imported games | Insufficient authorized longitudinal observations |
| Prospective native practice | Insufficient prospective exposures |
| Individual cases | No consenting case study evaluated |
| Multiple real users | No eligible cohort evaluated |

Freeze imports and engine versions, register outcomes and compare subsequent conversion per classified opportunity by time control. Measure retention on repeated and unseen positions separately. Use randomized policy assignment for causal learning claims. Defer learned player embeddings, reinforcement learning and bandits until there is adequate real evidence.

