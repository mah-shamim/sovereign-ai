"""Read-only, synthetic Banker API used only by the ten-bank demo network."""
from __future__ import annotations

import hashlib
import hmac
import os
import time
from urllib.parse import urlencode
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

BANK_ID = os.getenv("BANKER_MOCK_BANK_ID", "")
SECRET = os.getenv("BANKER_MOCK_HMAC_KEY", "")


def create_app(bank_id: str | None = None, secret: str | None = None) -> FastAPI:
    selected_bank = bank_id if bank_id is not None else BANK_ID
    selected_secret = secret if secret is not None else SECRET
    if not selected_bank.startswith("bank-") or len(selected_secret) < 32:
        raise RuntimeError("Mock Banker API requires a bank ID and a unique 32+ character HMAC key")
    app = FastAPI(title=f"{selected_bank} Synthetic Banker API", docs_url=None, redoc_url=None)

    @app.get("/health")
    async def health():
        return {"status": "ok", "bank_id": selected_bank, "data_classification": "SYNTHETIC_DEMO_ONLY"}

    @app.middleware("http")
    async def verify_demo_signature(request: Request, call_next):
        if request.url.path == "/health":
            return await call_next(request)
        timestamp = request.headers.get("x-demo-timestamp", "")
        signature = request.headers.get("x-demo-signature", "")
        try:
            ts = int(timestamp)
        except ValueError:
            return JSONResponse(status_code=401, content={"detail": "invalid demo signature timestamp"})
        if abs(int(time.time()) - ts) > 60:
            return JSONResponse(status_code=401, content={"detail": "stale demo signature"})
        query_string = urlencode(sorted(request.query_params.multi_items()))
        canonical = "\n".join((timestamp, request.method.upper(), request.url.path, query_string))
        expected = hmac.new(selected_secret.encode(), canonical.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return JSONResponse(status_code=401, content={"detail": "invalid demo signature"})
        if request.method != "GET":
            return JSONResponse(status_code=405, content={"detail": "read-only mock API"})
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
        start = int(cursor or "0")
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
        start = int(cursor or "0")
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
