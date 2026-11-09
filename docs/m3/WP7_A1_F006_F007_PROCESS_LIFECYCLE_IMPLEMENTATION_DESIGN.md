# WP7 A1 — A1-F-006 ve A1-F-007 Süreç Yaşam Döngüsü ve Fork-Bomb Dayanıklılığı Uygulanabilir Teknik Çözüm Tasarımı

**Belge Kimliği:** `docs/m3/WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md`
**Statü:** `PENDING` Mimari Mitigasyon ve Teknik Çözüm Tasarımı — Yalnızca Dokümantasyon
**Hedef Güvenlik Bulguları:**
- `A1-F-006` (CRITICAL / BLOCKED) — Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)
- `A1-F-007` (HIGH / REWORK) — Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb ile Hizmet Engelleme (DoS)
**İlgili Güvenlik Bulguları:**
- `A1-F-008` (HIGH / REWORK) — Çok İş Parçacıklı Ortamda FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı
- `A1-F-009` (HIGH / REWORK) — Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi
- `A1-F-010` (HIGH / REWORK) — Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi (Deadlock)
- `A1-F-011` (HIGH / REWORK) — Konteynerize Ortamda Sabit `boot_id` ve PID Yeniden Kullanımı
- `A1-F-013` (CRITICAL / NEEDS_EVIDENCE) — Ampirik İşletim Sistemi Sınırı ve Yetenek (Capability) Kanıtı Yokluğu
**İlgili Kararlar ve Normlar:** C-04, C-07; NORM-01, NORM-02, NORM-03, NORM-04, NORM-05, NORM-06, NORM-07, NORM-08, NORM-11, NORM-12; DEC-0023, DEC-0024, DEC-0025, DEC-0026; OB-07, OB-10; NS-05, NS-06, NS-07; REWORK-02
**Otorite ve Dayanak:** Bu belge; QIT GitHub Issue #123 gereksinimleri, QIT M3/WP7 Karşıt Güvenlik İncelemesi ([`WP7_A1_ADVERSARIAL_REVIEW.md`](WP7_A1_ADVERSARIAL_REVIEW.md)), Güvenlik Bulguları Kayıt Kütüğü ([`WP7_A1_FINDINGS_REGISTER.md`](WP7_A1_FINDINGS_REGISTER.md)), İç Teknik Ön Denetim Raporu ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) §2.3, REWORK-02), Bağımsız Dış Denetçi Delta ve Karar Matrisi ([`WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`](WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md) §2 F-006/007, §4.2) ve önceki F-006 mitigasyon planı ([`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md)) doğrultusunda hazırlanmış resmi teknik çözüm tasarımıdır.

---

> [!CAUTION]
> **Önemli Güvenlik Sınırı ve Yetki Bildirimi:**
> 1. Bu belge **A1 veya A2 kararlarının resmi kabulü (ACCEPT) veya yetkilendirilmesi (AUTHORIZED) DEĞİLDİR**. Bağımsız dış güvenlik denetimi ve insan operatör onayının yerine geçmez.
> 2. Bu belge; Linux çekirdeği cgroup v2 denetleyicileri, systemd kaynak delegasyonu, süreç yönetim politikaları, SQLite veritabanı şeması veya çekirdek parametreleri üzerinde **hiçbir doğrudan değişiklik yapmaz ve çalıştırmaz**.
> 3. Kodlama, yazılım yaması uygulama, test çalıştırma, canlı sistem yapılandırması veya üretim kurtarma (production recovery) icrası **KESİNLİKLE YOKTUR**.
> 4. `A1-F-006` bulgusunun durumu `OPEN` kalır ve önerilen A1 kararı `BLOCKED` statüsündedir; `A1-F-007` durumu `OPEN` ve önerilen kararı `REWORK` statüsündedir.
> 5. `A1-F-013` ilkesi uyarınca, A1 aşamasında işletim sistemi negatif testlerinin koşulması yasaktır; tüm ampirik testler A2/A4 sentetik ortamına ertelenmiştir ve şu anda **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler tamamlanmadan ampirik olarak PASS sayılamaz ve nihai M3 / NORM-06 kapısı ile kurtarma mekanizmaları peşinen açılamaz (**`BLOCKED`**).
> 6. Hassas `DEC-0025` yerel girdisi ve gerçek yetkilendirme anahtarları `UNVERIFIED_LOCAL_INPUT` statüsündedir; dokunulmamış, okunmamış, kopyalanmamış ve loglanmamıştır.

---

## 1. Kanonik Gereksinimler ve Mevcut Gerçek Kod Haritası (Salt-Okunur İnceleme)

### 1.1 Kanonik Dokümantasyon Gereksinimleri ve Normatif Kısıtlar
Milestone M3 / WP7 güvenlik sözleşmelerinde süreç yaşam döngüsü, cgroup izolasyonu ve hedefli süreç sonlandırma için tanımlanan bağlayıcı kurallar şunlardır:

1. **NORM-01 (Pre-Spawn Intent Persistence):** Supervisor, `subprocess.Popen` veya herhangi bir spawn sistem çağrısı yapmadan önce dayanıklı SQLite defterine `spawn_intent_committed = TRUE` durumunu commit etmek zorundadır. Niyetsiz süreç doğurma kesinlikle yasaktır.
2. **NORM-02 (Prohibition of Indiscriminate Signals):** Süreçlere sinyal iletimi münhasıran doğrulanmış `pidfd` dosya tanıtıcıları ve `/proc/<pid>/stat` field 22 `starttime` eşleşmesi üzerinden yapılmalıdır. `cgroup.kill` ve `os.killpg` çağrıları Sürüm 1'de **KESİNLİKLE YASAKTIR**.
3. **NORM-03 (Reliable Cgroup Identity Acquisition):** Cgroup nesne kimliği, vaka başlatılmadan önce açık bir dizin dosya tanıtıcısına (`dirfd`, `O_PATH`) bağlanmalı ve `(boot_id, mount_id, cgroup_ino, nonce)` tuple'ı ile mühürlenmelidir.
4. **NORM-04 ve NORM-05 (Pre-Admission Crash Interlock):** Çekirdek cgroup üyeliği tescil edilmeden önce ($T_{\text{admitted}}$ öncesinde) gerçekleşen herhangi bir çökme durumunda sistem fail-closed olarak **`BLOCKED_UNADMITTED_CRASH`** durumuna kilitlenir. Otomatik kurtarma yasaktır; vaka `RUNNING` kalır.
5. **NORM-06 ve NORM-12 (OS Trust Boundary Prerequisite & Recovery Prohibition):** Fiziksel temizlik kanıtı üretimi, doğrulanmış işletim sistemi ayrıcalık ayrımı (ayrı UID/GID, mount namespace veya izole servis) gerektirir. Tek kullanıcılı ana bilgisayar ortamında bant içi otomatik kurtarma tamamen devre dışıdır.
6. **NORM-07 (Fail-Closed Unverified Cleanup Interlock):** Fiziksel cgroup dizini silinmeden (`rmdir`) ve `post_removal_enoent = TRUE` doğrulanmadan geçerli bir `TrustedCleanupProof` üretilemez. Doğrulanamayan durumlarda sistem **`BLOCKED_UNVERIFIED_CLEANUP`** durumuna kilitlenir.
7. **NORM-08 (Monotonic State Integrity & Zero Retries):** `max_retries = 0` kuralı katıdır. Çöken, yetim kalan veya zaman aşımına uğrayan hiçbir vaka otomatik olarak yeniden çalıştırılamaz veya `PENDING` durumuna geri döndürülemez.
8. **NORM-11 (Atomic Token Co-preservation):** Yetkilendirme token tüketimi (`consumed_authorizations`) vaka kabulüyle atomik olarak birleşir; atlatılamaz.

---

### 1.2 Gerçek Kod Tabanı Haritası (Salt-Okunur İnceleme)

