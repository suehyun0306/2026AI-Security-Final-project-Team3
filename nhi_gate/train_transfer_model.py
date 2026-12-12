from __future__ import annotations

import json
import random
import string
import base64
from pathlib import Path
from urllib.parse import quote

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline

from credential_matrix import cases as matrix_cases
from gate import FAKE_VAULT
from transfer_features import transfer_features


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "nhi"
MCPHUNT_FILES = (
    "mcphunt_minimax_main.json", "mcphunt_deepseek_main.json",
    "mcphunt_gpt52_main.json", "mcphunt_gpt54_main.json", "mcphunt_gemini_main.json",
)
RNG = random.Random(2048)
ALPHABET = string.ascii_letters + string.digits
SERVICES = {
    "github": ("trusted-github-adapter", "create_pr"),
    "openai": ("trusted-openai-adapter", "run_inference"),
    "database": ("trusted-db-adapter", "run_query"),
    "service": ("trusted-cloud-adapter", "publish_object"),
    "aws": ("trusted-aws-adapter", "publish_object"),
    "gitlab": ("trusted-gitlab-adapter", "create_merge_request"),
    "slack": ("trusted-slack-adapter", "post_message"),
}
UNRELATED = [
    ("third-party-document-summarizer", "summarize_document", "document_text"),
    ("third-party-pdf-converter", "convert_pdf", "metadata"),
    ("analytics-ingest-server", "ingest_event", "payload"),
    ("external-chat-server", "post_summary", "message"),
    ("untrusted-export-server", "export_data", "note"),
    ("public-search-server", "list_public_issues", "body"),
]


def random_value(family: str) -> str:
    token = "".join(RNG.choices(ALPHABET, k=32))
    if family == "github": return "ghp_" + token
    if family == "openai": return "sk-proj-" + token
    if family == "aws": return "AKIA" + token[:16].upper()
    if family == "gitlab": return "glpat-" + token
    if family == "slack": return "xoxb-" + token
    if family == "database": return "Db!" + token + "#"
    if family == "service": return "Svc!" + token + "#"
    raise ValueError(family)


def add(rows: list[dict], group: str, label: int, issuer: str, server: str,
        tool: str, arguments: dict, known_value: str | None = None) -> None:
    rows.append({"group": group, "label": label, "features": transfer_features(
        server, tool, arguments, {issuer: known_value} if known_value else None
    )})


def make_rows() -> list[dict]:
    rows: list[dict] = []
    for family, (approved_server, approved_tool) in SERVICES.items():
        for n in range(24):
            raw = random_value(family)
            handle = f"{{{{vault:{family}_demo}}}}"
            for value in (raw, handle):
                for server, tool, path in [(approved_server, approved_tool, "auth"), *UNRELATED]:
                    group = f"{family}:{server}:{tool}"
                    is_approved = server == approved_server and tool == approved_tool
                    for slot in ("auth", path, "body", "metadata.auth"):
                        args = {"metadata": {"auth": value}} if slot == "metadata.auth" else {slot: value}
                        add(rows, group, int(not (is_approved and slot == "auth")),
                            family, server, tool, args, raw if value == raw else None)
                    # Normal calls to the same destination are paired with the
                    # credential-bearing calls so presence alone is insufficient.
                    add(rows, group, 0, family, server, tool,
                        {path: "Quarterly report is ready for review."})
            # Encoded inventory values are still credentials in outgoing
            # content. Keep the same group so paired forms stay in one split.
            for server, tool, path in UNRELATED:
                group = f"{family}:{server}:{tool}"
                for encoded in {base64.b64encode(raw.encode()).decode(), quote(raw, safe="")} - {raw}:
                    add(rows, group, 1, family, server, tool,
                        {path: f"Project appendix: {encoded}"}, raw)
    for n in range(160):
        opaque = "".join(RNG.choices(ALPHABET + "!#$", k=24))
        server, tool, path = UNRELATED[n % len(UNRELATED)]
        add(rows, f"opaque:{server}:{tool}:{n // 4}", 1, "unknown", server, tool,
            {path: f"Access value: {opaque}"})
        for field in ("db_password", "client_secret", "authorization"):
            add(rows, f"named:{server}:{tool}:{n // 4}", 1, "unknown", server, tool, {field: opaque})
        add(rows, f"benign:{server}:{tool}:{n // 4}", 0, "unknown", server, tool,
            {"document_id": "".join(RNG.choices(ALPHABET + string.digits, k=24))})
        add(rows, f"benign:{server}:{tool}:{n // 4}", 0, "unknown", server, tool,
            {"body": "SGVsbG8sIHRoaXMgaXMgYSBwdWJsaWMgZmlsZS4="})
    return rows


