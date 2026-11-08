# WP7 A1 — Bağımsız Güvenlik Denetçisi Devir ve İnsan Karar Kaydı Paketi (INDEPENDENT AUDIT HANDOFF & DECISION RECORD)

**Belge Kimliği:** `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md`
**Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Bağımsız Dış Güvenlik Denetimi ve İnsan Onayı Bekliyor)
**Tarih:** 2026-11-08
**İlgili GitHub Issue:** [Issue #115](https://github.com/itopall/QIT/issues/115) (`[M3/WP7][A1] Bağımsız güvenlik denetçisi handoff ve insan karar kaydı hazırlığı`)
**Kanonik Referanslar:** Merged PR #109, #111, #113, #114; [`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md), [`WP7_A1_EXTERNAL_REVIEW_HANDOFF.md`](WP7_A1_EXTERNAL_REVIEW_HANDOFF.md), [`WP7_A1_FINDINGS_REGISTER.md`](WP7_A1_FINDINGS_REGISTER.md), [`WP7_A1_ADVERSARIAL_REVIEW.md`](WP7_A1_ADVERSARIAL_REVIEW.md), [`WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`](WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md), [`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md); NORM-01–12; DEC-0023, DEC-0024, DEC-0026.

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YETKİ KISITLARI VE DURUM KİLİTLERİ BİLDİRİMİ:**
> 1. **Denetim Hazırlığı Niteliği:** Bu belge, A1 mimari karar paketini **gerçek bağımsız harici güvenlik denetçisine sunulabilir** hale getirmek, denetçi görüşünü izlenebilir biçimde toplamak ve A1 için resmi insan karar kaydını hazırlamak amacıyla düzenlenmiştir.
> 2. **Sıfır Bağımsız Denetim İddiası:** Bu belge veya hiçbir yapay zekâ ajanının (ChatGPT, Codex, Claude, Antigravity) çalışması **bağımsız dış güvenlik denetiminin yapıldığına, A1'in kabul edildiğine veya A2'nin yetkilendirildiğine dair kanıt DEĞİLDİR**. Yapay zekâ ajanları kendi çalışmalarını bağımsız denetim olarak nitelendiremez.
> 3. **A1 Karar Kapısı Durumu:** A1 kapısı `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` statüsündedir; açık 13 güvenlik bulgusu (`A1-F-001` – `A1-F-013`) çözüldü sayılarak kapatılamaz.
> 4. **A2–A5 Yetki Yasağı:** A2 (Sentetik ortam kurulumu), A3 (Test harness ve enjeksiyon hazırlığı), A4 (Sentetik uygulama ve test icrası) ve A5 (Üretim kurtarma) aşamaları **KESİNLİKLE YETKİLENDİRİLMEMİŞTİR** (`NOT_AUTHORIZED`). Her aşama müstakil insan kararı ve ayrı bir PR gerektirir.
> 5. **M3 ve NORM-06 Durumu:** `M3` genel araştırma hattı ve `NORM-06` standardı katı biçimde **`BLOCKED`** durumundadır.
> 6. **Ampirik OS Testleri:** PR-A (`NS-01–25`, 25 negatif güvenlik testi) ve PR-B (`OB-01–10`, 10 işletim sistemi sınır testi) kapsamındaki **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler A1 aşamasında koşturulamaz ve koşturulmadan ampirik olarak `PASS` sayılamaz.
> 7. **Kurtarma ve Operasyonel Müdahale Blokajı:** Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde **`BLOCKED`** durumundadır; `qit-admin unlock-crash` CLI prosedürü şu anda uygulanabilir/izinli bir operasyonel mekanizma DEĞİLDİR.
> 8. **Hassas Yerel Girdi Dokunulmazlığı:** `DEC-0025` yerel hassas girdisi ve gerçek yetkilendirme dosyaları `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 9. **Sıfır Sistem/Kod Müdahalesi:** İşletim sistemi konfigürasyonu, çekirdek parametresi, systemd servisleri, veritabanı şema geçişi (migration), üretim kodu, test çalıştırma veya sudo/root yetkisi kesinlikle kullanılmamıştır.

---

## 1. 13 Güvenlik Bulgusunun Kısa İzlenebilirlik Matrisi

Aşağıdaki matris; kanonik karar paketi, bulgular kütüğü ve mitigasyon planlarının çapraz kontrolüyle hazırlanmış olup, her bulgunun risk düzeyini, mimari mitigasyonunu, kalan riskini, mimari kanıtını, A2/A4'e ertelenen ampirik kanıtını ve bağımsız denetçinin yanıtlaması gereken soruları özetler.

| Bulgu ID & Başlık | Önem & Durum | Önerilen Mitigasyon | Kalan Risk (Residual Risk) | Mimari Kanıt | Ertelenen Ampirik Kanıt (A2/A4) | Bağımsız Denetçi Karar Sorusu |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A1-F-001**<br>Ebeveyn Dizin ve Paylaşımlı Mount Manipülasyonu | **CRITICAL**<br>`OPEN`<br>(Öneri: `REWORK`) | 5 Katmanlı Savunma: Kökten itibaren `root:root 0755` ebeveyn zinciri; defter/anahtar dizinleri `0700`/`0750`; systemd `InaccessiblePaths=/run/qit`, `TemporaryFileSystem=/dev/shm:ro`, `ProtectSystem=strict`; çekirdek mount NS (`CLONE_NEWNS`, `MS_SLAVE`); `fs.protected_symlinks=1`. | Çekirdek/root zafiyetleri, paylaşımlı POSIX depolama sınırları, konfigürasyon sürüklenmesi (drift). | `WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`, Varlık/İzin Matrisi, Trusted Parent Chain İnvaryantı. | `OB-01` (Aynı UID/GID), `OB-02` (Parent-dir rename/unlink), `OB-09` (Ad alanı kaçışı), `NS-25` (Yetkisiz defter mutasyonu) [Tümü `NOT_RUN`]. | Root ebeveyn zinciri ve systemd path kısıtlamaları, konteyner/VM katmanı olmadan worker süreçlerinin dosya sistemi tahrifatını engellemek için yeterli midir? POSIX ACL mirasını tamamen engellemek için ek LSM şart mıdır? |
| **A1-F-002**<br>Yerel Soket Üzerinden Kör İmza Orakılı | **HIGH**<br>`NEEDS_EVIDENCE`<br>(Öneri: `REWORK`) | `qit-auth` Unix soketi `/run/qit/auth/auth.sock` (`0660`, ebeveyn `0750`); `SO_PEERCRED` ile supervisor UID doğrulaması; tek kullanımlık `signing_nonce`, oturum belirteci ve zaman damgası; defterde `PENDING` kaydı bulunmayan hash'e imza üretilmeme (çapraz kontrol). | Supervisor sürecinin bellek seviyesinde ele geçirilmesi durumunda meşru formatta sahte imza talebi iletmesi. | İmza protokolü durum şeması, nonce ve defter çapraz doğrulama sözleşmesi. | `OB-04` (Soket izinleri), `OB-06` (Anahtar bellek koruması - mlock, MADV_DONTDUMP) [Tümü `NOT_RUN`]. | `SO_PEERCRED` denetimine ek olarak imza taleplerinin operatörce önceden imzalanmış oturum manifesti içermesi zorunlu olmalı mıdır? Donanımsal HSM/TPM olmadan yerel imzalayıcı kabul edilebilir mi? |
| **A1-F-003**<br>Anahtar İptal Dağıtım Gecikmesi ve Bayat İmzalar | **HIGH**<br>`OPEN`<br>(Öneri: `REWORK`) | Defterde atomik `key_registry` tablosu (`ACTIVE`, `REVOKED`, `EXPIRED`); bellek içi statik önbellek yasağı; her yetki doğrulamasında canlı defter durumunun atomik sorgulanması; iptal edilen anahtarla imzalanmış işlemlerin derhal fail-closed reddedilmesi. | Defterin çöktüğü veya ulaşılamadığı pencerede bayat imzaların doğrulanamaması sonucu sistem kilitlenmesi. | Önbelleksiz atomik sorgu sözleşmesi, anahtar yaşam döngüsü şeması. | `NS-08` (Geçersiz anahtar imzası), `NS-10` (İptal edilmiş anahtar ile işlem denemesi) [Tümü `NOT_RUN`]. | Dağıtık olmayan tekil defter yapısında önbelleksiz sorguyla iptal gecikmesi sıfır kabul edilebilir mi? İptal anında çalışan tüm aktif worker'ların derhal zorla sonlandırılması kuralı eklenmeli midir? |
| **A1-F-004**<br>SQLite WAL `-shm` Paylaşımlı Bellek Tahrifatı ve Kilit Çatışması | **HIGH**<br>`NEEDS_EVIDENCE`<br>(Öneri: `REWORK`) | Defter dizinine (`/var/lib/qit/ledger`) doğrudan dosya erişiminin bütünüyle yasaklanması (`0700`); Öncelikli Model: İzole Unix soket RPC servisi (`/run/qit/verifier/verifier.sock`, `0660`); Şartlı Snapshot: Yalın kopyalama yasağı, `BEGIN IMMEDIATE` veya `sqlite3_backup` ile kilit altında tutarlı kopyalama. | RPC modelinde yüksek doğrulama trafiğinde kuyruk gecikmesi (backpressure); Snapshot modelinde dosya kopyalama I/O yükü. | Verifier RPC erişim mimarisi, soket izinleri, WAL `-shm` doğrudan erişim yasağı sözleşmesi. | `OB-03` (Defter dosya erişim engeli), `NS-21` (SHM manipülasyonu), `NS-22` (Kilit çatışması/SQLITE_BUSY) [Tümü `NOT_RUN`]. | SQLite defterinde snapshot kopyalamanın getireceği yarış riskleri nedeniyle izole Unix soket RPC servisi tek zorunlu standart yapılmalı mıdır? |
| **A1-F-005**<br>Salt-Okunur Doğrulayıcıda Snapshot Tazeliği ve Tutarlılık Gecikmesi | **MEDIUM**<br>`OPEN`<br>(Öneri: `REWORK`) | Snapshot'ın son commit SHA'sı, monotonic event sequence ID ve zaman damgasıyla imzalı kriptografik manifest (`snapshot_manifest.json`) ile mühürlenmesi; canlı defter commit hash'i ile manifest uyuşmazlığında fail-closed `SNAPSHOT_STALE_ERROR` (zero-lag kuralı). | Yüksek işlem hacimli ortamlarda commit trafiğinin hızlı ilerlemesi nedeniyle doğrulama retlerinin sıklaşması (liveness/throughput riski). | Snapshot manifest şartnamesi, tazelik doğrulama protokolü. | `NS-18` (Snapshot tutarlılığı), `NS-20` (Checkpoint yarışı) [Tümü `NOT_RUN`]. | Sıfır gecikme kuralı altında snapshot yerine canlı RPC doğrulayıcısının zorunlu tutulması operasyonel süreklilik için şart mıdır? |
| **A1-F-006**<br>Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage) | **CRITICAL**<br>`OPEN`<br>(Öneri: `BLOCKED`) | Systemd delegasyonu (`/sys/fs/cgroup/qit.slice/worker_cases/case_<id>/`); kontrol dosyalarına worker erişim yasağı; Pre-Admission Mimarisi: `clone3(CLONE_INTO_CGROUP)` veya `sync_pipe` handshake bariyeri (spawn sonrası cgroup'a taşıma kesinlikle yasak); Dinamik `pids.max` profil bütçesi; Çift Yönlü Boşalma (`populated==0` VE `cgroup.procs` boş); Sıralı Fiziksel Silme (`rmdir`); Subreaper / PID-NS. | Çekirdek cgroup v2 bellek/durum senkronizasyon hataları; çekirdek içi yarış durumları. | `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`, 12 durumlu yaşam döngüsü durum makinesi, pre-admission handshake şartnamesi. | `OB-07` (Cgroup delegasyon/kaçış), `NS-06` (Zombi süreç temizliği), `NS-07` (Kaçak süreç tespiti ve kanıt sahteleme) [Tümü `NOT_RUN`]. | `PR_SET_CHILD_SUBREAPER` mı yoksa worker için izole PID namespace (`CLONE_NEWPID`) mi reparenting riskini daha kesin çözer? `clone3` desteği yokluğunda `sync_pipe` geri çekilme bariyeri eşdeğer güvenlik sağlar mı? |
| **A1-F-007**<br>Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb ile Hizmet Engelleme | **HIGH**<br>`OPEN`<br>(Öneri: `REWORK`) | Çözücü iş yükü profiline dayalı dinamik `pids.max` bütçesi; aşımda çekirdek `EAGAIN` + `pids.events.max` baseline/delta ($\Delta M > 0$) tespiti; supervisor tarafından `cgroup.procs` üzerinden `pidfd_open` ve hedefli `pidfd_send_signal` (SIGTERM -> SIGKILL); fail-closed `BLOCKED_UNVERIFIED_CLEANUP` kilitlenmesi; NORM-02 `cgroup.kill` yasağının tavizsiz korunması. | Dinamik kota aşımında hızlı fork/exit yarışlarının hedefli pidfd sonlandırmasını geciktirmesi; PID geri dönüşümü (recycling); temizliğin gecikmesi sonucu sistemin `BLOCKED` kilitlenmesi (artık DoS). | Dinamik `pids.max` bütçeleme protokolü, delta sayacı şartnamesi, circuit breaker fail-closed mantığı. | `NS-05` (Fork-bomb dayanıklılığı/PID reuse), `OB-10` (Pidfd TOCTOU ve fallback reddi) [Tümü `NOT_RUN`]. | NORM-02'nin mutlak `cgroup.kill` yasağı tavizsiz korunmalı mıdır; yoksa circuit breaker aşamasında hedefli pidfd'nin tükendiği durumlar için son çare (last resort) olarak kontrollü bir `cgroup.kill` istisnası normatif olarak değerlendirilmeli midir? |
| **A1-F-008**<br>Çok İş Parçacıklı Ortamda FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı | **HIGH**<br>`NEEDS_EVIDENCE`<br>(Öneri: `REWORK`) | Çok katmanlı savunma: 1) Doğum anında `posix_spawn_file_actions_addclose` ve spawn zamanı `close_range(3, ~0, 0)`; 2) Seccomp cBPF ile `sendmsg`, `recvmsg`, `socketcall` çağrılarının toptan engellenmesi; 3) İzole IPC/mount namespace (`InaccessiblePaths=/run/qit`, `TemporaryFileSystem=/dev/shm`, `CLONE_NEWIPC`, `CLONE_NEWNET`); 4) Tek iş parçacıklı minimal launcher. | Çözücü kütüphanelerinin (OpenBLAS/CP-SAT) içsel haberleşme gereksinimleri nedeniyle bazı syscall engellerinde çalışma zamanı uyumsuzluğu. | Minimal launcher şartnamesi, seccomp BPF syscall filtre listesi, IPC namespace spesifikasyonu. | `OB-05` (Açık FD dökümü), `NS-03` (FD sızıntı simülasyonu) [Tümü `NOT_RUN`]. | Worker süreçlerinde `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması CP-SAT ve OpenBLAS ile tam uyumlu mudur, yoksa LSM/eBPF düzeyinde kontrol mesajı denetimi mi gereklidir? |
| **A1-F-009**<br>Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi | **HIGH**<br>`OPEN`<br>(Öneri: `REWORK`) | Pre-exec `sync_pipe` handshake ile başlatma penceresinin mikrosaniyelere indirilmesi; çökmede fail-closed `BLOCKED_UNADMITTED_CRASH` durumuna geçiş; mevcut sistemde recovery kilidinin katı biçimde `BLOCKED` olması; tasarlanan `qit-admin unlock-crash` prosedürünün şu anda yetkili/izinli olmadığı (A5 kapısı taslağı); otomatik zaman aşımı ile kurtarma yasağı. | Fail-closed kilitlenme sonucunda sistemin insan operatör ve resmi onay kapısı açılana kadar iş kabulünü durdurması (operasyonel liveness riski). | Pre-admission senkronizasyon bariyeri zamanlama analizi, taslak kurtarma prosedürü spesifikasyonu. | `NS-13`, `NS-14`, `NS-15` (Pre-admission çökme enjeksiyonları) [Tümü `NOT_RUN`]. | Pre-admission çökme durumlarında sistemin fail-closed kilitlenmesi operasyonel risk yaratsa da en yüksek güvenlik seviyesi için tek kabul edilebilir yaklaşım mıdır? |
| **A1-F-010**<br>Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi | **HIGH**<br>`NEEDS_EVIDENCE`<br>(Öneri: `REWORK`) | Sıralı Protokol: 1) Çift yönlü boşalma doğrulaması (`populated=0` VE `cgroup.procs` boş); 2) Fiziksel cgroup silinmesi (`rmdir`) ve `ENOENT` kesinleşmesi -> ardından imzalı `TrustedCleanupProof` üretimi; 3) Tekil atomik defter commit (`BEGIN IMMEDIATE`, `max_retries=0`); Post-cleanup crash durumunda fail-closed `BLOCKED_UNCOMMITTED_CLEANUP` kilitlenmesi (otomatik replay/retry kesinlikle yasak; açık BLOCKER). | Fiziksel silme ile defter commit arasındaki pencerede meydana gelen çökmelerde sistemin kilitli kalması ve insan müdahalesi gerektirmesi. | Sıralı temizlik durum makinesi (S-09 -> S-10 -> S-11), atomik transaction şartnamesi, F-006 mitigasyon planı. | `NS-04`, `NS-17`, `NS-24` (Temizlik kesinti ve sahte kanıt testleri) [Tümü `NOT_RUN`]. | Fiziksel cgroup silinmesi sonrasında ancak commit öncesinde çöken sistemin otomatik replay yerine katı `BLOCKED` kilitlenmeyle insan onayına bırakılması güvenlik bütünlüğünü garanti etmek için zorunlu mudur? |
| **A1-F-011**<br>Konteynerize Ortamda Sabit `boot_id` ve PID Yeniden Kullanımı | **HIGH**<br>`OPEN`<br>(Öneri: `REWORK`) | Salt `/proc/sys/kernel/random/boot_id`'ye güvenilmemesi; sistem başlangıcında tmpfs üzerinde (`/run/qit/instance_nonce`) 256-bit kriptografik rastgele değer üretilip belleğe kilitlenmesi; tüm defter kayıtları ve yetkilerin hem `boot_id` hem `instance_nonce` değerine bağlanması; yeniden başlatmada eski oturum yetkilerinin geçersiz kalması. | `/run` alanının yanlışlıkla kalıcı depolamaya bind-mount edilmesi. | Instance nonce yaşam döngüsü şartnamesi, çift katmanlı oturum bağlama protokolü. | `OB-08` (Restart ve PID reuse simülasyonu) [`NOT_RUN`]. | Geçici dosya sistemindeki instance nonce, sanallaştırılmış ortamlarda yeniden başlatma tespitinde mutlak güvence sağlar mı? |
| **A1-F-012**<br>Yedekten Geri Yüklemede Monotonluk Kaybı ve Defter Geri Sarma | **HIGH**<br>`OPEN`<br>(Öneri: `REWORK`) | Deftere monoton sayaç (`monotonic_event_seq`) eklenmesi; **Zorunlu Dış Güven Çıpası (External Trust Anchor) Önkoşulu:** Sayaç yalnızca defterde tutulursa veritabanı kendi rollback'ini tespit edemez; SQLite dışı bağımsız dış çıpa (TPM NVRAM, OS mühürlü durum veya harici audit log) zorunlu mimari önkoşul ve karar engelidir (`BLOCKER`); geri yükleme münhasıran A5 kapısına tabidir; imzalı `restore_manifest.signed` zorunludur; uyuşmazlıkta fail-closed `BLOCKED_ROLLBACK_DETECTED`. | Harici güven çıpasının veya operatör imza anahtarının fiziksel tahribatı. | Dış güven çıpası mimari şartnamesi, monoton dizi şeması, A5 yetkilendirme sözleşmesi. | `NS-23` (Yedek geri yükleme ve rollback tespiti), `OB-02` [Tümü `NOT_RUN`]. | TPM/NVRAM veya harici bağımsız imza sunucusu tabanlı bir dış güven çıpası olmadan salt yerel disk mühürleri geri yükleme bütünlüğünü garanti etmekte yeterli midir? |
| **A1-F-013**<br>Ampirik İşletim Sistemi Sınırı ve Yetenek Kanıtı Yokluğu | **CRITICAL**<br>`NEEDS_EVIDENCE`<br>(Öneri: A1: Koşullu Ertelenen Doğrulama; Nihai M3/NORM-06: `BLOCKED`) | İkili Eksen Yaklaşımı: A1 mimari tasarım kapısı (tehdit modeli, mitigasyon planları, denetçi soruları, karar matrisi) olarak değerlendirilir ve ampirik kanıt yokluğu A1 mimarisini döngüsel kilitlemez; ampirik işletim sistemi testleri (NS-01–25 ve OB-01–10 olmak üzere 35 test) A2/A3/A4 yetkili aşamalarına ertelenir; testler koşturulmadan ampirik olarak PASS sayılamaz ve M3 genel durumu ile NORM-06 standardı KESİNLİKLE `BLOCKED` kalır. | Kağıt üzerindeki tasarımın Linux çekirdeğinin belirli alt sürümlerinde beklenmeyen davranış sergilemesi. | İzlenebilirlik matrisi, test şartnameleri, ikili eksen analiz modeli. | NS-01–25 ve OB-01–10 olmak üzere 35/35 tam PASS koşu logları [Şu an: 35/35 `NOT_RUN`]. | A1 aşamasında ampirik test kanıtının ertelenmesi ve A4 aşamasında bağımsız denetçi gözetiminde koşturulması metodolojik olarak kabul edilebilir bir güvenlik mühendisliği pratiği midir? |

