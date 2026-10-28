# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_QIT_CANONICAL_STATE`
- **İlgili GitHub Issue:** Issue #16 (`[QIT-DOCS] Kanonik proje hafızası envanteri ve ajanlar arası handoff uyumu`)
- **İlgili GitHub PR:** [Pull Request #17 (Draft)](https://github.com/itopall/QIT/pull/17) — `docs(canonical): tek kanonik proje hafızası ve Proje Pusulası uyumu (#16)`
- **Ayrık Takip Issue'su:** [Issue #18](https://github.com/itopall/QIT/issues/18) (`[BUG/RISK] HTTP solver alt-süreç izolasyonunda RLIMIT_AS 128 MB durumunda 500 vs 507 durum kodu uyumsuzluğu`)

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202` (origin/main — S3 PR #15 merge noktası).
- **Aktif Çalışma Dalı:** `docs/TASK_QIT_CANONICAL_STATE`
- **İlk PR Commit SHA:** `f6fef477759ce096112fb479f38cec943ab021b9`
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. **26 git status satırı** ve 1490 M3 araştırma kanıt dosyası aynen korunmaktadır.
  - Tüm dokümantasyon çalışmaları `/home/vest/QIT-worktrees/task-qit-canonical-state` izole worktree'sinde yürütülmektedir.

---

## 3. Doğrulama ve Test Kanıtları

- **Test Yürütme:** İzole worktree üzerinde tam regresyon paketi çalıştırılmıştır (Python 3.10.12, pytest 6.2.5).
- **Sonuç:** **1205 PASS**, **1 FAIL**, **1 SKIP** (Toplam: 1207 test; süre: 7 dk 02 sn).
  - P2-A (S1, S2, S3) paket testleri: **130/130 PASS**.
  - Fail Takip Maddesi: `tests/test_task20_execution.py:40` testinde `QIT_HTTP_SOLVER_MEMORY_MB=128` sanal adres sınırında alt-süreç çökmesi durumunda dönen HTTP 500 kodu (`507 solver_resource_limit` beklentisi). Docs-only PR kapsamında solver koduna dokunulmamış; bağımsız [Issue #18](https://github.com/itopall/QIT/issues/18) açılarak takip altına alınmıştır.
- **Biçim ve Bütünlük:** `git diff --check` ile biçim ve whitespace hatası olmadığı, markdown bağlantılarının geçerliliği doğrulanmıştır.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **ChatGPT Koordinasyon & İncelemesi:** PR #17 üzerindeki REWORK maddelerinin çözüldüğünün teyidi (`ACCEPT`).
2. **Kullanıcı / İnsan Operatör Onayı:** Taslak PR #17'nin incelenmesi ve insan operatör tarafından ana dala birleştirilmesi (`merge`). Ajanlar tarafından doğrudan veya otomatik merge kesinlikle yapılmaz.
3. **PR Merge Sonrası Handoff Bakım Kuralı:** PR #17 `main`e merge edildiğinde, bir sonraki göreve başlayacak olan ajan veya geliştirici bu belgedeki:
   - `Temel Alınan Commit SHA` değerini PR #17'nin yeni merge commit SHA'sı ile günceller,
   - `Aktif Görev` ve `PR` alanlarını yeni atanacak task/issue bilgileriyle yeniler,
   - Kapanan PR #17'yi geçmiş durum olarak `PROJECT_STATE.md` içine işler.
