# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_QIT_CANONICAL_STATE`
- **İlgili GitHub Issue:** Issue #16 (`[QIT-DOCS] Kanonik proje hafızası envanteri ve ajanlar arası handoff uyumu`)
- **Görev Amacı:** QIT S3 merge sonrası proje hafızasını tek ve tutarlı kanonik yapı hâline getirmek; Proje Pusulası işleyişini koruyarak ChatGPT, Codex ve Antigravity için model-bağımsız tek kanonik bellek hiyerarşisi oluşturmak.

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202` (origin/main — S3 PR #15 merge noktası).
- **Aktif Çalışma Dalı:** `docs/TASK_QIT_CANONICAL_STATE`
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. 26 hariç tutulan dosya ve 1490 M3 araştırma kanıtı aynen korunmaktadır.
  - Tüm dokümantasyon değişiklikleri `/home/vest/QIT-worktrees/task-qit-canonical-state` izole worktree'sinde gerçekleştirilmiştir.

---

## 3. Doğrulama ve Test Kanıtları

- **Test Yürütme:** İzole worktree üzerinde tam regresyon paketi çalıştırılmıştır (Python 3.10.12, pytest 6.2.5).
- **Sonuç:** **1205 PASS**, **1 FAIL**, **1 SKIP** (Toplam: 1207 test).
  - P2-A (S1, S2, S3) paket testleri: 130/130 PASS.
  - Fail Takip Maddesi: `tests/test_task20_execution.py:40` testinde `QIT_HTTP_SOLVER_MEMORY_MB=128` sınırında alt-süreç çökmesi durumunda dönen HTTP 500 kodu (507 beklentisi). Bu durum solver kod değişikliği yapılmadan dokümante edilmiştir.
- **Biçim ve Bütünlük:** `git diff --check` ile boşluk/girinti hatası olmadığı doğrulanmıştır.

---

## 4. Sıradaki Somut Adım

1. İzole worktree üzerinden `origin docs/TASK_QIT_CANONICAL_STATE` dalına push yapılması.
2. GitHub üzerinde Taslak PR (Draft PR) oluşturulması (Issue #16'ya referansla).
3. ChatGPT koordinasyon ve mimari incelemesinin beklenmesi.
4. İnsan operatör onayı olmaksızın kesinlikle merge yapılmaması.
