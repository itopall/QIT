"""Synthetic byte fixtures only; no host observation or service execution."""
import hashlib
from copy import deepcopy

import pytest

from qit_solver.p6_s5_stage1a_contract import REQUIRED_ARTIFACTS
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
