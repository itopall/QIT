"""Offline integrity checks for supplied Stage 1A primary evidence bytes.

This module never reads host state and never grants Stage 1A acceptance.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Mapping

from qit_solver.p6_s5_stage1a_acceptance import historical_219
from qit_solver.p6_s5_stage1a_contract import REQUIRED_ARTIFACTS

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@:/-]{0,255}\Z")
_MAX_COLLECTION_WINDOW = timedelta(seconds=6)
_MANIFEST_FIELDS = frozenset({"operation_id", "invocation_id", "control_group",
                              "collection_started_at", "collection_ended_at", "artifacts"})
_ENTRY_FIELDS = frozenset({"name", "sha256", "operation_id", "invocation_id",
                           "control_group", "collected_at"})


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def verify_primary_evidence(manifest: Mapping[str, object], artifacts: Mapping[str, bytes]) -> dict:
    """Check a supplied manifest and bytes; return the existing blocked JSON report shape.

    Each artifact entry binds its name, SHA-256, operation, invocation, cgroup
    leaf, and collection time. The caller must supply bytes independently.
    Only REQUIRED_ARTIFACTS are allowed; additional artifacts require a separately
    reviewed schema change. VERIFIED_OFFLINE means byte integrity only, never
    real-host verification or Stage 1A PASS.
    """
    report = historical_219()
    faults = []
    if not isinstance(manifest, Mapping) or not isinstance(artifacts, Mapping):
        faults.append("manifest_or_artifacts_invalid")
    else:
        if set(manifest) - _MANIFEST_FIELDS:
            faults.append("unknown_manifest_fields")
        entries = manifest.get("artifacts")
        operation = manifest.get("operation_id")
        invocation = manifest.get("invocation_id")
        cgroup = manifest.get("control_group")
        started = _timestamp(manifest.get("collection_started_at"))
        ended = _timestamp(manifest.get("collection_ended_at"))
        if (any(not isinstance(value, str) or not _ID.fullmatch(value)
                for value in (operation, invocation))
                or not isinstance(cgroup, str) or not cgroup.startswith("/")
                or not _ID.fullmatch(cgroup[1:])
                or any(part in ("", ".", "..") for part in cgroup[1:].split("/"))):
            faults.append("identity_missing_or_invalid")
        if started is None or ended is None or started > ended or ended - started > _MAX_COLLECTION_WINDOW:
            faults.append("collection_time_missing_or_invalid")
        if not isinstance(entries, list) or not entries:
            faults.append("artifact_entries_missing")
        else:
            names = []
            for entry in entries:
                if not isinstance(entry, Mapping):
                    faults.append("artifact_entry_invalid")
                    continue
                if set(entry) - _ENTRY_FIELDS:
                    faults.append("unknown_artifact_fields")
                name = entry.get("name")
                names.append(name)
                if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
                    faults.append("artifact_identity_missing_or_invalid")
                    continue
                if (entry.get("operation_id") != operation or
                        entry.get("invocation_id") != invocation or
                        entry.get("control_group") != cgroup):
                    faults.append(f"{name}:identity_or_cgroup_mismatch")
                observed = _timestamp(entry.get("collected_at"))
                if observed is None or started is None or ended is None or not started <= observed <= ended:
                    faults.append(f"{name}:time_missing_or_outside_window")
                digest = entry.get("sha256")
                data = artifacts.get(name)
                if (not isinstance(digest, str) or not _SHA256.fullmatch(digest)
                        or not isinstance(data, bytes) or not data
                        or hashlib.sha256(data).hexdigest() != digest):
                    faults.append(f"{name}:hash_missing_or_mismatch")
            valid_names = [name for name in names if isinstance(name, str)]
            if len(valid_names) != len(set(valid_names)):
                faults.append("duplicate_artifact_identity")
            artifact_names = set(artifacts)
            if (set(valid_names) != artifact_names
                    or not REQUIRED_ARTIFACTS.issubset(set(valid_names))):
                faults.append("artifact_set_incomplete_or_conflicting")
            if set(valid_names) - REQUIRED_ARTIFACTS or artifact_names - REQUIRED_ARTIFACTS:
                faults.append("additional_artifacts_not_allowed")
    report["primary_evidence"] = {"integrity": "VERIFIED_OFFLINE" if not faults else "BLOCKED",
                                  "faults": faults}
    return report
