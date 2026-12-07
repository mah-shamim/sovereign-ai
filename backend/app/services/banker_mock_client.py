"""HMAC request signing for the internal read-only demo Banker API."""
from __future__ import annotations
import hashlib
import hmac
import time
from urllib.parse import urlencode


def signed_headers(secret: str, method: str, path: str, query: dict | None = None,
                   timestamp: int | None = None) -> dict[str, str]:
    if len(secret) < 32:
        raise ValueError("demo Banker API key must be at least 32 characters")
    ts = str(int(time.time()) if timestamp is None else int(timestamp))
    query_string = urlencode(sorted((query or {}).items()), doseq=True)
    canonical = "\\n".join((ts, method.upper(), path, query_string))
    signature = hmac.new(secret.encode(), canonical.encode(), hashlib.sha256).hexdigest()
    return {"X-Demo-Timestamp": ts, "X-Demo-Signature": signature}
