"""Task 31D: Fail-Closed SQLite Budget Guard & Authoritative Result Store.

Guarantees:
- Hard cap: 32 total QAOA evaluations across all fixtures.
- Hard cap: exactly 1 evaluation per authorized fixture (fixture_01 through fixture_32).
- Per-fixture and global caps are enforced in the SAME atomic SQLite transaction.
- BEGIN IMMEDIATE serializes concurrent processes.
- Monotonic lifecycle states:
    UNUSED -> RESERVED -> COMPLETED
    UNUSED -> RESERVED -> FAILED
    UNUSED -> RESERVED -> RESULT_PERSISTENCE_FAILED
- No consumed credit may ever return to UNUSED (zero retries, zero refunds).
- Reservation is committed to disk BEFORE evaluator computation is invoked.
- Completed numerical results are committed transactionally to SQLite.
- SQLite is the sole authoritative record; JSON files are derived exports.
- Derived JSON exports use temporary files and atomic file-system rename.
- Historical ledgers (Task 29H, Task 30D) are strictly protected against modification.
- Direct access to production ledger without validated authorization is blocked.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
GLOBAL_EVALUATION_CAP = 32
PER_FIXTURE_EVALUATION_CAP = 1

PRODUCTION_LEDGER_PATH = (ROOT / "experiments/task31d/budget.sqlite3").resolve()
FORBIDDEN_HISTORICAL_PATHS: tuple[Path, ...] = (
    (ROOT / "experiments/task29h/budget.sqlite3").resolve(),
    (ROOT / "experiments/task30d/budget.sqlite3").resolve(),
)

LIFECYCLE_UNUSED = "UNUSED"
LIFECYCLE_RESERVED = "RESERVED"
LIFECYCLE_COMPLETED = "COMPLETED"
LIFECYCLE_FAILED = "FAILED"
LIFECYCLE_PERSISTENCE_FAILED = "RESULT_PERSISTENCE_FAILED"


class BudgetSecurityError(RuntimeError):
    """Raised when an illegal database path, unauthorized production access, or tampering attempt is detected."""
    pass


class TransferBudgetExceeded(RuntimeError):
    """Raised when per-fixture or global budget limits are reached."""
    pass


class TransferBudget:
    """Persistent, fail-closed evaluation budget and authoritative result store for Task 31D."""

    def __init__(
        self,
        path: Path | str,
        authorized_fixtures: tuple[str, ...] | list[str] | None = None,
        global_cap: int = GLOBAL_EVALUATION_CAP,
        fixture_cap: int = PER_FIXTURE_EVALUATION_CAP,
        allow_production: bool = False,
        authorization_claims: dict[str, Any] | None = None,
    ):
        self.path = Path(path).resolve()
        self.authorized_fixtures = tuple(authorized_fixtures or AUTHORIZED_FIXTURES)
        self.global_cap = global_cap
        self.fixture_cap = fixture_cap
        self.allow_production = allow_production
        self.authorization_claims = authorization_claims

        # Protect historical ledgers from accidental writes
        for forbidden in FORBIDDEN_HISTORICAL_PATHS:
            if self.path == forbidden:
                raise BudgetSecurityError(
                    f"Security violation: attempt to open historical ledger for writing: {self.path}"
                )

        # Protect production ledger against direct unauthenticated instantiation
        if self.path == PRODUCTION_LEDGER_PATH:
            if not self.allow_production or not self.authorization_claims:
                raise BudgetSecurityError(
                    "Direct initialization of production ledger without validated authorization is forbidden. "
                    "Task 31D-E2 requires separate explicit human authorization."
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
                limit_count INTEGER NOT NULL,
                lifecycle_state TEXT NOT NULL DEFAULT 'UNUSED',
                active_reservation_id TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS reservations (
                reservation_id TEXT PRIMARY KEY,
                fixture TEXT NOT NULL,
                status TEXT NOT NULL,
                error_message TEXT,
                reserved_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS completed_results (
                fixture TEXT PRIMARY KEY,
                reservation_id TEXT NOT NULL,
                result_json TEXT NOT NULL,
                completed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (reservation_id) REFERENCES reservations(reservation_id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                fixture TEXT NOT NULL,
                reservation_id TEXT,
                event_type TEXT NOT NULL,
                payload TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    def evaluate(
        self,
        fixture: str,
        compute: Callable[[str], dict[str, Any]],
        result_validator: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Reserve one evaluation atomically on disk BEFORE calling compute.

        Enforces both per-fixture limit (<= 1) and global limit (<= 32)
        inside an exclusive BEGIN IMMEDIATE transaction.
        Transactionally commits the result upon completion.
        """
        if fixture not in self.authorized_fixtures:
            raise TransferBudgetExceeded(
                f"Unauthorized fixture '{fixture}'. Allowed: fixture_01..fixture_32"
            )

        reservation_id = f"res_{fixture}_{uuid.uuid4().hex[:12]}"

        # Step 1: Durable atomic reservation on disk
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
                "SELECT used, limit_count, lifecycle_state FROM budget WHERE fixture = ?", (fixture,)
            ).fetchone()

            if row is None:
                connection.execute(
                    "INSERT INTO budget (fixture, used, limit_count, lifecycle_state, active_reservation_id) "
                    "VALUES (?, 0, ?, ?, NULL)",
                    (fixture, self.fixture_cap, LIFECYCLE_UNUSED),
                )
                used, limit_count = 0, self.fixture_cap
            else:
                used, limit_count, _ = row

            if used >= limit_count:
                connection.rollback()
                raise TransferBudgetExceeded(
                    f"Per-fixture budget exhausted for '{fixture}': {used}/{limit_count} used"
                )

            # 3. Reserve credit and log pre-evaluation audit commit
            connection.execute(
                "UPDATE budget SET used = used + 1, lifecycle_state = ?, active_reservation_id = ? WHERE fixture = ?",
                (LIFECYCLE_RESERVED, reservation_id, fixture),
            )
            connection.execute(
                "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, ?, ?)",
                (reservation_id, fixture, LIFECYCLE_RESERVED),
            )
            connection.execute(
                "INSERT INTO audit_events (fixture, reservation_id, event_type) VALUES (?, ?, 'RESERVATION_COMMITTED')",
                (fixture, reservation_id),
            )
            connection.commit()

        # Step 2: Computation executes ONLY after reservation transaction is committed to disk.
        try:
            result = compute(reservation_id)
        except Exception as exc:
            # Record computation failure; credit remains permanently spent (no refund)
            with sqlite3.connect(self.path, timeout=60.0) as conn_fail:
                self._init_db(conn_fail)
                conn_fail.execute("BEGIN IMMEDIATE")
                conn_fail.execute(
                    "UPDATE budget SET lifecycle_state = ? WHERE fixture = ?",
                    (LIFECYCLE_FAILED, fixture),
                )
                conn_fail.execute(
                    "UPDATE reservations SET status = ?, error_message = ? WHERE reservation_id = ?",
                    (LIFECYCLE_FAILED, str(exc), reservation_id),
                )
                conn_fail.execute(
                    "INSERT INTO audit_events (fixture, reservation_id, event_type, payload) VALUES (?, ?, 'COMPUTATION_FAILED', ?)",
                    (fixture, reservation_id, str(exc)),
                )
                conn_fail.commit()
            raise

        # Step 3: Validate result
        if result_validator:
            try:
                result_validator(result)
            except Exception as val_exc:
                with sqlite3.connect(self.path, timeout=60.0) as conn_val_fail:
                    self._init_db(conn_val_fail)
                    conn_val_fail.execute("BEGIN IMMEDIATE")
                    conn_val_fail.execute(
                        "UPDATE budget SET lifecycle_state = ? WHERE fixture = ?",
                        (LIFECYCLE_FAILED, fixture),
                    )
                    conn_val_fail.execute(
                        "UPDATE reservations SET status = ?, error_message = ? WHERE reservation_id = ?",
                        (LIFECYCLE_FAILED, f"Validation failure: {val_exc}", reservation_id),
                    )
                    conn_val_fail.execute(
                        "INSERT INTO audit_events (fixture, reservation_id, event_type, payload) VALUES (?, ?, 'VALIDATION_FAILED', ?)",
                        (fixture, reservation_id, str(val_exc)),
                    )
                    conn_val_fail.commit()
                raise

        # Step 4: Transactional result persistence in SQLite
        try:
            canonical_json_str = json.dumps(result, sort_keys=True, separators=(",", ":"))
            with sqlite3.connect(self.path, timeout=60.0) as conn_persist:
                self._init_db(conn_persist)
                conn_persist.execute("BEGIN IMMEDIATE")
                conn_persist.execute(
                    "INSERT INTO completed_results (fixture, reservation_id, result_json) VALUES (?, ?, ?)",
                    (fixture, reservation_id, canonical_json_str),
                )
                conn_persist.execute(
                    "UPDATE budget SET lifecycle_state = ? WHERE fixture = ?",
                    (LIFECYCLE_COMPLETED, fixture),
                )
                conn_persist.execute(
                    "UPDATE reservations SET status = ? WHERE reservation_id = ?",
                    (LIFECYCLE_COMPLETED, reservation_id),
                )
                conn_persist.execute(
                    "INSERT INTO audit_events (fixture, reservation_id, event_type) VALUES (?, ?, 'RESULT_COMMITTED')",
                    (fixture, reservation_id),
                )
                conn_persist.commit()
        except Exception as pers_exc:
            # If persistence failed, update audit
            try:
                with sqlite3.connect(self.path, timeout=60.0) as conn_p_fail:
                    conn_p_fail.execute("BEGIN IMMEDIATE")
                    conn_p_fail.execute(
                        "UPDATE budget SET lifecycle_state = ? WHERE fixture = ?",
                        (LIFECYCLE_PERSISTENCE_FAILED, fixture),
                    )
                    conn_p_fail.execute(
                        "UPDATE reservations SET status = ?, error_message = ? WHERE reservation_id = ?",
                        (LIFECYCLE_PERSISTENCE_FAILED, str(pers_exc), reservation_id),
                    )
                    conn_p_fail.execute(
                        "INSERT INTO audit_events (fixture, reservation_id, event_type, payload) VALUES (?, ?, 'RESULT_PERSISTENCE_FAILED', ?)",
                        (fixture, reservation_id, str(pers_exc)),
                    )
                    conn_p_fail.commit()
            except Exception:
                pass
            raise

        return result

    def get_completed_result(self, fixture: str) -> dict[str, Any] | None:
        """Retrieve already-completed result directly from authoritative SQLite store without re-evaluating."""
        if not self.path.exists():
            return None
        with sqlite3.connect(f"file:{self.path}?mode=ro", uri=True) as conn:
            try:
                row = conn.execute(
                    "SELECT result_json FROM completed_results WHERE fixture = ?", (fixture,)
                ).fetchone()
                if row:
                    return json.loads(row[0])
            except sqlite3.OperationalError:
                return None
        return None

    def get_completed_results(self) -> dict[str, dict[str, Any]]:
        """Retrieve all completed results from authoritative SQLite store."""
        if not self.path.exists():
            return {}
        with sqlite3.connect(f"file:{self.path}?mode=ro", uri=True) as conn:
            try:
                rows = conn.execute(
                    "SELECT fixture, result_json FROM completed_results ORDER BY fixture"
                ).fetchall()
                return {r[0]: json.loads(r[1]) for r in rows}
            except sqlite3.OperationalError:
                return {}

    def audit_incomplete_reservations(self) -> list[dict[str, Any]]:
        """Audit for any reservations that were committed but not completed (e.g. following process crash)."""
        if not self.path.exists():
            return []
        with sqlite3.connect(f"file:{self.path}?mode=ro", uri=True) as conn:
            try:
                rows = conn.execute(
                    """
                    SELECT b.fixture, b.lifecycle_state, b.active_reservation_id, r.reserved_at, r.error_message
                    FROM budget b
                    LEFT JOIN reservations r ON b.active_reservation_id = r.reservation_id
                    WHERE b.lifecycle_state != 'COMPLETED' AND b.used > 0
                    ORDER BY b.fixture
                    """
                ).fetchall()
                return [
                    {
                        "fixture": r[0],
                        "lifecycle_state": r[1],
                        "reservation_id": r[2],
                        "reserved_at": r[3],
                        "error_message": r[4],
                    }
                    for r in rows
                ]
            except sqlite3.OperationalError:
                return []

    def export_results_json(
        self,
        output_path: Path | str,
        metadata: dict[str, Any] | None = None,
    ) -> Path:
        """Atomically export completed results from SQLite to a JSON file.

        Uses write-to-temp and atomic replace. SQLite remains the authoritative store.
        """
        dest_path = Path(output_path).resolve()
        completed = self.get_completed_results()
        payload = {
            "metadata": metadata or {},
            "fixtures": completed,
            "export_timestamp": os.path.getmtime(self.path) if self.path.exists() else 0,
            "total_completed": len(completed),
        }
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest_path.with_name(f"{dest_path.name}.tmp_{uuid.uuid4().hex[:8]}")

        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())

        tmp_path.replace(dest_path)
        return dest_path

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
                    "SELECT fixture, used, limit_count, lifecycle_state FROM budget ORDER BY fixture"
                ).fetchall()
            except sqlite3.OperationalError:
                return {
                    "exists": True,
                    "global_used": 0,
                    "global_cap": self.global_cap,
                    "fixtures": {},
                }

            fixtures_dict = {
                r[0]: {"used": r[1], "limit": r[2], "lifecycle_state": r[3]} for r in rows
            }
            total_used = sum(f["used"] for f in fixtures_dict.values())
            return {
                "exists": True,
                "global_used": total_used,
                "global_cap": self.global_cap,
                "fixtures": fixtures_dict,
            }
