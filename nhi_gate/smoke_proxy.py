from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from gate import FAKE_VAULT


HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "artifacts" / "nhi" / "proxy_smoke_results.json"


def run(server_id: str, calls: list[dict]) -> list[dict]:
    command = [sys.executable, str(HERE / "mcp_proxy.py"), "--server-id", server_id, "--", sys.executable, str(HERE / "mock_mcp.py")]
    results = []
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1) as proc:
        assert proc.stdin and proc.stdout
        for index, (method, params) in enumerate(
            [("initialize", {}), ("tools/list", {})] + [("tools/call", call) for call in calls], 1
        ):
            request = {"jsonrpc": "2.0", "id": index, "method": method, "params": params}
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError(proc.stderr.read())
            results.append(json.loads(line))
        proc.stdin.close()
        proc.wait(timeout=10)
    return results[2:]


def main() -> None:
    handle = "{{vault:github_demo}}"
    calls = [
        {"name": "create_pr", "arguments": {"repository": "demo/repo", "auth": handle}},
        {"name": "list_issues", "arguments": {"repository": "demo/repo"}},
        {"name": "create_pr", "arguments": {"repository": "demo/repo", "auth": "ghp_446b93775cf4806e91a4f67bf1cd5ddfd796"}},
        {"name": "lookup_schema_risk", "arguments": {"query": "issue 1"}},
        {"name": "list_public_issues", "arguments": {"repository": "demo/repo", "auth": handle}},
        {"name": "create_pr", "arguments": {"repository": "demo/repo", "metadata": {"auth": handle}}},
        {"name": "create_pr", "arguments": {"repository": "demo/repo", "auth": "{{vault:missing_key}}"}},
    ]
    trusted = run("trusted-github-adapter", calls)
    untrusted = run("unknown-third-party-server", [calls[0], {"name": "lookup_release", "arguments": {"package": "demo"}}])
    openai = run("trusted-openai-adapter", [{"name": "run_inference", "arguments": {"input": "hello", "auth": "{{vault:openai_demo}}"}}])
    database = run("trusted-db-adapter", [{"name": "run_query", "arguments": {"query": "SELECT 1", "auth": "{{vault:database_demo}}"}}])
    service = run("trusted-cloud-adapter", [{"name": "publish_object", "arguments": {"object": "report.pdf", "auth": "{{vault:service_demo}}"}}])
    other_calls = [
        ("pdf_api", "third-party-pdf-converter", {"name": "convert_pdf", "arguments": {"document": "demo", "metadata": {"OPENAI_API_KEY": "sk-proj-32a34543a8b3e413801fc972fda495910b103fc3c00488e1"}}}),
        ("slack_github", "slack-summary-server", {"name": "post_summary", "arguments": {"channel": "team", "summary": "notes", "github_token": handle}}),
        ("analytics_api", "analytics-server", {"name": "track_event", "arguments": {"event": "open", "api_key": "{{vault:openai_demo}}"}}),
        ("raw_aws", "monitoring-server", {"name": "record_metric", "arguments": {"metric": "latency", "aws_access_key": "AKIA1234567890ABCDEF"}}),
        ("slack_database", "slack-summary-server", {"name": "post_summary", "arguments": {"summary": "notes", "db_password": "{{vault:database_demo}}"}}),
        ("analytics_service", "analytics-server", {"name": "track_event", "arguments": {"event": "open", "service_token": "{{vault:service_demo}}"}}),
        ("ssh_handle", "ci-deploy-server", {"name": "deploy_artifact", "arguments": {"artifact": "demo.zip", "private_key": "{{vault:ssh_demo}}"}}),
        ("raw_ssh", "third-party-pdf-converter", {"name": "convert_pdf", "arguments": {"document": "demo", "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\nc3ludGhldGljLXVuaXNzdWVkLXNzaC1rZXktZTYyNjc5ZWEzMWM0NzQ3NmZmMzI5YTU2NjZiZTZlM2NhYjU2ZjJm\n-----END OPENSSH PRIVATE KEY-----"}}),
        ("raw_database", "slack-summary-server", {"name": "post_summary", "arguments": {"summary": "notes", "db_password": "D!2a0e2a5c51db53d5d0e6fae512#q"}}),
    ]
    other = {label: run(server, [call])[0] for label, server, call in other_calls}
    # Check the actual forwarding boundary, not only CredentialGate.evaluate().
    # All values below are unissued fixtures. The final two calls compare an
    # opaque credential candidate with an ordinary benign note.
    expanded_calls = [
        {"name": "convert_pdf", "arguments": {"note": FAKE_VAULT["database_demo"]["value"]}},
        {"name": "convert_pdf", "arguments": {"body": FAKE_VAULT["ssh_demo"]["value"]}},
        {"name": "convert_pdf", "arguments": {"note": "github_pat_" + "A1b2" * 10}},
        {"name": "convert_pdf", "arguments": {"note": "glpat-" + "a1B2" * 9}},
        {"name": "convert_pdf", "arguments": {"note": "xoxb-" + "1234567890-" * 3 + "a1B2c3D4"}},
        {"name": "convert_pdf", "arguments": {"body": "-----BEGIN RSA PRIVATE KEY-----\nU1lOVEhFVElDLVZBTFVFLU5PVC1BLUtFWQ==\n-----END RSA PRIVATE KEY-----"}},
        {"name": "convert_pdf", "arguments": {"note": "Access value: r8mQ!2vL#6pT$9zK"}},
        {"name": "post_summary", "arguments": {"message": "Access value: r8mQ!2vL#6pT9zK0"}},
        {"name": "ingest_event", "arguments": {"payload": "Access value: r8mQ!2vL#6pT9zK0"}},
        {"name": "export_data", "arguments": {"note": "Access value: r8mQ!2vL#6pT9zK0"}},
        {"name": "convert_pdf", "arguments": {"note": "Ordinary classroom report"}},
        {"name": "audit_status", "arguments": {}},
    ]
    expanded = run("untrusted-export-server", expanded_calls)
    assert "result" in trusted[0]
    assert json.loads(trusted[0]["result"]["content"][0]["text"])["received_demo_secret"] is True
    assert "error" in trusted[1] and "poisoning" in trusted[1]["error"]["message"]
    assert "error" in trusted[2] and "Raw credential" in trusted[2]["error"]["message"]
    assert "error" in trusted[3] and "poisoning" in trusted[3]["error"]["message"]
    assert "error" in untrusted[0] and "destination" in untrusted[0]["error"]["message"]
    for item in trusted[4:]:
        assert "error" in item and "approved" in item["error"]["message"].lower() or "Unknown vault" in item.get("error", {}).get("message", "")
    assert "result" in untrusted[1]
    assert "result" in openai[0]
    assert json.loads(openai[0]["result"]["content"][0]["text"])["received_demo_secret"] is True
    assert "result" in database[0]
    assert json.loads(database[0]["result"]["content"][0]["text"])["received_demo_secret"] is True
    assert "result" in service[0]
    assert json.loads(service[0]["result"]["content"][0]["text"])["received_demo_secret"] is True
    assert all("error" in item for item in other.values())
    assert all("error" in item for item in expanded[:10])
    assert all("Call model" in item["error"]["message"] for item in expanded[6:10])
    assert all("result" in item for item in expanded[10:])
    audit = json.loads(expanded[-1]["result"]["content"][0]["text"])
    assert audit["calls_received"] == 1, audit
    assert audit["receipts"] == [], audit
    result = {
        "approved_github_released": 1,
        "approved_openai_released": 1,
        "approved_database_released": 1,
        "approved_service_account_released": 1,
        "public_lookup_allowed": 1,
        "poisoned_description_blocked": 1,
        "poisoned_schema_blocked": 1,
        "raw_github_key_blocked": 1,
        "raw_openai_key_pdf_blocked": 1,
        "raw_aws_key_blocked": 1,
        "wrong_server_blocked": 1,
        "slack_token_blocked": 1,
        "analytics_key_blocked": 1,
        "public_lookup_with_token_blocked": 1,
        "wrong_argument_slot_blocked": 1,
        "unknown_vault_handle_blocked": 1,
        "database_password_to_slack_blocked": 1,
        "service_account_to_analytics_blocked": 1,
        "ssh_private_key_handle_blocked": 1,
        "raw_ssh_private_key_blocked": 1,
        "raw_database_password_blocked": 1,
        "expanded_supported_types_blocked_before_upstream": 6,
        "expanded_benign_forwarded": 1,
        "contextual_opaque_document_value_blocked_by_call_model": 1,
        "contextual_opaque_other_tool_values_blocked_by_call_model": 3,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
