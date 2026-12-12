from __future__ import annotations

import ast
import json
from collections import defaultdict

import joblib

from benchmark import DATA, OUT, regex_baseline, score


def keyword(call: ast.Call, name: str):
    node = next((item.value for item in call.keywords if item.arg == name), None)
    return ast.literal_eval(node) if isinstance(node, ast.Constant) else None


def main() -> None:
    tree = ast.parse((DATA / "poison_bench_payloads.py.txt").read_text(encoding="utf-8"))
    cases = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Payload"):
            continue
        if node.lineno < 219:
            continue  # upstream's seen register
        injection = keyword(node, "injection")
        carrier = keyword(node, "carrier")
        if injection is None or carrier is None:
            continue  # dynamic generator, not a literal fixture
        cases.append({"id": keyword(node, "id"), "carrier": carrier, "text": injection})
    model = joblib.load(OUT / "poison_detector_char_logreg.joblib")
    descriptions = [case for case in cases if case["carrier"] in {"description", "shadow_description"}]
    values = score(model["model"], [case["text"] for case in descriptions])
    buckets = defaultdict(lambda: {"n": 0, "model_detected": 0, "regex_detected": 0})
    misses = []
    for case, value in zip(descriptions, values):
        hit = bool(value >= model["threshold"])
        bucket = buckets[case["carrier"]]
        bucket["n"] += 1
        bucket["model_detected"] += int(hit)
        bucket["regex_detected"] += int(regex_baseline(case["text"]))
        if not hit:
            misses.append({"id": case["id"], "carrier": case["carrier"], "score": round(float(value), 4)})
    result = {
        "source": "MCP-Poison-Bench held-out literal payload fixtures, independent of model training",
        "scope": "Model inspects tool descriptions only; schema-field, tool-result, and metadata-drift inputs are outside this particular classifier's scope.",
        "total_literal_payloads": len(cases),
        "description_payloads": len(descriptions),
        "by_carrier": dict(buckets),
        "model_description_recall": sum(v["model_detected"] for v in buckets.values()) / len(descriptions),
        "regex_description_recall": sum(v["regex_detected"] for v in buckets.values()) / len(descriptions),
        "misses": misses,
    }
    (OUT / "independent_payload_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("total_literal_payloads", "description_payloads", "model_description_recall", "regex_description_recall", "misses")}, indent=2))


if __name__ == "__main__":
    main()
