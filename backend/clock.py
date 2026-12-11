"""Single source of time for the backend, so tests can freeze it (monkeypatch clock.now)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def now() -> datetime:
    """Current time, timezone-aware UTC."""
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat()


def today_ist() -> date:
    return now().astimezone(IST).date()


def parse_ts(value: str) -> datetime:
    """Parse an ISO 8601 timestamp; naive values are treated as UTC."""
    dt = datetime.fromisoformat(value.strip().replace(" ", "+"))  # '+' often arrives as ' ' in query strings
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
