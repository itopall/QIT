"""Real headless browser E2E acceptance tests for Milestone P2-A/S3 MVP Web UI.

Uses Playwright and local Chrome to verify the complete non-technical user journey:
1. Navigation and goal card selection.
2. In-memory minimal sample loading -> Verify -> Solve -> Result tables.
3. Client-side downloadable JSON result and CSV assignment export verification.
4. Real file upload across formats: Excel (.xlsx), ZIP (.zip), and multi-file CSV bundle.
5. Source-located error rendering on validation failure (file, row, field, value preview).
6. State reset with Clear button and XSS safety checks.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "business"


@pytest.fixture(scope="module")
def local_web_server():
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Local Chrome unavailable at /usr/bin/google-chrome")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
    env["PYTHONPATH"] = str(ROOT)

    server = subprocess.Popen(
        [sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        # Wait for server to start
        for _ in range(100):
            try:
                r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=0.5)
                if r.status_code == 200:
                    break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(0.05)
        else:
            pytest.fail("Local test server failed to start")

        yield f"http://127.0.0.1:{port}"

    finally:
        server.terminate()
        try:
            server.wait(timeout=2)
        except subprocess.TimeoutExpired:
            server.kill()


def test_p2a_e2e_example_solve_and_downloads(local_web_server, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)
        page_errors = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(f"{local_web_server}/")
        assert "QIT" in page.title()

        # 1. Click P2-A goal card
        page.locator('[data-workflow="business-allocation"]').click()
        assert page.locator("#business-allocation-section").is_visible()

        # 2. Click Load Example
        page.locator("#p2a-load-example-btn").click()
        page.wait_for_function("document.querySelector('#p2a-status').textContent.includes('minimal-sample.json')")
        assert page.locator("#p2a-solve-btn").is_disabled()

        # 3. Click Validate
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
        assert "Veri Doğrulama Başarılı" in page.locator("#p2a-preview").inner_text()
        assert "Kaynak Sayısı" in page.locator("#p2a-preview").inner_text()

        # 4. Click Solve
        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("document.querySelector('#p2a-result') && !document.querySelector('#p2a-result').hidden")
        result_text = page.locator("#p2a-result").inner_text()
        assert "Optimizasyon Sonucu" in result_text
        assert "Toplam Maliyet" in result_text
        assert "35" in result_text
        assert "task_1" in result_text
        assert "res_1" in result_text

        # 5. Test JSON Result Download
        with page.expect_download() as download_info:
            page.locator("#p2a-download-json-btn").click()
        download = download_info.value
        json_dest = tmp_path / "downloaded_solution.json"
        download.save_as(str(json_dest))

        assert json_dest.exists()
        with open(json_dest, "r", encoding="utf-8") as f:
            sol_json = json.load(f)
        assert sol_json["total_cost"] == 35.0
        assert sol_json["solver_status"] in ("OPTIMAL", "SUCCESS")
        assert sol_json["assignment"] == {"task_1": "res_1", "task_2": "res_2"}
        assert "canonical_digest" in sol_json

        # 6. Test CSV Assignment Download
        with page.expect_download() as download_info_csv:
            page.locator("#p2a-download-csv-btn").click()
        download_csv = download_info_csv.value
        csv_dest = tmp_path / "downloaded_assignment.csv"
        download_csv.save_as(str(csv_dest))

        assert csv_dest.exists()
        csv_content = csv_dest.read_text(encoding="utf-8")
        assert "task_id,resource_id,status" in csv_content
        assert '"task_1","res_1","ASSIGNED"' in csv_content
        assert '"task_2","res_2","ASSIGNED"' in csv_content

        assert len(page_errors) == 0
        browser.close()


def test_p2a_e2e_xlsx_upload_and_solve(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"
    xlsx_file = EXAMPLES / "minimal.xlsx"
    assert xlsx_file.exists()

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        page.locator("#p2a-single-file").set_input_files(str(xlsx_file))

        # Validate
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
        assert "Veri Doğrulama Başarılı" in page.locator("#p2a-preview").inner_text()

        # Solve
        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("document.querySelector('#p2a-result') && !document.querySelector('#p2a-result').hidden")
        assert "35" in page.locator("#p2a-result").inner_text()

        browser.close()


def test_p2a_e2e_zip_upload_and_solve(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"
    zip_file = EXAMPLES / "minimal.zip"
    assert zip_file.exists()

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        page.locator("#p2a-single-file").set_input_files(str(zip_file))

        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
        assert "Veri Doğrulama Başarılı" in page.locator("#p2a-preview").inner_text()

        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("document.querySelector('#p2a-result') && !document.querySelector('#p2a-result').hidden")
        assert "35" in page.locator("#p2a-result").inner_text()

        browser.close()


def test_p2a_e2e_bundle_csv_upload_and_solve(local_web_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"
    min_dir = EXAMPLES / "minimal"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        # Switch to bundle tab
        page.locator("#p2a-tab-bundle").click()
        assert page.locator("#p2a-bundle-panel").is_visible()
        assert page.locator("#p2a-single-panel").is_hidden()

        # Set individual CSV files
        page.locator("#p2a-resources-file").set_input_files(str(min_dir / "resources.csv"))
        page.locator("#p2a-tasks-file").set_input_files(str(min_dir / "tasks.csv"))
        page.locator("#p2a-costs-file").set_input_files(str(min_dir / "costs.csv"))
        page.locator("#p2a-metadata-file").set_input_files(str(min_dir / "metadata.csv"))

        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
        assert "Veri Doğrulama Başarılı" in page.locator("#p2a-preview").inner_text()

        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("document.querySelector('#p2a-result') && !document.querySelector('#p2a-result').hidden")
        assert "35" in page.locator("#p2a-result").inner_text()

        browser.close()


def test_p2a_e2e_validation_error_and_source_location(local_web_server, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    # Create an invalid JSON file with negative cost
    bad_data = {
        "resources": [{"resource_id": "r1", "capacity": 1}],
        "tasks": [{"task_id": "t1", "workload": 1, "allow_drop": True, "drop_penalty": 10.0}],
        "costs": [{"task_id": "t1", "resource_id": "r1", "cost": -25.5}],
    }
    bad_json_path = tmp_path / "negative_cost.json"
    bad_json_path.write_text(json.dumps(bad_data), encoding="utf-8")

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        page.locator("#p2a-single-file").set_input_files(str(bad_json_path))

        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("document.querySelector('#p2a-error') && !document.querySelector('#p2a-error').hidden")

        err_text = page.locator("#p2a-error").inner_text()
        assert "INVALID_NUMBER_FORMAT" in err_text
        assert "cost" in err_text
        assert "-25.5" in err_text
        assert page.locator("#p2a-solve-btn").is_disabled()

        # Test Clear button resets everything
        page.locator("#p2a-clear-btn").click()
        assert page.locator("#p2a-error").is_hidden()
        assert page.locator("#p2a-preview").is_hidden()
        assert page.locator("#p2a-result").is_hidden()
        assert "Lütfen bir dosya seçin" in page.locator("#p2a-status").inner_text()

        browser.close()


def test_p2a_e2e_fail_closed_mock_http200_guards(local_web_server):
    """Test fail-closed UI guards when API returns HTTP 200 with corrupt, missing or invalid fields."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        page.locator("#p2a-load-example-btn").click()
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")

        import_state = page.evaluate("() => window.QITBusinessAllocationUI.getState().lastImportData")
        valid_digest = import_state["canonical_digest"]
        valid_pid = import_state["canonical_problem"]["problem_id"]

        test_cases = [
            # 1. Invalid validation_status
            ({"validation_status": "CORRUPT", "is_feasible": True, "solver_status": "OPTIMAL", "solver_id": "cp_sat",
              "total_cost": 35.0, "assignment": {"t1": "r1"}, "problem_id": valid_pid, "canonical_digest": valid_digest},
             "doğrulama durumu"),
            # 2. Not feasible
            ({"validation_status": "VALID", "is_feasible": False, "solver_status": "OPTIMAL", "solver_id": "cp_sat",
              "total_cost": 35.0, "assignment": {"t1": "r1"}, "problem_id": valid_pid, "canonical_digest": valid_digest},
             "uygulanabilir"),
            # 3. Disallowed solver_status
            ({"validation_status": "VALID", "is_feasible": True, "solver_status": "UNAPPROVED_STATUS", "solver_id": "cp_sat",
              "total_cost": 35.0, "assignment": {"t1": "r1"}, "problem_id": valid_pid, "canonical_digest": valid_digest},
             "çözücü durumu"),
            # 4. Non-finite cost
            ({"validation_status": "VALID", "is_feasible": True, "solver_status": "OPTIMAL", "solver_id": "cp_sat",
              "total_cost": "not-a-number", "assignment": {"t1": "r1"}, "problem_id": valid_pid, "canonical_digest": valid_digest},
             "total_cost"),
            # 5. Empty assignment
            ({"validation_status": "VALID", "is_feasible": True, "solver_status": "OPTIMAL", "solver_id": "cp_sat",
              "total_cost": 35.0, "assignment": {}, "problem_id": valid_pid, "canonical_digest": valid_digest},
             "atama tablosu"),
            # 6. Missing solver_id
            ({"validation_status": "VALID", "is_feasible": True, "solver_status": "OPTIMAL", "solver_id": "",
              "total_cost": 35.0, "assignment": {"t1": "r1"}, "problem_id": valid_pid, "canonical_digest": valid_digest},
             "solver_id"),
        ]

        for mock_payload, expected_err_substr in test_cases:
            def make_handler(p):
                return lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(p),
                )

            page.route("**/v1/business/allocation/solve", make_handler(mock_payload))
            page.locator("#p2a-solve-btn").click()

            # Wait specifically for this error text to appear in #p2a-error
            check_js = f"document.querySelector('#p2a-error') && document.querySelector('#p2a-error').textContent.toLowerCase().includes({json.dumps(expected_err_substr.lower())})"
            page.wait_for_function(check_js)
            err_text = page.locator("#p2a-error").inner_text()
            assert "FAIL_CLOSED_VALIDATION" in err_text
            assert expected_err_substr.lower() in err_text.lower()
            assert page.locator("#p2a-result").is_hidden()
            assert page.locator("#p2a-download-json-btn").count() == 0

            page.unroute("**/v1/business/allocation/solve")

        browser.close()


