# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P2B_S1_PILOT_UI_GUIDE`
- **İlgili GitHub Issue:** [Issue #21](https://github.com/itopall/QIT/issues/21) (`[P2-B/S1] Pilot arayüzü tekilleştirme, Türkçe kılavuz uyumu ve kanonik handoff`)
- **İlgili GitHub PR:** [Pull Request #22](https://github.com/itopall/QIT/pull/22) — `feat(p2b-s1): pilot arayüzü tekilleştirme, Türkçe kılavuz uyumu ve kanonik handoff (#21)`
- **Önceki Kapanan PR:** [Pull Request #19](https://github.com/itopall/QIT/pull/19) (`fix(http): RLIMIT_AS bellek/çökme 500/507 uyumu ve deterministik testler (#18)`) — `main`e merge edildi (`5a28a59`).
- **Önceki Kapanan Issue:** [Issue #18](https://github.com/itopall/QIT/issues/18) (`[BUG/RISK] HTTP solver alt-süreç izolasyonunda RLIMIT_AS 128 MB durumunda 500 vs 507 durum kodu uyumsuzluğu`) — çözüldü ve kapatıldı.
- **Kanonik Ön Denetim:** [Issue #20](https://github.com/itopall/QIT/issues/20) (`[P2-B/S0] Solver MVP pilot hazırlık denetimi ve kanıta dayalı kapsam kararı`) — S0 salt-okunur mimari/risk denetimi tamamlandı, 3 uygulama dilimi belirlendi:
  * **Dilim 1 (P2-B/S1):** Pilot Operasyon Bütünlüğü & Arayüz Sadeleştirme (İş gücü yönlendirme, Türkçe kılavuz/pilot checklist uyumu, kanonik handoff). [Aktif - Issue #21 / PR #22]
  * **Dilim 2 (P2-B/S2):** İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru.
  * **Dilim 3 (P2-B/S3):** Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım.

---

## 2. Temel Alınan Git Durumu ve Çalışma Alanı

- **Temel Alınan Commit SHA:** `5a28a598d22099d10d65a054f8d0bc4acd3c35fe` (origin/main — PR #19 merge noktası).
- **Aktif Çalışma Dalı:** `task/TASK_P2B_S1_PILOT_UI_GUIDE`
- **Çalışma Alanı İzolasyonu:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır. **27 git status satırı** (24 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası aynen korunmaktadır.
  - Tüm geliştirme, dokümantasyon ve test çalışmaları `/home/vest/QIT-worktrees/task-p2b-s1-pilot-ui-guide` izole worktree'sinde yürütülmektedir.

---

## 3. Doğrulama ve Test Kanıtları

- **Hedef UI, Odak ve Geriye Uyumluluk Testleri:**
  - `tests/test_p2a_s3_browser_e2e.py::test_p2b_s1_workforce_goal_navigation_and_legacy_compatibility`: **PASS**
    * Fare tıklaması sonrası `document.activeElement.id === 'business-allocation-section'` ve viewport içi görünürlük doğrulandı.
    * Banner `#jump-to-p2a-btn` butonunun odaklanması ve Enter klavye tuşuyla P2-A bölümüne odak aktarımı doğrulandı.
    * Klavyeden `[data-workflow="workforce"]` butonuna odaklanıp Enter ile tetikleme ve P2-A bölümüne odak/kaydırma davranışı doğrulandı.
    * Eski `#business-editor` formunun ve elemanlarının geriye dönük uyumluluğu korundu.
  - `tests/test_guided_web.py`: **2/2 PASS** (Geriye dönük guided wizard akışları kırılmadan korundu).
- **Tam Regresyon Paketi:** İzole worktree üzerinde tam regresyon paketi çalıştırılmıştır (Python 3.10.12, pytest 6.2.5).
- **Sonuç:** **1209 PASS**, **0 FAIL**, **1 SKIP** (Toplam: 1210 test; `tests/test_openai_live.py` harici canlı anahtar gerektirmediği için beklenen atlama).
- **Biçim ve Bütünlük:** `git diff --check` ile biçim ve whitespace hatası olmadığı doğrulanmıştır.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **ChatGPT Koordinasyon & İncelemesi:** Issue #21 kapsamında açılan PR #22'nin incelenmesi ve `ACCEPT` onayı verilmesi.
2. **Kullanıcı / İnsan Operatör Onayı:** PR #22'nin incelenmesi ve insan operatör tarafından ana dala birleştirilmesi (`merge`). Ajanlar tarafından doğrudan veya otomatik merge kesinlikle yapılmaz.
3. **PR Merge Sonrası Handoff Bakım Kuralı:** PR merge edildiğinde, bir sonraki göreve (P2-B/S2: İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru) başlayacak olan ajan veya geliştirici bu belgedeki:
   - `Temel Alınan Commit SHA` değerini yeni merge commit SHA'sı ile günceller,
   - `Aktif Görev` ve `PR` alanlarını yeni atanacak task/issue bilgileriyle yeniler,
   - Kapanan PR'ı geçmiş durum olarak `PROJECT_STATE.md` içine işler.
