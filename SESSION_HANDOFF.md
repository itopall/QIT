# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_QIT_ISSUE18_HTTP_RESOURCE_STATUS`
- **İlgili GitHub Issue:** [Issue #18](https://github.com/itopall/QIT/issues/18) (`[BUG/RISK] HTTP solver alt-süreç izolasyonunda RLIMIT_AS 128 MB durumunda 500 vs 507 durum kodu uyumsuzluğu`)
- **İlgili GitHub PR:** Taslak PR (Draft PR) — `fix(http): RLIMIT_AS bellek/çökme 500/507 uyumu ve deterministik testler (#18)`
- **Önceki Kapanan PR:** [Pull Request #17](https://github.com/itopall/QIT/pull/17) (`docs(canonical): tek kanonik proje hafızası ve Proje Pusulası uyumu`) — `main`e merge edildi (`d1d7c42`).

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `d1d7c4252ebf2971d8e7224f6f6ea2d0cacd7287` (origin/main — PR #17 merge noktası).
- **Aktif Çalışma Dalı:** `fix/TASK_QIT_ISSUE18_HTTP_RESOURCE_STATUS`
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. **26 git status satırı** ve 1490 M3 araştırma kanıt dosyası aynen korunmaktadır.
  - Tüm hata giderme ve test çalışmaları `/home/vest/QIT-worktrees/issue18-http-resource-status` izole worktree'sinde yürütülmektedir.

---

## 3. Doğrulama ve Test Kanıtları

- **Test Yürütme:** İzole worktree üzerinde tam regresyon paketi çalıştırılmıştır (Python 3.10.12, pytest 6.2.5).
- **Sonuç:** **1208 PASS**, **0 FAIL**, **1 SKIP** (Toplam: 1209 test; süre: 7 dk 09 sn).
  - `tests/test_task20_execution.py`: **13/13 PASS**.
  - P2-A (S1, S2, S3) paket testleri: **130/130 PASS**.
  - Çözülen Takip Maddesi: `tests/test_task20_execution.py:40` testinde `QIT_HTTP_SOLVER_MEMORY_MB=128` sanal adres sınırında alt-süreç sessizce çöktüğünde fail-closed 500 (`solver_execution_failed`), açık `MemoryError` durumunda ise 507 (`solver_resource_limit`) üretmesi semantiği korundu; her iki yol deterministik testlerle (`test_deterministic_proven_memory_limit_returns_507` ve `test_deterministic_unexplained_crash_returns_500`) bağımsız olarak kanıtlandı.
- **Biçim ve Bütünlük:** `git diff --check` ile biçim ve whitespace hatası olmadığı doğrulanmıştır.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **ChatGPT Koordinasyon & İncelemesi:** Issue #18 kapsamında açılan taslak PR'ın incelenmesi ve `ACCEPT` onayı verilmesi.
2. **Kullanıcı / İnsan Operatör Onayı:** Taslak PR'ın incelenmesi ve insan operatör tarafından ana dala birleştirilmesi (`merge`). Ajanlar tarafından doğrudan veya otomatik merge kesinlikle yapılmaz.
3. **PR Merge Sonrası Handoff Bakım Kuralı:** PR merge edildiğinde, bir sonraki göreve başlayacak olan ajan veya geliştirici bu belgedeki:
   - `Temel Alınan Commit SHA` değerini yeni merge commit SHA'sı ile günceller,
   - `Aktif Görev` ve `PR` alanlarını yeni atanacak task/issue bilgileriyle yeniler,
   - Kapanan PR'ı geçmiş durum olarak `PROJECT_STATE.md` içine işler.
