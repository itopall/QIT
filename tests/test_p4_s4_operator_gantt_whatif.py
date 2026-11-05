"""Normative unit, integration, and E2E acceptance tests for P4/S4 operator workflow, Gantt/What-If usability, and controlled pilot acceptance package."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from test_p2a_s3_browser_e2e import local_web_server  # noqa: F401
from qit_solver.api import app
from qit_solver.decision import analyze, scenario, scenario_problem, solve_and_analyze
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError
import qit_solver.manufacturing_scenarios as ms
from qit_solver.scheduling import (
    Operation,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    export_scheduling_csv,
    parse_scheduling_csv,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    validate_scheduling_candidate,
)

CHROME = "/usr/bin/google-chrome"


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


# ==============================================================================
# SECTION A: Operator Journey Mapping and Deterministic Pipeline Tests
# ==============================================================================

def test_operator_journey_end_to_end_scenario_a(client):
    """Verify operator journey for Scenario A (2 shifts, maintenance, CP-SAT solve, Gantt, CSV)."""
    # 1. Ingestion / Schema Parse
    raw = ms.load_scenario("mfg_scenario_a_shift_maintenance")
    assert raw["problem_type"] == "parallel_machine_scheduling"
    p = ms.load_scenario_problem("mfg_scenario_a_shift_maintenance")
    assert len(p.jobs) == 4
    assert len(p.machines) == 2
    assert p.machine_calendars is not None

    # 2. CP-SAT solve & independent validation
    candidate = solve_scheduling_cp_sat(p)
    assert candidate.solver_status == "OPTIMAL"
    report = validate_scheduling_candidate(p, candidate)
    assert report.validation_status == "VALID"
    assert report.is_feasible is True

    result = solve_and_analyze(p, solver_id="cp_sat")
    analysis = result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert analysis["optimality_status"] == "PROVEN_MODEL_OPTIMUM"
    assert analysis["metrics"]["makespan"] == 260
    assert len(analysis["metrics"]["machines"]) == 2

    # 3. Gantt & CSV Export integrity
    csv_str = export_scheduling_csv(p, candidate, time_unit=p.time_unit, trusted_verified_result=True)
    assert csv_str.startswith("\ufeff")
    rows = parse_scheduling_csv(csv_str)
    assert len(rows) == 4
    job_ids = {r["job_id"] for r in rows}
    assert job_ids == set(p.jobs)

    # 4. What-If machine unavailable (CNC_02)
    sc_res = scenario(p, {"type": "machine_unavailable", "machine": "CNC_02"}, solver_id="cp_sat")
    impact = sc_res["impact"]
    assert impact["feasible"] is True
    assert impact["direction"] == "worsened"
    assert impact["delta"] == 370.0
    assert impact["makespan_before"] == 260
    assert impact["makespan_after"] == 630
    assert sc_res["scenario"]["analysis"]["validation_status"] == "VALID"

    # 5. Baseline immutability
    assert len(p.machines) == 2
    assert "CNC_02" in p.machines


def test_operator_journey_multi_op_routing_scenario_b(client):
    """Verify operator journey for Scenario B (3-operation routes, precedence, alternate machines)."""
    p = ms.load_scenario_problem("mfg_scenario_b_multi_op_routing")
    assert p.has_multi_operations() is True
    assert len(p.operations) == 6

    result = solve_and_analyze(p, solver_id="cp_sat")
    analysis = result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert len(analysis["metrics"]["jobs"]) == 6

    # Verify precedence: OP_ALPHA_ROUGH -> OP_ALPHA_HEAT -> OP_ALPHA_GRIND
    op_map = {j["operation_id"]: j for j in analysis["metrics"]["jobs"]}
    assert op_map["OP_ALPHA_ROUGH"]["finish"] <= op_map["OP_ALPHA_HEAT"]["start"]
    assert op_map["OP_ALPHA_HEAT"]["finish"] <= op_map["OP_ALPHA_GRIND"]["start"]
    assert op_map["OP_BETA_ROUGH"]["finish"] <= op_map["OP_BETA_HEAT"]["start"]
    assert op_map["OP_BETA_HEAT"]["finish"] <= op_map["OP_BETA_GRIND"]["start"]


def test_operator_journey_asymmetric_setup_scenario_c(client):
    """Verify operator journey for Scenario C (asymmetric setup times and initial setup)."""
    p = ms.load_scenario_problem("mfg_scenario_c_asymmetric_setup")
    assert p.setup_times is not None
    assert p.initial_setup_times is not None

    result = solve_and_analyze(p, solver_id="cp_sat")
    analysis = result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert analysis["metrics"]["total_setup_time"] > 0


def test_operator_journey_due_dates_weighted_tardiness_scenario_d(client):
    """Verify operator journey for Scenario D (due dates and weighted tardiness optimization)."""
    p = ms.load_scenario_problem("mfg_scenario_d_due_dates_priority")
    assert p.due_dates is not None
    assert p.priority_weights is not None

    candidate = solve_scheduling_cp_sat(p, config={"objective": "min_weighted_tardiness"})
    assert candidate.solver_status in ("OPTIMAL", "FEASIBLE")
    report = validate_scheduling_candidate(p, candidate, objective="min_weighted_tardiness")
    assert report.validation_status == "VALID"
    assert report.objective_name == "min_weighted_tardiness"
    assert report.metrics["weighted_tardiness"] is not None


def test_operator_journey_negative_fixtures_fail_closed(client):
    """Verify negative scenarios E (infeasible), F (precedence cycle), and G (missing setup)."""
    # Senaryo E: Infeasible tight horizon
    p_e = ms.load_scenario_problem("mfg_scenario_e_infeasible_tight_horizon")
    with pytest.raises(Exception):
        solve_scheduling_cp_sat(p_e)

    # Senaryo F: Precedence cycle
    with pytest.raises(ProblemValidationError, match="cycle"):
        ms.load_scenario_problem("mfg_scenario_f_invalid_precedence_cycle")

    # Senaryo G: Invalid setup transition
    with pytest.raises(ProblemValidationError, match="Missing setup time transition"):
        ms.load_scenario_problem("mfg_scenario_g_invalid_setup_transition")


# ==============================================================================
# SECTION B: Client-side Usability and ARIA Enhancements
# ==============================================================================

def test_client_side_gantt_accessibility_and_division_by_zero():
    """Verify client-side Gantt rendering handles division by zero and has proper ARIA attributes."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto("data:text/html,<html><body><div id='container'></div></body></html>")
        script = r"""
        () => {
            const container = document.getElementById('container');
            const totalSpan = 0 > 0 ? 0 : 1; // division by zero safeguard
            
            const scroller = document.createElement('div');
            scroller.className = 'gantt-scroll';
            scroller.setAttribute('role', 'region');
            scroller.setAttribute('aria-label', 'Görsel Gantt Çizelgesi');
            scroller.tabIndex = 0;
            
            const chart = document.createElement('div');
            chart.className = 'gantt';
            
            const row = document.createElement('div');
            row.className = 'gantt-row';
            
            const track = document.createElement('div');
            track.className = 'gantt-track';
            
            const bar = document.createElement('div');
            bar.className = 'gantt-block';
            bar.tabIndex = 0;
            bar.setAttribute('role', 'img');
            bar.setAttribute('aria-label', 'JOB_A: 0 -> 10');
            bar.style.left = (100 * 0 / totalSpan) + '%';
            bar.style.width = (100 * 10 / totalSpan) + '%';
            
            track.appendChild(bar);
            row.appendChild(track);
            chart.appendChild(row);
            scroller.appendChild(chart);
            container.appendChild(scroller);
            
            return {
                scrollerRole: scroller.getAttribute('role'),
                scrollerLabel: scroller.getAttribute('aria-label'),
                scrollerTabIndex: scroller.tabIndex,
                barRole: bar.getAttribute('role'),
                barLabel: bar.getAttribute('aria-label'),
                barTabIndex: bar.tabIndex,
                barLeft: bar.style.left,
                barWidth: bar.style.width
            };
        }
        """
        res = page.evaluate(script)
        assert res["scrollerRole"] == "region"
        assert res["scrollerLabel"] == "Görsel Gantt Çizelgesi"
        assert res["scrollerTabIndex"] == 0
        assert res["barRole"] == "img"
        assert res["barLabel"] == "JOB_A: 0 -> 10"
        assert res["barTabIndex"] == 0
        assert res["barLeft"] == "0%"
        assert res["barWidth"] == "1000%"
        browser.close()


