"""Browser evidence for v2 preview, protected decision flow and v1 regression."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from qit_solver.business.production_v2 import template_bytes_v2
from qit_solver.business.production_import import template_bytes


ROOT = Path(__file__).resolve().parents[1]


def test_a04_a05_a06_a21_a22_a23_a24_v2_browser(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))
    for kind in ("machines", "jobs"):
        (tmp_path / f"v1-{kind}.csv").write_bytes(template_bytes(kind))
    (tmp_path / "calendar-changed.csv").write_bytes(template_bytes_v2("calendar"))
    (tmp_path / "calendar-invalid.csv").write_text(
        "machine_id,window_type,start,end\nM1,available,0,10\nM1,maintenance,4,11\n")
    (tmp_path / "production-v2.xlsx").write_bytes(template_bytes_v2("excel"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/", timeout=.5).raise_for_status(); break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
            page = browser.new_page(accept_downloads=True)
            errors = []; page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(f"http://127.0.0.1:{port}/")
            page.locator("[data-workflow=production]").click()
            page.locator("#production-entry-import").click()
            page.locator("#production-machines").set_input_files(str(tmp_path / "v1-machines.csv"))
            page.locator("#production-jobs").set_input_files(str(tmp_path / "v1-jobs.csv"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator("#production-approve").click()
            page.locator("#validate").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json') !== null")
            with page.expect_download() as original_v1:
                page.locator("#export-json").click()
            original_v1_packet = json.loads(Path(original_v1.value.path()).read_text())
            page.locator("#production-entry-import").click()
            page.locator("#production-version").select_option("v2")
            assert page.locator("#export-json").count() == 0
            for kind in ("machines", "jobs", "calendar", "metadata"):
                page.locator(f"#production-{kind}").set_input_files(str(tmp_path / f"{kind}.csv"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            preview = page.locator("#production-import-preview").inner_text()
            assert "SHA-256" in preview and "maintenance" in preview and "Ufuk: 10" in preview
            assert page.locator("#solve").is_disabled()
            page.locator("#production-approve").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            assert page.locator("#manual-editor").is_hidden()
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json') !== null")
            page.locator("#compare-solvers").click()
            page.wait_for_function("document.querySelector('#comparison-output').textContent.includes('Çözücü Karşılaştırması')")
            with page.expect_download() as info:
                page.locator("#export-json").click()
            downloaded = info.value
            payload = json.loads(Path(downloaded.path()).read_text())
            assert payload["problem"]["horizon"] == 10
            assert payload["problem"]["time_unit"] == "minute"
            assert payload["problem"]["machine_calendars"]["M1"]["maintenance"] == [[4, 5]]
            assert payload["analysis"]["validation_status"] == "VALID"
            assert payload["result"]
            page.locator("#scenario-target").select_option("M2")
            page.locator("#run-scenario").click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            with page.expect_download() as scenario_info:
                page.locator("#export-json").click()
            scenario_packet = json.loads(Path(scenario_info.value.path()).read_text())
            assert scenario_packet["baseline"]["problem"] == payload["problem"]
            assert scenario_packet["impact"]["outcome"]
            page.locator("#scenario-target").select_option("M1")
            assert page.locator("#scenario-output").inner_text() == ""
            with page.expect_download() as baseline_again:
                page.locator("#export-json").click()
            assert json.loads(Path(baseline_again.value.path()).read_text())["problem"] == payload["problem"]
            page.locator("#production-calendar").set_input_files(str(tmp_path / "calendar-changed.csv"))
            assert page.locator("#solve").is_disabled()
            assert page.locator("#production-approve").is_disabled()
            page.locator("#production-calendar").set_input_files({
                "name": "calendar.csv", "mimeType": "text/csv",
                "buffer": (tmp_path / "calendar-invalid.csv").read_bytes()})
            page.locator("#production-preview-button").click()
            page.wait_for_function("document.querySelector('#production-import-preview').textContent.includes('calendar.csv')")
            assert "calendar.csv · 3:end" in page.locator("#production-import-preview").inner_text()
            assert page.locator("#production-approve").is_disabled()
            page.locator("#production-workbook").set_input_files(str(tmp_path / "production-v2.xlsx"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator("#production-approve").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json') !== null")
            page.locator("#compare-solvers").click()
            page.wait_for_function("document.querySelector('#comparison-output').textContent.includes('Çözücü Karşılaştırması')")
            page.locator("#scenario-target").select_option("M2")
            page.locator("#run-scenario").click()
            page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('Senaryo Etkisi')")
            with page.expect_download() as xlsx_info:
                page.locator("#export-json").click()
            xlsx_packet = json.loads(Path(xlsx_info.value.path()).read_text())
            assert xlsx_packet["baseline"]["problem"] == payload["problem"]
            assert xlsx_packet["impact"]["outcome"]
            other = browser.new_context()
            other_page = other.new_page()
            other_page.goto(f"http://127.0.0.1:{port}/")
            cookies = page.context.cookies()
            session_cookie = next(x for x in cookies if x["name"] == "qit_production_v2")
            approval_id = page.evaluate("() => productionV2Approval")
            wrong_owner = other_page.request.post(f"http://127.0.0.1:{port}/v1/business/production/decision/solve",
                data={"approval_id": approval_id})
            assert wrong_owner.status == 409 and wrong_owner.json()["error"]["code"] == "APPROVAL_OWNER_MISMATCH"
            assert session_cookie["httpOnly"] is True
            other.close()
            page.locator("#production-version").select_option("v1")
            assert page.locator("#solve").is_disabled()
            assert page.locator("#export-json").count() == 0
            page.locator("#production-machines").set_input_files(str(tmp_path / "v1-machines.csv"))
            page.locator("#production-jobs").set_input_files(str(tmp_path / "v1-jobs.csv"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator("#production-approve").click()
            page.locator("#validate").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json') !== null")
            with page.expect_download() as final_v1:
                page.locator("#export-json").click()
            assert json.loads(Path(final_v1.value.path()).read_text())["problem"] == original_v1_packet["problem"]
            assert not errors
            server.terminate(); server.wait(timeout=5)
            server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                                      cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                try:
                    httpx.get(f"http://127.0.0.1:{port}/health", timeout=.5).raise_for_status(); break
                except (httpx.ConnectError, httpx.ReadTimeout):
                    time.sleep(.05)
            else:
                pytest.fail("server did not restart")
            stale = page.request.post(f"http://127.0.0.1:{port}/v1/business/production/decision/solve",
                                      data={"approval_id": approval_id})
            assert stale.status == 409 and stale.json()["error"]["code"] == "APPROVAL_NOT_FOUND"
            browser.close()
    finally:
        server.terminate(); server.wait(timeout=5)
