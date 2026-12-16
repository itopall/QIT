'use strict';
// JSON problem panel: solves through /v1/solve with the worker's opt-in evidence summary.
(() => {
const EXAMPLES = {
  ra: {problem_id:'example_resource_allocation_01',problem_type:RA,tasks:['TaskA','TaskB','TaskC','TaskD'],resources:['Worker1','Worker2'],capacities:{Worker1:2,Worker2:1},cost_matrix:{TaskA:{Worker1:3,Worker2:2,DROP:10},TaskB:{Worker1:1,Worker2:5,DROP:10},TaskC:{Worker1:4,Worker2:2,DROP:10},TaskD:{Worker1:6,Worker2:7,DROP:8}},drop_enabled:true,drop_option:'DROP',task_eligibility:{TaskA:['Worker1','Worker2','DROP'],TaskB:['Worker1','Worker2','DROP'],TaskC:['Worker1','Worker2'],TaskD:['Worker1','Worker2','DROP']}},
  sched: {problem_id:'scheduling-sample',problem_type:SCHED,jobs:['A','B','C','D'],machines:['M1','M2'],processing_times:{A:{M1:3,M2:5},B:{M1:4,M2:2},C:{M1:2,M2:3},D:{M1:4,M2:2}},job_eligibility:{D:['M2']},release_times:{C:1},due_dates:{A:8,B:8,C:8,D:8}},
};
const COMPARED = ['cp_sat', 'exact_reference', 'classical_heuristic', 'quantum_local'];
const EVIDENCE = {VALIDATED_PROVEN_OPTIMAL:'Doğrulanmış, kanıtlanmış optimum',VALIDATED_FEASIBLE_CP_SAT:'Doğrulanmış uygulanabilir (CP-SAT)',VALIDATED_FEASIBLE_HEURISTIC:'Doğrulanmış uygulanabilir (sezgisel)',VALIDATED_FEASIBLE_LOCAL_SIMULATOR:'Doğrulanmış uygulanabilir (yerel kuantum simülatörü)'};
const LIMITS = {VALIDATED_PROVEN_OPTIMAL:'Kesin arama veya CP-SAT kanıtı ile optimum kanıtlandı.',VALIDATED_FEASIBLE_CP_SAT:'Çözüm CP-SAT tarafından bulundu ve bağımsız doğrulandı; optimumluk aralığı kapanmadı.',VALIDATED_FEASIBLE_HEURISTIC:'Çözüm geçerli ve bağımsız doğrulandı; optimum olduğu kanıtlanmadı.',VALIDATED_FEASIBLE_LOCAL_SIMULATOR:'Yerel CPU simülatöründeki en iyi uygulanabilir örnek; optimum kanıtlanmadı. Gerçek QPU çalıştırılmadı; donanım hazırlığı veya kuantum avantajı iddiası yoktur.'};
const SOURCES = {CP_SAT_SEARCH:'CP-SAT araması',WARM_START_PLAN:'EDD/SPT sıcak başlangıç planı (CP-SAT çözüm döndürmedi)'};
const WARM_START_LIMIT = 'CP-SAT süre ya da bellek sınırında çözüm döndürmedi; bağımsız doğrulanmış EDD/SPT sıcak başlangıç planı döndü. CP-SAT arama sonucu, sınır veya optimumluk iddiası yoktur.';
const ERRORS = {INVALID_PROBLEM:'Problem geçersiz',INVALID_REQUEST:'İstek geçersiz',INVALID_JSON:'İstek geçersiz',UNSUPPORTED_SOLVER:'Desteklenmeyen çözücü',UNSUPPORTED_CAPABILITY:'Seçilen çözücü bu problemi desteklemiyor',EXACT_SAFETY_BOUND:'Problem kesin çözüm güvenlik sınırını aşıyor',SOLUTION_VALIDATION_FAILED:'Çözüm bağımsız doğrulamadan geçemedi',solver_validation_failed:'Çözüm bağımsız doğrulamadan geçemedi',NO_FEASIBLE_SCHEDULE:'Uygulanabilir çizelge yok',HEURISTIC_NO_SCHEDULE:'Sezgisel yöntem çizelge bulamadı',NO_FEASIBLE_ALLOCATION:'Uygulanabilir kaynak tahsisi yok',HEURISTIC_NO_ALLOCATION:'Sezgisel yöntem kaynak tahsisi bulamadı; çözümsüzlük kanıtlanmadı',NO_VALID_CANDIDATE:'Karşılaştırmada geçerli aday bulunamadı; çözümsüzlük kanıtlanmadı',SOLVER_TIMEOUT:'Süre doldu (Zaman aşımı)',SOLVER_UNKNOWN:'Çözücü uygun bir çözüm bulamadı',solver_timeout:'Süre doldu',solver_busy:'Çözücü ve bekleme sırası dolu',solve_in_progress:'Önceki çözümünüz henüz bitmedi',solver_resource_limit:'Bellek sınırı aşıldı'};
let revision = 0;
const seconds = s => s < 1 ? displayNumber(s * 1000) + ' ms' : displayNumber(s) + ' s';
function explain(error) {
  if (error instanceof TypeError) return 'Yerel sunucuya bağlanılamadı. Sunucuyu başlatıp yeniden deneyin.';
  const match = /^([A-Za-z_]+): (.*)$/s.exec(error.message);
  return match && ERRORS[match[1]] ? `${ERRORS[match[1]]} (${match[1]}): ${match[2]}` : error.message;
}
function readProblem() {
  let problem;
  try { problem = JSON.parse($('json-problem').value); } catch (e) { throw new Error('Geçersiz JSON: ' + e.message); }
  if (!problem || typeof problem !== 'object' || Array.isArray(problem)) throw new Error('Problem bir JSON nesnesi olmalıdır.');
  return problem;
}
// Fail closed: only an independently revalidated, feasible result with evidence is shown as success.
async function solveOne(problem, solver) {
  const result = await post('/v1/solve', {problem, solver, include_evidence: true});
  const ev = result.evidence;
  if (result.validation_status !== 'VALID' || !ev || ev.validation_status !== 'VALID' || ev.feasible !== true)
    throw new Error('SOLUTION_VALIDATION_FAILED: Sonuç geçerli ve uygulanabilir olarak doğrulanmadı.');
  return result;
}
function setRunning(value) { for (const id of ['json-solve','json-compare','json-load']) $(id).disabled = value; }
function updateJsonLnsOption() {
  const opt = $('json-solver')?.querySelector('[value=adaptive_lns]');
  if (!opt) return;
  let p = null;
  try { p = JSON.parse($('json-problem').value); } catch (e) {}
  if (!p || typeof p !== 'object') {
    opt.disabled = false;
    opt.textContent = 'Adaptive LNS (Kaynak Atama)';
    return;
  }
  const isSched = p.problem_type === SCHED || Boolean(p.jobs);
  const tasks = p.tasks || [];
  if (isSched) {
    opt.disabled = true;
    opt.textContent = 'Adaptive LNS (Çizelgelemede Desteklenmez)';
    if ($('json-solver').value === 'adaptive_lns') $('json-solver').value = 'auto';
  } else if (Array.isArray(tasks) && tasks.length > 0 && tasks.length <= 4) {
    opt.disabled = true;
    opt.textContent = 'Adaptive LNS (Desteklenmez: n ≤ 4 görev)';
    if ($('json-solver').value === 'adaptive_lns') $('json-solver').value = 'auto';
  } else {
    opt.disabled = false;
    opt.textContent = 'Adaptive LNS (Kaynak Atama)';
  }
}
function render(result) {
  const node = $('json-result'), ev = result.evidence, meta = result.metadata || {};
  node.replaceChildren();
  const dl = el('dl'); dl.className = 'result-metrics';
  pair(dl, 'Doğrulama', ev.validation_status);
  pair(dl, 'Uygulanabilirlik', ev.feasible ? 'Uygulanabilir' : 'Uygulanamaz');
  pair(dl, 'Kullanılan Çözücü', solvers[ev.solver] || ev.solver);
  pair(dl, ev.objective_name === 'makespan' ? 'Tamamlanma Süresi (makespan)' : 'Toplam Maliyet', displayNumber(ev.objective));
  pair(dl, 'Optimallik', ev.proof_status === 'PROVEN_OPTIMAL' ? 'Kanıtlanmış optimum' : 'Optimum kanıtlanmadı');
  if (ev.best_objective_bound !== null && ev.best_objective_bound !== undefined) pair(dl, 'En İyi Sınır (Dual Bound)', displayNumber(ev.best_objective_bound));
  if (ev.optimality_gap !== null && ev.optimality_gap !== undefined) pair(dl, 'Optimumluk Farkı (Gap)', displayNumber(ev.optimality_gap) + (ev.optimality_gap_percent !== undefined && ev.optimality_gap_percent !== null ? ` (%${displayNumber(ev.optimality_gap_percent)})` : ''));
  pair(dl, 'Kanıt Sınıfı', ev.evidence_class);
  if (ev.solution_source) pair(dl, 'Çözüm Kaynağı', SOURCES[ev.solution_source] || ev.solution_source);
  pair(dl, 'Çözücü Süresi', seconds(ev.solver_wall_seconds));
  if (ev.seed !== null && ev.seed !== undefined) pair(dl, 'Seed', ev.seed);
  const limit = ev.solution_source === 'WARM_START_PLAN' ? WARM_START_LIMIT : (LIMITS[ev.evidence_class] || ev.limitations);
  node.append(dl, el('p', (EVIDENCE[ev.evidence_class] || ev.evidence_class) + ': ' + limit, 'muted'));
  if (ev.optimality_scope) node.append(el('p', 'Optimumluk kapsamı: ' + ev.optimality_scope.statement_tr, ev.optimality_scope.not_enforced_input_fields?.length ? 'message warning optimality-scope' : 'muted optimality-scope'));
  if (ev.solver === 'quantum_local') {
    node.append(el('h3', 'Kuantum simülasyonu'));
    table(node, ['Arka uç', 'Toplam shot', 'Uygulanabilir örnek oranı', 'Yapısal geçerli örnek oranı'],
      [[meta.backend_type ?? '—', meta.total_shots ?? '—', meta.feasible_sample_rate === undefined ? '—' : '%' + displayNumber(meta.feasible_sample_rate * 100), meta.structurally_valid_sample_rate === undefined ? '—' : '%' + displayNumber(meta.structurally_valid_sample_rate * 100)]]);
  }
  if (result.problem_type === RA) {
    node.append(el('h3', 'Atama'));
    table(node, ['Görev', 'Atanan kaynak'], Object.entries(result.assignment || {}));
  } else {
    node.append(el('h3', 'Çizelge'));
    table(node, ['İş', 'Makine', 'Başlangıç', 'Bitiş'], (result.solution || []).map(x => [x.job_id, x.machine_id, displayNumber(x.start_time), displayNumber(x.completion_time)]));
  }
}
async function solveJson() {
  const current = ++revision;
  $('json-result').replaceChildren();
  let problem;
  try { problem = readProblem(); } catch (e) { status('json-status', e.message, true); return; }
  const solver = $('json-solver').value;
  if ((solver === 'adaptive_lns' || solver === 'adaptive_lns_matched') && Array.isArray(problem.tasks) && problem.tasks.length <= 4) {
    const msg = 'Adaptive LNS yalnızca n > 4 görevli kaynak atama problemlerinde desteklenir (k=4 ayrışımı). Girilen problemde ' + problem.tasks.length + ' görev var.';
    status('json-status', msg, true);
    $('json-result').replaceChildren(el('p', msg, 'message error'));
    return;
  }
  setRunning(true); status('json-status', 'Çözüm hesaplanıyor… Çözücü doluysa sıranız gelene kadar (en çok 1 dk) beklenir.');
  try {
    const result = await solveOne(problem, $('json-solver').value);
    if (current !== revision) return;
    render(result);
    status('json-status', 'Çözüm tamamlandı: bağımsız doğrulandı (' + result.evidence.evidence_class + ').');
  } catch (e) {
    if (current !== revision) return;
    const message = explain(e);
    status('json-status', message, true); $('json-result').replaceChildren(el('p', message, 'message error'));
  } finally { if (current === revision) setRunning(false); }
}
async function compareJson() {
  const current = ++revision;
  $('json-result').replaceChildren();
  let problem;
  try { problem = readProblem(); } catch (e) { status('json-status', e.message, true); return; }
  setRunning(true);
  const rows = [];
  // Sequential on purpose: the server allows one solve per user at a time (#408) and the worker pool is small.
  for (const solver of COMPARED) {
    status('json-status', (solvers[solver] || solver) + ' çalışıyor…');
    try { rows.push({solver, result: await solveOne(problem, solver)}); } catch (e) { rows.push({solver, error: explain(e)}); }
    if (current !== revision) return;
  }
  const proven = rows.find(r => r.result?.evidence.proof_status === 'PROVEN_OPTIMAL')?.result.evidence.objective;
  const node = $('json-result');
  node.append(el('h3', 'Klasik ve Kuantum Karşılaştırması'));
  table(node, ['Çözücü', 'Durum', 'Uygulanabilir', 'Amaç', 'Optimuma fark', 'Süre', 'Kanıt sınıfı'], rows.map(({solver, result, error}) => {
    if (!result) return [solvers[solver] || solver, 'Sonuç yok', '—', '—', '—', '—', error];
    const ev = result.evidence;
    return [solvers[solver] || solver, ev.validation_status, ev.feasible ? 'Evet' : 'Hayır', displayNumber(ev.objective),
      proven === undefined ? '—' : (ev.objective - proven >= 0 ? '+' : '') + displayNumber(ev.objective - proven), seconds(ev.solver_wall_seconds), ev.evidence_class];
  }));
  node.append(el('p', proven === undefined
    ? 'Kesin çözücü optimum kanıtlamadı; fark hesaplanmadı. Sezgisel ve kuantum sonuçları optimum garantisi vermez.'
    : 'Fark, kesin çözücünün kanıtlanmış optimumu ' + displayNumber(proven) + ' değerine göredir.', 'muted'));
  node.append(el('p', 'Kuantum satırı yerel CPU üzerinde çalışan bir simülasyondur: gerçek QPU veya ücretli servis kullanılmaz, optimum ve kuantum avantajı iddia edilmez.', 'muted'));
  const valid = rows.filter(r => r.result).length;
  status('json-status', `Karşılaştırma tamamlandı: ${valid}/${rows.length} çözücü doğrulanmış sonuç verdi.`, valid === 0);
  setRunning(false);
}
function loadExample() { revision++; setRunning(false); $('json-problem').value = JSON.stringify(EXAMPLES[$('json-example').value], null, 2); $('json-result').replaceChildren(); status('json-status', 'Örnek yüklendi. Çözücü seçip Çöz düğmesine basın.'); updateJsonLnsOption(); }
document.addEventListener('DOMContentLoaded', () => {
  $('json-load').addEventListener('click', loadExample);
  $('json-solve').addEventListener('click', solveJson);
  $('json-compare').addEventListener('click', compareJson);
  $('json-problem').addEventListener('input', () => { revision++; setRunning(false); $('json-result').replaceChildren(); status('json-status', 'Problem değişti. Yeniden çözün.'); updateJsonLnsOption(); });
  updateJsonLnsOption();
});

window.QITJsonSolveUI = {
  updateJsonLnsOption,
  solveJson,
  compareJson,
  loadExample,
};
})();
