"""QIT P5/S4-k: Bağımsız Süre Koruması Denetim Test Paketi (Issue #166).

Bu test paketi:
1. PR #186 HEAD SHA'sının (2260b4e847ad9f83979a6dfca54806d0c0c5080f) ve taban SHA'sının
   (579b0e3bcc89ad02c1e0e035d40b4633ae4f4b75) dondurulduğunu,
2. PR #186 döküman, rapor, betik ve test artefaktlarının bütünlüğünü,
3. conservative_step_guard mekanizmasının sınır durumlarını ve karşı örneklerini:
   - Karşı Örnek 1: initial_step_estimate=None iken dar bütçede kaçınılmaz ilk adım aşımını,
   - Karşı Örnek 2: Değişken adım süreleri ve komşuluk karmaşıklığı sıçramasında aşımı,
   - initial_step_estimate ile dar bütçenin ilk adımdan önce güvenli durdurulmasını,
   - safety_margin < 1.0 kırpmasını (clamping),
4. Deterministik QAOA karşılaştırmasında korumanın aşımı sıfıra indirdiğini,
5. Telemetri ayrımını (proc_wall == solve_seconds + startup_overhead_seconds),
6. Çözüm geçerliliğini (%100 VALID), tohum determinizmini ve 0 adım fallback incumbent korunumunu,
7. Bilimsel kararın (PASS_WITH_WARNINGS) ve WARN-01..04 uyarılarının doğruluğunu,
8. Nihai karar, alt kararlar ve özet değerlerin sonuçlardan türetilmesini (#323)
otomatik olarak doğrular.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from scripts import audit_p5_s4k as audit_mod

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def audit_result():
    """Bağımsız denetim sonucunu modül düzeyinde çalıştırır."""
    return audit_mod.audit()


def test_audit_head_sha_and_base_sha(audit_result):
    """PR #186 HEAD SHA ve taban SHA sabitlemesi."""
    assert audit_result["pr_audited"] == 186
    assert audit_result["head_sha_audited"] == "2260b4e847ad9f83979a6dfca54806d0c0c5080f"
    assert audit_result["base_sha_audited"] == "579b0e3bcc89ad02c1e0e035d40b4633ae4f4b75"


def test_pr186_artifacts_and_files_integrity(audit_result):
    """PR #186 artefaktlarının varlığı ve veri tutarlılığı."""
    assert audit_result["verdicts"]["artifacts_integrity"] == "PASS"
    evidence = audit_result["evidence"]["artifacts_check"]
    assert evidence["json_runs"] == 8
    assert evidence["csv_runs"] == 8
    assert len(evidence["file_shas"]) == 6


def test_counter_example_1_initial_step_overshoot(audit_result):
    """Karşı Örnek 1: initial_step_estimate=None iken dar bütçede kaçınılmaz ilk adım aşımı."""
    ce1 = audit_result["evidence"]["edge_cases"]["counter_example_1_initial_step_overshoot"]
    assert ce1["is_overshoot_present"] is True
    assert ce1["budget_overshoot_seconds"] > 0.0
    assert ce1["steps_executed"] == 1
    assert ce1["stopped_by_wall_budget"] is True
    assert ce1["stopped_by_conservative_guard"] is False


def test_counter_example_2_step_complexity_spike(audit_result):
    """Karşı Örnek 2: Değişken adım süreleri ve komşuluk karmaşıklığı sıçraması."""
    ce2 = audit_result["evidence"]["edge_cases"]["counter_example_2_step_spike_overshoot"]
    assert ce2["is_overshoot_present"] is True
    assert ce2["budget_overshoot_seconds"] > 0.0
    assert ce2["steps_executed"] >= 2
    assert ce2["stopped_by_wall_budget"] is True
    assert ce2["stopped_by_conservative_guard"] is False


def test_initial_step_estimate_blocks_when_tight(audit_result):
    """initial_step_estimate tanımlandığında dar bütçe ilk adımdan önce güvenli durdurulur."""
    ec_est = audit_result["evidence"]["edge_cases"]["edge_case_initial_estimate_blocks"]
    assert ec_est["pass"] is True
    assert ec_est["steps"] == 0
    assert ec_est["stopped_by_conservative_guard"] is True
    assert ec_est["validation"] == "VALID"


def test_safety_margin_clamping_and_scaling(audit_result):
    """safety_margin sınır durumları ve kırpma davranışı."""
    sm = audit_result["evidence"]["edge_cases"]["safety_margin_clamping"]
    assert sm["pass"] is True
    assert sm["margin_2_0_steps"] <= sm["margin_0_5_steps"]


def test_deterministic_qaoa_guard_comparison(audit_result):
    """Deterministik QAOA kıyasında korumanın aşımı ortadan kaldırması."""
    assert audit_result["verdicts"]["deterministic_qaoa_guard_comparison"] == "PASS"
    dq = audit_result["evidence"]["deterministic_qaoa"]
    assert dq["no_guard"]["budget_overshoot_seconds"] > 0.02
    assert dq["with_guard"]["budget_overshoot_seconds"] <= 0.005
    assert dq["guard_stopped_early"] is True
    assert dq["validations_pass"] is True


