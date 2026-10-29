# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P2B_S1_PILOT_UI_GUIDE`
- **İlgili GitHub Issue:** [Issue #21](https://github.com/itopall/QIT/issues/21) (`[P2-B/S1] Pilot arayüzü tekilleştirme, Türkçe kılavuz uyumu ve kanonik handoff`)
- **İlgili GitHub PR:** Taslak PR (Draft PR) — `feat(p2b-s1): pilot arayüzü tekilleştirme, Türkçe kılavuz uyumu ve kanonik handoff (#21)`
- **Önceki Kapanan PR:** [Pull Request #19](https://github.com/itopall/QIT/pull/19) (`fix(http): RLIMIT_AS bellek/çökme 500/507 uyumu ve deterministik testler (#18)`) — `main`e merge edildi (`5a28a59`).
- **Önceki Kapanan Issue:** [Issue #18](https://github.com/itopall/QIT/issues/18) (`[BUG/RISK] HTTP solver alt-süreç izolasyonunda RLIMIT_AS 128 MB durumunda 500 vs 507 durum kodu uyumsuzluğu`) — çözüldü ve kapatıldı.
- **Tamamlanan Ön Denetim:** [Issue #20](https://github.com/itopall/QIT/issues/20) (`[AUDIT/DISCOVERY] P2-B Pilot Hazırlık Denetimi (P2-A S1-S3 Sonrası)`) — S0 salt-okunur mimari/risk denetimi tamamlandı, 3 uygulama dilimi (S1 Arayüz/Kılavuz, S2 Doğrulama/Dışa Aktarma, S3 Çizelgeleme Paritesi) belirlendi.

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `5a28a598d22099d10d65a054f8d0bc4acd3c35fe` (origin/main — PR #19 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P2B_S1_PILOT_UI_GUIDE`
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. **27 git status satırı** (24 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası aynen korunmaktadır.
  - Tüm geliştirme, dokümantasyon ve test çalışmaları `/home/vest/QIT-worktrees/task-p2b-s1-pilot-ui-guide` izole worktree'sinde yürütülmektedir.

---

## 3. Doğrulama ve Test Kanıtları

- **Hedef UI & Geriye Uyumluluk Testleri:**
  - `tests/test_p2a_s3_browser_e2e.py::test_p2b_s1_workforce_goal_navigation_and_legacy_compatibility`: **PASS** (İşleri çalışanlara dağıt butonunun modern P2-A bölümüne yönlendirmesi, yumuşak kaydırma/odak, `#jump-to-p2a-btn` banner'ı ve eski `#business-editor` formunun erişilebilir kalması kanıtlandı).
  - `tests/test_guided_web.py`: **2/2 PASS** (Geriye dönük guided wizard akışları kırılmadan korundu).
- **Tam Regresyon Paketi:** İzole worktree üzerinde tam regresyon paketi çalıştırılmıştır (Python 3.10.12, pytest 6.2.5).
- **Sonuç:** **1209 PASS**, **0 FAIL**, **1 SKIP** (Toplam: 1210 test; `tests/test_openai_live.py` harici canlı anahtar gerektirmediği için beklenen atlama).
- **Biçim ve Bütünlük:** `git diff --check` ile biçim ve whitespace hatası olmadığı doğrulanmıştır.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **ChatGPT Koordinasyon & İncelemesi:** Issue #21 kapsamında açılan taslak PR'ın incelenmesi ve `ACCEPT` onayı verilmesi.
2. **Kullanıcı / İnsan Operatör Onayı:** Taslak PR'ın incelenmesi ve insan operatör tarafından ana dala birleştirilmesi (`merge`). Ajanlar tarafından doğrudan veya otomatik merge kesinlikle yapılmaz.
3. **PR Merge Sonrası Handoff Bakım Kuralı:** PR merge edildiğinde, bir sonraki göreve (P2-B/S2: Doğrulama, Dışa Aktarma ve Pilot Çıktı Paritesi) başlayacak olan ajan veya geliştirici bu belgedeki:
   - `Temel Alınan Commit SHA` değerini yeni merge commit SHA'sı ile günceller,
   - `Aktif Görev` ve `PR` alanlarını yeni atanacak task/issue bilgileriyle yeniler,
   - Kapanan PR'ı geçmiş durum olarak `PROJECT_STATE.md` içine işler.
