from __future__ import annotations

import hashlib
import json

import joblib
import numpy as np

from benchmark import DATA, OUT, load_cases, score
from train_domain_model import is_obvious_attack, real_descriptions


def main() -> None:
    bundle = joblib.load(OUT / "poison_detector_char_logreg.joblib")
    mcptox = {row["text"] for row in load_cases()}
    real = [
        item for item in real_descriptions(DATA / "histor_first_1000_toolsets.jsonl")
        if item not in mcptox and not is_obvious_attack(item)
        and int(hashlib.sha256(item.encode()).hexdigest(), 16) % 5 == 0
    ]
    values = score(bundle["model"], real)
    threshold = max(float(bundle["threshold"]), float(np.quantile(values, 0.999)))
    result = {
        "method": "max(validation model threshold, 99.9th percentile of unlabeled HISTOR development prose)",
        "threshold": threshold,
        "base_model_threshold": float(bundle["threshold"]),
        "real_validation_n": len(real),
        "observed_real_alert_rate": float(np.mean(values >= threshold)),
        "warning": "Unlabeled alert rate is not a false-positive rate; this threshold was chosen during development.",
    }
    (OUT / "service_threshold.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