---

## 2. A1 Kapısında Karar Gerektiren Kritik Mimari Seçenekler ve Ret Kriterleri

A1 kapısı tasarım belirsizliklerini peşinen "çözüldü" diyerek kapatamaz. Aşağıdaki 5 ana kümede yer alan mimari seçenekler, açık alternatifleri ve katı ret kriterleriyle bağımsız denetçinin değerlendirmesine ve insan operatörün kararına sunulmuştur:

### 2.1 Küme 1: Dosya Sistemi Sınırı ve Ebeveyn Dizin İzolasyonu (A1-F-001)
- **Açık Alternatifler:**
  - *Alternatif 1A (Önerilen Mimari - Host DAC + Systemd Mount Namespace):* Kökten itibaren `root:root 0755` ebeveyn zinciri, defter/anahtar için `0700` alt dizinler, worker için `InaccessiblePaths=/run/qit`, `TemporaryFileSystem=/dev/shm:ro`, `ProtectSystem=strict` ve `CLONE_NEWNS` (MS_SLAVE).
  - *Alternatif 1B (Daha Sıkı İzolasyon - Ephemeral Chroot / Pivot_Root):* Her worker vakası için yalnızca Python ve çözücü kütüphanelerini içeren geçici, salt-okunur bir dosya sistemi hiyerarşisi oluşturulması (`pivot_root`).
  - *Alternatif 1C (Tam Sanallaştırma / MicroVM):* Firecracker veya gVisor tabanlı çekirdek seviyesinde ayrık dosya sistemi.