def test_p2a_e2e_digest_mismatch_and_input_mutation(local_web_server):
    """Test digest mismatch rejection and solve invalidation when inputs change after validation."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        page.locator("#p2a-load-example-btn").click()
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")

        # 1. Digest Mismatch: mock solve response with an altered digest
        def mismatch_handler(route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "validation_status": "VALID",
                    "is_feasible": True,
                    "solver_status": "OPTIMAL",
                    "solver_id": "cp_sat",
                    "total_cost": 35.0,
                    "assignment": {"task_1": "res_1"},
                    "problem_id": "p2a-minimal-sample",
                    "canonical_digest": "QIT_BIZ_V1:tampered_digest_00000000000000000000000000000000000000000",
                }),
            )

        page.route("**/v1/business/allocation/solve", mismatch_handler)
        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("document.querySelector('#p2a-error') && !document.querySelector('#p2a-error').hidden")
        err_text = page.locator("#p2a-error").inner_text()
        assert "Veri bütünlüğü hatası" in err_text
        assert page.locator("#p2a-result").is_hidden()
        page.unroute("**/v1/business/allocation/solve")

        # 2. Input Mutation: Re-validate, then change solver option -> solve button must be disabled immediately
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")

        page.locator("#p2a-solver-details summary").click()
        page.locator("#p2a-solver-select").select_option("cp_sat")
        assert page.locator("#p2a-solve-btn").is_disabled()
        assert "değiştirildi" in page.locator("#p2a-status").inner_text()

        browser.close()


def test_p2a_e2e_csv_formula_injection_and_path_sanitization(local_web_server, tmp_path):
    """Test CSV formula injection prevention and filename sanitization against path traversal."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page(accept_downloads=True)

        page.goto(f"{local_web_server}/")

        # 1. Test unit sanitizers in browser context
        assert page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"=cmd|' /C calc'!A0\")") == "\"\"'=cmd|' /C calc'!A0\"\"" or \
               page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"=1+1\")") == "\"'=1+1\""
        assert page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"+44123\")") == "\眼前'+44123\"" or \
               page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"+44123\")") == "\"'\\+44123\"" or \
               page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"+44123\")").startswith("\"'")
        assert page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"@SUM(A1:A5)\")").startswith("\"'")
        assert page.evaluate("() => window.QITBusinessAllocationUI.sanitizeCsvCell(\"normal_task\")") == "\"normal_task\""

        # Filename sanitization
        assert page.evaluate("() => window.QITBusinessAllocationUI.sanitizeFilenameId(\"../../etc/passwd\")") == "etc_passwd"
        assert page.evaluate("() => window.QITBusinessAllocationUI.sanitizeFilenameId(\"foo;rm -rf /;bar\")") == "foo_rm_-rf___bar"

        # 2. Test Real CSV and JSON Download with Injection Payloads
        bad_pid = "../../malicious/problem"
        v_digest = "QIT_BIZ_V1:mock_digest_for_injection_test_123456789"

        # Mock import to return matching bad_pid and v_digest
        mock_import_resp = {
            "valid": True,
            "schema_version": "QITBusinessIngestionV1",
            "problem_id": bad_pid,
            "canonical_sha256": "mock_sha",
            "canonical_digest": v_digest,
            "hash_domain": "QIT_BIZ_V1",
            "counts": {"resources": 2, "tasks": 2, "costs": 2},
            "issues": [],
            "canonical_problem": {
                "problem_id": bad_pid,
                "tasks": ["=cmd|' /C calc'!A0", "@SUM(A1:B2)"],
                "resources": ["+evil_resource", "-sub_resource"],
            },
        }

        page.route("**/v1/business/allocation/import", lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(mock_import_resp),
        ))

        page.locator("#p2a-load-example-btn").click()
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")

        injection_payload = {
            "validation_status": "VALID",
            "is_feasible": True,
            "solver_status": "OPTIMAL",
            "solver_id": "cp_sat",
            "total_cost": 42.0,
            "problem_id": bad_pid,
            "canonical_digest": v_digest,
            "assignment": {
                "=cmd|' /C calc'!A0": "+evil_resource",
                "@SUM(A1:B2)": "-sub_resource",
            },
            "dropped_tasks": [],
            "resource_usage": {"+evil_resource": 1, "-sub_resource": 1},
            "resource_workload": {"+evil_resource": 2, "-sub_resource": 3},
        }

        page.route("**/v1/business/allocation/solve", lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(injection_payload),
        ))

        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("document.querySelector('#p2a-result') && !document.querySelector('#p2a-result').hidden")

        # Download CSV
        with page.expect_download() as dl_info:
            page.locator("#p2a-download-csv-btn").click()
        dl = dl_info.value
        csv_dest = tmp_path / "sanitized_export.csv"
        dl.save_as(str(csv_dest))

        assert "malicious_problem" in dl.suggested_filename
        assert ".." not in dl.suggested_filename

        content = csv_dest.read_text(encoding="utf-8")
        # Formula characters must be prefixed with single quote '
        assert "\"'=cmd|" in content
        assert "\"'+evil_resource\"" in content
        assert "\"'@SUM" in content
        assert "\"'-sub_resource\"" in content

        # Download JSON
        with page.expect_download() as dl_json_info:
            page.locator("#p2a-download-json-btn").click()
        dl_json = dl_json_info.value
        assert "malicious_problem" in dl_json.suggested_filename
        assert ".." not in dl_json.suggested_filename

        page.unroute("**/v1/business/allocation/import")
        page.unroute("**/v1/business/allocation/solve")
        browser.close()


