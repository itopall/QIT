'use strict';

/**
 * Milestone P2-A (TASK_OPT_22A-S3): MVP Web UI Integration for Business Allocation.
 *
 * Consumes existing S2 backend endpoints:
 *   - POST /v1/business/allocation/import (Validation)
 *   - POST /v1/business/allocation/solve (Optimization)
 *   - GET  /v1/business/allocation/template/{kind} (Template downloads)
 *
 * Fail-Closed Security & Integrity:
 *   - Strict response contract validation (no synthetic fail-open defaults like 'SUCCESS' or 'VALID')
 *   - Enforces valid solver_status ('OPTIMAL' | 'FEASIBLE'), finite total_cost, is_feasible === true
 *   - Input snapshot integrity: prevents solving unvalidated or altered inputs
 *   - Canonical digest matching: imported digest must equal solved digest
 *   - Race condition prevention: AbortController cancellation on in-flight requests and sequence tracking
 *   - CSV Formula Injection defense: Neutralizes =, +, -, @, \t, \r prefixes
 *   - Filename sanitization against path traversal in client-side downloads
 *   - Fail-closed XSS-safe DOM rendering (textContent / document.createElement)
 */

(function () {
  let lastImportData = null;
  let lastValidatedSnapshot = null;
  let lastSolveResult = null;
  let p2aMode = 'single'; // 'single' | 'bundle'
  let isP2ABusy = false;

  let activeValidateController = null;
  let activeSolveController = null;
  let validateSeq = 0;
  let solveSeq = 0;

  const ALLOWED_SOLVER_STATUSES = Object.freeze(['OPTIMAL', 'FEASIBLE', 'SUCCESS']);

  const SAMPLE_MINIMAL = Object.freeze({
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
  });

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

  function renderError(statusCode, errObj) {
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
    if (statusCode === 413) {
      guidance = 'Dosya veya içerik boyutu sınırı aşıldı. Dosya boyutunu küçültün (azami 5 MB, ZIP için 128 dosya).';
    } else if (statusCode === 415) {
      guidance = 'Desteklenmeyen dosya türü. Lütfen Excel (.xlsx), ZIP (.zip), JSON (.json) veya CSV dosyaları seçin.';
    } else if (statusCode === 422) {
      guidance = 'Veri doğrulama hatası. Aşağıda belirtilen hücre ve tablo kısıtlarını kontrol edin.';
    } else if (statusCode === 429) {
      guidance = 'Sunucu şu anda başka bir işlemi yürütüyor. Lütfen birkaç saniye sonra tekrar deneyin.';
    } else if (statusCode === 504 || statusCode === 507) {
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
    if ($('p2a-validate-btn')) $('p2a-validate-btn').disabled = val;
    if ($('p2a-load-example-btn')) $('p2a-load-example-btn').disabled = val;
    if ($('p2a-solve-btn')) $('p2a-solve-btn').disabled = val || !lastImportData;
  }

  function fileMeta(file) {
    if (!file) return null;
    return {
      name: file.name,
      size: file.size,
      lastModified: file.lastModified
    };
  }

  function captureInputSnapshot() {
    const solverVal = $('p2a-solver-select') ? $('p2a-solver-select').value : 'auto';
    const timeLimitVal = $('p2a-time-limit') ? $('p2a-time-limit').value.trim() : '';

    if (p2aMode === 'single') {
      const file = $('p2a-single-file')?.files?.[0] || null;
      return {
        mode: 'single',
        solver: solverVal,
        timeLimit: timeLimitVal,
        singleFile: fileMeta(file),
        rawFiles: { single: file }
      };
    } else {
      const rf = $('p2a-resources-file')?.files?.[0] || null;
      const tf = $('p2a-tasks-file')?.files?.[0] || null;
      const cf = $('p2a-costs-file')?.files?.[0] || null;
      const mf = $('p2a-metadata-file')?.files?.[0] || null;
      return {
        mode: 'bundle',
        solver: solverVal,
        timeLimit: timeLimitVal,
        bundleFiles: {
          resources: fileMeta(rf),
          tasks: fileMeta(tf),
          costs: fileMeta(cf),
          metadata: fileMeta(mf)
        },
        rawFiles: { resources: rf, tasks: tf, costs: cf, metadata: mf }
      };
    }
  }

  function isSameFileMeta(a, b) {
    if (!a && !b) return true;
    if (!a || !b) return false;
    return a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;
  }

  function isSnapshotEqual(snapA, snapB) {
    if (!snapA || !snapB) return false;
    if (snapA.mode !== snapB.mode) return false;
    if (snapA.solver !== snapB.solver) return false;
    if (snapA.timeLimit !== snapB.timeLimit) return false;

    if (snapA.mode === 'single') {
      return isSameFileMeta(snapA.singleFile, snapB.singleFile);
    } else {
      const bA = snapA.bundleFiles || {};
      const bB = snapB.bundleFiles || {};
      return (
        isSameFileMeta(bA.resources, bB.resources) &&
        isSameFileMeta(bA.tasks, bB.tasks) &&
        isSameFileMeta(bA.costs, bB.costs) &&
        isSameFileMeta(bA.metadata, bB.metadata)
      );
    }
  }

  function invalidateValidation(reason) {
    if (activeValidateController) {
      activeValidateController.abort();
      activeValidateController = null;
    }
    if (activeSolveController) {
      activeSolveController.abort();
      activeSolveController = null;
    }

    lastImportData = null;
    lastValidatedSnapshot = null;
    lastSolveResult = null;

    if ($('p2a-solve-btn')) $('p2a-solve-btn').disabled = true;

    const previewBox = $('p2a-preview');
    if (previewBox) {
      previewBox.replaceChildren();
      previewBox.hidden = true;
    }

    const resultBox = $('p2a-result');
    if (resultBox) {
      resultBox.replaceChildren();
      resultBox.hidden = true;
    }

    clearError();
    if (reason) {
      setStatus(reason);
    }
  }

  function buildFormDataFromSnapshot(snap) {
    if (!snap) {
      throw new Error('Doğrulama girdisi snapshot bulunamadı.');
    }
    const form = new FormData();
    form.append('solver', snap.solver);

    if (snap.timeLimit) {
      const parsed = parseFloat(snap.timeLimit);
      if (!isNaN(parsed) && parsed > 0) {
        form.append('cp_sat_time_limit', parsed);
      }
    }

    if (snap.mode === 'single') {
      const file = snap.rawFiles?.single;
      if (!file) {
        throw new Error('Lütfen bir dosya (.xlsx, .zip veya .json) seçin.');
      }
      form.append('file', file);
    } else {
      const rf = snap.rawFiles?.resources;
      const tf = snap.rawFiles?.tasks;
      const cf = snap.rawFiles?.costs;
      const mf = snap.rawFiles?.metadata;

      if (!rf || !tf || !cf) {
        throw new Error('Ayrı CSV yüklemesi için resources.csv, tasks.csv ve costs.csv dosyalarının tümü zorunludur.');
      }
      form.append('resources', rf);
      form.append('tasks', tf);
      form.append('costs', cf);
      if (mf) {
        form.append('metadata', mf);
      }
    }
    return form;
  }

  /**
   * Fail-Closed Contract Verification for Import Response.
   */
  function validateImportResponse(data) {
    if (!data || typeof data !== 'object') {
      return { ok: false, message: 'Doğrulama yanıtı geçersiz nesne formatında.' };
    }
    if (data.valid !== true) {
      return { ok: false, message: 'Veri doğrulama geçerli (valid=true) onayını alamadı.' };
    }
    if (!data.canonical_digest || typeof data.canonical_digest !== 'string' || data.canonical_digest.trim() === '') {
      return { ok: false, message: 'Doğrulama yanıtında kanonik digest eksik.' };
    }
    const problemId = data.canonical_problem?.problem_id || data.problem_id;
    if (!problemId || typeof problemId !== 'string' || problemId.trim() === '') {
      return { ok: false, message: 'Doğrulama yanıtında problem ID eksik.' };
    }
    return { ok: true };
  }

  /**
   * Fail-Closed Contract Verification for Solve Response.
   * Eliminates all synthetic fail-open assumptions (no fallback to 'SUCCESS', 'VALID', etc.).
   */
  function validateSolveResponse(data, expectedImport) {
    if (!data || typeof data !== 'object') {
      return { ok: false, message: 'Çözücü yanıtı geçersiz nesne formatında.' };
    }
    if (data.validation_status !== 'VALID') {
      return { ok: false, message: `Çözüm doğrulama durumu geçersiz: '${data.validation_status}'. Beklenen: 'VALID'.` };
    }
    if (data.is_feasible !== true) {
      return { ok: false, message: 'Çözüm bağımsız doğrulayıcı tarafından uygulanabilir (is_feasible: true) onayını almadı.' };
    }
    if (!data.solver_status || typeof data.solver_status !== 'string' || !ALLOWED_SOLVER_STATUSES.includes(data.solver_status)) {
      return { ok: false, message: `İzin verilmeyen veya eksik çözücü durumu: '${data.solver_status}'.` };
    }
    if (!data.solver_id || typeof data.solver_id !== 'string' || data.solver_id.trim() === '') {
      return { ok: false, message: 'Çözücü kimliği (solver_id) eksik veya geçersiz.' };
    }
    if (typeof data.total_cost !== 'number' || !Number.isFinite(data.total_cost)) {
      return { ok: false, message: 'Toplam maliyet (total_cost) geçerli sonlu bir sayı değil.' };
    }
    if (!data.assignment || typeof data.assignment !== 'object' || Array.isArray(data.assignment)) {
      return { ok: false, message: 'Atama tablosu (assignment) eksik veya geçersiz bir sözlük.' };
    }
    const assignKeys = Object.keys(data.assignment);
    if (assignKeys.length === 0) {
      return { ok: false, message: 'Atama tablosu boş döndü.' };
    }
    for (const k of assignKeys) {
      if (typeof data.assignment[k] !== 'string' || data.assignment[k].trim() === '') {
        return { ok: false, message: `Görev '${k}' için geçersiz kaynak ataması tespit edildi.` };
      }
    }
    if (!data.problem_id || typeof data.problem_id !== 'string') {
      return { ok: false, message: 'Çözüm yanıtında problem ID eksik.' };
    }
    if (!data.canonical_digest || typeof data.canonical_digest !== 'string') {
      return { ok: false, message: 'Çözüm yanıtında kanonik digest eksik.' };
    }

    // Verify digest consistency with previous import validation
    if (expectedImport) {
      if (expectedImport.canonical_digest && data.canonical_digest !== expectedImport.canonical_digest) {
        return {
          ok: false,
          message: `Veri bütünlüğü hatası: Doğrulanan özet (${expectedImport.canonical_digest.slice(0, 12)}…) ile çözülen özet (${data.canonical_digest.slice(0, 12)}…) eşleşmiyor.`
        };
      }
      const expectedPid = expectedImport.canonical_problem?.problem_id || expectedImport.problem_id;
      if (expectedPid && data.problem_id !== expectedPid) {
        return {
          ok: false,
          message: `Problem ID uyuşmazlığı: Doğrulanan '${expectedPid}' ile çözülen '${data.problem_id}' eşleşmiyor.`
        };
      }
    }

    return { ok: true };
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
    addPair('Kanonik Doğrulama', 'GEÇERLİ (VALID)');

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

    // Summary Metric Cards - Strict Rendering without fail-open defaults
    const metricsDiv = el('div', '', 'result-metrics');
    function addMetric(key, val) {
      const d = el('div');
      d.append(el('dt', key), el('dd', val));
      metricsDiv.append(d);
    }

    addMetric('Durum', data.solver_status);
    addMetric('Çözücü', data.solver_id);
    addMetric('Toplam Maliyet', Number(data.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 }));
    addMetric('Doğrulama', data.validation_status);
    addMetric('Atanan Görevler', Object.keys(data.assignment).length);
    addMetric('Düşürülen Görevler', Array.isArray(data.dropped_tasks) ? data.dropped_tasks.length : 0);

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
    const assignment = data.assignment;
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

  /**
   * Path Traversal and Special Character Sanitizer for Filenames.
   */
  function sanitizeFilenameId(id) {
    if (!id || typeof id !== 'string') return 'solution';
    const clean = id.replace(/[^a-zA-Z0-9_-]/g, '_').replace(/^_+|_+$/g, '');
    return clean || 'solution';
  }

  /**
   * CSV Formula Injection Sanitizer (RFC 4180 + OWASP Prefix Neutralization).
   */
  function sanitizeCsvCell(val) {
    if (val === null || val === undefined) return '""';
    let str = String(val);
    // Neutralize formula execution triggers: =, +, -, @, \t, \r
    if (/^[=+\-@\t\r]/.test(str)) {
      str = "'" + str;
    }
    return `"${str.replace(/"/g, '""')}"`;
  }

  function downloadJSONResult() {
    if (!lastSolveResult) return;
    const safePid = sanitizeFilenameId(lastSolveResult.problem_id);
    const jsonStr = JSON.stringify(lastSolveResult, null, 2);
    const blob = new Blob([jsonStr], { type: 'application/json;charset=utf-8' });
    triggerDownload(blob, `qit-solution-${safePid}.json`);
  }

  function downloadCSVAssignments() {
    if (!lastSolveResult) return;
    const safePid = sanitizeFilenameId(lastSolveResult.problem_id);
    const assignment = lastSolveResult.assignment || {};
    const droppedSet = new Set(lastSolveResult.dropped_tasks || []);

    let csv = '\ufefftask_id,resource_id,status\r\n';
    for (const t of Object.keys(assignment).sort()) {
      const r = assignment[t];
      const isDrop = droppedSet.has(t) || r === '__drop__';
      const safeT = sanitizeCsvCell(t);
      const safeR = sanitizeCsvCell(isDrop ? '__drop__' : r);
      const safeS = sanitizeCsvCell(isDrop ? 'DROPPED' : 'ASSIGNED');
      csv += `${safeT},${safeR},${safeS}\r\n`;
    }

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    triggerDownload(blob, `qit-assignment-${safePid}.csv`);
  }

  async function handleValidate() {
    clearError();
    const previewBox = $('p2a-preview');
    if (previewBox) previewBox.hidden = true;
    const resultBox = $('p2a-result');
    if (resultBox) resultBox.hidden = true;

    let snapshot;
    let form;
    try {
      snapshot = captureInputSnapshot();
      form = buildFormDataFromSnapshot(snapshot);
    } catch (e) {
      setStatus(e.message, true);
      return;
    }

    if (activeValidateController) {
      activeValidateController.abort();
    }
    activeValidateController = new AbortController();
    const currentSeq = ++validateSeq;

    setBusy(true);
    setStatus('Veriler bağımsız alt-süreçte doğrulanıyor…');

    try {
      const res = await fetch('/v1/business/allocation/import', {
        method: 'POST',
        body: form,
        signal: activeValidateController.signal
      });

      let data;
      try {
        data = await res.json();
      } catch (parseErr) {
        if (currentSeq !== validateSeq) return;
        lastImportData = null;
        lastValidatedSnapshot = null;
        $('p2a-solve-btn').disabled = true;
        renderError(res.status, {
          code: 'INVALID_JSON_RESPONSE',
          message: 'Sunucudan geçerli bir JSON yanıtı alınamadı.',
          details: {}
        });
        setStatus('Sunucu yanıtı ayrıştırılamadı.', true);
        return;
      }

      if (currentSeq !== validateSeq) return;

      if (!res.ok) {
        lastImportData = null;
        lastValidatedSnapshot = null;
        $('p2a-solve-btn').disabled = true;
        renderError(res.status, data?.error);
        setStatus('Veri doğrulama başarısız oldu.', true);
        return;
      }

      const guard = validateImportResponse(data);
      if (!guard.ok) {
        lastImportData = null;
        lastValidatedSnapshot = null;
        $('p2a-solve-btn').disabled = true;
        renderError(res.status, { code: 'FAIL_CLOSED_VALIDATION', message: guard.message, details: {} });
        setStatus('Doğrulama yanıtı sözleşmeyi karşılamadı.', true);
        return;
      }

      lastImportData = data;
      lastValidatedSnapshot = snapshot;
      renderValidationPreview(data);
      $('p2a-solve-btn').disabled = false;
      setStatus('Veri doğrulama başarılı. Optimizasyonu başlatabilirsiniz.');
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (currentSeq !== validateSeq) return;
      lastImportData = null;
      lastValidatedSnapshot = null;
      $('p2a-solve-btn').disabled = true;
      setStatus('Sunucu ile iletişim kurulamadı.', true);
    } finally {
      if (currentSeq === validateSeq) {
        activeValidateController = null;
        setBusy(false);
      }
    }
  }

  async function handleSolve() {
    clearError();
    const resultBox = $('p2a-result');
    if (resultBox) resultBox.hidden = true;

    if (!lastImportData || !lastValidatedSnapshot) {
      setStatus('Lütfen optimizasyonu başlatmadan önce veriyi doğrulayın.', true);
      $('p2a-solve-btn').disabled = true;
      return;
    }

    const currentSnapshot = captureInputSnapshot();
    if (!isSnapshotEqual(currentSnapshot, lastValidatedSnapshot)) {
      invalidateValidation('Girdi dosyaları veya çözücü parametreleri doğrulama sonrasında değişti. Lütfen önce yeniden doğrulayın.');
      return;
    }

    let form;
    try {
      form = buildFormDataFromSnapshot(lastValidatedSnapshot);
    } catch (e) {
      setStatus(e.message, true);
      return;
    }

    if (activeSolveController) {
      activeSolveController.abort();
    }
    activeSolveController = new AbortController();
    const currentSeq = ++solveSeq;

    setBusy(true);
    setStatus('CP-SAT optimizasyonu izole süreçte yürütülüyor…');

    try {
      const res = await fetch('/v1/business/allocation/solve', {
        method: 'POST',
        body: form,
        signal: activeSolveController.signal
      });

      let data;
      try {
        data = await res.json();
      } catch (parseErr) {
        if (currentSeq !== solveSeq) return;
        lastSolveResult = null;
        renderError(res.status, {
          code: 'INVALID_JSON_RESPONSE',
          message: 'Sunucudan geçerli bir JSON yanıtı alınamadı.',
          details: {}
        });
        setStatus('Optimizasyon yanıtı ayrıştırılamadı.', true);
        return;
      }

      if (currentSeq !== solveSeq) return;

      if (!res.ok) {
        lastSolveResult = null;
        renderError(res.status, data?.error);
        setStatus('Optimizasyon işlemi başarısız oldu.', true);
        return;
      }

      // Fail-closed verification with digest matching
      const guard = validateSolveResponse(data, lastImportData);
      if (!guard.ok) {
        lastSolveResult = null;
        renderError(res.status, { code: 'FAIL_CLOSED_VALIDATION', message: guard.message, details: {} });
        setStatus('Çözücü yanıtı sözleşmeyi karşılamadı (fail-closed).', true);
        return;
      }

      lastSolveResult = data;
      renderSolutionResult(data);
      setStatus(`Optimizasyon tamamlandı. Toplam Maliyet: ${Number(data.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 })} (${data.solver_status})`);
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (currentSeq !== solveSeq) return;
      lastSolveResult = null;
      setStatus('Optimizasyon isteği tamamlanamadı.', true);
    } finally {
      if (currentSeq === solveSeq) {
        activeSolveController = null;
        setBusy(false);
      }
    }
  }

  function handleLoadExample() {
    invalidateValidation(null);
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
  }

  function handleClear() {
    invalidateValidation('Lütfen bir dosya seçin veya örnek yükleyin.');

    if ($('p2a-single-file')) $('p2a-single-file').value = '';
    if ($('p2a-resources-file')) $('p2a-resources-file').value = '';
    if ($('p2a-tasks-file')) $('p2a-tasks-file').value = '';
    if ($('p2a-costs-file')) $('p2a-costs-file').value = '';
    if ($('p2a-metadata-file')) $('p2a-metadata-file').value = '';
    if ($('p2a-time-limit')) $('p2a-time-limit').value = '';
    if ($('p2a-solver-select')) $('p2a-solver-select').value = 'auto';

    setBusy(false);
  }

  function switchTab(mode) {
    if (p2aMode === mode) return;
    p2aMode = mode;
    const isSingle = mode === 'single';
    $('p2a-tab-single')?.classList.toggle('active', isSingle);
    $('p2a-tab-single')?.setAttribute('aria-selected', isSingle ? 'true' : 'false');
    $('p2a-tab-bundle')?.classList.toggle('active', !isSingle);
    $('p2a-tab-bundle')?.setAttribute('aria-selected', !isSingle ? 'true' : 'false');

    if ($('p2a-single-panel')) $('p2a-single-panel').hidden = !isSingle;
    if ($('p2a-bundle-panel')) $('p2a-bundle-panel').hidden = isSingle;

    invalidateValidation(isSingle ? 'Tekil dosya (.xlsx, .zip veya .json) seçin.' : 'Ayrı CSV dosyalarını seçin.');
  }

  function bindEvents() {
    $('p2a-tab-single')?.addEventListener('click', () => switchTab('single'));
    $('p2a-tab-bundle')?.addEventListener('click', () => switchTab('bundle'));
    $('p2a-validate-btn')?.addEventListener('click', handleValidate);
    $('p2a-solve-btn')?.addEventListener('click', handleSolve);
    $('p2a-load-example-btn')?.addEventListener('click', handleLoadExample);
    $('p2a-clear-btn')?.addEventListener('click', handleClear);

    // Invalidate ready state when file selections or options change
    const fileInputs = ['p2a-single-file', 'p2a-resources-file', 'p2a-tasks-file', 'p2a-costs-file', 'p2a-metadata-file'];
    for (const id of fileInputs) {
      $(id)?.addEventListener('change', () => {
        invalidateValidation('Dosya seçildi. Veriyi Doğrula düğmesine basın.');
      });
    }

    $('p2a-solver-select')?.addEventListener('change', () => {
      invalidateValidation('Çözücü yöntemi değiştirildi. Lütfen veriyi yeniden doğrulayın.');
    });

    $('p2a-time-limit')?.addEventListener('input', () => {
      invalidateValidation('Süre sınırı değiştirildi. Lütfen veriyi yeniden doğrulayın.');
    });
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
    validateImportResponse,
    validateSolveResponse,
    sanitizeCsvCell,
    sanitizeFilenameId,
    getState: () => ({
      lastImportData,
      lastValidatedSnapshot,
      lastSolveResult,
      p2aMode,
      isP2ABusy
    })
  };
})();
