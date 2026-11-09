# [M3/WP7][A1] 12 Açık Riskin Sınıflandırılması ve Sentetik Kapanış Planı (WP7_A1_RISK_DISPOSITION_PLAN)

- **Belge Kimliği:** `WP7_A1_RISK_DISPOSITION_PLAN`
- **Tarih:** 2026-11-09 (Revizyon 2 — PR #134 REWORK İnceleme Düzenlemeleri)
- **Hazırlayan ve Rol:** Antigravity (Yapay Zekâ Ajanı — Güvenlik Planlaması ve Statik Kod Analizi)
- **Kapsam:** QIT Milestone M3 / Workstream WP7 Aşama A1 sentetik katmanında bekleyen 12 açık riskin (§7 OPEN RISKS) tek tek sınıflandırılması, A1 içi sentetik çözülebilenlerin planlanması ve OS/denetim gerektirenlerin sonraki aşamalara açık kabul kriterleriyle aktarılması.
- **İlgili GitHub Issue:** [Issue #133](https://github.com/itopall/QIT/issues/133) (`[M3/WP7][A1] 12 açık riskin sınıflandırılması ve sentetik kapanış planı`)
- **İlgili Taslak PR'lar:**
  - [PR #134](https://github.com/itopall/QIT/pull/134) (`task/133-m3-wp7-a1-risk-disposition` — Bu Risk Planı Taslağı)
  - [PR #132](https://github.com/itopall/QIT/pull/132) (`task/131-m3-wp7-a1-audit-readiness` — Audit Hazırlık Raporu / PR #134 Base Dalı)
  - [PR #126](https://github.com/itopall/QIT/pull/126) (`task/123-m3-wp7-f007-pids-budgeting` — F-007)
  - [PR #128](https://github.com/itopall/QIT/pull/128) (`task/123-m3-wp7-f006-secure-launch` — F-006)
  - [PR #130](https://github.com/itopall/QIT/pull/130) (`task/129-m3-wp7-f006-secure-launcher-interface` — Adapter)
- **Aşama ve Yetki Durumu:**
  - A1 Statüsü: strictly **`PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`**
  - Kod Değişikliği: strictly **`NONE`** (yalnızca dokümantasyon ve statik analiz)
  - Test Koşumu: strictly **`NOT_RUN`** (kod değiştirilmedi)
  - A1-F-006: strictly **`OPEN / BLOCKED`**
  - A1-F-007: strictly **`REWORK`**
  - 35 Canlı OS Testi: strictly **`NOT_RUN`**
  - NORM-06 / NORM-12: strictly **`BLOCKED`**
  - DEC-0025: strictly **`UNVERIFIED_LOCAL_INPUT`**
  - A2–A5 İleri Yetki Kapıları: strictly **`NOT_AUTHORIZED`**
  - Risk Kapatma Durumu: strictly **`PROPOSED`** (hiçbir risk resmen `CLOSED` yapılmamıştır)

---

## 1. Yetki Kapsamı, Güvenlik Kilitleri, Temel İlkeler ve Merge Topolojisi

### 1.1 İnsan Operatör Yetki Kapsamı
Kullanıcı (İnsan Operatör), A1'in tamamlanması amacıyla **önce 12 açık riski tek tek değerlendirip A1'de sentetik olarak çözülebilenleri çözme, OS gerektirenleri ise sonraki aşamalara açık kabul kriterleriyle taşıma planı hazırlanmasını** onaylamıştır.

> [!IMPORTANT]
> **Katı Yetki Sınırı:** Bu onay ve bu plan belgesi:
> 1. A1 aşaması için nihai bir kabul (`ACCEPT`) **DEĞİLDİR**.
> 2. PR #126, #128, #130, #132 veya #134 için bir birleştirme (`merge`) yetkisi **DEĞİLDİR**.
> 3. Gerçek işletim sistemi (OS), cgroup v2, root veya namespace testi yapma yetkisi **DEĞİLDİR**.
> 4. A2–A5 aşamalarına geçiş veya yetki açma onayı **DEĞİLDİR**.
> 5. 12 riskten herhangi birinin resmen `CLOSED` olarak işaretlenmesi **DEĞİLDİR**.

### 1.2 Temel Metodolojik İlke: Mock PASS ≠ Gerçek OS Kanıtı
Python çalışma zamanında in-memory mock nesneler, sentetik durum makineleri ve fixture'lar ile alınan `PASS` sonuçları, hiçbir koşulda Linux çekirdeği düzeyinde doğrulanmış bir işletim sistemi güvenlik kanıtı (`PROVEN_OS_EVIDENCE`) sayılamaz. Bu plan, sentetik dünyada çözülebilecek yazılımsal fail-closed sözleşmeleri ile çekirdek düzeyinde tecrit gerektiren fiziksel OS sınırlarını birbirinden kesin olarak ayırır.

### 1.3 Git Dalı, Kanonik Kaynak Teyidi ve Doğrulanmış Merge Topolojisi
- **Base Ref:** `task/131-m3-wp7-a1-audit-readiness` (PR #132)
- **Head Ref:** `task/133-m3-wp7-a1-risk-disposition` (PR #134)
- **Merge Topolojisi Kuralı:** PR #134 doğrudan `main` dalını hedeflemez; temelini PR #132 dalından alır. PR #132 bağımsız denetim ve insan operatör onayıyla ana hatta alınmadan veya onay zinciri tamamlanmadan PR #134 kesinlikle tek başına birleştirilemez (`merge`).
- **Kanonik Kaynak Teyidi:** Bu belgede atıfta bulunulan tüm normatif ve mimari referanslar deponun mevcut kanonik belgeleriyle (`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`, `docs/m3/WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT.md`, `PROJECT_INSTRUCTIONS.md`, `PROJECT_STATE.md`) teyit edilmiştir. Depoda bulunmayan kurgusal referanslar (`START_ARCHITECTURE.md` vb.) tamamen ayıklanmıştır.
- **12 Riskin Doğrulanması:** Bölüm 2'deki 12 açık risk kimliği, tanımı, durumu ve mimari sınırı, PR #132 §7 tablosu ile harfiyen eşleştirilmiş ve teyit edilmiştir.

---

## 2. PR #132 §7'deki 12 Açık Riskin Aynen Çıkarılan Listesi ve İzlenebilirlik Tablosu

Aşağıdaki tablo, `docs/m3/WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT.md` belgesinin §7 bölümünde yer alan 12 açık riski, orijinal risk kimliklerini ve metinlerini **birebir koruyarak** sunar; mevcut kod/doküman satır kanıtı, güvenlik etkisi, bağımlı PR ve mevcut test kanıtı ile eşleştirir:

| Risk Kimliği | Alan / Norm | Orijinal Tanım (PR #132 §7) | Orijinal Durum | Orijinal Mevcut Kod / Mimari Sınır (PR #132 §7) | Kod / Doküman Satır Kanıtı | Güvenlik Etkisi | Bağımlı PR | Mevcut Test Kanıtı |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **RISK-A1-01** | §4.1 / Boolean Spoofing | Backend-reported booleans (`has_os_proof`, `is_synthetic_model`) | **OPEN** | Yalnızca Python nesne niteliğine dayalıdır. Yazılımsal `f006_status` kontrolü donanım/çekirdek güven sınırı oluşturmaz. | `experiments/m3/cgroup_lifecycle_guard.py`: satır 2013–2030; `secure_launcher_adapter.py`: satır 68–76 | Sahte backend veya manipüle edilmiş guard konfigürasyonu sahte boolean nitelikleri döndürerek korumalı mod denetimlerini atlatabilir. | PR #130, PR #128 | Mock `PASS` (34 test); gerçek OS kanıtı yok. |
| **RISK-A1-02** | §4.2 / Path Sandbox | Sentetik mod yol denetimi (`/sys`, `/proc` prefix) | **OPEN** | Yalnızca `startswith` dizge kontrolüdür; symlink, `..`, bind mount ve alternatif cgroup yollarını kapsamaz. | `experiments/m3/secure_launcher_adapter.py`: satır 320–329 | Mock test parametresi olarak verilen `slice_dir` yolu symlink veya `..` ile `/sys` veya `/proc` altına yönlendirilerek konak sisteminde izinsiz dosya manipülasyonu yapılabilir. | PR #130 | Mock `PASS` (`test_mock_isolation_rejects_real_sys_fs`); symlink/traversal testi eksik. |
| **RISK-A1-03** | §4.3 / Fake Limit Files | Standalone adaptörün ext4/tmpfs limit dosyalarını kabulü | **OPEN / NOT_PROVEN** | `_verify_limits_on_disk` dosya sistemi büyü sayısını (`cgroup2fs 0x63677270`) denetlemez. Entegre akışta da canlı OS kanıtı yoktur. | `experiments/m3/secure_launcher_adapter.py`: satır 488–520 | Standalone kullanımda saldırgan normal bir ext4/tmpfs klasörüne `pids.max` ve `memory.max` yazarak adaptörü limitlerin işletim sistemince dayatıldığına ikna edebilir. | PR #130, PR #126 | Mock `PASS` (Review 2 bütçe testleri); dosya sistemi türü denetimi yok. |
| **RISK-A1-04** | §4.4 / Receipt Persistence | `_CONSUMED_RECEIPT_REGISTRY` in-memory tekil tüketim | **OPEN** | Python süreç içi `set` kümesidir; çökme/restart ve çoklu süreçte dayanıklı değildir. SQLite entegrasyonu henüz icra edilmemiştir. | `experiments/m3/secure_launcher_adapter.py`: satır 116–123, 310–318 | Süreç çöktüğünde veya yeniden başlatıldığında bellek içi `set` sıfırlanır; daha önce tüketilmiş makbuz tekrar kullanılarak çift harcama (double-spend/replay) yapılabilir. | PR #130, PR #128 | Mock `PASS` (`test_receipt_reuse_prohibited`); kalıcılık testi yok. |
| **RISK-A1-05** | NORM-06 / Host Security | Tek kullanıcılı çalışma ortamı (`vest`, UID 1000) | **BLOCKED** | Ayrık sistem kullanıcısı (`qit_worker`) veya mount namespace kurulmamıştır; SQLite ve cgroup manipülasyon riski mevcuttur. | `docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`: §3, NORM-06; `PROJECT_INSTRUCTIONS.md` | Denetlenen işçi süreçleri ile denetçi aynı Linux kullanıcısı altında çalıştığından, işçi süreci defter dosyasını veya cgroup dosyalarını doğrudan bozabilir. | Yok (Mimari / Çevre) | `NOT_RUN` (canlı kullanıcı ayrımı testi yok). |
| **RISK-A1-06** | A1-F-006 / Pre-admission | Host yürütme penceresi (pre-admission fork-bomb) | **OPEN / BLOCKED** | Mevcut `subprocess.Popen` akışında süreç cgroup'a eklenene kadar konak makinede fork yapabilir. Ayrık C binary'si yoktur. | `experiments/m3/cgroup_lifecycle_guard.py`: satır 1980–2050; `DEC_F006_SECURE_LAUNCHER_SELECTION.md` | `Popen` çağrısı ile PID'nin cgroup'a yazılması arasındaki zaman penceresinde kontrolsüz alt süreçler türetilerek konak kaynakları tüketilebilir. | PR #128, PR #130 | Mock `PASS` (durum makinesi); gerçek çekirdek önleme testi yok. |
| **RISK-A1-07** | A1-F-007 / Pids Accounting | Linux cgroup v2 pids controller iş parçacığı sayımı | **REWORK / UNVERIFIED** | Çekirdek her thread'i (`task_struct`) PID sayar. CP-SAT ve OpenBLAS thread patlamaları gerçek QPU/sunucu ortamında test edilmemiştir. | `experiments/m3/cgroup_lifecycle_guard.py`: satır 100–140, 2090–2105; `test_f007_pids_budgeting.py` | `pids.max` bütçesi çok dar tutulursa CP-SAT veya BLAS kütüphaneleri iş parçacığı açarken `EAGAIN` alır; çok geniş tutulursa fork-bomb koruması işlevsiz kalır. | PR #126 | Mock `PASS` (27 test); gerçek çok çekirdekli donanım kanıtı yok. |
| **RISK-A1-08** | NORM-10 / Durable Contract | SQLite defter makbuz tekil tüketimi canlı entegrasyonu | **PROPOSED_CONTRACT** | SQLite `consumed_cleanups` şeması mevcuttur fakat `SecureLauncherLifecycleAdapter` ile canlı çalışma zamanı entegrasyonu icra edilmemiştir. | `experiments/m3/benchmark_ledger.py`: satır 210–250; `secure_launcher_adapter.py`: satır 346–355 | Adaptör defter arayüzünü mock nesne ile test etmiştir; gerçek `BenchmarkLedger` ile çalışma zamanında atomik `BEGIN IMMEDIATE` tekil tüketim kanıtlanmamıştır. | PR #130 | Ayrı mock testleri PASS; uçtan uca canlı entegrasyon `NOT_RUN`. |
| **RISK-A1-09** | NORM-12 / Recovery | Canlı tek kullanıcılı ana makinede otomatik kurtarma | **BLOCKED** | Otomatik kurtarma fail-closed olarak kilitlidir; `BlockedAutomatedRecoveryError` fırlatır. İnsan operatör müdahalesi gerektirir. | `experiments/m3/cgroup_lifecycle_guard.py`: satır 1800–1850; NORM-12 | Kilitlenen veya askıda kalan işçi süreçleri durumunda sistem otomatik kurtarma yapamaz; manuel operatör müdahalesi gerekene kadar iş kuyruğu tıkanır. | PR #126, PR #128 | Mock `PASS` (`BlockedAutomatedRecoveryError` fırlatma doğrulanmıştır). |
| **RISK-A1-10** | Dış Denetim | Gerçek bağımsız üçüncü taraf denetimi | **NOT_PERFORMED** | Harici profesyonel güvenlik/audit denetimi henüz icra edilmemiştir. Ajan raporu yalnızca hazırlık niteliğindedir. | `docs/m3/WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT.md`: §1, §9 | Üçüncü taraf bağımsız denetçi onayı olmadan güvenlik iddiaları tarafsız kurumsal geçerlilik kazanamaz. | PR #132, Issue #131 | `NOT_PERFORMED`. |
| **RISK-A1-11** | Canlı OS Testleri | 35 negatif ve canlı işletim sistemi testi | **NOT_RUN** | Canlı root, cgroup v2, namespace veya clone3 testi çalıştırılmamıştır. | `docs/m3/WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT.md`: §1, §5.2 | Çekirdek düzeyindeki yarış durumları, UID yetki kontrolleri ve cgroup v2 limit zorlamaları gerçek sistemde kanıtlanmamıştır. | PR #126, PR #128, PR #130 | strictly `NOT_RUN`. |
| **RISK-A1-12** | İleri Aşamalar | A2–A5 yetki kapıları | **NOT_AUTHORIZED** | A2 (ayrık C launcher prototipi ve kısıtlı OS testleri) ve sonraki aşamalara geçiş kesinlikle yetkisizdir. | `PROJECT_INSTRUCTIONS.md`: §1; `docs/m3/WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT.md`: §9.2 | Yetkisiz olarak ileri aşamalara geçilmesi, denetimsiz kod ve sistem değişikliklerine yol açar. | Tümü | strictly `NOT_AUTHORIZED`. |

---

## 3. Güvenlik Öncelik Sıralaması (Kritik Güvenlik Hiyerarşisi)

Issue #133 gereğince, özellikle **backend boolean spoof, symlink/`..`/bind mount üzerinden mock path escape, standalone sahte cgroup limit dosyaları, in-memory receipt restart/double-spend ve pre-admission Popen/F-006** riskleri güvenlik önceliğiyle sıralanmıştır:

```
[EN YÜKSEK GÜVENLİK ÖNCELİĞİ]
  │
  ├─ 1. RISK-A1-06 (Pre-admission Popen / F-006 Host Window) [İşletim Sistemi Seviyesinde Yürütme Sınırı]
  ├─ 2. RISK-A1-01 (Backend Boolean Spoofing) [Yazılımsal Güvenlik Kararı Atlatma]
  ├─ 3. RISK-A1-02 (Mock Path Escape / Symlink / Traversal) [Konak Dosya Sistemine Sızma]
  ├─ 4. RISK-A1-03 (Standalone Fake Limit Files on ext4/tmpfs) [Sahte İzolasyon Kanıtı Kabulü]
  ├─ 5. RISK-A1-04 (In-Memory Receipt Restart / Double-Spend) [Makbuz Kalıcılığı ve Yeniden Oynatma]
  │
  ├─ 6. RISK-A1-08 (Durable SQLite Ledger Contract Entegrasyonu) [Dayanıklı Sözleşme Bütünlüğü]
  ├─ 7. RISK-A1-07 (Cgroup v2 Pids Accounting / Thread Patlaması) [Kaynak Tüketimi / Solver Stabilitesi]
  ├─ 8. RISK-A1-05 (Single-User Host Security / NORM-06) [Konak Ortamı Güvenlik Mimarisi]
  ├─ 9. RISK-A1-09 (Automated Recovery Blocked / NORM-12) [Fail-Closed Operasyonel Kurtarma]
  ├─ 10. RISK-A1-11 (35 Live OS Tests NOT_RUN) [Çekirdek Düzeyi Kanıt Eksikliği]
  ├─ 11. RISK-A1-10 (Independent External Audit NOT_PERFORMED) [Bağımsız Denetçi Tarafsızlığı]
  └─ 12. RISK-A1-12 (A2–A5 Authorization Gates NOT_AUTHORIZED) [Süreç ve Kapsam Kuralı]
  │
[EN DÜŞÜK GÜVENLİK ÖNCELİĞİ / YÖNETİMSEL KAPI]
```

---

## 4. Gerekçeli Dörtlü Sınıflandırma ve Dağıtım Matrisi

Her risk, teknik doğasına ve çözüm gereksinimlerine göre aşağıdaki 4 gruptan bir veya birkaçına atanmıştır:
1. **`A1_SENTETIK_DUZELTILEBILIR`:** Gerçek işletim sistemi yetkisi gerektirmeyen, Python tip sistemi, dosya yolu çözümlemesi, mock/interface sözleşmesi veya in-memory/SQLite testleri ile A1 sentetik katmanında fail-closed çözülebilecek riskler.
2. **`A1_TASARIM_KARARI_GEREKLI`:** Kod yazılmadan önce mimari karar (DEC) veya arayüz sözleşmesi netleştirmesi gerektiren riskler.
3. **`A2_PLUS_OS_DOGRULAMA_GEREKLI`:** Linux çekirdeği, root/sudo, gerçek cgroup2fs mount, ayrık C derlemesi (`clone3`) veya çok çekirdekli donanım gerektiren ve A1 aşamasında strictly çözülemeyecek riskler.
4. **`BAGIMSIZ_DENETIM_INSAN_ONAYI_GEREKLI`:** Yapay zekâ ajanlarının kendi başına yetkilendiremeyeceği, üçüncü taraf bağımsız denetçi incelemesi ve insan operatör resmi onayı gerektiren riskler.

| Risk Kimliği | Sınıflandırma Grubu (Gerekçeli Atama) | Önerilen Durum (Proposed Status) | A1 İçi Kapanış / İlerleme Kriteri | A2+ / Denetim Önkoşulları |
| :--- | :--- | :--- | :--- | :--- |
| **RISK-A1-01** | `A1_SENTETIK_DUZELTILEBILIR` + `A2_PLUS_OS_DOGRULAMA_GEREKLI` | `PROPOSED_IN_A1_SYNTHETIC` | Python seviyesinde test edilebilir fail-closed API kontratı; `allow_synthetic_mode=False` iken sahte backend'in katı reddi. `frozen dataclass` veya enum aynı UID altında OS güven sınırı oluşturmaz; gerçek OS verified trust domain A2+ kanıtı olmadan hiçbir şekilde yetkilendirilemez. Kriptografik token/imzalama yetkisi önerisi DEC-0025 onayı olmadan uygulanacak iş olarak sunulamaz. | Canlı ortamda ayrık C launcher binary'sinin işletim sistemi seviyesinde kimlik kanıtı sunması ve çekirdek tecrit doğrulaması. |
| **RISK-A1-02** | `A1_SENTETIK_DUZELTILEBILIR` + `A2_PLUS_OS_DOGRULAMA_GEREKLI` | `PROPOSED_IN_A1_SYNTHETIC` | Gerçek host path erişimini varsayılan olarak reddeden saf in-memory/mock harness yaklaşımının birinci tercih yapılması; sentetik testlerde gerçek dosya sistemine dokunulmaması. Gerçek path erişimi gerektiğinde ise ayrı OS güven sınırına (A2+ mount namespace / container) taşınması. `Path.resolve()` tek başına bir OS sandbox'ı olarak kabul edilemez. | Canlı mount namespace, `pivot_root` veya kısıtlı Linux tecrit denetimi (A2). |
| **RISK-A1-03** | `A1_SENTETIK_DUZELTILEBILIR` + `A2_PLUS_OS_DOGRULAMA_GEREKLI` | `PROPOSED_IN_A1_SYNTHETIC` | `_verify_limits_on_disk` içine enjekte edilebilir dosya sistemi doğrulama kancası (`filesystem_verifier`) eklenmesi; sahte dosya sistemlerinin sentetik testte fail-closed reddi. A1 testi yalnızca enjekte edilmiş sahte statfs (`injected fake statfs`) sonucunu simüle eder; gerçek OS dosya sistemi güvenliğini kanıtlamaz. | Canlı Linux çekirdeğinde `cgroup2fs` dosya sistemi büyü sayısının (`0x63677270`) Linux `statfs`/`fstatfs` ile doğrulanması (POSIX `statvfs` magic sağlamaz). Gerçek mount kimliği, `dirfd` ve TOCTOU koruması sadece magic kontrolüyle kanıtlanamaz. |
| **RISK-A1-04** | `A1_SENTETIK_DUZELTILEBILIR` + `A1_TASARIM_KARARI_GEREKLI` | `PROPOSED_IN_A1_SYNTHETIC` | Yalnızca in-memory SQLite (`:memory:`) ile sentetik dayanıklı adaptör sözleşme tasarımı ve negatif testleri. Üretim `BenchmarkLedger` tablosuna bağlama, canlı SQLite/recovery şeması değişikliği ve çoklu süreç testleri bu onay kapsamında kesinlikle DEĞİLDİR (ayrı onay gerektirir). | Dağıtık çoklu işçi ortamında SQLite WAL kilidi performansı ve canlı dayanıklılık doğrulaması. |
| **RISK-A1-05** | `A2_PLUS_OS_DOGRULAMA_GEREKLI` + `BAGIMSIZ_DENETIM_INSAN_ONAYI_GEREKLI` | `PROPOSED_DEFERRED_TO_A2` | A1'de çözülemez (strictly `BLOCKED`). İlgili risk analizinin audit raporuna ve NORM-06 gerekçesine işlenmesi. | Linux `qit_worker` kullanıcısı kurulumu, dosya izinleri (`chmod 0700`), kurumsal yetki onayı. |
| **RISK-A1-06** | `A1_TASARIM_KARARI_GEREKLI` + `A2_PLUS_OS_DOGRULAMA_GEREKLI` | `PROPOSED_DEFERRED_TO_A2` | DEC-0034 C launcher tasarım sözleşmesi ve başlatma öncesi yarış/ebeveyn çökmesi risklerinin kâğıt üzerinde dondurulması. | Harici ayrık C launcher + pre-exec barrier ve `clone3(CLONE_INTO_CGROUP)` alternatiflerinin ayrı test ve kabul kriterlerine bağlanarak canlı testbed ortamında doğrulanması. |
| **RISK-A1-07** | `A1_SENTETIK_DUZELTILEBILIR` + `A2_PLUS_OS_DOGRULAMA_GEREKLI` | `PROPOSED_IN_A1_SYNTHETIC` | CP-SAT iş parçacığı bütçeleme formülü statik analizi (`pids.max` hesaplayıcısı) ve sentetik bütçe aşım testleri. | Gerçek çok çekirdekli Linux ortamında CP-SAT/OpenBLAS iş parçacığı profilinin `pids.events` ile ölçümü. |
| **RISK-A1-08** | `A1_SENTETIK_DUZELTILEBILIR` + `A1_TASARIM_KARARI_GEREKLI` | `PROPOSED_IN_A1_SYNTHETIC` | Yalnızca salt tasarım + in-memory SQLite tabanlı sentetik adaptör arayüz sözleşmesi testi. `consumed_cleanups` ile launch receipt semantik olarak kesinlikle aynı şey kabul edilemez; ayrı veri modeli ve NORM-01/NORM-10/NORM-11 normatif ayrımı zorunludur. Canlı entegrasyon için ayrı insan onayı şarttır. | Canlı dosya sistemi üzerinde eşzamanlı süreç yarış durumu testi ve üretim defteri entegrasyonu onayı. |
| **RISK-A1-09** | `A1_TASARIM_KARARI_GEREKLI` + `A2_PLUS_OS_DOGRULAMA_GEREKLI` + `BAGIMSIZ_DENETIM_INSAN_ONAYI_GEREKLI` | `PROPOSED_DEFERRED_TO_A2` | A1'de çözülemez (strictly `BLOCKED`). Otomatik kurtarma kilidinin korunması ve operatör müdahale kılavuzu tasarımı. | NORM-02 kesin yasağına tam uyum: `cgroup.kill` ve `os.killpg` kesinlikle yasaktır (NORM-02 değişikliği ayrı bir insan operatör kararı gerektirir). Yalnız pinned cgroup identity, doğrulanmış pidfd ile hedefli sinyal ve doğrulanabilir fiziksel cleanup tasarımı. |
| **RISK-A1-10** | `BAGIMSIZ_DENETIM_INSAN_ONAYI_GEREKLI` | `PROPOSED_AWAITING_AUDIT` | Audit hazırlık paketinin bağımsız dış denetçiye sunulması ve audit sorularının hazırlanması. | Bağımsız üçüncü taraf siber güvenlik denetçisinin atanması ve resmi denetim raporu sunması. |
| **RISK-A1-11** | `A2_PLUS_OS_DOGRULAMA_GEREKLI` | `PROPOSED_DEFERRED_TO_A2` | 35 canlı OS testinin girdi/çıktı sözleşmelerinin ve test fixture'larının statik olarak doğrulanması. | İzole sanal makine veya rootless cgroup testbed ortamında 35 OS testinin fiilen icra edilmesi. |
| **RISK-A1-12** | `BAGIMSIZ_DENETIM_INSAN_ONAYI_GEREKLI` | `PROPOSED_GATED` | A1 gereksinimlerinin eksiksiz kapatılması ve audit hazırlığının tamamlanması. | İnsan operatör ve dış denetçi tarafından A1 ACCEPT verilmesi ve A2 için açık onay sağlanması. |

---

## 5. A1 İçi Sentetik Düzeltme PR Dilimleri (Bağımsız Uygulama Planı)

A1 aşamasında sentetik olarak düzeltilebilecek (`A1_SENTETIK_DUZELTILEBILIR`) riskler için önerilen küçük, bağımsız ve odaklı PR dilimleri aşağıda tanımlanmıştır. Her dilim tek bir güvenlik konusuna odaklanır ve geriye dönük uyumluluğu korur:

### Dilim A1-S1: Saf In-Memory Mock Harness & Varsayılan Host Path Reddi (`RISK-A1-02`)
- **Hedef Dosyalar:** `experiments/m3/secure_launcher_adapter.py`, `experiments/m3/test_f006_secure_launcher_interface.py`
- **Güvenlik Sınırı İlkesi:**
  - `Path.resolve()`, kara liste önekleri (`/sys`, `/proc`, `/dev`, `/etc`) ve `..` taraması bir işletim sistemi güvenlik sınırı (sandbox) **OLUŞTURMAZ**. Symlink race koşulları, bind mount yapılandırmaları ve TOCTOU zafiyetleri salt yol ayrıştırmasıyla güvenilir biçimde engellenemez; ayrıca `resolve()` bizzat konak dosya sistemini okuyarak yan etkilere yol açabilir.
  - Bu nedenle `Path.resolve()` ile "sandbox sağlandı" şeklinde bir kabul kriteri kesinlikle **yazılamaz**.
  - **Birinci Tercih:** A1 sentetik modda gerçek konak dosya sistemi yol erişimini varsayılan olarak tamamen reddeden **saf in-memory / mock harness** mimarisi birinci tercih yapılır. Sentetik nesneler gerçek host path'leri yerine in-memory sanal tanımlayıcılar kullanır.
  - **Ayrık OS Sınırı:** Gerçek konak dosya yolu erişimi kesinlikle gerekliyse, bu doğrulama A1 sentetik katmanında değil, A2+ aşamasında ayrı bir işletim sistemi güven sınırına (mount namespace, `pivot_root`, chroot veya kısıtlı Linux tecrit mekanizması) taşınmalıdır.
- **Uygulama Kapsamı:**
  1. Sentetik test harness'ında varsayılan olarak gerçek host dosya yollarına erişim bütünüyle engellenir (`HostPathAccessForbiddenError` veya mock tecrit hatası).
  2. Adaptör katmanında host yolu yerine saf sanal mock yol tanımlayıcısı (in-memory mock descriptor) kabul edilir.
  3. Bir yol parametresi verildiğinde gerçek dosya sistemine dokunmaksızın sözdizimsel fail-closed kontroller uygulanır; ancak bu kontrollerin bir OS sandbox'ı olmadığı belgelenir.
- **Negatif Test Kabul Kriterleri (Sentetik):**
  - Sentetik harness altında gerçek konak dosya yollarına (ör. `/sys`, `/proc`, `/tmp`, `/home`) erişim denemeleri varsayılan olarak reddedilmeli (`MockIsolationViolationError` / `HostPathAccessForbiddenError`).
  - In-memory mock harness dışındaki host path etkileşimlerinin fail-closed engellendiği doğrulanmalıdır.
  - Protokol durum makinesinin yol retlerinde `BLOCKED_PRE_ADMISSION_ERROR` durumuna geçişi test edilmelidir.

### Dilim A1-S2: Backend Interface Fail-Closed API Kontratı (`RISK-A1-01`)
- **Hedef Dosyalar:** `experiments/m3/secure_launcher_adapter.py`, `experiments/m3/cgroup_lifecycle_guard.py`, `experiments/m3/test_f006_secure_launcher_interface.py`
- **Güven Sınırı Sınırlamaları ve Normatif Kısıtlar:**
  - Python `frozen dataclass`, enum veya nesne kısıtlamaları tek başına aynı UID altında çalışan güvenilmeyen Python nesnelerine veya süreç içi manipülasyonlara karşı bir işletim sistemi güvenlik sınırı **OLUŞTURMAZ**.
  - A1'deki bu dilim, yalnızca test edilebilir, yazılımsal bir fail-closed API kontratıdır.
  - **Yetkilendirme Yasağı:** Gerçek bir "OS verified trust domain", A2+ aşamasındaki ampirik işletim sistemi kanıtları olmadan **hiçbir şekilde yetkilendirilemez**.
  - **Kriptografik Token Sınırı:** Kriptografik token, mühürlü belirteç veya yetki imzalama (signing authority) önerileri, bağımsız DEC-0025 kararı ve insan operatör onayı olmadan A1'de uygulanacak bir iş gibi sunulamaz; bu öneriler yalnızca ileride incelenebilecek tasarımsal hipotezler olarak kalır.
- **Uygulama Kapsamı:**
  1. Backend sınıfları (`SecureLauncherBackend`) üzerinde salt dinamik boolean niteliklere (`has_os_proof = True`) güvenmek yerine katı fail-closed tip ve sözleşme kontrolü (`LauncherTrustDomain.SYNTHETIC_MOCK` ayrımı) sağlanır.
  2. `allow_synthetic_mode=False` konfigürasyonunda çalışan adaptör, sentetik mock backend'i derhal fail-closed reddeder (`UntrustedBackendError`).
  3. `CgroupV2LifecycleGuard` mock tecrit denetimi, backend'in yazılımsal beyanlarını doğrulanmış OS kanıtı kabul etmez; `f006_status == 'OPEN/BLOCKED'` kilidini kesinlikle korur.
- **Negatif Test Kabul Kriterleri (Sentetik):**
  - Sahte bir nesne `has_os_proof = True` ve `is_synthetic_model = False` şeklinde nitelik enjeksiyonu yapsa dahi, `allow_synthetic_mode=False` altında `UntrustedBackendError` ile fail-closed reddedilmelidir.
  - `f006_status == 'OPEN/BLOCKED'` iken sahte backend ile canlı yürütme çağrıldığında hiçbir disk işlemi (`slice_dir` oluşturma, pidfd açma) yapılmadan işlem durdurulmalıdır.
  - Bu API kontrollerinin tek başına bir OS yetkilendirmesi sağlamadığı test dokümanında vurgulanmalıdır.

### Dilim A1-S3: Standalone Filesystem Verification Hook & Injected Fake Statfs Simülasyonu (`RISK-A1-03`)
- **Hedef Dosyalar:** `experiments/m3/secure_launcher_adapter.py`, `experiments/m3/test_f006_secure_launcher_interface.py`
- **Linux API ve Güvenlik Sınırı Düzeltmesi:**
  - Standart POSIX `statvfs` dosya sistemi büyü sayısını (`f_type` / magic) döndürmez; Linux çekirdeğinde dosya sistemi türünü sorgulamak için Linux'a özgü `statfs`/`fstatfs` (`struct statfs.f_type == 0x63677270`) sistem çağrısı gereklidir.
  - Salt büyü sayısı (magic) kontrolü tek başına gerçek dosya sistemi güvenliği sağlamaz: bağlama kimliği (mount ID / `statx`), açık dizin tanıtıcısı (`dirfd`) ve dosya yolu yarışları (TOCTOU) sadece magic kontrolüyle kanıtlanamaz.
  - **A1 Sentetik Kapsamı:** A1 testleri kesinlikle gerçek OS veya cgroup2fs üzerinde koşulmaz; yalnızca yazılıma enjekte edilmiş sahte `statfs` (`injected fake statfs`) sonucunu simüle eder.
- **Uygulama Kapsamı:**
  1. `SecureLauncherLifecycleAdapter._verify_limits_on_disk` metoduna enjekte edilebilir bağımsız bir doğrulama kancası (`filesystem_verifier: Callable[[int | Path], bool] | None`) eklenir.
  2. Standalone kullanımda cgroup2fs dosya sistemi doğrulaması simüle edilmediği sürece disk üzerindeki limit dosyaları fail-closed olarak reddedilir (`UntrustedFilesystemError`).
  3. Sentetik modda sahte ext4/tmpfs senaryoları injected fake statfs hook'u ile simüle edilir.
- **Negatif Test Kabul Kriterleri (Sentetik):**
  - Injected statfs hook sahte dosya sistemi magic'i (örneğin ext4 `0xEF53` veya tmpfs `0x01021994`) bildirdiğinde standalone adaptör `UntrustedFilesystemError` fırlatarak fail-closed durdurulmalıdır.
  - Injected hook `0x63677270` dışında değer döndürdüğünde veya hook sağlanmadığında disk limitleri yok sayılmalıdır.
  - Bu testlerin yalnızca yazılımsal enjeksiyon (`injected fake statfs`) simülasyonu olduğu ve gerçek OS cgroup mount güvenliğini kanıtlamadığı test dokümantasyonuna açıkça kaydedilmelidir.

### Dilim A1-S4: Salt Tasarım ve Sentetik In-Memory Dayanıklı Adaptör Sözleşmesi (`RISK-A1-04`, `RISK-A1-08`)
- **Hedef Dosyalar:** `experiments/m3/secure_launcher_adapter.py`, `experiments/m3/test_f006_secure_launcher_interface.py`
- **Kapsam, Yetki ve Semantik Ayrım Kısıtları:**
  - **Yetki Sınırı:** Bu onay kapsamında `BenchmarkLedger` üretim tablosuna (`benchmark_runs.db`) bağlanma, canlı SQLite veya recovery şeması değişikliği yapılması ve çoklu süreç (multi-process) testleri kesinlikle **YASAKTIR**.
  - **Semantik Ayrım:** `consumed_cleanups` (başarılı/başarısız yaşam döngüsü temizliği teyidi) ile başlatma makbuzu (`launch receipt`) semantik olarak kesinlikle aynı şey **kabul edilemez**. Bunlar farklı yaşam döngüsü aşamalarına aittir; ayrı veri modeli, ayrı mimari karar ve NORM-01 (şema değişmezliği), NORM-10 (asimetrik makbuz doğrulama) ve NORM-11 (çift tüketim önleme) normatif ayrımı zorunludur.
  - **Adım Sırası:** A1 kapsamında yalnızca **salt tasarım + in-memory SQLite sentetik adaptör kontratı** incelenir; canlı SQLite/recovery şeması entegrasyonu ancak gelecekte ayrı bir insan operatör kararı ve onayıyla ele alınabilir.
- **Uygulama Kapsamı (Salt Tasarım ve Sentetik Model):**
  1. Bellek içi `set` (`_CONSUMED_RECEIPT_REGISTRY`) sınırlamasını aşmak üzere, izole `sqlite3.connect(":memory:")` üzerinde çalışan sentetik bir `SyntheticDurableReceiptRegistry` arayüz sözleşmesi tasarlanır.
  2. Başlatma makbuzu tüketimi sentetik modelde atomik işlemle (`BEGIN IMMEDIATE`) simüle edilir; üretim tablolarına dokunulmaz.
  3. Makbuz yeniden oynatma (replay) ve çift harcama (double-spend) davranışları yalnızca sentetik in-memory test harness'ında doğrulanır.
- **Negatif Test Kabul Kriterleri (Sentetik):**
  - Sentetik in-memory veritabanına kaydedilen bir makbuzla ikinci kez başlatma denendiğinde `AdapterReuseError` ile fail-closed reddedilmelidir.
  - Canlı veritabanı dosyasına hiçbir disk yazımı yapılmadığı teyit edilmelidir.

### Dilim A1-S5: Pids Bütçeleme Formülü ve Thread Statik Analizi (`RISK-A1-07`)
- **Hedef Dosyalar:** `experiments/m3/cgroup_lifecycle_guard.py`, `experiments/m3/test_f007_pids_budgeting.py`
- **Uygulama Kapsamı:**
  1. Solver iş parçacığı sayısı (`worker_threads`), Python runtime genel gideri (`overhead_threads = 4..8`) ve güvenlik marjı (`safety_margin`) parametrelerine dayalı dinamik `compute_pids_budget` formülü tanımlanır.
  2. Negatif bütçe, 0 bütçe veya konfigürasyonsuz durumlar için fail-closed denetimler sıkılaştırılır.
- **Negatif Test Kabul Kriterleri (Sentetik):**
  - Solver iş parçacığı sayısından daha düşük verilen bir `expected_pids_max` değeri `ProblemValidationError` veya `ConfigurationError` ile başlatma öncesinde reddedilmelidir.

---

## 6. A2+ Olarak Sınıflandırılan ve İşletim Sistemi Gerektiren Risklerin Taşınma Önkoşulları

Aşağıdaki riskler, doğası gereği işletim sistemi çekirdeği (kernel), root yetkisi veya ayrık binary derlemesi gerektirdiğinden A1 kapsamında **kesinlikle kapatılamaz** ve A2+ aşamalarına taşınmıştır:

### RISK-A1-06 (Pre-admission Popen / F-006 Host Window)
- **Neden A1'de Kapatılamaz:** Python'ın standart `subprocess.Popen` fonksiyonu `fork()` ve `execve()` çağrılarını kendi içinde yapar; süreç işletim sisteminde doğduktan sonra cgroup'a eklenene kadar geçen mikro-saniyelerde alt süreç türetmesini Python düzeyinde engellemek fiziksel olarak imkânsızdır.
- **A2+ Taşınma Önkoşulları ve Güvenlik Alternatifleri Ayrımı:**
  - **Alternatiflerin Ayrımı:** Harici ayrık C launcher + pre-exec barrier (`sync_pipe`) ile çekirdek destekli `clone3(CLONE_INTO_CGROUP)` yaklaşımları **aynı OS güvenlik kanıtını otomatik olarak sağlamaz**. `sync_pipe` yaklaşımında süreç önce konakta doğar ve bekler; ebeveyn çökmesi veya cgroup yazma yarışlarında güvenlik açıkları barındırabilir. `clone3(CLONE_INTO_CGROUP)` ise süreci doğrudan hedef cgroup içinde doğurur ancak modern çekirdek (Linux ≥ 5.7) ve yetki gerektirir.
  - Bu alternatiflerin her biri için aşağıdaki risk faktörleri ayrı test ve kabul kriterlerine bağlanmalıdır:
    1. **Başlatma Öncesi Konak Yürütme (Pre-exec Host Execution):** Hedef binary çalışmadan önce konak ortamında herhangi bir kodun çalıştırılamayacağının kanıtlanması.
    2. **Ebeveyn Çökmesi (Parent Crash / Orphan Process):** Ebeveyn süreç senkronizasyon aşamasında aniden çöktüğünde (`SIGKILL` vb.), duraklatılmış alt sürecin konak üzerinde başıboş (orphan) kalmayıp çekirdek düzeyinde sonlandırılmasının (`PR_SET_PDEATHSIG`) doğrulanması.
    3. **PID Soy Ağacı ve Kaçak Süreçler (PID Ancestry/Tree):** Sürecin türetebileceği tüm alt süreçlerin hiyerarşik olarak cgroup dışına taşamayacağının kanıtlanması.
    4. **Cgroup Admission Yarışları (Admission Race Conditions):** `cgroup.procs` dosyasına PID yazma sırasındaki eşzamanlı yarışların ve atomik katılımın doğrulanması.

### RISK-A1-05 (Tek Kullanıcılı Konak Ortamı / NORM-06)
- **Neden A1'de Kapatılamaz:** Geliştirme ortamı `vest` (UID 1000) tek kullanıcılıdır. Ajanın kendi kendine root yetkisi alması, sistem kullanıcısı açması veya mount namespace kurması güvenlik kurallarınca kesinlikle yasaktır (`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`, `PROJECT_INSTRUCTIONS.md`).
- **A2+ Taşınma Önkoşulları:**
  1. İnsan operatörün ve sistem yöneticisinin `qit_worker` adında izole bir Linux kullanıcısı oluşturması.
  2. SQLite defter dosyalarının yalnızca `qit_admin` tarafından yazılabilir, `qit_worker` tarafından değiştirilemez kılınması (`chmod 0640` / POSIX ACL).
  3. Kurumsal güvenlik ve denetim onayı.

### RISK-A1-07 (Cgroup v2 Pids Controller Thread Davranışı)
- **Neden A1'de Kapatılamaz:** Linux çekirdeğinin `task_struct` muhasebesi ancak gerçek bir çekirdek üzerinde çalışan CP-SAT ve OpenBLAS süreçlerinin `pids.current` ve `pids.events` sayaçları gözlemlenerek ölçülebilir.
- **A2+ Taşınma Önkoşulları:**
  1. Gerçek çok çekirdekli Linux makinesinde OR-Tools CP-SAT paralel çözücü koşuları yapılması.
  2. Farklı iş parçacığı sayıları altında `pids.events` dosyasındaki `max` sayacının telemetriyle kaydedilmesi.

### RISK-A1-09 (Canlı Ortamda Otomatik Kurtarma / NORM-12)
- **Neden A1'de Kapatılamaz:** Tek kullanıcılı ortamda otomatik kurtarma mekanizmasının izinsiz süreç öldürme (kill) ve yetkisiz temizlik riski bulunduğundan mimari olarak fail-closed kilitlenmiştir (`BlockedAutomatedRecoveryError`).
- **A2+ Taşınma Önkoşulları ve NORM-02 Sınırları:**
  1. **NORM-02 Kesin Yasağı:** A1 NORM-02 kapsamında `cgroup.kill` ve `os.killpg` kullanımı kesinlikle yasaktır. NORM-02 değişikliği hiçbir aşamada ima edilemez veya otomatik kabul edilemez; ayrı bir insan operatör kararı (DEC) gerektirir.
  2. **Hedefli ve Doğrulanabilir Temizlik:** Tasarım yalnızca pinned cgroup identity, doğrulanmış `pidfd` ile hedefli sinyal gönderme (`pidfd_send_signal`) ve doğrulanabilir fiziksel cleanup tasarımı üzerinde kalmalıdır.
  3. **Operatör Onaylı Müdahale:** Otomatik kurtarma fail-closed kilitli tutulmalı; kurtarma prosedürleri operatör onaylı yarı otomatik kılavuz ve denetimli adımlarla sınırlandırılmalıdır.

### RISK-A1-11 (35 Negatif ve Canlı İşletim Sistemi Testi)
- **Neden A1'de Kapatılamaz:** 35 canlı OS testi rootless/cgroup v2 ve mount yetkileri gerektirir; bu testlerin çalıştırılması A1 aşamasında yasaktır (`NOT_RUN`).
- **A2+ Taşınma Önkoşulları:**
  1. İzole sanal makine (VM) veya dedike testbed ortamı kurulması.
  2. Testlerin izole ortamda adım adım koşturularak çekirdek telemetrisinin toplanması.

---

## 7. Bağımsız Dış Denetim ve İnsan Operatör Onay Kapıları

### 7.1 Dış Denetim (RISK-A1-10) ve A2 Yetkilendirmesi (RISK-A1-12)
Bu riskler teknik bir kod düzeltmesiyle değil, kurumsal ve yönetsel süreçlerle çözülür:
- Yapay zekâ ajanları (Antigravity/Codex/ChatGPT) kendi yazdıkları güvenlik kodunu nihai olarak "onaylanmış ve güvenli" ilan edemez.
- Bağımsız bir üçüncü taraf siber güvenlik denetçisi audit paketini incelemeli ve resmi denetim görüşü vermelidir.
- İnsan operatör, audit raporu ve ajan hazırlıklarını inceledikten sonra resmi kabul (`ACCEPT`) vererek A2 yetki kapısını açmalıdır.

### 7.2 Bağımsız Denetçiye Sunulacak Mimari Sorular
1. **Ayrık C Launcher Güvenlik Modeli ve Alternatif Sınırları:** `clone3(CLONE_INTO_CGROUP)` ile pre-exec barrier (`sync_pipe`) mimarileri aynı işletim sistemi güvencesini sağlamaz. Ebeveyn çökmesi, `cgroup.procs` admission yarışları ve başlatma öncesi konak yürütme riskleri açısından `sync_pipe` yaklaşımı bağımsız bir denetimde hangi ek çekirdek mekanizmalarıyla (ör. `PR_SET_PDEATHSIG`, pidfd) desteklenmelidir?
2. **UID Ayrımı Olmadan Mount Namespace:** Tek kullanıcılı konak ortamında mount namespace ve `pivot_root` kullanılması, SQLite defterinin manipülasyonunu engellemek için kurumsal güvenlik standartlarına uygun bir tecrit sağlar mı?
3. **Pids Limiti ve DoS Riski:** Cgroup v2 `pids.max` limitinin CP-SAT iş parçacığı patlamalarında çözücüyü çökertmesi (`EAGAIN`), kurumsal üretim ortamında kabul edilebilir bir fail-closed davranış mıdır?
4. **Dayanıklı Makbuz Kayıt Performansı:** SQLite `BEGIN IMMEDIATE` kilitlemesinin yüksek frekanslı çözücü başlatma döngülerinde yarattığı gecikme, güvenlik kazanımına değer mi?

---

## 8. Güvenlik Kilitleri ve Değişmez Sınırlar Özeti

Bu plan doğrultusunda geçerli olan değişmez güvenlik kilitleri şunlardır:

1. **A1 Aşaması Statüsü:** strictly **`PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`**.
2. **Bulgu Durumları:** A1-F-006 strictly **`OPEN / BLOCKED`**; A1-F-007 strictly **`REWORK`**.
3. **Test Koşumu:** 35 canlı OS testi strictly **`NOT_RUN`**.
4. **Norm Durumları:** NORM-06 ve NORM-12 strictly **`BLOCKED`**.
5. **Karar Kayıtları:** DEC-0025 strictly **`UNVERIFIED_LOCAL_INPUT`**.
6. **İleri Aşamalar:** A2, A3, A4 ve A5 aşamaları strictly **`NOT_AUTHORIZED`**.
7. **İşlem Yasağı:** Gerçek root, UID geçişi, cgroup montajı, canlı worker çalıştırma, otomatik kurtarma ve otomatik merge (`gh pr merge`) kesinlikle yasaktır.
8. **Risklerin Durumu:** 12 riskin tamamı resmi olarak **`PROPOSED`** durumundadır; insan operatör onayı ve bağımsız denetim olmaksızın hiçbir risk `CLOSED` yapılamaz.

---

*Bu plan belgesi, QIT Proje Pusulası ve Çoklu Ajan Çalışma İlkeleri (AGENTS.md) doğrultusunda hazırlanmıştır. Kod veya durum tahrifatı içermez.*