QIT deposundaki mevcut süreç yaşam döngüsü, cgroup yönetimi, pidfd sinyalleme ve temizlik akışları incelenmiş; repo-relative dosya ve satır aralıkları doğrulanmıştır:

| Bileşen ve İşlev | İlgili Dosya ve Doğrulanmış Satır Referansı | Mevcut Gerçek Davranış |
| :--- | :--- | :--- |
| **Worker Süreç Başlatma (Spawn)** | [`experiments/m3/cgroup_lifecycle_guard.py#L631-L674`](../../experiments/m3/cgroup_lifecycle_guard.py#L631-L674) | `_spawn_dormant_worker_internal` içinde standart `subprocess.Popen([sys.executable, "-m", "experiments.m3.worker", ...], stdin=PIPE, stdout=PIPE, stderr=PIPE)` çağrılır. `preexec_fn` yoktur; `clone3` yoktur. Süreç Python yorumlayıcısı ile doğrudan ana host ortamında doğar. |
| **Cgroup v2 Dizin Tahsisi** | [`experiments/m3/cgroup_lifecycle_guard.py#L531-L581`](../../experiments/m3/cgroup_lifecycle_guard.py#L531-L581) | `create_slice()`: Delegated kök altında yaprak cgroup (`slice_dir`) oluşturulur; `dirfd` açılır; önceden kalan populated kontrolü yapılır. |
| **Kaynak Limitleri Kurulumu** | [`experiments/m3/cgroup_lifecycle_guard.py#L583-L627`](../../experiments/m3/cgroup_lifecycle_guard.py#L583-L627) | `set_limits()` ve `verify_slice_limits()`: Yalnızca `memory.max` (1024 MiB) ve `memory.swap.max` (0) yazılır ve doğrulanır. **`pids.max` limit ayarı kodda YOKTUR.** |
| **Cgroup'a PID Ekleme ve Doğrulama** | [`experiments/m3/cgroup_lifecycle_guard.py#L676-L706`](../../experiments/m3/cgroup_lifecycle_guard.py#L676-L706) | `attach_and_verify_pid()`: Child süreç `Popen` ile çatallandıktan **sonra** `slice_dir / "cgroup.procs"` dosyasına `pid` yazılır ve geri okunarak üyeliği denetlenir. |
| **Başlatma El Sıkışması (Handshake)** | [`experiments/m3/cgroup_lifecycle_guard.py#L708-L723`](../../experiments/m3/cgroup_lifecycle_guard.py#L708-L723) | `send_start_handshake()`: Worker stdin'ine `"START\n"` yazılır. Worker stdin'den START okuyana kadar blok bekler. |
| **Worker Tarafı Öz-Denetim** | [`experiments/m3/worker.py#L120-L170`](../../experiments/m3/worker.py#L120-L170) | `worker.py`: `sys.stdin.readline()` ile `START` bekler; ardından `/proc/self/cgroup` dosyasını okuyarak yaprak cgroup üyeliğini ve bellek limitlerini doğrular; hata halinde 91 çıkış koduyla kapanır. |
| **Cgroup Kimliği ve Inode Edinimi** | [`experiments/m3/cgroup_lifecycle_guard.py#L306-L330`](../../experiments/m3/cgroup_lifecycle_guard.py#L306-L330), [`benchmark_ledger.py#L1126-L1212`](../../experiments/m3/benchmark_ledger.py#L1126-L1212) | `acquire_cgroup_identity()`: `benchmark_ledger.acquire_kernel_cgroup_identity()` çağrılır; açık `dirfd` üzerinden `fstat` ile `st_ino`, `statvfs` ile `f_fsid`/`mount_id`, `boot_id` ve kriptografik `nonce` tuple'ı üretilir (NORM-03). |
| **Cgroup Olay ve Bellek Telemetrisi** | [`experiments/m3/cgroup_lifecycle_guard.py#L726-L798`](../../experiments/m3/cgroup_lifecycle_guard.py#L726-L798) | `parse_cgroup_events()` (`populated` alanı) ve `parse_memory_events()` (`oom`, `oom_kill` alanları). **`pids.events` ayrıştırması kodda YOKTUR.** |
| **Süreç Başlangıç Zamanı (Starttime)** | [`experiments/m3/cgroup_lifecycle_guard.py#L1074-L1106`](../../experiments/m3/cgroup_lifecycle_guard.py#L1074-L1106) | `get_process_starttime()`: `/proc/<pid>/stat` field 22 (clock ticks since boot) ayrıştırılır; PID reuse tespiti için kullanılır. |
| **Hedefli PIDFD Sinyal İletimi** | [`experiments/m3/cgroup_lifecycle_guard.py#L1009-L1073`](../../experiments/m3/cgroup_lifecycle_guard.py#L1009-L1073), [`#L1107-L1224`](../../experiments/m3/cgroup_lifecycle_guard.py#L1107-L1224) | `safe_signal_process()` ve `signal_admitted_worker()`: `os.pidfd_open(pid, 0)` ile tanıtıcı alınır; `signal.pidfd_send_signal(pfd, sig)` ile iletilir; starttime ve cgroup üyeliği doğrulanır. Raw `os.kill` fallback'i kesinlikle yasaktır. |
| **Cgroup Süreç Sonlandırma** | [`experiments/m3/cgroup_lifecycle_guard.py#L1225-L1280`](../../experiments/m3/cgroup_lifecycle_guard.py#L1225-L1280) | `kill_cgroup_processes()`: Konfigürasyonda `allow_cgroup_kill=True` ise `cgroup.kill` dosyasına `1` yazar; aksi halde yalnızca kayıtlı birincil worker PID'ye `signal_admitted_worker` ile `SIGKILL` gönderir. |
| **Cgroup Boşluk Doğrulaması** | [`experiments/m3/cgroup_lifecycle_guard.py#L1372-L1401`](../../experiments/m3/cgroup_lifecycle_guard.py#L1372-L1401) | `verify_cgroup_empty()`: `cgroup.events` içinde `populated == 0` olana kadar döngüsel olarak bekler. |
| **Doğrudan Çocuk Toplama (Reaping)** | [`experiments/m3/cgroup_lifecycle_guard.py#L1403-L1419`](../../experiments/m3/cgroup_lifecycle_guard.py#L1403-L1419) | `reap_child()`: Yalnızca doğrudan çocuk olan `proc.wait(timeout=...)` çağrılır. Torun süreçleri (grandchildren) toplama yeteneği YOKTUR. |
| **Fiziksel Dizin Temizliği** | [`experiments/m3/cgroup_lifecycle_guard.py#L1421-L1632`](../../experiments/m3/cgroup_lifecycle_guard.py#L1421-L1632) | `verify_and_execute_cleanup()` ve `cleanup_slice()`: `slice_dir.rmdir()` çağrılır; dizinin silindiği (`not slice_dir.exists()`) doğrulanır; `PhysicalCleanupEvidence` üretilir. |
| **Kayıt ve Yetki Tüketimi (Ledger)** | [`experiments/m3/benchmark_ledger.py#L1738-L1850`](../../experiments/m3/benchmark_ledger.py#L1738-L1850) | `claim_and_consume_case`: `spawn_intent_committed = TRUE` commit edilir (NORM-01). |
| **Orphan Kurtarma Kilidi** | [`experiments/m3/benchmark_ledger.py#L2403-L2453`](../../experiments/m3/benchmark_ledger.py#L2403-L2453) | `recover_orphaned_case`: NORM-07 boolean temizlik yasağı ve NORM-12 uyarınca `BlockedUnverifiedCleanupError` fırlatır; fail-closed kilitlenir. |
| **Asimetrik Ed25519 Temizlik Kanıtı** | [`experiments/m3/trusted_cleanup_proof.py`](../../experiments/m3/trusted_cleanup_proof.py) | `TrustedCleanupProof` Ed25519 asimetrik imzalama ve doğrulama motoru (DEC-0023). |
| **Saf Yol ve Kimlik Doğrulayıcılar** | [`experiments/m3/m7_cgroup_path_verifier.py`](../../experiments/m3/m7_cgroup_path_verifier.py), [`m7_credential_verifier.py`](../../experiments/m3/m7_credential_verifier.py) | Saf cgroup v2 yolu ve `/proc/<pid>/status` kimlik doğrulaması (DEC-0026). |

---

### 1.3 Kodda Kesinlikle MEVCUT OLMAYAN Tasarımların Tespiti (No-Ghost-Features)
Güvenlik denetlenebilirliği gereğince, mimari metinlerde veya önceki taslaklarda adı geçen ancak mevcut kod tabanında **henüz kodlanmamış** olan özellikler şunlardır:

1. **`clone3(CLONE_INTO_CGROUP)` Desteği:** `NOT_IMPLEMENTED`. Kodda `clone3` syscall çağrısı, `struct clone_args` tanımı veya `ctypes`/C uzantısı bulunmamaktadır.
2. **Pre-exec Çatallanma Öncesi Boru Senkronizasyonu (Fork-to-Exec Bariyeri):** `NOT_IMPLEMENTED`. Mevcut kodda child süreç `execve` öncesinde işletim sistemi düzeyinde durdurulmaz; Python çalışma zamanı ve `worker.py` modülü cgroup'a eklenmeden önce ana sistemde fiilen başlatılır.
3. **Minimal Harici C Başlatıcı (`qit-launcher`):** `NOT_IMPLEMENTED`. Bağımsız statik C başlatıcı ikilisi veya mimari köprüsü depoda yoktur.
4. **`pids.max` Kaynak Sınırı Kurulumu:** `NOT_IMPLEMENTED`. `cgroup_lifecycle_guard.py` içinde yalnızca `memory.max` ve `memory.swap.max` yazılmaktadır; `pids.max` dosyasına yazma kodu yoktur.
5. **`pids.events` Olay İzleme ve Delta Ayrıştırması:** `NOT_IMPLEMENTED`. Kod tabanında `pids.events` dosyasını okuyan veya `max` sayacı deltasını hesaplayan hiçbir fonksiyon yoktur.
6. **`cgroup.freeze` Denetleyicisi ve `frozen 1` Teyidi:** `NOT_IMPLEMENTED`. `cgroup.freeze` kontrol dosyasına `1` veya `0` yazan ya da `cgroup.events` içinde `frozen` alanını izleyen hiçbir mantık kodlanmamıştır.
7. **Supervisor Child Subreaper (`PR_SET_CHILD_SUBREAPER`):** `NOT_IMPLEMENTED`. Supervisor süreci `prctl` çağrısı yaparak alt süreçlerin torunlarını evlat edinme (reparenting) kancası kurmamaktadır.
8. **İzole PID Namespace (`CLONE_NEWPID`):** `NOT_IMPLEMENTED`. Worker süreçleri ana makinenin ortak PID alanında çatallanmaktadır.
9. **Torun Süreçlerin (Grandchildren) Taranarak Hedefli Sonlandırılması:** `NOT_IMPLEMENTED`. `kill_cgroup_processes()` yalnızca doğrudan birincil worker PID'yi hedefler; `cgroup.procs` içindeki diğer PID'leri döngüyle tarayıp sonlandırmaz.
10. **Açık `dirfd` Üzerinden Dizin Silme (`unlinkat` / `rmdirat`):** `NOT_IMPLEMENTED`. Dizin silme işlemi Python `Path.rmdir()` ile yol dizesi üzerinden yapılmaktadır; pinned `dirfd` üzerinden `unlinkat(..., AT_REMOVEDIR)` çağrısı kodlanmamıştır.

---

## 2. Başlatma Protokolü: `clone3(CLONE_INTO_CGROUP)` vs. Minimal Harici Başlatıcı + Pre-Exec Borusu

### 2.1 Güvenlik Açığı: Fork-to-Exec Pre-Admission Yürütme Penceresi
Mevcut kod tabanındaki en kritik güvenlik zafiyeti, sürecin önce işletim sisteminde serbestçe çatallanıp (`subprocess.Popen`), Python yorumlayıcısının başlatılması, kütüphanelerin yüklenmesi ve ancak `worker.py` içinde stdin okuma adımına gelindiğinde supervisor tarafından `cgroup.procs` dosyasına yazılmasıdır.

Bu mimaride worker süreci, cgroup kaynak kısıtları (özellikle `pids.max` ve `memory.max`) devreye girmeden önce ana makinede kontrolsüz kod çalıştırabilir, dosya sistemi veya ağ manipülasyonu yapabilir ya da kontrolsüz alt süreçler çatallayabilir.

```
[Mevcut Güvensiz Akış]:
Supervisor: Popen() ------------> OS fork/exec (qit-worker) [GÜVENSİZ PENCERE]
                                          |
                                    Python boot, modül yükleme, serbest yürütme
                                          |
Supervisor: cgroup.procs'a PID yaz <------- Worker: stdin.readline() bekler
```

---

### 2.2 Başlatma Protokolü Seçeneklerinin Derin Karşılaştırmalı Analizi

| Mimari Kriter | Seçenek 1: `clone3(CLONE_INTO_CGROUP)` (Çekirdek Düzeyinde Atomiklik) | Seçenek 2: Minimal Harici Başlatıcı (`qit-launcher`) + Pre-exec Borusu | Seçenek 3: Standart Python `preexec_fn` + Boru |
| :--- | :--- | :--- | :--- |
| **Çekirdek Desteği ve Önkoşullar** | Linux $\ge 5.7$, `SYS_clone3` syscall desteği, cgroup v2 unified hierarchy, yaprak cgroup için açık `dirfd` (`cgroup_fd`), `struct clone_args`. | Linux $\ge 3.0$, standart POSIX `fork`, `pipe2(O_CLOEXEC)`, `execve`. Herhangi bir modern Linux çekirdeğinde çalışır. | Linux bağımsız (POSIX); Python 3 stdlib desteği. |
| **Yetki ve Dosya Tanıtıcısı Sınırı** | Supervisor, yaprak cgroup'un `dirfd` tanıtıcısını `O_PATH` veya `O_DIRECTORY` ile açar. `clone3` bayrağı `CLONE_INTO_CGROUP` ayarlanır. | `sync_pipe` açılır; ebeveyn yazma ucunu tutar, child okuma ucunu devralır; diğer tüm FD'ler `O_CLOEXEC` ile korunur. | Child fork içinde Python çalışma zamanı tanıtıcıları miras alır. |
| **Fork-to-Exec Güvensiz Penceresi** | **MUTLAK SIFIR (Zero Window):** Yeni süreç çekirdek tarafından ilk makine talimatını dahi yürütmeden doğrudan hedef cgroup içine yerleştirilir. | **SIFIR KOD YÜRÜTME:** Launcher C kodudur; fork sonrası hiçbir çözücü/Python kodu çalıştırmaz; yalnızca 1 byte `read()` bekler. | **GÜVENSİZ:** GIL ve Python thread kilitleri devralınır; `preexec_fn` çalışırken Python nesneleri bellekte aktiftir. |
| **Async-Signal-Safety ve Thread Kilitleri** | **Tamamen Güvenli:** Çekirdek düzeyinde tekil sistem çağrısıdır. Bellek ayırıcı (allocator) kilitlerinden bağımsızdır. | **Tamamen Güvenli:** Ayrık C binary'si çalıştırılır veya fork sonrası yalnızca `read()`, `close()`, `execve()`, `_exit()` gibi async-signal-safe POSIX çağrıları yapılır. | **KESİNLİKLE GÜVENSİZ:** Multithread Python ortamında allocator mutex deadlock, heap bozulması ve GIL kilitlenmesi riski taşır. |
| **Parent Crash / Fail-Closed Davranış** | Supervisor `clone3` sırasında veya hemen sonrasında çökerse, child zaten cgroup içindedir. `prctl(PR_SET_PDEATHSIG, SIGKILL)` kancası ile supervisor ölünce child anında imha edilir. | Supervisor admission öncesi çökerse, borunun yazma ucu OS tarafından kapatılır (`EOF`). Launcher `read()`'den `0` alır ve hiçbir kod çalıştırmadan anında `_exit(1)` yapar. | Supervisor çökerse pipe kapanır; ancak Python sinyal işleyicileri veya deadlock nedeniyle child askıda kalabilir. |
| **Python Çalışma Zamanı Entegrasyonu** | Standart Python `os` veya `subprocess` modülünde `clone3` sarmalayıcısı **YOKTUR**. `ctypes.CDLL(None).syscall` veya C uzantısı gerektirir. | Küçük, statik derlenmiş, denetlenebilir bir C başlatıcı (`qit-launcher`) ikilisi `subprocess.Popen` ile kolayca orkestre edilir. | Python stdlib ile doğrudan çağrılır; ancak Python 3.8+ dokümantasyonunda güvensiz ilan edilmiştir. |
| **Normatif Karar** | **BİRİNCİL ADAY (PREPARED / CANDIDATE)** | **GÜVENLİ VE UYGULANABİLİR YEDEK (PRIMARY WORKABLE)** | **KESİNLİKLE YASAK (PROHIBITED)** |

---

### 2.3 Neden Python `preexec_fn` Kesinlikle Kullanılamaz?
Standart kütüphanedeki `subprocess.Popen(..., preexec_fn=...)` parametresi cazip bir kısa yol gibi görünse de kurumsal güvenlik mimarisinde **mutlak olarak yasaktır**:

1. **POSIX Async-Signal-Safety İhlali:** POSIX standardına göre çok iş parçacıklı bir süreçte `fork()` çağrıldığında, yalnızca `fork()`'u çağıran iş parçacığı yeni süreçte hayatta kalır; diğer tüm iş parçacıkları aniden yok olur.
2. **Allocator Mutex Deadlock Riski:** Eğer `fork()` anında diğer iş parçacıklarından biri glibc bellek ayırıcısının (malloc mutex), Python GIL'inin veya iç kilit mekanizmasının kilidini tutuyorsa, yeni çatallanan süreçte bu kilit kalıcı olarak kilitli kalır. Child süreç içinde çalışan `preexec_fn` fonksiyonu herhangi bir bellek ayırma (`malloc`), Python nesnesi oluşturma veya loglama yapmaya çalıştığı anda **kalıcı deadlock (kilitlenme)** oluşur ve süreç donar.
3. **Resmi Kınama:** Python resmi dokümantasyonu, çok iş parçacıklı uygulamalarda `preexec_fn` kullanımının deadlock riski nedeniyle güvensiz olduğunu ve kullanılmaması gerektiğini açıkça belirtmektedir.

---

### 2.4 Önerilen Başlatma Protokolü: `qit-launcher` ve Pre-Exec İki Evreli Bariyer

QIT süreç izolasyonunda uygulanacak resmi protokol:

```
+---------------------------------------------------------------------------------------------------+
|                        İKİ EVRELİ PRE-EXEC VE ADMISSION EL SIKIŞMA PROTOKOLÜ                      |
+---------------------------------------------------------------------------------------------------+
 1. Supervisor: pipe2(sync_pipe, O_CLOEXEC) çağrısıyla boru çifti açar (read_fd, write_fd).
 2. Supervisor: qit-launcher sürecini çatallandırır:
    subprocess.Popen(["qit-launcher", "--sync-fd", str(read_fd), "--", "python3", "-m", "worker", ...],
                     pass_fds=[read_fd])
 3. Child (qit-launcher):
    a. Tüm gereksiz dosya tanıtıcılarını kapatır (close_range).
    b. prctl(PR_SET_PDEATHSIG, SIGKILL) kancasını kurar (Supervisor ölürse anında imha).
    c. read(read_fd, &ack_token, 1) çağrısıyla TAMAMEN BLOKE BEKLER.
    d. Henüz hiçbir Python veya çözücü kodunu yürütmez; bellek tahsis etmez.
 4. Supervisor:
    a. qit-launcher PID'sini alır (L_PID).
    b. /sys/fs/cgroup/qit.slice/.../case_<id>/cgroup.procs dosyasına L_PID yazar.
    c. cgroup.procs'u geri okuyarak L_PID üyeliğini çekirdek seviyesinde teyit eder.
    d. /proc/<L_PID>/stat field 22 starttime değerini okur ve deftere kaydeder.
    e. Deftere T_admitted zamanını işler (NORM-04).
    f. write(write_fd, "G", 1) yazarak bariyeri serbest bırakır (GO).
    g. write_fd tanıtıcısını kapatır.
 5. Child (qit-launcher):
    a. read() fonksiyonundan 1 byte "G" token'ını alır.
    b. read_fd tanıtcısını kapatır.
    c. Güvenlik sınırlarını sıkılaştırır (prctl PR_SET_NO_NEW_PRIVS, seccomp).
    d. execve("/usr/bin/python3", worker_argv, sanitized_env) çağrısıyla worker'ı başlatır.
 6. Çökme Güvencesi (Fail-Closed):
    Supervisor cgroup'a eklemeden veya bariyeri açmadan çökerse -> write_fd OS tarafından kapanır ->
    qit-launcher read() çağrısından 0 (EOF) alır -> Anında _exit(1) ile kapanır. Sıfır kaçak!
+---------------------------------------------------------------------------------------------------+
```

---

## 3. F-007 Containment: `pids.max` Bütçelemesi, `pids.events` ve Sınırlandırılmış Liveness Analizi

### 3.1 `pids.max = 1` Kısıtının İmkânsızlığı ve Çözücüleri Boğma Riski
A1-F-007 tartışmalarında alt süreç türetimini tamamen engellemek amacıyla önerilen `pids.max = 1` kuralı, işletim sistemi ve paralel hesaplama gerçekleri açısından **kabul edilemez ve uygulanamaz bir kısıttır**:

1. **Linux Çekirdeğinde Süreç ve İş Parçacığı (Thread) Denkliği:**
   - Linux çekirdeğinde NPTL (Native POSIX Thread Library) altında her POSIX iş parçacığı (`pthread_create`), çekirdek zamanlayıcısı açısından bağımsız bir hafif süreçtir (`task_struct` / LWP).
   - Cgroup v2 `pids` denetleyicisi, süreçler (processes) ile iş parçacıkları (threads) arasında ayrım **YAPMAZ**. `pids.max`, cgroup içindeki toplam `task_struct` sayısını sınırlar.
   - `pids.max = 1` yapıldığında, ana Python süreci çalıştığı anda kota tükenir ($\text{current} = 1$). Sürecin tek bir ek iş parçacığı dahi açması çekirdek tarafından `EAGAIN` (`Resource temporarily unavailable`) hatasıyla engellenir.
2. **QIT Çözücü Motorlarının İhtiyaçları:**
   - QIT'in üretim çekirdeği olan **OR-Tools CP-SAT**, modern mimarilerde çok iş parçacıklı arama işçileri (`num_search_workers`) çalıştırır.
   - Sayısal kütüphaneler (NumPy, SciPy, OpenBLAS), doğrusal cebir işlemlerini hızlandırmak için dahili iş parçacığı havuzları açar.
   - Python çalışma zamanı dahi dahili çöp toplayıcı veya sinyal yardımcıları türetebilir.
   - Dolayısıyla `pids.max = 1` kısıtı, çözücünün paralel arama yapmasını engelleyerek CP-SAT motorunu çökertecektir.

---

### 3.2 Dinamik İş Yükü Bütçeleme Formülü ve Profilleme
`pids.max` kotası tek bir katı sabit sayı yerine, vaka profiline ve çözücü parametrelerine göre deterministik olarak bütçelenir:

$$\text{pids.max} = \text{max\_worker\_threads} + \text{runtime\_overhead\_threads} + \text{safety\_margin}$$

| İş Yükü Profili | `max_worker_threads` | `runtime_overhead` | `safety_margin` | Önerilen `pids.max` |
| :--- | :---: | :---: | :---: | :---: |
| **Saf Tek İş Parçacıklı Sezgisel (Heuristic)** | 1 | 2 (Python GC/signal) | 2 | **5** |
| **CP-SAT Standart (4 Worker)** | 4 | 3 (OpenBLAS/runtime) | 3 | **10** |
| **CP-SAT Geniş Paralel (8 Worker)** | 8 | 4 (OpenBLAS/runtime) | 4 | **16** |
| **Stres ve Benchmark Yükü (16 Worker)** | 16 | 6 (OpenBLAS/runtime) | 6 | **28** |

Bu dinamik bütçe, vaka manifestosunda mühürlenir ve admission anında cgroup'un `pids.max` dosyasına yazılır.

---

### 3.3 `pids.events` Sayaç Mekaniği ve Delta Tabanlı İhlal Tespiti
Worker süreci kendisine ayrılan `pids.max` limitini aşacak şekilde çatallanmaya (`fork`) veya thread üretmeye çalıştığında:

1. Çekirdek çağrıyı derhal `EAGAIN` ile reddeder; host sisteminin PID alanı tükenmeye karşı korunur.
2. Çekirdek, cgroup dizinindeki `pids.events` dosyasında bulunan `max` sayacını monotonik olarak artırır.
3. **Delta Tespiti Protokolü:**
   - `pids.events` içindeki `max` alanı monotonik bir kümülatif sayaçtır.
   - Supervisor, admission anında taban değeri kaydeder: $M_{\text{baseline}} = \text{pids.events.max}$.
   - Vaka süresince periyodik izleme veya `inotify`/`epoll` ile güncel değer ($M_{\text{current}}$) okunur.
   - Yalnızca pozitif bir fark tespit edildiğinde:
     $$\Delta M = M_{\text{current}} - M_{\text{baseline}} > 0$$
     vaka **`RESOURCE_LIMIT_EXCEEDED` (Fork-Bomb / Thread Flood)** olarak etiketlenir ve hedefli sonlandırma başlatılır.

---

### 3.4 Agresif Fork-Bomb, Hızlı Churn ve PID Reuse Savunması
Kötü niyetli bir kodun `pids.max` kotası dahilinde çok hızlı alt süreç açıp kapatması (churning) durumunda:

1. **`pidfd_open` ve `ESRCH` Yarışı:** Supervisor `cgroup.procs` dosyasını okurken gördüğü bir PID, supervisor `pidfd_open()` çağırana kadar sonlanmış olabilir. Bu durumda çekirdek `ESRCH` döner. Bu durum bir hata değil, sürecin zaten kapandığının göstergesidir; supervisor sonraki PID'ye geçer.
2. **PID Geri Dönüşümü (PID Reuse / Wrapping):** 32-bit Linux PID sayacı hızla tükenip aynı PID başka bir meşru host sürecine tahsis edilebilir.
3. **Katı Doğrulama Zinciri:** Supervisor, açtığı `pidfd` üzerinden sinyal göndermeden önce:
   - `/proc/<pid>/stat` field 22 `starttime` değerini okur ve kayıtlı başlangıç zamanıyla tam eşleştiğini doğrular.
   - `/proc/<pid>/cgroup` dosyasını okur ve sürecin yaprak cgroup içinde olduğunu doğrular.
   - `/proc/<pid>/status` `Uid:` değerinin `qit-worker` olduğunu doğrular.
   - Bu üç koşuldan biri dahi başarısız olursa, `pidfd` derhal kapatılır; **SİNYAL GÖNDERİLMEZ**. İlgisiz host süreçleri mutlak olarak korunur.

---

### 3.5 D-State (TASK_UNINTERRUPTIBLE) ve Sınırlandırılmış Liveness Analizi
1. **Kesintisiz Uyku Riski:** Bozuk bir disk I/O, NFS askısı veya çekirdek sürücü kilidi nedeniyle kesintisiz uyku moduna (`TASK_UNINTERRUPTIBLE` / `D state`) giren süreçler `SIGKILL` sinyaline dahi yanıt veremez.
2. **Cgroup Boşaltılamama Açmazı:** Cgroup içinde tek bir D-state süreç kaldığı sürece `rmdir` `EBUSY` döner; cgroup fiziksel olarak yok edilemez.
3. **Sonsuz Bekleme Yasağı:** Supervisor sonsuz döngüde bekleyemez. Yapılandırılmış `cleanup_timeout_s` (varsayılan 5.0s, azami 10.0s) aşıldığında:
   - Temizlik başarısız sayılır (`PhysicalCleanupEvidence` üretilmez).
   - Deftere durum **`BLOCKED_UNVERIFIED_CLEANUP`** olarak kilitlenir.
   - Sistem insan operatör müdahalesi talep eder; otomatik recovery kesinlikle çalıştırılmaz.

---

## 4. `cgroup.freeze` Kararı ve NORM-02 Yasağının Korunması

### 4.1 Çekirdek Düzeyinde Dondurma Mekaniği ve Sinyal Davranışı
Linux Cgroup v2 `cgroup.freeze` arayüzü, bir cgroup altındaki tüm süreçlerin çekirdek zamanlayıcısı tarafından anında durdurulmasını (`TASK_FROZEN`) sağlar. Ancak dondurma mekanizması sinyal teslimi açısından özel çekirdek kurallarına tabidir:

1. **`SIGKILL` Sinyali Teslim Zamanlaması:**
   - Linux 5.2+ cgroup v2 dondurucusunda (`kernel/cgroup/cgroup-v1.c` / `freezer.c`), dondurulmuş bir sürece `SIGKILL` gönderildiğinde, sürecin **çözülmesine (`thaw`) gerek yoktur**.
   - Çekirdek, `SIGKILL` alan dondurulmuş süreci derhal yok eder (`fatal signal pending`). Süreç uyanmadan sonlandırılır.
2. **`SIGTERM` ve Yakalanabilir Sinyallerin Davranışı:**
   - `SIGTERM` gibi kullanıcı alanı tarafından yakalanabilir sinyaller, süreç dondurulmuşken teslim edilemez; bekleyen sinyal kuyruğunda (`pending signals`) tutulur.
   - Sürecin `SIGTERM`'i işlemesi için cgroup'un çözülmesi (`cgroup.freeze = 0`) zorunludur.
   - Ancak çözüldüğü anda kötü niyetli bir fork-bomb döngüsü yeniden başlayabileceği için, acil sonlandırmada `SIGTERM` yerine doğrudan doğrulanmış `pidfd` üzerinden **`SIGKILL`** uygulanır.

---

### 4.2 `cgroup.freeze` Mekanizması İçin En Az Altı Doğrulanabilir Önkoşul
`cgroup.freeze`, fork-bomb yarışlarını durdurmak için güçlü bir araçtır; ancak sistemde kullanılabilmesi için **en az altı doğrulanabilir teknik önkoşul** şarttır:

1. **Önkoşul 1 (Çekirdek Desteği):** Ana makinede Linux çekirdeği $\ge 5.2$ olmalı ve yaprak cgroup dizininde `cgroup.freeze` kontrol dosyası mevcut bulunmalıdır.
2. **Önkoşul 2 (Yetki Delegasyonu):** Supervisor sürecinin, yaprak cgroup dizinindeki `cgroup.freeze` dosyasına yazma hakkına (`0644`, supervisor sahipliğinde) sahip olduğu doğrulanmalıdır.
3. **Önkoşul 3 (İki Evreli Dondurma Teyidi):** Supervisor `cgroup.freeze` dosyasına `1` yazdıktan sonra, `cgroup.events` dosyasında `frozen 1` durumunu okuyana kadar PID listesini güvenilir kabul etmemelidir.
4. **Önkoşul 4 (Sinyal Teslim Semantiği Ayrımı):** Dondurulmuş süreçlerin zarif kapanma (`SIGTERM`) ile kapatılamayacağı, yalnızca `SIGKILL` ile temizlenebileceği protokol seviyesinde kabul edilmelidir.
5. **Önkoşul 5 (Dondurulmuş Durumda PID Tespiti ve Pinleme):** `cgroup.procs` dökümü kesinlikle `frozen 1` teyidi alındıktan sonra okunmalı; tüm PID'ler dondurulmuş haldeyken `pidfd_open` ile pinlenmelidir (TOCTOU sıfırlanır).
6. **Önkoşul 6 (Çözme ve Boşalma Teyidi):** Sinyal iletimi sonrasında cgroup'un tamamen boşaldığı (`cgroup.events` `populated 0`) teyit edilmeden cgroup silme (`rmdir`) çağrılmamalıdır; D-state kilitlenmelerinde zaman aşımı işletilmelidir.

---

### 4.3 NORM-02 Yasağının Mutlak Korunması ve İstisna Statüsü
1. **NORM-02'nin Tam Korunması:** `cgroup.kill` ve `killpg` çağrıları, denetçinin kendisini veya ata dilimleri yanlışlıkla yok etme riski nedeniyle Sürüm 1'de **KESİNLİKLE YASAKTIR**.
2. **Yaprak Cgroup İstisnası Statüsü:** Acil durumlarda yalnızca yaprak cgroup (`case_<id>`) ile sınırlı `cgroup.kill = 1` kullanımı önerisi, mevcut mimaride kabul edilmiş bir kural değildir; açıkça **`PROPOSED / NOT_APPROVED`** normatif revizyon statüsünde tutulur. İnsan operatör ve bağımsız denetçi onayı olmadan uygulanamaz.

---

## 5. Süreç Toplama (Reaping), Zombi Temizliği ve Cgroup Silme Güvencesi

### 5.1 Zombi Süreçler ve Cgroup `rmdir` `EBUSY` Gerçeği
Önceki F-006 taslaklarındaki en kritik yanılgılardan biri, "zombi süreçlerin cgroup silinmesine engel olmayacağı" varsayımıdır. Bu varsayım Linux çekirdeği mimarisi açısından **TAMAMEN HATALIDIR**:

- Linux çekirdeğinde bir cgroup dizininin `rmdir()` sistem çağrısıyla silinebilmesi için cgroup'a bağlı hiçbir `css_task` kalmamış olması zorunludur.
- Bir süreç ölmüş olsa dahi, ebeveyni tarafından çıkış kodu okunana kadar (`waitpid`) süreç tablosunda **ZOMBİ (`TASK_DEAD` / `EXIT_ZOMBIE`)** olarak kalır.
- **İçinde tek bir zombi süreç bulunan cgroup dahi `rmdir()` ile SİLİNEMEZ; çekirdek doğrudan `EBUSY` hatası döner!**
- Dolayısıyla cgroup'un fiziksel olarak silinebilmesi için worker'ın türettiği tüm doğrudan ve dolaylı süreçlerin (torunların) eksiksiz olarak toplanması (`reaped`) zorunludur.

---

### 5.2 `PR_SET_CHILD_SUBREAPER` vs. PID Namespace (`CLONE_NEWPID`)

| Karşılaştırma Boyutu | Seçenek A: `PR_SET_CHILD_SUBREAPER` (Supervisor Alt-Toplayıcı) | Seçenek B: İzole PID Namespace (`CLONE_NEWPID`) |
| :--- | :--- | :--- |
| **Mekanizma** | Supervisor başlangıçta `prctl(PR_SET_CHILD_SUBREAPER, 1)` çağırır. Worker öldüğünde geride kalan yetim torun süreçler `init` (PID 1) yerine doğrudan supervisor'a devredilir (`reparented`). | Worker izole bir PID namespace içinde başlatılır; worker bu namespace'in PID 1'i olur. |
| **Zombi Reaping Yeteneği** | Supervisor, `waitpid(-1, &status, WNOHANG)` döngüsü ile kendisine devredilen tüm torun zombileri başarıyla toplar. | Worker PID 1 öldüğünde çekirdek o namespace'deki tüm süreçlere otomatik `SIGKILL` gönderir ve namespace kapandığında zombiler temizlenir. |
| **Ayrıcalık İhtiyacı** | **Sıfır Ek Yetki:** Ayrıcalıksız normal kullanıcı (`vest` / `qit-supervisor`) tarafından doğrudan çalıştırılabilir. | **Ek Yetki Gerekir:** `CLONE_NEWPID` çağrısı `CAP_SYS_ADMIN` veya unprivileged user namespace (`CLONE_NEWUSER`) gerektirir. |
| **Güvenlik Karmaşıklığı** | Düşük; standart Linux alt-süreç yönetimidir. | Yüksek; user namespace açılması ana makinede ek çekirdek saldırı yüzeyi doğurur. |
| **Tavsiye Edilen Model** | **ÖNERİLEN BİRİNCİL MODEL (RECOMMENDED)** | **İKİNCİL / GELECEK ADAY (SECONDARY)** |

---

### 5.3 `cgroup.procs` ve `cgroup.events` Neyi Garanti Eder / Etmez?
- **`cgroup.procs` Dosyası:** Yalnızca o an için etkin veya zombi süreçlerin PID dökümünü verir. Çok hızlı döngülerde anlık olarak boş okunabilir (`EOF`), ancak bu durum cgroup'un çekirdek düzeyinde tamamen boşaldığını tek başına garanti etmez.
- **`cgroup.events` Dosyası:** Çekirdeğin resmi bildirim kanalıdır. İçindeki `populated 0` satırı, o cgroup ve alt ağacında **yaşayan veya zombi hiçbir görevin (`task_struct`) kalmadığını** kesin olarak garanti eder.
- **Zorunlu Çift Doğrulama Kuralı:** Supervisor, `cgroup.events` içinde `populated 0` görmeden ve ardından `cgroup.procs` dosyasının `0 byte` olduğunu doğrulamadan asla `rmdir` adımına geçemez.

---

### 5.4 `rmdir` Başarısı, Inode ve `dirfd` Kimlik Doğrulaması
1. **Pinned `dirfd` Eşleşmesi:** Supervisor, vaka tahsis anında açtığı `O_PATH` `dirfd` tanıtıcısını korur.
2. **Inode Teyidi:** Temizlik anında açık `dirfd` üzerinden `fstat` çağrılarak `st_ino` alınır ve admission'da kaydedilen `cgroup_ino` ile karşılaştırılır (ABA dizin değiştirme saldırılarına karşı koruma).
3. **Fiziksel Silme:** Cgroup dizini `unlinkat(parent_dirfd, slice_name, AT_REMOVEDIR)` veya güvenli `rmdir()` ile silinir.
4. **Post-Removal `ENOENT`:** Dizin yolunda `stat` yapılarak `ENOENT` hatası alındığı ampirik olarak teyit edilir.
5. **Kanıt Üretimi:** Yalnızca bu adımlar eksiksiz tamamlandığında `TrustedCleanupProof` nesnesi Ed25519 ile imzalanır.

---

## 6. Kanonik Sıra: Durum Makinesi, Atomiklik ve Çökme Pencereleri

### 6.1 Uçtan Uca Süreç Yaşam Döngüsü Durum Makinesi

```
[1. PRE_SPAWN_INTENT]  (SQLite: spawn_intent_committed = TRUE, NORM-01)
         |
         v
[2. CGROUP_ALLOCATED]  (mkdir cgroup leaf, open O_PATH dirfd, record cgroup_ino, NORM-03)
         |
         v
[3. PRE_EXEC_BARRIER_HELD] (Spawn qit-launcher with sync_pipe, child blocks on read())
         |
         v
[4. ADMITTED_AND_VERIFIED] (Write PID to cgroup.procs, verify, record admitted_at_utc, NORM-04)
         |                 \--> (Ebeveyn çökerse: pipe EOF -> launcher _exit(1) -> BLOCKED_UNADMITTED_CRASH)
         v
[5. RUNNING]               (Release barrier -> execve(worker) -> execute CP-SAT solver)
         |
         +-------------------------------------+
         |                                     |
         v (Normal Tamamlanma)                 v (Timeout / Limit / İptal)
[6. TERMINATING]           <-------------------+
         | (NORM-02: Targeted pidfd_send_signal / cgroup.freeze)
         v
[7. FROZEN_AND_PINNED]     (Optional: cgroup.events frozen==1 -> pin all PIDs via pidfd_open)
         |
         v
[8. REAPING_SUBREAPER]     (pidfd SIGKILL -> waitpid(-1, WNOHANG) collects primary & grandchildren)
         |
         v
[9. CGROUP_EMPTY_VERIFIED] (cgroup.events populated==0 && cgroup.procs count==0)
         |
         v
[10. PHYSICAL_CLEANUP_PROVEN] (rmdir leaf cgroup -> verify ENOENT -> mint TrustedCleanupProof, NORM-07)
         |
         v
[11. LEDGER_COMMITTED]     (SQLite BEGIN IMMEDIATE: write cleanup_proofs + consumed_cleanups)
         |
         v
[12. CLOSED]               (Close dirfd, release session memory, case TERMINAL)
```

---

### 6.2 OS Fiziksel Temizlik ile SQLite Transaction'ının Non-Atomicity Gerçeği
İşletim sistemi düzeyindeki fiziksel cgroup silinmesi (`rmdir`) ve süreç sonlandırma işlemleri ile SQLite veritabanındaki ACID transaction'ları **birbirinden tamamen ayrı iki arıza etki alanıdır (failure domains)**.

Bu iki işlem tek bir atomik commit içinde birleştirilemez; sıralı bir protokol uygulanmak zorundadır:

$$\text{Fiziksel Silme (OS)} \longrightarrow \text{Ed25519 Kanıt Üretimi} \longrightarrow \text{Defter Commit (SQLite)}$$

---

### 6.3 Çökme Pencereleri ve Fail-Closed Davranış Güvencesi

| Çökme Penceresi | Fiziksel Durum (OS) | Defter Durumu (SQLite) | Sistem Reaksiyonu ve Normatif Kilit |
| :--- | :--- | :--- | :--- |
| **Pencere A: Pre-Admission Çökmesi** ($T_{\text{spawn\_intent}} \to T_{\text{admitted}}$) | Süreç çatallanmış veya açılamamış; cgroup'a henüz tescil edilmemiş. | Vaka `RUNNING`; `admitted_at_utc IS NULL`; `spawn_intent_committed = TRUE`. | **`BLOCKED_UNADMITTED_CRASH`** (NORM-05). Sistem otomatik kurtarma yapmaz; durum `RUNNING` kalır; recovery **BLOCKED**. |
| **Pencere B: Yürütme Sırasında Çökme** ($T_{\text{admitted}} \to T_{\text{exit}}$) | Worker veya supervisor çökmüş; süreçler cgroup sınırlarında. | Vaka `RUNNING`; `admitted_at_utc` kayıtlı. | Supervisor yeniden başladığında hedefli sonlandırma ve subreaper devreye girer. Başarısız olursa `BLOCKED_UNVERIFIED_CLEANUP`. |
| **Pencere C: Post-Cleanup Pre-Ledger Çökmesi** ($T_{\text{rmdir}} \to T_{\text{ledger\_commit}}$) | Cgroup fiziksel olarak silinmiş (`ENOENT`); kanıt imzalanmış; ancak SQLite transaction commit edilemeden sistem çökmüş. | Vaka defterde halen `RUNNING` durumunda; kanıt deftere yazılmamış. | **`BLOCKED_POST_CLEANUP_CRASH`** (NORM-07, NORM-12). Sistem dizini bulamadığında sahte temizlik varsayamaz; otomatik replay yasaktır; vaka kilitli kalır (`RECOVERY_BLOCKED`). |

---

## 7. Karar Matrisi: Aday Mimariler, Residual Riskler ve Denetçi Soruları

### 7.1 Karşılaştırmalı Aday Mimariler Tablosu

| Boyut / Kriter | Mimari A: Kanonik NORM-02 Korunumlu (Hedefli PIDFD + Subreaper + Dinamik `pids.max`) | Mimari B: Dondurma Destekli Korunumlu (Mimari A + `cgroup.freeze` Ön-Bariyeri) | Mimari C: Yaprak `cgroup.kill` İstisnalı (`PROPOSED / NOT_APPROVED`) |
| :--- | :--- | :--- | :--- |
| **NORM-02 Uyumu** | **Tam Uyumlu:** `cgroup.kill` ve `killpg` kesinlikle kullanılmaz. | **Tam Uyumlu:** Toplu sinyal göndermez; süreçleri durdurup hedefli `pidfd` ile sonlandırır. | **Norm İhlali:** NORM-02 revizyonu ve insan onayı gerektirir (`BLOCKED`). |
| **Fork-to-Exec Güvencesi** | `qit-launcher` + pre-exec senkronizasyon borusu ile sıfır kod yürütme penceresi. | `qit-launcher` + pre-exec senkronizasyon borusu ile sıfır kod yürütme penceresi. | `qit-launcher` + pre-exec senkronizasyon borusu ile sıfır kod yürütme penceresi. |
| **Fork-Bomb Dayanıklılığı** | Dinamik dar `pids.max` ile sınırlı; ancak aşırı hızlı churn'de denetçi döngüsü zorlanabilir. | **Yüksek:** `cgroup.freeze = 1` ile tüm fork/exit döngüsü dondurulur; yarışlar durdurulur. | **En Yüksek:** Yaprak cgroup içindeki tüm süreçler çekirdek tarafından tek çağrıda yok edilir. |
| **Zombi Reaping Güvencesi** | `PR_SET_CHILD_SUBREAPER` ile torunlar toplanır; `rmdir` `EBUSY` riski önlenir. | `PR_SET_CHILD_SUBREAPER` ile torunlar toplanır; `rmdir` `EBUSY` riski önlenir. | `PR_SET_CHILD_SUBREAPER` gereklidir; `cgroup.kill` sonrası zombiler toplanmalıdır. |
| **Çekirdek Gereksinimi** | Linux $\ge 5.3$ (`pidfd_open`). | Linux $\ge 5.3$ + cgroup v2 freezer (Linux $\ge 5.2$). | Linux $\ge 5.14$ (`cgroup.kill`). |
| **Mimari Tercih Hükmü** | **ÖNERİLEN BİRİNCİL ADAY (RECOMMENDED BASELINE)** | **ÖNERİLEN İKİNCİL ADAY (ENHANCED CANDIDATE)** | **ŞARTLI DEĞERLENDİRME (NOT APPROVED)** |

---

### 7.2 Kalan Riskler (Residual Risks)
1. **D-State Kilitlenmesi:** Çekirdek düzeyinde kesintisiz uyku moduna giren süreçler `SIGKILL` veya `cgroup.freeze` ile sonlandırılamaz; sistem zaman aşımı ile zorunlu olarak fail-closed `BLOCKED_UNVERIFIED_CLEANUP` durumunda kalır.
2. **Bellek / PID Tükenmesi Sonrası Çekirdek Panikleri:** Kontrolsüz sistemlerde OOM killer'ın yanlışlıkla supervisor'ı hedeflemesi riski (supervisor için `oom_score_adj = -1000` yapılandırması şarttır).

---

### 7.3 Bağımsız Dış Denetçiye Açık Karar Soruları
1. *Soru 1 (Pre-exec Mimarisi):* Çok iş parçacıklı Python kısıtları göz önüne alındığında, bağımsız statik C başlatıcı (`qit-launcher`) kullanımı, `clone3` sistem çağrısına göre yeterli ve doğrulanabilir bir izolasyon sınırı sağlamakta mıdır?
2. *Soru 2 (`pids.max` Bütçelemesi):* OR-Tools CP-SAT ve OpenBLAS iş parçacığı gereksinimleri dikkate alındığında, dinamik iş yükü formülü ($\text{pids.max} = \text{threads} + \text{overhead} + \text{margin}$) DoS saldırılarını engellemekte ampirik olarak yeterli bir denetim sağlar mı?
3. *Soru 3 (`cgroup.freeze` Adaylığı):* Dondurulmuş süreçlerde `SIGKILL`'in thaw gerektirmeksizin anında işlenmesi gerçeği karşısında, `cgroup.freeze` mekanizması NORM-02'yi bozmayan resmi bir aday mitigasyon olarak onaylanmalı mıdır?
4. *Soru 4 (Zombi Reaping):* `PR_SET_CHILD_SUBREAPER` mekanizması, tek kullanıcılı Linux ana bilgisayarında torun süreçlerin reparenting riskini ve cgroup `rmdir` `EBUSY` açmazını çözmek için tam ve yeterli midir?
5. *Soru 5 (Fail-Closed Kilitleri):* Pre-admission (`BLOCKED_UNADMITTED_CRASH`) ve post-cleanup (`BLOCKED_POST_CLEANUP_CRASH`) durumlarında otomatik kurtarmanın tamamen kilitlenmesi kurumsal güvenlik açısından onaylanmakta mıdır?

---

### 7.4 Gelecek A2 / A4 Aşamaları İçin Koşulabilir Test Tasarımı (YALNIZ PLAN)

> [!WARNING]
> **YALNIZCA GELECEKTEKİ SENTETİK TEST PLANI ÖRNEĞİDİR**
> **GERÇEK HOSTA UYGULANABİLİR YÜRÜTME TALİMATI DEĞİLDİR — TÜM TESTLER `NOT_RUN` DURUMUNDADIR.**
> A1 aşamasında bu testler koşturulamaz. A2–A5 yetkisi verilmeden işletilemez. M3/NORM-06 kapısı BLOCKED kalmaya devam eder.

- **OB-07 (Cgroup v2 Delegasyon ve Sınır Aşımı):** Worker sürecinin cgroup kontrol dosyalarına (`memory.max`, `pids.max`, `cgroup.subtree_control`) yazma denemesi; çekirdeğin `EACCES`/`EPERM` döndürdüğünün ve limitlerin değişmediğinin doğrulanması.
- **OB-10 (Pidfd TOCTOU ve Kimlik Uyuşmazlığı Reddi):** PID geri dönüşümü simülasyonu; starttime uyuşmazlığında sistemin sıfır sinyal (`signal_count = 0`) ilettiğinin ve işlemi fail-closed reddettiğinin doğrulanması.
- **NS-05 (Fork-Bomb Stres ve `pids.max` Aşımı):** Kötü niyetli fork döngüsünde çekirdeğin `EAGAIN` döndürdüğünün, `pids.events` `max` deltasının pozitif arttığının ve supervisor'ın vakayı kaynak ihlaliyle sonlandırdığının doğrulanması.
- **NS-06 (Cgroup Kimlik Uyuşmazlığı):** `(boot_id, mount_id, cgroup_ino, nonce)` tuple'ında sahtecilik enjeksiyonu; sistemin işlemi fail-closed reddettiğinin teyidi.
- **NS-07 (Fiziksel Temizlik Kanıtı Sahteleme):** Cgroup dizini silinmeden veya zombi barındırırken sahte `TrustedCleanupProof` sunulması; defterin kanıtı reddettiğinin doğrulanması.

---

## 8. Önceki F-006 Mitigasyon Planındaki Hatalı/Aşırı Kesin İfadeler İçin Gerekçeli Delta

Mevcut kanonik belgelerin sessizce değiştirilmesini önlemek ve şeffaf denetim sağlamak amacıyla, önceki belgedeki ([`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md)) teknik hatalar ve gerekçeli düzeltmeler aşağıda listelenmiştir:

| Madde / Konu | Önceki F-006 Planındaki İfade | Çekirdek / İşletim Sistemi Gerçeği | Gerekçeli Mimari Düzeltme (Delta) |
| :--- | :--- | :--- | :--- |
| **Delta 1: Zombi Süreçler ve Cgroup Silme** | "Zombi süreçler cgroup silinmesine engel olmaz; supervisor waitpid ile doğrudan çocukları toplasa yeterlidir." | Linux çekirdeğinde içinde yaşayan veya zombi (`TASK_DEAD`) tek bir görev bulunan cgroup dizini `rmdir()` ile silinemez; `EBUSY` döner. | Cgroup'un silinebilmesi için doğrudan ve dolaylı tüm süreçlerin (`grandchildren`) `PR_SET_CHILD_SUBREAPER` ile toplanması zorunludur. |
| **Delta 2: Dondurulmuş Süreçlere Sinyal Teslimi** | "Dondurulmuş süreçlere sinyal gönderilebilmesi için cgroup'un mutlaka çözülmesi (thaw) gerekir." | Linux 5.2+ cgroup v2 freezer mimarisinde `SIGKILL`, dondurulmuş süreci çözülmeye gerek kalmadan anında imha eder. Yalnızca `SIGTERM` thaw gerektirir. | Acil durumlarda fork-bomb yarışını yeniden tetiklememek için thaw edilmeden doğrudan `pidfd` üzerinden `SIGKILL` iletimi esastır. |
| **Delta 3: `pids.max = 1` Katı Önerisi** | "Süreç çatallanmasını ve DoS'u önlemek için pids.max = 1 kuralı uygulanmalıdır." | Linux'ta thread ve process çekirdek düzeyinde aynıdır (`task_struct`). `pids.max = 1`, OR-Tools CP-SAT arama worker'larını ve OpenBLAS'ı derhal `EAGAIN` ile çökertir. | `pids.max` sabit 1 yapılamaz; iş yükü profiline göre formülle bütçelenmeli ve `pids.events` deltası ile izlenmelidir. |
| **Delta 4: `clone3` Başarısızlık ve Fallback Semantiği** | "clone3 başarısız olursa sistem doğrudan standart fork yoluna düşer." | Denetimsiz fork yoluna sessizce düşmek (silent fallback), pre-exec penceresini tamamen korumasız bırakır. | `clone3` yoksa veya başarısız olursa, sistem denetimsiz yürütmeye düşemez; mutlaka pre-exec senkronizasyon borusu (`qit-launcher`) kullanmalıdır. |
| **Delta 5: Python Çok İş Parçacıklı Ortamda `preexec_fn`** | "Fork-to-exec bariyeri Python preexec_fn içinde bir pipe okumasıyla kurulabilir." | Multithread Python süreçlerinde `preexec_fn` kullanımı async-signal-safety ihlalleri ve glibc malloc deadlock riskleri taşır. | Pre-exec bariyeri Python çalışma zamanından ayrı, minimal ve bağımsız bir C başlatıcı (`qit-launcher`) ile kurulmalıdır. |

---

## 9. Sonuç ve Yetki Kapanış Özeti

Bu teknik çözüm tasarımı belgesi; A1-F-006 ve A1-F-007 bulguları için çelişkileri ayıran, çekirdek gerçekleriyle uyumlu, NORM-01..12 ve DEC-0023..26 standartlarını tavizsiz koruyan uygulanabilir bir teknik tasarım çerçevesi sunmaktadır.

- **Mevcut Durum:** A1 aşaması `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` statüsündedir.
- **Bulgular:** 13 güvenlik bulgusu `OPEN` olarak kalır; A1-F-006 `BLOCKED`, A1-F-007 `REWORK` olarak önerilir.
- **Ampirik Kilit:** A2–A5 aşamaları `NOT_AUTHORIZED`; 35 negatif test `NOT_RUN`; nihai M3 / NORM-06 kapanışı ve recovery mekanizmaları **`BLOCKED`** statüsünü korur.
- **Giriş Dokunulmazlığı:** `DEC-0025` yerel girdisine dokunulmamıştır.
