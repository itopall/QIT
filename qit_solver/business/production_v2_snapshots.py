"""Process-local, single-worker ownership and immutable canonical snapshots."""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from collections import OrderedDict


class SnapshotError(Exception):
    def __init__(self, code: str, status: int = 409):
        self.code, self.status = code, status


def canonical_bytes(problem: dict) -> bytes:
    return json.dumps(problem, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


class SnapshotStore:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.RLock()
        self.active: dict[str, dict] = {}
        self.tombstones: OrderedDict[str, dict] = OrderedDict()
        self.generations: OrderedDict[str, int] = OrderedDict()

    @staticmethod
    def owner(session: str) -> str:
        return hashlib.sha256(session.encode()).hexdigest()

    def _tombstone(self, record: dict, status: str) -> None:
        for key, prefix in (("preview_id", "PREVIEW"), ("approval_id", "APPROVAL")):
            if record.get(key):
                state = "USED" if prefix == "PREVIEW" and status == "APPROVED" else status
                self.tombstones[record[key]] = {"owner": record["owner"], "state": state,
                                                "prefix": prefix, "at": self.clock()}
        while len(self.tombstones) > 64:
            self.tombstones.popitem(last=False)

    def _clean(self) -> None:
        now = self.clock()
        for owner, record in list(self.active.items()):
            if now >= record["expires"]:
                self._tombstone(record, "EXPIRED")
                del self.active[owner]
        for key, item in list(self.tombstones.items()):
            if now - item["at"] >= 1800:
                del self.tombstones[key]

    def invalidate(self, session: str) -> int:
        owner = self.owner(session)
        with self.lock:
            self._clean()
            generation = self.generations.get(owner, 0) + 1
            self.generations[owner] = generation
            self.generations.move_to_end(owner)
            while len(self.generations) > 64:
                self.generations.popitem(last=False)
            if owner in self.active:
                self._tombstone(self.active.pop(owner), "STALE")
            return generation

    def create(self, session: str, problem: dict, *, generation: int | None = None) -> dict:
        data = canonical_bytes(problem)
        if len(data) > 2 * 1024 * 1024:
            raise SnapshotError("SNAPSHOT_CAPACITY", 413)
        owner = self.owner(session)
        with self.lock:
            self._clean()
            if generation is not None and self.generations.get(owner) != generation:
                raise SnapshotError("PREVIEW_STALE")
            if owner in self.active:
                self._tombstone(self.active.pop(owner), "STALE")
            if len(self.active) >= 8:
                raise SnapshotError("SNAPSHOT_CAPACITY", 413)
            digest = hashlib.sha256(data).hexdigest()
            record = {"owner": owner, "preview_id": secrets.token_urlsafe(32),
                      "approval_id": None, "digest": digest, "data": data,
                      "status": "PREVIEWED", "expires": self.clock() + 300,
                      "baseline": None, "scenario": None, "scenario_operation_id": None,
                      "scenario_operation_ids": set()}
            self.active[owner] = record
            return {"preview_id": record["preview_id"], "canonical_sha256": digest,
                    "expires_in_seconds": 300}

    def _find(self, session: str | None, identity: str, prefix: str) -> dict:
        self._clean()
        if not session:
            raise SnapshotError(prefix + "_OWNER_MISMATCH")
        owner = self.owner(session)
        record = self.active.get(owner)
        if record and record.get(prefix.lower() + "_id") == identity:
            return record
        tomb = self.tombstones.get(identity)
        if tomb:
            if tomb["owner"] != owner:
                raise SnapshotError(prefix + "_OWNER_MISMATCH")
            raise SnapshotError(prefix + "_" + tomb["state"])
        for other in self.active.values():
            if other.get(prefix.lower() + "_id") == identity:
                raise SnapshotError(prefix + "_OWNER_MISMATCH")
        raise SnapshotError(prefix + "_NOT_FOUND")

    def approve(self, session: str | None, preview_id: str, digest: str) -> dict:
        with self.lock:
            record = self._find(session, preview_id, "PREVIEW")
            if record["status"] != "PREVIEWED":
                raise SnapshotError("PREVIEW_USED")
            if record["digest"] != digest:
                raise SnapshotError("PREVIEW_DIGEST_MISMATCH")
            self._tombstone(record, "APPROVED")
            record["approval_id"] = secrets.token_urlsafe(32)
            record["status"] = "APPROVED"
            record["expires"] = self.clock() + 1800
            return {"approval_id": record["approval_id"], "canonical_sha256": record["digest"],
                    "expires_in_seconds": 1800}

    def approved(self, session: str | None, approval_id: str) -> tuple[dict, str]:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            if record["status"] != "APPROVED":
                raise SnapshotError("APPROVAL_STALE")
            return json.loads(record["data"]), record["digest"]

    def begin_scenario(self, session: str | None, approval_id: str, operation_id: str) -> None:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            if record["status"] != "APPROVED":
                raise SnapshotError("APPROVAL_STALE")
            if operation_id in record["scenario_operation_ids"]:
                raise SnapshotError("SCENARIO_OPERATION_USED")
            if len(record["scenario_operation_ids"]) >= 64:
                raise SnapshotError("SCENARIO_CAPACITY", 413)
            record["scenario_operation_ids"].add(operation_id)
            record["scenario_operation_id"] = operation_id
            record["scenario"] = None

    def save_packet(self, session: str | None, approval_id: str, packet: dict, *, scenario: bool = False,
                    operation_id: str | None = None) -> None:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            if record["status"] != "APPROVED":
                raise SnapshotError("APPROVAL_STALE")
            if scenario:
                if record["scenario_operation_id"] != operation_id:
                    raise SnapshotError("SCENARIO_OPERATION_STALE")
                record["scenario"] = packet
            else:
                record["baseline"] = packet
                record["scenario"] = None
                record["scenario_operation_id"] = None

    def export(self, session: str | None, approval_id: str, *, scenario: bool = False,
               operation_id: str | None = None) -> dict:
        with self.lock:
            record = self._find(session, approval_id, "APPROVAL")
            if scenario and (not operation_id or record["scenario_operation_id"] != operation_id):
                raise SnapshotError("SCENARIO_OPERATION_STALE")
            packet = record["scenario" if scenario else "baseline"]
            if packet is None:
                raise SnapshotError("APPROVAL_STALE")
            return json.loads(json.dumps(packet, allow_nan=False))


store = SnapshotStore()
