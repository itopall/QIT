"""Live HTTP and Chrome evidence with real child process lifecycles."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import httpx
import pytest


ROOT = Path(__file__).resolve().parents[1]
SUPPORT = ROOT / "tests/support/task20_sitecustomize"


def _problem():
    return json.loads((ROOT / "examples/resource_allocation_sample.json").read_text())


def _wait_for(check, seconds=4):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.01)
    pytest.fail("acceptance condition did not appear")


@pytest.fixture
def controlled_server(tmp_path):
    mode = tmp_path / "mode"
    mode.write_text("normal")
    markers = tmp_path / "markers"
    markers.mkdir()
    release = tmp_path / "release"
    pid_file = tmp_path / "timeout.pid"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
    env.update(QIT_HTTP_SOLVER_TIMEOUT_SECONDS="2.5", QIT_HTTP_SOLVER_QUEUE_MAX="0", QIT_TASK20_MODE_FILE=str(mode),
               QIT_TASK20_PID_FILE=str(pid_file), QIT_TASK20_MARKERS=str(markers),
               QIT_TASK20_RELEASE=str(release), PYTHONPATH=str(SUPPORT) + os.pathsep + str(ROOT))
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True)
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_for(lambda: _healthy(base))
        yield base, mode, markers, release, pid_file
    finally:
        try:
            os.killpg(os.getpgid(server.pid), signal.SIGTERM)
        except (ProcessLookupError, OSError):
            pass
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(server.pid), signal.SIGKILL)
            except (ProcessLookupError, OSError):
                pass
            server.wait(timeout=2)


def _healthy(base):
    try:
        return httpx.get(base + "/health", timeout=0.3).status_code == 200
    except httpx.RequestError:
        return False


def _not_running(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().split()[2]
        return state == "Z"
    except FileNotFoundError:
        return True


def test_live_timeout_recovery_capacity_and_process_cleanup(controlled_server):
    base, mode, markers, release, pid_file = controlled_server
    payload = {"problem": _problem(), "solver": "exact_reference"}
    with httpx.Client(base_url=base, timeout=5) as client:
        mode.write_text("timeout")
        expired = client.post("/v1/solve", json=payload)
        assert expired.status_code == 504
        assert expired.json()["error"]["code"] == "solver_timeout"
        assert expired.json()["error"]["details"]["status"] == "TIMEOUT"
        pid = int(pid_file.read_text())
        _wait_for(lambda: _not_running(pid))
        mode.write_text("normal")
        recovered = client.post("/v1/solve", json=payload)
        assert recovered.status_code == 200 and recovered.json()["validation_status"] == "VALID"

        mode.write_text("barrier")
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(client.post, "/v1/solve", json=payload)
            second = pool.submit(client.post, "/v1/solve", json=payload)
            _wait_for(lambda: len(list(markers.iterdir())) == 2)
            busy = client.post("/v1/solve", json=payload)
            assert busy.status_code == 503
            assert busy.json()["error"]["code"] == "solver_busy"
            assert "kapasitesi dolu" in busy.json()["error"]["message"]
            release.touch()
            for future in (first, second):
                response = future.result(timeout=5)
                assert response.status_code == 200, response.text
                assert response.json()["validation_status"] == "VALID"
        _wait_for(lambda: all(_not_running(int(p.name)) for p in markers.iterdir()))
        mode.write_text("normal")
        after = client.post("/v1/solve", json=payload)
        assert after.status_code == 200 and after.json()["validation_status"] == "VALID"


def test_chrome_real_timeout_draft_stale_result_and_recovery(controlled_server):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = "/usr/bin/google-chrome"
    if not Path(chrome).exists():
        pytest.skip("local Chrome unavailable")
    base, mode, _, _, pid_file = controlled_server
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        responses = []
        page.on("response", lambda response: responses.append((response.url, response.status)))
        page.goto(base)
        page.locator("#example").click()
        page.locator("#include-data").check()
        page.locator("#description").fill("İşleri çalışanlara toplam atama maliyeti en düşük olacak şekilde dağıtmak istiyorum.")
        page.locator("#interpret").click()
        page.wait_for_function("!document.querySelector('#approve').disabled")
        page.locator("#approve").check()
        page.wait_for_function("!document.querySelector('#solve-draft').disabled")
        page.locator("#solve-draft").click()
        page.wait_for_function("() => { const s = document.querySelector('#draft-status'); return s && (s.textContent.includes('Taslak çözüldü') || s.classList.contains('error')); }")
        assert "Taslak çözüldü" in page.locator("#draft-status").inner_text()
        assert "VALID" in page.locator("#result").inner_text()
        mode.write_text("timeout")
        page.locator("#solve-draft").click()
        page.wait_for_function("document.querySelector('#draft-status').textContent.includes('süre doldu')")
        assert (base + "/v1/solve-draft", 504) in responses
        assert "VALID" not in page.locator("#result").inner_text()
        assert "solver_timeout" in page.locator("#result").inner_text()
        assert page.locator("#solve-draft").is_enabled()
        _wait_for(lambda: _not_running(int(pid_file.read_text())))
        mode.write_text("normal")
        page.wait_for_function("!document.querySelector('#solve-draft').disabled")
        page.locator("#solve-draft").click()
        page.wait_for_function("() => { const s = document.querySelector('#draft-status'); return s && (s.textContent.includes('Taslak çözüldü') || s.classList.contains('error')); }")
        assert "Taslak çözüldü" in page.locator("#draft-status").inner_text()
        assert "VALID" in page.locator("#result").inner_text()
        failures = [
            (503, "solver_busy", "Çözücü kapasitesi dolu."),
            (507, "solver_resource_limit", "Çözüm bellek sınırını aştı."),
            (500, "solver_execution_failed", "Çözücü işlemi tamamlanamadı."),
            (422, "solver_validation_failed", "Çözüm bağımsız doğrulamadan geçemedi."),
        ]
        for status, code, message in failures:
            def fail(route, request=None, *, status=status, code=code, message=message):
                route.fulfill(status=status, content_type="application/json", body=json.dumps(
                    {"error": {"code": code, "message": message, "details": {}}}))
            page.route("**/v1/solve-draft", fail)
            page.locator("#solve-draft").click()
            page.wait_for_function("code => document.querySelector('#result').textContent.includes(code)", arg=code)
            assert "VALID" not in page.locator("#result").inner_text()
            assert page.locator("#solve-draft").is_enabled()
            page.unroute("**/v1/solve-draft", fail)
        def offline(route):
            route.abort("failed")
        page.route("**/v1/solve-draft", offline)
        page.locator("#solve-draft").click()
        page.wait_for_function("document.querySelector('#result').textContent.includes('Failed to fetch')")
        assert "VALID" not in page.locator("#result").inner_text()
        assert page.locator("#solve-draft").is_enabled()
        page.unroute("**/v1/solve-draft", offline)

        # The first response arrives after a newer successful request.
        page.evaluate("""() => {
            window.__originalFetch = window.fetch;
            window.__oldResolve = null;
            let intercepted = false;
            window.fetch = (...args) => {
                if (!intercepted && String(args[0]).endsWith('/v1/solve-draft')) {
                    intercepted = true;
                    return new Promise(resolve => { window.__oldResolve = resolve; });
                }
                return window.__originalFetch(...args);
            };
            solveDraft();
            solveDraft();
        }""")
        page.wait_for_function("document.querySelector('#draft-status').textContent.includes('Taslak çözüldü')")
        assert "VALID" in page.locator("#result").inner_text()
        page.evaluate("""() => {
            window.__oldResolve(new Response(JSON.stringify({error:{code:'solver_timeout',message:'Eski istek zaman aşımı',details:{}}}),
                {status:504,headers:{'Content-Type':'application/json'}}));
            window.fetch = window.__originalFetch;
        }""")
        page.wait_for_timeout(50)
        assert "VALID" in page.locator("#result").inner_text()
        assert "Eski istek" not in page.locator("#result").inner_text()
        browser.close()
