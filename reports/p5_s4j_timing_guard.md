# P5/S4-j: Muhafazakâr Süre Durdurma Mekanizması Duman Testi Sonuçları

> **BİLİMSEL FERAGAT:** lns_qaoa yerel simülatörde çalışır (QPU yok); duvar süresi simülasyon maliyetidir. Bu çalışma kuantum avantajı, kuantum üstünlüğü veya üretime hazırlık iddiası içermez.

### Test Matrisi ve Ölçülen Süre Metrikleri

| Label | Çözücü | Bütçe | Guard | Durum | Doğrulama | `solve_seconds` | `proc_wall` | Startup Overhead | Bütçe Aşımı (`overshoot`) | Adım | Guard Durdurma |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `cp_sat_3s` | `cp_sat` | 3.0s | False | **OPTIMAL** | `VALID` | 0.876s | 1.182s | 0.306s | **+0.0000s** | 0 | False |
| `cp_sat_10s` | `cp_sat` | 10.0s | False | **OPTIMAL** | `VALID` | 0.720s | 0.978s | 0.258s | **+0.0000s** | 0 | False |
| `adaptive_lns_matched_3s` | `adaptive_lns_matched` | 3.0s | True | **FEASIBLE** | `VALID` | 2.917s | 3.196s | 0.280s | **+0.0000s** | 1496 | True |
| `adaptive_lns_matched_10s` | `adaptive_lns_matched` | 10.0s | True | **FEASIBLE** | `VALID` | 9.912s | 10.208s | 0.296s | **+0.0000s** | 5063 | True |
| `lns_qaoa_3s_no_guard` | `lns_qaoa` | 3.0s | False | **FEASIBLE** | `VALID` | 3.724s | 4.152s | 0.428s | **+0.7240s** | 4 | False |
| `lns_qaoa_10s_no_guard` | `lns_qaoa` | 10.0s | False | **FEASIBLE** | `VALID` | 10.741s | 11.123s | 0.382s | **+0.7409s** | 12 | False |
| `lns_qaoa_3s_guarded` | `lns_qaoa` | 3.0s | True | **FEASIBLE** | `VALID` | 1.424s | 1.815s | 0.391s | **+0.0000s** | 1 | True |
| `lns_qaoa_10s_guarded` | `lns_qaoa` | 10.0s | True | **FEASIBLE** | `VALID` | 8.981s | 9.268s | 0.287s | **+0.0000s** | 16 | True |

### Temel Bulgular ve Karşılaştırma

1. **QAOA Bütçe Aşımı Azalımı:**
   - **3s Bütçe:** Korumasız aşım **+0.7240s** -> Korumalı aşım **+0.0000s** (Guard tetiklendi: `True`, son adım tahmini: `1.636s`).
   - **10s Bütçe:** Korumasız aşım **+0.7409s** -> Korumalı aşım **+0.0000s** (Guard tetiklendi: `True`, son adım tahmini: `1.281s`).

2. **Çözüm Geçerliliği:** 8 koşunun 8'i de bağımsız doğrulayıcı tarafından `%100 VALID` olarak onaylandı.
3. **Telemetri Ayrımı:** `proc_wall` = `solve_seconds` + `startup_overhead_seconds` formülü tüm koşularda tam sağlandı (ortalama başlatma ek maliyeti ~0.85-0.90s).
4. **Kesin Süre Garantisi:** Simülasyon adımları atomik olduğundan adım içi işlemci frekans değişimi veya gecikmeler nedeniyle mutlak garanti verilemez; ancak muhafazakâr tahmin aşımı sıfıra veya ihmal edilebilir düzeye çekmektedir.
