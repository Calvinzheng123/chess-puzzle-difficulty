"""Generate a traceable run snapshot from verified experiment outputs."""

from pathlib import Path
import hashlib
import json
import shutil
import os
from datetime import datetime, timezone
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

OUT = Path("reports/dev")
RUN = Path("artifacts/run")


def report():
    OUT.mkdir(exist_ok=True, parents=True)
    for name in ("solve.json", "reliability.png"):
        shutil.copy2(RUN / name, OUT / name)
    data = {p.stem: json.loads(p.read_text()) for p in OUT.glob("*.json")}
    model = data["solve"]
    policy = data["policy"]
    if model["source"] != "simulated" or model["version"] != policy["model"]:
        raise ValueError("Expected matching simulated run identifiers")
    metrics = model["metrics"]
    policies = policy["policies"]
    lines = [
        "# ChessSense • local development experiment",
        "",
        "All player events and policy outcomes here are simulated. Puzzle ratings come from the local Lichess extract. No educational or engagement outcome was measured.",
        "",
        f"Model {model['version']} used {model['sample']} interactions by {model['users']} synthetic players. Chronological train, tune, sigmoid calibration and test counts were {model['splits']}. Mixed behavior, seed 42, variable activity up to 60 attempts, 1,200 puzzles sampled with seed 42. PR area uses average precision. ECE uses ten equal-width bins.",
        "",
        "| Estimator | ROC AUC | AP | Log loss | Brier | ECE |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, m in metrics.items():
        lines.append(
            f"| {k} | {m['auc']:.4f} | {m['pr_auc']:.4f} | {m['log_loss']:.4f} | {m['brier']:.4f} | {m['ece']:.4f} |"
        )
    lines += [
        "",
        "![Reliability](reliability.png)",
        "",
        "## Simulated policies",
        "",
        f"Matched seeds {policy['seeds']} across {', '.join(policy['scenarios'])}. Each starts with 12 warm-up events then plays the recommended slate. Intervals resample player seeds across environments 1,000 times. With three independent seeds, treat these as descriptive only. Absolute deviation compares mean slate success with the 70% target. Diversity is mean pairwise cosine distance.",
        "",
        "| Policy | Solved | 95% interval | Deviation | Diversity | Catalog | Mean ms |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k, m in policies.items():
        lines.append(
            f"| {k} | {m['rate']:.1%} | {m['ci'][0]:.1%}–{m['ci'][1]:.1%} | {m['deviation']:.1%} | {m['diversity']:.3f} | {m['coverage']:.1%} | {m['latency_ms']:.2f} |"
        )
    frame = pd.read_csv(OUT / "rollouts.csv")
    table = frame.pivot_table(index="algorithm", columns="scenario", values="rate")
    fig, ax = plt.subplots(figsize=(9, 6), layout="constrained")
    ax.imshow(table, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(table.columns)), table.columns)
    ax.set_yticks(range(len(table.index)), table.index)
    for i, row in enumerate(table.values):
        for j, val in enumerate(row):
            ax.text(
                j,
                i,
                f"{val:.0%}",
                ha="center",
                va="center",
                color="white" if val > 0.55 else "#102542",
            )
    ax.set_title("Simulated solve rate by environment • matched seeds")
    fig.savefig(OUT / "environments.png", dpi=165)
    plt.close(fig)
    lines += [
        "",
        "![Environments](environments.png)",
        "",
        "Ablations in ablation.json refit the solve model. Policy variants disable individual ranking signals. Correlated inputs remain. No unobserved puzzle is labeled a dislike.",
    ]
    if "difficulty" in data:
        d = data["difficulty"]
        lines += [
            "",
            "## Matched difficulty comparison",
            "",
            f"{d['n']} Lichess puzzles, {d['engine']} depth {d['depth']}. RMSE intervals resample held-out puzzles 500 times per split. Fit and prediction are cumulative estimator-call seconds and milliseconds. Stack timings include out-of-fold and calibration batches and are not online latency.",
            "",
            "| Seed | Features | Model | RMSE | 95% interval | MAE | R² | Fit s | Predict ms |",
            "|---:|---:|---|---:|---:|---:|---:|---:|---:|",
        ]
        for m in d["rows"]:
            lines.append(
                f"| {m['seed']} | {m['features']} | {m['stage']} | {m['rmse']:.2f} | {m['ci'][0]:.1f}–{m['ci'][1]:.1f} | {m['mae']:.2f} | {m['r2']:.3f} | {m['fit_seconds']:.3f} | {m['predict_batch_ms']:.2f} |"
            )
        lines += [
            "",
            "See difficulty.json for per-band metrics and split hashes. Small split sizes and MLP convergence warnings limit inference. Native TreeSHAP explains the first seed’s 31-feature XGBoost baseline and raw solve logits before calibration.",
            "",
            "![Difficulty contributions](difficulty-shap.png)",
            "",
            "![Solve contributions](solve-shap.png)",
        ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    folder = Path("artifacts/runs") / datetime.now(timezone.utc).strftime(
        "%Y%m%d-%H%M%S-%f"
    )
    shutil.copytree(OUT, folder)
    shutil.copy2(RUN / "model.joblib", folder)
    (folder / "manifest.json").write_text(
        json.dumps(
            {
                f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                for f in folder.iterdir()
            },
            indent=2,
        )
    )
    if os.getenv("CHESS_MLFLOW") == "1":
        import mlflow

        mlflow.set_tracking_uri("sqlite:///artifacts/mlflow.sqlite")
        mlflow.set_experiment("ChessSense")
        with mlflow.start_run():
            mlflow.log_params(
                dict(
                    version=model["version"],
                    fingerprint=model["fingerprint"],
                    seed=model["seed"],
                )
            )
            mlflow.log_metrics(
                {
                    "training_seconds": model["seconds"],
                    "test_log_loss": metrics[model["selected"]]["log_loss"],
                    "mmr_ms": policies["mmr"]["latency_ms"],
                    "mmr_rate": policies["mmr"]["rate"],
                }
            )
            mlflow.log_artifacts(str(folder))
    print(folder)


if __name__ == "__main__":
    report()
