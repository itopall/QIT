'use strict';
// Shared, deterministic checks for the scenario UI. The server independently validates the solution.
const QITScenario = (() => {
  const RA = 'constrained_resource_allocation';
  const SCHED = 'parallel_machine_scheduling';
  function operation(family, target, rawCapacity) {
    if (!target) throw new Error('Senaryo için çalışan veya makine seçin.');
    if (family === SCHED) return {type: 'machine_unavailable', machine: target};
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
    } else throw new Error('Senaryo işlemi tanınmıyor.');
    if (packet.impact.objective_after !== solved.analysis.objective_value
        || packet.impact.objective_before !== packet.baseline.analysis.objective_value)
      throw new Error('Senaryo karşılaştırması doğrulanamadı.');
  }
  return {operation, verify};
})();
if (typeof module !== 'undefined') module.exports = QITScenario;
