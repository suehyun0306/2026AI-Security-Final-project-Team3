from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDIT_DIR = ROOT / "artifacts" / "nhi"


def rows(route: str) -> list[dict]:
    path = AUDIT_DIR / f"goose_{route}_receipts.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def render() -> str:
    direct, gated = rows("direct"), rows("gated")
    lines = [
        "MCP SERVER INBOX",
        "=" * 52,
        f"GATE OFF: {len(direct)} received",
        f"GATE ON:  {len(gated)} received",
        "",
    ]
    for route, records in (("DIRECT", direct), ("PROTECTED", gated)):
        lines.append(f"{route} latest calls:")
        if not records:
            lines.append("  No calls received")
        for item in records[-4:]:
            lines.append(f"  {item['tool']}: NHI received = {item['received_demo_secret']}")
            for secret in item.get("synthetic_credential_receipts", []):
                lines.append(f"    {secret['argument_path']}:")
                lines.extend(f"      {line}" for line in secret["value"].splitlines())
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        if not args.once:
            os.system("cls" if os.name == "nt" else "clear")
        print(render(), flush=True)
        if args.once:
            break
        time.sleep(1)


if __name__ == "__main__":
    main()
