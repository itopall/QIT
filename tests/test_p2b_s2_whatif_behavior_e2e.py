"""P2-B/S2 REWORK davranışsal E2E testleri (PR #24 ChatGPT incelemesi maddeleri 2-5).

Gerçek Chrome + gerçek yerel QIT sunucusu kullanılır. Yarış koşulları için tarayıcıda
deterministik bir ``fetch`` kapısı kurulur: eşleşen istekler test ``__qitRelease(i)``
çağırana kadar bekletilir. ``ignoreAbort`` modu, AbortController'ı bilinçli olarak yok
sayarak eski yanıtın yine de teslim edildiği durumu üretir; böylece sıra/revizyon/epoch
korumasının iptalden bağımsız olarak geç yanıtı reddettiği doğrulanır.
"""

from __future__ import annotations

import json

import pytest

from test_p2a_s3_browser_e2e import local_web_server  # noqa: F401  (pytest fixture)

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


def _state(page):
    return page.evaluate("() => window.QITBusinessAllocationUI.getState()")


def _gate(page, patterns, ignore_abort=False):
    page.evaluate(FETCH_GATE_JS, {"patterns": patterns, "ignoreAbort": ignore_abort})


def _gate_count(page):
    return page.evaluate("() => window.__qitGates.length")


def _wait_gate(page, n):
    page.wait_for_function(f"() => window.__qitGates && window.__qitGates.length >= {n}")


def _release(page, i, override=None):
    assert page.evaluate("([i, o]) => window.__qitRelease(i, o)", [i, override]) is True


def _settle(page):
    # Yanıtın JS tarafında tamamen işlenmesi için birkaç mikro/makro görev bekle.
    page.wait_for_timeout(300)


def _open(pw, server):
    browser = pw.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(f"{server}/")
    page.locator('[data-workflow="business-allocation"]').click()
    return browser, page, errors


def _baseline_solved(page):
    page.locator("#p2a-load-example-btn").click()
    page.locator("#p2a-validate-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
    page.locator("#p2a-solve-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-result').hidden")
    st = _state(page)
    assert st["baselineResult"] is not None
    assert page.evaluate("() => window.QITBusinessAllocationUI.isBaselineResultCurrent()") is True
    return st


def _edit(page, table, row, col, value):
    page.locator(f"#p2a-tab-{table}").click()
    page.locator(f"#cell-{table}-{row}-{col}").fill(value)


def _validate_whatif(page):
    page.locator("#p2a-whatif-validate-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-whatif-solve-btn').disabled")


@pytest.fixture
def pw_ctx():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        yield pw


# --- Madde 2: stale response -------------------------------------------------------

@pytest.mark.parametrize("ignore_abort", [False, True], ids=["abort-honored", "abort-ignored"])
def test_stale_whatif_validate_response_after_cell_edit_is_discarded(local_web_server, pw_ctx, ignore_abort):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)
    _edit(page, "costs", 0, "cost", "60")
    rev_before = _state(page)["scenarioRevision"]

    _gate(page, ["/v1/business/allocation/import"], ignore_abort=ignore_abort)
    page.locator("#p2a-whatif-validate-btn").click()
    _wait_gate(page, 1)
    assert _state(page)["whatifValidateInflight"] is True

    # Doğrulama uçuştayken hücre değişir -> abort + sequence/revision invalidation.
    _edit(page, "costs", 0, "cost", "61")
    st = _state(page)
    assert st["scenarioRevision"] > rev_before
    assert st["whatifValidateInflight"] is False
    assert st["isP2ABusy"] is False
    assert page.evaluate("() => window.__qitGates[0].aborted") is True

    # Eski yanıt (cost=60 için GEÇERLİ) sonradan teslim edilir: yeni tablo için yazılmamalı.
    if ignore_abort:
        _release(page, 0)
        _settle(page)
    st = _state(page)
    assert st["whatifImportData"] is None
    assert st["whatifValidatedBody"] is None
    assert page.locator("#p2a-whatif-solve-btn").is_disabled()
    assert "başarıyla doğrulandı" not in page.locator("#p2a-status").inner_text()
    assert errors == []
    browser.close()


@pytest.mark.parametrize("ignore_abort", [False, True], ids=["abort-honored", "abort-ignored"])
def test_stale_whatif_solve_response_after_cell_edit_is_discarded(local_web_server, pw_ctx, ignore_abort):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)
    _edit(page, "costs", 2, "cost", "100")
    _validate_whatif(page)

    _gate(page, ["/v1/business/allocation/solve"], ignore_abort=ignore_abort)
    page.locator("#p2a-whatif-solve-btn").click()
    _wait_gate(page, 1)
    assert _state(page)["whatifSolveInflight"] is True

    _edit(page, "costs", 2, "cost", "101")
    st = _state(page)
    assert st["whatifSolveInflight"] is False and st["isP2ABusy"] is False
    assert page.evaluate("() => window.__qitGates[0].aborted") is True

    if ignore_abort:
        _release(page, 0)
        _settle(page)
    st = _state(page)
    assert st["whatifSolveResult"] is None
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert page.locator("#p2a-whatif-result").is_hidden()
    # Temel çözüm bozulmadan kalır.
    assert st["baselineResult"]["total_cost"] == pytest.approx(35.0)
    assert errors == []
    browser.close()


