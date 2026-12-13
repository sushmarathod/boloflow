"""Storage layer. MVP: in-memory only (STORE=memory), loaded from data/seed/*.json.

The Store interface (get / list / put / update) is what a FirestoreStore would
implement later; it is not part of the MVP.
"""

from __future__ import annotations

import copy
import json
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

DEFAULT_SEED_DIR = Path(__file__).resolve().parent.parent / "data" / "seed"

# seed file name -> id field of each record
SEED_COLLECTIONS = {
    "retailers": "retailer_id",
    "products": "sku",
    "inventory": "sku",
    "ledger": "retailer_id",
    "people": "person_id",
}

ID_PREFIXES = {
    "orders": "SO",
    "new_products": "P-NEW",
    "visits": "V",
    "approvals": "AP",
    "ledger_entries": "LE",
    "audit_log": "AU",
    "metric_events": "ME",
}


class Store(ABC):
    @abstractmethod
    def get(self, collection: str, id: str) -> dict | None: ...

    @abstractmethod
    def list(self, collection: str, **filters: Any) -> list[dict]: ...

    @abstractmethod
    def put(self, collection: str, id: str, doc: dict) -> dict: ...

    @abstractmethod
    def update(self, collection: str, id: str, fields: dict) -> dict: ...

    @abstractmethod
    def new_id(self, collection: str) -> str: ...

    @abstractmethod
    def reset(self) -> None: ...

    @property
    @abstractmethod
    def policies(self) -> dict: ...


class MemoryStore(Store):
    """Dict-backed store. Not thread-safe: the app uses async endpoints on one event loop."""

    def __init__(self, seed_dir: Path):
        self.seed_dir = Path(seed_dir)
        self.reset()

    def reset(self) -> None:
        self._data: dict[str, dict[str, dict]] = {}
        self._counters: dict[str, int] = {}
        for name, key in SEED_COLLECTIONS.items():
            records = json.loads((self.seed_dir / f"{name}.json").read_text(encoding="utf-8"))
            self._data[name] = {r[key]: r for r in records}
        self._policies = json.loads((self.seed_dir / "policies.json").read_text(encoding="utf-8"))

    @property
    def policies(self) -> dict:
        return copy.deepcopy(self._policies)

    def get(self, collection: str, id: str) -> dict | None:
        doc = self._data.get(collection, {}).get(id)
        return copy.deepcopy(doc) if doc is not None else None

    def list(self, collection: str, **filters: Any) -> list[dict]:
        docs = self._data.get(collection, {}).values()
        return [copy.deepcopy(d) for d in docs
                if all(d.get(k) == v for k, v in filters.items() if v is not None)]

    def put(self, collection: str, id: str, doc: dict) -> dict:
        self._data.setdefault(collection, {})[id] = copy.deepcopy(doc)
        return copy.deepcopy(doc)

    def update(self, collection: str, id: str, fields: dict) -> dict:
        doc = self._data[collection][id]
        doc.update(copy.deepcopy(fields))
        return copy.deepcopy(doc)

    def new_id(self, collection: str) -> str:
        n = self._counters.get(collection, 1000) + 1
        self._counters[collection] = n
        return f"{ID_PREFIXES.get(collection, collection[:2].upper())}-{n}"


_store: Store | None = None


def get_store() -> Store:
    global _store
    if _store is None:
        kind = os.getenv("STORE", "memory").lower()
        if kind != "memory":
            # TODO(post-MVP): FirestoreStore with the same interface.
            raise RuntimeError(f"STORE={kind!r} is not supported in the MVP; use STORE=memory")
        _store = MemoryStore(Path(os.getenv("SEED_DIR", DEFAULT_SEED_DIR)))
    return _store
