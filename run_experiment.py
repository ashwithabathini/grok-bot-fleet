"""Run the fleet comparison. Synthetic data only; see src/fleet.py."""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "src"))
from fleet import CONFIGS, FleetConfig, run_fleet  # noqa: E402

SEEDS = list(range(20))
METRICS = [
    "success_rate",
    "repeated_mistake_rate",
    "tasks_per_intervention",
    "interventions_per_1000_tasks",
    "cost_per_completed_task",
    "success_first5_rounds",
    "success_last5_rounds",
    "repeat_last5_rounds",
]


def summarize(rows: list[dict]) -> dict:
    out = {}
    for m in METRICS:
        vals = np.array([r[m] for r in rows], dtype=float)
        mean = float(vals.mean())
        half = float(1.96 * vals.std(ddof=1) / np.sqrt(len(vals)))
        out[m] = {"mean": round(mean, 4), "ci95_halfwidth": round(half, 4)}
    return out


def main() -> None:
    results = {}
    for cfg in CONFIGS:
        rows = [run_fleet(cfg, s) for s in SEEDS]
        results[cfg.name] = summarize(rows)
        print(f"{cfg.name}: success {results[cfg.name]['success_rate']}")

    # Retrieval-budget sensitivity for the shared-memory fleet
    budget_rows = {}
    for budget in [0, 1, 2, 3, 5]:
        cfg = FleetConfig(
            f"shared_budget_{budget}", specialists=True, postmortem=True,
            memory="shared", retrieval_budget=budget,
        )
        rows = [run_fleet(cfg, s) for s in SEEDS]
        budget_rows[str(budget)] = summarize(rows)

    payload = {
        "synthetic": True,
        "seeds": SEEDS,
        "configs": results,
        "retrieval_budget_sensitivity": budget_rows,
    }
    out = Path(__file__).parent / "results" / "summary.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(payload, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
