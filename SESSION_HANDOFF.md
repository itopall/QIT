# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P2B_S3_CSV_GANTT`
- **İlgili GitHub Issue:** [Issue #26](https://github.com/itopall/QIT/issues/26) (`[P2-B/S3] Çizelgeleme için güvenli operasyonel CSV ve Gantt kullanım tablosu`)
- **İlgili GitHub PR:** [Pull Request #27](https://github.com/itopall/QIT/pull/27) (`[P2-B/S3] Çizelgeleme için güvenli operasyonel CSV ve Gantt kullanım tablosu (#26)`) — **Aktif Taslak (Draft) PR** (ChatGPT REWORK incelemesinde; MERGE EDİLMEDİ).
- **Ayrı açık kusur:** [Issue #25](https://github.com/itopall/QIT/issues/25) — 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı. (Tam regresyonda ve münferit testlerde PASS vermiştir; sıralama/yük bağımlılığı nedeniyle bağımsız açık tutulmaktadır; maskelenmemiştir).
- **Önceki Kapanan PR:** [Pull Request #24](https://github.com/itopall/QIT/pull/24) (`feat(p2b-s2): interaktif P2-A tablo duzenleme ve What-If senaryo karsilastirmasi (#23)`) — `main`e merge edildi (`c640fec7e8b64f6b9f13da69894d06a80e761247`).
- **Önceki Kapanan Issue:** [Issue #23](https://github.com/itopall/QIT/issues/23) — çözüldü ve kapatıldı.
- **Kanonik Ön Denetim:** [Issue #20](https://github.com/itopall/QIT/issues/20) (`[P2-B/S0] Solver MVP pilot hazırlık denetimi ve kanıta dayalı kapsam kararı`) — 3 uygulama dilimi:
  * **Dilim 1 (P2-B/S1):** Pilot Operasyon Bütünlüğü & Arayüz Sadeleştirme. [TAMAMLANDI — PR #22]
  * **Dilim 2 (P2-B/S2):** İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru. [TAMAMLANDI — PR #24]
  * **Dilim 3 (P2-B/S3):** Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım. [AKTİF / TASLAK PR #27 — Issue #26]

---

## 2. ChatGPT REWORK Doğrulaması (4 Maddenin Tamamı)

1. **Kanonik Çözüm Doğrulama (`qit_solver/scheduling.py`):**
   - `export_scheduling_csv` artık tam problem tanımı (`SchedulingProblem`) üzerinden bağımsız kanonik doğrulayıcıyı (`validate_scheduling_candidate`) çalıştırır.
   - `problem.jobs` kapsamı (eksik iş reddi), iş tekilliği (mükerrer iş reddi), bilinmeyen iş/makine reddi, uygun makine/süre sözleşmesi (`duration == finish - start == processing_time`) zorunlu kılındı.
   - Salt tablo dönüşümü için açık `trusted_verified_result=True` sınırı kuruldu; tam problem olmadan bu bayrak verilmezse `SolutionValidationError` fırlatılır.
   - v1/v2 ve negatif testler (`test_export_scheduling_csv_fail_closed_on_missing_jobs`, `test_export_scheduling_csv_fail_closed_on_duplicate_jobs`, vb.) eklendi.

2. **Tarayıcıda Tekil Doğrulama Hattı (`qit_solver/web/app.js`):**
   - `extractVerifiedSchedulingRows` tek kanonik doğrulama ve veri hazırlama fonksiyonu geliştirildi.
   - Hem `#gantt-utilization-table` hem de `formatSchedulingCSV` aynı doğrulanmış satırlardan beslenir.
   - Eksik iş, mükerrer iş, bilinmeyen makine, yanlış süre (`duration != finish - start`), `metrics.jobs` ve `machines.sequence` arasındaki makine/zaman/süre/adet çelişkilerinde fail-closed olarak tablo gizlenir (`#gantt-table-error`) ve CSV indirme reddedilir.
   - E2E Playwright testi `test_p2b_s3_browser_data_integrity_and_fail_closed_validation` ile tüm uyuşmazlık senaryoları doğrulandı.

3. **Kayıpsız / Reversible CSV Formül Savunması:**
   - `sanitize_csv_cell` artık apostrof (`'`) veya formül önekleri (`=`, `+`, `-`, `@`, `\t`, `\r`) ile başlayan hücrelere tek tırnak ekler.
   - `desanitize_csv_cell` ve `parse_scheduling_csv` yalnızca savunma amaçlı eklenen ilk tırnağı geri alır; başında gerçek apostrof bulunan `'CNC`, `'=FORMULA` gibi değerler CSV round-trip sonrası kayıpsız korunur.

4. **Kanonik Devir ve Durum:**
   - `SESSION_HANDOFF.md`, `PROJECT_STATUS.md` ve `PROJECT_STATE.md` aktif PR #27, HEAD commit SHA, açık Issue #25 ve güncel test sayılarıyla güncellendi; `PROJECT_STATUS.md` tamamlandı kutusu merge tamamlandı anlamına gelmeyecek şekilde açık olarak belirtildi.

---

## 3. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `c640fec7e8b64f6b9f13da69894d06a80e761247` (origin/main — PR #24 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P2B_S3_CSV_GANTT`
- **Aktif GitHub PR:** #27 (Taslak / Draft PR)
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. Görev sırasında **26 git status satırı** (23 untracked, 3 modified) salt okunur biçimde gözlenmiştir; korunan M3 araştırma dosyalarına dokunulmamıştır.
  - Tüm geliştirme, dokümantasyon ve test çalışmaları `/home/vest/QIT-worktrees/task-p2b-s3-csv-gantt` izole worktree'sinde yürütülmektedir.

---

## 4. Doğrulama ve Test Kanıtları

- **P2-B/S3 tam regresyonu (2026-11-02):** `python3 -m pytest -q tests/` — **1261 PASS, 1 SKIP, 0 FAIL** (571.20 s). SKIP canlı OpenAI testi (`tests/test_openai_live.py`).
- **P2-B/S3 Hedef Testleri:**
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS (Kayıpsız roundtrip desanitizasyonu, kanonik SchedulingProblem doğrulaması, eksik/mükerrer/bilinmeyen iş, süre uyuşmazlığı, fail-closed ret).
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS (Playwright Chromium headless; browser-level data integrity, fail-closed tablo gizleme ve CSV ret).
- **Hedef Regresyon Kontrolleri:**
  - `tests/test_scheduling.py`: 46/46 PASS.
  - `tests/test_task27ca_web.py`: 1/1 PASS.
  - `tests/test_p2b_s2_whatif_behavior_e2e.py`: 22/22 PASS.
  - `tests/test_p2a_s3_web_unit.py`: 9/9 PASS.
  - `tests/test_task20_execution.py`: 13/13 PASS.
  - Hedef toplam: 106/106 PASS.
- **Biçim ve Bütünlük:**
  - `node --check qit_solver/web/app.js`: PASS.
  - `git diff --check`: PASS.

---

## 5. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Aktif Taslak PR #27 ve ChatGPT İncelemesi:** PR #27 güncellenir; merge yapılmaz; ChatGPT ve insan mühendis incelemesine sunulur.
2. **Issue #25 Takibi:** 128 MiB HTTP timeout kusuru ayrı iş olarak açık tutulur.
3. **İnsan Operatör Kararı:** İnceleme ve açık risk değerlendirmesinden sonra merge kararı operatöre aittir.
