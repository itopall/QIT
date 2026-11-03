# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P3_S2_DUE_DATES`
- **İlgili GitHub Issue:** [Issue #74](https://github.com/itopall/QIT/issues/74) (`[P3/S2] Üretim çizelgelemede teslim tarihi, gecikme cezası ve ağırlıklı amaç fonksiyonu`)
- **İlgili GitHub PR:** Taslak PR açılacak (MERGE EDİLMEYECEK; İnsan operatör onayında).
- **Temel Alınan Git Commit:** `023bc52284e4febf7592316b9c25372cf76b32c7` (`origin/main` güncel HEAD SHA — PR #73 squash merge noktası).
- **Kapsam ve Uygulama:**
  - `qit_solver/scheduling.py`: `SchedulingProblem` veri modeline `priority_weights` alanı eklendi (`priority_weight` metoduyla birlikte). Negatif ağırlıklar ve bilinmeyen işler için `ProblemValidationError` fırlatılır; sıfır ağırlık geçerlidir.
  - `solve_scheduling_cp_sat`: `config["objective"]` parametresi üzerinden `min_weighted_tardiness` ($\sum w_j \max(0, C_j - d_j)$) ve `min_total_tardiness` ($\sum \max(0, C_j - d_j)$) amaç fonksiyonları desteklendi. Gecikme amaçları seçildiğinde tüm işler için teslim tarihi zorunlu kılındı (fail-closed; eksik due date durumunda `ProblemValidationError`). Erken bitiş cezası eklenmedi.
  - `compute_exact_integer_scaling`: Float süreler, teslim tarihleri ve öncelik ağırlıkları için kayıpsız ölçekleme sağlandı. Takvimli (`machine_calendars`) modellerde bakım ve pencere kısıtlarıyla gecikme hesabı korundu.
  - `solve_scheduling_exact`: Küçük problemler için exact reference exhaustive aramasına `objective` desteği eklendi; CP-SAT ile oracle çapraz doğrulaması sağlandı.
  - `validate_scheduling_candidate`: Seçilen amaca göre bağımsız `recalculated_objective` hesaplaması, `job_tardiness`, `tardy_jobs_count`, `total_tardiness`, `weighted_tardiness` metrikleri üretimi ve bildirilen amaçla uyuşmazlıkta `OBJECTIVE_INTEGRITY_MISMATCH` fail-closed reddi sağlandı.
  - `qit_solver/intake.py`: `priority_weights` (ve `weights`/`tardiness_weights`/`job_weights` aliasları) ve yeni çizelgeleme amaçları (`min_total_tardiness`, `min_weighted_tardiness`) intake sözlüğüne eklendi.
  - `qit_solver/adapter.py`, `scheduling_service.py`, `service.py`: Çoklu çözücü orkestrasyonunda seçilen amaca göre aday değerlendirme ve sonuç üretimi sağlandı.
  - `qit_solver/api.py`, `http_worker.py`, `cli.py`: `/v1/capabilities` rotasında yeni amaçlar listelendi; `/v1/solve` ve CLI `--objective` parametreleriyle uçtan uca gecikme optimizasyonu bağlandı.
- **Doğrulanmış Test Kanıtları (2026-11-03):**
  - **Hedef Test Paketi (`tests/test_p3_s2_due_dates_tardiness.py`):** **14/14 PASS** (şema doğrulaması, negatif/bilinmeyen ret, gecikme amaçlarında eksik teslim tarihi fail-closed ret, makespan vs gecikme trade-off kanıtı, öncelik ağırlıklarının iş sırasını tersine çevirmesi kanıtı, takvimli bakım/horizon kısıtları altında gecikme, kayıpsız float scaling, bağımsız validatör ve mismatch tespiti, makespan kanıtının tardiness'a yükseltilememesi anti-elevation, exhaustive exact oracle çapraz doğrulama, API/CLI uçtan uca testleri, 10-30 iş sentetik pilot karşılaştırması).
  - **Hedef Regresyon Testleri:** **132/132 PASS** (`tests/test_p3_s2_due_dates_tardiness.py`: 14/14, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15, `tests/test_intake.py`: 41/41).
  - **Tam Regresyon:** `python3 -m pytest tests/ -q` — **1291 PASS / 1 SKIP / 0 FAIL** (586.33 s).
- **Ayrı Açık Kusur / Risk:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**).

---

## 2. Tarihsel P3/S1 Doğrulama ve Test Kanıtları (Merge Edilen PR #73 — 023bc52)

> [!NOTE]
> Bu testler bu dokümantasyon senkronizasyonu görevinde (`TASK_P2B_CANONICAL_STATE_SYNC_ISSUE67`) yeniden koşulmamıştır (`NOT_RUN`). PR #27 (`0e3f655453e75d33224401931c74fbc63f123d92`) kapsamında doğrulanıp merge edilen tarihsel test kanıtlarıdır; kalıcı normatif durum [`PROJECT_STATE.md`](PROJECT_STATE.md) Bölüm 2 altında korunmaktadır.

- **P2-B/S3 Tarihsel Tam Regresyonu (2026-11-02):** `task/TASK_P2B_S3_CSV_GANTT` dalı üzerinde `python3 -m pytest -q tests/` — **1261 PASS, 1 SKIP, 0 FAIL** (571.20 s). (SKIP: `tests/test_openai_live.py` harici canlı API).
- **P2-B/S3 Tarihsel Hedef Testleri:**
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS (Kayıpsız roundtrip desanitizasyonu, kanonik SchedulingProblem doğrulaması, eksik/mükerrer/bilinmeyen iş/makine, süre uyuşmazlığı, fail-closed ret, trusted_verified_result sınırı).
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS (Playwright Chromium headless; browser-level data integrity, fail-closed tablo gizleme ve CSV ret).
  - Hedef regresyon kontrolleri: `tests/test_scheduling.py` (46/46 PASS), `tests/test_task27ca_web.py` (1/1 PASS), `tests/test_p2b_s2_whatif_behavior_e2e.py` (22/22 PASS), `tests/test_p2a_s3_web_unit.py` (9/9 PASS), `tests/test_task20_execution.py` (13/13 PASS). Hedef toplam: 106/106 PASS.
  - Biçim ve Bütünlük: `node --check qit_solver/web/app.js` PASS, `git diff --check` PASS.
- **ChatGPT REWORK Doğrulama Bulguları (Merge Öncesi Doğrulanan 4 Madde):**
  1. *Kanonik Çözüm Doğrulama (`qit_solver/scheduling.py`):* `export_scheduling_csv` tam problem tanımı (`SchedulingProblem`) üzerinden bağımsız kanonik doğrulayıcıyı (`validate_scheduling_candidate`) çalıştırır; eksik iş, mükerrer iş, bilinmeyen iş/makine, süre uyuşmazlığında fail-closed ret; açık `trusted_verified_result=True` sınırı.
  2. *Tarayıcıda Tekil Doğrulama Hattı (`qit_solver/web/app.js`):* `extractVerifiedSchedulingRows` tek kanonik doğrulama ve veri hazırlama fonksiyonu; hem `#gantt-utilization-table` hem `formatSchedulingCSV` aynı doğrulanmış satırlardan beslenir; uyuşmazlıklarda fail-closed tablo gizleme ve CSV indirme reddi (`test_p2b_s3_browser_data_integrity_and_fail_closed_validation`).
  3. *Kayıpsız / Reversible CSV Formül Savunması:* `sanitize_csv_cell` formül önekleri (`=`, `+`, `-`, `@`, `\t`, `\r`) ve tek tırnak (`'`) ile başlayan hücrelere tek tırnak ekler; `desanitize_csv_cell` yalnızca savunma tırnağını geri alarak kayıpsız round-trip sağlar.
  4. *Kanonik Devir ve Durum:* `PROJECT_STATE.md`, `PROJECT_STATUS.md` ve ilgili handoff kayıtları PR #27 merge SHA (`0e3f655`) ile tutarlı hale getirilmiştir.

---

## 3. Kanonik Gerçekler ve M3 Durumu (PR #31 ve PR #35 Sonrası)

1. **G-M3-4A Normatif Protokol ve Dondurma Kaydı Uzlaştırması:**
   - 2026-10-15 tarihinde dondurulan normatif protokol [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](docs/m3/TRACK4_COMPARISON_PROTOCOL.md) (SHA-256 `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`) ve tarihsel dondurma kaydı [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](docs/m3/G_M3_4A_FREEZE_RECORD.md) (SHA-256 `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8`) PR #31 ile 2026-11-02'de Git'e uzlaştırılmıştır (`7f2b5d3527f17def6d27d27ed39873999bc394cd` -> `main`).
   - Erratum ve Uzlaştırma Belgesi: [`docs/m3/G_M3_4A_ERRATUM_01.md`](docs/m3/G_M3_4A_ERRATUM_01.md).
   - Bu dosyalar dokunulmazdır; bit düzeyinde SHA-256 özetleri doğrulanmış ve korunmuştur.

2. **H4.2 Açıklama Kılavuzu Durumu:**
   - [`docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md`](docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md) belgesi **PROPOSED / AWAITING_HUMAN_APPROVAL** durumundadır.
   - Belge içerisindeki D4 zorunlu telemetri kuralı, D1–D9 karar matrisi öncelik sırası, baseline tanımları ve ölçüm gürültüsü/tolerans kuralları gibi yeni normatif öneriler henüz insan operatör tarafından onaylanmamıştır; yürürlükte değildir.

3. **G-M3-4B / 896-Vaka Kıyaslama Kampanyası:**
   - Durum: **NOT_AUTHORIZED / NOT_RUN**.
   - 896-vakalık kıyaslama kampanyası kesinlikle çalıştırılmamıştır.
   - 0 Aer simülasyonu, 0 shot tüketimi, 0 QPU çağrısı, 0 ücretli API kullanımı.
   - Kuantum avantajı / kuantum hızlanması iddiası kesinlikle **YOKTUR (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**.
   - PR #31'in veya PR #35'in merge edilmiş olması Milestone M3'ün tümüyle tamamlandığı veya kapılarının kapandığı anlamına gelmez.

4. **Tarihsel M1 ve M2 Durumu:**
   - Milestone M1 ve Milestone M2 **ACCEPTED / CLOSED** durumlarını korumaktadır; tarihsel kararlar ve dondurulmuş kanıtlar geriye dönük değiştirilemez.

---

## 4. Çalışma Alanı İzolasyonu ve Korunan Ağaç

- **Temel Alınan Git Commit:** `a61a02cc5ad3ebeaf2e2e38f9ae854a89945249d` (origin/main güncel HEAD SHA — PR #68 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P3_S1_CPSAT_SCHEDULING`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-p3-s1-cpsat-scheduling`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 5. Değişiklik Yapılan Kod ve Belgeler

1. `qit_solver/scheduling.py`:
   - `solve_scheduling_cp_sat` motoru (klasik v1 ve v2 takvimli modeller).
   - OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN durumları.
2. `qit_solver/adapter.py`, `qit_solver/scheduling_service.py`, `qit_solver/optimality.py`:
   - `CPSATSolverAdapter` entegrasyonu, OPTIMAL için minting, FEASIBLE için kanıtsız `NO_PROOF` koruması.
3. `tests/test_p3_s1_cpsat_scheduling.py`:
   - 16/16 PASS (13 temel + 3 ChatGPT REWORK hedefli regresyon testi: gerçek FEASIBLE, gerçek UNKNOWN/timeout, anti-elevation & tampering koruması).
4. `SESSION_HANDOFF.md`:
   - [Pull Request #73](https://github.com/itopall/QIT/pull/73) gerçek bağlantısı, REWORK doğrulama maddeleri ve güncel durum.
5. `PROJECT_STATE.md` ve `PROJECT_STATUS.md`:
   - [Pull Request #73](https://github.com/itopall/QIT/pull/73) bağlantısı ve P3/S1 CP-SAT çizelgeleme motoru kanıtları.

---

## 6. Sıradaki Somut Adımlar ve Karar Kapıları

1. **Taslak (Draft) PR #73 Güncellemesi:** [Pull Request #73](https://github.com/itopall/QIT/pull/73) branch'ine commit ve push yapılarak güncellendi — **TAMAMLANDI**.
2. **Issue #72 REWORK Sonuç Raporu:** GitHub Issue #72 altına Türkçe sonuç ve durum raporu iletildi — **TAMAMLANDI**.
3. **İnsan Operatör İncelemesi ve Karar Kapısı:** Otomatik merge yapılmaz; insan operatör onayı beklenmektedir.
