"""
fake_supabase.py — Tiny in-memory stand-in for the Supabase client, for tests.

Supports only the query-builder calls db/queries.py uses: select / insert /
update / delete / upsert with eq, in_, or_ ("a.is.null,a.in.(x,y)"), not_.is_,
gte / lte / gt / lt, ilike (exact, case-insensitive), order, limit, single.
Embedded selects ("*, users(...)") are ignored — rows come back as stored.
"""

from __future__ import annotations

import re
import uuid


class _Result:
    def __init__(self, data):
        self.data = data


class _Not:
    def __init__(self, query):
        self.query = query

    def is_(self, col, _value):  # only "is not null" is used
        self.query.filters.append(lambda r: r.get(col) is not None)
        return self.query


def _or_filter(expr: str):
    """Parse "user_id.is.null,user_id.in.(a,b)" into a predicate."""
    parts = re.findall(r"(\w+)\.(is|in|eq)\.(\([^)]*\)|[^,]+)", expr)

    def pred(row):
        for col, op, value in parts:
            if op == "is" and value == "null" and row.get(col) is None:
                return True
            if op == "in" and row.get(col) in value.strip("()").split(","):
                return True
            if op == "eq" and str(row.get(col)) == value:
                return True
        return False
    return pred


class _Query:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.filters, self.op, self.payload, self.single_row = [], "select", None, False
        self.upsert_conflict, self.ignore_dupes = None, False

    # builders
    def select(self, *_a, **_k): self.op = "select"; return self
    def insert(self, payload): self.op, self.payload = "insert", payload; return self
    def update(self, payload): self.op, self.payload = "update", payload; return self
    def delete(self): self.op = "delete"; return self

    def upsert(self, payload, on_conflict="", ignore_duplicates=False, **_k):
        self.op, self.payload = "upsert", payload
        self.upsert_conflict, self.ignore_dupes = on_conflict.split(","), ignore_duplicates
        return self

    def eq(self, col, val): self.filters.append(lambda r: r.get(col) == val); return self
    def in_(self, col, vals): self.filters.append(lambda r: r.get(col) in list(vals)); return self
    def or_(self, expr): self.filters.append(_or_filter(expr)); return self
    def gte(self, col, v): self.filters.append(lambda r: str(r.get(col)) >= str(v)); return self
    def lte(self, col, v): self.filters.append(lambda r: str(r.get(col)) <= str(v)); return self
    def gt(self, col, v): self.filters.append(lambda r: str(r.get(col)) > str(v)); return self
    def lt(self, col, v): self.filters.append(lambda r: str(r.get(col)) < str(v)); return self
    def ilike(self, col, v): self.filters.append(lambda r: str(r.get(col)).lower() == v.lower()); return self
    def order(self, *_a, **_k): return self
    def limit(self, _n): return self
    def single(self): self.single_row = True; return self

    @property
    def not_(self):
        return _Not(self)

    def execute(self):
        rows = self.db.setdefault(self.table, [])
        match = [r for r in rows if all(f(r) for f in self.filters)]
        payload = self.payload if isinstance(self.payload, list) else [self.payload]
        if self.op == "insert":
            new = [{"id": str(uuid.uuid4()), **p} for p in payload]
            rows.extend(new)
            return _Result(new)
        if self.op == "upsert":
            out = []
            for p in payload:
                existing = next((r for r in rows if all(r.get(c) == p.get(c) for c in self.upsert_conflict)), None)
                if existing and not self.ignore_dupes:
                    existing.update(p)
                elif not existing:
                    existing = {"id": str(uuid.uuid4()), **p}
                    rows.append(existing)
                out.append(existing)
            return _Result(out)
        if self.op == "update":
            for r in match:
                r.update(self.payload)
            return _Result(match)
        if self.op == "delete":
            self.db[self.table] = [r for r in rows if r not in match]
            return _Result(match)
        return _Result((match[0] if match else None) if self.single_row else match)


class FakeSupabase:
    def __init__(self, data: dict | None = None):
        self.db = data or {}

    def table(self, name):
        return _Query(self.db, name)
