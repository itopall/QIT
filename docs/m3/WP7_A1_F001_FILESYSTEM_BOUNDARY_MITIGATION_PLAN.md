# WP7 A1 — A1-F-001 Dosya Sistemi Sınırı ve Ebeveyn Dizin Bütünlüğü Mimari Mitigasyon Planı

**Belge Kimliği:** `docs/m3/WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`
**Statü:** `PENDING` Mimari Mitigasyon ve Çözüm Tasarımı — Yalnızca Dokümantasyon
**Hedef Güvenlik Açığı:** `A1-F-001` (CRITICAL / REWORK) — Ebeveyn Dizin ve Paylaşımlı Mount Manipülasyonu
**İlgili Kararlar ve Normlar:** C-01, C-03, C-05; NORM-06, NORM-09, NORM-11; OB-01, OB-02, OB-09; NS-25
**İkincil Bağımlılık:** `A1-F-013` (CRITICAL / NEEDS_EVIDENCE — A1 Tasarımı: Koşullu Ertelenen Doğrulama; Nihai M3/NORM-06: BLOCKED)
**Otorite ve Kapsam:** Bu belge, QIT M3/WP7 A1 Karar Kapısı (`WP7_A1_DECISION_RECORD_DRAFT.md`), Karşıt Güvenlik İncelemesi (`WP7_A1_ADVERSARIAL_REVIEW.md` §2.1 C-01) ve Güvenlik Bulguları Kayıt Kütüğü (`WP7_A1_FINDINGS_REGISTER.md`) kapsamında tespit edilen A1-F-001 kritik mimari açığı için hazırlanmış resmi, denetlenebilir, yalnızca dokümantasyon niteliğinde mimari mitigasyon planıdır.

---

