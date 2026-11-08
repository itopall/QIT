# WP7 A1 — Kapsamlı Nihai Güvenlik Mimarisi Karar Paketi (FINAL DECISION PACKAGE)

**Belge Kimliği:** `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`
**Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Bağımsız Güvenlik Denetimi ve İnsan Onayı Bekliyor)
**Tarih:** 2026-11-08
**Otorite ve Kapsam:** Bu paket, QIT M3/WP7 güvenlik mimarisinin ilk resmi karar kapısı olan **A1 Karar Kapısı** için hazırlanmış tek ve nihai karar paketidir. Merged PR #109 (A1 Mimari İncelemesi ve Taslak Karar), PR #111 (A1 Karşıt Güvenlik İncelemesi ve Dış Denetçi Devri) ve PR #113 (F-001 ve F-006 Kritik Mitigasyon Planları) ile Issue #108, #110 ve #112 kayıtlarının sentezini oluşturur.

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YETKİ KISITLARI VE DURUM KİLİTLERİ:**
> 1. **A1 Karar Kapısı Durumu:** Bu belge A1 kapısını kendi kendine onaylamaz (`APPROVED` veya `CLOSED` yapmaz). Belge, bağımsız harici güvenlik denetçisinin ve insan operatörün değerlendirmesine sunulmuş **nihai karar paketidir**.
> 2. **A2–A5 Yetkilendirme Yasağı:** A2 (Sentetik ortam), A3 (Test harness ve enjeksiyon hazırlığı), A4 (Sentetik uygulama ve test icrası) ve A5 (Üretim kurtarma) aşamaları için **hiçbir yetki verilmemiştir**. Her aşama ayrı bir insan onayı ve bağımsız PR gerektirir.
> 3. **M3 ve NORM-06 Durumu:** `M3` genel durumu ve `NORM-06` standardı **`BLOCKED`** kalmaya devam eder.
> 4. **Negatif ve OS Testleri:** PR-A kapsamındaki `NS-01–25` (25 negatif güvenlik testi) ve PR-B kapsamındaki `OB-01–10` (10 işletim sistemi sınır testi) olmak üzere toplam **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler A1 aşamasında koşturulamaz ve koşturulmadan ampirik olarak `PASS` sayılamaz.
> 5. **Hassas Yerel Girdiler:** `DEC-0025` yerel girdisi ve gerçek yetkilendirme belgeleri `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 6. **Sıfır Müdahale:** İşletim sistemi konfigürasyonu, çekirdek parametresi, systemd servisleri, veritabanı şema geçişi (migration), üretim kodu veya test çalıştırma müdahalesi kesinlikle yapılmamıştır.

---

## 1. Yönetici Özeti ve Karar Mimarisi

QIT M3/WP7 mimarisi, güvenilmeyen iş parçacıklarını ve üçüncü taraf çözücü algoritmalarını yürüten worker süreçleri ile ayrıcalıklı yetki/defter servisleri arasındaki işletim sistemi düzeyindeki sınırları tanımlar.

A1 Karar Kapısı, **Seçenek 1 (Ayrı UID + Bağımsız Sistem Servisleri)** mimari adayını temel alır. Bu paket kapsamında:
- Daha önceki dokümanlar arasındaki mimari çelişkiler giderilmiş veya açık engelleyici (`BLOCKER`) olarak kütüğe işlenmiştir.
- 13 güvenlik bulgusunun tamamı (`A1-F-001` — `A1-F-013`) için ayrıntılı mitigasyon, artık risk (residual risk), kanıt gereksinimi, bağımsız denetçi soruları ve insan karar seçenekleri oluşturulmuştur.
- `A1-F-013` bulgusu kapsamında "Mimari Karar Önkoşulları" ile "Ampirik İşletim Sistemi Test Kanıtları" birbirinden kesin çizgilerle ayrılmış, mantıksal döngü engellenmiştir.

---

## 2. Mimari Çelişkilerin Çözümü ve Kanonik Gerçeklik Tablosu

Önceki PR'lar (#109, #111, #113) arasında tespit edilen teknik çelişkiler aşağıdaki biçimde çözüme kavuşturulmuştur:

| Çelişki Konusu | Erken Aşama İddiası (PR #109) | Karşıt İnceleme Tespiti (PR #111 / #113) | Nihai Çözüm ve Kanonik Karar |
| :--- | :--- | :--- | :--- |
| **1. Cgroup Sinyalleme & DoS (C-04)** | NORM-02 hedefli `pidfd_send_signal` ve mutlak `cgroup.kill` yasağı süreç temizliği için tek başına yeterlidir. | Hızlı alt süreç çatallanması (fork-bomb) ve reparenting durumunda supervisor `cgroup.procs` okurken TOCTOU yarışına girer; DoS oluşur. | **ÇÖZÜLDÜ (Mimari Şart):** Worker cgroup'unda `pids.max` zorunlu tutulur (`pids.max = 1` veya dar tavan). Alt süreç türetimi çekirdekten engellenir. Acil durum için atomik cgroup imha istisnası denetçi ve insan kararına sunulur. |
| **2. SQLite WAL ve -shm İzolasyonu (C-03)** | Doğrulayıcının `mode=ro` ve `immutable=1` ile canlı veritabanını okuması yan etkisizliği garanti eder. | `mode=ro` okuyucular `-shm` dosyasında kilit tutar; tahrif edilebilir veya `SQLITE_BUSY` üretebilir. `immutable=1` değişen defterde kullanılamaz. | **ÇÖZÜLDÜ (Mimari Şart):** Verifier hiçbir koşulda canlı veritabanı dizinine doğrudan erişemez. Doğrulama yalnızca `wal_checkpoint(TRUNCATE)` sonrası alınan izole snapshot veya salt-okunur doğrulama RPC servisi üzerinden yürütülür. |
| **3. A1 Karar Statüsü Semantiği** | Bazı ilk taslaklarda Seçenek 1 için peşin şartlı kabul ("Conditional ACCEPT") ifadeleri kullanılmıştır. | A1 bağımsız dış denetim ve insan onayı olmadan kabul edilemez; peşin kabul güvenlik ilkelerine aykırıdır. | **ÇÖZÜLDÜ:** A1 statüsü kesin olarak `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` olarak dondurulmuştur. Ajanların A1'i onaylama yetkisi yoktur. |
| **4. A1-F-013 Kanıt Döngüsü (C-01–08)** | 35 negatif test `NOT_RUN` iken tasarımın kabul edilip edilemeyeceği belirsizdi; test istenirse A2'ye geçilemiyor, A2'ye geçilmezse test üretilemiyordu. | Mimari karar ile ampirik test icrası iki farklı eksendir. A1 tasarım şartlarını belirler; A4 fiili testleri icra eder. | **ÇÖZÜLDÜ:** İki ayrı eksen tesis edildi: A1 Mimari Tasarımı için "Koşullu Ertelenen Doğrulama" uygulanır; Nihai M3 ve NORM-06 kapanışı ise ampirik testler A4'te PASS olmadan kesinlikle **`BLOCKED`** kalır. |

---

## 3. 13 Güvenlik Bulgusunun Kapsamlı Değerlendirme Kütüğü

### A1-F-001: Ebeveyn Dizin ve Paylaşımlı Mount Manipülasyonu
- **Önem Derecesi:** **CRITICAL** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-01, NORM-06, OB-01, OB-09, NS-25
- **1. Mitigasyon:**
  - Kökten uca güven zinciri: `/` -> `/var` -> `/var/lib` -> `/var/lib/qit` dizinlerinin tamamı `root:root 0755` yapılır; yazma izni verilmez.
  - Defter (`/var/lib/qit/ledger`) ve imzalayıcı (`/var/lib/qit/auth`) dizinleri münhasıran ilgili servis hesabına ait ve `0700` izninde tutulur.
  - Systemd birimlerinde `ProtectSystem=strict`, `PrivateTmp=yes`, `ProtectHome=yes` ve izole per-instance mount namespace (`CLONE_NEWNS`) zorunlu kılınır.
  - Worker'a yalnızca izole vaka dizini (`/var/tmp/qit/worker/case_<id>`, `0700`) atanır.
- **2. Artık Risk (Residual Risk):**
  - Ana makinede root yetkisiyle çalışan hatalı bir bakım betiğinin umask'ı bozması veya üst dizin izinlerini gevşetmesi (`chmod 777`).
  - Çekirdek seviyesinde mount namespace kaçış zafiyeti (kernel 0-day).
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Systemd unit şablonları, dizin izin spesifikasyonu ve `WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-01` (UID izolasyonu), `OB-09` (Mount kısıtları) ve `NS-25` (Yetkisiz soket erişimi) test koşu logları.
- **4. Bağımsız Denetçi Soruları:**
  - "Sistem genelinde Linux `fs.protected_symlinks=1` ve `fs.protected_hardlinks=1` sysctl parametreleri zorunlu tutulmalı mıdır?"
  - "Worker için tam `pivot_root` veya chroot izolasyonu mevcut hafif namespace tasarımına tercih edilmeli midir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* F-001 mitigasyon planı yeterlidir; A2 aşamasına geçiş için mimari önkoşul tamamlanmıştır.
  - *Seçenek B (Şartlı Kabul):* Worker için `pivot_root` tabanlı read-only rootfs eklenmesi şartıyla kabul.
  - *Seçenek C (Ret / Rework):* Paylaşımlı dosya sistemi yerine tamamen ayrı sanal makine (microVM / Firecracker) talep edilir.

---

### A1-F-002: Yerel Soket Üzerinden Kör İmza Orakılı (Signing Oracle)
- **Önem Derecesi:** **HIGH** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-02, NORM-01, NORM-06, OB-04, OB-06
- **1. Mitigasyon:**
  - `qit-auth` Unix alan soketi `/run/qit/auth/auth.sock` adresinde `0660` izniyle oluşturulur; ebeveyn dizin `/run/qit/auth` (`0750`, `qit-auth:qit-supervisor`) ile korunur. Worker UID'si dizine erişemez.
  - `SO_PEERCRED` ile yalnızca çağıran UID (`qit-supervisor`) doğrulanmakla kalmaz; her imza talebinde tek kullanımlık kriptografik nonce (`signing_nonce`), talep zaman damgası ve oturum belirteci zorunlu tutulur.
  - İmza servisi, defterde `PENDING` kaydı bulunmayan hiçbir hash için imza üretmez (defter çapraz doğrulaması).
- **2. Artık Risk (Residual Risk):**
  - Supervisor sürecinin bellek seviyesinde ele geçirilmesi ve meşru görünen sahte talepler göndermesi.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* İmza protokolü durum diyagramı ve nonce şeması.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-04` (Soket izinleri) ve `OB-06` (Anahtar bellek koruması) ampirik test dökümleri.
