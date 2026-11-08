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
| **1. Cgroup Sinyalleme & DoS (C-04)** | NORM-02 hedefli `pidfd_send_signal` ve mutlak `cgroup.kill` yasağı süreç temizliği için tek başına yeterlidir. | Hızlı alt süreç çatallanması (fork-bomb) ve reparenting durumunda supervisor `cgroup.procs` okurken TOCTOU yarışına girer; DoS oluşur. | **MİMARİ ŞARTLANDIRILDI (Ölçülecek Dinamik Bütçe & Artık Risk):** Sabit `pids.max = 1` kuralı yerine, çözücü iş yükü profiline (CP-SAT/OpenBLAS) dayalı manifesto bütçesi ve `pids.events` baseline/delta takibi şart koşulur. Fork-bomb mutlak olarak imkânsız kılınamaz; artık DoS ve temizlik zaman aşımı riski korunur. NORM-02 `cgroup.kill` yasağı yürürlüktedir; istisna mevcut mitigasyon değil, yalnızca gelecekteki ayrı normatif insan kararı seçeneğidir. |
| **2. SQLite WAL ve -shm İzolasyonu (C-03)** | Doğrulayıcının `mode=ro` ve `immutable=1` ile canlı veritabanını okuması yan etkisizliği garanti eder. | `mode=ro` okuyucular `-shm` dosyasında kilit tutar; tahrif edilebilir veya `SQLITE_BUSY` üretebilir. `immutable=1` değişen defterde kullanılamaz. | **MİMARİ ŞARTLANDIRILDI (Güven Sınırları & RPC Tercihi):** Verifier hiçbir koşulda canlı veritabanı dizinine doğrudan dosya sistemi erişimi sağlayamaz. `wal_checkpoint(TRUNCATE)` tek başına araya giren writer'ları engellemez; bu nedenle canlı defterde doğrulama anına kadar commit tutarlılığı, manifest eşleme ve transaction sınırları şartlandırılır. Canlı kilit ve tazelik çatışmalarını bertaraf eden öncelikli mimari model izole salt-okunur doğrulama RPC servisidir (`/run/qit/verifier/verifier.sock`). |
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
  - Doğrulayıcı (`qit-verifier`) ve harici süreçlerin canlı defter dizinine (`/var/lib/qit/ledger`) doğrudan dosya sistemi erişimi tamamen yasaklanır (`0700` `qit-ledger`). Paylaşımlı bellek (`-shm`) veya WAL dosyası üzerinde harici okuyucu kilitleri (`SQLITE_BUSY`) mimari olarak önlenir.
  - Doğrulama işlemi iki alternatiften biriyle şartlandırılır (Öncelikli Model: RPC):
    1. *Öncelikli Mimari: RPC Sorgu Yaklaşımı:* Doğrulayıcı veritabanı dosyalarına doğrudan dokunmaz; `qit-ledger` sürecinin sunduğu izole Unix alan soketi RPC arayüzünden (`/run/qit/verifier/verifier.sock`, `0660`, ebeveyn `/run/qit/verifier` `0750`) salt-okunur sorgu çeker. Canlı `-shm` tahrifatı ve kilit çatışmaları bütünüyle bertaraf edilir.
    2. *Şartlı Snapshot Yaklaşımı:* `wal_checkpoint(TRUNCATE)` tek başına başka bir writer sürecinin araya girmesini engellemez veya dosya kopyasını atomik bir snapshot yapmaz. Dosya kopyası modeli tercih edilirse, snapshot işlemi canlı transaction kilidi (`BEGIN IMMEDIATE`) veya SQLite `sqlite3_backup` API'si ile transaction tutarlılığı garanti edilerek ve kopyalama esnasında writer izolasyonu sağlanarak icra edilmelidir.
