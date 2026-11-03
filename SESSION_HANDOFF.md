# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P3_S1_CPSAT_SCHEDULING`
- **İlgili GitHub Issue:** [Issue #72](https://github.com/itopall/QIT/issues/72) (`[P3/S1] Paralel makine çizelgeleme için OR-Tools CP-SAT çözücü motoru`)
- **İlgili GitHub PR:** [Pull Request #73](https://github.com/itopall/QIT/pull/73) (`feat(p3-s1): paralel makine çizelgeleme için OR-Tools CP-SAT çözücü motoru (#72)`) — dal: `task/TASK_P3_S1_CPSAT_SCHEDULING` (MERGE EDİLMEYECEK; İnsan operatör onayında).
- **Temel Alınan Git Commit:** `a61a02cc5ad3ebeaf2e2e38f9ae854a89945249d` (`origin/main` güncel HEAD SHA — PR #68 merge noktası).
- **Kapsam ve Uygulama:**
  - `qit_solver/scheduling.py`: `solve_scheduling_cp_sat` fonksiyonu geliştirildi. Hem klasik v1 (`release_times`, `job_eligibility`, makineye bağlı işlem süreleri) hem de v2 takvimli (`available`, `maintenance`, `horizon`) kısıtlar CP-SAT interval değişkenleri (`NewOptionalIntervalVar`, `AddNoOverlap`) ile modellendi. Pencerelerin bölünmezliği ve bakım pencereleriyle çakışmasızlık sağlandı.
  - `qit_solver/adapter.py`: `CPSATSolverAdapter` `supported_problem_families` kümesine `"parallel_machine_scheduling"` eklendi; `can_solve` ve `solve` metotları çizelgeleme için `solve_scheduling_cp_sat`'a yönlendirildi.
  - `qit_solver/scheduling_service.py`: `scheduling_competition` ve `solve_scheduling` içinde `cp_sat` desteği güvenli şekilde sağlandı; mevcut varsayılanlar (`exact_reference` ve `classical_heuristic`) bozulmadı. `cp_sat` sonuçları için OPTIMAL durumda `_mint_exact_execution_proof` üretildi.
  - `qit_solver/optimality.py`: `proof_status` CP-SAT çizelgeleme sonuçları için doğrulanmış makespan ve best bound üzerinden `PROVEN_OPTIMAL` sertifikasyonunu destekledi; sahte/injected adaylar fail-closed `NONE` döndürdü.
  - `qit_solver/api.py` & `qit_solver/service.py`: `/v1/solve`, `/v1/capabilities` ve CLI `python3 -m qit_solver solve ... --solver cp_sat` uçtan uca bağlandı.
  - **ChatGPT REWORK İncelemesi Doğrulamaları:**
    1. *Gerçek CP-SAT FEASIBLE Durumu:* Zaman aşımı altında geçerli çizelge bulunmasına rağmen optimalitenin kanıtlanamadığı (`gap > 0`) senaryolarda çözücü durumunun `FEASIBLE`, `is_optimal=False`, bağımsız doğrulayıcının `VALID`, servis çıktısının `execution_proof=None`, optimalite kanıtının `NO_PROOF` (`NONE`) ve HTTP API kanıt sınıfının `VALIDATED_FEASIBLE_CP_SAT` kaldığı doğrulandı.
    2. *Gerçek CP-SAT UNKNOWN / Zaman Aşımı Durumu:* Zaman aşımı öncesinde hiçbir uygulanabilir çizelge bulunamadığı durumlarda `TIMEOUT_UNKNOWN` hatası üretildiği ve HTTP API düzeyinde HTTP 504 `solver_timeout` (`status=TIMEOUT`) döndürüldüğü doğrulandı.
    3. *Optimalite Kanıtı Anti-Elevation ve Savunma:* `_mint_exact_execution_proof`'un FEASIBLE ve yetkisiz adapter durumlarında `None` döndürmesi, kurcalanmış `solver_status`, sahte `is_optimal`, uydurma bounds, enjekte adaylar (`INJECTED_CANDIDATE`) ve proof transplantasyonu girişimlerinin fail-closed olarak `NO_PROOF` ile reddedildiği test edildi.
- **Doğrulanmış Test Kanıtları (2026-11-03):**
  - **Hedef Test Paketi (`tests/test_p3_s1_cpsat_scheduling.py`):** **16/16 PASS** (13 temel + 3 REWORK hedefli regresyon testi).
  - **Hedef Regresyon Testleri:** **376/376 PASS** (`tests/test_scheduling.py`, `tests/test_sci01d_execution_bound_proof.py`, `tests/test_cp_sat_solver.py`, `tests/test_api.py`, `tests/test_scheduling_csv_export.py`, `tests/test_solver_competition.py`, `tests/test_solver_foundation.py`, `tests/test_task27b_calendar.py`, `tests/test_task27ca_v2.py`, `tests/test_sci01_optimality_evidence.py`, `tests/test_sci01b_proof_trust_boundary.py`).
  - **Tam Regresyon:** `python3 -m pytest tests/ -q` — **1277 PASS / 1 SKIP / 0 FAIL** (607.38 s).
  - **Sentetik Performans Ölçümü (Linux x86_64, 14 physical/20 logical CPU, 24 GB RAM):**
    - 10 iş / 3 makine (Klasik): 0.1745s, OPTIMAL, makespan 27.0, best_bound 27.0, gap 0.0, VALID.
    - 10 iş / 3 makine (Takvimli v2): 0.0157s, OPTIMAL, makespan 34, best_bound 34.0, gap 0.0, VALID.
    - 20 iş / 3 makine (Klasik): 0.1247s, OPTIMAL, makespan 49.0, best_bound 49.0, gap 0.0, VALID.
    - 20 iş / 5 makine (Takvimli v2): 0.0774s, OPTIMAL, makespan 30, best_bound 30.0, gap 0.0, VALID.
    - 30 iş / 5 makine (Klasik): 1.4805s, OPTIMAL, makespan 34.0, best_bound 34.0, gap 0.0, VALID.
    - 30 iş / 5 makine (Takvimli v2): 1.9582s, OPTIMAL, makespan 35, best_bound 35.0, gap 0.0, VALID.
    - 50 iş / 5 makine (Klasik, time_limit=20s): 20.0063s, FEASIBLE (optimalite kanıtlanamadı), makespan 59.0, best_bound 31.0, gap 28.0 (gap %47.46), VALID.
    - 50 iş / 10 makine (Takvimli v2, time_limit=20s): 7.7100s, OPTIMAL, makespan 22, best_bound 22.0, gap 0.0, VALID.
- **Ayrı Açık Kusur / Risk:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**).

---

## 2. Tarihsel P2-B/S3 Doğrulama ve Test Kanıtları (Merge Edilen PR #27 — 0e3f655)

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
