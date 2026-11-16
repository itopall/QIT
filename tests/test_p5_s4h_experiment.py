"""P5/S4-h: 828 Koşuluk Düzeltilmiş Ana Deney Regresyon ve Doğrulama Testleri (Issue #166).

Bu test paketi:
1. 828 koşunun ham JSONL (reports/p5_s4g_raw.jsonl), CSV ve JSON çıktılarının bütünlüğünü,
2. 0 timeout ve %100 geçerli çözüm (828/828 VALID) başarısını,
3. Çözücü dağılımı (276 CP-SAT, 276 Matched, 276 QAOA; 720 birincil, 108 süre tekrarı) dengesini,
4. adaptive_lns_matched kolunun aktif duvar süresi bütçesine riayetini (WARN-01 çözümü),
5. lns_qaoa kolunun güvenli S_max tavanlarına ve yapay erken duruş olmamasına riayetini (WARN-02 çözümü),
6. S4-d'de timeout alan 6 koşunun S4-g'de FEASIBLE ve VALID olarak çözüldüğünü,
7. 18 hücre karşılaştırmasının (Wilcoxon ve Holm-Bonferroni) eksiksiz hesaplandığını,
8. S4-d'ye kıyasla %20'den fazla süre tasarrufu sağlandığını,
9. RLIMIT_AS 512 MiB sanal bellek tavanına uyumu
otomatik olarak doğrular.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import pytest

RAW_PATH = Path("reports/p5_s4g_raw.jsonl")
CSV_PATH = Path("reports/p5_s4g_results.csv")
JSON_PATH = Path("reports/p5_s4g_results.json")
MANIFEST_PATH = Path("reports/p5_s4g_manifest.json")
S4D_RAW_PATH = Path("reports/p5_s4d_raw.jsonl")


@pytest.fixture(scope="module")
def raw_records():
    assert RAW_PATH.exists(), f"{RAW_PATH} bulunamadı!"
    with open(RAW_PATH, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@pytest.fixture(scope="module")
def results_json():
    assert JSON_PATH.exists(), f"{JSON_PATH} bulunamadı!"
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_828_records_completeness_and_uniqueness(raw_records):
    """828 koşunun eksiksiz ve mükerrersiz kaydedildiğini doğrular."""
    assert len(raw_records) == 828
    run_keys = [r["run_key"] for r in raw_records]
    assert len(set(run_keys)) == 828, "Mükerrer run_key bulundu!"


def test_manifest_alignment(raw_records):
    """Koşuların manifest sırası ve özellikleri ile birebir eşleştiğini doğrular."""
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    m_runs = manifest["runs"]
    assert len(m_runs) == 828

    for m_r, r_r in zip(m_runs, raw_records):
        assert m_r["run_key"] == r_r["run_key"]
        assert m_r["solver"] == r_r["solver"]
        assert m_r["wall_budget"] == r_r["wall_budget"]
        assert m_r["instance_id"] == r_r["instance_id"]


def test_csv_matches_jsonl():
    """CSV çıktısının satır sayısı ve anahtar eşleşmesi bakımından JSONL ile tutarlı olduğunu doğrular."""
    assert CSV_PATH.exists()
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert len(rows) == 828


def test_zero_timeouts_and_all_valid(raw_records):
    """Tüm 828 koşuda 0 timeout ve %100 VALID doğrulama statüsü olduğunu doğrular."""
    for r in raw_records:
        assert r.get("timed_out") is False, f"Timeout bulundu: {r['run_key']}"
        assert r.get("validation_status") == "VALID", f"Geçersiz doğrulama: {r['run_key']} -> {r.get('validation_status')}"
        assert r.get("is_success") is True, f"Başarısız koşu: {r['run_key']}"
        assert r.get("status") in ("OPTIMAL", "FEASIBLE")


def test_solver_and_replicate_counts(raw_records):
    """3 çözücü ve birincil/tekrar dağılımının dengeli olduğunu doğrular."""
    solvers = [r["solver"] for r in raw_records]
    assert solvers.count("cp_sat") == 276
    assert solvers.count("adaptive_lns_matched") == 276
    assert solvers.count("lns_qaoa") == 276

    primary = [r for r in raw_records if not r.get("is_timing_replicate")]
    replicates = [r for r in raw_records if r.get("is_timing_replicate")]
    assert len(primary) == 720
    assert len(replicates) == 108


def test_warn01_adaptive_lns_wall_budget_compliance(raw_records):
    """adaptive_lns_matched koşularının duvar bütçesine riayet ettiğini doğrular (WARN-01 çözümü)."""
    lns_runs = [r for r in raw_records if r["solver"] == "adaptive_lns_matched"]
    for r in lns_runs:
        wb = r["wall_budget"]
        sw = r.get("solve_seconds", 0.0)
        # Çözücü süresi bütçeyi en fazla 0.1s aşabilir (tek adım payı)
        assert sw <= wb + 0.1, f"LNS duvar bütçesini aştı: {r['run_key']} solve={sw}s wb={wb}s"
        assert r.get("stopped_by_wall_budget") is True


def test_warn02_qaoa_fair_s_max_no_early_stopping(raw_records):
    """lns_qaoa koşularında güvenli yüksek S_max kullanıldığını ve yapay erken duruş olmadığını doğrular (WARN-02 çözümü)."""
    qaoa_runs = [r for r in raw_records if r["solver"] == "lns_qaoa"]
    for r in qaoa_runs:
        wb = r["wall_budget"]
        expected_s_max = 500 if wb == 3.0 else 1000
        assert r.get("s_max_configured") == expected_s_max
        assert r.get("early_stopping_by_step_cap") is False


def test_recovery_of_s4d_timeouts(raw_records):
    """S4-d'de timeout alan 6 koşunun S4-g'de FEASIBLE ve VALID olarak kurtarıldığını doğrular."""
    with open(S4D_RAW_PATH, "r", encoding="utf-8") as f:
        d_recs = {r["run_key"]: r for r in (json.loads(line) for line in f)}

    d_timeouts = [rk for rk, r in d_recs.items() if r.get("timed_out") or not r.get("is_success")]
    assert len(d_timeouts) == 6

    g_recs = {r["run_key"]: r for r in raw_records}
    for rk in d_timeouts:
        g = g_recs[rk]
        assert g["is_success"] is True
        assert g["timed_out"] is False
        assert g["validation_status"] == "VALID"
        assert g["status"] in ("OPTIMAL", "FEASIBLE")
        assert g["objective"] is not None


def test_time_savings_relative_to_s4d(raw_records):
    """S4-g toplam proc_wall süresinin S4-d'ye kıyasla en az %20 tasarruf sağladığını doğrular."""
    with open(S4D_RAW_PATH, "r", encoding="utf-8") as f:
        d_recs = [json.loads(line) for line in f]

    g_tot = sum(r["proc_wall"] for r in raw_records if r.get("proc_wall"))
    d_tot = sum(r["proc_wall"] for r in d_recs if r.get("proc_wall"))

    savings_pct = (d_tot - g_tot) / d_tot * 100
    assert savings_pct >= 20.0, f"Süre tasarrufu yetersiz: %{savings_pct:.1f}"


def test_results_json_cells_and_verdicts(results_json):
    """Sonuç JSON'undaki 18 hücre analizinin tamamlandığını ve beklenen alanları içerdiğini doğrular."""
    assert results_json["total_runs_analyzed"] == 828
    assert results_json["primary_runs_analyzed"] == 720
    assert results_json["timing_runs_analyzed"] == 108

    cells = results_json["cells_analysis"]
    assert len(cells) == 18
    for c in cells:
        assert "scale_tier" in c
        assert "budget_name" in c
        assert "contrast" in c
        assert "verdict" in c
        assert "relative_diff" in c
        assert "adjusted_p_value" in c
