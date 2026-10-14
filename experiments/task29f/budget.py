"""Persistent, fail-closed grid evaluation budget for Task 29F."""

import sqlite3
from pathlib import Path


class GridBudgetExceeded(RuntimeError):
    pass


class GridBudget:
    def __init__(self, path: Path, limit: int, historical_evaluations: int):
        if limit < 0 or historical_evaluations < 0:
            raise ValueError("Budget counts must be nonnegative")
        self.path = path
        self.limit = limit
        self.historical_evaluations = historical_evaluations

    def evaluate(self, compute):
        """Reserve one evaluation durably before calling compute.

        A failed compute still consumes its reservation. SQLite's write lock keeps
        concurrent processes from admitting points against the same count.
        """
        with sqlite3.connect(self.path) as connection:
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS budget "
                "(id INTEGER PRIMARY KEY CHECK (id = 1), used INTEGER NOT NULL, "
                "limit_count INTEGER NOT NULL, historical INTEGER NOT NULL)"
            )
            row = connection.execute(
                "SELECT used, limit_count, historical FROM budget WHERE id = 1"
            ).fetchone()
            if row is None:
                row = (self.historical_evaluations, self.limit,
                       self.historical_evaluations)
                connection.execute("INSERT INTO budget VALUES (1, ?, ?, ?)", row)
            if row[1:] != (self.limit, self.historical_evaluations):
                raise ValueError("Budget ledger parameters differ from this run")
            if row[0] >= self.limit:
                raise GridBudgetExceeded(
                    f"Grid budget exhausted: {row[0]}/{self.limit} evaluations"
                )
            connection.execute("UPDATE budget SET used = used + 1 WHERE id = 1")
            connection.commit()
        return compute()
