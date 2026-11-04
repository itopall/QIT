# QIT P4/S2: Ölçek, Performans, Bağımsız Oracle ve CP-SAT Kalite Benchmark Raporu

- **Tarih:** 2026-11-04T19:15:25Z
- **Kapsam:** QIT OR-Tools CP-SAT Üretim Çizelgeleme Motoru Ölçeklenebilirlik, Doğruluk ve Kalite Kıyaslaması
- **Provenance:** `SYNTHETIC_DETERMINISTIC_P4_S2`
- **Toplam Koşu:** 96 adet gerçek ölçüm (Sahte/sentetik sayı uydurması YOKTUR)
- **Toplam Süre:** 25.268 saniye

---

## 1. Donanım ve Çalışma Ortamı

- **İşletim Sistemi:** Linux (6.8.0-138-generic, x86_64)
- **Python Sürümü:** 3.10.12
- **OR-Tools Sürümü:** 9.15.6755
- **Mantıksal CPU Sayısı:** 20
- **Bütçe Profilleri:** `tight`=0.5s, `standard`=5.0s
- **Kuantum ve Harici API Durumu:** 0 QPU, 0 kuantum hızlanma iddiası, 0 harici ücretli API, 0 ERP yazma.

---

## 2. Mimari Sözleşme ve Ölçüm Metotları

### A. FEASIBLE ≠ OPTIMAL Kuralı ve Durum Tanımları
- **`OPTIMAL`:** CP-SAT çözücüsü dal-sınır aramasında tüm arama uzayını budamış veya global minimumu matematiksel olarak kanıtlamıştır. `is_optimal=True`, `best_bound == reported_objective`, `optimality_gap = 0.0` ve bağımsız validatör `VALID` ise `PROVEN_MODEL_OPTIMUM` kanıtı verilir.
- **`FEASIBLE`:** Çözücü zaman aşımı (`time_limit`) dolmadan geçerli en az bir çizelge bulmuştur ancak optimaliteyi kanıtlayamamıştır (`is_optimal=False`). `best_bound <= reported_objective`, `optimality_gap > 0`. Bağımsız validatör `VALID` verse dahi **ASLA `PROVEN_MODEL_OPTIMUM` seviyesine yükseltilemez (anti-elevation güvencesi)**; kanıt durumu `NOT_PROVEN` olarak kalır.
- **`INFEASIBLE`:** CP-SAT kısıtların matematiksel olarak tatmin edilemeyeceğini kanıtlamıştır (`NO_FEASIBLE_SCHEDULE`). Bound ve gap `NOT_AVAILABLE` olarak raporlanır.
- **`TIMEOUT_UNKNOWN`:** Çözücü verilen süre içinde tek bir geçerli çözüm dahi üretememiştir. Bound ve gap `NOT_AVAILABLE` olarak raporlanır.
- **`VALIDATION_ERROR`:** Hatalı veya döngüsel girdi fail-closed olarak modelleyiciye ulaşmadan reddedilmiştir (`ProblemValidationError`).

### B. Minimizasyon Gap Formülü
Tüm çizelgeleme amaçları (`makespan`, `min_total_tardiness`, `min_weighted_tardiness`) minimizasyon problemleridir. CP-SAT motorunun ürettiği dual/gevşetme alt sınırı $B$ (`best_objective_bound`) ve primal çözüm değeri $Z$ (`reported_objective`) için:

- **Mutlak Boşluk (Absolute Gap):** $\Delta = Z - B$
- **Yüzdesel Boşluk (Relative Gap %):** $\Delta_{\%} = \frac{Z - B}{Z} \times 100\% \quad (Z > 0)$
- Eğer $Z = 0$ veya durum `OPTIMAL` ise: $\Delta = 0.0$, $\Delta_{\%} = 0.0\%$.
- Eğer $B$ çözücü tarafından üretilemediyse veya problem çözülemediyse: Gap değeri **ASLA uydurulmaz**, açıkça `NOT_AVAILABLE` olarak işaretlenir.

---

## 3. Bağımsız Oracle Çapraz Doğrulama Sonuçları (Small Tier)

Küçük ölçekli problemlerde (4-5 iş, 2 makine), CP-SAT çözümleri CP-SAT'tan tamamen bağımsız çalışan kesin permütasyon arama motoru (`solve_scheduling_exact`) ile karşılaştırılmıştır.

