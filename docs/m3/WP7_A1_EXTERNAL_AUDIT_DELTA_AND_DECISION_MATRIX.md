# WP7 A1 — Bağımsız Güvenlik Denetçisi Delta ve Karar Matrisi Eki (EXTERNAL AUDIT DELTA & DECISION MATRIX)

**Belge Kimliği:** `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`  
**Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Bağımsız Dış Güvenlik Denetimi ve İnsan Onayı Bekliyor)  
**Tarih:** 2026-11-09  
**İlgili GitHub Issue:** [Issue #119](https://github.com/itopall/QIT/issues/119) (`[M3/WP7][A1] İç ön denetim bulgularını bağımsız denetçi karar matrisine aktar`)  
**Kanonik Referanslar:** Merged PR #118 ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md)), PR #116 ([`WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md`](WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md)), PR #114 ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md)), PR #113 ([`WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`](WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md), [`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md)), PR #111 ([`WP7_A1_FINDINGS_REGISTER.md`](WP7_A1_FINDINGS_REGISTER.md), [`WP7_A1_ADVERSARIAL_REVIEW.md`](WP7_A1_ADVERSARIAL_REVIEW.md), [`WP7_A1_EXTERNAL_REVIEW_HANDOFF.md`](WP7_A1_EXTERNAL_REVIEW_HANDOFF.md)), PR #109 ([`WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md`](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md), [`WP7_A1_DECISION_RECORD_DRAFT.md`](WP7_A1_DECISION_RECORD_DRAFT.md), [`WP7_A1_TO_A5_CLOSURE_ROADMAP.md`](WP7_A1_TO_A5_CLOSURE_ROADMAP.md)); NORM-01–12; DEC-0023, DEC-0024, DEC-0026; DEC-0025 (`UNVERIFIED_LOCAL_INPUT`); NS-01–25, OB-01–10.

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YETKİ KISITLARI VE DEĞİŞMEZ KİLİTLER BİLDİRİMİ:**
> 1. **Ek Karar Matrisi Niteliği:** Bu belge, Merged PR #118 kapsamındaki kapsamlı iç teknik ön denetim bulgularını (`REWORK-01` – `REWORK-05`, derinleştirilmiş karşı-örnekler ve ödünleşim analizleri), bağımsız harici güvenlik denetçisinin karar vermesini kolaylaştırmak üzere yapılandıran **ek bir karar ve kanıt matrisidir**. Merged PR #116 denetçi devir belgesinin yerine geçmez; onu tamamlayıcı teknik bir ek niteliğindedir.
> 2. **Sıfır Bağımsız Dış Denetim İddiası:** Bu belge veya kurum içi hiçbir yapay zekâ ajanının (ChatGPT, Codex, Claude, Antigravity) çalışması **bağımsız dış güvenlik denetimi DEĞİLDİR**. Belgeye kesinlikle "bağımsız dış denetim yapıldı" veya "A1 resmi olarak onaylandı" şeklinde bir ifade yazılamaz.
> 3. **Sabit Karar Kapısı Durumu:** A1 kapısı `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` statüsündedir; açık 13 güvenlik bulgusu (`A1-F-001` – `A1-F-013`) kapatılamaz (`CLOSED` yapılamaz).
> 4. **A2–A5 Müstakil Yetkilendirme Yasağı:** A2 (Sentetik test ortamı kurulumu), A3 (Harness ve enjeksiyon araçları), A4 (Sentetik test yürütümü) ve A5 (Üretim kurtarma) aşamaları **KESİNLİKLE YETKİLENDİRİLMEMİŞTİR** (`NOT_AUTHORIZED`). A1 mimari kabulü verilse dahi, A2 aşaması için ayrı ve açık insan yetkilendirmesi zorunludur.
> 5. **M3 ve NORM-06 Sabit Kilidi:** `M3` genel araştırma hattı ve `NORM-06` standardı katı biçimde **`BLOCKED`** durumundadır.
> 6. **Ampirik OS Testleri (35 Test):** PR-A (`NS-01–25`, 25 negatif güvenlik testi) ve PR-B (`OB-01–10`, 10 işletim sistemi sınır testi) kapsamındaki **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler yetkisiz çalıştırılamaz; peşinen `PASS` kabul edilemez.
> 7. **Sistem Kurtarma (Recovery) Blokajı:** Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde **`BLOCKED`** durumundadır; geçmiş taslaklarda tartışılan `qit-admin unlock-crash` gibi kurtarma prosedürleri onaylanmış veya izinli bir operasyonel mekanizma DEĞİLDİR.
> 8. **Hassas Yerel Girdi Dokunulmazlığı:** `DEC-0025` yerel girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 9. **Sıfır Kod/Sistem Müdahalesi:** İşletim sistemi, çekirdek parametresi, systemd, cgroup, UID/GID, POSIX ACL, mount, test koşusu, sudo/root, veri tabanı şema geçişi müdahalesi kesinlikle yapılmamıştır. Korunan `/home/vest/QIT` ana ağacına dokunulmamış; çalışma izole worktree üzerinde yürütülmüştür.

---

## 1. Amaç ve Yönetici Özeti

Bu belgenin tek amacı; Merged PR #118'deki [`docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) raporunda ulaşılan teknik derinleşmeyi, karşı-örnekleri ve 5 revizyon konusunu (`REWORK-01` – `REWORK-05`), **bağımsız harici güvenlik denetçisinin değerlendirmesine ve insan operatörün kararına hazır yapılandırılmış, tarafsız bir soru/kanıt/karar çerçevesine** aktarmaktır.

Mevcut PR #116 handoff belgesini kopyalamak veya yerine geçmek yerine, bu ek metin:
1. 13 güvenlik bulgusunun her birinde kanonik iddia ile iç ön denetim deltasını karşılaştırır;
2. `REWORK-01` – `REWORK-05` tespitlerinin F-ID bağlantılarını ve normatif statülerini (`CONTRADICTION_IDENTIFIED / REWORK_REQUIRED` vs. `ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE`) netleştirir;
3. F-005 (zero-lag vs. vaka bazlı commit), F-006/007 (süreç başlatma/dondurma bariyerleri) ve F-012 (dış güven çıpası ve rollback sınırları) için alternatif seçenekleri peşin hüküm vermeden **ödünleşim (trade-off)** tablolarında karşılaştırır;
4. Dış denetçinin bulgu bazında doldurabileceği boş bir karar şablonu sunar.

---

## 2. 13 Güvenlik Bulgusu (A1-F-001 – A1-F-013) Karşılaştırmalı Delta, Tehdit, Seçenek ve Kanıt Matrisi

Aşağıdaki matris; kanonik belgelerdeki kararlar ile PR #118 iç teknik ön denetimindeki bulgular arasındaki farkı (delta), işletim sistemi mekaniği düzeyindeki tehdit ve karşı-örnekleri, karar dayatmayan alternatif seçenekleri, bağımsız denetçiden beklenen değerlendirme sorularını, A2/A4'e ertelenen ampirik kanıtları ve kalan riskleri belgeler.

| Bulgu ID & Kapsam | Kanonik Karar / İddia (PR #114 / PR #116) | İç Ön Denetim Delta (PR #118) | Tehdit ve Karşı-Örnek (OS / Çekirdek Gerçeği) | Önerilen Seçenekler (Karar Değil, Aday Tasarım) | Dış Denetçi Değerlendirme Sorusu | A2/A4 Ertelenen Ampirik Kanıt | Kalan Risk (Residual Risk) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A1-F-001**<br>Ebeveyn Dizin ve Paylaşımlı Mount Manipülasyonu<br>*(C-01, NORM-06)* | Kökten itibaren `root:root 0755` ebeveyn zinciri, `0700` alt dizinler ve systemd `InaccessiblePaths=/run/qit /var/lib/qit` worker manipülasyonunu engeller. | Linux POSIX `rename()` kuralı: Dosyaya yazma gerekmez; ancak **hem kaynak hem hedef ebeveyn dizininde** `w+x` izinleri zorunludur. `InaccessiblePaths` soyut soketleri filtreleyemez (REWORK-04). | Worker, defter ebeveynine (`/var/lib/qit/ledger/`) yazamazsa `rename/unlink` yapamaz (`EACCES`). Ancak ebeveyn zincirinde gevşek bir dizin kalırsa atomik değiştirme mümkündür. Soyut soketler dosya sisteminde bulunmaz. | **Seçenek A:** Host DAC (`0755`/`0700`) + systemd `ProtectSystem=strict` + `InaccessiblePaths` + `PrivateNetwork=yes`.<br>**Seçenek B:** Ephemeral chroot / `pivot_root`.<br>**Seçenek C:** MicroVM (Firecracker/gVisor). | Host ebeveyn zinciri ve systemd izolasyonu, konteyner/microVM katmanı olmaksızın dosya sistemi tahrifatını engellemekte yeterli midir? | `OB-01` (UID izolasyonu), `OB-02` (Ebeveyn dizin rename/unlink engeli), `OB-09` (Ad alanı kaçışı). | Ana makinede root tarafından hatalı izin gevşetilmesi (`chmod -R 777`); çekirdek mount ad alanı sıfır-gün açıkları. |
| **A1-F-002**<br>Yerel Soket Üzerinden Kör İmza Orakılı<br>*(C-02, NORM-01, NORM-06)* | `qit-auth` Unix soketinde `SO_PEERCRED` ile çağıranın UID denetimi imza yetkisinin kötüye kullanımını önler. | `SO_PEERCRED` yalnızca arayanın UID'sini doğrular; iletilen yükün meşru operatör talebi mi yoksa sahte hash mi olduğunu denetleyemez. | Worker veya ele geçirilmiş supervisor, özel anahtarı çalmadan sokete geçerli formatta sahte istekler göndererek sistemi kör imza orakılına çevirebilir. | **Seçenek A:** Defterde `PENDING` kaydı bulunmayan hiçbir hash'e imza vermeme (çapraz defter teyidi) + tek kullanımlık `signing_nonce`.<br>**Seçenek B:** Operatör oturum anahtarı ile çift imza / mTLS.<br>**Seçenek C:** Donanımsal HSM/TPM. | Operatör oturum manifestosu veya HSM olmaksızın yerel soket üzerinden kör imza orakılı riski kabul edilebilir seviyeye indirilebilir mi? | `OB-04` (Soket izinleri), `OB-06` (Anahtar bellek koruması — `mlock`, `MADV_DONTDUMP`). | Supervisor belleğinin ele geçirilip meşru formatta sahte imzalatma talepleri üretilmesi. |
| **A1-F-003**<br>Anahtar İptal Dağıtım Gecikmesi ve Bayat İmzalar<br>*(C-02, NORM-10)* | Anahtar iptal kaydının defterde tutulması bayat imzaların kabul edilmesini engeller. | Bellek içi statik anahtar önbelleği bulunması durumunda, iptal deftere işlense dahi bayat anahtarla imzalanmış işlemler geçerli sayılabilir. | Doğrulayıcı veya supervisor defteri canlı sorgulamak yerine yerel bellek önbelleğine güvenirse iptal penceresinde yetkisiz işlem yürütülür. | **Seçenek A:** Bellek içi önbelleğin mutlak yasaklanması; her doğrulamada `key_registry` canlı sorgusu.<br>**Seçenek B:** İptal yayınlandığında çalışan tüm worker'ların anında zorla sonlandırılması (kill-on-revocation). | İptal anında çalışan tüm aktif worker süreçlerinin derhal zorla sonlandırılması kuralı normatif bir zorunluluk yapılmalı mıdır? | `NS-08` (Geçersiz anahtar ile çağrı), `NS-10` (İptal edilmiş anahtarla işlem denemesi). | Deftere erişilemeyen arıza anlarında iptal sorgulanamaması sebebiyle sistemin durması (liveness kaybı). |
| **A1-F-004**<br>SQLite WAL `-shm` Bellek Tahrifatı ve Kilit Çatışması<br>*(C-03, NORM-06, NORM-09)* | Verifier'ın canlı veritabanını doğrudan okumak yerine izole Unix soket RPC servisi üzerinden sorgulaması paylaşımlı bellek tahrifatını engeller. | Verifier dosya erişimi RPC ile kesilse de, SQLite WAL iç okuyucu/yazıcı yarışları sürer; yazma anında RPC okumaları bekler ve kilit dosya düzeyinden süreç düzeyine taşınır. | Çoklu okuyucu veya uzun süren doğrulamalar `BEGIN IMMEDIATE` yazma işlemlerinde `SQLITE_BUSY` krizlerine ve RPC kuyruk taşmalarına yol açabilir. | **Seçenek A:** Verifier için strictly `0700` dosya yasağı + izole Unix soket RPC servisi + kuyruk backpressure.<br>**Seçenek B:** Doğrulama için canlı defter yerine münhasıran `sqlite3_backup` snapshot dosyası kullanılması. | Canlı SQLite defterinde `-shm` tahrifatını önlemek için izole Unix soket RPC servisi tek zorunlu mimari model yapılmalı mıdır? | `OB-03` (Defter dosya erişim engeli), `NS-21` (`-shm` tahrifatı), `NS-22` (Kilit çatışması). | Yoğun doğrulama trafiği altında RPC servisinde kuyruk birikmesi ve vaka kabul gecikmesi. |
| **A1-F-005**<br>Snapshot Tazeliği ve Tutarlılık Gecikmesi<br>*(C-03, NORM-08, NORM-11)* | Snapshot manifest hash'i ile canlı defter hash'i doğrulanır; doğrulama anına kadar canlı defter commit değişimi toleransı sıfırdır (`zero-lag invariant`). | **Açık Çelişki (REWORK-03):** Eşzamanlı vaka akışında doğrulama sürerken başka bir vaka commit edilirse canlı hash değişir; snapshot haksız yere `SNAPSHOT_STALE_ERROR` alarak açlığa (starvation) düşebilir. | Sıfır gecikme kuralı yüksek eşzamanlılıkta veya yoğun commit frekansında doğrulama açlığı yaratır. Düşük/seri yüklerde ise deterministik çalışabilir (bkz. §4.1 yük varsayımları). | **Seçenek A:** "Canlı defter tepe hash'i" kuralının gözden geçirilmesi; snapshot'ın vakanın tamamlandığı andaki "vaka mühürlü commit SHA'sı" ile doğrulanması.<br>**Seçenek B:** Snapshot anında defterin tüm yazıcılara geçici kilitlenmesi (liveness kaybı). | Canlı eşzamanlı commit trafiği altında snapshot doğrulamasının açlığa düşmesini engellemek için vaka bazlı hash mühürleme modeli ve doğrulama pencereleri nasıl değerlendirilmelidir? | `NS-18` (Snapshot tutarlılığı), `NS-20` (Checkpoint yarışı). | Snapshot üretimi için disk I/O ek yükü, vaka commit $\to$ doğrulama pencereleri (revocation, rollback, snapshot atomicity). |
| **A1-F-006**<br>Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)<br>*(C-04, NORM-02, NORM-03)* | `clone3(CLONE_INTO_CGROUP)` veya `sync_pipe` bariyeri ve `PR_SET_CHILD_SUBREAPER` torunların kaçmasını ve zombi kalmasını engeller. | Python `preexec_fn` çok iş parçacıklı süreçlerde allocator mutex deadlock riski taşır. Torun süreçler subreaper'a devredilir; ancak supervisor reaping gecikmesi cgroup boşalmasını etkileyebilir. | Çekirdek cgroup v2 semantiğinde zombi süreçler (`EXIT_ZOMBIE`) ebeveyn/subreaper tarafından `waitpid`/`wait4` ile toplanıp `release_task` gerçekleşene kadar cgroup görev yapısında tutulabilir; bu sürede `cgroup.events populated` '0' olmayabilir ve `rmdir` `EBUSY` alabilir. | **Seçenek A:** Pre-exec `sync_pipe` + minimal async-signal-safe fork yolu + çift yönlü boşalma doğrulaması.<br>**Seçenek B:** Doğrudan izole PID namespace (`CLONE_NEWPID`).<br>**Seçenek C:** Harici minimal statik C launcher (`qit-launcher`). | Reparenting ve zombi barınmasını engellemek için `PR_SET_CHILD_SUBREAPER` yerine doğrudan izole PID namespace (`CLONE_NEWPID`) kullanımı zorunlu tutulmalı mıdır? | `OB-07` (Cgroup delegasyon kaçışı), `NS-06` (Zombi temizliği), `NS-07` (Kaçak süreç tespiti). | Çekirdek cgroup senkronizasyon gecikmeleri; `TASK_UNINTERRUPTIBLE` (D-state) uykusuna giren süreçler. |
| **A1-F-007**<br>Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb DoS<br>*(C-04, NORM-02)* | Dinamik `pids.max` kotası ve `pids.events.max` baseline/delta tespiti, NORM-02 altındaki `cgroup.kill` yasağına rağmen DoS'u bertaraf eder. | Dinamik `pids.max` süreç sayısını sınırlar ama döngü hızını sınırlandırmaz. Hızlı fork/exit churn anında supervisor `pidfd_open` yaparken `ESRCH` alabilir; temizlik uzayabilir. | Worker hızla alt süreç açıp kapatırsa supervisor TOCTOU yarışına girebilir; NORM-02 mutlak `cgroup.kill`'i yasakladığı için toplu tekil sinyalleme sınırları test edilmelidir. | **Seçenek A (Aday Mitigasyon):** Hedefli sonlandırma öncesinde cgroup dondurucusu (`cgroup.freeze = 1`) uygulanması; `cgroup.events frozen 1` teyidinden sonra hedefli sinyal verilmesi.<br>**Seçenek B:** Yaprak cgroup için kontrollü `cgroup.kill` istisnası tanımlanması (NORM-02 ihlali / açık insan revizyonu gerektirir). | NORM-02'nin `cgroup.kill` yasağı altında süreçleri dondurmak (`cgroup.freeze`) kabul edilebilir bir aday mitigasyon mudur, yoksa yaprak cgroup için kontrollü `cgroup.kill` istisnası normatif olarak değerlendirilmeli midir? | `NS-05` (Fork-bomb dayanıklılığı), `OB-10` (Pidfd TOCTOU hedefli sonlandırma). | Dondurulan görevlerin sinyal alıp çözülme gecikmeleri; agresif döngülerin temizliği uzatması (artık DoS). |
| **A1-F-008**<br>FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı<br>*(C-05, NORM-06)* | `close_range` ve seccomp cBPF ile `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması FD sızıntısını ve kaçakçılığını engeller. | Seccomp cBPF işaretçileri çözemez (`msg_control` denetleyemez). Toptan `sendmsg/recvmsg` yasağının OR-Tools CP-SAT, OpenBLAS ve Python çalışma zamanı ile uyumluluğu ampirik kanıt gerektirir. | Supervisor'dan miras kalan ayrıcalıklı bir FD, worker tarafından Unix soket üzerinden başka bir sürece aktarılabilir; seccomp toptan yasaklarsa çözücü iç çağrıları etkilenebilir. | **Seçenek A:** Doğum anında `close_range(3, ~0, 0)` + `CLONE_NEWIPC` / `CLONE_NEWNET` + seccomp toptan yasak (çözücü uyumluluğu ampirik doğrulanmak şartıyla).<br>**Seçenek B (FEASIBILITY_UNVERIFIED):** eBPF LSM düzeyinde `socket_sendmsg` kontrol mesajı (SCM_RIGHTS ancillary buffer) denetimi.<br>**Seçenek C:** IPC mimarisinde FD aktarımının engellenmesi (FD aktarım yeteneği olmayan anonim pipe/FIFO, loopback TCP veya soket katmanında kontrol mesajı almayan protokol mimarisi). | Seccomp ile `sendmsg`/`recvmsg` sistem çağrılarının toptan yasaklanması CP-SAT ve OpenBLAS ile tam uyumlu mudur, yoksa IPC düzeyinde FD aktarımını engelleyen mimari modeller mi tercih edilmelidir? | `OB-05` (Açık FD dökümü), `NS-03` (FD sızıntı testi). | Çözücü kütüphanelerinin (OR-Tools, NumPy, OpenBLAS) içsel soket çağrıları yapması durumunda çözücünün çökmesi. |
| **A1-F-009**<br>Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi<br>*(C-06, NORM-04, NORM-11)* | Pre-admission aşamasındaki çökmede sistem fail-closed `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenir; sistem kurtarma süreçleri (`recovery`) katı biçimde `RECOVERY_BLOCKED` statüsündedir. | Kanonik karar paketlerinde kurtarma kesinlikle `RECOVERY_BLOCKED` durumundadır. Geçmiş taslaklarda tartışılan `qit-admin unlock-crash` prosedürü onaylanmış veya izinli bir operasyonel mekanizma değildir. | Başlatma niyeti deftere yazıldıktan sonra worker cgroup'a girmeden çökerse, sistem fail-closed süresiz kilitlenir ve yeni vaka kabul edemez (operasyonel süreklilik kaybı). | **Seçenek A:** Pre-exec `sync_pipe` ile pencerenin mikrosaniyelere indirilmesi; çökmede durumun katı `BLOCKED` kalması; kurtarmanın münhasıran **A5 Kapısı** ve insan kararına bırakılması.<br>**Seçenek B:** Supervisor tarafından imzalı otomatik rollback (güvenlik zafiyeti ve yarış riski). | Pre-admission çökme durumlarında sistemin fail-closed `BLOCKED` kilitlenmesi, operasyonel süreklilik kaybına rağmen en yüksek güvenlik için tek kabul edilebilir model midir? | `NS-13`, `NS-14`, `NS-15` (Başlatma öncesi çökme enjeksiyonu testleri). | İnsan müdahalesi gerçekleşene kadar sistemin yeni vaka kabul edememesi (operasyonel kesinti). |
| **A1-F-010**<br>Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi<br>*(C-07, NORM-07, NORM-12)* | Çift yönlü boşalma teyidi $\to$ `rmdir` fiziksel silme $\to$ `TrustedCleanupProof` $\to$ defter commit sıralaması temizliği garanti eder. | Cgroup fiziksel olarak silindikten sonra ve defter commit'inden önce çökme olursa, defterde vaka `RUNNING` kalır; cgroup artık bulunmadığından otomatik tekrar denenemez. | Defter durumu ile fiziksel çekirdek cgroup durumu uyumsuzlaşır; sistem fail-closed `BLOCKED_UNCOMMITTED_CLEANUP` kilitlenmesine düşer. | **Seçenek A:** Sıralı protokolün korunması; post-cleanup crash durumunda otomatik kurtarmanın KESİNLİKLE YASAKLANMASI; NORM-07 ve DEC-0023 insan onay kapısının açık tutulması.<br>**Seçenek B:** Cgroup silinmeden önce niyet kaydı yazılması (two-phase cleanup). | Fiziksel cgroup silinmesi sonrasında ancak defter commit öncesinde çöken sistemin otomatik replay yerine katı `BLOCKED` kilitlenmeyle insan onayına bırakılması zorunlu mudur? | `NS-04` (Temizlik kesinti testi), `NS-17` (Yarım kalan işlem), `NS-24` (Sahte temizlik kanıtı enjeksiyonu). | Post-cleanup çökme penceresinde sistemin kilitli kalması ve insan müdahalesi gerektirmesi. |
| **A1-F-011**<br>Konteynerize Ortamda Sabit `boot_id` ve PID Yeniden Kullanımı<br>*(C-08, NORM-04, NORM-05)* | `/run/qit/instance_nonce` dosyasında üretilen 256-bit UUID ile `boot_id` doğrulaması konteyner yeniden başlatmalarında oturum çakışmasını engeller. | `/run/qit` dizini host'ta kalıcı depolamaya bağlanmışsa `instance_nonce` silinmeyebilir. `pidfd` çekirdekteki özgün süreç nesnesine bağlı kalır, yeniden kullanılan PID'ye yönelmez; risk numeric PID tabanlı araçlardadır. | Konteyner yeniden başlatıldığında host `boot_id` değişmeyebilir; numeric PID sayacı başa sararsa `/proc/<pid>` ve `kill(pid)` çağrıları yeni sürece yanlışlıkla uygulanabilir. `pidfd` ise ölü süreç için `ESRCH` veya poll kapalı döner. | **Seçenek A:** `/run/qit` yolunun strictly `tmpfs` olduğunun ve swap'e yazılmadığının açılışta teyidi; `boot_id` + `instance_nonce` çift katmanlı bağlama.<br>**Seçenek B:** Çekirdek `pidfd` ve `kcmp` sistem çağrılarıyla süreç yaşam döngüsünün atomik izlenmesi; raw numeric PID bağımlılıklarının kaldırılması. | Geçici dosya sistemindeki instance nonce mekanizması, sanallaştırılmış ortamlarda yeniden başlatma tespitinde ve numeric PID karışıklıklarını önlemede yeterli midir? | `OB-08` (Restart ve PID reuse simülasyonu), `OB-10` (Pidfd yaşam döngüsü). | Host yapılandırma hataları nedeniyle `/run` alanının kalıcı diske bağlanması veya swap'e sızması. |
| **A1-F-012**<br>Yedekten Geri Yüklemede Monotonluk Kaybı ve Defter Geri Sarma<br>*(C-08, NORM-10)* | Defterde monoton sayaç tutulması ve harici güven çıpası (External Trust Anchor) gereksinimi rollback saldırılarını engeller. | **Açık Çelişki (REWORK-05):** "İşletim sistemi seviyesinde mühür dosyası" yerel disktedir; VM snapshot veya disk yedeği geri yüklendiğinde mühür de geri sarılır ve rollback tespit edilemez. | Saldırgan yetkisiz işlem yaptıktan sonra veritabanını eski bir yedekten geri yükleyerek harcanmış kotaları veya denetim izlerini silebilir. vTPM ortamında sanal TPM durumu da geri dönebilir; TPM sayaç politikaları (`TPMA_NV_COUNTER`) reset/clear tehditlerini tek başına çözmez. | **Seçenek A:** Dış güven çıpasının 5 şartı (Güven Kökü, Monotonluk, Erişilebilirlik, Tasdik, Yedekleme Tecridi) doğrultusunda fiziksel TPM 2.0 NVRAM monoton sayaç kullanımı.<br>**Seçenek B:** Bağımsız uzak WORM audit log / append-only servis.<br>**Seçenek C:** Geri yüklemenin münhasıran **A5 Kapısı** ve operatörce imzalı `restore_manifest.signed` ile yapılması. | Fiziksel TPM/NVRAM veya harici bağımsız imza sunucusu tabanlı bir dış güven çıpası olmadan salt yerel disk mühürleri geri yükleme bütünlüğünü garanti etmekte yeterli midir? | `NS-23` (Yedek geri yükleme ve rollback tespiti). | Dış güven çıpasının veya operatör imza anahtarının fiziksel/ağ erişim kaybı; donanım arızası; vTPM hipervizör snapshot bağımlılığı. |
| **A1-F-013**<br>Ampirik İşletim Sistemi Sınırı ve Yetenek Kanıtı Yokluğu<br>*(C-01–08, NORM-06)* | İkili eksen yaklaşımı (Mimari Tasarım Önkoşulları vs. Ampirik OS Kanıtları) A1 değerlendirmesini döngüsel kilitlenmeden kurtarır. | A1 aşamasında 35 testin tamamı `NOT_RUN` durumundadır. Eğer A1'de test kanıtı zorunlu tutulursa A2'ye geçilemez; A2 olmadan test ortamı kurulamaz (kilitlenme). | Tasarımın kağıt üzerinde kusursuz görünmesine rağmen fiili Linux çekirdeğinde beklenmeyen davranış sergilemesi ve test edilmemiş sistemin güvenli varsayılması. | **İkili Eksen Modeli (Tavizsiz Uygulama):**<br>- *Eksen 1 (A1 Kapısı):* Mimari tasarım, tehdit modelleri ve mitigasyonlar değerlendirilir (`Koşullu Ertelenen Doğrulama`).<br>- *Eksen 2 (Nihai M3 & NORM-06 Kapısı):* Ampirik 35 test koşturulup PASS kanıtı toplanmadan NORM-06 ve M3 KESİNLİKLE `BLOCKED` kalır. | A1 aşamasında mimari tasarım değerlendirmesi yapılıp ampirik işletim sistemi testlerinin (35 test) A4 aşamasına ertelenmesi, nihai M3/NORM-06 kilitlerinin ise testler tamamlanana kadar BLOCKED tutulması kabul edilebilir bir güvenlik mühendisliği pratiği midir? | PR-A (`NS-01–25`) ve PR-B (`OB-01–10`) kapsamındaki 35/35 tam PASS koşu logları [Şu an: 35/35 `NOT_RUN`]. | Çekirdek alt sürümlerinde öngörülemeyen davranış farklılıkları; sanallaştırma katmanı kaynaklı sapmalar. |

---

## 3. REWORK-01 – REWORK-05 Bulgularının F-ID Bağlantısı ve Açık Normatif Sınıflandırması

Merged PR #118 iç teknik ön denetiminde tespit edilen 5 revizyon konusunun (`REWORK-01` – `REWORK-05`), ilgili bulgu kimlikleri (`F-ID`), kanonik belgelerle ilişkileri ve normatif sınıflandırmaları aşağıda gösterilmiştir:

```mermaid
flowchart TD
    subgraph REWORK_SINIFLANDIRMASI["REWORK-01..05 Normatif Sınıflandırması"]
        direction TB
        R01["REWORK-01: Cgroup Sinyalleme ve cgroup.freeze Adayı<br>(F-006, F-007)"] --> S01["CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE<br>(NORM-02'yi peşinen değiştirmez; Aday Mitigasyon)"]
        R02["REWORK-02: sync_pipe Bariyeri, Fork-Safety ve Launcher<br>(F-006)"] --> S02["CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE<br>(Python preexec_fn riski var; launcher seçeneği açık)"]
        R03["REWORK-03: F-005 Zero-Lag Kuralı ve Starvation<br>(F-005)"] --> S03["CONTRADICTION_IDENTIFIED / REWORK_REQUIRED<br>(Kanonik zero-lag kuralı yüksek eşzamanlılıkta açlık riski taşır)"]
        R04["REWORK-04: Soyut Unix Soketleri ve Ağ İzolasyonu<br>(F-001, F-008)"] --> S04["ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE<br>(Kağıt üzerinde PrivateNetwork=yes mevcut; ampirik kanıt yok)"]
        R05["REWORK-05: F-012 Dış Güven Çıpası Rollback Sınırları<br>(F-012)"] --> S05["CONTRADICTION_IDENTIFIED / REWORK_REQUIRED<br>(Yerel mühür dosyası VM snapshot rollback'ini önleyemez)"]
    end
```

### Detaylı REWORK Dağılımı ve Dış Denetçi Değerlendirme Tablosu:

| REWORK Kodu | İlgili F-ID & Başlık | Kanonik Belge & Kesin Referans | Kanonik İddia | Çekirdek Gerçeği & İç Ön Denetim Bulgusu | Normatif Sınıflandırma | Dış Denetçi Değerlendirme Sorusu ve Kanıt Şartı |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **REWORK-01** | **A1-F-006**<br>**A1-F-007**<br>Cgroup Sinyalleme Çıkmazı ve `cgroup.freeze` Aday Analizi | `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` §4.1 (Satır 180–211); `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-007 (Satır 183–204). | Denetçi `cgroup.procs` içindeki PID'leri okuyup `pidfd_send_signal` ile tek tek sonlandırır; NORM-02 `cgroup.kill`'i mutlak yasaklar. | Hızlı fork-bomb döngüsünde süreçler sürekli ölüp yeniden doğarak TOCTOU yarışına yol açabilir; `cgroup.freeze = 1` dondurma mekanizması yarışları durdurmak için aday bir araçtır ancak NORM-02'yi peşinen değiştiren bir kural değil, ampirik doğrulama gerektiren bir **ADAY MİTİGASYON (CANDIDATE)** olarak değerlendirilmelidir. | **`CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE`**<br>*(Kanonik NORM-02 ile çekirdek fork-bomb dinamikleri arasında gerilim)* | NORM-02 tekil süreç hedefleme ilkesi altında, `cgroup.freeze` mekanizmasının (`frozen 1` teyidi, `SIGTERM` thaw gereksinimi, freeze/thaw yarışı ve boşalma doğrulaması dahil) hedefli pidfd sonlandırmasını koruyan bir ön-adım (pre-signaling barrier) olarak uygulanabilirliği nasıl değerlendirilmelidir? |
| **REWORK-02** | **A1-F-006**<br>`sync_pipe` Pre-exec Bariyeri, Fork-Safety ve Launcher Seçenekleri | `WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` §2.2.1 (Satır 124); `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-006 (Satır 165). | Child fork edildikten sonra `read()` bekler; cgroup teyidi gelene kadar `execve` çağıramaz. | Fork sonrası child bellek alanı ebeveynin COW kopyasıdır. Ancak çok iş parçacıklı Python süreçlerinde `preexec_fn` kullanımı async-signal-safety ihlalleri ve bellek ayırıcı kilitlenmeleri (allocator mutex deadlocks) riski taşır. Bu durum tek başına statik C launcher zorunluluğunu kanıtlamaz; minimal async-signal-safe fork yolu bir aday seçenektir. | **`CONTRADICTION_IDENTIFIED / NEEDS_EVIDENCE`**<br>*(Standart Python fork mekanizması ile multithread güvenlik gereksinimi çelişkisi)* | Multithread Python çalışma ortamında `preexec_fn` risklerine karşı sunulan launcher seçeneklerinin (C shim, tek iş parçacıklı helper veya kısıtlı async-signal-safe fork yolu) risk, karmaşıklık ve uygulanabilirlik dengesi nasıl değerlendirilmelidir? |
| **REWORK-03** | **A1-F-005**<br>Sıfır Gecikme (Zero-Lag) Kuralının Yüksek Eşzamanlılıkta Doğrulama Açlığına (Starvation) Yol Açması | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-005 (Satır 141–142); `WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §1 Tablo F-005 (Satır 35). | Doğrulama anına kadar canlı defterde commit değişimi toleransı sıfırdır (`zero-lag invariant`); tek bir commit dahi girerse doğrulama `SNAPSHOT_STALE_ERROR` ile çöker. | Düşük/seri yüklerde zero-lag modeli basit ve deterministik çalışabilir; ancak eşzamanlı vaka akışında snapshot doğrulama süresi boyunca başka vakaların deftere commit girmesi doğaldır ve geçerli vakaların sürekli bayat sayılarak açlığa (starvation) düşme riskini doğurur. | **`CONTRADICTION_IDENTIFIED / REWORK_REQUIRED`**<br>*(Kanonik zero-lag kuralı yüksek eşzamanlı iş yüklerinde revizyon gerektirir)* | Eşzamanlı vaka akışında açlık riskini önlemek üzere, doğrulamanın canlı defter tepe commit'i yerine vaka bazlı mühürlü commit SHA'sı ile sınırlandırılması ve ilişkili güvenlik pencerelerinin (revocation, rollback, snapshot atomicity) yönetimi nasıl değerlendirilmelidir? |
| **REWORK-04** | **A1-F-001**<br>**A1-F-008**<br>Soyut Unix Soketleri (Abstract Sockets) ve Ağ Ad Alanı İzolasyonu | `WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` §3.3 (Satır 182–187); `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-001 / F-008. | `InaccessiblePaths=/run/qit ... PrivateNetwork=yes ... RestrictAddressFamilies=AF_UNIX`. | Soyut Unix soketleri (`\0`) dosya sisteminde bulunmadığından `InaccessiblePaths` bunları filtreleyemez. Kanonik mitigasyon planı `PrivateNetwork=yes` ve `CLONE_NEWNET` seçeneklerini içerdiğinden bu tehdit **kağıt üzerinde karşılanmıştır**; ancak fiili çekirdekte test edilmemiştir (`OB-04`, `NS-25` `NOT_RUN`). | **`ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE`**<br>*(Yalnızca kağıt üzerinde mitigasyondur; fiili çekirdek ampirik kanıtı beklenmektedir)* | Soyut soket yalıtımının kağıt üzerindeki `PrivateNetwork=yes` / `CLONE_NEWNET` tasarımı karşısında, bu mitigasyonun yalnızca kağıt üstü olduğu dikkate alınarak A4 ampirik test kapsamına (`NS-25`, `OB-04`) hangi kesin soket bağlama ve sızıntı denetim kriterleri dahil edilmelidir? |
| **REWORK-05** | **A1-F-012**<br>Dış Güven Çıpası Rollback Sınırları ve Mimari Şartlar | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-012 (Satır 304–307); `WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §1 Tablo F-012 (Satır 42). | Bağımsız dış çıpa (ör. işletim sistemi seviyesinde mühürlü durum dosyası, TPM NVRAM monoton sayaç veya harici audit log) rollback saldırılarını önler. | "İşletim sistemi seviyesinde yerel mühür dosyası" yerel disktedir; VM snapshot veya disk yedeği geri yüklendiğinde defterle birlikte geri sarılır ve rollback tespit edilemez. TPM NVRAM monotonluğu için fiziksel/sanal ayrımı ve `TPMA_NV_COUNTER` tahsisi şarttır; RFC 3161 zaman damgası ise tek başına rollback'i engelleyemez. | **`CONTRADICTION_IDENTIFIED / REWORK_REQUIRED`**<br>*(Yerel mühür dosyası seçeneği sanal/snapshot ortamlarda yetersizdir; 5 şart gerektirir)* | Yerel mühür dosyasının sanallaştırılmış ortamlarda rollback saldırısını önleyemediği gerçeği karşısında, dış güven çıpası mimari gereksinimleri (fiziksel TPM vs vTPM sınırları, NV politikaları, uzak WORM bağımsızlığı ve liveness şartları) nasıl yapılandırılmalıdır? |

---

## 4. Kritik Mimari Seçeneklerin Ödünleşim (Trade-off) Matrisi

*(NOT: Aşağıdaki karşılaştırmalar bağımsız denetçinin ve insan operatörün değerlendirmesine sunulmuş aday seçeneklerdir; hiçbir seçenek yeni bir norm olarak dayatılmamış veya peşinen onaylanmış kabul edilmemiştir).*

### 4.1 F-005: Canlı Defter Tutarlılığı — Zero-Lag İnvaryantı vs. Vaka Bazlı Mühürlü Commit SHA Modeli

#### Yük Varsayımları (Workload Assumptions)
- **Seri / Düşük Frekanslı İş Yükü Varsayımı:** Vaka işlemlerinin sıralı yürütüldüğü, commit aralıklarının doğrulama süresinden belirgin ölçüde uzun olduğu senaryolarda zero-lag invaryantı deterministik çalışabilir; anlık defter tepe commit'i ile mutlak senkronizasyon sağlayarak ek durum zincirleme karmaşıklığını ortadan kaldırır. Bu nedenle model her koşulda peşinen "işletilemez" değildir.
- **Yüksek Eşzamanlılık / Yoğun Commit İş Yükü Varsayımı:** Birden fazla worker'ın paralel çalıştığı ve bir vakanın doğrulama penceresi içinde diğer bağımsız vakaların deftere commit girdiği iş yüklerinde, canlı tepe hash'i sürekli değişeceğinden geçerli vakalar mükerrer biçimde `SNAPSHOT_STALE_ERROR` alarak açlığa (starvation) düşme riski taşır.

| Kriter & Özellik | Seçenek 5A: Canlı Defter Zero-Lag İnvaryantı (Kanonik Tasarım) | Seçenek 5B: Vaka Bazlı Mühürlü Commit SHA Modeli (Ön Denetim Adayı) | Seçenek 5C: Snapshot Sırasında Canlı Deftere Global Yazma Kilidi |
| :--- | :--- | :--- | :--- |
| **Bütünlük (Integrity)** | Yüksek (Doğrulama anındaki anlık defter durumuyla birebir örtüşme arar). | Şartlı Yüksek (Vakanın commit anındaki Merkle/SHA durumunu mühürler; ancak aşağıdaki 5 pencerenin analizini gerektirir). | Yüksek (Veritabanı yazma kilidiyle dondurularak anlık bütünlük korunur). |
| **Tazelik (Freshness)** | Mutlak anlık tazelik iddiası kurar (canlı defter tepe commit'i). | Vaka commit anına ait deterministik tazelik sağlar; vaka sonrası commit'leri doğrudan kapsamaz. | Snapshot ve doğrulama anında anlık tazelik sağlar. |
| **TOCTOU Dayanıklılığı** | Düşük: Snapshot alma ile doğrulama arasındaki sürede yeni commit gelirse TOCTOU kilitlenmesine düşer. | Koşullu: Vakanın kendi commit SHA'sı değişmez; ancak commit sonrası gerçekleşen iptal ve politika pencerelerine duyarlıdır. | Yüksek (Tüm yazmalar bekletilir; ancak yazma kuyrukları kilitlenir). |
| **Açlık (Starvation) Riski** | **Yüksek Eşzamanlılıkta Belirgin;** Seri/düşük frekanslı yüklerde düşüktür. | **Azaltılmış Risk:** Her vaka kendi mühürlü durumuna göre doğrulanır; ancak zincir doğrulama gecikmeleri yönetilmelidir. | Düşük (Ancak sistem geneli yazma gecikmesi tavan yapar; liveness riski doğar). |
| **Operasyonel Uygulanabilirlik** | Seri ve düşük frekanslı akışlarda uygulanabilir; yüksek eşzamanlılıkta açlık riski taşır. | Paralel vaka akışında açlığı önlemek üzere önerilen aday mimari modeldir; ek kanıt zinciri karmaşıklığı getirir. | Yalnızca düşük trafikli tekil sistemlerde uygulanabilir; ağır liveness kaybı nedeniyle ölçeklenemez. |
| **Normatif Durum** | Kanonik metinlerdeki mevcut ifade (`CONTRADICTION_IDENTIFIED`). | Aday mimari revizyon önerisi (`REWORK_REQUIRED / NEEDS_ANALYSIS`). | Ağır liveness kaybı nedeniyle önerilmeyen alternatif. |

#### Vaka Commit ile Doğrulama Arasındaki 5 Kritik Güvenlik ve Tutarlılık Penceresi
Vaka bazlı mühürlü SHA modelinin kabul edilebilirliği, vaka commit'i ($T_1$) ile doğrulama ($T_2$) arasında açılan şu pencerelerin analizine bağlıdır:
1. **Anahtar ve Yetki İptal Penceresi (Revocation Window):** Vaka commit edildikten sonra ancak doğrulama tamamlanmadan önce vaka imzacısının anahtarı iptal edilirse, doğrulayıcı commit anındaki geçerliliği mi yoksa doğrulama anındaki güncel `key_registry` canlı durumunu mu esas alacaktır? (Kanonik kural: canlı iptal kontrolü şarttır).
2. **Defter Geri Sarma Penceresi (Rollback Window):** Defter commit'ten sonra ancak doğrulamadan önce eski bir snapshot'a geri yüklenirse, mühürlü SHA bağımsız dış güven çıpası olmadan manipülasyonu tek başına tespit edemez.
3. **Küresel Politika Değişim Penceresi (Global Policy Window):** Vaka commit edildikten sonra sistem genelinde bir güvenlik veya kabul politikası güncellenmişse, doğrulayıcının hangi politika sürümünü uygulayacağı deterministik olarak tanımlanmalıdır.
4. **Kanıt ve Merkle Zinciri Bütünlüğü Penceresi (Proof Chain Continuity):** Vaka commit'inin geçmiş bloklara olan Merkle bağı doğrulanmalı; geçmiş tarihçeden kopuk bağımsız commit mühürleri reddedilmelidir.
5. **Snapshot Atomicity ve SQLite Checkpoint Penceresi:** Snapshot alınırken canlı SQLite WAL dosyasında gerçekleşen `wal_checkpoint` veya concurrent write operasyonları snapshot dosyasında yarım yazma (torn page) riski doğurabilir; atomik `sqlite3_backup` API'si ve transaction sınırları şarttır.

---

### 4.2 F-006 & F-007: Süreç Yaşam Döngüsü, Pre-exec Bariyeri ve Sonlandırma Seçenekleri

#### A. Pre-exec Süreç Başlatma Bariyeri Seçenekleri (F-006)

| Kriter & Boyut | Seçenek 6A: Standart Python `preexec_fn` + Boru | Seçenek 6B: Minimal Async-Signal-Safe Fork Shim | Seçenek 6C: Harici Statik C Başlatıcı (`qit-launcher`) | Seçenek 6D: `posix_spawn` Dosya Eylemleri |
| :--- | :--- | :--- | :--- | :--- |
| **Async-Signal-Safety** | **Güvensiz:** Multithread Python ortamında allocator kilidi ve deadlock riski taşır. | **Güvenli:** Fork ile exec arasında yalnızca `read()`, `close()`, `execve()` gibi async-signal-safe çağrılar yapılır. | **Ayrık Başlatma:** Multithread Python bellek/allocator kilitlerinden ayrıktır; ancak ikili dosya girdi/ortam hijyeni denetimi gerektirir. | **Standart Başlatma:** POSIX standardı kernel başlatması; ancak boru bariyeri kuramadığından amaca yetersizdir. |
| **Boru Bariyeri Desteği** | Kolay uygulanır ancak Python çalışma zamanı kilitlerine duyarlıdır. | Çekirdek düzeyinde minimal kodla uygulanabilir. | C kodu içinde doğrudan bloklayıcı `read(pipe_fd)` ile uygulanır. | **Desteklenmez:** `posix_spawn` borudan okuma senkronizasyonunu desteklemez. |
| **Cgroup Delegasyon Uyumu** | Fork sonrası PID denetçiye gider; denetçi cgroup'a yazana kadar bekler. | Fork sonrası PID denetçiye gider; denetçi cgroup'a yazana kadar bekler. | Launcher PID'si veya launcher'ın çatalladığı solver PID'si cgroup'a yazılır. | Denetçi `posix_spawn` öncesi cgroup adımı ekleyemez (`clone3` desteği gerekir). |
| **Mimari Karmaşıklık** | Çok düşük (mevcut kod yapısı). | Düşük/Orta (özenli Python/C bağlayıcı). | Orta/Yüksek (ayrı C derleme, ikili dağıtım ve denetim gereksinimi). | Düşük (ancak bariyer hedefine yetersiz). |

#### B. Hedefli Sonlandırma ve DoS Önleme Seçenekleri (F-007)

| Kriter & Boyut | Seçenek 7A: Salt Hedefli `pidfd_send_signal` (Kanonik NORM-02) | Seçenek 7B: `cgroup.freeze` Ön-Dondurma Bariyeri (Aday Mitigasyon) | Seçenek 7C: Yaprak Cgroup İçin Kontrollü `cgroup.kill` İstisnası |
| :--- | :--- | :--- | :--- |
| **NORM-02 Uyumu** | **Tam Uyumlu:** Toplu sinyal ve `cgroup.kill` yasağına harfiyen uyar. | **Uyumlu:** Toplu imha yapmaz; sinyal öncesi çekirdek durumunu dondurur, hedefli pidfd'yi korur. | **Norm İhlali:** NORM-02'nin açık revizyonunu ve insan onayını gerektirir (`BLOCKED`). |
| **Fork-Bomb Yarış Dayanıklılığı** | **Sınırlı:** Hızlı fork/exit churn döngüsünde `pidfd_open` `ESRCH` alabilir; temizlik gecikebilir. | **Koşullu Yüksek:** Dondurma sonrası görevler durur; ancak aşağıdaki 6 şartın doğrulanması gerekir. | **Toplu İmha:** Yaprak cgroup süreçlerine çekirdekten toplu `SIGKILL` gönderir; cgroup dizinini tek çağrıda yok etmez. |
| **Sinyal Teslim Semantiği** | Normal `SIGTERM` / `SIGKILL` akışı. | `SIGKILL` dondurulmuş süreçte derhal uygulanır; ancak `SIGTERM` çözülene (`thaw`) kadar teslim edilemez. | Doğrudan çekirdek imhası (zarif kapanma / graceful shutdown şansı yoktur). |
| **Çekirdek Gereksinimi** | Linux 5.3+ (`pidfd_open`, `pidfd_send_signal`). | Linux 5.2+ cgroup v2 (`cgroup.freeze`, `cgroup.events`). | Linux 5.14+ cgroup v2 (`cgroup.kill`). |

#### `cgroup.freeze` Aday Mitigasyonunun 6 Teknik Ön Koşulu
`cgroup.freeze` mekanizması tek başına "TOCTOU'yu bitiren" kusursuz bir kalkan olarak görülemez; şu 6 teknik şartın doğrulanması zorunludur:
1. **`cgroup.events` `frozen 1` Teyidi:** `cgroup.freeze = 1` yazıldıktan sonra tüm görevlerin dondurulması zaman alabilir; `cgroup.events` içinde `frozen 1` görülmeden PID listesi güvenilir kabul edilemez.
2. **Dondurulmuş Görevlerin Çıkış Mekaniği:** `TASK_FROZEN` durumundaki süreçlerin çekirdek bellek ve kilit durumları izlenmelidir.
3. **Sinyal Teslim Semantiği:** Dondurulmuş süreç `SIGKILL` ile öldürülebilirken, `SIGTERM` gibi yakalanabilir sinyaller süreç çözülene (`thaw`) kadar teslim edilemez ve işlenemez.
4. **Freeze/Thaw Yarışları:** Zarif sonlandırma için cgroup çözüldüğünde (`thaw`), agresif fork-bomb döngüsü yeniden tetiklenebilir.
5. **Delegasyon ve Yetki Sınırları:** Ayrıcalıksız denetçi süreçlerinin `cgroup.freeze` arayüzüne yazma yetkisi cgroup v2 delegasyon kurallarıyla uyumlu olmalıdır.
6. **`cgroup.procs` Yeniden Kontrolü:** Sinyal iletimi sonrasında `cgroup.procs` dosyasının tekrar okunarak boşalma teyidinin (`populated == 0`) alınması zorunludur.

---

### 4.3 F-012: Dış Güven Çıpası (External Trust Anchor) Alternatifleri ve Rollback Sınırları

| Tasarım Kriteri | Seçenek 12A: Yerel İşletim Sistemi Durum Dosyası (Yetersiz Aday) | Seçenek 12B: Donanımsal TPM 2.0 NVRAM Monotonic Counter | Seçenek 12C: Harici Ağ Tabanlı WORM / Append-Only Audit Sunucusu | Seçenek 12D: RFC 3161 Kriptografik Zaman Damgası Sunucusu |
| :--- | :--- | :--- | :--- | :--- |
| **Rollback Etki Alanı Tecridi** | **YOK:** VM snapshot veya blok disk geri yüklemesinde defterle birlikte geri sarılır. | **Koşullu:** Fiziksel TPM'de tecrit tamdır; sanal TPM (vTPM) ortamlarında hipervizör snapshot'ı ile sayaç geri sarılabilir. | **Koşullu:** Uzak sunucunun ve kimlik etki alanının ana makineden tamamen bağımsız olmasına bağlıdır. | **YOK (Tek Başına):** Zaman damgası eski durumun varlığını ispatlar; sistemin eski duruma sarılmasını engellemez. |
| **Monotonluk Garantisi** | Yok (dosya içeriği geriye dönebilir). | Koşullu: `TPMA_NV_COUNTER` yalnızca artışa izin verir; ancak doğru yetki politikaları ve reset/clear koruması şarttır. | Koşullu: Append-only kütük yapısı, bağımsız sıra numarası ve dağıtık mutabakat gerektirir. | Yok (zaman damgası monoton sayaç değildir). |
| **Çevrimdışı (Offline) Çalışabilirlik** | Yerel disk I/O; ağ gerektirmez. | Yerel TPM veri yolu; ağ gerektirmez. Flash aşınma (wear-leveling) ve erişim kotaları yönetilmelidir. | **Çevrimdışı Çalışamaz:** Ağ kesintisinde liveness kaybı doğar veya fail-closed durur. | **Çevrimdışı Çalışamaz:** Uzak TSA sunucusuna sürekli erişim zorunludur. |
| **Tehdit Kapsamı ve Sınırları** | Rollback saldırılarına karşı tamamen savunmasızdır. | `TPMA_NV_COUNTER` tek başına tüm tehditleri çözmez; reset/clear, yetki atağı ve dictionary lockout yönetimi gerektirir. | Ağ gecikmesi, bağımsız kimlik yönetimi ve audit zincirleme doğrulaması gerektirir. | Tek başına çıpa olamaz; yalnızca tamamlayıcı zaman kanıtı sağlar. |
| **Normatif Hüküm** | **MİMARİ OLARAK YETERSİZ** (REWORK-05 kapsamında geri sarma koruması sağlamaz). | **ÖNERİLEN BİRİNCİL ADAY** (Fiziksel tekil sunucu kurulumları için şartlı aday). | **ÖNERİLEN İKİNCİL ADAY** (Bulut / sanallaştırılmış veri merkezleri için şartlı aday). | **TAMAMLAYICI UNSUR** (Tek başına dış çıpa olarak kabul edilemez). |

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
4. **Kurtarma (Recovery) Blokajı:** Çökme kurtarma mekanizmaları (`recovery`) katı biçimde **`BLOCKED`** durumundadır. Geçmiş taslaklarda tartışılan `qit-admin unlock-crash` prosedürü onaylanmış bir mekanizma olmayıp, kurtarma konusu ancak ileride **A5 kapısı** altında insan onayına sunulabilir.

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
| **Asimetrik Temizlik Kanıtı Kararı** | [`sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md`](../../sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md) | DEC-0023 (Asimetrik Ed25519 Temizlik Kanıtı ve Şema Güncellemesi). |
| **Sentetik Kanıt Kalıcılığı Kararı** | [`sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md`](../../sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md) | DEC-0024 (C5.2B Sentetik Kanıt Kalıcılığı ve İki Aşamalı Commit). |
| **Saf Doğrulayıcı Kabul Kararı** | [`sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md`](../../sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md) | DEC-0026 (M7A Saf Doğrulayıcılar Kabulü, Üretim Kilitli). |
| **Kimlik Bağlama Taslağı (Hassas Girdi)** | [`sources/decisions/DEC-0025-m3-wp7-durable-execution-identity-binding.md`](../../sources/decisions/DEC-0025-m3-wp7-durable-execution-identity-binding.md) | DEC-0025 (`DRAFT / PROPOSED — PENDING HUMAN REVIEW`; A1 kapsamında `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, işlenmemiştir). |

---
*Bu ek karar matrisi, QIT M3/WP7 bağımsız dış güvenlik denetimi hazırlık sürecinin ayrılmaz bir parçası olup, resmi insan onayı ve bağımsız denetim raporu sunulmadan yürürlüğe giremez.*
