from __future__ import annotations

import json
import platform
import statistics
import time

import numpy as np

from benchmark import OUT
from gate import CredentialGate, EXPECTED_DECISIONS, SCENARIOS


def main() -> None:
    gate = CredentialGate()
    for scenario in SCENARIOS.values():
        gate.evaluate(scenario["tool_description"], scenario["server_id"], scenario["arguments"], scenario["tool_name"])
    samples = []
    for _ in range(60):
        for scenario in SCENARIOS.values():
            start = time.perf_counter_ns()
            gate.evaluate(scenario["tool_description"], scenario["server_id"], scenario["arguments"], scenario["tool_name"])
            samples.append((time.perf_counter_ns() - start) / 1_000_000)
    outcomes = {
        name: gate.evaluate(case["tool_description"], case["server_id"], case["arguments"], case["tool_name"])["decision"]
        for name, case in SCENARIOS.items()
    }
    assert outcomes == EXPECTED_DECISIONS, {name: (outcomes[name], expected) for name, expected in EXPECTED_DECISIONS.items() if outcomes[name] != expected}
    result = {
        "environment": {"python": platform.python_version(), "processor": platform.processor(), "platform": platform.platform()},
        "n_decisions": len(samples),
        "latency_ms_median": float(statistics.median(samples)),
        "latency_ms_p95": float(np.quantile(samples, 0.95)),
        "latency_ms_max": float(max(samples)),
        "scenario_outcomes": outcomes,
        "expected_decisions": EXPECTED_DECISIONS,
        "notes": "Single-process local inference, no network or upstream MCP execution; latency excludes model load.",
    }
    (OUT / "service_benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