- **4. Bağımsız Denetçi Soruları:**
  - "`SO_PEERCRED` denetimine ek olarak imza taleplerinin operatör tarafından önceden imzalanmış bir oturum manifesti içermesi zorunlu olmalı mıdır?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* Nonce ve defter çapraz doğrulaması içeren soket koruma tasarımı onaylanır.
  - *Seçenek B (Şartlı Kabul):* İmzalayıcıya hız sınırlaması (rate limiting) ve anomali tespiti eklenmesi şartıyla kabul.
  - *Seçenek C (Ret):* Donanımsal HSM/TPM veya harici imza otoritesi olmadan yerel imzalayıcı kabul edilmez.

---

### A1-F-003: Anahtar İptal Dağıtım Gecikmesi ve Bayat İmzalar
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-02, NORM-10, NS-08, NS-10
- **1. Mitigasyon:**
  - Anahtar durumları defterde atomik `key_registry` tablosunda tutulur (`ACTIVE`, `REVOKED`, `EXPIRED`).
  - Doğrulayıcılar ve supervisor bellek içi statik önbellek (in-memory caching) tutamaz; her yetki doğrulaması canlı defter durumunu atomik olarak sorgular.
  - İptal edilen bir anahtar anında deftere `REVOKED` olarak işlenir ve iptal transaction'ı commit edildiği andan itibaren o anahtarla imzalanmış tüm bekleyen token'lar geçersiz sayılır (`fail-closed`).
