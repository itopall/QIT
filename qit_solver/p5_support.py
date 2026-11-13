"""QIT P5/S2-c: kaynak atama için LNS ve kuantum çözücülerinin YALNIZ destek/uygunluk denetimi (Issue #166).

Bu modül hiçbir çözücüyü ÇALIŞTIRMAZ; yalnız (çözücü, problem, parametre) için karar üretir:

- ``SUPPORTED``      : kombinasyon sonraki S2 adımında çalıştırılabilir (burada çalıştırılmaz).
- ``NOT_SUPPORTED``  : sınır/kapsam dışı; reddedilir.
- ``NOT_APPLICABLE`` : kombinasyon anlamsız (örn. LNS komşuluğu tüm problemi kapsıyor).

Qubit modeli: bir (görev, uygun seçenek) çifti = 1 mantıksal qubit (one-hot); qubit sayısı toplam uygun
seçenek sayısıdır. Sınırlar mevcut üretim sabitleriyle hizalıdır (``DEFAULT_MAX_QUBITS=16``,
``DEFAULT_MAX_TOTAL_SHOTS=1024``, komşuluk ≤ 4 görev) ama bu modül üretim sabitlerini değiştirmez.
Üretim çözücülerini, H4.2'yi ve ``experiments/m3``'ü değiştirmez.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple

from qit_solver.p5_benchmark import (
    NOT_APPLICABLE, NOT_SUPPORTED, PROBLEM_FAMILY_RESOURCE_ALLOCATION, PROBLEM_FAMILY_SCHEDULING,
)

SOLVER_LNS = "adaptive_lns"
SOLVER_QUANTUM_LOCAL = "quantum_local"
SOLVER_LNS_QAOA = "lns_qaoa"
EXTENDED_SOLVERS: Tuple[str, ...] = (SOLVER_LNS, SOLVER_QUANTUM_LOCAL, SOLVER_LNS_QAOA)

SUPPORTED = "SUPPORTED"
DECISIONS: Tuple[str, ...] = (SUPPORTED, NOT_SUPPORTED, NOT_APPLICABLE)

MAX_QUBITS = 16
MAX_SHOTS = 1024
MAX_SUBPROBLEM_TASKS = 4
LNS_NEIGHBORHOOD_SIZE = 4  # sabit komşuluk büyüklüğü k (decomposition.extract_neighborhood)


@dataclass(frozen=True)
class SupportDecision:
    decision: str
    reason: str
    qubits: Any = NOT_APPLICABLE  # kuantum yolu için hesaplanan mantıksal qubit; aksi NOT_APPLICABLE

    @property
    def supported(self) -> bool:
        return self.decision == SUPPORTED


def _family(problem: Any) -> Optional[str]:
    return getattr(problem, "problem_type", None)


def count_options(problem: Any, tasks: Optional[Tuple[str, ...]] = None) -> int:
    """Toplam uygun (görev, seçenek) sayısı (= mantıksal qubit)."""
    names = list(problem.tasks) if tasks is None else list(tasks)
    return sum(len(problem.get_eligible_options(t)) for t in names)


def check_extended_support(
    solver: str,
    problem: Any,
    *,
    subproblem_tasks: Optional[int] = None,
    subproblem_qubits: Optional[int] = None,
    shots: Optional[int] = None,
    adaptive: bool = False,
    neighborhood_size: int = LNS_NEIGHBORHOOD_SIZE,
    subproblem_task_names: Optional[Tuple[str, ...]] = None,
) -> SupportDecision:
    """LNS / quantum_local / lns_qaoa için destek kararı (çözücü çalıştırılmaz).

    ``lns_qaoa`` için ``subproblem_tasks``, ``subproblem_qubits``, ``shots`` ve gerçek alt-problem görev adları
    (``subproblem_task_names``) verilmelidir. Görev/qubit sayıları bu adlardan problem verisiyle yeniden
    hesaplanır ve verilen değerlerle karşılaştırılır; uyuşmazlık veya bilinmeyen alt-problem → NOT_SUPPORTED
    (eksik bilgi tahmin edilmez, SUPPORTED kararı verilmez).
    ``neighborhood_size`` (LNS yolları) pozitif tamsayı ve ≤ ``MAX_SUBPROBLEM_TASKS`` olmalıdır.
    """
    if solver not in EXTENDED_SOLVERS:
        return SupportDecision(NOT_SUPPORTED, f"Bilinmeyen çözücü: {solver!r}")
    fam = _family(problem)
    if fam == PROBLEM_FAMILY_SCHEDULING:
        return SupportDecision(NOT_SUPPORTED, f"{solver}: çizelgeleme probleminde desteklenmez.")
    if fam != PROBLEM_FAMILY_RESOURCE_ALLOCATION:
        return SupportDecision(NOT_SUPPORTED, f"{solver}: problem türü {fam!r} kaynak atama değil.")

    n_tasks = len(problem.tasks)
    if solver != SOLVER_QUANTUM_LOCAL:
        k = neighborhood_size
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            return SupportDecision(NOT_SUPPORTED, f"{solver}: neighborhood_size={k!r} geçersiz (pozitif tamsayı olmalı).")
        if k > MAX_SUBPROBLEM_TASKS:
            return SupportDecision(NOT_SUPPORTED, f"{solver}: neighborhood_size={k} > desteklenen en fazla {MAX_SUBPROBLEM_TASKS}.")
    if solver == SOLVER_QUANTUM_LOCAL:
        q = count_options(problem)
        if q > MAX_QUBITS:
            return SupportDecision(NOT_SUPPORTED, f"quantum_local: toplam uygun seçenek {q} > {MAX_QUBITS} qubit sınırı.", q)
        return SupportDecision(SUPPORTED, f"quantum_local: {q} ≤ {MAX_QUBITS} qubit; yalnız uygunluk (çalıştırılmadı).", q)

    # LNS ve LNS+QAOA: komşuluk tüm problemi kapsıyorsa ayrıştırma anlamsız.
    if n_tasks <= neighborhood_size:
        return SupportDecision(
            NOT_APPLICABLE, f"{solver}: n={n_tasks} ≤ k={neighborhood_size}; komşuluk tüm problemi kapsar, LNS uygulanamaz.")
    if solver == SOLVER_LNS:
        return SupportDecision(SUPPORTED, f"adaptive_lns: n={n_tasks} > k={neighborhood_size}; uygun (çalıştırılmadı).")

    # lns_qaoa
    if adaptive:
        return SupportDecision(NOT_SUPPORTED, "lns_qaoa: adaptif QAOA kombinasyonu reddedilir (yalnız sabit komşuluk).")
    if subproblem_tasks is None or subproblem_qubits is None or shots is None:
        return SupportDecision(NOT_SUPPORTED, "lns_qaoa: alt-problem görev/qubit sayısı ve shot belirtilmeli (tahmin edilmez).")
    for name, val in (("subproblem_tasks", subproblem_tasks), ("subproblem_qubits", subproblem_qubits), ("shots", shots)):
        if isinstance(val, bool) or not isinstance(val, int) or val < 1:
            return SupportDecision(NOT_SUPPORTED, f"lns_qaoa: {name}={val!r} geçersiz (pozitif tamsayı olmalı).")
    if subproblem_tasks > MAX_SUBPROBLEM_TASKS:
        return SupportDecision(NOT_SUPPORTED, f"lns_qaoa: alt-problem {subproblem_tasks} görev > {MAX_SUBPROBLEM_TASKS}.", subproblem_qubits)
    if subproblem_qubits > MAX_QUBITS:
        return SupportDecision(NOT_SUPPORTED, f"lns_qaoa: alt-problem {subproblem_qubits} qubit > {MAX_QUBITS}.", subproblem_qubits)
    if shots > MAX_SHOTS:
        return SupportDecision(NOT_SUPPORTED, f"lns_qaoa: {shots} shot > {MAX_SHOTS}.", subproblem_qubits)
    # Gerçek alt-problem verisinden doğrulama: bilinmiyorsa SUPPORTED verilmez.
    names = subproblem_task_names
    if (not isinstance(names, (tuple, list)) or not names
            or not all(isinstance(t, str) for t in names)):
        return SupportDecision(
            NOT_SUPPORTED, "lns_qaoa: gerçek alt-problem görevleri (subproblem_task_names) bilinmiyor; qubit doğrulanamaz.")
    known = set(problem.tasks)
    if len(set(names)) != len(names) or any(t not in known for t in names):
        return SupportDecision(NOT_SUPPORTED, "lns_qaoa: alt-problem görev adları tekrarlı veya problemde yok.")
    real_tasks = len(names)
    real_qubits = count_options(problem, tuple(names))
    if real_tasks > neighborhood_size or real_tasks > MAX_SUBPROBLEM_TASKS:
        return SupportDecision(
            NOT_SUPPORTED, f"lns_qaoa: gerçek alt-problem {real_tasks} görev > k={neighborhood_size}/{MAX_SUBPROBLEM_TASKS}.", real_qubits)
    if real_qubits > MAX_QUBITS:
        return SupportDecision(NOT_SUPPORTED, f"lns_qaoa: gerçek alt-problem {real_qubits} qubit > {MAX_QUBITS}.", real_qubits)
    if real_tasks != subproblem_tasks or real_qubits != subproblem_qubits:
        return SupportDecision(
            NOT_SUPPORTED,
            f"lns_qaoa: verilen (görev={subproblem_tasks}, qubit={subproblem_qubits}) gerçek (görev={real_tasks}, qubit={real_qubits}) ile uyuşmuyor.",
            real_qubits)
    return SupportDecision(
        SUPPORTED, f"lns_qaoa: ≤{MAX_SUBPROBLEM_TASKS} görev, {subproblem_qubits} ≤ {MAX_QUBITS} qubit, {shots} ≤ {MAX_SHOTS} shot; gerçek alt-problemle doğrulandı (çalıştırılmadı).",
        real_qubits)


# Destek tablosu (belge/test için; kararların kaynağı yukarıdaki fonksiyondur).
SUPPORT_TABLE: Tuple[Tuple[str, str, str], ...] = (
    (SOLVER_QUANTUM_LOCAL, "kaynak atama, toplam uygun seçenek ≤ 16", SUPPORTED),
    (SOLVER_QUANTUM_LOCAL, "kaynak atama, toplam uygun seçenek > 16", NOT_SUPPORTED),
    (SOLVER_LNS, "kaynak atama, n > 4 (k=4)", SUPPORTED),
    (SOLVER_LNS, "kaynak atama, n ≤ 4 (örn. n=4/k=4)", NOT_APPLICABLE),
    (SOLVER_LNS_QAOA, "n > 4; alt-problem ≤4 görev, ≤16 qubit, ≤1024 shot, adaptif değil", SUPPORTED),
    (SOLVER_LNS_QAOA, "alt-problem >4 görev / >16 qubit / >1024 shot / adaptif", NOT_SUPPORTED),
    (SOLVER_LNS_QAOA, "n ≤ 4", NOT_APPLICABLE),
    ("quantum_local / adaptive_lns / lns_qaoa", "çizelgeleme (parallel_machine_scheduling)", NOT_SUPPORTED),
)