def test_telemetry_separation_proc_wall_solve_seconds(audit_result):
    """proc_wall == solve_seconds + startup_overhead_seconds telemetri ayrımı."""
    assert audit_result["verdicts"]["telemetry_and_solver_separation"] == "PASS"
    tel = audit_result["evidence"]["telemetry"]
    assert tel["all_sums_pass"] is True
    assert tel["all_solutions_valid"] is True
    assert len(tel["details"]) == 8


def test_seed_determinism_and_fallback_validity(audit_result):
    """Tohum determinizmi, 0 adım fallback ve %100 VALID çözümler."""
    assert audit_result["verdicts"]["seed_determinism_and_fallback"] == "PASS"
    det = audit_result["evidence"]["determinism"]
    assert det["seed_match_decomposition"] is True
    assert det["seed_match_adaptive"] is True
    assert det["fallback_assignment_intact"] is True
    assert det["fallback_validation_status"] == "VALID"
    assert det["fallback_is_feasible"] is True


def test_audit_verdict_and_warnings(audit_result):
    """Nihai bilimsel karar (PASS_WITH_WARNINGS) ve WARN-01..04 uyarılarının varlığı."""
    assert audit_result["final_verdict"] == "PASS_WITH_WARNINGS"
    warnings = audit_result["warnings"]
    assert len(warnings) == 4
    warn_ids = [w["id"] for w in warnings]
    assert "WARN-01" in warn_ids
    assert "WARN-02" in warn_ids
    assert "WARN-03" in warn_ids
    assert "WARN-04" in warn_ids
    assert audit_result["verdict_reasons"]
    # Özet değerler artık reports/p5_s4j_timing_guard.json'dan hesaplanır (#323).
    expected = audit_mod.summarize_pr186_guard_results(_load_pr186_results())
    for key, value in expected.items():
        assert audit_result[key] == value
    assert audit_result["max_observed_overshoot_in_pr186_guarded"] == 0.0
    assert audit_result["max_observed_overshoot_in_pr186_unguarded"] > 0.70
    assert audit_result["solution_validity_rate"] == 1.0


# --- #323: kararların sonuçlardan türetilmesi (wallclock olmayan, sentetik girdili) ---

ALL_PASS_VERDICTS = {
    "artifacts_integrity": "PASS",
    "edge_cases_and_boundaries": "PASS",
    "counter_examples_reproduced": "PASS",
    "deterministic_qaoa_guard_comparison": "PASS",
    "telemetry_and_solver_separation": "PASS",
    "seed_determinism_and_fallback": "PASS",
}
SYNTHETIC_WARNINGS = [{"id": "WARN-01"}, {"id": "WARN-02"}]


def _load_pr186_results():
    with open(ROOT / "reports" / "p5_s4j_timing_guard.json", "r", encoding="utf-8") as f:
        return json.load(f)["results"]


def _synthetic_edge_cases(**overrides):
    edge_cases = {key: {"pass": True} for key in audit_mod.EDGE_CASE_PASS_KEYS}
    for key in audit_mod.COUNTER_EXAMPLE_KEYS:
        edge_cases[key] = {"is_overshoot_present": True}
    for key, value in overrides.items():
        edge_cases[key] = value
    return edge_cases


def test_derive_s4k_verdict_all_pass_with_warnings():
    res = audit_mod.derive_s4k_verdict(dict(ALL_PASS_VERDICTS), SYNTHETIC_WARNINGS)
    assert res["verdict"] == "PASS_WITH_WARNINGS"
    assert any("WARN-01" in r and "WARN-02" in r for r in res["verdict_reasons"])


def test_derive_s4k_verdict_all_pass_no_warnings():
    res = audit_mod.derive_s4k_verdict(dict(ALL_PASS_VERDICTS), [])
    assert res["verdict"] == "PASS"
    assert res["verdict_reasons"]


@pytest.mark.parametrize("failing_key", sorted(ALL_PASS_VERDICTS))
def test_derive_s4k_verdict_any_fail_is_fail(failing_key):
    verdicts = dict(ALL_PASS_VERDICTS, **{failing_key: "FAIL"})
    res = audit_mod.derive_s4k_verdict(verdicts, SYNTHETIC_WARNINGS)
    assert res["verdict"] == "FAIL"
    assert any(failing_key in r for r in res["verdict_reasons"])


def test_derive_s4k_verdict_fail_wins_over_not_reproduced():
    verdicts = dict(
        ALL_PASS_VERDICTS,
        counter_examples_reproduced="NOT_REPRODUCED",
        telemetry_and_solver_separation="FAIL",
    )
    res = audit_mod.derive_s4k_verdict(verdicts, [])
    assert res["verdict"] == "FAIL"