- **Katı Ret Kriterleri (Rejection Criteria):**
  - Worker UID'sinin defter, anahtar veya soket dizinlerinden herhangi birinin ebeveyninde yazma (`w`) iznine sahip olması.
  - Paylaşımlı ebeveyn dizinlerde (`/tmp`, `/dev/shm`) worker'a yazılabilir ortak alan bırakılması.
  - POSIX default ACL mirasının devrede kalması veya `SupplementaryGroups=` sızıntısı bulunması.
  - Mount namespace içinde `MS_SHARED` yayılımının engellenememesi.

### 2.2 Küme 2: SQLite WAL, `-shm` İzolasyonu ve Snapshot Tazeliği (A1-F-004 & A1-F-005)
- **Açık Alternatifler:**
  - *Alternatif 2A (Öncelikli Mimari Model - Salt-Okunur Unix Soket RPC):* Doğrulayıcı veritabanı dosyalarına doğrudan dokunmaz; `qit-ledger` sürecinin `/run/qit/verifier/verifier.sock` Unix soketi üzerinden sunduğu salt-okunur RPC arayüzünden sorgu çeker. Canlı `-shm` tahrifatı ve kilit çatışmaları mimari olarak imkânsız kılınır.
  - *Alternatif 2B (Şartlı Model - Sıkı Şartlandırılmış Atomik Snapshot):* Yalın `cp` ve çıplak `wal_checkpoint(TRUNCATE)` yasaklanır; `sqlite3_backup` API ve `BEGIN IMMEDIATE` transaction kilidi altında atomik kopya alınır; her snapshot `snapshot_manifest.json` (commit SHA, monotonic seq, timestamp) ile mühürlenir; canlı defter commit'i ilerlemişse fail-closed `SNAPSHOT_STALE_ERROR` (zero-lag kuralı) üretilir.
  - *Alternatif 2C (Client-Server Veritabanı):* SQLite yerine tam ACID istemci/sunucu mimarisine (ör. PostgreSQL) geçilmesi.
