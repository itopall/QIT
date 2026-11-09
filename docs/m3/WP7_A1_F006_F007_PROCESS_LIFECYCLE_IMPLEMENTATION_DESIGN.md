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
**İlgili Kararlar ve Normlar:** C-04, C-07; NORM-01, NORM-02, NORM-03, NORM-04, NORM-05, NORM-06, NORM-07, NORM-08, NORM-11, NORM-12; DEC-0023, DEC-0024, DEC-0025, DEC-0026; OB-07, OB-08, OB-10; NS-04, NS-05, NS-06, NS-07, NS-17, NS-24; REWORK-02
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

QIT deposundaki mevcut süreç yaşam döngüsü, cgroup yönetimi, pidfd sinyalleme ve temizlik akışları `HEAD` (`main` dalı) üzerinde incelenmiş; repo-relative dosya ve satır aralıkları doğrulanmıştır:

| Bileşen ve İşlev | İlgili Dosya ve Doğrulanmış Satır Referansı | Mevcut Gerçek Davranış |
| :--- | :--- | :--- |
| **Worker Süreç Başlatma (Spawn)** | [`experiments/m3/cgroup_lifecycle_guard.py#L631-L675`](../../experiments/m3/cgroup_lifecycle_guard.py#L631-L675) | `_spawn_dormant_worker_internal` içinde standart `subprocess.Popen([sys.executable, "-m", "experiments.m3.worker", ...], stdin=PIPE, stdout=PIPE, stderr=PIPE)` çağrılır. `preexec_fn` yoktur; `clone3` yoktur. Süreç Python yorumlayıcısı ile doğrudan ana host ortamında doğar. |
| **Cgroup v2 Dizin Tahsisi** | [`experiments/m3/cgroup_lifecycle_guard.py#L531-L582`](../../experiments/m3/cgroup_lifecycle_guard.py#L531-L582) | `create_slice()`: Delegated kök altında yaprak cgroup (`slice_dir`) oluşturulur; `dirfd` açılır; önceden kalan populated kontrolü yapılır. |
| **Kaynak Limitleri Kurulumu** | [`experiments/m3/cgroup_lifecycle_guard.py#L583-L630`](../../experiments/m3/cgroup_lifecycle_guard.py#L583-L630) | `set_limits()` ve `verify_slice_limits()`: Yalnızca `memory.max` (1024 MiB) ve `memory.swap.max` (0) yazılır ve doğrulanır. **`pids.max` limit ayarı kodda YOKTUR.** |
| **Cgroup'a PID Ekleme ve Doğrulama** | [`experiments/m3/cgroup_lifecycle_guard.py#L676-L707`](../../experiments/m3/cgroup_lifecycle_guard.py#L676-L707) | `attach_and_verify_pid()`: Child süreç `Popen` ile çatallandıktan **sonra** `slice_dir / "cgroup.procs"` dosyasına `pid` yazılır ve geri okunarak üyeliği denetlenir. |
| **Başlatma El Sıkışması (Handshake)** | [`experiments/m3/cgroup_lifecycle_guard.py#L708-L725`](../../experiments/m3/cgroup_lifecycle_guard.py#L708-L725) | `send_start_handshake()`: Worker stdin'ine `"START\n"` yazılır. Worker stdin'den START okuyana kadar blok bekler. |
| **Worker Tarafı Öz-Denetim** | [`experiments/m3/worker.py#L92-L185`](../../experiments/m3/worker.py#L92-L185) | `worker.py`: `wait_for_startup_barrier` ile stdin'den `START` bekler; ardından `verify_cgroup_isolation` ile `/proc/self/cgroup` dosyasını okuyarak yaprak cgroup üyeliğini ve bellek limitlerini doğrular; hata halinde 91 çıkış koduyla (`ERR_CGROUP_SELF_CHECK_FAILED`) kapanır. |
| **Cgroup Kimliği ve Inode Edinimi** | [`experiments/m3/cgroup_lifecycle_guard.py#L306-L330`](../../experiments/m3/cgroup_lifecycle_guard.py#L306-L330), [`benchmark_ledger.py#L747-L815`](../../experiments/m3/benchmark_ledger.py#L747-L815) | `acquire_cgroup_identity()`: `benchmark_ledger.acquire_kernel_cgroup_identity()` çağrılır; açık `dirfd` üzerinden `fstat` ile `st_ino`, `mountinfo` ve `boot_id` ile kriptografik `nonce` tuple'ı üretilir (NORM-03). |
| **Cgroup Olay ve Bellek Telemetrisi** | [`experiments/m3/cgroup_lifecycle_guard.py#L726-L799`](../../experiments/m3/cgroup_lifecycle_guard.py#L726-L799) | `parse_cgroup_events()` (`populated` alanı) ve `parse_memory_events()` (`oom`, `oom_kill` alanları). **`pids.events` ayrıştırması kodda YOKTUR.** |
| **Süreç Başlangıç Zamanı (Starttime)** | [`experiments/m3/cgroup_lifecycle_guard.py#L1074-L1106`](../../experiments/m3/cgroup_lifecycle_guard.py#L1074-L1106) | `get_process_starttime()`: `/proc/<pid>/stat` field 22 (clock ticks since boot) ayrıştırılır; PID reuse tespiti için kullanılır. |
| **Hedefli PIDFD Sinyal İletimi** | [`experiments/m3/cgroup_lifecycle_guard.py#L1009-L1073`](../../experiments/m3/cgroup_lifecycle_guard.py#L1009-L1073), [`#L1107-L1224`](../../experiments/m3/cgroup_lifecycle_guard.py#L1107-L1224) | `safe_signal_process()` ve `signal_admitted_worker()`: `os.pidfd_open(pid, 0)` ile tanıtıcı alınır; `signal.pidfd_send_signal(pfd, sig)` ile iletilir; starttime ve cgroup üyeliği doğrulanır. Raw `os.kill` fallback'i kesinlikle yasaktır. |
| **Cgroup Süreç Sonlandırma** | [`experiments/m3/cgroup_lifecycle_guard.py#L1225-L1283`](../../experiments/m3/cgroup_lifecycle_guard.py#L1225-L1283) | `kill_cgroup_processes()`: Konfigürasyonda `allow_cgroup_kill=True` ise `cgroup.kill` dosyasına `1` yazar; aksi halde yalnızca kayıtlı birincil worker PID'ye `signal_admitted_worker` ile `SIGKILL` gönderir. |
| **Cgroup Boşluk Doğrulaması** | [`experiments/m3/cgroup_lifecycle_guard.py#L1372-L1402`](../../experiments/m3/cgroup_lifecycle_guard.py#L1372-L1402) | `verify_cgroup_empty()`: `cgroup.events` içinde `populated == 0` olana kadar döngüsel olarak bekler. |
| **Doğrudan Çocuk Toplama (Reaping)** | [`experiments/m3/cgroup_lifecycle_guard.py#L1403-L1420`](../../experiments/m3/cgroup_lifecycle_guard.py#L1403-L1420) | `reap_child()`: Yalnızca doğrudan çocuk olan `proc.wait(timeout=...)` çağrılır. Torun süreçleri (grandchildren) toplama yeteneği YOKTUR. |
| **Fiziksel Dizin Temizliği** | [`experiments/m3/cgroup_lifecycle_guard.py#L1421-L1632`](../../experiments/m3/cgroup_lifecycle_guard.py#L1421-L1632) | `verify_and_execute_cleanup()` (#L1421-L1597) ve `cleanup_slice()` (#L1598-L1632): `slice_dir.rmdir()` çağrılır; dizinin silindiği (`not slice_dir.exists()`) doğrulanır; `PhysicalCleanupEvidence` üretilir. |
| **Kayıt ve Yetki Tüketimi (Ledger)** | [`experiments/m3/benchmark_ledger.py#L1738-L1850`](../../experiments/m3/benchmark_ledger.py#L1738-L1850) | `claim_and_consume_case`: `spawn_intent_committed = TRUE` commit edilir (NORM-01). |
| **Orphan Kurtarma Kilidi** | [`experiments/m3/benchmark_ledger.py#L2403-L2453`](../../experiments/m3/benchmark_ledger.py#L2403-L2453) | `recover_orphaned_case`: NORM-07 boolean temizlik yasağı ve NORM-12 uyarınca `BlockedUnverifiedCleanupError` fırlatır; fail-closed kilitlenir. |
| **Asimetrik Ed25519 Temizlik Kanıtı** | [`experiments/m3/trusted_cleanup_proof.py`](../../experiments/m3/trusted_cleanup_proof.py) | `TrustedCleanupProof` Ed25519 asimetrik imzalama ve doğrulama motoru (DEC-0023). |
| **Saf Yol ve Kimlik Doğrulayıcılar** | [`experiments/m3/m7_cgroup_path_verifier.py`](../../experiments/m3/m7_cgroup_path_verifier.py), [`m7_credential_verifier.py`](../../experiments/m3/m7_credential_verifier.py) | Saf cgroup v2 yolu ve `/proc/<pid>/status` kimlik doğrulaması (DEC-0026). |

---

### 1.3 Repo Kapsamı ve Arama Sınırlarıyla Kodda Henüz Kodlanmamış Özelliklerin Tespiti (No-Ghost-Features)
Güvenlik denetlenebilirliği gereğince; mimari metinlerde veya önceki taslaklarda adı geçen ancak QIT deposunun mevcut `main` dalı (`HEAD`), `/home/vest/QIT` ana ağacı ve özellikle `experiments/m3/` ile çözücü çekirdek modülleri arama sınırları dahilinde **henüz kodlanmamış** (`NOT_IMPLEMENTED`) olan özellikler şunlardır:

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
| **Fork-to-Exec Güvensiz Penceresi** | **ATOMİK CGROUP YERLEŞİMİ:** Süreç ilk makine talimatından itibaren hedef cgroup içindedir. Ancak `clone3`, tek başına FD sızıntısı, kabiliyetler ve parent çöküşlerini ortadan kaldırmaz; ek kontroller gerektirir. | **KOŞULLU (SOLVER/PYTHON KODU YÜRÜTÜLMEZ):** Launcher C ikilisi hostta başlar; ancak admission öncesi hiçbir Python veya çözücü kodu yürütmez; sync pipe üzerinde 1 baytlık GO sinyalini bekler. | **GÜVENSİZ:** GIL ve Python thread kilitleri devralınır; `preexec_fn` çalışırken Python nesneleri bellekte aktiftir. |
| **Async-Signal-Safety ve Thread Kilitleri** | **Tamamen Güvenli:** Çekirdek düzeyinde tekil sistem çağrısıdır. Bellek ayırıcı (allocator) kilitlerinden bağımsızdır. | **Tamamen Güvenli:** Ayrık C binary'si çalıştırılır veya fork sonrası yalnızca `read()`, `close()`, `execve()`, `_exit()` gibi async-signal-safe POSIX çağrıları yapılır. | **KESİNLİKLE GÜVENSİZ:** Multithread Python ortamında allocator mutex deadlock, heap bozulması ve GIL kilitlenmesi riski taşır. |
| **Parent Crash / Fail-Closed Davranış** | Supervisor `clone3` sırasında çökerse child cgroup'tadır. `prctl(PR_SET_PDEATHSIG, SIGKILL)` ve parent PID denetimi ile korunur. | Supervisor admission öncesi çökerse boru kapanır (`EOF`). Launcher `read()`'den `0` alır ve hiçbir çözücü kodu çalıştırmadan anında `_exit(1)` yapar. | Supervisor çökerse pipe kapanır; ancak Python sinyal işleyicileri veya deadlock nedeniyle child askıda kalabilir. |
| **Python Çalışma Zamanı Entegrasyonu** | Standart Python `os` veya `subprocess` modülünde `clone3` sarmalayıcısı **YOKTUR**. `ctypes.CDLL(None).syscall` veya C uzantısı gerektirir. | Küçük, statik derlenmiş, denetlenebilir bir C başlatıcı (`qit-launcher`) ikilisi `subprocess.Popen` ile orkestre edilir. | Python stdlib ile doğrudan çağrılır; ancak Python 3.8+ dokümantasyonunda güvensiz ilan edilmiştir. |
| **Normatif Karar** | **BİRİNCİL ADAY (PREPARED / CANDIDATE)** | **GÜVENLİ VE UYGULANABİLİR YEDEK (PRIMARY WORKABLE)** | **KESİNLİKLE YASAK (PROHIBITED)** |

---

### 2.3 Neden Python `preexec_fn` Kesinlikle Kullanılamaz?
Standart kütüphanedeki `subprocess.Popen(..., preexec_fn=...)` parametresi kurumsal güvenlik mimarisinde **mutlak olarak yasaktır**:

1. **POSIX Async-Signal-Safety İhlali:** POSIX standardına göre çok iş parçacıklı bir süreçte `fork()` çağrıldığında, yalnızca `fork()`'u çağıran iş parçacığı yeni süreçte hayatta kalır; diğer tüm iş parçacıkları aniden yok olur.
2. **Allocator Mutex Deadlock Riski:** Eğer `fork()` anında diğer iş parçacıklarından biri glibc bellek ayırıcısının (malloc mutex), Python GIL'inin veya iç kilit mekanizmasının kilidini tutuyorsa, yeni çatallanan süreçte bu kilit kalıcı olarak kilitli kalır. Child süreç içinde çalışan `preexec_fn` fonksiyonu herhangi bir bellek ayırma (`malloc`), Python nesnesi oluşturma veya loglama yapmaya çalıştığı anda **kalıcı deadlock (kilitlenme)** oluşur ve süreç donar.
3. **Resmi Kınama:** Python resmi dokümantasyonu, çok iş parçacıklı uygulamalarda `preexec_fn` kullanımının deadlock riski nedeniyle güvensiz olduğunu ve kullanılmaması gerektiğini açıkça belirtmektedir.

---

### 2.4 Önerilen Başlatma Protokolü: `qit-launcher` Tehdit Modeli ve Pre-Exec İki Evreli Bariyer

#### 2.4.1 Launcher Host Kod Yürütme ve Güvenlik Tehdit Modeli
Ayrık C launcher'ı (`qit-launcher`) `subprocess.Popen` ile başlatıldığında, launcher'ın kendi C derlenmiş kodu kaçınılmaz olarak ana host ortamında çalışmaya başlar. Bu nedenle:
1. **Mutlak Değil, Koşullu Güvenlik:** "Sıfır kod yürütme" mutlak bir gerçeklik değildir; doğru ifade **"Çözücü/Python kodu cgroup admission öncesi kesinlikle yürütülmez"** şeklindedir.
2. **Launcher İkilisinin Kendisinin Tehdit Modeli:**
   - Launcher ikilisi harici paylaşımlı kütüphanelere bağımlı olmamalı, statik (`-static -fPIE`) derlenmeli ve salt-okunur kök dizinde (`/usr/libexec/qit/qit-launcher`, `0755 root:root`) tutulmalıdır.
   - Launcher ikilisi içine dinamik yapılandırma dosyası veya kullanıcı girdisi ayrıştırma kodu konulamaz; argümanlar katı pozisyonel bayraklarla sınırlandırılır.
3. **FD, UID, Namespace ve Exec Sıralaması:**
   - **Adım A (FD İzolasyonu):** Launcher ilk makine talimatında `close_range(3, ~0, 0)` çağırarak sync pipe tanıtıcısı (`read_fd`) haricindeki tüm miras dosya tanıtıcılarını kapatır (A1-F-008 sızıntılarını engeller).
   - **Adım B (PDEATHSIG ve Parent Yarış Denetimi):** `prctl(PR_SET_PDEATHSIG, SIGKILL)` kurulur. Ancak Linux'ta parent, child `prctl` çağrısını tamamlamadan hemen önce ölmüş olabilir. Bu TOCTOU yarışını engellemek için launcher, `prctl` çağrısının hemen ardından `getppid() == expected_supervisor_pid` doğrulaması yapar. Eğer parent değişmişse (süreç init/subreaper'a devredilmişse), launcher derhal `_exit(1)` ile kendini imha eder.
   - **Adım C (Ayrıcalık Düşürme):** Gerekli ise UID/GID düşürme (`setresgid`, `setresuid` $\to$ `qit-worker`) yapılır ve `prctl(PR_SET_NO_NEW_PRIVS, 1)` etkinleştirilir.
   - **Adım D (Bariyerde Bekleme):** `read(read_fd, &token, 1)` çağrısıyla bloke bekler.
   - **Adım E (Temiz Ortamla Execve):** Token alındıktan sonra `read_fd` kapatılır ve `execve("/usr/bin/python3", worker_argv, sanitized_env)` çağrılır.
4. **`clone3(CLONE_INTO_CGROUP)` Sınırları:** `clone3`, süreci doğduğu anda atomik olarak cgroup içine alsa dahi tek başına bir güvenlik garantisi değildir; FD sızıntıları, kabiliyet sınırları ve parent crash yarışları `clone3` ile de ayrıca çözülmek zorundadır.

```
+---------------------------------------------------------------------------------------------------+
|                        İKİ EVRELİ PRE-EXEC VE ADMISSION EL SIKIŞMA PROTOKOLÜ                      |
+---------------------------------------------------------------------------------------------------+
 1. Supervisor: pipe2(sync_pipe, O_CLOEXEC) çağrısıyla boru çifti açar (read_fd, write_fd).
 2. Supervisor: qit-launcher sürecini çatallandırır:
    subprocess.Popen(["qit-launcher", "--sync-fd", str(read_fd), "--expected-ppid", str(os.getpid()),
                     "--", "python3", "-m", "worker", ...], pass_fds=[read_fd])
 3. Child (qit-launcher):
    a. close_range(3, ~0, 0) ile sync_fd dışındaki tüm tanıtıcıları kapatır.
    b. prctl(PR_SET_PDEATHSIG, SIGKILL) kancasını kurar.
    c. getppid() == expected_ppid doğrular (Parent-death yarış kontrolü; uyuşmazsa _exit(1)).
    d. prctl(PR_SET_NO_NEW_PRIVS, 1) kancasını kurar.
    e. read(read_fd, &token, 1) çağrısıyla BLOKE BEKLER (Solver/Python kodu henüz çalışmaz).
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
    b. read_fd tanıtıcısını kapatır.
    c. execve("/usr/bin/python3", worker_argv, sanitized_env) çağrısıyla worker'ı başlatır.
 6. Çökme Güvencesi (Fail-Closed):
    Supervisor admission öncesi çökerse -> write_fd OS tarafından kapanır ->
    qit-launcher read()'den 0 (EOF) alır veya PDEATHSIG tetiklenir -> Anında _exit(1).
+---------------------------------------------------------------------------------------------------+
```

---

## 3. F-007 Containment: `pids.max` Bütçelemesi, `pids.events` ve Sınırlandırılmış Liveness Analizi

### 3.1 `pids.max = 1` Kısıtının İmkânsızlığı ve İş Parçacığı (Thread) Denkliği
A1-F-007 tartışmalarında alt süreç türetimini tamamen engellemek amacıyla önerilen `pids.max = 1` kuralı, işletim sistemi ve paralel hesaplama gerçekleri açısından **kabul edilemez ve uygulanamaz bir kısıttır**:

1. **Linux Çekirdeğinde Süreç ve İş Parçacığı (Thread) Denkliği:**
   - Linux çekirdeğinde NPTL altında her POSIX iş parçacığı (`pthread_create`), çekirdek zamanlayıcısı açısından bağımsız bir hafif süreçtir (`task_struct` / LWP).
   - Cgroup v2 `pids` denetleyicisi, süreçler (processes) ile iş parçacıkları (threads) arasında ayrım **YAPMAZ**. `pids.max`, cgroup içindeki toplam `task_struct` sayısını sınırlar.
   - `pids.max = 1` yapıldığında, ana Python süreci çalıştığı anda kota tükenir ($\text{current} = 1$). Sürecin tek bir ek iş parçacığı dahi açması çekirdek tarafından `EAGAIN` (`Resource temporarily unavailable`) hatasıyla engellenir.
2. **QIT Çözücü Motorlarının İhtiyaçları:**
   - QIT'in üretim çekirdeği olan **OR-Tools CP-SAT**, çok iş parçacıklı arama işçileri (`num_search_workers`) çalıştırır.
   - Sayısal kütüphaneler (NumPy, SciPy, OpenBLAS), doğrusal cebir işlemlerini hızlandırmak için dahili iş parçacığı havuzları açar.
   - Dolayısıyla `pids.max = 1` kısıtı, CP-SAT motorunu çökerterek çözücüyü iş göremez hale getirir.
3. **Ata ve Global Cgroup Limitleri (Ancestor/Global Limit Spillover):**
   - Cgroup v2 hiyerarşisinde `pids.max` limitleri yukarıdan aşağıya doğru kümülatiftir.
   - Yaprak cgroup'ta (`case_<id>`) limit yeterli olsa dahi, ata dilim olan `qit.slice/pids.max` veya sistem genelindeki cgroup kök limiti tükenirse, hem worker hem de supervisor süreçleri yeni thread/süreç açamayarak (`EAGAIN`) boğulabilir.
   - Bu nedenle yaprak `pids.max` bütçesi tek başına bağımsız bir ada değildir; üst dilim kapasitesiyle koordineli bütçelenmelidir.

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

---

### 3.3 `pids.events` Sayaç Mekaniği, Çekirdek Sürümleri ve Olay Kaybı
Worker süreci `pids.max` limitini aşacak şekilde çatallanmaya (`fork`) veya thread üretmeye çalıştığında:

1. Çekirdek çağrıyı derhal `EAGAIN` ile reddeder; host sisteminin PID alanı tükenmeye karşı korunur.
2. Çekirdek, cgroup dizinindeki `pids.events` dosyasında bulunan `max` sayacını monotonik olarak artırır.
3. **Olay Kaybı, Coalescing ve Çekirdek Bildirim Sınırları:**
   - `pids.events` dosyasındaki `max` alanı monotonik bir sayaçtır. Ancak `inotify`/`epoll` üzerinden gelen olay bildirimleri çekirdek tarafından birleştirilebilir (event coalescing) veya yüksek fork churn altında kenar tetiklemeleri (edge triggers) kaçırılabilir.
   - Supervisor, senkron anlık bildirim varsayamaz. Delta denetimi:
     $$\Delta M = M_{\text{current}} - M_{\text{baseline}} > 0$$
     aralıklı yoklama (polling) ve çıkış anı doğrulamasında kontrol edilir; pozitif delta görüldüğünde vaka `RESOURCE_LIMIT_EXCEEDED` olarak etiketlenir.

---

### 3.4 Yüksek Fork Churn Sırasında Liveness ve `pidfd_open` Yarışları
Kötü niyetli bir kodun `pids.max` kotası dahilinde çok hızlı alt süreç açıp kapatması (churning) durumunda:

1. **`pidfd_open` ve `ESRCH` Yarışı:** Supervisor `cgroup.procs` dosyasını okurken gördüğü bir PID, supervisor `pidfd_open()` çağırana kadar sonlanmış olabilir. Bu durumda çekirdek `ESRCH` döner. Bu durum bir sistem hatası değil, sürecin zaten kapandığının göstergesidir; supervisor döngüde bir sonraki PID'ye geçer.
2. **Liveness Varsayımları ve Sınırlı Tarama (Bounded Sweep):** Supervisor, fork churn döngüsünde sonsuz süre kilitli kalamaz. Tarama döngüsü azami adım sayısı ve `cleanup_timeout_s` ile sınırlandırılır. Süreçler sonlandırılamıyorsa liveness kaybı yaşanmadan fail-closed kilit işletilir.
3. **Katı Doğrulama Zinciri (PID Reuse Savunması):** Supervisor, açtığı `pidfd` üzerinden sinyal göndermeden önce:
   - `/proc/<pid>/stat` field 22 `starttime` değerini okur ve kayıtlı başlangıç zamanıyla tam eşleştiğini doğrular.
   - `/proc/<pid>/cgroup` dosyasını okur ve sürecin yaprak cgroup içinde olduğunu doğrular.
   - `/proc/<pid>/status` `Uid:` değerinin `qit-worker` olduğunu doğrular.
   - Bu üç koşuldan biri dahi başarısız olursa, `pidfd` derhal kapatılır; **SİNYAL GÖNDERİLMEZ**.

---

### 3.5 D-State (TASK_UNINTERRUPTIBLE) ve Sınırlandırılmış Liveness Analizi
1. **Kesintisiz Uyku Riski:** Bozuk disk I/O veya çekirdek kilidi nedeniyle kesintisiz uyku moduna (`TASK_UNINTERRUPTIBLE` / `D state`) giren süreçler `SIGKILL` sinyaline dahi yanıt veremez.
2. **Cgroup Boşaltılamama Açmazı:** Cgroup içinde tek bir D-state süreç kaldığı sürece `rmdir` `EBUSY` döner; cgroup fiziksel olarak silinemez.
3. **Sonsuz Bekleme Yasağı:** Supervisor sonsuz döngüde bekleyemez. Yapılandırılmış `cleanup_timeout_s` (varsayılan 5.0s, azami 10.0s) aşıldığında temizlik başarısız sayılır (`PhysicalCleanupEvidence` üretilmez) ve deftere durum **`BLOCKED_UNVERIFIED_CLEANUP`** olarak kilitlenir; recovery kesinlikle çalıştırılmaz.

---

## 4. `cgroup.freeze` Kararı ve NORM-02 Yasağının Korunması

### 4.1 Çekirdek Düzeyinde Dondurma Mekaniği, Fatal Sinyal ve Reaping Zamanlaması
Linux Cgroup v2 `cgroup.freeze` arayüzü, bir cgroup altındaki tüm süreçlerin çekirdek zamanlayıcısı tarafından durdurulmasını (`TASK_FROZEN`) hedefler. Ancak dondurma mekanizması sinyal teslimi ve temizlik açısından mutlak garantiler içermez:

1. **`SIGKILL` ve Fatal Sinyallerin İşlenmesi:**
   - Linux çekirdeği cgroup v2 freezer dokümantasyonuna göre, fatal sinyaller (`SIGKILL`) dondurulmuş süreçleri uyandırarak fesih (`exit`) yoluna sokar.
   - Ancak çekirdek sürümleri arasında, sinyalin teslim edilmesi, sürecin `TASK_FROZEN` durumundan `EXIT_ZOMBIE` durumuna geçmesi, subreaper tarafından toplanması (`reaping`) ve `cgroup.events` içinde `populated 0` değerinin okunması arasındaki zamanlama anlık değildir ve çekirdek yarışlarına tabidir.
   - **Thaw Döngüsü Koşullu Bir Karardır:** Bazı çekirdek sürümlerinde fatal sinyal alan süreçlerin tamamen temizlenebilmesi ve reaping döngüsünün tamamlanabilmesi için kısa süreli bir çözme (`thaw` / `cgroup.freeze = 0`) döngüsünün gerekip gerekmediği **A2/A4 sentetik testlerinde ampirik olarak test edilip doğrulanacak açık bir mimari karardır**.
2. **`SIGTERM` ve Yakalanabilir Sinyallerin Davranışı:**
   - `SIGTERM` gibi yakalanabilir sinyaller, süreç dondurulmuşken teslim edilemez; bekleyen sinyal kuyruğunda (`pending signals`) bekletilir. Sürecin bu sinyali işlemesi için cgroup'un çözülmesi zorunludur. Fork-bomb durumunda yeniden çözme saldırıyı tetikleyebileceğinden, acil sonlandırmada doğrudan doğrulanmış `pidfd` üzerinden **`SIGKILL`** tercih edilir.

---

### 4.2 `cgroup.freeze` Mekanizması İçin En Az Altı Doğrulanabilir Önkoşul
`cgroup.freeze`, sistemde kullanılabilmesi için **en az altı doğrulanabilir teknik önkoşul** şarttır:

1. **Önkoşul 1 (Çekirdek Desteği):** Ana makinede Linux çekirdeği $\ge 5.2$ olmalı ve yaprak cgroup dizininde `cgroup.freeze` kontrol dosyası mevcut bulunmalıdır.
2. **Önkoşul 2 (Yetki Delegasyonu):** Supervisor sürecinin, yaprak cgroup dizinindeki `cgroup.freeze` dosyasına yazma hakkına (`0644`, supervisor sahipliğinde) sahip olduğu doğrulanmalıdır.
3. **Önkoşul 3 (İki Evreli Dondurma Teyidi):** Supervisor `cgroup.freeze` dosyasına `1` yazdıktan sonra, `cgroup.events` dosyasında `frozen 1` durumunu okuyana kadar dondurmayı tamamlanmış saymamalıdır. Dondurma işlemi asenkrondur.
4. **Önkoşul 4 (Sinyal Teslim Semantiği Ayrımı):** Dondurulmuş süreçlerin zarif kapanma (`SIGTERM`) ile kapatılamayacağı, yalnızca `SIGKILL` ile tasfiye edilebileceği protokol seviyesinde kabul edilmelidir.
5. **Önkoşul 5 (PID Tespiti ve Pinleme Sınırları):** `cgroup.procs` dökümü `frozen 1` teyidi alındıktan sonra okunur ve `pidfd_open` ile tanıtıcılar alınır. **Bu işlem atomik bir anlık görüntü (snapshot) DEĞİLDİR; TOCTOU riskini mutlak olarak sıfırlamaz.** Dondurma anında yarım kalmış çatallanmalar veya çekirdek yarışları nedeniyle süreçler `ESRCH` verebilir; supervisor bunu transient durum olarak ele almalıdır.
6. **Önkoşul 6 (Çözme ve Boşalma Teyidi):** Sinyal iletimi sonrasında cgroup'un tamamen boşaldığı (`cgroup.events` `populated 0`) teyit edilmeden `rmdir` çağrılmamalıdır; gerekirse A2/A4'te belirlenecek kontrollü thaw döngüsü işletilmelidir.

---

### 4.3 NORM-02 Yasağının Mutlak Korunması ve İstisna Statüsü
1. **NORM-02'nin Tam Korunması:** `cgroup.kill` ve `killpg` çağrıları, denetçinin kendisini veya ata dilimleri yanlışlıkla yok etme riski nedeniyle Sürüm 1'de **KESİNLİKLE YASAKTIR**.
2. **Yaprak Cgroup İstisnası Statüsü:** Acil durumlarda yalnızca yaprak cgroup (`case_<id>`) ile sınırlı `cgroup.kill = 1` kullanımı önerisi, mevcut mimaride kabul edilmiş bir kural değildir; açıkça **`PROPOSED / NOT_APPROVED`** normatif revizyon statüsünde tutulur. İnsan operatör ve bağımsız denetçi onayı olmadan uygulanamaz.

---

## 5. Süreç Toplama (Reaping), Zombi Semantiği ve Cgroup Silme Güvencesi

### 5.1 Zombi Süreçler, Çekirdek Semantiği ve `rmdir` `EBUSY` Gerçeği
Zombi süreçlerin cgroup üzerindeki etkisi işletim sistemi ve çekirdek sürümü semantiği bakımından hassas bir konudur:

1. **Süreç Durumları (Process States):** Bir süreç feshedildiğinde (`exit`), bellek adres alanını ve açık dosya tanıtıcılarını serbest bırakır; ancak ebeveyni tarafından çıkış kodu okunana kadar (`waitpid`) süreç tablosunda **ZOMBİ (`EXIT_ZOMBIE` / `TASK_DEAD`)** olarak kalır ve `task_struct` çekirdekte tutulur.
2. **Cgroup Üyeliği ve `rmdir()`:** Çoğu Linux çekirdek sürümünde, bir cgroup dizininin `rmdir()` ile silinebilmesi için cgroup alt ağacında hiçbir `css_task` referansı kalmamış olması gerekir. Toplanmamış zombi süreçler cgroup veri yapısına bağlı kaldığı sürece çekirdek `rmdir()` çağrısına **`EBUSY`** döner. Ancak bu davranış tüm çekirdek konfigürasyonlarında peşinen mutlak bir garanti olarak varsayılamaz; ampirik olarak test edilmelidir.
3. **Wait/Reap ve Reparenting Ayrımı:** Cgroup'un temizlenebilmesi için supervisor, yetim kalan torun süreçleri evlat edinmeli (`PR_SET_CHILD_SUBREAPER`) ve `waitpid(-1, &status, WNOHANG)` döngüsü ile zombileri toplamalıdır. Kesin hükümler yerine gözlemlenebilir OS koşulları ve `rmdir`'in fiili dönüş kodu esas alınır.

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

### 5.3 `cgroup.procs` ve `cgroup.events` Semantiği ve Zorunlu Çift Doğrulama
- **`cgroup.procs` Dosyası:** O an cgroup'a bağlı canlı veya zombi görevlerin PID listesini içerir. Hızlı süreç sonlanmalarında anlık boş okunabilir (`EOF`), ancak bu tek başına çekirdek veri yapılarının tamamen boşaldığını kanıtlamaz.
- **`cgroup.events` Dosyası:** `populated` alanı (0 veya 1), cgroup alt ağacında yaşayan süreç bulunup bulunmadığını bildirir. Çekirdek sürümleri arasında zombi süreçlerin `populated` sayacına dahil edilip edilmediği farklılık gösterebilir. Bu nedenle `populated == 0` tek başına zombi yokluğunun mutlak kanıtı olarak kabul edilemez.
- **Zorunlu Çift Doğrulama Kuralı:** Supervisor, hem `cgroup.events` içinde `populated == 0` görmeli, hem `cgroup.procs` dosyasının boş olduğunu doğrulamalı, hem de subreaper `waitpid` döngüsünü tüketmelidir. Nihai kanıt ise `rmdir` sistem çağrısının fiziksel başarısıdır.

---

### 5.4 Fiziksel Silme, Path ABA ve Somut Kontrol/Başarısızlık Matrisi
Yalnızca `dirfd` tanıtıcısını açık tutmak veya yol üzerinde `ENOENT` görmek, fiziksel temizliğin güvenilir kanıtı için **tek başına yeterli değildir**:
1. **Path ABA ve Symlink Manipülasyonu Tehdidi:** Eğer temizlik yol dizesi üzerinden yapılırsa, saldırgan yaprak cgroup silindiği anda aynı yol üzerine yeni bir dizin veya sembolik bağ (symlink) yerleştirebilir.
2. **ENOENT Yanılgısı:** Yol dizesinde `stat` çağrısının `ENOENT` dönmesi, silinmek istenen gerçek cgroup'un silindiğini tek başına kanıtlamaz; silme çağrısı yanlış bir hedefe yönlendirilmiş olabilir.
3. **Somut Kontrol Protokolü:**
   - **Ata Tanıtıcısı:** `parent_dirfd = open("/sys/fs/cgroup/qit.slice/worker_cases", O_PATH | O_DIRECTORY | O_CLOEXEC)`.
   - **Silme Öncesi Kimlik Eşleştirme:** Açık `leaf_dirfd` üzerinde `fstat` ile `st_ino` ve `fstatvfs` ile `f_fsid` kontrol edilir; vaka başlangıcındaki `(boot_id, mount_id, cgroup_ino, nonce)` tuple'ı ile doğrulanır.
   - **Ebeveyn Altında Yol Eşleştirme:** `fstatat(parent_dirfd, slice_name, &st, AT_SYMLINK_NOFOLLOW)` çağrısının döndürdüğü `st.st_ino` değerinin `leaf_dirfd` inode'u ile birebir örtüştüğü doğrulanır (symlink veya yol değiştirme engeli).
   - **Atomik Dizin Silme:** `unlinkat(parent_dirfd, slice_name, AT_REMOVEDIR)` çağrılır.
   - **Silme Sonrası Doğrulama:** `fstatat(parent_dirfd, slice_name, ..., AT_SYMLINK_NOFOLLOW)` `ENOENT` dönmeli; aynı zamanda açık tutulan `leaf_dirfd` üzerinde bağlantı sayısının (`st_nlink`) düştüğü teyit edilmelidir.

#### Fiziksel Silme Hata ve Başarısızlık Matrisi

| Senaryo / Tehdit | Kontrol Noktası | Tespit Kriteri | Sistem Reaksiyonu ve Kilit |
| :--- | :--- | :--- | :--- |
| **Yol Değiştirme (Path ABA / Symlink)** | Silme öncesi `fstatat` vs. `leaf_dirfd` | `fstatat` inode $\ne$ `leaf_dirfd` `cgroup_ino` veya nesne symlink (`S_ISLNK`) | `unlinkat` çağrılmaz; sahte silme engellenir; durum **`BLOCKED_UNVERIFIED_CLEANUP`** kilitlenir. |
| **Hatalı Hedef Silinmesi** | Silme sonrası `leaf_dirfd` nlink denetimi | `leaf_dirfd` link count düşmemiş; başka nesne silinmiş | Kanıt imzalanmaz; sistem fail-closed **`BLOCKED_UNVERIFIED_CLEANUP`** olur. |
| **Zombi / Süreç Nedeniyle Silinememe** | `unlinkat` sistem çağrısı | Çekirdek `EBUSY` döner | Temizlik durdurulur; reaping tekrarlanır; zaman aşımında **`BLOCKED_UNVERIFIED_CLEANUP`**. |
| **Ata Dizin Tahrifatı** | `parent_dirfd` doğrulama | Inode veya mount kimliği uyuşmazlığı | Dizin silme reddedilir; durum **`BLOCKED_UNVERIFIED_CLEANUP`**. |
| **Yalnızca ENOENT Aldatmacası** | Yol yokken açık tanıtıcı durumu | `fstatat` `ENOENT` verirken `leaf_dirfd` inode'u halen canlı | Sahte kanıt üretimi reddedilir; **`BLOCKED_UNVERIFIED_CLEANUP`**. |

---

## 6. Kanonik Sıra: Durum Makinesi, Atomiklik, Çökme Pencereleri ve Koordinasyon

### 6.1 Uçtan Uca Süreç Yaşam Döngüsü Durum Makinesi

```
[1. PRE_SPAWN_INTENT]  (SQLite: spawn_intent_committed = TRUE, NORM-01)
         |
         v
[2. CGROUP_ALLOCATED]  (mkdir cgroup leaf, open O_PATH leaf_dirfd & parent_dirfd, record cgroup_ino, NORM-03)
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
         | (NORM-02: Targeted pidfd_send_signal / cgroup.freeze aday önlemi)
         v
[7. FROZEN_AND_PINNED]     (Aday: cgroup.events frozen==1 -> pin available PIDs via pidfd_open)
         |
         v
[8. REAPING_SUBREAPER]     (pidfd SIGKILL -> subreaper waitpid(-1, WNOHANG) collects tasks)
         |
         v
[9. CGROUP_EMPTY_VERIFIED] (cgroup.events populated==0 && cgroup.procs count==0)
         |
         v
[10. PHYSICAL_CLEANUP_PROVEN] (unlinkat via parent_dirfd -> verify ENOENT & inode drop -> mint proof, NORM-07)
         |
         v
[11. LEDGER_COMMITTED]     (SQLite BEGIN IMMEDIATE: write cleanup_proofs + consumed_cleanups)
         |
         v
[12. CLOSED]               (Close dirfds, release session memory, case TERMINAL)
```

---

### 6.2 OS Fiziksel Temizlik, SQLite Transaction'ı ve F-005 Tasarım Koordinasyonu
1. **Ayrık Arıza Etki Alanları (Failure Domains):** İşletim sistemi düzeyindeki cgroup silinmesi (`unlinkat`) ile SQLite veritabanındaki ACID transaction'ları tek bir atomik commit içinde birleştirilemez; sıralı bir protokol uygulanmak zorundadır:
   $$\text{Fiziksel Silme (OS)} \longrightarrow \text{Ed25519 Kanıt Üretimi} \longrightarrow \text{Defter Commit (SQLite)}$$
2. **PR #122 / A1-F-005 Tasarımı ile Olası Çelişkiler ve Koordinasyon:**
   - PR #122'de ([`WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md`](WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md)), vaka sonuçlarının mühürlenmesi (`commit_case_result`) vaka bittiği anda tek bir `BEGIN IMMEDIATE` işleminde metriklerin ve terminal durumunun yazılması olarak tasarlanmıştır.
   - Ancak NORM-07 kuralı uyarınca, fiziksel temizlik kanıtı (`TrustedCleanupProof`) üretilmeden vaka temizlenmiş sayılamaz. Eğer fiziksel temizlik worker süreci bittikten sonra gecikirse veya `EBUSY` nedeniyle başarısız olursa, defterdeki durum ne olmalıdır?
     - *Seçenek 1 (İki Evreli Commit):* Önce yürütme sonucu (`RUNNING -> EXECUTION_FINISHED`), temizlik sonrası ikinci işlemle terminal durum (`CLOSED` veya `BLOCKED_UNVERIFIED_CLEANUP`) yazılır.
     - *Seçenek 2 (Tekil Terminal Commit):* Temizlik kanıtı üretilene kadar vaka defterde `RUNNING` kalır; temizlik tamamlandığında sonuç ve temizlik kanıtı tek bir atomik transaction ile deftere commit edilir.
   - **Açık Koordinasyon Sınırı:** Bu sıralama ve durum geçişi mimari bir koordinasyon konusudur; henüz onaylanmış tek bir normatif kural haline getirilmemiştir (**`PROPOSED / PENDING_COORDINATION_AND_APPROVAL`**). İnsan operatör ve dış denetçi onayı olmadan bağlayıcı kural kabul edilemez.

---

### 6.3 Çökme Pencereleri ve Fail-Closed Davranış Güvencesi (NORM-12 İhlal Yasağı)

| Çökme Penceresi | Fiziksel Durum (OS) | Defter Durumu (SQLite) | Sistem Reaksiyonu ve Normatif Kilit |
| :--- | :--- | :--- | :--- |
| **Pencere A: Pre-Admission Çökmesi** ($T_{\text{spawn\_intent}} \to T_{\text{admitted}}$) | Süreç çatallanmış veya açılamamış; cgroup'a henüz tescil edilmemiş. | Vaka `RUNNING`; `admitted_at_utc IS NULL`; `spawn_intent_committed = TRUE`. | **`BLOCKED_UNADMITTED_CRASH`** (NORM-05). Sistem otomatik kurtarma yapmaz; durum `RUNNING` kalır; recovery **BLOCKED**. |
| **Pencere B: Yürütme Sırasında Çökme** ($T_{\text{admitted}} \to T_{\text{exit}}$) | Worker veya supervisor çökmüş; süreçler cgroup sınırlarında. | Vaka `RUNNING`; `admitted_at_utc` kayıtlı. | **OTOMATİK RECOVERY KESİNLİKLE YASAKTIR (NORM-12 / Recovery BLOCKED):** Supervisor yeniden başladığında hiçbir yetim süreci veya cgroup'u otomatik olarak öldüremez veya silemez. Fail-closed olarak kilitlenir; müdahale münhasıran **A5 İnsan Onay Kapısı** gerektirir. |
| **Pencere C: Post-Cleanup Pre-Ledger Çökmesi** ($T_{\text{rmdir}} \to T_{\text{ledger\_commit}}$) | Cgroup fiziksel olarak silinmiş (`ENOENT`); kanıt imzalanmış; ancak SQLite transaction commit edilemeden sistem çökmüş. | Vaka defterde halen `RUNNING` durumunda; kanıt deftere yazılmamış. | **`BLOCKED_POST_CLEANUP_CRASH`** (NORM-07, NORM-12). Sistem dizini bulamadığında sahte temizlik varsayamaz; otomatik replay yasaktır; vaka kilitli kalır (`RECOVERY_BLOCKED`). |

---

### 6.4 NORM-08 (`max_retries = 0`) ile Sistem-İçi Sınırlı Tekrar (Bounded Retry) Ayrımı
Kanonik mimaride iki farklı tekrar düzeyi bulunur ve bunlar birbirine karıştırılmamalıdır:

1. **NORM-08 Makro Düzey Vaka Tekrarı Yasağı (`max_retries = 0`):**
   - Başarısız olan, çöken, zaman aşımına uğrayan veya temizlenemeyen hiçbir vaka otomatik olarak baştan başlatılamaz, yeniden çalıştırılamaz veya `PENDING` durumuna geri döndürülemez. Vaka kalıcı olarak terminal duruma geçer.
2. **Sistem-İçi Sınırlı Tekrar (Mikro Düzey OS Gözlem ve Dayanıklılık Döngüsü):**
   - Bu kural, işletim sistemi düzeyindeki geçici (transient) durumlar için yapılan mikro tekrarları engellemez.
   - Örneğin: Fork churn sırasında `pidfd_open` çağrısının `ESRCH` dönmesi üzerine listedeki sonraki PID'ye geçilmesi; `cgroup.events` `populated == 0` bildiriminin zaman aşımı dahilinde periyodik kontrol edilmesi; veya SQLite kilit çatışmasında `busy_timeout` sınırları içinde sınırlı beklemeler yapılması sistem-içi mikro gözlem döngüleridir. Bunlar yeni bir vaka yürütmesi değildir ve NORM-08'i ihlal etmez.

---

## 7. Karar Matrisi: Aday Mimariler, Residual Riskler ve Denetçi Soruları

### 7.1 Karşılaştırmalı Aday Mimariler Tablosu

| Boyut / Kriter | Mimari A: Kanonik NORM-02 Korunumlu (Hedefli PIDFD + Subreaper + Dinamik `pids.max`) | Mimari B: Dondurma Destekli Korunumlu (Mimari A + `cgroup.freeze` Ön-Bariyeri) | Mimari C: Yaprak `cgroup.kill` İstisnalı (`PROPOSED / NOT_APPROVED`) |
| :--- | :--- | :--- | :--- |
| **NORM-02 Uyumu** | **Tam Uyumlu:** `cgroup.kill` ve `killpg` kesinlikle kullanılmaz. | **Tam Uyumlu:** Toplu sinyal göndermez; süreçleri durdurup hedefli `pidfd` ile sonlandırır. | **Norm İhlali:** NORM-02 revizyonu ve insan onayı gerektirir (`BLOCKED`). |
| **Fork-to-Exec Güvencesi** | `qit-launcher` + pre-exec borusu ile admission öncesi çözücü kodu yürütülmez. | `qit-launcher` + pre-exec borusu ile admission öncesi çözücü kodu yürütülmez. | `qit-launcher` + pre-exec borusu ile admission öncesi çözücü kodu yürütülmez. |
| **Fork-Bomb Dayanıklılığı** | Dinamik dar `pids.max` ile sınırlı; ancak aşırı hızlı churn'de denetçi döngüsü zorlanabilir. | **Yüksek:** `cgroup.freeze = 1` ile döngü dondurulur; ancak atomik snapshot değildir ve thaw ihtiyacı A2/A4'e tabidir. | **En Yüksek:** Yaprak cgroup içindeki tüm süreçler çekirdek tarafından tek çağrıda yok edilir. |
| **Zombi Reaping Güvencesi** | `PR_SET_CHILD_SUBREAPER` ile torunlar toplanır; `rmdir` `EBUSY` riski önlenir. | `PR_SET_CHILD_SUBREAPER` ile torunlar toplanır; `rmdir` `EBUSY` riski önlenir. | `PR_SET_CHILD_SUBREAPER` gereklidir; `cgroup.kill` sonrası zombiler toplanmalıdır. |
| **Çekirdek Gereksinimi** | Linux $\ge 5.3$ (`pidfd_open`). | Linux $\ge 5.3$ + cgroup v2 freezer (Linux $\ge 5.2$). | Linux $\ge 5.14$ (`cgroup.kill`). |
| **Mimari Tercih Hükmü** | **ÖNERİLEN BİRİNCİL ADAY (RECOMMENDED BASELINE)** | **ÖNERİLEN İKİNCİL ADAY (ENHANCED CANDIDATE)** | **ŞARTLI DEĞERLENDİRME (NOT APPROVED)** |

---

### 7.2 Kalan Riskler (Residual Risks)
1. **D-State Kilitlenmesi:** Çekirdek düzeyinde kesintisiz uyku moduna giren süreçler `SIGKILL` veya `cgroup.freeze` ile sonlandırılamaz; sistem zaman aşımı ile zorunlu olarak fail-closed `BLOCKED_UNVERIFIED_CLEANUP` durumunda kalır.
2. **Bellek / PID Tükenmesi ve Supervisor Koruması:** Kontrolsüz sistemlerde OOM killer'ın yanlışlıkla supervisor'ı hedeflemesi riski karşısında supervisor için `oom_score_adj = -1000` yapılandırması bir mimari öneridir; ancak unprivileged kullanıcı ortamında `CAP_SYS_RESOURCE` yetkisi gerektirdiğinden ve mevcut normatif yetki onayları kapsamında bulunmadığından bir zorunluluk değil, açık bir öneridir (`PROPOSED / NOT_APPROVED`).

---

### 7.3 Bağımsız Dış Denetçiye Açık Karar Soruları
1. *Soru 1 (Pre-exec Mimarisi):* Çok iş parçacıklı Python kısıtları göz önüne alındığında, bağımsız statik C başlatıcı (`qit-launcher`) kullanımı ve PDEATHSIG parent yarış denetimi, `clone3` sistem çağrısına göre yeterli ve doğrulanabilir bir izolasyon sınırı sağlamakta mıdır?
2. *Soru 2 (`pids.max` Bütçelemesi):* OR-Tools CP-SAT ve OpenBLAS iş parçacığı gereksinimleri dikkate alındığında, dinamik iş yükü formülü DoS saldırılarını engellemekte ampirik olarak yeterli bir denetim sağlar mı?
3. *Soru 3 (`cgroup.freeze` Adaylığı):* Dondurulmuş süreçlerde `SIGKILL`'in thaw gerektirip gerektirmediğinin A2/A4 ampirik testlerine bırakılması karşısında, `cgroup.freeze` mekanizması NORM-02'yi bozmayan resmi bir aday mitigasyon olarak onaylanmalı mıdır?
4. *Soru 4 (Zombi Reaping):* `PR_SET_CHILD_SUBREAPER` mekanizması, tek kullanıcılı Linux ana bilgisayarında torun süreçlerin reparenting riskini ve cgroup `rmdir` `EBUSY` açmazını çözmek için tam ve yeterli midir?
5. *Soru 5 (Fail-Closed Kilitleri):* Pre-admission (`BLOCKED_UNADMITTED_CRASH`) ve post-cleanup (`BLOCKED_POST_CLEANUP_CRASH`) durumlarında otomatik kurtarmanın tamamen kilitlenmesi ve A5 onay kapısına bağlanması kurumsal güvenlik açısından onaylanmakta mıdır?

---

### 7.4 Gelecek A2 / A4 Aşamaları İçin Koşulabilir Test Tasarımı (YALNIZ PLAN)

> [!WARNING]
> **YALNIZCA GELECEKTEKİ SENTETİK TEST PLANI ÖRNEĞİDİR**
> **GERÇEK HOSTA UYGULANABİLİR YÜRÜTME TALİMATI DEĞİLDİR — TÜM TESTLER `NOT_RUN` DURUMUNDADIR.**
> A1 aşamasında bu testler koşturulamaz. A2–A5 yetkisi verilmeden işletilemez. M3/NORM-06 kapısı BLOCKED kalmaya devam eder.

Kanonik kaynaklarla ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) ve [`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md)) birebir eşleşen doğrulanmış test kimlikleri ve beklenen sonuçlar:

- **`OB-07` (Cgroup v2 Delegasyon Kaçışı ve Sınır Aşımı):** Worker sürecinin cgroup kontrol dosyalarına (`memory.max`, `pids.max`, `cgroup.subtree_control`) yazma denemesi; çekirdeğin `EACCES`/`EPERM` döndürdüğünün ve limitlerin değişmediğinin doğrulanması.
- **`OB-10` (Pidfd TOCTOU ve Yaşam Döngüsü Sınır Testi):** PID geri dönüşümü simülasyonu; starttime ve cgroup üyeliği uyuşmazlığında sistemin sıfır sinyal (`signal_count = 0`) ilettiğinin ve işlemi fail-closed reddettiğinin doğrulanması.
- **`NS-05` (Fork-Bomb Dayanıklılığı ve Kaynak Limit Stres Testi):** Kötü niyetli fork döngüsünde çekirdeğin `EAGAIN` döndürdüğünün, `pids.events` `max` deltasının pozitif arttığının ve supervisor'ın vakayı kaynak ihlaliyle sonlandırdığının doğrulanması.
- **`NS-06` (Zombi Süreç Temizliği ve Reaping Testi):** Worker öldükten sonra geride kalan yetim torun zombi süreçlerin `PR_SET_CHILD_SUBREAPER` ile supervisor tarafından toplanması ve cgroup silme (`rmdir`) adımının `EBUSY` almadan tamamlandığının doğrulanması.
- **`NS-07` (Kaçak Süreç Tespiti ve Hedefli Sinyal Testi):** Cgroup içinde türeyen yetim/kaçak süreçlerin taranması, doğrulanması ve `pidfd_send_signal` ile güvenli tasfiyesinin doğrulanması.
- **İlgili Diğer Testler:** `OB-08` (Restart ve PID reuse simülasyonu); `NS-04`, `NS-17`, `NS-24` (Temizlik kesinti ve sahte kanıt enjeksiyonu testleri).

---

## 8. Önceki F-006 Mitigasyon Planındaki Hatalı/Aşırı Kesin İfadeler İçin Gerekçeli Delta

Mevcut kanonik belgelerin sessizce değiştirilmesini önlemek ve şeffaf denetim sağlamak amacıyla, önceki plan ve tartışma belgelerindeki teknik varsayımlar ile gerekçeli düzeltmeler aşağıda listelenmiştir:

| Madde / Konu | Önceki Taslaklardaki Varsayım / İfade | Çekirdek / İşletim Sistemi Gerçeği | Gerekçeli Mimari Düzeltme (Delta) |
| :--- | :--- | :--- | :--- |
| **Delta 1: Zombi Süreçler ve Cgroup Silme** | Önceki taslaklarda zombi süreçlerin cgroup silinmesine engel olma durumu belirsiz bırakılmış; doğrudan çocukların `proc.wait()` ile toplanması yeterli görülmüştü. | Çoğu Linux çekirdek sürümünde içinde yaşayan veya toplanmamış zombi (`EXIT_ZOMBIE`) bulunan cgroup dizini `rmdir()` ile silinemez; `EBUSY` döner. Ancak bu çekirdek semantiğine bağlıdır. | Zombi durumları, reparenting ve wait/reap yükümlülüğü ayrıştırılmış; torun zombilerin `PR_SET_CHILD_SUBREAPER` ile toplanması ve fiili `rmdir` sonucunun esas alınması kararlaştırılmıştır. |
| **Delta 2: Dondurulmuş Süreçlere Sinyal Teslimi ve Thaw** | Önceki tartışmalarda dondurulmuş süreçlerin sinyallenmesi için mutlak thaw gerektiği veya tam tersine thaw'a hiçbir durumda gerek olmadığı gibi kesin iddialar öne sürülmüştü. | Linux 5.2+ cgroup v2 freezer mimarisinde `SIGKILL` fatal sinyali süreci uyandırıp çıkış yoluna sokar; ancak zamanlama ve reaping semantiği çekirdek yarışlarına tabidir. | Thaw döngüsünün zorunlu olup olmadığı kesin bir hüküm olarak yazılmamış; A2/A4 sentetik testlerinde ampirik olarak doğrulanacak açık bir karar olarak koşullandırılmıştır. |
| **Delta 3: `pids.max = 1` Katı Önerisi** | `WP7_A1_DECISION_RECORD_DRAFT.md` içinde alt süreç çatallanmasını önlemek için `pids.max = 1` kuralı tartışılmıştı. | Linux'ta thread ve process çekirdek düzeyinde aynıdır (`task_struct`). `pids.max = 1`, OR-Tools CP-SAT arama worker'larını ve OpenBLAS'ı derhal `EAGAIN` ile çökertir. | `pids.max` sabit 1 yapılamaz; iş yükü profiline göre formülle bütçelenmeli, ata cgroup taşmaları gözetilmeli ve `pids.events` deltası ile izlenmelidir. |
| **Delta 4: `clone3` ve Launcher Güvenliği** | Önceki tartışmalarda `clone3` desteği yoksa sessizce standart fork yoluna düşülmesi riski bulunuyordu. | Standart fork pre-exec penceresini açık bırakır. Ayrık C launcher'ı ise hostta kod çalıştırma tehdidi taşır. | Pre-exec bariyeri `qit-launcher` ile kurulmuş; launcher için PDEATHSIG parent yarış denetimi, FD izolasyonu ve temiz ortam tehdit modeli eklenmiştir. |
| **Delta 5: Python Çok İş Parçacıklı Ortamda `preexec_fn`** | Bazı ön tartışmalarda fork-to-exec bariyerinin Python `preexec_fn` içinde bir pipe ile kurulabileceği düşünülmüştü. | Multithread Python süreçlerinde `preexec_fn` kullanımı async-signal-safety ihlalleri ve glibc malloc deadlock riskleri taşır. | Pre-exec bariyeri Python çalışma zamanından ayrı, minimal ve bağımsız bir C başlatıcı (`qit-launcher`) ile kurulmalıdır. |

---

## 9. Sonuç ve Yetki Kapanış Özeti

Bu teknik çözüm tasarımı belgesi; A1-F-006 ve A1-F-007 bulguları için çelişkileri ayıran, çekirdek gerçekleriyle uyumlu, NORM-01..12 ve DEC-0023..26 standartlarını tavizsiz koruyan uygulanabilir bir teknik tasarım çerçevesi sunmaktadır.

- **Mevcut Durum:** A1 aşaması `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` statüsündedir.
- **Bulgular:** 13 güvenlik bulgusu `OPEN` olarak kalır; A1-F-006 `BLOCKED`, A1-F-007 `REWORK` olarak önerilir.
- **Ampirik Kilit:** A2–A5 aşamaları `NOT_AUTHORIZED`; 35 negatif test `NOT_RUN`; nihai M3 / NORM-06 kapanışı ve recovery mekanizmaları **`BLOCKED`** statüsünü korur.
- **Giriş Dokunulmazlığı:** `DEC-0025` yerel girdisine dokunulmamıştır.
