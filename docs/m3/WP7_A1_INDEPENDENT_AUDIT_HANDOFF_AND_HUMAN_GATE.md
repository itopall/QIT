# WP7 A1 — Bağımsız Denetçi Kanıt İncelemesi ve Nihai İnsan Karar Kapısı (INDEPENDENT AUDIT HANDOFF & HUMAN GATE)

**Belge Kimliği:** `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_HUMAN_GATE.md`  
**Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Bağımsız Dış Güvenlik Denetimi ve İnsan Onayı Bekliyor — NO AUTO APPROVAL)  
**Tarih:** 2026-11-10  
**İlgili GitHub Issue:** [Issue #138](https://github.com/itopall/QIT/issues/138) (`[M3/WP7][A1] Bağımsız denetçi kanıt incelemesi ve nihai insan karar kapısı — NO AUTO APPROVAL`)  
**Temel Alınan Kaynaklar:** Issue #135, Issue #137; Draft PR #126, Draft PR #128, Draft PR #130, Draft PR #136; `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`, `docs/m3/WP7_A1_ORIGINAL_ACCEPTANCE_GAP_AUDIT.md`, `docs/m3/WP7_A1_FINDINGS_REGISTER.md`, `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`, `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md`, `docs/m3/WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md`, `DEC-0034` (`docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md`).  

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YETKİ KISITLARI VE DEĞİŞMEZ KİLİTLER BİLDİRİMİ (NO AUTO APPROVAL):**
> 1. **Yetki ve Amaç:** Kullanıcı 2026-11-10 tarihinde A1 için **bağımsız denetime ve nihai insan onay sürecine geçilmesini** istemiştir. Bu yetkilendirme; **A1'i otomatik olarak onaylama, bulguları kapatma, ampirik OS testlerini çalıştırma veya PR merge etme izni KESİNLİKLE DEĞİLDİR**.
> 2. **Sıfır Bağımsız Dış Denetim İddiası:** Bu belge veya kurum içi hiçbir yapay zekâ ajanının (ChatGPT, Codex, Claude, Antigravity) çalışması **bağımsız dış güvenlik denetiminin yapıldığı anlamına gelmez ve bu şekilde etiketlenemez**. Tüm ajan raporları ve test çıktıları katı biçimde `AGENT_REPORTED` statüsündedir. Gerçek bağımsız dış güvenlik denetimi durumu: **`INDEPENDENT_AUDIT_NOT_PERFORMED`**.
> 3. **A1 Karar Kapısı Durumu:** A1 mimari kapısı katı biçimde **`PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`** statüsündedir; bağımsız dış denetçi yazılı görüşü ve insan operatörün resmi kapı kararı olmadan A1 kabul edilemez veya kapatılamaz.
> 4. **A2–A5 Müstakil Yetkilendirme Yasağı:** A2 (Atılabilir Sentetik Test Ortamı Kurulumu), A3 (Test Harness ve Hata Enjeksiyon Araçları), A4 (Sentetik Uygulama ve Test İcrası) ve A5 (Üretim Kurtarma / Production Recovery) aşamaları **KESİNLİKLE YETKİLENDİRİLMEMİŞTİR (`NOT_AUTHORIZED`)**. İnsan operatörün A1 mimarisini şartlı kabul etmesi dahi A2'ye otomatik geçiş hakkı vermez; her aşama müstakil insan kararı ve ayrı bir PR gerektirir.
> 5. **M3 ve NORM-06 Değişmez Kilidi:** `M3` genel araştırma hattı ve `NORM-06` standardı katı biçimde **`BLOCKED`** durumundadır. A4 aşamasında atılabilir sentetik ortamda 35 ampirik OS testi koşturulup 35/35 tam PASS kanıtı toplanmadıkça bu kilit açılamaz.
> 6. **35 Ampirik İşletim Sistemi Testi Durumu:** PR-A (`NS-01–25`, 25 negatif güvenlik testi) ve PR-B (`OB-01–10`, 10 işletim sistemi sınır testi) kapsamındaki **35 testin tamamı `NOT_RUN` durumundadır**. Ajanlar tarafından raporlanan sentetik/mock birim testleri hiçbir şekilde işletim sistemi düzeyinde ampirik kanıt sayılamaz.
> 7. **Sistem Kurtarma (Recovery) Blokajı:** Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde **`BLOCKED`** durumundadır. Otomatik zaman aşımı veya operatörsüz çökme kurtarma yasağı yürürlüktedir.
> 8. **Bulgu Kilitleri:** `A1-F-006` durumu katı biçimde **`OPEN / BLOCKED`**; `A1-F-007` durumu katı biçimde **`OPEN / REWORK`** statüsündedir.
> 9. **Hassas Yerel Girdi Dokunulmazlığı:** `DEC-0025` yerel hassas girdisi ve gerçek yetkilendirme dosyaları **`UNVERIFIED_LOCAL_INPUT`** statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 10. **Sıfır Canlı Sistem Müdahalesi:** Gerçek işletim sistemi/çekirdek/systemd/cgroup/root/sudo/UID/GID/mount/ACL/worker ikilisi, clone3, SQLite şema migration, recovery ve otomatik PR merge mutlak olarak yasaktır. Çalışma korunan `/home/vest/QIT` ana ağacına dokunulmadan, izole worktree'de yürütülmüştür.

---

## 1. Sabitlenen Kanıt Paketi, Git Topolojisi ve Dal Zinciri Analizi

Bu bölüm; A1 karar paketini oluşturan mevcut Pull Request'lerin güncel HEAD SHA değerlerini, taban (base) dal zincirini, Draft durumlarını, ilgili kanonik dokümantasyon referanslarını ve depodaki dal sürümleri arasındaki yapısal farklılıkları tespit ve tescil eder.

### 1.1 İncelenen Pull Request Zinciri ve Commit Topolojisi

| PR No | PR Başlığı | Dal (Head Branch) | Hedef Dal (Base Branch) | Güncel Head SHA | Durum | İçerik ve Güvenlik Kapsamı |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **[#126](https://github.com/itopall/QIT/pull/126)** | `feat(m3-wp7): F-007 cgroup pids.max bütçelemesi ve pids.events telemetrisi (#123)` | `task/123-m3-wp7-f007-pids-budgeting` | `main` | `e8d435d650051933eb327c68dca9836e72d526a9` | **Draft (Open)** | F-007 dinamik `pids.max` formülü (`worker_threads + overhead + margin >= 2`), `pids.events.max` delta telemetrisi, 27 sentetik test (`AGENT_REPORTED`). |
| **[#128](https://github.com/itopall/QIT/pull/128)** | `feat(m3-wp7): A1-F-006 güvenli başlatma protokolü ve fail-closed durum makinesi soyutlaması (#123)` | `task/123-m3-wp7-f006-secure-launch` | `task/123-m3-wp7-f007-pids-budgeting` (PR #126) | `47422a853cc5ca9402790069f444a6b9589e8fda` | **Draft (Open)** | F-006 `SecureLaunchProtocol` soyut durum makinesi, 12 durum geçişi, `sync_pipe` bariyeri modellemesi, pre-admission crash kilitlenmesi. |
| **[#130](https://github.com/itopall/QIT/pull/130)** | `feat(m3-wp7): güvenli launcher entegrasyon arayüzü ve sentetik kontrat testleri (#129)` | `task/129-m3-wp7-f006-secure-launcher-interface` | `task/123-m3-wp7-f006-secure-launch` (PR #128) | `767ef61f544538bef944abeba066e5d8ac539fce` | **Draft (Open)** | `SecureLauncherLifecycleAdapter`, DEC-0034, mock escalation engeli, Issue #137 minimal REWORK düzeltmeleri: korumalı modda adapter yokluğunda fail-closed ret (`SecureLaunchRequiredError`), NORM-02 mutlak `cgroup.kill` ve `os.killpg` yasağının koşulsuz fail-closed doğrulaması (`ConfigValidationError` / `CgroupSecurityError`). |
| **[#136](https://github.com/itopall/QIT/pull/136)** | `docs(m3-wp7): orijinal A1 kabul kriterleri ile PR #126/#128/#130 kapsam farkı ve zorunlu düzeltme denetimi (#135)` | `task/135-m3-wp7-a1-original-acceptance-gap-audit` | `main` | `b4d94e91eb6818be8890cc29b6a669ed920b245f` | **Draft (Open)** | Issue #135 kapsamında orijinal A1 kabul kriterleri ile mevcut kod arasındaki fark analizi (`WP7_A1_ORIGINAL_ACCEPTANCE_GAP_AUDIT.md`), 4 minimal REWORK tanımı. |

```mermaid
gitGraph
   commit id: "2a95a30 (origin/main - PR #124)"
   branch "task/123-m3-wp7-f007-pids-budgeting (PR #126)"
   commit id: "e8d435d (PR #126 Head)"
   branch "task/123-m3-wp7-f006-secure-launch (PR #128)"
   commit id: "47422a8 (PR #128 Head)"
   branch "task/129-m3-wp7-f006-secure-launcher-interface (PR #130)"
   commit id: "767ef61 (PR #130 Head - NORM-02 Fix)"
   checkout "main"
   branch "task/135-m3-wp7-a1-original-acceptance-gap-audit (PR #136)"
   commit id: "b4d94e9 (PR #136 Head)"
```

### 1.2 Belge ve Branch Sürümlerinin Farklılığı ve Topoloji Açıklaması

Depodaki belgeler ve kodlar, merge edilmemiş farklı geliştirme dallarında (stacked branches) bulunmaktadır:
1. **`origin/main` (`2a95a30`):** Kanonik ana dalda A1 mimari paketleri (`WP7_A1_FINAL_DECISION_PACKAGE.md`, `WP7_A1_FINDINGS_REGISTER.md`, `WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`, `WP7_A1_ADVERSARIAL_REVIEW.md`, `WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md`) yer almaktadır. Ancak PR #126, #128, #130 ve #136 henüz `main`e merge **edilmemiştir**.
2. **PR #126 $\to$ PR #128 $\to$ PR #130 Doğrusal Kod Bağımlılık Zinciri:**
   - Kod değişiklikleri birbirini katmanlı olarak takip eder. PR #126 F-007 bütçelemesini getirir; PR #128 onun üzerine F-006 durum makinesini kurar; PR #130 ise her ikisinin üzerine adapter entegrasyonunu, DEC-0034 kararını ve Issue #137 ile onaylanan minimal REWORK kod düzeltmelerini ekler.
   - PR #130'un son commit'i `767ef61`, NORM-02 gereğince `allow_cgroup_kill=True` yapılandırmasını ve `cgroup.kill` yürütmesini koşulsuz fail-closed olarak engellemiştir.
3. **PR #136 Dokümantasyon Dalı:**
   - Orijinal kabul kriterleri denetim raporu (`WP7_A1_ORIGINAL_ACCEPTANCE_GAP_AUDIT.md`), `origin/main` üzerinden açılan `task/135-m3-wp7-a1-original-acceptance-gap-audit` dalında bulunmaktadır ve henüz `main`e birleştirilmemiştir.
4. **Merge Yasağı:**
   - Proje kuralları gereği ajanların PR merge etmesi (`gh pr merge`) kesinlikle yasaktır. Bu nedenle denetim paketi, unmerged draft branch'lerdeki en güncel head SHA'lar baz alınarak dondurulmuştur.

---

## 2. Bağımsız Güvenlik Denetçisi Karar Matrisi

Bu matris; A1 güvenlik mimarisinin tüm bileşenlerini (13 Güvenlik Bulgusu, 8 Mimari Karar, 12 Normatif Standart ve F-006/F-007 süreç yaşam döngüsü protokollerini) bağımsız denetçinin ve insan operatörün değerlendirmesine sunmak üzere yapılandırılmıştır.

> **Etiketleme Kuralı Bildirimi:**
> - Kod ve sentetik test sonuçları yalnızca yapay zekâ ajanları tarafından doğrulanıp raporlandığı için **`AGENT_REPORTED`** olarak etiketlenmiştir.
> - 35 ampirik negatif ve işletim sistemi sınır testi **`NOT_RUN`** olarak işaretlenmiştir.
> - Gerçek bağımsız dış denetçi incelemesi yapılmadığı için durum **`INDEPENDENT_AUDIT_NOT_PERFORMED`** olarak kaydedilmiştir.

---

### 2.1 Güvenlik Bulguları Karar Matrisi (`A1-F-001` .. `A1-F-013`)

| Bulgu Kimliği & Başlık | Mimari İddia (Architectural Claim) | Kanıtın Tam Kaynağı (Exact Source) | Kanıt Türü (Proof Type) | Kalan Açık Risk (Residual Risk) | Bağımsız Denetçi Sorusu (Auditor Question) | İnsan Karar Seçeneği (Human Option) | Hüküm / Durum (Status) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A1-F-001**<br>Ebeveyn Dizin & Paylaşımlı Mount Manipülasyonu | `root:root 0755` ebeveyn zinciri, defter/anahtar `0700`, systemd `InaccessiblePaths=/run/qit`, `TemporaryFileSystem=/dev/shm:ro`, `ProtectSystem=strict`, mount NS worker yetki aşımını engeller. | `WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`; `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 | Statik Mimari Tasarım (`AGENT_REPORTED`); Ampirik Testler (`OB-01, 02, 09, NS-25`) `NOT_RUN` | Çekirdek zafiyetleri, paylaşımlı POSIX dosya sistemleri, host umask/ACL konfigürasyon sürüklenmesi (drift). | Host ebeveyn zinciri ve systemd path kısıtlamaları, konteyner/VM olmadan worker dosya tahrifatını engellemekte yeterli midir? Ek LSM/AppArmor zorunlu mudur? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Tasarım var; ampirik OS kanıtı yok; `INDEPENDENT_AUDIT_NOT_PERFORMED`) |
| **A1-F-002**<br>Yerel Soket Üzerinden Kör İmza Orakılı | `qit-auth` Unix soketi `0660` (ebeveyn `0750`); `SO_PEERCRED` ile supervisor UID denetimi; tek kullanımlık `signing_nonce` ve defterde `PENDING` kaydı doğrulaması imza oraklı riskini engeller. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; `WP7_A1_ADVERSARIAL_REVIEW.md` §2.2 | Statik Mimari Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-04, 06`) `NOT_RUN` | Supervisor sürecinin bellek tahrifatında meşru formatta sahte imza talep edebilmesi. | `SO_PEERCRED` ötesinde, imza taleplerinin operatörce önceden imzalanmış oturum manifesti içermesi zorunlu olmalı mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Kör imza protokolü tasarımda; donanım HSM/TPM çıpası yok) |
| **A1-F-003**<br>Anahtar İptal Dağıtım Gecikmesi & Bayat İmzalar | Defterde atomik `key_registry` tablosu; bellek içi statik önbellek yasağı; her yetki doğrulamada canlı defter durumunun sorgulanması iptal gecikmesini sıfırlar. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; `WP7_SECURITY_TRACEABILITY_MATRIX.md` | Statik Mimari Tasarım (`AGENT_REPORTED`); Ampirik Testler (`NS-08, 10`) `NOT_RUN` | Defter erişilemez olduğunda bayat imzaların doğrulanamaması sonucu sistem kilitlenmesi (liveness DoS). | Tekil defter yapısında önbelleksiz sorguyla iptal gecikmesi sıfır kabul edilebilir mi? İptal anında aktif worker'ların zorla kapatılması şart mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Önbelleksiz kural tasarlandı; aktif oturum sonlandırma ampirik test bekler) |
| **A1-F-004**<br>SQLite WAL `-shm` Paylaşımlı Bellek Tahrifatı | Defter dizinine doğrudan erişim yasağı (`0700`); öncelikli model: izole Unix soket RPC servisi (`/run/qit/verifier/verifier.sock`); şartlı model: `sqlite3_backup` ile kilit altında snapshot alımı. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; `WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md` | Statik Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-03, NS-21, 22`) `NOT_RUN` | RPC modelinde doğrulama kuyruğu gecikmesi (backpressure); snapshot modelinde dosya kopyalama I/O yükü ve checkpoint yarışı. | SQLite WAL `-shm` paylaşımlı bellek yarışları nedeniyle Unix soket RPC servisi tek zorunlu model haline getirilmeli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(RPC tasarlandı; snapshot kopyalamadaki yarış riskleri açık) |
| **A1-F-005**<br>Snapshot Tazeliği & Tutarlılık Gecikmesi | Snapshot'ın commit SHA, monotonic sequence ID ve zaman damgasıyla imzalı manifest ile mühürlenmesi; canlı defter uyuşmazlığında fail-closed `SNAPSHOT_STALE_ERROR`. | `WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md` (PR #122); `WP7_A1_FINAL_...` §3 | Statik Tasarım (`AGENT_REPORTED`); Ampirik Testler (`NS-18, 20`) `NOT_RUN` | Canlı defter commit'i hızla ilerlerken snapshot doğrulayıcısının sürekli `SNAPSHOT_STALE_ERROR` alarak açlığa (starvation) düşmesi. | Zero-lag kuralı operasyonel kilitlenmeye yol açar mı? Mühürlü vaka SHA'sı tabanlı taze snapshot kabul edilmeli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Zero-lag starvation riski açık; PR #122 revizyon önerisi bekler) |
| **A1-F-006**<br>Cgroup v2 Delegasyon Kaçışı & Yetim Süreç | Systemd delegasyonu; `clone3(CLONE_INTO_CGROUP)` veya `sync_pipe` bariyeri; dinamik bütçe; çift yönlü boşalma (`populated==0` VE `cgroup.procs` boş); `rmdir` ile fiziksel silme; subreaper. | PR #128, PR #130 commit `767ef61`; `WP7_A1_F006_F007_...DESIGN.md`; DEC-0034 | Statik ve Sentetik Kontrat Testleri (358 sentetik test PASS, `AGENT_REPORTED`); Ampirik OS Testleri (`OB-07, NS-06, 07`) `NOT_RUN` | Canlı host ortamında `qit-launcher` ikilisinin C düzeyinde derlenmemiş olması; gerçek Linux pre-exec bariyerinin A4'e ertelenmesi. | `PR_SET_CHILD_SUBREAPER` mı yoksa izole PID namespace (`CLONE_NEWPID`) mi daha güvenilirdir? Canlı C binary olmadan A1 kabulü mümkün müdür? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **BLOCKED**<br>(Statü katı biçimde `OPEN / BLOCKED` muhafaza edilir; C launcher A4'e ertelidir) |
| **A1-F-007**<br>Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb DoS | Dinamik `pids.max` manifesto bütçesi (`>= 2`); aşımda `pids.events.max` delta telemetrisi; hedefli `pidfd_send_signal` (SIGTERM/SIGKILL); NORM-02 `cgroup.kill` yasağı korunumu; fail-closed kilit. | PR #126 (`e8d435d`), PR #130 commit `767ef61`; `WP7_A1_F006_F007_...DESIGN.md` | Sentetik Birim Testleri (27 test PASS, `AGENT_REPORTED`); Ampirik DoS Testleri (`NS-05, OB-10`) `NOT_RUN` | Aşırı hızlı fork/exit yarışlarında hedefli pidfd'nin yetişememesi sonucu yaprak cgroup'un temizlenemeyip sistemin `BLOCKED` kilitlenmesi (artık DoS). | NORM-02'nin mutlak `cgroup.kill` yasağı tavizsiz korunmalı mıdır, yoksa son çare (last resort) cgroup.kill istisnası insan kararıyla değerlendirilmeli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Statü katı biçimde `OPEN / REWORK` muhafaza edilir; ata dilim bütçesi ve canlı DoS ampirik test bekler) |
| **A1-F-008**<br>Çok İş Parçacıklı Ortamda FD Sızıntısı & SCM_RIGHTS | `posix_spawn_file_actions_addclose` ve `close_range(3, ~0, 0)`; seccomp cBPF ile `sendmsg/recvmsg` engeli; izole IPC/mount namespace; tek iş parçacıklı minimal launcher. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; `WP7_A1_ADVERSARIAL_REVIEW.md` §2.5 | Statik Mimari Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-05, NS-03`) `NOT_RUN` | CP-SAT ve OpenBLAS kütüphanelerinin iç iş parçacığı haberleşmesinde seccomp engellerinin beklenmeyen çökmelere yol açması riski. | Worker süreçlerinde `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması CP-SAT/OpenBLAS çalışma zamanını bozar mı? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Syscall filtresi tasarlandı; solver kütüphane uyumluluğu ampirik test bekler) |
| **A1-F-009**<br>Pre-Admission Çökme Penceresinde `BLOCKED_*` Kilitlenmesi | Pre-exec `sync_pipe` ile pencerenin mikrosaniyelere indirilmesi; çökmede fail-closed `BLOCKED_UNADMITTED_CRASH`; recovery kilidinin `BLOCKED` olması; otomatik yeniden başlatma yasağı. | PR #128, PR #130; `WP7_A1_FINAL_DECISION_PACKAGE.md` §3 | Sentetik Durum Makinesi Kontratı (`AGENT_REPORTED`); Ampirik Testler (`NS-13, 14, 15`) `NOT_RUN` | Fail-closed kilitlenme sonucunda sistemin operatör müdahalesine kadar yeni iş kabulünü durdurması (operasyonel liveness/kullanılabilirlik kaybı). | Pre-admission çökmede sistemin fail-closed kilitlenip insan operatörü beklemesi en yüksek güvenlik seviyesi için vazgeçilmez midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Fail-closed kilit kontratı tamam; operasyonel kurtarma protokolü A5'e ertelidir) |
| **A1-F-010**<br>Asimetrik Temizlik Kanıtı Üretimi & Defter Kilitlenmesi | Sıralı Temizlik: Çift yönlü boşalma $\to$ `rmdir` $\to$ `ENOENT` $\to$ `TrustedCleanupProof` $\to$ tekil atomik defter commit (`BEGIN IMMEDIATE`, `max_retries=0`). Post-cleanup çökmede `BLOCKED_UNCOMMITTED_CLEANUP`. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; DEC-0023 | Statik Protokol Tasarımı (`AGENT_REPORTED`); Ampirik Testler (`NS-04, 17, 24`) `NOT_RUN` | Fiziksel silme ile defter commit arasındaki pencerede meydana gelen çökmelerde sistemin kilitli kalması ve insan müdahalesi gerektirmesi. | Fiziksel cgroup silindikten sonra ancak commit öncesinde çöken sistemin otomatik replay yerine insan müdahalesine kilitlenmesi doğru mudur? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(Sıralı durum makinesi tamam; kilit açma prosedürü A5'e ertelidir) |
| **A1-F-011**<br>Konteynerize Ortamda Sabit `boot_id` & PID Reuse | Salt `/proc/sys/kernel/random/boot_id`'ye güvenilmemesi; tmpfs üzerinde 256-bit `instance_nonce` üretilip belleğe kilitlenmesi; tüm yetkilerin `boot_id + instance_nonce` ikilisine bağlanması. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; `WP7_A1_ADVERSARIAL_REVIEW.md` §2.8 | Statik Mimari Tasarım (`AGENT_REPORTED`); Ampirik Testler (`OB-08`) `NOT_RUN` | `/run` alanının yanlışlıkla kalıcı depolamaya bind-mount edilmesi durumunda nonce değişkenliğinin kaybolması. | Geçici dosya sistemindeki instance nonce, sanallaştırılmış/konteyner ortamlarda yeniden başlatma tespitinde mutlak güvence sağlar mı? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(İkili bağlama tasarlandı; ortam doğrulama ampirik test bekler) |
| **A1-F-012**<br>Yedekten Geri Yüklemede Rollback Tespiti & Dış Güven Çıpası | Defterde monoton sayaç (`monotonic_event_seq`); **Zorunlu Dış Güven Çıpası (External Trust Anchor) Önkoşulu:** SQLite dışı bağımsız donanımsal TPM 2.0 veya harici WORM audit log; uyuşmazlıkta fail-closed `BLOCKED_ROLLBACK_DETECTED`. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3; `WP7_A1_EXTERNAL_AUDIT_...` §3 (REWORK-05) | Statik Tehdit Analizi (`AGENT_REPORTED`); Ampirik Testler (`NS-23, OB-02`) `NOT_RUN` | Dış güven çıpasının veya operatör imza anahtarının fiziksel tahribatı durumunda geri yüklemenin kilitlenmesi. | Donanımsal TPM/NVRAM veya harici bağımsız imza sunucusu olmadan salt yerel disk mühürleri rollback tespitinde yeterli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK**<br>(External Trust Anchor zorunluluğu tespit edildi; henüz uygulanmadı, açık BLOCKER) |
| **A1-F-013**<br>Ampirik OS Sınırı & Yetenek Kanıtı Yokluğu | İkili Eksen Yaklaşımı: A1 mimari tasarım kapısıdır (mitigasyon planları, kontratlar, karar matrisi); ampirik OS testleri (35 test) A2/A4 yetkili aşamalarına ertelenir; testler koşulmadan NORM-06 ve M3 KESİNLİKLE `BLOCKED` kalır. | `WP7_A1_FINAL_DECISION_PACKAGE.md` §3, §7; `WP7_A1_ORIGINAL_ACCEPTANCE_GAP_AUDIT.md` §2 | Metodolojik Çerçeve ve İzlenebilirlik Analizi (`AGENT_REPORTED`); 35 Ampirik OS Testi `NOT_RUN` | Kağıt üzerindeki mimari tasarımın Linux çekirdeğinin belirli sürümlerinde beklenmeyen davranış sergilemesi riski. | Ampirik test kanıtının A4 aşamasına ertelenmesi ve A1'de yalnızca mimari kontratların incelenmesi kabul edilebilir bir güvenlik mühendisliği pratiği midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **BLOCKED**<br>(35 test `NOT_RUN`; M3/NORM-06 katı `BLOCKED`; A1 için şartlı inceleme konusu) |

---

### 2.2 Mimari Kararlar Karar Matrisi (`C-01` .. `C-08`)

| Karar Kimliği & Başlık | İncelenen Tasarım İddiası (Design Claim) | Kanıt Kaynağı (Source) | Kanıt Türü | Kalan Açık Risk | Bağımsız Denetçi Sorusu | İnsan Karar Seçeneği | Hüküm / Durum |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C-01**<br>Yetki Alanı & Hesap Ayrımı | 5 ayrı servis hesabı (`auth`, `ledger`, `supervisor`, `verifier`, `worker`), ortak grup yokluğu, `NoNewPrivs=true`, root ebeveyn zinciri yetki yükseltmesini engeller. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.1; `WP7_A1_FINAL_...` §2 | Statik Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-01, 09`) `NOT_RUN` | Ortak üst dizinde izin bozulması (`rename/unlink` saldırıları) veya gevşek umask sızıntısı. | Konteyner veya MicroVM olmadan salt Linux DAC + systemd path kısıtları yetki ayrımı için yeterli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Tasarım Seviyesi) / REWORK_REQUIRED (Ampirik OS Kanıtı)** |
| **C-02**<br>İmzalayıcı & Anahtar İzolasyonu | `qit-auth` Ed25519 özel anahtarına salt-okunur erişim (`0400`), Unix soket `0660`, `SO_PEERCRED` ile çağıran UID doğrulaması anahtar güvenliğini sağlar. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.2; `WP7_A1_FINAL_...` §2 | Statik Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-04, 06, NS-08..10`) `NOT_RUN` | Supervisor bellek seviyesinde ele geçirilirse `qit-auth` servisine meşru istekler göndererek imza oraklı oluşturabilir. | Kör imza saldırılarına karşı tek kullanımlık operatör onay belirteçleri zorunlu olmalı mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Protokol) / REWORK_REQUIRED (Orakıl Önleme Kanıtı)** |
| **C-03**<br>Defter Yazıcısı & Doğrulayıcı Ayrımı | SQLite WAL modunda `qit-verifier` salt-okunur modda çalışır; öncelikli model Unix soket RPC servisi, şartlı model mühürlü snapshot'tır; defter bütünlüğü korunur. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.3; `WP7_A1_FINAL_...` §2 | Statik Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-02, 03, NS-18..23`) `NOT_RUN` | `-shm` paylaşımlı bellek yarışları; checkpoint sırasında okuma kilitlerinin yazıcıyı `SQLITE_BUSY` ile durdurması. | SQLite WAL yapısında canlı dosyalara `mode=ro` erişimi yerine izole Unix soket RPC tek zorunlu standart yapılmalı mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (RPC Mimarisi) / REWORK_REQUIRED (Snapshot WAL Riskleri)** |
| **C-04**<br>Denetçi, İşçi & Cgroup Yönetimi | Cgroup v2 alt ağaç delegasyonu, dinamik `pids.max`, `sync_pipe`/`clone3` pre-admission, hedefli `pidfd`, çift yönlü boşalma ve `rmdir` deterministik temizlik sağlar. | PR #126, #128, #130 commit `767ef61`; `WP7_A1_F006_F007_...DESIGN.md` | Sentetik Kontrat Testleri (358 test PASS, `AGENT_REPORTED`); Ampirik Testler (`OB-07, 10, NS-05..07`) `NOT_RUN` | Dinamik bütçe aşımında hızlı fork/exit yarışlarının hedefli pidfd sonlandırmasını geciktirmesi; yaprak temizliğinin kilitlenmesi. | Hedefli pidfd sinyallemesinin başarısız olduğu durumlarda son çare (last resort) cgroup.kill istisnası normatif olarak değerlendirilmeli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Sentetik Kontrat) / BLOCKED_DEFERRED (Canlı C Launcher & OS DoS)** |
| **C-05**<br>Süreçler Arası İletişim & FD Disiplini | `posix_spawn_file_actions_addclose`, `close_range(3, ~0, 0)`, seccomp cBPF ile `sendmsg/recvmsg` engeli ayrıcalıklı tanıtıcı sızıntısını ve SCM_RIGHTS kaçakçılığını önler. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.5; `WP7_A1_FINAL_...` §2 | Statik Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-04, 05, NS-03, 04`) `NOT_RUN` | Çok iş parçacıklı supervisor süreçlerinde `fork`/`exec` arasındaki mikrosaniyelik pencerede tanıtıcı mirası riski. | `close_range` çağrısının çekirdek sürüm bağımlılığı nasıl doğrulanmalı ve yedek savunma katmanı ne olmalıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Tasarım) / NOT_PROVEN (Ampirik Tanıtıcı Dökümü Yok)** |
| **C-06**<br>Yetki Yaşam Döngüsü & Atomiklik | İki evreli başlatma (`BEGIN IMMEDIATE`), `spawn_intent_committed = TRUE` niyet kaydı ve pre-admission çökmede `BLOCKED_UNADMITTED_CRASH` tutarlılığı korur. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.6; `WP7_A1_FINAL_...` §2 | Sentetik Kontrat Testleri (`AGENT_REPORTED`); Ampirik Testler (`NS-12..16, OB-08`) `NOT_RUN` | Saldırganın sürekli pre-admission çökme enjekte ederek sistemi kalıcı `BLOCKED_*` kilitlenmesine sürüklemesi (operasyonel kullanılabilirlik kaybı). | Operatör müdahalesi gerektiren `BLOCKED_*` kilitlenmelerinde insan hatasını önleyecek atomik konsol protokolü nasıl kurgulanmalıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Kontrat Seviyesi) / REWORK_REQUIRED (Operasyonel Kurtarma Tasarımı)** |
| **C-07**<br>Temizlik Kanıtı, Tüketim & İptal | Çift yönlü boşalma teyidi, `rmdir` $\to$ `ENOENT` fiziksel silme ve tek kullanımlık kanıtın (`proof_id, proof_nonce`) atomik tüketimi güvenli temizliği garanti eder. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.7; `WP7_A1_FINAL_...` §2; DEC-0023 | Statik Protokol ve Sentetik Birim Testleri (`AGENT_REPORTED`); Ampirik Testler (`NS-04, 07, 17, 24`) `NOT_RUN` | Fiziksel cgroup silindikten sonra ancak defter commit öncesinde sistem çökerse vakanın defterde `RUNNING` takılı kalması. | Temizlik kanıtını üreten supervisor ile tüketen defter arasındaki doğrulama zinciri sahte kanıt üretimini nasıl engeller? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Protokol) / REWORK_REQUIRED (Post-cleanup Çökme Kurtarma Taslağı)** |
| **C-08**<br>Yeniden Başlatma, İptal, Yedek & Geçiş | Yeniden başlatmada eski oturum yetkilerinin geçersizliği, `instance_nonce + boot_id` ikili bağlaması ve şema migration yasağı sistem bütünlüğünü korur. | `WP7_A1_ADVERSARIAL_REVIEW.md` §2.8; `WP7_A1_FINAL_...` §2 | Statik Analiz (`AGENT_REPORTED`); Ampirik Testler (`OB-08, 10, NS-10, 23`) `NOT_RUN` | Konteynerize ortamlarda sabit `boot_id` nedeniyle PID geri dönüşümü (PID reuse); donanımsal dış güven çıpası olmadan rollback saldırısı. | Kalıcı depolamada saklanan bağımsız sistem rastgele değeri (instance UUID) veya donanımsal TPM çıpası zorunlu tutulmalı mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **REWORK_REQUIRED (External Trust Anchor Eksikliği / BLOCKER-04)** |

---

### 2.3 Normatif Güvenlik Standartları Karar Matrisi (`NORM-01` .. `NORM-12`)

| Norm Kimliği & Başlık | Normatif Zorunluluk (Normative Rule) | Kanıtın Tam Kaynağı (Source) | Kanıt Türü | Kalan Açık Risk | Bağımsız Denetçi Sorusu | İnsan Karar Seçeneği | Hüküm / Durum |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **NORM-01**<br>Pre-Spawn Intent Persistence | Süreç spawn edilmeden önce `spawn_intent_committed = TRUE` deftere commit edilmelidir; yetim kalan vaka `MAY_HAVE_SPAWNED` muamelesi görür. | PR #128, PR #130 commit `767ef61`; `secure_launch_protocol.py` (`47422a8`); `QIT_M3_WP7_TASK_07C_2_...` §3.2 | Sentetik Kontrat Testleri (`AGENT_REPORTED`); Ampirik Testler (`FC01-M1`) `NOT_RUN` | A1'de arayüz ve mock seviyesindedir (`TrustedLedgerAdapter`); canlı SQLite dayanıklı defter entegrasyonu A2+'ya ertelenmiştir. | Soyut mock kontratı, gerçek SQLite commit dayanıklılığı olmadan A1 mimari kapısı için yeterli kabul edilebilir mi? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Kontrat Seviyesi) / BLOCKED_DEFERRED (Canlı SQLite Commit Ertelendi)** |
| **NORM-02**<br>Hedefli PIDFD Sinyalleme & `cgroup.kill` Yasağı | Sinyal iletimi münhasıran doğrulanmış `pidfd` ve `starttime` eşleşmesiyle yapılır. `cgroup.kill` ve `os.killpg` mutlak yasaktır (Sürüm 1). | PR #130 commit `767ef61`; `cgroup_lifecycle_guard.py`; DEC-0034; `QIT_M3_WP7_TASK_07C_2_...` §3.2 | Statik Kod Analizi ve Sentetik Regresyon Testleri (6 yeni test, commit `767ef61`, `AGENT_REPORTED`); Ampirik Testler (`OB-10, FC02-M1, M2`) `NOT_RUN` | PR #130 commit `767ef61` ile korumalı modda `allow_cgroup_kill=True` yapılandırması `ConfigValidationError`, `cgroup.kill` ise `CgroupSecurityError` ile koşulsuz fail-closed engellenmiştir. Açık risk: Aşırı fork-bomb altında hedefli pidfd tükenirse sistem fail-closed `BLOCKED` kilitlenir. | NORM-02 yasağı tavizsiz korunarak DoS kilitlenmesi göze alınmalı mıdır, yoksa son çare için yaprak cgroup istisnası açılmalı mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Sentetik Kod & Kontrat Düzeyi — Koşulsuz Fail-Closed Kanıtlandı)** |
| **NORM-03**<br>Reliable Cgroup Identity Acquisition | Cgroup kimliği açık bir `dirfd` (`O_PATH`) üzerinden `(boot_id, mount_id, cgroup_ino, nonce)` tuple'ı ile mühürlenmeli; ABA denetimi yapılmalıdır. | PR #128, PR #130 commit `767ef61`; `secure_launcher_adapter.py`; `QIT_M3_WP7_TASK_07C_2_...` §8.2 | Sentetik Kontrat Testleri (`IdentityABADetectedError`, `AGENT_REPORTED`); Ampirik Testler (`TB02-M2`) `NOT_RUN` | Sentetik seviyede doğrulanmıştır; canlı Linux cgroupfs mount namespace etkileşimi A4'e ertelenmiştir. | Cgroup kimlik pinleme tuple'ı (`boot_id, mount_id, ino, nonce`), dosya sistemi yeniden bağlamalarında tam güvence sağlar mı? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Sentetik Kontrat Seviyesi)** |
| **NORM-04**<br>Lineage Indeterminacy Acknowledgment | Boş bir cgroup'un kabul öncesi (pre-admission) torun süreçlerin yokluğunu kanıtlamayacağı formel olarak kabul edilir. | PR #128; `WP7_A1_F006_F007_...DESIGN.md` L38; `QIT_M3_WP7_TASK_07C_2_...` §7.2 | Mimari Formel Belge Kanıtı (`AGENT_REPORTED`) | Kağıt üzerindeki kabulün, operatörlerin yanlışlıkla boş cgroup'u temiz sanmasını engellemesi için arayüzde katı kilit gerektirmesi. | Boş cgroup'un temizlik kanıtı sayılmaması ilkesi tüm harici orkestrasyon araçlarına tam olarak aktarılmış mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Formel Mimari Tasarım)** |
| **NORM-05**<br>Pre-Admission Crash Interlock | Cgroup kabulü gerçekleşmeden önce ($T_{\text{admitted}}$ öncesi) meydana gelen her çökmede sistem fail-closed `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenir; otomatik kurtarma yasaktır. | PR #128, PR #130; `secure_launch_protocol.py`; `QIT_M3_WP7_TASK_07C_2_...` §7.3 | Sentetik Durum Makinesi Testleri (`BlockedUnadmittedCrashError`, `AGENT_REPORTED`); Ampirik Testler (`TB02-M1`) `NOT_RUN` | Sistem kalıcı `BLOCKED` durumunda kilitlenir; meşru iş akışı operatör onayına kadar durur. | Pre-admission çökmelerde otomatik temizliğin yasaklanıp insan onayına kilitlenmesi güvenlik bütünlüğü için şart mıdır? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Kontrat Seviyesi)** |
| **NORM-06**<br>OS Trust Boundary Prerequisite | Dayanıklı temizlik kanıtı üretimi için ayrıcalıklı işletim sistemi yetki ayrımı (ayrı UID, mount namespace veya bağımsız daemon) zorunludur. In-process Python mekanizmaları reddedilir. | `WP7_A1_FINAL_DECISION_PACKAGE.md` L321–333; `QIT_M3_WP7_TASK_07C_2_...` §5 | Statik İlke Kararı; Ampirik OS Testleri (`OB-01..10, NS-01..25`) `NOT_RUN` | Mevcut ortamda bağımsız OS ayrımı ve 35 OS testi henüz tamamlanmadığı için NORM-06 standardı kapatılamaz (`BLOCKED`). | A1 aşamasında NORM-06 standardının `BLOCKED` tutulup ampirik kanıtın A4'e ertelenmesi metodolojik olarak onaylanabilir mi? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **BLOCKED**<br>(Standart katı biçimde `BLOCKED` muhafaza edilir; 35 ampirik OS testi `NOT_RUN`) |
| **NORM-07**<br>Fail-Closed Unverified Cleanup Interlock | Doğrulanmış işletim sistemi sınırı yokluğunda çökme kurtarma `BLOCKED_UNVERIFIED_CLEANUP` tetikler. `rmdir` için çift yönlü boşalma (`populated==0` VE `cgroup.procs` boş) ve `ENOENT` kesinleşmesi şarttır. | PR #126, PR #128, PR #130; `cgroup_lifecycle_guard.py` L1657; `WP7_A1_FINAL_...` §3; `QIT_M3_WP7_TASK_07C_2_...` §6.3 | Sentetik Birim Testleri (`AGENT_REPORTED`); Ampirik Testler (`TB01-M1`) `NOT_RUN` | Canlı çekirdekte `rmdir` ile `populated==0` arasındaki yarış durumları; fiziksel silme teyidi gecikmesi. | Çift yönlü boşalma teyidi olmadan üretilen temizlik kanıtlarının mutlak hükümsüz sayılması ilkesi yeterli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Sentetik Kontrat Seviyesi)** |
| **NORM-08**<br>Monotonic State Integrity & Zero Retries | `max_retries = 0` ilkesi katıdır. Çöken, yetim kalan hiçbir vaka asla `PENDING` durumuna döndürülemez veya otomatik olarak yeniden çalıştırılamaz. | PR #128, PR #130; `secure_launch_protocol.py`; `QIT_M3_WP7_TASK_07C_2_...` §10 | Sentetik Durum Makinesi Kontratı (`AGENT_REPORTED`) | Hatalı veya geçici arızalarda işlerin tekrar denenememesi nedeniyle operasyonel verim kaybı. | Görev-kritik güvenlik mimarisinde sıfır otomatik tekrar (`max_retries=0`) ilkesi operasyonel olarak sürdürülebilir midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Kontrat Seviyesi)** |
| **NORM-09**<br>Authoritative Proof Persistence | Temizlik kanıtları `cleanup_proofs` ilişkisel tablosuna kaydedilmelidir. | `QIT_M3_WP7_TASK_07C_2_...` §9.1; `WP7_A1_FINAL_...` §3 | Şema Tasarımı ve Mock Harness (`TB01-M2`, `AGENT_REPORTED`) | A1 aşamasında SQLite şema migration'ı yasaktır (`NOT_AUTHORIZED`); kalıcı şema uygulaması A2+'ya ertelenmiştir. | Veritabanı şema geçişi yapılmadan salt şema tasarımıyla A1 mimari kapısı şartlı kabul edilebilir mi? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Şema Tasarımı) / BLOCKED_DEFERRED (Canlı DB Migration Ertelendi)** |
| **NORM-10**<br>Atomic Proof Consumption | Her temizlik kanıtı tek seferlik `consumed_cleanups` tablosunda atomik `BEGIN IMMEDIATE` ile tüketilir; mükerrer sunumda `ConflictingLedgerError`. | `QIT_M3_WP7_TASK_07C_2_...` §9.2; `WP7_A1_FINAL_...` §3 | Şema Tasarımı ve Mock Harness (`TB01-M3`, `AGENT_REPORTED`) | Süreçler arası ve yeniden başlatma durumlarında dayanıklı tüketim garantisi canlı SQLite entegrasyonu bekler. | Tek kullanımlık token tüketiminin defter işlem atomikliği ile bağlanması replay saldırılarını tamamen engeller mi? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Şema Tasarımı) / BLOCKED_DEFERRED (Canlı Entegrasyon Ertelendi)** |
| **NORM-11**<br>Atomic Token Co-preservation | Yetkilendirme token tüketimi (`consumed_authorizations`) hiçbir çökme kurtarmasıyla atlatılamaz. | PR #128, PR #130; `secure_launcher_adapter.py` (`_CONSUMED_RECEIPT_REGISTRY`); `QIT_M3_WP7_TASK_07C_2_...` §10 | Sentetik Aynı-Süreç Bellek Kümesi Testi (`AGENT_REPORTED`) | Süreç içi bellek kümesi (`set[str]`) tek süreçte geçerlidir; yeniden başlatma (restart) veya cross-process replay koruması A2+'ya ertelidir. | Dayanıklı SQLite token tablosu kurulana kadar bellek içi token seti tasarımı A1 şartlı kabulü için yeterli midir? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **NOT_PROVEN / BLOCKED_DEFERRED (Dayanıklı Tüketim Ertelendi) / PASS (Aynı-Süreç Sentetik)** |
| **NORM-12**<br>Production In-Band Automated Recovery Prohibition | Canlı sistemde bant-içi otomatik çökme kurtarma tamamen devre dışıdır; recovery katı biçimde `RECOVERY_BLOCKED` statüsündedir; müdahale münhasıran A5 kapısına tabidir. | PR #126, #128, #130; `secure_launch_protocol.py`; `QIT_M3_WP7_TASK_07C_2_...` §10 | Statik Kod Analizi (`AGENT_REPORTED`) | Operatör müdahalesi olmadan sistemin çöken vakaları kendi kendine toparlayamaması. | Otomatik çökme kurtarmanın tamamen yasaklanması güvenlik mimarisinin katı fail-closed felsefesiyle tam uyumlu mudur? | `[ ] REWORK_A1`<br>`[ ] APPROVE_A1_CONDITIONALLY`<br>`[ ] REJECT_A1` | **PASS_WITH_EVIDENCE (Statik Kod Seviyesi)** |

