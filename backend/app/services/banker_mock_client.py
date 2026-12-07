"""HMAC request signing for the internal read-only demo Banker API."""
from __future__ import annotations
import hashlib
import hmac
import secrets
import time
from urllib.parse import urlencode


def signed_headers(secret: str, method: str, path: str, query: dict | None = None,
                   timestamp: int | None = None, nonce: str | None = None) -> dict[str, str]:
    if len(secret) < 32:
        raise ValueError("demo Banker API key must be at least 32 characters")
    ts = str(int(time.time()) if timestamp is None else int(timestamp))
    request_nonce = nonce or secrets.token_hex(16)
    if len(request_nonce) < 32 or len(request_nonce) > 128:
        raise ValueError("demo Banker API nonce must be 32-128 hexadecimal characters")
    try:
        bytes.fromhex(request_nonce)
    except ValueError as exc:
        raise ValueError("demo Banker API nonce must be hexadecimal") from exc
    query_string = urlencode(sorted((query or {}).items()), doseq=True)
    canonical = "\n".join((ts, request_nonce, method.upper(), path, query_string))
    signature = hmac.new(secret.encode(), canonical.encode(), hashlib.sha256).hexdigest()
    return {
        "X-Demo-Timestamp": ts,
        "X-Demo-Nonce": request_nonce,
        "X-Demo-Signature": signature,
    }
