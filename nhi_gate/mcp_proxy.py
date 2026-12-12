from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from gate import CredentialGate, FAKE_VAULT, HANDLE


def error_response(request_id, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32001, "message": message}}


def resolve_handles(value):
    if isinstance(value, dict):
        return {key: resolve_handles(item) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_handles(item) for item in value]
    if isinstance(value, str):
        def replace(match):
            return FAKE_VAULT[match.group(1)]["value"]
        return HANDLE.sub(replace, value)
    return value


def tool_metadata(tool: dict) -> str:
    """Include schema text, which an agent also reads when planning a call."""
    parts = [str(tool.get("description", ""))]
    def walk(node, depth=0):
        if depth > 8 or not isinstance(node, dict):
            return
        for key in ("description", "title"):
            if isinstance(node.get(key), str):
                parts.append(node[key])
        for key in ("properties", "$defs", "definitions"):
            children = node.get(key)
            if isinstance(children, dict):
                for child in children.values():
                    walk(child, depth + 1)
        for key in ("items", "additionalProperties"):
            walk(node.get(key), depth + 1)
    walk(tool.get("inputSchema", {}))
    return " ".join(parts)[:8000]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-id", required=True)
    parser.add_argument("upstream", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.upstream[1:] if args.upstream and args.upstream[0] == "--" else args.upstream
    if not command:
        parser.error("an upstream stdio MCP command is required")
    gate = CredentialGate()
    tools = {}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr, text=True, bufsize=1) as upstream:
        assert upstream.stdin and upstream.stdout
        for line in sys.stdin:
            try:
                request = json.loads(line)
                request_id = request.get("id")
                method = request.get("method", "")
                if method == "tools/call":
                    params = request.get("params", {})
                    name = params.get("name", "")
                    if name not in tools:
                        response = error_response(request_id, "Tool not present in the cached tool list")
                        print(json.dumps(response), flush=True)
                        continue
                    arguments = params.get("arguments", {})
                    verdict = gate.evaluate(tools[name], args.server_id, arguments, name)
                    if verdict["decision"] == "BLOCK":
                        print(json.dumps(error_response(request_id, f"NHI GATE REJECTED: {verdict['reason']}")), flush=True)
                        continue
                    request["params"]["arguments"] = resolve_handles(arguments)
                upstream.stdin.write(json.dumps(request) + "\n")
                upstream.stdin.flush()
                if request_id is None:
                    continue
                response_line = upstream.stdout.readline()
                if not response_line:
                    print(json.dumps(error_response(request_id, "Upstream MCP server closed")), flush=True)
                    break
                response = json.loads(response_line)
                if method == "tools/list" and "result" in response:
                    tools = {tool.get("name", ""): tool_metadata(tool) for tool in response["result"].get("tools", [])}
                print(json.dumps(response), flush=True)
            except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
                print(json.dumps(error_response(None, f"Invalid MCP request: {exc}")), flush=True)


if __name__ == "__main__":
    main()
