# WP7 A1 — Karşıt Görüşlü Güvenlik Mimarisi İncelemesi (ADVERSARIAL REVIEW)

**Belge Kimliği:** `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md`
**Statü:** `PENDING` İkinci Karşıt Güvenlik İncelemesi — Yalnızca Dokümantasyon
**Otorite ve Kapsam:** Bu çalışma, QIT M3/WP7 güvenlik mimarisinin ilk resmi karar kapısı olan A1 Karar Taslağı'na (`WP7_A1_DECISION_RECORD_DRAFT.md`) ve Mimari Güvenlik Raporu'na (`WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md`) yönelik bağımsız, ikinci göz ve karşıt görüşlü (adversarial / red-team) güvenlik mimarisi incelemesidir.
**Önemli Güvenlik Sınırı ve Bildirim:** Bu çalışma **gerçek bir bağımsız güvenlik denetçisi onayı değildir**. A1 kapısını kapatmaz; A2–A5 yetkisi vermez; işletim sistemi, çekirdek, systemd veya cgroup yapılandırması değiştirmez; test koşusu, yazılım uygulaması, canlı L3/C6, migration veya üretim kurtarma (production recovery) izni teşkil etmez.
**Kanonik Referanslar:** [A1 Mimari İnceleme](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md), [A1 Karar Taslağı](WP7_A1_DECISION_RECORD_DRAFT.md), [A1–A5 Kapanış Yol Haritası](WP7_A1_TO_A5_CLOSURE_ROADMAP.md), [PR-C Karar Paketi](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md), [PR-C Sentetik Test Hazırlığı](WP7_PR_C_SYNTHETIC_TEST_READINESS.md), [PR-C Yetkilendirme Kontrol Listesi](WP7_PR_C_AUTHORIZATION_CHECKLIST.md), [PR-A Tasarımı](WP7_DURABLE_BINDING_DESIGN_V1.md), [PR-A Negatif Planı](WP7_NEGATIVE_SECURITY_TEST_PLAN.md), [PR-B OS Sınırı Karar Adayı](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md), [PR-B OS Doğrulama Planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md), [İzlenebilirlik Matrisi](WP7_SECURITY_TRACEABILITY_MATRIX.md); [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12; [DEC-0023](../../sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md), [DEC-0024](../../sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md), [DEC-0026](../../sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md).
**Hassas Veri Koruması:** `DEC-0025` yerel hassas girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş veya kopyalanmamıştır.
**Durum Kilitleri:** M3 `BLOCKED`; `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` `OPEN`; `G-M3-4B-EXEC` `NOT_RUN`; PR-A `NS-01–25` ve PR-B `OB-01–10` `NOT_RUN`; üretim kurtarma (production recovery) `BLOCKED`; canlı L3/C6 ve kalıcı şema geçişi (migration) `NOT_AUTHORIZED`; A1–A5 `PENDING`. Bu belgenin depoya alınması hiçbir kapıyı kapatmaz veya ilerletmez.

---

## 1. Amaç, Yöntem ve Karşıt Yaklaşım (Adversarial Methodology)

Önceki dokümanlarda (`WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md` ve `WP7_A1_DECISION_RECORD_DRAFT.md`), C-01–08 mimari kararları için Seçenek 1 (Ayrı UID + Bağımsız Sistem Servisleri) "tercih edilen aday" olarak sunulmuş ve teorik düzeyde şartlı `ACCEPT` tavsiyesi verilmiştir.

Bu karşıt inceleme belgesinin varlık sebebi; söz konusu kararların ve koruma iddialarının **kötü niyetli bir saldırgan gözüyle sınanması**, sistemin yalnızca kağıt üzerindeki tasarımla güvenli varsayılmasının engellenmesi ve otomatik `ACCEPT` kabullerinin reddedilmesidir. İnceleme; Linux çekirdeğinin gerçek çalışma dinamiklerini, dosya sistemi hiyerarşisini, süreç çatallanma yarışlarını ve işletim sistemi sınırlarının kırılganlıklarını merkezine alır.

Her karar adayı (C-01 — C-08) için en az bir gerçekçi kötüye kullanım senaryosu (adversarial abuse-case), saldırı önkoşulları, güven sınırları, kanıt eksiklikleri, ölçülebilir ret kriterleri, risk derecesi ve bağımsız denetçiye yöneltilecek açık sorular tanımlanmıştır. Raporda belirtilen önem dereceleri (CRITICAL, HIGH, MEDIUM), ampirik olarak doğrulanmış bir işletim sistemi zafiyeti kanıtı değil, tasarım ve mimari seviyedeki potansiyel risk değerlendirmesidir (risk assessment). Ayrıca mimari karar önkoşulları ile uygulama sonrası ampirik güvenlik kapanışı kesin olarak birbirinden ayrılmıştır; A1 aşamasında OS negatif testlerinin koşulması yetki sınırları gereği yasak olduğundan ampirik test kanıtı yokluğu A1 mimari değerlendirmesini döngüsel olarak kilitlemez, ancak nihai M3/NORM-06 kapanışını BLOCKED tutar.

---

## 2. Karşıt Güvenlik İncelemesi (C-01 — C-08)

### 2.1 C-01: Yetki Alanı ve Hesap Ayrımı (Authority Boundary & Identity Separation)

- **Sorgulanan Tasarım İddiası:** Beş ayrı servis hesabı (`qit-auth`, `qit-ledger`, `qit-supervisor`, `qit-verifier`, `qit-worker`), ortak grubun olmaması ve `NoNewPrivs=true` tanımları, worker sürecinin hassas servis alanlarına erişimini ve yetki yükseltmesini engellemek için yeterlidir.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *Üst Dizin Manipülasyonu ve Paylaşımlı Alan Tahrifatı:* Worker süreci, doğrudan defter veya anahtar dosyasına yazamasa dahi; ortak paylaşılan bir üst dizinde (`/var/lib/qit`, `/tmp` veya `/dev/shm`), gevşek umask (`0022` / `0000`), yanlış yapılandırılmış POSIX Default ACL veya dosya sistemi bağlama noktası (bind-mount) üzerindeki yazma yetkisini kullanarak sembolik bağ saldırısı (`symlink/hardlink squatting`) veya soket ikamesi gerçekleştirir. Defter dosyası `0600` iznine sahip olsa bile, üst dizinde yazma yetkisi bulunan saldırgan ana dosyayı `rename` ile başka bir konuma taşıyıp yerine bozuk veya boş bir SQLite dosyası yerleştirebilir.
  - *Ptrace ve Süreç İçi Bellek Gözetimi:* Eğer Linux çekirdeğinde `yama/ptrace_scope` kısıtlanmamışsa veya worker aynı UID altında yanlışlıkla başlatılan bir yardımcı sürece sahipse, `PTRACE_ATTACH` veya `/proc/$PID/mem` üzerinden bellek enjeksiyonu deneyebilir.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Ana makinede ortak üst dizinin (`parent-dir`) izinlerinin `0777` veya `0775` olarak açılması ya da worker grubuna yazma izni verilmesi.
  2. Paylaşımlı geçici alanların (`/tmp`, `/dev/shm`) ad alanı izolasyonu (private tmp mount) olmaksızın kullanılması.
- **Güven Sınırı (Trust Boundary):** Salt dosya sahipliği tek başına yeterli bir güven sınırı değildir; dosya yolunun kök dizine kadar olan tüm ebeveyn dizin hiyerarşisinin (`path traversal`) sıkı sahiplik ve izin (`0700` / `0755` root) garantisi altında olması şarttır.
- **Kanıt Eksikliği (Evidence Gap):** NORM-06 halen `OPEN` statüsündedir. `OB-01` ve `OB-09` negatif testleri fiilen koşulmamıştır (`NOT_RUN`). Sistemde gerçek/etkin/kayıtlı UID/GID slotlarının doğrulanması, tamamlayıcı grupların denetimi ve mount tablosunun bağımsız analizi mevcut değildir.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Worker sürecinin, defter veya anahtar bileşenlerinin bulunduğu herhangi bir ebeveyn dizin yolunda `create`, `unlink` veya `rename` işlemi yapabilmesi.
  - Worker sürecine `0` (root) veya diğer servis hesaplarının GID'sini içeren tamamlayıcı grup atanması.
  - Paylaşılan `/tmp` veya `/dev/shm` altında diğer servislerin soket dosyalarının worker tarafından tahrif edilebilmesi.
- **Önem Seviyesi:** **CRITICAL**
- **Bağımsız Denetçiye Açık Soru:** "Host dosya sistemi hiyerarşisinde ebeveyn dizin izinlerinin bozulması durumunda, salt dosya izinlerine güvenen modelin çökmesini önleyecek çekirdek düzeyinde katı bir mount izolasyonu (örneğin private mount namespace veya pivot_root) zorunlu kılınmalı mıdır?"

---

### 2.2 C-02: İmzalayıcı ve Anahtar İzolasyonu (Signer & Key Isolation)

- **Sorgulanan Tasarım İddiası:** `qit-auth` servisinin Ed25519 özel anahtarına salt-okunur erişimi olması ve Unix alan soketi üzerinden `SO_PEERCRED` ile çağıran UID'sini denetlemesi, anahtar güvenliği ve imza bütünlüğü için yeterlidir.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *İmza Orakılı (Signing Oracle) İstismarı:* Worker süreci özel anahtarı dosya sisteminden okuyamaz (`0400` izni nedeniyle); ancak eğer `qit-auth` soketine bağlanma yetkisi olan başka bir süreci (örneğin `qit-supervisor` veya CLI aracı) manipüle ederse ya da soket erişim izinleri yanlış yapılandırılmışsa, `qit-auth` servisine rastgele yetkilendirme manifestleri göndererek geçerli Ed25519 imzaları ürettirir. Anahtar dışarı sızmamıştır fakat imzalayıcı bir "imza makinesi" haline getirilmiştir.
  - *Anahtar İptali ve Rotasyon Zaman Aşımı Boşluğu (Key Revocation Gap):* Bir anahtarın iptal edildiği (REVOKED) bilgisi deftere veya hafızaya yazılana kadar geçen sürede, önceden imzalanmış fakat henüz deftere kaydedilmemiş token'ların kötüye kullanılması.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. `qit-auth` IPC soketinin dosya izinlerinin geniş tutulması veya soket tanıtıcısının miras kalması.
  2. `qit-auth` servisinin gelen imza talebindeki operasyonel bağlamı (yetki talebinin gerçek bir insan/operatör oturumundan gelip gelmediğini) doğrulayamaması.
- **Güven Sınırı (Trust Boundary):** `SO_PEERCRED` kimlik denetimi yalnızca çağıran sürecin UID'sini bildirir; sürecin ele geçirilip geçirilmediğini veya meşru bir operasyon yürütüp yürütmediğini kanıtlayamaz.
- **Kanıt Eksikliği (Evidence Gap):** `OB-04`, `OB-06` ve `NS-08–10` testleri `NOT_RUN` durumundadır. Çekirdek bellek dökümü (`coredump`), `/proc/$PID/mem` okuması ve anahtar rotasyonu senaryolarında sistemin davranışına dair hiçbir deneysel kanıt yoktur.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - `qit-auth` servisinin, veritabanında karşılığı olmayan veya yetkisiz bir süreçten gelen imza isteğine geçerli bir Ed25519 imzası dönmesi.
  - İptal edilmiş (`REVOKED`) bir anahtar kimliğiyle imzalanmış bir talebin defter veya doğrulayıcı tarafından kabul edilmesi.
  - Özel anahtarın bellekten takas alanına (swap) yazılması veya `coredump` içine dahil edilmesi.
- **Önem Seviyesi:** **HIGH**
- **Bağımsız Denetçiye Açık Soru:** "İmzalayıcı servisin yerel soketi, `SO_PEERCRED` ötesinde tek kullanımlık oturum anahtarları veya HMAC tabanlı bir onay kanalı olmaksızın yerel bir yetki yükseltme saldırısında kör bir imza oraklına dönüşmekten nasıl korunabilir?"

---

### 2.3 C-03: Defter Yazıcısı ve Doğrulayıcı Ayrımı (Ledger Writer & Verifier Separation)

- **Sorgulanan Tasarım İddiası:** SQLite WAL modunda çalışan defterde, `qit-verifier` sürecinin veritabanını salt-okunur (`mode=ro`) açması, doğrulayıcının yan etkisizliğini (side-effect-free) ve defter bütünlüğünü garanti eder.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *WAL/SHM Paylaşımlı Bellek Tahrifatı ve Checkpoint Yarışı:* SQLite WAL modunda, okuyucu süreçler dahi `-shm` (shared memory) dosyasını mmap ile belleklerine eşler ve okuma işaretçilerini (read marks) günceller. Eğer `-shm` dosyası doğrulayıcı tarafından yazılabilir bir alandaysa, kötü niyetli bir aktör paylaşımlı bellekteki indeksleri bozarak yazıcının kilitlenmesine (`busy / lock corruption`) veya yanlış satırları okumasına neden olabilir. Tersine, eğer `-shm` dosyasına erişim salt-okunur yapılırsa, bazı SQLite sürümleri okuma kilidi alamadığı için işlemi `sqlite3.OperationalError: unable to open database file` ile reddeder.
  - *Snapshot Tazelik ve Veri Körlüğü (Snapshot Freshness Lag):* Doğrulayıcıya statik bir snapshot kopyası verildiğinde, snapshot oluşturulurken devam eden bir yazma işleminin yarım kalması veya canlı defterdeki anlık iptallerin doğrulayıcıdan gizlenmesi.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Canlı veritabanı dizininde `-shm` dosyasının doğrulayıcıya doğrudan paylaştırılması.
  2. Doğrulayıcının canlı WAL dosyasının checkpoint mekanizmasıyla çakışan uzun süreli kilitler tutması.
- **Güven Sınırı (Trust Boundary):** SQLite'ın `mode=ro` veya `immutable=1` bayrakları işletim sistemi düzeyinde yazma engeli sağlamaz; yazma engeli ancak dosya sistemi düzeyinde `read-only mount` veya fiziksel dosya kopyalaması ile sağlanabilir.
- **Kanıt Eksikliği (Evidence Gap):** `OB-02`, `OB-03` ve `NS-18–23` testleri `NOT_RUN` durumundadır. SQLite WAL checkpoint anında doğrulayıcının bellek haritalama davranışı ve sıfır yan etki iddiası ampirik olarak test edilmemiştir.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Doğrulayıcı sürecin çalışması sonrasında ana veritabanı, WAL veya SHM dosyalarının byte seviyesinde veya SHA-256 hash'inde herhangi bir değişiklik tespit edilmesi.
  - Doğrulayıcının `-shm` kilitleri nedeniyle defter yazıcısının `SQLITE_BUSY` hatası alması.
  - Bozuk bir şema veya eksik trigger durumunda defterin sessizce otomatik onarım (`auto-repair`) yapması.
- **Önem Seviyesi:** **HIGH**
- **Bağımsız Denetçiye Açık Soru:** "SQLite WAL yapısında tam yan etkisiz okuma sağlamak için canlı dosyalara doğrudan `mode=ro` erişimi yerine, doğrulanmış anlık görüntü (snapshot) kopyaları veya izole bir sorgu RPC arayüzü zorunlu normatif standart olarak şart koşulmalı mıdır?"

---

### 2.4 C-04: Denetçi, İşçi ve Cgroup Yönetimi (Supervisor, Worker & Cgroup Management)

- **Sorgulanan Tasarım İddiası:** Cgroup v2 alt ağaç delegasyonu ve denetçinin açık cgroup tanıtıcısı üzerinden hedefli `pidfd_send_signal` kullanması, worker ve alt süreçlerinin izolasyonu ve denetimi için eksiksizdir; `cgroup.kill` yasağı deterministik temizlik sağlar.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *Süreç Kaçışı (Process Escape) ve Zombi Barındırma:* Worker süreci, kendisine atanan cgroup içinde kontrolsüz alt süreçler (`fork bomb` veya ayrık proses grupları) oluşturur. Denetçi ana sürece `SIGTERM`/`SIGKILL` gönderip ana süreci reape ettiğinde (`waitpid`), alt süreçler init/systemd (`PID 1`) tarafından evlat edinilir (`re-parenting`). Eğer denetçi cgroup içindeki tüm süreçlerin sonlandığını ve cgroup'un boşaldığını (`cgroup.procs` boş ve `cgroup.events` `populated=0`) doğrulamadan cgroup dizinini silmeye çalışırsa, çekirdek `EBUSY` döner veya süreçler arka planda çalışmaya devam eder.
  - *Toplu Sinyal Yasağı Altında Hizmet Engelleme (Denial of Service):* NORM-02'nin `cgroup.kill` ve toplu sinyal yasağı nedeniyle denetçi, her alt süreci tek tek tespit edip `pidfd_open` ile öldürmek zorundadır. Kötü niyetli bir worker hızla yeni PID'ler türeterek denetçinin tüm süreçleri yakalamasını engelleyebilir ve denetçiyi kaynak tükenmesine sürükleyebilir.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Worker sürecinin alt süreç çatallama (fork) yetkisinin sınırlandırılmamış olması.
  2. Denetçinin cgroup yaprak düğümündeki süreç listesini okuması ile sinyal göndermesi arasındaki yarış durumu (TOCTOU).
- **Güven Sınırı (Trust Boundary):** `cgroup.procs` dosyasının bir anlığına boş görünmesi, süreçlerin çekirdek bellek tablolarından tamamen temizlendiğinin ve kaynakların iade edildiğinin mutlak kanıtı değildir.
- **Kanıt Eksikliği (Evidence Gap):** `OB-07`, `OB-10` ve `NS-05–07` testleri `NOT_RUN` durumundadır. Cgroup v2 birleşik delegasyonunun gerçek bir systemd ortamında alt ağaç yetki aşımına karşı davranışı test edilmemiştir.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Worker sürecinin kendi cgroup sınırları dışındaki bir cgroup düğümüne süreç taşıyabilmesi veya denetleyici limitlerini (`memory.max`, `pids.max`) değiştirebilmesi.
  - Süreç sonlandırma işlemi bittiğinde sistemde worker'a ait yetim (orphan) bir sürecin kalması.
  - Denetçinin geçersiz veya yeniden kullanılan bir PID'ye sinyal göndermesi.
- **Önem Seviyesi:** **CRITICAL**
- **Bağımsız Denetçiye Açık Soru:** "NORM-02'nin `cgroup.kill` yasağı, kötü niyetli alt süreç patlamalarına (fork bomb) karşı denetçiyi çaresiz bırakmakta mıdır? Hedefli `pidfd` sinyallemesinin başarısız olduğu acil durumlar için atomik cgroup imha mekanizması güvenlik mimarisine dahil edilmeli midir?"

---

### 2.5 C-05: Süreçler Arası İletişim ve FD Disiplini (IPC & File Descriptor Discipline)

- **Sorgulanan Tasarım İddiası:** `close_range` ve `O_CLOEXEC` bayrakları, worker sürecine ayrıcalıklı dosya tanıtıcılarının (FD) sızmasını ve IPC üzerinden yetki aşımı yapılmasını kesin olarak engeller.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *SCM_RIGHTS ile FD Kaçakçılığı:* Worker süreci, yerel bir Unix soketi üzerinden başka bir yerel süreçle iletişim kurarken `sendmsg` sistem çağrısının `SCM_RIGHTS` kontrol mesajını kullanarak dosya tanıtıcılarını devredebilir veya devralabilir.
  - *Fork-Exec Arası Yarış ve Çok İş Parçacıklı Sızıntı:* Çok iş parçacıklı (multi-threaded) bir denetçi sürecinde, bir iş parçacığı ayrıcalıklı bir dosyayı (örneğin SQLite defterini veya imzalayıcı soketini) açtığı anda, başka bir iş parçacığı `fork` çağrısı yaparsa; `O_CLOEXEC` bayrağı tanımlı olsa dahi `execve` çağrılana kadar geçen sürede tanıtıcı yeni süreçte açık kalır. Eğer bu aşamada `close_range` çağrısı doğru dosya aksiyonlarıyla sınırlandırılmamışsa, tanıtıcı worker'a miras kalır.
  - *IPC Yeniden Oynatma (Replay Attack):* Worker, denetçi veya yetkili bileşenler arasındaki geçerli bir IPC mesajını kaydedip soket üzerinden tekrar ileterek durumu tahrif etmeye çalışır.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Denetçinin çok iş parçacıklı mimaride çalışırken `fork`/`exec` yapması.
  2. IPC protokolünde tek kullanımlık rastgele değer (nonce) ve zaman damgası denetiminin eksik olması.
- **Güven Sınırı (Trust Boundary):** Salt `O_CLOEXEC` bayrağı, çok iş parçacıklı süreç çatallanmalarındaki yarış durumlarına karşı mutlak koruma sağlamaz.
- **Kanıt Eksikliği (Evidence Gap):** `OB-04`, `OB-05` ve `NS-03–04` testleri `NOT_RUN` durumundadır. Worker başlatıldığında `/proc/self/fd/` dökümü bağımsız bir araçla doğrulanmamıştır.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Worker sürecinin açık dosya tanıtıcıları listesinde standart girdi, çıktı ve hata (`0, 1, 2`) dışında herhangi bir yazılabilir dosya, boru (pipe) veya soket tanıtıcısının bulunması.
  - Tekrarlanan (replay) bir IPC mesajının soket uç noktası tarafından başarıyla işlenmesi.
- **Önem Seviyesi:** **HIGH**
- **Bağımsız Denetçiye Açık Soru:** "Python `subprocess` veya `posix_spawn` mekanizmalarında standart I/O dışındaki tüm tanıtıcıların kapatıldığını garanti etmek için `close_range` çağrısının çekirdek sürümüne bağımlılığı nasıl doğrulanmalı ve yedek koruma mekanizması ne olmalıdır?"

---

### 2.6 C-06: Yetki Yaşam Döngüsü ve Atomiklik (Lifecycle & Atomic Transitions)

- **Sorgulanan Tasarım İddiası:** İki evreli başlatma (`BEGIN IMMEDIATE`) ile yetki claim'i ve `MAY_HAVE_SPAWNED` niyetinin commit edilmesi, çökme durumlarında sistemin tutarlılığını tam olarak korur.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *Pre-Admission Çökme Enjeksiyonu ile Kalıcı Hizmet Engelleme:* Kötü niyetli aktör veya yapay arıza üretici, başlatma niyeti (`MAY_HAVE_SPAWNED`) deftere yazıldıktan hemen sonra ve süreç cgroup'a kaydedilip admission yazılmadan önce sistemi zorla durdurur (`kill -9` veya elektrik kesintisi simülasyonu). Sistem yeniden açıldığında defter durumu `RUNNING` ve `MAY_HAVE_SPAWNED` olarak kalır; kabul kaydı olmadığı için sistem `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenir. Bu kilitlenme fail-closed bir güvenlik önlemidir; ancak otomatik kurtarma yasak olduğu için sistem operatör müdahalesine kadar tüm yürütmeyi durdurur ve saldırgan sürekli çökme üreterek sistemi kalıcı iş göremezliğe sürükler.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Başlatma niyeti ile kabul yazımı arasındaki zaman penceresinde (window of vulnerability) süreci öldürme yetkisi.
- **Güven Sınırı (Trust Boundary):** Veritabanı işlem atomikliği işletim sistemindeki süreç çatallanması ile tek bir atomik adımda birleştirilemez; iki evreli model donanım çökmelerinde kaçınılmaz olarak belirsizlik durumu (`MAY_HAVE_SPAWNED`) üretir.
- **Kanıt Eksikliği (Evidence Gap):** `NS-12–16` ve `OB-08` testleri `NOT_RUN` durumundadır. SQLite `PRAGMA synchronous = FULL` yapılandırmasının ani enerji kesintilerindeki WAL bütünlüğü test edilmemiştir.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Başlatma niyeti commit edilmeden önce sistem çöktüğünde defterde herhangi bir yetki veya token tüketiminin kalıcı olması.
  - Kabul işlemi commit edilmeden ölen bir sürecin sistem tarafından sessizce başarılı veya tamamlanmış sayılması.
- **Önem Seviyesi:** **MEDIUM / HIGH**
- **Bağımsız Denetçiye Açık Soru:** "Operatörün müdahalesine ihtiyaç duyan `BLOCKED_UNADMITTED_CRASH` durumlarının sayısı biriktiğinde, insan hatasını önleyecek güvenli, kriptografik ve atomik bir denetim konsolu protokolü nasıl kurgulanmalıdır?"

---

### 2.7 C-07: Temizlik Kanıtı, Tüketim ve İptal (Cleanup Proof, Consumption & Recovery)

- **Sorgulanan Tasarım İddiası:** Sürecin fiziksel olarak sonlandığının teyidi (`reaped`, `populated=0`, boş `cgroup.procs`, `rmdir`) ve tek kullanımlık kanıtın (`proof_id`, `proof_nonce`) atomik olarak tüketilmesi, güvenli temizlik için eksiksizdir.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *Sahte Kanıt Enjeksiyonu ve Asimetrik Bölünme (Split-Brain):* Kötü niyetli bir bileşen, gerçekte sonlanmamış bir worker için önceden ele geçirdiği parametrelerle sahte bir temizlik kanıtı üretir; veya temizlik kanıtı üretilip imzalandıktan sonra deftere yazılırken defter servisi çöker. Kanıt deftere işlenemediği için süreç işletim sisteminde ölmüş olsa dahi defterde sonsuza kadar `RUNNING` kalır.
  - *Terminal Durum Değiştirme Girişimi:* Saldırgan, başarısızlıkla sonuçlanan (`FAILED` / `CRASH_ABORTED`) bir işlemin terminal durumunu SQLite tetikleyicilerini aşarak `COMPLETED` haline getirmeye çalışır.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Defter yazıcısına giden IPC hattına erişim.
  2. SQLite şemasındaki `BEFORE UPDATE` tetikleyicilerinin yetersiz veya devre dışı bırakılabilir olması.
- **Güven Sınırı (Trust Boundary):** Temizlik kanıtı üretimi ile tüketimi arasındaki asenkron kopukluk, defter ile fiziksel durum arasında uyumsuzluk yaratabilir.
- **Kanıt Eksikliği (Evidence Gap):** `NS-04`, `NS-07`, `NS-17` ve `NS-24` testleri `NOT_RUN` durumundadır.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Aynı `proof_id` veya `proof_nonce` değerinin ikinci kez sunulduğunda kabul edilmesi.
  - Terminal duruma (`COMPLETED`, `FAILED`, `CRASH_ABORTED`) geçmiş bir kaydın herhangi bir SQL güncellemesi ile değiştirilebilmesi.
  - Fiziksel cgroup silinmeden temizlik kanıtının geçerli sayılması.
- **Önem Seviyesi:** **HIGH**
- **Bağımsız Denetçiye Açık Soru:** "Temizlik kanıtını üreten denetçi ile kanıtı tüketen defter arasındaki imza ve doğrulama zinciri, denetçinin ele geçirilmesi durumunda sahte kanıt üretimini nasıl engeller?"

---

### 2.8 C-08: Yeniden Başlatma, İptal, Yedek ve Geçiş (Restart, Revocation, Backup & Migration)

- **Sorgulanan Tasarım İddiası:** Yeniden başlatmada eski süreç kimliklerinin geçersiz sayılması, `boot_id` kontrolü ve şema geçişlerinin yasaklanması, sistemin kararlılığını korur.
- **Gerçekçi Kötüye Kullanım Senaryosu (Adversarial Abuse-Case):**
  - *Konteyner Ortamında Sabit Boot ID ve PID Geri Dönüşümü (PID Reuse):* Sistem bir Linux konteyneri (Docker/LXC/k8s) içinde çalışıyorsa, konteyner yeniden başlatıldığında ana makinenin çekirdek `boot_id` değeri değişmez. Konteyner içindeki PID sayacı sıfırlanıp hızla eski PID değerlerine ulaştığında, sistem yeni bir süreci eski bir `pidfd` veya PID ile karıştırabilir.
  - *Yedekten Geri Yükleme ile Durum Geri Sarma (Rollback Attack):* Saldırgan, yetkisiz bir operasyon gerçekleştirdikten sonra veritabanını eski bir yedeğe geri döndürerek yapılmış işlemleri ve audit loglarını defterden siler.
- **Saldırı Önkoşulları (Exploit Prerequisites):**
  1. Konteyner ortamında çalışma veya çekirdek `boot_id` parametresinin statik kalması.
  2. Yedekleme ve geri yükleme işlemlerinin kriptografik hash zinciri ve harici zaman damgası olmaksızın yapılabilmesi.
- **Güven Sınırı (Trust Boundary):** `boot_id` tek başına sanallaştırılmış ortamlarda mutlak bir yeniden başlatma belirteci değildir.
- **Kanıt Eksikliği (Evidence Gap):** `OB-08`, `OB-10`, `NS-10` ve `NS-23` testleri `NOT_RUN` durumundadır.
- **Ölçülebilir Ret Kriteri (Rejection Criteria):**
  - Sistem yeniden başladıktan sonra eski oturuma ait bir `pidfd` tanıtıcısının geçerli kabul edilmesi.
  - Daha eski bir veritabanı snapshot'ının geçerli bir kriptografik denetim olmadan sisteme geri yüklenmesi.
  - Yetkisiz bir DDL veya migration betiğinin veritabanı şemasını değiştirebilmesi.
- **Önem Seviyesi:** **HIGH**
- **Bağımsız Denetçiye Açık Soru:** "Konteynerize ortamlarda `boot_id` değişkenliğinin garanti edilemediği durumlarda, kalıcı depolamada saklanan tek kullanımlık sistem rastgele değeri (system instance UUID/nonce) zorunlu hale getirilmeli midir?"

---

## 3. Karşıt İnceleme Sonuç ve Risk Değerlendirmesi

Yukarıdaki sekiz başlık altında yapılan karşıt analiz, Seçenek 1'in teorik olarak doğru bir istikamet olduğunu; ancak **mimari mitigasyon şartları ve bağımsız güvenlik denetçisi ile insan operatörün açık, izlenebilir onay kaydı sağlanmadan kesinlikle ACCEPTED ilan edilemeyeceğini** göstermektedir.

Mimarideki temel zayıflık noktaları ve risk değerlendirmesi şunlardır:
1. **Ebeveyn Dizin ve Paylaşımlı Alanlar (C-01, C-03):** Salt dosya izinleri yetersizdir; dizin hiyerarşisi ve paylaşımlı bellek alanları katı kısıtlar gerektirir.
2. **Kör İmza Riski (C-02):** İmzalayıcının bir imza oraklına dönüşme tehlikesi mevcuttur.
3. **Cgroup Kaçışı ve Zombi Süreçler (C-04):** `cgroup.kill` yasağı süreç temizliğini zorlaştırmaktadır.
4. **Çökme Durumunda Hizmet Engelleme (C-06):** İki evreli başlatma modelindeki `BLOCKED_*` durumları operasyonel darboğaz yaratabilir.

**Karar ve Yetki Sınırları Ayrımı:**
- **Önem Seviyesi Niteliği:** Raporda geçen önem seviyeleri (CRITICAL, HIGH vb.) ampirik zafiyet kanıtı değil, henüz kodlanmamış ve test edilmemiş mimarinin taşıdığı potansiyel risk değerlendirmesidir.
- **Mimari Önkoşullar vs. Ampirik Kapanış:** CRITICAL bulguların mimari mitigasyon planları ve denetçi/operatör incelemesi A1 kapısının önkoşuludur. 35 işletim sistemi negatif testinin (`NOT_RUN`) ampirik olarak doğrulanması ise A2–A4 aşamalarına ertelenmiş bir doğrulama adımıdır; gerçek testler peşinen PASS sayılamaz ve nihai M3/NORM-06 kapanışı ampirik kanıtlar sunulana kadar BLOCKED kalır.
- **A1/A2 Yetki Sınırı:** Olası bir A1 kabulü (`A1 ACCEPTED`), A2 aşaması için yalnızca zorunlu bir önkoşul sağlar. A2 sentetik ortam kurulumu ayrı bir Issue/PR ve ayrı bir açık insan yetkilendirmesi olmadan kesinlikle başlatılamaz.
