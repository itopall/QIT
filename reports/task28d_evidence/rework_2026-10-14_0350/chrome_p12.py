"""Task 28D P12: real Chrome base preview, solve and baseline download."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from scripts.task28a_pilot_oracle import check_schedule

ROOT = Path(__file__).resolve().parent
FIX = Path("fixtures/task28a/base")
BASE = json.loads((FIX / "canonical.json").read_text())


def put(name, value):
    (ROOT / "P12" / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    context = browser.new_context(accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:8028/", wait_until="networkidle")
    page.locator('[data-workflow="production"]').click()
    page.locator("#production-entry-import").click()
    page.locator("#production-version").select_option("v2")
    for kind in ("machines", "jobs", "calendar", "metadata"):
        page.locator("#production-" + kind).set_input_files(str((FIX / (kind + ".csv")).resolve()))
    with page.expect_response(lambda r: r.url.endswith("/v1/business/production/preview")) as prv:
        page.locator("#production-preview-button").click()
    preview_response = prv.value
    preview = preview_response.json()
    with page.expect_response(lambda r: r.url.endswith("/v1/business/production/approve")) as apr:
        page.locator("#production-approve").click()
    approval_response = apr.value
    approval = approval_response.json()
    with page.expect_response(lambda r: r.url.endswith("/v1/business/production/decision/solve")) as sol:
        page.locator("#solve").click()
    solve_response = sol.value
    solve = solve_response.json()
    page.locator("#export-json").wait_for(state="visible")
    with page.expect_response(lambda r: r.url.endswith("/v1/business/production/decision/export")) as exp:
        with page.expect_download() as dl:
            page.locator("#export-json").click()
    export_response = exp.value
    download = dl.value
    data = download.path().read_bytes()
    (ROOT / "P12" / "chrome_downloaded_baseline.json").write_bytes(data)
    downloaded = json.loads(data)
    exported = export_response.json()
    put("chrome_http_chain.json", {
        "run_utc": datetime.now(timezone.utc).isoformat(),
        "browser_version": browser.version,
        "preview_status": preview_response.status,
        "approval_status": approval_response.status,
        "solve_status": solve_response.status,
        "export_status": export_response.status,
        "preview_id_sha256": hashlib.sha256(preview["preview_id"].encode()).hexdigest(),
        "approval_id_sha256": hashlib.sha256(approval["approval_id"].encode()).hexdigest(),
        "approval_canonical_sha256": approval["canonical_sha256"],
        "download_filename": download.suggested_filename,
        "download_bytes_sha256": hashlib.sha256(data).hexdigest(),
        "download_equals_export_http_json": downloaded == exported,
        "download_problem_equals_base_fixture": downloaded["problem"] == BASE,
        "download_solve_equals_ui_solve": downloaded == solve,
        "independent_plan_errors": check_schedule(downloaded["problem"], downloaded["result"]["solution"], downloaded["result"]["objective_value"]),
        "page_errors": errors,
    })
    put("export_http_body.json", exported)
    page.screenshot(path=str(ROOT / "P12" / "base_chrome.png"), full_page=True)
    context.close()
    browser.close()
