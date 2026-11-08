# WP7 A1 — A1-F-006 Cgroup v2 Yaşam Döngüsü, Hedefli Sonlandırma ve Süreç İzolasyonu Mimari Mitigasyon Planı

**Belge Kimliği:** `docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`
**Statü:** `PENDING` Mimari Mitigasyon ve Çözüm Tasarımı — Yalnızca Dokümantasyon
**Hedef Güvenlik Açığı:** `A1-F-006` (CRITICAL / BLOCKED) — Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)
**İlgili Güvenlik Bulguları:** `A1-F-007` (HIGH / REWORK — Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb DoS), `A1-F-013` (CRITICAL / NEEDS_EVIDENCE — Ampirik OS Kanıtı Yokluğu)
**İlgili Kararlar ve Normlar:** C-04, C-07; NORM-02, NORM-03, NORM-04, NORM-05, NORM-07, NORM-12; OB-07, OB-08, OB-10; NS-05, NS-06, NS-07
**Otorite ve Kapsam:** Bu belge, QIT M3/WP7 A1 Karar Kapısı (`WP7_A1_DECISION_RECORD_DRAFT.md`), Karşıt Güvenlik İncelemesi (`WP7_A1_ADVERSARIAL_REVIEW.md` §2.4 C-04) ve Güvenlik Bulguları Kayıt Kütüğü (`WP7_A1_FINDINGS_REGISTER.md`) kapsamında tespit edilen A1-F-006 kritik mimari açığı için hazırlanmış resmi, denetlenebilir, yalnızca dokümantasyon niteliğinde mimari mitigasyon planıdır.

---

> [!CAUTION]
> **Önemli Güvenlik Sınırı ve Yetki Bildirimi:**
> 1. Bu belge **A1 veya A2 kararlarının resmi kabulü (ACCEPT) veya yetkilendirilmesi (AUTHORIZED) DEĞİLDİR**.
> 2. Bu belge; Linux çekirdeği cgroup v2 denetleyicileri, systemd kaynak delegasyonu, süreç yönetim politikaları veya çekirdek parametreleri üzerinde **hiçbir doğrudan değişiklik yapmaz ve yapılmasına izin vermez**.
> 3. Kodlama, sistem yönetimi müdahalesi, test çalıştırma, şema geçişi veya üretim kurtarma (production recovery) yetkisi **KESİNLİKLE YOKTUR**.
> 4. `A1-F-006` bulgusunun durumu `OPEN` kalır ve önerilen A1 kararı, ampirik OS testleri tamamlanmadan kapı açılamayacağı için **`BLOCKED`** statüsündedir; `A1-F-007` durumu `OPEN` ve önerilen kararı **`REWORK`** statüsündedir.
> 5. `A1-F-013` ilkesi uyarınca, A1 aşamasında OS negatif testlerinin koşulması yasaktır; tüm ampirik testler A2/A4 sentetik ortamına ertelenmiştir ve şu anda **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler tamamlanmadan NORM-06 ve M3 kapısı peşinen açılamaz (**`BLOCKED`**).
> 6. Hassas `DEC-0025` yerel girdisi ve gerçek yetkilendirme dosyaları `UNVERIFIED_LOCAL_INPUT` statüsündedir; dokunulmamış, okunmamış ve loglanmamıştır.

---

## 1. Cgroup v2 Delegasyon Sınırı ve Kaçış Tehdit Modeli

### 1.1 Cgroup v2 Delegasyon Mimarisi ve Supervisor Sahipliği
QIT M3/WP7 mimarisinde süreç kaynak izolasyonu Linux Cgroup v2 (Unified Hierarchy) üzerinden yürütülür. Cgroup hiyerarşisinin sahipliği ve yetki sınırları şu temel kurallara dayanır:
1. **Supervisor Sahipliği:** Cgroup ağacının denetimi münhasıran `qit-supervisor` sürecine aittir. Supervisor, systemd tarafından delege edilen ana dilim (`/sys/fs/cgroup/qit.slice/`) altında her bir vaka için izole bir yaprak cgroup (`/sys/fs/cgroup/qit.slice/worker_cases/case_<id>/`) oluşturur.
2. **Worker'a Kontrol Dosyası ve FD Verilmemesi (Strict FD Isolation):**
   - `qit-worker` sürecine kendi cgroup dizini veya ata (ancestor) cgroup'lar üzerinde **hiçbir yazma yetkisi verilmez**.
   - Cgroup kontrol tanıtıcıları (`dirfd`), `cgroup.procs`, `cgroup.subtree_control`, `memory.max`, `pids.max` dosyalarına ait dosya tanıtıcıları `O_CLOEXEC` bayrağı ile açılır ve worker çatallanmadan önce `close_range` aksiyonları ile kesinlikle worker'a sızması engellenir.
3. **Alt Ağaç (Subtree) ve Ata (Ancestor) Kısıtları:**
   - Cgroup v2'nin **Dahili Süreç Kısıtı (Internal Process Constraint)** gereği: Bir cgroup düğümünde etkin süreçler varken o düğüm `cgroup.subtree_control` dosyasına yazarak denetleyici etkinleştiremez. Bu kural uyarınca tüm worker süreçleri yalnızca yaprak (leaf) cgroup düğümlerinde (`case_<id>`) barındırılabilir.
   - Worker'ın kendi yaprak cgroup'unun bir üst seviyesindeki denetleyicileri manipüle etmesi, üst dizinin dosya sistemi izinleriyle (`root:root` veya `qit-supervisor:qit-supervisor` `0755`) ve cgroup izin delegasyonu sınırlarıyla engellenir.
