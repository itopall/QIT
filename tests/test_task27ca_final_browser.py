"""Real Chrome and localhost evidence for delayed responses, TTL, and lost approval."""
import asyncio
import json
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from qit_solver.api import app
from qit_solver import api
from qit_solver.business.production_v2 import template_bytes_v2
from qit_solver.business.production_v2_snapshots import SnapshotStore


def test_a05_a21_a22_chrome_localhost(tmp_path, monkeypatch):
    pytest.importorskip("playwright.async_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from playwright.async_api import async_playwright

    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))
    changed = tmp_path / "changed" / "calendar.csv"
    changed.parent.mkdir()
    changed.write_text("machine_id,window_type,start,end\nM1,available,0,10\nM1,maintenance,5,6\nM2,available,0,10\n")
    now = [1000.0]
    monkeypatch.setattr(api, "v2_store", SnapshotStore(clock=lambda: now[0]))
    actual_import = api.import_isolated
    first_started = threading.Event()
    release_first = threading.Event()
    delay = [False]

    async def delayed_import(files):
        if delay[0]:
            delay[0] = False
            first_started.set()
            await asyncio.to_thread(release_first.wait)
        return await actual_import(files)

    monkeypatch.setattr(api, "import_isolated", delayed_import)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            try:
                httpx.get(url + "/health", timeout=.2).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("localhost server did not start")

        async def run():
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
                page = await browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.goto(url)
                await page.locator("[data-workflow=production]").click()
                await page.locator("#production-entry-import").click()
                await page.locator("#production-version").select_option("v2")

                async def files(calendar=None):
                    for kind in ("machines", "jobs", "calendar", "metadata"):
                        await page.locator(f"#production-{kind}").set_input_files(str(calendar if kind == "calendar" and calendar else tmp_path / f"{kind}.csv"))

                async def preview():
                    await page.locator("#production-preview-button").click()
                    try:
                        await page.wait_for_function("!document.querySelector('#production-approve').disabled", timeout=8000)
                    except Exception:
                        pytest.fail("preview failed: " + await page.locator("#production-import-status").inner_text() + " / " + await page.locator("#production-import-preview").inner_text())
                    return await page.evaluate("() => productionPreview")

                await files()
                old = await preview()
                delay[0] = True
                await page.locator("#production-preview-button").click()
                assert await asyncio.to_thread(first_started.wait, 15)
                await page.locator("#production-calendar").set_input_files(str(changed))
                current = await preview()
                assert current["canonical_sha256"] != old["canonical_sha256"]
                release_first.set()
                await page.wait_for_timeout(250)
                assert (await page.evaluate("() => productionPreview"))["preview_id"] == current["preview_id"]
                assert "5" in await page.locator("#production-import-preview").inner_text()
                stale = await page.request.post(url + "/v1/business/production/approve", data={"preview_id": old["preview_id"], "canonical_sha256": old["canonical_sha256"]})
                assert stale.status == 409 and (await stale.json())["error"]["code"] == "PREVIEW_STALE"

                # At B-1 the preview and approved baseline remain usable.
                now[0] = 1299.0
                await page.locator("#production-approve").click()
                await page.wait_for_function("!document.querySelector('#solve').disabled")
                approval = await page.evaluate("() => productionV2Approval")
                assert approval
                now[0] = 3098.0
                await page.locator("#solve").click()
                await page.wait_for_function("document.querySelector('#export-json') !== null")
                now[0] = 3099.0
                await page.locator("#solve").click()
                await page.wait_for_function("productionV2Approval === null")
                assert await page.locator("#export-json").count() == 0
                assert await page.evaluate("() => productionV2Approval") is None
                expired = await page.request.post(url + "/v1/business/production/decision/solve", data={"approval_id": approval})
                assert expired.status == 409 and (await expired.json())["error"]["code"] == "APPROVAL_EXPIRED"

                now[0] = 4000.0
                late = await preview()
                now[0] = 4300.0
                await page.locator("#production-approve").click()
                await page.wait_for_function("document.querySelector('#production-import-status').textContent.includes('PREVIEW_EXPIRED')")
                assert await page.locator("#production-approve").is_disabled()
                assert await page.locator("#production-import-preview").inner_text() == ""
                assert await page.evaluate("() => productionPreview") is None

                # A sent request can fail before reaching the server.
                await preview()
                async def disconnect(route):
                    await route.abort("failed")
                await page.route("**/v1/business/production/approve", disconnect)
                await page.locator("#production-approve").click()
                await page.wait_for_function("document.querySelector('#production-import-status').textContent.includes('Yeni önizleme')")
                assert await page.evaluate("() => productionPreview") is None
                await page.unroute("**/v1/business/production/approve", disconnect)

                # Server approves, but Chrome never receives the response.
                uncertain = await preview()
                received = {}
                async def lose_response(route):
                    response = await route.fetch()
                    received.update(await response.json())
                    await route.abort("failed")
                await page.route("**/v1/business/production/approve", lose_response)
                await page.locator("#production-approve").click()
                await page.wait_for_function("document.querySelector('#production-import-status').textContent.includes('Yeni önizleme')")
                assert received["approval_id"]
                assert await page.evaluate("() => productionV2Approval") is None
                assert await page.locator("#solve").is_disabled()
                assert await page.locator("#export-json").count() == 0
                await page.unroute("**/v1/business/production/approve", lose_response)
                retry = await page.request.post(url + "/v1/business/production/approve", data={"preview_id": uncertain["preview_id"], "canonical_sha256": uncertain["canonical_sha256"]})
                assert retry.status == 409 and (await retry.json())["error"]["code"] in ("PREVIEW_STALE", "PREVIEW_USED")
                forbidden = await page.request.post(url + "/v1/business/production/decision/export", data={"approval_id": received["approval_id"], "scenario": False})
                assert forbidden.status == 409
                await preview()
                await page.locator("#production-approve").click()
                await page.wait_for_function("!document.querySelector('#solve').disabled")
                await page.locator("#solve").click()
                await page.wait_for_function("document.querySelector('#export-json') !== null")
                assert not errors
                await browser.close()

        asyncio.run(run())
    finally:
        release_first.set()
        server.should_exit = True
        thread.join(timeout=5)