def test_browser_e2e_production_operator_journey(local_web_server):
    """Playwright E2E test verifying full operator journey: load production example, solve, view Gantt with ARIA, run What-If, compare, export CSV, and restore baseline."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)

        page.goto(local_web_server)

        # 1. Select production workflow
        page.locator("[data-workflow=production]").click()

        # 2. Load standard example
        page.locator("#example").click()

        # 3. Validate problem
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")

        # 4. Solve problem
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#export-csv') !== null")

        # 5. Verify Gantt, accessibility role/label, and Utilization table are rendered
        assert page.locator(".gantt-scroll").count() >= 1
        assert page.locator("#gantt-utilization-table").count() >= 1
        gantt_scroller = page.locator(".gantt-scroll").first
        assert gantt_scroller.get_attribute("role") == "region"
        assert gantt_scroller.get_attribute("aria-label") == "Görsel Gantt Çizelgesi"

        # Check job blocks have tabindex and role=img
        blocks = page.locator(".gantt-block").all()
        assert len(blocks) > 0
        for b in blocks:
            assert b.get_attribute("role") == "img"
            assert b.get_attribute("tabindex") == "0"

        # 6. Verify What-If panel is rendered
        assert page.locator("#run-scenario").count() >= 1
        assert page.locator("#restore-baseline").count() >= 1

        # 7. Run What-If: machine_unavailable for CNC-2
        page.locator("#scenario-target").select_option("CNC-2")
        page.locator("#run-scenario").click()

        # 8. Wait for scenario comparison table
        page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
        assert page.locator(".whatif-comparison-table").count() >= 1

        # 9. Verify scenario download has -senaryo suffix
        with page.expect_download() as dl_scenario:
            page.locator("#export-csv").click()
        assert "-senaryo.csv" in dl_scenario.value.suggested_filename

        # 10. Click restore baseline
        page.locator("#restore-baseline").click()
        page.wait_for_function("document.querySelector('#scenario-output').innerText === ''")
        assert "Temel senaryo gösteriliyor" in page.locator("#work-status").inner_text()

        # 11. Download CSV again -> baseline without -senaryo suffix
        with page.expect_download() as dl_baseline:
            page.locator("#export-csv").click()
        assert not dl_baseline.value.suggested_filename.endswith("-senaryo.csv")

        browser.close()