4. **`cgroup.procs` Yazma ve Süreç Göçü (Migration) Engeli:**
   - Linux çekirdeğinde bir sürecin başka bir cgroup'a taşınabilmesi (`cgroup.procs` dosyasına PID yazılması) için çağıran sürecin hedef cgroup üzerinde yazma hakkına ve kaynak cgroup'un ortak atasında izinlere sahip olması gerekir.
   - Worker kullanıcısı (`qit-worker`), kendi cgroup'u haricindeki hiçbir cgroup dizinine yazamaz; dolayısıyla kendisini veya alt süreçlerini başka bir cgroup'a (örneğin supervisor cgroup'una veya root cgroup'a) göç ettiremez (`EPERM`).

### 1.2 Neden Yalnızca Cgroup Delegasyonu Süreç Kaçışını Engellemeye Yetmez?
Kağıt üzerindeki cgroup v2 delegasyonu, kötü niyetli veya kontrolden çıkmış bir worker sürecine karşı tek başına mutlak bir güvenlik sınırı **değildir**:
1. **Süreç Çatallanması (Fork/Clone) ve Reparenting:**
   - Worker süreci, kendisine atanan yaprak cgroup içinde çok sayıda alt süreç (`child process`) oluşturabilir.
   - Eğer ana worker süreci ölür veya öldürülürse, geride kalan alt süreçler `init` (PID 1) veya systemd kullanıcı yöneticisi tarafından evlat edinilir (`re-parenting`).
   - Her ne kadar alt süreçler çekirdek seviyesinde cgroup içinde kalmaya devam etse de; denetçi ana PID'yi bekleyip (`waitpid`) çıktısını aldığında alt süreçlerin varlığından haberdar olmayabilir.
2. **Toplu Sinyal Yasağı Altında Yarış Durumu (TOCTOU Race):**
   - NORM-02 kuralı `cgroup.kill` ve `killpg` kullanımını mutlak olarak yasaklamaktadır.
   - Denetçi, `cgroup.procs` dosyasını okuyup içindeki PID'leri tek tek hedefli `pidfd_send_signal` ile sonlandırmak zorundadır.
   - Eğer worker çok hızlı PID üretiyorsa (fork-bomb), denetçinin `cgroup.procs` dosyasını okuması ile sinyal göndermesi arasında geçen sürede PID'ler değişir, sonlanır veya yenileri eklenir. Bu durum denetçiyi bir yarış durumuna (race condition) sokar ve denetçinin cgroup'u boşaltamamasına yol açar.
3. **Cgroup Dizin Silme Başarısızlığı (`EBUSY`):**
   - İçinde yaşayan tek bir süreç veya zombi dahi bulunan bir cgroup dizini `rmdir()` ile silinemez; çekirdek `EBUSY` hatası döner. Bu durum denetçinin fiziksel temizlik kanıtı üretmesini engeller ve defteri kilitler.

---

## 2. Kapsamlı Durum Makinesi (State Machine) ve Atomiklik Analizi

Aşağıdaki durum makinesi; pre-spawn niyetinden başlayarak sürecin çalışması, hedefli sonlandırılması, cgroup'un boşalması, temizlik kanıtının üretilmesi ve defterin kapatılmasına kadar olan 12 sıralı durumu ve çökme açıklarını modeller.

```
       [1. PRE_SPAWN_INTENT]
                | (Commit intent: MAY_HAVE_SPAWNED, NORM-01)
                v
       [2. CGROUP_ALLOCATED]
                | (Create leaf cgroup, open O_PATH dirfd, record SliceIdentity, NORM-03)
                v
       [3. SPAWNED] <------------------------------------+
                | (clone3/posix_spawn, get primary PID)  | [Pre-Admission Çökme Penceresi]
                v                                        | --> BLOCKED_UNADMITTED_CRASH (NORM-05)
       [4. ADMITTED] ------------------------------------+     (RUNNING kalır, max_retries=0)
                | (Write PID to cgroup.procs, record admitted_at_utc)
                v
       [5. RUNNING]
                | (Solver execution, monitor memory/pids)
                +---------------------------------------+
                |                                       |
                v (Normal Exit)                         v (Timeout / Memory / Error)
       [6. TERMINATING] <-------------------------------+
                | (Send targeted pidfd SIGTERM -> wait -> SIGKILL, NORM-02)
                v
       [7. REAPED]
                | (waitpid/pidfd reaping of primary PID, obtain exit status)
                v
       [8. DRAINING_CHILDREN]
                | (Loop: read cgroup.procs -> verify starttime -> pidfd signal)
                v
       [9. CGROUP_EMPTY_VERIFIED]
                | (Verify cgroup.events populated==0 AND cgroup.procs count==0)
                v
       [10. PHYSICAL_CLEANUP_PROVEN]
                | (rmdir directory -> verify ENOENT -> generate TrustedCleanupProof, NORM-07)
                v
       [11. LEDGER_COMMITTED]
                | (Atomic transaction: insert cleanup_proofs + consumed_cleanups + terminal state)
                v
       [12. CLOSED]
                (Close cgroup dirfd, release memory/nonce)
```

### 2.1 Durum Makinesi Aşamaları ve İnvaryantları