- **2. Artık Risk (Residual Risk):**
  - RPC yaklaşımında: Yoğun doğrulama trafiğinde defter sürecinde kuyruk gecikmesi (RPC backpressure).
  - Snapshot yaklaşımında: Dosya kopyalama penceresinde I/O yükü ve doğrulama anına kadar canlı defterde oluşabilecek commit değişimi nedeniyle bayatlama riski.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Verifier erişim mimarisi şeması (RPC vs. Sıkı Şartlandırılmış Snapshot) ve soket izin spesifikasyonu.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-03` (Veritabanı dosya erişim engeli), `NS-21` (SHM manipülasyonu) ve `NS-22` (Kilit çatışması) test koşuları.
- **4. Bağımsız Denetçi Soruları:**
  - "Canlı SQLite defterinde snapshot kopyalamanın yol açabileceği atomiklik ve yarış riskleri göz önüne alındığında, izole Unix soket RPC servisi tek zorunlu standart yapılmalı mıdır?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - RPC Tercihi):* Doğrulayıcı doğrudan dosya okumaz; izole RPC soketi mimarisi birincil standart olarak onaylanır.
  - *Seçenek B (Şartlı Kabul - Sıkı Şartlandırılmış Snapshot):* `sqlite3_backup` API ve kilit altında üretilen atomik snapshot onaylanır; yalın dosya kopyalama yasaklanır.
  - *Seçenek C (Ret):* SQLite yerine tam ACID istemci/sunucu (client-server) defter motoru şart koşulur.

---

### A1-F-005: Salt-Okunur Doğrulayıcıda Snapshot Tazeliği ve Tutarlılık Gecikmesi
- **Önem Derecesi:** **MEDIUM** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-03, NORM-08, NORM-11, NS-18, NS-20
- **1. Mitigasyon:**
  - Snapshot atomikliği ve tazeliği için yalın `wal_checkpoint(TRUNCATE)` çağrısına güvenilmez; işlem transaction tutarlılık garantisiyle (`sqlite3_backup` veya transaction kilidi) mühürlenir.
  - Her snapshot, canlı defterdeki son commit SHA/hash'i, monotonic event sequence ID ve zaman damgasıyla kriptografik bir manifest ile etiketlenir (`snapshot_manifest.json`).
  - Doğrulayıcı, snapshot manifestindeki hash ile canlı defterin güncel commit hash'ini doğrular; doğrulama anına kadar canlı defterde yeni bir commit gerçekleşmişse veya manifest hash uyuşmazlığı varsa doğrulama derhal fail-closed reddedilir (`SNAPSHOT_STALE_ERROR`).
  - Canlı defterde doğrulama anına kadar commit değişimi toleransı sıfırdır (zero-lag invariant).
- **2. Artık Risk (Residual Risk):**
  - Yüksek işlem hacimli ortamlarda canlı defterin hızla ilerlemesi nedeniyle snapshot doğrulama reddi sıklığının artması (liveness/throughput riski).
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Snapshot manifest, transaction tutarlılık spesifikasyonu ve tazelik doğrulama protokolü.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-18` (Snapshot tutarlılığı) ve `NS-20` (Checkpoint yarışı) test sonuçları.
- **4. Bağımsız Denetçi Soruları:**
  - "Sıfır gecikme (zero-lag) kuralı altında canlı defterde eşzamanlı commit trafiği varken, snapshot doğrulaması yerine canlı RPC doğrulayıcısının zorunlu tutulması operasyonel süreklilik için elzem midir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* Manifest, transaction tutarlılık kilidi ve hash eşleştirme şartı onaylanır.
  - *Seçenek B (Şartlı Kabul):* Zaman aşımı toleransı tanımlanarak kabul edilir.

---

