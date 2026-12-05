"""Shared database-backed throttling for password recovery endpoints."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.core.config import settings

WINDOW = timedelta(hours=1)
REQUEST_LIMIT = 3
COMPLETE_LIMIT = 10


def _digest(scope: str, value: str) -> str:
    material = f"password-reset:{scope}:{(value or 'unknown').strip().lower()}".encode()
    return hmac.new(settings.jwt_secret.encode(), material, hashlib.sha256).hexdigest()


def request_keys(email: str, ip_address: str) -> tuple[str, str]:
    return _digest("email", email), _digest("request-ip", ip_address)


def completion_key(ip_address: str) -> str:
    return _digest("complete-ip", ip_address)


def record_attempts(db, key_hashes: list[str], limit: int, now=None) -> bool:
    now = now or datetime.now(timezone.utc)
    # Opportunistically bound retention of global, pseudonymous throttle rows.
    db.execute(text("""
      DELETE FROM password_reset_attempts
      WHERE updated_at < :now - interval '2 days'
    """), {"now": now})
    limited = False
    for key_hash in set(key_hashes):
        row = db.execute(text("""
          INSERT INTO password_reset_attempts
            (key_hash,attempts,window_started_at,locked_until,updated_at)
          VALUES (:key,1,:now,NULL,:now)
          ON CONFLICT(key_hash) DO UPDATE SET
            attempts=CASE
              WHEN password_reset_attempts.window_started_at + interval '1 hour' <= :now
              THEN 1 ELSE password_reset_attempts.attempts + 1 END,
            window_started_at=CASE
              WHEN password_reset_attempts.window_started_at + interval '1 hour' <= :now
              THEN :now ELSE password_reset_attempts.window_started_at END,
            locked_until=CASE
              WHEN password_reset_attempts.locked_until > :now
              THEN password_reset_attempts.locked_until
              WHEN (CASE
                WHEN password_reset_attempts.window_started_at + interval '1 hour' <= :now
                THEN 1 ELSE password_reset_attempts.attempts + 1 END) > :limit
              THEN :now + interval '1 hour'
              ELSE NULL END,
            updated_at=:now
        """).returning(text("attempts"), text("locked_until")), {"key": key_hash, "now": now, "limit": limit}).mappings().first()
        if row and (row["attempts"] > limit or (row["locked_until"] and row["locked_until"] > now)):
            limited = True
    return limited
