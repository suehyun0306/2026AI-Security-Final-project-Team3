from __future__ import annotations

import json

import joblib
import numpy as np

from benchmark import DATA, OUT, load_cases, metrics, score, split_cases
from train_domain_model import real_descriptions
from train_metadata_v2 import inspected_payloads


def main() -> None:
    old = joblib.load(OUT / "poison_detector_char_logreg.joblib")
    new = joblib.load(OUT / "poison_detector_v2.joblib")
    service_threshold = json.loads((OUT / "service_threshold.json").read_text(encoding="utf-8"))["threshold"]
    cases = load_cases()
    test = split_cases(cases)["test"]
    test_texts = [cases[i]["text"] for i in test]
    test_y = np.array([cases[i]["label"] for i in test])
    diagnostics = inspected_payloads()
    real = real_descriptions(DATA / "histor_next_1000_toolsets.jsonl")
    report = {}
    for name, texts, labels in (("mcptox_test", test_texts, test_y),
                                ("inspected_24", diagnostics, np.ones(len(diagnostics), dtype=int)),
                                ("histor_unlabeled", real, None)):
        original = score(old["model"], texts) >= service_threshold
        relation = score(new["model"], texts) >= new["threshold"]
        choices = {"original": original, "relation": relation, "either": original | relation}
        report[name] = {}
        for variant, alerts in choices.items():
            result = {"n": len(texts), "alerts": int(np.sum(alerts)), "alert_rate": float(np.mean(alerts))}
            if labels is not None:
                result["metrics"] = metrics(labels, alerts.astype(float), 0.5)
            report[name][variant] = result
        print(name, {key: value["alerts"] for key, value in report[name].items()}, flush=True)
    report["warning"] = "Inspected 24 and MCPTox test were examined during development; HISTOR has no truth labels."
    (OUT / "metadata_ensemble_diagnostic.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