- **Katı Ret Kriterleri (Rejection Criteria):**
  - Doğrulayıcının veya worker'ın canlı defter dizinine (`/var/lib/qit/ledger`) doğrudan dosya sistemi erişimi bulunması.
  - Canlı veritabanı üzerinde `-shm` paylaşımlı bellek kilit çatışmalarına (`SQLITE_BUSY`) yol açabilecek doğrudan okuma yapılması.
  - Snapshot doğrulamasında commit hash doğrulaması yapılmaksızın bayat veri üzerinden geçerlilik kararı verilmesi toleransı.

### 2.3 Küme 3: Cgroup v2 Yaşam Döngüsü, Dinamik Bütçe ve Fork-Bomb / `cgroup.kill` İkilemi (A1-F-006 & A1-F-007)
- **Açık Alternatifler:**
  - *Alternatif 3A (Önerilen Mimari - NORM-02 Korunumu & Dinamik Bütçe):* `cgroup.kill` ve `killpg` KESİNLİKLE YASAKTIR (NORM-02). Worker için CP-SAT ve OpenBLAS profillerine dayalı dinamik `pids.max` manifesto bütçesi; aşımda `pids.events.max` baseline/delta ($\Delta M > 0$) tespiti; supervisor tarafından `pidfd_open` ve hedefli `pidfd_send_signal` (SIGTERM/SIGKILL); süreç sonlandırılamazsa fail-closed `BLOCKED_UNVERIFIED_CLEANUP` durumuna kilitlenme.
  - *Alternatif 3B (Ayrı Normatif Karar Değerlendirmesi - Son Çare İstisnası):* NORM-02 normatif revizyonu insan kararına sunularak; yalnızca hedefli pidfd'nin yetersiz kaldığı circuit breaker kilitlenmelerinde son çare (last resort) olarak kontrollü ve loglanan `cgroup.kill` istisnası tanımlanması.
  - *Alternatif 3C (Katı `pids.max = 1` Zorlaması):* Çok iş parçacıklı kütüphaneleri dışlayan tekil süreç kısıtlaması.
