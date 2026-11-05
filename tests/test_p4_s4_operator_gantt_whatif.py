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

def test_client_side_gantt_accessibility_and_division_by_zero(local_web_server):
    """Verify real application Gantt rendering via app.js: ARIA roles/labels, keyboard focus,
    zero/empty makespan without NaN/Infinity, bar width boundedness, and empty track badge."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(local_web_server)

        # 1. Solve real production example to test actual app.js renderAnalysis pipeline
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('.gantt-scroll') !== null")

        # 2. Inspect real Gantt scroller accessibility and focusability
        scroller = page.locator(".gantt-scroll").first
        assert scroller.get_attribute("role") == "region"
        assert scroller.get_attribute("aria-label") == "Görsel Gantt Çizelgesi"
        assert scroller.get_attribute("tabindex") == "0"

        # Focus scroller via keyboard
        scroller.focus()
        is_scroller_active = page.evaluate("() => document.activeElement === document.querySelector('.gantt-scroll')")
        assert is_scroller_active is True

        # 3. Inspect real Gantt job blocks: role, tabindex, aria-label, bounded width, no NaN/Infinity
        blocks = page.locator(".gantt-block").all()
        assert len(blocks) > 0
        for b in blocks:
            assert b.get_attribute("role") == "img"
            assert b.get_attribute("tabindex") == "0"
            label = b.get_attribute("aria-label")
            assert label and len(label.strip()) > 0
            style_left = b.evaluate("el => el.style.left")
            style_width = b.evaluate("el => el.style.width")
            assert "NaN" not in style_left and "Infinity" not in style_left
            assert "NaN" not in style_width and "Infinity" not in style_width
            # Bounded width check: 0% <= left <= 100%, 0% <= width <= 100%
            left_val = float(style_left.rstrip("%"))
            width_val = float(style_width.rstrip("%"))
            assert 0.0 <= left_val <= 100.0
            assert 0.0 <= width_val <= 100.0
            assert left_val + width_val <= 100.01  # No overflow beyond 100%

        # First block keyboard focus check
        first_block = blocks[0]
        first_block.focus()
        is_block_active = page.evaluate("() => document.activeElement === document.querySelector('.gantt-block')")
        assert is_block_active is True

        # 4. Regression test on real app.js renderAnalysis with zero makespan and empty machine track
        # Tests that app.js handles makespan=0 and empty sequence without division by zero, NaN%, or overflow
        eval_script = r"""
        () => {
            const mockPacket = {
                problem: {
                    problem_type: "parallel_machine_scheduling",
                    jobs: ["JOB_ZERO_DUR"],
                    machines: ["M_EMPTY", "M_ACTIVE"]
                },
                analysis: {
                    validation_status: "VALID",
                    optimality_status: "PROVEN_MODEL_OPTIMUM",
                    objective_name: "min_makespan",
                    objective_value: 0,
                    summary: ["Sıfır makespan ve boş makine regresyon denemesi."],
                    metrics: {
                        makespan: 0,
                        jobs: [{job: "JOB_ZERO_DUR", machine: "M_ACTIVE", start: 0, finish: 0, duration: 0}],
                        machines: [
                            {machine: "M_EMPTY", sequence: [], maintenance_windows: []},
                            {machine: "M_ACTIVE", sequence: [{job: "JOB_ZERO_DUR", start: 0, finish: 0, duration: 0}], maintenance_windows: []}
                        ]
                    }
                }
            };
            const container = document.createElement('div');
            container.id = 'zero-makespan-regression-container';
            document.body.appendChild(container);
            renderAnalysis(container, mockPacket);

            const emptyTrack = container.querySelector('.gantt-track[aria-label*="Boşta"]');
            const emptyBadge = container.querySelector('.gantt-empty-track');
            const zeroBar = container.querySelector('.gantt-block');

            // Also test clamping when makespan is 0 or smaller than duration (prevent 1000% overflow)
            const clampContainer = document.createElement('div');
            document.body.appendChild(clampContainer);
            renderAnalysis(clampContainer, {
                problem: {
                    problem_type: "parallel_machine_scheduling",
                    jobs: ["JOB_OVER"],
                    machines: ["M1"]
                },
                analysis: {
                    validation_status: "VALID",
                    optimality_status: "PROVEN_MODEL_OPTIMUM",
                    objective_name: "min_makespan",
                    objective_value: 0,
                    summary: ["Sınır testi"],
                    metrics: {
                        makespan: 1,
                        jobs: [{job: "JOB_OVER", machine: "M1", start: 0, finish: 10, duration: 10}],
                        machines: [
                            {machine: "M1", sequence: [{job: "JOB_OVER", start: 0, finish: 10, duration: 10}], maintenance_windows: []}
                        ]
                    }
                }
            });
            const clampedBar = clampContainer.querySelector('.gantt-block');

            return {
                hasEmptyTrack: emptyTrack !== null,
                emptyTrackLabel: emptyTrack ? emptyTrack.getAttribute('aria-label') : null,
                hasEmptyBadge: emptyBadge !== null,
                emptyBadgeText: emptyBadge ? emptyBadge.textContent : null,
                zeroBarLeft: zeroBar ? zeroBar.style.left : null,
                zeroBarWidth: zeroBar ? zeroBar.style.width : null,
                clampedBarWidth: clampedBar ? clampedBar.style.width : null,
                htmlText: container.innerHTML
            };
        }
        """
        zero_res = page.evaluate(eval_script)
        assert zero_res["hasEmptyTrack"] is True
        assert "M_EMPTY (Boşta / Atama Yok)" in zero_res["emptyTrackLabel"]
        assert zero_res["hasEmptyBadge"] is True
        assert "Boşta (Atama Yok)" in zero_res["emptyBadgeText"]
        assert "NaN" not in zero_res["zeroBarLeft"] and "Infinity" not in zero_res["zeroBarLeft"]
        assert "NaN" not in zero_res["zeroBarWidth"] and "Infinity" not in zero_res["zeroBarWidth"]
        # Bar width must not overflow (0% <= width <= 100%, never 1000%)
        zero_w = float(zero_res["zeroBarWidth"].rstrip("%"))
        assert 0.0 <= zero_w <= 100.0
        clamped_w = float(zero_res["clampedBarWidth"].rstrip("%"))
        assert 0.0 <= clamped_w <= 100.0
        assert zero_res["clampedBarWidth"] == "100%"
        assert "NaN" not in zero_res["htmlText"] and "Infinity" not in zero_res["htmlText"]

        browser.close()


def test_browser_whatif_input_validation_negative_scenarios(local_web_server, client):
    """Playwright E2E test verifying client-side fail-closed What-If validation on real DOM
    and server-side validation preservation.
    Covers empty string, whitespace, negative, zero-forbidden fields, and invalid ranges."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        scenario_requests = []
        page.on("request", lambda req: scenario_requests.append(req.url) if "/decision/scenario" in req.url else None)

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#run-scenario') !== null")

        output = page.locator("#scenario-output")

        # 1. due_date: Empty string -> must not silently become 0!
        page.locator("#scenario-type").select_option("due_date")
        page.locator("#scenario-sched-param").fill("")
        page.locator("#run-scenario").click()
        assert "Teslim tarihi boş bırakılamaz" in output.inner_text()
        assert "message error" in output.locator("p").first.get_attribute("class")

        # 1b. due_date: Whitespace string -> must not silently become 0!
        page.locator("#scenario-sched-param").fill("    ")
        page.locator("#run-scenario").click()
        assert "Teslim tarihi boş bırakılamaz" in output.inner_text()

        # 1c. due_date: Negative number -> must be rejected
        page.locator("#scenario-sched-param").fill("-10")
        page.locator("#run-scenario").click()
        assert "negatif olmayan geçerli bir sayı" in output.inner_text()

        # 2. setup_time: Empty string -> must not silently become 0!
        page.locator("#scenario-type").select_option("setup_time")
        page.locator("#scenario-sched-param").fill("")
        page.locator("#run-scenario").click()
        assert "Hazırlık (setup) süresi boş bırakılamaz" in output.inner_text()

        # 2b. setup_time: Whitespace string -> rejected
        page.locator("#scenario-sched-param").fill("   ")
        page.locator("#run-scenario").click()
        assert "Hazırlık (setup) süresi boş bırakılamaz" in output.inner_text()

        # 2c. setup_time: Negative number -> rejected
        page.locator("#scenario-sched-param").fill("-5")
        page.locator("#run-scenario").click()
        assert "negatif olmayan geçerli bir sayı" in output.inner_text()

        # 3. priority_weight: Zero is FORBIDDEN (> 0)!
        page.locator("#scenario-type").select_option("priority_weight")
        page.locator("#scenario-sched-param").fill("0")
        page.locator("#run-scenario").click()
        assert "pozitif geçerli bir sayı olmalıdır (> 0)" in output.inner_text()

        # 3b. priority_weight: Negative number -> rejected
        page.locator("#scenario-sched-param").fill("-1")
        page.locator("#run-scenario").click()
        assert "pozitif geçerli bir sayı olmalıdır (> 0)" in output.inner_text()

        # 3c. priority_weight: Empty -> rejected
        page.locator("#scenario-sched-param").fill("")
        page.locator("#run-scenario").click()
        assert "Öncelik ağırlığı boş bırakılamaz" in output.inner_text()

        # 4. duration: Zero is FORBIDDEN (> 0)!
        page.locator("#scenario-type").select_option("duration")
        page.locator("#scenario-sched-param").fill("0")
        page.locator("#run-scenario").click()
        assert "İşlem süresi pozitif geçerli bir sayı olmalıdır (> 0)" in output.inner_text()

        # 4b. duration: Empty -> rejected
        page.locator("#scenario-sched-param").fill("  ")
        page.locator("#run-scenario").click()
        assert "İşlem süresi boş bırakılamaz" in output.inner_text()

        # 5. maintenance_window: Empty start/end
        page.locator("#scenario-type").select_option("maintenance_window")
        page.locator("#scenario-maint-start").fill("")
        page.locator("#scenario-maint-end").fill("")
        page.locator("#run-scenario").click()
        assert "Bakım başlangıç ve bitiş alanları boş bırakılamaz" in output.inner_text()

        # 5b. maintenance_window: end <= start (reverse range)
        page.locator("#scenario-maint-start").fill("25")
        page.locator("#scenario-maint-end").fill("10")
        page.locator("#run-scenario").click()
        assert "0 <= Başlangıç < Bitiş" in output.inner_text()

        # 5c. maintenance_window: end == start (empty window)
        page.locator("#scenario-maint-start").fill("15")
        page.locator("#scenario-maint-end").fill("15")
        page.locator("#run-scenario").click()
        assert "0 <= Başlangıç < Bitiş" in output.inner_text()

        # 5d. maintenance_window: negative start
        page.locator("#scenario-maint-start").fill("-5")
        page.locator("#scenario-maint-end").fill("15")
        page.locator("#run-scenario").click()
        assert "0 <= Başlangıç < Bitiş" in output.inner_text()

        # 6. NaN / Infinity / non-numeric text in parameter fields
        page.locator("#scenario-type").select_option("due_date")
        page.evaluate("() => { document.querySelector('#scenario-sched-param').type = 'text'; }")
        for invalid_token in ["abc", "NaN", "Infinity", "-Infinity"]:
            page.locator("#scenario-sched-param").fill(invalid_token)
            page.locator("#run-scenario").click()
            assert "negatif olmayan geçerli bir sayı" in output.inner_text()

        page.locator("#scenario-type").select_option("maintenance_window")
        page.evaluate("""() => {
            document.querySelector('#scenario-maint-start').type = 'text';
            document.querySelector('#scenario-maint-end').type = 'text';
        }""")
        for invalid_token in ["NaN", "Infinity", "1.5", "abc"]:
            page.locator("#scenario-maint-start").fill(invalid_token)
            page.locator("#scenario-maint-end").fill("20")
            page.locator("#run-scenario").click()
            assert "0 <= Başlangıç < Bitiş" in output.inner_text()

        # Verify client-side validation blocked all invalid requests from reaching the server
        assert len(scenario_requests) == 0

        browser.close()

    # 7. Server-side validation preservation check (defense in depth)
    raw_prob = ms.load_scenario("mfg_scenario_a_shift_maintenance")
    for bad_op in [
        {"type": "maintenance_window", "machine": "CNC_01", "start": 20, "end": 10},
        {"type": "maintenance_window", "machine": "CNC_01", "start": -5, "end": 10},
        {"type": "due_date", "job": "JOB_GEAR_01", "due_date": -1},
        {"type": "priority_weight", "job": "JOB_GEAR_01", "weight": 0},
        {"type": "priority_weight", "job": "JOB_GEAR_01", "weight": -2},
        {"type": "duration", "job": "JOB_GEAR_01", "machine": "CNC_01", "duration": 0},
        {"type": "setup_time", "from_family": "JOB_GEAR_01", "to_family": "JOB_SHAFT_02", "setup_time": -3},
    ]:
        resp = client.post("/v1/decision/scenario", json={"problem": raw_prob, "solver": "cp_sat", "operation": bad_op})
        assert resp.status_code in (400, 422), f"Expected 400/422 for {bad_op}, got {resp.status_code}"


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
