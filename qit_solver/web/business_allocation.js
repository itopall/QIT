'use strict';

/**
 * Milestone P2-A (TASK_OPT_22A-S3): MVP Web UI Integration for Business Allocation.
 *
 * Consumes existing S2 backend endpoints:
 *   - POST /v1/business/allocation/import (Validation)
 *   - POST /v1/business/allocation/solve (Optimization)
 *   - GET  /v1/business/allocation/template/{kind} (Template downloads)
 *
 * Provides:
 *   - Single (.xlsx, .zip, .json) & Multi-part CSV file upload
 *   - Independent validation & optimization triggers
 *   - Source-located error rendering (file, sheet, row, col, cell, field, value_preview)
 *   - Verified solution presentation (status, cost, assignments, workloads, drops)
 *   - Client-side downloadable JSON result and CSV assignment export
 *   - Fail-closed XSS-safe DOM rendering
 */

(function () {
  let lastImportData = null;
  let lastSolveResult = null;
  let p2aMode = 'single'; // 'single' | 'bundle'
  let isP2ABusy = false;

  const SAMPLE_MINIMAL = {
    resources: [
      { resource_id: 'res_1', capacity: 10, skills: 'python, opt', min_workload: 0, max_workload: 10 },
      { resource_id: 'res_2', capacity: 10, skills: 'python', min_workload: 0, max_workload: 10 }
    ],
    tasks: [
      { task_id: 'task_1', workload: 4, required_skills: 'opt', allow_drop: true, drop_penalty: 100.0, eligible_resources: 'res_1' },
      { task_id: 'task_2', workload: 5, required_skills: 'python', allow_drop: true, drop_penalty: 100.0, eligible_resources: 'res_1, res_2' }
    ],
    costs: [
      { task_id: 'task_1', resource_id: 'res_1', cost: 15.0 },
      { task_id: 'task_2', resource_id: 'res_1', cost: 25.0 },
      { task_id: 'task_2', resource_id: 'res_2', cost: 20.0 }
    ],
    metadata: {
      schema_version: 'QITBusinessIngestionV1',
      problem_id: 'p2a-minimal-sample',
      drop_enabled: true,
      drop_option: '__drop__'
    }
  };

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    if (className) {
      node.className = className;
    }
    return node;
  }

  function setStatus(msg, isError = false) {
    const node = $('p2a-status');
    if (!node) return;
    node.textContent = msg;
    node.classList.toggle('error', isError);
  }

  function clearError() {
    const errBox = $('p2a-error');
    if (!errBox) return;
    errBox.replaceChildren();
    errBox.hidden = true;
  }

  function renderError(status_code, errObj) {
    const errBox = $('p2a-error');
    if (!errBox) return;
    errBox.replaceChildren();
    errBox.hidden = false;

    const code = errObj?.code || 'ERROR';
    const message = errObj?.message || 'İşlem sırasında bir hata oluştu.';
    const details = errObj?.details || {};
    const issue = details?.issue;

    const titleEl = el('strong', `Hata [${code}]: `);
    const msgEl = el('span', message);
    const pMain = el('p', '', 'p2a-error-main');
    pMain.append(titleEl, msgEl);
    errBox.append(pMain);

    // Contextual guidance based on HTTP status code
    let guidance = null;
    if (status_code === 413) {
      guidance = 'Dosya veya içerik boyutu sınırı aşıldı. Dosya boyutunu küçültün (azami 5 MB, ZIP için 128 dosya).';
    } else if (status_code === 415) {
      guidance = 'Desteklenmeyen dosya türü. Lütfen Excel (.xlsx), ZIP (.zip), JSON (.json) veya CSV dosyaları seçin.';
    } else if (status_code === 422) {
      guidance = 'Veri doğrulama hatası. Aşağıda belirtilen hücre ve tablo kısıtlarını kontrol edin.';
    } else if (status_code === 429) {
      guidance = 'Sunucu şu anda başka bir işlemi yürütüyor. Lütfen birkaç saniye sonra tekrar deneyin.';
    } else if (status_code === 504 || status_code === 507) {
      guidance = 'Çözücü zaman aşımına uğradı veya bellek sınırını aştı. Daha küçük bir problem ile deneyin.';
    }

    if (guidance) {
      errBox.append(el('p', guidance, 'muted'));
    }

    // Source-located issue details (file, sheet, row, col, cell, field, value_preview)
    if (issue && typeof issue === 'object') {
      const locTable = el('table', '', 'p2a-loc-table');
      const thead = el('thead');
      const trH = el('tr');
      trH.append(el('th', 'Konum'));
      trH.append(el('th', 'Alan'));
      trH.append(el('th', 'Hücre'));
      trH.append(el('th', 'Değer Önizlemesi'));
      thead.append(trH);
      locTable.append(thead);

      const tbody = el('tbody');
      const trB = el('tr');

      const locParts = [];
      if (issue.file) locParts.push(`Dosya: ${issue.file}`);
      if (issue.sheet) locParts.push(`Sayfa: ${issue.sheet}`);
      if (issue.row !== null && issue.row !== undefined) locParts.push(`Satır: ${issue.row}`);

      trB.append(el('td', locParts.join(' · ') || '—'));
      trB.append(el('td', issue.field || '—'));
      trB.append(el('td', issue.cell || issue.column || '—'));
      trB.append(el('td', issue.value_preview !== null && issue.value_preview !== undefined ? String(issue.value_preview) : '—'));
      tbody.append(trB);
      locTable.append(tbody);

      const wrap = el('div', '', 'table-scroll');
      wrap.append(locTable);
      errBox.append(wrap);
    }
  }

  function setBusy(val) {
    isP2ABusy = val;
    $('p2a-validate-btn').disabled = val;
    $('p2a-load-example-btn').disabled = val;
    $('p2a-clear-btn').disabled = val;
    $('p2a-solve-btn').disabled = val || !lastImportData;
  }

  function buildFormData() {
    const form = new FormData();
    const solverVal = $('p2a-solver-select') ? $('p2a-solver-select').value : 'auto';
    form.append('solver', solverVal);

    const timeLimitInput = $('p2a-time-limit');
    if (timeLimitInput && timeLimitInput.value.trim() !== '') {
      const parsed = parseFloat(timeLimitInput.value.trim());
      if (!isNaN(parsed) && parsed > 0) {
        form.append('cp_sat_time_limit', parsed);
      }
    }

    if (p2aMode === 'single') {
      const fileInput = $('p2a-single-file');
      if (!fileInput || !fileInput.files || fileInput.files.length === 0) {
        throw new Error('Lütfen bir dosya (.xlsx, .zip veya .json) seçin.');
      }
      form.append('file', fileInput.files[0]);
    } else {
      const resFile = $('p2a-resources-file')?.files?.[0];
      const tasksFile = $('p2a-tasks-file')?.files?.[0];
      const costsFile = $('p2a-costs-file')?.files?.[0];
      const metaFile = $('p2a-metadata-file')?.files?.[0];

      if (!resFile || !tasksFile || !costsFile) {
        throw new Error('Ayrı CSV yüklemesi için resources.csv, tasks.csv ve costs.csv dosyalarının tümü zorunludur.');
      }
      form.append('resources', resFile);
      form.append('tasks', tasksFile);
      form.append('costs', costsFile);
      if (metaFile) {
        form.append('metadata', metaFile);
      }
    }
    return form;
  }

  function renderValidationPreview(data) {
    const previewBox = $('p2a-preview');
    if (!previewBox) return;
    previewBox.replaceChildren();
    previewBox.hidden = false;

    const title = el('h3', 'Veri Doğrulama Başarılı');
    previewBox.append(title);

    const dl = el('dl');
    function addPair(key, value) {
      const div = el('div');
      div.append(el('dt', key), el('dd', value));
      dl.append(div);
    }

    addPair('Problem ID', data.canonical_problem?.problem_id || data.problem_id || '—');
    addPair('Şema Sürümü', data.schema_version || 'QITBusinessIngestionV1');
    addPair('Kaynak Sayısı', data.counts?.resources ?? '—');
    addPair('Görev Sayısı', data.counts?.tasks ?? '—');
    addPair('Maliyet Satırı Sayısı', data.counts?.costs ?? '—');
    addPair('Kanonik Doğrulama', data.valid ? 'GEÇERLİ (VALID)' : 'GEÇERSİZ');

    previewBox.append(dl);

    if (data.canonical_digest) {
      const pDigest = el('p', `Kanonik SHA-256 Digest: ${data.canonical_digest}`, 'muted');
      previewBox.append(pDigest);
    }

    const tip = el('p', 'Veriler bağımsız olarak doğrulandı. Optimizasyonu başlatabilirsiniz.');
    previewBox.append(tip);
  }

  function renderSolutionResult(data) {
    const resultBox = $('p2a-result');
    if (!resultBox) return;
    resultBox.replaceChildren();
    resultBox.hidden = false;

    const hHead = el('h3', 'Optimizasyon Sonucu');
    resultBox.append(hHead);

    // Summary Metric Cards
    const metricsDiv = el('div', '', 'result-metrics');
    function addMetric(key, val) {
      const d = el('div');
      d.append(el('dt', key), el('dd', val));
      metricsDiv.append(d);
    }

    addMetric('Durum', data.solver_status || 'SUCCESS');
    addMetric('Çözücü', data.solver_id || 'cp_sat');
    addMetric('Toplam Maliyet', typeof data.total_cost === 'number' ? data.total_cost.toLocaleString('tr-TR', { maximumFractionDigits: 3 }) : String(data.total_cost));
    addMetric('Doğrulama', data.validation_status || 'VALID');
    addMetric('Atanan Görevler', Object.keys(data.assignment || {}).length);
    addMetric('Düşürülen Görevler', (data.dropped_tasks || []).length);

    resultBox.append(metricsDiv);

    // Download Buttons
    const actionsDiv = el('div', '', 'actions');
    actionsDiv.style.marginTop = '16px';
    actionsDiv.style.marginBottom = '16px';

    const btnJson = el('button', 'Sonucu İndir (JSON)', 'subtle');
    btnJson.type = 'button';
    btnJson.id = 'p2a-download-json-btn';
    btnJson.addEventListener('click', downloadJSONResult);

    const btnCsv = el('button', 'Atama Tablosunu İndir (CSV)', 'subtle');
    btnCsv.type = 'button';
    btnCsv.id = 'p2a-download-csv-btn';
    btnCsv.addEventListener('click', downloadCSVAssignments);

    actionsDiv.append(btnJson, btnCsv);
    resultBox.append(actionsDiv);

    // Assignment Table
    const hAssign = el('h4', 'Görev → Kaynak Atamaları');
    resultBox.append(hAssign);

    const assignTable = el('table');
    const theadA = el('thead');
    const trHA = el('tr');
    trHA.append(el('th', 'Görev ID'));
    trHA.append(el('th', 'Atanan Kaynak ID'));
    trHA.append(el('th', 'Durum'));
    theadA.append(trHA);
    assignTable.append(theadA);

    const tbodyA = el('tbody');
    const assignment = data.assignment || {};
    const droppedSet = new Set(data.dropped_tasks || []);

    const taskIds = Object.keys(assignment).sort();
    if (taskIds.length === 0) {
      const trEmpty = el('tr');
      const tdEmpty = el('td', 'Atama bulunamadı.', 'muted');
      tdEmpty.colSpan = 3;
      trEmpty.append(tdEmpty);
      tbodyA.append(trEmpty);
    } else {
      for (const t of taskIds) {
        const tr = el('tr');
        const res = assignment[t];
        const isDropped = droppedSet.has(t) || res === '__drop__';
        tr.append(el('td', t));
        tr.append(el('td', isDropped ? '(Atanmadı)' : res));
        tr.append(el('td', isDropped ? 'Düşürüldü' : 'Atandı'));
        tbodyA.append(tr);
      }
    }
    assignTable.append(tbodyA);
    const wrapA = el('div', '', 'table-scroll');
    wrapA.append(assignTable);
    resultBox.append(wrapA);

    // Resource Usage and Workload Table
    const hUsage = el('h4', 'Kaynak Kullanımı ve İş Yükü Dağılımı');
    hUsage.style.marginTop = '20px';
    resultBox.append(hUsage);

    const usageTable = el('table');
    const theadU = el('thead');
    const trHU = el('tr');
    trHU.append(el('th', 'Kaynak ID'));
    trHU.append(el('th', 'Atanan Görev Adedi'));
    trHU.append(el('th', 'Toplam İş Yükü (Saat)'));
    theadU.append(trHU);
    usageTable.append(theadU);

    const tbodyU = el('tbody');
    const usage = data.resource_usage || {};
    const workload = data.resource_workload || {};
    const resourceIds = Object.keys(usage).sort();

    if (resourceIds.length === 0) {
      const trEmpty = el('tr');
      const tdEmpty = el('td', 'Kaynak bilgisi yok.', 'muted');
      tdEmpty.colSpan = 3;
      trEmpty.append(tdEmpty);
      tbodyU.append(trEmpty);
    } else {
      for (const r of resourceIds) {
        const tr = el('tr');
        tr.append(el('td', r));
        tr.append(el('td', usage[r] ?? 0));
        tr.append(el('td', workload[r] ?? '—'));
        tbodyU.append(tr);
      }
    }
    usageTable.append(tbodyU);
    const wrapU = el('div', '', 'table-scroll');
    wrapU.append(usageTable);
    resultBox.append(wrapU);

    // Optional Collapsible Technical Details
    if (data.solver_result) {
      const details = el('details');
      details.style.marginTop = '18px';
      const summary = el('summary', 'Teknik Çözücü Çıktısı (solver_result JSON)');
      const pre = el('pre', JSON.stringify(data.solver_result, null, 2));
      details.append(summary, pre);
      resultBox.append(details);
    }
  }

  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadJSONResult() {
    if (!lastSolveResult) return;
    const pid = lastSolveResult.problem_id || 'p2a-solution';
    const jsonStr = JSON.stringify(lastSolveResult, null, 2);
    const blob = new Blob([jsonStr], { type: 'application/json;charset=utf-8' });
    triggerDownload(blob, `qit-solution-${pid}.json`);
  }

  function downloadCSVAssignments() {
    if (!lastSolveResult) return;
    const pid = lastSolveResult.problem_id || 'p2a-assignment';
    const assignment = lastSolveResult.assignment || {};
    const droppedSet = new Set(lastSolveResult.dropped_tasks || []);

    let csv = '\ufefftask_id,resource_id,status\r\n';
    for (const t of Object.keys(assignment).sort()) {
      const r = assignment[t];
      const isDrop = droppedSet.has(t) || r === '__drop__';
      const safeT = `"${t.replace(/"/g, '""')}"`;
      const safeR = `"${(isDrop ? '__drop__' : r).replace(/"/g, '""')}"`;
      const statusStr = isDrop ? '"DROPPED"' : '"ASSIGNED"';
      csv += `${safeT},${safeR},${statusStr}\r\n`;
    }

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    triggerDownload(blob, `qit-assignment-${pid}.csv`);
  }

  async function handleValidate() {
    clearError();
    let form;
    try {
      form = buildFormData();
    } catch (e) {
      setStatus(e.message, true);
      return;
    }

    setBusy(true);
    setStatus('Veriler bağımsız alt-süreçte doğrulanıyor…');

    try {
      const res = await fetch('/v1/business/allocation/import', {
        method: 'POST',
        body: form
      });
      const data = await res.json();
      if (!res.ok) {
        lastImportData = null;
        $('p2a-solve-btn').disabled = true;
        renderError(res.status, data?.error);
        setStatus('Veri doğrulama başarısız oldu.', true);
        return;
      }

      lastImportData = data;
      renderValidationPreview(data);
      $('p2a-solve-btn').disabled = false;
      setStatus('Veri doğrulama başarılı. Optimizasyonu başlatabilirsiniz.');
    } catch (err) {
      lastImportData = null;
      setStatus('Sunucu ile iletişim kurulamadı.', true);
    } finally {
      setBusy(false);
    }
  }

  async function handleSolve() {
    clearError();
    let form;
    try {
      form = buildFormData();
    } catch (e) {
      setStatus(e.message, true);
      return;
    }

    setBusy(true);
    setStatus('CP-SAT optimizasyonu izole süreçte yürütülüyor…');

    try {
      const res = await fetch('/v1/business/allocation/solve', {
        method: 'POST',
        body: form
      });
      const data = await res.json();
      if (!res.ok) {
        lastSolveResult = null;
        renderError(res.status, data?.error);
        setStatus('Optimizasyon işlemi başarısız oldu.', true);
        return;
      }

      lastSolveResult = data;
      renderSolutionResult(data);
      setStatus(`Optimizasyon tamamlandı. Toplam Maliyet: ${Number(data.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 })} (${data.solver_status})`);
    } catch (err) {
      lastSolveResult = null;
      setStatus('Optimizasyon isteği tamamlanamadı.', true);
    } finally {
      setBusy(false);
    }
  }

  function handleLoadExample() {
    clearError();
    // In single file mode, create an in-memory File for the minimal JSON sample
    const jsonStr = JSON.stringify(SAMPLE_MINIMAL, null, 2);
    const file = new File([jsonStr], 'minimal-sample.json', { type: 'application/json' });

    // Set it to single input
    switchTab('single');
    const input = $('p2a-single-file');
    if (input) {
      const dt = new DataTransfer();
      dt.items.add(file);
      input.files = dt.files;
    }

    setStatus('Örnek veri (minimal-sample.json) yüklendi. Veriyi Doğrula düğmesine basın.');
    $('p2a-solve-btn').disabled = true;
    $('p2a-preview').hidden = true;
    $('p2a-result').hidden = true;
  }

  function handleClear() {
    clearError();
    lastImportData = null;
    lastSolveResult = null;

    if ($('p2a-single-file')) $('p2a-single-file').value = '';
    if ($('p2a-resources-file')) $('p2a-resources-file').value = '';
    if ($('p2a-tasks-file')) $('p2a-tasks-file').value = '';
    if ($('p2a-costs-file')) $('p2a-costs-file').value = '';
    if ($('p2a-metadata-file')) $('p2a-metadata-file').value = '';
    if ($('p2a-time-limit')) $('p2a-time-limit').value = '';
    if ($('p2a-solver-select')) $('p2a-solver-select').value = 'auto';

    if ($('p2a-preview')) $('p2a-preview').hidden = true;
    if ($('p2a-result')) $('p2a-result').hidden = true;

    $('p2a-solve-btn').disabled = true;
    setStatus('Lütfen bir dosya seçin veya örnek yükleyin.');
  }

  function switchTab(mode) {
    p2aMode = mode;
    const isSingle = mode === 'single';
    $('p2a-tab-single')?.classList.toggle('active', isSingle);
    $('p2a-tab-single')?.setAttribute('aria-selected', isSingle ? 'true' : 'false');
    $('p2a-tab-bundle')?.classList.toggle('active', !isSingle);
    $('p2a-tab-bundle')?.setAttribute('aria-selected', !isSingle ? 'true' : 'false');

    if ($('p2a-single-panel')) $('p2a-single-panel').hidden = !isSingle;
    if ($('p2a-bundle-panel')) $('p2a-bundle-panel').hidden = isSingle;

    lastImportData = null;
    $('p2a-solve-btn').disabled = true;
    clearError();
    setStatus(isSingle ? 'Tekil dosya (.xlsx, .zip veya .json) seçin.' : 'Ayrı CSV dosyalarını seçin.');
  }

  function bindEvents() {
    $('p2a-tab-single')?.addEventListener('click', () => switchTab('single'));
    $('p2a-tab-bundle')?.addEventListener('click', () => switchTab('bundle'));
    $('p2a-validate-btn')?.addEventListener('click', handleValidate);
    $('p2a-solve-btn')?.addEventListener('click', handleSolve);
    $('p2a-load-example-btn')?.addEventListener('click', handleLoadExample);
    $('p2a-clear-btn')?.addEventListener('click', handleClear);

    // Invalidate ready state when file selections change
    const inputs = ['p2a-single-file', 'p2a-resources-file', 'p2a-tasks-file', 'p2a-costs-file', 'p2a-metadata-file'];
    for (const id of inputs) {
      $(id)?.addEventListener('change', () => {
        lastImportData = null;
        $('p2a-solve-btn').disabled = true;
        clearError();
        setStatus('Dosya seçildi. Veriyi Doğrula düğmesine basın.');
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindEvents);
  } else {
    bindEvents();
  }

  // Export minimal namespace for browser tests
  window.QITBusinessAllocationUI = {
    handleValidate,
    handleSolve,
    handleLoadExample,
    handleClear,
    switchTab,
    getState: () => ({ lastImportData, lastSolveResult, p2aMode, isP2ABusy })
  };
})();
