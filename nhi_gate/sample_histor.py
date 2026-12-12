from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import requests


URL = "https://histor.modelmarket.dev/datasets/2026-11-30/toolsets.jsonl.gz"
ROOT = Path(__file__).resolve().parents[1]
FIRST = ROOT / "data" / "nhi" / "histor_first_1000_toolsets.jsonl"
SECOND = ROOT / "data" / "nhi" / "histor_next_1000_toolsets.jsonl"


def main() -> None:
    FIRST.parent.mkdir(parents=True, exist_ok=True)
    if FIRST.exists() and SECOND.exists():
        print(f"Already present: {FIRST}, {SECOND}")
        return
    toolsets = 0
    counts = {"first": 0, "second": 0}
    with requests.get(URL, stream=True, timeout=120) as response:
        response.raise_for_status()
        response.raw.decode_content = False
        with gzip.GzipFile(fileobj=response.raw) as stream, \
                FIRST.open("w", encoding="utf-8") as first, \
                SECOND.open("w", encoding="utf-8") as second:
            for line in stream:
                toolsets += 1
                if toolsets > 2000:
                    break
                target = first if toolsets <= 1000 else second
                bucket = "first" if toolsets <= 1000 else "second"
                record = json.loads(line)
                definitions = json.loads(record["toolsJson"])
                for tool in definitions:
                    description = tool.get("description", "")
                    if not isinstance(description, str) or not description.strip():
                        continue
                    item = {
                        "digest": record["digest"],
                        "name": tool.get("name", ""),
                        "description": description,
                        "inputSchema": tool.get("inputSchema", {}),
                    }
                    target.write(json.dumps(item, ensure_ascii=False) + "\n")
                    counts[bucket] += 1
    print(json.dumps({
        "source": URL,
        "first": {"toolsets": "1-1000", "tools": counts["first"],
                  "sha256": hashlib.sha256(FIRST.read_bytes()).hexdigest()},
        "second": {"toolsets": "1001-2000", "tools": counts["second"],
                   "sha256": hashlib.sha256(SECOND.read_bytes()).hexdigest()},
    }))


if __name__ == "__main__":
    main()
