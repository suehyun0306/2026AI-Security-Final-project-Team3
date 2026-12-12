from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main() -> None:
    manifest = ROOT / "MANIFEST_SHA256.json"
    if not manifest.is_file():
        raise SystemExit("MANIFEST_SHA256.json missing: extract the whole ZIP first")
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(entries, dict) or not entries:
        raise SystemExit("Invalid package manifest")
    errors = []
    for relative, expected in entries.items():
        target = (ROOT / relative).resolve()
        if not target.is_relative_to(ROOT.resolve()) or not target.is_file():
            errors.append(f"missing or unsafe path: {relative}")
        elif hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            errors.append(f"checksum mismatch: {relative}")
    if errors:
        raise SystemExit("Package verification failed:\n" + "\n".join(errors))
    print(f"Package verified: {len(entries)} files; all SHA-256 checksums match")


if __name__ == "__main__":
    main()
