from __future__ import annotations

import hashlib
import json
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "nhi"
SOURCES_PATH = DATA / "sources.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    if not SOURCES_PATH.is_file():
        raise FileNotFoundError("data/nhi/sources.json is required")
    pinned = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    with requests.Session() as session:
        for name, expected in pinned.items():
            if Path(name).name != name:
                raise ValueError(f"Invalid dataset filename: {name}")
            url = expected["url"]
            dest = DATA / name
            if not dest.exists():
                response = session.get(url, timeout=90, stream=True)
                response.raise_for_status()
                temp = dest.with_suffix(dest.suffix + ".part")
                with temp.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        output.write(chunk)
                temp.replace(dest)
            actual_hash = sha256(dest)
            if expected["sha256"] != actual_hash or expected["bytes"] != dest.stat().st_size:
                raise RuntimeError(f"Dataset provenance mismatch for {name}; check the pinned URL and SHA-256")
            print(f"{name}: {dest.stat().st_size} bytes, SHA-256 verified")


if __name__ == "__main__":
    main()