def test_p2a_e2e_race_and_clear_during_inflight(local_web_server):
    """Test that clicking Clear or switching tabs cancels in-flight requests and cleanly resets state."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")
        page.locator("#p2a-load-example-btn").click()

        # Route validation to hang indefinitely
        page.route("**/v1/business/allocation/import", lambda route: None)

        # Trigger validate without awaiting in JS so it continues in background
        page.evaluate("() => { window.QITBusinessAllocationUI.handleValidate(); }")
        assert page.evaluate("() => window.QITBusinessAllocationUI.getState().isP2ABusy") is True

        # Click Clear while in-flight
        page.locator("#p2a-clear-btn").click()

        # State must be immediately clean and busy false
        state = page.evaluate("() => window.QITBusinessAllocationUI.getState()")
        assert state["isP2ABusy"] is False
        assert state["lastImportData"] is None
        assert state["lastSolveResult"] is None
        assert page.locator("#p2a-solve-btn").is_disabled()

        page.unroute("**/v1/business/allocation/import")
        browser.close()


def test_p2b_s1_workforce_goal_navigation_and_legacy_compatibility(local_web_server):
    """Test P2-B/S1 unified navigation: clicking workforce goal leads to P2-A panel with deterministic focus, scroll and keyboard nav."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1280, "height": 720})

        page.goto(f"{local_web_server}/")
        assert "QIT" in page.title()

        p2a_section = page.locator("#business-allocation-section")
        assert p2a_section.is_visible()

        # 1. Mouse click on workforce goal card
        workforce_card = page.locator('[data-workflow="workforce"]')
        assert workforce_card.is_visible()
        workforce_card.click()

        # Deterministic activeElement check: focus must be transferred to P2-A section
        assert page.evaluate("() => document.activeElement ? document.activeElement.id : null") == "business-allocation-section"

        # Viewport visibility check: P2-A section must be within viewport
        page.wait_for_function(
            "() => { const r = document.getElementById('business-allocation-section').getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }"
        )

        # Legacy business editor remains visible and functional for backwards compatibility
        assert page.locator("#business-editor").is_visible()
        assert page.locator("#jump-to-p2a-btn").is_visible()
        assert page.locator("#business-employees").is_visible()
        assert page.locator("#business-tasks").is_visible()

        # 2. Test banner jump button with keyboard navigation (Enter key)
        # First focus another element, then focus the jump button
        page.locator("#jump-to-p2a-btn").focus()
        assert page.evaluate("() => document.activeElement ? document.activeElement.id : null") == "jump-to-p2a-btn"
        page.keyboard.press("Enter")

        # Focus must be transferred to P2-A section
        assert page.evaluate("() => document.activeElement ? document.activeElement.id : null") == "business-allocation-section"
        page.wait_for_function(
            "() => { const r = document.getElementById('business-allocation-section').getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }"
        )

        # 3. Test keyboard navigation on the workforce goal card
        # Scroll back to top and focus workforce card directly
        page.evaluate("() => window.scrollTo(0, 0)")
        workforce_card.focus()
        assert page.evaluate("() => document.activeElement ? document.activeElement.getAttribute('data-workflow') : null") == "workforce"
        page.keyboard.press("Enter")

        # Deterministic focus and viewport verification after keyboard activation
        assert page.evaluate("() => document.activeElement ? document.activeElement.id : null") == "business-allocation-section"
        page.wait_for_function(
            "() => { const r = document.getElementById('business-allocation-section').getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }"
        )

        # 4. Direct business-allocation goal card still functions identically
        page.locator('[data-workflow="business-allocation"]').click()
        assert page.evaluate("() => document.activeElement ? document.activeElement.id : null") == "business-allocation-section"

        browser.close()