### A1-F-006: Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)
- **Önem Derecesi:** **CRITICAL** | **Durum:** `OPEN` | **Önerilen Karar:** `BLOCKED`
- **Referanslar:** C-04, NORM-02, NORM-03, OB-07, NS-06, NS-07
- **1. Mitigasyon:**
  - Ayrıntılı mimari plan: `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`.
  - Supervisor, systemd delegasyon dilimi (`/sys/fs/cgroup/qit.slice/`) altında her vaka için izole yaprak cgroup oluşturur (`worker_cases/case_<id>/`).
  - Worker'a hiçbir ata cgroup veya kontrol dosyası (`cgroup.procs`, `memory.max`, `pids.max`) yazma izni verilmez; `dirfd` tanıtıcıları `O_CLOEXEC` ve spawn-time `close_range` ile izole edilir.
  - **Pre-Admission Üyelik Mimarisi:** Sürecin işletim sisteminde serbestçe çatallanıp ardından `cgroup.procs` dosyasına taşınması ("spawn sonrası cgroup.procs") mimari bir zafiyet olarak kesinlikle reddedilmiştir. Önleme iki kademeli olarak yapılandırılır:
    1. *Birincil Mekanizma:* Linux çekirdeğinin `clone3(CLONE_INTO_CGROUP)` sistem çağrısı kullanılarak süreç doğrudan hedef yaprak cgroup içine doğurulur.
    2. *Güvenli Geri Çekilme (Fallback Bariyeri):* Çekirdek desteği veya ortam kısıtları nedeniyle `clone3` kullanılamazsa, iki yönlü pre-exec senkronizasyon bariyeri (`sync_pipe` handshake) devreye girer. Worker süreci çatallandığında hiçbir çözücü kodunu çalıştırmadan (`execve` öncesinde) bariyerde bloke edilir; supervisor sürecin yaprak cgroup üyeliğini çekirdek seviyesinde doğrulayıp deftere tescil ettikten sonra onay sinyali iletir. Supervisor çökerse bariyer borusu kapanır (`EOF`) ve worker hiçbir kod yürütmeden anında `_exit(1)` yapar.
  - **Dinamik `pids.max` Bütçesi ve Delta Takibi:** Sabit evrensel tekil sınır (`pids.max = 1`) yerine; çözücü profiline göre (CP-SAT ve OpenBLAS iş parçacığı gereksinimleri + çalışma zamanı ek yükü + güvenlik marjı) dinamik manifesto bütçesi atanır. Limit aşımı çekirdeğin kümülatif `pids.events.max` sayacından baseline/delta yöntemiyle ($\Delta M = M_{\text{current}} - M_{\text{baseline}} > 0$) izlenir ve kaynak ihlali (`RESOURCE_LIMIT_EXCEEDED`) tescil edilir.
  - **Çift Yönlü Boşalma ve Sıralı Temizlik:** `cgroup.events` içindeki `populated == 0` VE `cgroup.procs` dosyasının boş olduğu doğrulanmadan cgroup silinemez (`rmdir`); fiziksel silme (`ENOENT`) kesinleşmeden `TrustedCleanupProof` üretilemez ve deftere terminal commit yapılamaz (Bkz. A1-F-010).
  - Reparenting riskine karşı supervisor `PR_SET_CHILD_SUBREAPER` olarak yapılandırılır veya worker ayrık PID namespace (`CLONE_NEWPID`) içine hapsedilir.