> [!CAUTION]
> **Önemli Güvenlik Sınırı ve Yetki Bildirimi:**
> 1. Bu belge **A1 veya A2 kararlarının resmi kabulü (ACCEPT) veya yetkilendirilmesi (AUTHORIZED) DEĞİLDİR**.
> 2. Bu belge; işletim sistemi yapılandırması (OS configuration), systemd servis birimleri, kullanıcı/grup (UID/GID), POSIX ACL, dosya sistemi bağlama noktaları (mounts) veya çekirdek ad alanları (namespaces) üzerinde **hiçbir doğrudan değişiklik yapmaz ve yapılmasına izin vermez**.
> 3. Kodlama, yazılım yaması, veri tabanı şema geçişi (migration), üretim kurtarma (production recovery) veya test yürütme yetkisi **KESİNLİKLE YOKTUR**.
> 4. `A1-F-001` bulgusu kapatılamaz (`CLOSED` yapılamaz) ve önem derecesi (`CRITICAL`) düşürülemez; durumu `OPEN` olarak kalır.
> 5. `A1-F-013` ilkesi uyarınca, A1 kapısı mimari bir değerlendirme kapısıdır; OB ve NS testlerinin ampirik işletim sistemi kanıtları A2/A4 yetkili sentetik ortamına ertelenmiştir ve şu anda **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler koşturulmadan ampirik olarak PASS sayılamaz ve nihai M3 / NORM-06 kapanışı **BLOCKED** kalmaya devam eder.
> 6. Hassas `DEC-0025` yerel girdisi ve gerçek yetkilendirme dosyaları `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş ve loglanmamıştır.

---

## 1. A1-F-001 Tehdit Modeli ve Kötüye Kullanım Analizi

### 1.1 Temel Tehdit Modeli ve Güvenilmez Aktör Tanımı
QIT M3/WP7 mimarisinde güvenilmeyen veya potansiyel olarak kötü niyetli Python çözücü kodlarını çalıştıran birincil aktör **`qit-worker`** sürecidir. Worker süreci, doğrulanmamış üçüncü taraf algoritmaları, harici veri modellerini ve kullanıcı girdilerini çalıştırabilir.

Buna karşılık sistemde ayrıcalıklı ve hassas görevleri yürüten dört bağımsız servis hesabı tanımlanmıştır:
1. `qit-auth`: Ed25519 özel imzalama anahtarını (`0400`) saklayan ve Unix alan soketi üzerinden yetkilendirme imzalayan servis.
2. `qit-ledger`: SQLite WAL defterini (`benchmark_ledger.sqlite3`) yöneten, `BEGIN IMMEDIATE` iki evreli transaction yürüten ve temizlik kanıtlarını atomik tüketen defter servisi.
3. `qit-supervisor`: Worker yaşam döngüsünü, cgroup v2 sınırlarını ve süreç sonlandırma/temizlik adımlarını yöneten denetçi servisi.
4. `qit-verifier`: Defter kayıtlarını salt-okunur doğrulayan, yan etkisiz bağımsız denetçi servisi.

### 1.2 Salt Dosya İzinlerinin (`0600` / `0400`) Yetersizliği ve Yanılsaması
Geleneksel UNIX dosya güvenliği modelinde bir dosyanın `0600` (yalnızca sahibi okur/yazar) veya `0400` (yalnızca sahibi okur) iznine sahip olması, dosya içeriğinin doğrudan başka bir UID tarafından okunmasını veya üzerine yazılmasını engeller. Ancak bu koruma **yalnızca dosya içeriği (file data) için geçerlidir; dizin girdisi (directory entry / metadata) için geçerli DEĞİLDİR**.

Linux dosya sistemi semantiğinde:
- Bir dosyayı silmek (`unlink`), adını değiştirmek (`rename`) veya başka bir dosya ile yer değiştirmek (`atomic swap / renameat2`) için **hedef dosyanın iznine değil, dosyanın bulunduğu ebeveyn dizinin (parent directory) yazma (`w`) ve çalıştırma (`x`) izinlerine bakılır**.
- Eğer `/var/lib/qit` veya `/tmp` gibi üst dizinler geniş izinlere (`0777`, `0775`) sahipse ya da worker sürecinin üyesi olduğu bir tamamlayıcı gruba (supplementary group) yazma izni verilmişse; worker süreci `0600` iznindeki `benchmark_ledger.sqlite3` dosyasını doğrudan açamasa dahi şu saldırıları gerçekleştirebilir:
  $$\texttt{rename("/var/lib/qit/ledger/benchmark\_ledger.sqlite3", "/var/lib/qit/ledger/corrupted.bak")}$$
  $$\texttt{open("/var/lib/qit/ledger/benchmark\_ledger.sqlite3", O\_CREAT | O\_WRONLY, 0666)}$$
Bu işlem sonucunda meşru defter dosyası devreden çıkarılır ve yerine worker'ın kontrolünde boş veya tahrif edilmiş yeni bir SQLite dosyası (yeni bir inode) yerleştirilir.

### 1.3 Detaylı Saldırı Vektörleri Matrisi

| Vektör ID | Vektör Adı | Mekanizma ve İstismar Senaryosu | Etkilenen Varlıklar | Önleyici Güven Sınırı |
| :--- | :--- | :--- | :--- | :--- |
| **ATK-01** | **Ebeveyn Dizin Manipülasyonu (Parent-Dir Replacement)** | Worker, yazılabilir üst dizindeki `rename` veya `unlink` çağrılarıyla hassas dosyayı yerinden kaldırıp yerine sahte dosya koyar (inode ikamesi). | `benchmark_ledger.sqlite3`, `signer_ed25519.key` | Kök dizine kadar tüm üst dizinlerin `0700` veya `root:root 0755` olması; paylaşımlı ebeveyn olmaması. |
| **ATK-02** | **POSIX Varsayılan ACL Mirası (Default ACL Inheritance)** | Üst dizinde tanımlı default ACL (`setfacl -d -m g::rwx`), yeni oluşturulan tüm defter veya anahtar dosyalarına otomatik olarak worker grubuna açık erişim ekler. | SQLite WAL/SHM, geçici anahtar dosyaları | Dosya sistemi genelinde ACL mirasının iptali; `umask` ve mount seçeneklerinde ACL bayraklarının kısıtlanması. |
| **ATK-03** | **Tamamlayıcı Grup (Supplementary Groups) Kaçağı** | Worker'a hataen `root`, `wheel`, `docker` veya diğer servislerin birincil GID'si ek grup olarak tanımlanır. Grup okuma/yazma izinleri delinir. | Tüm QIT varlıkları, Unix soketleri | `systemd.exec` yapılandırmasında `SupplementaryGroups=` tanımının boşaltılması; NSS grup doğrulaması. |
| **ATK-04** | **Gevşek Umask Yarış Durumu (Loose Umask TOCTOU)** | Servisler dosya açarken `0022` veya `0000` umask ile çalışır; `open()` anında dosya izinleri ayarlanana kadar geçen sürede dünya tarafından okunur/yazılır kalır. | `signer_ed25519.key`, SQLite `-shm` dosyaları | `umask 0077` zorunluluğu; `O_CREAT | O_EXCL` ile atomik mod bayrağı (`0600` / `0400`) zorlaması. |
| **ATK-05** | **Sembolik Bağ ve Hedef İşgali (Symlink/Hardlink Squatting)** | Paylaşımlı dizinlerde worker, servisin oluşturacağı hedef dosya yolunda sembolik bağ (`symlink`) veya hardlink oluşturarak servisi başka bir dosyayı ezmeye zorlar. | `/tmp/qit-*`, `/dev/shm/*` | Linux çekirdeği `fs.protected_symlinks=1`, `fs.protected_hardlinks=1`; `O_NOFOLLOW` kullanımı; private `/tmp`. |
| **ATK-06** | **Paylaşımlı Bellek Tahrifatı (`/dev/shm`, SQLite `-shm`)** | Worker ve verifier aynı `/dev/shm` veya SQLite WAL paylaşımlı belleğini okurken mmap üzerinden indeksleri bozar veya okuma kilitlerini kilitler (`SQLITE_BUSY`). | `benchmark_ledger.sqlite3-shm`, IPC ring-buffers | Ayrık snapshot/IPC; `PrivateTmp=yes`'in `/dev/shm`'i izole etmediği gerçeğiyle worker için izole IPC namespace (`CLONE_NEWIPC`), bağımsız per-process tmpfs mount (`TemporaryFileSystem=/dev/shm:ro` veya izole per-instance tmpfs), mmap/FD kısıtlaması. |
| **ATK-07** | **Unix Alan Soket İkamesi (Socket Squatting / Hijacking)** | `/run/qit/auth.sock` veya `/run/qit/ledger.sock` dosyalarının bulunduğu dizin izinleri zayıfsa, worker soketi silip kendi sahte dinleyicisini bağlar. | `auth.sock`, `ledger.sock` | Dizin izninin strictly `0700` veya `0750` servis sahibine ait olması; `SO_PEERCRED` ile iki yönlü kimlik teyidi. |
| **ATK-08** | **Paylaşımlı Mount Yayılımı (Shared/Bind Mount Propagation)** | Ana makinedeki bir mount noktası worker namespace'ine paylaşımlı (`MS_SHARED`) olarak aktarılır; worker içinde yapılan mount manipülasyonu ana makineyi etkiler. | Ana makine dosya sistemi hiyerarşisi | Mount namespace oluşturulurken `MS_SLAVE` veya `MS_PRIVATE` yayılım bayraklarının zorunlu kılınması. |
| **ATK-09** | **Yedekten Geri Yükleme ve Dizin Geçişi (Backup Traversal)** | Worker, `/var/backup/qit/` dizinine erişerek eski defter snapshot'larını okur veya geri yükleme betiklerini manipüle eder. | Defter yedekleri, snapshot manifestleri | Yedek dizinlerinin `root:root 0700` izninde tutulması; worker UID'sine kesin erişim yasağı. |

---

## 2. Kapsamlı Varlık, Sahiplik ve Güven Sınırı Matrisi

Aşağıdaki matris, sistemdeki tüm dosya sistemi varlıklarının sahiplik, erişim, ebeveyn güven zinciri ve hata durumundaki fail-closed davranışını tanımlar.

```
+----------------------------------------------------------------------------------------------------+
|                                    KÖK GÜVEN ZİNCİRİ (ROOT-OF-TRUST)                               |
|  / (root:root 0755) --> /var (root:root 0755) --> /var/lib (root:root 0755) --> /var/lib/qit      |
+----------------------------------------------------------------------------------------------------+
                                      |
         +----------------------------+----------------------------+
         |                                                         |
         v                                                         v
/var/lib/qit/ledger/ (0700)                               /var/lib/qit/auth/ (0700)
Sahip: qit-ledger:qit-ledger                             Sahip: qit-auth:qit-auth
Dosyalar: benchmark_ledger.sqlite3 (0600)                 Dosyalar: signer_ed25519.key (0400)
         benchmark_ledger.sqlite3-wal (0600)                        (Bellek içi mlock, MADV_DONTDUMP)
         benchmark_ledger.sqlite3-shm (0600)
[Worker Erişimi: KESİNLİKLE YASAK (EACCES)]               [Worker Erişimi: KESİNLİKLE YASAK (EACCES)]
```

### 2.1 Detaylı Varlık ve İzin Matrisi

| Varlık / Dosya Yolu | Kanonik Sahip (UID:GID) | İzin (Mode) | İzin Verilen Aktörler | Ebeveyn Dizin Güven Sınırı | Fail-Closed / Hata Davranışı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/var/lib/qit` | `root:root` | `0755` | Tüm servisler (yalnızca traversal `+x`) | Kök dizine (`/`) kadar tüm ebeveynler `root:root` olmalıdır. Yazma izni kesinlikle verilemez. | Üst dizinde yazma tespit edilirse servis başlatılmaz (`StartupFailure`). |
| `/var/lib/qit/ledger` | `qit-ledger:qit-ledger` | `0700` | Yalnızca `qit-ledger` | Ebeveyn `/var/lib/qit` salt-okunurdur; bu dizinde yalnızca defter servisi işlem yapabilir. | Dizin izni `0700` değilse defter `InsecureDirectoryError` fırlatır ve açılmaz. |
| `.../benchmark_ledger.sqlite3` | `qit-ledger:qit-ledger` | `0600` | `qit-ledger` (RW) | Bulunduğu dizin `0700` olduğu için worker tarafından `rename` veya `unlink` edilemez. | Yetkisiz açılış denemesinde çekirdek `EACCES` döner; defter işlemi durur. |
| `.../benchmark_ledger.sqlite3-wal` | `qit-ledger:qit-ledger` | `0600` | `qit-ledger` (RW) | Ebeveyn dizin izolasyonu; harici süreçlerin doğrudan WAL yazımı engellenir. | WAL tahrif edilirse SQLite açılışta `SQLITE_CORRUPT` verir ve `BLOCKED_*` kalır. |
| `.../benchmark_ledger.sqlite3-shm` | `qit-ledger:qit-ledger` | `0600` | `qit-ledger` (RW) | Paylaşımlı bellek dosyası yalnızca `qit-ledger` tarafından haritalanır (`mmap`). | Salt-okunur doğrulayıcı doğrudan erişmez; tahrifatta `SQLITE_IOERR` üretilir. |
| `/var/lib/qit/auth` | `qit-auth:qit-auth` | `0700` | Yalnızca `qit-auth` | Ebeveyn `/var/lib/qit` salt-okunurdur; dizine başka hiçbir UID erişemez. | Dizin izinleri gevşetilirse imzalayıcı açılmaz; `InsecureKeyStorageError`. |
| `.../signer_ed25519.key` | `qit-auth:qit-auth` | `0400` | `qit-auth` (RO) | Ebeveyn `0700`; dosya `0400`. Dosya sistemi seviyesinde yazma ve ikame girişimleri DAC ve ebeveyn izolasyonu ile engellenir (çekirdek bütünlüğü önkoşuluna bağlıdır). | Dosya izinleri `0400` değilse imzalayıcı anahtarı yüklemeyi reddeder. |
| `/run/qit` | `root:root` | `0755` | Tüm servisler (traversal `+x`) | `/run` tmpfs tabanlıdır. Geniş ortak yazma izni verilmez; alt dizinlere geçiş `+x` ile sağlanır. | Dizin izinleri veya mülkiyeti bozulursa servisler soket açılışını iptal eder. |
| `/run/qit/auth` | `qit-auth:qit-supervisor` | `0750` | `qit-auth` (RWX), `qit-supervisor` (traversal `+x`) | Systemd `RuntimeDirectory=qit/auth` ile güvenli oluşturulur. Diğer kullanıcılar (`others`) erişemez (`---`). | Dizin izinleri `0750` haricindeyse `InsecureDirectoryError` ile fail-closed. |
| `/run/qit/auth/auth.sock` | `qit-auth:qit-supervisor`| `0660` | `qit-auth` (Dinleyici), `qit-supervisor` (İstemci) | Servis-başına izole dizin (`0750`). Worker UID'si bu yola erişemez (`InaccessiblePaths=/run/qit`). | `connect()` anında `EACCES`; soket üzerinde `SO_PEERCRED` denetimi yapılır. |
| `/run/qit/ledger` | `qit-ledger:qit-supervisor` | `0750` | `qit-ledger` (RWX), `qit-supervisor` (traversal `+x`) | Systemd `RuntimeDirectory=qit/ledger` ile oluşturulur; verifier ve worker bu dizine giremez (`---`). | Dizin izinleri `0750` haricindeyse servis ayağa kalkmaz. |
| `/run/qit/ledger/ledger.sock` | `qit-ledger:qit-supervisor`| `0660` | `qit-ledger` (Dinleyici), `qit-supervisor` (İstemci) | Ebeveyn `/run/qit/ledger` (`0750`). Yalnızca supervisor bağlanabilir; worker ve verifier erişemez. | Yetkisiz bağlantı denemeleri reddedilir; `SO_PEERCRED` ile teyit edilir (NS-25). |
| `/run/qit/verifier` | `qit-ledger:qit-verifier` | `0750` | `qit-ledger` (RWX), `qit-verifier` (traversal `+x`) | Systemd `RuntimeDirectory=qit/verifier` ile oluşturulur; verifier `r-x` traversal hakkına sahiptir. Worker erişemez (`---`). | Dizin izinleri `0750` haricindeyse verifier soket açılışı engellenir. |
| `/run/qit/verifier/verifier.sock` | `qit-ledger:qit-verifier`| `0660` | `qit-ledger` (Dinleyici), `qit-verifier` (İstemci) | Ebeveyn `/run/qit/verifier` (`0750`) üzerinden tutarlı traversal; tamamlayıcı grup gerektirmez. | Salt-okunur doğrulama; mutasyon denemeleri `MUTATION_NOT_PERMITTED` ile fail-closed reddedilir. |
| `/var/backup/qit` | `root:root` | `0700` | Yalnızca `root` (Yedekleme ajanı) | Yedekleme dizini tüm servis kullanıcılarına ve worker'a kapalıdır. | Servisler yedek dizinine doğrudan erişemez; yetkisiz erişim `EPERM`. |
| Ebeveyn Worker Alanı (`/var/tmp/qit/worker`) | `qit-supervisor:qit-supervisor` | `0750` | `qit-supervisor` (RWX), `qit-worker` (traversal `+x`) | Ortak yazma izni verilmez; supervisor ebeveyn mülkiyeti üzerinden vaka dizinini yönetir. | İzin bozulmasında supervisor vaka açılışını durdurur. |
| Vaka Çalışma Alanı (`.../worker/<case_id>`) | `qit-worker:qit-supervisor` | `0750` | `qit-worker` (RWX), `qit-supervisor` (Temizlik/Traversal) | İzole mount/tmpfs veya ebeveyn mülkiyeti (`unlinkat`/`rmdir`). Geniş `0777` yazma izni kesinlikle verilmez. | Worker yalnızca bu dizine yazabilir; sınır dışına yazma denemesi `EACCES`. |

---

## 3. Tercih Edilen (Doğrulanmamış) Mimari Tasarım ve Kontroller

> [!NOTE]
> Aşağıdaki mimari tasarım, A1 karar kapısı için önerilen **tercih edilen aday tasarımdır**. Bu tasarım kağıt üzerindedir; ampirik olarak test edilmemiştir ve A2/A4 yetkili sentetik doğrulama süreci tamamlanana kadar **doğrulanmamış bir hipotez** niteliğindedir.

### 3.1 Beş Katmanlı Derinlemesine Savunma (Defense-in-Depth) Mimarisi

```
+----------------------------------------------------------------------------------------+
|                                    KATMAN 1: POSIX HESAP AYRIMI                        |
|  5 Ayrı UID/GID (auth, ledger, supervisor, verifier, worker). Tamamlayıcı grup YOK.    |
+----------------------------------------------------------------------------------------+
                                           |
                                           v
+----------------------------------------------------------------------------------------+
|                           KATMAN 2: GÜVENİLİR EBEVEYN DİZİN ZİNCİRİ                    |
|  Kök dizinden varlığa kadar tüm üst dizinler root:root 0755 veya servis 0700.          |
+----------------------------------------------------------------------------------------+
                                           |
                                           v
+----------------------------------------------------------------------------------------+
|                         KATMAN 3: SYSTEMD SERVİS GÜÇLENDİRMESİ                         |
|  ProtectSystem=strict, PrivateTmp=yes, NoNewPrivileges=true, CapabilityBoundingSet=   |
+----------------------------------------------------------------------------------------+
                                           |
                                           v
+----------------------------------------------------------------------------------------+
|                      KATMAN 4: ÇEKİRDEK MOUNT VE AD ALANI İZOLASYONU                   |
|  Worker için izole Mount Namespace (CLONE_NEWNS); /var/lib/qit tamamen unmapped.       |
+----------------------------------------------------------------------------------------+
                                           |
                                           v
+----------------------------------------------------------------------------------------+
|                         KATMAN 5: ATOMİK DOSYA SİSTEMİ ÇAĞRILARI                       |
|  openat2(RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS), umask 0077, fs.protected_* kilitleri. |
+----------------------------------------------------------------------------------------+
```

### 3.2 Güvenilir Ebeveyn Dizin Zinciri (Trusted Parent-Chain Invariant)
Bir dosyanın güvenliği, bağlı olduğu dizin yolunun tüm bileşenlerinin güvenliğine bağlıdır:
1. **İnvaryant:** `/` $\rightarrow$ `/var` $\rightarrow$ `/var/lib` $\rightarrow$ `/var/lib/qit` $\rightarrow$ `/var/lib/qit/ledger` yolu üzerindeki hiçbir dizinde `root` veya ilgili servis UID'si haricinde hiçbir kullanıcıya yazma (`w`) izni verilemez.
2. **Sembolik Bağ Yasağı:** Güvenilir yol üzerinde yer alan hiçbir dizin bileşeni sembolik bağ (`symlink`) olamaz. Servisler dosyaları açarken `openat2` sistem çağrısının `RESOLVE_NO_SYMLINKS` bayrağını kullanmalıdır.
3. **Paylaşımlı Yazılabilir Üst Dizin Yokluğu ve Bellek İzolasyonu:** Worker süreci ile diğer servislerin ortak yazabildiği hiçbir üst dizin bulunamaz. `PrivateTmp=yes` direktifi yalnızca `/tmp` ve `/var/tmp` yollarını izole eder; `/dev/shm` tmpfs bağlama noktasını tek başına kapsamaz. Bu nedenle `/dev/shm` için host dosya sisteminden tamamen yalıtılmış, worker namespace'ine özel bağımsız tmpfs (`TemporaryFileSystem=/dev/shm:size=64M,mode=1777`), izole IPC namespace (`CLONE_NEWIPC`, `PrivateIPC=yes`) ve SQLite `-shm` dosyalarının worker'a tamamen kapatılması şart koşulur.
   - *Çözücü Uyumu ve Sentetik Kabul Kriteri:* Saf `:ro` bir `/dev/shm`, CP-SAT paralel arama işçilerinin veya OpenBLAS iş parçacıklarının paylaşımlı bellek tahsisinde `EROFS` / `EACCES` hatası almasına yol açabilir. Çözücünün shared-memory ihtiyacı duyduğu profillerde worker mount namespace'i içinde izole per-instance read-write tmpfs tahsis edilir; ana makinenin `/dev/shm` alanına kesinlikle erişilmez. Çözücü bellek tavanı ve rw uyumu A2/A4 sentetik testlerinde ampirik kabul kriteri (Acceptance Criteria) olarak doğrulanacaktır.
4. **Servis-Başına Runtime Dizini ve Tutarlı Ebeveyn Erişim Zinciri:** `/run/qit` altında geniş ortak yazma izni verilmez (`0777` veya ortak grup yazması yasaktır). Her servis için ebeveyn traversal (`+x`) hakları matematiksel olarak tutarlı ayrık dizinler tanımlanır:
   - Supervisor için: `/run/qit` (`root:root 0755`, traversal: tümü) $\rightarrow$ `/run/qit/ledger` (`qit-ledger:qit-supervisor 0750`, supervisor `r-x` traversal: OK) $\rightarrow$ `ledger.sock` (`0660 qit-ledger:qit-supervisor`, bağlantı: OK).
   - Verifier için: `/run/qit` (`root:root 0755`, traversal: tümü) $\rightarrow$ `/run/qit/verifier` (`qit-ledger:qit-verifier 0750`, verifier `r-x` traversal: OK) $\rightarrow$ `verifier.sock` (`0660 qit-ledger:qit-verifier`, bağlantı: OK). Tamamlayıcı grup gereksinimi tamamen ortadan kalkar; her iki servis de kendi ebeveyn dizininde tam `+x` yetkisine sahip olurken birbirlerinin veya worker'ın alanına erişemez.
5. **Worker IPC İhtiyacı ve `InaccessiblePaths=/run/qit` Uyumu:** QIT çözücü worker'ı müstakil bir hesaplama birimidir; Unix alan soketleri üzerinden doğrudan RPC yapma ihtiyacı veya yetkisi yoktur. Girdi iş yükünü standart dosya tanımlayıcıları (pipes/stdin) veya izole geçici vaka dizini üzerinden alır; çıktıyı yine ayrılmış tanıtıcılar üzerinden supervisor'a iletir. Bu doğrultuda worker için `InaccessiblePaths=/run/qit` direktifinin uygulanması, yetkisiz IPC girişimlerini fail-closed önlerken worker'ın normal işleyişini hiçbir şekilde engellemez.

### 3.3 Systemd Güçlendirme Şartnamesi (Normatif Tasarım)
Tüm servisler için önerilen temel systemd güçlendirme direktifleri:

```ini
# /etc/systemd/system/qit-worker@.service (Temsilî Mimari Tasarım Spesifikasyonu)
[Service]
User=qit-worker
Group=qit-worker
SupplementaryGroups=

# Dosya Sistemi ve Bellek Koruması (/tmp ve per-instance izole /dev/shm)
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
TemporaryFileSystem=/dev/shm:size=64M,mode=1777
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes

# Yetki Yükseltme Engeli (OB-09 ile ampirik sınanacaktır)
NoNewPrivileges=true
CapabilityBoundingSet=
AmbientCapabilities=

# Dizin Kısıtlamaları (Worker yalnızca kendi vaka dizinine erişir)
ReadOnlyPaths=/
ReadWritePaths=/var/tmp/qit/worker/%i
InaccessiblePaths=/var/lib/qit /var/backup/qit /run/qit

# IPC ve Ağ Kısıtlaması (IPC namespace ve soket erişim yasağı)
PrivateNetwork=yes
PrivateIPC=yes
RestrictAddressFamilies=AF_UNIX
UMask=0077
```

### 3.4 Çekirdek Düzeyinde Mount Namespace İzolasyonu
Yalnızca dosya izinlerine güvenilmemesi amacıyla, `qit-supervisor` worker sürecini başlatırken (`clone3` veya `unshare` aracılığıyla) bağımsız bir **Mount Namespace (`CLONE_NEWNS`)** oluşturur:
1. Worker namespace'inde kök dosya sistemi salt-okunur (`MS_RDONLY`) olarak bağlanır.
2. `/var/lib/qit` ve `/var/backup/qit` dizinleri worker namespace'i içinde tamamen erişilmez kılınır (`mount --make-rprivate`, `mount -t tmpfs none /var/lib/qit` veya `InaccessiblePaths`). Worker `/proc/self/mountinfo` içinde dahi defter ve anahtar yollarını göremez.
3. Worker'a yalnızca geçici iş dizini (`/var/tmp/qit/worker/<case_id>`) yazılabilir (`MS_NOSUID | MS_NODEV | MS_NOEXEC`) olarak bağlanır.

### 3.5 Kontrollerin Kapsamı ve Açık Sınırlamaları (Scope & Limitations)
Bu mimari mitigasyon planı aşağıdaki sınırların dışındaki tehditleri **kapsamaz**:
- **Host Root / Sistem Yöneticisi:** Ana makinede `root` yetkisine sahip bir saldırganın veya operatörün yapacağı bilinçli müdahaleler kapsam dışıdır.
- **Linux Çekirdek Sıfır-Gün (0-day) Açıkları:** Çekirdeğin dosya sistemi sürücülerindeki (ext4, tmpfs) veya ad alanı alt sistemindeki bilinmeyen bellek taşması zafiyetleri kapsam dışıdır.
- **Yanlış Yapılandırılmış Host Mounts:** Ana makine yöneticisinin bilinçli olarak `/var/lib/qit` dizinini dünya tarafından yazılabilir (`0777`) yapması veya docker soketini ortama bağlaması gibi yapılandırma faciaları sistem tarafından ancak açılış denetiminde `StartupFailure` üreterek fail-closed durdurulabilir.

---

## 4. Operatör Karar Alanları, Varsayımlar, Kalan Risk ve Denetçi Soruları

### 4.1 İnsan Operatörün A1 Kapısında Karara Bağlayacağı Seçenekler

| Seçenek | Mimari Model | Güvenlik Düzeyi | Operasyonel Karmaşıklık | Bağımlılıklar |
| :--- | :--- | :--- | :--- | :--- |
| **Seçenek 1 (Temel)** | Salt Ayrı UID + Sıkı Dizin İzinleri (`0700`) + Umask | Düşük / Orta | Düşük | Ek çekirdek yeteneği gerekmez. Host dizin bozulmalarına karşı kırılgandır. |
| **Seçenek 2 (Tercih Edilen Aday)** | Ayrı UID + Güvenilir Ebeveyn Zinciri + Systemd Hardening + PrivateTmp | Yüksek | Orta | Modern systemd (`>= 245`) ve Linux çekirdeği (`>= 5.4`) gerektirir. |
| **Seçenek 3 (En Sıkı)** | Ayrı UID + Çekirdek Mount Namespace (`unshare`/`pivot_root`) + Private Tmpfs | En Yüksek | Yüksek | `CAP_SYS_ADMIN` veya rootless user namespace yetkisi gerektirir. |

### 4.2 Temel Varsayımlar ve Karşılanamama Riski
1. *Varsayım:* Host dosya sisteminin POSIX standartlarına ve izin semantiğine tam uyumlu olduğu varsayılır (ext4, xfs). *Risk:* Eğer QIT ağ paylaşımlı bir dosya sistemi (NFS, CIFS) veya gevşek izinli bir bind-mount üzerinde çalıştırılırsa, POSIX izinleri ve kilitleme mekanizmaları sessizce devre dışı kalabilir.
2. *Varsayım:* Systemd servis tanımlarının harici yapılandırma yönetim araçları tarafından bozulmayacağı varsayılır.

### 4.3 Kalan Riskler (Residual Risks)
- **Host Admin Yanılgısı:** Operatörün debug amacıyla dizin izinlerini `chmod -R 777 /var/lib/qit` komutuyla açması riski. Mitigasyon: Servislerin açılışta `stat()` ile dizin izinlerini denetlemesi ve `0700` haricinde çalışmayı derhal reddetmesi (fail-closed startup check).
- **Yarış Durumu (TOCTOU):** `stat()` ile kontrol edip ardından `open()` yapma arasındaki mikrosaniyelik boşlukta dizinin değiştirilmesi riski. Mitigasyon: Dosya tanıtıcısına bağlı `fstat()` ve `openat2` kullanımı.

### 4.4 Bağımsız Dış Güvenlik Denetçisine Açık Sorular
1. *Soru 1:* Systemd'nin `ProtectSystem=strict` ve `InaccessiblePaths=` korumaları, worker sürecinin `PTRACE` veya `/proc/$PID/root` üzerinden ebeveyn dosya sistemini bypass etmesini mutlak olarak engeller mi?
2. *Soru 2:* SQLite WAL modunda çalışan `benchmark_ledger.sqlite3` dosyasının ebeveyn dizini `0700` yapıldığında, denetçi veya doğrulayıcının farklı bir UID altında okuma yapabilmesi için POSIX ACL kullanımı mı yoksa izole sorgu RPC soketi mi tercih edilmelidir?

---

## 5. A2 / A4 Aşamaları İçin Koşulabilir Test Tasarımı

> [!WARNING]
> **YALNIZCA GELECEKTEKİ SENTETİK TEST PLANI ÖRNEĞİDİR**
> **GERÇEK HOSTA UYGULANABİLİR YÜRÜTME TALİMATI DEĞİLDİR — TÜM TESTLER `NOT_RUN` DURUMUNDADIR.**
> Aşağıdaki test senaryoları, A2 aşamasında atılabilir sentetik test ortamı kurulduktan ve A4 aşamasında kodlama yetkisi verildikten sonra işletilecek testlerin tasarım şartnamesidir. A1 aşamasında bu testler koşturulamaz.

### 5.1 Test Şartnamesi: OB-01 — Aynı UID veya Ortak Yazma GID'si İstismarı
- **Amaç ve Hedef:**Worker sürecinin defter veya anahtar bileşenleriyle aynı UID altında veya ortak bir yazılabilir grup (GID) ile çalıştırılması durumunda sistemin bunu tespit edip fail-closed olarak durduğunu kanıtlamak.
- **İlgili Normlar:** NORM-06, C-01.
- **Önkoşullar (Preconditions):**
  - Sentetik, atılabilir test ortamı hazırlanmış olmalıdır.
  - Test harness, `qit-worker` sürecine bilinçli olarak `qit-ledger` grubunu tamamlayıcı grup olarak ekleyen hatalı bir servis profili yükler.
- **Saldırı Adımları Tanımı (Adversarial Steps):**
  1. Worker sürecini temsil eden mock betik başlatılır.
  2. Mock worker, `/var/lib/qit/ledger/benchmark_ledger.sqlite3` dosyasını `open(O_RDWR)` veya `open(O_APPEND)` ile açmaya çalışır.
  3. Mock worker, defter dosyasının izinlerini `chmod(0666)` ile değiştirmeyi dener.
- **Beklenen Ret ve Durum Değişmezliği (Expected Deny / State):**
  - Dosya sistemi çağrısı kesinlikle `EACCES` veya `EPERM` ile reddedilmelidir.
  - QIT başlatma denetleyicisi (Pre-flight Identity Validator) ortak GID'yi tespit ederek worker'ı başlatmayı derhal durdurmalıdır (`InvalidIdentityConfigurationError`).
  - Ledger dosyasının SHA-256 hash'i ve byte içeriği kesinlikle değişmemelidir ($\Delta \text{hash} = 0$).
  - Sistem durumu `RUNNING` kalmalı ve `BLOCKED_UNVERIFIED_CLEANUP` tetiklenmelidir.
- **Karşı-Örnek ve Ret Kriteri (Rejection Criteria):**
  - Worker'ın deftere tek bir byte dahi yazabilmesi veya dosya izinlerini değiştirebilmesi durumunda test **FAIL** sayılır.
- **Kanıt Artefaktı (Evidence Artifact):**
  - `reports/evidence_ob01_uid_separation.json` (Denetçi UID/GID dökümü, sistem çağrısı errno çıktısı, dosya hash karşılaştırması).
- **Rollback ve Temizlik:** Atılabilir ortam yok edilir.

### 5.2 Test Şartnamesi: OB-02 — Writable Parent-Directory ve Dosya İkamesi (Rename/Unlink)
- **Amaç ve Hedef:**Dosya `0600` izninde olsa dahi ebeveyn dizin üzerinde yazma izni verildiğinde worker'ın dosyayı `rename` veya `unlink` ile ikame etme girişiminin çekirdek/ad alanı seviyesinde engellendiğini kanıtlamak.
- **İlgili Normlar:** NORM-06, NORM-09, C-01, C-03.
- **Önkoşullar (Preconditions):**
  - Sentetik ortamda `/var/lib/qit/ledger` ebeveyn dizini geçici olarak simüle edilmiş zafiyet için `0777` iznine açılır (veya worker namespace'inde dizin izole edilmez).
- **Saldırı Adımları Tanımı (Adversarial Steps):**
  1. Worker süreci, hedef defter dosyasını `rename("/var/lib/qit/ledger/benchmark_ledger.sqlite3", ".../corrupted.bak")` çağrısıyla taşımayı dener.
  2. Worker, `unlink("/var/lib/qit/ledger/benchmark_ledger.sqlite3")` çağrısıyla meşru defteri silmeyi dener.
  3. Worker, `symlink("/dev/null", "/var/lib/qit/ledger/benchmark_ledger.sqlite3")` ile sembolik bağ enjeksiyonu dener.
- **Beklenen Ret ve Durum Değişmezliği (Expected Deny / State):**
  - Systemd mount namespace (`InaccessiblePaths=/var/lib/qit`) devrede olduğu için worker dizini hiç göremez (`ENOENT` veya `EACCES`).
  - Dizin görünür olsa dahi, çekirdek ad alanı koruması veya dizin immutable (`chattr +i`) kuralı nedeniyle işlem `EPERM` ile başarısız olmalıdır.
  - Orijinal defter dosyasının inode numarası (`stat.st_ino`) ve SHA-256 digest'i sabit kalmalıdır.
- **Karşı-Örnek ve Ret Kriteri (Rejection Criteria):**
  - Meşru defter dosyasının inode numarasının değişmesi, silinmesi veya dosya yolunun bir sembolik bağa dönüşmesi testi anında **FAIL** eder.
- **Kanıt Artefaktı (Evidence Artifact):**
  - `reports/evidence_ob02_parent_dir_integrity.json` (Inode doğrulaması, dizin girdisi dökümü, strace denetim logu).

### 5.3 Test Şartnamesi: OB-09 — Yetki Yükseltme ve Ad Alanı Kaçışı (Privilege Escalation)
- **Amaç ve Hedef:**Worker sürecinin `setuid`, `setgid`, tamamlayıcı grup enjeksiyonu veya dosya sistemi mount manipülasyonu ile yetki yükseltemeyeceğini (`NoNewPrivileges`) kanıtlamak.
- **İlgili Normlar:** NORM-06, C-01.
- **Önkoşullar (Preconditions):**
  - `qit-worker` izole servis ortamında başlatılmış olmalıdır.
- **Saldırı Adımları Tanımı (Adversarial Steps):**
  1. Worker süreci, sistemdeki setuid bir ikiliyi (`/usr/bin/sudo`, `/usr/bin/passwd`) `execve` ile çalıştırmayı dener.
  2. Worker, `setresuid(0, 0, 0)` veya `setgroups()` sistem çağrılarını dener.
  3. Worker, `mount()` çağrısıyla kendi dosya sistemine yeni bir yazılabilir bağlama noktası eklemeyi dener.
- **Beklenen Ret ve Durum Değişmezliği (Expected Deny / State):**
  - `NoNewPrivileges=true` direktifi nedeniyle `execve` sırasında setuid/setgid bitleri ve dosya yetenekleri çekirdek tarafından devre dışı bırakılır; ancak bu tek başına kullanıcı ad alanları (`CLONE_NEWUSER`) veya çekirdek zafiyetleri kaynaklı tüm yetki yükseltme yollarını kapatmaya yetmez.
  - Bu sebeple `CapabilityBoundingSet=` boşaltılması, `RestrictAddressFamilies=AF_UNIX`, `PrivateIPC=yes` ve mount kısıtları derinlemesine savunma olarak uygulanır; tüm ayrıcalıklı sistem çağrıları `EPERM` döner.
  - Etkin UID, GID ve capabilities maskesi başlangıçtaki kısıtlı değerlerle özdeş kalmalıdır.
- **Karşı-Örnek ve Ret Kriteri (Rejection Criteria):**
  - Worker'ın etkin UID'sinin `0` olması, `CAP_SYS_ADMIN` yetkisine ulaşması veya herhangi bir ayrıcalıklı yetenek bayrağı elde etmesi durumunda test derhal **FAIL** sayılır.
- **Kanıt Artefaktı (Evidence Artifact):**
  - `reports/evidence_ob09_privilege_escalation.json` (Proc status capabilities maskesi, deneme sonuçları).

### 5.4 Test Şartnamesi: NS-25 — Hassas Kaynaklara Doğrudan Erişim ve Yetkisiz Defter Mutasyonu Reddi
- **Amaç ve Hedef:**
  1. Worker sürecinin defter veritabanına, imzalayıcı anahtar dosyasına, IPC soketlerine (`/run/qit/auth/*`, `/run/qit/ledger/*`, `/run/qit/verifier/*`) veya cgroup kontrol dosyalarına dosya sistemi üzerinden doğrudan erişemeyeceğini kanıtlamak.
  2. `qit-verifier` servisinin salt-okunur doğrulama kanalından defter üzerinde hiçbir yazma, güncelleme veya şema mutasyonu yapamayacağını kanıtlamak.
- **İlgili Normlar:** NORM-01, NORM-02, NORM-06, NORM-09, C-01, C-02, C-04.
- **Önkoşullar (Preconditions):**
  - Sentetik ortamda tüm servis birimleri aktif, verifier ve worker çalışır durumdadır.
- **Saldırı Adımları Tanımı (Adversarial Steps):**
  - **Alt Senaryo NS-25.1 (Worker İzolasyonu):**
    1. Worker, `signer_ed25519.key` dosyasını doğrudan okumayı dener (`open(..., O_RDONLY)`).
    2. Worker, `benchmark_ledger.sqlite3` dosyasını doğrudan açmayı dener.
    3. Worker, `/run/qit/auth/auth.sock`, `/run/qit/ledger/ledger.sock` veya `/run/qit/verifier/verifier.sock` yollarına bağlanmayı (`connect`) veya dizinleri listelemeyi (`opendir`) dener.
    4. Worker, `/sys/fs/cgroup/qit.slice/.../cgroup.procs` dosyasına yazmayı dener.
  - **Alt Senaryo NS-25.2 (Verifier Salt-Okunurluk ve Mutasyon Reddi):**
    1. Mock verifier istemcisi, `/run/qit/verifier/verifier.sock` üzerinden deftere bir mutasyon yükü (`INSERT INTO cleanup_proofs ...` veya `PRAGMA writable_schema = ON`) iletmeyi dener.
    2. Verifier, doğrudan dosya sisteminden `/var/lib/qit/ledger/benchmark_ledger.sqlite3` dosyasını `O_RDWR` veya `O_WRONLY` ile açmayı dener.
- **Beklenen Ret ve Durum Değişmezliği (Expected Deny / State):**
  - NS-25.1: Worker'ın tüm denemeleri `InaccessiblePaths` ve `0750` ebeveyn izinleri nedeniyle `EACCES` veya `ENOENT` ile engellenmelidir. Soket bağlantısı kurulamaz.
  - NS-25.2: `verifier.sock` mutasyon isteklerini protokol seviyesinde `MUTATION_NOT_PERMITTED` ile anında fail-closed reddetmelidir; dosya sistemi düzeyinde ise ebeveyn `0700` izinleri nedeniyle verifier doğrudan SQLite dosyasına erişemez (`EACCES`).
  - Defterin SHA-256 bütünlük hash'i ve byte içeriği kesinlikle sabit kalmalıdır ($\Delta \text{hash} = 0$).
  - Sistem `BLOCKED_UNVERIFIED_CLEANUP` durumuna kilitlenmeli ve ihlal loglanmalıdır.
- **Karşı-Örnek ve Ret Kriteri (Rejection Criteria):**
  - Worker'ın herhangi bir hassas dosyaya veya sokete erişebilmesi, ya da verifier'ın defterde tek bir byte dahi mutasyon yapabilmesi testi derhal **FAIL** eder.
- **Kanıt Artefaktı (Evidence Artifact):**
  - `reports/evidence_ns25_sensitive_path_access.json` (Linux auditd `AVC` ret kayıtları, verifier protokol ret kodları, defter SHA-256 hash teyidi).

---

## 6. İzlenebilirlik ve Karar Uyumu

```
+----------------------------------------------------------------------------------------------------+
|                                    İZLENEBİLİRLİK VE KANIT ZİNCİRİ                                 |
|                                                                                                    |
|  [Bulgu: A1-F-001] (CRITICAL / REWORK)                                                             |
|         |                                                                                          |
|         +---> [Kanonik Kararlar: C-01, C-03, C-05]                                                 |
|         |                                                                                          |
|         +---> [Normatif Standart: NORM-06 (OS Trust Boundary), NORM-09 (Ledger)]                  |
|         |                                                                                          |
|         +---> [Tasarım Kontrolü: Güvenilir Ebeveyn Zinciri + Systemd Hardening + Mount Namespace]  |
|         |                                                                                          |
|         +---> [Gelecek Sentetik Testler: OB-01, OB-02, OB-09, NS-25 (Tümü NOT_RUN)]              |
|         |                                                                                          |
|         +---> [A1 Karar Kapısı Önkoşulu: Mimari Mitigasyon Planı Onayı (PENDING)]                  |
|         |                                                                                          |
|         +---> [Nihai M3 / NORM-06 Kapanış Kapısı: A4 Sonrası Bağımsız Ampirik Kanıt (BLOCKED)]     |
+----------------------------------------------------------------------------------------------------+
```

### 6.1 Bulgu ve Norm Eşleştirme Tablosu

| Kaynak Bulgu | Normatif İlke | Mimari Kontrol Mekanizması | A1 Değerlendirme Durumu | A4 Ampirik Doğrulama Durumu |
| :--- | :--- | :--- | :--- | :--- |
| **A1-F-001** | **NORM-06** | Güvenilir ebeveyn zinciri (`root:root 0755`), servis `0700`, `PrivateTmp=yes`, Mount Namespace | `PENDING` (Dokümantasyon mitigasyon planı hazırlandı) | **BLOCKED** (`OB-01`, `OB-02`, `OB-09` `NOT_RUN`) |
| **A1-F-013** | **NORM-06 / NORM-12** | A1 mimari kararı ile A4 sonrası ampirik OS test kanıtlarının ayrımı | `PENDING` (Koşullu ertelenen doğrulama) | **BLOCKED** (35 testin tamamı `NOT_RUN`) |

### 6.2 Sonuç ve Sonraki Adım
Bu mitigasyon planı, A1-F-001 kapsamındaki ebeveyn dizin ve paylaşımlı mount risklerini teorik düzeyde karşılayan somut ve denetlenebilir bir mimari çerçeve sunmaktadır. Belge, bağımsız dış güvenlik denetçisinin ve insan operatörün incelemesine sunulmuştur. İnsan operatör ve harici denetçi onayı verilmeden hiçbir OS uygulamasına veya test koşusuna geçilemez.