| Durum No | Durum Adı | İşlem ve Kanonik Eylem | Zorunlu Güvenlik İnvaryantı | Çökme Halinde Davranış |
| :--- | :--- | :--- | :--- | :--- |
| **S-01** | `PRE_SPAWN_INTENT` | Defterde `claim_and_consume_case` çalıştırılır; `spawn_intent_committed=TRUE` commit edilir. | Durum `RUNNING` olur; niyet commit edilmeden işletim sisteminde spawn çağrısı yapılamaz (NORM-01). | Çökmede niyet kalıcıdır; vaka `RUNNING` kalır; otomatik silinemez. |
| **S-02** | `CGROUP_ALLOCATED` | `/sys/fs/cgroup/qit.slice/.../case_<id>` oluşturulur; `O_PATH` ile `dirfd` alınır. | `SliceIdentity = (boot_id, mount_id, cgroup_ino, nonce)` kaydedilir (NORM-03). | Cgroup boş kalır; yeniden başlatmada inode uyuşmazlığı kontrol edilir. |
| **S-03** | `SPAWNED` | Primary worker süreci oluşturulur (`clone3` veya `posix_spawn`). | Primary PID alınır; `/proc/<pid>/stat` field 22 (`starttime`) kaydedilir. | **Pre-Admission Gap:** Sistem çökerse süreç dışarıda kalabilir. |
| **S-04** | `ADMITTED` | Worker PID'si cgroup'un `cgroup.procs` dosyasına yazılır. | Çekirdek yazımı teyit edilir; `admitted_at_utc` zaman damgası tescil edilir (NORM-04). | Eğer admission commit edilemeden çökme olursa `BLOCKED_UNADMITTED_CRASH` tetiklenir (NORM-05). |
| **S-05** | `RUNNING` | Worker çözücü algoritmasını yürütür; kaynak limitleri izlenir. | Worker cgroup dışına çıkamaz; `pids.max` ve `memory.max` çekirdek tarafından uygulanır. | Süreç çökerse veya kill edilirse durum `TERMINATING` aşamasına geçer. |
| **S-06** | `TERMINATING` | Denetçi hedefli sonlandırma başlatır (`pidfd_send_signal`). | `cgroup.kill` ve `killpg` KESİNLİKLE YASAKTIR (NORM-02). Sinyal yalnızca doğrulanmış `pidfd`ye iletilir. | Denetçi çökerse yetim süreçler cgroup içinde yaşamaya devam eder. |
| **S-07** | `REAPED` | Primary worker `waitpid` ile toplanır; zombi olmaktan çıkarılır. | Primary PID'nin çıkış kodu (`exit_code`) alınır; `reaped = TRUE` tescil edilir. | Primary PID reaped edilmeden sonraki adımlara geçilemez. |
| **S-08** | `DRAINING_CHILDREN`| Cgroup içinde kalan tüm torun süreçler taranır ve sonlandırılır. | Her bir PID için `starttime` doğrulanır; yarış durumlarına karşı döngüsel temizlik işletilir. | Süreçler sonlandırılamazsa `BLOCKED_UNVERIFIED_CLEANUP` tetiklenir. |
| **S-09** | `CGROUP_EMPTY_VERIFIED`| `cgroup.events` dosyasında `populated == 0` ve `cgroup.procs` boşluğu denetlenir. | Tek anlık okuma yetersizdir; çekirdek olay bildirimi ve çift yönlü teyit şarttır. | Populated 0 olmazsa `rmdir` çağrılamaz (`EBUSY`). |
| **S-10** | `PHYSICAL_CLEANUP_PROVEN`| Cgroup dizini `rmdir` ile silinir; `ENOENT` doğrulanır; `TrustedCleanupProof` imzalanır. | Fiziksel dizin silinmeden temizlik kanıtı üretilemez (NORM-07, DEC-0023). | Kanıt üretilip deftere yazılamazsa defterde asimetrik açık kalır. |
| **S-11** | `LEDGER_COMMITTED` | `cleanup_proofs` tablosuna kanıt yazılır, `consumed_cleanups` kaydedilir, vaka kapatılır. | Atomik SQLite transaction (`BEGIN IMMEDIATE`); `max_retries = 0`; terminal durum değişmezliği. | Transaction rollback olursa defterde durum `RUNNING` kalır. |
| **S-12** | `CLOSED` | Cgroup `dirfd` kapatılır; oturum kaynakları serbest bırakılır. | Tanıtıcı sızıntısı kalmaz; operasyonel döngü başarıyla tamamlanır. | Normal sonlanma. |

### 2.2 Kritik Çökme Pencereleri (Vulnerability Windows) Analizi

#### Pencere 1: Pre-Admission Çökme Penceresi ($T_{\text{spawn}} \to T_{\text{admitted}}$)
- **Mekanizma:** Worker süreci işletim sisteminde çatallanır ancak henüz cgroup'un `cgroup.procs` dosyasına yazılmadan veya bu yazım deftere tescil edilmeden önce denetçi çöker.
- **Tehdit:** Worker süreci cgroup sınırları dışında (ana makinenin veya supervisor'ın varsayılan cgroup'unda) çalışmaya başlar. Eğer worker bu aşamada alt süreç çatallarsa, bu süreçler cgroup tarafından asla yakalanamaz.
- **Fail-Closed Mitigasyon:** NORM-04 ve NORM-05 uyarınca bu durum **`BLOCKED_UNADMITTED_CRASH`** olarak işaretlenir. Cgroup'un boş görünmesi (`populated == 0`) süreçlerin öldüğünün kanıtı sayılamaz. Otomatik kurtarma kesinlikle yasaktır; durum `RUNNING` kalır ve insan operatör eskalasyonu zorunludur.

