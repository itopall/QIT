"""Synthetic byte fixtures only; no host observation or service execution."""
import hashlib
from copy import deepcopy

import pytest

from qit_solver.p6_s5_stage1a_contract import REQUIRED_ARTIFACTS, OperationIdentity, ContractBlocked
from qit_solver.p6_s5_stage1a_primary_evidence import verify_primary_evidence


def fixture():
    files = {name: name.encode() for name in REQUIRED_ARTIFACTS}
    manifest = {
        "operation_id": "synthetic-1", "invocation_id": "inv-1",
        "control_group": "/synthetic/leaf", "collection_started_at": "2026-01-01T00:00:00Z",
        "collection_ended_at": "2026-01-01T00:00:06Z",
        "artifacts": [{"name": name, "sha256": hashlib.sha256(data).hexdigest(),
                       "operation_id": "synthetic-1", "invocation_id": "inv-1",
                       "control_group": "/synthetic/leaf", "collected_at": "2026-01-01T00:00:03Z"}
                      for name, data in sorted(files.items())],
    }
    return manifest, files


def test_complete_synthetic_integrity_still_blocks_stage1a():
    manifest, files = fixture()
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"] == {"integrity": "VERIFIED_OFFLINE", "faults": []}
    assert (report["verdict"], report["stage1a"], report["retry"]) == (
        "BLOCKED", "STAGE1A_NOT_PASSED", "NO_RETRY")


@pytest.mark.parametrize("change,expected", [
    ("hash", "hash_missing_or_mismatch"),
    ("artifact_id", "artifact_identity_missing_or_invalid"),
    ("cgroup", "identity_or_cgroup_mismatch"),
    ("time", "time_missing_or_outside_window"),
    ("window", "collection_time_missing_or_invalid"),
    ("duplicate", "duplicate_artifact_identity"),
    ("missing_file", "artifact_set_incomplete_or_conflicting"),
    ("long_window", "collection_time_missing_or_invalid"),
    ("dot_cgroup", "identity_missing_or_invalid"),
    ("dotdot_cgroup", "identity_missing_or_invalid"),
    ("double_slash_cgroup", "identity_missing_or_invalid"),
    ("trailing_slash_cgroup", "identity_missing_or_invalid"),
    ("extra_artifact", "additional_artifacts_not_allowed"),
])
def test_incomplete_or_conflicting_evidence_blocks(change, expected):
    manifest, files = fixture()
    manifest = deepcopy(manifest)
    entry = manifest["artifacts"][0]
    if change == "hash":
        entry.pop("sha256")
    elif change == "artifact_id":
        entry.pop("name")
    elif change == "cgroup":
        entry["control_group"] = "/synthetic/other"
    elif change == "time":
        entry.pop("collected_at")
    elif change == "window":
        manifest.pop("collection_ended_at")
    elif change == "duplicate":
        manifest["artifacts"].append(deepcopy(entry))
    elif change == "long_window":
        manifest["collection_ended_at"] = "2026-01-01T00:00:07Z"
    elif change in ("dot_cgroup", "dotdot_cgroup", "double_slash_cgroup", "trailing_slash_cgroup"):
        cgroup = {"dot_cgroup": "/synthetic/./leaf",
                  "dotdot_cgroup": "/synthetic/../leaf",
                  "double_slash_cgroup": "/synthetic//leaf",
                  "trailing_slash_cgroup": "/synthetic/leaf/"}[change]
        manifest["control_group"] = cgroup
        for item in manifest["artifacts"]:
            item["control_group"] = cgroup
    elif change == "extra_artifact":
        name = "extra.txt"
        data = b"synthetic-extra"
        files[name] = data
        manifest["artifacts"].append({**entry, "name": name,
                                      "sha256": hashlib.sha256(data).hexdigest()})
    else:
        files.pop(entry["name"])
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"]["integrity"] == "BLOCKED"
    assert any(expected in fault for fault in report["primary_evidence"]["faults"])
    assert report["verdict"] == "BLOCKED"
    assert report["retry"] == "NO_RETRY"


@pytest.mark.parametrize("field,value,expected", [
    ("operation_id", None, "identity_missing_or_invalid"),
    ("invocation_id", 42, "identity_missing_or_invalid"),
    ("control_group", None, "identity_missing_or_invalid"),
    ("control_group", "/", "identity_missing_or_invalid"),
    ("collection_started_at", 123, "collection_time_missing_or_invalid"),
    ("collection_ended_at", None, "collection_time_missing_or_invalid"),
    ("artifacts", None, "artifact_entries_missing"),
    ("artifacts", [None], "artifact_entry_invalid"),
])
def test_malformed_manifest_fields_block_without_exception(field, value, expected):
    manifest, files = fixture()
    manifest[field] = value
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"]["integrity"] == "BLOCKED"
    assert expected in report["primary_evidence"]["faults"]
    assert (report["verdict"], report["stage1a"], report["retry"]) == (
        "BLOCKED", "STAGE1A_NOT_PASSED", "NO_RETRY")


@pytest.mark.parametrize("manifest,artifacts", [(None, {}), ({}, None), ([], [])])
def test_malformed_top_level_inputs_block(manifest, artifacts):
    report = verify_primary_evidence(manifest, artifacts)
    assert report["primary_evidence"] == {
        "integrity": "BLOCKED", "faults": ["manifest_or_artifacts_invalid"]}


def test_collection_window_exactly_six_seconds_is_verified_offline():
    manifest, files = fixture()
    manifest["artifacts"][-1]["collected_at"] = manifest["collection_ended_at"]
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"] == {"integrity": "VERIFIED_OFFLINE", "faults": []}
    assert (report["verdict"], report["stage1a"], report["retry"]) == (
        "BLOCKED", "STAGE1A_NOT_PASSED", "NO_RETRY")


