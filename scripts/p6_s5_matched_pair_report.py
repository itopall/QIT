"""
QIT P6/S5/S3-c — CP-SAT ve Adaptive LNS (Matched) Eşleşmiş Çift Markdown Rapor Modülü.

Bu modül tamamen saf (pure) ve çevrimdışıdır:
- Girdi: Önceden hesaplanmış analiz sözlüğü (analyze_matched_pairs çıktısı, Mapping[str, Any]).
- Çıktı: Yalnız Türkçe, güvenli ve deterministik Markdown metni (str).
- Yan etki YOKTUR: Dosya okuma/yazma, ağ çağrısı, subprocess, çözücü import/çalıştırma,
  CLI veya HTTP API uç noktası içermez.
- Karşılaştırma aritmetiğini yeniden hesaplamaz; mevcut analiz alanlarını fail-closed
  doğrulayarak tablolar halinde sunar.

Bilimsel ve Güvenlik Kuralları (Issue #224):
1. Üstte Büyük ve Açık Uyarı:
   - Sentetik/mock kanıtta: SENTETİK / GERÇEK DENEY DEĞİL.
   - Beyan düzeyindeki gerçek ağ metaverisinde veya belirsiz kökende:
     DECLARED_UNVERIFIED / BAĞIMSIZ DOĞRULANMADI.
   - Sahte gerçek kanıt yükseltme veya tutarsız köken kurcalaması fail-closed reddedilir.
2. Bilimsel İddia Muhafızı (scientific_claims_guard):
   - Üç izin alanının tamamı (real_performance_inference_allowed,
     definitive_performance_conclusion_allowed, performance_superiority_inference_allowed)
     açıkça False değilse veya eksikse fail-closed ValueError fırlatılır.
   - İddia bayraklarından herhangi biri True ise fail-closed ValueError fırlatılır.
3. Optimum İspatı ve Minimizasyon Ayrımı:
   - delta = LNS - CP-SAT; pozitif delta yalnız bu eşleşmiş örnekler için CP-SAT lehine
     daha düşük maliyet demektir.
   - FEASIBLE_RESULT (proof_status=NONE) optimal olduğu kanıtlanmamıştır; optimum referansı değildir.
   - PROVEN_OPTIMAL_RESULT yalnız ilgili tekil örnek (INSTANCE_ONLY) kapsamındadır.
4. Eksik/Null Değer ve Sayısal Güvenlik:
   - Null/boş ölçümler ÖLÇÜLMEDİ / MEVCUT DEĞİL olarak gösterilir; asla 0'a dönüştürülmez.
   - NaN, Inf, bool ve geçersiz negatif sayılar fail-closed ValueError ile reddedilir.
5. Markdown Enjeksiyon ve Veri Sızıntısı Koruması:
   - Tüm serbest metin hücreleri kaçışlı, tek satırlı ve uzunluk sınırlıdır.
   - Kişisel/sistem yolu, ham kanıt içeriği veya 54 satırlık uzun çift listesi yazılmaz.
   - Sabit ve deterministik sıralama korunur.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

REPORT_VERSION = "p6_s5_s3c_matched_pair_report_v1"
NOT_MEASURED_LABEL = "ÖLÇÜLMEDİ / MEVCUT DEĞİL"

EVIDENCE_ORIGIN_SYNTHETIC_ONLY = "SYNTHETIC_ONLY"
EVIDENCE_ORIGIN_REAL_NETWORK = "REAL_NETWORK_EVIDENCE"
EVIDENCE_ORIGIN_REAL_NETWORK_FAILED = "REAL_NETWORK_INCOMPLETE_OR_FAILED"
EVIDENCE_ORIGIN_UNKNOWN = "UNKNOWN_UNVERIFIED_PROVENANCE"
PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED = "DECLARED_UNVERIFIED"

REQUIRED_FALSE_PERMISSION_FIELDS: Tuple[str, ...] = (
    "real_performance_inference_allowed",
    "definitive_performance_conclusion_allowed",
    "performance_superiority_inference_allowed",
)

OPTIONAL_FALSE_CLAIM_FIELDS: Tuple[str, ...] = (
    "statistical_significance_claimed",
    "confidence_intervals_computed",
    "proven_speedup_claimed",
    "quantum_advantage_claimed",
    "general_optimality_claimed",
    "evidence_origin_independent_verification",
)

KNOWN_FAILURE_REASON_DESCRIPTIONS: Mapping[str, str] = {
    "MISSING_CPSAT_RECORD": "CP-SAT kaydı eksik (eşleşen ortak yok)",
    "MISSING_LNS_RECORD": "Adaptive LNS kaydı eksik (eşleşen ortak yok)",
    "MISSING_BOTH_RECORDS": "Beklenen çift için her iki çözücü kaydı da eksik",
    "DUPLICATE_SOLVER_RECORD": "Aynı eşleştirme anahtarı için tekrarlı çözücü kaydı",
    "SHA_MISMATCH": "Problem örneği SHA-256 özeti uyuşmazlığı",
    "INSTANCE_METADATA_MISMATCH": "Örnek metaverisi uyuşmazlığı (katmana atanmadı)",
    "INVALID_COST": "Geçersiz amaç/maliyet değeri (NaN/Inf/bool/boş)",
    "INVALID_WALL_SECONDS": "Geçersiz çözücü süre değeri (NaN/Inf/bool/negatif)",
    "NON_VALID_VALIDATION_STATUS": "Doğrulama durumu VALID değil",
    "NON_FEASIBLE_OR_HTTP_ERROR": "Olursuz sonuç, zaman aşımı veya HTTP 200 dışı durum",
    "FAILED_OR_NOT_RUN_RESULT_CLASS": "FAILED_RESULT veya NOT_RUN sonuç sınıfı",
    "ANTI_ELEVATION_VIOLATION": "Anti-elevation ihlali (sezgisel çözücüde optimum ispatı iddiası)",
    "INVALID_PROOF_OR_STATUS": "Geçersiz çözücü durumu veya kanıt durumu bileşimi",
    "RESULT_CLASS_MISMATCH": "Bildirilen result_class ile durum/kanıt tutarsızlığı",
    "OPTIMALITY_CONTRADICTION": "CP-SAT PROVEN_OPTIMAL maliyetinden daha düşük LNS maliyeti çelişkisi",
    "MALFORMED_RECORD": "Eksik veya bozuk yapılı kayıt",
    "UNSUPPORTED_SOLVER": "Desteklenmeyen çözücü kimliği",
}

_MAX_CELL_LENGTH = 48
_MAX_VERSION_LENGTH = 48
_REASON_CODE_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_MARKDOWN_ESCAPE_MAP: Tuple[Tuple[str, str], ...] = (
    ("\\", "\\\\"),
    ("|", "\\|"),
    ("`", "\\`"),
    ("*", "\\*"),
    ("_", "\\_"),
    ("[", "\\["),
    ("]", "\\]"),
    ("<", "&lt;"),
    (">", "&gt;"),
    ("#", "\\#"),
)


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


def _validate_optional_non_negative_int(value: Any, field_name: str) -> Optional[int]:
    """Null veya bool olmayan negatif-olmayan tamsayı doğrulaması (fail-closed)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(
            f"Geçersiz tamsayı alanı '{field_name}': bool veya tamsayı dışı değer reddedildi."
        )
    if value < 0:
        raise ValueError(
            f"Geçersiz tamsayı alanı '{field_name}': negatif değer ({value}) reddedildi."
        )
    return value


