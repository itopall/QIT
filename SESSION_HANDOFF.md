# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P3_S1_CPSAT_SCHEDULING`
- **İlgili GitHub Issue:** [Issue #72](https://github.com/itopall/QIT/issues/72) (`[P3/S1] Paralel makine çizelgeleme için OR-Tools CP-SAT çözücü motoru`)
- **İlgili GitHub PR:** Taslak (Draft) PR (dal: `task/TASK_P3_S1_CPSAT_SCHEDULING`; MERGE EDİLMEYECEK; İnsan operatör onayında).
- **Temel Alınan Git Commit:** `a61a02cc5ad3ebeaf2e2e38f9ae854a89945249d` (`origin/main` güncel HEAD SHA — PR #68 merge noktası).
- **Kapsam ve Uygulama:**
  - `qit_solver/scheduling.py`: `solve_scheduling_cp_sat` fonksiyonu geliştirildi. Hem klasik v1 (`release_times`, `job_eligibility`, makineye bağlı işlem süreleri) hem de v2 takvimli (`available`, `maintenance`, `horizon`) kısıtlar CP-SAT interval değişkenleri (`NewOptionalIntervalVar`, `AddNoOverlap`) ile modellendi. Pencerelerin bölünmezliği ve bakım pencereleriyle çakışmasızlık sağlandı.
  - `qit_solver/adapter.py`: `CPSATSolverAdapter` `supported_problem_families` kümesine `"parallel_machine_scheduling"` eklendi; `can_solve` ve `solve` metotları çizelgeleme için `solve_scheduling_cp_sat`'a yönlendirildi.
  - `qit_solver/scheduling_service.py`: `scheduling_competition` ve `solve_scheduling` içinde `cp_sat` desteği güvenli şekilde sağlandı; mevcut varsayılanlar (`exact_reference` ve `classical_heuristic`) bozulmadı. `cp_sat` sonuçları için OPTIMAL durumda `_mint_exact_execution_proof` üretildi.
  - `qit_solver/optimality.py`: `proof_status` CP-SAT çizelgeleme sonuçları için doğrulanmış makespan ve best bound üzerinden `PROVEN_OPTIMAL` sertifikasyonunu destekledi; sahte/injected adaylar fail-closed `NONE` döndürdü.
  - `qit_solver/api.py` & `qit_solver/service.py`: `/v1/solve`, `/v1/capabilities` ve CLI `python3 -m qit_solver solve ... --solver cp_sat` uçtan uca bağlandı.
- **Doğrulanmış Test Kanıtları (2026-11-03):**
  - **Tam Regresyon:** `python3 -m pytest tests/ -q` — **1274 PASS / 1 SKIP / 0 FAIL** (505.11 s).
  - **Hedef Test Paketi (`tests/test_p3_s1_cpsat_scheduling.py`):** **13/13 PASS**.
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

- **Temel Alınan Git Commit:** `a519fefb138fc8d06aec787895492ac027aa853b` (origin/main güncel HEAD — PR #35 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P2B_ISSUE67_STATE_SYNC`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-p2b-issue67-state-sync`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 5. Değişiklik Yapılan Belgeler

1. `PROJECT_STATE.md`:
   - `origin/main` güncel HEAD SHA'sı (`a519fefb138fc8d06aec787895492ac027aa853b`) başlıkta açıkça tescillendi.
   - PR #27 merge commit SHA'sı (`0e3f655453e75d33224401931c74fbc63f123d92`) ile `origin/main` HEAD'i ayrı kaydedildi.
   - Issue #66 salt-okunur denetim sonucu `CONDITIONAL` pilot hazırlığı durumu ve kısıtları işlendi.
   - Sıradaki Karar Kapıları'na P2-B/S1, S2, S3 merge SHA'ları ve P2-B Pilot Dağıtım Hazırlığı koşullu kapısı eklendi.
2. `SESSION_HANDOFF.md`:
   - Aktif görev `TASK_P2B_CANONICAL_STATE_SYNC_ISSUE67` olarak güncellendi.
   - Gerçek PR #68 bağlantısı devir belgesine eklendi.
   - PR #27, PR #31 ve PR #35 merge bilgileri ve canlı GitHub kanıtları kaydedildi.
   - Issue #66 `CONDITIONAL` durumu ve Issue #25 açık kusur takibi devir belgesine işlendi.
   - Tarihsel P2-B/S3 ve M3 kanıtları eksiksiz korundu.
   - Tamamlanan adımlar güncellendi.
3. `PROJECT_STATUS.md`:
   - PR #35 taslak ibaresi kaldırıldı; merge edilmiş olarak güncellendi.
   - Issue #67 senkronizasyon görevi eklendi.
   - Issue #25 açık kusuru korundu.
   - P2-B pilot hazırlığının Issue #66 uyarınca `CONDITIONAL` olduğu ve localhost/tek worker sınırlarında geçerli olduğu belirtildi.

---

## 6. Sıradaki Somut Adımlar ve Karar Kapıları

1. **Taslak (Draft) PR Açılması:** [Pull Request #68](https://github.com/itopall/QIT/pull/68) açıldı (`task/TASK_P2B_ISSUE67_STATE_SYNC` dalı) — **TAMAMLANDI**.
2. **Issue #67 Sonuç Raporu:** GitHub Issue #67 altına Türkçe sonuç ve durum raporu iletildi — **TAMAMLANDI**.
3. **İnsan Operatör İncelemesi ve Karar Kapısı:** `READY_FOR_REVIEW` statüsünde insan operatör ve ChatGPT incelemesi beklenmektedir; operatör onayı olmadan kesinlikle merge yapılmaz.
