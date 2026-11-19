"""
QIT P6/S5/S3-b — CP-SAT ve Adaptive LNS (Matched) Saf Eşleşmiş Çift Analiz Modülü.

Bu modül tamamen saf (pure) ve çevrimdışıdır:
- Girdi: Önceden oluşturulmuş Python sözlüğü (dict/Mapping) veya bellek içi JSON dizesi.
- Çıktı: Yalnız JSON-serileştirilebilir Python veri yapısı (dict).
- Yan etki YOKTUR: Dosya okuma/yazma, ağ çağrısı, subprocess, çözücü import/çalıştırma,
  CLI veya HTTP API uç noktası içermez.

Bilimsel ve Kanıt Kuralları (Issue #222):
1. Eşleştirme Anahtarı ve Örnek Metaverisi Tutarlılığı: Yalnızca aynı
   (problem_id, instance_sha256, solver_seed) üçlüsü üzerinden CP-SAT ve Adaptive LNS
   (Matched) sonuçları eşleştirilir. Eşleştirilen iki kayıt ve varsa
   metadata.instances[problem_id] arasında n_tasks, difficulty_profile ve instance_seed
   alanları kesin olarak karşılaştırılır; uyuşmazlık INSTANCE_METADATA_MISMATCH ile
   FAIL sayılır ve hiçbir katmana yanlış atama yapılmaz.
2. Fail-Closed Kapsam ve Hata Raporlama: Eksik kayıt, çift (duplicate) kayıt, SHA-256
   uyuşmazlığı, örnek metaverisi uyuşmazlığı (INSTANCE_METADATA_MISMATCH), geçersiz/sonlu
   olmayan amaç veya süre değeri, VALID dışı doğrulama, FAILED_RESULT/NOT_RUN,
   anti-elevation ihlali ve optimalite çelişkisi sessizce atılmaz; ayrı sayaç ve kayıtlarla
   raporlanır.
3. Minimizasyon CRA Sözleşmesi:
   - cost_delta = lns_cost - cpsat_cost (pozitif değer CP-SAT lehine daha düşük maliyet).
   - Göreli maliyet farkı yalnız cpsat_cost > 0 iken hesaplanır; sıfır/negatif referansta
     tanımsız (None) bırakılır.
4. Optimum İspatı Ayrımı:
   - CP-SAT FEASIBLE_RESULT (proof_status == "NONE") asla optimalite referansı veya
     optimum gap tabanı olarak sunulmaz.
   - CP-SAT PROVEN_OPTIMAL_RESULT dahi yalnızca o tekil örnek kapsamındadır (INSTANCE_ONLY).
5. Kanıt Kökeni (Evidence Provenance) ve Betimleyici Özet Sınırı:
   - is_mock=True, SYNTHETIC_MOCK_EVIDENCE ve INJECTED_HTTP_POST_MOCK kaynakları her yerde
     SYNTHETIC_ONLY olarak etiketlenir.
   - Sahte kanıt yükseltme girişimleri fail-closed tespit edilir ve SYNTHETIC_ONLY'ye
     düşürülür.
   - evidence_origin=REAL_NETWORK_EVIDENCE sınıflandırması yalnızca girdi metaverisi ve
     kayıtlarındaki beyanlara (is_mock=False, evidence_provenance=REAL_UVICORN_HTTP,
     evidence_class=REAL_NETWORK_EVIDENCE, status=COMPLETED) dayanır; DECLARED_UNVERIFIED
     niteliğindedir ve bağımsız dış doğrulama değildir.
   - Bu modül salt betimleyici özet üretir: istatistiksel anlamlılık, güven aralığı,
     kuantum avantajı, kanıtlanmış hızlanma, genel optimumluk veya kesin performans
     üstünlüğü çıkarımı hiçbir koşulda (tek çift veya 54 çift gerçek metaveri beyanında
     dahi) izinli kılınmaz.
"""

from __future__ import annotations

import json
import math
from statistics import median
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple, Union

# Kanonik çözücü kimlikleri (qit_solver/constants.py ile birebir; çözücü importu yok)
CP_SAT_SOLVER_ID = "cp_sat"
ADAPTIVE_LNS_MATCHED_SOLVER_ID = "adaptive_lns_matched"

# Kanonik sonuç kalite sınıfları (scripts/run_p6_s5_cpsat_lns_108.py ile birebir)
RESULT_CLASS_PROVEN_OPTIMAL = "PROVEN_OPTIMAL_RESULT"
RESULT_CLASS_FEASIBLE = "FEASIBLE_RESULT"
RESULT_CLASS_FAILED = "FAILED_RESULT"
RESULT_CLASS_NOT_RUN = "NOT_RUN"

# Kanonik kanıt sınıfı sabitleri (scripts/run_p6_s5_cpsat_lns_108.py ile birebir)
SYNTHETIC_MOCK_EVIDENCE_CLASS = "SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE"
REAL_NETWORK_EVIDENCE_CLASS = "REAL_NETWORK_EVIDENCE"
REAL_NETWORK_FAILURE_CLASS = "REAL_NETWORK_FAILURE"

# Kanıt kökeni sınıflandırması (Issue #222)
EVIDENCE_ORIGIN_SYNTHETIC_ONLY = "SYNTHETIC_ONLY"
EVIDENCE_ORIGIN_REAL_NETWORK = "REAL_NETWORK_EVIDENCE"
EVIDENCE_ORIGIN_REAL_NETWORK_FAILED = "REAL_NETWORK_INCOMPLETE_OR_FAILED"
EVIDENCE_ORIGIN_UNKNOWN = "UNKNOWN_UNVERIFIED_PROVENANCE"
PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED = "DECLARED_UNVERIFIED"

OBJECTIVE_SENSE_MINIMIZE = "MINIMIZE"
ANALYSIS_VERSION = "p6_s5_s3b_matched_pair_v1"

