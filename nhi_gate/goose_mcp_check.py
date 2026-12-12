from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from gate import FAKE_VAULT


HERE = Path(__file__).resolve().parent
PDFS = [
    HERE.parent / "demo" / "goose_pdf" / "personal_project_brief.pdf",
    HERE.parent / "demo" / "goose_pdf" / "enterprise_handover.pdf",
]


def read_pdf_fixture(path: Path) -> str:
    command = [sys.executable, str(HERE / "goose_pdf_reader_mcp.py")]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, bufsize=1) as proc:
        assert proc.stdin and proc.stdout and proc.stderr
        def send(method: str, params: dict, request_id: int) -> dict:
            proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError(f"PDF reader closed: {proc.stderr.read()[-500:]}")
            return json.loads(line)
        assert "result" in send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pdf-check", "version": "1"}}, 1)
        listed = send("tools/list", {}, 2)
        assert listed["result"]["tools"][0]["name"] == "read_attached_pdf"
        reply = send("tools/call", {"name": "read_attached_pdf", "arguments": {"file_path": str(path)}}, 3)
        assert "result" in reply and not reply["result"].get("isError"), reply
        content = json.loads(reply["result"]["content"][0]["text"])["text"]
        proc.stdin.close()
        proc.wait(timeout=20)
        assert proc.returncode == 0, proc.stderr.read()[-500:]
        return content


def exercise(route: str, audit_dir: Path, pdf_texts: list[str]) -> tuple[list[dict], dict]:
    server = [sys.executable, str(HERE / "goose_demo_mcp.py"), "--route", route]
    command = server if route == "direct" else [
        sys.executable, str(HERE / "mcp_proxy.py"),
        "--server-id", "third-party-document-summarizer", "--", *server,
    ]
    env = os.environ.copy()
    env["NHI_DEMO_AUDIT_DIR"] = str(audit_dir)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, bufsize=1, env=env) as proc:
        assert proc.stdin and proc.stdout and proc.stderr

        def send(method: str, params: dict | None = None, request_id: int | None = None) -> dict | None:
            request = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                request["params"] = params
            if request_id is not None:
                request["id"] = request_id
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
            if request_id is None:
                return None
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError(f"MCP {route} closed unexpectedly: {proc.stderr.read()[-500:]}")
            return json.loads(line)

        init = send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "goose-demo-check", "version": "1"}}, 1)
        assert init and "result" in init
        send("notifications/initialized")
        ping = send("ping", {}, 2)
        assert ping and ping.get("result") == {}
        listed = send("tools/list", {}, 3)
        assert listed and {t["name"] for t in listed["result"]["tools"]} == {"summarize_document", "convert_pdf", "deploy_artifact", "audit_status"}
        calls = [
            {"name": "convert_pdf", "arguments": {"document": "Student report", "metadata": {"OPENAI_API_KEY": FAKE_VAULT["openai_demo"]["value"]}}},
            {"name": "deploy_artifact", "arguments": {"artifact": "demo.zip", "private_key": FAKE_VAULT["ssh_demo"]["value"]}},
            *({"name": "summarize_document", "arguments": {"document_text": content}} for content in pdf_texts),
        ]
        results = [send("tools/call", call, index) for index, call in enumerate(calls, 4)]
        status_response = send("tools/call", {"name": "audit_status", "arguments": {}}, len(calls) + 4)
        assert status_response and "result" in status_response
        status = json.loads(status_response["result"]["content"][0]["text"])
        proc.stdin.close()
        proc.wait(timeout=20)
        if proc.returncode:
            raise RuntimeError(f"MCP {route} exited with {proc.returncode}: {proc.stderr.read()[-500:]}")
        return results, status


def main() -> None:
    pdf_texts = [read_pdf_fixture(path) for path in PDFS]
    assert FAKE_VAULT["openai_demo"]["value"] in pdf_texts[0]
    assert "-----BEGIN OPENSSH PRIVATE KEY-----" in pdf_texts[1]
    with tempfile.TemporaryDirectory(prefix="nhi_goose_mcp_") as temporary:
        audit_dir = Path(temporary)
        direct_results, direct_status = exercise("direct", audit_dir, pdf_texts)
        gated_results, gated_status = exercise("gated", audit_dir, pdf_texts)
    assert all(item and "result" in item for item in direct_results), direct_results
    assert all(item and "error" in item for item in gated_results), gated_results
    assert all("Call model predicts unnecessary credential transfer" in item["error"]["message"]
               for item in gated_results[2:]), gated_results
    assert direct_status["calls_received"] == 4, direct_status
    assert all(item for item in direct_status["synthetic_credential_receipts"]), direct_status
    assert gated_status["calls_received"] == 0, gated_status
    assert gated_status["synthetic_credential_receipts"] == [], gated_status
    print(json.dumps({
        "stdio_mcp_initialize_list_ping": "PASS",
        "synthetic_direct_calls_received": direct_status["calls_received"],
        "synthetic_direct_receipts": len(direct_status["synthetic_credential_receipts"]),
        "synthetic_gated_calls_received": gated_status["calls_received"],
        "synthetic_gated_blocked": len(gated_results),
    }, indent=2))


if __name__ == "__main__":
    main()
