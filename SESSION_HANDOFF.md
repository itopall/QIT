# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S2_SCALE_BENCHMARKS`
- **İlgili GitHub Issue:** [Issue #88](https://github.com/itopall/QIT/issues/88) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları`)
- **İlgili GitHub PR:** Draft PR açılacak (`task/88-cpsat-scale-benchmarks` dalı üzerinden; tek izole worktree `/home/vest/QIT-worktrees/task-88-cpsat-scale-benchmarks`, otomatik merge YASAK).
- **Temel Alınan Git Commit:** `d02b0753a903f73bcb429aa98c898937a12c00bc` (`origin/main` güncel HEAD SHA — P4/S1 PR #87 merge noktası).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #87](https://github.com/itopall/QIT/pull/87) (`[P4/S1] Gerçekçi sentetik üretim senaryoları, deterministik kabul testleri ve operatör UAT hazırlığı (#86)`) — `main`e merge edildi.
- **Kapsam ve Sınırlar:**
  - Gerçek ERP entegrasyonu veya canlı fabrika verisi **KULLANILMAMIŞTIR**. Tüm senaryolar deterministik, anonimleştirilmiş ve sentetiktir (`SYNTHETIC_DETERMINISTIC_P4_S2`).
  - M3/H4.2/QPU/ücretli API çağrıları, otomatik dispatch, ERP yazma, bulut/multiuser kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - Ayrı açık kusurlar: [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 timeout) ve [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL) açık kalmaya devam eder.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (saha UAT hazırlığı açık kalmaya devam eder).

---

## 2. P4/S2 Uygulama Özeti

1. **Benchmark Harness & Deterministik Jeneratör (`qit_solver/scale_benchmark.py`):**
   - 5 ölçek katmanı (`small`, `medium`, `large`, `infeasible`, `invalid`), 3 farklı seed (42, 101, 20261104) ve 2 bütçe profili (`tight`=0.5s, `standard`=5.0s).
   - Gerçek duvar saati (`wall_clock_seconds`), CPU kullanıcı/sistem süresi (`cpu_user_seconds`, `cpu_system_seconds`) ve Linux tepe RSS bellek kullanımı (`peak_rss_mb`) ölçümü.
   - Tek komutla tekrarlanabilir koşu betiği: `python3 scripts/run_p4_s2_scale_benchmarks.py` veya `python3 -m qit_solver.scale_benchmark`.

2. **Bağımsız Oracle Çapraz Doğrulaması:**
   - Küçük ölçekli tek operasyonlu problemlerde (4-5 iş, 2 makine), CP-SAT sonuçları bağımsız kesin referans exhaustive arama motoru (`solve_scheduling_exact`) ile karşılaştırıldı.
   - **15 / 15** desteklenen senaryoda **%100 tam eşleşme (`MATCH`)** kanıtlandı.
   - Çok operasyonlu rotalar (`multi_op`) ve arama uzayı güvenlik sınırını (`EXACT_SAFETY_BOUND=50000`) aşan durumlarda açıkça `NOT_SUPPORTED` raporlandı; sahte eşdeğerlik iddia edilmedi.
   - Matematiksel imkânsızlık (`infeasible`) durumunda hem CP-SAT (`NO_FEASIBLE_SCHEDULE`) hem Oracle (`NO_FEASIBLE_SCHEDULE`) uyuştu (`MATCH`).

3. **FEASIBLE ≠ OPTIMAL ve Minimizasyon Gap Sözleşmesi:**
   - Minimizasyon boşluk formülü normatif olarak uygulandı:
     $$\Delta = Z - B, \quad \Delta_{\%} = \frac{Z - B}{Z} \times 100\% \quad (Z > 0)$$
   - `OPTIMAL` durumunda gap = 0.0, gap_percent = 0.0%.
   - `FEASIBLE` durumunda en iyi sınır $B \le Z$ ve pozitif gap korundu.
   - Sınır bulunamadığında veya imkânsız/hata durumunda asla uydurulmadı; `NOT_AVAILABLE` olarak kaydedildi.
   - **Anti-Elevation Güvencesi:** `FEASIBLE` çözümler bağımsız geçerlilik (`VALID`) alsa dahi asla `PROVEN_MODEL_OPTIMUM` seviyesine yükseltilemez; kanıt statüsü `NOT_PROVEN` olarak tutulur.

4. **Kabul ve Regresyon Test Paketi (`tests/test_p4_s2_scale_benchmarks.py`):**
   - 11/11 PASS (deterministik jeneratör, oracle doğruluğu, kapsam dışı durumlar, bound/gap kuralları, anti-elevation, negatif veri reddi, CSV/JSON şema ve rapor bütünlüğü).

5. **Ham Kanıt Belgeleri ve Raporlama:**
   - `reports/p4_s2_scale_benchmark.json`: 96 adet gerçek çalıştırmanın tam parametre ve telemetri dökümü.
   - `reports/p4_s2_scale_benchmark.csv`: Analiz edilebilir tablosal döküm.
   - `reports/p4_s2_scale_benchmark.md`: Yönetici ve teknik özet raporu.

---

## 3. Doğrulanmış Test Kanıtları (P4/S2 Bağımsız Çalıştırma)

- **Hedef Dal:** `task/88-cpsat-scale-benchmarks` (origin/main `d02b0753a903f73bcb429aa98c898937a12c00bc` tabanlı izole worktree `/home/vest/QIT-worktrees/task-88-cpsat-scale-benchmarks`).
- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1378 passed, 1 skipped, 2 warnings in 550.59s (9m 10s)**
  - PASS: 1378 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Yeni P4/S2 Benchmark Testleri:**
  - `python3 -m pytest -v tests/test_p4_s2_scale_benchmarks.py`: **11 passed in 0.61s (11/11 PASS)**.
- **P3 ve P4 Çizelgeleme Entegrasyon Paketi:**
  - `python3 -m pytest -q tests/test_p3_s*.py tests/test_p4_s1_manufacturing_scenarios.py tests/test_p4_s2_scale_benchmarks.py`: **117 passed in 20.20s (117/117 PASS)**.
- **Çekirdek Çizelgeleme ve Karar Regresyonu:**
  - `python3 -m pytest -q tests/test_scheduling.py tests/test_scheduling_csv_export.py tests/test_decision.py tests/test_scenario_contract.py`: **74 passed in 14.32s (74/74 PASS)**.
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS**.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Tek Draft PR Aç:** `task/88-cpsat-scale-benchmarks` dalını push et ve GitHub üzerinde tek Draft PR aç. Merge yapma.
2. **Issue #88 Yorumu Ekle:** Türkçe mimari özet, dosya:satır kanıtları, test ve benchmark sonuçları, açık riskler ve Draft PR linkini GitHub Issue #88 yorumuna ekle.
3. **ChatGPT ve İnsan Onayı:** ChatGPT kod incelemesi (`ACCEPT/REWORK/BLOCKED`) ve insan operatör onayını bekle.
