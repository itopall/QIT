# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir. Ayrıntılı madde durumu için `PROJECT_STATUS.md` kanoniktir; bu belge yalnızca devir özetidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** Yalnızca dokümantasyon senkronizasyonu — `SESSION_HANDOFF.md` ve `PROJECT_STATUS.md` güncel duruma hizalanıyor (kod/test değişikliği yok).
- **Taban:** `origin/main` `5c73628` (PR #287 merge commit'i), 1 Aralık 2026 itibarıyla.
- **Son birleşen PR:** [PR #287](https://github.com/itopall/QIT/pull/287) (`5c73628`, 1 Aralık 2026) — `PROJECT_STATUS.md` içinde P6/S5/S2-j, S2-l ve S2-g satırlarını `[x]` yaptı (PR #214, #217 ve #208 MERGED). Bu belgenin PR'ı (#288) insan incelemesi bekliyor; ajan merge etmez.
- **İlişkili kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66), [Issue #166](https://github.com/itopall/QIT/issues/166), [Issue #195](https://github.com/itopall/QIT/issues/195), [Issue #155](https://github.com/itopall/QIT/issues/155) ve [Issue #205](https://github.com/itopall/QIT/issues/205) — hepsi **OPEN**; kapatma ayrı insan işlemidir.

### Şu ana kadar tamamlananlar (özet)

- **P5 (Issue #166):** S1–S4-m ve S5-a/S5-b tamamlandı; 828 koşuluk düzeltilmiş ana deney (S4-h) ve bağımsız denetimler yapıldı. Karar raporu: `docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`.
  - **OR-Tools CP-SAT:** `GO` (çözücü seçimi; üretim dağıtım onayı değildir).
  - **Adaptive LNS (Matched):** büyük ölçek/fallback için `CONDITIONAL_GO`.
  - **`lns_qaoa` (yerel CPU durum-vektörü simülatörü, QPU değil):** pilot ve üretim için `NO_GO`; yalnızca kontrollü yerel Ar-Ge için `CONDITIONAL_GO`.
- **P6/S1–S4:** Pilot hazırlık denetimi, Adaptive LNS HTTP/Web UI entegrasyonu, HTTP üzerinden CP-SAT / Adaptive LNS karşılaştırması ve ölçek karşılaştırması tamamlandı.
- **P6/S5/S1:** İki eksenli deterministik problem üreteci ve 8 koşuluk başlangıç doğrulaması (`qit_solver/p6_s5_generator.py`, `docs/reports/P6_S5_S1_GENERATOR_SMOKE_REPORT.md`) tamamlandı.
- **P6/S5/S2 hazırlık hattı (hepsi `NO_RUN`, yalnız kod ve mock test):** 108 koşuluk karşılaştırma altyapısı, HTTP yürütücü, iki koşuluk smoke yürütücü ve operatör ön kontrol/onay kapısı, başlangıç tanılaması (S2-g, PR #208), smoke-only cgroup v2 adaptörü (S2-j, PR #214, Issue #213) ve transient systemd adaptörü (S2-l, PR #217, Issue #216) birleşti. Kanıt sınıfı `AGENT_REPORTED / CI_UNVERIFIED`; gerçek cgroup yazımı, `systemd-run` veya canlı HTTP smoke kanıtı yoktur.
- **Issue #155 (OpenBLAS):** Eager import açıkları kapatıldı (PR #277), `MOCK_ONLY` doğrulama altyapısı ve denetim düzeltmeleri birleşti (PR #278–#280), güvenli yürütme adaptörü tasarımı ve inert veri sözleşmeleri eklendi (PR #281–#283). Gerçek dinamik doğrulama çalıştırılmadı (`NO_RUN`, `OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED`).
- **Stage 1A (gerçek Ubuntu izolasyon kapısı):** Geçilmedi (`STAGE1A_NOT_PASSED / BLOCKED / NO_RETRY / NO_LIVE_GO`); geçmiş deneme tüketildi, operatör bildirimi tek başına kanıt değildir. [PR #259](https://github.com/itopall/QIT/pull/259) birleşti (`392e358`; yalnız `NO_MUTATION` karar belgesi, kapıyı geçirmez); gerçek host kanıtı yoktur.

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; 1152 MiB profili `BLOCKED`; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör bu devir belgesinin PR'ını ([PR #288](https://github.com/itopall/QIT/pull/288)) inceler ve merge eder (ajan merge etmez).
2. P6/S5/S2 108 koşuluk gerçek deney ve iki koşuluk gerçek HTTP smoke **başlatılmaz** (`108_RUN_NO_GO`); bunlar için ayrı insan onayı (`AWAITING_HUMAN_APPROVAL`) ve ayrı onay kapısı gerekir. Issue #205 bu nedenle açık kalır.
3. Issue #155 için gerçek dinamik doğrulama ve Stage 1A için gerçek host kanıtı ayrı insan onayı gerektirir; mock sonuçları bunların yerine geçmez.
4. Issue #66, #166 ve #195'in kapatılması ayrı insan kararıdır; üretim hazırlığı veya 128 MiB kapsamı için ayrı onay ve ayrı issue gerekir.
