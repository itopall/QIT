"""Persistent, fail-closed transfer evaluation budget for Task 29H."""

from __future__ import annotations

import sqlite3
from pathlib import Path


class TransferBudgetExceeded(RuntimeError):
    pass


class TransferBudget:
    def __init__(self, path: Path, fixture_limits: dict[str, int] | None = None):
        self.path = path
        self.fixture_limits = fixture_limits or {"heldout_alpha": 1, "heldout_beta": 1}

    def evaluate(self, fixture: str, compute):
        """Reserve one evaluation durably for `fixture` before calling compute.

        A failed compute still consumes its reservation. SQLite's write lock keeps
        concurrent processes from admitting evaluations against the same count.
        """
        limit = self.fixture_limits.get(fixture)
        if limit is None:
            raise ValueError(f"Unknown fixture '{fixture}'")
        with sqlite3.connect(self.path) as connection:
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS budget "
                "(fixture TEXT PRIMARY KEY, used INTEGER NOT NULL, limit_count INTEGER NOT NULL)"
            )
            row = connection.execute(
                "SELECT used, limit_count FROM budget WHERE fixture = ?", (fixture,)
            ).fetchone()
            if row is None:
                row = (0, limit)
                connection.execute("INSERT INTO budget VALUES (?, 0, ?)", (fixture, limit))
            if row[1] != limit:
                raise ValueError(f"Budget limit in ledger ({row[1]}) differs from current limit ({limit})")
            if row[0] >= limit:
                raise TransferBudgetExceeded(
                    f"Transfer budget exhausted for {fixture}: {row[0]}/{limit} evaluations"
                )
            connection.execute("UPDATE budget SET used = used + 1 WHERE fixture = ?", (fixture,))
            connection.commit()
        return compute()

    def state(self) -> dict[str, dict[str, int]]:
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS budget "
                "(fixture TEXT PRIMARY KEY, used INTEGER NOT NULL, limit_count INTEGER NOT NULL)"
            )
            rows = connection.execute("SELECT fixture, used, limit_count FROM budget").fetchall()
            return {r[0]: {"used": r[1], "limit": r[2]} for r in rows}
