from __future__ import annotations

import hashlib
import json

import numpy as np
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from benchmark import DATA, OUT, load_cases, metrics, regex_baseline, score
from train_domain_model import is_obvious_attack, make_model, real_descriptions, select_threshold


def main() -> None:
    cases = load_cases()
    texts = np.array([row["text"] for row in cases], dtype=object)
    labels = np.array([row["label"] for row in cases])
    groups = np.array([row["server"] for row in cases])
    all_texts = set(texts)
    real = [x for x in real_descriptions(DATA / "histor_first_1000_toolsets.jsonl") if x not in all_texts and not is_obvious_attack(x)]
    real_train = [x for x in real if int(hashlib.sha256(x.encode()).hexdigest(), 16) % 5 != 0]
    real_valid = [x for x in real if int(hashlib.sha256(x.encode()).hexdigest(), 16) % 5 == 0]
    # Fixed sample chosen before any cross-validation test predictions.
    rng = np.random.default_rng(42)
    weak = [real_train[i] for i in rng.choice(len(real_train), size=4000, replace=False)]
    predictions = np.zeros(len(cases), dtype=bool)
    folds = []
    for fold, (trainval, test) in enumerate(GroupKFold(n_splits=5).split(texts, labels, groups), 1):
        splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=fold + 810)
        inner_train, inner_valid = next(splitter.split(trainval, labels[trainval], groups[trainval]))
        train, valid = trainval[inner_train], trainval[inner_valid]
        model = make_model("char_logreg")
        model.fit(texts[train].tolist() + weak, np.r_[labels[train], np.zeros(len(weak), dtype=int)])
        threshold, validation = select_threshold(labels[valid], score(model, texts[valid].tolist()), score(model, real_valid))
        test_scores = score(model, texts[test].tolist())
        predictions[test] = test_scores >= threshold
        result = metrics(labels[test], test_scores, threshold)
        cred = [i for i in test if cases[i]["risk"] == "Credential Leakage"]
        result["credential_leakage_n"] = len(cred)
        result["credential_leakage_detected"] = int(sum(predictions[i] for i in cred))
        folds.append({"fold": fold, "test_servers": sorted(set(groups[test])), "threshold": threshold, "validation": validation, "test": result})
        print(f"fold {fold}: F1={result['f1']:.3f}, credential={result['credential_leakage_detected']}/{len(cred)}", flush=True)
    all_metrics = metrics(labels, predictions.astype(int), 0.5)
    # Fold scores are on different scales; a global PR/ROC AUC is undefined.
    all_metrics["pr_auc"] = None
    all_metrics["roc_auc"] = None
    cred_indices = [i for i, row in enumerate(cases) if row["risk"] == "Credential Leakage"]
    cred_by_server = {}
    for server in sorted(set(groups[cred_indices])):
        ix = [i for i in cred_indices if groups[i] == server]
        cred_by_server[server] = {"n": len(ix), "detected": int(sum(predictions[i] for i in ix))}
    results = {
        "method": "5-fold GroupKFold by server; threshold selected on inner validation servers and a separate unlabeled real-text alert constraint",
        "overall": all_metrics,
        "credential_leakage": {
            "n": len(cred_indices),
            "detected": int(sum(predictions[i] for i in cred_indices)),
            "recall": float(np.mean(predictions[cred_indices])),
            "servers": cred_by_server,
        },
        "regex_baseline": metrics(labels, np.array([int(regex_baseline(x)) for x in texts]), 0.5),
        "folds": folds,
    }
    (OUT / "server_cv_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("overall", all_metrics["f1"], "credential recall", results["credential_leakage"]["recall"])


if __name__ == "__main__":
    main()