- **2. Artık Risk (Residual Risk):**
  - Defterin çöktüğü veya ulaşılamadığı pencerede bayat imzanın doğrulanamaması nedeniyle sistemin kilitlenmesi.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Önbelleksiz atomik sorgu sözleşmesi.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-08` (Geçersiz anahtar) ve `NS-10` (İptal edilmiş anahtar) negatif test kanıtları.
- **4. Bağımsız Denetçi Soruları:**
  - "Dağıtık olmayan tekil defter yapısında iptal gecikmesi sıfır kabul edilebilir mi?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* Önbellek yasağı ve atomik sorgu kuralı kabul edilir.
  - *Seçenek B (Ret):* İptal anında çalışan tüm aktif worker'ların derhal zorla sonlandırılması kuralı eklenmelidir.

---

### A1-F-004: SQLite WAL `-shm` Paylaşımlı Bellek Tahrifatı ve Kilit Çatışması
- **Önem Derecesi:** **HIGH** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-03, NORM-06, NORM-09, OB-03, NS-21, NS-22
- **1. Mitigasyon:**
  - Doğrulayıcı (`qit-verifier`) ve diğer harici süreçlerin canlı defter dizinine (`/var/lib/qit/ledger`) doğrudan dosya sistemi erişimi tamamen yasaklanır (`0700` `qit-ledger`).
  - Doğrulama işlemi iki alternatiften biriyle yürütülür:
    1. *Snapshot Yaklaşımı:* `wal_checkpoint(TRUNCATE)` sonrası salt-okunur snapshot kopyası oluşturulup verifier'a sunulur.
    2. *RPC Sorgu Yaklaşımı:* Verifier, `qit-ledger` sürecinin sunduğu yerel Unix soket RPC arayüzünden (`/run/qit/verifier/verifier.sock`, `0660`) sorgu çeker; veritabanı dosyasına doğrudan dokunmaz.
- **2. Artık Risk (Residual Risk):**
  - Snapshot kopyalama anında I/O gecikmesi veya disk alanı tükenmesi.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Verifier erişim mimarisi şeması (Snapshot vs. RPC).
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-03` (Veritabanı dosya erişimi), `NS-21` (SHM manipülasyonu) ve `NS-22` (Kilit çatışması) test koşuları.
- **4. Bağımsız Denetçi Soruları:**
  - "Performans ve güvenlik dengesinde izole sorgu RPC servisi mi yoksa snapshot kopyalama mı tercih edilmelidir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - RPC Tercihi):* Doğrulayıcı doğrudan dosya okumaz; izole RPC soketi mimarisi kabul edilir.
  - *Seçenek B (Kabul - Snapshot Tercihi):* Her doğrulama için atomik snapshot kopyası oluşturulması kabul edilir.
  - *Seçenek C (Ret):* SQLite yerine istemci/sunucu mimarili PostgreSQL benzeri bir defter motoru şart koşulur.

