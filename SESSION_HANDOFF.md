# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S2_SCALE_BENCHMARKS`
- **İlgili GitHub Issue:** [Issue #88](https://github.com/itopall/QIT/issues/88) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları`)
- **İlgili GitHub PR:** [Pull Request #89](https://github.com/itopall/QIT/pull/89) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları (#88)`) — **Aktif Taslak (Draft) PR** (ChatGPT REWORK inceleme düzeltmeleri uygulandı; MERGE EDİLMEDİ).
- **Temel Alınan Git Commit:** `d02b0753a903f73bcb429aa98c898937a12c00bc` (`origin/main` güncel HEAD SHA — P4/S1 PR #87 merge noktası).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #87](https://github.com/itopall/QIT/pull/87) (`[P4/S1] Gerçekçi sentetik üretim senaryoları, deterministik kabul testleri ve operatör UAT hazırlığı (#86)`) — `main`e merge edildi.
- **Kapsam ve Sınırlar:**
  - Gerçek ERP entegrasyonu veya canlı fabrika verisi **KULLANILMAMIŞTIR**. Tüm senaryolar deterministik, anonimleştirilmiş ve sentetiktir (`SYNTHETIC_DETERMINISTIC_P4_S2`).
  - M3/H4.2/QPU/ücretli API çağrıları, otomatik dispatch, ERP yazma, bulut/multiuser kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - Ayrı açık kusurlar: [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 timeout) ve [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL) açık kalmaya devam eder.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (saha UAT hazırlığı açık kalmaya devam eder).

---

## 2. ChatGPT REWORK Düzeltmeleri Uygulama Özeti (4 Maddenin Tamamı)

1. **Bellek Telemetrisi ve Kaynak Sınırları Ayrımı (`qit_solver/scale_benchmark.py`):**
   - `peak_rss_mb` ve `process_max_rss_mb` alanları ile telemetrinin Python sürecinin kümülatif en yüksek bellek kullanımı (`ru_maxrss`) olduğu `PROCESS_CUMULATIVE_HIGH_WATER_MARK` olarak açıkça etiketlendi.
   - Tek süreçli benchmark koşusunda koşu başına izole RSS tahsisatı `per_run_rss_status="NOT_AVAILABLE"` olarak kaydedildi.
   - Depoda belirtilen 512 MiB `RLIMIT_AS` sanal adres alanı sınırının HTTP çözücü alt-süreç worker mimarisi (`qit_solver/sub_process_executor.py`, `tests/test_task20_execution.py`) için geçerli olduğu, bu bağımsız benchmark yürütücüsüne uygulanmadığı ve RSS (fiziksel yerleşik sayfalar) ile RLIMIT_AS (sanal adres alanı) kavramlarının birbirine karıştırılmaması gerektiği raporda, ortam bilgisinde ve dokümanlarda netleştirildi.
   - Ham JSON (`reports/p4_s2_scale_benchmark.json`), CSV (`reports/p4_s2_scale_benchmark.csv`) ve Markdown (`reports/p4_s2_scale_benchmark.md`) raporları yeniden üretildi.

2. **Anti-Elevation Testinin Zorunlu Hale Getirilmesi (`tests/test_p4_s2_scale_benchmarks.py`):**
   - Eski `test_feasible_anti_elevation_guarantee` testindeki sessiz geçmeye yol açabilecek koşullu `if res.solver_status == "FEASIBLE"` bloğu kaldırıldı.
   - 3 kademeli deterministik güvence eklendi:
     a) `test_feasible_anti_elevation_guarantee_controlled_candidate`: Doğrulanmış `FEASIBLE` adayında `validation_status == "VALID"` olsa dahi `proven_optimality_status` değerinin strictly `"NOT_PROVEN"` ve ASLA `"PROVEN_MODEL_OPTIMUM"` olamayacağı doğrudan doğrulandı.
     b) `test_feasible_anti_elevation_guarantee_harness`: Monkeypatch ile kontrollü FEASIBLE dönen çözücünün benchmark harness'ı üzerinde anti-elevation güvencesini eksiksiz işlettiği doğrulandı.
     c) `test_feasible_anti_elevation_guarantee_live`: Büyük örnek ve dar bütçe altında gerçek çözücünün `FEASIBLE` dönmesi `assert res.solver_status == "FEASIBLE"` ile zorunlu sınandı.

