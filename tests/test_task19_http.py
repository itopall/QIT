"""Bounded acceptance checks against a real loopback HTTP server."""
import csv
import io
import json
import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

from qit_solver.benchmark import datasets


def csv_bytes(headers, rows):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue().encode()


@pytest.fixture
def live_server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {key: value for key, value in os.environ.items() if key not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                if httpx.get(base + "/health", timeout=0.5).status_code == 200:
                    break
            except httpx.RequestError:
                time.sleep(0.05)
        else:
            pytest.fail("local HTTP server did not start")
        yield base
    finally:
        server.terminate()
        server.wait(timeout=5)


def test_import_sizes_limits_errors_and_server_recovery(live_server):
    with httpx.Client(base_url=live_server, timeout=10) as client:
        for count, workers in ((10, 5), (25, 10)):
            employee_rows = [[f"R{i}", 5, 100 + i, f"skill{i}"] for i in range(workers)]
            task_rows = [[f"T{i}", 1 + i % 4, f"skill{i % workers}"] for i in range(count)]
            response = client.post("/v1/business/workforce/import", files={
                "employees": ("employees.csv", csv_bytes(["name", "capacity", "hourly_cost", "skills"], employee_rows)),
                "tasks": ("tasks.csv", csv_bytes(["name", "duration_hours", "required_skill"], task_rows))})
            assert response.status_code == 200 and response.json()["valid"]
        for count, machines in ((10, 3), (25, 5)):
            names = [f"M{i}" for i in range(machines)]
            rows = []
            for i in range(count):
                name = names[i % machines]
                rows.append([f"J{i}", '{"' + name + '":' + str(1 + i % 7) + '}', name])
            response = client.post("/v1/business/production/import", files={
                "machines": ("machines.csv", csv_bytes(["name"], [[name] for name in names])),
                "jobs": ("jobs.csv", csv_bytes(["name", "processing_times", "eligible_machines"], rows))})
            assert response.status_code == 200 and response.json()["valid"]
        too_many = [[f"T{i}", 1, "skill0"] for i in range(101)]
        response = client.post("/v1/business/workforce/import", files={
            "employees": ("employees.csv", csv_bytes(["name", "capacity", "hourly_cost", "skills"], [["R0", 101, 100, "skill0"]])),
            "tasks": ("tasks.csv", csv_bytes(["name", "duration_hours", "required_skill"], too_many))})
        assert response.status_code == 422 and not response.json()["valid"]
        assert "100" in str(response.json()["issues"])
        response = client.post("/v1/business/production/import", files={
            "machines": ("machines.csv", b"name\nM0\n"),
            "jobs": ("jobs.csv", b"x" * (1024 * 1024 + 1))})
        assert response.status_code == 422
        scheduling = next(raw for raw, _, _ in datasets() if raw["problem_id"].startswith("scheduling-10"))
        response = client.post("/v1/solve", json={"problem": scheduling, "solver": "exact_reference"})
        assert response.status_code == 422 and response.json()["error"]["code"] == "EXACT_SAFETY_BOUND"
        assert client.get("/").status_code == 200
        assert client.get("/health").status_code == 200


def test_medium_production_browser_remains_usable(live_server, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"
    if not os.path.exists(chrome):
        pytest.skip("local Chrome unavailable")
    machines = [f"M{i}" for i in range(5)]
    machine_file = tmp_path / "machines.csv"
    job_file = tmp_path / "jobs.csv"
    machine_file.write_bytes(csv_bytes(["name"], [[name] for name in machines]))
    job_file.write_bytes(csv_bytes(["name", "processing_times", "eligible_machines"], [
        [f"J{i}", '{"' + machines[i % 5] + '":' + str(i % 7 + 1) + '}', machines[i % 5]]
        for i in range(25)]))
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(live_server)
        page.locator("[data-workflow=production]").click()
        page.locator("#production-entry-import").click()
        page.locator("#production-machines").set_input_files(str(machine_file))
        page.locator("#production-jobs").set_input_files(str(job_file))
        page.locator("#production-preview-button").click()
        page.wait_for_function("!document.querySelector('#production-approve').disabled")
        page.locator("#production-approve").click()
        assert page.locator("#matrix tbody tr").count() == 25
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelectorAll('.gantt-block').length === 25", timeout=15000)
        assert page.locator("#compare-solvers").is_enabled()
        assert not errors
        browser.close()


def test_browser_solver_error_then_retry(live_server):
    playwright = pytest.importorskip("playwright.sync_api")
    if not os.path.exists("/usr/bin/google-chrome"):
        pytest.skip("local Chrome unavailable")
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        page.goto(live_server)
        page.locator("[data-workflow=advanced]").click()
        page.locator("#example").click()
        page.locator("#validate").click()
        page.wait_for_function("!document.querySelector('#solve').disabled")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#run-scenario') !== null")
        page.route("**/v1/decision/solve", lambda route: route.fulfill(status=504, content_type="application/json",
                   body=json.dumps({"error": {"code": "solver_timeout", "message": "Çözüm için ayrılan süre doldu.", "details": {}}})))
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#result').textContent.includes('süre doldu')")
        assert page.locator("#run-scenario").count() == 0
        assert page.locator("#solve").is_enabled()
        page.unroute("**/v1/decision/solve")
        page.locator("#solve").click()
        page.wait_for_function("document.querySelector('#run-scenario') !== null")
        assert "doğrulandı" in page.locator("#work-status").inner_text()
        browser.close()