def test_derive_s4k_verdict_not_reproduced_is_warning_with_name():
    verdicts = dict(ALL_PASS_VERDICTS, counter_examples_reproduced="NOT_REPRODUCED")
    name = "counter_example_2_step_spike_overshoot"
    res = audit_mod.derive_s4k_verdict(verdicts, [], not_reproduced=[name])
    assert res["verdict"] == "PASS_WITH_WARNINGS"
    assert any("counter_examples_reproduced=NOT_REPRODUCED" in r and name in r for r in res["verdict_reasons"])


def test_derive_edge_case_verdict_all_pass():
    assert audit_mod.derive_edge_case_verdict(_synthetic_edge_cases()) == "PASS"


@pytest.mark.parametrize("failing_key", audit_mod.EDGE_CASE_PASS_KEYS)
def test_derive_edge_case_verdict_one_false_is_fail(failing_key):
    edge_cases = _synthetic_edge_cases(**{failing_key: {"pass": False}})
    assert audit_mod.derive_edge_case_verdict(edge_cases) == "FAIL"


def test_derive_edge_case_verdict_missing_flag_is_fail():
    edge_cases = _synthetic_edge_cases()
    del edge_cases["zero_wall_budget"]
    assert audit_mod.derive_edge_case_verdict(edge_cases) == "FAIL"


def test_evaluate_counter_examples_both_reproduced():
    res = audit_mod.evaluate_counter_examples(_synthetic_edge_cases())
    assert res == {"verdict": "PASS", "not_reproduced": []}


@pytest.mark.parametrize("missing_key", audit_mod.COUNTER_EXAMPLE_KEYS)
def test_evaluate_counter_examples_one_not_reproduced(missing_key):
    edge_cases = _synthetic_edge_cases(**{missing_key: {"is_overshoot_present": False}})
    res = audit_mod.evaluate_counter_examples(edge_cases)
    assert res["verdict"] == "NOT_REPRODUCED"
    assert res["not_reproduced"] == [missing_key]


def test_summarize_pr186_guard_results_synthetic():
    records = [
        {"guard_enabled": True, "budget_overshoot_seconds": 0.002, "validation_status": "VALID"},
        {"guard_enabled": True, "budget_overshoot_seconds": 0.010, "validation_status": "VALID"},
        {"guard_enabled": False, "budget_overshoot_seconds": 0.300, "validation_status": "VALID"},
        {"guard_enabled": False, "budget_overshoot_seconds": 0.900, "validation_status": "INVALID"},
    ]
    res = audit_mod.summarize_pr186_guard_results(records)
    assert res["max_observed_overshoot_in_pr186_guarded"] == pytest.approx(0.010)
    assert res["max_observed_overshoot_in_pr186_unguarded"] == pytest.approx(0.900)
    assert res["solution_validity_rate"] == pytest.approx(0.75)


def test_summarize_pr186_guard_results_empty():
    res = audit_mod.summarize_pr186_guard_results([])
    assert res == {
        "max_observed_overshoot_in_pr186_guarded": 0.0,
        "max_observed_overshoot_in_pr186_unguarded": 0.0,
        "solution_validity_rate": 0.0,
    }


def test_summarize_pr186_guard_results_historical_data():
    res = audit_mod.summarize_pr186_guard_results(_load_pr186_results())
    assert res["max_observed_overshoot_in_pr186_guarded"] == 0.0
    assert res["max_observed_overshoot_in_pr186_unguarded"] == pytest.approx(0.7409, abs=1e-4)
    assert res["solution_validity_rate"] == 1.0


def _fake_audit_result(final_verdict):
    return {
        "pr_audited": 186,
        "head_sha_audited": "h" * 40,
        "base_sha_audited": "b" * 40,
        "final_verdict": final_verdict,
        "verdict_reasons": [f"sentetik gerekçe {final_verdict}"],
        "audit_wall_seconds": 0.0,
        "verdicts": dict(ALL_PASS_VERDICTS),
        "warnings": [{"id": "WARN-01", "title": "t", "finding": "f", "recommendation": "r"}],
        "max_observed_overshoot_in_pr186_guarded": 0.0,
        "max_observed_overshoot_in_pr186_unguarded": 0.7409,
        "solution_validity_rate": 1.0,
    }


@pytest.mark.parametrize(
    "final_verdict, expected_code",
    [("FAIL", 1), ("PASS_WITH_WARNINGS", 0), ("PASS", 0)],
)
def test_runner_exit_code(monkeypatch, tmp_path, final_verdict, expected_code):
    from scripts import run_p5_s4k_audit as run_mod

    json_out = tmp_path / "audit.json"
    md_out = tmp_path / "audit.md"
    monkeypatch.setattr(run_mod, "audit", lambda: _fake_audit_result(final_verdict))
    monkeypatch.setattr(run_mod, "JSON_OUT", json_out)
    monkeypatch.setattr(run_mod, "MD_OUT", md_out)

    assert run_mod.main() == expected_code
    assert json.loads(json_out.read_text(encoding="utf-8"))["final_verdict"] == final_verdict
    assert f"sentetik gerekçe {final_verdict}" in md_out.read_text(encoding="utf-8")