---

### A1-F-005: Salt-Okunur Doğrulayıcıda Snapshot Tazeliği ve Tutarlılık Gecikmesi
- **Önem Derecesi:** **MEDIUM** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-03, NORM-08, NORM-11, NS-18, NS-20
- **1. Mitigasyon:**
  - Snapshot oluşturma işlemi yalnızca `wal_checkpoint(TRUNCATE)` başarıyla tamamlandıktan sonra atomik olarak tetiklenir.
  - Her snapshot, canlı defterdeki son commit SHA/hash'i ve monotonic transaction ID ile etiketlenir (`snapshot_manifest.json`).
  - Doğrulayıcı, snapshot manifestindeki hash ile canlı defterin commit hash'ini doğrular; uyuşmazlık veya gecikme durumunda doğrulamayı reddeder (`SNAPSHOT_STALE_ERROR`).
- **2. Artık Risk (Residual Risk):**
  - Çok yüksek yazma frekansında snapshot tazelik denetiminin sık sık reddedilmesi (throughput azalması).
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Snapshot manifest ve tazelik doğrulama protokolü.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-18` (Snapshot tutarlılığı) ve `NS-20` (Checkpoint yarışı) test sonuçları.
- **4. Bağımsız Denetçi Soruları:**
  - "Maksimum tolere edilebilir snapshot tazelik gecikmesi (lag window) ne olmalıdır?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* Manifest ve hash eşleştirme şartı onaylanır.
  - *Seçenek B (Şartlı Kabul):* Zaman aşımı toleransı tanımlanarak kabul edilir.

---

### A1-F-006: Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)
- **Önem Derecesi:** **CRITICAL** | **Durum:** `OPEN` | **Önerilen Karar:** `BLOCKED`
- **Referanslar:** C-04, NORM-02, NORM-03, OB-07, NS-06, NS-07
- **1. Mitigasyon:**
  - Ayrıntılı mimari plan: `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`.
  - Supervisor, systemd delegasyon dilimi (`/sys/fs/cgroup/qit.slice/`) altında her vaka için izole yaprak cgroup oluşturur (`worker_cases/case_<id>/`).
  - Worker'a hiçbir ata cgroup veya kontrol dosyası (`cgroup.procs`, `memory.max`) yazma izni verilmez; `dirfd` tanıtıcıları `O_CLOEXEC` ve spawn-time `close_range` ile izole edilir.
  - Alt süreç türetimi `pids.max` ile sınırlandırılır (`pids.max = 1` veya dar sınır).
  - Cgroup boşalma doğrulaması çift yönlü yapılır: `cgroup.events` içindeki `populated==0` VE `cgroup.procs` dosyasının boş olduğu doğrulanmadan cgroup dizini silinemez (`rmdir`), fiziksel temizlik kanıtı üretilemez.
  - Reparenting riskine karşı supervisor `PR_SET_CHILD_SUBREAPER` olarak yapılandırılır veya worker ayrık PID namespace (`CLONE_NEWPID`) içine hapsedilir.
- **2. Artık Risk (Residual Risk):**
  - Çekirdeğin cgroup v2 denetleyicisindeki bellek veya durum senkronizasyon hataları.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* 12 sıralı durum makinesi analizi, atomiklik şartnamesi ve F-006 mitigasyon planı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-07` (Cgroup izolasyonu), `NS-06` (Zombi süreç temizliği) ve `NS-07` (Kaçak süreç tespiti) test koşu logları.
- **4. Bağımsız Denetçi Soruları:**
  - "`PR_SET_CHILD_SUBREAPER` yaklaşımı mı yoksa worker için izole PID namespace (`CLONE_NEWPID`) kullanılması mı reparenting riskini daha kesin çözer?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* F-006 mitigasyon planındaki subreaper + PID namespace + çift kontrol modeli mimari olarak kabul edilir.
  - *Seçenek B (Şartlı Kabul):* Mutlak `pids.max = 1` şartıyla kabul edilir (worker asla alt süreç çatallayamaz).
  - *Seçenek C (Ret / Blocker):* Ampirik OS testleri koşulmadan cgroup izolasyonu kabul edilemez.

---

