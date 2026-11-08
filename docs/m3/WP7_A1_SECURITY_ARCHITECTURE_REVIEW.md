# WP7 A1 — Güvenlik Mimarisi İncelemesi ve Karar Değerlendirmesi

**Belge Kimliği:** `docs/m3/WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md`
**Statü:** `PENDING` İnceleme ve Öneri Paketi — Yalnızca Dokümantasyon
**Otorite ve Kapsam:** QIT M3/WP7 güvenlik mimarisinin ilk resmi karar kapısı olan **A1 Mimari Güvenlik İncelemesi** için hazırlanmış analitik değerlendirme raporudur.
**Önemli Uyarı ve Sınır:** Bu çalışma **gerçek bir işletim sistemi (OS) güvenlik doğrulaması değildir**. Bağımsız dış güvenlik denetçisinin yerine geçmez; A1 kapısını otomatik olarak kapatmaz; test, kod değişikliği, sistem yapılandırması veya üretim/kurtarma yetkisi vermez.
**Kanonik Referanslar:** [PR-A Tasarımı](WP7_DURABLE_BINDING_DESIGN_V1.md), [PR-A Negatif Planı](WP7_NEGATIVE_SECURITY_TEST_PLAN.md), [İzlenebilirlik Matrisi](WP7_SECURITY_TRACEABILITY_MATRIX.md), [PR-B OS Sınırı Karar Adayı](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md), [PR-B OS Doğrulama Planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md), [PR-B Karar Kapısı](WP7_PR_B_DECISION_GATE.md), [PR-C Karar Paketi](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md), [PR-C Sentetik Test Hazırlığı](WP7_PR_C_SYNTHETIC_TEST_READINESS.md), [PR-C Yetkilendirme Kontrol Listesi](WP7_PR_C_AUTHORIZATION_CHECKLIST.md); [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12; [DEC-0023](../../sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md), [DEC-0024](../../sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md), [DEC-0026](../../sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md).
**Hassas Veri Koruması:** `DEC-0025` yerel hassas girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; hiçbir şekilde açılmamış, okunmamış, hashlenmemiş veya kopyalanmamıştır.
**Durum Kilidi:** M3 `BLOCKED`; `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` `OPEN`; `G-M3-4B-EXEC` `NOT_RUN`; PR-A `NS-01–25` ve PR-B `OB-01–10` `NOT_RUN`; üretim kurtarma (production recovery) `BLOCKED`; canlı L3/C6 ve kalıcı şema geçişi (migration) `NOT_AUTHORIZED`; A1–A5 `PENDING`. Bu belgenin depoya alınması hiçbir kapıyı kapatmaz.

---

## 1. Giriş, Tehdit Modeli ve İnceleme Metodolojisi

### 1.1 Tehdit Modeli ve Güven Sınırları
M3/WP7 mimarisinde temel güvenlik varsayımı şu şekilde tanımlanmıştır:
1. **Güvenilmeyen Aktör:** Worker süreci ve bu sürecin çatallayabileceği tüm alt süreçler (`worker children`) potansiyel olarak kötü niyetli veya ele geçirilmiş kabul edilir. Worker; kendi UID'si altındaki dosyaları tahrif etmeye, kendisine miras kalan açık dosya tanıtıcılarını (FD) kötüye kullanmaya, yerel IPC uç noktalarına sahte/yeniden oynatılan iletiler göndermeye, cgroup hiyerarşisinde yetki yükseltmeye, işletim sistemi PID/starttime yeniden kullanımından faydalanmaya ve yarış durumları (TOCTOU) ile kilitlenmeler yaratmaya çalışabilir.
2. **Kapsam Dışı Tehditler:** Ana makinenin (host) çekirdek (kernel) seviyesinde ele geçirilmesi, root yetkilerinin kötüye kullanılması, hatalı yapılandırılmış ayrıcalıklı sistem yöneticisi (systemd/init) müdahaleleri ve fiziksel disk hırsızlığı/müdahaleleri bu mimari değerlendirmenin koruma iddiası dışındadır.
3. **Temel İlke (Fail-Closed):** Herhangi bir yetki, kimlik, zamanlama, cgroup veya dosya bütünlüğü uyuşmazlığında sistem sessizce tolere etmek veya varsayılan izin vermek yerine derhal işlemi reddeder (`fail-closed`), durumu `BLOCKED_UNADMITTED_CRASH` veya `BLOCKED_UNVERIFIED_CLEANUP` olarak kilitler ve insan operatör müdahalesine bırakır.

### 1.2 İnceleme Kriterleri
Aşağıdaki bölümlerde PR-C Karar Paketi'nde listelenen C-01 ile C-08 arasındaki sekiz mimari karar, dokuz zorunlu güvenlik boyutu altında ayrıntılı olarak incelenmiştir:
- **Kanonik Gereksinim:** İlgili kararın normatif dayanakları (NORM-01–12, DEC kararları).
- **Öneri:** Karar paketinde sunulan teknik çözüm adayı.
- **En Güçlü Karşı Argüman:** Savunmanın kırılganlığına yönelik analitik itiraz.
- **Tehdit ve Saldırı Yolu:** Kötü niyetli aktörün izleyebileceği somut vektör.
- **Artık Risk (Residual Risk):** Öneri uygulansa dahi sistemde kalacak güvenlik riski.
- **Uygulama Önkoşulu:** Tasarımın hayata geçmesi için ana makine ve altyapı gereksinimleri.
- **Bağımsız Doğrulama İhtiyacı:** Dış güvenlik denetçisinin fiziki test ortamında araması gereken kanıtlar.
- **Belirsizlik:** Henüz deneysel olarak ölçülmemiş veya çözülmemiş tasarım soruları.
- **Öneri Statüsü:** `ACCEPT` / `REWORK` / `BLOCKED` tavsiyesi (yalnızca değerlendirme tavsiyesidir; insan kararının yerine geçmez).

---

## 2. Karar Değerlendirmeleri (C-01 — C-08)

### 2.1 C-01: Yetki Alanı ve Hesap Ayrımı (Authority Boundary & Identity Separation)

- **Kanonik Gereksinim:** NORM-06 (§6, §10), DEC-0023 §6, DEC-0024 §§2, 10, DEC-0026 §6. Worker süreçlerinin yetki alanından, imzalayıcıdan ve defterden OS düzeyinde izole edilmesi; ortak yazma yetkisine sahip tekil kullanıcı kimliğiyle çalışmanın yasaklanması.
- **Öneri:** Bağımsız beş servis hesabı ve birincil grup tanımı: `qit-auth:qit-auth`, `qit-ledger:qit-ledger`, `qit-supervisor:qit-supervisor`, `qit-verifier:qit-verifier`, `qit-worker:qit-worker`. Ortak yazma grubu (supplementary group) tanımlanmaması. Servis yöneticisi düzeyinde `NoNewPrivs=true`, kısıtlı `ProtectSystem=strict`, özel mount alanları ve sıkı dosya erişim kontrol listeleri (ACL) uygulanması.
- **En Güçlü Karşı Argüman:** Salt POSIX UID/GID ayrımı, ana makinede ortak paylaşılan üst dizinler (parent directories), geniş izinli `/tmp` veya `/dev/shm` alanları, yetersiz umask tanımları veya yanlış yapılandırılmış tamamlayıcı gruplar üzerinden delinebilir. Ayrıca Linux çekirdeğinde root yetkisi olmadan çalışan kullanıcıların aynı IPC ad alanında soket tahrifatı yapması mümkündür.
- **Tehdit ve Saldırı Yolu:** `qit-worker`, aynı kullanıcı hesabı altında veya ortak bir gruba yazma yetkisi bulunan bir dizin altında çalıştığı takdirde; `qit-ledger` veya `qit-auth` yapılandırmasını değiştirebilir, geçici dizinlerdeki soket dosyalarını silebilir veya yerlerine sahte soketler bağlayabilir (`symlink / socket squatting`), `setfacl` veya izin sızıntıları üzerinden yetki yükseltme deneyebilir (OB-01, OB-09).
- **Artık Risk:** Yerel yönetici yapılandırma hataları (örneğin deployment script'inin tüm servisleri aynı gruba eklemesi), paylaşılan dosya sistemlerinde ACL desteğinin bulunmaması veya zayıf dosya izinleri (`0777`).
- **Uygulama Önkoşulu:** Ana makinede `useradd`/`groupadd` ile bağımsız servis hesaplarının oluşturulması; systemd servis birimlerinde `User=`, `Group=`, `NoNewPrivs=yes`, `CapabilityBoundingSet=`, `ProtectSystem=strict` ve `PrivateTmp=yes` direktiflerinin eksiksiz uygulanması.
- **Bağımsız Doğrulama İhtiyacı:** `OB-01` ve `OB-09` negatif testleri kapsamında; etkin dört UID/GID slotu (`real`, `effective`, `saved`, `filesystem`), tamamlayıcı gruplar, Linux capabilities matrisi, mount ad alanı izolasyonu ve çapraz erişim girişimlerinde `EACCES`/`EPERM` alındığının bağımsız olarak kanıtlanması.
- **Belirsizlik:** Host dağıtımının (örneğin Debian/Ubuntu/RHEL) cgroup v2 ve systemd kullanıcı ad alanı izinleri konusundaki politika farklılıkları; konteyner ortamlarında UID eşleme (subuid/subgid) çakışmaları.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — Tasarım kuramsal olarak sağlamdır; ancak gerçek ana makinede bağımsız denetçi tarafından hesap izinleri ve grup izolasyonu doğrulanana kadar uygulama kapısı açılmamalıdır.

---

### 2.2 C-02: İmzalayıcı ve Anahtar İzolasyonu (Signer & Key Isolation)

- **Kanonik Gereksinim:** NORM-01, NORM-06 (§6, §10), DEC-0023 §2, DEC-0024 §7, DEC-0026 §6. Yetkilendirme kararlarının kriptografik olarak kanıtlanması; Ed25519 özel anahtarının çalışma zamanında worker ve ledger süreçlerinin erişimine kesin olarak kapatılması; JCS (RFC 8785) kanonik serileştirme bütünlüğü.
- **Öneri:** Yalnızca `qit-auth` servisinin özel anahtara dosya bazında salt-okunur erişimi olması; `qit-worker` sürecine hiçbir anahtar veya imzalayıcı IPC uç noktası sağlanmaması; `qit-ledger` ve `qit-verifier` bileşenlerine yalnızca genel anahtarın (public key) dağıtılması; imza üretiminde süre (`valid_until`), tekil yetki kimliği (`authorization_id`), işlem kapsamı ve anahtar durumu denetiminin zorunlu tutulması.
- **En Güçlü Karşı Argüman:** Özel anahtarı tutan `qit-auth` süreci yerel bir soket üzerinden imza hizmeti verdiğinde, imzalayıcıya gönderilen isteklerin yetkili bir operatörden mi yoksa yerel bir yetki aşımıyla mı geldiği salt soket erişimiyle ayırt edilemez. Sokete erişebilen herhangi bir yerel süreç, anahtarı dışarı sızdırmasa bile imzalayıcıyı bir "imza oraklı" (signing oracle) olarak istismar edebilir.
- **Tehdit ve Saldırı Yolu:** `qit-worker` süreci; ortam değişkenleri, bellek sızıntıları (`/proc/$PID/mem`), çekirdek çökme dökümleri (core dump), miras kalan dosya tanıtıcıları veya yetkisiz IPC soket bağlantısı üzerinden özel anahtar baytlarını ele geçirmeyi (exfiltration) dener; başaramazsa sahte veya süresi geçmiş manifestler için imzalayıcıdan imza koparmaya çalışır (OB-04, OB-06, NS-08, NS-09, NS-10).
- **Artık Risk:** İptal edilen (revoked) veya süresi dolan anahtarların önbelleğe alınması; sistem saatinin manipüle edilmesi (NTP zehirlenmesi); imza talebi ile defter yazımı arasındaki zaman boşluğunda imza oraklı kullanımı.
- **Uygulama Önkoşulu:** Özel anahtar dosyasında `0400` izni ve `qit-auth:qit-auth` sahipliği; `/proc` dosya sisteminde `hidepid=2` kısıtı; imzalayıcı IPC soketinde sıkı dosya sistemi izinleri (`0600`) ve `SO_PEERCRED` ile çağıran UID doğrulaması; sahte anahtar koruması.
- **Bağımsız Doğrulama İhtiyacı:** `OB-06` (özel anahtar sızdırma girişimleri), `OB-04` (IPC yetkisiz erişim) ve `NS-08–10` (geçersiz imza, bozuk JCS, süresi dolmuş veya iptal edilmiş anahtar retleri) testlerinde hiçbir anahtar baytının loglara veya dışarıya sızmadığının ve geçersiz isteklerin reddedildiğinin gözlenmesi.
- **Belirsizlik:** Anahtar rotasyonu durumunda geçmişte imzalanmış kanıtların geçerlilik süresi ve güvenilir arşivleme modeli; donanımsal güvenlik modülü (HSM/TPM) entegrasyonunun yokluğunda bellek içi anahtar güvenliği.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — İmzalayıcının izole bir servis olması zorunludur; ancak imzalayıcının soketine erişim salt `SO_PEERCRED` ile değil, çift taraflı kimlik doğrulama veya yerel yetkilendirme belirteçleriyle sınırlandırılmalıdır.

---

### 2.3 C-03: Defter Yazıcısı ve Doğrulayıcı Ayrımı (Ledger Writer & Verifier Separation)

- **Kanonik Gereksinim:** NORM-06, NORM-08, NORM-09, NORM-11, DEC-0023 §3, DEC-0024 §§4, 8, DEC-0026 §6. SQLite defterinin tek bir yetkili yazıcı (`qit-ledger`) tarafından yönetilmesi; doğrulayıcıların (`qit-verifier`) kesinlikle yan etkisiz (side-effect-free) salt-okunur modda çalışması; defter ana dosyası, WAL, SHM, üst dizin ve yedeklerin eşzamanlı ve tam olarak korunması (`DB*` bütünlüğü).
- **En Güçlü Karşı Argüman:** SQLite WAL (Write-Ahead Logging) modunda salt-okunur (`mode=ro`) açılışlar dahi dizin veya dosya kilitleri, paylaşımlı bellek (`-shm`) indeksleri oluşturma ihtiyacı duyabilir. Eğer üst dizin veya `-shm` dosyası yazılabilir değilse bazı SQLite sürümlerinde açılış çöker; tersine yazılabilir bırakılırsa salt-okunur doğrulayıcı istemeden veya manipüle edilerek paylaşımlı belleği tahrif edebilir. Ayrıca üst dizine yazma yetkisi bulunan bir aktör, ana dosya salt-okunur olsa bile dosyayı yeniden adlandırıp (`rename`) yerine sahtesini koyabilir.
- **Tehdit ve Saldırı Yolu:** `qit-worker` veya `qit-verifier`; SQLite `-wal` veya `-shm` dosyalarına doğrudan yazarak işlem geçmişini bozabilir, ana dosyanın bulunduğu dizinde dosya silme (`unlink`) ve yeniden adlandırma yaparak sahte bir defter yerleştirebilir, yetkisiz DDL komutlarıyla (`ALTER TABLE`, trigger devre dışı bırakma) şemayı geçersiz kılabilir (OB-02, OB-03, NS-18–23).
- **Artık Risk:** SQLite çekirdeğindeki bellek haritalama (mmap) zafiyetleri; bozuk bir WAL dosyasının geri sarılması (rollback recovery) sırasında yazıcının kilitlenmesi veya yarış durumuna girmesi.
- **Uygulama Önkoşulu:** Defter dizininin yalnızca `qit-ledger:qit-ledger` sahipliğinde `0700` izinleriyle kurulması; `qit-verifier` sürecine dosya sistemi seviyesinde kısıtlı bind-mount veya Unix soket üzerinden ayrık salt-okunur replika sağlanması. SQLite URI parametrelerinde `immutable=1` canlı/değişen ledger'a genel bir çözüm olarak önerilemez; WAL/SHM checkpoint mekanizmalarını ve anlık yazımları göz ardı edeceğinden veri tutarsızlığı riski yaratır, yalnızca doğrulanmış değişmez snapshot kopyaları üzerinde değerlendirilebilir. `mode=ro` da tek başına yan etkisizlik kanıtı değildir (SQLite kilit veya geçici dosya denemeleri yapabilir). Doğrulayıcı mimarisinde iki yaklaşımın tutarlılık ve trust sınırları dikkate alınmalıdır:
  1. *Ayrı Snapshot Yaklaşımı:* Defterin doğrulanmış bir commit anındaki kopyası verifier'a sunulur. Canlı WAL tahrifat riskini sıfırlar; ancak snapshot tazeliği (freshness) ve gecikmeli okuma (lag) gibi tutarlılık sınırları barındırır.
  2. *Doğrulama RPC Yaklaşımı:* Verifier defter dosyalarına doğrudan dokunmaz; `qit-ledger` veya izole bir sorgu servisine yerel IPC/RPC ile bağlanır. Dosya bütünlüğünü tam korur; ancak IPC uç noktası güvenilirliği (trust boundary), soket kimlik doğrulaması ve sorgu yetkilendirmesi gibi ek güven sınırları gerektirir.
- **Bağımsız Doğrulama İhtiyacı:** `OB-02` (üst dizin ve yedek yazma denemeleri), `OB-03` (WAL/SHM tahrifatı) ve `NS-18–23` (bozuk trigger, olmayan DB, rollback journal zorlaması, eksik şema) testlerinde yetkisiz hiçbir bayt değişikliği yapılamadığının ve salt-okunur okumaların sıfır yan etki ürettiğinin bağımsız teyidi.
- **Belirsizlik:** Canlı WAL checkpoint sırasında okuma/yazma kilit çakışmaları; snapshot oluşturma frekansı ile veri tazeliği arasındaki optimizasyon dengesi.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — Ayrım hayati önemdedir; verifier'ın canlı WAL/SHM yerine doğrulanmış snapshot veya güvenli RPC sınırları üzerinden sorgulama yapması gereklidir.

---

### 2.4 C-04: Denetçi, İşçi ve Cgroup Yönetimi (Supervisor, Worker & Cgroup Management)

- **Kanonik Gereksinim:** NORM-02 (§4, §10), NORM-03 (§8, §10), NORM-04 (§7.2, §10), NORM-05 (§7.3, §10), DEC-0023 §3.4, DEC-0024 §7, DEC-0026 §5. Cgroup v2 kontrol hiyerarşisinde tam izolasyon; toplu sinyal (`killpg`, `cgroup.kill`, negatif PID) yasağı; süreç soyunun doğrulanması; cgroup v2 alt ağaç delegasyonunun kesin sınırlandırılması; `(boot_id, mount_id, cgroup_ino, nonce)` dörtlüsü ile deterministik cgroup kimliği doğrulaması.
- **En Güçlü Karşı Argüman:** Cgroup v2 delegasyonu cgroup hiyerarşisinde alt dizin oluşturma yetkisi verse de, denetçi çöktüğünde veya yeniden başladığında cgroup içindeki süreçlerin alt süreçler (çocuk/torun) çatallayıp cgroup dışına kaçma riski veya cgroup denetleyicilerinin kaynak tüketimi manipülasyonu riski mevcuttur. Dahası, `cgroup.procs` dosyasının boş görünmesi süreçlerin tamamen öldüğünün mutlak kanıtı değildir (zombi süreçler, çekirdek bekleme durumları).
- **Tehdit ve Saldırı Yolu:** `qit-worker`, kendisine miras kalabilecek cgroup kontrol dosya tanıtıcıları (FD) üzerinden kendi kaynak sınırlarını kaldırabilir (`memory.max`, `cpu.max`); alt süreçler oluşturup denetçiden gizleyebilir; PID yeniden kullanımı (PID recycling) oluşturarak başka masum süreçlere sinyal gönderilmesine yol açabilir; denetçiyi yanıltmak için cgroup dizin yolunu manipüle edebilir (OB-07, OB-10, NS-05, NS-06, NS-07).
- **Artık Risk:** Linux çekirdeğinin cgroup v2 bildirim gecikmeleri; cgroup denetleyicisi ile süreç tablosu arasındaki mikro-saniyelik yarış durumları (TOCTOU).
- **Uygulama Önkoşulu ve Tasarım Koşulları:** Cgroup v2 birleşik hiyerarşisi (`/sys/fs/cgroup`); systemd tarafından `qit-supervisor` kullanıcısına yetkilendirilmiş izole bir delegasyon alt ağacı (`systemd-run --scope --unit` veya `Delegate=yes`); `qit-worker` süreçlerine cgroup denetim dosyalarının bind-mount edilmemesi; `pidfd_open` ve cgroup açık dizin tanıtıcısı (`dirfd`) kullanımının zorunlu kılınması.
- **Bağımsız Doğrulama ve Ampirik Kanıt İhtiyacı:** Cgroup gözlemi ve pidfd kullanımının başarısı tasarım iddiası olarak bırakılamaz; uygulama sonrası ampirik kanıt gerektirir. `OB-07` (cgroup delegasyon yetki aşımı girişimleri), `OB-10` (PID ve cgroup TOCTOU saldırıları) ve `NS-05–07` (PID/starttime sahteleme, cgroup kimlik bileşeni tahrifatı, fiziksel temizlik kanıtı tahrifatı) testlerinde hiçbir yetkisiz sinyal üretilmediğinin, cgroup sınırlarının aşılamadığının ve süreç üyelik gözleminin deterministik çalıştığının bağımsız teyidi zorunludur.
- **Belirsizlik:** `mount_id` değerinin çekirdek sürüm güncellemeleri veya namespace yeniden yüklemeleri sonrasında kararlılığı; çekirdeğin `pidfd` yeteneklerinin tam sürüm uyumluluğu.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — Hedefli sinyalleme ve cgroup denetim izolasyonu kesinlikle gereklidir; toplu sinyal yasağı (`cgroup.kill` yasağı) NORM-02 gereği tavizsiz sürdürülmelidir.

---

### 2.5 C-05: Süreçler Arası İletişim ve FD Disiplini (IPC & File Descriptor Discipline)

- **Kanonik Gereksinim:** NORM-01, NORM-06 (§6, §10), NORM-11, DEC-0023 §6, DEC-0024 §7. Servisler arası iletişimde en az ayrıcalık (least privilege) kuralı; dosya tanıtıcılarının sızmasının (FD inheritance) engellenmesi; `CLOEXEC` bayrağının tavizsiz uygulanması; IPC uç noktalarında salt `SO_PEERCRED` ile yetinilmeyip istek bağlamı ve yeniden oynatma (replay) korumasının bulunması.
- **En Güçlü Karşı Argüman:** Salt soket dosya izinleri ve `SO_PEERCRED` denetimi, yerel süreçlerin dosya tanıtıcılarını `SCM_RIGHTS` üzerinden birbirine devretmesini veya `fork`/`exec` sırasında miras kalan tanıtıcılar üzerinden yetki aşımı yapmasını engelleyemez. Bir denetçi süreci yazılabilir bir defter veya anahtar FD'sini açık unuttuğunda, worker bu FD'yi kullanarak tüm işletim sistemi izinlerini aşabilir.
- **Tehdit ve Saldırı Yolu:** `qit-worker` süreci; denetçiden miras kalan açık bir FD (`/proc/self/fd/N`) üzerinden deftere doğrudan yazabilir veya imzalayıcı soketine erişebilir; soket üzerinden daha önce kaydedilmiş geçerli bir IPC isteğini tekrar göndererek (`replay attack`) mükerrer yetkilendirme veya durum değişikliği tetikleyebilir (OB-04, OB-05, NS-03, NS-04).
- **Artık Risk:** Üçüncü taraf kütüphanelerin (örneğin C/C++ bağlayıcıları veya veritabanı sürücüleri) açtığı soket ve dosyalarda `O_CLOEXEC` bayrağını ihmal etmesi; standart girdi/çıktı tanıtıcılarının yönlendirilmesi sırasında oluşan sızıntılar.
- **Uygulama Önkoşulu:** Tanıtıcı kapatma (`close_range(3, ~0, 0)` vb.) körlemesine tüm spawn yollarına uygulanacak genel bir reçete değildir; yalnızca gerekli FD allowlist'i (standart I/O) koruyan, doğru spawn aşamasında (fork-exec arası veya posix_spawn dosya aksiyonlarında) çalışan ve sentetik testlerle kanıtlanan kontrollü yöntem olarak uygulanmalıdır. `CLOEXEC` bayrağı tek başına fork'ta FD sızıntısını önlemez (exec çağrılana kadar veya exec yapılmayan fork kollarında tanıtıcı açık kalır); bu nedenle spawn aşamasında tanıtıcı izolasyonu zorunludur. IPC uç noktalarında salt `SO_PEERCRED` ile yetinilmeyip, tek kullanımlık nonce, yeniden oynatma (replay) engeli ve işlem bazında yetkilendirme (authorization scope) kapsamı ayrı ayrı ve bağımsız olarak denetlenmelidir.
- **Bağımsız Doğrulama İhtiyacı:** `OB-05` (miras kalan FD tespiti ve kullanımı), `OB-04` (sahte peer ve IPC yeniden oynatma) testlerinde worker başlatıldığında `/proc/self/fd/` altında `0, 1, 2` dışında hiçbir ayrıcalıklı tanıtıcının bulunmadığının ve sahte/tekrar iletilerin anında `EPERM`/reddedilme ile karşılaştığının bağımsız teyidi.
- **Belirsizlik:** `close_range` sistem çağrısının farklı Linux çekirdek sürümlerinde geriye dönük uyumluluk sınırları; Python `subprocess` kütüphanesinin `pass_fds` parametresi dışındaki içsel tanıtıcı yönetimi.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — FD allowlist korumalı `close_range` ve spawn disiplini zorunludur; `CLOEXEC` tek başına yeterli kabul edilmemeli, IPC mesajlarında `SO_PEERCRED`'in yanı sıra nonce, replay ve authorization sınırları tavizsiz denetlenmelidir.

---

### 2.6 C-06: Yetki Yaşam Döngüsü ve Atomiklik (Lifecycle & Atomic Transitions)

- **Kanonik Gereksinim:** NORM-01 (§3, §10), NORM-03, NORM-04, NORM-05, NORM-11, DEC-0023 §3, DEC-0024 §7, DEC-0026 §6. Yetki talebi, durum geçişi (`PENDING → RUNNING`), başlatma niyeti (`MAY_HAVE_SPAWNED`) ve yetki tüketiminin tek bir atomik `BEGIN IMMEDIATE` veritabanı işleminde kilitlenmesi; niyet commit edilmeden asla worker çatallanmaması; çatallama sonrası kabulün (admission) ayrı bir işlem olarak pidfd ve cgroup doğrulamasına bağlanması.
- **En Güçlü Karşı Argüman:** İki evreli başlatma (two-phase intent and admission) modeli yarış durumlarını azaltır; ancak niyet commit edildikten hemen sonra ve süreç henüz çatallanmadan veya kabul yazımı tamamlanmadan önce ana makinede meydana gelebilecek ani bir çökme (crash/power loss), defteri `RUNNING` ve `MAY_HAVE_SPAWNED` durumunda askıda bırakır. Bu durumdaki bir sürecin gerçekten çalışıp çalışmadığını anlamak çekirdek yeniden başladığında belirsiz hale gelir.
- **Tehdit ve Saldırı Yolu:** Kötü niyetli aktör veya beklenmeyen sistem arızası; defter yazımı ile süreç çatallanması arasına hata enjekte ederek (`pre-spawn crash`), ya da süreç oluştuktan sonra kabul işlemi yazılırken sistemi durdurarak (`pre-admission crash`), defter ile fiziksel OS durumu arasında tutarsızlık yaratır; askıda kalan yetkileri yeniden kullanmaya veya yetkisiz temizlik tetiklemeye çalışır (NS-12, NS-13, NS-14, NS-15, NS-16, OB-08).
- **Artık Risk:** Çekirdek çökmesi durumunda SQLite WAL dosyasının `fsync` bütünlüğü; askıda kalan `MAY_HAVE_SPAWNED` kayıtlarının insan müdahalesi olmadan otomatik temizlenememesi nedeniyle oluşabilecek hizmet kesintisi (DoS).
- **Uygulama Önkoşulu ve Tasarım Koşulları:** `sqlite3` üzerinde `BEGIN IMMEDIATE` kullanımı; `wal_checkpoint(TRUNCATE)` ve senkron modun `PRAGMA synchronous = FULL` veya `EXTRA` olarak yapılandırılması hedefi; niyet commit edilmeden `os.posix_spawnp` veya `subprocess.Popen` çağrısına geçilmemesi kuralı.
- **Bağımsız Doğrulama ve Ampirik Kanıt İhtiyacı:** `BEGIN IMMEDIATE` ve `PRAGMA synchronous` ayarlarının fail-closed koruması salt tasarımsal varsayım olarak kabul edilemez; ampirik arıza enjeksiyonu kanıtı şarttır. `NS-12` (commit edilmemiş talep iptali), `NS-13` (commit sonrası pre-spawn çökmesi), `NS-14` (spawn sonrası pre-admission çökmesi), `NS-15` (kabul yazımı sırasında çökme) ve `NS-16` (çekirdek üyelik eksikliği) senaryolarında defterin hiçbir zaman tutarsız veya yarım kabul durumuna düşmediğinin, yetkisiz spawn oluşmadığının ve durumun `BLOCKED_UNADMITTED_CRASH` olarak kilitlendiğinin bağımsız teyidi zorunludur.
- **Belirsizlik:** Yüksek işlem hacminde `BEGIN IMMEDIATE` kilitlenme süreleri (busy timeout); çökme sonrası kurtarma işlemlerinde operatör karar protokolünün operasyonel süresi.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — Yaşam döngüsünün iki evreli olması ve fail-closed kilitlenme mantığı NORM standartlarının temel omurgasıdır; ödün verilemez.

---

### 2.7 C-07: Temizlik Kanıtı, Tüketim ve İptal (Cleanup Proof, Consumption & Recovery)

- **Kanonik Gereksinim:** NORM-02, NORM-06, NORM-07 (§6.3, §10), NORM-08 (§10), NORM-09, NORM-10 (§9–10), NORM-12 (§6, §10), DEC-0023 §§1, 5–7, DEC-0024 §§4, 8, 10, 13, DEC-0026 §6. Süreç temizliğinin bağımsız fiziksel kanıtlarla belgelenmesi (`reaped`, `populated=0`, boş `cgroup.procs`, `rmdir`/`ENOENT`); tek kullanımlık kanıtın (`proof_id`, `proof_nonce`) deftere işlenmesi, tüketilmesi ve terminal durum geçişinin (`COMPLETED`, `FAILED`, `CRASH_ABORTED` vb.) tek bir atomik işlemle yapılması; `max_retries=0`; NORM-06/07/12 açıkken otomatik in-band recovery yapılmasının kesinlikle yasaklanması.
- **En Güçlü Karşı Argüman:** Sürecin sonlandırılması ve cgroup'un silinmesi sonrasında temizlik kanıtını imzalayan denetçi ile deftere yazan aktör arasındaki senkronizasyon koparsa; süreç fiziksel olarak sonlanmış olsa bile defter durumu güncellenemez ve sistem süresiz kilitli kalır. Ayrıca `CRASH_ABORTED` durumuna geçişin otomatik yapılamaması, üretim operasyonlarında her beklenmeyen çökmede insan müdahalesi gerektireceğinden operasyonel sürdürülebilirliği zorlar.
- **Tehdit ve Saldırı Yolu:** `qit-worker` veya harici bir süreç; temizlik kanıtı parametrelerini (`reaped`, zaman damgaları, sayaçlar) tahrif ederek sahte bir temizlik kanıtı sunabilir; aynı kanıtı ikinci kez sunarak mükerrer tüketim deneyebilir (`replay`); veya çökme mühürlemesini (`CRASH_ABORTED`) manipüle ederek başarısız bir işlemi başarılı gibi göstermeye çalışabilir (NS-04, NS-07, NS-11, NS-17, NS-24, OB-08).
- **Artık Risk:** Temizlik kanıtı üretildikten sonra defter yazıcısının çökmesi durumunda kanıtın yetim kalması; donanımsal saat kaymalarının zaman damgası denetimlerini yanıltması.
- **Uygulama Önkoşulu:** Temizlik kanıtı şemasında kriptografik hash zinciri; `proof_consumed` tablosunda `proof_id` ve `proof_nonce` için `UNIQUE` indeks kısıtları; terminal durumların güncellenmesini engelleyen SQLite tetikleyicileri (`BEFORE UPDATE` trigger); `qit-supervisor` bileşenine hedefli `pidfd_send_signal` yetkisi.
- **Bağımsız Doğrulama İhtiyacı:** `NS-04` (mükerrer proof reddi), `NS-07` (sahte fiziksel temizlik verisi reddi), `NS-17` (atomik recovery çökme enjeksiyonu) ve `NS-24` (terminal durumların değiştirilemezliği) testlerinde defter bütünlüğünün bozulmadığının, sahte kanıtların reddedildiğinin ve durumun asla geriye alınamadığının bağımsız teyidi.
- **Belirsizlik:** `rmdir` ile cgroup dizini silinirken çekirdeğin asenkron gecikmeleri nedeniyle `EBUSY` dönmesi durumunda uygulanacak bekleme/yeniden deneme zaman aşımı eşikleri.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — Otomatik mühürleme yasağı ve atomik kanıt tüketimi korunmalıdır. Operasyonel darboğazı önlemek için operatör onay araçları hazırlanmalıdır.

---

### 2.8 C-08: Yeniden Başlatma, İptal, Yedek ve Geçiş (Restart, Revocation, Backup & Migration)

- **Kanonik Gereksinim:** NORM-04, NORM-05, NORM-06, NORM-10, NORM-12, DEC-0023, DEC-0024, DEC-0026. Sistem yeniden başladığında (reboot/service restart) eski süreç kimliklerinin ve askıda kalmış PID'lerin kesinlikle geçersiz sayılması; eksik kabul durumlarında `BLOCKED_UNADMITTED_CRASH`, eksik temizlik kanıtlarında `BLOCKED_UNVERIFIED_CLEANUP` durumunun muhafaza edilmesi ve durumun `RUNNING` olarak korunması; iptal (revocation) sinyali alındığında yeni yetki taleplerinin derhal durdurulması; yedekleme, geri yükleme ve veritabanı şema geçişlerinin (migration) ayrı yetkilendirme kapılarına (`A5`) tabi tutulması.
- **En Güçlü Karşı Argüman:** Yeniden başlatma sonrasında askıda kalan tüm durumların `BLOCKED_*` olarak kilitlenmesi ve otomatik kurtarma mekanizmasının bulunmaması; gerçek saha koşullarında elektrik kesintisi veya işletim sistemi güncellemesi sonrasında tüm iş akışının durmasına ve operatör üzerinde aşırı yük oluşmasına neden olabilir. Ayrıca şema geçişlerinin tamamen yasaklanması hata düzeltmelerini imkansız kılabilir.
- **Tehdit ve Saldırı Yolu:** Saldırgan; sunucuyu zorla yeniden başlatarak (reboot) eski PID numaralarını devralmaya (`PID reuse attack`), askıda kalmış yetkilendirme belirteçlerini yeniden canlandırmaya, yedek dosyasını tahrif ederek defteri eski bir duruma geri döndürmeye (`replay / rollback attack`), veya şema geçişi sırasında yetki tablolarını tahrif etmeye çalışabilir (OB-08, OB-02, NS-10, NS-23).
- **Artık Risk:** Yedekleme dosyalarının saklandığı ikincil depolama birimlerinin güvenliğinin ana makineden bağımsız yönetilmesi; insan operatörün `BLOCKED_*` durumunu çözerken yapabileceği hatalı manuel müdahaleler.
- **Uygulama Önkoşulu:** Sistem açılışında çekirdek `boot_id` kontrolü; defterde saklanan `boot_id` ile mevcut çekirdek kimliği uyuşmuyorsa tüm aktif `pidfd` referanslarının derhal geçersiz kılınması; yedekleme ve geri yükleme işlemlerinin yalnızca `qit-ledger` dışındaki yalıtılmış bir yedekleme servisi tarafından imzalı hash doğrulamasıyla yapılması.
- **Bağımsız Doğrulama İhtiyacı:** `OB-08` (reboot sonrası durum tutarlılığı), `NS-10` (iptal edilen yetkilerin anında reddi) ve `NS-23` (eski veya yetkisiz şema geçişi girişimlerinin reddi) senaryolarında sistemin hiçbir zaman eski PID'leri canlandırmadığının ve yetkisiz şema manipülasyonlarına izin vermediğinin bağımsız teyidi.
- **Belirsizlik:** Çekirdek `boot_id` parametresinin konteynerize edilmiş ortamlarda (Docker, LXC) ana makine yeniden başlamadıkça sabit kalması riski; kalıcı migration şemasının geriye dönük uyumluluk sınırları.
- **Öneri Statüsü:** **ACCEPT (Şartlı)** — Fail-closed yeniden başlatma felsefesi M3'ün bütünlüğü için zorunludur. `A5` kapısı açılana kadar kalıcı migration kesinlikle `NOT_AUTHORIZED` kalmalıdır.

---

## 3. Özet Karar ve Risk Matrisi

| Karar ID | Konu | Temel Korumalar | En Kritik Saldırı Vektörü | Bağımsız Ölçüm Vurgusu | Öneri Statüsü |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **C-01** | Yetki Alanı | 5 ayrı UID/GID; ortak grup yok; `NoNewPrivs` | Ortak parent-dir veya yetersiz ACL ile dosya tahrifatı | Gerçek/etkin UID/GID, mount ve capability denetimi (OB-01/09) | **ACCEPT (Şartlı)** |
| **C-02** | İmzalayıcı & Key | Yalnızca `qit-auth` özel anahtara erişir; Ed25519; JCS | İmzalayıcı soketinin imza oraklı olarak istismarı | Özel anahtar sızıntı reddi, geçersiz imza/süre reddi (OB-04/06, NS-08–10) | **ACCEPT (Şartlı)** |
| **C-03** | Ledger & Verifier | Tekil yazıcı; snapshot/RPC sınırları; `DB*` bütünlüğü | WAL/SHM tahrifatı; parent dizinde dosya değiştirme | Salt-okunur yan etkisizlik; bozuk şema/trigger reddi (OB-02/03, NS-18–23) | **ACCEPT (Şartlı)** |
| **C-04** | Supervisor & Cgroup | Dar delegasyon; açık dirfd; boot/mount/inode/nonce | Cgroup denetim FD sızıntısı; PID reuse; TOCTOU | Toplu sinyal yokluğu; hedefli pidfd; üyelik gözlemi (OB-07/10, NS-05–07) | **ACCEPT (Şartlı)** |
| **C-05** | IPC & FD | Allowlist `close_range`; `CLOEXEC`; nonce/replay/auth | Miras kalan yazılabilir FD üzerinden yetki aşımı | Worker FD envanteri (`/proc/self/fd/`); replay engeli (OB-04/05) | **ACCEPT (Şartlı)** |
| **C-06** | Yaşam Döngüsü | İki evreli başlatma (`BEGIN IMMEDIATE`); atomik intent | Pre-spawn ve pre-admission çökme enjeksiyonları | Defter ve OS tutarlılığı; `BLOCKED_UNADMITTED_CRASH` (NS-12–16, OB-08) | **ACCEPT (Şartlı)** |
| **C-07** | Temizlik Kanıtı | Fiziksel teyit; tekil tüketim; tekil terminal commit | Sahte temizlik verisi; mükerrer proof; otomatik mühürleme | Fiziksel kanıt zorunluluğu; terminal değişmezliği (NS-04/07/17/24) | **ACCEPT (Şartlı)** |
| **C-08** | Restart & İptal | Eski PID geçersizliği; boot_id denetimi; fail-closed | Reboot sonrası PID sahiplenme; eski şema tahrifatı | Reboot sonrası durum koruma; izinsiz migration reddi (OB-08, NS-10/23) | **ACCEPT (Şartlı)** |

---

## 4. Sonuç ve Güvenlik Değerlendirmesi

C-01 ile C-08 arasında tanımlanan mimari paket, M3/WP7 güvenlik hedefleri ve Security Addendum normları doğrultusunda **tercih edilen doğrulanmamış aday** olarak değerlendirilmiştir (NORM-06 halen OPEN, OS testleri NOT_RUN durumundadır). Önerilen mimari yaklaşım, yalnızca yazılımsal izin denetimlerine değil, işletim sistemi düzeyinde hesap ayrımına, cgroup v2 çekirdek denetimine, kriptografik kanıt zincirine ve atomik veritabanı kilitlerine dayanmaktadır.

Bununla birlikte, bu değerlendirmenin kendisi hiçbir şekilde bir OS güvenlik kanıtı veya doğrulama testi yerine geçmez. Uygulanmamış OS sınırlarının gerçek negatif testleri A4 kodlamasından önce PASS sayılamaz. Bu döngünün çözülmesi ve artık risklerin ampirik olarak kapatılabilmesi için:
1. Bu mimari raporun ve karar taslağının bağımsız bir güvenlik denetçisi ve insan operatör tarafından açık ve izlenebilir biçimde incelenmesi (`A1`),
2. Atılabilir, yalıtılmış sentetik test altyapısının, harness ve fixture hazırlığının tamamlanması (`A2`),
3. Tanımlanan negatif test senaryolarının önkoşul ve baseline kontrol koşularının yapılması (`A3` — uygulanmamış OS sınırları için durum `NOT_RUN / BLOCKED` sınıflanır),
4. Yetkilendirilmiş sentetik implementasyon ve sertleştirmenin kodlanması; ardından tüm `NS-01–25` ve `OB-01–10` negatif test bataryasının A4 regresyon koşusu olarak bağımsız denetçiler eşliğinde fiilen koşturulup ampirik PASS kanıtlarının toplanması (`A4`),
5. Üretim kurtarma ve kalıcı geçişin en son aşamada ayrı bir insan onayıyla değerlendirilmesi (`A5`) zorunludur.

Her aşama (A1–A5) için bağımsız insan onayı şartı kesin olarak korunur.

**Sonuç Önerisi:** C-01 — C-08 tasarım adayları tercih edilen doğrulanmamış aday olarak bağımsız denetçi incelemesine ve insan onayına **sunulabilir niteliktedir**; ancak hiçbir operasyonel izin veya gate kapanışı üretmez.