- **2. Artık Risk (Residual Risk):**
  - Çekirdeğin cgroup v2 denetleyicisindeki bellek veya durum senkronizasyon hataları.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* 12 sıralı durum makinesi analizi, `clone3`/`sync_pipe` önleme spesifikasyonu ve F-006 mitigasyon planı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-07` (Cgroup izolasyonu), `NS-06` (Zombi süreç temizliği) ve `NS-07` (Kaçak süreç tespiti) test koşu logları.
- **4. Bağımsız Denetçi Soruları:**
  - "`PR_SET_CHILD_SUBREAPER` yaklaşımı mı yoksa worker için izole PID namespace (`CLONE_NEWPID`) kullanılması mı reparenting riskini daha kesin çözer?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul):* F-006 mitigasyon planındaki pre-admission bariyeri (`clone3`/`sync_pipe`), subreaper/PID-NS, dinamik manifesto bütçeli `pids.max` ve çift yönlü boşalma modeli mimari olarak kabul edilir.
  - *Seçenek B (Şartlı Kabul):* İzole PID namespace (`CLONE_NEWPID`) kullanımının zorunlu kılınması şartıyla kabul edilir.
  - *Seçenek C (Ret / Blocker):* Ampirik OS testleri koşulmadan cgroup izolasyonu kabul edilemez.

---

### A1-F-007: Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb ile Hizmet Engelleme
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-04, NORM-02, NS-05, OB-10
- **1. Mitigasyon:**
  - Fork-bomb'un mutlak olarak "imkânsız" kılındığı iddiası kaldırılmıştır. Worker cgroup'una, CP-SAT ve OpenBLAS çözücü profilleme bütçesine ve vaka manifestosuna dayalı dinamik `pids.max` kotası uygulanır.
  - Limit aşımında çekirdek yeni `fork`/`clone` çağrılarını `EAGAIN` ile engeller ve `pids.events.max` sayacı artar; supervisor baseline/delta ($\Delta M > 0$) tespitiyle kaynak ihlali tescil eder ve kontrollü sonlandırma başlatır.
  - Hedefli sonlandırmada supervisor `cgroup.procs` içindeki PID'leri okuyup `pidfd_open` ile açar, kimlik/cgroup doğrulaması yapar ve `pidfd_send_signal` ile sırayla `SIGTERM` ve süre aşımında `SIGKILL` iletir.
  - Fail-Closed Kilitlenme: Tanımlanan süre zarfında süreçler sonlandırılamaz veya temizlik doğrulanamazsa, sistem fail-closed `BLOCKED_UNVERIFIED_CLEANUP` durumuna kilitlenir, yeni vaka kabulü durdurulur ve insan operatöre alarm üretilir.
  - **`cgroup.kill` NORM-02 Durumu:** NORM-02 altında `cgroup.kill` ve `killpg` KESİNLİKLE YASAKTIR. Supervisor mevcut mimaride bu çağrıları kullanamaz; bir istisna mevcut mitigasyon unsuru olarak sunulamaz. Olası bir son çare (last resort) istisnası yalnızca gelecekte bağımsız normatif değişiklik (NORM-02 revizyonu) ve insan operatör kararı için bir değerlendirme seçeneğidir.
- **2. Artık Risk (Residual Risk):**
  - Dinamik `pids.max` DoS riskini hafifletse de mutlak ortadan kaldırmaz; hızlı fork/exit döngüleri supervisor'ın hedefli `pidfd` mekanizmasını meşgul edebilir, temizlik gecikmelerine veya fail-closed kilitlenmeye (`BLOCKED_UNVERIFIED_CLEANUP`) yol açabilir (Residual DoS riski).
  - Çok kısa ömürlü süreçlerin PID geri dönüşümü (PID recycling) oluşturarak hedefli sinyallemeyi zorlaştırması.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Dinamik `pids.max` bütçe spesifikasyonu, `pids.events` delta protokolü ve fail-closed circuit breaker mantığı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-05` (Fork-bomb dayanıklılığı) ve `OB-10` (Kaynak limit zorlaması) stres testleri.
- **4. Bağımsız Denetçi Soruları:**
  - "NORM-02'nin mutlak `cgroup.kill` yasağı tavizsiz korunmalı mıdır; yoksa circuit breaker aşamasında hedefli pidfd'nin yetersiz kaldığı durumlar için son çare olarak kontrollü bir `cgroup.kill` istisnası normatif olarak değerlendirilmeli midir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - NORM-02 Korunumu):* NORM-02 korunur; `cgroup.kill` kesinlikle yasak kalır; dinamik manifesto bütçeli `pids.max`, `pids.events` delta tespiti ve hedefli pidfd sonlandırma modeli kabul edilir; DoS durumunda fail-closed kilitlenme esastır.
  - *Seçenek B (Ayrı Normatif Karar Değerlendirmesi):* NORM-02 revizyonu değerlendirilerek, yalnızca circuit breaker kilitlenmelerinde son çare istisnası tanımlanması insan kararına sunulur.
  - *Seçenek C (Ret):* Hedefli sonlandırma modeli tamamen yetersiz görülür; alternatif izolasyon talep edilir.

---

