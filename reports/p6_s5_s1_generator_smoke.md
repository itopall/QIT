# QIT P6/S5/S1 — İki Eksenli Problem Üreteci ve 8 Koşuluk Smoke Doğrulama Raporu

- **Oluşturulma Tarihi:** 2026-11-16 19:45:33 UTC
- **Ağ Kanıtı:** VERIFIED_REAL_NETWORK_EVIDENCE
- **Varsayılan Motor:** `cp_sat` (OR-Tools CP-SAT)
- **Kuantum Durumu:** `EXCLUDED_FROM_PILOT` (QAOA pilot dışı, kuantum avantajı yok)
- **Üretim Dağıtımı:** `NO_GO`

## 1. Problem Örnekleri (Matched Instances)

| Problem ID | Profil | Instance Seed | SHA-256 Digest |
|---|---|---|---|
| `cra_n20_balanced_inst101` | `balanced` | `101` | `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` |
| `cra_n20_balanced_inst102` | `balanced` | `102` | `14b17b6c42999e3f5b2a42f4ab20e2d351654e92c31712829cca2ed5ae3b3f02` |
| `cra_n20_tight_constrained_inst101` | `tight_constrained` | `101` | `d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744` |
| `cra_n20_tight_constrained_inst102` | `tight_constrained` | `102` | `698dd0018843dff1673e2baef85749b9c39fc5c761324b99ecfaaf8fad997fd9` |

## 2. 8 Koşuluk Karşılaştırma Matrisi

| Problem ID | Profil | Çözücü | Seed (Inst/Solv) | Maliyet | Çözücü Süresi (s) | Gerçek HTTP (ms) | TestClient (ms) | Fizibilite | Kanıt Durumu |
|---|---|---|---|---|---|---|---|---|---|
| `cra_n20_balanced_inst101` | balanced | CP-SAT | 101/42 | **201.0** | 0.0999 | 240.22 | 216.84 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_balanced_inst101` | balanced | Adaptive LNS (Matched) | 101/42 | **201.0** | 0.1675 | 281.98 | 291.05 | `VALID` | `NONE` |
| `cra_n20_balanced_inst102` | balanced | CP-SAT | 102/42 | **223.0** | 0.0786 | 207.70 | 251.09 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_balanced_inst102` | balanced | Adaptive LNS (Matched) | 102/42 | **223.0** | 0.2067 | 344.98 | 331.68 | `VALID` | `NONE` |
| `cra_n20_tight_constrained_inst101` | tight_constrained | CP-SAT | 101/42 | **647.0** | 0.1362 | 282.00 | 244.93 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_tight_constrained_inst101` | tight_constrained | Adaptive LNS (Matched) | 101/42 | **648.0** | 0.2432 | 384.47 | 395.66 | `VALID` | `NONE` |
| `cra_n20_tight_constrained_inst102` | tight_constrained | CP-SAT | 102/42 | **621.0** | 0.1086 | 246.05 | 221.42 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_tight_constrained_inst102` | tight_constrained | Adaptive LNS (Matched) | 102/42 | **621.0** | 0.2005 | 328.54 | 359.42 | `VALID` | `NONE` |

## 3. Negatif Fail-Closed Testleri

| Senaryo | Beklenen HTTP | Gerçek HTTP | Hata Kodu | Durum |
|---|---|---|---|---|
| PMS Çizelgeleme Problemi Adaptive LNS Ret | 422 | 422 | `UNSUPPORTED_CAPABILITY` | **PASS** |
| Küçük CRA (n=3 <= 4) Adaptive LNS Ret | 422 | 422 | `UNSUPPORTED_CAPABILITY` | **PASS** |