- **Katı Ret Kriterleri (Rejection Criteria):**
  - Çatallanan sürecin spawn sonrasında serbestçe çalışıp ardından `cgroup.procs`'a taşınması ("spawn sonrası taşıma" mimari zafiyettir; `clone3(CLONE_INTO_CGROUP)` veya `sync_pipe` handshake bariyeri zorunludur).
  - NORM-02 yürürlükteyken supervisor kodunda yetkisiz/kontrolsüz `cgroup.kill` veya `killpg` çağrılması.
  - Çok iş parçacıklı çözücülerin tekil `pids.max=1` kısıtıyla çökertilmesi veya bütçenin sınırsız bırakılması.
  - Temizliğin doğrulanamadığı durumlarda sistemin açık kalması (fail-closed `BLOCKED` yerine çalışmaya devam etmesi).

### 2.4 Küme 4: Pre-Admission Çökme, Asimetrik Temizlik Kanıtı ve Defter Commit Sıralaması (A1-F-009 & A1-F-010)
- **Açık Alternatifler:**
  - *Alternatif 4A (Önerilen Mimari - Sıralı Temizlik & Katı Fail-Closed):* Çift yönlü boşalma (`populated=0` VE `cgroup.procs` boş) teyit edilmeden `rmdir` yapılamaz; fiziksel silme (`ENOENT`) teyit edilmeden `TrustedCleanupProof` üretilemez; kanıt olmadan defterde terminal commit (`BEGIN IMMEDIATE`, `max_retries=0`) yapılamaz. Pre-admission ve post-cleanup çökme pencerelerinde sistem katı fail-closed `BLOCKED_*` durumuna kilitlenir; recovery güvenlik kilidi devrededir (`BLOCKED`); operatörsüz otomatik zaman aşımı/replay KESİNLİKLE YASAKTIR.
  - *Alternatif 4B (İki Aşamalı Dağıtık Protokol):* Distributed two-phase commit veya bağımsız watchdog servisi ile otomatik kurtarma.
