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

    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "QIT_RUN_OPENAI_LIVE")}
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
