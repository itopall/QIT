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

import hashlib
import json
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Callable

from experiments.task31d.authorization import (
    EXPECTED_EXPERIMENT_ID,
    EXPECTED_SCOPE,
    FROZEN_EVALUATOR_ID,
    ExecutionCapabilityError,
    QuantumExecutionCapability,
    verify_production_ledger_path,
)

ROOT = Path(__file__).resolve().parents[2]
AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
GLOBAL_EVALUATION_CAP = 32
PER_FIXTURE_EVALUATION_CAP = 1

PRODUCTION_LEDGER_PATH = (ROOT / "experiments/task31d/budget.sqlite3").resolve()
FORBIDDEN_HISTORICAL_PATHS: tuple[Path, ...] = (
    (ROOT / "experiments/task29h/budget.sqlite3").resolve(),
    (ROOT / "experiments/task30d/budget.sqlite3").resolve(),
)
PRODUCTION_AUTH_PATH = (ROOT / "experiments/task31d/authorization.json").resolve()
PROTECTED_EXPORT_DIRECTORIES: tuple[Path, ...] = (
    (ROOT / "experiments/task31a").resolve(),
    (ROOT / "fixtures/task31b").resolve(),
    (ROOT / "experiments/task31c").resolve(),
)


def get_sqlite_sidecars(db_path: Path | str) -> set[Path]:
    """Return set of resolved paths for a SQLite database and its journal/WAL/SHM sidecars."""
    p = Path(db_path).resolve()
    return {
        p,
        Path(f"{p}-journal").resolve(),
        Path(f"{p}-wal").resolve(),
        Path(f"{p}-shm").resolve(),
    }


def validate_safe_export_path(
    output_path: Path | str,
    current_ledger_path: Path | str | None = None,
) -> Path:
    """Validate that an export destination does not collide with protected scientific or ledger files.

    Guarantees:
    - Resolves destination path consistently, including symlinks.
    - Rejects destination colliding with current ledger or its sidecars (-journal, -wal, -shm).
    - Rejects destination colliding with canonical production ledger or its sidecars.
    - Rejects destination colliding with production authorization artifact.
    - Rejects destination colliding with historical ledgers (Task 29H, 30D) or their sidecars.
    - Rejects destination inside protected directories:
        experiments/task31a/, fixtures/task31b/, experiments/task31c/
    - Rejects symlink targets resolving into any protected path or directory.
    - Rejects collisions even if the target file does not yet exist.
    - Fails closed by raising BudgetSecurityError before any file or directory write.
    """
    raw_path = Path(output_path)
    resolved = raw_path.resolve()
    abs_path = Path(os.path.abspath(raw_path))

    # Collect all protected single-file targets (ledgers, sidecars, auth artifact)
    protected_files: set[Path] = {
        PRODUCTION_AUTH_PATH,
        *get_sqlite_sidecars(PRODUCTION_LEDGER_PATH),
    }
    if current_ledger_path is not None:
        protected_files.update(get_sqlite_sidecars(current_ledger_path))
    for hist in FORBIDDEN_HISTORICAL_PATHS:
        protected_files.update(get_sqlite_sidecars(hist))

    for candidate in (resolved, abs_path):
        if candidate in protected_files:
            raise BudgetSecurityError(
                f"Security violation: export destination collides with protected artifact or ledger sidecar: {candidate}"
            )
        for prot_dir in PROTECTED_EXPORT_DIRECTORIES:
            try:
                candidate.relative_to(prot_dir)
                raise BudgetSecurityError(
                    f"Security violation: export destination is inside protected directory: {candidate} (protected: {prot_dir})"
                )
            except ValueError:
                pass

    return resolved


