# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** P6/S3 — CP-SAT ile Adaptive LNS (Matched) yöntemlerinin aynı, küçük ve deterministik `constrained_resource_allocation` ($n > 4$) problemlerinde gerçek HTTP API üzerinden karşılaştırılması ve doğrulanması.
- **Taban:** `origin/main` `e938460503c683f1da5a873a7ec1b27476a33590` (PR #192 merge — P6/S2 entegrasyonu sonrası).
- **Dal (Branch):** `task/p6-s3-cpsat-lns-comparison` (İzole worktree: `/home/vest/QIT-worktrees/task-p6-s3-cpsat-lns-comparison`).
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (Solver MVP pilot kapısı), [Issue #166](https://github.com/itopall/QIT/issues/166) — **OPEN** (P5 Hibrit Karşılaştırma ve Yöntem Seçimi).
- **Kapsam ve Kısıtlar:**
  - Küçük ve deterministik $n > 4$ kısıtlı kaynak atama problemleri ($n \in \{6, 8, 10, 12\}$) üzerinde gerçek HTTP API (`/v1/solve`) çağrılarıyla karşılaştırma yürütülmüştür.
  - Sabit seed (`seed=42`) ve eşit zaman bütçesi (5.0s) ile 3 tekrarlı ölçüm yapılmıştır (toplam 24 koşu).
  - CP-SAT varsayılan motor olarak korunmuştur; küçük modellerde küresel optimumu kanıtlamıştır (`PROVEN_OPTIMAL`).
  - Adaptive LNS (Matched) için anti-elevation kuralı korunmuş, çözümler `VALIDATED_FEASIBLE_HEURISTIC` ve `proof_status="NONE"` olarak işaretlenmiştir; asla `PROVEN_OPTIMAL` ilan edilmemiştir.
  - CPU QAOA (`lns_qaoa`) pilot dışında tutulmuştur (`NO_GO`). Kuantum avantajı / hızlanması iddiası kesinlikle yoktur.
  - Ölçülmeyen metrikler (alt-süreç anlık RSS telemetrisi HTTP yanıt şemasında yer almadığından) `NOT_MEASURED` olarak işaretlenmiştir; `RLIMIT_AS 512 MiB` tavanı tam korunmaktadır.
  - Hata senaryoları: Çizelgeleme (PMS) ve $n \le 4$ problemleri için fail-closed HTTP 422 `UNSUPPORTED_CAPABILITY` retleri doğrulanmıştır.
  - Web UI çözücü menüleri ve devre dışı bırakma (disabled) kuralları denetlenmiştir.
  - H4.2 karar kılavuzu, `experiments/m3` ve geçmiş deney verilerine dokunulmamıştır. Yeni 828 koşuluk deney çalıştırılmamıştır.
- **Kanıt ve Raporlar:**
  - Rapor: `docs/reports/P6_S3_CPSAT_ADAPTIVE_LNS_COMPARISON_REPORT.md`
  - Veri Artefaktları: `reports/p6_s3_cpsat_lns_comparison.json`, `reports/p6_s3_cpsat_lns_comparison.csv`, `reports/p6_s3_cpsat_lns_comparison.md`
  - Test Paketi: `tests/test_p6_s3_cpsat_lns_comparison.py` (10/10 PASS).

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör P6/S3 PR'ını inceler ve merge eder (ajan doğrudan main'e push yapmaz, merge etmez).
2. Issue #66 ve Issue #166 açık (**OPEN**) kalmaya devam eder; kapatılması ayrı insan işlemidir.
3. Üretim hazırlığı veya uzak ağ dağıtımı için ayrı onay ve ayrı issue gerekir.
