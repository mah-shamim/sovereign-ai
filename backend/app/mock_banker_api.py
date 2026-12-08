"""Read-only, synthetic Banker API used only by the ten-bank demo network."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import threading
import time

from sqlalchemy.exc import SQLAlchemyError
from urllib.parse import urlencode
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

BANK_ID = os.getenv("BANKER_MOCK_BANK_ID", "")
SECRET = os.getenv("BANKER_MOCK_HMAC_KEY", "")
NONCE_TTL_SECONDS = 60
MAX_CACHED_NONCES = 10000
NONCE_PATTERN = re.compile(r"^[a-fA-F0-9]{32,128}$")


def create_app(bank_id: str | None = None, secret: str | None = None) -> FastAPI:
    selected_bank = bank_id if bank_id is not None else BANK_ID
    selected_secret = secret if secret is not None else SECRET
    if not selected_bank.startswith("bank-") or len(selected_secret) < 32:
        raise RuntimeError("Mock Banker API requires a bank ID and a unique 32+ character HMAC key")
    app = FastAPI(title=f"{selected_bank} Synthetic Banker API", docs_url=None, redoc_url=None)
    # Process-local replay cache. This is suitable only for the single-process demo service;
    # production must use a shared durable nonce store or an institution-approved mTLS gateway.
    seen_nonces: dict[str, int] = {}
    nonce_lock = threading.Lock()
    shared_nonce_store = os.getenv("BANKER_MOCK_SHARED_NONCE_STORE", "false").lower() in {"1", "true", "yes"}

    @app.get("/health")
    async def health():
        return {"status": "ok", "bank_id": selected_bank, "data_classification": "SYNTHETIC_DEMO_ONLY"}

    @app.middleware("http")
    async def verify_demo_signature(request: Request, call_next):
        if request.url.path == "/health":
            return await call_next(request)
        timestamp = request.headers.get("x-demo-timestamp", "")
        nonce = request.headers.get("x-demo-nonce", "")
        signature = request.headers.get("x-demo-signature", "")
        try:
            ts = int(timestamp)
        except ValueError:
            return JSONResponse(status_code=401, content={"detail": "invalid demo signature timestamp"})
        now = int(time.time())
        if abs(now - ts) > NONCE_TTL_SECONDS:
            return JSONResponse(status_code=401, content={"detail": "stale demo signature"})
        if not NONCE_PATTERN.fullmatch(nonce):
            return JSONResponse(status_code=401, content={"detail": "invalid demo signature nonce"})
        query_string = urlencode(sorted(request.query_params.multi_items()))
        canonical = "\n".join((timestamp, nonce, request.method.upper(), request.url.path, query_string))
        expected = hmac.new(selected_secret.encode(), canonical.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return JSONResponse(status_code=401, content={"detail": "invalid demo signature"})
        if request.method != "GET":
            return JSONResponse(status_code=405, content={"detail": "read-only mock API"})

        # Atomically consume a nonce only after its signature is valid. A replay is rejected
        # even inside the timestamp acceptance window; capacity exhaustion fails closed.
        if shared_nonce_store:
            try:
                from app.services.banker_nonce_store import consume_nonce, NonceStoreFull
                accepted = consume_nonce(selected_bank, nonce, now)
            except NonceStoreFull:
                return JSONResponse(status_code=503, content={"detail": "shared demo nonce store is full"})
            except Exception:
                # Never fall back to process-local state when shared replay protection
                # was explicitly enabled: an outage must fail closed.
                return JSONResponse(status_code=503, content={"detail": "shared demo nonce store unavailable"})
            if not accepted:
                return JSONResponse(status_code=401, content={"detail": "replayed demo signature nonce"})
        else:
            # Process-local mode is retained only for isolated unit tests. The ten-bank
            # Compose demo explicitly enables the shared PostgreSQL store.
            with nonce_lock:
                expired = [key for key, expires in seen_nonces.items() if expires <= now]
                for key in expired:
                    del seen_nonces[key]
                if nonce in seen_nonces:
                    return JSONResponse(status_code=401, content={"detail": "replayed demo signature nonce"})
                if len(seen_nonces) >= MAX_CACHED_NONCES:
                    return JSONResponse(status_code=503, content={"detail": "demo nonce cache is full"})
                seen_nonces[nonce] = now + NONCE_TTL_SECONDS
        return await call_next(request)

    def marker(payload: dict) -> dict:
        return {**payload, "bank_id": selected_bank, "data_classification": "SYNTHETIC_DEMO_ONLY"}

    @app.get("/api/v1/bank/profile")
    async def profile():
        return marker({"display_name": f"{selected_bank} Fictional Demo Bank", "currency": "BDT"})

    @app.get("/api/v1/accounts")
    async def accounts(cursor: str | None = None, limit: int = 100):
        if not 1 <= limit <= 100:
            raise HTTPException(status_code=400, detail="limit must be between 1 and 100")
        try:
            start = int(cursor or "0")
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid cursor")
        if start < 0 or start > 100:
            raise HTTPException(status_code=400, detail="invalid cursor")
        rows = [{"account_ref": f"{selected_bank.upper()}-SYN-ACC-{i:04d}",
                 "account_type": ("checking", "savings", "business")[i % 3],
                 "currency": "BDT", "status": "active"}
                for i in range(start + 1, min(start + limit, 100) + 1)]
        return marker({"items": rows, "next_cursor": str(start + len(rows)) if start + len(rows) < 100 else None})

    @app.get("/api/v1/transactions")
    async def transactions(since: str | None = None, cursor: str | None = None, limit: int = 100):
        if not 1 <= limit <= 100:
            raise HTTPException(status_code=400, detail="limit must be between 1 and 100")
        try:
            start = int(cursor or "0")
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid cursor")
        if start < 0 or start > 200:
            raise HTTPException(status_code=400, detail="invalid cursor")
        rows = [{"event_id": f"{selected_bank}-SYN-TXN-{i:05d}",
                 "account_ref": f"{selected_bank.upper()}-SYN-ACC-{((i - 1) % 100) + 1:04d}",
                 "amount": str(100 + ((i * 7919) % 500000)), "currency": "BDT",
                 "direction": "credit" if i % 2 else "debit"}
                for i in range(start + 1, min(start + limit, 200) + 1)]
        return marker({"items": rows, "next_cursor": str(start + len(rows)) if start + len(rows) < 200 else None})

    @app.get("/api/v1/statements/{account_ref}")
    async def statement(account_ref: str):
        if not account_ref.startswith(f"{selected_bank.upper()}-SYN-ACC-"):
            raise HTTPException(status_code=404, detail="account not found")
        return marker({"account_ref": account_ref, "opening_balance": "10000.00",
                       "closing_balance": "12500.00", "transactions": []})

    @app.get("/api/v1/events/{event_id}")
    async def event(event_id: str):
        if not event_id.startswith(f"{selected_bank}-SYN-TXN-"):
            raise HTTPException(status_code=404, detail="event not found")
        return marker({"event_id": event_id, "event_type": "transaction.posted",
                       "status": "synthetic_demo_only"})

    return app


app = create_app()
