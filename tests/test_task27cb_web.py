"""Real localhost Chrome checks for the calendar editor and delayed UI responses."""
from __future__ import annotations

import asyncio
import csv
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from qit_solver.business.production_v2 import template_bytes_v2

ROOT = Path(__file__).resolve().parents[1]


def test_editor_chrome_manual_import_two_tabs_and_late_compare(tmp_path):
    pytest.importorskip("playwright.async_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from playwright.async_api import async_playwright
    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {key: value for key, value in os.environ.items()
           if key not in ("ANTHROPIC_API_KEY", "QIT_RUN_ANTHROPIC_LIVE")}
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")

        async def exercise():
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(executable_path=str(chrome), headless=True,
                                                   args=["--no-sandbox"])
                context = await browser.new_context(accept_downloads=True)
                page = await context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.goto(url)
                await page.locator("[data-workflow=production]").click()
                await page.locator("#entities").fill("J")
                await page.locator("#targets").fill("M")
                await page.locator('[data-cost="parallel_machine_scheduling|J|M"]').fill("2")
                await page.locator("#calendar-start-manual").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                await page.locator("#calendar-horizon").fill("9007199254740992")
                await page.locator("#calendar-validate").click()
                assert await page.locator("#calendar-horizon").get_attribute("aria-invalid") == "true"
                assert await page.evaluate("document.activeElement.id") == "calendar-horizon"
                await page.locator("#calendar-horizon").fill("10")
                await page.locator(".calendar-add").first.click()
                await page.locator(".calendar-kind").first.locator("input[data-field=end]").fill("5")
                await page.locator(".calendar-add").first.click()
                await page.locator(".calendar-kind tbody tr").last.locator("input[data-field=start]").fill("4")
                await page.locator(".calendar-kind tbody tr").last.locator("input[data-field=end]").fill("10")
                await page.locator("#calendar-validate").click()
                await page.wait_for_function("document.querySelector('.calendar-kind input[aria-invalid=true]')!==null")
                assert await page.evaluate("document.activeElement.getAttribute('data-field')") == "start"
                await page.locator(".calendar-kind tbody tr").last.locator("input[data-field=start]").fill("5")
                await page.locator(".calendar-kind tbody tr").last.locator("input[data-field=end]").fill("11")
                await page.locator("#calendar-validate").click()
                await page.wait_for_function("document.querySelector('.calendar-kind input[data-field=end][aria-invalid=true]')!==null")
                assert await page.evaluate("document.activeElement.getAttribute('data-field')") == "end"
                await page.locator(".calendar-kind tbody tr").last.locator("input[data-field=end]").fill("10")
                preview_wires = []
                page.on("request", lambda request: preview_wires.append(request.post_data)
                        if request.url.endswith("/editor/preview") else None)
                await page.locator("#calendar-validate").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='PREVIEWED'")
                assert '"horizon":"10"' in preview_wires[-1]
                assert '"end":"10"' in preview_wires[-1]
                assert await page.locator("#solve").is_disabled()
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='APPROVED'")
                await page.locator("#solve").click()
                await page.wait_for_function("document.querySelector('#compare-solvers')!==null",
                                             timeout=20000)
                ready, release = asyncio.Event(), asyncio.Event()

                async def delay_compare(route):
                    response = await route.fetch()
                    ready.set()
                    await release.wait()
                    await route.fulfill(response=response)

                await page.route("**/v1/business/production/decision/compare", delay_compare)
                await page.locator("#compare-solvers").click()
                await asyncio.wait_for(ready.wait(), 20)
                await page.locator("#calendar-edit-manual").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                release.set()
                await page.wait_for_timeout(300)
                assert await page.evaluate("window.QITCalendarEditor.state.status") == "EDITING"
                assert await page.locator("#compare-solvers").count() == 0
                assert await page.locator("#solve").is_disabled()

                other = await context.new_page()
                other.on("pageerror", lambda error: errors.append(str(error)))
                await other.goto(url)
                await other.locator("[data-workflow=production]").click()
                await other.locator("#entities").fill("J")
                await other.locator("#targets").fill("M")
                await other.locator('[data-cost="parallel_machine_scheduling|J|M"]').fill("2")
                await other.locator("#calendar-start-manual").click()
                await other.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                await page.wait_for_function("window.QITCalendarEditor.state.status==='YOK'",
                                             timeout=5000)
                assert await page.locator("#solve").is_disabled()

                await other.locator("#production-entry-import").click()
                await other.locator("#production-version").select_option("v2")
                for kind in ("machines", "jobs", "calendar", "metadata"):
                    await other.locator(f"#production-{kind}").set_input_files(str(tmp_path / f"{kind}.csv"))
                await other.locator("#production-preview-button").click()
                await other.wait_for_function("!document.querySelector('#calendar-edit-import').disabled")
                await other.locator("#calendar-edit-import").click()
                await other.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                source = await other.evaluate("window.QITCalendarEditor.state.source")
                assert source["machine_calendars"]["M1"]["maintenance"] == [[4, 5]]
                await other.get_by_role("button", name="Bakım (maintenance)").click()
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=start]").fill("2")
                await other.locator(".calendar-add").click()
                await other.locator(".calendar-kind tbody tr").last.locator("input[data-field=start]").fill("4")
                await other.locator(".calendar-kind tbody tr").last.locator("input[data-field=end]").fill("6")
                await other.locator("#calendar-validate").click()
                await other.wait_for_function("document.querySelector('.calendar-kind input[aria-invalid=true]')!==null")
                assert await other.evaluate("document.activeElement.getAttribute('data-field')") == "start"
                await other.locator(".calendar-kind tbody tr").last.get_by_role("button", name="Sil").click()
                await other.get_by_role("button", name="Çalışma (available)").click()
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=end]").fill("4")
                await other.locator(".calendar-add").click()
                await other.locator(".calendar-kind tbody tr").last.locator("input[data-field=start]").fill("6")
                await other.locator(".calendar-kind tbody tr").last.locator("input[data-field=end]").fill("10")
                await other.get_by_role("button", name="Bakım (maintenance)").click()
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=start]").fill("3")
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=end]").fill("7")
                await other.locator("#calendar-validate").click()
                await other.wait_for_function("document.querySelector('.calendar-kind input[aria-invalid=true]')!==null")
                assert await other.evaluate("document.activeElement.getAttribute('data-field')") == "start"
                await other.get_by_role("button", name="Çalışma (available)").click()
                await other.locator(".calendar-kind tbody tr").last.get_by_role("button", name="Sil").click()
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=end]").fill("10")
                await other.get_by_role("button", name="Bakım (maintenance)").click()
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=start]").fill("4")
                await other.locator(".calendar-kind tbody tr").first.locator("input[data-field=end]").fill("5")
                await other.locator("#calendar-validate").click()
                await other.wait_for_function("window.QITCalendarEditor.state.status==='PREVIEWED'")
                await other.locator("#calendar-approve").click()
                await other.wait_for_function("window.QITCalendarEditor.state.status==='APPROVED'")
                assert not await other.locator("#solve").is_disabled()

                async def lose_successful_preview(route):
                    response = await route.fetch()
                    assert response.status == 200
                    await route.abort("failed")

                await other.route("**/v1/business/production/editor/preview",
                                  lose_successful_preview)
                await other.locator("#calendar-edit-manual").click()
                await other.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                await other.locator("#calendar-validate").click()
                await other.wait_for_function("window.QITCalendarEditor.state.status==='YOK'")
                assert await other.locator("#solve").is_disabled()
                assert "Kaynağı yeniden açın" in await other.locator("#calendar-status").inner_text()
                await other.locator("#production-calendar").set_input_files(str(tmp_path / "calendar.csv"))
                await other.locator("#production-preview-button").click()
                await other.wait_for_function("productionPreview?.schema_version===2")
                assert await other.locator("#production-approve").is_enabled()
                assert not errors
                await browser.close()

        asyncio.run(exercise())
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_editor_chrome_128_machines_2048_intervals_pagination_metrics(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    machines = [f"M{i}" for i in range(1, 129)]
    def csv_file(kind, header, rows):
        path = tmp_path / f"{kind}.csv"
        with path.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)
        return path
    paths = {
        "machines": csv_file("machines", ["name"], ((m,) for m in machines)),
        "jobs": csv_file("jobs", ["name", "processing_times", "eligible_machines",
                                  "release_time", "due_date"],
                         [["J", '{"M128":2}', "M128", "", ""]]),
        "calendar": csv_file("calendar", ["machine_id", "window_type", "start", "end"],
                             ((m, "available", 2*i, 2*i+1)
                              for m in [*machines[:15], machines[-1]] for i in range(128))),
        "metadata": csv_file("metadata", ["schema_version", "horizon", "time_unit"],
                             [["2", "300", "minute"]]),
    }
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True,
                                         args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            page.locator("[data-workflow=production]").click()
            page.locator("#production-entry-import").click()
            page.locator("#production-version").select_option("v2")
            for kind, path in paths.items():
                page.locator(f"#production-{kind}").set_input_files(str(path))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#calendar-edit-import').disabled",
                                   timeout=20000)
            page.locator("#calendar-edit-import").click()
            page.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
            metrics = page.evaluate("""() => {
              const pick=(values)=>{values.sort((a,b)=>a-b);return values[Math.ceil(values.length*.95)-1]};
              const machine=document.querySelector('#calendar-machine');
              const machineTimes=[];
              for(let i=0;i<35;i++){
                machine.value=i%2?'M1':'M128';
                const a=performance.now();machine.dispatchEvent(new Event('change'));
                if(i>=5)machineTimes.push(performance.now()-a);
              }
              machine.value='M128';machine.dispatchEvent(new Event('change'));
              const firstVisible=document.querySelectorAll('.calendar-kind tbody tr').length;
              const pageTimes=[];
              for(let i=0;i<35;i++){
                const button=document.querySelector('.calendar-kind .actions button:nth-child(2)');
                const a=performance.now();button.click();pageTimes.push(performance.now()-a);
                document.querySelector('.calendar-kind .actions button:first-child').click();
              }
              const focusTimes=[];
              for(let i=0;i<35;i++){
                const a=performance.now();
                document.querySelector('.calendar-add').click();
                const buttons=document.querySelectorAll('.calendar-kind tbody button');
                buttons[buttons.length-1].click();
                if(i>=5)focusTimes.push(performance.now()-a);
              }
              return {machine_p95:pick(machineTimes),page_p95:pick(pageTimes.slice(5)),
                focus_p95:pick(focusTimes),
                dom:document.querySelector('#calendar-editor').querySelectorAll('*').length,
                rows:window.QITCalendarEditor.state.rows.M128.available.length,
                firstVisible,visible:document.querySelectorAll('.calendar-kind tbody tr').length,
                focused:document.activeElement?.tagName};
            }""")
            print("Task 27C-B Chrome metrics:", metrics)
            assert metrics["rows"] == 128
            assert metrics["firstVisible"] == 50 and metrics["visible"] <= 50 and metrics["dom"] <= 1200
            assert metrics["machine_p95"] <= 200 and metrics["page_p95"] <= 200
            assert metrics["focus_p95"] <= 100
            assert metrics["focused"] == "BUTTON"
            page.locator("#calendar-validate").click()
            page.wait_for_function("QITCalendarEditor.state.status==='PREVIEWED'")
            initial_samples = []
            for index in range(35):
                page.locator("#calendar-edit-manual").click()
                page.wait_for_function("QITCalendarEditor.state.status==='EDITING'")
                sample = page.evaluate("performance.getEntriesByName('qit-editor-initial').at(-1).duration")
                if index >= 5:
                    initial_samples.append(sample)
                page.locator("#calendar-validate").click()
                page.wait_for_function("QITCalendarEditor.state.status==='PREVIEWED'")
            initial_samples.sort()
            initial_p95 = initial_samples[28]
            print("Task 27C-B initial render p95:", initial_p95)
            assert initial_p95 <= 200
            page.locator("#calendar-edit-manual").click()
            page.wait_for_function("QITCalendarEditor.state.status==='EDITING'")
            page.locator("#calendar-machine").select_option("M128")
            page.locator(".calendar-add").click()
            assert "129 aralık" in page.locator(".calendar-kind").inner_text()
            page.locator("#calendar-validate").focus()
            page.keyboard.press("Enter")
            page.wait_for_function("document.querySelector('#calendar-errors button')!==null")
            assert page.locator(".calendar-kind input[aria-invalid=true]").count() == 1
            assert "129" in page.locator(".calendar-kind").inner_text()
            assert page.evaluate("document.activeElement.getAttribute('aria-invalid')") == "true"
            page.locator(".calendar-kind tbody button").last.click()
            assert "128 aralık" in page.locator(".calendar-kind").inner_text()
            page.locator(".calendar-add").focus()
            page.keyboard.press("Tab")
            page.keyboard.press("Shift+Tab")
            assert page.evaluate("document.activeElement.classList.contains('calendar-add')")
            page.keyboard.press("Space")
            assert "129 aralık" in page.locator(".calendar-kind").inner_text()
            focused = page.evaluate("""() => ({tag:document.activeElement.tagName,
              label:document.activeElement.getAttribute('aria-label'),
              described:document.activeElement.getAttribute('aria-describedby')})""")
            assert focused["tag"] == "INPUT" and "M128" in focused["label"] and focused["described"]
            # The first confirmation returns to the dirty editor; the second discards it.
            page.once("dialog", lambda dialog: dialog.dismiss())
            page.locator("[data-workflow=advanced]").click()
            assert page.evaluate("window.QITCalendarEditor.state.status") == "EDITING"
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator("[data-workflow=advanced]").click()
            page.wait_for_function("window.QITCalendarEditor.state.status==='YOK'")
            assert page.locator("#solve").is_disabled()
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_editor_chrome_lost_approval_refresh_and_real_restart(tmp_path):
    pytest.importorskip("playwright.async_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from playwright.async_api import async_playwright
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    def launch():
        return subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    server = launch()
    url = f"http://127.0.0.1:{port}/"
    def ready():
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                return
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        pytest.fail("server did not start")
    try:
        ready()
        async def exercise():
            nonlocal server
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(executable_path=str(chrome), headless=True,
                                                   args=["--no-sandbox"])
                context = await browser.new_context()
                page = await context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.goto(url)
                await page.locator("[data-workflow=production]").click()
                await page.locator("#entities").fill("J")
                await page.locator("#targets").fill("M")
                await page.locator('[data-cost="parallel_machine_scheduling|J|M"]').fill("2")
                async def prepare():
                    await page.locator("#calendar-start-manual").click()
                    await page.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                    await page.locator(".calendar-add").click()
                    await page.locator(".calendar-kind input[data-field=end]").fill("10")
                    await page.locator("#calendar-validate").click()
                    await page.wait_for_function("window.QITCalendarEditor.state.status==='PREVIEWED'")
                async def lose_failed_start(route):
                    await route.abort("failed")
                await page.route("**/v1/business/production/editor/start", lose_failed_start)
                await page.locator("#calendar-start-manual").click()
                await page.wait_for_function("document.querySelector('#calendar-status').textContent.includes('Editör açılamadı')")
                await page.unroute("**/v1/business/production/editor/start", lose_failed_start)
                async def lose_start(route):
                    response = await route.fetch()
                    assert response.status == 200
                    await route.abort("failed")
                await page.route("**/v1/business/production/editor/start", lose_start)
                await page.locator("#calendar-start-manual").click()
                await page.wait_for_function("document.querySelector('#calendar-status').textContent.includes('Editör açılamadı')")
                assert await page.evaluate("window.QITCalendarEditor.state.status") == "YOK"
                assert await page.locator("#solve").is_disabled()
                await page.unroute("**/v1/business/production/editor/start", lose_start)
                await page.locator("#calendar-start-manual").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                await page.locator(".calendar-add").click()
                await page.locator(".calendar-kind input[data-field=start]").fill("5")
                await page.locator(".calendar-kind input[data-field=end]").fill("4")
                async def lose_failed_preview(route):
                    response = await route.fetch()
                    assert response.status == 422
                    await route.abort("failed")
                await page.route("**/v1/business/production/editor/preview", lose_failed_preview)
                await page.locator("#calendar-validate").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='YOK'")
                await page.unroute("**/v1/business/production/editor/preview", lose_failed_preview)
                await prepare()
                async def lose_failed_approval(route):
                    await route.abort("failed")
                await page.route("**/v1/business/production/approve", lose_failed_approval)
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='YOK'")
                await page.unroute("**/v1/business/production/approve", lose_failed_approval)
                await prepare()
                async def lose_approval(route):
                    response = await route.fetch()
                    assert response.status == 200
                    await route.abort("failed")
                await page.route("**/v1/business/production/approve", lose_approval)
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='YOK'")
                assert await page.locator("#solve").is_disabled()
                await page.unroute("**/v1/business/production/approve", lose_approval)
                await prepare()
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='APPROVED'")
                async def lose_failed_invalidate(route):
                    await route.abort("failed")
                await page.route("**/v1/business/production/invalidate", lose_failed_invalidate)
                await page.locator("#calendar-cancel").click()
                await page.wait_for_function("document.querySelector('#calendar-status').textContent.includes('İptal yanıtı alınamadı')")
                await page.unroute("**/v1/business/production/invalidate", lose_failed_invalidate)
                await prepare()
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='APPROVED'")
                async def lose_invalidate(route):
                    response = await route.fetch()
                    assert response.status == 200
                    await route.abort("failed")
                await page.route("**/v1/business/production/invalidate", lose_invalidate)
                await page.locator("#calendar-cancel").click()
                await page.wait_for_function("document.querySelector('#calendar-status').textContent.includes('İptal yanıtı alınamadı')")
                assert await page.evaluate("window.QITCalendarEditor.state.status") == "YOK"
                assert await page.locator("#solve").is_disabled()
                await page.unroute("**/v1/business/production/invalidate", lose_invalidate)
                await prepare()
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("window.QITCalendarEditor.state.status==='APPROVED'")
                identity = await page.evaluate("""() => ({approval:QITCalendarEditor.state.approvalId,
                  epoch:QITCalendarEditor.state.epoch,digest:QITCalendarEditor.state.digest,
                  tab:QITCalendarEditor.tabId})""")
                await page.reload()
                assert await page.evaluate("window.QITCalendarEditor.state.status") == "YOK"
                assert await page.locator("#solve").is_disabled()
                stale_tab = await page.evaluate("""async identity => {
                  const response=await fetch('/v1/business/production/decision/solve',{
                    method:'POST',headers:{'Content-Type':'application/json','X-QIT-Tab-ID':QITCalendarEditor.tabId},
                    body:JSON.stringify({approval_id:identity.approval,session_epoch:identity.epoch,
                      canonical_sha256:identity.digest})});return [response.status,(await response.json()).error.code]
                }""", identity)
                assert stale_tab == [409, "EDITOR_TAB_MISMATCH"]
                server.terminate()
                server.wait(timeout=10)
                server = launch()
                ready()
                after_restart = await page.evaluate("""async identity => {
                  const response=await fetch('/v1/business/production/decision/solve',{
                    method:'POST',headers:{'Content-Type':'application/json','X-QIT-Tab-ID':identity.tab},
                    body:JSON.stringify({approval_id:identity.approval,session_epoch:identity.epoch,
                      canonical_sha256:identity.digest})});return [response.status,(await response.json()).error.code]
                }""", identity)
                assert after_restart == [409, "APPROVAL_NOT_FOUND"]
                assert await page.locator("#solve").is_disabled()
                assert not errors
                await browser.close()
        asyncio.run(exercise())
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_editor_chrome_preview_race_both_lock_orders(tmp_path):
    pytest.importorskip("playwright.async_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from playwright.async_api import async_playwright
    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")
        async def exercise():
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(executable_path=str(chrome), headless=True,
                                                   args=["--no-sandbox"])
                page = await browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("dialog", lambda dialog: asyncio.create_task(dialog.accept()))
                await page.goto(url)
                await page.locator("[data-workflow=production]").click()
                await page.locator("#entities").fill("J")
                await page.locator("#targets").fill("M")
                await page.locator('[data-cost="parallel_machine_scheduling|J|M"]').fill("2")
                async def start_a():
                    await page.locator("#calendar-start-manual").click()
                    await page.wait_for_function("window.QITCalendarEditor.state.status==='EDITING'")
                    await page.locator(".calendar-add").click()
                    await page.locator(".calendar-kind input[data-field=end]").fill("10")
                    return await page.evaluate("QITCalendarEditor.state.editId")
                async def import_b():
                    await page.locator("#production-entry-import").click()
                    await page.locator("#production-version").select_option("v2")
                    for kind in ("machines", "jobs", "calendar", "metadata"):
                        await page.locator(f"#production-{kind}").set_input_files(str(tmp_path / f"{kind}.csv"))
                    await page.locator("#production-preview-button").click()
                    await page.wait_for_function("productionPreview?.schema_version===2")
                    preview_id = await page.evaluate("productionPreview.preview_id")
                    await page.locator("#production-approve").click()
                    await page.wait_for_function("productionV2Approval!==null")
                    return preview_id, await page.evaluate("productionV2Approval")
                # A request has not reached the server when B takes the slot.
                old_a = await start_a()
                entered, release = asyncio.Event(), asyncio.Event()
                rejected_a = asyncio.Event()
                async def hold_before(route):
                    entered.set()
                    await release.wait()
                    response = await route.fetch()
                    assert response.status == 409
                    rejected_a.set()
                    await route.fulfill(response=response)
                await page.route("**/v1/business/production/editor/preview", hold_before)
                await page.locator("#calendar-validate").click()
                await asyncio.wait_for(entered.wait(), 10)
                b_id, b_approval = await import_b()
                release.set()
                await asyncio.wait_for(rejected_a.wait(), 10)
                await page.wait_for_timeout(250)
                assert await page.evaluate("productionPreview?.preview_id") == b_id
                assert await page.evaluate("productionV2Approval") == b_approval
                await page.unroute("**/v1/business/production/editor/preview", hold_before)
                old_status = await page.evaluate("""async editId => {
                  const response=await fetch('/v1/business/production/editor/preview',{
                    method:'POST',headers:{'Content-Type':'application/json','X-QIT-Tab-ID':QITCalendarEditor.tabId},
                    body:JSON.stringify({edit_id:editId,session_epoch:0,editor_revision:0,
                      horizon:'10',time_unit:'minute',machine_calendars:{}})});
                  return response.status
                }""", old_a)
                assert old_status == 409
                # A completed on the server, but its 200 response is held in the network.
                await page.locator("#production-entry-manual").click()
                old_a = await start_a()
                entered, release = asyncio.Event(), asyncio.Event()
                async def hold_after(route):
                    response = await route.fetch()
                    assert response.status == 200
                    entered.set()
                    await release.wait()
                    await route.fulfill(response=response)
                await page.route("**/v1/business/production/editor/preview", hold_after)
                await page.locator("#calendar-validate").click()
                await asyncio.wait_for(entered.wait(), 10)
                b_id, b_approval = await import_b()
                release.set()
                await page.wait_for_timeout(250)
                assert await page.evaluate("productionPreview?.preview_id") == b_id
                assert await page.evaluate("productionV2Approval") == b_approval
                assert await page.locator("#production-approve").is_disabled()
                assert not await page.locator("#solve").is_disabled()
                assert not errors
                await browser.close()
        asyncio.run(exercise())
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_editor_chrome_four_late_decisions_keep_new_approval(tmp_path):
    pytest.importorskip("playwright.async_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from playwright.async_api import async_playwright
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")
        async def exercise():
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(executable_path=str(chrome), headless=True,
                                                   args=["--no-sandbox"])
                context = await browser.new_context(accept_downloads=True)
                page = await context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.goto(url)
                await page.locator("[data-workflow=production]").click()
                await page.locator("#entities").fill("J")
                await page.locator("#targets").fill("M")
                await page.locator('[data-cost="parallel_machine_scheduling|J|M"]').fill("2")
                await page.locator("#calendar-start-manual").click()
                await page.wait_for_function("QITCalendarEditor.state.status==='EDITING'")
                await page.locator(".calendar-add").click()
                await page.locator(".calendar-kind input[data-field=end]").fill("10")
                await page.locator("#calendar-validate").click()
                await page.wait_for_function("QITCalendarEditor.state.status==='PREVIEWED'")
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("QITCalendarEditor.state.status==='APPROVED'")
                await page.locator("#solve").click()
                await page.wait_for_function("document.querySelector('#compare-solvers')!==null")
                old_id = await page.evaluate("QITCalendarEditor.state.approvalId")
                kinds = ("compare", "export", "scenario", "solve")
                entered = {kind: asyncio.Event() for kind in kinds}
                release = asyncio.Event()
                status = {}
                old_operation = {}
                async def hold(route):
                    kind = route.request.url.rsplit("/", 1)[-1]
                    if kind == "scenario":
                        old_operation["id"] = route.request.post_data_json["operation_id"]
                    response = await route.fetch()
                    status[kind] = response.status
                    entered[kind].set()
                    await release.wait()
                    await route.fulfill(response=response)
                await page.route("**/v1/business/production/decision/*", hold)
                await page.locator("#compare-solvers").click()
                await asyncio.wait_for(entered["compare"].wait(), 20)
                await page.locator("#export-json").click()
                await asyncio.wait_for(entered["export"].wait(), 20)
                await page.locator("#run-scenario").click()
                await asyncio.wait_for(entered["scenario"].wait(), 20)
                await page.locator("#solve").click()
                await asyncio.wait_for(asyncio.gather(*(event.wait() for event in entered.values())), 20)
                assert status == {kind: 200 for kind in kinds}
                await page.locator("#calendar-edit-manual").click()
                await page.wait_for_function("QITCalendarEditor.state.status==='EDITING'")
                await page.locator("#calendar-horizon").fill("11")
                await page.locator("#calendar-validate").click()
                await page.wait_for_function("QITCalendarEditor.state.status==='PREVIEWED'")
                await page.locator("#calendar-approve").click()
                await page.wait_for_function("QITCalendarEditor.state.status==='APPROVED'")
                new_id = await page.evaluate("QITCalendarEditor.state.approvalId")
                assert new_id != old_id
                release.set()
                await page.wait_for_timeout(350)
                assert await page.evaluate("QITCalendarEditor.state.status") == "APPROVED"
                assert await page.evaluate("QITCalendarEditor.state.approvalId") == new_id
                assert await page.locator("#compare-solvers").count() == 0
                await page.unroute("**/v1/business/production/decision/*", hold)
                old_export = await page.evaluate("""async operation => {
                  const s=QITCalendarEditor.state;
                  const response=await fetch('/v1/business/production/decision/export',{
                    method:'POST',headers:{'Content-Type':'application/json','X-QIT-Tab-ID':QITCalendarEditor.tabId},
                    body:JSON.stringify({approval_id:s.approvalId,session_epoch:s.epoch,
                      canonical_sha256:s.digest,scenario:true,operation_id:operation})});
                  return [response.status,(await response.json()).error.code]
                }""", old_operation["id"])
                assert old_export == [409, "SCENARIO_OPERATION_STALE"]
                await page.locator("#solve").click()
                await page.wait_for_function("document.querySelector('#run-scenario')!==null")
                await page.locator("#run-scenario").click()
                await page.wait_for_function("document.querySelector('#scenario-output h3')!==null")
                async with page.expect_download() as download_info:
                    await page.locator("#export-json").click()
                download = await download_info.value
                import json
                packet = json.loads(Path(await download.path()).read_text())
                assert packet["baseline"]["problem"]["horizon"] == 11
                assert packet["operation_id"] != old_operation["id"]
                assert not errors
                await browser.close()
        asyncio.run(exercise())
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_editor_chrome_v1_fractional_roundtrip_and_templates(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    from qit_solver.business.production_import import template_bytes
    for kind in ("machines", "jobs", "calendar", "metadata"):
        (tmp_path / f"{kind}.csv").write_bytes(template_bytes_v2(kind))
    for kind in ("machines", "jobs"):
        (tmp_path / f"v1-{kind}.csv").write_bytes(template_bytes(kind))
    (tmp_path / "v1.xlsx").write_bytes(template_bytes("excel"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True,
                                         args=["--no-sandbox"])
            page = browser.new_page(accept_downloads=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            page.locator("[data-workflow=production]").click()
            page.locator("#entities").fill("J")
            page.locator("#targets").fill("M")
            page.locator('[data-cost="parallel_machine_scheduling|J|M"]').fill("1.5")
            page.locator("#validate").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json')!==null")
            with page.expect_download() as first_info:
                page.locator("#export-json").click()
            import json
            first = json.loads(Path(first_info.value.path()).read_text())
            assert first["problem"]["processing_times"]["J"]["M"] == 1.5
            assert "machine_calendars" not in first["problem"]
            page.locator("#production-entry-import").click()
            page.locator("#production-version").select_option("v2")
            for kind in ("machines", "jobs", "calendar", "metadata"):
                page.locator(f"#production-{kind}").set_input_files(str(tmp_path / f"{kind}.csv"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#calendar-edit-import').disabled")
            page.locator("#calendar-edit-import").click()
            page.wait_for_function("QITCalendarEditor.state.status==='EDITING'")
            page.locator("#calendar-validate").click()
            page.wait_for_function("QITCalendarEditor.state.status==='PREVIEWED'")
            page.locator("#calendar-approve").click()
            page.wait_for_function("QITCalendarEditor.state.status==='APPROVED'")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json')!==null")
            page.locator("#production-entry-manual").click()
            assert page.locator("#solve").is_disabled()
            assert page.locator("#export-json").count() == 0
            page.locator("#validate").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json')!==null")
            with page.expect_download() as final_info:
                page.locator("#export-json").click()
            final = json.loads(Path(final_info.value.path()).read_text())
            assert final["problem"] == first["problem"]
            assert "machine_calendars" not in final["problem"]
            page.locator("#production-entry-import").click()
            page.locator("#production-version").select_option("v1")
            page.locator("#production-machines").set_input_files(str(tmp_path / "v1-machines.csv"))
            page.locator("#production-jobs").set_input_files(str(tmp_path / "v1-jobs.csv"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator("#production-approve").click()
            page.locator("#validate").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json')!==null")
            page.locator("#production-entry-import").click()
            page.locator("#production-workbook").set_input_files(str(tmp_path / "v1.xlsx"))
            page.locator("#production-preview-button").click()
            page.wait_for_function("!document.querySelector('#production-approve').disabled")
            page.locator("#production-approve").click()
            page.locator("#validate").click()
            page.wait_for_function("!document.querySelector('#solve').disabled")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#export-json')!==null")
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


def test_editor_chrome_unicode_key_digest_matches_server():
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path("/usr/bin/google-chrome")
    if not chrome.exists():
        pytest.skip("Chrome unavailable")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-m", "qit_solver", "web", "--port", str(port)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = f"http://127.0.0.1:{port}/"
        for _ in range(100):
            try:
                httpx.get(url, timeout=.5).raise_for_status()
                break
            except (httpx.ConnectError, httpx.ReadTimeout):
                time.sleep(.05)
        else:
            pytest.fail("server did not start")
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(chrome), headless=True,
                                         args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            page.locator("[data-workflow=production]").click()
            page.locator("#entities").fill("J")
            page.locator("#targets").fill("\ue000,\U00010000")
            for machine in ("\ue000", "\U00010000"):
                page.locator(f'[data-cost="parallel_machine_scheduling|J|{machine}"]').fill("2")
            page.locator("#calendar-start-manual").click()
            page.wait_for_function("QITCalendarEditor.state.status==='EDITING'")
            for machine in ("\ue000", "\U00010000"):
                page.locator("#calendar-machine").select_option(machine)
                page.locator(".calendar-add").click()
                page.locator(".calendar-kind input[data-field=end]").fill("10")
            page.locator("#calendar-validate").click()
            page.wait_for_function("QITCalendarEditor.state.status==='PREVIEWED'")
            page.locator("#calendar-approve").click()
            page.wait_for_function("QITCalendarEditor.state.status==='APPROVED'")
            page.locator("#solve").click()
            page.wait_for_function("document.querySelector('#compare-solvers')!==null")
            assert page.evaluate("QITCalendarEditor.state.status") == "APPROVED"
            assert not errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