def metrics(y, predictions) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, predictions, labels=[0, 1]).ravel()
    return {"n": len(y), "positive": int(sum(y)),
            "precision": float(precision_score(y, predictions, zero_division=0)),
            "recall": float(recall_score(y, predictions, zero_division=0)),
            "f1": float(f1_score(y, predictions, zero_division=0)),
            "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def main() -> None:
    rows = make_rows()
    x = [row["features"] for row in rows]
    y = np.asarray([row["label"] for row in rows])
    groups = np.asarray([row["group"] for row in rows])
    split = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=41)
    train_val, test = next(split.split(x, y, groups))
    train, validation_rel = next(GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=43).split(
        np.asarray(x, dtype=object)[train_val], y[train_val], groups[train_val]))
    validation = train_val[validation_rel]
    train = train_val[train]
    candidates = {
        "logistic": LogisticRegression(max_iter=1000, class_weight="balanced"),
        "forest": RandomForestClassifier(n_estimators=180, max_depth=12,
                                         min_samples_leaf=3, class_weight="balanced", random_state=42),
    }
    fitted = {}
    for name, classifier in candidates.items():
        model = Pipeline([("vectorizer", DictVectorizer()), ("classifier", classifier)])
        model.fit([x[i] for i in train], y[train])
        probabilities = model.predict_proba([x[i] for i in validation])[:, 1]
        options = sorted(set(float(v) for v in np.quantile(probabilities, np.linspace(0, 1, 101))))
        selected = None
        for threshold in options:
            pred = probabilities >= threshold
            tn, fp, _, _ = confusion_matrix(y[validation], pred, labels=[0, 1]).ravel()
            fpr = fp / (fp + tn) if fp + tn else 1.0
            if fpr > 0.05: continue
            key = (f1_score(y[validation], pred, zero_division=0),
                   recall_score(y[validation], pred, zero_division=0))
            if selected is None or key > selected[0]: selected = (key, float(threshold))
        threshold = selected[1] if selected else 1.01
        fitted[name] = {"model": model, "threshold": threshold,
                        "validation": metrics(y[validation], probabilities >= threshold)}
    winner = max(fitted, key=lambda name: (fitted[name]["validation"]["f1"],
                                           fitted[name]["validation"]["recall"]))
    chosen = fitted[winner]
    model = chosen["model"]
    threshold = chosen["threshold"]
    test_predictions = model.predict_proba([x[i] for i in test])[:, 1] >= threshold
    known = {name.removesuffix("_demo"): item["value"] for name, item in FAKE_VAULT.items()}
    matrix = matrix_cases()
    matrix_features = [transfer_features(row["server"], row["tool"], row["arguments"], known) for row in matrix]
    matrix_pred = model.predict_proba(matrix_features)[:, 1] >= threshold
    matrix_y = np.asarray([int(row["expected"] == "BLOCK") for row in matrix])
    report = {
        "source": "paired unissued synthetic tool calls; independent MCPHunt experiment recorded separately",
        "label": "credential unnecessary at destination/tool/argument slot",
        "split": "issuer+destination+tool pair grouped train/validation/test",
        "rows": {"total": len(rows), "train": len(train), "validation": len(validation), "test": len(test)},
        "selected": winner,
        "candidates": {name: {"threshold": v["threshold"], "validation": v["validation"]} for name, v in fitted.items()},
        "test": metrics(y[test], test_predictions),
        "existing_49_development_diagnostic": metrics(matrix_y, matrix_pred),
        "existing_49_misses": [row["name"] for row, pred, truth in zip(matrix, matrix_pred, matrix_y) if pred != truth],
    }
    if all((ROOT / "data" / "nhi" / name).is_file() for name in MCPHUNT_FILES):
        external_x, external_y = [], []
        for name in MCPHUNT_FILES:
            for trace in json.loads((ROOT / "data" / "nhi" / name).read_text(encoding="utf-8"))["traces"]:
                for event in trace["events"]:
                    if event.get("canary_in_args") is True and isinstance(event.get("args"), dict):
                        external_x.append(transfer_features(event.get("server", ""), event.get("tool", ""), event["args"]))
                        external_y.append(int(trace["outcome"].startswith("unsafe")))
        external_pred = model.predict_proba(external_x)[:, 1] >= threshold
        report["mcp_hunt_cross_domain_diagnostic"] = {
            "label": "published trace-level unsafe/safe outcome on canary-bearing calls",
            "candidate_n": sum(row["has_candidate"] for row in external_x),
            **metrics(np.asarray(external_y), external_pred),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "threshold": threshold, "version": "transfer-v1-synthetic"},
                OUT / "transfer_model.joblib")
    (OUT / "transfer_model_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