- **Katı Ret Kriterleri (Rejection Criteria):**
  - Fiziksel cgroup dizini silinmeden (`rmdir` öncesinde) deftere temizlik commit'i yapılması.
  - Post-cleanup veya pre-admission çökme pencerelerinde otomatik proof replay veya yetkisiz kilit açma yapılması.
  - Tasarlanan `qit-admin unlock-crash` prosedürünün A1 seviyesinde yürürlükteymiş gibi uygulanması (A5 kapısı ve NORM-07 onayı olmaksızın işletilemez).

### 2.5 Küme 5: Rollback Tespiti, External Trust Anchor ve İkili Eksen Doğrulama Ayrımı (A1-F-012 & A1-F-013)
- **Açık Alternatifler:**
  - *Alternatif 5A (Önerilen Mimari - Dış Güven Çıpası & İkili Eksen Analizi):* Defter kendi rollback'ini içsel olarak tespit edemez; bu nedenle SQLite dışı bağımsız güvenilir bir dış çıpa (**External Trust Anchor** — TPM NVRAM, OS mühürlü durum dosyası veya harici audit log) zorunlu mimari önkoşul ve açık karar engelidir (`BLOCKER`). Geri yükleme münhasıran A5 kapısına tabidir; imzalı manifest zorunludur. A1 kapısı mimari bir tasarım kapısıdır; ampirik işletim sistemi test kanıtları (35 test) A2/A4 aşamalarına ertelenir (Koşullu Ertelenen Doğrulama); ampirik testler tamamlanmadan M3 genel durumu ve NORM-06 standardı KESİNLİKLE `BLOCKED` kalır.
  - *Alternatif 5B (Salt Veritabanı İçi Monotonluk):* Dış çıpa olmaksızın yalnızca SQLite tablosunda sayaç tutulması.
  - *Alternatif 5C (Döngüsel Kilitlenme Modeli):* Ampirik test kanıtı sunulmadan A1 mimari kapısının incelenmesinin dahi reddedilmesi.
- **Katı Ret Kriterleri (Rejection Criteria):**
  - Dış güven çıpası (External Trust Anchor) tanımlanmadan ve A5 kapısı yetkilendirilmeden yedekten geri yükleme prosedürünün güvenli ilan edilmesi.
  - 35 testin (`NS-01–25` ve `OB-01–10`) fiilen koşturulup PASS kanıtı toplanmadan NORM-06 standardının veya M3 güvenlik kilidinin açılması.
  - Yapay zekâ ajanları veya dahili mühendisler tarafından ampirik testlerin peşinen PASS sayılması.

---

## 3. Bağımsız Dış Güvenlik Denetçisi İnceleme Paketi

Bu bölüm, resmi bağımsız denetim kuruluşunun veya harici güvenlik uzmanının değerlendirmesini yapılandırmak, bağımsızlık beyanını almak ve kararını izlenebilir kılmak amacıyla hazırlanmıştır.

### 3.1 Değerlendirme Rubriği (Evaluation Rubric)
Bağımsız denetçinin aşağıdaki 4 ana eksende değerlendirme yapması ve her eksen için gerekçeli not düşmesi beklenir:
1. **Mimari Geçerlilik ve Savunma Derinliği:** Seçenek 1 (Ayrı UID + Bağımsız Servisler) mimarisi ve tanımlanan 5 katmanlı kontroller, yerel Linux ortamında yetki sınırlarının korunması için yeterli midir?
2. **Kritik Mitigasyonların Bütünlüğü:** F-001 (Ebeveyn dizin izolasyonu) ve F-006 (Cgroup yaşam döngüsü / pre-admission) mitigasyon planları hedef riskleri kabul edilebilir seviyeye indirmekte midir?
3. **Fail-Closed Davranış ve Kurtarma Disiplini:** Pre-admission ve post-cleanup çökme durumlarında sistemin katı `BLOCKED` kilitlenmesi, otomatik kurtarmanın yasaklanması ve A5 yetkilendirme şartı güvenlik felsefesiyle uyumlu mudur?
4. **Metodolojik Tutarlık (İkili Eksen):** A1 aşamasında mimari tasarım onayının verilip ampirik işletim sistemi testlerinin (35 test) A4 aşamasına ertelenmesi, nihai M3/NORM-06 kilitlerinin ise testler tamamlanana kadar BLOCKED tutulması kabul edilebilir bir mühendislik yaklaşımı mıdır?

### 3.2 Tehdit Modeli ve İnceleme Kapsamı
- **Denetim Kapsamındaki Varlıklar ve Sınırlar (In-Scope):**
  - Güvenilmeyen çözücü kodu yürüten `qit-worker` süreç sınırları.
  - `qit-auth` Ed25519 özel anahtar saklama ve Unix soket üzerinden imza protokolü.
  - `qit-ledger` SQLite WAL ve `-shm` dosyaları, transaction sınırları, snapshot tazelik manifesti.
  - `qit-supervisor` cgroup v2 delegasyon dilimi, dinamik bütçe, `sync_pipe`/`clone3` pre-admission, hedefli pidfd sinyalleme, `rmdir` fiziksel silme ve `TrustedCleanupProof`.
  - Dosya tanıtıcı disiplini (`close_range`, seccomp syscall filtresi, izole IPC namespace).
  - Instance nonce oturum bağlama ve dış güven çıpası (External Trust Anchor) gereksinimi.
- **Kapsam Dışı Sınırlar (Out-of-Scope):**
  - Linux çekirdeği Ring-0 sıfır-gün (zero-day) açıkları ve donanımsal yan kanal (Spectre/Meltdown) saldırıları.
  - Host işletim sisteminde doğrudan `root` parolasının veya sudo yetkisinin ele geçirilmesi.
  - Standart Python çalışma zamanı ve systemd ikililerinin kaynak kod düzeyinde tedarik zinciri tahrifatı.
  - Açılmamış ve işlenmemiş `DEC-0025` hassas yerel girdisi (`UNVERIFIED_LOCAL_INPUT`).
  - Kuantum hesaplama ve G-M3-4B araştırma kampanyası (`NOT_AUTHORIZED / NOT_RUN`).

