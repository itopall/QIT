# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** Yalnızca dokümantasyon senkronizasyonu — Issue #66 insan kabul kararının kanonik belgelere işlenmesi (kod/test değişikliği yok).
- **Taban:** `origin/main` `111ad67` (PR #164 merge). Zincir: PR #159 (`691c026`), PR #161 (`9f1d4e6`), PR #163, PR #164.
- **Kanonik karar:** [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822) (13 Kasım 2026).
- **İlişkili kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (izlenebilirlik; kapatma ayrı insan işlemi). [Issue #162](https://github.com/itopall/QIT/issues/162) — UAT uzlaştırma. [Issue #96](https://github.com/itopall/QIT/issues/96) — CLOSED (PR #156). [Issue #25](https://github.com/itopall/QIT/issues/25) — CLOSED (PR #95).

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Test kanıtı (`111ad67`):** 1435 passed / 1 skipped / 0 failed; 7/7 JS; 12/12 otomatik UAT.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör bu dokümantasyon PR'ını inceler ve merge eder (ajan merge etmez).
2. Issue #66'nın kapatılması ayrı insan kararıdır; ajan kapatmaz.
3. Üretim hazırlığı veya 128 MiB kapsamı için ayrı onay ve ayrı issue gerekir.