### A1-F-008: Çok İş Parçacıklı Ortamda FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı
- **Önem Derecesi:** **HIGH** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-05, NORM-06, OB-05, NS-03
- **1. Mitigasyon:**
  - Standart seccomp BPF (cBPF) filtreleri, işaretçi dereferencing yapamadığından `sendmsg`/`recvmsg` sistem çağrılarının kontrol mesajı belleğini (`struct msghdr -> msg_control`) inceleyerek yalnızca `SCM_RIGHTS` tipini seçici biçimde filtreleyemez. Bu sebeple seçici filtre vaadi düzeltilmiş ve yerine çok katmanlı savunma derinliği mimarisi getirilmiştir:
    1. *FD Sızıntı Önleme (Doğum Anı):* Worker çatallanırken `posix_spawn` dosya aksiyonları (`posix_spawn_file_actions_addclose`) ve spawn anında kontrollü `close_range(3, ~0, 0)` çağrılır. Standart akışlar (`0, 1, 2`) dışındaki tüm dosya tanıtıcıları koşulsuz kapatılır.
    2. *Syscall Düzeyinde Engelleme (Seccomp):* Worker profilinde ağ veya IPC soketi gerekmiyorsa `sendmsg`, `recvmsg`, `sendmmsg`, `recvmmsg` ve `socketcall` sistem çağrıları seccomp filtresiyle koşulsuz olarak tamamen engellenir (`EPERM` / `ENOSYS`).
    3. *İzole IPC Topolojisi ve Soket Sınırı:* Worker'ın mount ve IPC namespace sınırlarında erişebileceği hiçbir Unix alan soketi bırakılmaz (`InaccessiblePaths=/run/qit`, `TemporaryFileSystem=/dev/shm`, `CLONE_NEWIPC`, `CLONE_NEWNET`, soyut soket engeli). Worker yetkili soketlere erişemezse FD kaçakçılığı kanalı oluşamaz.
    4. *Gelişmiş LSM / Ayrı Aracı Alternatifi:* Kontrol mesajı düzeyinde kısıtlama gereken durumlar için seccomp yerine eBPF LSM, Landlock, AppArmor veya SELinux tabanlı gelişmiş erişim kontrol politikaları değerlendirilir.
  - Supervisor ve servisler çok iş parçacıklı fork çalıştırmaz; spawn işlemleri tek iş parçacıklı izole başlatıcı (launcher) alt süreci üzerinden yürütülür.
- **2. Artık Risk (Residual Risk):**
  - Çözücü kütüphanelerin (OpenBLAS/CP-SAT) içsel IPC veya thread haberleşme gereksinimleri nedeniyle bazı syscall engellerinin uyumsuzluk yaratması riski.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Launcher mimarisi, seccomp BPF syscall reddetme kuralları ve IPC namespace izolasyon spesifikasyonu.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `OB-05` (Açık FD dökümü) ve `NS-03` (FD sızıntı simülasyonu) ampirik koşuları; çözücü kütüphaneleriyle syscall uyumluluk ve negatif test doğrulaması.
- **4. Bağımsız Denetçi Soruları:**
  - "Worker süreçlerinde `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması CP-SAT ve OpenBLAS çalışma zamanlarıyla tam uyumlu mudur, yoksa LSM/eBPF düzeyinde kontrol mesajı denetimi mi gereklidir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - Çok Katmanlı IPC & FD İzolasyonu):* `close_range` + izole IPC/mount namespace (`InaccessiblePaths=/run/qit`) ve toptan seccomp syscall engeli modeli onaylanır.
  - *Seçenek B (Şartlı Kabul - LSM / Minimal Launcher):* eBPF LSM veya bağımsız minimal C/Rust launcher ikilisi şartıyla kabul edilir.
  - *Seçenek C (Ret):* Konteyner dışı süreç çatallamada FD güvenliği garanti edilemez; tam OCI konteyner zorunludur.

---