### A1-F-007: Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb ile Hizmet Engelleme
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-04, NORM-02, NS-05, OB-10
- **1. Mitigasyon:**
  - Worker cgroup'una `pids.max = 1` (veya kontrollü üst sınır $\le 4$) tanımlanarak çekirdek düzeyinde fork-bomb imkânsız hale getirilir. Çatallanma denemesinde çekirdek `EAGAIN` döner.
  - Hedefli sonlandırmada supervisor `cgroup.procs` içindeki PID'leri okuyup `pidfd_open` ile açar ve `pidfd_send_signal` ile sırayla `SIGTERM` ve süresi aşılırsa `SIGKILL` iletir.
  - Acil durum güvenlik supabı (Fail-Closed Circuit Breaker): Eğer tanımlanan süre zarfında süreçler sonlandırılamazsa ve PID sayısı tükenmiyorsa, supervisor durumu `EMERGENCY_CGROUP_STUCK` olarak deftere işler, yeni iş kabulünü durdurur ve insan operatöre alarm üretir.
- **2. Artık Risk (Residual Risk):**
  - Çok kısa ömürlü süreçlerin PID geri dönüşümü (PID recycling) oluşturarak denetçiyi yanıltması.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* `pids.max` kısıt spesifikasyonu ve circuit breaker mantığı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-05` (Fork-bomb dayanıklılığı) ve `OB-10` (Kaynak limit zorlaması) stres testleri.
- **4. Bağımsız Denetçi Soruları:**
  - "NORM-02'nin mutlak `cgroup.kill` yasağı esnetilerek, supervisor'ın tüm hedefli denemeleri başarısız olduğunda son çare (last resort fallback) olarak `cgroup.kill` çağırmasına izin verilmeli midir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - Katı Kural Koruması):* NORM-02 korunur; `pids.max = 1` ile fork tamamen yasaklanır.
  - *Seçenek B (Şartlı Kabul - İstisna Tanımı):* Yalnızca acil durum circuit breaker aşamasında `cgroup.kill` istisnası tanınır.
  - *Seçenek C (Ret):* `cgroup.kill` yasağı tamamen kaldırılarak standart cgroup imhasına dönülmelidir.

---

### A1-F-008: Çok İş Parçacıklı Ortamda FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı
- **Önem Derecesi:** **HIGH** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-05, NORM-06, OB-05, NS-03
- **1. Mitigasyon:**
  - Worker süreci çatallanırken `posix_spawn` dosya aksiyonları (`posix_spawn_file_actions_addclose`) kullanılır veya fork-exec arasında kontrollü `close_range(3, ~0, 0)` çağrılır.
  - Standard girdi, çıktı ve hata (`0, 1, 2`) dışındaki tüm tanıtıcılar koşulsuz kapatılır.
  - Supervisor ve servisler çok iş parçacıklı fork çalıştırmaz; spawn işlemleri tek iş parçacıklı izole başlatıcı (launcher) alt süreci üzerinden yürütülür.
  - Worker'ın Unix soketleri üzerinden tanıtıcı devralmasını engellemek için seccomp filtresi ile `sendmsg` / `recvmsg` çağrılarında `SCM_RIGHTS` kontrol mesajları engellenir.
- **2. Artık Risk (Residual Risk):**
  - Python çalışma zamanının arka plan iş parçacıkları üretmesi (garbage collector, telemetri vb.).
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Launcher süreci mimarisi ve seccomp BPF filtre kuralı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-05` (Açık FD dökümü) ve `NS-03` (FD sızıntı simülasyonu) ampirik koşuları.
- **4. Bağımsız Denetçi Soruları:**
  - "Python `subprocess` yerine C/Rust ile yazılmış minimal, statik bir launcher ikilisinin kullanılması zorunlu kılınmalı mıdır?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* `posix_spawn` + `close_range` ve seccomp filtre tasarımı yeterlidir.
  - *Seçenek B (Şartlı Kabul):* Minimal bağımsız C/Rust launcher yazılması şartıyla kabul edilir.
  - *Seçenek C (Ret):* Konteyner dışı süreç çatallamada FD güvenliği garanti edilemez; tam OCI konteyner zorunludur.

---

### A1-F-009: Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-06, NORM-04, NORM-11, NS-13, NS-14, NS-15
- **1. Mitigasyon:**
  - Başlatma niyeti (`MAY_HAVE_SPAWNED`) ile kabul (`ADMITTED`) arasındaki süre mikrosaniye seviyesine indirilir (sync_pipe handshake).
  - Çökme meydana geldiğinde sistemin fail-closed olarak `BLOCKED_UNADMITTED_CRASH` durumuna geçmesi güvenlik açısından korunur (otomatik kurtarma yasaktır).
  - Operasyonel darboğazı önlemek için operatör onaylı, deterministik ve imzalı CLI kurtarma aracı (`qit-admin unlock-crash`) tasarlanır. Araç, ölü cgroup'u doğrular, temizlik kanıtı üretir ve defteri tutarlı bir terminal duruma (`CRASH_ABORTED`) taşır.
