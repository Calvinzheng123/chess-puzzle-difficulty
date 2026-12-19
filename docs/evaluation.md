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


## Cross-platform study

Run on the original 50,000-row sample in a fresh output directory. Each command refuses to overwrite a prior report. The included fixture can exercise the protocol with --catalog fixtures/demo.csv, omitting the 500-history level.

```sh
mkdir -p artifacts
.venv/bin/python -m src.cross_study --output artifacts/matched.json
.venv/bin/python -m src.cross_study --seed 83 --mean 1250 --spread 170 --output artifacts/lower.json
```

Adjust --users and --horizon for sensitivity checks. Metrics include observed binary solve outcomes, ROC-AUC when defined, log loss, Brier score, ten-bin ECE, absolute target gap, item coverage, pairwise Jaccard distance, weak motif exposure and fraction with a motif absent from the prefix. Timings cover in-memory candidate selection and whole policy lists excluding I/O, feature preparation and HTTP. The earlier benchmark remains separate. See [results and assumptions](research.md).

For consented data on a migrated database, create exports/ and run `.venv/bin/python -m src.cross_study --database data/app.sqlite --player NAME --output exports/case.json`. Omit --player for pooled local profiles. This reads recorded real predictions, first-exposure repeats at elapsed days 7, 14 and 30, game conversion by category and calculation first-move accuracy. It does not simulate unchosen actions. Check older logs for abandoned or legacy skip labels before interpretation. No personal database was evaluated for these reports.


## Version 2 reproduction

Use a fresh output directory. Run `.venv/bin/python -m src.cross_study --seed 117 --mean 1250 --spread 220 --users 100 --horizon 10 --output artifacts/sim-117-1250.json` and repeat for the other combinations of seeds 117 and 241 with means 1250 and 1550. The pilot reports predate M7–M9 and the 250-attempt condition. See [the version 2 table](research.md).

Run `.venv/bin/python -m src.heldout --size 5000 --seed 93 --output artifacts/heldout-93.json`. This excludes development fixture IDs and matching starting piece placements. The [5,000-position report](study/v2/heldout.json) includes detections, label counts, agreement metrics and mismatch IDs. --minimum 2 requires multiple evidence tags, a coarse filter rather than calibrated confidence. --manual accepts a JSON mapping from sampled puzzle ID to a complete human-adjudicated tag list. No such human judgments were supplied.

Of 135 pin detections, 125 overlapped 301 labels. Forks overlapped in 326 of 427 detections against 615 tags. Discovered attacks overlapped in 116 of 126 against 247. Deflection overlapped in 26 of 80, sacrifice in 54 of 107, defensive moves in 12 of 61 and quiet moves in 4 of 8. The 32 intermediate-move detections had no matching zwischenzug labels. Investigate tag vocabulary and continuation depth before promoting any of these rules. This is agreement with incomplete annotations, not ground truth.
