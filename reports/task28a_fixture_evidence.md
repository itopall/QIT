# Task 28A — fixture ve bağımsız oracle hazırlık kanıtı

Durum: **READY_FOR_REVIEW (hazırlık)**. Başlangıç HEAD `fba5cd722761195ff85daa0545bbc97c0b2f4764`, dal `main`, çalışma ağacı başlangıçta temizdi. Bu rapor P01–P15 pilot yürütmesi veya nihai pilot kabulü değildir.

## Üretilen veriler

`fixtures/task28a/{base,variant_a,variant_b,p14_scale}/` dizinlerinin her birinde `machines.csv`, `jobs.csv`, `calendar.csv`, `metadata.csv`, `pilot.xlsx` ve `canonical.json` bulunur. `variant_c_operation.json` M3'ün What-If ile kullanılamaz yapılması işlemini tanımlar. `sha256.json` her fiziksel dosyanın SHA-256 özetini ve sunucunun sıralı, boşluksuz, UTF-8 canonical serileştirme biçimindeki model özetini taşır. XLSX ZIP bayt özeti workbook'un mantıksal eşdeğerlik testi değildir; bu test açılan canonical alanlarla yapılır.

| Fixture | Makine / iş / aralık | Canonical SHA-256 | Oracle sonucu |
| --- | ---: | --- | --- |
| `base` | 3 / 4 / 7 | `34c1d9ac19e2f7faef9d9ea3c8b039fe765479ff66c23ddcced68545997c6ce9` | optimum makespan **10**, tanık geçerli |
| `variant_a` | 3 / 4 / 7 | `53155a3f74e1babe1afe4ffd5e83a77d24f9c6e02599110d2e164ab858f54d1d` | optimum makespan **10** |
| `variant_b` | 3 / 4 / 7 | `961bc4b86aa1649874e3d1245c127d24400dd32dacc5bf61a6e5e22115a6275a` | bütün tamsayı başlangıçları tarandı; **çözüm yok** |
| `p14_scale` | 128 / 12 / 2048 | `154b2382974e8529ade6266385f8e136ba90d098902efb269a5ac4efa6634aec` | 12 işlik bağımsız fizibilite tanığı geçerli; exhaustive optimum çalıştırılmadı |

Temel fizibilite tanığı: J1→M1 `[0,3)`, J2→M3 `[2,5)`, J3→M3 `[8,10)`, J4→M2 `[7,9)`; bağımsız `check_schedule` sıfır ihlal ve makespan 10 hesapladı. Exhaustive oracle'nın bulduğu ayrı optimum tanık: J2→M3 `[2,5)`, J3→M2 `[7,10)`, J1→M1 `[0,3)`, J4→M1 `[8,10)`. `variant_a` aynı optimum değerine sahiptir. `variant_b` içinde J2 yalnız M3'e uygundur ve üç dakika tek parça çalışma penceresi yoktur. C varyantı da J2'nin tek uygun makinesini çıkarır; yapısal sonuçsuzluk beklentisi pilotta ayrıca doğrulanacaktır.

## Ön doğrulama

Çalıştırılan tek test komutu: `python3 -m pytest -q tests/test_task28a_fixture_oracle.py` → **7 passed in 0.60s** (son koşu; P14 ölçek fixture dahil). Testler her fixture'ın gerçek V2 CSV ve XLSX parser çıktısını `canonical.json` ve manifest özetiyle karşılaştırır. Oracle'nın solver/validator modüllerini import etmediği kaynak incelemesiyle doğrulandı; tek başına CSV/XLSX parse için ürün import modülü kullanımı oracle bağımsızlığını değiştirmez. Ayrı negatif kontroller eksik/yinelenen iş, uygun olmayan makine, süre, release, bakım, tek pencere, horizon, makine çakışması ve makespan hatasını yakalar; due değeri değiştirilse tanık fizibilitesi değişmez. P14 ölçek fixture'ı için de ayrı plan tanığı kuralların hepsinden geçti.

Bu ön kontroller HTTP, Chrome, preview/approval, exact/heuristic yanıtı, JSON export veya performans pilotunu çalıştırmadı. Dolayısıyla P01–P15 statüsü **NOT_RUN** kalır. Gerçek veri ve çok worker kapsamı dışıdır.
