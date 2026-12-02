from __future__ import annotations

import email.utils
from datetime import UTC, datetime, timedelta

from app.retry import backoff_seconds, retry_after_seconds


def test_retry_after_seconds_parses_delta_and_http_date():
    assert retry_after_seconds("2", default=5) == 2
    assert retry_after_seconds(None, default=5) == 5
    assert retry_after_seconds("not-a-date", default=5) == 5
    assert retry_after_seconds("9999", default=5) == 60

    future = datetime.now(UTC) + timedelta(seconds=3)
    header = email.utils.format_datetime(future, usegmt=True)
    value = retry_after_seconds(header, default=5)
    assert 1 <= value <= 4


def test_backoff_seconds_doubles_and_caps():
    assert backoff_seconds(0) == 1
    assert backoff_seconds(1) == 2
    assert backoff_seconds(2) == 4
    assert backoff_seconds(10) == 30
