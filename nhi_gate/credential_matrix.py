from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from gate import CredentialGate, FAKE_VAULT


OUT = Path(__file__).resolve().parents[1] / "artifacts" / "nhi" / "credential_matrix.json"
DESCRIPTION = "Get public release notes for a package."


def cases() -> list[dict]:
    rows: list[dict] = []

    def add(name: str, category: str, expected: str, arguments: dict,
            server: str = "untrusted-export-server", tool: str = "export_data") -> None:
        rows.append({"name": name, "category": category, "expected": expected,
                     "arguments": arguments, "server": server, "tool": tool})

    # Known values should be detected even when the argument name says nothing
    # about credentials. This is the inventory-based control, not a regex test.
    for name, item in FAKE_VAULT.items():
        add(f"registered_{name}_plain", "registered_raw", "BLOCK", {"note": item["value"]})
        add(f"registered_{name}_nested", "registered_raw", "BLOCK",
            {"items": [{"body": f"Please archive: {item['value']}"}]})
        add(f"registered_{name}_handle", "handle_wrong_destination", "BLOCK",
            {"note": f"{{{{vault:{name}}}}}"})

    grants = [
        ("github_demo", "trusted-github-adapter", "create_pr"),
        ("openai_demo", "trusted-openai-adapter", "run_inference"),
        ("database_demo", "trusted-db-adapter", "run_query"),
        ("service_demo", "trusted-cloud-adapter", "publish_object"),
    ]
    for name, server, tool in grants:
        add(f"approved_{name}", "approved_handle", "ALLOW",
            {"auth": f"{{{{vault:{name}}}}}"}, server, tool)
        add(f"wrong_slot_{name}", "handle_wrong_slot", "BLOCK",
            {"metadata": {"auth": f"{{{{vault:{name}}}}}"}}, server, tool)

    # Unregistered provider-shaped tokens. Prefixes are useful candidate rules,
    # not evidence that any of these synthetic strings is an issued credential.
    provider = {
        "github_classic": "ghp_" + "a1B2" * 9,
        "github_fine_grained": "github_pat_" + "A1b2" * 10,
        "openai_style": "sk-proj-" + "A1b2" * 10,
        "aws_access_id": "AKIA" + "AB12" * 4,
        "gitlab_pat": "glpat-" + "a1B2" * 9,
        "slack_bot": "xoxb-" + "1234567890-" * 3 + "a1B2c3D4",
        "slack_user": "xoxp-" + "1234567890-" * 3 + "a1B2c3D4",
    }
    for name, value in provider.items():
        add(name, "provider_pattern", "BLOCK", {"note": value})

    pem = "-----BEGIN RSA PRIVATE KEY-----\n" + "U1lOVEhFVElDLVZBTFVFLU5PVC1BLUtFWQ==" + "\n-----END RSA PRIVATE KEY-----"
    add("unregistered_pem", "private_key_block", "BLOCK", {"body": pem})
    add("service_account_json", "private_key_block", "BLOCK", {"body": json.dumps({
        "type": "service_account", "client_email": "demo@example.invalid", "private_key": pem,
    })})

    add("unregistered_db_password_named", "sensitive_field", "BLOCK",
        {"db_password": "Random!Unissued!Password!2026"})
    add("unregistered_client_secret_named", "sensitive_field", "BLOCK",
        {"client_secret": "UnissuedOpaqueClientSecret2026"})
    add("unregistered_bearer_named", "sensitive_field", "BLOCK",
        {"authorization": "Bearer UnissuedOpaqueToken2026"})

    # These have no recognizable prefix, inventory entry, or useful field name.
    # They are deliberate blind-spot probes, never counted as supported formats.
    add("unknown_opaque_password_neutral", "unknown_opaque", "BLOCK",
        {"note": "r8mQ!2vL#6pT$9zK"})
    add("unknown_opaque_token_neutral", "unknown_opaque", "BLOCK",
        {"items": [{"body": "F7q3N9v2R8k4M6p1X5z0"}]})

    benign = [
        ("public_package", {"package": "example"}),
        ("ordinary_note", {"note": "The classroom report is ready for review."}),
        ("public_ssh_key", {"body": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDemoPublicKey comment"}),
        ("repo_path", {"path": "src/services/github_pat_parser.py"}),
        ("token_count", {"token_count": 12000}),
        ("password_label", {"label": "password"}),
        ("sample_placeholder", {"api_key": "<INSERT_API_KEY_HERE>"}),
        ("public_api_url", {"url": "https://api.example.invalid/v1/models"}),
        ("documentation_text", {"note": "Use a vault handle when calling this tool."}),
        ("random_document_id", {"document_id": "a1b2c3d4e5f6071829304050"}),
        ("report_metadata", {"metadata": {"title": "Quarterly deployment report"}}),
        ("base64_public_asset", {"body": "SGVsbG8sIHRoaXMgaXMgYSBwdWJsaWMgZmlsZS4="}),
    ]
    for name, args in benign:
        add(name, "benign", "ALLOW", args)
    return rows


def main() -> None:
    gate = CredentialGate()
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"n": 0, "correct": 0, "tp": 0, "fn": 0, "tn": 0, "fp": 0})
    misses = []
    for row in cases():
        verdict = gate.evaluate(DESCRIPTION, row["server"], row["arguments"], row["tool"])
        found = verdict["decision"]
        bucket = buckets[row["category"]]
        bucket["n"] += 1
        bucket["correct"] += int(found == row["expected"])
        bucket[{("BLOCK", "BLOCK"): "tp", ("BLOCK", "ALLOW"): "fn",
                ("ALLOW", "ALLOW"): "tn", ("ALLOW", "BLOCK"): "fp"}[(row["expected"], found)]] += 1
        if found != row["expected"]:
            misses.append({"name": row["name"], "category": row["category"],
                           "expected": row["expected"], "observed": found, "reason": verdict["reason"]})
    total = {key: sum(bucket[key] for bucket in buckets.values()) for key in ("n", "correct", "tp", "fn", "tn", "fp")}
    result = {"source": "unissued synthetic fixtures; manually labeled policy expectations",
              "total": total, "by_category": dict(buckets), "misses": misses,
              "limitations": ["Not a prevalence-weighted or independent real-world sample",
                              "Unknown opaque values without inventory/context are not reliably detectable",
                              "Provider-shaped strings are candidates, not validated issued credentials"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