@pytest.mark.parametrize("action", ["reset", "clear", "load_example", "baseline_revalidate", "new_file"])
def test_inflight_whatif_invalidated_by_state_changes(local_web_server, pw_ctx, tmp_path, action):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)
    _edit(page, "costs", 0, "cost", "60")
    _validate_whatif(page)

    # Çözüm uçuştayken durum değişir; abort yok sayılsa bile eski yanıt yazılmamalı.
    _gate(page, ["/v1/business/allocation/solve"], ignore_abort=True)
    page.locator("#p2a-whatif-solve-btn").click()
    _wait_gate(page, 1)
    epoch_before = _state(page)["baselineEpoch"]

    if action == "reset":
        page.evaluate("document.querySelector('#p2a-reset-edits-btn').disabled = false")
        page.locator("#p2a-reset-edits-btn").click()
    elif action == "clear":
        page.evaluate("document.querySelector('#p2a-clear-btn').disabled = false")
        page.locator("#p2a-clear-btn").click()
    elif action == "load_example":
        page.evaluate("document.querySelector('#p2a-load-example-btn').disabled = false")
        page.locator("#p2a-load-example-btn").click()
    elif action == "baseline_revalidate":
        page.evaluate("() => window.__qitUngate()")
        page.evaluate("document.querySelector('#p2a-validate-btn').disabled = false")
        page.locator("#p2a-validate-btn").click()
        page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
    elif action == "new_file":
        f = tmp_path / "other.json"
        f.write_text(json.dumps({
            "resources": [{"resource_id": "r9", "capacity": 5}],
            "tasks": [{"task_id": "t9", "workload": 1, "allow_drop": True, "drop_penalty": 5.0}],
            "costs": [{"task_id": "t9", "resource_id": "r9", "cost": 1.0}],
        }), encoding="utf-8")
        page.locator("#p2a-single-file").set_input_files(str(f))

    st = _state(page)
    assert st["whatifSolveInflight"] is False
    assert st["whatifImportData"] is None
    assert page.evaluate("() => window.__qitGates[0].aborted") is True
    if action != "reset":
        assert st["baselineEpoch"] > epoch_before
        assert st["baselineResult"] is None

    _release(page, 0)
    _settle(page)
    st = _state(page)
    assert st["whatifSolveResult"] is None
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert page.locator("#p2a-whatif-result").is_hidden()
    assert errors == []
    browser.close()


# --- Madde 3: doğrulanan senaryo == çözülen senaryo ---------------------------------

def test_solve_uses_validated_snapshot_and_rejects_post_validation_drift(local_web_server, pw_ctx):
    browser, page, errors = _open(pw_ctx, local_web_server)
    base = _baseline_solved(page)
    base_digest = base["baselineDigest"]
    _edit(page, "costs", 2, "cost", "100")

    _gate(page, ["/v1/business/allocation/import", "/v1/business/allocation/solve"])
    page.locator("#p2a-whatif-validate-btn").click()
    _wait_gate(page, 1)
    _release(page, 0)
    page.wait_for_function("!document.querySelector('#p2a-whatif-solve-btn').disabled")
    validated_body = page.evaluate("() => window.__qitGates[0].body")
    assert json.loads(validated_body)["costs"][2]["cost"] == 100

    # (a) Input olayı olmadan canlı tabloyu sessizce değiştir (dahili kayma simülasyonu):
    # çözüm reddedilmeli, sunucuya istek gitmemeli.
    page.evaluate("() => { window.QITBusinessAllocationUI.getCurrentTables().costs[2].cost = 1; }")
    page.locator("#p2a-whatif-solve-btn").click()
    _settle(page)
    assert _gate_count(page) == 1
    assert "yeniden doğrulayın" in page.locator("#p2a-status").inner_text()
    assert _state(page)["whatifImportData"] is None
    page.evaluate("() => { window.QITBusinessAllocationUI.getCurrentTables().costs[2].cost = 100; }")

    # (b) Yeniden doğrula; solver seçeneğini değiştir -> what-if geçersiz.
    page.locator("#p2a-whatif-validate-btn").click()
    _wait_gate(page, 2)
    _release(page, 1)
    page.wait_for_function("!document.querySelector('#p2a-whatif-solve-btn').disabled")
    validated_body = page.evaluate("() => window.__qitGates[1].body")

    # (c) Değişiklik yokken çözüm gövdesi doğrulanan gövdeyle bayt bayt aynı olmalı.
    page.locator("#p2a-whatif-solve-btn").click()
    _wait_gate(page, 3)
    solve_body = page.evaluate("() => window.__qitGates[2].body")
    assert solve_body == validated_body
    _release(page, 2)
    page.wait_for_function("!document.querySelector('#p2a-comparison-container').hidden")

    st = _state(page)
    assert st["whatifSolveResult"]["canonical_digest"] == st["whatifImportData"]["canonical_digest"]
    # Temel digest ve temel çözüm değişmez.
    assert st["baselineDigest"] == base_digest
    assert st["baselineResult"]["canonical_digest"] == base_digest
    assert st["baselineResult"]["total_cost"] == pytest.approx(35.0)

    # (d) Sunucu doğrulanandan farklı digest döndürürse fail-closed.
    page.locator("#p2a-whatif-validate-btn").click()
    _wait_gate(page, 4)
    _release(page, 3)
    page.wait_for_function("!document.querySelector('#p2a-whatif-solve-btn').disabled")
    tampered = dict(st["whatifSolveResult"], canonical_digest="QIT_BIZ_V1:" + "0" * 64)
    page.locator("#p2a-whatif-solve-btn").click()
    _wait_gate(page, 5)
    _release(page, 4, {"status": 200, "body": tampered})
    page.wait_for_function("!document.querySelector('#p2a-error').hidden")
    assert "Veri bütünlüğü hatası" in page.locator("#p2a-error").inner_text()
    assert _state(page)["whatifSolveResult"] is None
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert errors == []
    browser.close()


