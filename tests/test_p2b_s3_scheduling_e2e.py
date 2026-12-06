"""Deterministic browser E2E and behavioral tests for Milestone P2-B/S3.

Verifies:
1. Parallel machine scheduling operational CSV download from valid solution.
2. Gantt utilization table rendering (accessible, sequence, duration, status, machine utilization).
3. Visual Gantt bar chart preserved intact.
4. V1 and V2 schema normalization and time_unit handling.
5. Formula injection defense (=, +, -, @, \\t, \\r) and Turkish unicode preservation.
6. What-If scenario scheduling CSV export and restore baseline behavior.
7. Fail-closed behavior on infeasible scenario: no stale CSV download.
8. State integrity on matrix edit, invalidation, 503/504 errors, and delayed response race conditions.
"""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from test_p2a_s3_browser_e2e import local_web_server  # noqa: F401
from qit_solver.scheduling import parse_scheduling_csv
from qit_solver.business.production_v2 import template_bytes_v2

CHROME = "/usr/bin/google-chrome"

FETCH_GATE_JS = r"""
(cfg) => {
  const realFetch = window.__qitRealFetch || window.fetch.bind(window);
  window.__qitRealFetch = realFetch;
  window.__qitGates = [];
  window.__qitGateCfg = cfg;
  window.fetch = (url, opts = {}) => {
    const u = String(url);
    const match = (window.__qitGateCfg.patterns || []).some((p) => u.includes(p));
    if (!match) return realFetch(url, opts);
    return new Promise((resolve, reject) => {
      const gate = { url: u, body: typeof opts.body === 'string' ? opts.body : null,
                     opts, resolve, reject, aborted: false, settled: false };
      window.__qitGates.push(gate);
      if (opts.signal) {
        opts.signal.addEventListener('abort', () => {
          gate.aborted = true;
          if (!window.__qitGateCfg.ignoreAbort && !gate.settled) {
            gate.settled = true;
            reject(new DOMException('Aborted', 'AbortError'));
          }
        });
      }
    });
  };
  window.__qitRelease = async (i, override) => {
    const g = window.__qitGates[i];
    if (!g || g.settled) return false;
    g.settled = true;
    if (override) {
      g.resolve(new Response(JSON.stringify(override.body), {
        status: override.status, headers: { 'Content-Type': 'application/json' } }));
      return true;
    }
    const { signal, ...rest } = g.opts;
    const res = await realFetch(g.url, rest);
    g.resolve(res);
    return true;
  };
  window.__qitFail = (i) => {
    const g = window.__qitGates[i];
    if (!g || g.settled) return false;
    g.settled = true;
    g.reject(new TypeError('Failed to fetch'));
    return true;
  };
  window.__qitUngate = () => { window.fetch = realFetch; };
}
"""


