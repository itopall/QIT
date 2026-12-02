# QIT P6/S5/S2 — 108 Koşuluk Karşılaştırma Raporu

- **Durum:** COMPLETED
- **Kanıt Sınıfı:** REAL_NETWORK_EVIDENCE
- **Kanıt Kaynağı (Provenance):** REAL_UVICORN_HTTP
- **Toplam Koşu:** 108
- **Tekil Örnek Sayısı:** 27
- **Ölçekler:** [20, 40, 60]
- **Profiller:** ['balanced', 'tight_constrained', 'heterogeneous_bottleneck']
- **Problem Tohumları:** [101, 102, 103]
- **Çözücü Tohumları:** [42, 52]

## Sonuç Kalite Sınıflandırması (Optimalite Kanıtı Ayrımı)

- **CP-SAT `PROVEN_OPTIMAL_RESULT` (kanıtlı optimum):** 52
- **CP-SAT `FEASIBLE_RESULT` (kanıtsız olurlu — optimum referansı DEĞİL):** 2
- **Adaptive LNS `FEASIBLE_RESULT` (sezgisel — asla `PROVEN_OPTIMAL` değil):** 54
- **Başarısız / Çalıştırılmadı (`FAILED_RESULT` / `NOT_RUN`):** 0
- **Not:** `status=COMPLETED` veya `MOCK_VERIFIED` tüm koşuların geçerli tamamlandığını belirtir; `FEASIBLE_RESULT` kayıtları optimalite kanıtı (`PROVEN_OPTIMAL`) sayılmaz ve ayrı raporlanır.

## Örnek Özeti

| Problem ID | Ölçek | Profil | Tohum | SHA-256 (ilk 12) |
|---|---|---|---|---|
| `cra_n20_balanced_inst101` | 20 | balanced | 101 | `db9d68444ca2...` |
| `cra_n20_balanced_inst102` | 20 | balanced | 102 | `14b17b6c4299...` |
| `cra_n20_balanced_inst103` | 20 | balanced | 103 | `1cb4bf592708...` |
| `cra_n20_tight_constrained_inst101` | 20 | tight_constrained | 101 | `d8bdab565c60...` |
| `cra_n20_tight_constrained_inst102` | 20 | tight_constrained | 102 | `698dd0018843...` |
| `cra_n20_tight_constrained_inst103` | 20 | tight_constrained | 103 | `d2479889a5fa...` |
| `cra_n20_heterogeneous_bottleneck_inst101` | 20 | heterogeneous_bottleneck | 101 | `eb98d7e37c8d...` |
| `cra_n20_heterogeneous_bottleneck_inst102` | 20 | heterogeneous_bottleneck | 102 | `45899990c4a1...` |
| `cra_n20_heterogeneous_bottleneck_inst103` | 20 | heterogeneous_bottleneck | 103 | `03f78b2ef950...` |
| `cra_n40_balanced_inst101` | 40 | balanced | 101 | `1e7bc138fa85...` |
| `cra_n40_balanced_inst102` | 40 | balanced | 102 | `ca72f33492a7...` |
| `cra_n40_balanced_inst103` | 40 | balanced | 103 | `51c92f5553a8...` |
| `cra_n40_tight_constrained_inst101` | 40 | tight_constrained | 101 | `7a93d4daa253...` |
| `cra_n40_tight_constrained_inst102` | 40 | tight_constrained | 102 | `44d6e60ebeae...` |
| `cra_n40_tight_constrained_inst103` | 40 | tight_constrained | 103 | `1994c8da8cb3...` |
| `cra_n40_heterogeneous_bottleneck_inst101` | 40 | heterogeneous_bottleneck | 101 | `404598ee91f7...` |
| `cra_n40_heterogeneous_bottleneck_inst102` | 40 | heterogeneous_bottleneck | 102 | `dbe469422a37...` |
| `cra_n40_heterogeneous_bottleneck_inst103` | 40 | heterogeneous_bottleneck | 103 | `9d3bdfbac7f4...` |
| `cra_n60_balanced_inst101` | 60 | balanced | 101 | `ec799de28913...` |
| `cra_n60_balanced_inst102` | 60 | balanced | 102 | `d60ab31ae5d0...` |
| `cra_n60_balanced_inst103` | 60 | balanced | 103 | `4318bc7399fb...` |
| `cra_n60_tight_constrained_inst101` | 60 | tight_constrained | 101 | `95ee19eb8f92...` |
| `cra_n60_tight_constrained_inst102` | 60 | tight_constrained | 102 | `1ce8b4440d8c...` |
| `cra_n60_tight_constrained_inst103` | 60 | tight_constrained | 103 | `621fd9f49374...` |
| `cra_n60_heterogeneous_bottleneck_inst101` | 60 | heterogeneous_bottleneck | 101 | `c590897c3704...` |
| `cra_n60_heterogeneous_bottleneck_inst102` | 60 | heterogeneous_bottleneck | 102 | `2a2e28289bcf...` |
| `cra_n60_heterogeneous_bottleneck_inst103` | 60 | heterogeneous_bottleneck | 103 | `681a33dc2fec...` |
