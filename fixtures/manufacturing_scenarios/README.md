# Sentetik ve Deterministik Üretim Senaryoları Kütüphanesi (P4/S1)

Bu dizin, QIT Solver MVP paralel makine çizelgeleme motorunun (`parallel_machine_scheduling`) operatör kabul testleri ve otomatik doğrulama süreçleri için hazırlanmış **deterministik, anonimleştirilmiş ve sentetik** üretim senaryolarını içerir.

> [!IMPORTANT]
> **Bilimsel Sınır ve Veri Kaynağı Beyanı:**
> Bu kütüphanede yer alan hiçbir veri gerçek müşteri, canlı fabrika veya harici ERP sistemlerinden alınmamıştır. Tüm senaryolar matematiksel olarak denetlenebilir, deterministik tohum (`seed: 42`) ve P3 kanonik şemasına uygun biçimde sentetik olarak türetilmiştir. Sistem herhangi bir canlı ERP'ye yazma yetkisine sahip değildir ve otomatik dispatch yapmaz.

---

## 1. Senaryo Matrisi ve Kapsam

| Senaryo ID | Kategori | Öne Çıkan Özellik | Problem Büyüklüğü | Beklenen Durum |
| :--- | :--- | :--- | :--- | :--- |
| `mfg_scenario_a_shift_maintenance` | Temsilî (A) | 2 vardiya takvimi, planlı bakım penceresi, horizon sınırı | 4 iş, 2 CNC | `OPTIMAL` (Makespan: 260 dk) |
| `mfg_scenario_b_multi_op_routing` | Temsilî (B) | Alternatif makineler, 3 aşamalı işlem rotası (Kaba->Isıl İşlem->Taşlama) | 2 iş, 6 operasyon, 4 makine | `OPTIMAL` (Makespan: 170 dk) |
| `mfg_scenario_c_asymmetric_setup` | Temsilî (C) | 3 ürün ailesi (Alüminyum, Çelik, Titanyum), asimetrik geçiş matrisi, ilk hazırlık süresi | 4 iş, 2 makine, 3 aile | `OPTIMAL` (Makespan: 105 dk) |
| `mfg_scenario_d_due_dates_priority` | Temsilî (D) | Teslim tarihleri, VIP/Acil öncelik ağırlıkları (`min_weighted_tardiness`) | 5 iş, 2 paketleme hattı | `OPTIMAL` (Ağırlıklı Gecikme: 30.0) |
| `mfg_scenario_e_infeasible_tight_horizon` | Negatif (E) | Dar horizon ve bakım nedeniyle hiçbir aralığa sığmayan iş | 1 iş, 1 makine | `INFEASIBLE` (`NO_FEASIBLE_SCHEDULE`) |
| `mfg_scenario_f_invalid_precedence_cycle` | Negatif (F) | Döngüsel operasyon bağımlılığı (`OP_1 -> OP_2 -> OP_3 -> OP_1`) | 1 iş, 3 operasyon | `INVALID` (`ProblemValidationError`) |
| `mfg_scenario_g_invalid_setup_transition` | Negatif (G) | Asimetrik setup matrisinde eksik geçiş tanımı | 2 iş, 1 makine, 2 aile | `INVALID` (`ProblemValidationError`) |

---

## 2. Kabul Kriterleri ve Değişmezler (Invariants)

1. **Makine Çakışmazlığı (No-Overlap):** Hiçbir makinede aynı anda iki operasyon veya setup icra edilemez.
2. **Operasyon Önceliği (Precedence):** Her ardışık operasyon çifti için \(Start(succ) \ge Completion(pred)\) sağlanmalıdır.
3. **Vardiya ve Bakım Dokunulmazlığı:** Hiçbir operasyon planlı bakım aralığında (\(Maintenance\)) çalışamaz; tüm operasyonlar vardiya aralıklarında (\(Available\)) tamamlanmalıdır.
4. **Sıralamaya Bağlı Hazırlık Süresi:** Aynı makinede ürün ailesi değiştiğinde matriste tanımlı asimetrik setup süresi kadar ara verilmelidir; ilk iş öncesinde `initial_setup_times` uygulanır; aynı ailede ardışık işlerde setup süresi 0'dır.
5. **Gecikme ve Amaç Ayrımı:** Gecikme hesabı \(Tardy = \max(0, Completion - DueDate)\) olarak bağımsız validator tarafından denetlenir; `makespan` ile `weighted_tardiness` amaçları birbirine karıştırılmaz.
6. **Optimallik Kanıtı ve Anti-Elevation:** CP-SAT çözücüsü `OPTIMAL` döndüğünde `PROVEN_MODEL_OPTIMUM` proof mint edilir; `FEASIBLE` durumunda ise küresel optimum iddiası kurulamaz (`NOT_PROVEN`).
7. **Fail-Closed Güvenliği:** Geçersiz veya kısıt ihlali içeren modeller sessizce düzeltilmez; anında `ProblemValidationError` veya `SolverExecutionError` ile reddedilir.
8. **Baseline Dokunulmazlığı (Immutability):** What-If veya hatalı denemeler temel modeli asla mutasyona uğratamaz.
