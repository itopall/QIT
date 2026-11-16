# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** P6/S5/S1 — CP-SAT ve Adaptive LNS (Matched) İki Eksenli Problem Üreteci Geliştirme ve 8 Koşuluk Başlangıç Doğrulaması (Smoke).
- **Taban:** `origin/main` `55103d2f79f52847e120c4d6f78dee79bf3997ab` (PR #194 merge commit'i).
- **Dal (Branch):** `task/p6-s5-s1-generator-smoke` (İzole worktree: `/home/vest/QIT-worktrees/task-p6-s5-s1-generator-smoke`).
- **İlişkili Kayıtlar:** [Issue #195](https://github.com/itopall/QIT/issues/195) — **OPEN** (P6/S5 Bilimsel Karşılaştırma Protokolü), [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (Solver MVP pilot kapısı), [Issue #166](https://github.com/itopall/QIT/issues/166) — **OPEN** (P5 Hibrit Karşılaştırma).
- **Gerçekleştirilen Geliştirmeler ve Doğrulamalar:**
  1. **İki Eksenli Deterministik Problem Üreteci (`qit_solver/p6_s5_generator.py`):**
     - Eksen 1: $S_{\text{instance}} \in \{101, 102\}$ problem matrislerini (maliyet, kapasite, uygunluk) deterministik olarak üretir.
     - Eksen 2: $S_{\text{solver}} = 42$ çözücü dahili arama tohumu olarak iletilir.
     - Aynı $(n, \text{profil}, S_{\text{instance}})$ üçlüsü birebir aynı sözlüğü ve aynı kanonik SHA-256 özetini üretir (Determinizm).
     - Farklı tohumlar gerçekten farklı maliyet matrisleri ve uygunluk kısıtları oluşturur (Çeşitlilik).
  2. **Matched Instance İlkesi:**
     - Her $(n, \text{profil}, S_{\text{instance}})$ problem örneği tekil olarak üretilip dondurulur; CP-SAT ve Adaptive LNS birebir aynı girdiyi çözer.
  3. **8 Koşuluk Karşılaştırma ve Gerçek Ağ Kanıtı (`scripts/run_p6_s5_cpsat_lns_smoke.py`):**
     - $n=20$, 2 zorluk profili (`balanced`, `tight_constrained`), 2 instance tohumu (`101`, `102`), 2 çözücü (`cp_sat`, `adaptive_lns_matched`) $\to$ **8 koşu**.
     - `127.0.0.1` izole tek worker Uvicorn sunucusu üzerinden gerçek TCP loopback HTTP ölçümü yapıldı.
     - TestClient bellek-içi simülasyonu ikincil olarak ayrı ölçüldü (`testclient_latency_ms`); ağ kanıtı yerine konulmadı (R-01/R-02/R-05 güvenceleri).
     - Sonuçlar: 8/8 %100 `VALID`, 0 timeout_crash.
     - CP-SAT: `OPTIMAL` / `PROVEN_OPTIMAL`.
     - Adaptive LNS: `FEASIBLE` / `NONE` (Anti-elevation güvencesi korundu).
     - `cra_n20_tight_constrained_inst101` örneğinde CP-SAT 647.0 (optimal) bulurken LNS 648.0 bularak gerçek sezgisel arama farkını kanıtlamıştır.
  4. **Fail-Closed Negatif Testler:**
     - PMS problemi Adaptive LNS için 422 `UNSUPPORTED_CAPABILITY` (PASS).
     - Küçük CRA ($n=3 \le 4$) Adaptive LNS için 422 `UNSUPPORTED_CAPABILITY` (PASS).
  5. **Hedef ve Regresyon Testleri (`tests/test_p6_s5_generator_smoke.py`):**
     - 27 deterministik hedefli test (27/27 PASS; S1-01 4/4 SHA eşitliği, S1-02/S1-04 sunucu başlatılamama ve kanonik dizin R-05 koruması, S1-03/S1-05 kabul kapısı, benzersiz matris ve HTTP 422 negatif kanıt doğrulaması).
     - Tüm P6 test paketi: 86/86 PASS.
  6. **ChatGPT İnceleme Bulguları Giderildi (S1-01, S1-02, S1-03, S1-04, S1-05):**
     - S1-01: `P6_S5_S1_GENERATOR_SMOKE_REPORT.md` içindeki hardcoded SHA-256 değerleri kanonik üreteç/JSON/CSV özetleriyle senkronize edildi.
     - S1-02: `scripts/run_p6_s5_cpsat_lns_smoke.py` `main()` içine sunucu başlatılamama durumunda fail-closed nonzero (1) çıkışı ve R-05 artefakt koruması eklendi.
     - S1-03: `validate_smoke_acceptance_gate` fonksiyonu ile 8/8 VALID, 0 crash, %100 negatif test başarı kapısı fail-closed bağlandı.
     - S1-04: `save_smoke_reports` kanonik `reports/` dizinine `force_non_network=True` dahil hiçbir non-network verinin yazılmasını kabul etmeyecek şekilde fail-closed kilitlendi (R-05).
     - S1-05: Kabul kapısına 8 benzersiz (profil, tohum, çözücü) kombinasyon denetimi ile tam 2 ayrı PMS ve n<=4 küçük CRA için HTTP 422 `UNSUPPORTED_CAPABILITY` kanıt eşleşmesi eklendi.
- **Kanıt ve Raporlar:**
  - Rapor Belgesi: `docs/reports/P6_S5_S1_GENERATOR_SMOKE_REPORT.md`
  - Veri Artefaktları: `reports/p6_s5_s1_generator_smoke.json`, `reports/p6_s5_s1_generator_smoke.csv`, `reports/p6_s5_s1_generator_smoke.md`
  - Üreteç Modülü: `qit_solver/p6_s5_generator.py`
  - Yürütme Betiği: `scripts/run_p6_s5_cpsat_lns_smoke.py`
  - Test Paketi: `tests/test_p6_s5_generator_smoke.py`

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör P6/S5/S1 PR'ını inceler ve merge eder (ajan doğrudan main'e push yapmaz, merge etmez).
2. Issue #195, Issue #66 ve Issue #166 açık (**OPEN**) kalmaya devam eder; kapatılması ayrı insan işlemidir.
3. Sonraki aşamaya (`P6/S5/S2` düşük bütçeli pilot) insan onayı olmadan geçilmez (`AWAITING_HUMAN_APPROVAL`).
