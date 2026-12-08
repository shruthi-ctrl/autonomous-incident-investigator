"""Persistence behind one tiny interface. InMemoryStore for tests/dev; MongoStore for real use (pymongo)."""
from __future__ import annotations
import copy
from typing import Protocol

COLLECTIONS = ("repositories", "investigations", "agent_runs", "evidence", "patches",
               "validations", "reports", "chat_sessions")


class Store(Protocol):
    def put(self, coll: str, doc_id: str, doc: dict) -> None: ...
    def get(self, coll: str, doc_id: str) -> dict | None: ...
    def list(self, coll: str, **filters) -> list[dict]: ...
    def delete(self, coll: str, doc_id: str) -> bool: ...


class InMemoryStore:
    def __init__(self):
        self._d: dict[str, dict[str, dict]] = {c: {} for c in COLLECTIONS}

    def put(self, coll, doc_id, doc):
        self._d[coll][doc_id] = copy.deepcopy({**doc, "_id": doc_id})

    def get(self, coll, doc_id):
        d = self._d[coll].get(doc_id)
        return copy.deepcopy(d) if d else None

    def list(self, coll, **filters):
        return [copy.deepcopy(d) for d in self._d[coll].values() if all(d.get(k) == v for k, v in filters.items())]

    def delete(self, coll, doc_id):
        return self._d[coll].pop(doc_id, None) is not None


class MongoStore:
    def __init__(self, uri: str, db: str):
        from pymongo import MongoClient
        self._db = MongoClient(uri, serverSelectionTimeoutMS=3000)[db]

    def put(self, coll, doc_id, doc):
        self._db[coll].replace_one({"_id": doc_id}, {**doc, "_id": doc_id}, upsert=True)

    def get(self, coll, doc_id):
        return self._db[coll].find_one({"_id": doc_id})

    def list(self, coll, **filters):
        return list(self._db[coll].find(filters).sort("_id", -1))

    def delete(self, coll, doc_id):
        return self._db[coll].delete_one({"_id": doc_id}).deleted_count > 0