# --- Madde 4: yeni temel veri / sonuç izolasyonu ------------------------------------

def test_new_import_drops_old_baseline_result_and_skips_comparison(local_web_server, pw_ctx):
    browser, page, errors = _open(pw_ctx, local_web_server)
    first = _baseline_solved(page)

    # Yeni içe aktarma (aynı dosya da olsa yeni temel bağlam).
    page.locator("#p2a-validate-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-solve-btn').disabled")
    st = _state(page)
    assert st["baselineResult"] is None
    assert st["baselineEpoch"] > first["baselineEpoch"]
    assert page.evaluate("() => window.QITBusinessAllocationUI.isBaselineResultCurrent()") is False

    _edit(page, "costs", 2, "cost", "100")
    _validate_whatif(page)
    page.locator("#p2a-whatif-solve-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-whatif-result').hidden")
    _settle(page)
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert "karşılaştırma yapılmadı" in page.locator("#p2a-status").inner_text()
    assert errors == []
    browser.close()


@pytest.mark.parametrize("mode", ["http503", "invalid_200"])
def test_failed_baseline_solve_clears_baseline_result(local_web_server, pw_ctx, mode):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)

    if mode == "http503":
        payload = {"status": 503, "body": {"error": {"code": "solver_busy", "message": "Çözücü kapasitesi dolu.", "details": {}}}}
    else:
        payload = {"status": 200, "body": {"validation_status": "VALID", "is_feasible": False}}
    _gate(page, ["/v1/business/allocation/solve"])
    page.locator("#p2a-solve-btn").click()
    _wait_gate(page, 1)
    _release(page, 0, payload)
    page.wait_for_function("!document.querySelector('#p2a-error').hidden")

    st = _state(page)
    assert st["baselineResult"] is None
    assert st["lastSolveResult"] is None
    assert page.locator("#p2a-result").is_hidden()

    page.evaluate("() => window.__qitUngate()")
    _edit(page, "costs", 2, "cost", "100")
    _validate_whatif(page)
    page.locator("#p2a-whatif-solve-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-whatif-result').hidden")
    _settle(page)
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert errors == []
    browser.close()


# --- Madde 5: hata yolları, karşılaştırma bağlama ve atama farkları -----------------

