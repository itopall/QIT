'use strict';

/**
 * Milestone P2-A (TASK_OPT_22A-S3) + Milestone P2-B/S2 (TASK_P2B_S2_WHATIF_COMPARISON):
 * MVP Web UI Integration for Business Allocation, Interactive Tabular Editing,
 * Baseline vs Alternative What-If Scenarios, and Verified Result Comparison.
 *
 * Backend Endpoints:
 *   - POST /v1/business/allocation/import (Validation, supports multipart and application/json)
 *   - POST /v1/business/allocation/solve  (Optimization, supports multipart and application/json)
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
 *   - Independent what-if scenario validation & solving with isolated error propagation and baseline immutability
 */

(function () {
  // #408: kapasite doluyken çözüm isteği sunucuda sırada bekler (bağlantı açık kalır).
  const SOLVE_QUEUE_HINT = ' Çözücü doluysa sıranız gelene kadar (en çok 1 dk) beklenir.';
  let lastImportData = null;
  let lastValidatedSnapshot = null;
  let lastSolveResult = null;
  let p2aMode = 'single'; // 'single' | 'bundle'
  let isP2ABusy = false;

  // P2-B/S2 What-If & Tabular Editing State
  let baselineTables = null;
  let baselineDigest = null;
  let baselineResult = null;
  let currentTables = null;
  const modifiedCells = new Set(); // Set of "table:rowIndex:colKey"
  let whatifImportData = null;
  let whatifSolveResult = null;
  let activeTableTab = 'resources';

  let activeValidateController = null;
  let activeSolveController = null;
  let activeWhatIfValidateController = null;
  let activeWhatIfSolveController = null;
  let validateSeq = 0;
  let solveSeq = 0;
  let whatifValidateSeq = 0;
  let whatifSolveSeq = 0;

  // P2-B/S2 REWORK: Girdiye bağlı sürüm/snapshot kimlikleri.
  //  - scenarioRevision: currentTables her değiştiğinde (hücre, sıfırlama, temizleme,
  //    örnek/yeni dosya, yeni temel) artar. Uçuştaki what-if isteği yanıt anında
  //    kendi revizyonunu bununla karşılaştırır; eşleşmezse yanıt yok sayılır.
  //  - baselineEpoch: temel bağlam (içe aktarma/doğrulama/çözüm) her değiştiğinde artar.
  //    baselineResult yalnız kendi epoch'u ve digest'i ile birlikte geçerlidir.
  let scenarioRevision = 0;
  let baselineEpoch = 0;
  let baselineResultEpoch = -1;
  // Doğrulanan değişmez what-if snapshot'ı: { revision, epoch, solver, timeLimit, body, importData }
  let whatifValidated = null;

  const ALLOWED_SOLVER_STATUSES = Object.freeze(['OPTIMAL', 'FEASIBLE', 'SUCCESS']);

  const CANONICAL_COLUMNS = Object.freeze({
    resources: Object.freeze(['resource_id', 'capacity', 'skills', 'min_workload', 'max_workload']),
    tasks: Object.freeze(['task_id', 'workload', 'required_skills', 'allow_drop', 'drop_penalty', 'eligible_resources']),
    costs: Object.freeze(['task_id', 'resource_id', 'cost']),
    metadata: Object.freeze(['schema_version', 'problem_id', 'drop_enabled', 'drop_option']),
  });

  const COLUMN_LABELS = Object.freeze({
    resource_id: 'Kaynak ID',
    capacity: 'Kapasite',
    skills: 'Yetkinlikler',
    min_workload: 'Min İş Yükü',
    max_workload: 'Azami İş Yükü',
    task_id: 'Görev ID',
    workload: 'İş Yükü',
    required_skills: 'Gerekli Yetkinlik',
    allow_drop: 'Düşürmeye İzin Ver',
    drop_penalty: 'Düşürme Cezası',
    eligible_resources: 'Uygun Kaynaklar',
    cost: 'Maliyet',
    schema_version: 'Şema Sürümü',
    problem_id: 'Problem Kimliği',
    drop_enabled: 'Düşürme Aktif',
    drop_option: 'Düşürme Seçeneği',
  });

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
    metadata: [
      {
        schema_version: 'QITBusinessIngestionV1',
        problem_id: 'p2a-minimal-sample',
        drop_enabled: true,
        drop_option: '__drop__'
      }
    ]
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
    } else if (statusCode === 409 && errObj?.code === 'solve_in_progress') {
      guidance = 'Önceki çözümünüz henüz bitmedi (çalışıyor veya sırada). Bitince yeniden deneyin.';
    } else if (statusCode === 429 || statusCode === 503) {
      guidance = 'Sunucu şu anda meşgul veya başka bir işlemi yürütüyor. Lütfen birkaç saniye sonra tekrar deneyin.';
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
    if ($('p2a-whatif-validate-btn')) $('p2a-whatif-validate-btn').disabled = val || !currentTables;
    if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = val || !whatifImportData;
    if ($('p2a-reset-edits-btn')) $('p2a-reset-edits-btn').disabled = val || modifiedCells.size === 0;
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
    const hadInflight = Boolean(activeValidateController || activeSolveController);
    if (activeValidateController) {
      activeValidateController.abort();
      activeValidateController = null;
    }
    if (activeSolveController) {
      activeSolveController.abort();
      activeSolveController = null;
    }
    validateSeq++;
    solveSeq++;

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
    clearCellErrors();
    // Temel girdi değişti: önceki temel çözüm ve tüm what-if durumu bu bağlamda geçersizdir.
    invalidateBaselineResult();
    updateP2ALnsOption();
    if (hadInflight) setBusy(false);
    if (reason) {
      setStatus(reason);
    }
  }

  /**
   * Uçuştaki tüm what-if doğrulama/çözüm isteklerini iptal eder, sıra numaralarını
   * artırarak geç gelen yanıtları geçersiz kılar ve doğrulanmış/çözülmüş alternatif
   * durumunu temizler. Temel senaryo sonucuna dokunmaz.
   */
  function invalidateWhatIf() {
    const hadInflight = Boolean(activeWhatIfValidateController || activeWhatIfSolveController);
    if (activeWhatIfValidateController) {
      activeWhatIfValidateController.abort();
      activeWhatIfValidateController = null;
    }
    if (activeWhatIfSolveController) {
      activeWhatIfSolveController.abort();
      activeWhatIfSolveController = null;
    }
    whatifValidateSeq++;
    whatifSolveSeq++;
    whatifImportData = null;
    whatifValidated = null;
    whatifSolveResult = null;
    if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = true;
    const wr = $('p2a-whatif-result');
    if (wr) {
      wr.replaceChildren();
      wr.hidden = true;
    }
    hideComparison();
    if (hadInflight && !activeValidateController && !activeSolveController) {
      setBusy(false);
    }
  }

  /** currentTables değişti: revizyonu artır ve what-if durumunu geçersiz kıl. */
  function bumpScenarioRevision() {
    scenarioRevision++;
    invalidateWhatIf();
  }

  /** Temel bağlam değişti: temel çözümü epoch'u ile birlikte düşür, what-if'i geçersiz kıl. */
  function invalidateBaselineResult() {
    baselineEpoch++;
    baselineResult = null;
    baselineResultEpoch = -1;
    bumpScenarioRevision();
  }

  function hideComparison() {
    const compBox = $('p2a-comparison-container');
    if (compBox) compBox.hidden = true;
    if ($('p2a-comparison-summary')) $('p2a-comparison-summary').replaceChildren();
    if ($('p2a-comparison-diff')) $('p2a-comparison-diff').replaceChildren();
  }

  /** Temel sonuç yalnız güncel epoch'a ve güncel temel digest'e bağlıysa karşılaştırılabilir. */
  function isBaselineResultCurrent() {
    return Boolean(
      baselineResult &&
      baselineResultEpoch === baselineEpoch &&
      typeof baselineDigest === 'string' &&
      baselineResult.canonical_digest === baselineDigest
    );
  }

  function clearEditorTables() {
    baselineTables = null;
    baselineDigest = null;
    currentTables = null;
    modifiedCells.clear();
    if ($('p2a-editor-container')) $('p2a-editor-container').hidden = true;
    updateModifiedBadge();
  }

  function updateP2ALnsOption() {
    const opt = $('p2a-solver-select')?.querySelector('[value=adaptive_lns]');
    if (!opt) return;
    const taskCount = lastImportData?.counts?.tasks ?? lastImportData?.canonical_problem?.tasks?.length ?? currentTables?.tasks?.length ?? 0;
    if (taskCount > 0 && taskCount <= 4) {
      opt.disabled = true;
      opt.textContent = 'Adaptive LNS (Desteklenmez: n ≤ 4 görev)';
      if ($('p2a-solver-select').value === 'adaptive_lns') $('p2a-solver-select').value = 'auto';
    } else {
      opt.disabled = false;
      opt.textContent = 'Adaptive LNS (Büyük Komşuluk Sezgisel)';
    }
  }

  function readSolverOptions() {
    const solverVal = $('p2a-solver-select') ? $('p2a-solver-select').value : 'auto';
    const timeLimitVal = $('p2a-time-limit') ? $('p2a-time-limit').value.trim() : '';
    return { solver: solverVal, timeLimit: timeLimitVal };
  }

  /** currentTables'ın o anki halinden değişmez (string) bir istek gövdesi üretir. */
  function buildWhatIfBody(tables, opts) {
    const payload = {
      resources: tables.resources || [],
      tasks: tables.tasks || [],
      costs: tables.costs || [],
      metadata: tables.metadata?.[0] || tables.metadata || undefined,
      solver: opts.solver
    };
    if (opts.timeLimit) {
      const parsed = parseFloat(opts.timeLimit);
      if (!isNaN(parsed) && parsed > 0) {
        payload.cp_sat = { time_limit: parsed };
      }
    }
    return JSON.stringify(payload);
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

    const tip = el('p', 'Veriler bağımsız olarak doğrulandı. Optimizasyonu başlatabilir veya aşağıdaki tablodan What-If düzenlemeleri yapabilirsiniz.');
    previewBox.append(tip);

    // Yeni içe aktarma = yeni temel bağlam. Önceki temel çözüm (baselineResult) bu yeni
    // tablolarla asla karşılaştırılmamalıdır; epoch artırılır ve sonuç düşürülür.
    invalidateBaselineResult();
    if (data.canonical_tables && typeof data.canonical_tables === 'object') {
      baselineTables = JSON.parse(JSON.stringify(data.canonical_tables));
      baselineDigest = data.canonical_digest;
      currentTables = JSON.parse(JSON.stringify(baselineTables));
      modifiedCells.clear();
      renderTableEditor();
    } else {
      clearEditorTables();
    }
  }

  function renderSolutionResult(data) {
    const resultBox = $('p2a-result');
    if (!resultBox) return;
    resultBox.replaceChildren();
    resultBox.hidden = false;

    const hHead = el('h3', 'Temel Senaryo Optimizasyon Sonucu');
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

  function renderWhatIfResult(data) {
    const resultBox = $('p2a-whatif-result');
    if (!resultBox) return;
    resultBox.replaceChildren();
    resultBox.hidden = false;

    const hHead = el('h3', 'Alternatif Senaryo Optimizasyon Sonucu');
    resultBox.append(hHead);

    const metricsDiv = el('div', '', 'result-metrics');
    function addMetric(key, val) {
      const d = el('div');
      d.append(el('dt', key), el('dd', val));
      metricsDiv.append(d);
    }

    addMetric('Alternatif Durum', data.solver_status);
    addMetric('Çözücü', data.solver_id);
    addMetric('Alternatif Maliyet', Number(data.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 }));
    addMetric('Doğrulama', data.validation_status);
    addMetric('Atanan Görevler', Object.keys(data.assignment).length);
    addMetric('Düşürülen Görevler', Array.isArray(data.dropped_tasks) ? data.dropped_tasks.length : 0);

    resultBox.append(metricsDiv);
  }

  function renderTableEditor() {
    const editorCard = $('p2a-editor-container');
    if (!editorCard) return;

    if (!currentTables) {
      editorCard.hidden = true;
      return;
    }
    editorCard.hidden = false;

    for (const kind of ['resources', 'tasks', 'costs', 'metadata']) {
      const panel = $(`p2a-panel-${kind}`);
      if (!panel) continue;
      panel.replaceChildren();

      const rawRows = currentTables[kind] || [];
      const rows = Array.isArray(rawRows) ? rawRows : [rawRows];
      const cols = CANONICAL_COLUMNS[kind] || [];

      const tbl = el('table', '', 'p2a-data-table');
      const thead = el('thead');
      const trH = el('tr');
      trH.append(el('th', '#', 'muted'));
      for (const col of cols) {
        const th = el('th', COLUMN_LABELS[col] || col);
        th.title = col;
        trH.append(th);
      }
      thead.append(trH);
      tbl.append(thead);

      const tbody = el('tbody');
      if (rows.length === 0) {
        const trEmpty = el('tr');
        const tdEmpty = el('td', 'Bu tabloda kayıt bulunmuyor.', 'muted');
        tdEmpty.colSpan = cols.length + 1;
        trEmpty.append(tdEmpty);
        tbody.append(trEmpty);
      } else {
        rows.forEach((row, rowIdx) => {
          const tr = el('tr');
          tr.append(el('td', String(rowIdx + 1), 'muted'));

          for (const col of cols) {
            const td = el('td');
            const cellKey = `${kind}:${rowIdx}:${col}`;
            const val = row[col] !== undefined && row[col] !== null ? row[col] : '';

            const input = document.createElement('input');
            input.type = 'text';
            input.className = 'p2a-cell-input';
            input.dataset.table = kind;
            input.dataset.row = String(rowIdx);
            input.dataset.col = col;
            input.id = `cell-${kind}-${rowIdx}-${col}`;
            input.value = typeof val === 'boolean' ? (val ? 'true' : 'false') : String(val);

            if (modifiedCells.has(cellKey)) {
              input.classList.add('p2a-cell-modified');
            }

            input.addEventListener('input', handleCellInput);
            td.append(input);
            tr.append(td);
          }
          tbody.append(tr);
        });
      }
      tbl.append(tbody);
      panel.append(tbl);
    }

    updateModifiedBadge();
  }

  function handleCellInput(evt) {
    const input = evt.target;
    const kind = input.dataset.table;
    const rowIdx = parseInt(input.dataset.row, 10);
    const col = input.dataset.col;
    if (!kind || isNaN(rowIdx) || !col || !currentTables) return;

    const cellKey = `${kind}:${rowIdx}:${col}`;
    const rawVal = input.value;

    const baseRow = Array.isArray(baselineTables?.[kind]) ? baselineTables[kind][rowIdx] : baselineTables?.[kind];
    const baseVal = baseRow ? baseRow[col] : undefined;

    let convertedVal = rawVal;
    if (typeof baseVal === 'boolean' || col === 'allow_drop' || col === 'drop_enabled') {
      const lower = rawVal.trim().toLowerCase();
      if (lower === 'true' || lower === '1') convertedVal = true;
      else if (lower === 'false' || lower === '0') convertedVal = false;
      else convertedVal = rawVal;
    } else if (typeof baseVal === 'number' || col === 'cost' || col === 'drop_penalty') {
      const trimmed = rawVal.trim();
      const num = parseFloat(trimmed);
      if (trimmed !== '' && !isNaN(num) && String(num) === trimmed) {
        convertedVal = num;
      } else {
        convertedVal = rawVal;
      }
    } else if (col === 'capacity' || col === 'min_workload' || col === 'max_workload' || col === 'workload') {
      const trimmed = rawVal.trim();
      const intVal = parseInt(trimmed, 10);
      if (trimmed !== '' && !isNaN(intVal) && String(intVal) === trimmed) {
        convertedVal = intVal;
      } else {
        convertedVal = rawVal;
      }
    }

    if (Array.isArray(currentTables[kind])) {
      currentTables[kind][rowIdx][col] = convertedVal;
    } else if (currentTables[kind]) {
      currentTables[kind][col] = convertedVal;
    }

    const baseStr = baseVal !== undefined && baseVal !== null ? String(baseVal).trim() : '';
    const currentStr = String(rawVal).trim();

    if (baseStr !== currentStr) {
      modifiedCells.add(cellKey);
      input.classList.add('p2a-cell-modified');
    } else {
      modifiedCells.delete(cellKey);
      input.classList.remove('p2a-cell-modified');
    }
    input.classList.remove('p2a-cell-error');
    input.removeAttribute('aria-invalid');

    // Girdi değişti: uçuştaki what-if isteklerini iptal et, sıra numaralarını ve
    // senaryo revizyonunu artır; doğrulanmış/çözülmüş alternatif durumu düşür.
    bumpScenarioRevision();

    updateModifiedBadge();
  }

  function updateModifiedBadge() {
    const badge = $('p2a-modified-badge');
    const resetBtn = $('p2a-reset-edits-btn');
    const count = modifiedCells.size;

    if (badge) {
      if (count > 0) {
        badge.textContent = `${count} Hücre Değiştirildi (What-If)`;
        badge.className = 'p2a-badge modified';
        badge.hidden = false;
      } else {
        badge.textContent = 'Temel Senaryo (0 Değişiklik)';
        badge.className = 'p2a-badge';
        badge.hidden = true;
      }
    }
    if (resetBtn) {
      resetBtn.disabled = count === 0;
    }
  }

  function handleResetEdits() {
    if (!baselineTables) return;
    currentTables = JSON.parse(JSON.stringify(baselineTables));
    modifiedCells.clear();
    clearError();
    clearCellErrors();
    renderTableEditor();

    bumpScenarioRevision();

    setStatus('Tüm tablo düzenlemeleri temel senaryo değerlerine sıfırlandı.');
  }

  function switchTableTab(kind) {
    activeTableTab = kind;
    for (const k of ['resources', 'tasks', 'costs', 'metadata']) {
      const btn = $(`p2a-tab-${k}`);
      const panel = $(`p2a-panel-${k}`);
      const isAct = k === kind;
      if (btn) {
        btn.classList.toggle('active', isAct);
        btn.setAttribute('aria-selected', isAct ? 'true' : 'false');
      }
      if (panel) {
        panel.hidden = !isAct;
      }
    }
  }

  function highlightErrorCell(issue) {
    if (!issue || typeof issue !== 'object') return;
    clearCellErrors();

    let targetKind = null;
    const sheetOrFile = (issue.sheet || issue.file || '').toLowerCase();
    for (const k of ['resources', 'tasks', 'costs', 'metadata']) {
      if (sheetOrFile.includes(k)) {
        targetKind = k;
        break;
      }
    }

    const field = issue.field;
    const rowNum = issue.row;

    if (targetKind) {
      switchTableTab(targetKind);
      if (rowNum !== null && rowNum !== undefined && field) {
        const rowIdx = rowNum - 2;
        const targetInput = $(`cell-${targetKind}-${rowIdx}-${field}`);
        if (targetInput) {
          targetInput.classList.add('p2a-cell-error');
          targetInput.setAttribute('aria-invalid', 'true');
          targetInput.focus();
        }
      }
    }
  }

  function clearCellErrors() {
    document.querySelectorAll('.p2a-cell-error').forEach((node) => {
      node.classList.remove('p2a-cell-error');
      node.removeAttribute('aria-invalid');
    });
  }

  /** İstek başlatıldığından beri girdi/temel bağlamı değişmediyse true. */
  function isWhatIfRequestCurrent(ctx, seq, currentSeqValue) {
    return (
      seq === currentSeqValue &&
      ctx.revision === scenarioRevision &&
      ctx.epoch === baselineEpoch
    );
  }

  async function handleWhatIfValidate() {
    clearError();
    clearCellErrors();

    if (!currentTables) {
      setStatus('Doğrulanacak tablo verisi bulunamadı.', true);
      return;
    }

    // Önceki tüm what-if istekleri (doğrulama ve çözüm) iptal edilir; yeni doğrulama
    // eski doğrulanmış snapshot'ı geçersiz kılar.
    invalidateWhatIf();
    const controller = new AbortController();
    activeWhatIfValidateController = controller;
    const currentSeq = ++whatifValidateSeq;

    // İstek anındaki değişmez snapshot: gövde string olarak dondurulur, revizyon/epoch kaydedilir.
    const opts = readSolverOptions();
    const ctx = Object.freeze({
      revision: scenarioRevision,
      epoch: baselineEpoch,
      solver: opts.solver,
      timeLimit: opts.timeLimit,
      body: buildWhatIfBody(currentTables, opts)
    });

    setBusy(true);
    setStatus('Alternatif senaryo bağımsız alt-süreçte doğrulanıyor…');

    try {
      const res = await fetch('/v1/business/allocation/import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: ctx.body,
        signal: controller.signal
      });

      let data;
      try {
        data = await res.json();
      } catch (parseErr) {
        if (!isWhatIfRequestCurrent(ctx, currentSeq, whatifValidateSeq)) return;
        whatifImportData = null;
        whatifValidated = null;
        if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = true;
        renderError(res.status, {
          code: 'INVALID_JSON_RESPONSE',
          message: 'Sunucudan geçerli bir JSON yanıtı alınamadı.',
          details: {}
        });
        setStatus('Sunucu yanıtı ayrıştırılamadı.', true);
        return;
      }

      // Stale response koruması: sıra, senaryo revizyonu ve temel epoch'u eşleşmeli.
      if (!isWhatIfRequestCurrent(ctx, currentSeq, whatifValidateSeq)) return;

      if (!res.ok) {
        whatifImportData = null;
        whatifValidated = null;
        if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = true;
        renderError(res.status, data?.error);
        if (data?.error?.details?.issue) {
          highlightErrorCell(data.error.details.issue);
        }
        setStatus('Alternatif senaryo doğrulama başarısız oldu.', true);
        return;
      }

      const guard = validateImportResponse(data);
      if (!guard.ok) {
        whatifImportData = null;
        whatifValidated = null;
        if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = true;
        renderError(res.status, { code: 'FAIL_CLOSED_VALIDATION', message: guard.message, details: {} });
        setStatus('Alternatif senaryo doğrulama sözleşmeyi karşılamadı.', true);
        return;
      }

      whatifImportData = data;
      whatifValidated = Object.freeze({ ...ctx, importData: data });
      if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = false;
      const shortDigest = (data.canonical_digest || '').slice(0, 16);
      setStatus(`Alternatif senaryo başarıyla doğrulandı (${shortDigest}…). Çöz ve Karşılaştır düğmesine basabilirsiniz.`);
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (!isWhatIfRequestCurrent(ctx, currentSeq, whatifValidateSeq)) return;
      whatifImportData = null;
      whatifValidated = null;
      if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = true;
      setStatus('Alternatif senaryo doğrulanırken sunucu ile iletişim kurulamadı.', true);
    } finally {
      if (currentSeq === whatifValidateSeq && activeWhatIfValidateController === controller) {
        activeWhatIfValidateController = null;
        setBusy(false);
      }
    }
  }

  async function handleWhatIfSolve() {
    clearError();
    clearCellErrors();

    const validated = whatifValidated;
    if (!validated || !whatifImportData || validated.importData !== whatifImportData) {
      setStatus('Lütfen önce alternatif senaryoyu doğrulayın.', true);
      if ($('p2a-whatif-solve-btn')) $('p2a-whatif-solve-btn').disabled = true;
      return;
    }

    // Doğrulanan senaryo == çözülecek senaryo: doğrulamadan sonra tablo, temel bağlam veya
    // çözücü seçenekleri değiştiyse çözüm reddedilir ve yeniden doğrulama istenir.
    const opts = readSolverOptions();
    if (
      validated.revision !== scenarioRevision ||
      validated.epoch !== baselineEpoch ||
      validated.solver !== opts.solver ||
      validated.timeLimit !== opts.timeLimit ||
      !currentTables ||
      buildWhatIfBody(currentTables, opts) !== validated.body
    ) {
      invalidateWhatIf();
      setStatus('Alternatif senaryo doğrulamadan sonra değişti. Lütfen yeniden doğrulayın.', true);
      return;
    }

    const solver = opts.solver || 'auto';
    const taskCount = currentTables?.tasks?.length ?? whatifImportData?.counts?.tasks ?? 0;
    if ((solver === 'adaptive_lns' || solver === 'adaptive_lns_matched') && taskCount > 0 && taskCount <= 4) {
      renderError(422, {
        code: 'UNSUPPORTED_CAPABILITY',
        message: 'Adaptive LNS yalnızca n > 4 görevli kaynak atama problemlerinde desteklenir (k=4 ayrışımı); senaryoda ' + taskCount + ' görev var.',
        details: {}
      });
      setStatus('Adaptive LNS n ≤ 4 görevli problemlerde desteklenmez.', true);
      return;
    }

    if (activeWhatIfSolveController) {
      activeWhatIfSolveController.abort();
    }
    const controller = new AbortController();
    activeWhatIfSolveController = controller;
    const currentSeq = ++whatifSolveSeq;

    setBusy(true);
    setStatus('Alternatif senaryo CP-SAT ile izole süreçte çözülüyor…' + SOLVE_QUEUE_HINT);

    try {
      // Canlı currentTables değil, doğrulanmış değişmez gövde gönderilir.
      const queue = window.QITSolveQueue?.begin();
      let res;
      try {
        res = await fetch('/v1/business/allocation/solve', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', ...(queue ? queue.headers : {}) },
          body: validated.body,
          signal: controller.signal
        });
      } finally {
        queue?.end();
      }

      let data;
      try {
        data = await res.json();
      } catch (parseErr) {
        if (!isWhatIfRequestCurrent(validated, currentSeq, whatifSolveSeq)) return;
        whatifSolveResult = null;
        renderError(res.status, {
          code: 'INVALID_JSON_RESPONSE',
          message: 'Sunucudan geçerli bir JSON yanıtı alınamadı.',
          details: {}
        });
        setStatus('Alternatif optimizasyon yanıtı ayrıştırılamadı.', true);
        return;
      }

      if (!isWhatIfRequestCurrent(validated, currentSeq, whatifSolveSeq)) return;

      if (!res.ok) {
        whatifSolveResult = null;
        if ($('p2a-whatif-result')) $('p2a-whatif-result').hidden = true;
        hideComparison();
        renderError(res.status, data?.error);
        setStatus('Alternatif senaryo optimizasyonu başarısız oldu.', true);
        return;
      }

      const guard = validateSolveResponse(data, validated.importData);
      if (!guard.ok) {
        whatifSolveResult = null;
        if ($('p2a-whatif-result')) $('p2a-whatif-result').hidden = true;
        hideComparison();
        renderError(res.status, { code: 'FAIL_CLOSED_VALIDATION', message: guard.message, details: {} });
        setStatus('Alternatif çözüm yanıtı sözleşmeyi karşılamadı.', true);
        return;
      }

      whatifSolveResult = data;
      renderWhatIfResult(data);

      const costText = `${Number(data.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 })} (${data.solver_status})`;
      if (isBaselineResultCurrent()) {
        renderComparison(baselineResult, whatifSolveResult);
        setStatus(`Alternatif senaryo çözüldü ve karşılaştırıldı. Toplam Maliyet: ${costText}`);
      } else {
        hideComparison();
        setStatus(`Alternatif senaryo çözüldü. Toplam Maliyet: ${costText}. Güncel temel çözüm bulunmadığı için karşılaştırma yapılmadı; önce temel senaryoyu çözün.`);
      }
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (!isWhatIfRequestCurrent(validated, currentSeq, whatifSolveSeq)) return;
      whatifSolveResult = null;
      if ($('p2a-whatif-result')) $('p2a-whatif-result').hidden = true;
      hideComparison();
      setStatus('Alternatif optimizasyon isteği tamamlanamadı.', true);
    } finally {
      if (currentSeq === whatifSolveSeq && activeWhatIfSolveController === controller) {
        activeWhatIfSolveController = null;
        setBusy(false);
      }
    }
  }

  function renderComparison(base, alt) {
    const compBox = $('p2a-comparison-container');
    const summaryBox = $('p2a-comparison-summary');
    const diffBox = $('p2a-comparison-diff');
    if (!compBox || !summaryBox || !diffBox) return;

    compBox.hidden = false;
    summaryBox.replaceChildren();
    diffBox.replaceChildren();

    const diffCost = alt.total_cost - base.total_cost;
    const diffPercent = base.total_cost !== 0 ? (diffCost / base.total_cost) * 100 : 0;

    let costDiffBadgeClass = 'diff-neutral';
    let costDiffText = 'Fark Yok (0.00)';
    if (diffCost < -0.0001) {
      costDiffBadgeClass = 'diff-negative';
      costDiffText = `${diffCost.toFixed(2)} (%${Math.abs(diffPercent).toFixed(1)} Tasarruf)`;
    } else if (diffCost > 0.0001) {
      costDiffBadgeClass = 'diff-positive';
      costDiffText = `+${diffCost.toFixed(2)} (+%${diffPercent.toFixed(1)} Maliyet Artışı)`;
    }

    const metricsGrid = el('div', '', 'result-metrics');
    function addC(title, bVal, aVal, diffVal, badgeCls) {
      const d = el('div');
      d.append(el('dt', title));
      const valWrap = el('dd');
      valWrap.append(el('span', `Temel: ${bVal} `), el('span', `→ Alternatif: ${aVal} `));
      if (diffVal) {
        const bdg = el('span', diffVal, `p2a-badge ${badgeCls || ''}`);
        bdg.style.marginLeft = '6px';
        valWrap.append(bdg);
      }
      d.append(valWrap);
      metricsGrid.append(d);
    }

    addC(
      'Toplam Maliyet',
      Number(base.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 }),
      Number(alt.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 }),
      costDiffText,
      costDiffBadgeClass
    );

    addC(
      'Çözücü Durumu',
      base.solver_status,
      alt.solver_status,
      base.solver_status === alt.solver_status ? 'Aynı' : 'Değişti',
      base.solver_status === alt.solver_status ? 'diff-neutral' : 'diff-positive'
    );

    const baseAssigned = Object.keys(base.assignment || {}).length;
    const altAssigned = Object.keys(alt.assignment || {}).length;
    addC(
      'Atanan Görev Sayısı',
      String(baseAssigned),
      String(altAssigned),
      altAssigned !== baseAssigned ? `${altAssigned - baseAssigned > 0 ? '+' : ''}${altAssigned - baseAssigned}` : 'Aynı',
      altAssigned === baseAssigned ? 'diff-neutral' : 'diff-negative'
    );

    const baseDropped = Array.isArray(base.dropped_tasks) ? base.dropped_tasks.length : 0;
    const altDropped = Array.isArray(alt.dropped_tasks) ? alt.dropped_tasks.length : 0;
    addC(
      'Düşürülen Görev Sayısı',
      String(baseDropped),
      String(altDropped),
      altDropped !== baseDropped ? `${altDropped - baseDropped > 0 ? '+' : ''}${altDropped - baseDropped}` : 'Aynı',
      altDropped === baseDropped ? 'diff-neutral' : (altDropped < baseDropped ? 'diff-negative' : 'diff-positive')
    );

    summaryBox.append(metricsGrid);

    const pDigests = el('p', '', 'muted');
    pDigests.style.fontSize = '0.82rem';
    pDigests.style.marginTop = '10px';
    const isSameDigest = base.canonical_digest === alt.canonical_digest;
    pDigests.textContent = `Temel Digest: ${base.canonical_digest.slice(0, 16)}… · Alternatif Digest: ${alt.canonical_digest.slice(0, 16)}… · ${isSameDigest ? 'Digestler Eşit (Girdi Değişmedi)' : 'Digestler Farklı (Girdi Değişti)'}`;
    summaryBox.append(pDigests);

    const hDiff = el('h4', 'Görev Atama Karşılaştırma Tablosu (Assignment Diff)');
    hDiff.style.marginTop = '16px';
    diffBox.append(hDiff);

    const allTasks = Array.from(new Set([...Object.keys(base.assignment || {}), ...Object.keys(alt.assignment || {})])).sort();
    const baseDropSet = new Set(base.dropped_tasks || []);
    const altDropSet = new Set(alt.dropped_tasks || []);

    const diffTbl = el('table');
    const theadD = el('thead');
    const trHD = el('tr');
    trHD.append(el('th', 'Görev ID'));
    trHD.append(el('th', 'Temel Senaryo'));
    trHD.append(el('th', 'Alternatif Senaryo'));
    trHD.append(el('th', 'Değişim Durumu'));
    theadD.append(trHD);
    diffTbl.append(theadD);

    const tbodyD = el('tbody');
    allTasks.forEach((t) => {
      const tr = el('tr');
      const bRes = base.assignment?.[t] || '—';
      const aRes = alt.assignment?.[t] || '—';
      const bIsDrop = baseDropSet.has(t) || bRes === '__drop__';
      const aIsDrop = altDropSet.has(t) || aRes === '__drop__';

      const bDisplay = bIsDrop ? '(Düşürüldü)' : bRes;
      const aDisplay = aIsDrop ? '(Düşürüldü)' : aRes;

      let statusText = 'Aynı';
      let statusClass = 'p2a-badge diff-neutral';

      if (bDisplay !== aDisplay) {
        if (bIsDrop && !aIsDrop) {
          statusText = 'Kurtarıldı / Atandı';
          statusClass = 'p2a-badge diff-negative';
        } else if (!bIsDrop && aIsDrop) {
          statusText = 'Düşürüldü';
          statusClass = 'p2a-badge diff-positive';
        } else {
          statusText = `${bDisplay} → ${aDisplay}`;
          statusClass = 'p2a-badge modified';
        }
      }

      tr.append(el('td', t));
      tr.append(el('td', bDisplay));
      tr.append(el('td', aDisplay));
      const tdStat = el('td');
      tdStat.append(el('span', statusText, statusClass));
      tr.append(tdStat);
      tbodyD.append(tr);
    });
    diffTbl.append(tbodyD);
    diffBox.append(diffTbl);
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

  function sanitizeFilenameId(id) {
    if (!id || typeof id !== 'string') return 'solution';
    const clean = id.replace(/[^a-zA-Z0-9_-]/g, '_').replace(/^_+|_+$/g, '');
    return clean || 'solution';
  }

  function sanitizeCsvCell(val) {
    if (val === null || val === undefined) return '""';
    let str = String(val);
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
    clearCellErrors();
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

    // Yeni temel doğrulama = yeni temel bağlam. Önceki temel çözüm, uçuştaki what-if
    // istekleri ve doğrulanmış alternatif bu andan itibaren geçersizdir (sonuç kutusu
    // zaten gizlendi). Başarısız doğrulamada eski temel çözüm geri getirilmez.
    lastSolveResult = null;
    invalidateBaselineResult();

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
        clearEditorTables();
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
        clearEditorTables();
        renderError(res.status, data?.error);
        if (data?.error?.details?.issue) {
          highlightErrorCell(data.error.details.issue);
        }
        setStatus('Veri doğrulama başarısız oldu.', true);
        return;
      }

      const guard = validateImportResponse(data);
      if (!guard.ok) {
        lastImportData = null;
        lastValidatedSnapshot = null;
        $('p2a-solve-btn').disabled = true;
        clearEditorTables();
        renderError(res.status, { code: 'FAIL_CLOSED_VALIDATION', message: guard.message, details: {} });
        setStatus('Doğrulama yanıtı sözleşmeyi karşılamadı.', true);
        return;
      }

      lastImportData = data;
      lastValidatedSnapshot = snapshot;
      renderValidationPreview(data);
      updateP2ALnsOption();
      $('p2a-solve-btn').disabled = false;
      setStatus('Veri doğrulama başarılı. Optimizasyonu başlatabilirsiniz.');
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (currentSeq !== validateSeq) return;
      lastImportData = null;
      lastValidatedSnapshot = null;
      $('p2a-solve-btn').disabled = true;
      clearEditorTables();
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
    clearCellErrors();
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

    const solver = $('p2a-solver-select')?.value || 'auto';
    const taskCount = lastImportData?.counts?.tasks ?? lastImportData?.canonical_problem?.tasks?.length ?? 0;
    if ((solver === 'adaptive_lns' || solver === 'adaptive_lns_matched') && taskCount > 0 && taskCount <= 4) {
      renderError(422, {
        code: 'UNSUPPORTED_CAPABILITY',
        message: 'Adaptive LNS yalnızca n > 4 görevli kaynak atama problemlerinde desteklenir (k=4 ayrışımı); veride ' + taskCount + ' görev var.',
        details: {}
      });
      setStatus('Adaptive LNS n ≤ 4 görevli problemlerde desteklenmez.', true);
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

    // Yeni temel çözüm denemesi: önceki temel çözüm ve ona bağlı karşılaştırma düşürülür.
    // Başarısız/geçersiz çözümde baselineResult null kalır (fail-closed); yalnız
    // doğrulanmış başarılı yanıt, istek anındaki epoch'a bağlanarak saklanır.
    const solveImport = lastImportData;
    baselineResult = null;
    baselineResultEpoch = -1;
    invalidateWhatIf();
    const solveEpoch = baselineEpoch;

    setBusy(true);
    setStatus('CP-SAT optimizasyonu izole süreçte yürütülüyor…' + SOLVE_QUEUE_HINT);

    try {
      const queue = window.QITSolveQueue?.begin();
      let res;
      try {
        res = await fetch('/v1/business/allocation/solve', {
          method: 'POST',
          headers: queue ? queue.headers : {},
          body: form,
          signal: activeSolveController.signal
        });
      } finally {
        queue?.end();
      }

      let data;
      try {
        data = await res.json();
      } catch (parseErr) {
        if (currentSeq !== solveSeq || solveEpoch !== baselineEpoch || solveImport !== lastImportData) return;
        lastSolveResult = null;
        renderError(res.status, {
          code: 'INVALID_JSON_RESPONSE',
          message: 'Sunucudan geçerli bir JSON yanıtı alınamadı.',
          details: {}
        });
        setStatus('Optimizasyon yanıtı ayrıştırılamadı.', true);
        return;
      }

      if (currentSeq !== solveSeq || solveEpoch !== baselineEpoch || solveImport !== lastImportData) return;

      if (!res.ok) {
        lastSolveResult = null;
        renderError(res.status, data?.error);
        setStatus('Optimizasyon işlemi başarısız oldu.', true);
        return;
      }

      const guard = validateSolveResponse(data, solveImport);
      if (!guard.ok) {
        lastSolveResult = null;
        renderError(res.status, { code: 'FAIL_CLOSED_VALIDATION', message: guard.message, details: {} });
        setStatus('Çözücü yanıtı sözleşmeyi karşılamadı (fail-closed).', true);
        return;
      }

      lastSolveResult = data;
      baselineResult = data;
      baselineResultEpoch = baselineEpoch;
      baselineDigest = data.canonical_digest;

      if (solveImport.canonical_tables) {
        baselineTables = JSON.parse(JSON.stringify(solveImport.canonical_tables));
        currentTables = JSON.parse(JSON.stringify(baselineTables));
        modifiedCells.clear();
        renderTableEditor();
        // Tablolar temel değerlere döndü: revizyon artar, eski what-if durumu geçersizdir.
        bumpScenarioRevision();
      }

      renderSolutionResult(data);
      setStatus(`Optimizasyon tamamlandı. Toplam Maliyet: ${Number(data.total_cost).toLocaleString('tr-TR', { maximumFractionDigits: 3 })} (${data.solver_status})`);
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (currentSeq !== solveSeq || solveEpoch !== baselineEpoch || solveImport !== lastImportData) return;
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
    clearCellErrors();

    const jsonStr = JSON.stringify(SAMPLE_MINIMAL, null, 2);
    const file = new File([jsonStr], 'minimal-sample.json', { type: 'application/json' });

    switchTab('single');
    const input = $('p2a-single-file');
    if (input) {
      const dt = new DataTransfer();
      dt.items.add(file);
      input.files = dt.files;
    }

    // invalidateValidation(null) yukarıda temel epoch'u artırdı ve what-if'i iptal etti.
    baselineTables = JSON.parse(JSON.stringify(SAMPLE_MINIMAL));
    baselineDigest = null;
    currentTables = JSON.parse(JSON.stringify(baselineTables));
    modifiedCells.clear();
    renderTableEditor();
    bumpScenarioRevision();
    updateP2ALnsOption();

    setStatus('Örnek veri (minimal-sample.json) yüklendi. Veriyi Doğrula düğmesine basın.');
    $('p2a-solve-btn').disabled = true;
  }

  function handleClear() {
    invalidateValidation('Lütfen bir dosya seçin veya örnek yükleyin.');
    clearCellErrors();

    if ($('p2a-single-file')) $('p2a-single-file').value = '';
    if ($('p2a-resources-file')) $('p2a-resources-file').value = '';
    if ($('p2a-tasks-file')) $('p2a-tasks-file').value = '';
    if ($('p2a-costs-file')) $('p2a-costs-file').value = '';
    if ($('p2a-metadata-file')) $('p2a-metadata-file').value = '';
    if ($('p2a-time-limit')) $('p2a-time-limit').value = '';
    if ($('p2a-solver-select')) $('p2a-solver-select').value = 'auto';

    // invalidateValidation yukarıda uçuştaki temel + what-if isteklerini iptal etti,
    // epoch/revizyonu artırdı ve baselineResult'ı düşürdü.
    clearEditorTables();
    invalidateBaselineResult();
    updateP2ALnsOption();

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

    // What-If Table tabs and buttons
    $('p2a-tab-resources')?.addEventListener('click', () => switchTableTab('resources'));
    $('p2a-tab-tasks')?.addEventListener('click', () => switchTableTab('tasks'));
    $('p2a-tab-costs')?.addEventListener('click', () => switchTableTab('costs'));
    $('p2a-tab-metadata')?.addEventListener('click', () => switchTableTab('metadata'));

    $('p2a-reset-edits-btn')?.addEventListener('click', handleResetEdits);
    $('p2a-whatif-validate-btn')?.addEventListener('click', handleWhatIfValidate);
    $('p2a-whatif-solve-btn')?.addEventListener('click', handleWhatIfSolve);

    // Invalidate ready state when file selections or options change
    const fileInputs = ['p2a-single-file', 'p2a-resources-file', 'p2a-tasks-file', 'p2a-costs-file', 'p2a-metadata-file'];
    for (const id of fileInputs) {
      $(id)?.addEventListener('change', () => {
        invalidateValidation('Dosya seçildi. Veriyi Doğrula düğmesine basın.');
        // Yeni dosya: eski dosyanın tabloları yeni temel ile karıştırılmamalı.
        clearEditorTables();
      });
    }

    $('p2a-solver-select')?.addEventListener('change', () => {
      invalidateValidation('Çözücü yöntemi değiştirildi. Lütfen veriyi yeniden doğrulayın.');
    });

    $('p2a-time-limit')?.addEventListener('input', () => {
      invalidateValidation('Süre sınırı değiştirildi. Lütfen veriyi yeniden doğrulayın.');
    });
    updateP2ALnsOption();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindEvents);
  } else {
    bindEvents();
  }

  // Export minimal namespace for browser tests
  window.QITBusinessAllocationUI = {
    updateP2ALnsOption,
    handleValidate,
    handleSolve,
    handleLoadExample,
    handleClear,
    handleWhatIfValidate,
    handleWhatIfSolve,
    handleResetEdits,
    switchTab,
    switchTableTab,
    renderTableEditor,
    renderComparison,
    validateImportResponse,
    validateSolveResponse,
    sanitizeCsvCell,
    sanitizeFilenameId,
    getBaselineTables: () => baselineTables,
    getCurrentTables: () => currentTables,
    getBaselineResult: () => baselineResult,
    getWhatIfSolveResult: () => whatifSolveResult,
    getModifiedCells: () => Array.from(modifiedCells),
    getScenarioRevision: () => scenarioRevision,
    getBaselineEpoch: () => baselineEpoch,
    isBaselineResultCurrent,
    getState: () => ({
      lastImportData,
      lastValidatedSnapshot,
      lastSolveResult,
      baselineTables,
      baselineDigest,
      baselineResult,
      currentTables,
      whatifImportData,
      whatifSolveResult,
      whatifValidatedBody: whatifValidated ? whatifValidated.body : null,
      scenarioRevision,
      baselineEpoch,
      baselineResultEpoch,
      whatifValidateInflight: Boolean(activeWhatIfValidateController),
      whatifSolveInflight: Boolean(activeWhatIfSolveController),
      modifiedCellsCount: modifiedCells.size,
      p2aMode,
      isP2ABusy
    })
  };
})();