@pytest.mark.parametrize("value", ["0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-12:00"])
def test_out_of_range_utc_conversion_blocks_without_exception(value):
    manifest, files = fixture()
    manifest["collection_started_at"] = value
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"]["integrity"] == "BLOCKED"
    assert "collection_time_missing_or_invalid" in report["primary_evidence"]["faults"]
    assert report["stage1a"] == "STAGE1A_NOT_PASSED"


@pytest.mark.parametrize("location", ["manifest", "entry"])
def test_unknown_fields_block(location):
    manifest, files = fixture()
    target = manifest if location == "manifest" else manifest["artifacts"][0]
    target["unreviewed_claim"] = {"host_verified": True}
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"]["integrity"] == "BLOCKED"
    assert ("unknown_manifest_fields" if location == "manifest" else "unknown_artifact_fields") in report["primary_evidence"]["faults"]


@pytest.mark.parametrize("digest", [None, "A" * 64, "a" * 63, [], "0" * 64])
def test_invalid_or_mismatched_digest_blocks(digest):
    manifest, files = fixture()
    manifest["artifacts"][0]["sha256"] = digest
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "BLOCKED"


@pytest.mark.parametrize("field,value", [
    ("operation_id", []), ("invocation_id", "other"),
    ("control_group", "/synthetic/other"), ("name", "other.txt"),
])
def test_entry_identity_conflicts_block(field, value):
    manifest, files = fixture()
    manifest["artifacts"][0][field] = value
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "BLOCKED"


@pytest.mark.parametrize("value", [
    "/synthetic//leaf", "/synthetic/./leaf", "/synthetic/../leaf",
    "/synthetic/leaf/", "/", "", "/synthetic/é", "/synthetic/leaf\n", [],
])
def test_malformed_cgroup_path_blocks(value):
    manifest, files = fixture()
    manifest["control_group"] = value
    for entry in manifest["artifacts"]:
        entry["control_group"] = value
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "BLOCKED"


@pytest.mark.parametrize("start,end", [
    ("2026-01-01T00:00:01Z", "2026-01-01T00:00:00Z"),
    ("2026-01-01T00:00:00Z", "2026-01-01T00:00:06.000001Z"),
    ("bad", "2026-01-01T00:00:06Z"),
])
def test_invalid_collection_windows_block(start, end):
    manifest, files = fixture()
    manifest["collection_started_at"] = start
    manifest["collection_ended_at"] = end
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "BLOCKED"


def test_equivalent_timezone_offsets_compare_in_utc():
    manifest, files = fixture()
    manifest["collection_started_at"] = "2026-01-01T03:00:00+03:00"
    manifest["collection_ended_at"] = "2025-12-31T19:00:06-05:00"
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "VERIFIED_OFFLINE"


@pytest.mark.parametrize("operation", ["A", "op_1.2-3", "a" * 128])
def test_canonical_operation_ids_are_accepted(operation):
    OperationIdentity(operation, "qit.service", 1000)
    manifest, files = fixture()
    manifest["operation_id"] = operation
    for entry in manifest["artifacts"]:
        entry["operation_id"] = operation
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "VERIFIED_OFFLINE"


@pytest.mark.parametrize("operation", ["op/test", "op@host", "a" * 129, "", 3])
def test_noncanonical_operation_ids_are_rejected(operation):
    with pytest.raises(ContractBlocked):
        OperationIdentity(operation, "qit.service", 1000)
    manifest, files = fixture()
    manifest["operation_id"] = operation
    for entry in manifest["artifacts"]:
        entry["operation_id"] = operation
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "BLOCKED"


@pytest.mark.parametrize("invocation,accepted", [
    ("inv@host/part:1", True), ("i" * 256, True),
    ("i" * 257, False), ("inv é", False), ([], False),
])
def test_invocation_id_has_its_own_rule(invocation, accepted):
    manifest, files = fixture()
    manifest["invocation_id"] = invocation
    for entry in manifest["artifacts"]:
        entry["invocation_id"] = invocation
    result = verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"]
    assert (result == "VERIFIED_OFFLINE") is accepted


@pytest.mark.parametrize("kind", ["many_entries", "many_artifacts", "large_artifact"])
def test_resource_budget_blocks_before_hashing(kind, monkeypatch):
    manifest, files = fixture()
    if kind == "many_entries":
        manifest["artifacts"] *= 100
    elif kind == "many_artifacts":
        files.update({f"extra{i}": b"x" for i in range(100)})
    else:
        files[next(iter(files))] = b"x" * (8 * 1024 * 1024 + 1)
    def forbidden(*args, **kwargs):
        raise AssertionError("resource limit must precede hashing")
    monkeypatch.setattr(hashlib, "sha256", forbidden)
    assert verify_primary_evidence(manifest, files)["primary_evidence"]["integrity"] == "BLOCKED"


class SideEffectMapping(dict):
    def __iter__(self):
        raise AssertionError("custom mapping must not be traversed")


@pytest.mark.parametrize("location", ["manifest", "artifacts", "entry"])
def test_custom_mapping_rejected_before_access(location):
    manifest, files = fixture()
    if location == "manifest":
        manifest = SideEffectMapping(manifest)
    elif location == "artifacts":
        files = SideEffectMapping(files)
    else:
        manifest["artifacts"][0] = SideEffectMapping(manifest["artifacts"][0])
    report = verify_primary_evidence(manifest, files)
    assert report["primary_evidence"]["integrity"] == "BLOCKED"
    assert report["stage1a"] == "STAGE1A_NOT_PASSED"
    assert report["retry"] == "NO_RETRY"