| Instance ID | Amaç | CP-SAT Statü | CP-SAT Obj | Oracle Statü | Oracle Obj | Sonuç |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `small_makespan_basic_s42` | `makespan` | `OPTIMAL` | 13.00 | `OPTIMAL` | 13.00 | **MATCH** |
| `small_makespan_calendars_s42` | `makespan` | `OPTIMAL` | 13.00 | `OPTIMAL` | 13.00 | **MATCH** |
| `small_makespan_setup_times_s42` | `makespan` | `OPTIMAL` | 22.00 | `OPTIMAL` | 22.00 | **MATCH** |
| `small_weighted_tardiness_s42` | `min_weighted_tardiness` | `OPTIMAL` | 0.00 | `OPTIMAL` | 0.00 | **MATCH** |
| `small_multi_op_routing_s42` | `makespan` | `OPTIMAL` | 20.00 | `NOT_SUPPORTED` | - | NOT_SUPPORTED |
| `infeasible_tight_horizon_s42` | `makespan` | `INFEASIBLE` | - | `INFEASIBLE` | - | **MATCH** |
| `small_makespan_basic_s101` | `makespan` | `OPTIMAL` | 28.00 | `OPTIMAL` | 28.00 | **MATCH** |
| `small_makespan_calendars_s101` | `makespan` | `OPTIMAL` | 28.00 | `OPTIMAL` | 28.00 | **MATCH** |
| `small_makespan_setup_times_s101` | `makespan` | `OPTIMAL` | 33.00 | `OPTIMAL` | 33.00 | **MATCH** |
| `small_weighted_tardiness_s101` | `min_weighted_tardiness` | `OPTIMAL` | 35.00 | `OPTIMAL` | 35.00 | **MATCH** |
| `small_multi_op_routing_s101` | `makespan` | `OPTIMAL` | 45.00 | `NOT_SUPPORTED` | - | NOT_SUPPORTED |
| `infeasible_tight_horizon_s101` | `makespan` | `INFEASIBLE` | - | `INFEASIBLE` | - | **MATCH** |
| `small_makespan_basic_s20261104` | `makespan` | `OPTIMAL` | 18.00 | `OPTIMAL` | 18.00 | **MATCH** |
| `small_makespan_calendars_s20261104` | `makespan` | `OPTIMAL` | 18.00 | `OPTIMAL` | 18.00 | **MATCH** |
| `small_makespan_setup_times_s20261104` | `makespan` | `OPTIMAL` | 25.00 | `OPTIMAL` | 25.00 | **MATCH** |
| `small_weighted_tardiness_s20261104` | `min_weighted_tardiness` | `OPTIMAL` | 0.00 | `OPTIMAL` | 0.00 | **MATCH** |
| `small_multi_op_routing_s20261104` | `makespan` | `OPTIMAL` | 35.00 | `NOT_SUPPORTED` | - | NOT_SUPPORTED |
| `infeasible_tight_horizon_s20261104` | `makespan` | `INFEASIBLE` | - | `INFEASIBLE` | - | **MATCH** |

- **Oracle Karşılaştırma Özeti:** 15 / 15 doğrulanabilir senaryoda %100 tam eşleşme (`MATCH`).
- **Kapsam Dışı İstisnalar:** Çok operasyonlu rotalar (`multi_op`) exact solver'ın permütasyon kapsamı dışındadır (`NOT_SUPPORTED`). Sahte eşdeğerlik iddia edilmemiştir.

---

## 4. Ölçek ve Performans Matrisi Özeti

| Katman (Tier) | İş / Makine | Bütçe | Koşu | Statü Dağılımı | Ort. Süre (s) | Ort. Bellek (MiB) | Ort. Gap % | Bağımsız Validatör |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **INFEASIBLE** | 1j / 1m | `standard` | 3 | INFEASIBLE: 3 | 0.000s | 524.1 MiB | NOT_AVAILABLE | 100% VALID |
| **INFEASIBLE** | 1j / 1m | `tight` | 3 | INFEASIBLE: 3 | 0.000s | 524.1 MiB | NOT_AVAILABLE | 100% VALID |
| **INVALID** | 1j / 1m | `standard` | 6 | VALIDATION_ERROR: 6 | 0.000s | 524.1 MiB | NOT_AVAILABLE | 100% VALID |
| **INVALID** | 1j / 1m | `tight` | 6 | VALIDATION_ERROR: 6 | 0.000s | 524.1 MiB | NOT_AVAILABLE | 100% VALID |
| **LARGE** | 50j / 5m | `standard` | 9 | FEASIBLE: 3, OPTIMAL: 6 | 2.106s | 524.1 MiB | 25.38% | 100% VALID |
| **LARGE** | 50j / 5m | `tight` | 9 | FEASIBLE: 6, OPTIMAL: 3 | 0.350s | 524.1 MiB | 60.52% | 100% VALID |
| **MEDIUM** | 15j / 3m | `standard` | 15 | OPTIMAL: 15 | 0.079s | 524.1 MiB | 0.00% | 100% VALID |
| **MEDIUM** | 15j / 3m | `tight` | 15 | FEASIBLE: 1, OPTIMAL: 14 | 0.093s | 524.1 MiB | 2.53% | 100% VALID |
| **SMALL** | 4j / 2m | `standard` | 15 | OPTIMAL: 15 | 0.008s | 524.1 MiB | 0.00% | 100% VALID |
| **SMALL** | 4j / 2m | `tight` | 15 | OPTIMAL: 15 | 0.020s | 524.1 MiB | 0.00% | 100% VALID |

---

## 5. Bilimsel Sınırlar, Riskler ve Kanıt Güvencesi

1. **Sentetik Doğrulama Sınırı:** Bu benchmarklar deterministik sentetik üretim verileri ile gerçekleştirilmiştir. Gerçek fabrika verimi veya müşteri tesis performansı iddia edilmez.
2. **Kuantum Avantajı Durumu:** Bu çalışmada hiçbir kuantum işlemci (QPU) veya simülatör hızlanması iddiası bulunmamaktadır; kuantum optimizasyonu küçük modellerde tamamen deneysel araştırma kapsamındadır.
3. **FEASIBLE ≠ OPTIMAL:** `large` katmanda dar zaman kütüğünde (`tight` 0.5s) elde edilen çözümler `FEASIBLE` olarak işaretlenmiş, pozitif gap kaydedilmiş ve hiçbir zaman kanıtlanmış optimum olarak etiketlenmemiştir.
4. **Açık Kusurlar:** Issue #25 (128 MiB worker timeout) ve Issue #66 (pilot CONDITIONAL) bağımsız açık durumlarını korumaktadır; bu benchmark onları kapatmaz.
5. **UAT Durumu:** İnsan operatör UAT durumu `NOT_RUN` olarak kalmaya devam etmektedir.
