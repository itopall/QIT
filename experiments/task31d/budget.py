"""Task 31D: Fail-Closed Evaluation Budget Guard.

Guarantees:
- Hard cap: 32 total QAOA evaluations across all fixtures.
- Hard cap: exactly 1 evaluation per authorized fixture (fixture_01 through fixture_32).
- Per-fixture and global caps are enforced in the SAME atomic SQLite transaction.
- BEGIN IMMEDIATE serializes concurrent processes.
- Reservation is committed to disk BEFORE evaluator computation is invoked.
- Any crash, error, or interruption consumes the reservation (zero retries, zero refunds).
- Historical ledgers (Task 29H, Task 30D) are strictly protected against modification.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
GLOBAL_EVALUATION_CAP = 32
PER_FIXTURE_EVALUATION_CAP = 1

FORBIDDEN_HISTORICAL_PATHS: tuple[Path, ...] = (
    (ROOT / "experiments/task29h/budget.sqlite3").resolve(),
    (ROOT / "experiments/task30d/budget.sqlite3").resolve(),
)


class BudgetSecurityError(RuntimeError):
    """Raised when an illegal database path or tampering attempt is detected."""
    pass


class TransferBudgetExceeded(RuntimeError):
    """Raised when per-fixture or global budget limits are reached."""
    pass


class TransferBudget:
    """Persistent, fail-closed evaluation budget for Task 31D."""

    def __init__(
        self,
        path: Path | str,
        authorized_fixtures: tuple[str, ...] | list[str] | None = None,
        global_cap: int = GLOBAL_EVALUATION_CAP,
        fixture_cap: int = PER_FIXTURE_EVALUATION_CAP,
    ):
        self.path = Path(path).resolve()
        self.authorized_fixtures = tuple(authorized_fixtures or AUTHORIZED_FIXTURES)
        self.global_cap = global_cap
        self.fixture_cap = fixture_cap

        # Protect historical ledgers from accidental writes
        for forbidden in FORBIDDEN_HISTORICAL_PATHS:
            if self.path == forbidden:
                raise BudgetSecurityError(
                    f"Security violation: attempt to open historical ledger for writing: {self.path}"
                )

    def _init_db(self, connection: sqlite3.Connection) -> None:
        """Initialize ledger tables and schema inside the current transaction."""
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS budget (
                fixture TEXT PRIMARY KEY,
                used INTEGER NOT NULL,
                limit_count INTEGER NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                fixture TEXT NOT NULL,
                event_type TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    def evaluate(self, fixture: str, compute: Callable[[], Any]) -> Any:
        """Reserve one evaluation atomically on disk BEFORE calling compute.

        Enforces both per-fixture limit (<= 1) and global limit (<= 32)
        inside an exclusive BEGIN IMMEDIATE transaction.
        """
        if fixture not in self.authorized_fixtures:
            raise TransferBudgetExceeded(
                f"Unauthorized fixture '{fixture}'. Allowed: fixture_01..fixture_32"
            )

        with sqlite3.connect(self.path, timeout=60.0) as connection:
            self._init_db(connection)
            connection.execute("BEGIN IMMEDIATE")

            # 1. Enforce global reservation cap atomically
            global_row = connection.execute(
                "SELECT COALESCE(SUM(used), 0) FROM budget"
            ).fetchone()
            current_global_used = global_row[0] if global_row else 0
            if current_global_used >= self.global_cap:
                connection.rollback()
                raise TransferBudgetExceeded(
                    f"Global budget exhausted: {current_global_used}/{self.global_cap} total evaluations used"
                )

            # 2. Enforce per-fixture reservation cap atomically
            row = connection.execute(
                "SELECT used, limit_count FROM budget WHERE fixture = ?", (fixture,)
            ).fetchone()

            if row is None:
                # First time seeing this fixture
                connection.execute(
                    "INSERT INTO budget (fixture, used, limit_count) VALUES (?, 0, ?)",
                    (fixture, self.fixture_cap),
                )
                used, limit_count = 0, self.fixture_cap
            else:
                used, limit_count = row[0], row[1]

            if used >= limit_count:
                connection.rollback()
                raise TransferBudgetExceeded(
                    f"Per-fixture budget exhausted for '{fixture}': {used}/{limit_count} used"
                )

            # 3. Reserve credit and log pre-evaluation audit commit
            connection.execute(
                "UPDATE budget SET used = used + 1 WHERE fixture = ?", (fixture,)
            )
            connection.execute(
                "INSERT INTO audit_events (fixture, event_type) VALUES (?, 'RESERVATION_COMMITTED')",
                (fixture,),
            )
            connection.commit()

        # 4. Computation runs ONLY after transaction is committed to persistent storage.
        # If compute() crashes or raises, the reservation remains permanently spent in the database.
        return compute()

    def state(self) -> dict[str, Any]:
        """Return full state of the budget ledger."""
        if not self.path.exists():
            return {
                "exists": False,
                "global_used": 0,
                "global_cap": self.global_cap,
                "fixtures": {},
            }

        with sqlite3.connect(f"file:{self.path}?mode=ro", uri=True) as connection:
            try:
                rows = connection.execute(
                    "SELECT fixture, used, limit_count FROM budget ORDER BY fixture"
                ).fetchall()
            except sqlite3.OperationalError:
                return {
                    "exists": True,
                    "global_used": 0,
                    "global_cap": self.global_cap,
                    "fixtures": {},
                }

            fixtures_dict = {
                r[0]: {"used": r[1], "limit": r[2]} for r in rows
            }
            total_used = sum(f["used"] for f in fixtures_dict.values())
            return {
                "exists": True,
                "global_used": total_used,
                "global_cap": self.global_cap,
                "fixtures": fixtures_dict,
            }