LIFECYCLE_UNUSED = "UNUSED"
LIFECYCLE_RESERVED = "RESERVED"
LIFECYCLE_CLAIMED = "CLAIMED"
LIFECYCLE_ADMITTED = "ADMITTED"
LIFECYCLE_COMPLETED = "COMPLETED"
LIFECYCLE_FAILED = "FAILED"
LIFECYCLE_PERSISTENCE_FAILED = "RESULT_PERSISTENCE_FAILED"

TERMINAL_FAILURE_STATES: tuple[str, ...] = (
    LIFECYCLE_FAILED,
    LIFECYCLE_PERSISTENCE_FAILED,
    "TIMEOUT",
    "MEMORY_LIMIT_EXCEEDED",
    "WORKER_TERMINATED",
    "RESOURCE_MONITOR_ERROR",
)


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
        raw_path = Path(path)
        if raw_path.is_symlink():
            raise BudgetSecurityError(f"Security violation: path must not be a symlink: {path}")
        if raw_path.parent.is_symlink():
            raise BudgetSecurityError(f"Security violation: parent directory must not be a symlink: {raw_path.parent}")

        self.path = raw_path.resolve()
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
            verify_production_ledger_path(self.path)
            if not self.allow_production or not self.authorization_claims:
                raise BudgetSecurityError(
                    "Direct initialization of production ledger without validated authorization is forbidden. "
                    "Task 31D-E2 requires separate explicit human authorization."
                )
            claims = self.authorization_claims
            if claims.get("experiment_id") != EXPECTED_EXPERIMENT_ID:
                raise BudgetSecurityError(
                    f"Invalid experiment_id in production authorization: {claims.get('experiment_id')}"
                )
            if claims.get("scope") != EXPECTED_SCOPE:
                raise BudgetSecurityError(
                    f"Invalid scope in production authorization: {claims.get('scope')}"
                )
            if claims.get("evaluator_id") != FROZEN_EVALUATOR_ID:
                raise BudgetSecurityError(
                    f"Invalid evaluator_id in production authorization: {claims.get('evaluator_id')}"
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
                reserved_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                claimed_at DATETIME,
                claim_token TEXT,
                admitted_at DATETIME
            )
            """
        )
        try:
            connection.execute("ALTER TABLE reservations ADD COLUMN admitted_at DATETIME")
        except sqlite3.OperationalError:
            pass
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
            term_status = getattr(exc, "terminal_status", LIFECYCLE_FAILED)
            # Record computation failure; credit remains permanently spent (no refund)
            with sqlite3.connect(self.path, timeout=60.0) as conn_fail:
                self._init_db(conn_fail)
                conn_fail.execute("BEGIN IMMEDIATE")
                conn_fail.execute(
                    "UPDATE budget SET lifecycle_state = ? WHERE fixture = ?",
                    (term_status, fixture),
                )
                conn_fail.execute(
                    "UPDATE reservations SET status = ?, error_message = ? WHERE reservation_id = ?",
                    (term_status, str(exc), reservation_id),
                )
                conn_fail.execute(
                    "INSERT INTO audit_events (fixture, reservation_id, event_type, payload) VALUES (?, ?, ?, ?)",
                    (fixture, reservation_id, term_status, str(exc)),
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

    def claim_reservation(
        self,
        fixture: str,
        reservation_id: str,
        claim_token: str | None = None,
    ) -> str:
        """Atomically claim a committed reservation for execution.

        Enforces:
        - Reservation must exist in SQLite.
        - Must be in RESERVED state.
        - Must not be COMPLETED, FAILED, or already CLAIMED.
        - Concurrent claims are serialized via BEGIN IMMEDIATE; exactly one winner.
        - Durable state transition: RESERVED -> CLAIMED.
        - Credit remains permanently spent (no retry, no refund).
        """
        if not self.path.exists():
            raise ExecutionCapabilityError(f"Ledger database does not exist: {self.path}")

        token = claim_token or uuid.uuid4().hex

        with sqlite3.connect(self.path, timeout=60.0) as connection:
            self._init_db(connection)
            connection.execute("BEGIN IMMEDIATE")

            # Check budget table
            b_row = connection.execute(
                "SELECT used, limit_count, lifecycle_state, active_reservation_id FROM budget WHERE fixture = ?",
                (fixture,),
            ).fetchone()
            if b_row is None:
                connection.rollback()
                raise ExecutionCapabilityError(f"Reservation not committed for fixture '{fixture}'.")

            used, limit_count, b_state, active_res_id = b_row
            if active_res_id != reservation_id:
                connection.rollback()
                raise ExecutionCapabilityError(
                    f"Reservation ID mismatch: '{active_res_id}' != '{reservation_id}'."
                )
            if b_state == LIFECYCLE_COMPLETED:
                connection.rollback()
                raise ExecutionCapabilityError(f"Already completed reservation rejected for '{fixture}'.")
            if b_state in TERMINAL_FAILURE_STATES:
                connection.rollback()
                raise ExecutionCapabilityError(f"Failed reservation rejected for '{fixture}' (state={b_state}).")
            if b_state == LIFECYCLE_CLAIMED:
                connection.rollback()
                raise ExecutionCapabilityError(f"Reservation has already been claimed for execution: '{fixture}'.")
            if b_state == LIFECYCLE_ADMITTED:
                connection.rollback()
                raise ExecutionCapabilityError(f"Reused reservation rejected: already admitted for execution: '{fixture}'.")
            if b_state != LIFECYCLE_RESERVED:
                connection.rollback()
                raise ExecutionCapabilityError(f"Invalid lifecycle state for claim: '{b_state}'.")

            # Check reservations table
            r_row = connection.execute(
                "SELECT status, claimed_at, claim_token FROM reservations WHERE reservation_id = ? AND fixture = ?",
                (reservation_id, fixture),
            ).fetchone()
            if r_row is None:
                connection.rollback()
                raise ExecutionCapabilityError(f"Reservation '{reservation_id}' not found.")

            r_status, r_claimed_at, r_claim_token = r_row
            if r_status == LIFECYCLE_COMPLETED:
                connection.rollback()
                raise ExecutionCapabilityError(f"Already completed reservation rejected: '{reservation_id}'.")
            if r_status in TERMINAL_FAILURE_STATES:
                connection.rollback()
                raise ExecutionCapabilityError(f"Failed reservation rejected: '{reservation_id}' (status={r_status}).")
            if r_status == LIFECYCLE_CLAIMED or r_claimed_at is not None or r_claim_token is not None:
                connection.rollback()
                raise ExecutionCapabilityError(f"Reservation has already been claimed for execution: '{reservation_id}'.")
            if r_status != LIFECYCLE_RESERVED:
                connection.rollback()
                raise ExecutionCapabilityError(f"Invalid reservation status for claim: '{r_status}'.")

            # Atomic claim update
            cur = connection.execute(
                "UPDATE reservations SET status = ?, claimed_at = CURRENT_TIMESTAMP, claim_token = ? "
                "WHERE reservation_id = ? AND status = ? AND claimed_at IS NULL",
                (LIFECYCLE_CLAIMED, token, reservation_id, LIFECYCLE_RESERVED),
            )
            if cur.rowcount != 1:
                connection.rollback()
                raise ExecutionCapabilityError("Concurrent claim collision: reservation was already claimed.")

            connection.execute(
                "UPDATE budget SET lifecycle_state = ? WHERE fixture = ? AND lifecycle_state = ?",
                (LIFECYCLE_CLAIMED, fixture, LIFECYCLE_RESERVED),
            )
            connection.execute(
                "INSERT INTO audit_events (fixture, reservation_id, event_type, payload) VALUES (?, ?, 'RESERVATION_CLAIMED', ?)",
                (fixture, reservation_id, f"claim_token_hash={hashlib.sha256(token.encode()).hexdigest()[:16]}"),
            )
            connection.commit()

        return token

    def claim_execution_capability(
        self,
        fixture: str,
        reservation_id: str,
        allow_custom_ledger_for_test: bool = False,
    ) -> QuantumExecutionCapability:
        """Issue an authenticated quantum execution capability for production QAOA evolution.

        Guarantees:
        - Rejects mock/temporary budgets (production ledger only, unless allow_custom_ledger_for_test=True).
        - Requires validated Task 31D-E2 human authorization claims.
        - Commits atomic reservation claim in SQLite before returning capability.
        """
        # 1. Reject temporary/mock ledgers
        if not allow_custom_ledger_for_test:
            if self.path != PRODUCTION_LEDGER_PATH:
                raise BudgetSecurityError(
                    f"Mock/temporary ledgers cannot issue quantum execution capabilities for real QAOA evolution: {self.path} != {PRODUCTION_LEDGER_PATH}"
                )
            verify_production_ledger_path(self.path)

        # 2. Verify authorization claims
        if not self.allow_production or not self.authorization_claims:
            raise BudgetSecurityError(
                "Cannot issue quantum execution capability: missing production authorization."
            )
        claims = self.authorization_claims
        if claims.get("experiment_id") != EXPECTED_EXPERIMENT_ID:
            raise BudgetSecurityError(
                f"Capability authorization mismatch: experiment_id '{claims.get('experiment_id')}' != '{EXPECTED_EXPERIMENT_ID}'"
            )
        if claims.get("scope") != EXPECTED_SCOPE:
            raise BudgetSecurityError(
                f"Capability authorization mismatch: scope '{claims.get('scope')}' != '{EXPECTED_SCOPE}'"
            )

        # 3. Atomically claim reservation in SQLite
        token = self.claim_reservation(fixture, reservation_id)

        # 4. Return narrow execution capability
        return QuantumExecutionCapability(
            fixture_id=fixture,
            reservation_id=reservation_id,
            claim_token=token,
            ledger_path=self.path,
            authorization_claims=self.authorization_claims,
            evaluator_id=FROZEN_EVALUATOR_ID,
            approved_revision=self.authorization_claims.get("approved_revision"),
        )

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
        dest_path = validate_safe_export_path(output_path, self.path)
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


def admit_execution_reservation(
    db_path: Path | str,
    fixture_id: str,
    reservation_id: str,
    claim_token: str | None = None,
) -> None:
    """Perform atomic, durable execution admission transition in SQLite.

    Guarantees:
    - Atomically transitions: CLAIMED -> ADMITTED.
    - Serialized via BEGIN IMMEDIATE transaction on SQLite ledger.
    - Exactly one worker process may begin evolution for a reservation.
    - Copied or inherited capabilities cannot authorize a second worker (fails closed).
    - Concurrent starts produce at most one winner.
    - If status is already ADMITTED, raises ExecutionCapabilityError (reused reservation rejected).
    - If status is COMPLETED or FAILED, raises ExecutionCapabilityError.
    - If worker crashes after admission, credit remains spent permanently (no retry or refund).
    """
    path = Path(db_path)
    if not path.exists():
        raise ExecutionCapabilityError(f"Ledger database does not exist: {path}")

    with sqlite3.connect(f"file:{path.resolve()}?mode=rw", uri=True, timeout=60.0) as conn:
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("BEGIN IMMEDIATE")

        # 1. Check budget table
        try:
            b_row = conn.execute(
                "SELECT used, limit_count, lifecycle_state, active_reservation_id FROM budget WHERE fixture = ?",
                (fixture_id,),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            conn.rollback()
            raise ExecutionCapabilityError(f"Failed to query budget table: {exc}") from exc

        if b_row is None:
            conn.rollback()
            raise ExecutionCapabilityError(f"No budget record committed for fixture {fixture_id}.")

        used, limit_count, b_state, active_res_id = b_row
        if used != 1:
            conn.rollback()
            raise ExecutionCapabilityError(f"Invalid budget usage for {fixture_id}: used={used} != 1.")
        if active_res_id != reservation_id:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Active reservation mismatch for {fixture_id}: {active_res_id} != {reservation_id}."
            )
        if b_state == LIFECYCLE_COMPLETED:
            conn.rollback()
            raise ExecutionCapabilityError(f"Already completed reservation rejected for {fixture_id}.")
        if b_state in TERMINAL_FAILURE_STATES:
            conn.rollback()
            raise ExecutionCapabilityError(f"Failed reservation rejected for {fixture_id}: state={b_state}.")
        if b_state == LIFECYCLE_ADMITTED:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Reused reservation rejected: reservation for {fixture_id} has already been admitted for execution."
            )
        if b_state != LIFECYCLE_CLAIMED:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Reservation for {fixture_id} is in state '{b_state}', expected 'CLAIMED'."
            )

        # 2. Check reservations table
        try:
            r_row = conn.execute(
                "SELECT status, claimed_at, claim_token FROM reservations WHERE reservation_id = ? AND fixture = ?",
                (reservation_id, fixture_id),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            conn.rollback()
            raise ExecutionCapabilityError(f"Failed to query reservations table: {exc}") from exc

        if r_row is None:
            conn.rollback()
            raise ExecutionCapabilityError(f"Reservation record {reservation_id} not found for {fixture_id}.")

        r_status, r_claimed_at, r_claim_token = r_row
        if r_status == LIFECYCLE_COMPLETED:
            conn.rollback()
            raise ExecutionCapabilityError(f"Already completed reservation rejected: {reservation_id}.")
        if r_status in TERMINAL_FAILURE_STATES:
            conn.rollback()
            raise ExecutionCapabilityError(f"Failed reservation rejected: {reservation_id} (status={r_status}).")
        if r_status == LIFECYCLE_ADMITTED:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Reused reservation rejected: reservation {reservation_id} has already been admitted for execution."
            )
        if r_status != LIFECYCLE_CLAIMED or r_claimed_at is None:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Reservation {reservation_id} has not been claimed for execution (status={r_status})."
            )
        if claim_token is not None and r_claim_token != claim_token:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Forged capability rejected: claim token mismatch for reservation {reservation_id}."
            )

        # 3. Check completed_results table
        try:
            c_row = conn.execute(
                "SELECT 1 FROM completed_results WHERE fixture = ?",
                (fixture_id,),
            ).fetchone()
            if c_row is not None:
                conn.rollback()
                raise ExecutionCapabilityError(
                    f"Already completed reservation rejected: fixture {fixture_id} already has a committed result."
                )
        except sqlite3.OperationalError:
            pass

        # 4. Atomic durable admission transition
        cur = conn.execute(
            "UPDATE reservations SET status = ?, admitted_at = CURRENT_TIMESTAMP "
            "WHERE reservation_id = ? AND fixture = ? AND status = ? AND claim_token = ?",
            (LIFECYCLE_ADMITTED, reservation_id, fixture_id, LIFECYCLE_CLAIMED, claim_token),
        )
        if cur.rowcount != 1:
            conn.rollback()
            raise ExecutionCapabilityError(
                f"Execution admission collision: reservation {reservation_id} could not be admitted (already admitted or status changed)."
            )

        conn.execute(
            "UPDATE budget SET lifecycle_state = ? WHERE fixture = ? AND lifecycle_state = ?",
            (LIFECYCLE_ADMITTED, fixture_id, LIFECYCLE_CLAIMED),
        )
        token_hash = hashlib.sha256((claim_token or "").encode()).hexdigest()[:16]
        conn.execute(
            "INSERT INTO audit_events (fixture, reservation_id, event_type, payload) VALUES (?, ?, 'EXECUTION_ADMITTED', ?)",
            (fixture_id, reservation_id, f"claim_token_hash={token_hash}"),
        )
        conn.commit()
