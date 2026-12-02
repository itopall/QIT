# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir. Ayrıntılı madde durumu için `PROJECT_STATUS.md` kanoniktir; bu belge yalnızca devir özetidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** Yalnızca dokümantasyon senkronizasyonu — `SESSION_HANDOFF.md` ve `PROJECT_STATUS.md` güncel duruma hizalanıyor (kod/test değişikliği yok).
- **Taban:** `origin/main` `9c44d15` (PR #297 merge commit'i), 2 Aralık 2026 itibarıyla.
- **Son birleşen PR:** [PR #297](https://github.com/itopall/QIT/pull/297) (`9c44d15`, 2 Aralık 2026) — CI durum belgesi güncellemesi. Öncesinde [PR #296](https://github.com/itopall/QIT/pull/296) (`e68978e`, 1 Aralık 2026) — repodaki ilk CI workflow'u (`.github/workflows/ci.yml`; `pytest-fast` ve ilk `pytest-full` koşusu yeşil, Issue #295 CLOSED); ayrıntı `PROJECT_STATUS.md` [CI] satırında. Öncesinde [PR #292](https://github.com/itopall/QIT/pull/292) (`74e5cba`, #205) iki koşuluk gerçek HTTP smoke kanıt paketi, **PASS**; #293 ve #294 durum belgeleri; #155 kapsam daraltılarak kapatıldı. Daha önce [PR #290](https://github.com/itopall/QIT/pull/290) (`64091e7`) smoke ve 108 yürütücülerinde `RLIMIT_AS`'i yalnız çözücü worker'a (512 MiB) uyguladı, Uvicorn'a sınır yok. Belge PR'ları: #287, #288, #259 (Stage 1A `NO_MUTATION` karar belgesi), #289, #291. Issue #213 ve #216 kapatıldı.
- **Ajan rolü notu:** Proje `CLAUDE.md`'si Claude'u salt okunur inceleyici yapar. 1 Aralık oturumunda Claude, proje sahibinin yazılı teyidiyle yürütücü olarak çalıştı (1–2 Aralık; PR #287–#297, merge'ler, smoke koşusu, CI workflow'u); kural değişmedi ve sonraki oturumlar için geçerlidir.
- **İlişkili kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66), [Issue #166](https://github.com/itopall/QIT/issues/166), [Issue #195](https://github.com/itopall/QIT/issues/195) ve [Issue #205](https://github.com/itopall/QIT/issues/205) — hepsi **OPEN**; kapatma ayrı insan işlemidir. [Issue #155](https://github.com/itopall/QIT/issues/155) 1 Aralık 2026'da kapsam daraltılarak **CLOSED**.

### Şu ana kadar tamamlananlar (özet)

- **P5 (Issue #166):** S1–S4-m ve S5-a/S5-b tamamlandı; 828 koşuluk düzeltilmiş ana deney (S4-h) ve bağımsız denetimler yapıldı. Karar raporu: `docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`.
  - **OR-Tools CP-SAT:** `GO` (çözücü seçimi; üretim dağıtım onayı değildir).
  - **Adaptive LNS (Matched):** büyük ölçek/fallback için `CONDITIONAL_GO`.
  - **`lns_qaoa` (yerel CPU durum-vektörü simülatörü, QPU değil):** pilot ve üretim için `NO_GO`; yalnızca kontrollü yerel Ar-Ge için `CONDITIONAL_GO`.
- **P6/S1–S4:** Pilot hazırlık denetimi, Adaptive LNS HTTP/Web UI entegrasyonu, HTTP üzerinden CP-SAT / Adaptive LNS karşılaştırması ve ölçek karşılaştırması tamamlandı.
- **P6/S5/S1:** İki eksenli deterministik problem üreteci ve 8 koşuluk başlangıç doğrulaması (`qit_solver/p6_s5_generator.py`, `docs/reports/P6_S5_S1_GENERATOR_SMOKE_REPORT.md`) tamamlandı.
- **P6/S5/S2 hazırlık hattı (hepsi `NO_RUN`, yalnız kod ve mock test):** 108 koşuluk karşılaştırma altyapısı, HTTP yürütücü, iki koşuluk smoke yürütücü ve operatör ön kontrol/onay kapısı, başlangıç tanılaması (S2-g, PR #208), smoke-only cgroup v2 adaptörü (S2-j, PR #214, Issue #213) ve transient systemd adaptörü (S2-l, PR #217, Issue #216) birleşti. Kanıt sınıfı `AGENT_REPORTED / CI_UNVERIFIED`; gerçek cgroup yazımı, `systemd-run` veya canlı HTTP smoke kanıtı yoktur. **PR #290 (#205):** İlk gerçek smoke (`SERVER_STARTUP_FAILED`) yürütücünün 512 MiB'i Uvicorn'a uygulamasından kaynaklanıyordu (OR-Tools import'u ~944 MiB sanal adres ister, `AGENT_REPORTED`). Yürütücüler pilot ve P6/S1–S4 modeline hizalandı: worker 512 MiB, Uvicorn sınırsız (kabul edilen risk). Böylece iki koşuluk smoke 1152 MiB adayına, cgroup/systemd adaptörlerine veya Stage 1A'ya bağlı değildir; 1152 MiB `BLOCKED` kalır. Rapor: `docs/reports/P6_S5_205_WORKER_ONLY_RLIMIT_NO_RUN.md`.
- **Issue #155 (OpenBLAS):** Eager import açıkları kapatıldı (PR #277), `MOCK_ONLY` doğrulama altyapısı ve denetim düzeltmeleri birleşti (PR #278–#280), güvenli yürütme adaptörü tasarımı ve inert veri sözleşmeleri eklendi (PR #281–#283). 1 Aralık 2026 tek seferlik bare-host tanı sondası (tasarım Kapı 1, Seviye 1 yazılı istisna, `NO_RETRY`): worker 512 MiB ve 128 MiB, ebeveyn `OPENBLAS_NUM_THREADS=4`, 4/4 koşu exit 0, OpenBLAS yüklenmedi, #96 asılması tekrarlanmadı (`OPERATOR_REPORTED`, [yorum](https://github.com/itopall/QIT/issues/155#issuecomment-7324530508)); insan kararıyla kapsam daraltılıp kapatıldı (`SCOPE_NARROWED_CLOSED`, [yorum](https://github.com/itopall/QIT/issues/155#issuecomment-7324573772)); `OPENBLAS_RUNTIME_RESOLUTION=RESOLVED` iddia edilmez; Paket B–F yürütme adaptörü ve A9 izole test-ortamı hattı iptal, `docs/openblas_*_NO_RUN.md` tarihsel kayıt; threads=1 hücreleri, adaptör kanıt alanları ve büyük problemler test edilmedi.
- **Stage 1A (gerçek Ubuntu izolasyon kapısı):** Geçilmedi (`STAGE1A_NOT_PASSED / BLOCKED / NO_RETRY / NO_LIVE_GO`); geçmiş deneme tüketildi, operatör bildirimi tek başına kanıt değildir. [PR #259](https://github.com/itopall/QIT/pull/259) birleşti (`392e358`; yalnız `NO_MUTATION` karar belgesi, kapıyı geçirmez); gerçek host kanıtı yoktur. 22 Kasım insan kararı `MAINTAIN_BLOCKED_AND_ARCHIVE` (`docs/stage1a_human_decision_record.md`); PR #290 sonrası smoke çalıştırma yolu için ön koşul değildir.

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; 1152 MiB profili `BLOCKED`; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İki koşuluk gerçek HTTP smoke **PASS** (`smoke-20261201T200609Z-e516edff`, PR #292; onay kaydı ve sonuç Issue #205 yorumunda). Kalan insan kararları: smoke sonucunun incelenmesi (`EXECUTED_AWAITING_HUMAN_REVIEW`) ve Issue #205'in kapatılması. PR #290 ChatGPT kod incelemesi olmadan birleşti; "sunucu sınırı bilinçli bir güvenlik tercihi miydi?" sorusu açıktır.
2. P6/S5/S2 108 koşuluk gerçek deney smoke PASS'e rağmen ayrı kapsam, kaynak bütçesi ve insan onayı ister (`108_RUN_NO_GO`). Uzun yük altında ek fiziksel bellek yalıtımı gerekip gerekmediği incelenmedi.
3. Stage 1A için gerçek host kanıtı ayrı insan onayı gerektirir; mock sonuçları bunun yerine geçmez. 1 Aralık'ta bir yan oturum, Stage 1A'nın bugün hiçbir çalışan yolu engellemediğini kodla gösterdi ve "kapsam dışı / arşivde kalır" kararını önerdi; #155 tanı sondasından sonra insan kararıyla kapsam daraltılıp kapatıldı (`OPERATOR_REPORTED`, `RESOLVED` iddia edilmez). Benzer bir OpenBLAS asılması yeniden görülürse yeni issue açılır.
4. CI: ana ağaçtaki izlenmeyen `.github/workflows/ci.yml` taslağı proje sahibinin onayıyla 2 Aralık'ta `/home/vest/qit_archives/untracked_ci_taslak_20261201/` altına taşındı (`ARCHIVE_INDEX.md`'de kayıtlı); yerel `main` `9c44d15`'e ileri sarıldı. İlk `pytest-full` koşusu elle yapıldı ve geçti (run 46819763023); runner'da 76 testin atlanma nedeni incelenmedi.
5. Issue #66, #166 ve #195'in kapatılması ayrı insan kararıdır; üretim hazırlığı veya 128 MiB kapsamı için ayrı onay ve ayrı issue gerekir.
