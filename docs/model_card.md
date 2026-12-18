# Model card · ChessSense solve probability

**Intended use** Estimate binary puzzle success to choose practice difficulty. The checked-in [report](../reports/dev/report.md) describes a synthetic development model. Only a same-source runtime model is eligible. Real practice defaults to Elo.

**Training set** 3,668 simulated events for 100 players, 1,200 static Lichess puzzles available. Sample seed 42, mixed scenario, variable activity. Latent skills and simulator parameters stay in a separate table. IDs, current outcomes, current hints, final profile Elo and current duration are excluded from feature vectors.

**Model selection** Compare logistic C of 0.05 and 1 against depth 2 and 5 boosted trees. Training-only mean imputation and standardization precede fitting. Choose parameters and estimator using tuning log loss, then fit a sigmoid on a later disjoint calibration segment. See [solve metadata](../reports/dev/solve.json) for effective parameters, source, schema, timestamps, fingerprint and subgroup reliability bins.

**Evidence** Calibrated XGBoost achieved ROC AUC 0.8671 and log loss 0.4538 on 734 later simulated outcomes. Logistic regression achieved lower expected calibration error, 0.0357 versus 0.0588. Individual probabilities need external validation. Calibration can shift with skill, exposure policy, latency and hint behavior. Sparse theme experience and new users are particularly uncertain.

**Interpretability** Native XGBoost TreeSHAP decomposes the raw tree margin. That is in log odds before calibration for the solve model, and rating points for difficulty. [Local examples](../reports/dev/shap.json) include base values and contributions. Correlated features and synthetic labels limit causal interpretation.

**Operational limits** CPU inference from trusted local joblib snapshots. Runtime dependency versions must be compatible. Model version combines source, input fingerprint and seed. Preserve the manifest and timestamp for disambiguating code or dependency changes. The system has no evidence of improving human retention, engagement or playing strength.

