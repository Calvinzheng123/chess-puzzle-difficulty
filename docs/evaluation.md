# Evaluation protocol

## Observed outcomes

The training run uses synthetic logged outcomes. Sort presentations by UTC time then event ID, replaying only earlier completions. Reporting time is separate from solve time. A slate generated together receives the same historical state until new outcomes become visible. At each 60/10/10/20 boundary purge any earlier labels that have not finished by the first subsequent presentation. Fit features requiring learned preprocessing only on the first segment. Tune against the second, calibrate on the third and report the fourth. The static catalog is available throughout. Changing the catalog requires a new experiment.

[Grouped metrics](../reports/dev/solve.json) report skill below 1300, 1300–1699 and 1700+, and prior attempt counts below 10, 10–29 and 30+. The 734-event test included 731 returning attempts, 3 first attempts and 76 attempts on puzzles unseen before test. Groups overlap. Three new-user observations cannot support robust conclusions. Missing classes yield null AUC. ECE is the frequency-weighted absolute difference of mean probability and observed success within ten fixed bins.

## Policy experiment

Every algorithm starts from the same 12 warm-up attempts for each scenario and seed. The simulation uses independent probit responses, sampled only after the policy chooses its slate, with a lapse floor. It does not ask the trained model to judge its own recommendations. Player seeds are reused across scenarios. Bootstrap sampling operates on player means across environments, so the effective number of independent seeds is only three.

The policy report includes random eligible, rating, history, target Elo, content, personalized, hybrid and MMR policies. The additional variants remove direct content or weakness retrieval and weighting, the MMR similarity penalty, or review eligibility. Other correlated signals remain. The no-MMR variant retains theme caps and review rules, unlike pure hybrid. Review eligibility had little influence in this short experiment. Slates are generated in one batch and individual outcomes update the response environment. Slate solve rate is averaged across runs, with absolute deviation calculated after averaging. Cosine distance can exceed one for negatively correlated standardized features.

The [rollout rows](../reports/dev/rollouts.csv) preserve policy, scenario, seed, slate IDs, counts, solve rate, pairwise diversity, novelty, theme coverage and latency. Coverage divides distinct recommended IDs by catalog size. There is no complete relevance set. Unexposed items are unknown, so precision, recall, MRR and NDCG are omitted.

## Independent targets

Puzzle RMSE measures error against Lichess ratings. Log loss measures uncertainty about a specific observed solve. A policy also controls exposure and slate diversity. Evidence of durable learning would require consenting players, a prospective comparison and delayed assessment on unseen puzzles. None of the three offline tasks establishes that effect.

