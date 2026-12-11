import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

os.environ["ADMIN_KEY"] = "test-admin-key"  # set before main loads .env (which never overrides)
os.environ["STORE"] = "memory"

from fastapi.testclient import TestClient  # noqa: E402

import clock  # noqa: E402
from main import app  # noqa: E402
from store import get_store  # noqa: E402

ADMIN_HEADERS = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def store():
    s = get_store()
    s.reset()
    return s


@pytest.fixture
def client(store):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def frozen_clock(monkeypatch):
    """Controllable clock: frozen_clock.advance(seconds)."""
    class Frozen:
        t = datetime(2026, 12, 12, 5, 0, tzinfo=timezone.utc)

        def advance(self, seconds):
            self.t += timedelta(seconds=seconds)

    f = Frozen()
    monkeypatch.setattr(clock, "now", lambda: f.t)
    return f


def order_body(**overrides):
    body = {
        "session_id": "s-test",
        "actor_id": "rep_arjun",
        "retailer_id": "R001",
        "lines": [{"sku": "P-OATS-1KG", "cartons": 10}],
        "discount_pct": 2,
        "allow_backorder": False,
    }
    body.update(overrides)
    return body