3. **Oracle Bağımsızlığı, Ortak Hata Yüzeyleri ve Ölçek Sınırları:**
   - `evaluate_oracle` ve ilgili dokümanlarda algoritma bağımsızlığı (türevsiz exhaustive permütasyon/atama araması vs CP-SAT kısıt programlama) belgelendi.
   - İki motorun ortak girdi ayrıştırıcı (`parse_problem_dict` / `SchedulingProblem`) ve çözüm validatörünü (`validate_scheduling_candidate`) paylaştığı ortak hata yüzeyleri açıkça belirtildi.
   - Exhaustive aramanın $O(J! \cdot M^J)$ karmaşıklığı nedeniyle `EXACT_SAFETY_BOUND=250,000` ile sınırlandığı, "15/15 MATCH" sonucunun yalnızca desteklenen küçük sentetik modeller (4-5 iş, 1-2 makine) için geçerli olduğu ve üretim ölçeğindeki CP-SAT sonuçları için doğruluk kanıtı teşkil etmediği açıklandı.

4. **Benchmark Rapor Tutarlılığı, Validasyon Ayrımı ve LaTeX Biçimlendirmesi:**
   - Negatif `VALIDATION_ERROR` durumları için raporda daha önce görünen "100% VALID" ifadesi düzeltilerek `INPUT_REJECTED (FAIL-CLOSED)` yapıldı; `INFEASIBLE` için `N/A (PROVEN_INFEASIBLE)` olarak ayrıldı.
   - Rapor tablosundaki bellek sütunu `Süreç Tepe RSS (MiB)*` olarak adlandırıldı ve kümülatif yapıyı açıklayan dipnot eklendi.
   - PR açıklamasındaki bozuk `825693` gap LaTeX biçimlendirmesi `$$\Delta = Z - B, \quad \Delta_{\%} = \frac{Z - B}{Z} \times 100\% \quad (Z > 0)$$` biçiminde düzeltildi.
   - CSV dosyasında `git diff --check` hatasına yol açan satır sonu karakterleri LF terminatörüyle temizlendi.

---

## 3. Doğrulanmış Test Kanıtları (P4/S2 REWORK Sonrası)

- **Hedef Dal:** `task/88-cpsat-scale-benchmarks` (origin/main `d02b0753a903f73bcb429aa98c898937a12c00bc` tabanlı izole worktree `/home/vest/QIT-worktrees/task-88-cpsat-scale-benchmarks`).
- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1383 passed, 1 skipped, 2 warnings in 563.35s (9m 23s)**
  - PASS: 1383 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Yeni P4/S2 Benchmark Testleri:**
  - `python3 -m pytest -v tests/test_p4_s2_scale_benchmarks.py`: **16 passed in 0.68s (16/16 PASS)** (status-agnostic canlı test denetimi eklendi; flakiness engellendi).
- **P3 ve P4 Çizelgeleme Entegrasyon Paketi:**
  - `python3 -m pytest -q tests/test_p3_s*.py tests/test_p4_s1_manufacturing_scenarios.py tests/test_p4_s2_scale_benchmarks.py`: **122 passed, 1 warning in 20.70s (122/122 PASS)**.
- **Çekirdek Çizelgeleme ve Karar Regresyonu:**
  - `python3 -m pytest -q tests/test_scheduling.py tests/test_scheduling_csv_export.py tests/test_decision.py tests/test_scenario_contract.py`: **74 passed, 1 warning in 14.73s (74/74 PASS)**.
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS (0 hata, temiz)**.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Taslak PR #89'u Güncelle:** Düzeltmeleri `task/88-cpsat-scale-benchmarks` dalına commit edip push yap. PR açıklamasındaki LaTeX formülünü güncelle. Merge yapma.
2. **Issue #88 ve PR #89 Yorumu Ekle:** Türkçe mimari özet, REWORK 4 madde yanıtları, tam test paketi (1383 PASS) ve güncel benchmark kanıtlarını ekle.
3. **ChatGPT ve İnsan Onayı:** ChatGPT yeniden incelemesi (`ACCEPT/REWORK/BLOCKED`) ve insan operatör onayını bekle.
