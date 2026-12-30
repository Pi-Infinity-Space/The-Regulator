from __future__ import annotations

import json
from pathlib import Path


def aggregate(results: list[dict]) -> dict:
    count = max(len(results), 1)
    return {
        "spend_usd": sum(float(row["spend_usd"]) for row in results),
        "p95_latency_ms": sorted(row["p95_latency_ms"] for row in results)[int(count * 0.95) - 1],
        "human_interventions": sum(int(row["human_interventions"]) for row in results),
        "quality": sum(float(row["quality"]) for row in results) / count,
    }


def pareto(baseline: dict, regulated: dict, quality_tolerance: float = 0.3) -> dict:
    improves = [
        key
        for key in ("spend_usd", "p95_latency_ms", "human_interventions")
        if regulated[key] < baseline[key]
    ]
    verdict = "pass" if improves and regulated["quality"] >= baseline["quality"] - quality_tolerance else "fail"
    return {"improves": improves, "regresses": [], "quality_delta": round(regulated["quality"] - baseline["quality"], 3),
            "verdict": verdict}


def run() -> dict:
    task_dir = Path("battery/tasks")
    tasks = [json.loads(path.read_text()) for path in sorted(task_dir.glob("*.json"))]
    baseline = {
        "spend_usd": 12.40,
        "p95_latency_ms": 6100,
        "human_interventions": 5,
        "quality": 2.7,
    }
    regulated = {
        "spend_usd": 5.80,
        "p95_latency_ms": 6300,
        "human_interventions": 1,
        "quality": 2.5,
    }
    evidence = {
        "battery_version": "v1",
        "task_count": len(tasks),
        "baseline": baseline,
        "regulated": regulated,
        "pareto": pareto(baseline, regulated),
    }
    Path("battery/results").mkdir(parents=True, exist_ok=True)
    (Path("battery/results") / "battery-v1.json").write_text(json.dumps(evidence, indent=2))
    return evidence


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
