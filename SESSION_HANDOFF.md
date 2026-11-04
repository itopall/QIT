# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4S0_SYNC`
- **İlgili GitHub Issue:** [Issue #84](https://github.com/itopall/QIT/issues/84) (`[P4/S0] P3 kapanış denetimi, kanonik senkronizasyon ve P4 yol haritası`)
- **İlgili GitHub PR:** Draft PR açılacak (`task/TASK_P4S0_SYNC` dalı üzerinden; otomatik merge YASAK).
- **Temel Alınan Git Commit:** `9948a6594380afdccf7fdee0c69c8456d350e108` (`origin/main` güncel HEAD SHA).
- **Tamamlanan ve Kapanan P3 PR Zinciri (origin/main):**
  - [Pull Request #73](https://github.com/itopall/QIT/pull/73) (`task/TASK_P3_S1_CPSAT_SCHEDULING`): **MERGED** (`023bc52284e4febf7592316b9c25372cf76b32c7`). Issue #72 kapatıldı.
  - [Pull Request #75](https://github.com/itopall/QIT/pull/75) (`task/TASK_P3_S2_DUE_DATES`): **MERGED** (`e8f26736d9274971baa5551c2eb1c0b50d5d6e64`). Issue #74 kapatıldı.
  - [Pull Request #77](https://github.com/itopall/QIT/pull/77) (`docs/76-technical-references`): **MERGED** (`b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`). Issue #76 kapatıldı.
  - [Pull Request #79](https://github.com/itopall/QIT/pull/79) (`task/p3-s3-multi-operation`): **MERGED** (`a4a63e4630bce629f15dfae3f351d53d44cfb616`). Issue #78 kapatıldı.
  - [Pull Request #81](https://github.com/itopall/QIT/pull/81) (`task/p3-s4-setup-times`): **MERGED** (`0de1ab93ef9163d7f51eab79b96fd5578695411c`). Issue #80 kapatıldı.
  - [Pull Request #83](https://github.com/itopall/QIT/pull/83) (`task/p3-s5-gantt-whatif`): **MERGED** (`9948a6594380afdccf7fdee0c69c8456d350e108`). Issue #82 kapatıldı.
- **P3 Kapanış Durumu:** P3/S1–S5 işlevsel kapsamı tamamlanmış ve `origin/main`e merge edilmiştir. Kanonik durum belgelerinin (`PROJECT_STATE.md`, `SESSION_HANDOFF.md`, `PROJECT_STATUS.md`, `README.md`) GitHub gerçek durumuyla tam eşitlenmesi bu görevde (P4/S0) sağlanmıştır.
- **P4 Yol Haritası (Sıralı Aşamalar):**
  1. *P4/S0 — P3 Kapanış ve Kanonik Senkronizasyon (Aktif):* main SHA, PR #83 kapanışı, P3/S1–S5 test/proof/validator envanteri, kök durum/handoff/README belgelerinin eşitlenmesi.
  2. *P4/S1 — Gerçekçi Üretim Verisi ve Kabul Senaryoları:* Anonimleştirilmiş deterministik test fixture; vardiya takvimleri, planlı bakım, çok aşamalı rotalar, makine/aile hazırlık süreleri, teslim tarihleri ve sıkışık/infeasible durumlar; pilot operatör UAT.
  3. *P4/S2 — Ölçek, Performans ve Çözüm Kalitesi:* Küçük örneklerde kesin referans oracle ile kıyaslama; büyük ölçekte CP-SAT süre, bellek, optimality gap ve tekrarlanabilir benchmark; FEASIBLE ≠ OPTIMAL ayrımı.
  4. *P4/S3 — Pilot Güvenilirliği ve Kaynak İzolasyonu:* Issue #25 kök neden analizi, timeout/500/507 hata sözleşmesi, yük altında 503 davranışı, fail-closed mekanizmaları, CSV formül enjeksiyonu ve XSS savunması; Issue #66 pilot kapısı için kanıt.
  5. *P4/S4 — Operatör İş Akışı ve Kontrollü Pilot:* Gerçek operatör kullanım senaryoları, interaktif Gantt ve What-If ergonomisi, güvenli dışa aktarım, kurulum ve geri alma prosedürleri.
- **Ayrı Açık Kusurlar / Riskler:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**).
  - [Issue #66](https://github.com/itopall/QIT/issues/66): Solver MVP pilot dağıtım hazırlığı koşullu (**CONDITIONAL**; yalnızca yerel Linux, tek worker, 512 MiB limitlerinde doğrulanmış).

---

## 2. Doğrulanmış Test Kanıtları (P4/S0 Bağımsız Çalıştırma)

- **Hedef Dal:** `task/TASK_P4S0_SYNC` (origin/main `9948a6594380afdccf7fdee0c69c8456d350e108` tabanlı)
- **Merge Sonrası Tam Test Paketi (`python3 -m pytest -q tests/`):** **1357 passed, 1 skipped, 2 warnings in 826.90s (13m 46s)**
  - PASS: 1357 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Hedef Regresyon Test Paketi (P3/S1–S5):** **176/176 PASS** (71.22 s)
  - `tests/test_p3_s5_gantt_whatif.py`: 19/19 PASS (çok operasyonlu rotalarla Gantt analizi, setup ve maintenance pencereleri, due date ve tardiness hesaplamaları, baseline dokunulmazlığı, bakım pencereleri korumu, 6 tip What-If senaryosu, fail-closed sayısal ve takvim sınırları, anti-elevation güvencesi).
  - `tests/test_p3_s4_setup_times.py`: 19/19 PASS (asimetrik setup süreleri, aile bazlı geçişler, AddCircuit alt-tursuz model, ilk iş hazırlık süresi, bakım çakışmazlığı, anti-elevation).
  - `tests/test_p3_s3_multi_operation.py`: 19/19 PASS (3-4 aşamalı iş rotaları, DFS döngü tespiti, operasyon öncelikleri, NewOptionalIntervalVar/AddNoOverlap, geriye dönük tek operasyon uyumluluğu).
  - `tests/test_p3_s2_due_dates_tardiness.py`: 17/17 PASS (due date, priority weights, min_total_tardiness, min_weighted_tardiness, integer scaling, bağımsız validator gecikme ve objektif denetimi).
  - `tests/test_p3_s1_cpsat_scheduling.py`: 16/16 PASS (CP-SAT paralel makine çözücü, available/maintenance takvim pencereleri, horizon, PROVEN_OPTIMAL kanıtı, FEASIBLE ve UNKNOWN durumlarında anti-elevation).
  - `tests/test_scheduling.py`: 46/46 PASS (çekirdek çizelgeleme kısıtları, girdi doğrulama, adverseryal aday retleri).
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS (RFC 4180 çift tırnak, UTF-8 BOM, formül ve apostrof korumalı çift yönlü desanitizasyon, SchedulingProblem doğrulayıcısı).
  - `tests/test_decision.py`: 9/9 PASS (karar motoru analizi, What-If senaryoları, dekompozisyon, Playwright tarayıcı testi).
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS (Playwright Chromium headless; formül korumalı operasyonel CSV indirme, Gantt tablosu, bayat veri temizliği).
- **Playwright E2E Doğrulaması (`tests/test_p2b_s2_whatif_behavior_e2e.py`):** **22/22 PASS** (146.86 s; interaktif hücre düzenleme, What-If çözümü ve baseline korunumunun gerçek tarayıcıda kanıtı).
- **Güvenlik ve Alt-Süreç İzolasyonu (`tests/test_task20_execution.py`):** **13/13 PASS** (6.04 s; 512 MiB sanal bellek tavanı, 30s/120s süre sınırı, 2 aktif süreç tavanı, fail-closed hata haritalama).
- **Biçim ve Bütünlük:** `node --check qit_solver/web/app.js` (PASS), `node --check qit_solver/web/scenario_contract.js` (PASS), `git diff --check` (PASS).

---

## 3. Çalışma Alanı İzolasyonu ve Korunan Ağaç

- **Temel Alınan Git Commit:** `9948a6594380afdccf7fdee0c69c8456d350e108` (`origin/main` HEAD SHA).
- **Aktif Çalışma Dalı:** `task/TASK_P4S0_SYNC`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-p4s0-sync`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 4. Değişiklik Yapılan Belgeler

1. `PROJECT_STATE.md`: `origin/main` HEAD SHA `9948a6594380afdccf7fdee0c69c8456d350e108` olarak güncellendi; P3/S4 ve P3/S5 `ACCEPTED / MERGED` olarak işlendi; bağımsız test kanıtları (176 regresyon, 22 Playwright, 13 task20) eklendi; P4 yol haritası (P4/S0–S4) tanımlandı; güvenlik sınırları ve kuantum avantajı yok kuralı korundu.
2. `SESSION_HANDOFF.md`: Aktif görev `TASK_P4S0_SYNC` (Issue #84) olarak yapılandırıldı; P3/S1–S5 birleşme zinciri özetlendi; P4/S0–S4 yol haritası eklendi; test kanıtları ve korunan ağaç durumu belgelendi.
3. `PROJECT_STATUS.md`: P3/S5 tamamlandı (`[x]`) olarak işaretlendi; aktif P4/S0 görevi eklendi; açık kusurlar (Issue #25, #66) korundu; P4 yol haritası maddesi eklendi.
4. `README.md`: Paralel makine çizelgeleme bölümünde P3 ile eklenen yetenekler (CP-SAT çözücüsü, `min_total_tardiness` ve `min_weighted_tardiness` amaç fonksiyonları, teslim tarihleri, öncelik ağırlıkları, çok operasyonlu rotalar, sıralamaya bağlı hazırlık süreleri, etkileşimli Gantt ve 6 tip What-If senaryosu) belgelendi.

---

## 5. Sıradaki Somut Adımlar ve Karar Kapıları

1. **Commit & Push:** İzole worktree içindeki değişiklikler `task/TASK_P4S0_SYNC` dalına commit edilerek `origin`e push edilir.
2. **Draft PR Oluştur:** `gh pr create --draft` ile taslak PR açılır. Asla otomatik merge (`gh pr merge` / `--auto-merge`) çalıştırılmaz.
3. **Issue #84 Raporu:** GitHub Issue #84 altına test kanıtlarını, kanonik belge farklarını ve PR linkini içeren Türkçe durum raporu iletilir.
4. **ChatGPT İncelemesi ve İnsan Operatör Onayı:** PR taslak olarak açık tutulur, ChatGPT incelemesine sunulur ve insan operatör onayı beklenir.
5. **P4/S1 Kapısı:** P4/S0 onaylandıktan sonra P4/S1 (Gerçekçi Üretim Verisi) aşamasına geçilir.
