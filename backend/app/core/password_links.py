"""Short-lived, single-use setup and reset links. Only digests go to the database."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

SETUP_TTL = timedelta(hours=24)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_setup_token(*, now: datetime | None = None) -> str:
    # Binding the issue time into the digest avoids a new expiry column.
    issued = int((now or datetime.now(UTC)).timestamp())
    return f"{issued}.{secrets.token_urlsafe(48)}"


def setup_token_is_current(token: str, *, now: datetime | None = None) -> bool:
    if not re.fullmatch(r"[0-9]{10}\.[A-Za-z0-9_-]{64}", token):
        return False
    age = (now or datetime.now(UTC)).timestamp() - int(token[:10])
    return 0 <= age < SETUP_TTL.total_seconds()
