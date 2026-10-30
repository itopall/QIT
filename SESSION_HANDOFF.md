# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P2B_S2_WHATIF_COMPARISON`
- **İlgili GitHub Issue:** [Issue #23](https://github.com/itopall/QIT/issues/23) (`[P2-B/S2] İnteraktif P2-A tablo düzenleme ve What-If senaryo karşılaştırması`)
- **İlgili GitHub PR:** [Taslak PR #24](https://github.com/itopall/QIT/pull/24) — ChatGPT son doğrulama incelemesinde; merge edilmedi.
- **Ayrı açık kusur:** [Issue #25](https://github.com/itopall/QIT/issues/25) — temiz `origin/main` ve PR HEAD üzerinde tekrar edilen 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı.
- **Önceki Kapanan PR:** [Pull Request #22](https://github.com/itopall/QIT/pull/22) (`feat(p2b-s1): pilot arayüzü tekilleştirme, Türkçe kılavuz uyumu ve kanonik handoff (#21)`) — `main`e merge edildi (`7938da8b9876362af78f0b89d3e60adfb3e1c89f`).
- **Önceki Kapanan Issue:** [Issue #21](https://github.com/itopall/QIT/issues/21) — çözüldü ve kapatıldı.
- **Kanonik Ön Denetim:** [Issue #20](https://github.com/itopall/QIT/issues/20) (`[P2-B/S0] Solver MVP pilot hazırlık denetimi ve kanıta dayalı kapsam kararı`) — 3 uygulama dilimi:
  * **Dilim 1 (P2-B/S1):** Pilot Operasyon Bütünlüğü & Arayüz Sadeleştirme. [TAMAMLANDI — PR #22]
  * **Dilim 2 (P2-B/S2):** İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru. [AKTİF / TAMAMLANDI — Issue #23]
  * **Dilim 3 (P2-B/S3):** Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım.

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `7938da8b9876362af78f0b89d3e60adfb3e1c89f` (origin/main — PR #22 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P2B_S2_WHATIF_COMPARISON`
- **Son doğrulanmış kod commit'i:** `996bd43c31e2e190b5755ef9886577d230557570` (REWORK düzeltmesi; kanonik belge güncellemesi bu commit'ten sonradır).
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. Görev sırasında **28 git status satırı** (25 untracked, 3 modified) salt okunur biçimde gözlenmiştir; korunan M3 araştırma dosyalarına dokunulmamıştır.
  - Tüm geliştirme, dokümantasyon ve test çalışmaları `/home/vest/QIT-worktrees/task-p2b-s2-whatif-comparison` izole worktree'sinde yürütülmektedir.

---

## 3. Doğrulama ve Test Kanıtları

- **Güncel PR #24 tam regresyonu (2026-10-30; kod commit'i `996bd43`):** `python3 -m pytest -q tests/` — **1234 PASS, 1 SKIP, 1 FAIL** (530 s). SKIP canlı OpenAI testi; FAIL `tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error` (128 MiB worker 504 timeout). Temiz `origin/main` ve PR HEAD üzerinde aynı iki testlik karşılaştırmada bu FAIL tekrarlandı; [Issue #25](https://github.com/itopall/QIT/issues/25) açık. 0 FAIL iddiası yoktur.
- **Tarihsel ilk PR koşumu (2026-10-29):** 1213 PASS, 1 SKIP, 1 FAIL; `test_task27cb_editor.py::test_editor_import_csv_xlsx_lossless_and_horizon` 413 verdi. Son tam koşum ve iki dal karşılaştırmasında bu editör testi PASS; 413'ün kesin tetikleyicisi yeniden üretilemedi.
- **REWORK davranış ve P2-A tarayıcı testleri (`996bd43`):** `python3 -m pytest -q tests/test_p2b_s2_whatif_behavior_e2e.py tests/test_p2a_s3_browser_e2e.py` — **34 PASS / 0 FAIL** (98,06 s; 2026-10-30). Yeni dosya gecikmeli yanıt, snapshot, yeni temel, 503/504, hatalı hücre, reset, yeniden yükleme, digest ve atama farklarını gerçek tarayıcıda sınar.
- **Biçim ve bütünlük:** Son belge commit'inde `git diff HEAD^ HEAD --check` PASS; worktree temiz.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **PR #24 incelemesi:** Son hedef test kanıtı ve güncel belgeler incelenir; taslak PR merge edilmez.
2. **Issue #25 takibi:** `main` üzerinde de görülen 128 MiB HTTP timeout kusuru ayrı iş olarak açık kalır; PR #24 için 0 FAIL iddiası yapılmaz.
3. **İnsan operatör kararı:** İnceleme ve açık risk değerlendirmesinden sonra merge kararı operatöre aittir.