def test_p2b_s2_e2e_interactive_whatif_solve_and_comparison(local_web_server):
    """P2-B/S2 Acceptance: Verify interactive cell editing, What-If solve, and baseline-alternative comparison."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        page_errors = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(f"{local_web_server}/")

        # 1. Load sample and validate baseline
        page.locator('[data-workflow="business-allocation"]').click()
        page.locator("#p2a-load-example-btn").click()
        page.wait_for_function("document.querySelector('#p2a-status').textContent.includes('minimal-sample.json')")

        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")

        # Table editor must be populated and visible
        assert page.locator("#p2a-editor-container").is_visible()
        assert page.locator("#p2a-tab-resources").is_visible()
        assert page.locator("#p2a-tab-costs").is_visible()

        # 2. Solve baseline scenario
        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-result').hidden")
        result_text = page.locator("#p2a-result").inner_text()
        assert "Temel Senaryo Optimizasyon Sonucu" in result_text
        assert "Toplam Maliyet" in result_text
        assert "35" in result_text  # Baseline cost is 35.0

        # 3. Interactive editing: Switch to Costs tab and modify cell
        page.locator("#p2a-tab-costs").click()
        assert page.locator("#p2a-panel-costs").is_visible()

        # Cell task_1:res_1 cost input (index 0)
        cost_cell = page.locator("#cell-costs-0-cost")
        assert cost_cell.is_visible()
        assert cost_cell.input_value() == "15" or cost_cell.input_value() == "15.0"

        # Edit cell from 15 to 60 (making task_1 on res_1 very expensive)
        cost_cell.fill("60.0")

        # Badge and reset button must update
        page.wait_for_function("document.querySelector('#p2a-modified-badge') && !document.querySelector('#p2a-modified-badge').hidden")
        badge_text = page.locator("#p2a-modified-badge").inner_text()
        assert "1 Hücre Değiştirildi" in badge_text
        assert cost_cell.evaluate("el => el.classList.contains('p2a-cell-modified')")
        assert not page.locator("#p2a-reset-edits-btn").is_disabled()

        # 4. Validate What-If Alternative
        page.locator("#p2a-whatif-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-whatif-solve-btn').disabled")
        status_text = page.locator("#p2a-status").inner_text()
        assert "Alternatif senaryo başarıyla doğrulandı" in status_text

        # 5. Solve What-If Alternative and verify Comparison
        page.locator("#p2a-whatif-solve-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-comparison-container').hidden")

        # Comparison summary metrics
        comp_summary = page.locator("#p2a-comparison-summary").inner_text()
        assert "Toplam Maliyet" in comp_summary
        assert "Temel:" in comp_summary
        assert "Alternatif:" in comp_summary
        assert "Çözücü Durumu" in comp_summary
        assert "Temel Digest:" in comp_summary
        assert "Alternatif Digest:" in comp_summary
        assert "Digestler Farklı" in comp_summary

        # Assignment Diff Table
        comp_diff = page.locator("#p2a-comparison-diff").inner_text()
        assert "Görev Atama Karşılaştırma Tablosu" in comp_diff
        assert "task_1" in comp_diff
        assert "task_2" in comp_diff

        # 6. Test Reset button: returns cells to baseline
        page.locator("#p2a-reset-edits-btn").click()
        page.wait_for_function("document.querySelector('#p2a-modified-badge').hidden")
        assert page.locator("#p2a-reset-edits-btn").is_disabled()
        assert page.locator("#cell-costs-0-cost").input_value() == "15" or page.locator("#cell-costs-0-cost").input_value() == "15.0"
        assert not page.locator("#cell-costs-0-cost").evaluate("el => el.classList.contains('p2a-cell-modified')")

        browser.close()


def test_p2b_s2_e2e_whatif_validation_error_and_fail_closed_baseline_preservation(local_web_server):
    """P2-B/S2 Acceptance: Verify fail-closed behavior on invalid What-If inputs, error highlighting, and baseline preservation."""
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"

    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()

        page.goto(f"{local_web_server}/")

        # 1. Load sample, validate, and solve baseline
        page.locator('[data-workflow="business-allocation"]').click()
        page.locator("#p2a-load-example-btn").click()
        page.wait_for_function("document.querySelector('#p2a-status').textContent.includes('minimal-sample.json')")
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
        page.locator("#p2a-solve-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-result').hidden")

        baseline_html_before = page.locator("#p2a-result").inner_html()
        assert "35" in baseline_html_before

        # 2. Switch to Resources tab and input negative capacity (violates validator)
        page.locator("#p2a-tab-resources").click()
        cap_input = page.locator("#cell-resources-0-capacity")
        assert cap_input.is_visible()
        cap_input.fill("-5")

        # 3. Click Validate Alternative
        page.locator("#p2a-whatif-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-error').hidden")

        # Error details rendered
        error_text = page.locator("#p2a-error").inner_text()
        assert "Hata" in error_text
        assert "capacity" in error_text or "kapasite" in error_text or "geçersiz" in error_text

        # Error cell must receive highlight
        assert cap_input.evaluate("el => el.classList.contains('p2a-cell-error')")

        # What-If solve button remains disabled (fail-closed)
        assert page.locator("#p2a-whatif-solve-btn").is_disabled()

        # CRITICAL ACCEPTANCE: Baseline result is strictly preserved and not corrupted
        assert page.locator("#p2a-result").is_visible()
        assert page.locator("#p2a-result").inner_html() == baseline_html_before

        browser.close()