### A1-F-009: Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi
- **Önem Derecesi:** **HIGH** | **Durum:** `OPEN` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-06, NORM-04, NORM-11, NS-13, NS-14, NS-15
- **1. Mitigasyon:**
  - Başlatma niyeti (`MAY_HAVE_SPAWNED`) ile kabul (`ADMITTED`) arasındaki pencere pre-exec `sync_pipe` handshake ile mikrosaniyelere indirilir.
  - Çökme meydana geldiğinde sistemin fail-closed olarak `BLOCKED_UNADMITTED_CRASH` durumuna geçmesi mimari güvenlik değişmezi olarak tavizsiz korunur.
  - **Mevcut Recovery BLOCKED Kilitlenmesi ve Yetkisiz Kurtarma Tasarımı Yasağı:**
    - Mevcut sistemde recovery güvenlik kilidi devrededir ve katı biçimde **`BLOCKED`** durumundadır.
    - Tasarlanan `qit-admin unlock-crash` CLI prosedürü şu anda **uygulanabilir veya izinli bir operasyonel mekanizma DEĞİLDİR**. Operatör imzası bulunsa dahi mevcut recovery BLOCKED kilidini kaldıramaz veya aşamaz.
    - Bu prosedür; ileride ayrı bir yetkilendirme kapısı (**A5 Kapısı**), `NORM-07` normatif kararı ve bağımsız dış denetim gerektiren **taslak bir mimari öneri** olarak kaydedilmiştir.
    - **Otomatik Zaman Aşımı Yasağı:** Operatörsüz otomatik zaman aşımı ile kurtarma veya cgroup temizliği yapılması fail-closed güvenlik felsefesine ve NORM-04/05/11 kurallarına mutlak aykırıdır; koşullu kabul seçeneği olarak dahi sunulamaz. Sistem insan müdahalesi ve resmi yetkilendirme olmaksızın fail-closed `BLOCKED_UNADMITTED_CRASH` statüsünde kilitli kalır.
- **2. Artık Risk (Residual Risk):**
  - Fail-closed kilitlenme neticesinde sistemin insan operatör ve resmi onay kapısı açılana kadar iş kabulünü durdurması (operasyonel kilitlenme/liveness riski).
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Pre-admission senkronizasyon bariyeri zamanlama analizi ve taslak kurtarma spesifikasyonu.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-13–15` (Pre-admission çökme enjeksiyonları) test kanıtları.
- **4. Bağımsız Denetçi Soruları:**
  - "Pre-admission çökme durumlarında sistemin fail-closed kilitlenmesi operasyonel risk yaratsa da en yüksek güvenlik seviyesi için tek kabul edilebilir yaklaşım mıdır?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - Katı Fail-Closed ve Taslak Prosedür):* Fail-closed kilitlenme kuralı onaylanır; kurtarma mekanizması yalnızca ileride A5/NORM-07 kapısında değerlendirilmek üzere taslak öneri olarak bekletilir.
  - *Seçenek B (Ret):* Pre-admission penceresi kabul edilemez; başlatma mimarisi tek atomik işlem haline getirilmelidir.

---

### A1-F-010: Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi (Deadlock)
- **Önem Derecesi:** **HIGH** | **Durum:** `NEEDS_EVIDENCE` | **Önerilen Karar:** `REWORK`
- **Referanslar:** C-07, NORM-07, NORM-12, NS-04, NS-17, NS-24
- **1. Mitigasyon:**
  - Temizlik protokolü merged PR #113 (`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`) ile tam uyumlu olarak aşağıdaki katı sıralamayı izler:
    1. *Adım 1 — Çift Yönlü Boşalma Doğrulaması (S-09):* Supervisor, vaka cgroup'unun `cgroup.events` dosyasında `populated == 0` olduğunu VE `cgroup.procs` dosyasının tamamen boş olduğunu doğrular.
    2. *Adım 2 — Fiziksel Cgroup Silinmesi (S-10):* Yalnızca çift yönlü boşalma teyit edildikten sonra fiziksel cgroup dizini `rmdir` ile silinir ve çekirdek seviyesinde `ENOENT` kesinleşir. `rmdir` başarısız olursa (ör. `EBUSY`), temizlik kanıtı üretilemez ve defterde terminal duruma geçilemez. Fiziksel silme başarılı olduktan sonra `SliceIdentity` ve silme zamanını içeren imzalı `TrustedCleanupProof` üretilir.
    3. *Adım 3 — Tekil Atomik Defter Commit (S-11):* İmzalı `TrustedCleanupProof` deftere sunulur; tek bir atomik SQLite işleminde (`BEGIN IMMEDIATE`, `max_retries = 0`) `cleanup_proofs` tablosuna kanıt yazılır, `consumed_cleanups` işlenir ve vaka terminal duruma (`COMPLETED` veya `FAILED`) geçirilir.
  - **Kritik Güvenlik Kuralı ve Kilitlenme:**
    - `rmdir` başarısızken terminal durum KESİNLİKLE commit edilemez.
    - Post-cleanup crash durumu (fiziksel cgroup silindikten sonra ancak defter commit gerçekleşmeden önce veya işlem anında çökme yaşanması): Sistem fail-closed olarak `BLOCKED_UNCOMMITTED_CLEANUP` durumunda kilitli kalır (`BLOCKED`). Otomatik proof replay, yeniden deneme (retry) veya yetkisiz temizlik tescili KESİNLİKLE YASAKTIR.
    - Bu durum ancak NORM-07 / DEC-0023 / DEC-0024 kapsamında resmi insan operatör kararı ile çözülebilir; açık bir **BLOCKER** olarak kütüğe işlenmiştir.
- **2. Artık Risk (Residual Risk):**
  - Fiziksel silme ile defter commit arasındaki pencerede meydana gelen çökmelerde sistemin `BLOCKED` kalması ve operasyonel müdahale gerektirmesi.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Sıralı temizlik durum makinesi (S-09 -> S-10 -> S-11), atomik transaction şartnamesi ve F-006 mitigasyon planı.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-04`, `NS-17` ve `NS-24` (Temizlik kesinti ve sahte kanıt testleri).