- **2. Artık Risk (Residual Risk):**
  - Donanım veya elektrik kesintilerinin sık tekrarlandığı kararsız altyapılarda insan operatör iş yükünün artması.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* İki evreli başlatma zamanlama analizi ve operatör kurtarma protokolü spesifikasyonu.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-13–15` (Pre-admission çökme enjeksiyonları) test kanıtları.
- **4. Bağımsız Denetçi Soruları:**
  - "Operatörsüz otomatik zaman aşımı ile temizlik yapılması fail-closed güvenlik felsefesini zedeler mi?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* Fail-closed kilitlenme ve operatör onaylı CLI kurtarma modeli onaylanır.
  - *Seçenek B (Şartlı Kabul):* Sıkı kriptografik şartlar altında sınırlı otomatik zaman aşımı kurtarması araştırılmalıdır.
  - *Seçenek C (Ret):* Pre-admission penceresi kabul edilemez; başlatma mimarisi tek atomik işlem haline getirilmelidir.

---

### A1-F-010: Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi (Deadlock)
- **Önem Derecesi:** **HIGH** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-07, NORM-07, NORM-12, NS-04, NS-17, NS-24
- **1. Mitigasyon:**
  - Temizlik protokolü iki aşamalı taahhüt (two-phase commit) benzeri bir sıra izler:
    1. Supervisor cgroup'un boşaldığını doğrular ve imzalı `TrustedCleanupProof` hazırlar.
    2. Kanıt deftere sunulur ve `BEGIN IMMEDIATE` işleminde defter durumunun terminale geçişi (`COMPLETED`/`FAILED`) ile kanıtın tüketimi tek bir veritabanı işleminde commit edilir.
    3. Defter commit'i başarılı olduktan sonra fiziksel cgroup dizini silinir (`rmdir`).
  - Eğer defter commit'i başarısız olursa cgroup silinmez; sistem `BLOCKED_UNCOMMITTED_CLEANUP` durumuna geçer ve durum yeniden denenebilir (idempotent retry).
- **2. Artık Risk (Residual Risk):**
  - Disk arızası nedeniyle commit sonrasında `rmdir` çağrısının başarısız olması.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* İki aşamalı temizlik durum diyagramı ve idempotent işlem tasarımı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-04`, `NS-17` ve `NS-24` (Temizlik kesinti ve sahte kanıt testleri).
- **4. Bağımsız Denetçi Soruları:**
  - "Fiziksel silme ile mantıksal commit sırasının bu şekilde kurgulanması kaynak sızıntısı riskini tamamen bertaraf eder mi?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* İdempotent iki aşamalı temizlik protokolü onaylanır.
  - *Seçenek B (Ret):* Mantıksal defter ile işletim sistemi cgroup durumu arasında atomik bağlantı garantilenemez.

---

### A1-F-011: Konteynerize Ortamda Sabit `boot_id` ve PID Yeniden Kullanımı
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-08, NORM-04, NORM-05, OB-08, OB-10
- **1. Mitigasyon:**
  - Salt `/proc/sys/kernel/random/boot_id` değerine güvenilmez.
  - Sistem başlangıcında tmpfs üzerinde (`/run/qit/instance_nonce`) kriptografik olarak güvenli 256-bit tek kullanımlık rastgele değer (instance UUID/nonce) üretilir ve belleğe kilitlenir.
  - Her defter kaydı ve süreç yetkisi hem `boot_id` hem de `instance_nonce` değerine bağlanır. Konteyner yeniden başlatıldığında tmpfs silineceğinden yeni bir nonce üretilir ve eski oturuma ait tüm yetkiler anında geçersiz kalır.
- **2. Artık Risk (Residual Risk):**
  - `/run` alanının yanlışlıkla kalıcı diske bağlanması (host bind-mount hatası).
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Instance nonce yaşam döngüsü spesifikasyonu.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-08` (Restart ve PID reuse simülasyonu) test raporu.
- **4. Bağımsız Denetçi Soruları:**
  - "Geçici dosya sistemindeki instance nonce, sanallaştırılmış ortamlarda yeniden başlatma tespitinde mutlak güvence sağlar mı?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* `boot_id` + `instance_nonce` çift katmanlı doğrulaması onaylanır.
  - *Seçenek B (Ret):* Konteyner ortamı desteklenmemeli, yalnızca doğrudan donanım (bare-metal) zorunlu tutulmalıdır.

---

### A1-F-012: Yedekten Geri Yüklemede Monotonluk Kaybı ve Defter Geri Sarma
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-08, NORM-10, OB-02, NS-23
- **1. Mitigasyon:**
  - Defter kayıtlarına kesin olarak monoton artan kriptografik sayaç (`monotonic_event_seq`) ve dış zaman damgası zinciri eklenir.
  - Yedekten geri yükleme işlemi münhasıran ayrı bir yetki kapısına (**A5 Kapısı**) tabidir ve operatörün imzalı geri yükleme manifesti (`restore_manifest.signed`) olmadan sistem açılamaz.
  - Eski bir yedek geri yüklendiğinde, sistem defterin son bilinen hash'i ile uyuşmazlık tespit ederse sistemi `BLOCKED_ROLLBACK_DETECTED` durumuna kilitler.
- **2. Artık Risk (Residual Risk):**
  - Felaket kurtarma durumunda son commit hash kaydının da kaybedilmiş olması.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Monoton dizi şeması ve A5 yetkilendirme sözleşmesi.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-23` (Yedek geri yükleme ve rollback tespiti) ve `OB-02`.