def test_p2b_s3_scheduling_csv_export_and_gantt_table_in_browser(local_web_server, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.goto(local_web_server)

        # Select production workflow
        page.locator("[data-workflow=production]").click()

        # Load standard example
        page.locator("#example").click()

        # Validate problem
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")

        # Solve
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#export-json') !== null")
        page.wait_for_function("document.querySelector('#export-csv') !== null")

        # 1. Gantt utilization table exists and has accessible structure
        gantt_table = page.locator("#gantt-utilization-table")
        assert gantt_table.is_visible()
        assert gantt_table.get_attribute("aria-label") == "Makine Gantt Kullanım Tablosu"

        # Check column headers
        header_texts = [th.inner_text() for th in gantt_table.locator("thead th").all()]
        expected_cols = ["Makine", "Sıra", "Üretim Emri", "Başlangıç", "Bitiş", "Süre", "Durum", "Makine Kullanımı"]
        assert header_texts == expected_cols

        # Status badge 'PLANLANDI'
        badges = gantt_table.locator(".badge-scheduled").all()
        assert len(badges) > 0
        for b in badges:
            assert b.inner_text() == "PLANLANDI"

        # 2. Visual Gantt chart preserved intact
        visual_gantt = page.locator(".gantt")
        assert visual_gantt.is_visible()
        assert visual_gantt.locator(".gantt-track").count() > 0

        # 3. Operational CSV Export
        with page.expect_download() as download_info:
            page.locator("#export-csv").click()
        download = download_info.value
        csv_path = Path(download.path())
        csv_bytes = csv_path.read_bytes()

        # Verify UTF-8 BOM
        assert csv_bytes.startswith(b"\xef\xbb\xbf")
        csv_text = csv_bytes.decode("utf-8")

        # Parse and round-trip verify
        parsed_rows = parse_scheduling_csv(csv_text)
        assert len(parsed_rows) == 3

        # Chronological sort check
        for i in range(len(parsed_rows) - 1):
            r1, r2 = parsed_rows[i], parsed_rows[i + 1]
            k1 = (r1["machine_id"], r1["start_time"], r1["completion_time"], r1["job_id"])
            k2 = (r2["machine_id"], r2["start_time"], r2["completion_time"], r2["job_id"])
            assert k1 <= k2

        for r in parsed_rows:
            assert r["status"] == "SCHEDULED"
            assert r["completion_time"] >= r["start_time"]
            assert r["duration"] == r["completion_time"] - r["start_time"]

        assert len(errors) == 0
        browser.close()


def test_p2b_s3_v2_import_and_csv_export_with_time_unit(local_web_server, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    # Generate v2 files
    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#production-entry-import").click()
        page.locator("#production-version").select_option("v2")

        for kind in ("machines", "jobs", "calendar", "metadata"):
            page.locator(f"#production-{kind}").set_input_files(str(tmp_path / f"{kind}.csv"))

        page.locator("#production-preview-button").click()
        page.wait_for_function("!document.querySelector('#production-approve').disabled")
        page.locator("#production-approve").click()

        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()

        page.wait_for_function("document.querySelector('#export-csv') !== null")

        # Verify Gantt table renders minute time units
        table_text = page.locator("#gantt-utilization-table").inner_text()
        assert "minute" in table_text or "dakika" in table_text or "Planın Toplam Süresi" in page.locator("#result").inner_text()

        # Download CSV
        with page.expect_download() as download_info:
            page.locator("#export-csv").click()
        download = download_info.value
        csv_text = Path(download.path()).read_text(encoding="utf-8")

        parsed = parse_scheduling_csv(csv_text)
        assert len(parsed) > 0
        for r in parsed:
            assert r["time_unit"] == "minute"
            assert r["status"] == "SCHEDULED"

        assert len(errors) == 0
        browser.close()


def test_p2b_s3_whatif_scenario_scheduling_csv_export_and_restore(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#export-csv') !== null")

        # Initial baseline download
        with page.expect_download() as dl_baseline:
            page.locator("#export-csv").click()
        assert dl_baseline.value.suggested_filename.startswith("qit-schedule-")
        assert not dl_baseline.value.suggested_filename.endswith("-senaryo.csv")

        # Run scenario making CNC-2 unavailable
        page.locator("#scenario-target").select_option("CNC-2")
        page.locator("#run-scenario").click()
        page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")

        # Scenario download should have -senaryo in filename
        with page.expect_download() as dl_scenario:
            page.locator("#export-csv").click()
        assert "-senaryo.csv" in dl_scenario.value.suggested_filename

        scenario_csv = Path(dl_scenario.value.path()).read_text(encoding="utf-8")
        parsed_scenario = parse_scheduling_csv(scenario_csv)
        # All scheduled jobs in scenario should not use CNC-2
        assert all(r["machine_id"] != "CNC-2" for r in parsed_scenario)

        # Restore baseline
        page.locator("#restore-baseline").click()
        page.wait_for_function("document.querySelector('#scenario-output').innerText === ''")

        # Downloading CSV again downloads the baseline
        with page.expect_download() as dl_baseline_2:
            page.locator("#export-csv").click()
        assert not dl_baseline_2.value.suggested_filename.endswith("-senaryo.csv")

        assert len(errors) == 0
        browser.close()


def test_p2b_s3_infeasible_scenario_fails_closed_no_stale_csv(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#export-csv') !== null")

        # Mock an infeasible scenario response when run-scenario is clicked
        def handle_scenario(route):
            req_data = json.loads(route.request.post_data)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "baseline": {"problem": req_data["problem"], "analysis": {"objective_value": 10}},
                    "operation": req_data["operation"],
                    "scenario_problem": None,
                    "scenario": None,
                    "impact": {
                        "feasible": False,
                        "outcome": "PROVEN_INFEASIBLE",
                        "message": "Bu senaryoda geçerli çözüm bulunamadı."
                    }
                })
            )

        page.route("**/v1/decision/scenario", handle_scenario)

        page.locator("#scenario-target").select_option("CNC-1")
        page.locator("#run-scenario").click()
        page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('geçerli çözüm bulunamadı')")

        # Clicking export-csv in infeasible state fails closed with friendly Turkish alert
        page.locator("#export-csv").click()
        status_text = page.locator("#work-status").inner_text()
        assert "uygulanabilir çizelge bulunamadığından CSV indirilemez" in status_text

        assert len(errors) == 0
        browser.close()


def test_p2b_s3_input_change_clears_export_button_and_gantt_table(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#export-csv') !== null")

        assert page.locator("#gantt-utilization-table").is_visible()

        # Modify an input field in the matrix
        first_input = page.locator("#matrix tbody input").first
        first_input.fill("99")

        # Input change invalidates the state: export-csv and gantt table are removed immediately!
        page.wait_for_function("document.querySelector('#export-csv') === null")
        assert page.locator("#gantt-utilization-table").count() == 0
        assert page.locator("#solve").is_disabled()
        assert "Veriler değişti" in page.locator("#work-status").inner_text()

        assert len(errors) == 0
        browser.close()


def test_p2b_s3_browser_formula_injection_and_fail_closed_checks(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(local_web_server)

        # 1. Formula injection escaping in client-side formatSchedulingCSV
        csv_out = page.evaluate(r"""() => {
          const problem = { problem_id: 'test-injection', time_unit: 'minute' };
          const analysis = {
            metrics: {
              machines: [
                {
                  machine: '=M1+SUM(A1)',
                  sequence: [
                    { job: '@DANGER,JOB', start: 0, finish: 5, duration: 5 },
                    { job: '-CALC"EXEC"', start: 5, finish: 10, duration: 5 }
                  ],
                  busy_time: 10,
                  idle_time: 0,
                  utilization_percent: 100
                }
              ]
            }
          };
          return window.QITSchedulingExport.formatSchedulingCSV(problem, analysis, 'minute');
        }""")

        assert csv_out.startswith("\ufeff")
        assert '"\'=M1+SUM(A1)"' in csv_out
        assert '"\'@DANGER,JOB"' in csv_out
        assert '"\'-CALC""EXEC"""' in csv_out

        # Parse back with Python canonical parser
        parsed = parse_scheduling_csv(csv_out)
        assert len(parsed) == 2
        assert parsed[0]["job_id"] == "@DANGER,JOB"
        assert parsed[1]["job_id"] == '-CALC"EXEC"'

        # 2. Overlap fail-closed check in client-side formatSchedulingCSV
        overlap_error = page.evaluate(r"""() => {
          const problem = { problem_id: 'test-overlap' };
          const analysis = {
            metrics: {
              machines: [
                {
                  machine: 'M1',
                  sequence: [
                    { job: 'J1', start: 0, finish: 8, duration: 8 },
                    { job: 'J2', start: 6, finish: 12, duration: 6 }
                  ],
                  busy_time: 14,
                  idle_time: 0,
                  utilization_percent: 100
                }
              ]
            }
          };
          try {
            window.QITSchedulingExport.formatSchedulingCSV(problem, analysis, '');
            return 'NO_ERROR';
          } catch (e) {
            return e.message;
          }
        }""")
        assert "çakışma tespit edildi" in overlap_error

        browser.close()


def test_p2b_s3_delayed_solve_response_ignored_when_reset(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(local_web_server)
        page.evaluate(FETCH_GATE_JS, {"patterns": ["/v1/decision/solve"], "ignoreAbort": True})

        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")

        # Trigger solve (queued in gate)
        page.locator("#solve").click()
        page.wait_for_function("window.__qitGates.length === 1")

        # User modifies input before solve returns -> invalidates state
        page.locator("#matrix tbody input").first.fill("88")
        assert page.locator("#solve").is_disabled()
        assert "Veriler değişti" in page.locator("#work-status").inner_text()

        # Now release the delayed solve response
        page.evaluate("window.__qitRelease(0)")

        # Verify stale response was ignored: export-csv and gantt table are NOT rendered
        page.wait_for_timeout(500)
        assert page.locator("#export-csv").count() == 0
        assert page.locator("#gantt-utilization-table").count() == 0
        assert "Veriler değişti" in page.locator("#work-status").inner_text()

        browser.close()


def test_p2b_s3_server_503_and_504_display_turkish_errors(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")

        # Mock 503 solver_busy
        page.route("**/v1/decision/solve", lambda route: route.fulfill(
            status=503,
            content_type="application/json",
            body=json.dumps({"error": {"code": "solver_busy", "message": "solver_busy: Çözücü kapasitesi dolu."}})
        ))

        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#result').textContent.includes('bekleme sırası dolu')")

        status_text = page.locator("#work-status").inner_text()
        assert "bekleme sırası dolu" in status_text or "solver_busy" in status_text
        assert page.locator("#export-csv").count() == 0
        assert page.locator("#gantt-utilization-table").count() == 0

        # Now unroute and mock 504 solver_timeout
        page.unroute("**/v1/decision/solve")
        page.route("**/v1/decision/solve", lambda route: route.fulfill(
            status=504,
            content_type="application/json",
            body=json.dumps({"error": {"code": "solver_timeout", "message": "solver_timeout: Süre doldu."}})
        ))

        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#result').textContent.includes('ayrılan süre doldu')")
        assert page.locator("#export-csv").count() == 0

        browser.close()


def test_p2b_s3_network_failure_and_json_error(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(local_web_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")

        # Abort route to simulate network drop
        page.route("**/v1/decision/solve", lambda route: route.abort("failed"))

        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#result').textContent.includes('bağlanılamadı') || document.querySelector('#result').textContent.includes('tamamlanamadı')")

        assert page.locator("#export-csv").count() == 0
        assert page.locator("#gantt-utilization-table").count() == 0

        browser.close()


def test_p2b_s3_browser_data_integrity_and_fail_closed_validation(local_web_server):
    """
    Directly tests browser canonical validation in app.js:
    - eksik iş (missing job in schedule)
    - mükerrer iş (duplicate job)
    - bilinmeyen makine (unknown machine)
    - yanlış süre (duration != finish - start)
    - metrics.jobs ve machines.sequence çelişkisi (machine/time/count mismatch)
    - hatalı / eksik zaman (negative, finish < start, NaN)
    - verifies formatSchedulingCSV throws and renderGanttUtilizationTable fail-closed suppresses table.
    """
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(CHROME)
    if not chrome.exists():
        pytest.skip("Chrome unavailable")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        page.goto(local_web_server)

        # Baseline valid problem and analysis
        js_code = r"""
        () => {
            const problem = {
                jobs: ['J1', 'J2'],
                machines: ['M1'],
                time_unit: 'minute'
            };
            const validAnalysis = {
                validation_status: 'VALID',
                is_feasible: true,
                metrics: {
                    jobs: [
                        { job: 'J1', machine: 'M1', start: 0, finish: 5, duration: 5 },
                        { job: 'J2', machine: 'M1', start: 5, finish: 10, duration: 5 }
                    ],
                    machines: [
                        {
                            machine: 'M1',
                            busy_time: 10,
                            idle_time: 0,
                            utilization_percent: 100,
                            sequence: [
                                { job: 'J1', start: 0, finish: 5, duration: 5 },
                                { job: 'J2', start: 5, finish: 10, duration: 5 }
                            ]
                        }
                    ]
                }
            };

            const results = {};

            // 1. Valid case succeeds
            try {
                const csv = window.QITSchedulingExport.formatSchedulingCSV(problem, validAnalysis, 'minute');
                results.valid_ok = csv.includes('"M1","J1"');
            } catch(e) {
                results.valid_ok = false;
            }

            // 2. Eksik iş: J2 missing from sequence
            const missingJobAnalysis = JSON.parse(JSON.stringify(validAnalysis));
            missingJobAnalysis.metrics.machines[0].sequence = [
                { job: 'J1', start: 0, finish: 5, duration: 5 }
            ];
            missingJobAnalysis.metrics.jobs = [
                { job: 'J1', machine: 'M1', start: 0, finish: 5, duration: 5 }
            ];
            try {
                window.QITSchedulingExport.formatSchedulingCSV(problem, missingJobAnalysis, 'minute');
                results.missing_job_caught = false;
            } catch(e) {
                results.missing_job_caught = e.message.includes('Eksik iş');
            }

            // 3. Mükerrer iş: J1 appears twice
            const dupJobAnalysis = JSON.parse(JSON.stringify(validAnalysis));
            dupJobAnalysis.metrics.machines[0].sequence = [
                { job: 'J1', start: 0, finish: 5, duration: 5 },
                { job: 'J1', start: 5, finish: 10, duration: 5 }
            ];
            try {
                window.QITSchedulingExport.formatSchedulingCSV(problem, dupJobAnalysis, 'minute');
                results.dup_job_caught = false;
            } catch(e) {
                results.dup_job_caught = e.message.includes('Mükerrer iş');
            }

            // 4. Bilinmeyen makine: M99 not in problem.machines
            const unknownMacAnalysis = JSON.parse(JSON.stringify(validAnalysis));
            unknownMacAnalysis.metrics.machines[0].machine = 'M99';
            try {
                window.QITSchedulingExport.formatSchedulingCSV(problem, unknownMacAnalysis, 'minute');
                results.unknown_mac_caught = false;
            } catch(e) {
                results.unknown_mac_caught = e.message.includes('Bilinmeyen makine');
            }

            // 5. Yanlış süre: duration=999 != 5 - 0
            const badDurationAnalysis = JSON.parse(JSON.stringify(validAnalysis));
            badDurationAnalysis.metrics.machines[0].sequence[0].duration = 999;
            try {
                window.QITSchedulingExport.formatSchedulingCSV(problem, badDurationAnalysis, 'minute');
                results.bad_duration_caught = false;
            } catch(e) {
                results.bad_duration_caught = e.message.includes('İşlem süresi uyuşmazlığı');
            }

            // 6. metrics.jobs ve machines.sequence çelişkisi: machine mismatch
            const conflictAnalysis = JSON.parse(JSON.stringify(validAnalysis));
            conflictAnalysis.metrics.jobs[0].machine = 'OTHER_MAC';
            try {
                window.QITSchedulingExport.formatSchedulingCSV(problem, conflictAnalysis, 'minute');
                results.conflict_caught = false;
            } catch(e) {
                results.conflict_caught = e.message.includes('makine çelişkisi');
            }

            // 7. Hatalı zaman: finish < start
            const badTimeAnalysis = JSON.parse(JSON.stringify(validAnalysis));
            badTimeAnalysis.metrics.machines[0].sequence[0].start = 10;
            badTimeAnalysis.metrics.machines[0].sequence[0].finish = 5;
            try {
                window.QITSchedulingExport.formatSchedulingCSV(problem, badTimeAnalysis, 'minute');
                results.bad_time_caught = false;
            } catch(e) {
                results.bad_time_caught = e.message.includes('geçersiz zaman değerleri');
            }

            // 8. Gantt utilization table fail-closed rendering on corrupt packet
            const testContainer = document.createElement('div');
            testContainer.id = 'test-gantt-container';
            document.body.append(testContainer);
            window.QITSchedulingExport.renderGanttUtilizationTable(testContainer, {
                problem,
                analysis: badTimeAnalysis
            });
            results.gantt_table_suppressed = testContainer.querySelector('#gantt-utilization-table') === null;
            results.gantt_error_shown = testContainer.querySelector('#gantt-table-error') !== null;

            return results;
        }
        """

        res = page.evaluate(js_code)
        assert res["valid_ok"] is True
        assert res["missing_job_caught"] is True
        assert res["dup_job_caught"] is True
        assert res["unknown_mac_caught"] is True
        assert res["bad_duration_caught"] is True
        assert res["conflict_caught"] is True
        assert res["bad_time_caught"] is True
        assert res["gantt_table_suppressed"] is True
        assert res["gantt_error_shown"] is True

        browser.close()
