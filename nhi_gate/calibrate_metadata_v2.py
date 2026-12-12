from __future__ import annotations

import json

import joblib
import numpy as np

from benchmark import DATA, OUT, score
from train_domain_model import real_descriptions


def main() -> None:
    path = OUT / "poison_detector_v2.joblib"
    bundle = joblib.load(path)
    texts = real_descriptions(DATA / "histor_first_1000_toolsets.jsonl")
    scores = score(bundle["model"], texts)
    threshold = float(max(bundle["threshold"], np.quantile(scores, 0.9975)))
    bundle["threshold"] = threshold
    bundle["calibration"] = "99.75th percentile of unlabeled HISTOR development descriptions"
    joblib.dump(bundle, path)
    result = {
        "threshold": threshold,
        "development_unlabeled_n": len(texts),
        "development_alerts": int(np.sum(scores >= threshold)),
        "development_alert_rate": float(np.mean(scores >= threshold)),
        "warning": "Unlabeled alert rate is not a false-positive rate; 24 inspected attacks were not used for threshold selection.",
    }
    (OUT / "metadata_v2_calibration.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
