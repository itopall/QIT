# P5/S4-l QAOA Süre Koruması Düzeltmeleri Özeti

- **Tarih:** 16 Kasım 2026
- **Dal:** `task/p5-s4l-guard-fixes`
- **Bağımlılık Zinciri:** PR #186 (S4-j) -> PR #187 (S4-k) -> S4-l PR
- **Tüm Çözümler Geçerli:** True (%100 VALID)
- **Maksimum Bütçe Aşımı:** +0.0000s

## 1. WARN Durumları

| Uyarı | Başlık | Durum | Düzeltme / Karar |
|---|---|---|---|
| **WARN-01** | İlk QAOA Adımı Aşımı Riski (Initial Step Overshoot) | **RESOLVED** | DEFAULT_QAOA_INITIAL_STEP_ESTIMATE=0.5s güvenli başlangıç tahmini eklendi. W < 0.5s durumunda 0 adımda geçerli incumbent ile güvenle sonlanıyor. |
| **WARN-02** | Ani CPU Yavaşlaması ve Değişken Komşuluk Maliyetleri | **MITIGATED** | compute_conservative_step_estimate fonksiyonuna dinamik trend oranı (growth ratio) ve varyans spread marjı eklendi. Best-effort muhafazakâr doğası belgelendi. |
| **WARN-03** | Tahmin Tabanlı Guard'ın Hard Real-Time Garantisi Vermemesi | **MITIGATED** | Soft real-time / best-effort sınırları ve harici subprocess kill mekanizmasının sınırları açıkça belgelendi. Yeni zorlayıcı kesme uygulanmadı. |
| **WARN-04** | CPU Jitter Kaynaklı Kırılgan Testler | **RESOLVED** | Deterministik sahte saat ve kontrollü gecikme enjeksiyonu uygulandı. Guard tetiklenmesi ile bütçe aşılmaması bağımsız assert edildi; yanlış PASS engellendi. |

## 2. Koşu Sonuçları

| Senaryo | Çözücü | Bütçe | solve_sec | proc_wall | Aşım | Adım | Guard | Doğrulama |
|---|---|---|---|---|---|---|---|---|
| `cp_sat_3s` | `cp_sat` | 3.0s | 0.8076148940017447s | 1.0799705200042808s | +0.0000s | 0 | False | **VALID** |
| `adaptive_lns_3s` | `adaptive_lns_matched` | 3.0s | 2.8963427190028597s | 3.198201959996368s | +0.0000s | 1907 | True | **VALID** |
| `qaoa_3s_guarded` | `lns_qaoa` | 3.0s | 2.2665s | 2.2665s | +0.0000s | 4 | True | **VALID** |
| `qaoa_10s_guarded` | `lns_qaoa` | 10.0s | 9.5097s | 9.5097s | +0.0000s | 22 | True | **VALID** |
| `qaoa_tight_0_step_fallback` | `lns_qaoa` | 0.01s | 0.0001s | 0.0001s | +0.0000s | 0 | True | **VALID** |
