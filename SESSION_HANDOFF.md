# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_QIT_POST_PR31_CANONICAL_STATE_SYNC_01` (REWORK: `TASK_QIT_PR35_STATE_SYNC_REWORK_01`)
- **İlgili GitHub Issue'ları:**
  - [Issue #34](https://github.com/itopall/QIT/issues/34): `[QIT/M3] PR #31 sonrası kanonik proje durumu ve handoff belgelerini eşitle`
  - [Issue #36](https://github.com/itopall/QIT/issues/36): `[REWORK PR #35] PR #27 merge durumunu düzelt ve tarihsel P2-B/S3 kanıtını koru`
- **İlgili GitHub PR:** [Pull Request #35](https://github.com/itopall/QIT/pull/35) (`[M3] PR #31 sonrası kanonik proje durumu ve handoff belgelerinin eşitlenmesi (#34)`) — **Aktif Taslak (Draft) PR (MERGE EDİLMEDİ; draft=true, state=open)**.
- **Bağımlılık ve Merge Edilen M3 PR'ı:** [Pull Request #31](https://github.com/itopall/QIT/pull/31) (`docs(m3): reconcile frozen Track 4 protocol and H4.2 guidance (#30)`)
  - **Squash Merge Commit SHA:** `7f2b5d3527f17def6d27d27ed39873999bc394cd` -> `main`.
  - **İlgili M3 Issue'ları:** [Issue #28](https://github.com/itopall/QIT/issues/28), [Issue #29](https://github.com/itopall/QIT/issues/29), [Issue #30](https://github.com/itopall/QIT/issues/30), [Issue #32](https://github.com/itopall/QIT/issues/32), [Issue #33](https://github.com/itopall/QIT/issues/33).
- **Doğrulanan ve Merge Edilen P2-B/S3 Ürün PR'ı:**
  - [Pull Request #27](https://github.com/itopall/QIT/pull/27): `[P2-B/S3] Çizelgeleme için güvenli operasyonel CSV ve Gantt kullanım tablosu (#26)` — **MERGED** (`merged_at`: `2026-11-02T07:36:19Z`).
  - **Merge Commit SHA:** `0e3f655453e75d33224401931c74fbc63f123d92` -> `main`.
  - **Head SHA:** `5d9e4f9dee8c6fe5b76a0498c84f82c613663161`.
  - **İlgili Issue #26:** [Issue #26](https://github.com/itopall/QIT/issues/26) başarıyla kapatılmıştır (`closed_at`: `2026-11-02T07:36:21Z`). PR #27 artık açık taslak değildir.
- **Ayrı Açık Kusur:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**; sıralama/yük bağımlı davranış nedeniyle bağımsız olarak açık tutulmaktadır; kapanmamıştır).

---

## 2. Tarihsel P2-B/S3 Doğrulama ve Test Kanıtları (Merge Edilen PR #27 — 0e3f655)

> [!NOTE]
> Bu testler bu görevde (`TASK_QIT_PR35_STATE_SYNC_REWORK_01`) yeniden koşulmamıştır. PR #27 (`0e3f655453e75d33224401931c74fbc63f123d92`) kapsamında doğrulanıp merge edilen tarihsel test kanıtlarıdır; kalıcı normatif durum [`PROJECT_STATE.md`](PROJECT_STATE.md) Bölüm 2 altında kayıt altındadır.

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

## 3. Kanonik Gerçekler ve M3 Durumu (PR #31 Sonrası)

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
   - PR #31'in merge edilmiş olması Milestone M3'ün tümüyle tamamlandığı veya kapılarının kapandığı anlamına gelmez.

4. **Tarihsel M1 ve M2 Durumu:**
   - Milestone M1 ve Milestone M2 **ACCEPTED / CLOSED** durumlarını korumaktadır; tarihsel kararlar ve dondurulmuş kanıtlar geriye dönük değiştirilemez.

---

## 4. Çalışma Alanı İzolasyonu ve Korunan Ağaç

- **Temel Alınan Git Commit:** `7f2b5d3527f17def6d27d27ed39873999bc394cd` (origin/main — PR #31 squash merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_QIT_POST_PR31_CANONICAL_STATE_SYNC_01`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-qit-post-pr31-state-sync`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 5. Değişiklik Yapılan Belgeler

1. `PROJECT_STATE.md`: PR #27 durumu `ACCEPTED / MERGED` (`0e3f655`) ve Issue #26 kapandı olarak düzeltildi; P2-B/S3 kapısı merge edildi olarak güncellendi; Bölüm 4'e PR #31 merge özeti, 2026-10-15 dondurulan sürümün 2026-11-02'de Git'e uzlaştırıldığı ayrımı, dondurulmuş SHA'lar, H4.2 `PROPOSED / AWAITING_HUMAN_APPROVAL` durumu, G-M3-4B `NOT_AUTHORIZED / NOT_RUN` kuralı ve kuantum avantajı olmama taahhüdü işlendi; Bölüm 5 sıradaki karar kapılarına `G_M3_4A_H42_CLARIFICATION_HUMAN_APPROVAL_GATE` eklendi.
2. `SESSION_HANDOFF.md`: Aktif görev güncellendi; PR #27 gerçek merge SHA ve kapanma durumu işlendi; tarihsel P2-B/S3 doğrulama ve test kanıtları (1261 PASS / 1 SKIP; 4 maddelik ChatGPT REWORK bulgusu) kalıcı tarihsel kanıt olarak korundu; PR #35'in açılmış olduğu ve henüz merge edilmediği gerçekliği yansıtıldı.
3. `PROJECT_STATUS.md`: PR #35 açık taslak PR olarak (#35 numarasıyla) belirtildi; PR #27 biten iş olarak güncellendi; açık kusur Issue #25 Eksik başlığı altında açık tutuldu.
4. `sources/workstreams/benchmark/STATE.md`: Alt-workstream durum kaydına PR #31 ile G-M3-4A uzlaştırmasının merge edildiği, H4.2'nin öneri durumunda olduğu ve 896-vaka kampanyasının yetkilendirilmediği işlendi.
5. `sources/handoffs/2026-11-02-m3-pr31-canonical-state-sync.md`: M3 tarihsel handoff arşivine PR #31 sonrası devir kaydı eklendi.

---

## 6. Sıradaki Somut Adımlar ve Karar Kapıları

1. **[Tamamlandı] Taslak (Draft) PR Açılması:** [Pull Request #35](https://github.com/itopall/QIT/pull/35) (`task/TASK_QIT_POST_PR31_CANONICAL_STATE_SYNC_01` -> `main`) Draft PR olarak açılmıştır; **HENÜZ MERGE EDİLMEMİŞTİR** (`draft=true`, `state=open`).
2. **[Tamamlandı] REWORK #36 Kanonik Durum Düzeltmeleri:** PR #27 merge SHA (`0e3f655`), Issue #26 kapanışı, Issue #25 açık kusur takibi, tarihsel P2-B/S3 test kanıtları ve protokol dondurma ayrımı belgelere yansıtıldı.
3. **PR #35 Güncellemesi ve Push:** Düzeltmeler izole worktree üzerinde normal commit ve push ile PR #35 dalına iletilir; PR Draft durumunda tutulur; **kesinlikle merge yapılmaz**.
4. **Issue #36 Sonuç Raporu:** GitHub Issue #36 altına `[QIT_PR35_STATE_SYNC_REWORK_01]` Türkçe sonuç raporu sunulur.
5. **M3 H4.2 İnsan Operatör Kararı:** `G_M3_4A_H42_CLARIFICATION_HUMAN_APPROVAL_GATE` kapsamında insan operatör incelemesi ve onayı beklenir.
