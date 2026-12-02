from __future__ import annotations

import email.utils
from datetime import UTC, datetime

MAX_RETRY_AFTER_SECONDS = 60.0


def retry_after_seconds(
    value: str | None,
    *,
    default: float,
    maximum: float = MAX_RETRY_AFTER_SECONDS,
) -> float:
    """Return a bounded delay from a Retry-After header.

    Accepts both delta-seconds and HTTP-date forms. A missing or malformed
    header falls back to ``default`` so callers can still back off. The cap
    stops a hostile or mistaken server from stalling a request indefinitely.
    """
    if not value:
        return default
    text = value.strip()
    if not text:
        return default
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return default
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        seconds = (when - datetime.now(UTC)).total_seconds()
    return max(0.0, min(seconds, maximum))


def backoff_seconds(attempt: int, *, base: float = 1.0, maximum: float = 30.0) -> float:
    """Exponential backoff for a zero-based attempt number."""
    return min(maximum, base * (2 ** max(0, attempt)))