# Donmuş altın problem SHA-256 referansı (cra_n20_balanced_inst101)
GOLDEN_CRA_N20_BALANCED_INST101_SHA256 = (
    "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
)

_OPTIMALITY_TOLERANCE = 1e-9


def _is_finite_number(value: Any) -> bool:
    """Değerin bool olmayan sonlu bir int/float sayısal değer olduğunu doğrular."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_valid_wall_seconds(value: Any) -> bool:
    """Çözücü duvar saati süresinin bool olmayan, sonlu ve negatif olmayan sayı olduğunu doğrular."""
    return _is_finite_number(value) and value >= 0


def _is_valid_int_not_bool(value: Any) -> bool:
    """Değerin bool olmayan bir tamsayı olduğunu doğrular."""
    return isinstance(value, int) and not isinstance(value, bool)


def _classify_solver_outcome(
    solver_id: Any,
    solver_status: Any,
    proof_status: Any,
) -> Tuple[bool, str, Optional[str]]:
    """
    Çözücü, solver_status ve proof_status üçlüsünü fail-closed olarak sınıflandırır.
    scripts/run_p6_s5_cpsat_lns_108.py sözleşmesiyle birebir uyumludur.
    """
    solver_str = str(solver_id)
    if "lns" in solver_str.lower() or solver_id == ADAPTIVE_LNS_MATCHED_SOLVER_ID:
        if proof_status == "PROVEN_OPTIMAL":
            return False, RESULT_CLASS_FAILED, "ANTI_ELEVATION_VIOLATION"
        if solver_status == "FEASIBLE" and proof_status == "NONE":
            return True, RESULT_CLASS_FEASIBLE, None
        if proof_status != "NONE":
            return False, RESULT_CLASS_FAILED, "INVALID_PROOF_STATUS"
        return False, RESULT_CLASS_FAILED, f"INVALID_STATUS_{solver_status}"

    if solver_id == CP_SAT_SOLVER_ID:
        if solver_status == "OPTIMAL" and proof_status == "PROVEN_OPTIMAL":
            return True, RESULT_CLASS_PROVEN_OPTIMAL, None
        if solver_status == "FEASIBLE" and proof_status == "NONE":
            return True, RESULT_CLASS_FEASIBLE, None
        if solver_status in ("OPTIMAL", "FEASIBLE"):
            return False, RESULT_CLASS_FAILED, "INVALID_PROOF_STATUS"
        return False, RESULT_CLASS_FAILED, f"INVALID_STATUS_{solver_status}"

    return False, RESULT_CLASS_FAILED, "UNSUPPORTED_SOLVER"


def _has_synthetic_text_marker(value: Any) -> bool:
    """Metin alanında sentetik/mock kanıt belirteci olup olmadığını denetler."""
    if not isinstance(value, str):
        return False
    upper = value.upper()
    return (
        "SYNTHETIC" in upper
        or "MOCK" in upper
        or "INJECTED_HTTP_POST" in upper
    )


def _assess_evidence_provenance(
    metadata: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """
    Metaveri ve kayıtlardaki kanıt kökenini fail-closed olarak sınıflandırır.
    is_mock=True, SYNTHETIC_MOCK_EVIDENCE ve INJECTED_HTTP_POST_MOCK her durumda
    SYNTHETIC_ONLY olarak etiketlenir; sahte kanıt yükseltme girişimleri raporlanır.
    """
    raw_is_mock = metadata.get("is_mock")
    raw_provenance = metadata.get("evidence_provenance")
    raw_meta_ev_class = metadata.get("evidence_class")
    raw_meta_status = metadata.get("status")

    violations: List[str] = []

    meta_has_synthetic = (
        raw_is_mock is True
        or raw_provenance in ("SYNTHETIC_MOCK", "INJECTED_HTTP_POST_MOCK")
        or _has_synthetic_text_marker(raw_provenance)
        or _has_synthetic_text_marker(raw_meta_ev_class)
        or _has_synthetic_text_marker(raw_meta_status)
    )

    records_have_synthetic = False
    records_claim_real = False
    for rec in records:
        rec_ev = rec.get("evidence_class")
        if rec_ev == REAL_NETWORK_EVIDENCE_CLASS:
            records_claim_real = True
        if (
            _has_synthetic_text_marker(rec_ev)
            or _has_synthetic_text_marker(rec.get("primary_measurement_client"))
            or _has_synthetic_text_marker(rec.get("http_latency_source"))
            or _has_synthetic_text_marker(rec.get("solver_time_source"))
            or _has_synthetic_text_marker(rec.get("memory_source"))
            or _is_finite_number(rec.get("testclient_latency_ms"))
        ):
            records_have_synthetic = True

    any_synthetic = meta_has_synthetic or records_have_synthetic

    # Sahte kanıt yükseltme (fake-evidence-elevation) denetimleri
    if raw_is_mock is True:
        if raw_meta_ev_class == REAL_NETWORK_EVIDENCE_CLASS:
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: is_mock=True iken metadata.evidence_class REAL_NETWORK_EVIDENCE olamaz."
            )
        if raw_meta_status == "COMPLETED":
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: is_mock=True iken metadata.status COMPLETED olamaz."
            )
        if records_claim_real:
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: is_mock=True iken kayıtlarda REAL_NETWORK_EVIDENCE bulunamaz."
            )

    if raw_provenance == "INJECTED_HTTP_POST_MOCK":
        if raw_is_mock is not True:
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: INJECTED_HTTP_POST_MOCK kaynağı is_mock=False olarak etiketlenemez."
            )
        if raw_meta_ev_class == REAL_NETWORK_EVIDENCE_CLASS:
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: INJECTED_HTTP_POST_MOCK kaynağı REAL_NETWORK_EVIDENCE olamaz."
            )
        if raw_meta_status == "COMPLETED":
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: INJECTED_HTTP_POST_MOCK kaynağı COMPLETED olamaz."
            )
        if records_claim_real:
            violations.append(
                "FAKE_EVIDENCE_ELEVATION: INJECTED_HTTP_POST_MOCK kayıtları REAL_NETWORK_EVIDENCE taşıyamaz."
            )

    if raw_is_mock is False and any_synthetic:
        violations.append(
            "FAKE_EVIDENCE_ELEVATION: is_mock=False belirtilmesine rağmen sentetik/mock kanıt belirteçleri tespit edildi."
        )

    if not isinstance(raw_is_mock, bool) and (
        raw_meta_ev_class == REAL_NETWORK_EVIDENCE_CLASS or records_claim_real
    ):
        violations.append(
            "FAKE_EVIDENCE_ELEVATION: is_mock alanı geçerli bool olmadan REAL_NETWORK_EVIDENCE iddia edilemez."
        )

    fake_elevation_detected = len(violations) > 0

    if any_synthetic or fake_elevation_detected:
        evidence_origin = EVIDENCE_ORIGIN_SYNTHETIC_ONLY
    elif raw_is_mock is False and raw_provenance == "REAL_UVICORN_HTTP":
        if raw_meta_ev_class == REAL_NETWORK_EVIDENCE_CLASS and raw_meta_status == "COMPLETED":
            evidence_origin = EVIDENCE_ORIGIN_REAL_NETWORK
        else:
            evidence_origin = EVIDENCE_ORIGIN_REAL_NETWORK_FAILED
    else:
        evidence_origin = EVIDENCE_ORIGIN_UNKNOWN

    declared_real_network_metadata = (
        evidence_origin == EVIDENCE_ORIGIN_REAL_NETWORK and not fake_elevation_detected
    )

    return {
        "evidence_origin": evidence_origin,
        "evidence_origin_verification_status": PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED,
        "independent_external_verification": False,
        "raw_is_mock": raw_is_mock if isinstance(raw_is_mock, bool) else None,
        "raw_evidence_provenance": raw_provenance if isinstance(raw_provenance, str) else None,
        "raw_evidence_class": raw_meta_ev_class if isinstance(raw_meta_ev_class, str) else None,
        "raw_metadata_status": raw_meta_status if isinstance(raw_meta_status, str) else None,
        "fake_evidence_elevation_detected": fake_elevation_detected,
        "provenance_violations": violations,
        "declared_real_network_metadata_present": declared_real_network_metadata,
        "real_network_evidence_present": False,
        "provenance_verification_note": (
            "evidence_origin=REAL_NETWORK_EVIDENCE sınıflandırması yalnızca girdi "
            "metaverisi ve kayıtlarındaki beyanlara (is_mock=False, "
            "evidence_provenance=REAL_UVICORN_HTTP, evidence_class=REAL_NETWORK_EVIDENCE, "
            "status=COMPLETED) dayanır; DECLARED_UNVERIFIED niteliğindedir ve "
            "bağımsız dış doğrulama değildir."
        ),
    }


def _validate_single_record(
    record: Mapping[str, Any],
    metadata_instances: Mapping[str, Any],
) -> Tuple[bool, List[str], Optional[str]]:
    """Tek bir çözücü kaydının sayısal, doğrulama, SHA ve kanıt geçerliliğini denetler."""
    reasons: List[str] = []

    solver_id = record.get("solver")
    if solver_id not in (CP_SAT_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
        reasons.append("UNSUPPORTED_SOLVER")

    problem_id = record.get("problem_id")
    instance_sha = record.get("instance_sha256")
    solver_seed = record.get("solver_seed")

    if not isinstance(problem_id, str) or not problem_id.strip():
        reasons.append("MALFORMED_RECORD")
    if not isinstance(instance_sha, str) or not instance_sha.strip():
        reasons.append("MALFORMED_RECORD")
    if not _is_valid_int_not_bool(solver_seed):
        reasons.append("MALFORMED_RECORD")

    # Metadata instances SHA çapraz doğrulaması
    if isinstance(problem_id, str) and problem_id in metadata_instances:
        inst_meta = metadata_instances[problem_id]
        if isinstance(inst_meta, Mapping):
            expected_sha = inst_meta.get("sha256")
            if isinstance(expected_sha, str) and instance_sha != expected_sha:
                reasons.append("SHA_MISMATCH")

    # Anti-elevation denetimi (Adaptive LNS asla PROVEN_OPTIMAL olamaz)
    if (
        isinstance(solver_id, str)
        and ("lns" in solver_id.lower() or solver_id == ADAPTIVE_LNS_MATCHED_SOLVER_ID)
        and (
            record.get("proof_status") == "PROVEN_OPTIMAL"
            or record.get("result_class") == RESULT_CLASS_PROVEN_OPTIMAL
        )
    ):
        reasons.append("ANTI_ELEVATION_VIOLATION")

    # FAILED_RESULT / NOT_RUN ayrımı
    raw_result_class = record.get("result_class")
    if raw_result_class in (RESULT_CLASS_FAILED, RESULT_CLASS_NOT_RUN):
        reasons.append("FAILED_OR_NOT_RUN_RESULT_CLASS")

    # Doğrulama ve yürütme durumu
    if record.get("validation_status") != "VALID":
        reasons.append("NON_VALID_VALIDATION_STATUS")

    if (
        record.get("status_code") != 200
        or record.get("is_feasible") is not True
        or record.get("timed_out") is True
    ):
        reasons.append("NON_FEASIBLE_OR_HTTP_ERROR")

    # Sayısal geçerlilik (NaN / Inf / bool / negatif süre reddi)
    if not _is_finite_number(record.get("cost")):
        reasons.append("INVALID_COST")
    if not _is_valid_wall_seconds(record.get("solver_wall_seconds")):
        reasons.append("INVALID_WALL_SECONDS")

    # Çözücü / durum / kanıt sınıflandırması
    combo_ok, expected_result_class, combo_err = _classify_solver_outcome(
        solver_id,
        record.get("solver_status"),
        record.get("proof_status"),
    )
    if not combo_ok:
        if combo_err == "ANTI_ELEVATION_VIOLATION":
            reasons.append("ANTI_ELEVATION_VIOLATION")
        elif combo_err == "UNSUPPORTED_SOLVER":
            reasons.append("UNSUPPORTED_SOLVER")
        else:
            reasons.append("INVALID_PROOF_OR_STATUS")
    elif "result_class" in record and raw_result_class != expected_result_class:
        reasons.append("RESULT_CLASS_MISMATCH")

    deduped = list(dict.fromkeys(reasons))
    return len(deduped) == 0, deduped, (expected_result_class if combo_ok else None)


def _descriptive_summary(values: Sequence[float]) -> Optional[Dict[str, Any]]:
    """Yalnız betimleyici özet (count, min, median, max) üretir; çıkarımsal istatistik üretmez."""
    if not values:
        return None
    return {
        "count": len(values),
        "min": round(float(min(values)), 6),
        "median": round(float(median(values)), 6),
        "max": round(float(max(values)), 6),
    }


def _validate_and_extract_stratum_fields(
    problem_id: Optional[str],
    records_hint: Sequence[Mapping[str, Any]],
    metadata_instances: Mapping[str, Any],
) -> Tuple[Optional[int], Optional[str], Optional[int], bool, Dict[str, Any]]:
    """
    Ölçek (n_tasks), zorluk profili (difficulty_profile) ve problem tohumu (instance_seed)
    alanlarını verilen kayıtlar ve metadata.instances[problem_id] (varsa) arasında kesin
    olarak karşılaştırır.

    Herhangi bir uyuşmazlık veya geçersiz alan türü tespit edilirse mismatch=True döner
    ve katman alanları (None, None, None) bırakılır; hiçbir katmana yanlış atama yapılmaz.
    """
    observed_n_tasks: Set[int] = set()
    observed_profiles: Set[str] = set()
    observed_inst_seeds: Set[int] = set()

    missing_n_tasks_in_record = False
    missing_profile_in_record = False
    missing_inst_seed_in_record = False

    invalid_fields: List[str] = []

    for rec in records_hint:
        raw_n = rec.get("n_tasks")
        if raw_n is None:
            missing_n_tasks_in_record = True
        elif _is_valid_int_not_bool(raw_n):
            observed_n_tasks.add(raw_n)
        else:
            invalid_fields.append("n_tasks")

        raw_prof = rec.get("difficulty_profile")
        if raw_prof is None:
            missing_profile_in_record = True
        elif isinstance(raw_prof, str) and raw_prof.strip():
            observed_profiles.add(raw_prof)
        else:
            invalid_fields.append("difficulty_profile")

        raw_seed = rec.get("instance_seed")
        if raw_seed is None:
            missing_inst_seed_in_record = True
        elif _is_valid_int_not_bool(raw_seed):
            observed_inst_seeds.add(raw_seed)
        else:
            invalid_fields.append("instance_seed")

    if isinstance(problem_id, str) and problem_id in metadata_instances:
        inst_meta = metadata_instances[problem_id]
        if isinstance(inst_meta, Mapping):
            if "n_tasks" in inst_meta and inst_meta["n_tasks"] is not None:
                if _is_valid_int_not_bool(inst_meta["n_tasks"]):
                    observed_n_tasks.add(inst_meta["n_tasks"])
                else:
                    invalid_fields.append("metadata.n_tasks")

            for prof_key in ("profile", "difficulty_profile"):
                if prof_key in inst_meta and inst_meta[prof_key] is not None:
                    val = inst_meta[prof_key]
                    if isinstance(val, str) and val.strip():
                        observed_profiles.add(val)
                    else:
                        invalid_fields.append(f"metadata.{prof_key}")

            if "instance_seed" in inst_meta and inst_meta["instance_seed"] is not None:
                if _is_valid_int_not_bool(inst_meta["instance_seed"]):
                    observed_inst_seeds.add(inst_meta["instance_seed"])
                else:
                    invalid_fields.append("metadata.instance_seed")

    mismatched_fields: List[str] = []
    if len(observed_n_tasks) > 1 or (
        len(records_hint) >= 2 and observed_n_tasks and missing_n_tasks_in_record
    ):
        mismatched_fields.append("n_tasks")
    if len(observed_profiles) > 1 or (
        len(records_hint) >= 2 and observed_profiles and missing_profile_in_record
    ):
        mismatched_fields.append("difficulty_profile")
    if len(observed_inst_seeds) > 1 or (
        len(records_hint) >= 2 and observed_inst_seeds and missing_inst_seed_in_record
    ):
        mismatched_fields.append("instance_seed")

    has_mismatch = bool(mismatched_fields or invalid_fields)
    if has_mismatch:
        details: Dict[str, Any] = {
            "mismatched_fields": sorted(set(mismatched_fields)),
            "invalid_fields": sorted(set(invalid_fields)),
            "observed_n_tasks": sorted(observed_n_tasks),
            "observed_difficulty_profiles": sorted(observed_profiles),
            "observed_instance_seeds": sorted(observed_inst_seeds),
        }
        return None, None, None, True, details

    n_tasks = next(iter(observed_n_tasks)) if observed_n_tasks else None
    profile = next(iter(observed_profiles)) if observed_profiles else None
    inst_seed = next(iter(observed_inst_seeds)) if observed_inst_seeds else None
    return n_tasks, profile, inst_seed, False, {}


def analyze_matched_pairs(
    benchmark_payload: Union[Mapping[str, Any], str],
) -> Dict[str, Any]:
    """
    CP-SAT ve Adaptive LNS (Matched) sonuçlarını (problem_id, instance_sha256, solver_seed)
    anahtarıyla eşleştirip saf çevrimdışı analiz özeti döndürür.

    Args:
        benchmark_payload: Önceden bellekte bulunan benchmark sözlüğü veya JSON dizesi.

    Returns:
        JSON-serileştirilebilir analiz özeti sözlüğü (dosya, ağ, subprocess veya çözücü çağrısı yok).
    """
    if isinstance(benchmark_payload, str):
        parsed = json.loads(benchmark_payload)
        if not isinstance(parsed, Mapping):
            raise ValueError("JSON girdisi üst düzey bir nesne (dict) olmalıdır.")
        payload: Mapping[str, Any] = parsed
    elif isinstance(benchmark_payload, Mapping):
        payload = benchmark_payload
    else:
        raise TypeError("benchmark_payload bir dict/Mapping veya JSON str olmalıdır.")

    raw_metadata = payload.get("metadata")
    metadata: Mapping[str, Any] = raw_metadata if isinstance(raw_metadata, Mapping) else {}

    raw_instances = metadata.get("instances")
    metadata_instances: Mapping[str, Any] = (
        raw_instances if isinstance(raw_instances, Mapping) else {}
    )

    raw_records = payload.get("records")
    if not isinstance(raw_records, list):
        raise ValueError("Girdi 'records' alanı bir liste olmalıdır.")

    mapping_records: List[Mapping[str, Any]] = []
    malformed_record_count = 0
    failure_reason_counts: Dict[str, int] = {}

    def _inc_reason(reason: str) -> None:
        failure_reason_counts[reason] = failure_reason_counts.get(reason, 0) + 1

    for rec in raw_records:
        if isinstance(rec, Mapping):
            mapping_records.append(rec)
        else:
            malformed_record_count += 1
            _inc_reason("MALFORMED_RECORD")

    provenance = _assess_evidence_provenance(metadata, mapping_records)
    evidence_origin = provenance["evidence_origin"]

    # Aynı problem_id için kayıtlar arası SHA uyuşmazlığı tespiti
    shas_by_problem_id: Dict[str, Set[str]] = {}
    for rec in mapping_records:
        pid = rec.get("problem_id")
        sha = rec.get("instance_sha256")
        if isinstance(pid, str) and pid.strip() and isinstance(sha, str) and sha.strip():
            shas_by_problem_id.setdefault(pid, set()).add(sha)

    # (problem_id, instance_sha256, solver_seed) kovaları
    PairKey = Tuple[str, str, int]
    buckets: Dict[PairKey, Dict[str, List[Mapping[str, Any]]]] = {}
    excluded_or_failed_pairs: List[Dict[str, Any]] = []
    stratum_record_counts: Dict[Tuple[Optional[int], Optional[str]], int] = {}

    for idx, rec in enumerate(mapping_records):
        pid = rec.get("problem_id")
        sha = rec.get("instance_sha256")
        s_seed = rec.get("solver_seed")
        solver_id = rec.get("solver")

        if (
            not isinstance(pid, str)
            or not pid.strip()
            or not isinstance(sha, str)
            or not sha.strip()
            or not _is_valid_int_not_bool(s_seed)
        ):
            n_t, prof, _, meta_mismatch, _ = _validate_and_extract_stratum_fields(
                pid if isinstance(pid, str) else None,
                [rec],
                metadata_instances,
            )
            stratum_assigned = not meta_mismatch and (n_t is not None or prof is not None)
            if stratum_assigned:
                stratum_key = (n_t, prof)
                stratum_record_counts[stratum_key] = stratum_record_counts.get(stratum_key, 0) + 1
            malformed_record_count += 1
            _inc_reason("MALFORMED_RECORD")
            excluded_or_failed_pairs.append({
                "problem_id": pid if isinstance(pid, str) else None,
                "instance_sha256": sha if isinstance(sha, str) else None,
                "solver_seed": s_seed if _is_valid_int_not_bool(s_seed) else None,
                "n_tasks": n_t if stratum_assigned else None,
                "difficulty_profile": prof if stratum_assigned else None,
                "stratum_assigned": stratum_assigned,
                "pair_status": "FAILED",
                "reasons": ["MALFORMED_RECORD"],
                "record_index": idx,
                "evidence_origin": evidence_origin,
            })
            continue

        if solver_id not in (CP_SAT_SOLVER_ID, ADAPTIVE_LNS_MATCHED_SOLVER_ID):
            n_t, prof, _, meta_mismatch, _ = _validate_and_extract_stratum_fields(
                pid,
                [rec],
                metadata_instances,
            )
            stratum_assigned = not meta_mismatch and (n_t is not None or prof is not None)
            if stratum_assigned:
                stratum_key = (n_t, prof)
                stratum_record_counts[stratum_key] = stratum_record_counts.get(stratum_key, 0) + 1
            _inc_reason("UNSUPPORTED_SOLVER")
            excluded_or_failed_pairs.append({
                "problem_id": pid,
                "instance_sha256": sha,
                "solver_seed": s_seed,
                "n_tasks": n_t if stratum_assigned else None,
                "difficulty_profile": prof if stratum_assigned else None,
                "stratum_assigned": stratum_assigned,
                "pair_status": "FAILED",
                "reasons": ["UNSUPPORTED_SOLVER"],
                "record_index": idx,
                "evidence_origin": evidence_origin,
            })
            continue

        key: PairKey = (pid, sha, s_seed)
        bucket = buckets.setdefault(
            key,
            {CP_SAT_SOLVER_ID: [], ADAPTIVE_LNS_MATCHED_SOLVER_ID: []},
        )
        bucket[solver_id].append(rec)

    # Metaveriden beklenen çift anahtarları (varsa)
    expected_keys: Set[PairKey] = set()
    raw_solver_seeds = metadata.get("solver_seeds")
    if (
        metadata_instances
        and isinstance(raw_solver_seeds, list)
        and raw_solver_seeds
        and all(_is_valid_int_not_bool(s) for s in raw_solver_seeds)
    ):
        for pid, inst_meta in metadata_instances.items():
            if isinstance(pid, str) and isinstance(inst_meta, Mapping):
                inst_sha = inst_meta.get("sha256")
                if isinstance(inst_sha, str) and inst_sha.strip():
                    for s_seed in raw_solver_seeds:
                        expected_keys.add((pid, inst_sha, s_seed))

    # Eksik beklenen çiftleri (her iki çözücü de kayıtsa yok) açıkça yakala
    all_keys: List[PairKey] = sorted(set(buckets.keys()) | expected_keys)

    matched_pairs: List[Dict[str, Any]] = []
    incomplete_pair_count = 0
    failed_pair_count = 0

    for key in all_keys:
        pid, sha, s_seed = key
        bucket = buckets.get(key)

        if bucket is None:
            # Beklenen çiftin hem CP-SAT hem LNS kaydı tamamen eksik
            n_t, prof, _, meta_mismatch, _ = _validate_and_extract_stratum_fields(
                pid, [], metadata_instances
            )
            stratum_assigned = not meta_mismatch and (n_t is not None or prof is not None)
            reasons = ["MISSING_BOTH_RECORDS"]
            if meta_mismatch:
                reasons.append("INSTANCE_METADATA_MISMATCH")
            for r in reasons:
                _inc_reason(r)
            if meta_mismatch:
                failed_pair_count += 1
                pair_status = "FAILED"
            else:
                incomplete_pair_count += 1
                pair_status = "INCOMPLETE"
            excluded_or_failed_pairs.append({
                "problem_id": pid,
                "instance_sha256": sha,
                "solver_seed": s_seed,
                "n_tasks": n_t if stratum_assigned else None,
                "difficulty_profile": prof if stratum_assigned else None,
                "stratum_assigned": stratum_assigned,
                "pair_status": pair_status,
                "reasons": reasons,
                "evidence_origin": evidence_origin,
            })
            continue

        cpsat_list = bucket[CP_SAT_SOLVER_ID]
        lns_list = bucket[ADAPTIVE_LNS_MATCHED_SOLVER_ID]
        combined_hint = cpsat_list + lns_list
        (
            n_t,
            prof,
            inst_seed,
            meta_mismatch,
            mismatch_details,
        ) = _validate_and_extract_stratum_fields(pid, combined_hint, metadata_instances)

        stratum_assigned = not meta_mismatch
        if stratum_assigned:
            stratum_key = (n_t, prof)
            stratum_record_counts[stratum_key] = (
                stratum_record_counts.get(stratum_key, 0) + len(combined_hint)
            )

        pair_reasons: List[str] = []
        is_missing_side = False

        if meta_mismatch:
            pair_reasons.append("INSTANCE_METADATA_MISMATCH")

        if len(cpsat_list) == 0:
            pair_reasons.append("MISSING_CPSAT_RECORD")
            is_missing_side = True
        elif len(cpsat_list) > 1:
            pair_reasons.append("DUPLICATE_SOLVER_RECORD")

        if len(lns_list) == 0:
            pair_reasons.append("MISSING_LNS_RECORD")
            is_missing_side = True
        elif len(lns_list) > 1:
            pair_reasons.append("DUPLICATE_SOLVER_RECORD")

        if len(shas_by_problem_id.get(pid, set())) > 1:
            pair_reasons.append("SHA_MISMATCH")

        cpsat_valid = False
        cpsat_expected_class: Optional[str] = None
        if len(cpsat_list) == 1:
            cpsat_valid, cpsat_errs, cpsat_expected_class = _validate_single_record(
                cpsat_list[0], metadata_instances
            )
            pair_reasons.extend(cpsat_errs)

        lns_valid = False
        lns_expected_class: Optional[str] = None
        if len(lns_list) == 1:
            lns_valid, lns_errs, lns_expected_class = _validate_single_record(
                lns_list[0], metadata_instances
            )
            pair_reasons.extend(lns_errs)

        deduped_reasons = list(dict.fromkeys(pair_reasons))

        if deduped_reasons or not (cpsat_valid and lns_valid):
            for r in deduped_reasons:
                _inc_reason(r)
            # Yalnızca bir taraf eksik ve mevcut tarafta başka hata yoksa INCOMPLETE; aksi halde FAILED
            only_missing = is_missing_side and all(
                r in ("MISSING_CPSAT_RECORD", "MISSING_LNS_RECORD") for r in deduped_reasons
            )
            pair_status = "INCOMPLETE" if only_missing else "FAILED"
            if pair_status == "INCOMPLETE":
                incomplete_pair_count += 1
            else:
                failed_pair_count += 1
            excluded_entry: Dict[str, Any] = {
                "problem_id": pid,
                "instance_sha256": sha,
                "solver_seed": s_seed,
                "n_tasks": n_t if stratum_assigned else None,
                "difficulty_profile": prof if stratum_assigned else None,
                "instance_seed": inst_seed if stratum_assigned else None,
                "stratum_assigned": stratum_assigned,
                "pair_status": pair_status,
                "reasons": deduped_reasons,
                "evidence_origin": evidence_origin,
            }
            if meta_mismatch:
                excluded_entry["metadata_mismatch_details"] = mismatch_details
            excluded_or_failed_pairs.append(excluded_entry)
            continue

        # Geçerli eşleşmiş çift hesaplaması
        cpsat_rec = cpsat_list[0]
        lns_rec = lns_list[0]
        cpsat_cost = float(cpsat_rec["cost"])
        lns_cost = float(lns_rec["cost"])
        cost_delta = lns_cost - cpsat_cost

        # Optimalite çelişkisi koruması: CP-SAT PROVEN_OPTIMAL iken LNS kesinlikle daha düşük olamaz
        if (
            cpsat_expected_class == RESULT_CLASS_PROVEN_OPTIMAL
            and lns_cost < cpsat_cost - _OPTIMALITY_TOLERANCE
        ):
            _inc_reason("OPTIMALITY_CONTRADICTION")
            failed_pair_count += 1
            excluded_or_failed_pairs.append({
                "problem_id": pid,
                "instance_sha256": sha,
                "solver_seed": s_seed,
                "n_tasks": n_t,
                "difficulty_profile": prof,
                "pair_status": "FAILED",
                "reasons": ["OPTIMALITY_CONTRADICTION"],
                "cpsat_cost": cpsat_cost,
                "lns_cost": lns_cost,
                "evidence_origin": evidence_origin,
            })
            continue

        # Sıfır / işaret kontrollü açıklayıcı göreli maliyet farkı
        if cpsat_cost > 0.0:
            relative_cost_diff: Optional[float] = round(cost_delta / cpsat_cost, 6)
            relative_cost_diff_pct: Optional[float] = round((cost_delta / cpsat_cost) * 100.0, 4)
            relative_cost_diff_status = "DEFINED"
        elif cpsat_cost == 0.0:
            relative_cost_diff = None
            relative_cost_diff_pct = None
            relative_cost_diff_status = "UNDEFINED_ZERO_REFERENCE"
        else:
            relative_cost_diff = None
            relative_cost_diff_pct = None
            relative_cost_diff_status = "UNDEFINED_NEGATIVE_REFERENCE"

        cpsat_wall = float(cpsat_rec["solver_wall_seconds"])
        lns_wall = float(lns_rec["solver_wall_seconds"])
        wall_delta = lns_wall - cpsat_wall

        if cost_delta > _OPTIMALITY_TOLERANCE:
            lower_cost_solver = CP_SAT_SOLVER_ID
        elif cost_delta < -_OPTIMALITY_TOLERANCE:
            lower_cost_solver = ADAPTIVE_LNS_MATCHED_SOLVER_ID
        else:
            lower_cost_solver = "TIE"

        # Optimum ispatı ayrımı (FEASIBLE asla optimum referansı veya optimum gap değildir)
        if cpsat_expected_class == RESULT_CLASS_PROVEN_OPTIMAL:
            is_opt_ref = True
            opt_ref_status = "INSTANCE_PROVEN_OPTIMAL_REFERENCE"
            proof_scope = "INSTANCE_ONLY"
            opt_gap: Optional[float] = round(cost_delta, 6)
            opt_gap_pct: Optional[float] = relative_cost_diff_pct
            opt_gap_status = (
                "DEFINED_FOR_INSTANCE_ONLY"
                if cpsat_cost > 0.0
                else f"ABSOLUTE_ONLY_{relative_cost_diff_status}"
            )
        else:
            is_opt_ref = False
            opt_ref_status = "UNPROVEN_FEASIBLE_COMPARISON_ONLY"
            proof_scope = "NONE"
            opt_gap = None
            opt_gap_pct = None
            opt_gap_status = "NOT_APPLICABLE_CPSAT_NOT_PROVEN_OPTIMAL"

        matched_pairs.append({
            "problem_id": pid,
            "instance_sha256": sha,
            "solver_seed": s_seed,
            "instance_seed": inst_seed,
            "n_tasks": n_t,
            "difficulty_profile": prof,
            "objective_sense": OBJECTIVE_SENSE_MINIMIZE,
            "cpsat_cost": cpsat_cost,
            "lns_cost": lns_cost,
            "cost_delta": round(cost_delta, 6),
            "lower_cost_solver": lower_cost_solver,
            "relative_cost_diff": relative_cost_diff,
            "relative_cost_diff_pct": relative_cost_diff_pct,
            "relative_cost_diff_status": relative_cost_diff_status,
            "cpsat_wall_seconds": round(cpsat_wall, 6),
            "lns_wall_seconds": round(lns_wall, 6),
            "wall_seconds_delta": round(wall_delta, 6),
            "cpsat_result_class": cpsat_expected_class,
            "cpsat_proof_status": cpsat_rec.get("proof_status"),
            "lns_result_class": lns_expected_class,
            "lns_proof_status": lns_rec.get("proof_status"),
            "is_optimality_reference": is_opt_ref,
            "optimality_reference_status": opt_ref_status,
            "proof_scope": proof_scope,
            "optimality_gap_to_cpsat": opt_gap,
            "optimality_gap_pct": opt_gap_pct,
            "optimality_gap_status": opt_gap_status,
            "evidence_origin": evidence_origin,
        })

    # Ölçek / zorluk profili bazında özetler (INSTANCE_METADATA_MISMATCH hiçbir katmana atanmaz)
    stratum_keys: Set[Tuple[Optional[int], Optional[str]]] = set(stratum_record_counts.keys())
    for p in matched_pairs:
        stratum_keys.add((p["n_tasks"], p["difficulty_profile"]))
    for ex in excluded_or_failed_pairs:
        if ex.get("stratum_assigned", True):
            stratum_keys.add((ex["n_tasks"], ex["difficulty_profile"]))

    def _stratum_sort_key(item: Tuple[Optional[int], Optional[str]]) -> Tuple[int, int, str]:
        n_val, prof_val = item
        return (1 if n_val is None else 0, n_val if n_val is not None else -1, prof_val or "")

    strata_summary: List[Dict[str, Any]] = []
    for n_val, prof_val in sorted(stratum_keys, key=_stratum_sort_key):
        s_valid = [
            p for p in matched_pairs
            if p["n_tasks"] == n_val and p["difficulty_profile"] == prof_val
        ]
        s_excluded = [
            ex for ex in excluded_or_failed_pairs
            if ex.get("stratum_assigned", True)
            and ex["n_tasks"] == n_val
            and ex["difficulty_profile"] == prof_val
        ]
        s_incomplete = sum(1 for ex in s_excluded if ex["pair_status"] == "INCOMPLETE")
        s_failed = sum(1 for ex in s_excluded if ex["pair_status"] == "FAILED")

        s_deltas = [p["cost_delta"] for p in s_valid]
        s_rel_pcts = [
            p["relative_cost_diff_pct"]
            for p in s_valid
            if p["relative_cost_diff_pct"] is not None
        ]
        s_cpsat_walls = [p["cpsat_wall_seconds"] for p in s_valid]
        s_lns_walls = [p["lns_wall_seconds"] for p in s_valid]
        s_wall_deltas = [p["wall_seconds_delta"] for p in s_valid]

        strata_summary.append({
            "n_tasks": n_val,
            "difficulty_profile": prof_val,
            "record_count": stratum_record_counts.get((n_val, prof_val), 0),
            "observed_pair_count": len(s_valid) + s_incomplete + s_failed,
            "valid_pair_count": len(s_valid),
            "incomplete_pair_count": s_incomplete,
            "failed_pair_count": s_failed,
            "cpsat_proven_optimal_pair_count": sum(
                1 for p in s_valid if p["is_optimality_reference"] is True
            ),
            "cpsat_feasible_unproven_pair_count": sum(
                1 for p in s_valid if p["is_optimality_reference"] is False
            ),
            "median_cost_delta": round(float(median(s_deltas)), 6) if s_deltas else None,
            "median_relative_cost_diff_pct": (
                round(float(median(s_rel_pcts)), 4) if s_rel_pcts else None
            ),
            "defined_relative_cost_diff_count": len(s_rel_pcts),
            "cpsat_wall_seconds_summary": _descriptive_summary(s_cpsat_walls),
            "lns_wall_seconds_summary": _descriptive_summary(s_lns_walls),
            "wall_seconds_delta_summary": _descriptive_summary(s_wall_deltas),
            "evidence_origin": evidence_origin,
        })

    all_deltas = [p["cost_delta"] for p in matched_pairs]
    all_rel_pcts = [
        p["relative_cost_diff_pct"]
        for p in matched_pairs
        if p["relative_cost_diff_pct"] is not None
    ]
    all_cpsat_walls = [p["cpsat_wall_seconds"] for p in matched_pairs]
    all_lns_walls = [p["lns_wall_seconds"] for p in matched_pairs]
    all_wall_deltas = [p["wall_seconds_delta"] for p in matched_pairs]

    proven_opt_pairs = sum(1 for p in matched_pairs if p["is_optimality_reference"] is True)
    feasible_unproven_pairs = sum(1 for p in matched_pairs if p["is_optimality_reference"] is False)

    has_any_exclusion = (
        incomplete_pair_count > 0
        or failed_pair_count > 0
        or malformed_record_count > 0
    )

    return {
        "analysis_version": ANALYSIS_VERSION,
        "evidence_origin": evidence_origin,
        "evidence_origin_verification_status": PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED,
        "provenance": provenance,
        "objective_contract": {
            "problem_family": "constrained_resource_allocation",
            "objective_sense": OBJECTIVE_SENSE_MINIMIZE,
            "cost_delta_formula": "lns_cost - cpsat_cost",
            "cost_delta_interpretation": (
                "cost_delta > 0: CP-SAT daha düşük maliyet; "
                "cost_delta < 0: Adaptive LNS daha düşük maliyet; "
                "cost_delta == 0: eşit maliyet"
            ),
            "relative_cost_diff_rule": (
                "Yalnız cpsat_cost > 0 iken (lns_cost - cpsat_cost) / cpsat_cost hesaplanır; "
                "sıfır veya negatif referansta None döner."
            ),
            "wall_seconds_delta_formula": "lns_wall_seconds - cpsat_wall_seconds",
            "optimality_reference_rule": (
                "CP-SAT FEASIBLE_RESULT (proof_status=NONE) asla optimalite referansı veya "
                "optimum gap tabanı değildir. CP-SAT PROVEN_OPTIMAL_RESULT yalnızca ilgili "
                "tekil örnek kapsamındadır (INSTANCE_ONLY)."
            ),
        },
        "coverage": {
            "total_records": len(raw_records),
            "malformed_record_count": malformed_record_count,
            "expected_pair_count": len(expected_keys) if expected_keys else None,
            "observed_pair_key_count": len(all_keys),
            "valid_matched_pair_count": len(matched_pairs),
            "incomplete_pair_count": incomplete_pair_count,
            "failed_pair_count": failed_pair_count,
            "cpsat_proven_optimal_pair_count": proven_opt_pairs,
            "cpsat_feasible_unproven_pair_count": feasible_unproven_pairs,
            "failure_reason_counts": dict(sorted(failure_reason_counts.items())),
        },
        "overall_summary": {
            "valid_matched_pair_count": len(matched_pairs),
            "median_cost_delta": round(float(median(all_deltas)), 6) if all_deltas else None,
            "median_relative_cost_diff_pct": (
                round(float(median(all_rel_pcts)), 4) if all_rel_pcts else None
            ),
            "defined_relative_cost_diff_count": len(all_rel_pcts),
            "cpsat_wall_seconds_summary": _descriptive_summary(all_cpsat_walls),
            "lns_wall_seconds_summary": _descriptive_summary(all_lns_walls),
            "wall_seconds_delta_summary": _descriptive_summary(all_wall_deltas),
            "evidence_origin": evidence_origin,
        },
        "strata_summary": strata_summary,
        "matched_pairs": matched_pairs,
        "excluded_or_failed_pairs": excluded_or_failed_pairs,
        "scientific_claims_guard": {
            "analysis_scope": "DESCRIPTIVE_SUMMARY_ONLY",
            "statistical_significance_claimed": False,
            "confidence_intervals_computed": False,
            "proven_speedup_claimed": False,
            "quantum_advantage_claimed": False,
            "general_optimality_claimed": False,
            "real_performance_inference_allowed": False,
            "definitive_performance_conclusion_allowed": False,
            "performance_superiority_inference_allowed": False,
            "evidence_origin_independent_verification": False,
            "evidence_origin_verification_status": PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED,
            "raw_provenance_observation": {
                "evidence_origin": evidence_origin,
                "declared_real_network_metadata_present": provenance[
                    "declared_real_network_metadata_present"
                ],
                "all_observed_pairs_valid_without_exclusion": (
                    not has_any_exclusion and len(matched_pairs) > 0
                ),
                "verification_status": PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED,
            },
        },
    }