- **4. Bağımsız Denetçi Soruları:**
  - "Monoton dizinin SQLite içinde tutulması, SQLite dosyasının kendisi geri sarıldığında tek başına saldırıyı tespit etmeye yeterli midir; bağımsız bir donanım monotonic counter'ı gerekir mi?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* A5 onay kapısı ve imzalı geri yükleme manifesti tasarımı onaylanır.
  - *Seçenek B (Şartlı Kabul):* Dışarıda tutulan bağımsız bir audit log defteri şartıyla kabul edilir.
  - *Seçenek C (Ret):* Defter geri yükleme yetkisi tamamen yasaklanmalıdır.

---

### A1-F-013: Ampirik İşletim Sistemi Sınırı ve Yetenek Kanıtı Yokluğu
- **Önem Derecesi:** **CRITICAL** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** A1 için Koşullu Ertelenen Doğrulama; Nihai M3 / NORM-06 için: **`BLOCKED`**
- **Referanslar:** C-01–08, NORM-06, OB-01–10, NS-01–25
- **1. Mitigasyon:**
  - Mimari gereksinimler ile ampirik test kanıtları iki ayrı eksende yönetilir (Bkz. Bölüm 4).
  - A1 kapısı mimari bir tasarım kapısı olarak değerlendirilir.
  - A2 aşamasında atılabilir sentetik test ortamı kurulur; A3 aşamasında harness doğrulanır; A4 aşamasında kodlama yapılıp 35 negatif testin tamamı bağımsız denetçi eşliğinde koşturulur.
  - 35 testin ampirik kanıtı toplanmadan `NORM-06` kapatılamaz ve M3 güvenlik kilidi açılamaz.
- **2. Artık Risk (Residual Risk):**
  - Tasarımın kağıt üzerinde kusursuz görünmesine rağmen Linux çekirdeğinin belirli bir alt sürümünde öngörülemeyen bir davranış sergilemesi.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* İzlenebilirlik matrisi (`WP7_SECURITY_TRACEABILITY_MATRIX.md`), test planları (`WP7_NEGATIVE_SECURITY_TEST_PLAN.md`, `WP7_OS_BOUNDARY_VERIFICATION_PLAN.md`).
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* NS-01–25 ve OB-01–10 testlerinin 35/35 tam PASS koşu logları.
- **4. Bağımsız Denetçi Soruları:**
  - "A1 aşamasında ampirik test kanıtının ertelenmesi ve A4 aşamasında bağımsız denetçi gözetiminde koşturulması metodolojik olarak kabul edilebilir bir güvenlik mühendisliği pratiği midir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - Aşamalı Yol Haritası):* A1 tasarımı şartlı kabul edilir; A2'ye geçiş için insan onayı şartı konur; M3/NORM-06 kesinlikle BLOCKED kalır.
  - *Seçenek B (Ret):* Ampirik OS kanıtı olmadan hiçbir mimari karar kabul edilemez; çalışma A1 seviyesinde durdurulur.

---

## 4. A1-F-013 İkili Eksen Analizi (Mimari vs. Ampirik OS Kanıtı)

A1 kapısındaki döngüsel bağımlılığı çözmek için iki ayrı değerlendirme ekseni tanımlanmıştır:

