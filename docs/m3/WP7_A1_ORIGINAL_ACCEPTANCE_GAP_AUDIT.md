# WP7 A1 — Orijinal Kabul Kriterleri ile PR #126 / #128 / #130 Kapsam Farkı ve Zorunlu Düzeltme Denetimi (ORIGINAL ACCEPTANCE GAP AUDIT)

**Belge Kimliği:** `docs/m3/WP7_A1_ORIGINAL_ACCEPTANCE_GAP_AUDIT.md`  
**Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Bağımsız Dış Güvenlik Denetimi ve İnsan Onayı Bekliyor)  
**Tarih:** 2026-11-09  
**İlgili GitHub Issue:** [Issue #135](https://github.com/itopall/QIT/issues/135) (`[M3/WP7][A1] Orijinal kabul kriterleri ile PR #126/#128/#130 kapsam farkı ve zorunlu düzeltme denetimi`)  
**İncelenen Pull Request'ler:**
- [Pull Request #126](https://github.com/itopall/QIT/pull/126) (`task/123-m3-wp7-f007-pids-budgeting` — F-007 cgroup pids.max bütçelemesi ve pids.events telemetrisi)
- [Pull Request #128](https://github.com/itopall/QIT/pull/128) (`task/123-m3-wp7-f006-secure-launch` — A1-F-006 güvenli başlatma protokolü ve fail-closed durum makinesi soyutlaması)
- [Pull Request #130](https://github.com/itopall/QIT/pull/130) (`task/129-m3-wp7-f006-secure-launcher-interface` — Güvenli launcher entegrasyon arayüzü ve sentetik kontrat testleri)

**Kanonik Referanslar:**  
`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` (PR #114), `docs/m3/WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md` (PR #124, commit `2a95a30`), `docs/m3/WP7_A1_FINDINGS_REGISTER.md` (PR #111), `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md` (PR #120), `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md` (PR #111), Issue #123, Issue #127, Issue #129, Issue #133; NORM-01..NORM-12; DEC-0023, DEC-0024, DEC-0026, DEC-0034; DEC-0025 (`UNVERIFIED_LOCAL_INPUT`); NS-01–25, OB-01–10.

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YETKİ KISITLARI VE DEĞİŞMEZ KİLİTLER BİLDİRİMİ:**
> 1. **Kullanıcı Kararı — Kapsam Donduruldu:** A1 aşamasına **yeni alt geliştirme, S1–S5 dilimleri veya yeni özellik eklenmeyecektir**. Issue #133 / PR #134 tartışma planı yeni bağlayıcı kapsam üretmez. Yalnızca (1) orijinal A1 kabul kriterleri ve (2) mevcut PR #126, #128, #130'un yalnızca bu kriterler açısından zorunlu eksikleri denetlenir ve giderilir.
> 2. **Salt Dokümantasyon ve Statik Analiz:** Bu çalışma **yalnızca mimari statik analiz ve dokümantasyondur**. Kod değişikliği yapılmamış, test koşturulmamış, PR merge işlemi yürütülmemiş, hiçbir risk veya kapı kapatılmamıştır.
> 3. **A1 Karar Kapısı Durumu:** A1 kapısı katı biçimde **`PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`** statüsündedir; kurum içi ajanların veya belgelerin A1'i kapatma veya kendi kendine onaylama yetkisi yoktur.
> 4. **A2–A5 Müstakil Yetkilendirme Yasağı:** A2 (Sentetik ortam kurulumu), A3 (Test harness ve enjeksiyon araçları), A4 (Sentetik test icrası) ve A5 (Üretim kurtarma) aşamaları **KESİNLİKLE YETKİLENDİRİLMEMİŞTİR (`NOT_AUTHORIZED`)**.
> 5. **M3 ve NORM-06 Sabit Kilidi:** `M3` genel araştırma hattı ve `NORM-06` standardı katı biçimde **`BLOCKED`** kalır.
> 6. **Ampirik OS Testleri (35 Test):** PR-A (`NS-01–25`, 25 negatif güvenlik testi) ve PR-B (`OB-01–10`, 10 işletim sistemi sınır testi) kapsamındaki **35 testin tamamı `NOT_RUN` durumundadır**. Ajan tarafından raporlanan birim veya sentetik test sonuçları hiçbir şekilde ampirik işletim sistemi kanıtı sayılamaz.
> 7. **Sistem Kurtarma (Recovery) Blokajı:** Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde **`BLOCKED`** durumundadır; NORM-06 ve kurtarma yetkisi kapalıdır.
> 8. **Bulgu Kilitleri:** `A1-F-006` durumu **`OPEN / BLOCKED`**; `A1-F-007` durumu **`OPEN / REWORK`** statüsünü korur.
> 9. **Hassas Yerel Girdi Dokunulmazlığı:** `DEC-0025` yerel girdisi **`UNVERIFIED_LOCAL_INPUT`** statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 10. **Sıfır Canlı Sistem Müdahalesi:** Gerçek işletim sistemi/çekirdek/systemd/cgroup/root/sudo/UID/GID/mount/ACL, gerçek worker/launcher ikilisi, clone3, recovery ve otomatik PR merge mutlak olarak yasaktır. Çalışma korunan `/home/vest/QIT` ana ağacına dokunulmadan, `/home/vest/QIT-worktrees/task-135-m3-wp7-a1-gap-audit` izole worktree'sinde yürütülmüştür.

---

## 1. Kanonik Kaynak Matrisi ve Belge Çelişkileri Raporu

A1 güvenlik mimarisi için bağlayıcı olan kanonik dokümanlar, bu dokümanların ilgili bölümleri, kapsanan norm/karar kimlikleri ve tespit edilen dokümantasyon çelişkileri aşağıda listelenmiştir:

| Kanonik Belge | Belge Başlığı ve Kesin Bölüm Referansı | Kapsanan Norm / Karar / Bulgu | A1 Güvenlik Mimarisi Kapsamı | Kanonik Belge Çelişkisi ve Dürüst Ayrım |
| :--- | :--- | :--- | :--- | :--- |
| **`WP7_A1_FINAL_DECISION_PACKAGE.md`** | §1–§7 (Satır 1–414) | C-01..C-08; A1-F-001..A1-F-013; NORM-01..12; DEC-0023, DEC-0024 | A1 karar kapısı için Seçenek 1 (Ayrı UID + Bağımsız Servisler) mimari nihai karar paketi. İkili eksen yaklaşımı (Mimari Önkoşul vs. Ampirik OS Kanıtı). | **F-005 Çelişkisi (REWORK-03):** §3 F-005'teki "canlı defter tepe hash'i ile sıfır gecikme (`zero-lag`)" kuralı, eşzamanlı vaka akışında snapshot doğrulayıcısının sürekli `SNAPSHOT_STALE_ERROR` alarak açlığa (starvation) düşmesine yol açar. PR #118 ve PR #120'de vaka bazlı mühürlü SHA modeli aday olarak tartışılmış; ancak kanonik metin resmen revize edilmemiştir. |
| **`WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md`** | §1–§9 (Satır 1–479) | A1-F-006, A1-F-007; NORM-01, 02, 03, 04, 05, 06, 07, 08, 11, 12; C-04, C-07 | F-006 (fork-to-exec pre-admission penceresi) ve F-007 (fork-bomb DoS) için uygulanabilir teknik çözüm tasarımı. 12 evreli kanonik durum makinesi, dinamik `pids.max` formülü, `pids.events` telemetrisi, `qit-launcher` + `sync_pipe` bariyeri. | **Launcher Kod Yürütme Gerçeği:** §2.4'te launcher'ın host ortamında C kodu çalıştırması gerektiği dürüstçe belgelenmiş; "sıfır kod yürütme" iddiası "çözücü/Python kodu cgroup admission öncesi yürütülmez" olarak sınırlandırılmıştır. `cgroup.freeze` ise NORM-02'yi peşinen değiştirmeyen 6 önkoşullu bir aday mitigasyon olarak tanımlanmıştır. |
| **`WP7_A1_FINDINGS_REGISTER.md`** | §1–§3 (Satır 1–209) | A1-F-001..A1-F-013; C-01..C-08; NS-01–25; OB-01–10 | 13 güvenlik bulgusunun önem derecesi, kanonik referansları, eksik kanıtları ve önerilen A1 kararlarının kütüğü. | Bulguların hiçbirinin kapatılamayacağı (`OPEN` veya `NEEDS_EVIDENCE`) açık kuraldır. F-006 `BLOCKED`, F-007 `REWORK` olarak tescillidir. |
| **`WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`** | §1–§5 (Satır 1–263) | REWORK-01..05; A1-F-001..013; C-01..08 | İç teknik ön denetim bulgularını (REWORK-01..05) dış denetçi karar matrisine aktaran ek çerçeve. Doldurulabilir boş şablon. | **F-012 Çelişkisi (REWORK-05):** §3 REWORK-05'te yerel diskteki "işletim sistemi seviyesinde durum dosyası"nın VM snapshot/rollback durumunda defterle birlikte geri sarılacağı ve tek başına rollback tespit edemeyeceği, bağımsız donanımsal TPM 2.0 veya harici WORM audit çıpası gerektirdiği kanıtlanmıştır. |
| **`WP7_A1_ADVERSARIAL_REVIEW.md`** | §1–§2 (Satır 1–195) | C-01..C-08; NORM-01..12; OB-01..10; NS-01–25 | C-01..08 kararlarının kötü niyetli saldırgan gözüyle karşıt incelenmesi, istismar senaryoları, ölçülebilir ret kriterleri. | Peşin `ACCEPT` kabullerinin tamamı reddedilmiştir. Standart seccomp BPF'in `SCM_RIGHTS` filtreleyemediği ve SQLite `-shm` paylaşımlı bellek yarışları ilk kez burada somutlaştırılmıştır. |
| **Issue #123 / PR #124** | Görev metni ve teslimat | F-006, F-007; NORM-01..12 | F-006/F-007 için salt-okunur kod incelemesi, başlatma protokolü ve durum makinesi tasarımı direktifi. | Tasarım belgesinin teslimi tamamlanmış (`2a95a30`), kod uygulaması yetkisiz bırakılmıştır. |
| **`DEC-0034` (ve `docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md`)** | PR #130 teslimatı | A1-F-006; DEC-0034; NORM-01..12 | Güvenli başlatıcı seçimi: `qit-launcher` + `sync_pipe` (birincil uygulanabilir), `clone3` (aday hedef), `preexec_fn` (yasak), legacy Popen (güvensiz). | Karar kaydı `PROPOSED / OPEN/BLOCKED` statüsündedir; A1 kapanışına kadar resmi kabul oluşturmaz. |

---

## 2. Görev A — Orijinal Bağlayıcı Kabul Kriterleri ve Kesin Kapsam Sınıflandırması

Kanonik kaynaklardan çıkarılan bağlayıcı A1 kabul kriterleri, kaynak belge başlığı/satırı, norm/karar kimliği ve kesin kapsam sınıflandırmasıyla aşağıda sunulmuştur.

### 2.1 Kapsam Sınıflandırma Kategorileri
- **`A1_ZORUNLU`:** A1 karar paketinin ve mevcut PR kod/dokümantasyon parçalarının tasarım ve sentetik kontrat seviyesinde karşılamak zorunda olduğu, yeni özellik veya altyapı gerektirmeyen temel güvenlik sözleşmesi kuralları.
- **`A1_DIS_DENETIM_INSAN_KAPISI`:** A1 aşamasının kapatılabilmesi için bağımsız harici güvenlik denetçisinden ve insan operatörden alınması zorunlu resmi onay ve hüküm kapıları.
- **`A2_PLUS`:** A1 aşamasında yetkilendirilmemiş (`NOT_AUTHORIZED`), ampirik canlı işletim sistemi, çekirdek, root, systemd, C derleyici, canlı veritabanı veya üretim kurtarma gerektiren; A2, A3, A4 veya A5 aşamalarına ertelenmiş gereksinimler.
- **`KAPSAM_DISI_YENI_ONERI`:** Orijinal A1 sözleşmesinde bulunmayan, Issue #133 / PR #134 gibi tartışma taslaklarında ortaya atılan S1–S5 dilimleri, yeni mimari altyapılar veya A1 kapsamını yapay olarak genişleten öneriler (kullanıcı kararıyla dondurulmuş ve reddedilmiştir).

### 2.2 Kabul Kriterleri Matrisi

| Kriter No | Kriter Konusu | Kesin Norm / Karar / Bulgu ID | Kaynak Belge ve Satır Referansı | Kapsam Sınıflandırması | Gerekçe ve Sınır Tanımı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **K-01** | Pre-Spawn Niyet Dayanıklılığı | **NORM-01** | `WP7_A1_F006_F007_...DESIGN.md` L35; `QIT_M3_WP7_TASK_07C_2_...` | **`A1_ZORUNLU`** | Süreç spawn edilmeden önce `spawn_intent_committed = TRUE` niyetinin dayanıklı deftere işlenmesi şartı. A1'de arayüz ve kontrat seviyesinde zorunludur; ham çağırıcı verisi `UNTRUSTED_SYNTHETIC_INPUT` olarak işaretlenmelidir. Canlı SQLite dayanıklı entegrasyonu A2+'ya ertelenmiştir. |
| **K-02** | Hedefli Sinyalleme & `cgroup.kill` Yasağı | **NORM-02** | `WP7_A1_F006_F007_...DESIGN.md` L36, L273–276; `WP7_A1_FINAL_...` L38, L191 | **`A1_ZORUNLU`** | Süreçlere sinyal iletimi münhasıran doğrulanmış `pidfd` ve `starttime` eşleşmesiyle yapılmalıdır. `cgroup.kill` ve `killpg` Sürüm 1'de mutlak yasaktır; yaprak cgroup istisnası dahi ancak ayrı normatif insan kararıyla değerlendirilebilir. Kod tabanındaki `allow_cgroup_kill=True` yürütme dalı yasağı delme riski taşıdığından A1 kapsamında hiçbir `cgroup.kill` uygulaması yetkilendirilemez. |
| **K-03** | Güvenilir Cgroup Kimliği Edinimi | **NORM-03** | `WP7_A1_F006_F007_...DESIGN.md` L37; `WP7_A1_FINAL_...` L161–162 | **`A1_ZORUNLU`** | Vaka başlatılmadan önce cgroup kimliği açık bir `dirfd` (`O_PATH`) üzerinden `(boot_id, mount_id, cgroup_ino, nonce)` tuple'ı ile mühürlenmeli; silme ve doğrulama anında kimlik ABA denetimi yapılmalıdır. |
| **K-04** | Pre-Admission Çökme Kilitlenmesi | **NORM-04**, **NORM-05** | `WP7_A1_F006_F007_...DESIGN.md` L38, L393; `WP7_A1_FINAL_...` L231–251 | **`A1_ZORUNLU`** | Cgroup üyeliği çekirdeğe tescil edilmeden önce meydana gelen her türlü çökme, kopma veya zaman aşımında sistem fail-closed `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenmelidir. |
| **K-05** | Fiziksel Temizlik Kanıtı & Çift Yönlü Boşalma | **NORM-07** | `WP7_A1_F006_F007_...DESIGN.md` L40, L167, L302–306; `WP7_A1_FINAL_...` L258–266 | **`A1_ZORUNLU`** | `rmdir` öncesinde hem `cgroup.events populated == 0` hem `cgroup.procs` boş olmalıdır. Fiziksel dizin silinmeden (`ENOENT` kesinleşmeden) `TrustedCleanupProof` üretilemez. Silinemezse durum `BLOCKED_UNVERIFIED_CLEANUP` kilitlenir. |
| **K-06** | Sıfır Tekrar İlkesi (`max_retries = 0`) | **NORM-08** | `WP7_A1_F006_F007_...DESIGN.md` L41, L400–407; `WP7_A1_FINAL_...` L261 | **`A1_ZORUNLU`** | Çöken, yetim kalan, zaman aşımına uğrayan hiçbir vaka otomatik olarak yeniden çalıştırılamaz veya `PENDING` durumuna döndürülemez. Vaka kalıcı terminal duruma geçer. |
| **K-07** | Atomik Yetki Tüketimi | **NORM-11** | `WP7_A1_F006_F007_...DESIGN.md` L42; `WP7_A1_FINAL_...` L261 | **`A1_ZORUNLU`** | Yetkilendirme token tüketimi (`consumed_authorizations`) vaka kabulü ve temizliğiyle atomik bağlanmalıdır. A1'de süreç-içi sentetik kontrat seviyesinde izlenir; süreç yeniden başlatmalarına ve replay saldırılarına dayanıklı kalıcı defter tüketimi A2+'ya ertelenmiştir. |
| **K-08** | Sistem Kurtarma (Recovery) Blokajı | **NORM-06**, **NORM-12** | `WP7_A1_F006_F007_...DESIGN.md` L39, L394–396; `WP7_A1_FINAL_...` L237–241 | **`A1_ZORUNLU`** | Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde `RECOVERY_BLOCKED` statüsündedir; bant-içi otomatik kurtarma veya cgroup temizliği mutlak yasaktır; müdahale münhasıran A5 kapısına tabidir. |
| **K-09** | F-006 Pre-Admission Yürütme Bariyeri | **A1-F-006** | `WP7_A1_F006_F007_...DESIGN.md` §2; `DEC-0034` | **`A1_ZORUNLU`** | Sürecin hostta kısıtsız Python/çözücü kodu yürütmesi (`subprocess.Popen -> cgroup.procs`) güvensiz kabul edilir (`VULNERABLE_NON_ATOMIC_POPEN`). A1 zorunluluğu, soyut durum makinesi, model ve fail-closed kilit sözleşmesiyle (`SecureLaunchProtocol`) sınırlıdır. Canlı Linux pre-exec borusu (`sync_pipe`) veya statik C launcher garantisi K-16 uyarınca A2+/A4 aşamasına aittir. |
| **K-10** | F-007 Dinamik `pids.max` Bütçesi ve Telemetrisi | **A1-F-007** | `WP7_A1_F006_F007_...DESIGN.md` §3; `WP7_A1_FINAL_...` L186–188 | **`A1_ZORUNLU`** | Sabit `pids.max = 1` reddedilir. İş yükü formülüyle (`pids.max = worker_threads + runtime_overhead + safety_margin >= 2`) dinamik bütçe atanmalı; `pids.events.max` baseline/delta takibi yapılmalıdır. A1'de yaprak bütçe sentetik kontratı sağlanır; ata dilim bütçelemesi ve canlı fork-bomb dayanıklılığı A4 ampirik testlerine ertelenmiştir (F-007 `REWORK` kalır). |
| **K-11** | Bağımsız Dış Güvenlik Denetimi İncelemesi | **A1 Kapısı** | `WP7_A1_FINAL_DECISION_PACKAGE.md` §5; `WP7_A1_EXTERNAL_AUDIT_...` §5 | **`A1_DIS_DENETIM_INSAN_KAPISI`** | Harici bağımsız bir güvenlik denetçisinin karar paketini ve denetçi sorularını resmi olarak inceleyip yazılı değerlendirme/hüküm sunması şartıdır. |
| **K-12** | İnsan Operatör Resmi Kapı Kararı | **A1 Kapısı** | `WP7_A1_FINAL_DECISION_PACKAGE.md` §6 | **`A1_DIS_DENETIM_INSAN_KAPISI`** | İnsan operatörün dış denetçi raporunu inceleyerek "Karar 1: Şartlı A1 Kabulü", "Karar 2: Rework" veya "Karar 3: Ret" seçeneklerinden birini onaylaması. Şartlı A1 kabulü otomatik A2 izni anlamına gelmez; A2 ayrı ve müstakil insan onayı gerektirir. |
| **K-13** | Sentetik Test Ortamı Kurulumu | **A2 Kapısı** | `WP7_A1_FINAL_DECISION_PACKAGE.md` L13, L388–391 | **`A2_PLUS`** | Cgroup v2 test ağacı, systemd delegasyon dilimi ve izole test hesaplarının kurulması. A1 onaylansa dahi ayrı insan onayı gerektirir. |
| **K-14** | Test Harness ve Enjeksiyon Araçları | **A3 Kapısı** | `WP7_A1_FINAL_DECISION_PACKAGE.md` L13 | **`A2_PLUS`** | Hata enjeksiyon harness'ı ve simülasyon araçlarının hazırlanması. |
| **K-15** | 35 Ampirik İşletim Sistemi Testi Koşumu | **A4 Kapısı**, **NORM-06** | `WP7_A1_FINAL_DECISION_PACKAGE.md` L15, L321–333, L359–364 | **`A2_PLUS`** | `NS-01–25` (25 negatif güvenlik testi) ve `OB-01–10` (10 OS sınır testi) olmak üzere 35 testin fiilen koşturulup 35/35 tam PASS kanıtının toplanması. Bu testler olmadan NORM-06 ve M3 kapatılamaz. |
| **K-16** | Gerçek C Launcher İkilisi ve Canlı Clone3 | **A4 Kapısı** | `WP7_A1_F006_F007_...DESIGN.md` §2.2–§2.4; `DEC-0034` | **`A2_PLUS`** | `/usr/libexec/qit/qit-launcher` statik C binary'sinin derlenmesi veya canlı Linux $\ge 5.7$ çekirdeğinde `clone3(CLONE_INTO_CGROUP)` entegrasyonu. A1'de kodlanamaz/derlenemez. |
| **K-17** | Üretim Kurtarma & Harici Güven Çıpası | **A5 Kapısı**, **A1-F-012** | `WP7_A1_FINAL_DECISION_PACKAGE.md` L300–318, L412–413 | **`A2_PLUS`** | `qit-admin unlock-crash` prosedürü ve donanımsal TPM 2.0 / uzak WORM denetim çıpası ile geri yükleme yetkilendirmesi. |
| **K-18** | S1–S5 Sentetik Kapanış Dilimleri | Issue #133 / PR #134 | Issue #133; PR #134 | **`KAPSAM_DISI_YENI_ONERI`** | Issue #133 ile önerilen S1–S5 alt dilimleri kullanıcı kararıyla dondurulmuştur; A1 için bağlayıcı şart değildir. |
| **K-19** | Canlı SQLite Veritabanı Şema Değişikliği | Veritabanı | `WP7_A1_FINAL_DECISION_PACKAGE.md` L17 | **`KAPSAM_DISI_YENI_ONERI`** | A1 aşamasında kalıcı veritabanı şema geçişi (migration) kesinlikle yasaktır (`NOT_AUTHORIZED`). |

---

## 3. Görev B — Üç PR'ın Gerçek Patch ve Topoloji İncelemesi

### 3.1 Git Dal ve Commit Topolojisi Doğrulaması

Depo ağacında yapılan salt-okunur inceleme sonucunda üç PR'ın commit ve dal ilişkisi şu şekildedir:

```mermaid
gitGraph
   commit id: "2a95a30 (main - PR #124)"
   branch "task/123-m3-wp7-f007-pids-budgeting (PR #126)"
   commit id: "775ffff"
   commit id: "fe4398a"
   commit id: "e8d435d"
   branch "task/123-m3-wp7-f006-secure-launch (PR #128)"
   commit id: "f84fa7f"
   commit id: "40e475b"
   commit id: "47422a8"
   branch "task/129-m3-wp7-f006-secure-launcher-interface (PR #130)"
   commit id: "db7566b"
   commit id: "a50d93f"
   commit id: "75d9fd3"
```

#### Topoloji ve GitHub Hedef Dal Uyuşmazlığı Bulgusu:
1. **PR #126:** Tabanı doğrudan `origin/main` (`2a95a30`) commit'idir. 3 commit içerir (`775ffff`, `fe4398a`, `e8d435d`). Topolojisi temiz ve bağımsızdır.
2. **PR #128:** GitHub arayüzünde hedef dalı (base) `main` olarak ayarlanmıştır; ancak git geçmişinde doğrudan PR #126'nın tepesi olan `e8d435d` commit'i üzerine dallanmıştır. Bu sebeple PR #128'in diff'inde PR #126'nın 3 commit'i mükerrer olarak görünmektedir. PR #126 merge edilmeden PR #128 doğrudan `main`e merge edilemez veya temiz diff gösteremez. **PR #128'in GitHub base dalı `task/123-m3-wp7-f007-pids-budgeting` yapılmalı veya PR #126'nın merge edilmesi beklenmelidir.**
3. **PR #130:** Tabanı doğru şekilde `task/123-m3-wp7-f006-secure-launch` (`47422a8`) olarak ayarlanmıştır. 3 commit içerir (`db7566b`, `a50d93f`, `75d9fd3`). Topolojisi PR #128'e bağımlıdır.

Sonuç olarak PR'lar doğrusal bir bağımlılık zinciri oluşturur:  
`main (2a95a30)` $\longrightarrow$ **PR #126** $\longrightarrow$ **PR #128** $\longrightarrow$ **PR #130**.

---

### 3.2 Kriter Bazında Gerçek Patch Denetimi ve Hüküm Tablosu

Her üç PR'ın gerçek kod diff'i (`git diff`), A1 kabul kriterleri açısından ayrıntılı olarak incelenmiş ve aşağıdaki hükümler verilmiştir:
- `PASS_WITH_EVIDENCE`: İlgili A1 kriteri tasarım ve sentetik kontrat seviyesinde kanıtla karşılanmıştır.
- `REWORK_REQUIRED`: İlgili A1 kriterinde giderilmesi zorunlu teknik eksik veya tutarsızlık vardır.
- `BLOCKED_DEFERRED`: İlgili kriter A2+ aşamasına aittir; A1'de karşılanamaz ve doğru şekilde ertelenmiştir.
- `NOT_PROVEN`: İddia edilmiş ancak sentetik veya ampirik kanıtı sunulmamıştır.

| Norm / Kriter | PR #126 Gerçek Diff İncelemesi | PR #128 Gerçek Diff İncelemesi | PR #130 Gerçek Diff İncelemesi | Bileşik Hüküm ve Güvenlik Sınırı |
| :--- | :--- | :--- | :--- | :--- |
| **NORM-01** (Durable Spawn Intent) | **BLOCKED_DEFERRED:** PR #126 bu alana dokunmaz. | **PASS_WITH_EVIDENCE (Sentetik Kontrat):** `secure_launch_protocol.py` içinde `TrustedLedgerAdapter` soyut arayüzü ve `DurableLedgerCommitReceipt` tanımlandı. `UNTRUSTED_SYNTHETIC_INPUT` etiketlemesiyle sahte mapping'ler fail-closed engellendi (`47422a8`). | **PASS_WITH_EVIDENCE (Sentetik Kontrat):** `secure_launcher_adapter.py` kontratı NORM-01 doğrulamasını zorunlu kılar. Canlı SQLite entegrasyonu A2'ye ertelenmiştir. | **PASS_WITH_EVIDENCE (Yalnızca Arayüz / Mock / Kontrat Düzeyi):** `TrustedLedgerAdapter` soyut kontratının bulunması, `spawn_intent_committed = TRUE` niyetinin dayanıklı SQLite commit'i ile canlı entegrasyonunu kanıtlamaz. PASS yalnız arayüz ve mock kontrat düzeyiyle sınırlıdır; canlı dayanıklı SQLite entegrasyonu A2+'ya ertelenmiştir (`BLOCKED_DEFERRED`). |
| **NORM-02** (Hedefli PIDFD / `cgroup.kill` Yasağı) | **PASS_WITH_EVIDENCE (Varsayılan Konfigürasyon):** `allow_cgroup_kill=False` varsayılanı korundu; pidfd sinyalleme ve starttime denetimi muhafaza edildi. Ancak kod tabanında `allow_cgroup_kill=True` yürütme dalı mevcuttur. | **PASS_WITH_EVIDENCE:** `cgroup.kill` çağrısı içermez; hedefli sinyal protokolü durum makinesinde soyutlandı. | **PASS_WITH_EVIDENCE (Belge/Arayüz):** `DEC-0034` ile `cgroup.kill` mutlak yasak tescil edildi. PIDFD sinyalleme arayüzü korundu. | **PASS_WITH_EVIDENCE (Varsayılan Konfigürasyon Sınırında) / AÇIK RİSK (Bypass İhtimali):** `allow_cgroup_kill=False` varsayılan olması mutlak mimari yasağın kod güvencesi değildir; `kill_cgroup_processes` akışında `allow_cgroup_kill=True` dalının varlığı yapılandırma bypass riski oluşturur. A1'de hiçbir `cgroup.kill` uygulaması yetkilendirilmemiştir (`NOT_AUTHORIZED`); bu dalın korumalı modda fail-closed engellenmesi açık bir risk ve minimal REWORK maddesidir. |
| **NORM-03** (Pinned Cgroup Identity) | **PASS_WITH_EVIDENCE:** Mevcut `acquire_cgroup_identity` ve `dirfd` kontrolü korundu. | **PASS_WITH_EVIDENCE:** `SecureLaunchProtocol` cgroup kimlik demetini zorunlu kılar ve doğrular. | **PASS_WITH_EVIDENCE:** `SecureLauncherLifecycleAdapter` pre-spawn ve post-spawn inode kontrolüyle Identity ABA saldırısını engeller (`IdentityABADetectedError`). | **PASS_WITH_EVIDENCE:** Cgroup kimlik pinleme ve ABA koruması sentetik seviyede doğrulanmıştır. |
| **NORM-04 / NORM-05** (Pre-admission Crash) | **BLOCKED_DEFERRED:** PR #126 bu alana dokunmaz. | **PASS_WITH_EVIDENCE:** Pre-admission çökme, EOF ve timeout durumlarında durum makinesi `BLOCKED_UNADMITTED_CRASH` veya `BLOCKED_PRE_ADMISSION_ERROR` durumuna kilitlenir. | **PASS_WITH_EVIDENCE:** Adapter, launcher backend çökmelerini fail-closed olarak `BLOCKED_UNADMITTED_CRASH` durumuna eşler. | **PASS_WITH_EVIDENCE:** Fail-closed çökme kilidi kontrat seviyesinde tamdır. |
| **NORM-07** (Physical Cleanup & Dual Empty) | **PASS_WITH_EVIDENCE:** `verify_cgroup_empty` hem `populated==0` hem `cgroup.procs` boşluğunu doğrular (L1657); `PhysicalCleanupEvidence` üretimi `ENOENT` ile mühürlüdür. | **PASS_WITH_EVIDENCE:** Durum makinesinde temizlik adımı NORM-07 ile uyumludur. | **PASS_WITH_EVIDENCE:** Temizlik adımı korunmuştur. | **PASS_WITH_EVIDENCE:** Dual-empty ve fiziksel `ENOENT` şartı korunmuştur. |
| **NORM-08** (Zero Retries `max_retries=0`) | **PASS_WITH_EVIDENCE:** Yeniden deneme mekanizması eklenmemiştir. | **PASS_WITH_EVIDENCE:** Tüm pre-admission hataları terminal `BLOCKED_*` durumuna kilitlenir; retry yoktur. | **PASS_WITH_EVIDENCE:** Hata durumlarında yeniden deneme yapılmaz. | **PASS_WITH_EVIDENCE:** `max_retries = 0` ilkesine tam uyumludur. |
| **NORM-11** (Receipt Consumption) | **BLOCKED_DEFERRED:** PR #126 bu alana dokunmaz. | **PASS_WITH_EVIDENCE (Soyut Kontrat):** Durum makinesi kabul ile token tüketimini birleştirir. | **PASS_WITH_EVIDENCE (Sentetik Aynı-Süreç):** `secure_launcher_adapter.py` içindeki `_CONSUMED_RECEIPT_REGISTRY` süreç-içi set (`set[str]`) olarak tek süreçte token tüketimini doğrular. | **NOT_PROVEN / BLOCKED_DEFERRED (Gerçek Dayanıklı Tüketim Ertelendi) / PASS_WITH_EVIDENCE (Yalnızca Aynı-Süreç Sentetik Kontratı):** `_CONSUMED_RECEIPT_REGISTRY` süreç-içi bellek kümesi olduğundan yeniden başlatma (restart) veya süreçler arası (cross-process) replay dayanıklılığı yoktur. Sentetik aynı-süreç kontratı kanıtlanmıştır; ancak gerçek atomik dayanıklı token tüketimi A1'de kanıtlanmamıştır (`NOT_PROVEN`) ve A2+'ya ertelenmiştir (`BLOCKED_DEFERRED`). A1'de yeni SQLite entegrasyonu talep edilmez. |
| **NORM-12** (Recovery Blocked) | **PASS_WITH_EVIDENCE:** Kurtarma kodu yoktur; recovery BLOCKED kalır. | **PASS_WITH_EVIDENCE:** Protokolde hiçbir otomatik recovery fonksiyonu bulunmaz. | **PASS_WITH_EVIDENCE:** Recovery BLOCKED. | **PASS_WITH_EVIDENCE:** Katı fail-closed recovery yasağı muhafaza edilmiştir. |
| **A1-F-006** (Pre-Admission Popen Gap) | **REWORK_REQUIRED (Eksik Kapsam):** F-006'ya hiç dokunmamıştır; `subprocess.Popen` açığı olduğu gibi kalmıştır. | **PASS_WITH_EVIDENCE (Soyutlama Seviyesi):** `secure_launch_protocol.py` durum makinesini ve `sync_pipe` bariyerini modellemiştir; ancak guard entegrasyonu yoktur. | **PASS_WITH_EVIDENCE (Kontrat Seviyesi) / REWORK_REQUIRED (Yapılandırma Varsayılanı):** Adapter ve guard entegrasyonu tamamlandı; ancak `CgroupGuardConfig` içinde `require_secure_launch=False` varsayılandır ve adapter `None` olduğunda korumalı yürütme de dahil sessizce güvensiz Popen akışına düşer. Canlı C launcher A4'e ertelenmiştir (`BLOCKED_DEFERRED`). | **REWORK_REQUIRED (Minimal) / AÇIK RİSK:** A1'de K-09 sadece model/arayüz ve fail-closed kilit sözleşmesini kapsar (`PASS_WITH_EVIDENCE` sadece bu dar kapsamdadır); canlı OS pre-exec güvencesi K-16 uyarınca A2+/A4'e ertelenmiştir (`BLOCKED_DEFERRED`). Mevcut A1 kapsamında gerçek bir C launcher ikilisi yoktur ve hiçbir mock üretim yetkili sayılamaz. Korumalı yürütme işaretçisinde (`run_guarded_worker` / `execute_guarded_case`) adapter eksikliği sessiz Popen fallback yerine fail-closed reddedilmeli; geriye dönük test uyumluluğu gözetilmelidir. F-006 statüsü kesinlikle `OPEN/BLOCKED` kalmalıdır. |
| **A1-F-007** (Dinamik PIDs Bütçesi & DoS) | **PASS_WITH_EVIDENCE (Sentetik Yaprak Bütçe):** `compute_pids_budget` formülü, `pids.max >= 2` kuralı ve `pids.events.max` delta telemetrisi eklendi. İlk commit'te 20 test, son commit'te eklenen 7 regresyon testiyle toplam 27 sentetik test doğrulandı (27/27 agent-reported PASS). | **PASS_WITH_EVIDENCE:** PR #126 üzerine inşa edildi. | **PASS_WITH_EVIDENCE:** PR #126 korundu. | **PASS_WITH_EVIDENCE (Sentetik Yaprak Seviyesi) / BLOCKED_DEFERRED (Ata Dilim & Canlı DoS) — F-007 KAPANMAZ (`OPEN/REWORK`):** Yaprak cgroup bütçelemesi sentetik kontrat seviyesinde doğrulanmıştır. Ancak ata dilim (ancestor slice) muhasebesi, systemd dilim entegrasyonu ve canlı fork-bomb dayanıklılığı (`NS-05`, `OB-10`) koşturulmamıştır (`NOT_RUN`). Sentetik testler F-007'yi kapatmaz; F-007 statüsü katı biçimde `OPEN / REWORK` olarak kalır. |

---

## 4. Yalnız Orijinal A1'e Göre Zorunlu Minimal REWORK ve Düzeltme Sırası

Kullanıcı kararı gereğince **yeni alt geliştirme, S1–S5 dilimleri, yeni altyapı veya yeni özellik talep edilmemiştir**. Yalnızca mevcut PR'ların orijinal A1 sözleşmesine tam oturması için gereken **minimal düzeltme listesi ve icra sırası** aşağıda tanımlanmıştır:

### REWORK Sırası ve Eylem Planı:

#### 1. REWORK-TOPOLOGY: PR #128 Hedef Dal (Base Branch) Düzeltmesi
- **İlgili PR:** PR #128 (`task/123-m3-wp7-f006-secure-launch`)
- **Dosya / Yapılandırma:** GitHub PR #128 Web / API Ayarı
- **Hata Senaryosu:** PR #128'in hedef dalı `main` olarak kaldığında, PR #126'nın 3 commit'i mükerrer incelenmekte, git geçmişi çatallanmakta ve PR bağımsız olarak doğrulanamamaktadır.
- **Minimal Düzeltme:** PR #128'in hedef dalı `task/123-m3-wp7-f007-pids-budgeting` olarak güncellenmeli ya da PR #126 insan operatör onayıyla merge edildikten sonra PR #128 tabanı otomatik güncellenmelidir. Kod değişikliği gerektirmez.

#### 2. REWORK-GUARD-CONFIG: Korumalı Yürütme İşaretçisinde Fail-Closed Güvencesi ve Geriye Dönük Uyumluluk
- **İlgili PR:** PR #130 (`experiments/m3/cgroup_lifecycle_guard.py` L252, L400–435)
- **Hata Senaryosu:** `CgroupGuardConfig.require_secure_launch` varsayılan olarak `False` olduğunda ve bir çağırıcı korumalı yürütme işaretçisi (`run_guarded_worker` / `execute_guarded_case`) ile çalıştığında, eğer `launcher_adapter` verilmemişse sistem sessizce savunmasız `subprocess.Popen` akışına düşmekte ve pre-admission güvenlik açığı açık kalmaktadır.
- **Kapsam ve Eşdeğerlik Sınırı:** `enforce_pids_limit=True` ile "korumalı mod"un aynı şey olduğu kanonik belgelerde kanıtlanmamıştır. Bu sebeple tüm konfigürasyonlarda evrensel bir bayrak eşdeğerliği varsayılmamalı; fail-closed kilit kararı doğrudan *mevcut korumalı yürütme işaretçisi* üzerinden kurgulanmalıdır.
- **Geriye Dönük Uyumluluk (Backward Compatibility):** Mevcut bağımsız birim/mock testlerinin bozulmaması için legacy test konfigürasyonları korunmalı; yalnızca canlı korumalı yürütme bağlamında adapter yokluğu fail-closed reddedilmelidir. Mevcut A1 kapsamında gerçek bir C launcher ikilisi bulunmadığından hiçbir mock veya test adapter'ı üretim yetkili sayılamaz.
- **Minimal Düzeltme:** Korumalı yürütme bağlamında `require_secure_launch` açıkça zorunlu kılınmalı; adapter sağlanmamışsa `SecureLaunchRequiredError` ile fail-closed durdurulmalıdır.

#### 3. REWORK-NORM02-CONFIG: `allow_cgroup_kill=True` Dalının Korumalı Modda Fail-Closed Engellenmesi
- **İlgili PR:** PR #126 / PR #130 (`experiments/m3/cgroup_lifecycle_guard.py` L160, L1236–1258)
- **Hata Senaryosu:** `allow_cgroup_kill=False` varsayılan olsa da kod tabanında `kill_cgroup_processes` içinde `allow_cgroup_kill=True` yürütme dalı mevcuttur. Yanlış yapılandırma veya kasıtlı baypas ile `cgroup.kill` arayüzünün tetiklenmesi, NORM-02 mutlak yasağını ihlal edebilir.
- **Minimal Düzeltme:** Korumalı kipte veya A1 uyumlu modda `allow_cgroup_kill=True` seçeneği fail-closed reddedilmeli (`ConfigValidationError`); hiçbir `cgroup.kill` icrası yetkilendirilmemelidir.

#### 4. REWORK-CANONICAL-DOCS: `PROJECT_STATUS.md` ve Durum Dosyaları Senkronizasyonu
- **İlgili Dosya:** `PROJECT_STATUS.md`, `PROJECT_STATE.md`, `SESSION_HANDOFF.md`
- **Hata Senaryosu:** Panel ve durum dosyalarında A1 aşamasının veya F-006/F-007 bulgularının peşinen çözüldüğü algısı oluşması.
- **Minimal Düzeltme:** Durum kilitleri (`A1 PENDING`, `F-006 OPEN/BLOCKED`, `F-007 REWORK`, `35 OS testi NOT_RUN`) açıkça belirtilmeli; Issue #135 ve PR bağlantıları eklenmelidir.

---

## 5. A1 Kapanış Kapıları: Bağımsız Dış Denetim ve İnsan Onayı

A1 aşamasının resmi olarak kapatılabilmesi (`CLOSED` veya `ACCEPTED`) için gereken değişmez kapı koşulları şunlardır:

```mermaid
flowchart TD
    subgraph A1_KAPANIS_KAPILARI["A1 Kapanış Protokolü"]
        direction TB
        G1["1. Minimal REWORK Düzeltmeleri<br>(Topoloji, Guard Fail-Closed & NORM-02 Bypass Kilidi)"] --> G2["2. A1 Nihai Karar Paketi Dondurulması<br>(WP7_A1_FINAL_DECISION_PACKAGE.md)"]
        G2 --> G3["3. Bağımsız Dış Güvenlik Denetimi<br>(Harici Uzman Raporu & Karar Matrisi)"]
        G3 --> G4["4. İnsan Operatör Kararı<br>(Şartlı A1 Kabulü / REWORK / Ret)"]
        G4 --> G5["A1 Karar Paketi Kapanışı<br>(A2 Otomatik Başlamaz — A2..A5 KESİNLİKLE NOT_AUTHORIZED Kalır)"]
        G5 -.->|Ayrı ve Müstakil İnsan Onayı Zorunlu| G6["A2 Sentetik Ortam İzni<br>(Ayrıca Yetkilendirilmedikçe Başlatılamaz)"]
    end
```

1. **Bağımsız Dış Denetim Kapısı (`A1_DIS_DENETIM_INSAN_KAPISI`):**  
   Kurum içi hiçbir yapay zekâ ajanı (ChatGPT, Codex, Claude, Antigravity) bağımsız dış denetçi rolü üstlenemez. Bağımsız harici bir güvenlik uzmanı veya kuruluşu `WP7_A1_FINAL_DECISION_PACKAGE.md` ve `WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md` belgelerindeki soruları inceleyerek resmi rapor sunmalıdır.
2. **İnsan Operatör Onay Kapısı (`A1_DIS_DENETIM_INSAN_KAPISI`):**  
   İnsan operatör, dış denetim raporu doğrultusunda resmi kapı kararını (Şartlı Kabul, Rework veya Ret) onaylamalıdır. İnsan 'Şartlı A1 Kabulü' kararı hiçbir şekilde otomatik A2 yetkisi veya geçişi anlamına gelmez. A2 (Sentetik test ortamı kurulumu) aşaması, insan operatör tarafından ayrıca ve açıkça yetkilendirilmedikçe katı biçimde **`NOT_AUTHORIZED`** statüsünde kalmaya devam eder. İnsan onayı olmadan A1 kapatılamaz, A2 açılamaz.
3. **M3 ve NORM-06 Değişmez Kilitleri:**  
   A1 şartlı kabul edilse dahi, `NORM-06` standardı ve genel `M3` durumu, A4 aşamasında atılabilir sentetik ortamda 35 ampirik OS testi (`NS-01–25` ve `OB-01–10`) koşturulup 35/35 tam PASS kanıtı toplanana kadar **KESİNLİKLE `BLOCKED` KALMAYA DEVAM EDECEKTİR**.

---

## 6. Özet ve Sonuç

Bu denetim raporu; QIT GitHub Issue #135 talimatları doğrultusunda, kapsam genişletmeksizin ve yeni kriter icat etmeksizin:
1. A1 için orijinal bağlayıcı kabul kriterlerini kanonik kaynak referanslarıyla netleştirmiş ve 4 kategoriye ayırmıştır.
2. PR #126, #128 ve #130'un gerçek patch'lerini inceleyerek topoloji uyuşmazlığını ve kriter bazında durumları belgelemiştir.
3. Sadece zorunlu minimal 4 REWORK adımını tanımlamıştır (topoloji düzeltmesi, guard fail-closed güvencesi, NORM-02 bypass engeli ve durum dosyaları senkronizasyonu).
4. Projenin değişmez güvenlik kilitlerini (`A1 PENDING`, `F-006 OPEN/BLOCKED`, `F-007 REWORK`, `35 OS testi NOT_RUN`, `M3/NORM-06 BLOCKED`, `recovery BLOCKED`, `DEC-0025 UNVERIFIED_LOCAL_INPUT`, `A2–A5 NOT_AUTHORIZED`) tavizsiz muhafaza etmiştir.
