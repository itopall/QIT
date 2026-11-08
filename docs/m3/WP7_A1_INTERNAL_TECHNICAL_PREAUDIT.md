# WP7 A1 — 13 Güvenlik Bulgusu Kapsamlı İç Teknik Ön Denetim ve Karşı-Örnek Analizi Raporu

**Belge Kimliği:** `docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`
**Statü:** `INTERNAL_PREAUDIT_ONLY` (Yalnızca İç Teknik Ön Denetim — Bağımsız Dış Güvenlik Denetimi Değildir; A1 Kabulü veya A2 Yetkisi Vermez)
**Tarih:** 2026-11-08 (Revize: 2026-11-09)
**İlgili GitHub Issue:** [Issue #117](https://github.com/itopall/QIT/issues/117) (`[M3/WP7][A1] 13 bulgu için kapsamlı iç teknik ön denetim ve karşı-örnek analizi`)
**Kanonik Kaynaklar:** Merged PR #109 ([`WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md`](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md), [`WP7_A1_DECISION_RECORD_DRAFT.md`](WP7_A1_DECISION_RECORD_DRAFT.md), [`WP7_A1_TO_A5_CLOSURE_ROADMAP.md`](WP7_A1_TO_A5_CLOSURE_ROADMAP.md)), PR #111 ([`WP7_A1_ADVERSARIAL_REVIEW.md`](WP7_A1_ADVERSARIAL_REVIEW.md), [`WP7_A1_FINDINGS_REGISTER.md`](WP7_A1_FINDINGS_REGISTER.md), [`WP7_A1_EXTERNAL_REVIEW_HANDOFF.md`](WP7_A1_EXTERNAL_REVIEW_HANDOFF.md)), PR #113 ([`WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md`](WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md), [`WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md`](WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md)), PR #114 ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md)), PR #116 ([`WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md`](WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md)); PR-A/PR-B/PR-C kararları; NORM-01–12; DEC-0023, DEC-0024, DEC-0026; NS-01–25 ve OB-01–10.

---

> [!CAUTION]
> **KATI GÜVENLİK SINIRLARI, YASAKLAR VE DURUM KİLİTLERİ BİLDİRİMİ:**
> 1. **İç Ön Denetim Niteliği:** Bu çalışma, A1 mimari karar paketini ve 13 bulguyu kanonik belgelere dayanarak derinleştiren **dahili bir teknik ön denetim ve karşı-örnek analizidir**.
> 2. **Sıfır Dış Denetim / Sıfır Yetki İddiası:** Bu belge veya hiçbir yapay zekâ ajanının (ChatGPT, Codex, Claude, Antigravity) çalışması **bağımsız dış güvenlik denetimi DEĞİLDİR**; A1 resmi kabulü (`ACCEPTED`) veya A2 yetkilendirmesi (`AUTHORIZED`) oluşturmaz.
> 3. **Sabit Karar Kapısı Durumu:** A1 kapısı `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` statüsündedir; açık 13 güvenlik bulgusu (`A1-F-001` – `A1-F-013`) kapatılamaz (`CLOSED` yapılamaz).
> 4. **A2–A5 Yetki Yasağı:** A2 (Sentetik test ortamı), A3 (Test harness ve enjeksiyon hazırlığı), A4 (Sentetik uygulama ve test icrası) ve A5 (Üretim kurtarma) aşamaları **KESİNLİKLE YETKİLENDİRİLMEMİŞTİR** (`NOT_AUTHORIZED`). Her aşama bağımsız insan kararı ve ayrı bir PR gerektirir.
> 5. **M3 ve NORM-06 Durumu:** `M3` araştırma hattı ve `NORM-06` standardı katı biçimde **`BLOCKED`** durumundadır.
> 6. **Ampirik OS Testleri:** PR-A kapsamındaki `NS-01–25` (25 negatif güvenlik testi) ve PR-B kapsamındaki `OB-01–10` (10 işletim sistemi sınır testi) olmak üzere toplam **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler koşturulmamıştır ve ampirik olarak `PASS` sayılamaz.
> 7. **Sistem Kurtarma (Recovery) Blokajı:** Çökme kurtarma süreçleri (`recovery`) katı biçimde **`BLOCKED`** durumundadır; `qit-admin unlock-crash` CLI prosedürü şu an uygulanabilir/izinli bir operasyonel mekanizma DEĞİLDİR.
> 8. **Hassas Yerel Girdi Dokunulmazlığı:** `DEC-0025` yerel girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş, kopyalanmamış veya işlenmemiştir.
> 9. **Sıfır Kod / Çevre / Test Müdahalesi:** İşletim sistemi, çekirdek parametresi, systemd, cgroup, UID/GID, POSIX ACL, mount noktası, sudo/root, veri tabanı şema geçişi, üretim kurtarma veya test yürütme müdahalesi kesinlikle yapılmamıştır. Korunan `/home/vest/QIT` ana ağacına dokunulmamış; tüm çalışma izole worktree üzerinde yürütülmüştür.

---

## 1. Amaç ve Yönetici Özeti

Bu teknik ön denetim raporu; Merged PR #109, #111, #113, #114 ve #116 sonrasında A1 karar kapısı için derlenen mimari karar paketini, mitigasyon planlarını ve 13 güvenlik bulgusunu (`A1-F-001` – `A1-F-013`) **kaynak $\to$ iddia $\to$ tehdit $\to$ karşı-örnek $\to$ önerilen düzeltme $\to$ kalan risk $\to$ kanıt gereksinimi** disipliniyle derinlemesine incelemek amacıyla hazırlanmıştır.

İncelemenin temel hedefleri:
1. Kanonik belgeler arasındaki teknik çelişkileri, gevşek varsayımları ve mutlak garanti iddialarını tespit etmek ve analitik temelde sınırlandırmak.
2. İlk ChatGPT gözlemlerini bağımsız teknik akıl yürütmeyle incelemek ve çekirdek semantiği ışığında değerlendirmek.
3. 13 bulgunun her birini kanıt derecesi (`PROVEN_EMPIRICAL`, `PROVEN_THEORETICAL`, `HYPOTHESIS_FORMALIZED`, `NEEDS_EVIDENCE`, `CONTRADICTION_IDENTIFIED`) ile etiketlemek.
4. Yeni tespit edilen tutarsızlıkları ve tasarım boşluklarını izlenebilir alıntılarla ayrı REWORK maddeleri olarak kaydetmek.
5. Somut karar engellerini (blockers) ve bağımsız harici denetçiye sunulacak teknik soruları belirginleştirmektir.

---

## 2. İlk ChatGPT Gözlemlerinin Bağımsız Teknik Ön Denetimi

Issue #117 kapsamında sunulan beş ilk ChatGPT hipotezi, Linux çekirdeği mimarisi ve kanonik belgeler ışığında analitik olarak incelenmiş ve aşağıdaki teknik hükümlere varılmıştır *(Not: 35 ampirik OS testi `NOT_RUN` durumunda olduğundan değerlendirmeler ampirik değil analitik/kuramsal düzeydedir)*:

### 2.1 Gözlem 1 (F-001: Dosya Sistemi Sınırları ve İzolasyon Geçirgenliği)
- **ChatGPT Hipotezi:** `InaccessiblePaths`, `ProtectSystem`, DAC/ACL/mount/FD/pid-proc sınırlarının kapsamı ve birbirini baypas eden yollar netleştirilmeli; mutlak garanti ifadeleri reddedilmeli.
- **Teknik Değerlendirme:** **HİPOTEZ TEKNİK OLARAK DESTEKLENDİ (ANALİTİK İNCELEME — NEEDS_EVIDENCE).**
- **Teknik Gerekçe ve Karşı-Örnek:**
  - `ProtectSystem=strict` direktifi systemd'nin birim mount namespace'inde neredeyse tüm VFS dosya hiyerarşisini salt-okunur (`read-only`) bağlar (yalnızca `/dev`, `/proc`, `/sys` gibi API VFS'leri hariç tutulur). Bu nedenle `/var/lib/qit` dizini de `strict` altında varsayılan olarak salt-okunur kapsama girer. Ancak:
    1. `ReadWritePaths=`, `StateDirectory=`, `RuntimeDirectory=` gibi istisnalar tanımlandığında ilgili alt dizinler birim için açıkça yazılabilir hale getirilir.
    2. `InaccessiblePaths=/var/lib/qit /var/backup/qit /run/qit`, systemd tarafından hedef bağlama noktası üzerine erişilmez (`mode 0000`) bir düğüm bind-mount edilerek uygulanır. Ancak bu kısıt yol tabanlıdır (`path-based`). Eğer süreç başlatılmadan önce üst süreçten miras kalmış açık bir dosya tanıtıcısı (FD) devredilmişse, yol maskelemesi mevcut tanıtıcıyı geçersiz kılmaz.
    3. `/proc/$PID/root` üzerinden dosya sistemine erişim veya namespace aşımı ise koşulsuz bir mutlak bypass yolu olarak iddia edilemez. `/proc/$PID/root` symlink'ini takip edebilmek çağıran sürecin `ptrace` izinlerine (`PTRACE_MODE_READ_FSCREDS`), süreçlerin aynı UID/GID veya `CAP_SYS_PTRACE` yetkisine ve `ProtectProc=invisible` / procfs mount seçeneklerine bağlıdır. Bu koşullar gerçekleşmeden salt `/proc/$PID/root` varlığı üzerinden mutlak bypass sonucu kesinleşemez.
    4. Ayrıca `fs.protected_symlinks=1` ve `fs.protected_hardlinks=1` sysctl anahtarları devrede olsa dahi, POSIX default ACL mirası (`default ACL inheritance`) alt dizinlerde oluşturulan yeni dosyalara otomatik okuma/yazma izinleri ekleyebilir.
  - Dolayısıyla "F-001 ile dosya sistemi tahrifatı mutlak olarak imkânsız kılınmıştır" iddiası geçersizdir; koruma ancak (1) kökten uca `root:root 0755` ebeveyn zinciri, (2) `CLONE_NEWNS` ile izole mount namespace, (3) `posix_spawn` FD kapatma ve (4) `ProtectProc=invisible` ile procfs kısıtlamasının eşzamanlı varlığına ve ampirik doğrulamasına bağlıdır (`NEEDS_EVIDENCE`).

### 2.2 Gözlem 2 (F-004 & F-005: SQLite WAL `-shm`, RPC İzolasyonu ve Sıfır Gecikme Çelişkisi)
- **ChatGPT Hipotezi:** RPC, verifier'ın doğrudan `-shm` erişimini engeller ama ledger'ın tüm SQLite `SQLITE_BUSY` ve yazıcı yarışlarını yok etmez. Snapshot sıfır gecikme ve doğrulama/commit atomiklik penceresi incelensin.
- **Teknik Değerlendirme:** **HİPOTEZ TEKNİK OLARAK DESTEKLENDİ (ANALİTİK İNCELEME — NEEDS_EVIDENCE / CONTRADICTION_IDENTIFIED).**
- **Teknik Gerekçe ve Karşı-Örnek:**
  - `qit-verifier`'ın canlı SQLite dosyalarına doğrudan dosya erişimini kesip izole bir Unix alan soketi RPC servisine (`/run/qit/verifier/verifier.sock`) yönlendirilmesi, verifier ile ledger arasındaki `-shm` paylaşımlı bellek dosya kilidi çatışmasını ve verifier kaynaklı tahrifatı engeller.
  - Ancak `qit-ledger` sürecinin kendi içinde SQLite WAL mekanizması çalışır. SQLite WAL mimarisinde tek yazıcı / çok okuyucu kuralı geçerlidir. Eğer RPC servisi `qit-ledger` süreci içinde veya aynı veritabanı bağlantısı üzerinde eşzamanlı transaction yürütürse, yazma transaction'ı (`BEGIN IMMEDIATE`) sırasında doğrulama sorguları `SQLITE_BUSY` alabilir veya checkpoint operasyonları kuyruk gecikmesine yol açabilir.
  - F-005'teki "canlı defterde doğrulama anına kadar commit değişimi toleransı sıfırdır (zero-lag invariant)" kuralı ise açık bir operasyonel kilitlenme (starvation) yaratır: Eğer sistemde eşzamanlı vaka akışı varsa, snapshot alındığı andan doğrulama sonucunun hesaplandığı ana kadar canlı deftere tek bir commit dahi girerse, hash uyuşmazlığı nedeniyle doğrulama `SNAPSHOT_STALE_ERROR` ile çöker. Doğrulayıcının "canlı defterin tepe noktasının ilerlemediğini" değil, "incelenen vakanın ilgili mühürlü commit durumu ile tutarlı olduğunu" doğrulaması gerekir.

### 2.3 Gözlem 3 (F-006 & F-007: `sync_pipe` Bariyeri, Çökme/EOF, Alt Süreçler ve Fork-Bomb DoS)
- **ChatGPT Hipotezi:** `sync_pipe` bariyerinin child ilk talimattan itibaren güvenilmeyen kodu engelleme, EOF/çökme, cgroup kabul/kimlik doğrulama, alt süreçler, pidfd ve fork-bomb DoS durumları incelensin.
- **Teknik Değerlendirme:** **HİPOTEZ TEKNİK OLARAK DESTEKLENDİ (ANALİTİK İNCELEME — NEEDS_EVIDENCE).**
- **Teknik Gerekçe ve Karşı-Örnek:**
  - `sync_pipe` bariyeri, child çatallandığında (`fork`), `execve` öncesinde child'ın bir boru tanıtıcısından (`read(pipe_fd, &token, 1)`) bloklanarak supervisor'dan onay beklemesidir.
  - *EOF / Çökme Durumu:* Supervisor, child'ı cgroup'a ekleyip deftere tescil etmeden önce çökerse, supervisor tarafındaki boru tanıtıcısı işletim sistemi tarafından kapatılır. Child'ın bloklayıcı `read()` çağrısı `0` (EOF) döner. Child, güvenilmeyen hiçbir kodu çalıştırmadan anında `_exit(1)` ile kapanmalıdır.
  - *Fork-Exec ve Başlatma Riskleri:* `fork` sonrasında child süreçte yeni bir Python yorumlayıcısının, site-packages ve C-extension'ların sıfırdan yüklendiği iddiası teknik olarak doğru değildir (child bellek alanı ebeveyn sürecin COW kopyasıdır). Ancak `subprocess.Popen` mekanizmasında fork ile exec arasında çalışan `preexec_fn` kancaları çok iş parçacıklı (`multithreaded`) Python süreçlerinde POSIX async-signal-safety ihlalleri, dahili bellek tahsis kilidi (allocator deadlock) ve kilitlenme riskleri taşır. Bu riskler gerçektir; fakat bu gerekçe tek başına "statik C/Rust launcher zorunludur" şeklinde tekil bir hükmü kanıtlamaz. Minimal fork-safe child yolunun gereksinimleri (yalnızca async-signal-safe sistem çağrıları: `read`, `close`, `execve`), `posix_spawn` API'sinin sınırları (dosya eylemleri ve sinyal maskelemesi ile sınırlı olması, doğrudan pipe bariyeri veya cgroup yazımı yapamaması) ve alternatif mimari seçenekler (helper başlatıcı, C shim veya dikkatle sınırlandırılmış fork mekanizması) birbirinden ayrılmalıdır.
  - *Fork-Bomb DoS:* NORM-02 altındaki `cgroup.kill` yasağı yürürlükteyken dinamik `pids.max` (ör. 8 veya 16) kısıtı tek başına DoS'u yok etmez. 8 alt süreç hızla fork/exit döngüsüne girerse, supervisor `cgroup.procs` dosyasını okurken TOCTOU yarışına girer; cgroup dizini `rmdir` anında `EBUSY` alarak sistemi fail-closed `BLOCKED_UNVERIFIED_CLEANUP` kilitlenmesine sürükler. Bu durum mutlak çözülmüş değil, açık artık DoS riskidir.

### 2.4 Gözlem 4 (F-008: Seccomp `sendmsg/recvmsg` Yasağı ve Solver Uyumluluğu)
- **ChatGPT Hipotezi:** Seccomp `sendmsg/recvmsg` tam yasağının solver uyumluluğu henüz kanıtlı değil; `SCM_RIGHTS` payload'ını standart seccomp BPF'nin inceleyememesi ayrımı korunsun.
- **Teknik Değerlendirme:** **HİPOTEZ TEKNİK OLARAK DESTEKLENDİ (ANALİTİK İNCELEME — NEEDS_EVIDENCE).**
- **Teknik Gerekçe ve Karşı-Örnek:**
  - Standart seccomp cBPF filtreleri, sistem çağrısı argümanlarındaki işaretçileri dereference edemez (`cannot dereference pointers`). Bu nedenle `sendmsg` çağrısındaki `struct msghdr -> msg_control` belleğinde `cmsg_type == SCM_RIGHTS` olup olmadığını seçici olarak filtreleyemez. Seccomp ile yapılacak engelleme ancak `sendmsg`/`recvmsg`/`sendmmsg`/`recvmmsg` çağrılarının toptan yasaklanması (`EPERM`) şeklinde olabilir.
  - Ancak bu toptan yasağın QIT çözücü kütüphaneleri (OR-Tools CP-SAT, OpenBLAS, NumPy, SciPy) ve Python çalışma zamanı üzerindeki etkisi ampirik olarak test edilmemiştir (`OB-05` ve `NS-03` `NOT_RUN` durumundadır). Eğer çözücü kütüphaneleri veya Python IPC mekanizmaları içsel soket çağrıları yapıyorsa, seccomp bu çağrıları kırarak çözücüyü iş göremez kılabilir. Bu konu ampirik kanıt beklemektedir (`NEEDS_EVIDENCE`).

### 2.5 Gözlem 5 (F-012: Dış Güven Çıpası Rollback Sınırları ve Monotonluk)
- **ChatGPT Hipotezi:** Dış güven çıpası SQLite'dan bağımsız olmanın yanında aynı saldırgan tarafından birlikte rollback edilememeli; güven kökü/monotonluk seçeneği açık karar olarak kalsın.
- **Teknik Değerlendirme:** **HİPOTEZ TEKNİK OLARAK DESTEKLENDİ (ANALİTİK İNCELEME — NEEDS_EVIDENCE).**
- **Teknik Gerekçe ve Karşı-Örnek:**
  - Defterin kendi rollback'ini tespit edebilmesi için monoton artan sayaç ve commit hash zincirinin defter dışında bir güven çıpasına (`External Trust Anchor`) bağlanması zorunludur.
  - Ancak TPM NVRAM'in kendiliğinden monoton sayaç olduğu veya RFC 3161 zaman damgasının tek başına rollback'i önlediği varsayılmamalıdır:
    1. *TPM NVRAM Sınırları:* TPM 2.0 NVRAM salt bir kalıcı bellek alanıdır. Monotonluk için özel `TPMA_NV_COUNTER` özniteliğiyle sayaç alanı tahsisi (`TPM2_NV_DefineSpace`), yetkilendirme ilkeleri (`authPolicy`), NV yazma kotaları ve donanımsal flash aşınma (wear-leveling) sınırları hesaba katılmalıdır.
    2. *RFC 3161 Zaman Damgası Sınırları:* RFC 3161 zaman damgası bir verinin belirli bir anda var olduğunu kriptografik olarak kanıtlar; fakat sistemin geçmişteki daha eski ve meşru bir duruma geri sarılmasını (reversion/rollback) tek başına engelleyemez (zaman damgası eski durumun geçersizliğini değil, eski bir tarihte damgalandığını gösterir).
  - Dolayısıyla dış güven çıpası mimarisinde şu 5 tasarım şartı ayrı ayrı yapılandırılmalıdır:
    - **Şart 1 (Güven Kökü):** Donanımsal TPM/HSM veya harici bağımsız hizmet seçimi.
    - **Şart 2 (Monotonluk Garantisi):** Hardware monotonic counter veya harici append-only distributed log / WORM ledger.
    - **Şart 3 (Erişilebilirlik ve Liveness):** Dış çıpanın ağ kesintisinde sistem erişilebilirliğini kilitlemeden çalışma kuralları.
    - **Şart 4 (Anahtar ve Tasdik):** Çıpanın ürettiği verinin kriptografik doğrulanması (attestation / signature verification).
    - **Şart 5 (Yedekleme/Rollback Etki Alanı Tecridi):** Güven çıpasının, ana makinenin yerel disk ve VM snapshot yedekleme etki alanından tamamen izole olması.

---

## 3. Kanıt Derecesi ve Sınıflandırma Metodolojisi

Ön denetim kapsamında ileri sürülen her teknik iddia, savunma argümanı veya zafiyet tespiti aşağıdaki 5 kanıt derecesinden biriyle etiketlenmiştir:

1. **`PROVEN_EMPIRICAL` (Ampirik Olarak Kanıtlanmış):** Gerçek işletim sistemi üzerinde, atılabilir veya canlı ortamda tekrarlanabilir test koşusu ve log kanıtı ile doğrulanmış sonuçlar. *(Not: 35 adet NS/OB güvenlik testi `NOT_RUN` statüsünde olduğundan, bu aşamada hiçbir OS güvenlik kuralı `PROVEN_EMPIRICAL` etiketine sahip değildir).*
2. **`PROVEN_THEORETICAL` (Biçimsel Olarak İspatlanmış Teori):** Yalnızca biçimsel matematiksel ispatlar veya kriptografik kanıt zincirleriyle doğrulanmış kurallar (ör. Ed25519 imza sahtelenemezliği, hash çakışma direnci). Salt mantıksal argümanlar veya doğrulanmamış mimari tasarımlar için bu etiket kullanılamaz.
3. **`HYPOTHESIS_FORMALIZED` (Biçimlendirilmiş Mantıksal Hipotez / Tasarım):** Mantıksal akıl yürütmeyle modellenmiş, durum makinesi tanımlanmış ancak ampirik testle doğrulanmamış mimari tasarımlar.
4. **`NEEDS_EVIDENCE` (Kanıt Gerektiren Açık İddia):** Doğruluğu işletim sistemi çekirdek sürümüne, çözücü kütüphane davranışına veya donanım ortamına bağlı olan ve A2/A4 ampirik testleri koşturulmadan kesin hüküm verilemeyecek konular.
5. **`CONTRADICTION_IDENTIFIED` (Tespit Edilmiş Çelişki / Blokaj):** Kanonik dokümanlar arasında birbirini yalanlayan veya işletim sistemi gerçekleriyle uyuşmayan açık mimari çatışmalar.

---

## 4. 13 Güvenlik Bulgusunun Kapsamlı Teknik Ön Denetimi

### A1-F-001: Ebeveyn Dizin ve Paylaşımlı Mount Manipülasyonu
- **Kapsam & Referans:** C-01, NORM-06, OB-01, OB-02, OB-09, NS-25; PR #113, PR #114.
- **İddia (Claim):** 5 ayrı servis hesabı (`0700` alt dizinler) ve systemd `ProtectSystem=strict` + `InaccessiblePaths=/run/qit /var/lib/qit` direktifleri, worker'ın defter ve anahtarları manipüle etmesini engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Worker'ın yazabildiği bir üst dizin, gevşek umask, POSIX default ACL mirası veya paylaşımlı mount (`MS_SHARED`) üzerinden defter dosyasının (`benchmark_ledger.sqlite3`) `rename`/`unlink` ile yerinden edilip sahte dosya yerleştirilmesi (`ATK-01`).
- **Karşı-Örnek & Çelişki (Counter-Example):**
  - Linux POSIX semantiğine göre `rename(oldpath, newpath)` çağrısının başarılı olması için dosyanın kendisine yazma hakkı gerekmez (dosya `0400` veya `0600` olsa bile taşınabilir/silinebilir). Ancak:
    1. Sürecin **kaynak ebeveyn dizininde** (`oldpath` ebeveyn dizini, ör. `/var/lib/qit/ledger/`) mutlaka **yazma (`w`) ve yürütme (`x`)** izinlerine sahip olması zorunludur.
    2. Benzer şekilde sürecin **hedef ebeveyn dizininde** (ör. `/tmp/` veya hedef dizin) **yazma (`w`) ve yürütme (`x`)** izinlerine sahip olması zorunludur.
    3. Hedef dizinde `sticky bit` (`+t`, `/tmp` gibi) ayarlıysa, çağıran sürecin hedef dosyanın sahibi, kaynak dosyanın sahibi veya root olması kısıtı devreye girer.
    Dolayısıyla, kaynak ve hedef ebeveyn dizini izinleri kesin olarak ayrılmalıdır. `/var/lib/qit/ledger` ebeveyn dizini strictly `qit-ledger:qit-ledger 0700` veya `root:root 0755` olduğunda worker bu dizine yazamaz ve `rename` çekirdek seviyesinde `EACCES` ile engellenir.
  - `ProtectSystem=strict` birim mount namespace'inde tüm VFS ağacını salt-okunur bağlar; istisnalar `ReadWritePaths=` ile verilir.
  - `InaccessiblePaths` yol tabanlı bir bind-mount maskelemesidir. Eğer süreç çatallanırken miras kalan bir tanıtıcı varsa bu direktif tanıtıcıyı kapatmaz. `/proc/$PID/root` üzerinden erişim ise süreç izinleri (`ptrace`), UID uyumu ve `ProtectProc=invisible` koşullarına bağlıdır.
- **Önerilen Düzeltme:** Kökten (`/`) varlığa kadar tüm ebeveynlerin strictly `root:root 0755` veya servis `0700` olması; worker için izole Mount Namespace (`CLONE_NEWNS`, `MS_SLAVE`); `ProtectProc=invisible`; `fs.protected_symlinks=1` ve `fs.protected_hardlinks=1` sysctl zorunluluğu.
- **Kalan Risk (Residual Risk):** Ana makinede root yetkili hatalı bir betiğin izinleri gevşetmesi (`chmod -R 777`); çekirdek mount ad alanı sıfır-gün açıkları.
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `OB-01` (UID izolasyonu), `OB-02` (Ebeveyn dizin rename/unlink engeli) ve `OB-09` (Ad alanı kaçışı) test logları gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Host ebeveyn zinciri ve systemd izolasyonu, konteyner/microVM katmanı olmaksızın worker süreçlerinin dosya sistemi tahrifatını engellemek için yeterli midir?

---

### A1-F-002: Yerel Soket Üzerinden Kör İmza Orakılı (Signing Oracle)
- **Kapsam & Referans:** C-02, NORM-01, NORM-06, OB-04, OB-06; PR #114.
- **İddia (Claim):** `qit-auth` Unix alan soketi üzerinde `SO_PEERCRED` ile çağıran sürecin UID denetimi yapılması, imza yetkisinin kötüye kullanılmasını önler (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Worker veya yetkisi aşılmış bir denetçi, özel anahtarı çalmadan da `qit-auth` soketine bağlanıp meşru formatta keyfi yetki belgeleri imzalatarak sistemi bir imza oraklına dönüştürür.
- **Karşı-Örnek & Çelişki (Counter-Example):** `SO_PEERCRED` yalnızca çekirdeğe soket uç noktasındaki sürecin UID'sini (`qit-supervisor`) sorar; sürecin meşru bir operatör talebini mi yoksa manipüle edilmiş sahte bir hash'i mi ilettiğini doğrulayamaz.
- **Önerilen Düzeltme:** İmza isteklerinde operatör oturum belirteci (`session_token`), tek kullanımlık `signing_nonce`, istek zaman damgası ve defterde `PENDING` kaydı bulunmayan hiçbir hash için imza üretmeme (çapraz defter teyidi) şartı.
- **Kalan Risk (Residual Risk):** Supervisor sürecinin bellek seviyesinde ele geçirilip meşru formatta sahte imza talepleri üretmesi.
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `OB-04` (Soket izinleri) ve `OB-06` (Anahtar bellek koruması - mlock, MADV_DONTDUMP) ampirik koşuları gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Donanımsal HSM/TPM veya operatör oturum manifestosu olmaksızın yerel bir soket üzerinden kör imza orakılı riski kabul edilebilir seviyeye indirilebilir mi?

---

### A1-F-003: Anahtar İptal Dağıtım Gecikmesi ve Bayat İmzalar
- **Kapsam & Referans:** C-02, NORM-10, NS-08, NS-10; PR #114.
- **İddia (Claim):** Anahtar iptal kaydının defterde tutulması bayat imzaların kabul edilmesini engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** İptal sinyali yayınlandıktan sonra doğrulayıcıların veya supervisor'ın bellek içi önbelleğindeki bayat durum nedeniyle, iptal edilen anahtarla imzalanmış işlemlerin kabul edilmeye devam etmesi.
- **Karşı-Örnek & Çelişki (Counter-Example):** İptal bilgisi deftere commit edilse dahi, doğrulayıcı deftere bakmadan statik anahtar listesinden doğrulama yapıyorsa veya defter kilitliyken önbelleğe güveniyorsa iptal edilmiş anahtarlar geçerli sayılır.
- **Önerilen Düzeltme:** Bellek içi statik anahtar önbelleklemesinin mutlak olarak yasaklanması; her yetkilendirme doğrulamasında `key_registry` tablosunun canlı sorgulanması; iptal edilen anahtarla bekleyen tüm token'ların fail-closed anında reddi.
- **Kalan Risk (Residual Risk):** Deftere erişilemeyen arıza pencerelerinde iptal denetimi yapılamaması nedeniyle sistemin durması (liveness kaybı).
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `NS-08` (Geçersiz anahtar) ve `NS-10` (İptal edilmiş anahtar ile işlem denemesi) negatif testleri gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* İptal anında çalışan tüm aktif worker'ların derhal zorla sonlandırılması kuralı normatif bir gereklilik midir?

---

### A1-F-004: SQLite WAL `-shm` Paylaşımlı Bellek Tahrifatı ve Kilit Çatışması
- **Kapsam & Referans:** C-03, NORM-06, NORM-09, OB-03, NS-21, NS-22; PR #113, PR #114.
- **İddia (Claim):** Verifier'ın canlı veritabanını doğrudan okumak yerine izole Unix soket RPC servisi (`verifier.sock`) üzerinden sorgulaması, paylaşımlı bellek tahrifatını ve kilit çatışmalarını engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Doğrulayıcının veya worker'ın `-shm` dosyasını mmap ile açarak okuma işaretçilerini bozması veya `SQLITE_BUSY` kilit krizlerine yol açması.
- **Karşı-Örnek & Çelişki (Counter-Example):** Verifier'ın dosya erişimi RPC ile kesilse dahi, `qit-ledger` süreci içinde WAL okuyucu/yazıcı yarışları sürer. Yazma transaction'ı (`BEGIN IMMEDIATE`) sırasında RPC sorguları bekler veya kuyruk taşması yaşanır. RPC servisi kilitleri tamamen yok etmez; kilitleri dosya düzeyinden süreç düzeyine taşır.
- **Önerilen Düzeltme:** Verifier'ın dosya sistemi erişiminin strictly kesilmesi (`0700` dizin); tekil yazıcı hattı ve okuyucu sorguları için kuyruk zaman aşımı / backpressure protokolü.
- **Kalan Risk (Residual Risk):** Yüksek doğrulama yükü altında RPC servisinde kuyruk birikmesi ve gecikme (backpressure).
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `OB-03` (Defter dosya erişim engeli), `NS-21` (SHM tahrifatı) ve `NS-22` (Kilit çatışması) ampirik koşuları şarttır.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* SQLite WAL dosya erişimi yerine izole Unix soket RPC servisi tek zorunlu standart yapılmalı mıdır?

---

### A1-F-005: Salt-Okunur Doğrulayıcıda Snapshot Tazeliği ve Tutarlılık Gecikmesi
- **Kapsam & Referans:** C-03, NORM-08, NORM-11, NS-18, NS-20; PR #114.
- **İddia (Claim):** Snapshot'ın canlı defter commit hash'i ile eşleştirilmesi ve sıfır gecikme (`zero-lag invariant`) kuralı tam tutarlılık sağlar (`CONTRADICTION_IDENTIFIED`).
- **Tehdit & Kötüye Kullanım (Threat):** Canlı defter ilerlerken snapshot'ın bayatlaması veya checkpoint anında yarım kalmış işlemlerin doğrulayıcıyı yanıltması.
- **Karşı-Örnek & Çelişki (Counter-Example):** Sıfır gecikme ("doğrulama anına kadar canlı defterde commit değişimi toleransı sıfırdır") kuralı canlı sistemde işletilemez. Snapshot $T_1$'de alınır, doğrulama $T_2$'de biter; aradaki sürede başka bir vaka commit edilirse canlı defterin commit hash'i değişir ve snapshot haksız yere `SNAPSHOT_STALE_ERROR` alır (Açlık/Starvation). Doğrulama vaka bazlı mühürlenmiş commit hash'ine göre yapılmalıdır.
- **Önerilen Düzeltme:** Snapshot'ın canlı defter genel commit hash'ine değil, ilgili vakanın tamamlanma commit SHA'sına ve vaka manifestosuna bağlanması; `sqlite3_backup` ile atomik snapshot üretimi.
- **Kalan Risk (Residual Risk):** Snapshot dosya I/O ek yükü.
- **Kanıt Derecesi & Gereksinimi:** `CONTRADICTION_IDENTIFIED` $\to$ `NEEDS_EVIDENCE`. `NS-18` (Snapshot tutarlılığı) ve `NS-20` (Checkpoint yarışı) testleri gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Canlı eşzamanlı commit trafiği altında snapshot doğrulamasının açlığa düşmesini engellemek için vaka bazlı hash mühürleme modeli yeterli midir?

---

### A1-F-006: Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç (Zombie Leakage)
- **Kapsam & Referans:** C-04, NORM-02, NORM-03, OB-07, NS-06, NS-07; PR #113, PR #114.
- **İddia (Claim):** `clone3(CLONE_INTO_CGROUP)` veya pre-exec `sync_pipe` bariyeri ve `PR_SET_CHILD_SUBREAPER`, worker alt süreçlerinin cgroup dışına kaçmasını ve zombi kalmasını engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Worker'ın denetçiden gizli alt süreçler türetmesi, ana sürecin ölmesiyle torunların `init`'e evlat edinilmesi (`reparenting`) ve cgroup dizininin `rmdir` anında `EBUSY` vermesi.
- **Karşı-Örnek & Çelişki (Counter-Example):**
  - Fork sonrası child içinde `preexec_fn` kullanımı çok iş parçacıklı Python süreçlerinde deadlock riski taşır; minimal async-signal-safe bir yol gerektirir.
  - `PR_SET_CHILD_SUBREAPER` torunların supervisor'a devrini sağlar ancak supervisor'ın `waitpid(-1)` döngüsünü doğru işletmesini gerektirir; yarış durumunda zombi süreç cgroup içinde kalırsa `cgroup.events` `populated == 0` gecikebilir veya kilitlenebilir.
- **Önerilen Düzeltme:** 12 durumlu yaşam döngüsü durum makinesi; cgroup dondurma aday mitigasyonu (`cgroup.freeze`); çift yönlü boşalma doğrulaması (`populated==0` VE `cgroup.procs` boş); worker için izole PID namespace (`CLONE_NEWPID`).
- **Kalan Risk (Residual Risk):** Çekirdek cgroup senkronizasyon gecikmeleri; `TASK_UNINTERRUPTIBLE` (D-state) uykusuna giren süreçler.
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `OB-07` (Cgroup delegasyon kaçışı), `NS-06` (Zombi temizliği) ve `NS-07` (Kaçak süreç tespiti) ampirik kanıtı şarttır.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Reparenting ve zombi barınmasını engellemek için `PR_SET_CHILD_SUBREAPER` yerine doğrudan izole PID namespace (`CLONE_NEWPID`) kullanımı zorunlu standart yapılmalı mıdır?

---

### A1-F-007: Mutlak `cgroup.kill` Yasağı Altında Fork-Bomb ile Hizmet Engelleme
- **Kapsam & Referans:** C-04, NORM-02, NS-05, OB-10; PR #113, PR #114.
- **İddia (Claim):** Dinamik `pids.max` kotası ve `pids.events.max` baseline/delta tespiti, NORM-02 altındaki `cgroup.kill` yasağına rağmen fork-bomb saldırılarını bertaraf eder (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Worker'ın hızla alt süreç üretip sonlandırması (fork/exit churn); denetçinin `cgroup.procs` içindeki PID'leri hedefli `pidfd_send_signal` ile yakalayamaması ve TOCTOU yarışına girerek DoS yaşaması.
- **Karşı-Örnek & Çelişki (Counter-Example):** Dinamik `pids.max` (ör. 8) toplam süreç sayısını sınırlar ama döngü hızını sınırlandırmaz. Süreçler sürekli öldürülüp yeniden doğarsa, supervisor her PID için `pidfd_open` yaparken `ESRCH` alır; temizlik zaman aşımına uğrar ve sistem fail-closed `BLOCKED_UNVERIFIED_CLEANUP` durumuna kilitlenir. NORM-02 yürürlükteyken atomik imha (`cgroup.kill`) yapılamaz.
- **Önerilen Düzeltme:** NORM-02'nin `cgroup.kill` yasağını değiştirmeksizin, hedefli sonlandırma öncesinde cgroup v2 dondurucusunun (`cgroup.freeze = 1`) bir **ADAY MİTİGASYON (CANDIDATE)** olarak incelenmesi; dondurulan görevlerin `SIGKILL`/`SIGTERM` tepkileri ve `cgroup.events frozen` teyidi sağlandıktan sonra sinyal verilmesi.
- **Kalan Risk (Residual Risk):** Agresif döngülerin denetçiyi meşgul edip vaka temizliğini geciktirmesi (artık DoS).
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `NS-05` (Fork-bomb dayanıklılığı) ve `OB-10` (Pidfd TOCTOU) stres testleri gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* NORM-02'nin `cgroup.kill` yasağı altında süreçleri dondurmak (`cgroup.freeze`) kabul edilebilir bir aday mitigasyon mudur, yoksa yaprak cgroup için kontrollü `cgroup.kill` istisnası normatif olarak tanımlanmalı mıdır?

---

### A1-F-008: Çok İş Parçacıklı Ortamda FD Miras Sızıntısı ve SCM_RIGHTS Kaçakçılığı
- **Kapsam & Referans:** C-05, NORM-06, OB-05, NS-03; PR #114.
- **İddia (Claim):** `close_range` ve seccomp cBPF ile `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması, FD sızıntısını ve kaçakçılığını engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Çok iş parçacıklı supervisor içinde fork-exec arasındaki yarışta açılan ayrıcalıklı FD'lerin worker'a sızması; Unix soketleri üzerinden `SCM_RIGHTS` ile tanıtıcı devredilmesi.
- **Karşı-Örnek & Çelişki (Counter-Example):**
  - Standart seccomp BPF `msg_control` içeriğini inceleyemez; bu nedenle seccomp düzeyinde filtreleme ancak `sendmsg`/`recvmsg` çağrılarının toptan engellenmesiyle yapılabilir.
  - Ancak bu toptan yasaklamanın OR-Tools CP-SAT, OpenBLAS veya Python çalışma zamanı ile uyumluluğu test edilmemiştir (`OB-05` ve `NS-03` `NOT_RUN`). Kütüphaneler dahili haberleşme için bu çağrıları kullanıyorsa çözücü çöker.
- **Önerilen Düzeltme:** Doğum anında `posix_spawn_file_actions_addclose` ve `close_range(3, ~0, 0)`; worker için izole IPC/Ağ namespace (`CLONE_NEWIPC`, `CLONE_NEWNET`); tek iş parçacıklı minimal launcher yolu.
- **Kalan Risk (Residual Risk):** Çözücü kütüphanelerinin syscall engelleriyle çalışma zamanı uyumsuzluğu.
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `OB-05` (Açık FD dökümü) ve `NS-03` (FD sızıntı testi) koşu logları şarttır.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Seccomp ile `sendmsg`/`recvmsg` çağrılarının toptan yasaklanması CP-SAT ve OpenBLAS ile tam uyumlu mudur, yoksa eBPF LSM düzeyinde kontrol mesajı denetimi mi gereklidir?

---

### A1-F-009: Pre-Admission Çökme Penceresinde Kalıcı `BLOCKED_*` Kilitlenmesi
- **Kapsam & Referans:** C-06, NORM-04, NORM-11, NS-13, NS-14, NS-15; PR #114.
- **İddia (Claim):** Pre-admission aşamasındaki çökmede sistemin `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenmesi güvenliği garanti eder; kurtarma `qit-admin unlock-crash` ile yapılabilir (`CONTRADICTION_IDENTIFIED`).
- **Tehdit & Kötüye Kullanım (Threat):** Başlatma niyeti (`MAY_HAVE_SPAWNED`) yazıldıktan sonra sürecin cgroup'a girmeden çökmesi ve sistemin süresiz kilitlenerek DoS üretmesi.
- **Karşı-Örnek & Çelişki (Counter-Example):** `qit-admin unlock-crash` prosedürü kanonik duruma göre şu an **yetkili veya izinli değildir** (`RECOVERY_BLOCKED`). Kurtarma yetkisi olmaksızın kurtarma aracı tasarlamak operasyonel çelişkidir.
- **Önerilen Düzeltme:** Pre-exec `sync_pipe` ile pencerenin mikrosaniyelere indirilmesi; çökmede durumun katı fail-closed `BLOCKED` kalması; kurtarma mekanizmasının bağımsız **A5 Kapısı** ve resmi insan onayına ertelenmesi; otomatik zaman aşımının mutlak yasaklanması.
- **Kalan Risk (Residual Risk):** İnsan müdahalesine kadar sistemin yeni vaka kabul edememesi (operasyonel kilitlenme).
- **Kanıt Derecesi & Gereksinimi:** `CONTRADICTION_IDENTIFIED` $\to$ `NEEDS_EVIDENCE`. `NS-13–15` çökme enjeksiyonu testleri gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Pre-admission çökme durumlarında sistemin fail-closed kilitlenmesi, operasyonel süreklilik kaybına rağmen en yüksek güvenlik için tek kabul edilebilir model midir?

---

### A1-F-010: Asimetrik Temizlik Kanıtı Üretimi ve Defter Kilitlenmesi
- **Kapsam & Referans:** C-07, NORM-07, NORM-12, NS-04, NS-17, NS-24; PR #113, PR #114.
- **İddia (Claim):** Çift yönlü boşalma (`populated==0` VE `cgroup.procs` boş) teyidi $\to$ `rmdir` fiziksel silme $\to$ `TrustedCleanupProof` üretimi $\to$ tekil atomik defter commit sıralaması temizliği garanti eder (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Cgroup silindikten hemen sonra ve deftere commit yapılmadan önce sistemin çökmesi; defterde vakanın halen `RUNNING` kalması; sahte veya mükerrer proof enjeksiyonu.
- **Karşı-Örnek & Çelişki (Counter-Example):** Cgroup fiziksel olarak yok edilmişken defterde `RUNNING` kalması durumunda otomatik replay yapılamaz (cgroup artık yoktur). Sistem fail-closed `BLOCKED_UNCOMMITTED_CLEANUP` durumunda kilitlenir.
- **Önerilen Düzeltme:** Sıralı protokolün tavizsiz korunması; post-cleanup crash durumunda otomatik kurtarmanın KESİNLİKLE YASAKLANMASI; NORM-07 ve DEC-0023 uyarınca resmi insan onay kapısının (`BLOCKER`) açık tutulması.
- **Kalan Risk (Residual Risk):** Post-cleanup çökme penceresinde sistemin kilitli kalması ve insan müdahalesi gerektirmesi.
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `NS-04`, `NS-17` ve `NS-24` (Temizlik kesinti ve sahte kanıt testleri) ampirik koşuları şarttır.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Fiziksel cgroup silinmesi sonrasında ve defter commit öncesinde çöken sistemin otomatik replay yerine katı `BLOCKED` kilitlenmeyle insan onayına bırakılması güvenlik bütünlüğünü sağlamak için zorunlu mudur?

---

### A1-F-011: Konteynerize Ortamda Sabit `boot_id` ve PID Yeniden Kullanımı
- **Kapsam & Referans:** C-08, NORM-04, NORM-05, OB-08, OB-10; PR #114.
- **İddia (Claim):** Sistem başlangıcında `/run/qit/instance_nonce` dosyasında üretilen 256-bit rastgele UUID ile `boot_id` doğrulaması, konteyner yeniden başlatmalarında PID çakışmasını engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Konteyner (Docker/LXC) yeniden başlatıldığında host `boot_id`'nin değişmemesi; PID sayacının başa dönerek eski bir `pidfd` veya PID yetkisinin yeni sürece uygulanması.
- **Karşı-Örnek & Çelişki (Counter-Example):** Eğer `/run/qit` dizini ana makinede kalıcı bir depolamaya bind-mount edilmişse veya yanlışlıkla temizlenmemişse `instance_nonce` silinmez; sistem eski oturumu geçerli sanabilir.
- **Önerilen Düzeltme:** `/run/qit` yolunun strictly `tmpfs` olduğunun ve swap'e yazılmadığının açılışta teyidi; `boot_id` + `instance_nonce` çift katmanlı doğrulaması.
- **Kalan Risk (Residual Risk):** Host yapılandırma hataları nedeniyle `/run` alanının kalıcı diske bağlanması.
- **Kanıt Derecesi & Gereksinimi:** `NEEDS_EVIDENCE`. `OB-08` (Restart ve PID reuse simülasyonu) test raporu gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* Geçici dosya sistemindeki instance nonce, sanallaştırılmış ortamlarda yeniden başlatma tespitinde mutlak güvence sağlar mı?

---

### A1-F-012: Yedekten Geri Yüklemede Monotonluk Kaybı ve Defter Geri Sarma
- **Kapsam & Referans:** C-08, NORM-10, OB-02, NS-23; PR #114.
- **İddia (Claim):** Defterde monoton sayaç tutulması ve harici güven çıpası (External Trust Anchor) gereksinimi rollback saldırılarını engeller (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Saldırganın yetkisiz işlem yaptıktan sonra veritabanını eski bir yedekten geri yükleyerek tüketilmiş yetkileri ve audit loglarını geri sarması (rollback attack).
- **Karşı-Örnek & Çelişki (Counter-Example):**
  - Eğer dış güven çıpası aynı sunucudaki yerel bir dosya ise, VM veya disk düzeyinde snapshot geri yüklemesi yapıldığında hem veritabanı hem de mühür dosyası birlikte geri sarılır; veritabanı kendi rollback'ini tespit edemez.
  - TPM NVRAM kendiliğinden monoton bir sayaç sağlamaz; özel `TPMA_NV_COUNTER` alanı tanımı ve yazma kotaları gerektirir.
  - RFC 3161 zaman damgası ise eski durumun geçmişteki varlığını doğrular fakat sistemin o duruma geri sarılmasını tek başına engelleyemez.
- **Önerilen Düzeltme:** Dış güven çıpası tasarımının 5 ayrı şart altında yapılandırılması:
  1. *Güven Kökü:* Donanımsal TPM/HSM veya bağımsız uzak servis ayrımı.
  2. *Monotonluk:* Hardware monotonic counter veya harici append-only WORM audit log.
  3. *Liveness:* Ağ/donanım kesintisinde fail-closed durum yönetimi.
  4. *Tasdik:* Kriptografik imza ve attestation doğrulaması.
  5. *Rollback Tecridi:* Çıpanın yerel disk ve VM snapshot yedekleme etki alanından tamamen izole edilmesi. Geri yüklemenin münhasıran **A5 Kapısı** ve operatörce imzalı manifest (`restore_manifest.signed`) ile yapılması; uyuşmazlıkta fail-closed `BLOCKED_ROLLBACK_DETECTED`.
- **Kalan Risk (Residual Risk):** Harici bağımsız güven çıpasının veya operatör imza anahtarının fiziksel tahribatı.
- **Kanıt Derecesi & Gereksinimi:** `CONTRADICTION_IDENTIFIED` $\to$ `NEEDS_EVIDENCE`. `NS-23` (Rollback tespiti) testi gereklidir.
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* TPM/NVRAM veya harici bağımsız imza sunucusu tabanlı bir dış güven çıpası olmadan salt yerel disk mühürleri geri yükleme bütünlüğünü garanti etmekte yeterli midir?

---

### A1-F-013: Ampirik İşletim Sistemi Sınırı ve Yetenek Kanıtı Yokluğu
- **Kapsam & Referans:** C-01–08, NORM-06, OB-01–10, NS-01–25; PR #109, PR #111, PR #114, PR #116.
- **İddia (Claim):** İkili eksen yaklaşımı (Mimari Tasarım Önkoşulları vs. Ampirik OS Kanıtları) A1 mimari değerlendirmesini döngüsel kilitlenmeden kurtarır (`HYPOTHESIS_FORMALIZED`).
- **Tehdit & Kötüye Kullanım (Threat):** Tasarımın kağıt üzerinde kusursuz görünmesine rağmen fiili Linux çekirdeğinde beklenmeyen davranış sergilemesi ve test edilmemiş sistemin güvenli varsayılması.
- **Karşı-Örnek & Çelişki (Counter-Example):** A1 aşamasında 35 testin tamamı `NOT_RUN` durumundadır. Eğer A1'de test kanıtı zorunlu tutulursa A2'ye geçilemez; A2'ye geçilmeden test ortamı kurulamaz. Bu mantıksal bir kilitlenmedir (circular dependency).
- **Önerilen Düzeltme:** İkili eksen modelinin tavizsiz uygulanması:
  - *Eksen 1 (A1 Mimari Kapısı):* Tasarım şartları, tehdit modelleri ve mitigasyonlar onaylanır (`Koşullu Ertelenen Doğrulama`).
  - *Eksen 2 (Nihai M3 & NORM-06 Kapısı):* Ampirik 35 test koşturulup PASS kanıtı toplanmadan NORM-06 ve M3 KESİNLİKLE `BLOCKED` kalır.
- **Kalan Risk (Residual Risk):** Çekirdek alt sürümlerinde öngörülemeyen davranış farklılıkları.
- **Kanıt Derecesi & Gereksinimi:** `HYPOTHESIS_FORMALIZED` (Metodolojik mantıksal modelleme) / `NEEDS_EVIDENCE` (Fiili test koşuları; 35/35 `NOT_RUN`).
- **Açık Karar Engeli & Denetçi Sorusu:** *Soru:* A1 aşamasında mimari tasarım onayının verilip ampirik işletim sistemi testlerinin (35 test) A4 aşamasına ertelenmesi, nihai M3/NORM-06 kilitlerinin ise testler tamamlanana kadar BLOCKED tutulması kabul edilebilir bir güvenlik mühendisliği pratiği midir?

---

## 5. Tespit Edilen Yeni Tutarsızlıklar ve REWORK Bulguları

Bu ön denetim sırasında kanonik belgeler arasında tespit edilen ve ileride sistemin güvenliğini tehdit edebilecek **5 kritik teknik husus** aşağıda tam dosya, başlık ve alıntılarla kaydedilmiştir:

### REWORK-01: Cgroup Sinyalleme Çıkmazı ve `cgroup.freeze` Aday Analizi
- **İlgili Dosya & Satır:** `docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` §4.1 (Satır 180–211); `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-007 (Satır 183–204).
- **Tam Alıntı:**
  > "Denetçi, cgroup.procs içindeki PID'leri okuyup pidfd_open ile açar, kimlik/cgroup doğrulaması yapar ve pidfd_send_signal ile sırayla SIGTERM ve süre aşımında SIGKILL iletir."
- **Teknik Değerlendirme & Çekirdek Gerçekleri:** Süreçler aktif olarak çalışırken ve hızla çatallanırken `cgroup.procs` dosyasını okuyup tek tek sinyal göndermek TOCTOU yarışına yol açabilir. NORM-02 toplu sinyalleri ve `cgroup.kill`'i yasaklamıştır. Ancak cgroup v2 dondurucusu (`cgroup.freeze = 1`) mekanizması da tek başına deterministik nihai reçete olarak dayatılamaz:
  1. *Dondurulmuş Görevlerin Çıkışı:* Dondurulmuş (`frozen`) süreçler `SIGKILL` aldığında çekirdek tarafından derhal temizlenebilse de, `SIGTERM` gibi yakalanabilir sinyaller süreç çözülene (`thaw`) kadar teslim edilemez ve işlenemez.
  2. *Freeze/Thaw Yarışı:* Dondurma komutu verildikten sonra çekirdeğin tüm görevleri durdurması zaman alabilir; bu nedenle `cgroup.events` dosyasında `frozen 1` teyidi alınmadan PID listesine güvenilemez.
  3. *Normatif Sınır:* NORM-02'nin tekil süreç hedefleme ilkesi korunmalıdır. `cgroup.freeze` mekanizması NORM-02'yi değiştiren bir zorunluluk değil, yarış durumlarını azaltmak üzere ayrı bir normatif ve ampirik inceleme gerektiren bir **ADAY MİTİGASYON (CANDIDATE)** olarak konumlandırılmalıdır.
- **Gerekli Tasarım Şartı:** `cgroup.freeze` adaylığı, dondurma/çözme durum makinesi ve `cgroup.events frozen` teyit protokolü ile birlikte A2/A4 test kapsamına bir aday mitigasyon olarak sunulmalıdır.

### REWORK-02: `sync_pipe` Pre-exec Bariyeri, Fork-Safety ve Launcher Seçenekleri
- **İlgili Dosya & Satır:** `docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` §2.2.1 (Satır 124); `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-006 (Satır 165).
- **Tam Alıntı:**
  > "Child fork edildikten hemen sonra durdurulur (read() bekler); denetçi PID'yi cgroup'a yazıp üyeliği teyit edene kadar child execve çağıramaz."
- **Teknik Değerlendirme & Çekirdek Gerçekleri:**
  - `fork` sonrasında child süreçte yeni bir Python yorumlayıcısının, site-packages ve C-extension'ların baştan başlatıldığı iddiası doğru değildir; child bellek alanı ebeveyn sürecin adres alanının COW (copy-on-write) kopyasıdır.
  - Ancak standart Python `subprocess.Popen` mekanizmasında kullanılan `preexec_fn` kancaları, çok iş parçacıklı (`multithreaded`) Python süreçlerinde POSIX async-signal-safety ihlalleri, dahili bellek ayırıcı kilitlenmeleri (allocator mutex deadlocks) ve GIL çatışmaları nedeniyle tehlikelidir ve Python resmi dokümantasyonunda önerilmez.
  - Bu riskler gerçektir; fakat bu gerekçe tek başına "statik C/Rust launcher zorunludur" hükmünü ispatlamaz.
  - *Gereksinimler ve Seçenekler:* Fork-safe minimal child yolunun temel gereksinimi, fork ile exec arasında yalnızca async-signal-safe sistem çağrılarının (`read`, `close`, `execve`) çalıştırılmasıdır. `posix_spawn` API'si ise yalnızca dosya eylemleri ve sinyal maskelemelerini desteklediğinden, doğrudan pipe bariyeri veya cgroup yazımı yapamaz. Bu nedenle:
    1. Ayrı minimal bir C başlatıcı shim (`qit-launcher`),
    2. Tek iş parçacıklı izole helper süreç,
    3. veya dikkatle sınırlandırılmış async-signal-safe bir fork yolu,
    birer mimari alternatif olarak değerlendirilmeli, tekil bir ikili dayatılmamalıdır.

### REWORK-03: F-005 "Sıfır Gecikme" (Zero-Lag) Kuralının Eşzamanlı İş Yüklerinde Doğrulama Açlığına (Starvation) Yol Açması
- **İlgili Dosya & Satır:** `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-005 (Satır 141–142); `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §1 Tablo F-005 (Satır 35).
- **Tam Alıntı:**
  > "Doğrulayıcı, snapshot manifestindeki hash ile canlı defterin güncel commit hash'ini doğrular; doğrulama anına kadar canlı defterde yeni bir commit gerçekleşmişse... doğrulama derhal fail-closed reddedilir (SNAPSHOT_STALE_ERROR). Canlı defterde doğrulama anına kadar commit değişimi toleransı sıfırdır (zero-lag invariant)."
- **Teknik Değerlendirme & Çekirdek Gerçekleri:** Canlı bir üretim defterinde birden fazla vaka işlenirken snapshot doğrulaması zaman alabilir. Bu sürede başka bir vakanın commit edilmesi durumunda canlı defter tepe commit hash'i değişir ve doğrulanmakta olan geçerli vaka haksız yere `SNAPSHOT_STALE_ERROR` alarak açlığa (starvation) düşer.
- **Gerekli Tasarım Şartı:** Doğrulama kuralı "canlı defterin tepe noktası" ile değil, vakanın tamamlandığı andaki "vaka kapanış commit SHA'sı" ve manifestosu ile sınırlandırılmalıdır.

### REWORK-04: F-001 Soyut Unix Soketleri (Abstract Sockets) ve Ağ Ad Alanı İzolasyonu
- **İlgili Dosya & Satır:** `docs/m3/WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` §3.3 (Satır 182–187); `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-001 / F-008.
- **Tam Alıntı:**
  > "InaccessiblePaths=/var/lib/qit /var/backup/qit /run/qit ... PrivateNetwork=yes ... RestrictAddressFamilies=AF_UNIX"
- **Teknik Değerlendirme & Çekirdek Gerçekleri:**
  - Linux çekirdeğinde soyut ad alanı Unix soketleri (`abstract UNIX domain sockets`, ilk baytı `\0` olanlar) dosya sisteminde yer almaz; bu nedenle `InaccessiblePaths` direktifi soyut soketleri filtreleyemez.
  - Ancak mevcut kanonik plan (`WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` §3.3) zaten worker için `PrivateNetwork=yes` ve `CLONE_NEWNET` seçeneklerini belirterek worker'ı ayrı bir ağ ad alanına (`network namespace`) almayı öngörmüştür. Soyut soketler ağ ad alanına bağlı olduğundan, izole ağ ad alanındaki worker ana makinenin soyut soketlerine erişemez.
  - Dolayısıyla bu durum kanonik belgeler arasında yeni bir çelişki değil, **`ALREADY_MITIGATED_ON_PAPER / NEEDS_EVIDENCE`** niteliğindedir.
  - *Gerçek Boşluk:* Kağıt üzerindeki bu mitigasyonun ampirik olarak test edilmemiş olmasıdır (`OB-04` ve `NS-25` testleri `NOT_RUN` durumundadır). Ampirik test senaryolarında soyut soket erişim denemelerinin açıkça yer alması gerekmektedir.

### REWORK-05: F-012 Dış Güven Çıpası Rollback Sınırları ve Mimari Şartlar
- **İlgili Dosya & Satır:** `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` §3 F-012 (Satır 304–307); `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §1 Tablo F-012 (Satır 42).
- **Tam Alıntı:**
  > "SQLite defteri dışındaki bağımsız, güvenilir bir dış çıpa (External Trust Anchor — ör. işletim sistemi seviyesinde mühürlü durum dosyası, donanımsal monoton sayaç/TPM NVRAM veya bağımsız harici audit log sunucusu)..."
- **Teknik Değerlendirme & Çekirdek Gerçekleri:**
  - "İşletim sistemi seviyesinde yerel mühür dosyası" yerel disktedir; sanallaştırılmış ortamlarda VM snapshot'ı veya blok disk yedeği geri yüklendiğinde defterle birlikte geri sarılır ve rollback tespit edilemez.
  - Ancak TPM NVRAM veya RFC 3161 zaman damgası da sihirli çözümler değildir: TPM NVRAM monoton sayaç olarak özel indeks ve politika (`TPMA_NV_COUNTER`) tanımlanmasını gerektirir; RFC 3161 zaman damgası ise eski durumun varlığını ispatlar ama tek başına sistemin eski bir duruma döndürülmesini engelleyemez.
- **Gerekli Tasarım Şartları:** Dış güven çıpası tek bir bileşene indirgenmemeli; şu 5 ayrı şart halinde tanımlanmalıdır:
  1. *Güven Kökü (Root of Trust):* Donanımsal TPM/HSM veya bağımsız uzak servis.
  2. *Monotonluk:* Donanımsal monoton sayaç veya harici append-only distributed log / WORM ledger.
  3. *Liveness ve Erişilebilirlik:* Ağ/hizmet kesintisinde fail-closed operasyon kuralları.
  4. *Anahtar ve Tasdik:* Çıpa kanıtlarının kriptografik imza/attestation doğrulaması.
  5. *Yedekleme Etki Alanı Tecridi (Backup Domain Separation):* Çıpanın korunan sistemin VM snapshot ve yerel disk yedekleme sınırlarının tamamen dışında tutulması.

---

## 6. Somut Karar Engelleri (Blockers) ve Bağımsız Dış Denetçiye Sorular

A1 kapısının resmi insan onayına sunulabilmesi için aşağıdaki 6 somut karar engeli ve bağımsız güvenlik denetçisine yöneltilen sorular ayrıştırılmıştır:

| Engel No | Engel Başlığı & Kapsam | Mevcut Durum | Çözüm İçin Zorunlu Şart |
| :--- | :--- | :--- | :--- |
| **BLK-01** | **Dış Güvenlik Denetçisi İncelemesi** | `NOT_PERFORMED` | Resmi bağımsız harici güvenlik uzmanı/kuruluşu tarafından bu rapordaki 13 sorunun yazılı incelenmesi ve değerlendirme raporu sunulması. |
| **BLK-02** | **İnsan Operatör Kararı** | `PENDING` | Dış denetçi raporu sonrasında insan operatörün A1 kararını izlenebilir şekilde onaylaması (A2 izni insan onayına tabidir). |
| **BLK-03** | **Ampirik OS Kanıtı (35 Test)** | `NOT_RUN` (35/35) | A2/A4 yetkili sentetik ortamında `NS-01–25` ve `OB-01–10` testlerinin tamamının koşturularak ampirik kanıt üretilmesi; NORM-06 ve M3 ancak bu testler PASS olduğunda açılabilir. |
| **BLK-04** | **Dış Güven Çıpası (External Trust Anchor)** | `OPEN_DESIGN` | Rollback etki alanı dışındaki bağımsız çıpa mimarisinin 5 tasarım şartı (güven kökü, monotonluk, erişilebilirlik, tasdik, yedekleme tecridi) doğrultusunda kesinleştirilmesi (F-012). |
| **BLK-05** | **Kurtarma (Recovery) Blokajı** | `RECOVERY_BLOCKED` | `qit-admin unlock-crash` gibi kurtarma prosedürlerinin şu an yetkisiz olması; çökmede katı fail-closed `BLOCKED` kilitlenmenin korunması; kurtarmanın A5 kapısına ertelenmesi. |
| **BLK-06** | **DEC-0025 Hassas Girdi Dokunulmazlığı** | `UNVERIFIED_LOCAL_INPUT` | Yerel hassas girdinin açılmaması, okunmaması, hashlenmemesi ve loglanmaması kuralının korunması. |

### Bağımsız Dış Denetçiye Yöneltilen 13 Odaklı Soru:
1. **(F-001):** Host dosya sistemi ebeveyn zinciri (`root:root 0755`), systemd `ProtectSystem=strict` ve `InaccessiblePaths`, mikro-VM veya tam konteyner izolasyonu olmaksızın worker'ın defter manipülasyonunu engellemekte yeterli midir?
2. **(F-002):** `SO_PEERCRED` ötesinde operatör oturum belirteci ve defter çapraz teyidi olmaksızın yerel bir imza soketinin kör imza oraklına dönüşmesi engellenebilir mi?
3. **(F-003):** Dağıtık olmayan tekil defter yapısında önbelleksiz atomik sorguyla iptal gecikmesi sıfır kabul edilebilir mi? İptal anında çalışan tüm aktif worker'ların derhal zorla sonlandırılması kuralı eklenmeli midir?
4. **(F-004):** Canlı SQLite defterinde `-shm` dosya çatışmalarını önlemek için izole Unix soket RPC servisi tek zorunlu mimari model yapılmalı mıdır?
5. **(F-005):** Eşzamanlı commit trafiği altında snapshot doğrulamasının açlığa (starvation) düşmesini engellemek için vaka bazlı commit SHA mühürlemesi yeterli midir?
6. **(F-006):** Worker torun süreçlerinin (`grandchildren`) reparenting riskini tamamen önlemek için `PR_SET_CHILD_SUBREAPER` yerine doğrudan izole PID namespace (`CLONE_NEWPID`) kullanımı zorunlu tutulmalı mıdır?
7. **(F-007):** NORM-02'nin mutlak `cgroup.kill` yasağı altında süreçleri dondurmak (`cgroup.freeze = 1`) hedefli pidfd yarışlarını çözmek için yeterli bir aday mitigasyon mudur, yoksa yaprak cgroup için kontrollü `cgroup.kill` istisnası normatif olarak tanımlanmalı mıdır?
8. **(F-008):** Seccomp ile `sendmsg`/`recvmsg` sistem çağrılarının toptan engellenmesi OR-Tools CP-SAT ve OpenBLAS çalışma zamanlarıyla tam uyumlu mudur, yoksa eBPF LSM düzeyinde kontrol mesajı denetimi mi gereklidir?
9. **(F-009):** Pre-admission çökme durumlarında sistemin fail-closed `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenmesi operasyonel risk yaratsa da en yüksek güvenlik için tek kabul edilebilir yaklaşım mıdır?
10. **(F-010):** Fiziksel cgroup silinmesi (`rmdir`) sonrasında ancak defter commit öncesinde gerçekleşen çökmelerin otomatik replay yerine katı `BLOCKED` kilitlenmeyle insan onayına bırakılması güvenlik bütünlüğünü garanti etmek için zorunlu mudur?
11. **(F-011):** Konteynerize ortamlarda `boot_id` sabitliğine karşı tmpfs tabanlı tek kullanımlık `instance_nonce` oturum bağlama mekanizması yeterli bir güvence sağlar mı?
12. **(F-012):** TPM/NVRAM veya harici bağımsız imza sunucusu tabanlı bir dış güven çıpası olmadan salt yerel disk mühürleri geri yükleme bütünlüğünü garanti etmekte yeterli midir?
13. **(F-013):** A1 aşamasında mimari tasarım onayının verilip ampirik işletim sistemi testlerinin (35 test) A4 aşamasına ertelenmesi, nihai M3/NORM-06 kilitlerinin ise testler tamamlanana kadar BLOCKED tutulması kabul edilebilir bir mühendislik yaklaşımı mıdır?

---

## 7. Sonuç ve Durum Değişmezliği Tescili

Bu iç teknik ön denetim çalışması sonucunda:
1. 13 güvenlik bulgusunun tamamı analitik ve kuramsal yöntemlerle kapsamlı bir ön denetimden geçirilmiş (35 ampirik işletim sistemi testi `NOT_RUN` kalarak); kanıt dereceleriyle etiketlenmiştir.
2. Kanonik dokümanlar arasındaki 5 kritik teknik husus ve tasarım boşluğu (`REWORK-01` – `REWORK-05`) dosya ve satır alıntılarıyla izlenebilir biçimde kayda geçirilmiştir.
3. İlk ChatGPT gözlemlerinin tamamı teknik gerekçelerle incelenmiş; soyut soketler, `cgroup.freeze` adaylığı, Python fork-safe child yolları, RPC kuyruk yarışları ve rollback etki alanı sınırları derinleştirilmiştir.
4. **Proje Durum Değişmezleri:**
   - A1 Karar Kapısı Durumu: `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`
   - A2–A5 Yetki Durumu: `NOT_AUTHORIZED`
   - M3 Genel Durumu ve NORM-06: `BLOCKED`
   - PR-A/PR-B Testleri: 35/35 `NOT_RUN`
   - Recovery (Kurtarma): `BLOCKED`
   - DEC-0025 Hassas Girdi: `UNVERIFIED_LOCAL_INPUT`
   - Korunan Repo Durumu: `/home/vest/QIT` ana ağacında sıfır değişiklik; tüm çalışma izole worktree üzerinde tamamlanmıştır.
