# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** P6/S4-b — CP-SAT ile Adaptive LNS (Matched) Yöntemlerinin n=20, 40, 60, 80 Ölçeklerinde Karşılaştırması ve Bağımsız İnceleme Düzeltmeleri (Review ID: `5925231177`).
- **Taban:** `origin/main` `afeefc957c162dbacdb8427a0b599a66f44d7b25` (PR #193 merge — P6/S3 karşılaştırması sonrası).
- **Dal (Branch):** `task/p6-s4-cpsat-lns-comparison` (İzole worktree: `/home/vest/QIT-worktrees/task-p6-s4-cpsat-lns-comparison`).
- **PR:** #194 (`task/p6-s4-cpsat-lns-comparison`).
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (Solver MVP pilot kapısı), [Issue #166](https://github.com/itopall/QIT/issues/166) — **OPEN** (P5 Hibrit Karşılaştırma ve Yöntem Seçimi).
- **P6/S4-b Bağımsız İnceleme (Review ID 5925231177: R-01..R-04 ve Yorum 6925822617: R-05) Bulgularının Giderilmesi:**
  1. **R-01 İzolasyon Düzeltmesi:** Gerçek HTTP isteğinin başarısız olması (HTTP != 200, timeout, crash) durumunda TestClient bellek-içi simülasyon gövdesinin birincil sonuca aktarılması/ödünç alınması kesin olarak engellendi (`active_body = real_body`; `val_status = ERROR`; `is_feasible = False`; maliyet ve proof temizlenir). Test 10 ve Test 11 ile hata enjeksiyonu doğrulandı.
  2. **R-02 Sahte PASS Engeli:** Gerçek Uvicorn HTTP sunucusunun bulunmadığı durumlarda negatif testlerin sahte PASS üretmesi engellendi; açıkça `NOT_RUN (BLOCKED)` durumu raporlandı. Test 12 ile doğrulandı.
  3. **R-03 Örnek Çeşitliliği ve Yürütme Ayrımı:** 32 birincil kaydın 32 bağımsız rassal instance olmadığı, 8 temel deterministik problem yapılandırması $\times$ 2 çözücü $\times$ 2 tohumdan oluştuğu açıklandı. 32 birincil gerçek ağ koşusu ile 32 ikincil TestClient simülasyonunun birbirinden bağımsız yürütüldüğü belgelendi. İki tekrarla genellenebilir ölçeklenme kanunu veya istatistiksel üstünlük kurulamayacağı teyit edildi. Test 13 ile doğrulandı.
  4. **R-04 Deterministik Regresyon Testleri:** R-01/R-02/R-03 için hedefli testler eklendi.
  5. **R-05 Uvicorn Başlatılamama Durumunda Fail-Closed ve Artefakt Koruması:** Gerçek Uvicorn sunucusu başlatılamadığında `main()` fail-closed durarak kontrollü hata (`exit code 1`) verir; `run_scale_comparison` çağrılmaz, `save_scale_reports` mevcut kanonik gerçek ağ raporlarının (`reports/p6_s4_cpsat_lns_scale_comparison.*`) üzerine yazmaz. Gerçek ağ kanıtı olmayan veriler kaydedilmek istendiğinde `save_scale_reports` `RuntimeError` fırlatır (`force_non_network=True` gerektirir) ve raporda açıkça `NO_REAL_NETWORK_EVIDENCE` işaretlenir. Test 14, 15 ve 16 ile doğrulandı (20/20 PASS).
- **Kanıt ve Raporlar:**
  - Rapor: `docs/reports/P6_S4_CPSAT_ADAPTIVE_LNS_SCALE_COMPARISON_REPORT.md`
  - Veri Artefaktları: `reports/p6_s4_cpsat_lns_scale_comparison.json`, `reports/p6_s4_cpsat_lns_scale_comparison.csv`, `reports/p6_s4_cpsat_lns_scale_comparison.md`
  - Betik: `scripts/run_p6_s4_cpsat_lns_scale_comparison.py`
  - Test Paketi: `tests/test_p6_s4_cpsat_lns_scale_comparison.py` (20/20 PASS), Tüm P6 testleri (59/59 PASS).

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