- **4. Bağımsız Denetçi Soruları:**
  - "Fiziksel cgroup silinmesi (`rmdir`) sonrasında ancak defter commit öncesinde gerçekleşen çökmelerin otomatik replay yerine katı `BLOCKED` kilitlenmeyle insan onayına bırakılması güvenlik bütünlüğünü garanti eder mi?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - Kanonik Sıralı Temizlik):* PR #113 uyumlu `populated=0` -> `rmdir` -> `TrustedCleanupProof` -> atomik ledger commit protokolü ve post-cleanup crash `BLOCKED` kuralı onaylanır.
  - *Seçenek B (Ret):* Mantıksal defter ile işletim sistemi cgroup durumu arasında atomik bağlantı garanti edilemez.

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
  - Defter kayıtlarına monoton artan kriptografik sayaç (`monotonic_event_seq`) ve dış zaman damgası zinciri eklenir.
  - **Zorunlu Dış Güven Çıpası (External Trust Anchor) Önkoşulu:** `monotonic_event_seq` ve tepe commit hash'i yalnızca geri yüklenen aynı SQLite veritabanı dosyasının içinde tutulursa, eski bir yedek geri yüklendiğinde sayaç ve hash de eski değere geri sarılır; bu durumda veritabanının kendi içinden rollback tespiti yapması imkânsızdır. Bu nedenle SQLite defteri dışındaki bağımsız, güvenilir bir dış çıpa (**External Trust Anchor** — ör. işletim sistemi seviyesinde mühürlü durum dosyası, donanımsal monoton sayaç/TPM NVRAM veya bağımsız harici audit log sunucusu) **zorunlu mimari önkoşul ve bağımsız karar engeli (BLOCKER)** olarak belirlenmiştir.
  - Yedekten geri yükleme işlemi münhasıran ayrı bir yetki kapısına (**A5 Kapısı**) tabidir; bağımsız dış güven çıpası ile doğrulanmış ve operatörce imzalanmış geri yükleme manifesti (`restore_manifest.signed`) olmadan sistem açılamaz.
  - Dış çıpadaki tepe sayaç/hash ile geri yüklenen yedek uyuşmazsa sistem fail-closed `BLOCKED_ROLLBACK_DETECTED` durumuna kilitlenir.
- **2. Artık Risk (Residual Risk):**
  - Felaket kurtarma senaryosunda harici güven çıpasının veya operatör imza anahtarının da fiziksel olarak tahrip olması.