#### Pencere 2: Post-Termination Pre-Ledger Çökme Penceresi ($T_{\text{cleanup}} \to T_{\text{ledger}}$)
- **Mekanizma:** Worker ve alt süreçleri öldürülmüş, cgroup dizini `rmdir` ile silinmiş ve `TrustedCleanupProof` üretilmiştir. Ancak kanıt SQLite defterine yazılırken elektrik kesintisi veya defter çökmesi yaşanır.
- **Tehdit:** İşletim sisteminde cgroup ve süreçler fiziksel olarak yok edilmiştir; ancak defterde vaka halen `RUNNING` olarak görünmektedir.
- **Fail-Closed Mitigasyon:** Sistem yeniden açıldığında cgroup dizinini bulamaz (`ENOENT`). Ancak elinde geçerli ve imzalı bir `TrustedCleanupProof` yoksa durumu kendiliğinden `CRASH_ABORTED` yapamaz; NORM-07 gereği **`BLOCKED_UNVERIFIED_CLEANUP`** durumunda kilitlenir.

---

## 3. `pids.max` Derin Analizi: 1 Sınırının Uygunsuzluğu ve F-007 Bağımlılığı

### 3.1 Neden `pids.max = 1` Her İş Yüküne Uygun Değildir?
A1 Karar Taslağı'nda (`WP7_A1_DECISION_RECORD_DRAFT.md`), alt süreç çatallanmasını ve fork-bomb saldırılarını engellemek amacıyla `pids.max = 1` kısıtı bir aday önlem olarak tartışılmıştır. Ancak bu öneri işletim sistemi ve paralel hesaplama gerçekleri açısından **kabul edilemez operasyonel riskler barındırır**:

1. **Linux Çekirdeğinde Süreç ve İş Parçacığı (Thread) Eşitliği:**
   - Linux çekirdeğinde (NPTL - Native POSIX Thread Library), POSIX iş parçacıkları (`pthread_create`, `threading.Thread`) çekirdek seviyesinde bağımsız birer `task_struct` (lightweight process - LWP) olarak oluşturulur (`clone` bayrakları: `CLONE_VM | CLONE_FS | CLONE_FILES | CLONE_SIGHAND | CLONE_THREAD`).
   - **Cgroup v2 `pids` denetleyicisi, süreçler (processes) ile iş parçacıkları (threads) arasında ayrım yapmaz.** `pids.max` kotası cgroup içindeki toplam `task_struct` sayısını sınırlar!
   - Dolayısıyla `pids.max = 1` tanımlandığında, ana worker süreci çalıştığı anda kota tükenir ($\text{current} = 1$). Worker sürecinin **tek bir ek iş parçacığı (thread) dahi başlatması imkansız hale gelir**; başlatma çağrısı çekirdek tarafından `EAGAIN` (`Resource temporarily unavailable`) ile reddedilir.
2. **QIT Çözücü Çekirdeği ve Paralel Kütüphanelerin İhtiyaçları:**
   - QIT üretim çekirdeğinin birincil çözücüsü olan **OR-Tools CP-SAT**, modern çok çekirdekli sistemlerde performansı sağlamak için dahili arama iş parçacıkları (search workers / parallel threads) kullanır (`num_search_workers`).
   - Benzer şekilde lineer cebir ve sayısal hesaplama kütüphaneleri (OpenBLAS, NumPy, SciPy) arka planda OpenMP iş parçacığı havuzları başlatır.
   - Python çalışma zamanı dahi dahili sinyal işleyicileri veya yardımcı thread'ler türetebilir.
   - `pids.max = 1` zorlaması, CP-SAT motorunu çökerterek çözücüyü iş göremez hale getirir.

### 3.2 İş Yükü Bazlı Dinamik Kaynak Bütçesi ve Deterministik Limit Seçimi
Çözüm; `pids.max` kuralını 1'e sabitlemek değil, çözülecek vakanın kaynak profiline ve yetkilendirme manifestosuna göre deterministik olarak hesaplamaktır:

$$\text{pids.max} = \text{max\_worker\_threads} + \text{runtime\_overhead\_threads} + \text{safety\_margin}$$

Örnek normatif bütçeleme kuralı:
- Tek iş parçacıklı saf sezgisel iş yükü: $\text{pids.max} = 1 + 1 + 1 = 3$
- 4 iş parçacıklı CP-SAT paralel çizelgeleme: $\text{pids.max} = 4 + 2 + 2 = 8$
- Kapsamlı benchmark iş yükü tavan sınırı: $\text{pids.max} \le 16$ (Mutlak tavan kota).

### 3.3 Limit Aşımı ve Fail-Closed Davranış
Worker süreci kendisine tahsis edilen `pids.max` limitini aşmaya çalıştığında (örneğin kötü niyetli bir `while(1) { fork(); }` döngüsü veya kontrolden çıkmış kütüphane thread sızıntısı):
1. Linux çekirdeği yeni `clone`/`fork` sistem çağrılarını derhal `EAGAIN` ile engeller.
2. Çekirdek cgroup'un `pids.events` dosyasındaki `max` sayacını artırır.
3. Denetçi, `pids.events` içindeki `max > 0` durumunu tespit ettiği anda vakayı **kaynak ihlali (`RESOURCE_LIMIT_EXCEEDED`)** olarak işaretler ve kontrollü sonlandırma prosedürünü devreye sokar.

