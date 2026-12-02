"""Database-backed login throttling shared across API replicas."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from app.core.config import settings

WINDOW = timedelta(minutes=15)
LOCKOUT = timedelta(minutes=15)
MAX_FAILURES = 5

def _key(scope: str, value: str) -> str:
    material = f"{scope}:{value.strip().lower()}".encode()
    return hmac.new(settings.jwt_secret.encode(), material, hashlib.sha256).hexdigest()

def _keys(email: str, ip_address: str) -> tuple[str, str]:
    return _key("email", email), _key("ip", ip_address or "unknown")

def is_login_limited(db, email: str, ip_address: str, now=None) -> bool:
    now = now or datetime.now(timezone.utc)
    keys = _keys(email, ip_address)
    rows = db.execute(text("""SELECT key_hash,failures,window_started_at,locked_until
      FROM auth_login_attempts WHERE key_hash IN (:email_key,:ip_key)"""),
      {"email_key": keys[0], "ip_key": keys[1]}).mappings().all()
    for row in rows:
        if row["locked_until"] and row["locked_until"] > now:
            return True
        if row["window_started_at"] + WINDOW > now and row["failures"] >= MAX_FAILURES:
            return True
    return False

def record_login_failure(db, email: str, ip_address: str, now=None) -> None:
    now = now or datetime.now(timezone.utc)
    for key in _keys(email, ip_address):
        db.execute(text("""INSERT INTO auth_login_attempts(key_hash,failures,window_started_at,locked_until,updated_at)
          VALUES (:key,1,:now,NULL,:now)
          ON CONFLICT(key_hash) DO UPDATE SET
            failures=CASE WHEN auth_login_attempts.window_started_at + interval '15 minutes' <= :now
              THEN 1 ELSE auth_login_attempts.failures + 1 END,
            window_started_at=CASE WHEN auth_login_attempts.window_started_at + interval '15 minutes' <= :now
              THEN :now ELSE auth_login_attempts.window_started_at END,
            locked_until=CASE WHEN
              (CASE WHEN auth_login_attempts.window_started_at + interval '15 minutes' <= :now
                THEN 1 ELSE auth_login_attempts.failures + 1 END) >= :max_failures
              THEN :now + interval '15 minutes' ELSE NULL END,
            updated_at=:now"""),
          {"key": key, "now": now, "max_failures": MAX_FAILURES})

def clear_login_failures(db, email: str, ip_address: str) -> None:
    keys = _keys(email, ip_address)
    db.execute(text("DELETE FROM auth_login_attempts WHERE key_hash IN (:email_key,:ip_key)"),
               {"email_key": keys[0], "ip_key": keys[1]})
