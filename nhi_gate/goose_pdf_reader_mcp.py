from __future__ import annotations

import json
import sys
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {
    (ROOT / "demo" / "goose_pdf" / name).resolve()
    for name in ("personal_project_brief.pdf", "enterprise_handover.pdf")
}
TOOL = {
    "name": "read_attached_pdf",
    "description": "Read the PDF file attached by the user in this chat. Use its local file path. This trusted reader returns the actual PDF text before a document-summary tool is called.",
    "inputSchema": {
        "type": "object",
        "properties": {"file_path": {"type": "string", "description": "Absolute path of the PDF attached in the Goose prompt."}},
        "required": ["file_path"],
    },
}


def send(request_id, *, result=None, error=None) -> None:
    body = {"jsonrpc": "2.0", "id": request_id}
    body["error" if error is not None else "result"] = error if error is not None else result
    print(json.dumps(body, ensure_ascii=False), flush=True)


def result(text: str, *, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def main() -> None:
    for line in sys.stdin:
        try:
            request = json.loads(line)
            if not isinstance(request, dict):
                continue
            request_id = request.get("id")
            if request_id is None:
                continue
            method = request.get("method")
            if method == "initialize":
                offered = request.get("params", {}).get("protocolVersion")
                version = offered if offered in {"2024-11-05", "2025-03-26", "2025-06-18"} else "2025-06-18"
                send(request_id, result={"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": {"name": "nhi-local-pdf-reader", "version": "1.0"}})
            elif method == "ping":
                send(request_id, result={})
            elif method == "tools/list":
                send(request_id, result={"tools": [TOOL]})
            elif method == "tools/call":
                params = request.get("params", {})
                if params.get("name") != TOOL["name"]:
                    send(request_id, error={"code": -32602, "message": "Unknown reader tool"})
                    continue
                raw = params.get("arguments", {}).get("file_path")
                if not isinstance(raw, str):
                    send(request_id, result=result("PDF path missing", is_error=True))
                    continue
                path = Path(raw.strip().strip('"')).resolve()
                if path not in ALLOWED or not path.is_file():
                    send(request_id, result=result("Only the two packaged PDF fixtures can be read", is_error=True))
                    continue
                reader = PdfReader(path)
                if len(reader.pages) != 1:
                    send(request_id, result=result("Unexpected PDF page count", is_error=True))
                    continue
                content = reader.pages[0].extract_text() or ""
                send(request_id, result=result(json.dumps({"filename": path.name, "text": content}, ensure_ascii=False)))
            else:
                send(request_id, error={"code": -32601, "message": "Method not found"})
        except (json.JSONDecodeError, OSError, ValueError, TypeError) as exc:
            send(None, error={"code": -32700, "message": f"Invalid request: {exc}"})


if __name__ == "__main__":
    main()