---

### 2.4 A1-F-006 ve A1-F-007 Süreç Yaşam Döngüsü ve Başlatma Protokolü Özel İnceleme Matrisi

| Alan | A1-F-006 (Pre-Admission Popen Gap & Cgroup Lifecycle) | A1-F-007 (Dinamik PIDs Bütçesi, Telemetri & Fork-Bomb DoS) |
| :--- | :--- | :--- |
| **Temel Zafiyet / Risk Tanımı** | `subprocess.Popen` çağrısı ile sürecin PID'sinin `cgroup.procs` dosyasına yazılması arasındaki savunmasız pencerede (`window of vulnerability`), sürecin cgroup kısıtları (CPU, bellek, pids) olmaksızın serbest Python/çözücü kodu yürütebilmesi (`VULNERABLE_NON_ATOMIC_POPEN`). | Mutlak `cgroup.kill` yasağı (NORM-02) altında kötü niyetli veya kontrolden çıkmış iş yükünün hızla alt süreçler türeterek (`fork bomb`) hedefli pidfd sonlandırma mekanizmasını aşması ve sistemi kalıcı kilitlenmeye (`BLOCKED_UNVERIFIED_CLEANUP`) sürüklemesi. |
| **Kanonik Teknik Çözüm Tasarımı** | 1. **Birincil Uygulanabilir Tercih:** `qit-launcher` statik minimal C başlatıcısı + iki evreli `sync_pipe` bariyeri (`DEC-0034`). Host ortamında ön-kabul talimatı yürüttüğü gerçeği dürüstçe belgelenmiş; ancak kabul öncesinde **sıfır Python/çözücü kodu** yürütülür.<br>2. **İleri Hedef Adayı:** Çekirdek atomik yerleşimi `clone3(CLONE_INTO_CGROUP)`.<br>3. **Kesinlikle Yasaklananlar:** Standart Python `preexec_fn` ve legacy güvensiz `Popen` fallback'i. | 1. **Dinamik Bütçe Formülü:** $\text{pids.max} = \text{threads} + \text{runtime\_overhead} + \text{margin} \ge 2$. Sabit `pids.max = 1` kesinlikle reddedilir.<br>2. **Telemetri İzleme:** Çekirdek `pids.events.max` sayaç delta takibi ($\Delta M = M_{\text{post}} - M_{\text{pre}} > 0$).<br>3. **NORM-02 Korunumu:** Hedefli `pidfd_send_signal` ile sıralı sonlandırma; fail-closed circuit breaker. |
| **Uygulanan Kod ve PR'lar** | - **PR #128:** `secure_launch_protocol.py` (12 durumlu durum makinesi, `sync_pipe` protokolü, `StateTransitionValidator`).<br>- **PR #130:** `secure_launcher_adapter.py`, `DEC-0034`, mock escalation engeli (`MockBackendEscalationError`).<br>- **Issue #137 REWORK (Commit `767ef61`):** Korumalı yürütme modunda adapter yokluğu fail-closed durdurulur (`SecureLaunchRequiredError`); legacy `Popen`'a sessiz kaçış engellenmiştir. | - **PR #126:** `experiments/m3/cgroup_lifecycle_guard.py` içinde `compute_pids_budget`, `read_cgroup_pids_events`, delta telemetrisi.<br>- **Sentetik Testler:** 27 hedefli regresyon testi (`test_f007_pids_budgeting.py`).<br>- **PR #130 Commit `767ef61`:** Korumalı modda `allow_cgroup_kill=True` yapılandırması `ConfigValidationError`, `cgroup.kill` ise `CgroupSecurityError` ile koşulsuz engellenmiştir. |
| **Kanıt Düzeyi ve Test Kanıtları** | **Sentetik Kontrat Düzeyi (AGENT_REPORTED):**<br>- WP7 çekirdek test paketi (358 test PASS in 1.21s).<br>- Gerçek C launcher ikilisi derlenmemiştir; mock backend üretim yetkili değildir.<br>- Ampirik OS testleri (`OB-07, NS-06, 07`) **`NOT_RUN`**. | **Sentetik Yaprak Düzeyi (AGENT_REPORTED):**<br>- 27 sentetik bütçe ve telemetri testi PASS.<br>- Ata dilim (ancestor slice) bütçelemesi uygulanmamıştır.<br>- Canlı ampirik fork-bomb testleri (`NS-05, OB-10`) **`NOT_RUN`**. |
| **Kalan Açık Risk** | Canlı sistemde C launcher derlenene ve A4 test harness ile doğrulanana kadar pre-admission yürütme bariyeri ampirik olarak kanıtlanamaz. | Aşırı hızlı fork yarışlarında hedefli pidfd yetersiz kalırsa sistemin fail-closed kilitlenerek iş göremez hale gelmesi (artık liveness DoS riski). |
| **Bağımsız Denetçi Karar Sorusu** | `clone3` desteği olmayan çekirdeklerde `sync_pipe` geri çekilme bariyeri ve minimal statik C launcher mimarisi, A2 sentetik ortam kurulumuna geçiş için yeterli midir? | NORM-02'nin mutlak `cgroup.kill` yasağı tavizsiz sürdürülmeli midir; yoksa circuit breaker kilitlenmelerinde son çare (last resort) olarak kontrollü cgroup.kill istisnası tanınmalı mıdır? |
| **A1 Karar Statüsü** | **`OPEN / BLOCKED`** (Kapatılamaz; canlı launcher A4'e ertelidir) | **`OPEN / REWORK`** (Kapatılamaz; ata dilim ve canlı DoS ampirik test bekler) |

---

## 3. Bağımsız Dış Güvenlik Denetçisi İnceleme ve Başvuru Paketi

Bu bölüm, resmi bağımsız denetim kuruluşu veya harici güvenlik uzmanı tarafından doldurulmak üzere hazırlanmış tarafsız başvuru ve değerlendirme çerçevesidir.

### 3.1 Çıkar Çatışması ve Bağımsızlık Beyanı Formu (Doldurulabilir Boş Şablon)

*Not: Aşağıdaki alanlar bağımsız dış denetçi tarafından doldurulmalıdır; hiçbir yapay zekâ ajanı bu alanları dolduramaz veya uyduramaz.*

```markdown
================================================================================
          BAĞIMSIZ GÜVENLİK DENETÇİSİ ÇIKAR ÇATIŞMASI VE BAĞIMSIZLIK BEYANI
================================================================================

1. DENETÇİ VE KURUM BİLGİLERİ:
   - Denetçi Adı ve Soyadı      : _____________________________________________
   - Kurum / Şirket Unvanı      : _____________________________________________
   - Resmi Görev / Pozisyon     : _____________________________________________
   - İletişim / E-posta         : _____________________________________________
   - Web Sitesi / Akreditasyon  : _____________________________________________
   - Denetim Tarihi             : _____________________________________________
   - İncelenen Git Commit SHA   : _____________________________________________

2. BEYAN METNİ:
   QIT projesinin M3/WP7 A1 Güvenlik Mimarisi Karar Paketi'ni inceleyen bağımsız dış
   güvenlik denetçisi olarak;
   a) QIT yazılım kodunun veya güvenlik mimarisinin tasarımında, geliştirilmesinde,
      kodlanmasında veya iç testlerinde hiçbir rol almadığımı,
   b) QIT proje ekibi, yöneticileri veya bağlı kuruluşları ile denetim bağımsızlığını
      veya tarafsızlığını zedeleyecek doğrudan ya da dolaylı herhangi bir finansal,
      kişisel veya kurumsal çıkar çatışmam bulunmadığını,
   c) Değerlendirmemi tamamen bağımsız, tarafsız ve uluslararası bilgi güvenliği
      mühendisliği (ISO/IEC 27001, Common Criteria, NIST SP 800-serisi) ilkelerine
      uygun olarak gerçekleştirdiğimi beyan ederim.

3. İMZA VE DOĞRULAMA KANITI:
   - Denetçi Islak/Dijital İmza : _____________________________________________
   - Kriptografik PGP/SSH İmzası: _____________________________________________
   - PGP Key ID / Fingerprint   : _____________________________________________
   - Rapor Doğrulama URL/Hash'i : _____________________________________________
================================================================================
```

### 3.2 Denetçi Değerlendirme Rubriği ve Rapor Kabul Kriterleri

Harici denetim raporunun geçerli bir denetim kanıtı sayılabilmesi için aşağıdaki kriterleri karşılaması şarttır:
1. **Kurumsal Antet ve Kimlik:** Rapor, denetimi yürüten bağımsız kuruluşun antetli kağıdında veya doğrulanabilir PGP imzasıyla sunulmalıdır.
2. **Kapsam Bütünlüğü:** Rapor, bu belgedeki 13 güvenlik bulgusunu (`A1-F-001` .. `A1-F-013`), 8 mimari kararı (`C-01` .. `C-08`), 12 normatif standardı (`NORM-01` .. `NORM-12`) ve Bölüm 2'deki hedef soruları gerekçeli olarak değerlendirmelidir.
3. **Net Tavsiye Hükmü:** Rapor aşağıdaki üç tavsiye hükmünden kesin olarak birini içermelidir:
   - `RECOMMEND_APPROVAL_CONDITIONALLY`: A1 mimari tasarımı A2 sentetik ortam kurulumuna geçiş için uygundur; belirtilen şartlar A2/A4'te doğrulanmalıdır.
   - `RECOMMEND_REWORK`: Belirtilen mimari alanlarda revizyon yapılmadan A2'ye geçilemez.
   - `RECOMMEND_REJECTION`: Seçenek 1 mimarisi temelden güvensizdir; alternatif mimari (MicroVM/Konteyner) zorunludur.
4. **Yapay Zekâ Beyanı Yasağı:** Hiçbir yapay zekâ modelinin (LLM) çıktısı bağımsız denetçi raporu olarak kabul edilemez.

---

## 4. Nihai İnsan Karar Kapısı Formu (Resmi Boş Şablon)

*Aşağıdaki form, insan operatör tarafından doldurulmak üzere hazırlanmış **kesinlikle önceden işaretlenmemiş BOŞ şablondur**. İnsan operatör açık iradesini yansıtacak seçeneği işaretleyecek, gerekçesini yazacak ve A2 aşaması için müstakil yetkilendirme kararını verecektir. Ajanlar bu alanları peşinen dolduramaz.*

```markdown
================================================================================
            QIT M3/WP7 — A1 NİHAİ İNSAN GÜVENLİK MİMARİSİ KARAR KAYDI
================================================================================

1. KARAR OTORİTESİ VE REFERANS BİLGİLERİ:
   - İnsan Operatör Adı ve Soyadı : ___________________________________________
   - Operatör Unvanı / Rolü       : ___________________________________________
   - Karar Tarihi (UTC)           : ___________________________________________
   - Temel Alınan Git Commit SHA  : ___________________________________________
   - İncelenen Dış Denetçi Raporu : ___________________________________________
   - Denetim Kuruluşu / Rapor ID  : ___________________________________________
   - Denetçi Raporu SHA-256 Hash'i: ___________________________________________

2. A1 MİMARİ KARARI (Yalnızca bir seçeneği işaretleyiniz):
   [ ] APPROVE_A1_ARCHITECTURE_CONDITIONALLY
       (Şartlı A1 Mimari Kabulü: Seçenek 1 mimarisi, mitigasyon planları ve sentetik
        kontratlar tasarım düzeyinde onaylandı.
        DİKKAT: Bu onay otomatik A2 yetkisi VERMEZ! F-006 OPEN/BLOCKED ve F-007
        OPEN/REWORK kalır; 35 ampirik OS testi koşulmadıkça NORM-06 ve M3 genel
        durumu KESİNLİKLE BLOCKED kalmaya devam eder.)

   [ ] REWORK_A1
       (Yeniden Çalışma: Belirtilen bulgularda mimari veya kontrat revizyonu istendi.
        A1 kapatılamaz, A2 açılamaz.)

   [ ] REJECT_A1
       (Ret: Seçenek 1 [Ayrı UID + Bağımsız Servisler] mimarisi yetersiz bulundu;
        MicroVM/Konteyner tabanlı alternatif mimari talep edildi.)

3. A2 AŞAMASI (ATILABİLİR SENTETİK TEST ORTAMI) MÜSTAKİL YETKİLENDİRMESİ:
   (ÖNEMLİ KURAL: A1 şartlı kabul edilse dahi A2 için ayrı ve açık yetki verilmesi ZORUNLUDUR!)
   [ ] A2 AUTHORIZED
       (Yetki Verildi: Yalnızca A2 atılabilir sentetik test ortamı kurulumu için izin
        verildi. A3, A4 ve A5 aşamaları KESİNLİKLE NOT_AUTHORIZED kalır; 35 OS testi
        koşulamaz; M3/NORM-06 BLOCKED kalır.)

   [ ] A2 NOT_AUTHORIZED
       (Yetki Verilmedi: A2 çalışmaları başlatılamaz; sistem A1 aşamasında bekler.)

4. KABUL ŞARTLARI, MİTİGASYON YÖNERGELERİ VE BAĞLAYICI HÜKÜMLER:
   Şart 1: ____________________________________________________________________
   Şart 2: ____________________________________________________________________
   Şart 3: ____________________________________________________________________
   Şart 4: ____________________________________________________________________

5. AYRINTILI GEREKÇE VE KRİTİK GÖRÜŞLER:
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________

6. RESMİ İMZA VE ONAY MÜHRÜ:
   İnsan Operatör İmzası : ___________________________   Tarih: _______________
   Kriptografik İmza/Mühür: ____________________________________________________
================================================================================
```

---

## 5. Açık Karar Engelleri ve Blokaj Kütüğü (Blockers Register)

Mevcut proje durumu ile A1 resmi kapanışı arasındaki uyuşmazlıklar ve aşılması gereken açık engeller aşağıda tescil edilmiştir:

1. **BLOCKER-01: Bağımsız Dış Güvenlik Denetimi Henüz Yapılmamıştır (`INDEPENDENT_AUDIT_NOT_PERFORMED`):**
   - A1 mimari paketini resmi olarak incelemiş ve yazılı değerlendirme sunmuş bağımsız harici bir siber güvenlik kuruluşu henüz bulunmamaktadır. Hiçbir yapay zekâ ajanı bu rolü üstlenemez.
2. **BLOCKER-02: Nihai İnsan Kapısı Kararı Beklemektedir (`PENDING_HUMAN_GATE`):**
   - İnsan operatör tarafından Bölüm 4'teki resmi karar kaydı henüz doldurulmamış, imzalanmamış ve onaylanmamıştır.
3. **BLOCKER-03: 35 Ampirik OS Testi Koşturulmamıştır (`NOT_RUN` / `M3/NORM-06 BLOCKED`):**
   - PR-A (`NS-01–25`) ve PR-B (`OB-01–10`) kapsamındaki 35 testin tamamı `NOT_RUN` statüsündedir. A4 aşamasında bu testler koşturulup 35/35 PASS kanıtı toplanana kadar `NORM-06` standardı ve genel `M3` hattı **KESİNLİKLE `BLOCKED` KALACAKTIR**.
4. **BLOCKER-04: Dış Güven Çıpası (External Trust Anchor) Eksikliği (`A1-F-012`):**
   - SQLite defteri dışında bağımsız donanımsal bir dış çıpa (TPM 2.0 NVRAM veya harici WORM audit log) kurulmadıkça yedekten geri yüklemede rollback tespiti yapılamaz. Dış güven çıpası çözülmeden geri yükleme yetkilendirilemez.
5. **BLOCKER-05: Post-Cleanup Çökme ve Kurtarma Blokajı (`A1-F-009 / A1-F-010`):**
   - Fiziksel cgroup silindikten sonra defter commit öncesi çökme veya pre-admission çökme durumlarında sistem katı fail-closed `BLOCKED` kilitlenir. Sistem çökme kurtarma süreçleri (`recovery`) katı biçimde `BLOCKED` durumundadır; insan onayı olmadan açılamaz.
6. **BLOCKER-06: NORM-02 `cgroup.kill` Yasağı ve DoS Dayanıklılığı Normatif İkilemi (`A1-F-007`):**
   - NORM-02'nin mutlak `cgroup.kill` yasağı PR #130 commit `767ef61` ile fail-closed pekiştirilmiştir. Aşırı fork-bomb durumlarında hedefli pidfd yetersiz kalırsa sistemin fail-closed kilitlenmesi tek savunmadır. Kontrollü bir son çare istisnası ancak gelecekte müstakil bir normatif insan revizyonu ile değerlendirilebilir.
7. **BLOCKER-07: DEC-0025 ve Hassas Yerel Girdilerin Dokunulmazlığı (`UNVERIFIED_LOCAL_INPUT`):**
   - `DEC-0025` yerel girdisi ve gerçek yetkilendirme belgeleri `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş veya işlenmemiştir.

---

## 6. Özet ve Sonuç

Bu teslimat belgesi; QIT GitHub Issue #138 direktifleri doğrultusunda:
1. PR #126, #128, #130 ve #136'nın en güncel HEAD SHA'larını, unmerged stacked dal topolojisini ve kanonik kaynak sürümlerini sabitlemiştir.
2. A1-F-001..013, C-01..08, NORM-01..12 ve F-006/F-007 özelinde mimari iddiaları, kanıt kaynaklarını, kanıt türlerini, kalan açık riskleri, denetçi sorularını ve insan karar seçeneklerini içeren eksiksiz ve ayrıntılı bir **Bağımsız Güvenlik Denetçisi Karar Matrisi** oluşturmuştur.
3. Test ve kod çıktılarını dürüstçe `AGENT_REPORTED` olarak etiketlemiş, 35 işletim sistemi testinin `NOT_RUN` olduğunu teyit etmiş ve bağımsız denetim yapılmadığını (`INDEPENDENT_AUDIT_NOT_PERFORMED`) açıkça tescillemiştir.
4. İnsan operatör için önceden işaretlenmemiş resmi boş karar şablonunu (`APPROVE_A1_ARCHITECTURE_CONDITIONALLY` / `REWORK_A1` / `REJECT_A1`) ve müstakil A2 yetkilendirme ayrımını hazırlamıştır.
5. Projenin sabit güvenlik kilitlerini (`A1 PENDING`, `F-006 OPEN/BLOCKED`, `F-007 OPEN/REWORK`, `35 OS testi NOT_RUN`, `M3/NORM-06 BLOCKED`, `recovery BLOCKED`, `DEC-0025 UNVERIFIED_LOCAL_INPUT`, `A2–A5 NOT_AUTHORIZED`) tavizsiz korumuştur.