@pytest.mark.parametrize("mode", ["http503", "http504_timeout", "network_error", "bad_json"])
def test_whatif_solve_error_paths_preserve_baseline(local_web_server, pw_ctx, mode):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)
    baseline_html = page.locator("#p2a-result").inner_html()
    _edit(page, "costs", 2, "cost", "100")
    _validate_whatif(page)

    _gate(page, ["/v1/business/allocation/solve"])
    page.locator("#p2a-whatif-solve-btn").click()
    _wait_gate(page, 1)
    if mode == "http503":
        _release(page, 0, {"status": 503, "body": {"error": {"code": "solver_busy", "message": "Çözücü kapasitesi dolu. Lütfen tekrar deneyin.", "details": {}}}})
        page.wait_for_function("!document.querySelector('#p2a-error').hidden")
        assert "solver_busy" in page.locator("#p2a-error").inner_text()
    elif mode == "http504_timeout":
        _release(page, 0, {"status": 504, "body": {"error": {"code": "solver_timeout", "message": "Çözüm zaman aşımına uğradı.", "details": {}}}})
        page.wait_for_function("!document.querySelector('#p2a-error').hidden")
        assert "solver_timeout" in page.locator("#p2a-error").inner_text()
    elif mode == "network_error":
        assert page.evaluate("() => window.__qitFail(0)") is True
        page.wait_for_function("document.querySelector('#p2a-status').textContent.includes('tamamlanamadı')")
    else:
        page.evaluate("""() => { const g = window.__qitGates[0]; g.settled = true;
            g.resolve(new Response('not-json', {status: 200})); }""")
        page.wait_for_function("!document.querySelector('#p2a-error').hidden")
        assert "INVALID_JSON_RESPONSE" in page.locator("#p2a-error").inner_text()

    st = _state(page)
    assert st["whatifSolveResult"] is None
    assert st["isP2ABusy"] is False
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert page.locator("#p2a-result").inner_html() == baseline_html
    assert st["baselineResult"]["total_cost"] == pytest.approx(35.0)
    assert errors == []
    browser.close()


@pytest.mark.parametrize("value", ["abc", "-5", ""])
def test_invalid_cell_values_fail_closed(local_web_server, pw_ctx, value):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)
    baseline_html = page.locator("#p2a-result").inner_html()
    _edit(page, "resources", 0, "capacity", value)
    page.locator("#p2a-whatif-validate-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-error').hidden")
    st = _state(page)
    assert st["whatifImportData"] is None
    assert page.locator("#p2a-whatif-solve-btn").is_disabled()
    assert page.locator("#p2a-result").inner_html() == baseline_html
    assert errors == []
    browser.close()


def test_comparison_binds_digests_and_reports_assignment_diff(local_web_server, pw_ctx):
    browser, page, errors = _open(pw_ctx, local_web_server)
    base = _baseline_solved(page)
    assert base["baselineResult"]["assignment"]["task_2"] == "res_2"

    # task_2@res_2 maliyeti 100 -> task_2 res_1'e (25) kayar: 15 + 25 = 40.
    _edit(page, "costs", 2, "cost", "100")
    _validate_whatif(page)
    page.locator("#p2a-whatif-solve-btn").click()
    page.wait_for_function("!document.querySelector('#p2a-comparison-container').hidden")

    st = _state(page)
    alt = st["whatifSolveResult"]
    assert alt["assignment"]["task_2"] == "res_1"
    assert alt["total_cost"] == pytest.approx(40.0)
    assert alt["canonical_digest"] != st["baselineResult"]["canonical_digest"]

    summary = page.locator("#p2a-comparison-summary").inner_text()
    assert "+5.00" in summary
    assert st["baselineResult"]["canonical_digest"][:16] in summary
    assert alt["canonical_digest"][:16] in summary
    assert "Digestler Farklı" in summary

    rows = page.locator("#p2a-comparison-diff tbody tr")
    by_task = {rows.nth(i).locator("td").nth(0).inner_text(): rows.nth(i).locator("td").nth(3).inner_text()
               for i in range(rows.count())}
    assert by_task["task_1"] == "Aynı"
    assert by_task["task_2"] == "res_2 → res_1"

    # Sıfırla -> karşılaştırma gizlenir, revizyon artar.
    page.locator("#p2a-reset-edits-btn").click()
    assert page.locator("#p2a-comparison-container").is_hidden()
    assert _state(page)["whatifSolveResult"] is None
    assert errors == []
    browser.close()


def test_solver_option_change_requires_new_validation_and_reload_clears_state(local_web_server, pw_ctx):
    browser, page, errors = _open(pw_ctx, local_web_server)
    _baseline_solved(page)
    _edit(page, "costs", 2, "cost", "100")
    _validate_whatif(page)
    previous_digest = _state(page)["baselineDigest"]

    # Seçenek değişimi mevcut doğrulama snapshot'ını düşürür.
    page.evaluate("""() => { const el = document.querySelector('#p2a-time-limit');
        el.value = '5'; el.dispatchEvent(new Event('input', {bubbles: true})); }""")
    st = _state(page)
    assert st["whatifImportData"] is None
    assert st["baselineResult"] is None
    assert page.locator("#p2a-whatif-solve-btn").is_disabled()
    assert page.locator("#p2a-comparison-container").is_hidden()

    page.reload()
    st = _state(page)
    assert st["baselineResult"] is None
    assert st["whatifImportData"] is None
    assert st["whatifSolveResult"] is None
    assert st["baselineDigest"] is None
    assert previous_digest is not None
    assert errors == []
    browser.close()
