# WP7 A1 — Bağımsız Güvenlik Denetçisi Delta ve Karar Matrisi Eki (EXTERNAL AUDIT DELTA & DECISION MATRIX)

**Belge Kimliği:** `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`  
**Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Bağımsız Dış Güvenlik Denetimi ve İnsan Onayı Bekliyor)  
**Tarih:** 2026-11-09  
**İlgili GitHub Issue:** [Issue #119](https://github.com/itopall/QIT/issues/119) (`[M3/WP7][A1] İç ön denetim bulgularını bağımsız denetçi karar matrisine aktar`)  
**Kanonik Referanslar:** Merged PR #118 ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md)), PR #116 ([`WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md`](WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md)), PR #114 ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md)), PR #113 ([`WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`](WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md), [`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md)), PR #111 ([`WP7_A1_FINDINGS_REGISTER.md`](WP7_A1_FINDINGS_REGISTER.md), [`WP7_A1_ADVERSARIAL_REVIEW.md`](WP7_A1_ADVERSARIAL_REVIEW.md), [`WP7_A1_EXTERNAL_REVIEW_HANDOFF.md`](WP7_A1_EXTERNAL_REVIEW_HANDOFF.md)), PR #109 ([`WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md`](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md), [`WP7_A1_DECISION_RECORD_DRAFT.md`](WP7_A1_DECISION_RECORD_DRAFT.md), [`WP7_A1_TO_A5_CLOSURE_ROADMAP.md`](WP7_A1_TO_A5_CLOSURE_ROADMAP.md)); NORM-01–12; DEC-0023, DEC-0024, DEC-0025, DEC-0026; NS-01–25, OB-01–10.

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YETKİ KISITLARI VE DEĞİŞMEZ KİLİTLER BİLDİRİMİ:**
> 1. **Ek Karar Matrisi Niteliği:** Bu belge, Merged PR #118 kapsamındaki kapsamlı iç teknik ön denetim bulgularını (`REWORK-01` – `REWORK-05`, derinleştirilmiş karşı-örnekler ve trade-off analizleri), bağımsız harici güvenlik denetçisinin karar vermesini kolaylaştırmak üzere yapılandıran **ek bir karar ve kanıt matrisidir**. Merged PR #116 denetçi devir belgesinin yerine geçmez; onu tamamlayıcı teknik bir ek niteliğindedir.
> 2. **Sıfır Bağımsız Dış Denetim İddiası:** Bu belge veya kurum içi hiçbir yapay zekâ ajanının (ChatGPT, Codex, Claude, Antigravity) çalışması **bağımsız dış güvenlik denetimi DEĞİLDİR**. Belgeye kesinlikle "bağımsız dış denetim yapıldı" veya "A1 resmi olarak onaylandı" şeklinde bir ifade yazılamaz.
> 3. **Sabit Karar Kapısı Durumu:** A1 kapısı `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` statüsündedir; açık 13 güvenlik bulgusu (`A1-F-001` – `A1-F-013`) kapatılamaz (`CLOSED` yapılamaz).
> 4. **A2–A5 Müstakil Yetkilendirme Yasağı:** A2 (Sentetik test ortamı kurulumu), A3 (Harness ve enjeksiyon araçları), A4 (Sentetik test yürütümü) ve A5 (Üretim kurtarma) aşamaları **KESİNLİKLE YETKİLENDİRİLMEMİŞTİR** (`NOT_AUTHORIZED`). A1 mimari kabulü verilse dahi, A2 aşaması için ayrı ve açık insan yetkilendirmesi zorunludur.
> 5. **M3 ve NORM-06 Sabit Kilidi:** `M3` genel araştırma hattı ve `NORM-06` standardı katı biçimde **`BLOCKED`** durumundadır.
> 6. **Ampirik OS Testleri (35 Test):** PR-A (`NS-01–25`, 25 negatif güvenlik testi) ve PR-B (`OB-01–10`, 10 işletim sistemi sınır testi) kapsamındaki **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler yetkisiz çalıştırılamaz; peşinen `PASS` kabul edilemez.
> 7. **Sistem Kurtarma (Recovery) Blokajı:** Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde **`BLOCKED`** durumundadır; `qit-admin unlock-crash` prosedürü şu an izinli bir operasyonel mekanizma DEĞİLDİR.
> 8. **Hassas Yerel Girdi Dokunulmazlığı:** `DEC-0025` yerel girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 9. **Sıfır Kod/Sistem Müdahalesi:** İşletim sistemi, çekirdek parametresi, systemd, cgroup, UID/GID, POSIX ACL, mount, test koşusu, sudo/root, veri tabanı şema geçişi müdahalesi kesinlikle yapılmamıştır. Korunan `/home/vest/QIT` ana ağacına dokunulmamış; çalışma izole worktree üzerinde yürütülmüştür.

---

## 1. Amaç ve Yönetici Özeti

Bu belgenin tek amacı; Merged PR #118'deki [`docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) raporunda ulaşılan teknik derinleşmeyi, karşı-örnekleri ve 5 yeni revizyon konusunu (`REWORK-01` – `REWORK-05`), **bağımsız harici güvenlik denetçisinin değerlendirmesine ve insan operatörün kararına hazır yapılandırılmış bir soru/kanıt/karar çerçevesine** aktarmaktır.

Mevcut PR #116 handoff belgesini kopyalamak veya yeniden yazmak yerine, bu ek metin:
1. 13 güvenlik bulgusunun her birinde kanonik iddia ile iç ön denetim deltasını karşılaştırır;
2. `REWORK-01` – `REWORK-05` tespitlerinin F-ID bağlantılarını ve normatif statülerini (`CONTRADICTION_IDENTIFIED / REWORK_REQUIRED` vs. `ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE`) netleştirir;
3. F-005 (zero-lag vs. vaka bazlı commit), F-006/007 (süreç başlatma/dondurma bariyerleri) ve F-012 (dış güven çıpası ve rollback sınırları) için alternatif seçenekleri **trade-off (ödünleşim)** tablosunda karşılaştırır;
4. Dış denetçinin bulgu bazında doldurabileceği kısa ve net bir karar matrisi sunar.

---

## 2. 13 Güvenlik Bulgusu (A1-F-001 – A1-F-013) Karşılaştırmalı Delta, Tehdit, Seçenek ve Kanıt Matrisi

Aşağıdaki matris; kanonik belgelerdeki kararlar ile PR #118 iç teknik ön denetimindeki bulgular arasındaki farkı (delta), işletim sistemi mekaniği düzeyindeki tehdit ve karşı-örnekleri, karar dayatmayan alternatif seçenekleri, bağımsız denetçiden beklenen hükmü, A2/A4'e ertelenen ampirik kanıtları ve kalan riskleri eksiksiz belgeler.

| Bulgu ID & Kapsam | Kanonik Karar / İddia (PR #114 / PR #116) | İç Ön Denetim Delta (PR #118) | Tehdit ve Karşı-Örnek (OS / Çekirdek Gerçeği) | Önerilen Seçenekler (Karar Değil, Aday Tasarım) | Gerekli Dış Denetçi Hükmü | A2/A4 Ertelenen Ampirik Kanıt | Kalan Risk (Residual Risk) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A1-F-001**<br>Ebeveyn Dizin ve Paylaşımlı Mount Manipülasyonu<br>*(C-01, NORM-06)* | Kökten itibaren `root:root 0755` ebeveyn zinciri, `0700` alt dizinler ve systemd `InaccessiblePaths=/run/qit /var/lib/qit` worker manipülasyonunu engeller. | Linux POSIX `rename()` kuralı: Dosyaya yazma gerekmez; ancak **hem kaynak hem hedef ebeveyn dizininde** `w+x` izinleri zorunludur. `InaccessiblePaths` soyut soketleri filtreleyemez (REWORK-04). | Worker, defter ebeveynine (`/var/lib/qit/ledger/`) yazamazsa `rename/unlink` yapamaz (`EACCES`). Ancak ebeveyn zincirinde gevşek bir dizin kalırsa atomik değiştirme mümkündür. Soyut soketler dosya sisteminde bulunmaz. | **Seçenek A:** Host DAC (`0755`/`0700`) + systemd `ProtectSystem=strict` + `InaccessiblePaths` + `PrivateNetwork=yes`.<br>**Seçenek B:** Ephemeral chroot / `pivot_root`.<br>**Seçenek C:** MicroVM (Firecracker/gVisor). | Host ebeveyn zinciri ve systemd izolasyonu, konteyner/microVM katmanı olmaksızın dosya sistemi tahrifatını engellemekte yeterli midir? | `OB-01` (UID izolasyonu), `OB-02` (Ebeveyn dizin rename/unlink engeli), `OB-09` (Ad alanı kaçışı). | Ana makinede root tarafından hatalı izin gevşetilmesi (`chmod -R 777`); çekirdek mount ad alanı sıfır-gün açıkları. |
| **A1-F-002**<br>Yerel Soket Üzerinden Kör İmza Orakılı<br>*(C-02, NORM-01, NORM-06)* | `qit-auth` Unix soketinde `SO_PEERCRED` ile çağıranın UID denetimi imza yetkisinin kötüye kullanımını önler. | `SO_PEERCRED` yalnızca arayanın UID'sini doğrular; iletilen yükün meşru operatör talebi mi yoksa sahte hash mi olduğunu denetleyemez. | Worker veya ele geçirilmiş supervisor, özel anahtarı çalmadan sokete geçerli formatta sahte istekler göndererek sistemi kör imza orakılına çevirebilir. | **Seçenek A:** Defterde `PENDING` kaydı bulunmayan hiçbir hash'e imza vermeme (çapraz defter teyidi) + tek kullanımlık `signing_nonce`.<br>**Seçenek B:** Operatör oturum anahtarı ile çift imza / mTLS.<br>**Seçenek C:** Donanımsal HSM/TPM. | Operatör oturum manifestosu veya HSM olmaksızın yerel soket üzerinden kör imza orakılı riski kabul edilebilir seviyeye indirilebilir mi? | `OB-04` (Soket izinleri), `OB-06` (Anahtar bellek koruması — `mlock`, `MADV_DONTDUMP`). | Supervisor belleğinin ele geçirilip meşru formatta sahte imzalatma talepleri üretilmesi. |
| **A1-F-003**<br>Anahtar İptal Dağıtım Gecikmesi ve Bayat İmzalar<br>*(C-02, NORM-10)* | Anahtar iptal kaydının defterde tutulması bayat imzaların kabul edilmesini engeller. | Bellek içi statik anahtar önbelleği bulunması durumunda, iptal deftere işlense dahi bayat anahtarla imzalanmış işlemler geçerli sayılabilir. | Doğrulayıcı veya supervisor defteri canlı sorgulamak yerine yerel bellek önbelleğine güvenirse iptal penceresinde yetkisiz işlem yürütülür. | **Seçenek A:** Bellek içi önbelleğin mutlak yasaklanması; her doğrulamada `key_registry` canlı sorgusu.<br>**Seçenek B:** İptal yayınlandığında çalışan tüm worker'ların anında zorla sonlandırılması (kill-on-revocation). | İptal anında çalışan tüm aktif worker süreçlerinin derhal zorla sonlandırılması kuralı normatif bir zorunluluk yapılmalı mıdır? | `NS-08` (Geçersiz anahtar ile çağrı), `NS-10` (İptal edilmiş anahtarla işlem denemesi). | Deftere erişilemeyen arıza anlarında iptal sorgulanamaması sebebiyle sistemin durması (liveness kaybı). |
| **A1-F-004**<br>SQLite WAL `-shm` Bellek Tahrifatı ve Kilit Çatışması<br>*(C-03, NORM-06, NORM-09)* | Verifier'ın canlı veritabanını doğrudan okumak yerine izole Unix soket RPC servisi üzerinden sorgulaması paylaşımlı bellek tahrifatını engeller. | Verifier dosya erişimi RPC ile kesilse de, SQLite WAL iç okuyucu/yazıcı yarışları sürer; yazma anında RPC okumaları bekler ve kilit dosya düzeyinden süreç düzeyine taşınır. | Çoklu okuyucu veya uzun süren doğrulamalar `BEGIN IMMEDIATE` yazma işlemlerinde `SQLITE_BUSY` krizlerine ve RPC kuyruk taşmalarına yol açabilir. | **Seçenek A:** Verifier için strictly `0700` dosya yasağı + izole Unix soket RPC servisi + kuyruk backpressure.<br>**Seçenek B:** Doğrulama için canlı defter yerine münhasıran `sqlite3_backup` snapshot dosyası kullanılması. | Canlı SQLite defterinde `-shm` tahrifatını önlemek için izole Unix soket RPC servisi tek zorunlu mimari model yapılmalı mıdır? | `OB-03` (Defter dosya erişim engeli), `NS-21` (`-shm` tahrifatı), `NS-22` (Kilit çatışması). | Yoğun doğrulama trafiği altında RPC servisinde kuyruk birikmesi ve vaka kabul gecikmesi. |
| **A1-F-005**<br>Snapshot Tazeliği ve Tutarlılık Gecikmesi<br>*(C-03, NORM-08, NORM-11)* | Snapshot manifest hash'i ile canlı defter hash'i doğrulanır; doğrulama anına kadar canlı defter commit değişimi toleransı sıfırdır (`zero-lag invariant`). | **Açık Çelişki (REWORK-03):** Eşzamanlı vaka akışında doğrulama sürerken başka bir vaka commit edilirse canlı hash değişir; snapshot haksız yere `SNAPSHOT_STALE_ERROR` alarak açlığa (starvation) düşer. | Sıfır gecikme kuralı canlı sistemde işletilemez DoS üretir. Snapshot $T_1$'de alınır, doğrulama $T_2$'de biter; aradaki commit'ler doğrulanan vakayı geçersiz kılmaz. | **Seçenek A:** "Canlı defter tepe hash'i" kuralının kaldırılması; snapshot'ın vakanın tamamlandığı andaki "vaka mühürlü commit SHA'sı" ile doğrulanması.<br>**Seçenek B:** Snapshot anında defterin tüm yazıcılara geçici kilitlenmesi (liveness kaybı). | Canlı eşzamanlı commit trafiği altında snapshot doğrulamasının açlığa düşmesini engellemek için vaka bazlı hash mühürleme modeli yeterli midir? | `NS-18` (Snapshot tutarlılığı), `NS-20` (Checkpoint yarışı). | Snapshot üretimi için disk I/O ek yükü ve vaka bazlı hash zincirleme karmaşıklığı. |
| **A1-F-006**<br>Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)<br>*(C-04, NORM-02, NORM-03)* | `clone3(CLONE_INTO_CGROUP)` veya `sync_pipe` bariyeri ve `PR_SET_CHILD_SUBREAPER` torunların kaçmasını ve zombi kalmasını engeller. | Python `preexec_fn` çok iş parçacıklı süreçlerde allocator mutex deadlock riski taşır. `PR_SET_CHILD_SUBREAPER` torunları supervisor'a devreder ama supervisor `waitpid` gecikirse zombi cgroup'u kilitler. | Torun süreçler ana worker öldüğünde supervisor'a devredilir; ancak supervisor `waitpid(-1)` döngüsünü tamamlamadan `cgroup.events` `populated == 0` teyidi veremez; `rmdir` `EBUSY` alır. | **Seçenek A:** Pre-exec `sync_pipe` + minimal async-signal-safe fork yolu + çift yönlü boşalma doğrulaması.<br>**Seçenek B:** Doğrudan izole PID namespace (`CLONE_NEWPID`).<br>**Seçenek C:** Harici minimal statik C launcher (`qit-launcher`). | Reparenting ve zombi barınmasını engellemek için `PR_SET_CHILD_SUBREAPER` yerine doğrudan izole PID namespace (`CLONE_NEWPID`) kullanımı zorunlu tutulmalı mıdır? | `OB-07` (Cgroup delegasyon kaçışı), `NS-06` (Zombi temizliği), `NS-07` (Kaçak süreç tespiti). | Çekirdek cgroup senkronizasyon gecikmeleri; `TASK_UNINTERRUPTIBLE` (D-state) uykusuna giren süreçler. |
| **A1-F-007**<br>Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb DoS<br>*(C-04, NORM-02)* | Dinamik `pids.max` kotası ve `pids.events.max` baseline/delta tespiti, NORM-02 altındaki `cgroup.kill` yasağına rağmen DoS'u bertaraf eder. | Dinamik `pids.max` süreç sayısını sınırlar ama döngü hızını sınırlandırmaz. Hızlı fork/exit churn anında supervisor `pidfd_open` yaparken `ESRCH` alır; temizlik zaman aşımına uğrar ve sistem `BLOCKED` olur. | Worker hızla alt süreç açıp kapatarak denetçiyi TOCTOU yarışına sokar; NORM-02 mutlak `cgroup.kill`'i yasakladığı için atomik temizlik yapılamaz. | **Seçenek A (Aday Mitigasyon):** Hedefli sonlandırma öncesinde cgroup dondurucusu (`cgroup.freeze = 1`) uygulanması; `cgroup.events frozen 1` teyidinden sonra hedefli sinyal verilmesi.<br>**Seçenek B:** Yaprak cgroup için kontrollü `cgroup.kill` istisnası tanımlanması. | NORM-02'nin `cgroup.kill` yasağı altında süreçleri dondurmak (`cgroup.freeze`) kabul edilebilir bir aday mitigasyon mudur, yoksa yaprak cgroup için kontrollü `cgroup.kill` istisnası normatif olarak tanımlanmalı mıdır? | `NS-05` (Fork-bomb dayanıklılığı), `OB-10` (Pidfd TOCTOU hedefli sonlandırma). | Dondurulan görevlerin sinyal alıp çözülme gecikmeleri; agresif döngülerin temizliği uzatması (artık DoS). |
| **A1-F-008**<br>FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı<br>*(C-05, NORM-06)* | `close_range` ve seccomp cBPF ile `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması FD sızıntısını ve kaçakçılığını engeller. | Seccomp cBPF işaretçileri çözemez (`msg_control` denetleyemez). Toptan `sendmsg/recvmsg` yasağının OR-Tools CP-SAT, OpenBLAS ve Python çalışma zamanı ile uyumluluğu test edilmemiştir (`NEEDS_EVIDENCE`). | Supervisor'dan miras kalan ayrıcalıklı bir FD, worker tarafından Unix soket üzerinden başka bir sürece aktarılabilir; seccomp toptan yasaklarsa solver çalışmayabilir. | **Seçenek A:** Doğum anında `close_range(3, ~0, 0)` + `CLONE_NEWIPC` / `CLONE_NEWNET` + seccomp toptan yasak (çözücü uyumluluğu ampirik doğrulanmak şartıyla).<br>**Seçenek B:** eBPF LSM düzeyinde `socket_sendmsg` kontrol mesajı denetimi. | Seccomp ile `sendmsg`/`recvmsg` sistem çağrılarının toptan yasaklanması CP-SAT ve OpenBLAS ile tam uyumlu mudur, yoksa eBPF LSM düzeyinde kontrol mesajı denetimi mi gereklidir? | `OB-05` (Açık FD dökümü), `NS-03` (FD sızıntı testi). | Çözücü kütüphanelerinin (OR-Tools, NumPy, OpenBLAS) içsel soket çağrıları yapması durumunda çözücünün çökmesi. |
| **A1-F-009**<br>Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi<br>*(C-06, NORM-04, NORM-11)* | Pre-admission aşamasındaki çökmede sistem `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenir; kurtarma `qit-admin unlock-crash` ile yapılabilir. | **Kanonik Çelişki:** `qit-admin unlock-crash` prosedürü şu an **yetkili veya izinli değildir** (`RECOVERY_BLOCKED`). Kurtarma yetkisi olmaksızın kurtarma aracı tasarlamak çelişkidir. | Başlatma niyeti deftere yazıldıktan sonra worker cgroup'a girmeden çökerse, sistem fail-closed süresiz kilitlenir ve yeni vaka kabul edemez (operasyonel DoS). | **Seçenek A:** Pre-exec `sync_pipe` ile pencerenin mikrosaniyelere indirilmesi; çökmede durumun katı `BLOCKED` kalması; kurtarmanın münhasıran **A5 Kapısı** ve insan kararına bırakılması.<br>**Seçenek B:** Supervisor tarafından imzalı otomatik rollback (güvenlik zafiyeti riski). | Pre-admission çökme durumlarında sistemin fail-closed `BLOCKED` kilitlenmesi, operasyonel süreklilik kaybına rağmen en yüksek güvenlik için tek kabul edilebilir model midir? | `NS-13`, `NS-14`, `NS-15` (Başlatma öncesi çökme enjeksiyonu testleri). | İnsan müdahalesi gerçekleşene kadar sistemin yeni vaka kabul edememesi (operasyonel kesinti). |
| **A1-F-010**<br>Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi<br>*(C-07, NORM-07, NORM-12)* | Çift yönlü boşalma teyidi $\to$ `rmdir` fiziksel silme $\to$ `TrustedCleanupProof` $\to$ defter commit sıralaması temizliği garanti eder. | Cgroup fiziksel olarak silindikten sonra ve defter commit'inden önce çökme olursa, defterde vaka `RUNNING` kalır; cgroup artık bulunmadığından otomatik tekrar denenemez. | Defter durumu ile fiziksel çekirdek cgroup durumu uyumsuzlaşır; sistem fail-closed `BLOCKED_UNCOMMITTED_CLEANUP` kilitlenmesine düşer. | **Seçenek A:** Sıralı protokolün korunması; post-cleanup crash durumunda otomatik kurtarmanın KESİNLİKLE YASAKLANMASI; NORM-07 ve DEC-0023 insan onay kapısının açık tutulması.<br>**Seçenek B:** Cgroup silinmeden önce niyet kaydı yazılması (two-phase cleanup). | Fiziksel cgroup silinmesi sonrasında ancak defter commit öncesinde çöken sistemin otomatik replay yerine katı `BLOCKED` kilitlenmeyle insan onayına bırakılması zorunlu mudur? | `NS-04` (Temizlik kesinti testi), `NS-17` (Yarım kalan işlem), `NS-24` (Sahte temizlik kanıtı enjeksiyonu). | Post-cleanup çökme penceresinde sistemin kilitli kalması ve insan müdahalesi gerektirmesi. |
| **A1-F-011**<br>Konteynerize Ortamda Sabit `boot_id` ve PID Yeniden Kullanımı<br>*(C-08, NORM-04, NORM-05)* | `/run/qit/instance_nonce` dosyasında üretilen 256-bit UUID ile `boot_id` doğrulaması konteyner yeniden başlatmalarında PID çakışmasını engeller. | Eğer `/run/qit` dizini ana makinede kalıcı bir depolamaya bind-mount edilmişse veya yeniden başlatmada temizlenmezse `instance_nonce` silinmez; oturum bayat kalır. | Konteyner yeniden başlatıldığında host `boot_id` değişmez; PID sayacı başa sararsa eski bir `pidfd` veya yetki yeni sürece yetkisiz uygulanabilir. | **Seçenek A:** `/run/qit` yolunun strictly `tmpfs` olduğunun ve swap'e yazılmadığının açılışta teyidi; `boot_id` + `instance_nonce` çift katmanlı bağlama.<br>**Seçenek B:** Çekirdek `pidfd` ve `kcmp` sistem çağrılarıyla süreç yaşam döngüsünün atomik izlenmesi. | Geçici dosya sistemindeki instance nonce mekanizması, sanallaştırılmış ortamlarda yeniden başlatma tespitinde mutlak güvence sağlar mı? | `OB-08` (Restart ve PID reuse simülasyonu), `OB-10` (Pidfd yaşam döngüsü). | Host yapılandırma hataları nedeniyle `/run` alanının kalıcı diske bağlanması veya swap'e sızması. |
| **A1-F-012**<br>Yedekten Geri Yüklemede Monotonluk Kaybı ve Defter Geri Sarma<br>*(C-08, NORM-10)* | Defterde monoton sayaç tutulması ve harici güven çıpası (External Trust Anchor) gereksinimi rollback saldırılarını engeller. | **Açık Çelişki (REWORK-05):** "İşletim sistemi seviyesinde mühür dosyası" yerel disktedir; VM snapshot veya disk yedeği geri yüklendiğinde mühür de geri sarılır ve rollback tespit edilemez. | Saldırgan yetkisiz işlem yaptıktan sonra veritabanını eski bir yedekten geri yükleyerek harcanmış kotaları veya denetim izlerini siler (rollback attack). | **Seçenek A:** Dış güven çıpasının 5 şartı (Güven Kökü, Monotonluk, Erişilebilirlik, Tasdik, Yedekleme Tecridi) doğrultusunda TPM 2.0 NVRAM monoton sayaç (`TPMA_NV_COUNTER`) kullanımı.<br>**Seçenek B:** Bağımsız uzak WORM audit log / append-only servis.<br>**Seçenek C:** Geri yüklemenin münhasıran **A5 Kapısı** ve operatörce imzalı `restore_manifest.signed` ile yapılması. | TPM/NVRAM veya harici bağımsız imza sunucusu tabanlı bir dış güven çıpası olmadan salt yerel disk mühürleri geri yükleme bütünlüğünü garanti etmekte yeterli midir? | `NS-23` (Yedek geri yükleme ve rollback tespiti). | Dış güven çıpasının veya operatör imza anahtarının fiziksel/ağ erişim kaybı; donanım arızası. |
| **A1-F-013**<br>Ampirik İşletim Sistemi Sınırı ve Yetenek Kanıtı Yokluğu<br>*(C-01–08, NORM-06)* | İkili eksen yaklaşımı (Mimari Tasarım Önkoşulları vs. Ampirik OS Kanıtları) A1 değerlendirmesini döngüsel kilitlenmeden kurtarır. | A1 aşamasında 35 testin tamamı `NOT_RUN` durumundadır. Eğer A1'de test kanıtı zorunlu tutulursa A2'ye geçilemez; A2 olmadan test ortamı kurulamaz (kilitlenme). | Tasarımın kağıt üzerinde kusursuz görünmesine rağmen fiili Linux çekirdeğinde beklenmeyen davranış sergilemesi ve test edilmemiş sistemin güvenli varsayılması. | **İkili Eksen Modeli (Tavizsiz Uygulama):**<br>- *Eksen 1 (A1 Kapısı):* Mimari tasarım, tehdit modelleri ve mitigasyonlar onaylanır (`Koşullu Ertelenen Doğrulama`).<br>- *Eksen 2 (Nihai M3 & NORM-06 Kapısı):* Ampirik 35 test koşturulup PASS kanıtı toplanmadan NORM-06 ve M3 KESİNLİKLE `BLOCKED` kalır. | A1 aşamasında mimari tasarım onayının verilip ampirik işletim sistemi testlerinin (35 test) A4 aşamasına ertelenmesi, nihai M3/NORM-06 kilitlerinin ise testler tamamlanana kadar BLOCKED tutulması kabul edilebilir bir güvenlik mühendisliği pratiği midir? | PR-A (`NS-01–25`) ve PR-B (`OB-01–10`) kapsamındaki 35/35 tam PASS koşu logları [Şu an: 35/35 `NOT_RUN`]. | Çekirdek alt sürümlerinde öngörülemeyen davranış farklılıkları; sanallaştırma katmanı kaynaklı sapmalar. |

---

## 3. REWORK-01 – REWORK-05 Bulgularının F-ID Bağlantısı ve Açık Normatif Sınıflandırması

Merged PR #118 iç teknik ön denetiminde tespit edilen 5 revizyon konusunun (`REWORK-01` – `REWORK-05`), ilgili bulgu kimlikleri (`F-ID`), kanonik belgelerle ilişkileri ve normatif sınıflandırmaları aşağıda kesinleştirilmiştir:

```mermaid
flowchart TD
    subgraph REWORK_SINIFLANDIRMASI["REWORK-01..05 Normatif Sınıflandırması"]
        direction TB
        R01["REWORK-01: Cgroup Sinyalleme ve cgroup.freeze Adayı<br>(F-006, F-007)"] --> S01["CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE<br>(NORM-02'yi peşinen değiştirmez; Aday Mitigasyon)"]
        R02["REWORK-02: sync_pipe Bariyeri, Fork-Safety ve Launcher<br>(F-006)"] --> S02["CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE<br>(Python preexec_fn riski var; launcher seçeneği açık)"]
        R03["REWORK-03: F-005 Zero-Lag Kuralı ve Starvation<br>(F-005)"] --> S03["CONTRADICTION_IDENTIFIED / REWORK_REQUIRED<br>(Kanonik zero-lag kuralı eşzamanlı akışta işletilemez)"]
        R04["REWORK-04: Soyut Unix Soketleri ve Ağ İzolasyonu<br>(F-001, F-008)"] --> S04["ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE<br>(Kanonik tasarımda PrivateNetwork=yes ve CLONE_NEWNET mevcut)"]
        R05["REWORK-05: F-012 Dış Güven Çıpası Rollback Sınırları<br>(F-012)"] --> S05["CONTRADICTION_IDENTIFIED / REWORK_REQUIRED<br>(Yerel mühür dosyası VM snapshot rollback'ini önleyemez)"]
    end
```

### Detaylı REWORK Dağılımı ve Normatif Hüküm Tablosu:

| REWORK Kodu | İlgili F-ID & Başlık | Kanonik Belge & Kesin Referans | Kanonik İddia | Çekirdek Gerçeği & İç Ön Denetim Bulgusu | Normatif Sınıflandırma | Dış Denetçi İçin Eylem |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **REWORK-01** | **A1-F-006**<br>**A1-F-007**<br>Cgroup Sinyalleme Çıkmazı ve `cgroup.freeze` Adayı | `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` §4.1 (Satır 180–211); `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-007 (Satır 183–204). | Denetçi `cgroup.procs` içindeki PID'leri okuyup `pidfd_send_signal` ile tek tek sonlandırır; NORM-02 `cgroup.kill`'i mutlak yasaklar. | Hızlı fork-bomb döngüsünde süreçler sürekli ölüp yeniden doğarak TOCTOU yarışına yol açar; `cgroup.freeze = 1` dondurma mekanizması yarışları durdurmak için güçlü bir adaydır ancak NORM-02'yi otomatik değiştiren bir norm değil, ampirik doğrulama gerektiren bir **ADAY MİTİGASYON (CANDIDATE)** olarak incelenmelidir. | **`CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE`**<br>*(Kanonik NORM-02 ile çekirdek fork-bomb dinamikleri arasında gerilim)* | Dış denetçi, `cgroup.freeze` mekanizmasını hedefli pidfd sonlandırmasını koruyan bir ön-adım (pre-signaling barrier) olarak değerlendirmelidir. |
| **REWORK-02** | **A1-F-006**<br>`sync_pipe` Pre-exec Bariyeri, Fork-Safety ve Launcher Seçenekleri | `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` §2.2.1 (Satır 124); `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-006 (Satır 165). | Child fork edildikten sonra `read()` bekler; cgroup teyidi gelene kadar `execve` çağıramaz. | Fork sonrası child bellek alanı ebeveynin COW kopyasıdır; sıfırdan Python başlatılmaz. Ancak çok iş parçacıklı Python süreçlerinde `preexec_fn` kullanımı async-signal-safety ihlalleri ve bellek ayırıcı kilitlenmeleri (allocator mutex deadlocks) riski taşır. Bu durum tek başına statik C/Rust launcher zorunluluğunu kanıtlamaz; minimal async-signal-safe fork yolu bir aday seçenektir. | **`CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE`**<br>*(Standart Python fork mekanizması ile multithread güvenlik gereksinimi çelişkisi)* | Dış denetçi, launcher mimarisi seçeneklerini (C shim, tek iş parçacıklı helper veya kısıtlı fork) trade-off tablosuna göre tartmalıdır. |
| **REWORK-03** | **A1-F-005**<br>Sıfır Gecikme (Zero-Lag) Kuralının Doğrulama Açlığına (Starvation) Yol Açması | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-005 (Satır 141–142); `WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §1 Tablo F-005 (Satır 35). | Doğrulama anına kadar canlı defterde commit değişimi toleransı sıfırdır (`zero-lag invariant`); tek bir commit dahi girerse doğrulama `SNAPSHOT_STALE_ERROR` ile çöker. | Eşzamanlı vaka akışında snapshot doğrulama süresi boyunca başka vakaların deftere commit girmesi doğaldır. Sıfır gecikme kuralı, geçerli vakaların sürekli bayat sayılmasına ve açlığa (starvation / operasyonel kilitlenme) yol açar. | **`CONTRADICTION_IDENTIFIED / REWORK_REQUIRED`**<br>*(Kanonik zero-lag kuralı operasyonel olarak geçersizdir ve revizyon gerektirir)* | Dış denetçi, doğrulamanın "canlı defter tepe commit'i" yerine "vaka bazlı mühürlü commit SHA'sı" ile sınırlandırılması kuralını onaylamalı veya alternatif önermelidir. |
| **REWORK-04** | **A1-F-001**<br>**A1-F-008**<br>Soyut Unix Soketleri (Abstract Sockets) ve Ağ Ad Alanı İzolasyonu | `WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` §3.3 (Satır 182–187); `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-001 / F-008. | `InaccessiblePaths=/run/qit ... PrivateNetwork=yes ... RestrictAddressFamilies=AF_UNIX`. | Soyut Unix soketleri (`abstract sockets`, `\0`) dosya sisteminde bulunmadığından `InaccessiblePaths` bunları engelleyemez. **ANCAK**, mevcut kanonik mitigasyon planı zaten `PrivateNetwork=yes` ve `CLONE_NEWNET` direktiflerini içermektedir. Soyut soketler ağ ad alanına bağlı olduğundan bu tehdit kağıt üzerinde zaten karşılanmıştır. Gerçek eksiklik ampirik kanıt yokluğudur (`OB-04`, `NS-25` `NOT_RUN`). | **`ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE`**<br>*(Yeni bir çelişki DEĞİLDİR; tasarımda mevcuttur, ampirik test kanıtı beklenmektedir)* | Dış denetçi, soyut soket yalıtımının kağıt üzerinde çözüldüğünü kabul etmeli; A4 ampirik test kapsamına (`NS-25`) soyut soket bağlama testinin eklenmesini şart koşmalıdır. |
| **REWORK-05** | **A1-F-012**<br>Dış Güven Çıpası Rollback Sınırları ve Mimari Şartlar | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-012 (Satır 304–307); `WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §1 Tablo F-012 (Satır 42). | Bağımsız dış çıpa (ör. işletim sistemi seviyesinde mühürlü durum dosyası, TPM NVRAM monoton sayaç veya harici audit log) rollback saldırılarını önler. | "İşletim sistemi seviyesinde yerel mühür dosyası" yerel disktedir; sanallaştırılmış ortamlarda VM snapshot veya blok disk geri yüklemesinde defterle birlikte geri sarılır ve rollback tespit edilemez. TPM NVRAM monotonluğu için özel `TPMA_NV_COUNTER` tahsisi şarttır; RFC 3161 zaman damgası ise eski duruma geri dönülmesini tek başına engelleyemez. | **`CONTRADICTION_IDENTIFIED / REWORK_REQUIRED`**<br>*(Yerel mühür dosyası seçeneği mimari bir çelişkidir; 5 tasarım şartı gerektirir)* | Dış denetçi, yerel mühür dosyasını rollback çıpası olmaktan çıkarmalı; TPM 2.0 NVRAM veya harici WORM audit log mimarisini zorunlu kılmalıdır. |

---

## 4. Kritik Mimari Seçeneklerin Ödünleşim (Trade-off) Matrisi

*(NOT: Aşağıdaki karşılaştırmalar bağımsız denetçinin ve insan operatörün değerlendirmesine sunulmuş aday seçeneklerdir; hiçbir seçenek yeni bir norm olarak dayatılmamıştır).*

### 4.1 F-005: Canlı Defter Tutarlılığı — Zero-Lag İnvaryantı vs. Vaka Bazlı Mühürlü Commit SHA Modeli

| Kriter & Özellik | Seçenek 5A: Canlı Defter Zero-Lag İnvaryantı (Kanonik Tasarım) | Seçenek 5B: Vaka Bazlı Mühürlü Commit SHA Modeli (Ön Denetim Adayı) | Seçenek 5C: Snapshot Sırasında Canlı Deftere Global Yazma Kilidi |
| :--- | :--- | :--- | :--- |
| **Bütünlük (Integrity)** | Çok yüksek (defterde sıfır sapma varsayar). | Çok yüksek (vakanın bittiği andaki Merkle/SHA durumunu mühürler). | Çok yüksek (veritabanı dondurulur). |
| **Tazelik (Freshness)** | Mutlak anlık tazelik iddiası kurar. | Vaka bazlı deterministik tazelik sağlar; vaka sonrası olayları kapsamaz. | Snapshot anında anlık tazelik sağlar. |
| **TOCTOU Dayanıklılığı** | Düşük: Snapshot alma ile doğrulama arasındaki sürede TOCTOU'ya düşer. | Yüksek: Vaka tamamlanma SHA'sı değişmez; araya giren bağımsız commit'lerden etkilenmez. | Yüksek (ancak yazma kuyrukları kilitlenir). |
| **Açlık (Starvation) Riski** | **Çok Yüksek:** Eşzamanlı vaka trafiğinde doğrulama sürekli `SNAPSHOT_STALE_ERROR` alır. | **Sıfır:** Her vaka kendi mühürlü durumuna göre doğrulanır. | Düşük (ancak sistem geneli yazma gecikmesi tavan yapar). |
| **Operasyonel Uygulanabilirlik** | Canlı çoklu worker sistemlerinde işletilemez. | Üretim ortamları için standart ve ölçeklenebilir modeldir. | Yalnızca düşük trafikli tekil sistemlerde uygulanabilir. |
| **Normatif Durum** | Kanonik metinlerdeki mevcut ifade (`CONTRADICTION_IDENTIFIED`). | Aday mimari düzeltme önerisi (`REWORK_REQUIRED`). | Ağır liveness kaybı nedeniyle önerilmeyen alternatif. |

---

### 4.2 F-006 & F-007: Süreç Yaşam Döngüsü, Pre-exec Bariyeri ve Sonlandırma Seçenekleri

#### A. Pre-exec Süreç Başlatma Bariyeri Seçenekleri (F-006)

| Kriter & Boyut | Seçenek 6A: Standart Python `preexec_fn` + Boru | Seçenek 6B: Minimal Async-Signal-Safe Fork Shim | Seçenek 6C: Harici Statik C Başlatıcı (`qit-launcher`) | Seçenek 6D: `posix_spawn` Dosya Eylemleri |
| :--- | :--- | :--- | :--- |
| **Async-Signal-Safety** | **Güvensiz:** Multithread ortamda allocator kilidi ve deadlock riski taşır. | **Güvenli:** Fork ile exec arasında yalnızca `read()`, `close()`, `execve()` çağrılır. | **Tam Güvenli:** Ebeveyn Python belleğinden tamamen ayrık bağımsız ikili dosya. | **Tam Güvenli:** POSIX standardı kernel optimizasyonlu başlatma. |
| **Boru Bariyeri Desteği** | Kolay uygulanır ancak Python çalışma zamanı kilitlerine duyarlıdır. | Çekirdek düzeyinde minimal kodla uygulanabilir. | C kodu içinde doğrudan bloklayıcı `read(pipe_fd)` ile uygulanır. | **Desteklenmez:** `posix_spawn` borudan okuma senkronizasyonunu desteklemez. |
| **Cgroup Delegasyon Uyumu** | Fork sonrası PID denetçiye gider; denetçi cgroup'a yazana kadar bekler. | Fork sonrası PID denetçiye gider; denetçi cgroup'a yazana kadar bekler. | Launcher PID'si veya launcher'ın çatalladığı solver PID'si cgroup'a yazılır. | Denetçi `posix_spawn` öncesi cgroup adımı ekleyemez (`clone3` desteği gerekir). |
| **Mimari Karmaşıklık** | Çok düşük (mevcut kod yapısı). | Düşük/Orta (özenli Python/C bağlayıcı). | Orta/Yüksek (ayrı C derleme, ikili dağıtım ve denetim gereksinimi). | Düşük (ancak bariyer hedefine yetersiz). |

#### B. Hedefli Sonlandırma ve DoS Önleme Seçenekleri (F-007)

| Kriter & Boyut | Seçenek 7A: Salt Hedefli `pidfd_send_signal` (Kanonik NORM-02) | Seçenek 7B: `cgroup.freeze` Ön-Dondurma Bariyeri (Aday Mitigasyon) | Seçenek 7C: Yaprak Cgroup İçin Kontrollü `cgroup.kill` İstisnası |
| :--- | :--- | :--- | :--- |
| **NORM-02 Uyumu** | **Tam Uyumlu:** Toplu sinyal ve `cgroup.kill` yasağına harfiyen uyar. | **Uyumlu:** Toplu imha yapmaz; sinyal öncesi çekirdek durumunu dondurur, hedefli pidfd korur. | **Norm İhlali:** NORM-02'nin açık revizyonunu ve insan onayını gerektirir. |
| **Fork-Bomb Yarış Dayanıklılığı** | **Düşük:** Hızlı fork/exit döngüsünde `pidfd_open` sürekli `ESRCH` alır; DoS riski sürer. | **Yüksek:** `cgroup.freeze=1` ve `frozen 1` teyidi sonrası tüm görevler durur; TOCTOU biter. | **En Yüksek:** Çekirdek seviyesinde tek atomik çağrıyla tüm cgroup yok edilir. |
| **Sinyal Teslim Semantiği** | Normal `SIGTERM` / `SIGKILL` akışı. | Dondurulmuş süreç `SIGKILL` ile anında ölür; ancak `SIGTERM` çözülene (`thaw`) kadar işlenemez. | Doğrudan çekirdek imhası (zarif kapanma / graceful shutdown şansı yoktur). |
| **Çekirdek Gereksinimi** | Linux 5.3+ (`pidfd_open`, `pidfd_send_signal`). | Linux 5.2+ cgroup v2 (`cgroup.freeze`, `cgroup.events`). | Linux 5.14+ cgroup v2 (`cgroup.kill`). |

---

### 4.3 F-012: Dış Güven Çıpası (External Trust Anchor) Alternatifleri ve Rollback Sınırları

| Tasarım Kriteri | Seçenek 12A: Yerel İşletim Sistemi Durum Dosyası (Reddedilen Aday) | Seçenek 12B: Donanımsal TPM 2.0 NVRAM Monotonic Counter | Seçenek 12C: Harici Ağ Tabanlı WORM / Append-Only Audit Sunucusu | Seçenek 12D: RFC 3161 Kriptografik Zaman Damgası Sunucusu |
| :--- | :--- | :--- | :--- | :--- |
| **Rollback Etki Alanı Tecridi** | **YOK:** VM snapshot veya blok disk geri yüklemesinde defterle birlikte geri sarılır. | **TAM:** Fiziksel donanım TPM çipindedir; ana makine diski/VM geri yüklense dahi sayaç geri sarılamaz. | **TAM:** Bağımsız uzak sunucudadır; ana makinenin yedekleme etki alanından tamamen bağımsızdır. | **KISMİ:** Zaman damgası eski durumun varlığını ispatlar; ancak sistemin eski duruma sarılmasını engellemez. |
| **Monotonluk Garantisi** | Yok (dosya içeriği geriye dönebilir). | Var: `TPMA_NV_COUNTER` özniteliği yalnızca donanımsal artışa (`TPM2_NV_Increment`) izin verir. | Var: Append-only kütük yapısı ve dağıtık sıra numarası. | Yok (zaman damgası monotonluk sayacı değildir). |
| **Çevrimdışı (Offline) Çalışabilirlik** | Tam çalışır (yerel I/O). | Tam çalışır (yerel TPM veri yolu; ağ bağlantısı gerekmez). | **Çalışamaz:** Ağ kesintisinde ya fail-closed durur (liveness kaybı) ya da güvensiz çalışır. | **Çalışamaz:** Uzak TSA sunucusuna erişim zorunludur. |
| **Donanım Aşınması / Hız** | Sınırsız disk yazımı. | Dikkat gerektirir: TPM NVRAM flash bellek yazma kotaları ve wear-leveling sınırları vardır. | Ağ bant genişliği ve sunucu yanıt süresiyle sınırlıdır. | Ağ gecikmesi ve HTTP/TSA sunucu yüküyle sınırlıdır. |
| **Normatif Hüküm** | **MİMARİ OLARAK YETERSİZ** (REWORK-05 kapsamında reddedilmelidir). | **ÖNERİLEN BİRİNCİL ADAY** (Tekil sunucu / donanım kurulumları için). | **ÖNERİLEN İKİNCİL ADAY** (Bulut / sanallaştırılmış veri merkezleri için). | **YETERSİZ (TAMAMLAYICI)** (Tek başına çıpa olamaz; audit log ile birlikte kullanılabilir). |

---

## 5. Bağımsız Dış Denetçi Doldurulabilir Karar ve Hüküm Matrisi (Resmi Boş Şablon)

*Aşağıdaki matris, yetkili bağımsız harici güvenlik denetçisi tarafından incelenip doldurulmak üzere hazırlanmış **kesinlikle önceden işaretlenmemiş BOŞ şablondur**. Yapay zekâ ajanları veya proje ekibi bu alanları peşinen dolduramaz.*

```markdown
====================================================================================================
                QIT M3/WP7 A1 — BAĞIMSIZ DIŞ GÜVENLİK DENETÇİSİ KARAR MATRİSİ
====================================================================================================

Denetçi Kuruluş / Uzman Adı   : ____________________________________________________________________
Baş Denetçi / İmza Yetkilisi  : ____________________________________________________________________
Denetim Başlama / Bitiş Tarihi: ________________________ / ________________________
Temel Alınan Git Commit SHA   : ____________________________________________________________________
Referans Rapor / Dosya No     : ____________________________________________________________________

----------------------------------------------------------------------------------------------------
1. BULGU BAZINDA DEĞERLENDİRME VE HÜKÜM TABLOSU
----------------------------------------------------------------------------------------------------

| Bulgu ID & Konu | Denetçi Hükmü (Birini işaretleyiniz) | Gerekçe ve Teknik Değerlendirme | Zorunlu Koşul / Kanıt Boşluğu |
| :--- | :--- | :--- | :--- |
| **A1-F-001** (Filesystem & Mounts) | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-002** (Signing Oracle)      | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-003** (Key Revocation)      | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-004** (SQLite WAL & RPC)    | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-005** (Snapshot & Zero-Lag) | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-006** (Cgroup & Pre-exec)   | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-007** (Fork-Bomb & Freeze)  | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-008** (FD Leak & Seccomp)   | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-009** (Pre-admission Crash) | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-010** (Post-cleanup Crash)  | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-011** (Boot ID & Nonce)     | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-012** (Rollback & Trust)    | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |
| **A1-F-013** (Empirical Deferral)  | [ ] ACCEPT  [ ] REWORK  [ ] REJECT | ________________________________ | _____________________________ |

----------------------------------------------------------------------------------------------------
2. REWORK-01..05 DEĞERLENDİRMESİ
----------------------------------------------------------------------------------------------------
- REWORK-01 (cgroup.freeze adaylığı)        : [ ] UYGUN  [ ] YETERSİZ  [ ] ŞARTA BAĞLI: ____________
- REWORK-02 (Launcher mimarisi)             : [ ] UYGUN  [ ] YETERSİZ  [ ] ŞARTA BAĞLI: ____________
- REWORK-03 (Vaka bazlı commit mühürlemesi) : [ ] UYGUN  [ ] YETERSİZ  [ ] ŞARTA BAĞLI: ____________
- REWORK-04 (Soyut soketler ampirik kanıtı) : [ ] UYGUN  [ ] YETERSİZ  [ ] ŞARTA BAĞLI: ____________
- REWORK-05 (Dış güven çıpası şartları)     : [ ] UYGUN  [ ] YETERSİZ  [ ] ŞARTA BAĞLI: ____________

----------------------------------------------------------------------------------------------------
3. GENEL A1 MİMARİ TAVSİYE KARARI
----------------------------------------------------------------------------------------------------
[ ] RECOMMEND_APPROVAL  : A1 mimari tasarımı yeterlidir; A2 aşamasına geçiş insan onayına sunulabilir.
[ ] RECOMMEND_REWORK    : Belirtilen bulgularda revizyon yapılmalıdır; revizyon sonrası tekrar sunulmalıdır.
[ ] RECOMMEND_REJECTION : Tasarım temelden yetersizdir; alternatif mimari model (MicroVM vb.) gereklidir.

Genel Gerekçe ve Özet Rapor:
____________________________________________________________________________________________________
____________________________________________________________________________________________________
____________________________________________________________________________________________________

----------------------------------------------------------------------------------------------------
4. RESMİ YÖNLENDİRME VE İMZA PROSEDÜRÜ
----------------------------------------------------------------------------------------------------
- Çıkar Çatışması ve Bağımsızlık Beyanı Şablonu: docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md §3.3
- Rapor Formatı ve Resmi İmza Kabul Kriterleri  : docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md §3.5
- İnsan Operatör Resmi Karar Kaydı Şablonu      : docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md §4

Baş Denetçi Adı ve Soyadı: ____________________________________
Kurumsal Mühür / Dijital İmza (PGP): ___________________________   Tarih: __________________________
====================================================================================================
```

---

## 6. A1 Mimari Kabulü ile A2 Yetkilendirmesi Arasındaki Ayrım ve Güvenlik Kilitleri

A1 karar kapısı ile A2 operasyonel süreci arasındaki yetki ve aşama ayrımı aşağıda tavizsiz olarak belirlenmiştir:

1. **A1 Kabulü A2 İzni Doğurmaz:** Bağımsız dış güvenlik denetçisi A1 için `RECOMMEND_APPROVAL` tavsiyesi verse ve insan operatör A1 karar kaydını `A1 ACCEPTED` olarak onaylasa dahi, **A2 aşaması (atılabilir sentetik test ortamı) otomatik olarak başlamaz**. İnsan operatörün Bölüm 4 / Bölüm 5 uyarınca A2 için **ayrı ve açık bir `A2 AUTHORIZED` yetkilendirmesi** vermesi zorunludur.
2. **35 NS/OB Testinin İcra Yasağı:** PR-A kapsamındaki 25 negatif güvenlik testi (`NS-01–25`) ve PR-B kapsamındaki 10 işletim sistemi sınır testi (`OB-01–10`) olmak üzere toplam **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler A1 aşamasında çalıştırılamaz; peşinen `PASS` kabul edilemez. Bu testlerin icrası ancak A2 (ortam) ve A3 (harness) adımları tamamlandıktan sonra, **müstakil olarak yetkilendirilecek A4 aşamasında** gerçekleştirilebilir.
3. **M3 Araştırma Hattı ve NORM-06 Kilitli Kalacaktır:** 35 testin tamamı yetkili A4 aşamasında fiilen koşturulup doğrulanabilir log kanıtlarıyla `PASS` edilmeden;
   - `M3` genel araştırma hattı,
   - `NORM-06` zorunlu işletim sistemi güvenlik standardı,  
   **KESİNLİKLE `BLOCKED` DURUMUNDA KALACAKTIR**. Hiçbir ajan veya operatör bu kilitleri test kanıtı olmadan kaldıramaz.
4. **Kurtarma (Recovery) Blokajı:** Çökme kurtarma mekanizmaları (`recovery`) katı biçimde **`BLOCKED`** durumundadır. `qit-admin unlock-crash` prosedürü ancak ileride **A5 kapısı** altında yetkilendirilebilir.

---

## 7. Kanonik Belge ve Doğrulanmış Kaynak İndeksi

Bu belgede referans verilen tüm hüküm ve şartlar aşağıdaki kanonik kaynaklara dayanmaktadır:

| Konu & Alan | Kanonik Belge Yolu | İlgili Bölüm & Başlık |
| :--- | :--- | :--- |
| **İç Teknik Ön Denetim ve 13 Bulgu Analizi** | [`docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) | §2 (ChatGPT Gözlemleri), §4 (13 Bulgu), §5 (REWORK-01..05), §6 (Karar Engelleri). |
| **Bağımsız Denetçi Handoff ve Karar Kaydı** | [`docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md`](WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md) | §1 (İzlenebilirlik Matrisi), §3 (Denetçi Şablonu), §4 (İnsan Karar Kaydı), §5 (Blockers). |
| **Nihai Güvenlik Mimarisi Karar Paketi** | [`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md) | §1 (Yönetici Özeti), §2 (Mevcut Durum Kilitleri), §3 (13 Bulgu Kararları), §4 (Blokajlar). |
| **Dosya Sistemi Sınırı Mitigasyon Planı** | [`docs/m3/WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`](WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md) | §2 (Güvenilir Ebeveyn Zinciri), §3 (systemd ve mount izolasyonu), §4 (İzin Matrisi). |
| **Cgroup Yaşam Döngüsü Mitigasyon Planı** | [`docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md) | §2 (12 Durumlu Yaşam Döngüsü), §3 (Zombi İzolasyonu), §4 (Hedefli pidfd Sonlandırma). |
| **Güvenlik Bulguları Kütüğü** | [`docs/m3/WP7_A1_FINDINGS_REGISTER.md`](WP7_A1_FINDINGS_REGISTER.md) | Tablo 1 (`A1-F-001` – `A1-F-013` Kütüğü). |
| **Karşıt Güvenlik İncelemesi** | [`docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md`](WP7_A1_ADVERSARIAL_REVIEW.md) | §2 (Saldırı Ağaçları ATK-01..08), §3 (Doğrulama Matrisi). |
| **A1-A5 Kapanış Yol Haritası** | [`docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md`](WP7_A1_TO_A5_CLOSURE_ROADMAP.md) | §2 (A1–A5 Aşama Tanımları), §3 (Yetkilendirme Kapıları). |
| **Hassas Girdi Koruması** | [`docs/m3/WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md`](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md) | DEC-0025 (`UNVERIFIED_LOCAL_INPUT` Dokunulmazlığı). |

---
*Bu ek karar matrisi, QIT M3/WP7 bağımsız dış güvenlik denetimi hazırlık sürecinin ayrılmaz bir parçası olup, resmi insan onayı ve bağımsız denetim raporu sunulmadan yürürlüğe giremez.*