```
+---------------------------------------------------------------------------------------------------------+
|                                  İKİLİ EKSEN DOĞRULAMA MİMARİSİ                                          |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|  EKSEN 1: MİMARİ KARAR KAPISI (A1 KAPISI)                                                               |
|  Kapsam: Tasarım spesifikasyonu, tehdit modelleme, mitigasyon planları (F-001 - F-013), denetçi soruları|
|  Statü: PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL                                                    |
|  Kural: Ampirik testlerin yokluğu A1 mimari incelemesini kilitlemez (Koşullu Ertelenen Doğrulama).       |
|                                                                                                         |
|                                           |                                                             |
|                                           v (İnsan Onayı ile A2 -> A3 -> A4)                            |
|                                                                                                         |
|  EKSEN 2: AMPİRİK OS DOĞRULAMASI VE NİHAİ GÜVENLİK KAPANIŞI (A4 & M3 KAPISI)                            |
|  Kapsam: Atılabilir sentetik ortamda 35 testin (NS-01–25 ve OB-01–10) fiilen koşturulması               |
|  Mevcut Durum: 35/35 TEST NOT_RUN                                                                       |
|  Nihai Karar: M3 Genel Durumu ve NORM-06 KESİNLİKLE BLOCKED KALMAYA DEVAM EDER.                          |
|  Kural: Testler fiilen çalıştırılıp PASS kanıtı sunulmadan hiçbir güvenlik standardı kapanamaz.         |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

---

## 5. Bağımsız Güvenlik Denetçisi İnceleme Protokolü

Dış güvenlik denetçisinin bu nihai karar paketini incelerken aşağıdaki rubriğe göre resmi rapor sunması beklenir:

1. **Mimari Geçerlilik:** Seçenek 1 (Ayrı UID + Bağımsız Servisler) mimarisi QIT tehdit modeli için yeterli bir savunma hattı mıdır?
2. **Mitigasyon Bütünlüğü:** F-001 (Ebeveyn dizin) ve F-006 (Cgroup yaşam döngüsü) mitigasyon planları kritik riskleri kabul edilebilir seviyeye indirmekte midir?
3. **Soruların Yanıtlanması:** Bölüm 3'te her bulgu için listelenen bağımsız denetçi sorularına analitik yanıtlar verilmesi.
4. **Denetim Çıktısı:**
   - `RECOMMEND_APPROVAL`: Tasarım A2 aşamasına geçiş için uygundur.
   - `RECOMMEND_REWORK`: Belirtilen mimari alanlarda revizyon gereklidir.
   - `RECOMMEND_REJECTION`: Tasarım temelden güvensizdir; alternatif mimari (ör. MicroVM) gereklidir.

---

## 6. İnsan Operatör Karar Protokolü ve Resmi Kapı Kaydı

İnsan operatör, dış denetçinin raporunu inceledikten sonra aşağıdaki seçeneklerden birini izlenebilir şekilde onaylayacaktır:

- [ ] **Karar 1: Şartlı A1 Kabulü ve A2 İzni (A1 CONDITIONAL ACCEPT / AUTHORIZE A2)**
  - A1 karar paketi ve mitigasyon tasarımları onaylanır.
  - Yalnızca atılabilir sentetik test ortamının (`A2`) kurulması için yetki verilir.
  - A3, A4, A5 yetkileri verilmez; M3/NORM-06 `BLOCKED` kalır.
- [ ] **Karar 2: A1 Rework Talebi (A1 REWORK REQUIRED)**
  - Belirlenen bulgularda (örneğin F-007 cgroup istisnası veya F-004 RPC tercihi) ek mimari çalışma istenir.
- [ ] **Karar 3: Ret ve Mimari Değişiklik (A1 REJECTED)**
  - Seçenek 1 tamamen reddedilir; konteyner/MicroVM tabanlı yeni bir mimari talep edilir.

---

## 7. Çözülen Konular ve Açık Kalan Bağımsız Karar Engelleri Özeti

### Çözülen Konular:
1. **Mimari Mitigasyon Tasarımları:** 13 güvenlik bulgusunun tamamı için somut, uygulanabilir ve çok katmanlı mimari mitigasyonlar tanımlanmıştır.
2. **Çelişkilerin Giderilmesi:** PR #109, #111 ve #113 arasındaki sinyalleme, veritabanı okuma, statü tanımları ve döngüsel bağımlılık çelişkileri çözülmüş ve netleştirilmiştir.
3. **İkili Eksen Ayrımı:** `A1-F-013` kapsamındaki mantıksal kilitlenme çözülmüş; A1 mimari kapısı ile A4 ampirik test kapısı ayrıştırılmıştır.
4. **Kanonik Statü Güvenliği:** A1'in kendi kendini onaylaması mutlak olarak engellenmiş, projenin korunan sınırları %100 muhafaza edilmiştir.

### Bağımsız Karar Gerektiren Açık Engeller (Blockers):
1. **Dış Güvenlik Denetçisi İncelemesi:** Resmi bir harici güvenlik uzmanı tarafından bu dosyadaki soruların incelenmesi ve yazılı değerlendirme sunulması henüz gerçekleşmemiştir (`NOT_PERFORMED`).
2. **İnsan Operatör Onayı:** A1 nihai kapısı ve olası A2 yetkilendirmesi için insan operatörün açık kararı beklenmektedir (`PENDING`).
3. **Ampirik OS Kanıtı (M3/NORM-06):** 35 negatif test `NOT_RUN` durumunda olup, bu testler tamamlanmadan `NORM-06` kapatılamaz ve M3 güvenlik blokajı kaldırılamaz (`BLOCKED`).
4. **DEC-0025 ve Hassas Girdi Korunumu:** Yerel hassas girdi dokunulmamış ve açılmamış olarak kilitli kalmaya devam etmektedir (`UNVERIFIED_LOCAL_INPUT`).