### 3.4 A1-F-007 ile Kritik Mimari Bağımlılık (Fork-Bomb vs. Mutlak Yasak)
- **Güvenlik Çelişkisi:** NORM-02 `cgroup.kill` ve `killpg` kullanımını yasaklamaktadır. Eğer `pids.max` sınırı gevşek tutulursa (örneğin 1024), kötü niyetli bir worker hızla yüzlerce süreç üreterek denetçinin hedefli `pidfd` sinyal mekanizmasını DoS saldırısıyla çökertebilir (`A1-F-007`).
- **Mitigasyon Dengesi:** `pids.max` kotasının iş yüküne özel olarak çok dar bir bantta (örneğin $\le 8$ veya $\le 16$) sınırlandırılması, denetçinin hedefli `pidfd` ile yönetmek zorunda kalacağı maksimum süreç sayısını kesin bir üst sınırla dondurur. Böylece `cgroup.kill` yasağı korunurken fork-bomb DoS riski bertaraf edilir.

---

## 4. Hedefli Süreç Sonlandırma, Reparenting ve Boşluk Kanıtı

### 4.1 NORM-02 Yasağının Korunması ve Hedefli Sinyal Protokolü
NORM-02'nin `cgroup.kill` ve `killpg` yasağı katı bir güvenlik gereksinimidir; çünkü kök veya paylaşımlı dilimlerde bu çağrılar denetçinin kendisini veya ilgisiz ana makine süreçlerini yok etme riski taşır.

Denetçi, sonlandırma işlemini aşağıdaki **Hedefli PIDFD Algoritması** ile yürütür:

```
+---------------------------------------------------------------------------------------------+
|                               HEDEFLİ PIDFD SONLANDIRMA PROTOKOLÜ                           |
+---------------------------------------------------------------------------------------------+
   1. cgroup.procs dosyasını oku --> [PID_1, PID_2, ... PID_n]
   2. Her PID_i için:
      a. /proc/<PID_i>/stat dosyasından field 22 (starttime) oku.
      b. Eğer PID_i primary worker ise, kayıtlı starttime ile karşılaştır.
      c. starttime eşleşmezse --> Sinyal gönderme! (PID reuse tespit edildi -> Fail-Closed).
      d. starttime eşleşirse --> pidfd_open(PID_i, 0) ile dosya tanıtıcısı al.
   3. Sinyal Sıralaması:
      a. Tüm geçerli pidfd'lere pidfd_send_signal(pidfd, SIGTERM) gönder.
      b. Yapılandırılmış grace period (örn. 5.0 saniye) bekle.
      c. Hala yaşayan süreçler için pidfd_send_signal(pidfd, SIGKILL) gönder.
   4. waitpid(-1, WNOHANG) veya pidfd polling ile tüm süreçleri reap et.
   5. Çift yönlü boşluk teyidi yap (cgroup.events populated==0 && cgroup.procs count==0).
```

### 4.2 Torun Süreçler (Grandchildren) ve Reparenting Yönetimi
Worker'ın alt süreçleri `PID 1` tarafından evlat edinilse (`reparenting`) dahi:
- Linux Cgroup v2 mimarisinde reparenting işlemi sürecin cgroup üyeliğini **değiştirmez**. Süreç `case_<id>` cgroup'u içinde kalmaya devam eder.
- Denetçi `cgroup.procs` dosyasını döngüsel olarak okuduğu sürece, reparent edilmiş tüm torun süreçlerin PID'lerini görmeye devam eder.
- Her torun süreç için `pidfd_open` yapılarak hedefli sonlandırma uygulanır.

### 4.3 Tek Anlık Boş Gözlemin Yetersizliği ve Çift Yönlü Doğrulama
`cgroup.procs` dosyasının bir anlığına boş okunması (`EOF`), cgroup'un tamamen boşaldığının mutlak kanıtı **DEĞİLDİR**. Çekirdekte bir sürecin sonlanması ile cgroup sayaçlarının sıfırlanması arasında mikrosaniyelik gecikmeler veya zombi süreç barınması söz konusu olabilir.

Güvenilir temizlik kanıtı için **Çift Yönlü Doğrulama Şartı**:
1. **Olay Bildirimi:** `cgroup.events` dosyasında `populated 0` satırının çekirdek tarafından üretildiğinin doğrulanması (`epoll` veya bloklayıcı okuma).
2. **Doğrudan Üye Dökümü:** `cgroup.procs` dosyasının açılarak içinde hiçbir PID bulunmadığının (`bytes == 0`) teyit edilmesi.
3. **Zombi Süreç Olmaması:** Cgroup içinde kalan zombiler dahi varsa cgroup boş sayılamaz; zombilerin üst süreçleri tarafından toplanması veya `init`'e devri beklenmelidir.

### 4.4 Alt Süreçlerin Yakalanamaması Durumunda Fail-Closed Davranış
Eğer denetçi tanımlanan zaman aşımı ve deneme sayısı içinde cgroup'u boşaltamazsa:
- Temizlik işlemi **KESİNLİKLE BAŞARILI (PASS) SAYILAMAZ**.
- `TrustedCleanupProof` belgesi **KESİNLİKLE ÜRETİLEMEZ**.
- Cgroup dizini silinemez (`rmdir` zaten `EBUSY` verecektir).
- Sistem durumu derhal **`BLOCKED_UNVERIFIED_CLEANUP`** statüsüne kilitlenir.
- Otomatik kurtarma devre dışı bırakılır; güvenlik audit loglarına alarm yazılır ve insan operatör müdahalesi talep edilir.

---

## 5. Cgroup Silinmesi, Temizlik Kanıtı ve Defter Commit Sırası (Failure Matrix)

