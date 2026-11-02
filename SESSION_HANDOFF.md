# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P2B_S3_CSV_GANTT`
- **İlgili GitHub Issue:** [Issue #26](https://github.com/itopall/QIT/issues/26) (`[P2-B/S3] Çizelgeleme için güvenli operasyonel CSV ve Gantt kullanım tablosu`)
- **İlgili GitHub PR:** Taslak PR (Issue #26'ya bağlı; ChatGPT doğrulama incelemesinde; merge edilmedi).
- **Ayrı açık kusur:** [Issue #25](https://github.com/itopall/QIT/issues/25) — 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı. (Bu koşumda münferit ve tam regresyonda PASS vermiştir; sıralama/yük bağımlılığı nedeniyle bağımsız açık tutulmaktadır).
- **Önceki Kapanan PR:** [Pull Request #24](https://github.com/itopall/QIT/pull/24) (`feat(p2b-s2): interaktif P2-A tablo duzenleme ve What-If senaryo karsilastirmasi (#23)`) — `main`e merge edildi (`c640fec7e8b64f6b9f13da69894d06a80e761247`).
- **Önceki Kapanan Issue:** [Issue #23](https://github.com/itopall/QIT/issues/23) — çözüldü ve kapatıldı.
- **Kanonik Ön Denetim:** [Issue #20](https://github.com/itopall/QIT/issues/20) (`[P2-B/S0] Solver MVP pilot hazırlık denetimi ve kanıta dayalı kapsam kararı`) — 3 uygulama dilimi:
  * **Dilim 1 (P2-B/S1):** Pilot Operasyon Bütünlüğü & Arayüz Sadeleştirme. [TAMAMLANDI — PR #22]
  * **Dilim 2 (P2-B/S2):** İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru. [TAMAMLANDI — PR #24]
  * **Dilim 3 (P2-B/S3):** Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım. [AKTİF / TASLAK PR — Issue #26]

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `c640fec7e8b64f6b9f13da69894d06a80e761247` (origin/main — PR #24 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P2B_S3_CSV_GANTT`
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. Görev sırasında **26 git status satırı** (23 untracked, 3 modified) salt okunur biçimde gözlenmiştir; korunan M3 araştırma dosyalarına dokunulmamıştır.
  - Tüm geliştirme, dokümantasyon ve test çalışmaları `/home/vest/QIT-worktrees/task-p2b-s3-csv-gantt` izole worktree'sinde yürütülmektedir.

---

## 3. Doğrulama ve Test Kanıtları

- **P2-B/S3 tam regresyonu (2026-11-02):** `python3 -m pytest -q tests/` — **1253 PASS, 1 SKIP, 0 FAIL** (648.76 s). SKIP canlı OpenAI testi (`tests/test_openai_live.py`).
- **P2-B/S3 Hedef Testleri:**
  - `tests/test_scheduling_csv_export.py`: 8/8 PASS (RFC 4180 çift tırnak, UTF-8 BOM `\ufeff`, formül enjeksiyonu `=,+,-,@,\t,\r` tek tırnak sanitizasyonu, dosya adı sanitizasyonu, v1/v2 normalizasyonu, deterministik sıralama `machine_id,start_time,completion_time,job_id`, çakışmada fail-closed ret).
  - `tests/test_p2b_s3_scheduling_e2e.py`: 9/9 PASS (Gerçek Playwright Chromium headless tarayıcıda Gantt tablosu `#gantt-utilization-table`, CSV indirme `#export-csv`, formül sanitizasyonu, sıfırlama/hata/503/504 ve infeasible What-If senaryolarında bayat veri temizliği, görsel `.gantt` çubuk grafiğinin korunması).
- **Hedef Regresyon Kontrolleri:**
  - `tests/test_scheduling.py`: 46/46 PASS.
  - `tests/test_task27ca_web.py`: 1/1 PASS.
  - `tests/test_p2b_s2_whatif_behavior_e2e.py`: 22/22 PASS.
  - `tests/test_p2a_s3_web_unit.py`: 9/9 PASS.
  - `tests/test_task20_execution.py`: 13/13 PASS.
- **Biçim ve Bütünlük:**
  - `node --check qit_solver/web/app.js`: PASS.
  - `git diff --check`: PASS.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Taslak PR ve ChatGPT İncelemesi:** Taslak PR açıldıktan sonra ChatGPT ve insan mühendis incelemesine sunulur; PR merge edilmez.
2. **Issue #25 Takibi:** 128 MiB HTTP timeout kusuru ayrı iş olarak açık tutulur.
3. **İnsan Operatör Kararı:** İnceleme ve açık risk değerlendirmesinden sonra merge kararı operatöre aittir.