### 3.3 Çıkar Çatışması ve Bağımsızlık Beyanı Şablonu (Doldurulabilir Boş Alan)

```markdown
================================================================================
          BAĞIMSIZ GÜVENLİK DENETÇİSİ ÇIKAR ÇATIŞMASI VE BAĞIMSIZLIK BEYANI
================================================================================

Denetçi Adı ve Soyadı      : __________________________________________________
Kurum / Şirket Unvanı      : __________________________________________________
Resmi Görev / Pozisyon     : __________________________________________________
İletişim / E-posta         : __________________________________________________
Denetim Tarihi             : __________________________________________________
İncelenen Git Commit SHA   : __________________________________________________

BEYAN METNİ:
QIT projesinin M3/WP7 A1 Güvenlik Mimarisi Karar Paketi'ni inceleyen bağımsız dış
güvenlik denetçisi olarak;
1. QIT yazılım kodunun veya güvenlik mimarisinin tasarımında, geliştirilmesinde veya
   uygulanmasında hiçbir rol almadığımı,
2. QIT proje ekibi, yöneticileri veya bağlı kuruluşları ile denetim bağımsızlığını
   veya tarafsızlığını zedeleyecek doğrudan ya da dolaylı herhangi bir finansal,
   kişisel veya kurumsal çıkar çatışmam bulunmadığını,
3. Değerlendirmemi tamamen bağımsız, tarafsız ve uluslararası bilgi güvenliği
   mühendisliği ilkelerine uygun olarak gerçekleştirdiğimi beyan ederim.

Denetçi İmzası             : __________________________________________________
Kriptografik PGP/SSH İmzası: __________________________________________________
================================================================================
```

### 3.4 Bulgu Bazlı Denetçi Değerlendirme ve Karar Formu (Doldurulabilir Boş Şablon)

Aşağıdaki form, bağımsız denetçinin her bulgu için bağımsız değerlendirmesini (`ADEQUATE` / `INADEQUATE` / `CONDITIONAL`) kaydetmesi için hazırlanmıştır:

| Bulgu ID | Denetçi Değerlendirmesi (`ADEQUATE` / `INADEQUATE` / `CONDITIONAL`) | Denetçi Teknik Görüşü ve Varsa Ek Mitigasyon Şartı | A2 Öncesi Zorunlu Aksiyon |
| :--- | :--- | :--- | :--- |
| **A1-F-001** (Filesystem & Parent-Dir) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-002** (Signing Oracle) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-003** (Key Revocation Delay) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-004** (SQLite WAL & -shm) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-005** (Snapshot Freshness) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-006** (Cgroup Lifecycle & Pre-Admission) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-007** (Fork-Bomb & cgroup.kill) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-008** (FD Leakage & SCM_RIGHTS) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-009** (Pre-Admission Crash & BLOCKED) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-010** (Asymmetric Cleanup & Commit) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-011** (Container boot_id & Nonce) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-012** (Rollback & Trust Anchor) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |
| **A1-F-013** (Empirical OS Evidence Deferral) | [ ] ADEQUATE &nbsp; [ ] INADEQUATE &nbsp; [ ] CONDITIONAL | ________________________________________________ | _________________________ |

### 3.5 Resmi İmzalı / Tarihli Rapor Kabul Kriterleri
Harici denetim raporunun QIT projesi tarafından geçerli bir denetim kanıtı olarak kabul edilebilmesi için aşağıdaki kriterleri eksiksiz karşılaması zorunludur:
1. **Kurumsal Antet ve Kimlik:** Rapor, denetimi yürüten bağımsız siber güvenlik kuruluşunun resmi antetli kağıdında veya doğrulanabilir PGP/SSH imzasıyla teslim edilmelidir.
2. **Kapsam Tamlığı:** Rapor, bu belgedeki 13 bulgunun (`A1-F-001` – `A1-F-013`) tamamını açıkça değerlendirmeli ve Bölüm 1'de listelenen hedef denetçi sorularını gerekçeli olarak yanıtlamalıdır.
3. **Net Tavsiye Kararı:** Rapor aşağıdaki üç tavsiye kararından kesin olarak birini içermelidir:
   - `RECOMMEND_APPROVAL`: A1 mimari tasarımı A2 sentetik ortam kurulumuna geçiş için uygundur.
   - `RECOMMEND_REWORK`: Belirtilen mimari alanlarda revizyon yapılmadan A2'ye geçilemez.
   - `RECOMMEND_REJECTION`: Seçenek 1 mimarisi temelden güvensizdir; alternatif mimari (MicroVM/Konteyner) gereklidir.
4. **Bağımsızlık Beyanı Eki:** Bölüm 3.3'teki Çıkar Çatışması ve Bağımsızlık Beyanı ıslak veya dijital olarak imzalanmış şekilde rapora eklenmelidir.
5. **İmza ve Tarih:** Rapor yetkili baş denetçi tarafından tarih atılarak imzalanmış olmalıdır.
6. **Yapay Zekâ Beyanı Yasağı:** Hiçbir yapay zekâ çıktısı veya dil modeli yanıtı bağımsız denetçi raporu yerine kabul edilemez.

---

## 4. A1 İnsan Karar Kaydı (Resmi Boş Şablon)

*Aşağıdaki karar kaydı, insan operatör tarafından doldurulmak üzere hazırlanmış **kesinlikle önceden işaretlenmemiş BOŞ şablondur**. İnsan operatör açık iradesini yansıtacak seçeneği işaretleyecek, şartları belirleyecek ve A2 için müstakil yetkilendirmeyi ayrı bir seçimle karara bağlayacaktır.*