def _validate_optional_finite_number(
    value: Any,
    field_name: str,
    *,
    allow_negative: bool = True,
) -> Optional[float]:
    """Null veya bool olmayan sonlu sayısal değer doğrulaması (fail-closed)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Geçersiz sayısal alan '{field_name}': bool veya sayı dışı değer reddedildi."
        )
    if not math.isfinite(value):
        raise ValueError(
            f"Geçersiz sayısal alan '{field_name}': NaN veya Inf değeri reddedildi."
        )
    if not allow_negative and value < 0:
        raise ValueError(
            f"Geçersiz sayısal alan '{field_name}': negatif değer ({value}) reddedildi."
        )
    return 0.0 if value == 0 else float(value)


def _sanitize_markdown_cell(value: Any, *, max_len: int = _MAX_CELL_LENGTH) -> str:
    """
    Serbest metin değerini Markdown tablo hücresi ve başlık enjeksiyonuna karşı
    tek satırlı, uzunluk sınırlı ve kaçışlı metne dönüştürür.
    """
    if value is None:
        return NOT_MEASURED_LABEL
    if not isinstance(value, str):
        raise ValueError("Metin hücresi için str veya None beklenir.")

    cleaned_chars = [
        " " if ch in ("\r", "\n", "\t") else ch
        for ch in value
        if (ord(ch) >= 32 and ord(ch) != 127) or ch in ("\r", "\n", "\t")
    ]
    normalized = " ".join("".join(cleaned_chars).split())
    if not normalized:
        return NOT_MEASURED_LABEL

    if len(normalized) > max_len:
        normalized = normalized[: max(1, max_len - 3)].rstrip() + "..."

    escaped = normalized
    for src, dst in _MARKDOWN_ESCAPE_MAP:
        escaped = escaped.replace(src, dst)
    return escaped


def _sanitize_code_span(value: Any, *, max_len: int = _MAX_CELL_LENGTH) -> str:
    """
    Backtick kod bloğu (`...`) içinde güvenle kullanılacak tek satırlı, uzunluk
    sınırlı ve tablo/kod-bloğu enjeksiyonuna karşı temizlenmiş metin döndürür.
    """
    if value is None:
        return NOT_MEASURED_LABEL
    if not isinstance(value, str):
        raise ValueError("Kod hücresi için str veya None beklenir.")

    cleaned_chars = [
        " " if ch in ("\r", "\n", "\t") else ch
        for ch in value
        if (ord(ch) >= 32 and ord(ch) != 127) or ch in ("\r", "\n", "\t")
    ]
    normalized = " ".join("".join(cleaned_chars).split())
    if not normalized:
        return NOT_MEASURED_LABEL

    if len(normalized) > max_len:
        normalized = normalized[: max(1, max_len - 3)].rstrip() + "..."

    return normalized.replace("`", "'").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def _sanitize_reason_code(raw_code: Any) -> str:
    """
    Gerekçe kodunu güvenli biçimde doğrular; dosya yolu veya ham kanıt sızıntısını
    önlemek için yalnızca güvenli tanımlayıcı kodlarını kabul eder.
    """
    if not isinstance(raw_code, str):
        return "TANIMSIZ_GEREKCE_KODU"
    stripped = raw_code.strip()
    if stripped in KNOWN_FAILURE_REASON_DESCRIPTIONS:
        return stripped
    if _REASON_CODE_PATTERN.match(stripped):
        return _sanitize_code_span(stripped, max_len=_MAX_CELL_LENGTH)
    return "TANIMSIZ_GEREKCE_KODU"


def _format_int_cell(value: Optional[int]) -> str:
    if value is None:
        return NOT_MEASURED_LABEL
    return str(value)


def _format_float_cell(value: Optional[float], *, decimals: int = 4, suffix: str = "") -> str:
    if value is None:
        return NOT_MEASURED_LABEL
    normalized = 0.0 if value == 0 else value
    return f"{normalized:.{decimals}f}{suffix}"


def _validate_scientific_claims_guard(analysis: Mapping[str, Any]) -> None:
    """scientific_claims_guard sözleşmesini fail-closed olarak doğrular."""
    guard = analysis.get("scientific_claims_guard")
    if not isinstance(guard, Mapping):
        raise ValueError(
            "Fail-closed red: 'scientific_claims_guard' alanı eksik veya sözlük değil."
        )

    for key in REQUIRED_FALSE_PERMISSION_FIELDS:
        if key not in guard or guard[key] is not False:
            raise ValueError(
                f"Fail-closed red: 'scientific_claims_guard.{key}' alanı açıkça False olmalıdır."
            )

    for key in OPTIONAL_FALSE_CLAIM_FIELDS:
        if key in guard and guard[key] is not False:
            raise ValueError(
                f"Fail-closed red: 'scientific_claims_guard.{key}' alanı False dışında olamaz."
            )

    scope = guard.get("analysis_scope")
    if scope is not None and scope != "DESCRIPTIVE_SUMMARY_ONLY":
        raise ValueError(
            "Fail-closed red: 'scientific_claims_guard.analysis_scope' "
            "'DESCRIPTIVE_SUMMARY_ONLY' olmalıdır."
        )

    ver_status = guard.get("evidence_origin_verification_status")
    if ver_status is not None and ver_status != PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED:
        raise ValueError(
            "Fail-closed red: 'scientific_claims_guard.evidence_origin_verification_status' "
            "'DECLARED_UNVERIFIED' olmalıdır."
        )


def _validate_and_extract_provenance(analysis: Mapping[str, Any]) -> Dict[str, Any]:
    """
    Kanıt kökeni alanlarını fail-closed doğrular; sahte gerçek kanıt yükseltme
    veya tutarsız köken kurcalamalarını reddeder.
    """
    provenance = analysis.get("provenance")
    if not isinstance(provenance, Mapping):
        raise ValueError("Fail-closed red: 'provenance' alanı eksik veya sözlük değil.")

    top_origin = analysis.get("evidence_origin")
    prov_origin = provenance.get("evidence_origin")
    if not isinstance(prov_origin, str) or not prov_origin.strip():
        raise ValueError("Fail-closed red: 'provenance.evidence_origin' geçerli str olmalıdır.")
    if top_origin is not None:
        if not isinstance(top_origin, str) or top_origin != prov_origin:
            raise ValueError(
                "Fail-closed red: Üst düzey 'evidence_origin' ile 'provenance.evidence_origin' uyuşmuyor."
            )

    # Bağımsız dış doğrulama veya gerçek ağ kanıtı bayrağı asla True olamaz
    if "real_network_evidence_present" in provenance and provenance["real_network_evidence_present"] is not False:
        raise ValueError(
            "Fail-closed red: 'provenance.real_network_evidence_present' True olamaz; "
            "çevrimdışı analiz bağımsız gerçek ağ kanıtı doğrulayamaz."
        )
    if "independent_external_verification" in provenance and provenance["independent_external_verification"] is not False:
        raise ValueError(
            "Fail-closed red: 'provenance.independent_external_verification' True olamaz."
        )

    for status_holder, label in (
        (analysis, "evidence_origin_verification_status"),
        (provenance, "provenance.evidence_origin_verification_status"),
    ):
        st = status_holder.get("evidence_origin_verification_status")
        if st is not None and st != PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED:
            raise ValueError(
                f"Fail-closed red: '{label}' yalnızca 'DECLARED_UNVERIFIED' olabilir."
            )

    fake_elev = provenance.get("fake_evidence_elevation_detected", False)
    if not isinstance(fake_elev, bool):
        raise ValueError(
            "Fail-closed red: 'provenance.fake_evidence_elevation_detected' bool olmalıdır."
        )

    raw_violations = provenance.get("provenance_violations", [])
    if not isinstance(raw_violations, (list, tuple)):
        raise ValueError(
            "Fail-closed red: 'provenance.provenance_violations' liste olmalıdır."
        )
    violation_count = len(raw_violations)

    raw_is_mock = provenance.get("raw_is_mock")
    if raw_is_mock is not None and not isinstance(raw_is_mock, bool):
        raise ValueError("Fail-closed red: 'provenance.raw_is_mock' bool veya None olmalıdır.")

    raw_prov = provenance.get("raw_evidence_provenance")
    raw_ev_class = provenance.get("raw_evidence_class")

    # REAL_NETWORK_EVIDENCE iddia edilirken sentetik/mock çelişkisi varsa fail-closed reddet
    if prov_origin == EVIDENCE_ORIGIN_REAL_NETWORK:
        if (
            fake_elev
            or violation_count > 0
            or raw_is_mock is True
            or _has_synthetic_text_marker(raw_prov)
            or _has_synthetic_text_marker(raw_ev_class)
        ):
            raise ValueError(
                "Fail-closed red: Sentetik/mock belirteci veya ihlal varken "
                "evidence_origin REAL_NETWORK_EVIDENCE olamaz."
            )

    declared_real_meta = provenance.get("declared_real_network_metadata_present", False)
    if not isinstance(declared_real_meta, bool):
        raise ValueError(
            "Fail-closed red: 'provenance.declared_real_network_metadata_present' bool olmalıdır."
        )
    if declared_real_meta and prov_origin != EVIDENCE_ORIGIN_REAL_NETWORK:
        raise ValueError(
            "Fail-closed red: declared_real_network_metadata_present=True ile "
            "evidence_origin tutarsız."
        )

    return {
        "evidence_origin": prov_origin,
        "verification_status": PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED,
        "fake_evidence_elevation_detected": fake_elev or violation_count > 0,
        "violation_count": violation_count,
        "declared_real_network_metadata_present": declared_real_meta,
    }


def _validate_wall_summary(
    summary: Any,
    field_name: str,
    *,
    allow_negative: bool,
) -> Optional[Dict[str, Any]]:
    """Betimleyici süre özeti sözlüğünü (count, min, median, max) fail-closed doğrular."""
    if summary is None:
        return None
    if not isinstance(summary, Mapping):
        raise ValueError(f"Geçersiz süre özeti '{field_name}': sözlük veya None beklenir.")

    count = _validate_optional_non_negative_int(summary.get("count"), f"{field_name}.count")
    min_val = _validate_optional_finite_number(
        summary.get("min"), f"{field_name}.min", allow_negative=allow_negative
    )
    med_val = _validate_optional_finite_number(
        summary.get("median"), f"{field_name}.median", allow_negative=allow_negative
    )
    max_val = _validate_optional_finite_number(
        summary.get("max"), f"{field_name}.max", allow_negative=allow_negative
    )
    return {
        "count": count,
        "min": min_val,
        "median": med_val,
        "max": max_val,
    }


def _extract_failure_reason_counts(
    coverage: Mapping[str, Any],
    excluded_or_failed: Sequence[Mapping[str, Any]],
) -> Dict[str, int]:
    """
    Kapsam sözlüğünden (veya boşsa excluded_or_failed_pairs'tan) güvenli,
    deterministik gerekçe sayımları çıkarır.
    """
    counts: Dict[str, int] = {}
    raw_counts = coverage.get("failure_reason_counts")
    if raw_counts is not None:
        if not isinstance(raw_counts, Mapping):
            raise ValueError("Geçersiz 'coverage.failure_reason_counts': sözlük beklenir.")
        for raw_key, raw_val in raw_counts.items():
            cnt = _validate_optional_non_negative_int(
                raw_val, f"coverage.failure_reason_counts[{raw_key!r}]"
            )
            if cnt is None:
                raise ValueError(
                    f"Geçersiz gerekçe sayacı '{raw_key}': None değeri reddedildi."
                )
            if cnt > 0:
                safe_code = _sanitize_reason_code(raw_key)
                counts[safe_code] = counts.get(safe_code, 0) + cnt
    if not counts and excluded_or_failed:
        for item in excluded_or_failed:
            reasons = item.get("reasons")
            if isinstance(reasons, (list, tuple)):
                for raw_reason in reasons:
                    safe_code = _sanitize_reason_code(raw_reason)
                    counts[safe_code] = counts.get(safe_code, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def _validate_report_consistency(
    *,
    observed_pair_key_count: Optional[int],
    valid_matched_pair_count: Optional[int],
    incomplete_pair_count: Optional[int],
    failed_pair_count: Optional[int],
    proven_opt_count: Optional[int],
    feasible_unproven_count: Optional[int],
    overall_valid_pairs: Optional[int],
    overall_defined_rel_cnt: Optional[int],
    overall_cpsat_wall: Optional[Mapping[str, Any]],
    overall_lns_wall: Optional[Mapping[str, Any]],
    overall_wall_delta: Optional[Mapping[str, Any]],
    matched_pairs_count: Optional[int],
    validated_strata: Sequence[Mapping[str, Any]],
) -> None:
    """
    Rapor kapsam, çözüm kalitesi, genel özet, matched_pairs ve katman sayaçlarının
    çapraz tutarlılığını fail-closed doğrular; boş/eksik (None) alan semantiğini korur.
    """
    # 1. Geçerli eşleşmiş çift sayısı çapraz eşitliği (coverage, overall_summary, matched_pairs)
    if (
        valid_matched_pair_count is not None
        and overall_valid_pairs is not None
        and valid_matched_pair_count != overall_valid_pairs
    ):
        raise ValueError(
            "Fail-closed red: 'coverage.valid_matched_pair_count' ile "
            "'overall_summary.valid_matched_pair_count' uyuşmuyor."
        )

    if matched_pairs_count is not None:
        if valid_matched_pair_count is not None and matched_pairs_count != valid_matched_pair_count:
            raise ValueError(
                "Fail-closed red: 'len(matched_pairs)' ile "
                "'coverage.valid_matched_pair_count' uyuşmuyor."
            )
        if overall_valid_pairs is not None and matched_pairs_count != overall_valid_pairs:
            raise ValueError(
                "Fail-closed red: 'len(matched_pairs)' ile "
                "'overall_summary.valid_matched_pair_count' uyuşmuyor."
            )

    ref_valid: Optional[int] = (
        valid_matched_pair_count
        if valid_matched_pair_count is not None
        else (overall_valid_pairs if overall_valid_pairs is not None else matched_pairs_count)
    )

    # 2. Gözlemlenen çift anahtarı toplamı (valid + incomplete + failed == observed)
    if (
        observed_pair_key_count is not None
        and valid_matched_pair_count is not None
        and incomplete_pair_count is not None
        and failed_pair_count is not None
        and (
            valid_matched_pair_count + incomplete_pair_count + failed_pair_count
            != observed_pair_key_count
        )
    ):
        raise ValueError(
            "Fail-closed red: 'coverage.observed_pair_key_count' değeri geçerli + eksik + "
            "başarısız çift toplamına eşit olmalıdır."
        )

    # 3. Çözüm kalitesi ayrımı toplamı (proven_optimal + feasible_unproven == valid)
    if ref_valid is not None:
        if proven_opt_count is not None and feasible_unproven_count is not None:
            if proven_opt_count + feasible_unproven_count != ref_valid:
                raise ValueError(
                    "Fail-closed red: Kanıtlı optimum + yalnız olurlu çift toplamı "
                    "geçerli eşleşmiş çift sayısına tam eşit olmalıdır."
                )
        else:
            if proven_opt_count is not None and proven_opt_count > ref_valid:
                raise ValueError(
                    "Fail-closed red: 'coverage.cpsat_proven_optimal_pair_count' "
                    "geçerli eşleşmiş çift sayısını aşamaz."
                )
            if feasible_unproven_count is not None and feasible_unproven_count > ref_valid:
                raise ValueError(
                    "Fail-closed red: 'coverage.cpsat_feasible_unproven_pair_count' "
                    "geçerli eşleşmiş çift sayısını aşamaz."
                )

    # 4. Genel özet tanımlı göreli fark ve süre özeti sayaçları
    if (
        overall_defined_rel_cnt is not None
        and ref_valid is not None
        and overall_defined_rel_cnt > ref_valid
    ):
        raise ValueError(
            "Fail-closed red: 'overall_summary.defined_relative_cost_diff_count' "
            "geçerli eşleşmiş çift sayısını aşamaz."
        )

    for wall_summary, label in (
        (overall_cpsat_wall, "overall_summary.cpsat_wall_seconds_summary"),
        (overall_lns_wall, "overall_summary.lns_wall_seconds_summary"),
        (overall_wall_delta, "overall_summary.wall_seconds_delta_summary"),
    ):
        if (
            wall_summary is not None
            and wall_summary.get("count") is not None
            and ref_valid is not None
            and wall_summary["count"] != ref_valid
        ):
            raise ValueError(
                f"Fail-closed red: '{label}.count' geçerli eşleşmiş çift sayısına eşit olmalıdır."
            )

    # 5. Katman içi tutarlılık doğrulamaları
    for idx, st in enumerate(validated_strata):
        s_valid = st["valid_pair_count"]
        s_opt = st["cpsat_proven_optimal_pair_count"]
        s_feas = st["cpsat_feasible_unproven_pair_count"]
        s_def_rel = st["defined_relative_cost_diff_count"]

        if s_valid is not None:
            if s_opt is not None and s_feas is not None:
                if s_opt + s_feas != s_valid:
                    raise ValueError(
                        f"Fail-closed red: 'strata_summary[{idx}]' kanıtlı optimum + yalnız olurlu "
                        "toplamı katman geçerli çift sayısına tam eşit olmalıdır."
                    )
            else:
                if s_opt is not None and s_opt > s_valid:
                    raise ValueError(
                        f"Fail-closed red: 'strata_summary[{idx}].cpsat_proven_optimal_pair_count' "
                        "katman geçerli çift sayısını aşamaz."
                    )
                if s_feas is not None and s_feas > s_valid:
                    raise ValueError(
                        f"Fail-closed red: 'strata_summary[{idx}].cpsat_feasible_unproven_pair_count' "
                        "katman geçerli çift sayısını aşamaz."
                    )
            if s_def_rel is not None and s_def_rel > s_valid:
                raise ValueError(
                    f"Fail-closed red: 'strata_summary[{idx}].defined_relative_cost_diff_count' "
                    "katman geçerli çift sayısını aşamaz."
                )
            for s_wall, w_label in (
                (st["cpsat_wall"], "cpsat_wall_seconds_summary"),
                (st["lns_wall"], "lns_wall_seconds_summary"),
            ):
                if (
                    s_wall is not None
                    and s_wall.get("count") is not None
                    and s_wall["count"] != s_valid
                ):
                    raise ValueError(
                        f"Fail-closed red: 'strata_summary[{idx}].{w_label}.count' "
                        "katman geçerli çift sayısına eşit olmalıdır."
                    )

    # 6. Katman toplamları ile kapsam/genel özet uyumu
    if not validated_strata:
        if ref_valid is not None and ref_valid > 0:
            raise ValueError(
                "Fail-closed red: Geçerli eşleşmiş çift varken 'strata_summary' boş olamaz."
            )
        if proven_opt_count is not None and proven_opt_count > 0:
            raise ValueError(
                "Fail-closed red: Kanıtlı optimum çift varken 'strata_summary' boş olamaz."
            )
        if feasible_unproven_count is not None and feasible_unproven_count > 0:
            raise ValueError(
                "Fail-closed red: Yalnız olurlu çift varken 'strata_summary' boş olamaz."
            )
        return

    valid_vals = [st["valid_pair_count"] for st in validated_strata]
    if ref_valid is not None:
        if all(v is not None for v in valid_vals):
            if sum(valid_vals) != ref_valid:
                raise ValueError(
                    "Fail-closed red: 'strata_summary' geçerli çift toplamı "
                    "kapsam geçerli eşleşmiş çift sayısına eşit olmalıdır."
                )
        elif sum(v for v in valid_vals if v is not None) > ref_valid:
            raise ValueError(
                "Fail-closed red: 'strata_summary' geçerli çift kısmi toplamı "
                "kapsam geçerli eşleşmiş çift sayısını aşamaz."
            )

    opt_vals = [st["cpsat_proven_optimal_pair_count"] for st in validated_strata]
    if proven_opt_count is not None:
        if all(v is not None for v in opt_vals):
            if sum(opt_vals) != proven_opt_count:
                raise ValueError(
                    "Fail-closed red: 'strata_summary' kanıtlı optimum toplamı "
                    "'coverage.cpsat_proven_optimal_pair_count' ile uyuşmuyor."
                )
        elif sum(v for v in opt_vals if v is not None) > proven_opt_count:
            raise ValueError(
                "Fail-closed red: 'strata_summary' kanıtlı optimum kısmi toplamı "
                "kapsam kanıtlı optimum sayısını aşamaz."
            )

    feas_vals = [st["cpsat_feasible_unproven_pair_count"] for st in validated_strata]
    if feasible_unproven_count is not None:
        if all(v is not None for v in feas_vals):
            if sum(feas_vals) != feasible_unproven_count:
                raise ValueError(
                    "Fail-closed red: 'strata_summary' yalnız olurlu toplamı "
                    "'coverage.cpsat_feasible_unproven_pair_count' ile uyuşmuyor."
                )
        elif sum(v for v in feas_vals if v is not None) > feasible_unproven_count:
            raise ValueError(
                "Fail-closed red: 'strata_summary' yalnız olurlu kısmi toplamı "
                "kapsam yalnız olurlu sayısını aşamaz."
            )

    def_rel_vals = [st["defined_relative_cost_diff_count"] for st in validated_strata]
    if overall_defined_rel_cnt is not None:
        if all(v is not None for v in def_rel_vals):
            if sum(def_rel_vals) != overall_defined_rel_cnt:
                raise ValueError(
                    "Fail-closed red: 'strata_summary' tanımlı göreli maliyet farkı toplamı "
                    "'overall_summary.defined_relative_cost_diff_count' ile uyuşmuyor."
                )
        elif sum(v for v in def_rel_vals if v is not None) > overall_defined_rel_cnt:
            raise ValueError(
                "Fail-closed red: 'strata_summary' tanımlı göreli maliyet farkı kısmi toplamı "
                "genel özet sayısını aşamaz."
            )


def _build_top_warning_lines(prov_info: Mapping[str, Any]) -> List[str]:
    """Kanıt kökenine göre üstteki büyük ve açık uyarı bloğunu oluşturur."""
    origin = prov_info["evidence_origin"]
    fake_elev = prov_info["fake_evidence_elevation_detected"]
    violation_count = prov_info["violation_count"]

    if origin == EVIDENCE_ORIGIN_SYNTHETIC_ONLY:
        lines = [
            "> **UYARI — SENTETİK / GERÇEK DENEY DEĞİL (`SYNTHETIC_ONLY`)**",
            ">",
            "> Bu rapordaki tüm değerler sentetik/mock veriye dayanır; gerçek çözücü, "
            "gerçek HTTP sunucusu veya gerçek pilot deney sonucu **değildir**. "
            "Bu sonuçlardan gerçek performans çıkarımı yapılamaz.",
        ]
        if fake_elev:
            lines.extend([
                ">",
                f"> **Kanıt Yükseltme Uyarısı:** Girdi metaverisi veya kayıtlarında "
                f"{violation_count} adet tutarsızlık/yükseltme girişimi tespit edilmiş ve "
                "kanıt kökeni fail-closed olarak `SYNTHETIC_ONLY` düzeyine düşürülmüştür.",
            ])
        return lines

    if origin == EVIDENCE_ORIGIN_REAL_NETWORK:
        return [
            "> **UYARI — `DECLARED_UNVERIFIED / BAĞIMSIZ DOĞRULANMADI` (`REAL_NETWORK_EVIDENCE` BEYANI)**",
            ">",
            "> Girdi metaverisinde gerçek ağ kökeni beyan edilmiş olsa da bu çevrimdışı "
            "raporlayıcı bağımsız dış doğrulama **yapmaz** (`independent_external_verification=False`, "
            "`real_network_evidence_present=False`). Bu rapor yalnızca betimleyici özet sunar; "
            "kesin performans yargısı üretmez.",
        ]

    return [
        f"> **UYARI — `DECLARED_UNVERIFIED / BAĞIMSIZ DOĞRULANMADI` (`{_sanitize_code_span(origin)}`)**",
        ">",
        "> Kanıt kökeni bağımsız olarak doğrulanmamıştır veya eksik/başarısız durumdadır. "
        "Bu veriler doğrulanmış gerçek deney kanıtı olarak sunulamaz.",
    ]


def render_matched_pair_markdown_report(analysis: Mapping[str, Any]) -> str:
    """
    analyze_matched_pairs(...) çıktısından Türkçe, güvenli ve deterministik
    Markdown karşılaştırma raporu üretir.

    Args:
        analysis: Önceden hesaplanmış eşleşmiş çift analiz sözlüğü.

    Returns:
        UTF-8 uyumlu Türkçe Markdown raporu (str).
    """
    if not isinstance(analysis, Mapping):
        raise TypeError("analysis girdisi bir dict/Mapping olmalıdır.")

    # 1. Fail-closed bilimsel iddia muhafızı ve kanıt kökeni doğrulaması
    _validate_scientific_claims_guard(analysis)
    prov_info = _validate_and_extract_provenance(analysis)

    # 2. Üst düzey bölümlerin yapısal doğrulaması
    coverage = analysis.get("coverage")
    if not isinstance(coverage, Mapping):
        raise ValueError("Fail-closed red: 'coverage' alanı eksik veya sözlük değil.")

    overall = analysis.get("overall_summary")
    if not isinstance(overall, Mapping):
        raise ValueError("Fail-closed red: 'overall_summary' alanı eksik veya sözlük değil.")

    raw_strata = analysis.get("strata_summary")
    if not isinstance(raw_strata, (list, tuple)):
        raise ValueError("Fail-closed red: 'strata_summary' alanı liste olmalıdır.")
    for idx, st in enumerate(raw_strata):
        if not isinstance(st, Mapping):
            raise ValueError(f"Fail-closed red: 'strata_summary[{idx}]' sözlük olmalıdır.")

    raw_excluded = analysis.get("excluded_or_failed_pairs", [])
    if not isinstance(raw_excluded, (list, tuple)):
        raise ValueError("Fail-closed red: 'excluded_or_failed_pairs' liste olmalıdır.")
    for idx, ex in enumerate(raw_excluded):
        if not isinstance(ex, Mapping):
            raise ValueError(
                f"Fail-closed red: 'excluded_or_failed_pairs[{idx}]' sözlük olmalıdır."
            )

    matched_pairs_count: Optional[int] = None
    if "matched_pairs" in analysis and analysis["matched_pairs"] is not None:
        raw_matched = analysis["matched_pairs"]
        if not isinstance(raw_matched, (list, tuple)):
            raise ValueError("Fail-closed red: 'matched_pairs' liste olmalıdır.")
        matched_pairs_count = len(raw_matched)

    # 3. Kapsam alanlarının fail-closed sayısal doğrulaması
    total_records = _validate_optional_non_negative_int(
        coverage.get("total_records"), "coverage.total_records"
    )
    expected_pair_count = _validate_optional_non_negative_int(
        coverage.get("expected_pair_count"), "coverage.expected_pair_count"
    )
    observed_pair_key_count = _validate_optional_non_negative_int(
        coverage.get("observed_pair_key_count"), "coverage.observed_pair_key_count"
    )
    valid_matched_pair_count = _validate_optional_non_negative_int(
        coverage.get("valid_matched_pair_count"), "coverage.valid_matched_pair_count"
    )
    incomplete_pair_count = _validate_optional_non_negative_int(
        coverage.get("incomplete_pair_count"), "coverage.incomplete_pair_count"
    )
    failed_pair_count = _validate_optional_non_negative_int(
        coverage.get("failed_pair_count"), "coverage.failed_pair_count"
    )
    malformed_record_count = _validate_optional_non_negative_int(
        coverage.get("malformed_record_count"), "coverage.malformed_record_count"
    )
    proven_opt_count = _validate_optional_non_negative_int(
        coverage.get("cpsat_proven_optimal_pair_count"),
        "coverage.cpsat_proven_optimal_pair_count",
    )
    feasible_unproven_count = _validate_optional_non_negative_int(
        coverage.get("cpsat_feasible_unproven_pair_count"),
        "coverage.cpsat_feasible_unproven_pair_count",
    )

    overall_origin = overall.get("evidence_origin")
    if overall_origin is not None and overall_origin != prov_info["evidence_origin"]:
        raise ValueError(
            "Fail-closed red: 'overall_summary.evidence_origin' ile "
            "'provenance.evidence_origin' uyuşmuyor."
        )

    # 4. Genel özet alanlarının fail-closed doğrulaması
    overall_valid_pairs = _validate_optional_non_negative_int(
        overall.get("valid_matched_pair_count"), "overall_summary.valid_matched_pair_count"
    )
    overall_median_delta = _validate_optional_finite_number(
        overall.get("median_cost_delta"), "overall_summary.median_cost_delta", allow_negative=True
    )
    overall_median_rel_pct = _validate_optional_finite_number(
        overall.get("median_relative_cost_diff_pct"),
        "overall_summary.median_relative_cost_diff_pct",
        allow_negative=True,
    )
    overall_defined_rel_cnt = _validate_optional_non_negative_int(
        overall.get("defined_relative_cost_diff_count"),
        "overall_summary.defined_relative_cost_diff_count",
    )
    overall_cpsat_wall = _validate_wall_summary(
        overall.get("cpsat_wall_seconds_summary"),
        "overall_summary.cpsat_wall_seconds_summary",
        allow_negative=False,
    )
    overall_lns_wall = _validate_wall_summary(
        overall.get("lns_wall_seconds_summary"),
        "overall_summary.lns_wall_seconds_summary",
        allow_negative=False,
    )
    overall_wall_delta = _validate_wall_summary(
        overall.get("wall_seconds_delta_summary"),
        "overall_summary.wall_seconds_delta_summary",
        allow_negative=True,
    )

    # 5. Katmanlı (ölçek/profil) özetlerin doğrulanması ve deterministik sıralanması
    validated_strata: List[Dict[str, Any]] = []
    for idx, st in enumerate(raw_strata):
        prefix = f"strata_summary[{idx}]"
        st_origin = st.get("evidence_origin")
        if st_origin is not None and st_origin != prov_info["evidence_origin"]:
            raise ValueError(
                f"Fail-closed red: '{prefix}.evidence_origin' ile "
                "'provenance.evidence_origin' uyuşmuyor."
            )
        n_tasks = _validate_optional_non_negative_int(st.get("n_tasks"), f"{prefix}.n_tasks")
        raw_profile = st.get("difficulty_profile")
        if raw_profile is not None and not isinstance(raw_profile, str):
            raise ValueError(f"Geçersiz '{prefix}.difficulty_profile': str veya None beklenir.")
        safe_profile = _sanitize_markdown_cell(raw_profile)
        sort_profile = raw_profile.strip() if isinstance(raw_profile, str) else ""

        validated_strata.append({
            "sort_key": (1 if n_tasks is None else 0, n_tasks if n_tasks is not None else -1, sort_profile),
            "n_tasks": n_tasks,
            "difficulty_profile": safe_profile,
            "valid_pair_count": _validate_optional_non_negative_int(
                st.get("valid_pair_count"), f"{prefix}.valid_pair_count"
            ),
            "incomplete_pair_count": _validate_optional_non_negative_int(
                st.get("incomplete_pair_count"), f"{prefix}.incomplete_pair_count"
            ),
            "failed_pair_count": _validate_optional_non_negative_int(
                st.get("failed_pair_count"), f"{prefix}.failed_pair_count"
            ),
            "cpsat_proven_optimal_pair_count": _validate_optional_non_negative_int(
                st.get("cpsat_proven_optimal_pair_count"),
                f"{prefix}.cpsat_proven_optimal_pair_count",
            ),
            "cpsat_feasible_unproven_pair_count": _validate_optional_non_negative_int(
                st.get("cpsat_feasible_unproven_pair_count"),
                f"{prefix}.cpsat_feasible_unproven_pair_count",
            ),
            "median_cost_delta": _validate_optional_finite_number(
                st.get("median_cost_delta"), f"{prefix}.median_cost_delta", allow_negative=True
            ),
            "median_relative_cost_diff_pct": _validate_optional_finite_number(
                st.get("median_relative_cost_diff_pct"),
                f"{prefix}.median_relative_cost_diff_pct",
                allow_negative=True,
            ),
            "defined_relative_cost_diff_count": _validate_optional_non_negative_int(
                st.get("defined_relative_cost_diff_count"),
                f"{prefix}.defined_relative_cost_diff_count",
            ),
            "cpsat_wall": _validate_wall_summary(
                st.get("cpsat_wall_seconds_summary"),
                f"{prefix}.cpsat_wall_seconds_summary",
                allow_negative=False,
            ),
            "lns_wall": _validate_wall_summary(
                st.get("lns_wall_seconds_summary"),
                f"{prefix}.lns_wall_seconds_summary",
                allow_negative=False,
            ),
        })

    validated_strata.sort(key=lambda item: item["sort_key"])

    # 5b. Kapsam, çözüm kalitesi, genel özet, matched_pairs ve katman sayaçları tutarlılığı
    _validate_report_consistency(
        observed_pair_key_count=observed_pair_key_count,
        valid_matched_pair_count=valid_matched_pair_count,
        incomplete_pair_count=incomplete_pair_count,
        failed_pair_count=failed_pair_count,
        proven_opt_count=proven_opt_count,
        feasible_unproven_count=feasible_unproven_count,
        overall_valid_pairs=overall_valid_pairs,
        overall_defined_rel_cnt=overall_defined_rel_cnt,
        overall_cpsat_wall=overall_cpsat_wall,
        overall_lns_wall=overall_lns_wall,
        overall_wall_delta=overall_wall_delta,
        matched_pairs_count=matched_pairs_count,
        validated_strata=validated_strata,
    )

    # 6. Eksik ve başarısız eşleşme gerekçeleri (ham kanıt/yol sızıntısı yok)
    failure_reasons = _extract_failure_reason_counts(coverage, raw_excluded)

    # 7. Markdown dokümanının deterministik derlenmesi
    raw_analysis_ver = analysis.get("analysis_version")
    analysis_ver_cell = (
        f"`{_sanitize_code_span(raw_analysis_ver, max_len=_MAX_VERSION_LENGTH)}`"
        if raw_analysis_ver is not None
        else NOT_MEASURED_LABEL
    )
    origin_cell = f"`{_sanitize_code_span(prov_info['evidence_origin'])}`"

    lines: List[str] = [
        "# CP-SAT ve Adaptive LNS (Matched) Eşleşmiş Çift Karşılaştırma Raporu",
        "",
    ]
    lines.extend(_build_top_warning_lines(prov_info))
    lines.extend([
        "",
        "## 1. Kanıt Kökeni ve Rapor Sınırları",
        "",
        "| Alan | Değer |",
        "| :--- | :--- |",
        f"| Rapor Sürümü | `{REPORT_VERSION}` |",
        f"| Analiz Sürümü | {analysis_ver_cell} |",
        f"| Kanıt Kökeni (`evidence_origin`) | {origin_cell} |",
        f"| Doğrulama Durumu | `{PROVENANCE_VERIFICATION_DECLARED_UNVERIFIED}` |",
        "| Bağımsız Dış Doğrulama | Hayır (`False`) |",
        f"| Sahte Kanıt Yükseltme Tespiti | {'Evet (' + str(prov_info['violation_count']) + ' ihlal)' if prov_info['fake_evidence_elevation_detected'] else 'Hayır'} |",
        "| Analiz Kapsamı | `DESCRIPTIVE_SUMMARY_ONLY` (yalnız betimleyici özet) |",
        "",
        "## 2. Kapsam Özeti",
        "",
        "| Metrik | Değer |",
        "| :--- | ---: |",
        f"| Toplam Kayıt (`total_records`) | {_format_int_cell(total_records)} |",
        f"| Beklenen Çift (`expected_pair_count`) | {_format_int_cell(expected_pair_count)} |",
        f"| Gözlemlenen Çift Anahtarı (`observed_pair_key_count`) | {_format_int_cell(observed_pair_key_count)} |",
        f"| Geçerli Eşleşmiş Çift (`valid_matched_pair_count`) | {_format_int_cell(valid_matched_pair_count)} |",
        f"| Eksik Çift (`incomplete_pair_count`) | {_format_int_cell(incomplete_pair_count)} |",
        f"| Başarısız / Dışlanan Çift (`failed_pair_count`) | {_format_int_cell(failed_pair_count)} |",
        f"| Bozuk Yapılı Kayıt (`malformed_record_count`) | {_format_int_cell(malformed_record_count)} |",
        "",
        "## 3. Çözüm Kalitesi ve Optimum İspatı Ayrımı",
        "",
        "| Çözüm Kalitesi Sınıfı | Çift Sayısı | Bilimsel Kapsam Notu |",
        "| :--- | ---: | :--- |",
        (
            f"| CP-SAT Kanıtlı Optimum (`PROVEN_OPTIMAL_RESULT`) | "
            f"{_format_int_cell(proven_opt_count)} | "
            "Yalnız ilgili tekil problem örneği (`INSTANCE_ONLY`) için geçerlidir; genel optimumluk iddiası kurulamaz. |"
        ),
        (
            f"| CP-SAT Yalnız Olurlu (`FEASIBLE_RESULT`, `proof_status=NONE`) | "
            f"{_format_int_cell(feasible_unproven_count)} | "
            "Optimal olduğu kanıtlanmamıştır; optimum referansı değildir. |"
        ),
        "",
        "Not: Adaptive LNS (Matched) sezgisel bir çözücüdür; optimum ispatı üretmez (`proof_status=NONE`).",
        "",
        "## 4. Maliyet ve Süre Özeti (Betimleyici)",
        "",
        "- **Minimizasyon Sözleşmesi (`MINIMIZE`):** `delta = LNS - CP-SAT`. "
        "Pozitif `delta`, **yalnız bu eşleşmiş örnekler için** CP-SAT'ın daha düşük maliyet ürettiğini; "
        "negatif `delta`, Adaptive LNS'nin daha düşük maliyet ürettiğini; `0` ise eşit maliyeti gösterir.",
        "- **Göreli Maliyet Farkı:** Yalnız `cpsat_cost > 0` olan tanımlı çiftler üzerinden gösterilir; "
        "sıfır veya negatif referansta hesaplanmaz.",
        "- **Süre Farkı (`wall_seconds_delta = LNS - CP-SAT`):** Yalnız gözlemlenen betimleyici duvar saati farkıdır; "
        "genel hız çıkarımı olarak yorumlanamaz.",
        "",
        "| Betimleyici Metrik | Değer |",
        "| :--- | ---: |",
        f"| Geçerli Eşleşmiş Çift | {_format_int_cell(overall_valid_pairs)} |",
        f"| Medyan Maliyet Delta (`LNS - CP-SAT`) | {_format_float_cell(overall_median_delta, decimals=4)} |",
        (
            f"| Medyan Göreli Maliyet Farkı (%) | "
            f"{_format_float_cell(overall_median_rel_pct, decimals=2, suffix='%')} "
            f"(tanımlı çift: {_format_int_cell(overall_defined_rel_cnt)}) |"
        ),
        (
            f"| CP-SAT Süre Medyanı (sn) | "
            f"{_format_float_cell(overall_cpsat_wall['median'] if overall_cpsat_wall else None, decimals=4)} |"
        ),
        (
            f"| CP-SAT Süre Aralığı [Min, Maks] (sn) | "
            f"{'[' + _format_float_cell(overall_cpsat_wall['min'], decimals=4) + ', ' + _format_float_cell(overall_cpsat_wall['max'], decimals=4) + ']' if overall_cpsat_wall else NOT_MEASURED_LABEL} |"
        ),
        (
            f"| Adaptive LNS Süre Medyanı (sn) | "
            f"{_format_float_cell(overall_lns_wall['median'] if overall_lns_wall else None, decimals=4)} |"
        ),
        (
            f"| Adaptive LNS Süre Aralığı [Min, Maks] (sn) | "
            f"{'[' + _format_float_cell(overall_lns_wall['min'], decimals=4) + ', ' + _format_float_cell(overall_lns_wall['max'], decimals=4) + ']' if overall_lns_wall else NOT_MEASURED_LABEL} |"
        ),
        (
            f"| Medyan Süre Farkı (`LNS - CP-SAT`, sn) | "
            f"{_format_float_cell(overall_wall_delta['median'] if overall_wall_delta else None, decimals=4)} |"
        ),
        "",
        "## 5. Ölçek ve Zorluk Profili Bazlı Özet",
        "",
    ])

    if not validated_strata:
        lines.append(f"Kayıtlı ölçek/profil katmanı bulunmamaktadır ({NOT_MEASURED_LABEL}).")
    else:
        lines.extend([
            "| Ölçek (`n_tasks`) | Zorluk Profili | Geçerli Çift | Eksik / Başarısız | CP-SAT Kanıtlı / Yalnız Olurlu | Medyan Maliyet Delta (`LNS - CP-SAT`) | Medyan Göreli Fark (%) [Tanımlı] | CP-SAT Medyan Süre (sn) | LNS Medyan Süre (sn) |",
            "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for st in validated_strata:
            inc_fail = (
                f"{_format_int_cell(st['incomplete_pair_count'])} / "
                f"{_format_int_cell(st['failed_pair_count'])}"
            )
            opt_feas = (
                f"{_format_int_cell(st['cpsat_proven_optimal_pair_count'])} / "
                f"{_format_int_cell(st['cpsat_feasible_unproven_pair_count'])}"
            )
            rel_cell = (
                f"{_format_float_cell(st['median_relative_cost_diff_pct'], decimals=2, suffix='%')} "
                f"[{_format_int_cell(st['defined_relative_cost_diff_count'])}]"
            )
            cpsat_med = _format_float_cell(
                st["cpsat_wall"]["median"] if st["cpsat_wall"] else None, decimals=4
            )
            lns_med = _format_float_cell(
                st["lns_wall"]["median"] if st["lns_wall"] else None, decimals=4
            )
            lines.append(
                f"| {_format_int_cell(st['n_tasks'])} "
                f"| {st['difficulty_profile']} "
                f"| {_format_int_cell(st['valid_pair_count'])} "
                f"| {inc_fail} "
                f"| {opt_feas} "
                f"| {_format_float_cell(st['median_cost_delta'], decimals=4)} "
                f"| {rel_cell} "
                f"| {cpsat_med} "
                f"| {lns_med} |"
            )

    lines.extend([
        "",
        "## 6. Eksik ve Başarısız Eşleşme Nedenleri",
        "",
    ])

    if not failure_reasons:
        lines.append("Eksik veya başarısız eşleşme nedeni kaydedilmemiştir.")
    else:
        lines.extend([
            "| Gerekçe Kodu | Sayı | Açıklama |",
            "| :--- | ---: | :--- |",
        ])
        for code, count in failure_reasons.items():
            desc = KNOWN_FAILURE_REASON_DESCRIPTIONS.get(
                code, "Tanımlı katalog dışındaki eşleşme/doğrulama gerekçesi"
            )
            lines.append(f"| `{code}` | {count} | {desc} |")

    lines.extend([
        "",
        "## 7. Bilimsel İddia Sınırları",
        "",
        "- Bu çıktı yalnızca betimleyici özet tablosudur; çıkarımsal yargı, güven aralığı veya kesin üstünlük iddiası üretmez.",
        "- Gözlemlenen süre farkları genel hız iddiası olarak sunulamaz; yalnızca bu eşleşmiş örneklerdeki duvar saati özetidir.",
        "- Yalnız klasik çözücüler (OR-Tools CP-SAT ve Adaptive LNS) karşılaştırılır; herhangi bir kuantum iddiası kapsam dışıdır.",
        "- Tekil çift listesi (ör. 54 satır) ve ham kanıt ayrıntıları bilinçli olarak rapora basılmaz.",
        "",
    ])

    return "\n".join(lines)
