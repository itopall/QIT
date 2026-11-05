# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S4_OPERATOR_GANTT_WHATIF`
- **İlgili GitHub Issue:** [Issue #92](https://github.com/itopall/QIT/issues/92) (`[P4/S4] Operatör Gantt/What-If iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi`)
- **İlişkili Açık Kusur / Kapı Issue'ları:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25) (`[Hata] 128 MiB HTTP çözücü sınırında 504 timeout, kaynak hatası sözleşmesini bozuyor`) — OPEN, düzeltme önerildi (P4/R1, [Issue #94](https://github.com/itopall/QIT/issues/94)): kök neden PROVEN (eager qiskit importu worker VmSize'ını ~96 MiB'e çıkarıp OpenBLAS'ın 32 MiB başlangıç tamponuna 128 MiB'de ~164 KiB pay bırakıyordu; OpenBLAS `blas_memory_alloc` ENOMEM'de çıkışsız döngüye giriyor → 30 s → 504). Lazy import sonrası 128 MiB → deterministik 507; kalan risk: uçurum 80–104 MiB'de (konfig alt sınırı 128'in altında). G3b gerçek uvicorn/TCP disconnect ile INTEGRATION_PASS (worker mock süreç ağacı; gerçek çözücü hesaplaması değil). Rapor: [`docs/reports/P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md`](docs/reports/P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md). Kapanış insan onayı sonrası.
  - [Issue #66](https://github.com/itopall/QIT/issues/66) (`[P2-B/GATE] Solver MVP pilot hazırlığı için salt okunur uçtan uca denetim`) — 11 kapı denetlendi; genel pilot hazırlık durumu: `CONDITIONAL`.
- **Aktif GitHub PR:** [Pull Request #93](https://github.com/itopall/QIT/pull/93) (`[P4/S4] Operatör Gantt/What-If iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi (#92)`) — **Aktif Taslak (Draft) PR** (ChatGPT REWORK inceleme düzeltmeleri uygulandı; MERGE EDİLMEDİ; ChatGPT ve insan mühendis incelemesi beklenir).
- **Temel Alınan Git Commit SHA:** `15b30fcb2b429e767d84dd3eeb54bc8c260712fc` (`origin/main` — PR #91 / P4/S3 merge noktası).
- **Önceki PR #93 İnceleme HEAD SHA:** `4724a20b8bc37ec1e8d2aac64acde3858cac8129` (REWORK öncesi ilk P4/S4 commit'i).
- **REWORK Kod Düzeltme Commit SHA:** `38140294966fcc09352b56efa68a738f354bca2a` (`fix(p4-s4): gercek app.js gantt zero-makespan/clamp, what-if trim girdi reddi ve PR #93 senkronizasyonu (#92)`).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #91](https://github.com/itopall/QIT/pull/91) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları (#90)`) — `main`e squash merge edildi (`15b30fcb2b429e767d84dd3eeb54bc8c260712fc`).
- **Kapsam ve Sınırlar:**
  - Localhost `127.0.0.1`, tek Uvicorn worker, en fazla 2 solver subprocess (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`), varsayılan 30s (üst sınır 120s), kanıtlanmış varsayılan 512 MiB sanal bellek limitleri korunmuştur.
  - Gerçek müşteri/ERP verisi kullanılmamıştır. Dış ağ, ücretli API, QPU ve otomatik dispatch kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (saha UAT yapılmamış gibi sunulamaz). Pilot durumu: **`CONDITIONAL`**.

---

## 2. P4/S4 Uygulanan İşler ve ChatGPT REWORK Düzeltmeleri Özeti

1. **Uçtan Uca Operatör Yolculuğu Haritalaması:**
   - Dosya yükleme -> şema/validasyon -> CP-SAT çözüm -> What-If düzenleme/karşılaştırma -> bağımsız doğrulanmış sonuç -> Gantt/CSV export -> hata ve geri alma adımları dosya:satır ve test kanıtlarıyla eşleştirildi ([`docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md`](docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md)).
   - 7 anonim/sentetik fixture (`fixtures/manufacturing_scenarios/`) üzerinde vardiya, bakım, rota, asimetrik setup, teslim tarihleri ve negatif senaryolar (infeasible, döngü, eksik setup) doğrulandı.

2. **Gantt ve What-If Kullanılabilirlik Düzeltmeleri (ChatGPT REWORK 3 Maddesinin Tamamı):**
   - **REWORK 1 — Gerçek `app.js::renderAnalysis` Üzerinden Gantt Erişilebilirlik, Zero-Makespan ve Genişlik Sınırı:**
     - `test_client_side_gantt_accessibility_and_division_by_zero` içindeki yapay `data:text/html` ve `barWidth == "1000%"` taşma testi kaldırıldı; doğrudan gerçek `local_web_server` ve gerçek `app.js::renderAnalysis` yolu üzerinden çalışacak şekilde yeniden yazıldı.
     - `app.js` içinde `maxObservedFinish` tabanlı `totalSpan` hesabı, `[0, 100]` aralığına sınırlı `calcPct` + `Math.min(100 - left, ...)` genişlik sınırı (`barWidth <= 100%`) ve `renderGanttUtilizationTable` içinde `utilization_percent` null/undefined iken `%NaN` yerine `—` üreten koruma (`utilPctStr`) eklendi.
     - 0/boş makespan ve boş makine (`sequence: []`) durumunda `NaN`/`Infinity` üretilmediği, `.gantt-empty-track` rozetinin ve `aria-label` değerinin oluştuğu, blok genişliğinin `%100`'ü aşmadığı ve klavye odaklanmasının (`focus()`) çalıştığı gerçek DOM üzerinde doğrulandı. İnsan gözüyle görsel zero-makespan doğrulaması dürüstçe `NOT_RUN` olarak işaretlendi.
   - **REWORK 2 — `runScenario` Boş/Whitespace Girdi Reddi (`trim()`) ve Gerçek DOM/Playwright Negatif Testleri:**
     - `runScenario` içinde `Number('') === 0` nedeniyle boş bırakılan `due_date` ve `setup_time` girdilerinin sessizce `0` kabul edilmesi engellendi; tüm parametreler (`due_date`, `setup_time`, `priority_weight`, `duration`, `maintenance_window` start/end, `capacity`) `String(raw).trim()` ile sayıya dönüştürülmeden önce boşluk kontrolünden geçirildi.
     - `renderDecision` içinde `typeSelect` blok kapsamı (`let typeSelect = null`) düzeltildi.
     - `test_browser_whatif_input_validation_negative_scenarios` ile gerçek tarayıcı DOM üzerinde boş string (`""`), whitespace (`"   "`), `NaN`, `Infinity`, `-Infinity`, negatif değerler, sıfırın yasak olduğu alanlar (`priority_weight=0`, `duration=0`) ve ters/eşit bakım aralıkları (`start >= end`) test edildi; istemci tarafının hatalı istekleri sunucuya göndermeden (`len(scenario_requests) == 0`) engellediği ve sunucu tarafı doğrulamanın (`HTTP 400/422`) korunduğu kanıtlandı.
   - **REWORK 3 — `SESSION_HANDOFF.md` ve Durum Belgelerinin PR #93 ile Senkronizasyonu:**
     - `SESSION_HANDOFF.md`, `PROJECT_STATE.md`, `PROJECT_STATUS.md` ve P4/S4 raporu açık olan Draft [PR #93](https://github.com/itopall/QIT/pull/93), güncel HEAD commit ve doğrulanmış test sayılarıyla senkronize edildi. Pilot hazırlık durumu `CONDITIONAL`, İnsan Operatör UAT durumu `NOT_RUN` ve Issue #25 `BLOCKED / UNRESOLVED` olarak korundu.

3. **Kontrollü Pilot Kabul Paketi:**
   - **8 UAT Senaryo Kartı:** Tek başına operatörün sahada uygulayabileceği başlangıç koşulu, adımlar, beklenen sonuç, gerçek sonuç (`NOT_RUN`), ekran görüntüsü yeri, geri alma ve onay sahibi alanlarını içeren senaryo kartları hazırlandı ([`docs/OPERATOR_UAT_GUIDE.md`](docs/OPERATOR_UAT_GUIDE.md)).
   - **PILOT_READINESS Karar Matrisi:** G1–G10 PASS, G3b (wire-level ASGI disconnect) `NOT_RUN`, G11 (İnsan UAT) `NOT_RUN`, Issue #25 `UNRESOLVED`; genel hazırlık seviyesi `CONDITIONAL` olarak korundu.
   - **Operatör Runbook:** Kurulum, başlatma, güvenli kapatma, hata kodları, geri alma ve korunan `/home/vest/QIT` ana ağacında asla komut çalıştırmama kuralı belgelendi.

---

## 3. Doğrulanmış Test Kanıtları

- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1401 passed, 1 skipped, 2 warnings in 583.19s (9m 43s)**.
  - Toplam Test: 1402
  - PASS: 1401 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — canlı API anahtarı gerektirdiği için beklenen atlama)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **P4/S4 Yeni Test Paketi (`python3 -m pytest -v tests/test_p4_s4_operator_gantt_whatif.py`):** **8 passed, 1 warning in 14.24s (8/8 PASS)**.
- **Hedef Regresyon Paketi (P4/S4, P3/S5, P4/S1, CSV export, E2E):** **84 passed, 1 warning in 110.30s (84/84 PASS)**.
  - `tests/test_p4_s4_operator_gantt_whatif.py`: 8/8 PASS.
  - `tests/test_p3_s5_gantt_whatif.py`: 19/19 PASS.
  - `tests/test_p4_s1_manufacturing_scenarios.py`: 10/10 PASS.
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS.
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS.
  - `tests/test_p2b_s2_whatif_behavior_e2e.py`: 22/22 PASS.
- **Biçim ve Bütünlük:**
  - `node --check qit_solver/web/app.js`: **PASS (temiz)**.
  - `git diff --check origin/main`: **PASS (0 hata, temiz)**.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Tek İzole Worktree ve Dal:** Geliştirme `/home/vest/QIT-worktrees/task-p4-s4-operator-gantt-whatif` worktree'sinde `task/p4-s4-operator-gantt-whatif` dalında güncellendi.
2. **Aktif Taslak PR #93:** Güncel commitler `origin/task/p4-s4-operator-gantt-whatif` dalına push edildi ve [PR #93](https://github.com/itopall/QIT/pull/93) üzerinde kanıtlar paylaşıldı. **Main'e doğrudan push veya PR merge yapılmaz.**
3. **ChatGPT ve İnsan Operatör İncelemesi:** ChatGPT yeniden incelemesini ve insan mühendis UAT onayını bekle.