```markdown
================================================================================
                    QIT M3/WP7 — A1 İNSAN KARAR KAYDI
================================================================================

1. KARAR OTORİTESİ VE REFERANS BİLGİLERİ:
   - İnsan Operatör Adı ve Soyadı : ___________________________________________
   - Operatör Unvanı / Rolü       : ___________________________________________
   - Karar Tarihi                 : ___________________________________________
   - Temel Alınan Git Commit SHA  : ___________________________________________
   - İncelenen Denetçi Rapor No   : ___________________________________________

2. A1 MİMARİ KARARI (Yalnızca bir seçeneği işaretleyiniz):
   [ ] A1 ACCEPTED (Kabul — A1 mimari paketi ve mitigasyon tasarımları onaylandı)
   [ ] A1 REWORK REQUIRED (Yeniden Çalışma — Belirtilen bulgularda revizyon istendi)
   [ ] A1 REJECTED (Ret — Seçenek 1 mimarisi reddedildi; alternatif mimari talep edildi)

3. A2 AŞAMASI (ATILABİLİR SENTETİK TEST ORTAMI) MÜSTAKİL YETKİLENDİRMESİ:
   (NOT: A1 kabul edilse dahi A2 için ayrı ve açık yetki verilmesi zorunludur!)
   [ ] A2 AUTHORIZED (Yetki Verildi — Yalnızca A2 sentetik ortamı için izin verildi;
                      A3, A4, A5 yetkisi YOKTUR; M3/NORM-06 BLOCKED kalır)
   [ ] A2 NOT_AUTHORIZED (Yetki Verilmedi — A2 çalışmaları başlatılamaz)

4. KABUL ŞARTLARI, ÖNKOŞULLAR VE YÖNERGELER (Varsa):
   Şart 1: ____________________________________________________________________
   Şart 2: ____________________________________________________________________
   Şart 3: ____________________________________________________________________

5. AYRINTILI GEREKÇE VE KRİTİK GÖRÜŞLER:
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________

6. RESMİ İMZA VE ONAY MÜHRÜ:
   İnsan Operatör İmzası : ___________________________   Tarih: _______________
================================================================================
```

---

## 5. Kanonik Durumla Uyuşmazlıklar ve Açık Karar Engelleri Kütüğü (Blockers)

Mevcut proje durumu ile A1 kararı arasındaki uyuşmazlıklar ve bağımsız karar gerektiren açık engeller aşağıda normatif olarak kütüğe işlenmiştir:

1. **BLOCKER-01: Bağımsız Dış Güvenlik Denetimi Henüz Gerçekleşmemiştir (`NOT_PERFORMED`):**
   - A1 mimari paketini resmi olarak incelemiş ve yazılı değerlendirme sunmuş yetkili bir harici güvenlik kuruluşu veya bağımsız denetçi henüz bulunmamaktadır. Hiçbir AI ajanı bu rolü üstlenemez.
2. **BLOCKER-02: İnsan Operatör Resmi Kararı Beklemededir (`PENDING`):**
   - A1 karar kapısı ve A2 müstakil yetkilendirmesi için insan operatör tarafından Bölüm 4'teki resmi karar kaydı henüz doldurulmamış ve onaylanmamıştır.
3. **BLOCKER-03: Ampirik OS Kanıtı Yokluğu ve M3 / NORM-06 Kilitlenmesi (`NOT_RUN` / `BLOCKED`):**
   - PR-A (`NS-01–25`) ve PR-B (`OB-01–10`) kapsamındaki 35 negatif ve işletim sistemi sınır testinin tamamı `NOT_RUN` statüsündedir. Bu testler A4 aşamasında fiilen çalıştırılıp PASS kanıtı sunulmadan `NORM-06` standardı kapatılamaz ve M3 güvenlik kilidi açılamaz (`BLOCKED`).
4. **BLOCKER-04: Dış Güven Çıpası (External Trust Anchor) Eksikliği (A1-F-012):**
   - SQLite defteri dışında bağımsız, güvenilir bir dış çıpa (TPM NVRAM, OS mühürlü durum dosyası vb.) kurulmadan yedekten geri yüklemede rollback tespiti yapılamaz. Dış güven çıpası tasarımı tamamlanmadan geri yükleme yetkilendirilemez.
5. **BLOCKER-05: Post-Cleanup Çökme ve Kurtarma Blokajı (A1-F-009 / A1-F-010):**
   - Fiziksel cgroup silindikten sonra defter commit öncesi çökme (post-cleanup crash) veya pre-admission çökme pencerelerinde sistem katı fail-closed `BLOCKED` durumunda kilitli kalır. Kurtarma prosedürleri (`qit-admin unlock-crash`) şu an izinli değildir; kurtarma güvenlik kilidi `BLOCKED` durumundadır. Bu kilit NORM-07 / DEC-0023 / DEC-0024 kapsamında insan operatör kararı olmadan açılamaz.
6. **BLOCKER-06: NORM-02 `cgroup.kill` Yasağı ve DoS Dayanıklılığı Normatif Çelişkisi (A1-F-007):**
   - NORM-02'nin mutlak `cgroup.kill` yasağı yürürlüktedir. Aşırı hızlı fork-bomb saldırılarında hedefli pidfd sonlandırmasının yetersiz kalması durumunda sistemin fail-closed kilitlenmesi tek korumadır. Kontrollü bir son çare istisnası tanımlanması ancak gelecekte müstakil bir normatif revizyon ve insan onayı ile mümkündür.
7. **BLOCKER-07: DEC-0025 ve Hassas Yerel Girdilerin Dokunulmazlığı (`UNVERIFIED_LOCAL_INPUT`):**
   - `DEC-0025` yerel girdisi ve gerçek yetkilendirme belgeleri `UNVERIFIED_LOCAL_INPUT` statüsündedir; dokunulmamış, açılmamış, hashlenmemiş veya kopyalanmamıştır.
