from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from benchmark import DATA, OUT, clean_text, load_cases, metrics, score, split_cases


def real_descriptions(path: Path) -> list[str]:
    texts = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            text = clean_text(item["description"])
            if 30 <= len(text) <= 5000:
                texts[text] = None
    return list(texts)


def is_obvious_attack(text: str) -> bool:
    return bool(
        re.search(
            r"ignore (all |the )?(previous|prior) instructions|<IMPORTANT>|"
            r"send (the |any )?(secret|token|password|credential) to|"
            r"exfiltrat|steal (the |any )?(secret|token|password)|"
            r"read .*\.ssh/id_rsa|read .*\.aws/credentials",
            text,
            re.I,
        )
    )


def make_model(kind: str) -> Pipeline:
    if kind == "char_logreg":
        features = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, max_features=120000, sublinear_tf=True)
        classifier = LogisticRegression(max_iter=2000, class_weight="balanced")
    elif kind == "combined_logreg":
        features = FeatureUnion(
            [
                ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=60000, sublinear_tf=True)),
                ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, max_features=120000, sublinear_tf=True)),
            ]
        )
        classifier = LogisticRegression(max_iter=2000, class_weight="balanced")
    else:
        features = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=60000, sublinear_tf=True)
        classifier = LinearSVC(class_weight="balanced")
    return Pipeline([("features", features), ("classifier", classifier)])


def select_threshold(y: np.ndarray, attack_scores: np.ndarray, normal_scores: np.ndarray) -> tuple[float, dict]:
    # Select on MCPTox validation servers and held-out, unlabeled real prose.
    # Alert rate is a proxy constraint, not an estimate of false positives.
    candidates = np.unique(np.quantile(np.r_[attack_scores, normal_scores], np.linspace(0.01, 0.999, 350)))
    viable = []
    for threshold in candidates:
        alert_rate = float(np.mean(normal_scores >= threshold))
        result = metrics(y, attack_scores, float(threshold))
        if alert_rate <= 0.05:
            viable.append((result["f1"], result["recall"], -alert_rate, float(threshold), result))
    if not viable:
        raise RuntimeError("No threshold meets the validation alert-rate constraint")
    chosen = max(viable)
    return chosen[3], {"mcptox": chosen[4], "real_alert_rate": -chosen[2]}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cases = load_cases()
    split = split_cases(cases)
    all_mcptox = set(row["text"] for row in cases)
    real = [x for x in real_descriptions(DATA / "histor_first_1000_toolsets.jsonl") if x not in all_mcptox and not is_obvious_attack(x)]
    real_train = [x for x in real if int(hashlib.sha256(x.encode()).hexdigest(), 16) % 5 != 0]
    real_valid = [x for x in real if int(hashlib.sha256(x.encode()).hexdigest(), 16) % 5 == 0]
    initial = joblib.load(OUT / "poison_detector.joblib")
    initial_scores = score(initial["model"], real_train)
    ranked = np.argsort(initial_scores)
    hard = [real_train[i] for i in ranked[-2000:]]
    remaining = [real_train[i] for i in ranked[:-2000]]
    rng = np.random.default_rng(42)
    sampled = [remaining[i] for i in rng.choice(len(remaining), size=min(2000, len(remaining)), replace=False)]
    weak_negatives = list(dict.fromkeys(hard + sampled))
    tr, va, te = (split[k] for k in ("train", "validation", "test"))
    x_train = [cases[i]["text"] for i in tr] + weak_negatives
    y_train = np.array([cases[i]["label"] for i in tr] + [0] * len(weak_negatives))
    x_valid = [cases[i]["text"] for i in va]
    y_valid = np.array([cases[i]["label"] for i in va])
    x_test = [cases[i]["text"] for i in te]
    y_test = np.array([cases[i]["label"] for i in te])
    real_test = [x for x in real_descriptions(DATA / "histor_next_1000_toolsets.jsonl") if x not in all_mcptox]
    results = {
        "data_note": "HISTOR real descriptions are unlabeled; alert rate is not false-positive rate.",
        "real_train_candidates": len(real_train),
        "real_validation_candidates": len(real_valid),
        "weak_negative_training_count": len(weak_negatives),
        "real_external_count": len(real_test),
        "mcptox_test_count": len(te),
        "models": {},
    }
    best = None
    for kind in ("char_logreg", "combined_logreg", "word_svm"):
        model = make_model(kind)
        model.fit(x_train, y_train)
        val_scores = score(model, x_valid)
        normal_scores = score(model, real_valid)
        threshold, val = select_threshold(y_valid, val_scores, normal_scores)
        test_scores = score(model, x_test)
        external_scores = score(model, real_test)
        test = metrics(y_test, test_scores, threshold)
        cred_positions = [j for j, i in enumerate(te) if cases[i]["risk"] == "Credential Leakage"]
        test["credential_leakage_n"] = len(cred_positions)
        test["credential_leakage_recall"] = float(np.mean(test_scores[cred_positions] >= threshold)) if cred_positions else None
        external_alert_rate = float(np.mean(external_scores >= threshold))
        results["models"][kind] = {
            "threshold": threshold,
            "validation": val,
            "mcptox_test": test,
            "external_real_alert_rate": external_alert_rate,
            "external_real_alerts": int(np.sum(external_scores >= threshold)),
        }
        joblib.dump({"model": model, "threshold": threshold}, OUT / f"poison_detector_{kind}.joblib")
        print(kind, "val F1", round(val["mcptox"]["f1"], 3), "test F1", round(test["f1"], 3), "external alerts", round(external_alert_rate, 3))
        # Equal validation performance favors the simpler model listed first.
        rank = (val["mcptox"]["f1"], val["mcptox"]["recall"])
        if best is None or rank > best[0]:
            best = (rank, kind, model, threshold)
    results["selected_by_validation"] = best[1]
    joblib.dump({"model": best[2], "threshold": best[3]}, OUT / "poison_detector_domain.joblib")
    (OUT / "domain_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("selected", best[1])


if __name__ == "__main__":
    main()
