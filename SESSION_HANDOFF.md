# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** P6/S4-b — CP-SAT ile Adaptive LNS (Matched) Yöntemlerinin n=20, 40, 60, 80 Ölçeklerinde ve İki Zorluk Profilinde (Dengeli ve Sıkı/Kısıtlı) Karşılaştırması (Metodoloji Düzeltmesi).
- **Taban:** `origin/main` `afeefc957c162dbacdb8427a0b599a66f44d7b25` (PR #193 merge — P6/S3 karşılaştırması sonrası).
- **Dal (Branch):** `task/p6-s4-cpsat-lns-comparison` (İzole worktree: `/home/vest/QIT-worktrees/task-p6-s4-cpsat-lns-comparison`).
- **PR:** #194 (`task/p6-s4-cpsat-lns-comparison`).
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (Solver MVP pilot kapısı), [Issue #166](https://github.com/itopall/QIT/issues/166) — **OPEN** (P5 Hibrit Karşılaştırma ve Yöntem Seçimi).
- **P6/S4-b Doğrulanan ve Uygulanan Esaslar:**
  1. **Zorluk Profilleri ve Ölçekler:**
     - $n \in \{20, 40, 60, 80\}$ kısıtlı kaynak atama (`constrained_resource_allocation`) problemleri.
     - `balanced` (dengeli): Bol kaynak kapasitesi ($\sum cap \ge 1.4 \times n$), tam uygunluk, DROP cezası 250.0.
     - `tight_constrained` (sıkı/kısıtlı): Darboğaz kapasite ($\sum cap = n$, sıfır marj), kısıtlı uygunluk (her iş için yalnızca 2 kaynak), yüksek DROP cezası 500.0.
  2. **Tohumlama Metodolojisi ve Eşleşen Tekrarlar (Seed Methodology):**
     - Temel tohum `seed=42` olup, Tekrar #1 için `seed=52` ($42 + 10 \times 1$) ve Tekrar #2 için `seed=62` ($42 + 10 \times 2$) uygulanmıştır.
     - CP-SAT (`random_seed`) ve Adaptive LNS (`seed`) eşleşen her tekrarda birebir aynı tohumu almıştır (#1 -> 52, #2 -> 62).
     - Her iki yöntemde eşit 5.0s süre bütçesi uygulanmıştır.
     - En fazla 2 tekrar (repeat 1 ve 2); toplam 32 kontrollü koşu (828 koşuluk ağır deney yapılmamıştır).
     - Çalıştırılmayan deneyler `unrun_count=0` (0 NOT_RUN).
  3. **Ağ Ölçümü ve TestClient Ayrımı:**
     - Gerçek `127.0.0.1` tek-worker Uvicorn HTTP loopback soket ölçümleri (`real_uvicorn_latency_ms`) birincil ağ kanıtı olarak toplanmıştır.
     - TestClient bellek-içi simülasyonu (`testclient_latency_ms`) bağımsız raporlanmış; gerçek ağ ölçümü yerine konulmamıştır.
  4. **Metrikler ve Çözüm Karakteristiği:**
     - Maliyet, çözücü süresi, gerçek HTTP gecikmesi, fizibilite ve kanıt durumu raporlanmıştır.
     - $n=20, 40, 60$ ve $n=80$ dengeli profilde CP-SAT ve Adaptive LNS aynı optimal maliyete ulaşmıştır.
     - **n=80 Sıkı Profil Eşleşen Örnek Doğrulaması:** CP-SAT maliyeti $2223.0$ ve Adaptive LNS maliyeti $2605.0$ sonuçlarının birebir aynı deterministik problem örneğinden (`cra_n80_tight_constrained_s42`) geldiği doğrulanmıştır.
     - **Çözücü Süre Sınırı Ayrımı:** $n=80$ sıkı profilde CP-SAT'ın 5.0s çözücü süresi sınırına ulaşıp geçerli fizibil çözüm üretmesi (`status_code=200`, `VALID`, `FEASIBLE`, `timed_out=False`, `error_code=None`), HTTP 504 Gateway Timeout, soket kesintisi veya alt-süreç çökmesinden (500/507) kesin olarak ayrılmıştır.
     - Fizibilite: 32 koşunun tamamında kısıt ihlali yoktur (`VALID`, %100 fizibilite).
     - Hata oranı: 0 hata, 0 timeout çökmesi.
     - Bellek: Linux alt-süreç `RLIMIT_AS 512 MiB` tavanı uygulanmış; dinamik RSS telemetrisi HTTP yanıtında yer almadığından `NOT_MEASURED` olarak dürüstçe raporlanmıştır.
  5. **Anti-Elevation ve Bilimsel Sınırlar:**
     - Adaptive LNS sezgisel bir arama yöntemi olup hiçbir koşuda `PROVEN_OPTIMAL` ilan edilmemiştir (`proof_status: NONE`, `evidence_class: VALIDATED_FEASIBLE_HEURISTIC`).
     - CP-SAT varsayılan çözücü motoru olarak korunmuştur.
     - QAOA pilot kapsamı dışında (`NO_GO`) bırakılmıştır; kuantum veya istatistiksel avantaj iddiası yoktur.
  6. **Fail-Closed Kısıt Savunması:**
     - PMS çizelgeleme ve $n \le 4$ küçük problem retleri HTTP 422 `UNSUPPORTED_CAPABILITY` olarak gerçek Uvicorn üzerinde doğrulanmıştır.
  7. **Korunan Ağaç ve Dondurulmuş Veriler:**
     - H4.2 karar kılavuzu, `experiments/m3` ve dondurulmuş geçmiş deney verilerine dokunulmamıştır.
     - Issue #66 ve Issue #166 açık (**OPEN**) bırakılmıştır.
- **Kanıt ve Raporlar:**
  - Rapor: `docs/reports/P6_S4_CPSAT_ADAPTIVE_LNS_SCALE_COMPARISON_REPORT.md`
  - Veri Artefaktları: `reports/p6_s4_cpsat_lns_scale_comparison.json`, `reports/p6_s4_cpsat_lns_scale_comparison.csv`, `reports/p6_s4_cpsat_lns_scale_comparison.md`
  - Betik: `scripts/run_p6_s4_cpsat_lns_scale_comparison.py`
  - Test Paketi: `tests/test_p6_s4_cpsat_lns_scale_comparison.py` (13/13 PASS), Tüm P6 testleri (52/52 PASS).

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör P6/S4 PR'ını inceler ve merge eder (ajan doğrudan main'e push yapmaz, merge etmez).
2. Issue #66 ve Issue #166 açık (**OPEN**) kalmaya devam eder; kapatılması ayrı insan işlemidir.
3. Üretim hazırlığı veya uzak ağ dağıtımı için ayrı onay ve ayrı issue gerekir.
