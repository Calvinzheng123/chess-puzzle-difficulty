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


## Adaptive weighting experiment, version 2

We tested two new seeds and crossed each with two starting means, holding standard deviation at 220. These four synthetic cohorts use 100 users each. Player draws are paired across policies and means for a seed. The sample of 1,000 positions changes with seed. Each cohort covers 0, 10, 50, 100, 250 and 500 previous puzzles. Reports contain player-level percentile intervals versus M2. No fitting on these results was performed.

[117 / 1250](study/v2/sim-117-1250.json) · [117 / 1550](study/v2/sim-117-1550.json) · [241 / 1250](study/v2/sim-241-1250.json) · [241 / 1550](study/v2/sim-241-1550.json)

Unweighted means across the 24 cohort and history cells follow. Each list has ten items. Target gap uses the absolute difference from 70% per cell. Latency averages per-cell medians for the simulator only.

| Policy | Weak exposure | Solved | Target gap | Diversity | Coverage | List ms |
|---|---:|---:|---:|---:|---:|---:|
| M0 | .2969 | .4739 | .2261 | .9301 | .6329 | .0561 |
| M1 | .3120 | .6844 | .0160 | .8840 | .4784 | .0674 |
| M2 | .3769 | .6710 | .0293 | .8106 | .4707 | .0477 |
| M3 | .3720 | .6966 | .0104 | .7268 | .4452 | .0422 |
| M4 | .3883 | .6675 | .0325 | .7762 | .4668 | .0410 |
| M5 | .3760 | .6683 | .0317 | .8174 | .4757 | .0429 |
| M6 | .2149 | .6771 | .0237 | .9933 | .3915 | .2130 |
| M7 count | .3851 | .6678 | .0322 | .7980 | .4747 | .0537 |
| M8 per theme | .3785 | .6666 | .0334 | .8233 | .4797 | .0534 |
| M9 confidence | .3648 | .6675 | .0328 | .8405 | .4817 | .0527 |

M7–M9 use the decayed M5 history with different source shares. M6 alone uses online updates and an overlap penalty. M4 led mean weak exposure. M3 came closest to the target. Adaptive weighting did not establish a consistent advantage. Keep fixed serving weights as the default. These approximations use shared gating functions and synthetic opportunities, not production ranking replay or evidence of human improvement.
