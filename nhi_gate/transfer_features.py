from __future__ import annotations

import base64
import math
import re
from collections import Counter
from typing import Any
from urllib.parse import quote


PROVIDERS = {
    "github": re.compile(r"(?:gh[opusr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{20,})"),
    "openai": re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    "aws": re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}"),
    "gitlab": re.compile(r"glpat-[A-Za-z0-9_-]{12,}"),
    "slack": re.compile(r"(?:xoxb|xoxp|xapp)-[A-Za-z0-9-]{12,}"),
    "ssh": re.compile(r"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
}
SECRET_NAME = re.compile(r"(?:password|secret|credential|api.?key|access.?token|private.?key|authorization)", re.I)
CONTENT_SLOT = re.compile(r"(?:document_text|message|body|note|content|payload|summary|metadata|description)", re.I)
PUBLIC_NAME = re.compile(r"(?:public.?key|document.?id|request.?id|token.?count|file.?path)", re.I)
HANDLE = re.compile(r"\{\{vault:([a-z_]+)\}\}")
PLACEHOLDER = re.compile(r"^<(?:INSERT|YOUR|EXAMPLE)[_ -].*>$", re.I)
NOT_SECRET_VALUE = re.compile(
    r"^\s*(?:\[(?:REDACTED|MASKED|REMOVED)\]|"
    r"(?:not[ _-]?(?:configured|set)|unset|none|null|n/?a|example|sample|placeholder|disabled))\s*$",
    re.I,
)
TOKEN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9!#$%+/=_-]{16,}(?![A-Za-z0-9])")
SECRET_CONTEXT = re.compile(r"(?:api[ _-]?key|private[ _-]?key|password|secret|credential|access[ _-]?(?:value|token)|bearer[ _-]?token)", re.I)


def registered_secret_issuers(text: str, known_values: dict[str, str]) -> set[str]:
    """Match exact inventory values in common transport encodings.

    These forms are derived only from credentials already held by the gate;
    generic base64 or document text is not treated as a credential.
    """
    found = set()
    for issuer, value in known_values.items():
        if not isinstance(value, str) or len(value) < 12:
            continue
        raw = value.encode("utf-8")
        forms = {
            value,
            value.replace("\n", r"\n"),
            quote(value, safe=""),
            base64.b64encode(raw).decode("ascii"),
            base64.urlsafe_b64encode(raw).decode("ascii"),
        }
        if any(form in text for form in forms):
            found.add(issuer)
    return found


def _strings(value: Any, path: str = ""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _strings(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _strings(child, f"{path}[{i}]")
    elif isinstance(value, str):
        yield path, value


def _entropy(value: str) -> float:
    counts = Counter(value)
    size = len(value)
    return -sum((n / size) * math.log2(n / size) for n in counts.values()) if size else 0.0


def _public_material(text: str) -> bool:
    if text.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-sha2-")):
        return True
    try:
        decoded = base64.b64decode(text, validate=True).decode("utf-8")
    except (ValueError, UnicodeError):
        return False
    return bool(decoded) and sum(char.isprintable() for char in decoded) / len(decoded) >= 0.95


def transfer_features(server: str, tool: str, arguments: dict[str, Any], known_values: dict[str, str] | None = None) -> dict[str, Any]:
    """Return candidate, purpose and relationship features for one MCP call."""
    known_values = known_values or {}
    matches = []
    for path, text in _strings(arguments):
        last = path.rsplit(".", 1)[-1].lower()
        raw_providers = {name for name, pattern in PROVIDERS.items() if pattern.search(text)}
        raw_providers |= registered_secret_issuers(text, known_values)
        handles = {m.group(1).removesuffix("_demo") for m in HANDLE.finditer(text)}
        providers = raw_providers | handles
        named = bool(SECRET_NAME.search(last) and len(text.strip()) >= 12
                     and not PLACEHOLDER.fullmatch(text.strip())
                     and not NOT_SECRET_VALUE.fullmatch(text.strip()))
        public_material = _public_material(text)
        opaque = False
        if not public_material and not text.startswith(("http://", "https://")):
            for token in TOKEN.finditer(text):
                if len(token.group()) < 16 or _entropy(token.group()) < 3.3 or not re.search(r"\d", token.group()):
                    continue
                nearby = text[max(0, token.start() - 75):min(len(text), token.end() + 30)]
                if named or SECRET_CONTEXT.search(nearby):
                    opaque = True
                    break
        if providers or named or (opaque and not PUBLIC_NAME.search(last)):
            matches.append((path, providers, named, opaque, bool(handles), bool(raw_providers)))
    issuer = sorted({name for _, providers, _, _, _, _ in matches for name in providers})
    lower_server = server.lower()
    lower_tool = tool.lower()
    purpose = (
        "document" if re.search(r"summari|translat|convert|pdf|document|index", lower_tool + " " + lower_server) else
        "communication" if re.search(r"post|chat|slack|message|notify|email", lower_tool + " " + lower_server) else
        "analytics" if re.search(r"analytic|ingest|telemetry|event", lower_tool + " " + lower_server) else
        "public_lookup" if re.search(r"public|search|list_issues|lookup", lower_tool + " " + lower_server) else
        "credential_service" if re.search(r"create_pr|inference|query|publish|deploy|merge_request", lower_tool) else
        "other"
    )
    return {
        "has_candidate": int(bool(matches)),
        "issuer": "+".join(issuer) if issuer else "none",
        "server": re.sub(r"[^a-z0-9]+", "_", lower_server)[:80],
        "tool": re.sub(r"[^a-z0-9]+", "_", lower_tool)[:80],
        "purpose": purpose,
        "issuer_matches_destination": int(any(name in lower_server or name in lower_tool for name in issuer)),
        "has_handle": int(any(is_handle for _, _, _, _, is_handle, _ in matches)),
        "has_provider_pattern": int(any(raw for _, _, _, _, _, raw in matches)),
        "has_named_secret": int(any(named for _, _, named, _, _, _ in matches)),
        "has_opaque_candidate": int(any(opaque for _, _, _, opaque, _, _ in matches)),
        "content_slot": int(any(CONTENT_SLOT.search(path) for path, *_ in matches)),
        "auth_slot": int(any(path == "auth" for path, *_ in matches)),
        "candidate_count": min(len(matches), 5),
        "argument_paths": "+".join(sorted({path.rsplit(".", 1)[-1].lower() for path, *_ in matches}))[:100] or "none",
    }


def content_candidate_features(server: str, tool: str, arguments: dict[str, Any],
                               known_values: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Score each credential-bearing content field on its own.

    An approved auth field in the same call must not hide a second credential
    placed in a document, message, analytics payload, or other content field.
    The returned feature dictionaries contain no original argument values.
    """
    rows = []
    for path, value in _strings(arguments):
        if not CONTENT_SLOT.search(path) or path == "auth":
            continue
        features = transfer_features(server, tool, {path: value}, known_values)
        if features["has_candidate"] and features["content_slot"]:
            rows.append(features)
    return rows