- **3. Kanıt Gereksinimi:**
  - *Mimari Kanıt:* Dış güven çıpası (External Trust Anchor) mimari spesifikasyonu, monoton dizi şeması ve A5 yetkilendirme sözleşmesi.
  - *Ampirik OS Kanıtı (A2/A4 Ertelenen):* `NS-23` (Yedek geri yükleme ve rollback tespiti) ve `OB-02`.
- **4. Bağımsız Denetçi Soruları:**
  - "TPM/NVRAM veya harici bağımsız imza sunucusu tabanlı bir dış güven çıpası olmadan salt yerel disk mühürleri geri yükleme bütünlüğünü garanti etmekte yeterli midir?"
- **5. İnsan Karar Seçenekleri:**
  - *Seçenek A (Kabul - Dış Güven Çıpası Şartı):* Bağımsız dış güven çıpası mimari önkoşul olarak onaylanır; A5 yetkilendirmesi bu çıpa kurulmadan açılamaz.
  - *Seçenek B (Ret):* Dış çıpa olmadan yedekten geri yükleme riski kabul edilemez; defter geri yükleme yetkisi tamamen yasaklanmalıdır.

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
1. **Mimari Mitigasyon Tasarımları:** 13 güvenlik bulgusunun tamamı için somut, çok katmanlı ve savunma derinliği ilkelerine uygun mimari mitigasyonlar tanımlanmıştır.
2. **PR #113 ile Çelişkilerin Giderilmesi:** `pids.max` dinamik bütçelemesi, `pids.events` delta takibi, pre-admission senkronizasyon bariyeri (`clone3`/`sync_pipe`), hedefli pidfd sonlandırma ve sıralı temizlik (`populated=0` -> `rmdir` -> `TrustedCleanupProof` -> atomik ledger commit) tam uyumlu hale getirilmiştir.
3. **Gerçekçi Güvenlik Sınırları:** Standart seccomp BPF'in SCM_RIGHTS filtreleme kısıtı, SQLite WAL snapshot yarış riskleri ve RPC servisinin önceliği netleştirilmiştir.
4. **İkili Eksen Ayrımı:** `A1-F-013` kapsamındaki mantıksal kilitlenme çözülmüş; A1 mimari kapısı ile A4 ampirik test kapısı ayrıştırılmıştır.
5. **Kanonik Statü Güvenliği:** A1'in kendi kendini onaylaması mutlak olarak engellenmiş, projenin korunan sınırları %100 muhafaza edilmiştir.

### Bağımsız Karar Gerektiren Açık Engeller (Blockers):
1. **Dış Güvenlik Denetçisi İncelemesi:** Resmi bir harici güvenlik uzmanı tarafından bu dosyadaki soruların incelenmesi ve yazılı değerlendirme sunulması henüz gerçekleşmemiştir (`NOT_PERFORMED`).
2. **İnsan Operatör Onayı:** A1 nihai kapısı ve olası A2 yetkilendirmesi için insan operatörün açık kararı beklenmektedir (`PENDING`).
3. **Ampirik OS Kanıtı (M3/NORM-06):** 35 negatif test `NOT_RUN` durumunda olup, bu testler tamamlanmadan `NORM-06` kapatılamaz ve M3 güvenlik blokajı kaldırılamaz (`BLOCKED`).
4. **Dış Güven Çıpası Önkoşulu (F-012):** Yedekten geri yüklemede rollback tespiti için SQLite dışı bağımsız güvenilir bir dış çıpa (**External Trust Anchor**) tasarımı mimari önkoşul ve karar engelidir (`BLOCKER`).
5. **Post-Cleanup Çökme ve Kurtarma Blokajı (F-009 / F-010):** Post-cleanup crash ve pre-admission çökme durumlarında kurtarma prosedürleri (`qit-admin unlock-crash`) şu an izinli/yetkili değildir; sistem fail-closed `BLOCKED` kalır; otomatik replay/retry yetkisi yoktur. NORM-07 / DEC-0023 / DEC-0024 insan operatör kararı beklenmektedir (`BLOCKER`).
6. **DEC-0025 ve Hassas Girdi Korunumu:** Yerel hassas girdi dokunulmamış ve açılmamış olarak kilitli kalmaya devam etmektedir (`UNVERIFIED_LOCAL_INPUT`).
