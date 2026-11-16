# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** P6/S3 CP-SAT ile Adaptive LNS (Matched) Karşılaştırması ve **P6/S3-b Bağımsız Doğrulaması**.
- **Taban:** `origin/main` `e938460503c683f1da5a873a7ec1b27476a33590` (PR #192 merge — P6/S2 entegrasyonu sonrası).
- **Dal (Branch):** `task/p6-s3-cpsat-lns-comparison` (İzole worktree: `/home/vest/QIT-worktrees/task-p6-s3-cpsat-lns-comparison`).
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (Solver MVP pilot kapısı), [Issue #166](https://github.com/itopall/QIT/issues/166) — **OPEN** (P5 Hibrit Karşılaştırma ve Yöntem Seçimi).
- **P6/S3-b Doğrulanan ve Uygulanan Esaslar:**
  1. **TestClient ile Gerçek Uvicorn Ölçümlerinin Açık Ayrımı:**
     - TestClient bellek-içi doğrudan ASGI simülasyonudur; işletim sistemi ağ soketi içermez ve **gerçek ağ HTTP kanıtı olarak sunulamaz**.
     - Gerçek ağ HTTP kanıtı, yalnızca `127.0.0.1` üzerinde tek worker olarak izole alt-süreçte başlatılan Uvicorn sunucusuna `urllib.request` ile yapılan gerçek HTTP istekleri ile toplanmıştır.
  2. **Metrik Kaynaklarının Açık Beyanı:**
     - **HTTP Gecikmesi (`real_uvicorn_latency_ms`):** İstemci wall-clock TCP loopback soket RTT süresi (CP-SAT ort ~210ms, LNS ort ~815ms).
     - **TestClient Gecikmesi (`testclient_latency_ms`):** Bellek-içi ASGI aktarım süresi (CP-SAT ort ~215ms, LNS ort ~825ms).
     - **Çözücü Süresi (`solver_wall_seconds`):** İzole alt-süreçte çözücü motorunun saf çalışma süresi (`evidence.solver_wall_seconds`; CP-SAT ort ~0.088s, LNS ort ~0.70s).
     - **Bellek Metriği:** Linux alt-süreç `RLIMIT_AS 512 MiB` tavanı ile kısıtlanmıştır; HTTP yanıt şemasında dinamik RSS yer almadığından `NOT_MEASURED` olarak açıkça işaretlenmiştir.
  3. **Deterministik 24 Koşu Sınırı:**
     - $n \in \{6, 8, 10, 12\}$ kısıtlı kaynak atama problemlerinde 3 tekrar (24 koşu, seed=42) sınırı korunmuş; 828 koşuluk deney yapılmamıştır.
     - CP-SAT `PROVEN_OPTIMAL`, LNS ise anti-elevation kuralı gereği `NONE` / `VALIDATED_FEASIBLE_HEURISTIC` olarak mühürlenmiştir.
  4. **Fail-Closed Retleri ve UI Sözleşmesi:**
     - PMS ve $n \le 4$ için HTTP 422 `UNSUPPORTED_CAPABILITY` retleri hem gerçek Uvicorn hem TestClient üzerinde PASS vermiştir.
     - `index.html`, `app.js`, `business_allocation.js` ve `json_solve.js` sözleşmesi doğrulanmıştır.
  5. **Dokunulmazlık ve Güvenlik:**
     - H4.2 karar kılavuzu, `experiments/m3` ve geçmiş deney verilerine dokunulmamıştır.
     - Issue #66 ve Issue #166 açık (**OPEN**) bırakılmıştır.
- **Kanıt ve Raporlar:**
  - Rapor: `docs/reports/P6_S3_CPSAT_ADAPTIVE_LNS_COMPARISON_REPORT.md`
  - Veri Artefaktları: `reports/p6_s3_cpsat_lns_comparison.json`, `reports/p6_s3_cpsat_lns_comparison.csv`, `reports/p6_s3_cpsat_lns_comparison.md`
  - Betik: `scripts/run_p6_s3_cpsat_lns_comparison.py`
  - Test Paketi: `tests/test_p6_s3_cpsat_lns_comparison.py` (12/12 PASS).

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör P6/S3 PR #193'ü inceler ve merge eder (ajan doğrudan main'e push yapmaz, merge etmez).
2. Issue #66 ve Issue #166 açık (**OPEN**) kalmaya devam eder; kapatılması ayrı insan işlemidir.
3. Üretim hazırlığı veya uzak ağ dağıtımı için ayrı onay ve ayrı issue gerekir.
