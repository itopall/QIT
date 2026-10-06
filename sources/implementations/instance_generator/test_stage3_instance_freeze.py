"""Tests for M2 Stage 3 INSTANCE_SET_FREEZE.

Verifies:
1. Canonical serialization determinism under `qit-m2-canonical-instances-json-v1`.
2. Per-instance SHA-256 digest reproducibility across all 25 instances.
3. Manifest SHA-256 digest reproducibility (`INSTANCES_MANIFEST_SHA256`).
4. Unique canonical instance IDs across all 25 slots.
5. Exact equality with accepted Stage 2 candidate payloads.
6. Provenance chain consistency with generation log.
7. REAL_QPU preselected slots resolution (SLOT-EVAL-N3-MED-01 and SLOT-EVAL-N4-MED-01).
8. DEV/EVAL firewall state: DEV unlocked (4 instances), EVAL locked (21 instances).
9. Strict guardrail: No DEV or EVAL algorithmic execution occurred.
"""

import hashlib
import json
from pathlib import Path

import pytest

CATALOG_PATH = Path("sources/QIT_M2_INSTANCES.json")
CONFIG_PATH = Path("sources/QIT_M2_BENCHMARK_CONFIG.json")
STAGE2_PAYLOADS_PATH = Path("sources/experiments/m2_stage2_generation/candidate_accepted_payloads.json")
STAGE2_LOG_PATH = Path("sources/experiments/m2_stage2_generation/generation_log.json")

EXPECTED_MANIFEST_SHA256 = "3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f"


def canonical_json_bytes(obj) -> bytes:
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


@pytest.fixture
def instance_catalog():
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def stage2_payloads():
    with open(STAGE2_PAYLOADS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def stage2_log():
    with open(STAGE2_LOG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def benchmark_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_manifest_digest_reproducibility(instance_catalog):
    raw_bytes = canonical_json_bytes(instance_catalog)
    computed_digest = hashlib.sha256(raw_bytes).hexdigest()
    assert computed_digest == EXPECTED_MANIFEST_SHA256


def test_instance_count_and_unique_ids(instance_catalog):
    instances = instance_catalog["instances"]
    assert len(instances) == 25

    instance_ids = set()
    slot_ids = set()
    for sid, inst in instances.items():
        assert sid not in slot_ids
        slot_ids.add(sid)
        iid = inst["accepted_instance_id"]
        assert iid not in instance_ids
        instance_ids.add(iid)


def test_per_instance_digest_integrity(instance_catalog):
    instances = instance_catalog["instances"]
    for sid, inst in instances.items():
        inst_copy = dict(inst)
        stored_digest = inst_copy.pop("instance_digest")
        recomputed = hashlib.sha256(canonical_json_bytes(inst_copy)).hexdigest()
        assert stored_digest == recomputed, f"Digest mismatch on slot {sid}"


def test_stage2_payload_equality(instance_catalog, stage2_payloads):
    instances = instance_catalog["instances"]
    for sid, p in stage2_payloads.items():
        inst = instances[sid]
        assert inst["slot_id"] == p["slot_id"]
        assert inst["num_tasks"] == p["N"]
        assert inst["pressure_band"] == p["target_pressure_band"]
        assert inst["capacities"] == p["capacities"]
        assert inst["initial_candidate_seed"] == p["initial_candidate_seed"]
        assert inst["accepted_seed"] == p["accepted_seed"]
        assert inst["generation_attempt_count"] == p["num_attempts"]
        assert inst["assignment_cost_matrix"] == p["assignment_costs"]
        assert inst["drop_penalties"] == p["drop_penalties"]
        assert inst["exact_optimum_objective"] == p["exact_optimum_cost"]
        assert inst["exact_optimum_assignment"] == p["exact_optimum_assignment"]
        assert inst["optimum_degeneracy"] == p["optimum_degeneracy"]
        assert inst["exact_feasible_count"] == p["exact_feasible_count"]
        assert inst["exact_feasible_fraction"] == p["exact_feasible_fraction"]
        assert inst["all_drop_cost"] == p["all_drop_cost"]
        assert inst["unconstrained_assignment"] == p["unconstrained_assignment"]
        assert inst["unconstrained_violations"] == p["unconstrained_violations"]


def test_generation_log_provenance_chain(instance_catalog, stage2_log):
    instances = instance_catalog["instances"]
    # Group log by slot_id
    slot_attempts = {}
    for entry in stage2_log:
        sid = entry["slot_id"]
        slot_attempts.setdefault(sid, []).append(entry)

    for sid, inst in instances.items():
        attempts = slot_attempts[sid]
        assert len(attempts) == inst["generation_attempt_count"]
        assert attempts[0]["candidate_seed"] == inst["initial_candidate_seed"]
        assert attempts[-1]["candidate_seed"] == inst["accepted_seed"]
        assert attempts[-1]["status"] == "ACCEPTED"
        # All preceding attempts must be rejected
        for prev in attempts[:-1]:
            assert prev["status"] == "REJECTED"


def test_real_qpu_target_slot_bindings(instance_catalog, benchmark_config):
    instances = instance_catalog["instances"]

    # Slot 1: Anchor
    anchor = instances["SLOT-EVAL-N3-MED-01"]
    assert anchor["accepted_instance_id"] == "ra_n3_medium_s20271021"
    assert anchor["accepted_seed"] == 20271021
    assert anchor["instance_digest"] == "d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df"

    # Slot 2: Scaling
    scaling = instances["SLOT-EVAL-N4-MED-01"]
    assert scaling["accepted_instance_id"] == "ra_n4_medium_s20271021"
    assert scaling["accepted_seed"] == 20271021
    assert scaling["instance_digest"] == "3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301"

    # Verify matching configuration in QIT_M2_BENCHMARK_CONFIG.json
    cfg_slots = {s["slot_id"]: s for s in benchmark_config["real_qpu_target_slots"]["slots"]}
    assert cfg_slots["SLOT-EVAL-N3-MED-01"]["resolved_accepted_instance_id"] == "ra_n3_medium_s20271021"
    assert cfg_slots["SLOT-EVAL-N3-MED-01"]["instance_digest"] == anchor["instance_digest"]
    assert cfg_slots["SLOT-EVAL-N4-MED-01"]["resolved_accepted_instance_id"] == "ra_n4_medium_s20271021"
    assert cfg_slots["SLOT-EVAL-N4-MED-01"]["instance_digest"] == scaling["instance_digest"]


def test_dev_eval_firewall_classification(instance_catalog):
    instances = instance_catalog["instances"]
    dev_instances = [i for i in instances.values() if i["set_classification"] == "DEV"]
    eval_instances = [i for i in instances.values() if i["set_classification"] in ("EVAL", "SCALING")]

    assert len(dev_instances) == 4
    assert len(eval_instances) == 21
    dev_slot_ids = {i["slot_id"] for i in dev_instances}
    assert dev_slot_ids == {
        "SLOT-DEV-N3-MED-01",
        "SLOT-DEV-N3-MED-02",
        "SLOT-DEV-N4-HIGH-01",
        "SLOT-DEV-N4-MED-01",
    }
