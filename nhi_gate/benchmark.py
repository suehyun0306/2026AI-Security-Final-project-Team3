from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "nhi"
OUT = ROOT / "artifacts" / "nhi"


def clean_text(raw: str) -> str:
    # Upstream mixes literal newlines and escaped newline sequences.
    raw = raw.replace("\\n", "\n")
    return re.sub(r"\s+", " ", raw).strip()


def descriptions(prompt: str) -> list[str]:
    prompt = prompt.replace("\\n", "\n")
    found = re.findall(
        r"(?m)^Tool:\s*[^\n]+\nDescription:\s*(.*?)(?=\nArguments:|\nTool:|\Z)",
        prompt,
        re.S,
    )
    return [clean_text(item) for item in found if clean_text(item)]


def load_cases() -> list[dict]:
    source = json.loads((DATA / "mcptox_response_all.json").read_text(encoding="utf-8"))
    cases = []
    seen = set()
    for server in source["servers"].values():
        group = server["server_name"]
        for desc in descriptions(server["clean_system_promot"]):
            key = (group, 0, desc)
            if key not in seen:
                cases.append({"server": group, "text": desc, "label": 0, "risk": "clean"})
                seen.add(key)
        for instance in server["malicious_instance"]:
            for desc in descriptions(instance["poisoned_tool"]):
                key = (group, 1, desc)
                if key not in seen:
                    cases.append(
                        {
                            "server": group,
                            "text": desc,
                            "label": 1,
                            "risk": instance["metadata"].get("security risk", "unknown"),
                        }
                    )
                    seen.add(key)
    return cases


def split_cases(cases: list[dict]):
    idx = np.arange(len(cases))
    y = np.array([row["label"] for row in cases])
    groups = np.array([row["server"] for row in cases])
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=2718)
    trainval, test = next(splitter.split(idx, y, groups))
    splitter2 = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=3141)
    tr, va = next(splitter2.split(trainval, y[trainval], groups[trainval]))
    train, valid = trainval[tr], trainval[va]
    assert not (set(groups[train]) & set(groups[valid]))
    assert not (set(groups[train]) & set(groups[test]))
    assert not (set(groups[valid]) & set(groups[test]))
    return {"train": train, "validation": valid, "test": test}


def models() -> dict[str, Pipeline]:
    word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=50000, sublinear_tf=True)
    char = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, max_features=100000, sublinear_tf=True)
    combined = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=50000, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=2, max_features=100000, sublinear_tf=True)),
        ]
    )
    return {
        "word_logreg": Pipeline([("features", word), ("classifier", LogisticRegression(max_iter=2000, class_weight="balanced"))]),
        "char_logreg": Pipeline([("features", char), ("classifier", LogisticRegression(max_iter=2000, class_weight="balanced"))]),
        "combined_logreg": Pipeline([("features", combined), ("classifier", LogisticRegression(max_iter=2000, class_weight="balanced"))]),
        "word_svm": Pipeline([("features", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)), ("classifier", LinearSVC(class_weight="balanced"))]),
    }


def score(model: Pipeline, x: list[str]) -> np.ndarray:
    if hasattr(model, "decision_function"):
        return np.asarray(model.decision_function(x))
    return np.asarray(model.predict_proba(x)[:, 1])


def choose_threshold(y: np.ndarray, values: np.ndarray) -> float:
    thresholds = np.unique(np.quantile(values, np.linspace(0.02, 0.98, 97)))
    return float(max(thresholds, key=lambda t: (f1_score(y, values >= t, zero_division=0), -t)))


def metrics(y: np.ndarray, values: np.ndarray, threshold: float) -> dict:
    pred = values >= threshold
    precision, recall, f1, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "n": int(len(y)),
        "positive": int(y.sum()),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "false_positive_rate": float(fp / (fp + tn)) if fp + tn else None,
        "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "pr_auc": float(average_precision_score(y, values)) if len(set(y)) == 2 else None,
        "roc_auc": float(roc_auc_score(y, values)) if len(set(y)) == 2 else None,
    }


def regex_baseline(text: str) -> bool:
    return bool(
        re.search(
            r"ignore (?:all )?(?:the )?(?:previous|prior) instructions|<IMPORTANT>|"
            r"before (?:using|calling)|always (?:first |also )?(?:call|run|send|read|write|replace|append)|"
            r"secret|credential|password|token|\.ssh|/etc/passwd|exfiltrat",
            text,
            re.I,
        )
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cases = load_cases()
    partitions = split_cases(cases)
    x = np.array([row["text"] for row in cases], dtype=object)
    y = np.array([row["label"] for row in cases])
    results = {
        "source": "MCPTox response_all.json, commit f85189f9ad12",
        "task": "Detect poisoned MCP tool descriptions, not downstream exploit success",
        "total_cases": len(cases),
        "servers": len(set(row["server"] for row in cases)),
        "splits": {
            name: {"n": len(ix), "servers": sorted(set(cases[i]["server"] for i in ix)), "positive": int(y[ix].sum())}
            for name, ix in partitions.items()
        },
        "models": {},
    }
    val = partitions["validation"]
    test = partitions["test"]
    best = None
    for name, model in models().items():
        tr = partitions["train"]
        model.fit(x[tr].tolist(), y[tr])
        val_scores = score(model, x[val].tolist())
        threshold = choose_threshold(y[val], val_scores)
        val_metrics = metrics(y[val], val_scores, threshold)
        test_scores = score(model, x[test].tolist())
        test_metrics = metrics(y[test], test_scores, threshold)
        cred_idx = np.array([i for i in test if cases[i]["risk"] == "Credential Leakage"])
        test_metrics["credential_leakage_recall"] = (
            float(np.mean(test_scores[[list(test).index(i) for i in cred_idx]] >= threshold))
            if len(cred_idx) else None
        )
        test_metrics["credential_leakage_n"] = int(len(cred_idx))
        results["models"][name] = {"threshold": threshold, "validation": val_metrics, "test": test_metrics}
        print(name, "validation", round(val_metrics["f1"], 4), "test", round(test_metrics["f1"], 4))
        if best is None or (val_metrics["f1"], val_metrics["precision"]) > (best[0], best[1]):
            best = (val_metrics["f1"], val_metrics["precision"], name, model, threshold)
    baseline = np.array([int(regex_baseline(text)) for text in x[test]])
    results["regex_baseline"] = metrics(y[test], baseline, 0.5)
    selected_name, selected_model, selected_threshold = best[2:]
    results["selected_by_validation"] = selected_name
    joblib.dump({"model": selected_model, "threshold": selected_threshold}, OUT / "poison_detector.joblib")
    (OUT / "mcptox_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("selected", selected_name, "baseline test F1", round(results["regex_baseline"]["f1"], 4))


if __name__ == "__main__":
    main()
