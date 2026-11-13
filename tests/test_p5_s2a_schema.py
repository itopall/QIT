"""P5/S2-a (Issue #166): S2 koşu şeması (p5_s2.v1) testleri; S1 şeması bozulmamalı."""
import dataclasses

import pytest

from qit_solver import p5_benchmark as pb
from qit_solver.scale_benchmark import ScaleInstanceConfig


def _s1_record():
    cfg = ScaleInstanceConfig(instance_id="t", scale_tier="small", num_jobs=4, num_machines=2,
                              objective="makespan", features=["basic"], seed=42)
    return pb.build_unsupported_record(cfg, pb.SOLVER_CP_SAT, 1, 0.5, "test")


def test_s1_schema_unchanged():
    assert pb.SCHEMA_VERSION == "p5_s1.v1"
    names = [f.name for f in dataclasses.fields(pb.RunRecord)]
    assert not set(pb.S2_EXTRA_COLUMNS) & set(names)
    assert _s1_record().schema_version == "p5_s1.v1"


def test_s2_columns_extend_s1_in_order():
    assert pb.CSV_COLUMNS_S2[: len(pb.CSV_COLUMNS)] == pb.CSV_COLUMNS
    assert pb.CSV_COLUMNS_S2[len(pb.CSV_COLUMNS):] == pb.S2_EXTRA_COLUMNS
    names = {f.name for f in dataclasses.fields(pb.RunRecordS2)}
    assert set(pb.CSV_COLUMNS_S2) <= names


def test_to_s2_record_preserves_s1_fields_and_defaults():
    s1 = _s1_record()
    s2 = pb.to_s2_record(s1)
    d1, d2 = s1.to_dict(), s2.to_dict()
    assert d2["schema_version"] == "p5_s2.v1"
    assert {k: v for k, v in d2.items() if k in d1 and k != "schema_version"} == \
        {k: v for k, v in d1.items() if k != "schema_version"}
    assert d2["problem_family"] == pb.PROBLEM_FAMILY_SCHEDULING
    assert d2["budget_kind"] == pb.BUDGET_KIND_SECONDS
    assert d2["peak_vm_mb"] == pb.NOT_MEASURED
    assert d2["qubits"] == pb.NOT_APPLICABLE


def test_to_s2_record_overrides_and_validation():
    s2 = pb.to_s2_record(_s1_record(), problem_family=pb.PROBLEM_FAMILY_RESOURCE_ALLOCATION,
                         budget_kind=pb.BUDGET_KIND_STEPS, qubits=16, peak_vm_mb=388.0)
    assert (s2.problem_family, s2.budget_kind, s2.qubits, s2.peak_vm_mb) == \
        ("constrained_resource_allocation", "steps", 16, 388.0)
    with pytest.raises(ValueError):
        pb.to_s2_record(_s1_record(), problem_family="unknown")
    with pytest.raises(ValueError):
        pb.to_s2_record(_s1_record(), budget_kind="minutes")