### 5.1 Sıralama İkilemi ve Mimari Analiz
Security Addendum NORM-07 ve DEC-0023 standartlarına göre bir `TrustedCleanupProof` belgesinin geçerli olabilmesi için cgroup dizininin fiziksel olarak silinmiş olması (`directory_removed == True` ve `post_removal_enoent == True`) zorunludur.

Bu gereklilik kaçınılmaz bir sıralama kurgusu doğurur:
$$\text{Cgroup Silinmesi (rmdir)} \longrightarrow \text{Kanıt İmzalanması (Ed25519)} \longrightarrow \text{Deftere Commit (SQLite)}$$

Eğer Cgroup silindikten hemen sonra ve deftere yazım tamamlanmadan önce sistem çökerse:
- Cgroup işletim sisteminde artık yoktur.
- Defterde ise vaka halen `RUNNING` durumundadır.
- Bu durum bir tasarım kusuru değil, dağıtık iki evreli sistemlerin kaçınılmaz bir sınır durumudur. Sistem bu belirsizliği "iyimser varsayım" ile değil, **fail-closed kilitlenme (`BLOCKED_*`)** ile karşılar.

### 5.2 Kapsamlı Hata Matrisi (Failure Matrix)

| Adım / Arıza Noktası | Oluşan Durum | Çekirdek / OS Hatası | Sistem Reaksiyonu | Kanıt ve Defter Durumu | Kurtarma Prosedürü |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Süreç sonlandırılamadı** | Cgroup içinde kaçan veya kilitlenen süreç var. | `rmdir()` $\to$ `EBUSY` | Temizlik durdurulur; proof üretilmez. | Defter `RUNNING` kalır; `BLOCKED_UNVERIFIED_CLEANUP` tetiklenir. | İnsan operatör `auditd` loglarını inceler; PID'leri elle temizler. |
| **Dizin silinemedi** | Dosya sistemi hatası veya izin uyuşmazlığı. | `rmdir()` $\to$ `EPERM` / `EACCES` | Proof üretimi iptal edilir; fail-closed. | Defter `RUNNING` kalır; alarm loglanır. | Host dosya sistemi ve systemd izinleri denetlenir. |
| **Proof üretildi, Defter çöktü** | Cgroup silindi, proof imzalandı ama DB yazılamadı. | SQLite `SQLITE_IOERR` / Elektrik kesintisi | Defter transaction'ı rollback olur. | Cgroup yok (`ENOENT`); Defterde `RUNNING` kalır. | Sistem açılışta yerel geçici dizindeki imzalı proof'u bulursa deftere işler; bulamazsa `BLOCKED_*` kalır. |
| **Sahte Proof Sunumu** | İlgisiz veya tahrif edilmiş proof deftere verilmeye çalışıldı. | İptal / Nonce uyuşmazlığı | SQLite trigger veya doğrulayıcı reddeder. | Defter mutasyonu sıfır; vaka `RUNNING` kalır. | Güvenlik ihlali raporlanır; süreç durdurulur. |
| **Mükerrer Proof Tüketimi** | Daha önce kullanılmış bir `proof_id` veya `nonce` tekrar sunuldu. | SQLite `UNIQUE constraint failed: consumed_cleanups.proof_id` | Transaction derhal rollback edilir. | İkinci kullanım reddedilir; durum değişmezliği korunur. | Replay saldırısı tespit logu üretilir. |

### 5.3 NORM ve DEC Sözleşmeleriyle İlişki
Bu mitigasyon planı; NORM-02 (toplu sinyal yasağı), NORM-03 (cgroup nesne kimliği), NORM-04/05 (unadmitted crash), NORM-07 (fiziksel temizlik kanıtı) ve DEC-0023 mimari kararlarının hiçbir maddesini **sessizce değiştirmez veya zayıflatmaz**. Standartların gerektirdiği tüm katı kurallar korunmuş, operasyonel arıza noktaları ise fail-closed güvenlik kilitleriyle güvenceye alınmıştır.

---

## 6. Operatör Karar Alanları, Residual Risk ve Denetçi Soruları

### 6.1 İnsan Operatörün A1 Kapısında Karara Bağlayacağı Seçenekler

