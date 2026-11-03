# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P3_S2_DUE_DATES`
- **İlgili GitHub Issue:** [Issue #74](https://github.com/itopall/QIT/issues/74) (`[P3/S2] Üretim çizelgelemede teslim tarihi, gecikme cezası ve ağırlıklı amaç fonksiyonu`)
- **İlgili GitHub PR:** [Pull Request #75](https://github.com/itopall/QIT/pull/75) (`task/TASK_P3_S2_DUE_DATES`) — **Aktif Taslak (Draft) PR** (ChatGPT REWORK incelemesinde; MERGE EDİLMEDİ).
- **Temel Alınan Git Commit:** `023bc52284e4febf7592316b9c25372cf76b32c7` (`origin/main` güncel HEAD SHA — PR #73 squash merge noktası).
- **Kapsam ve Uygulama:**
  - `qit_solver/scheduling.py`: `SchedulingProblem` veri modeline `priority_weights` alanı eklendi (`priority_weight(job)` ve `due_date(job)` metodlarıyla birlikte). Negatif ağırlıklar ve bilinmeyen işler için `ProblemValidationError` fırlatılır; sıfır ağırlık geçerlidir.
  - `solve_scheduling_cp_sat`: Açık amaç seçimiyle `min_weighted_tardiness` ($\sum w_j \max(0, C_j - d_j)$) ve `min_total_tardiness` ($\sum \max(0, C_j - d_j)$) amaç fonksiyonları modellendi. `AddMaxEquality` ile $T_j = \max(0, C_j - d_j)$ kesin eşitliği sağlandı. Gecikme amaçları seçildiğinde tüm işler için teslim tarihi zorunlu kılındı (fail-closed; eksik due date durumunda `ProblemValidationError`). Erken bitiş cezası eklenmedi.
  - `compute_exact_integer_scaling`: Float süreler, teslim tarihleri ve öncelik ağırlıkları için kayıpsız ölçekleme sağlandı. Takvimli (`machine_calendars`) modellerde bakım ve horizon pencereleri altında gecikme hesabı korundu.
  - `solve_scheduling_exact`: Küçük problemler için exact reference exhaustive aramasına `objective` desteği eklendi; CP-SAT ile oracle çapraz doğrulaması sağlandı.
  - `validate_scheduling_candidate`: Seçilen amaca göre bağımsız `recalculated_objective` hesaplaması, `job_tardiness`, `tardy_jobs_count`, `total_tardiness`, `weighted_tardiness` metrikleri üretimi ve bildirilen amaçla uyuşmazlıkta `OBJECTIVE_INTEGRITY_MISMATCH` fail-closed reddi sağlandı.
  - `qit_solver/intake.py`: `priority_weights` (ve `weights`/`tardiness_weights`/`job_weights` aliasları) ve yeni çizelgeleme amaçları (`min_total_tardiness`, `min_weighted_tardiness`) intake sözlüğüne eklendi.
  - `qit_solver/api.py`: `/v1/capabilities` rotasında yeni amaçlar listelendi; `/v1/solve` ve `/v1/solve-intake` uçlarında üst seviye `objective` ile `cp_sat.objective` çelişkisinde fail-closed HTTP 400 `INVALID_REQUEST` ret uygulandı; uyumlu amaç seçiminde tekil amaç uçtan uca korundu.
  - `qit_solver/scheduling_service.py`: Çoklu çözücü orkestrasyonunda çelişkili amaç seçiminde fail-closed `SolverExecutionError` sağlandı; aday değerlendirme ve sonuç üretiminde seçilen amaç tekil olarak korundu.
  - `qit_solver/optimality.py` & `qit_solver/http_worker.py`: `optimality_scope` ve `proof_status` seçilen amaca duyarlı hale getirildi; makespan kanıtının tardiness için yükseltilmesini engelleyen anti-elevation korundu.
- **Doğrulanmış Test Kanıtları (2026-11-03):**
  - **Hedef Test Paketi (`tests/test_p3_s2_due_dates_tardiness.py`):** **17/17 PASS** (şema doğrulaması, negatif/bilinmeyen ret, gecikme amaçlarında eksik teslim tarihi fail-closed ret, makespan vs gecikme trade-off kanıtı, öncelik ağırlıklarının iş sırasını tersine çevirmesi kanıtı, takvimli bakım/horizon kısıtları altında gecikme, kayıpsız float scaling, bağımsız validatör ve mismatch tespiti, makespan kanıtının tardiness'a yükseltilememesi anti-elevation, exhaustive exact oracle çapraz doğrulama, API/CLI uçtan uca testleri, 10-30 iş sentetik pilot karşılaştırması, API fail-closed çelişkili amaç reddi ve amaç korunumu).
  - **Hedef Regresyon Testleri:** **135/135 PASS** (`tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15, `tests/test_intake.py`: 41/41).
  - **Tam Regresyon:** `python3 -m pytest tests/ -q` — **1294 PASS / 1 SKIP / 0 FAIL** (534.53 s).
- **Ayrı Açık Kusur / Risk:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**).

---

## 2. ChatGPT REWORK İnceleme ve Düzeltme Bulguları (PR #75)

1. **API Üst Seviye `objective` ve `cp_sat.objective` Çelişki Denetimi (`qit_solver/api.py`):**
   - `_cp_sat_config` içinde `objective` geçerli bir anahtar olarak eklendi ve boş olmayan dize doğrulaması sağlandı.
   - `_solve_options` içinde üst seviye `objective` ile `cp_sat.objective` çeliştiğinde fail-closed HTTP 400 `INVALID_REQUEST` fırlatıldı (`Conflicting objectives specified`).
   - Uyumlu amaç seçiminde (örn. `min_total_tardiness` ve alias `total_tardiness`) veya tek bir yerde belirtildiğinde kanonik amaç çözücüye ve sonuca aktarıldı.
   - Programatik çağrılar için `qit_solver/scheduling_service.py` içinde de çelişkili amaç tespitinde `SolverExecutionError` ile fail-closed ret getirildi.

2. **CP-SAT Gecikme Optimizasyonu Kesin Modelleme (`qit_solver/scheduling.py`):**
   - Klasik ve takvimli CP-SAT modellerinde gecikme değişkenleri `AddMaxEquality(t_var, [diff_var, zero_const])` ile kesin eşitlik olarak bağlandı. Ara / FEASIBLE çözümlerde gevşek değişken uyuşmazlığı tamamen engellendi.
   - Üretilen aday çözümün raporlanan amacı, fiziksel çizelgenin bağımsız validator tarafından yeniden hesaplanan değeriyle birebir eşitlendi (`OBJECTIVE_INTEGRITY_MATCH`).

3. **Amaç Seçiminin Uçtan Uca Korunumu (Solver -> Validator -> Evidence & Optimality Proof):**
   - `qit_solver/optimality.py` içinde `optimality_scope` fonksiyonu seçilen amaca duyarlı kılındı. Gecikme amaçlarında `due_dates` ve `priority_weights` zorunlu kısıtlar arasına eklendi.
   - `proof_status` içinde sonuç ile validator amaç uyuşmazlığı durumunda `NO_PROOF` dönmesi garanti edildi; makespan kanıtının tardiness optimalliğine yükseltilememesi güvenceye alındı.

4. **SESSION_HANDOFF.md ve Durum Belgeleri Düzeltmesi:**
   - Gerçek [Pull Request #75](https://github.com/itopall/QIT/pull/75) bağlantısı eklendi.
   - Önceki görevlerden (P2-B/S3 ve P3/S1) kalan yanıltıcı başlıklar, yanlış branch/worktree yolları ve kopyalanmış metinler temizlendi.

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

- **Temel Alınan Git Commit:** `023bc52284e4febf7592316b9c25372cf76b32c7` (`origin/main` güncel HEAD SHA — PR #73 squash merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P3_S2_DUE_DATES`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-p3-s2-due-dates`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 5. Değişiklik Yapılan Kod ve Belgeler

1. `qit_solver/scheduling.py`:
   - `priority_weights` veri modeli ve doğrulama yardımcıları.
   - `solve_scheduling_cp_sat` `AddMaxEquality` ile gecikme minimizasyonu ve hedef doğruluğu.
   - `validate_scheduling_candidate` bağımsız gecikme metrikleri ve bütünlük denetimi.
2. `qit_solver/api.py`:
   - `_cp_sat_config` ve `_solve_options` fail-closed çelişkili amaç reddi.
   - `/v1/capabilities` ve `/v1/solve` uçtan uca amaç orkestrasyonu.
3. `qit_solver/scheduling_service.py`, `qit_solver/optimality.py`, `qit_solver/http_worker.py`:
   - Amaç çelişki koruması, `optimality_scope` amaç duyarlılığı, kanıt anti-elevation güvencesi.
4. `tests/test_p3_s2_due_dates_tardiness.py`:
   - 17/17 PASS (temel senaryolar, çelişkili amaç fail-closed API/service testleri, uçtan uca amaç korunumu regresyonu, pilot benchmark).
5. `SESSION_HANDOFF.md`, `PROJECT_STATE.md`, `PROJECT_STATUS.md`:
   - PR #75 gerçek bağlantısı, REWORK maddeleri ve kanonik güncellemeler.

---

## 6. Sıradaki Somut Adımlar ve Karar Kapıları

1. **Taslak (Draft) PR #75 Güncellemesi:** [Pull Request #75](https://github.com/itopall/QIT/pull/75) branch'ine commit ve push yapılarak güncellendi — **TAMAMLANDI**.
2. **Issue #74 REWORK Sonuç Raporu:** GitHub Issue #74 altına Türkçe sonuç ve test raporu yorumlandı — **TAMAMLANDI**.
3. **İnsan Operatör İncelemesi ve Karar Kapısı:** Otomatik merge yapılmaz; insan operatör onayı beklenmektedir.