def test_a08_a24_chrome_exports_visible_scenario_after_reverse_completion(tmp_path, monkeypatch):
    pytest.importorskip("playwright.async_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from playwright.async_api import async_playwright

    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    actual_execute = api._execute
    first_started, release_first = threading.Event(), threading.Event()

    async def delayed_execute(*args, **kwargs):
        if args[1] == "decision_scenario" and kwargs.get("operation", {}).get("machine") == "M1":
            first_started.set()
            await asyncio.to_thread(release_first.wait)
        return await actual_execute(*args, **kwargs)

    monkeypatch.setattr(api, "_execute", delayed_execute)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            try:
                httpx.get(url + "/health", timeout=.2).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("localhost server did not start")

        async def run():
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(executable_path=str(chrome), headless=True, args=["--no-sandbox"])
                page = await browser.new_page(accept_downloads=True)
                responses = []
                page.on("response", lambda response: responses.append(response.status) if response.url.endswith("/decision/scenario") else None)
                await page.goto(url)
                await page.locator("[data-workflow=production]").click()
                await page.locator("#production-entry-import").click()
                await page.locator("#production-version").select_option("v2")
                for kind in ("machines", "jobs", "calendar", "metadata"):
                    await page.locator(f"#production-{kind}").set_input_files(str(tmp_path / f"{kind}.csv"))
                await page.locator("#production-preview-button").click()
                await page.wait_for_function("!document.querySelector('#production-approve').disabled")
                baseline = await page.evaluate("() => productionPreview.canonical_problem")
                await page.locator("#production-approve").click()
                await page.wait_for_function("!document.querySelector('#solve').disabled")
                await page.locator("#solve").click()
                await page.wait_for_function("document.querySelector('#export-json') !== null")

                await page.locator("#scenario-target").select_option("M1")
                await page.locator("#run-scenario").click()
                assert await asyncio.to_thread(first_started.wait, 15)
                await page.locator("#scenario-target").select_option("M2")
                await page.locator("#run-scenario").click()
                await page.wait_for_function("document.querySelector('#scenario-output').textContent.includes('M2 bugün kullanılamıyor')")
                shown = await page.evaluate("() => scenarioDownload")
                assert shown["operation_id"] and shown["baseline"]["problem"] == baseline
                release_first.set()
                for _ in range(100):
                    if 409 in responses:
                        break
                    await asyncio.sleep(.05)
                assert 409 in responses
                assert (await page.evaluate("() => scenarioDownload"))["operation_id"] == shown["operation_id"]
                async with page.expect_download() as download_info:
                    await page.locator("#export-json").click()
                packet = json.loads(Path(await (await download_info.value).path()).read_text())
                assert packet["operation_id"] == shown["operation_id"]
                assert packet["scenario"] == shown["scenario"]
                assert packet["baseline"]["problem"] == baseline
                await page.locator("#compare-solvers").click()
                await page.wait_for_function("document.querySelector('#comparison-output').textContent.includes('Çözücü Karşılaştırması')")
                await browser.close()

        asyncio.run(run())
    finally:
        release_first.set()
        server.should_exit = True
        thread.join(timeout=5)