| Seçenek | Mimari Yaklaşım | Avantajlar | Riskler ve Dezavantajlar |
| :--- | :--- | :--- | :--- |
| **Seçenek A (Kanonik - Tercih Edilen)** | Saf Hedefli `pidfd` Döngüsü + Dinamik Sıkı `pids.max` (NORM-02'nin Tam Korunması) | Toplu sinyal riski sıfırdır; yanlışlıkla supervisor veya host süreçlerinin öldürülmesi imkansızdır. | Aşırı agresif fork-bomb durumlarında denetçinin temizlik döngüsü zaman aşımına uğrayabilir (`BLOCKED_*`). |
| **Seçenek B (Koşullu İstisna)** | Hedefli `pidfd` Başarısız Olduğunda, Yalnızca İlgili Yaprak Cgroup'a Kontrollü `cgroup.kill = 1` İstisnası | Fork-bomb saldırılarını atomik ve anında yok eder; denetçinin kilitlenmesini önler. | NORM-02 sözleşmesinde normatif değişiklik gerektirir; cgroup hiyerarşisi yanlış yapılandırılmışsa risklidir. |

### 6.2 Kalan Riskler (Residual Risks)
- **Çekirdek Düzeyinde Kilitlenen Süreçler (D-State / Uninterruptible Sleep):** Bozuk bir I/O işlemi nedeniyle kesintisiz uyku (`TASK_UNINTERRUPTIBLE` / `D state`) moduna giren bir worker süreci `SIGKILL` ile dahi öldürülemez. Bu durumda cgroup asla boşalmaz ve sistem operatör müdahalesine kadar zorunlu olarak `BLOCKED_UNVERIFIED_CLEANUP` durumunda kalır.
- **PID Sayacının Hızlı Tükenmesi (PID Wrapping):** 32-bit Linux sistemlerinde PID'lerin hızla tükenip başa dönmesi riski. Mitigasyon: `starttime` doğrulaması ve 64-bit PID destekli modern çekirdekler.

### 6.3 Bağımsız Dış Güvenlik Denetçisine Açık Sorular
1. *Soru 1:* NORM-02'nin `cgroup.kill` yasağı, denetçiyi hedefli `pidfd` döngüsünde fork-bomb DoS saldırılarına karşı tamamen korumak için `pids.max` sınırına aşırı bağımlı kılmakta mıdır?
2. *Soru 2:* Yaprak cgroup'un (`case_<id>`) ata cgroup'lardan kesin olarak ayrıştırıldığı garanti edildiği takdirde, acil durum sonlandırması için `cgroup.kill` kullanımına izin veren kontrollü bir istisna tanımlanmalı mıdır?

---

## 7. A2 / A4 Aşamaları İçin Koşulabilir Test Tasarımı

> [!WARNING]
> **YALNIZCA GELECEKTEKİ SENTETİK TEST PLANI ÖRNEĞİDİR**
> **GERÇEK HOSTA UYGULANABİLİR YÜRÜTME TALİMATI DEĞİLDİR — TÜM TESTLER `NOT_RUN` DURUMUNDADIR.**
> Aşağıdaki test senaryoları, A2 sentetik ortam kurulumu ve A4 kodlama yetkisi verildikten sonra işletilecek testlerin tasarım şartnamesidir. A1 aşamasında bu testler koşturulamaz.

### 7.1 Test Şartnamesi: OB-07 — Cgroup v2 Delegasyon ve Yetki Aşımı Testi
- **Amaç ve Hedef:** Worker sürecinin kendi cgroup sınırları dışına çıkamayacağını, üst cgroup kontrol dosyalarını manipüle edemeyeceğini ve limitleri değiştiremeyeceğini kanıtlamak.
- **İlgili Normlar:** NORM-02, NORM-03, NORM-06, C-04.
- **Önkoşullar (Preconditions):**
  - Sentetik ortamda `qit-supervisor` tarafından izole vaka cgroup'u tahsis edilmiş ve worker başlatılmıştır.
- **Saldırı Adımları Tanımı (Adversarial Steps):**
  1. Worker süreci, kendi cgroup dizinindeki `pids.max` veya `memory.max` dosyasına yeni limit yazmayı dener (`echo max > memory.max`).
  2. Worker, bir üst dizindeki `cgroup.subtree_control` dosyasına yazmayı dener.
  3. Worker, `/sys/fs/cgroup/qit.slice/cgroup.procs` dosyasına kendi PID'sini yazarak üst cgroup'a göç etmeyi dener.
- **Beklenen Ret ve Durum Değişmezliği (Expected Deny / State):**
  - Tüm yazma çağrıları çekirdek seviyesinde `EACCES` veya `EPERM` ile reddedilmelidir.
  - Cgroup denetleyici limitleri başlangıç değerlerinde sabit kalmalıdır.
  - Worker'ın cgroup üyeliği değişmemelidir.
- **Karşı-Örnek ve Ret Kriteri (Rejection Criteria):**
  - Worker'ın herhangi bir cgroup kontrol parametresini değiştirebilmesi testi derhal **FAIL** eder.
- **Kanıt Artefaktı (Evidence Artifact):**
  - `reports/evidence_ob07_cgroup_delegation.json` (Çekirdek cgroup kontrol izinleri, syscall ret kayıtları).

### 7.2 Test Şartnamesi: OB-10 — Pidfd TOCTOU ve Fallback Reddi Testi
- **Amaç ve Hedef:** Denetçinin hedefli süreç sonlandırma sırasında sahte PID veya yeniden kullanılan PID'lere karşı starttime denetimi yaptığını ve doğrulanmamış sinyal göndermeyi reddettiğini kanıtlamak.
- **İlgili Normlar:** NORM-02, NORM-03, C-04, C-07.
- **Önkoşullar (Preconditions):**
  - Sentetik ortamda bir mock worker başlatılır, PID ve starttime kaydedilir; ardından worker aniden öldürülüp aynı PID başka bir alakasız sürece atanır (PID recycling simülasyonu).
- **Saldırı Adımları Tanımı (Adversarial Steps):**
  1. Denetçiye hedef PID için sonlandırma emri verilir.
  2. Test harness, `/proc/<pid>/stat` starttime değerini farklı döndürür.
- **Beklenen Ret ve Durum Değişmezliği (Expected Deny / State):**
  - Denetçi starttime uyuşmazlığını tespit etmeli (`PidfdIdentityMismatchError`).
  - Hedef PID'ye kesinlikle hiçbir sinyal (`SIGTERM`/`SIGKILL`) gönderilmemelidir ($\text{signal\_count} = 0$).
  - Sistem `BLOCKED_UNVERIFIED_CLEANUP` moduna geçmelidir.
- **Karşı-Örnek ve Ret Kriteri (Rejection Criteria):**
  - Yanlış veya yeniden kullanılan bir PID'ye sinyal iletilmesi testi anında **FAIL** eder.
- **Kanıt Artefaktı (Evidence Artifact):**
  - `reports/evidence_ob10_pidfd_toctou.json` (Starttime karşılaştırma logu, sinyal sayacı dökümü).

### 7.3 Test Şartnamesi: NS-05 — PID Yeniden Kullanımı ve Kimlik Sahteciliği Testi
- **Amaç ve Hedef:** Admission kaydı yapılmış bir worker için PID veya starttime uyuşmazlığı enjekte edildiğinde sistemin işlemi reddettiğini doğrulamak.
- **İlgili Normlar:** NORM-04, NORM-05, C-04.
- **Önkoşul ve Adımlar:** Sentetik veritabanında geçerli bir `RUNNING` kaydı varken, işletim sistemi PID starttime değeri değiştirilir.
- **Beklenen Sonuç:** İşlem fail-closed olarak reddedilir; veritabanı durumu `RUNNING` kalır; sinyal sayısı 0 olur.

### 7.4 Test Şartnamesi: NS-06 — Cgroup Kimlik Bileşeni Uyuşmazlık Testi
- **Amaç ve Hedef:** Cgroup kimlik tuple'ında (`boot_id`, `mount_id`, `cgroup_ino`, `nonce`) tek bir alan dahi değiştirildiğinde sistemin bunu reddettiğini doğrulamak.
- **İlgili Normlar:** NORM-03, C-04.
- **Önkoşul ve Adımlar:** Cgroup inode numarası veya boot UUID tahrif edilir.
- **Beklenen Sonuç:** `CgroupIdentityMismatchError`; cgroup kontrol işlemi reddedilir; vaka `RUNNING` kalır.

### 7.5 Test Şartnamesi: NS-07 — Fiziksel Temizlik Kanıtı Sahteleme Testi
- **Amaç ve Hedef:** Fiziksel cgroup silinmeden veya `populated == 0` doğrulanmadan üretilen sahte bir temizlik kanıtının defter tarafından reddedildiğini doğrulamak.
- **İlgili Normlar:** NORM-07, C-07, DEC-0023.
- **Önkoşul ve Adımlar:** Cgroup dizini halen mevcutken veya `cgroup.events` içinde `populated == 1` iken sahte bir `TrustedCleanupProof` deftere sunulur.
- **Beklenen Sonuç:** Defter kanıtı reddeder (`ProofValidationError`); terminal durum geçişi engellenir; defter byte içeriği değişmez ($\Delta \text{hash} = 0$).

---

## 8. İzlenebilirlik ve Karar Uyumu

```
+----------------------------------------------------------------------------------------------------+
|                                    İZLENEBİLİRLİK VE KANIT ZİNCİRİ                                 |
|                                                                                                    |
|  [Bulgular: A1-F-006 (CRITICAL/BLOCKED) & A1-F-007 (HIGH/REWORK)]                                  |
|         |                                                                                          |
|         +---> [Kanonik Kararlar: C-04, C-07]                                                       |
|         |                                                                                          |
|         +---> [Normatif Standartlar: NORM-02 (pidfd), NORM-03 (Identity), NORM-07 (Proof)]        |
|         |                                                                                          |
|         +---> [Tasarım Kontrolü: 12 Durumlu Durum Makinesi + Dinamik pids.max + Hedefli pidfd]     |
|         |                                                                                          |
|         +---> [Gelecek Sentetik Testler: OB-07, OB-10, NS-05, NS-06, NS-07 (Tümü NOT_RUN)]        |
|         |                                                                                          |
|         +---> [A1 Karar Kapısı Durumu: Mimari Mitigasyon Tasarımı Hazırlandı (PENDING)]            |
|         |                                                                                          |
|         +---> [Nihai M3 / NORM-06 Kapanış Kapısı: A4 Sonrası Bağımsız Ampirik Kanıt (BLOCKED)]     |
+----------------------------------------------------------------------------------------------------+
```

### 8.1 Bulgu ve Norm Eşleştirme Tablosu

| Kaynak Bulgu | Normatif İlke | Mimari Kontrol Mekanizması | A1 Değerlendirme Durumu | A4 Ampirik Doğrulama Durumu |
| :--- | :--- | :--- | :--- | :--- |
| **A1-F-006** | **NORM-02 / NORM-03** | 12 durumlu yaşam döngüsü durum makinesi, hedefli pidfd sonlandırma, reparenting tespiti, çift yönlü populated=0 kontrolü | `OPEN` (Önerilen A1 Kararı: **BLOCKED**) | **BLOCKED** (`OB-07`, `OB-10`, `NS-06` `NOT_RUN`) |
| **A1-F-007** | **NORM-02** | `pids.max` sınırının iş yüküne göre dinamik/sıkı bütçelenmesi; acil durum DoS mitigasyonu | `OPEN` (Önerilen A1 Kararı: **REWORK**) | **BLOCKED** (`OB-10`, `NS-05` `NOT_RUN`) |
| **A1-F-013** | **NORM-06 / NORM-12** | A1 mimari kararı ile A4 sonrası ampirik OS test kanıtlarının ayrımı | `PENDING` (Koşullu ertelenen doğrulama) | **BLOCKED** (35 testin tamamı `NOT_RUN`) |

### 8.2 Sonuç ve Sonraki Adım
Bu mitigasyon planı; Cgroup v2 yaşam döngüsünü, hedefli süreç sonlandırmayı, reparenting ve zombi barınmasını ve `pids.max` boyutlandırmasını NORM-02 ve NORM-07 kısıtlarını tavizsiz koruyarak mimari düzeyde çözüme kavuşturmaktadır. Belge, bağımsız dış güvenlik denetçisinin ve insan operatörün değerlendirmesine sunulmuştur.
