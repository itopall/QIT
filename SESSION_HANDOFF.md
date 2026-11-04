# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S1_SCENARIOS_UAT`
- **İlgili GitHub Issue:** [Issue #86](https://github.com/itopall/QIT/issues/86) (`[P4/S1] Gerçekçi sentetik üretim senaryoları, deterministik kabul testleri ve operatör UAT hazırlığı`)
- **İlgili GitHub PR:** Draft PR açılacak (`task/p4-s1-scenarios-uat` dalı üzerinden; otomatik merge YASAK).
- **Temel Alınan Git Commit:** `9bafdd4cc00b89673563f97664d162e43df3812b` (`origin/main` güncel HEAD SHA — P4/S0 PR #85 merge noktası).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #85](https://github.com/itopall/QIT/pull/85) (`[P4/S0] P3 kapanış denetimi, kanonik durum senkronizasyonu ve P4 yol haritası (#84)`) — `main`e merge edildi.
- **Kapsam ve Sınırlar:**
  - Gerçek ERP entegrasyonu veya canlı fabrika verisi **KULLANILMAMIŞTIR**. Tüm senaryolar deterministik, anonimleştirilmiş ve sentetiktir (`SYNTHETIC_ANONYMIZED`).
  - M3/H4.2/QPU/ücretli API çağrıları, otomatik dispatch, ERP yazma, bulut/multiuser kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - Ayrı açık kusurlar: [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 timeout) ve [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL) açık kalmaya devam eder.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (uygulanabilir kontrol listesi ve kılavuz [`docs/OPERATOR_UAT_GUIDE.md`](docs/OPERATOR_UAT_GUIDE.md) olarak teslim edilmiştir).

---

## 2. P4/S1 Uygulama Özeti

1. **Sentetik Üretim Senaryoları Kütüphanesi (`fixtures/manufacturing_scenarios/`):**
   - `mfg_scenario_a_shift_maintenance.json`: 2 vardiya takvimi, planlı önleyici bakım pencereleri (CNC_01 [240, 300], CNC_02 [600, 660]), horizon 1440 dk.
   - `mfg_scenario_b_multi_op_routing.json`: 3 aşamalı işlem rotası (Kaba Talaş Kaldırma -> Isıl İşlem -> Hassas Taşlama), alternatif makineler, DAG öncelikleri.
   - `mfg_scenario_c_asymmetric_setup.json`: 3 ürün ailesi (Alüminyum, Çelik, Titanyum), asimetrik geçiş matrisi ve ilk setup süreleri.
   - `mfg_scenario_d_due_dates_priority.json`: Teslim tarihleri, VIP/Acil öncelik ağırlıkları (`min_weighted_tardiness` optimizasyonu).
   - `mfg_scenario_e_infeasible_tight_horizon.json`: Dar horizon ve bakım nedeniyle hiçbir aralığa sığmayan iş (Negatif / Infeasible; `NO_FEASIBLE_SCHEDULE`).
   - `mfg_scenario_f_invalid_precedence_cycle.json`: Döngüsel rota hatası (`OP_1 -> OP_2 -> OP_3 -> OP_1`) (Negatif / Fail-closed; `ProblemValidationError`).
   - `mfg_scenario_g_invalid_setup_transition.json`: Eksik hazırlık geçiş matrisi (Negatif / Fail-closed; `ProblemValidationError`).
   - `manifest.json`: Senaryo kataloğu, ölçekler, beklenen durumlar ve değişmezler.
   - `README.md`: Senaryo kütüphanesi kullanım kılavuzu ve şema sözleşmesi.

2. **Python Senaryo Yükleyici ve Değişmezler Matrisi (`qit_solver/manufacturing_scenarios.py`):**
   - `get_manifest()`, `list_scenarios()`, `load_scenario()`, `load_scenario_problem()`, `get_acceptance_matrix()`.
   - Makine çakışmazlığı, operasyon önceliği, vardiya/bakım pencereleri, sıralamaya bağlı hazırlık, teslim tarihi/gecikme hesabı, optimallik kanıtı (`PROVEN_MODEL_OPTIMUM` vs `NOT_PROVEN`), baseline dokunulmazlığı ve fail-closed girdi reddi normatif olarak tanımlandı.

3. **Operatör UAT Kılavuzu (`docs/OPERATOR_UAT_GUIDE.md`):**
   - Yerel sunucu başlatma, senaryo yükleme, Gantt çizelgesi kontrolü, What-If senaryosu çalıştırma, hata/başarısızlık göstergeleri, kanıt toplama şablonu.
   - 8 maddelik uygulanabilir `NOT_RUN` insan UAT kontrol listesi.

4. **Kabul Testleri Paketi (`tests/test_p4_s1_manufacturing_scenarios.py`):**
   - 10/10 PASS: Manifest bütünlüğü, CP-SAT çözümü, bağımsız validator doğrulaması, takvim bakım çakışmazlığı, öncelik doğrulaması, asimetrik setup kontrolü, weighted tardiness hesabı, infeasible/fail-closed tespiti, API intake `/v1/solve`, Gantt/What-If baseline immutability ve CSV dışa aktarımı.

---

## 3. Doğrulanmış Test Kanıtları (P4/S1 Bağımsız Çalıştırma)

- **Hedef Dal:** `task/p4-s1-scenarios-uat` (origin/main `9bafdd4cc00b89673563f97664d162e43df3812b` tabanlı izole worktree).
- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1367 passed, 1 skipped, 2 warnings in 558.81s (9m 18s)**
  - PASS: 1367 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
- **Yeni P4/S1 Kabul Testleri:**
  - `python3 -m pytest -v tests/test_p4_s1_manufacturing_scenarios.py`: **10 passed in 2.51s (10/10 PASS)**.
- **P3 ve P4/S1 Çizelgeleme Entegrasyon Regresyonu:**
  - `python3 -m pytest -q tests/test_p3_s*.py tests/test_p4_s1_manufacturing_scenarios.py`: **106 passed in 25.07s (106/106 PASS)**.
- **Çekirdek Çizelgeleme ve Karar Regresyonu:**
  - `python3 -m pytest -q tests/test_scheduling.py tests/test_scheduling_csv_export.py tests/test_decision.py tests/test_scenario_contract.py`: **74 passed in 19.09s (74/74 PASS)**.
- **Toplam Hedef Doğrulama:** **180 test PASS / 0 FAIL / 0 SKIP** (Tam suite: **1367 PASS / 1 SKIP / 0 FAIL**).
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS** (0 boşluk veya format hatası).

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Tek Draft PR Aç:** `task/p4-s1-scenarios-uat` dalını push et ve GitHub üzerinde tek Draft PR aç. Merge yapma.
2. **Issue #86 Yorumu Ekle:** Türkçe mimari özet, dosya:satır kanıtları, test sonuçları, açık riskler ve Draft PR linkini GitHub Issue #86 yorumuna ekle.
3. **ChatGPT ve İnsan Onayı:** ChatGPT kod incelemesi (`ACCEPT/REWORK/BLOCKED`) ve insan operatör onayını bekle.
