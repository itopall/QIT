'use strict';
// Shared, deterministic checks for the scenario UI. The server independently validates the solution.
const QITScenario = (() => {
  const RA = 'constrained_resource_allocation';
  const SCHED = 'parallel_machine_scheduling';

  function operation(family, target, rawCapacity, extra) {
    if (typeof family === 'object' && family !== null && family.type) {
      return family;
    }
    if (extra && typeof extra === 'object' && extra.type) {
      return extra;
    }
    if (!target) throw new Error('Senaryo için çalışan veya makine seçin.');
    if (family === SCHED) {
      if (extra && extra.type) return extra;
      return {type: 'machine_unavailable', machine: target};
    }
    if (family !== RA || String(rawCapacity).trim() === '') throw new Error('Geçerli bir kapasite girin.');
    const capacity = Number(rawCapacity);
    if (!Number.isSafeInteger(capacity) || capacity < 0) throw new Error('Geçerli bir kapasite girin.');
    return {type: 'capacity', resource: target, capacity};
  }

  function verify(packet, baselineProblem, requested) {
    if (!packet || JSON.stringify(packet.baseline?.problem) !== JSON.stringify(baselineProblem))
      throw new Error('Temel senaryo değişti; yeniden çözün.');
    if (JSON.stringify(packet.operation) !== JSON.stringify(requested))
      throw new Error('Senaryo isteği ile sunucu yanıtı uyuşmuyor.');
    if (!packet.impact) throw new Error('Senaryo etkisi eksik.');
    if (baselineProblem.machine_calendars && !['FEASIBLE','NO_SOLUTION_FOUND','PROVEN_INFEASIBLE'].includes(packet.impact.outcome))
      throw new Error('Takvimli senaryonun sonuç durumu eksik.');
    if (baselineProblem.machine_calendars && requested.type === 'machine_unavailable' && packet.scenario_problem) {
      const expected = {...baselineProblem.machine_calendars}; delete expected[requested.machine];
      if (JSON.stringify(packet.scenario_problem.machine_calendars) !== JSON.stringify(expected)
          || packet.scenario_problem.horizon !== baselineProblem.horizon
          || packet.scenario_problem.time_unit !== baselineProblem.time_unit)
        throw new Error('Takvim veya ufuk senaryoda korunmadı.');
    }
    if (!packet.impact.feasible) return;
    const problem = packet.scenario_problem;
    const solved = packet.scenario;
    if (!problem || !solved || JSON.stringify(solved.problem) !== JSON.stringify(problem)
        || solved.analysis?.validation_status !== 'VALID' || solved.result?.validation_status !== 'VALID')
      throw new Error('Senaryo sonucu değiştirilmiş model için doğrulanamadı.');
    if (requested.type === 'capacity') {
      const limit = requested.capacity;
      const usage = solved.analysis.metrics?.resources?.find(row => row.resource === requested.resource);
      if (!baselineProblem.resources.includes(requested.resource)
          || problem.capacities?.[requested.resource] !== limit
          || usage?.capacity !== limit || usage.used > limit)
        throw new Error('Senaryo sonucu istenen çalışan kapasitesini aşıyor.');
      for (const row of solved.analysis.metrics.resources) {
        if (problem.capacities?.[row.resource] !== row.capacity || row.used > row.capacity)
          throw new Error('Senaryo sonucunda çalışan kapasitesi aşılıyor.');
      }
    } else if (requested.type === 'machine_unavailable') {
      if (problem.machines?.includes(requested.machine) || solved.problem.machines?.includes(requested.machine))
        throw new Error('Kullanılamayan makine senaryo sonucunda yer alıyor.');
      if (baselineProblem.machine_calendars) {
        const expected = {...baselineProblem.machine_calendars}; delete expected[requested.machine];
        if (JSON.stringify(problem.machine_calendars) !== JSON.stringify(expected)
            || problem.horizon !== baselineProblem.horizon || problem.time_unit !== baselineProblem.time_unit)
          throw new Error('Takvim veya ufuk senaryoda korunmadı.');
      }
    } else if (requested.type === 'maintenance_window' || requested.type === 'machine_maintenance') {
      if (!problem.machine_calendars || !problem.machine_calendars[requested.machine])
        throw new Error('Bakım penceresi takvime eklenemedi.');
      if (baselineProblem.machine_calendars) {
        for (const m of baselineProblem.machines) {
          if (JSON.stringify(problem.machine_calendars[m]?.available) !== JSON.stringify(baselineProblem.machine_calendars[m]?.available)) {
            throw new Error('Çalışma saatleri (uygunluk pencereleri) senaryoda korunmadı.');
          }
        }
        if (problem.horizon !== baselineProblem.horizon || problem.time_unit !== baselineProblem.time_unit) {
          throw new Error('Takvim veya ufuk senaryoda korunmadı.');
        }
      }
      const maint = problem.machine_calendars[requested.machine].maintenance || [];
      const hasWindow = maint.some(([s, e]) => s === requested.start && e === requested.end);
      if (!hasWindow) throw new Error('Bakım aralığı senaryo modelinde bulunamadı.');
    } else if (requested.type === 'due_date') {
      if (!problem.due_dates || problem.due_dates[requested.job] !== requested.due_date)
        throw new Error('Teslim tarihi senaryo modelinde güncellenemedi.');
    } else if (requested.type === 'priority_weight' || requested.type === 'weight') {
      const w = requested.weight !== undefined ? requested.weight : requested.priority_weight;
      if (!problem.priority_weights || problem.priority_weights[requested.job] !== w)
        throw new Error('Öncelik ağırlığı senaryo modelinde güncellenemedi.');
    } else if (requested.type === 'duration' || requested.type === 'processing_time') {
      const dur = requested.duration !== undefined ? requested.duration : requested.processing_time;
      if (problem.operations) {
        const op = requested.operation_id || requested.job;
        if (!problem.operations[op] || problem.operations[op].processing_times?.[requested.machine] !== dur)
          throw new Error('İşlem süresi senaryo modelinde güncellenemedi.');
      } else {
        if (!problem.processing_times?.[requested.job] || problem.processing_times[requested.job][requested.machine] !== dur)
          throw new Error('İşlem süresi senaryo modelinde güncellenemedi.');
      }
    } else if (requested.type === 'setup_time') {
      const s = requested.setup_time;
      if (requested.machine) {
        if (problem.setup_times?.[requested.machine]?.[requested.from_family]?.[requested.to_family] !== s)
          throw new Error('Setup süresi senaryo modelinde güncellenemedi.');
      } else {
        if (problem.setup_times?.[requested.from_family]?.[requested.to_family] !== s)
          throw new Error('Setup süresi senaryo modelinde güncellenemedi.');
      }
    } else throw new Error('Senaryo işlemi tanınmıyor.');
    if (packet.impact.objective_after !== solved.analysis.objective_value
        || packet.impact.objective_before !== packet.baseline.analysis.objective_value)
      throw new Error('Senaryo karşılaştırması doğrulanamadı.');
  }
  // #495: kanıtsız sezgisel başarısızlığı (NO_SOLUTION_FOUND) kanıtlı çözümsüzlük gibi gösterilmez.
  // provenRaMessage yalnız kaynak tahsisinde kanıt varken çağrılır.
  function infeasibleReason(family, impact, provenRaMessage) {
    const unproven = impact?.outcome === 'NO_SOLUTION_FOUND';
    if (family === RA)
      return unproven ? 'Seçilen yöntem bu koşullarda atama bulamadı; çözümsüzlük kanıtlanmadı.' : provenRaMessage();
    return impact?.reason || (unproven ? 'Seçilen yöntem bu koşullarda plan bulamadı; çözümsüzlük kanıtlanmadı.'
                                       : 'Bu koşullarda tüm üretim emirleri planlanamıyor.');
  }

  return {operation, verify, infeasibleReason};
})();
if (typeof module !== 'undefined') module.exports = QITScenario;
