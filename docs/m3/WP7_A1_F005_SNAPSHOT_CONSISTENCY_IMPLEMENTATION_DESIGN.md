# WP7 A1 — A1-F-005 Snapshot Tazeliği ve Tutarlılık Gecikmesi Uygulanabilir Teknik Çözüm Tasarımı

**Belge Kimliği:** `docs/m3/WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md`  
**Statü:** `PENDING` Mimari Mitigasyon ve Teknik Çözüm Tasarımı — Yalnızca Dokümantasyon  
**Hedef Güvenlik Bulgusu:** `A1-F-005` (MEDIUM / REWORK) — Salt-Okunur Doğrulayıcıda Snapshot Tazeliği ve Tutarlılık Gecikmesi  
**İlgili Kararlar ve Normlar:** C-03; NORM-06, NORM-07, NORM-08, NORM-09, NORM-11, NORM-12; NS-18, NS-20, OB-03; REWORK-03  
**İkincil Bağımlılık:** `A1-F-012` (HIGH / OPEN — Bağımsız Dış Güven Çıpası), `A1-F-013` (CRITICAL / NEEDS_EVIDENCE — A1 Tasarımı: Koşullu Ertelenen Doğrulama; Nihai M3/NORM-06: BLOCKED)  
**Otorite ve Dayanak:** Bu belge, QIT M3/WP7 A1 Güvenlik Mimarisi Kapanış Paketi ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md) §3 F-005), İç Teknik Ön Denetim Raporu ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) §2.2, REWORK-03), Bağımsız Dış Denetçi Delta ve Karar Matrisi ([`WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`](WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md) §2 F-005, §4.1) ve ChatGPT REWORK incelemesi doğrultusunda hazırlanmış resmi teknik çözüm tasarımıdır.

---

> [!CAUTION]
> **Önemli Güvenlik Sınırı ve Yetki Bildirimi:**
> 1. Bu belge **A1 veya A2 kararlarının resmi kabulü (ACCEPT) veya yetkilendirilmesi (AUTHORIZED) DEĞİLDİR**. Bağımsız dış denetim ve insan operatör onayının yerine geçmez.
> 2. Bu belge; işletim sistemi yapılandırması, systemd servisleri, kullanıcı/grup (UID/GID), SQLite veritabanı, çekirdek cgroup'ları, dosya sistemi bağlama noktaları veya gerçek snapshot/kurtarma (recovery) mekanizmaları üzerinde **hiçbir fiili değişiklik yapmaz ve çalıştırmaz**.
> 3. Kodlama, yazılım yaması, test çalıştırma, canlı DB göçü veya test suite icrası **KESİNLİKLE YOKTUR**.
> 4. `A1-F-005` bulgusu kapatılamaz (`CLOSED` yapılamaz); durumu `OPEN / REWORK` olarak kalır.
> 5. `A1-F-013` ilkesi uyarınca, A1 kapısı mimari bir değerlendirme kapısıdır; A2–A5 aşamaları `NOT_AUTHORIZED` durumundadır. `NS-18`, `NS-20` ve `OB-03` testlerinin ampirik işletim sistemi kanıtları A4 aşamasına ertelenmiştir ve şu anda **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler yetkili izole ortamda koşturulmadan ampirik olarak PASS sayılamaz ve nihai M3 / NORM-06 kapanışı ile kurtarma (recovery) **BLOCKED** kalmaya devam eder.
> 6. Hassas `DEC-0025` yerel girdisi ve gerçek yetkilendirme anahtarları `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş ve kopyalanmamıştır.

---

## 1. Kanonik Gereksinimler ve Mevcut Kod/Şema Akışının Doğrulanmış Haritası

### 1.1 Kanonik Dokümantasyon Gereksinimleri
Kanonik M3 belgelerinde doğrulayıcı (`qit-verifier`) ve snapshot mekanizması için tanımlanan temel ilkeler şunlardır:
1. **C-03 ve NORM-06 (Salt-Okunur İzolasyon):** Doğrulayıcı servis (`qit-verifier`), canlı deftere (`benchmark_ledger.sqlite3`) doğrudan yazamaz, şema değiştiremez ve yan etki üretemez.
2. **NORM-07 ve NORM-12 (Asimetrik Fiziksel Temizlik ve Kurtarma Kilidi):** Fiziksel cgroup temizliği (`rmdir`) ve proses sonlandırma, SQLite veritabanı motorunun dışındaki işletim sistemi düzeyinde fiziksel bir işlemdir. Yalın boolean beyanlar (`verified_cleanup = True/False`) kesinlikle yasaktır (NORM-07). Tekil UID/ana bilgisayar ortamında işletim sistemi güven sınırı doğrulanamadığından bant içi otomatik kurtarma tamamen kilitlidir (NORM-12).
3. **NORM-08 (Monotonik Durum Bütünlüğü ve Sıfır Tekrar):** `max_retries = 0` kuralı katıdır. Başarısız, zaman aşımına uğramış veya yetim kalan hiçbir vaka otomatik olarak yeniden çalıştırılamaz veya geriye dönük durum değiştirilemez.
4. **NORM-11 (Yetki Tüketiminin Korunması):** `consumed_authorizations` tablosundaki tüketim kaydı vaka başlatma anında atomik olarak işlenir; hiçbir kurtarma veya doğrulama işlemiyle atlatılamaz.
5. **Kanonik F-005 İddiası ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md) §3 F-005):**
   > *"Snapshot manifest hash'i ile canlı defter hash'i doğrulanır; doğrulama anına kadar canlı defter commit değişimi toleransı sıfırdır (`zero-lag invariant`)."*
6. **İç Ön Denetim Tespiti ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) §2.2, REWORK-03):**
   > *"Eşzamanlı vaka akışında snapshot doğrulama süresi boyunca başka vakaların deftere commit girmesi doğaldır ve geçerli vakaların sürekli bayat sayılarak açlığa (`starvation`) düşme riskini doğurur. Doğrulama kuralı canlı tepe hash'i yerine vaka bazlı mühürlü commit SHA'sı ile sınırlandırılmalıdır."*

---

### 1.2 Gerçek Kod Tabanı Haritası (Salt-Okunur İnceleme)

Mevcut depoda SQLite defter işlemleri [`experiments/m3/benchmark_ledger.py`](../../experiments/m3/benchmark_ledger.py) modülünde yürütülmektedir. Bu modülün ana daldaki (`origin/main`) somut durumu ve satır aralıkları doğrulanmıştır:

| Bileşen / İşlev | İlgili Dosya ve Doğrulanmış Satır Referansı | Mevcut Gerçek Davranış |
| :--- | :--- | :--- |
| **SQLite Bağlantı Pragmaları** | [`benchmark_ledger.py#L1318-L1345`](../../experiments/m3/benchmark_ledger.py#L1318-L1345) | `_open_connection()` içinde `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = FULL;`, `PRAGMA foreign_keys = ON;`, `PRAGMA busy_timeout = 60000;`. |
| **Transaction Yönetimi** | [`benchmark_ledger.py#L1347-L1377`](../../experiments/m3/benchmark_ledger.py#L1347-L1377) | `_transaction()` bağlam yöneticisi üzerinden serialized `BEGIN IMMEDIATE` çalıştırılır. |
| **İşlem Tabloları DDL** | [`benchmark_ledger.py#L140-L278`](../../experiments/m3/benchmark_ledger.py#L140-L278) | `benchmark_runs` (#L140-L150), `case_records` (#L152-L190), `consumed_authorizations` (#L192-L208), `cleanup_proofs` (#L211-L260), `consumed_cleanups` (#L262-L278) DDL tanımları. |
| **Vaka Başlatma ve Token Tüketimi** | [`benchmark_ledger.py#L1738-L1850`](../../experiments/m3/benchmark_ledger.py#L1738-L1850) | `claim_and_consume_case`: Token doğrulama, `consumed_authorizations` tüketimi ve `case_records` (`PENDING -> RUNNING`) geçişi tek `BEGIN IMMEDIATE` işleminde yapılır. |
| **Vaka Sonlandırma Kaydı** | [`benchmark_ledger.py#L2213-L2345`](../../experiments/m3/benchmark_ledger.py#L2213-L2345) | `commit_case_result`: Yalnızca `RUNNING` durumundaki vaka için metriklerin ve terminal durumunun (`COMPLETED`, `FAILED`, `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`) `UPDATE` edilmesi; tüm vakalar bittiğinde run durumunun mühürlenmesi. |
| **Fiziksel Temizlik Kanıtı ve Kurtarma** | [`benchmark_ledger.py#L2403-L2453`](../../experiments/m3/benchmark_ledger.py#L2403-L2453), [`#L1214-L1232`](../../experiments/m3/benchmark_ledger.py#L1214-L1232) | `recover_orphaned_case`: NORM-07 boolean yasağı ve NORM-12 single-UID fail-closed kilidi (`BlockedUnverifiedCleanupError`). C5.2 fiziksel temizlik kanıtı (`cleanup_proof_relational_row`) yalnızca fiziksel `rmdir` sonrası orkestratörce üretilir; DB transaction'ı ile fiziksel temizlik ayrı katmanlardadır. |

---

### 1.3 Kodda Kesinlikle MEVCUT OLMAYAN İşlevlerin Tespiti (No-Ghost-Features)
Denetlenebilirlik ve dürüstlük ilkesi gereğince, mimari belgelerde bahsi geçen ancak mevcut kod tabanında **henüz yer almayan** işlevler şunlardır:

1. **Snapshot Üretim Mekanizması:** Kodda `sqlite3_backup` çağrısı, `sqlite3.Connection.backup()`, anlık veritabanı kopyalama veya snapshot oluşturma (`create_snapshot`) işlevi **YOKTUR**.
2. **Snapshot Manifestosu:** `snapshot_manifest.json` şeması, oluşturulması, imzalanması veya ayrıştırılması için yazılmış hiçbir kod **YOKTUR**.
3. **Özel Hata Sınıfları:** Kod tabanında `SNAPSHOT_STALE_ERROR`, `SnapshotStaleError` veya snapshot zaman aşımı sınıfları **YOKTUR**.
4. **Defter Kriptografik Hash Zinciri:** `case_records` veya `benchmark_runs` tablolarında her commit'in SHA-256 zincir bağlantısını tutan bir `commit_sha`, `parent_commit_sha` veya `monotonic_event_seq` sütunu **YOKTUR** (yalnızca çalıştırma başında sabit `git_head` ve `protocol_sha256` kaydedilmektedir). Ağaç yapısı (Merkle tree) bulunmamaktadır.
5. **İzole Doğrulayıcı RPC Servisi:** `/run/qit/verifier/verifier.sock` Unix soketini dinleyen bağımsız bir `qit-verifier` süreci veya RPC protokolü **YOKTUR**.

> [!IMPORTANT]
> A1-F-005, mevcut çalışan bir kodun düzeltilmesi değil; **tasarlanması gereken bir mimari standart ve şartnamedir**. Aşağıdaki çözüm tasarımı, ileride yapılacak kodlamaya temel teşkil edecek eksiksiz mimari spesifikasyondur.

---

## 2. Üç Snapshot ve Tutarlılık Seçeneğinin Koşullu Analizi

İç teknik ön denetim ve bağımsız dış denetçi delta matrisi doğrultusunda üç mimari seçenek incelenmiştir:

1. **Seçenek 1 (Kanonik Tasarım):** Canlı Tepe Hash Sıfır Gecikme (`Zero-Lag Invariant`) Modeli.
2. **Seçenek 2 (İç Ön Denetim Adayı):** Vaka Bazlı Mühürlü Commit SHA Modeli (Bağlantılı Hash Günlüğü).
3. **Seçenek 3 (Alternatif Kontrol):** Snapshot Sırasında Canlı Deftere Global Yazma Bariyeri (Transaction Freeze).

```mermaid
flowchart TD
    subgraph S1["Seçenek 1: Canlı Tepe Hash Zero-Lag"]
        direction TB
        A1["Snapshot Alındı (T1)<br>Head: SHA-A"] --> B1["Doğrulama Başladı"]
        B1 -.->|"Eşzamanlı Vaka Commit (T1.5)<br>Head -> SHA-B"| C1["Canlı Head İlerledi"]
        B1 --> D1["Doğrulama Bitişi (T2)"]
        D1 --> E1{"Snapshot SHA-A == Canlı SHA-B?"}
        E1 -- Hayır --> F1["FAIL-CLOSED: SNAPSHOT_STALE_ERROR<br>(Yüksek Eşzamanlılıkta Açlık Riski)"]
    end

    subgraph S2["Seçenek 2: Vaka Bazlı Mühürlü Commit SHA"]
        direction TB
        A2["Vaka-1 Terminal Commit (T1)<br>Vaka Commit SHA: SHA-X"] --> B2["Snapshot + Manifest (SHA-X)"]
        B2 --> C2["Doğrulama Başladı"]
        C2 -.->|"Eşzamanlı Vaka-2 Commit (T1.5)<br>Head -> SHA-Y"| D2["Canlı Head İlerledi"]
        C2 --> E2["Doğrulama Bitişi (T2)"]
        E2 --> F2{"Snapshot SHA-X == Vaka Commit SHA-X?"}
        F2 -- Evet --> G2["Doğrulama Başarılı (VALID)<br>Koşullu 5 Pencere Denetimi"]
    end

    subgraph S3["Seçenek 3: Global Yazma Bariyeri"]
        direction TB
        A3["Snapshot Başlatıldı (T1)"] --> B3["Deftere Global Yazma Kilidi<br>(EXCLUSIVE Lock)"]
        B3 --> C3["Snapshot Alındı"]
        C3 --> D3["Kilit Açıldı (T1.5)"]
        B3 -.->|"Tüm Diğer Worker'lar Bekletilir"| E3["SQLITE_BUSY / Gecikme Sıçraması"]
    end
```

### 2.1 Koşullu Karşılaştırma Matrisi

Aşağıdaki karşılaştırma, mutlak iddialardan arındırılmış olup belirli iş yükü ve tehdit varsayımlarına dayalıdır:

| Değerlendirme Boyutu | Seçenek 1: Canlı Tepe Hash Zero-Lag (Kanonik) | Seçenek 2: Vaka Bazlı Mühürlü Commit SHA (Aday) | Seçenek 3: Global Yazma Bariyeri (Kilit) |
| :--- | :--- | :--- | :--- |
| **Bütünlük Garantisi** | Canlı defterin $T_2$ anındaki tepe durumuyla birebir örtüşme şartı arar; basit ancak kırılgandır. | Vakanın $T_1$'deki mühürlü hash günlüğü kaydını doğrular; 5 tehdit penceresinin analizine dayanır. | Canlı DB kilitlenerek kopyalama süresince tam duraklatma sağlar. |
| **Tazelik Garantisi** | Canlı tepe tazeliğini hedefler; araya commit girerse bayatlık üretir. | Vakanın commit anına ait durum tazeliğini mühürler. | Snapshot'ın başlatıldığı ana ait donmuş tazelik sağlar. |
| **Eşzamanlılık ve Açlık (Starvation)** | **Koşullu Açlık Riski:** Vaka tamamlama sıklığı doğrulama süresinden yüksek olduğunda, canlı tepe sürekli ilerleyeceğinden doğrulamalar sistematik olarak `SNAPSHOT_STALE_ERROR` ile reddedilir. | **Düşük Açlık Riski:** Başka vakaların araya giren commit'leri doğrulamayı bozmaz. Ancak yoğun yazma altında `sqlite3_backup` sayfa okuma kilitleri gecikirse snapshot alma aşamasında gecikme yaşanabilir. | Sistem geneli yazıcıları beklettiği için iş kuyruğu birikir; vaka tamamlama gecikmesi sıçrar. |
| **İş Yükü Duyarlılığı** | Seyrek ve seri işlerde basitçe çalışır; eşzamanlı ve yoğun paralel akışta kilitlenir. | Hem sıralı hem eşzamanlı vaka akışlarında çalışabilir; hash zinciri ve manifest yönetimi gerektirir. | Yalnızca çok seyrek işlerde uygulanabilir; üretim iş yüklerinde liveness kaybı yaratır. |
| **TOCTOU Dayanıklılığı** | Snapshot alma ile doğrulama arasındaki zaman farkı doğrudan ret üretir. | Mühürlü SHA sabittir; iptal ve geri sarma durumları harici denetim koşullarına bağlıdır. | Kilit altında yarış durumu önlenir; maliyeti liveness kaybıdır. |
| **Sistem Verimi (Throughput)** | Düşük (Mükerrer retler ve bayatlık döngüleri). | Yüksek (Doğrulama asenkron yürütülebilir, yazıcıları engellemez). | Çok Düşük (Tüm yazıcılar snapshot tamamlanana kadar `SQLITE_BUSY` alır). |
| **SQLite WAL Etkileşimi** | Standart okuma transaction'ı. | `sqlite3_backup` sayfa kopyalama adımları + busy/retry yönetimi. | `BEGIN EXCLUSIVE`; checkpointing ve tüm yazıcılar bloke. |
| **Mimari Karmaşıklık** | Çok Düşük (Tekil tepe hash denetimi). | Orta (Bağlantılı hash günlüğü, manifest doğrulayıcı ve 5 pencere kontrolleri). | Düşük/Orta (Kilit yönetimi ve timeout geri çekilmeleri). |
| **Normatif Durum** | Kanonik metinlerdeki mevcut ifade (`CONTRADICTION_IDENTIFIED`). | Aday mimari revizyon önerisi (`REWORK_REQUIRED / PROPOSED`). | Liveness kaybı nedeniyle önerilmeyen alternatif. |

---

### 2.2 Tercih ve Öneri Değerlendirmesi

> [!NOTE]
> **Mimari Tercih Değerlendirmesi (Tavsiye Niteliğinde — Normatif Karar Değildir):**
> - **Seçenek 1 (Zero-Lag):** Yalnızca tek iş parçacıklı, kesin sıralı ve vaka tamamlama aralıklarının doğrulama süresinden çok daha uzun olduğu senaryolarda uygulanabilir. Çoklu worker veya eşzamanlı vaka akışında açlık (`starvation`) riski taşır.
> - **Seçenek 2 (Vaka Bazlı Mühürlü Commit SHA):** QIT'in üretim çizelgeleme vizyonuyla uyumlu, başka commit'lerin araya girmesinden kaynaklanan gereksiz retleri önleyen ve asenkron doğrulamaya olanak tanıyan **en dengeli aday modeldir**.
> - **Seçenek 3 (Yazma Bariyeri):** Snapshot süresince tüm sistemi kilitlediğinden, SLA ve liveness gereksinimlerini ihlal eder; önerilmez.
>
> *Nihai normatif tercih, bağımsız dış denetçinin ve insan operatörün resmi onayına tabidir.*

---

## 3. Önerilen Protokolün Somut Tasarımı (Vaka Bazlı Mühürlü Commit SHA)

Önerilen model; defter durumunun SHA-256 bağlantılı hash günlüğü (`hash-linked log`) ile izlenmesini, vaka sonlanışında durumun vaka bazında mühürlenmesini, `sqlite3_backup` ile kontrollü kopya alınmasını ve salt-okunur doğrulayıcının bu mühür üzerinden çalışmasını tanımlar.

### 3.1 Ayrılmış Yaşam Döngüsü ve Durum Makineleri (State Machines)

Kanonik kurallar (NORM-07, NORM-08, NORM-12) gereğince, **Vaka Yaşam Döngüsü**, **Fiziksel Temizlik Katmanı** ve **Snapshot/Doğrulama Yaşam Döngüsü** birbirinden kesin olarak ayrılmıştır:

```mermaid
stateDiagram-v2
    direction TB

    subgraph CaseLifecycle["1. Vaka Defter Yaşam Döngüsü (Yazıcı: qit-ledger)"]
        [*] --> PENDING: Vaka Kaydedildi
        PENDING --> RUNNING: claim_and_consume_case (BEGIN IMMEDIATE + Token Tüketimi)
        RUNNING --> TERMINAL_SEALED: commit_case_result (BEGIN IMMEDIATE + Hash Log Mührü)
        TERMINAL_SEALED --> [*]: NORM-08 (max_retries=0) Kalıcı Değişmez
    end

    subgraph PhysicalTeardown["2. Fiziksel Cgroup Temizlik Katmanı (İşletim Sistemi / Orkestratör)"]
        RUNNING_PROC: Süreç Çalışıyor
        RUNNING_PROC --> CGROUP_RMDIR: Fiziksel rmdir /sys/fs/cgroup/...
        CGROUP_RMDIR --> CLEANUP_PROOF_MINTED: C5.2 TrustedCleanupProof Üretimi
        note right of CGROUP_RMDIR: Fiziksel temizlik DB transaction dışındadır.
    end

    subgraph VerificationLifecycle["3. Snapshot ve Doğrulama Yaşam Döngüsü (Okuyucu: qit-verifier)"]
        TERMINAL_SEALED --> SNAPSHOT_CAPTURING: sqlite3_backup (Geçici Dosya)
        SNAPSHOT_CAPTURING --> SNAPSHOT_STAGED: fsync + Atomik Rename + Dizin fsync
        SNAPSHOT_STAGED --> SNAPSHOT_READY: Manifest İmzalandı (snapshot_manifest.json)
        SNAPSHOT_READY --> VERIFYING: Verifier Salt-Okunur İnceleme (5 Pencere)
        VERIFYING --> VERIFIED_VALID: 5 Pencere PASS + İmzalar Geçerli
        VERIFYING --> VERIFICATION_REJECTED: Uyuşmazlık / İptal / Güvenlik Kusuru
        VERIFIED_VALID --> [*]: Doğrulama Sertifikası Üretildi (Canlı DB'ye Yazma Yok)
        VERIFICATION_REJECTED --> [*]: Ret Raporlandı (Vaka Terminal Kalır, Retry Yok)
    end
```

#### Durum Makinesi Ayrım Kuralları:
1. **Vaka Terminal Statüsü Dokunulmazdır:** Vaka `commit_case_result` ile bir terminal duruma (`COMPLETED`, `FAILED`, `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `CRASH_ABORTED`) geçtiğinde mühürlenir. NORM-08 uyarınca `max_retries = 0` katıdır; hiçbir doğrulama sonucu veya hata vakanın durumunu geri alamaz veya vakayı yeniden `PENDING` yapamaz.
2. **Doğrulayıcı Canlı Deftere Yazamaz (C-03 / NORM-06):** Doğrulayıcı sürecin (`qit-verifier`) canlı deftere yazma yetkisi kesinlikle yoktur. `VERIFIED_VALID` durumu canlı deftere bir satır yazarak değil; kriptografik olarak imzalanmış bağımsız bir doğrulama sertifikası/makbuzu (`verification_receipt.json`) üretilerek belgelenir.
3. **Doğrulama Reddi Terminal Durumu Bozmaz:** Snapshot doğrulamasının başarısız olması (`VERIFICATION_REJECTED`), doğrulamaya konu vakanın terminal defter kaydını silmez veya değiştirmez; yalnızca o vakanın bağımsız denetim onayını alamadığını kayıt altına alır.

---

### 3.2 Yeni Veri Alanları ve Şema Önerileri (`PROPOSED / NOT_APPROVED`)

Kanonik şemayı sessizce değiştirmemek adına, aşağıdaki şema revizyonları **PROPOSED** olarak tanımlanmıştır:

#### 1. `case_records` Tablosuna Aday Alanlar:
```sql
-- PROPOSED / NOT_APPROVED (Aday Şema Genişletmesi)
ALTER TABLE case_records ADD COLUMN case_commit_sha TEXT;
ALTER TABLE case_records ADD COLUMN monotonic_event_seq INTEGER;
ALTER TABLE case_records ADD COLUMN case_manifest_digest TEXT;
```

#### 2. Yeni `ledger_commit_chain` Tablosu (Bağlantılı Hash Günlüğü):
> [!NOTE]
> Bu yapı bir Merkle ağacı değil; sıralı, her kaydı bir öncekine bağlayan tek boyutlu bir **bağlantılı hash günlüğüdür (hash-linked log)**. Sistem genelindeki olaylar (`KEY_REVOCATION`, `POLICY_UPDATE`, `RUN_INITIALIZED`) belirli bir vakaya ait olmadığından `case_id` alanı zorunlu tutulmamış (NULL olabilir), ancak vaka olaylarında `case_records(manifest_id, case_id)` yabancı anahtarına bağlanmıştır.

```sql
-- PROPOSED / NOT_APPROVED (Kriptografik Durum İzleme Tablosu)
CREATE TABLE IF NOT EXISTS ledger_commit_chain (
    event_seq INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_commit_sha TEXT NOT NULL,
    commit_sha TEXT NOT NULL UNIQUE,
    manifest_id TEXT NOT NULL,
    case_id TEXT, -- Sistem geneli olaylarda (REVOCATION, POLICY) NULL olabilir
    event_type TEXT NOT NULL CHECK(event_type IN (
        'RUN_INITIALIZED', 'CASE_START', 'CASE_TERMINAL',
        'CLEANUP_PROOF_RECORDED', 'KEY_REVOCATION', 'POLICY_UPDATE'
    )),
    canonical_payload_json TEXT NOT NULL,
    event_payload_digest TEXT NOT NULL,
    committed_at_utc TEXT NOT NULL,
    FOREIGN KEY (manifest_id) REFERENCES benchmark_runs(manifest_id),
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records(manifest_id, case_id)
);

CREATE INDEX IF NOT EXISTS idx_commit_chain_manifest_case
ON ledger_commit_chain (manifest_id, case_id);
```

#### 3. Deterministik Kanonik Serileştirme ve Hash Zinciri Tanımı:
Her commit kaydının özeti, RFC 8785 (JSON Canonicalization Scheme - JCS) veya anahtarları katı sıralı UTF-8 JSON formatında serileştirilir. Alanlar arasına etki alanı ayrımı (`domain separation`) öneki uygulanır:

$$\text{commit\_sha} = \text{SHA256}(\text{"QIT_LEDGER_COMMIT_V1:"} \parallel \text{parent\_commit\_sha} \parallel \text{event\_seq} \parallel \text{manifest\_id} \parallel (\text{case\_id} \lor \text{""}) \parallel \text{event\_type} \parallel \text{event\_payload\_digest} \parallel \text{committed\_at\_utc})$$

- **Genesis Kaydı (`RUN_INITIALIZED`):** İlk blok için `parent_commit_sha = "0000000000000000000000000000000000000000000000000000000000000000"` (64 adet sıfır hex) kabul edilir ve payload özeti `benchmark_runs.manifest_content_digest` değerini içerir.
- **Kesin Olay Sıralaması:** Monoton artan `event_seq` sıra numarası ile tam sıralama sağlanır.

#### 4. `snapshot_manifest.json` Veri Yapısı:
```json
{
  "manifest_version": "1.0.0",
  "snapshot_id": "snap-20261109-7f8e3b2a",
  "created_at_utc": "2026-11-09T13:30:00.000000Z",
  "manifest_id": "m-bench-20261109-001",
  "case_id": "case-synthetic-scen-a-01",
  "target_case_commit_sha": "a4f8d93c12...64hex",
  "target_event_seq": 142,
  "parent_commit_sha": "e1b2c3d4...64hex",
  "sqlite_db_attributes": {
    "page_size_bytes": 4096,
    "page_count": 256,
    "file_size_bytes": 1048576,
    "raw_file_sha256": "8c7a6b5c4d...64hex"
  },
  "security_environment": {
    "key_registry_version": 4,
    "policy_version": "2026.11-v1",
    "boot_id": "4b5d6e7f-...",
    "instance_nonce": "9a8b7c6d-..."
  },
  "signing_authority": {
    "signed_by": "qit-ledger",
    "public_key_id": "key-ed25519-ledger-pub-01",
    "signature": "3f4a5b6c...128hex"
  }
}
```

---

### 3.3 Gerçek İşlem Sırası, Atomiklik Sınırları ve Çökme Pencereleri (NORM-07 / NORM-12)

Mevcut kod ve işletim sistemi sınırları doğrultusunda işlem sırası ve atomiklik sınırları şu şekildedir:

1. **Vaka Başlatma Adımı (`claim_and_consume_case`):**
   - Tek `BEGIN IMMEDIATE` işleminde: Yetki token'ı doğrulanır, `consumed_authorizations` tablosuna yazılır ve `case_records` tablosunda vaka `PENDING -> RUNNING` durumuna geçirilir. (Token tüketimi vaka başında tamamlanır; bitişte değil).
2. **Çalıştırma Adımı (İzole Alt Süreç):**
   - Vaka izole cgroup/proses ortamında koşturulur.
3. **Defter Sonlandırma Adımı (`commit_case_result`):**
   - Tek `BEGIN IMMEDIATE` işleminde: `case_records` tablosunda vaka metrikleri güncellenir ve terminal duruma (`COMPLETED`, `FAILED`, `TIMEOUT` vb.) geçirilir. Vaka için `ledger_commit_chain` tablosuna yeni blok eklenir ve üretilen `case_commit_sha` vaka satırına yazılır.
   - Bu transaction **yalnızca ilişkisel veritabanı durumunu atomik olarak mühürler**.
4. **Fiziksel Cgroup Temizliği (İşletim Sistemi Seviyesi):**
   - Orkestratör alt süreci sonlandırır ve `/sys/fs/cgroup/...` cgroup dizinini `rmdir` ile kaldırır.
   - **Kritik Sınır:** Bu fiziksel bir işletim sistemi işlemidir; SQLite veritabanı motoru bir dosya sistemi `rmdir` çağrısını veritabanı transaction'ı içine dahil edemez veya atomik kılamaz.
5. **Fiziksel Temizlik Kanıtının Mühürlenmesi (C5.2 Kanıtı):**
   - Fiziksel temizliğin başarılı olduğu teyit edildikten sonra `TrustedCleanupProof` üretilir.
   - İlgili kanıt kurtarma sürecinde veya ayrı bir kanıt işleminde `cleanup_proofs` ve `consumed_cleanups` tablolarına kaydedilir.

#### Çökme Pencereleri (Crash Windows) ve Güvenlik Güvenceleri:
- **Pencere A (Defter commit edildi, ancak cgroup silinmeden sistem çöktü):** Vaka defterde terminal durumdadır ancak arkasında yetim cgroup bırakmıştır. Kurtarma orkestratörü bu durumu tespit edebilir; ancak NORM-12 uyarınca yetkisiz tek-kullanıcı ortamında bant içi otomatik temizlik kilitlidir.
- **Pencere B (Cgroup silindi, ancak kanıt deftere yazılamadan sistem çöktü):** Cgroup fiziksel olarak temizlenmiştir ancak defterde kanıt eksiktir. NORM-07 gereği boolean beyan yapılamaz; geçerli C5.2 kanıtı olmadan vaka durumu değiştirilemez.

---

### 3.4 SQLite WAL ve Checkpoint ile Etkileşim: Koşullu `sqlite3_backup` Protokolü

Snapshot alınırken canlı SQLite veritabanından tutarlı bir kopya üretmek için:

1. **Yalın Dosya Kopyalama Yasağı:** `cp`, `rsync` veya `dd` gibi harici komutlarla WAL altındaki canlı `.sqlite3` dosyasının kopyalanması KESİNLİKLE YASAKTIR.
2. **Çıplak Checkpoint Yasağı:** `wal_checkpoint(TRUNCATE)` tek başına atomik bir snapshot oluşturmaz; checkpoint sırasında araya giren yazıcılar tutarsızlık yaratabilir.
3. **`sqlite3_backup` Gerçek Davranışı ve Kısıtları:**
   - Python `sqlite3.Connection.backup(target_conn)` API'si (C `sqlite3_backup_step()`) kullanılır.
   - **Kilit ve Retry/Busy Davranışı:** `sqlite3_backup` işlemi kaynak veritabanında sayfa kopyalama adımları sırasında kısa süreli okuma kilitleri tutar. Canlı yazıcılar (`BEGIN IMMEDIATE`) işlem yaparken backup `SQLITE_BUSY` veya `SQLITE_LOCKED` alabilir. Bu nedenle backup motoru, üstel geri çekilmeli (`exponential backoff`) bir retry mekanizması ve net bir zaman aşımı ile donatılmalıdır. Yazıcıları tamamen engellemez ancak yoğun yazma trafiğinde backup süresi uzayabilir.
   - **Kaynak Bağlantı Kısıtı:** Backup devam ettiği sürece kaynak bağlantı (`source_conn`) üzerinden eşzamanlı başka sorgu çalıştırılamaz.
   - **WAL Checkpoint Etkileşimi:** Backup sürerken canlı veritabanında checkpoint çalıştırılması kilit çatışmasına veya backup'ın yeniden sayfa kopyalamasına neden olabilir.
4. **Güvenli Dosya Yayımlama Protokolü (Safe Publishing):**
   - Snapshot doğrudan hedef dosyaya yazılmaz; aynı dosya sistemindeki güvenli geçici dizinde benzersiz bir geçici dosyaya (`<snapshot_id>.sqlite3.tmp`) yazılır.
   - `target_conn.close()` sonrası dosya tanıtıcısı üzerinde POSIX `fsync()` çalıştırılarak veriler diske mühürlenir.
   - Geçici dosya, atomik isim değiştirme (`os.replace` / POSIX `rename`) ile nihai hedef yola taşınır.
   - Üst dizinin dosya tanıtıcısı üzerinde `fsync()` çalıştırılarak dizin girişinin kalıcılığı garanti edilir.
   - Dosya öznitelikleri kısıtlanır ve dosyanın `raw_file_sha256` özeti hesaplanarak manifestoya yazılır.

---

## 4. Beş Tehdit Penceresinin Koşullu Analizi ve Çözüm Gereksinimleri

Vaka bazlı mühürlü modelin güvenliği, vakanın commit edildiği an ($T_1$) ile bağımsız doğrulayıcının incelemeyi tamamladığı an ($T_2$) arasında açılan 5 kritik güvenlik penceresinin yönetimine bağlıdır:

```
 Zaman Akışı:
 [T1: Vaka Terminal Commit] ---------------- Pencere (T1 -> T2) ----------------> [T2: Doğrulama Bitişi]
    |                                                                                   |
    +--> 1. Anahtar İptal Penceresi (Key Revocation)                                    |
    +--> 2. Defter Geri Sarma Penceresi (Ledger Rollback)                               |
    +--> 3. Güvenlik Politikası Değişim Penceresi (Policy Drift)                        |
    +--> 4. Hash Günlüğü Bütünlüğü Penceresi (Proof Chain Continuity)                   |
    +--> 5. Snapshot Sayfa Bütünlüğü ve Olay Doğrulama (Page & Event Verification)      |
```

### 4.1 Pencere 1: Anahtar İptal Penceresi (Key Revocation Window)
- **Tehdit:** Vaka $T_1$'de geçerli bir operatör anahtarıyla commit edilmiş; ancak $T_1$ ile $T_2$ arasında o anahtarın güvenliği ihlal edildiği için iptal edilmiş (`REVOKED`) olabilir.
- **Çözüm Seçenekleri (Dış Denetçi Karar İhtiyacı — Kesinleşmemiş Kural):**
  - *Seçenek A (Katı Fail-Closed):* Doğrulama anında ($T_2$) anahtar `REVOKED` ise, vakanın ne zaman imzalandığına bakılmaksızın doğrulama reddedilir.
  - *Seçenek B (Yürütme Anı Geçerliliği ve Yetkisiz Kullanım Zamanı):* İptal kaydında `revoked_at_utc` ve bilinen ihlal başlangıç zamanı yer alır. $T_1 < revoked_at_utc$ ve ihlal öncesi ise geçerli kabul edilir; aksi halde reddedilir.
  - *Seçenek C (Karantina ve İnsan Denetimi):* İptal edilmiş anahtarla imzalanan tüm geçmiş çalışmalar otomatik olarak karantinaya alınır ve insan operatör onayına sunulur.
  - *Statü:* Bağımsız dış denetçinin ve operatörün kararına tabidir; henüz yürürlükte bir normatif kural yoktur.

---

### 4.2 Pencere 2: Defter Geri Sarma Penceresi (Ledger Rollback Window)
- **Tehdit:** Saldırgan $T_1$'den sonra sistemi eski bir disk imajına geri döndürerek defteri geri sarabilir. Yerel dosya sistemi tek başına bu manipülasyonu tespit edemez.
- **Çözüm Gereksinimi ve Sınırlar:**
  - Yerel defter tek başına "kesin rollback tespiti" sağlayamaz; güvence, bağımsız bir harici güven çıpasının (`A1-F-012` — TPM 2.0 NVRAM monoton sayaç veya harici WORM denetim günlüğü) varlığına koşulludur.
  - **A1-F-012 Durumu:** Bağımsız dış çıpa entegrasyonu henüz seçilmemiş ve onaylanmamıştır.
  - **Yerel Defter / Çıpa Tutarsızlığı Senaryoları:**
    - *Fail-Closed Kilit:* Yerel defterdeki sıra numarası çıpadaki son onaylı numaradan gerideyse sistem derhal `LEDGER_ROLLBACK_DETECTED` ile kilitlenir.
    - *İleriye Kayma / Erişilebilirlik:* Harici çıpaya geçici ulaşılamazlık durumunda doğrulama bekletilir (availability yerine güvenlik tercihi).

---

### 4.3 Pencere 3: Politika Değişim Penceresi (Policy Drift Window)
- **Tehdit:** $T_1$ ile $T_2$ arasında kaynak limitleri veya kabul kriterleri güncellenmiş olabilir.
- **Çözüm Seçenekleri (Dış Denetçi Karar İhtiyacı — Kesinleşmemiş Kural):**
  - *Seçenek A (Çalışma Anı İmmutability):* Fonksiyonel ve güvenlik parametreleri vakanın commit edildiği andaki mühürlü `policy_version` ve `policy_digest`'e göre doğrulanır.
  - *Seçenek B (Hiyerarşik Çift Denetim):* Çözücü çıktısı $T_1$'deki politikaya göre; kritik güvenlik ve yetki sınırları $T_2$'deki güncel politikaya göre denetlenir.
  - *Seçenek C (Politika Sapması Tespiti):* $T_1$ ile $T_2$ politikaları farklıysa doğrulayıcı durumu `POLICY_DRIFT_MANUAL_REVIEW` olarak işaretler.
  - *Statü:* Henüz kabul edilmiş normatif bir kural değildir; dış denetçi tercihine sunulmuştur.

---

### 4.4 Pencere 4: Hash Günlüğü Bütünlüğü Penceresi (Proof Chain Continuity)
- **Tehdit:** Saldırgan defter dışından meşru formatta izole bir `case_records` satırı ve bağımsız bir commit SHA üreterek doğrulayıcıya sunabilir.
- **Çözüm Gereksinimi:**
  - Doğrulayıcı tekil vaka SHA'sını doğrulamakla kalmaz; `ledger_commit_chain` tablosunda Genesis bloğuna kadar zincir sürekliliğini (`parent_commit_sha` bağı) doğrular.
  - Zincir bağı kopuk veya izole olan hiçbir commit geçerli kabul edilmez (`ORPHAN_COMMIT_ERROR`).

---

### 4.5 Pencere 5: Snapshot Bütünlüğü ve Olay Sıra Doğrulaması
- **Tehdit:** Snapshot kopyalanırken sayfa seviyesinde bozulma oluşabilir veya snapshot hedef vakanın commit olayını içermeyebilir.
- **Çözüm Gereksinimi:**
  - **SQLite B-Tree Bütünlüğü:** Doğrulayıcı snapshot'ı açmadan önce `PRAGMA integrity_check` ve `PRAGMA page_count` çalıştırır. (NOT: Bu denetim yalnızca SQLite dosya formatı bütünlüğüdür; kriptografik özgünlük veya tahrifatsızlık kanıtı DEĞİLDİR).
  - **Kriptografik Özgünlük ve Olay Doğrulaması:** Doğrulayıcı, snapshot veritabanının `ledger_commit_chain` tablosunu okuyarak `manifest.target_event_seq` ve `manifest.target_case_commit_sha` kayıtlarının veritabanında kesin olarak mevcut olduğunu, hash bağının tutarlı olduğunu ve manifestodaki `raw_file_sha256` ile dosya özetinin eşleştiğini doğrular.

---

### 4.6 Karşılaştırmalı Tehdit ve Yük Varsayımları Özeti

| Tehdit Penceresi | Seçenek 1 (Zero-Lag) Varsayımı | Seçenek 2 (Vaka Mühürlü SHA) Varsayımı | Koşullu Güvenlik / Liveness Durumu |
| :--- | :--- | :--- | :--- |
| **1. Anahtar İptali** | Canlı tepe hash kontrolü commit değişimini yakalar ancak masum vakaları da açlığa iter. | Güncel anahtar kütüğü sorgusuyla hedefli denetlenir. | İptal politikası alternatifleri dış denetçi onayına tabidir. |
| **2. Defter Rollback** | Yerel tepe hash geri sarmayı tespit edemez. | Harici güven çıpası (`A1-F-012`) varlığına koşulludur. | Dış çıpa olmadan yerel tespit imkansızdır; çıpa seçimi henüz yapılmamıştır. |
| **3. Politika Değişimi** | Tepe hash değiştiğinde vaka reddedilir. | Deterministik politika sürüm mührüyle izlenir. | Geriye dönük kurallar dış denetçi onayına tabidir. |
| **4. Zincir Kopukluğu** | Yalnızca tepe hash'e bakar; ara bağları denetlemez. | Genesis'e kadar bağlantılı hash günlüğünü doğrular. | Hesaplama maliyeti zincir boyuyla orantılıdır; tam süreklilik sağlar. |
| **5. Snapshot Bütünlüğü** | Canlı defter üzerinde doğrudan okuma yarışına girer. | `sqlite3_backup` + geçici dosya + fsync + atomik rename + event_seq denetimi. | `sqlite3_backup` sayfa kilitleri yoğun yazma altında retry gecikmesi üretebilir. |

---

## 5. Uygulama Dilimlerine Ayrılmış Değişiklik Planı

Geliştirme aşamasına geçildiğinde (A2/A3 yetkilendirmesi ve A4 test icrası) uygulanacak modüler dilim planı aşağıdadır.
*(NOT: Bu aşamada hiçbir kod değişikliği yapılmamıştır; A2–A5 yetkilendirilmemiştir (`NOT_AUTHORIZED`); testler yalnızca A4 aşaması içindir).*

### Dilim 1: Defter Şeması ve Hash Günlüğü Altyapısı (Modül: `benchmark_ledger.py`)
- **Kapsam:** `case_records` tablosuna `case_commit_sha` ve `monotonic_event_seq` sütunlarının eklenmesi; `ledger_commit_chain` tablosu DDL tanımı.
- **Commit Mantığı:** `commit_case_result` fonksiyonu içinde `BEGIN IMMEDIATE` transaction'ına SHA-256 hash günlüğü adımlarının ve kanonik serileştirmenin entegre edilmesi.
- **Fail-Closed Davranış:** Hash hesaplama veya zincir yazma hatasında transaction derhal rollback edilir, vaka terminal duruma geçirilmez (`COMMIT_INTEGRITY_FAILURE`).

### Dilim 2: Atomik Snapshot Motoru ve Erişim Modeli (Yeni Modül: `experiments/m3/snapshot_engine.py`)
- **Kapsam:** `SnapshotEngine` sınıfı; `create_case_snapshot(case_id)` fonksiyonu.
- **Uygulama:** `sqlite3.Connection.backup()` ile geçici dosyaya (`.tmp`) kopyalama, `fsync()`, atomik rename ve dizin `fsync()` ile `/var/lib/qit/snapshots/<snapshot_id>.sqlite3` dosyasının yayımlanması.
- **İzin ve Erişim Modeli (Verifier Erişim Tasarımı):**
  - Dosyanın salt `0400 qit-ledger:qit-ledger` yapılması, ayrı bir kullanıcı kimliğiyle çalışan `qit-verifier`'ın dosyaya erişimini engeller. Bu çelişkiyi çözmek için üç alternatif model tanımlanmıştır:
    - *Model A (Grup Tabanlı DAC):* Dosya `0440` izinleriyle `qit-ledger:qit-audit` sahipliğinde oluşturulur; `qit-verifier` bu denetim grubunun üyesidir.
    - *Model B (Unix Soket Üzerinden Dosya Tanıtıcısı Aktarımı - SCM_RIGHTS):* `qit-ledger` snapshot dosyasını salt-okunur (`O_RDONLY`) açar ve açık dosya tanıtıcısını (FD) yerel Unix etki alanı soketi üzerinden `SCM_RIGHTS` ile `qit-verifier` sürecine aktarır. Böylece `qit-verifier`'a dizin okuma izni dahi verilmesine gerek kalmaz.
    - *Model C (Salt-Okunur Mount Namespace):* Snapshot dizini doğrulayıcı container/namespace ortamına `MS_RDONLY` bayrağı ile salt-okunur bağlanır.
- **Kabul Ölçütü:** Snapshot dosyasında `target_event_seq` kaydının bulunması ve `raw_file_sha256` özetinin manifestoyla uyuşması.

### Dilim 3: Bağımsız Salt-Okunur Doğrulayıcı (Yeni Modül: `experiments/m3/snapshot_verifier.py`)
- **Kapsam:** `SnapshotVerifier` sınıfı; manifest doğrulama, hash teyidi, bağlantılı log kontrolü.
- **Erişim Modeli:** Yalnızca salt-okunur snapshot dosyası/FD ve canlı defterin yalnızca güvenli `key_registry` sorgu arayüzü.
- **Kabul Ölçütü:** Vakanın mühürlü SHA'sı ile snapshot veritabanındaki kayıtların birebir uyuşması; bağımsız imzalı doğrulama sertifikası üretimi.
- **Fail-Closed Davranış:** En ufak imza, hash veya sıra numarası uyuşmazlığında sonuç `VERIFICATION_REJECTED` döner; vaka onaylanmaz.

### Dilim 4: Deterministik Test Suite Tasarımı (Yalnızca Tasarım — Çalıştırma Yok)
A4 aşamasında icra edilmek üzere tasarlanan hedefli test senaryoları:
1. **`NS-18` (Snapshot Tutarlılığı ve Eşzamanlı Commit):** Vaka A doğrulanırken arka planda Vaka B, C, D'nin canlı deftere commit edilmesi; Vaka A'nın starvation almadan başarıyla doğrulanması testi.
2. **`NS-20` (Checkpoint Yarışı ve Torn Page Simülasyonu):** `sqlite3_backup` çalışırken eşzamanlı `PRAGMA wal_checkpoint(TRUNCATE)` ve yoğun yazma altında retry ve sayfa bütünlüğü mekanizmasının doğrulanması.
3. **`OB-03` (Salt-Okunur İzolasyon ve Çok Katmanlı Güvenlik):**
   - Yalnızca SQLite uygulama düzeyi hatası (`OperationalError: attempt to write a readonly database`) değil;
   - İşletim sistemi düzeyinde çekirdek DAC izinleri (`EPERM`) ve read-only mount namespace (`EROFS`) seviyesinde de doğrulayıcının hiçbir şekilde canlı veritabanına yazamadığının ampirik olarak doğrulanması.

---

## 6. Bağımsız Dış Denetçiye Açık Karar Soruları ve A1 Kanıt Boşlukları

### 6.1 Dış Denetçiye Sunulan 5 Odaklı Karar Sorusu
1. **(Soru 1 - Starvation vs. Zero-Lag):** Eşzamanlı vaka trafiği altında doğrulamanın açlığa (`starvation`) düşmesini önlemek üzere, canlı defter tepe hash'i yerine vaka tamamlanma commit SHA'sının (`case_commit_sha`) mühürlenmesi mimari açıdan yeterli ve kabul edilebilir midir?
2. **(Soru 2 - İptal Denetimi Kapsamı):** Vaka bazlı mühürlü SHA modelinde anahtar iptal penceresi için Katı Fail-Closed (Seçenek A), Yürütme Anı Geçerliliği (Seçenek B) ve Karantina Denetimi (Seçenek C) alternatiflerinden hangisi normatif standart olarak benimsenmelidir?
3. **(Soru 3 - Rollback Koruması ve Dış Çıpa):** `A1-F-012` kapsamında yerel dosya sistemi manipülasyonlarına karşı TPM 2.0 NVRAM monoton sayaç mı yoksa uzak WORM append-only denetim günlüğü mü birincil güven çıpası seçilmelidir?
4. **(Soru 4 - Backup API Güvenilirliği):** SQLite WAL modunda `sqlite3_backup` API'sinin busy/retry mekanizması ve güvenli yayımlama protokolü (temp file + fsync + atomic rename) snapshot bütünlüğü için yeterli midir?
5. **(Soru 5 - Verifier Erişim Mimarisi):** Doğrulayıcının snapshot dosyasına erişiminde Grup DAC (Model A), Unix soket üzerinden dosya tanıtıcısı aktarımı (`SCM_RIGHTS` - Model B) veya Read-Only Mount Namespace (Model C) mimarilerinden hangisi tercih edilmelidir?

---

### 6.2 A1 Aşamasında Çözülemeyen Kanıt Boşlukları ve A4 Erteleme Beyanı
- **Ampirik OS Kanıt Yokluğu:** SQLite WAL `-shm` paylaşımlı bellek yarışları, `sqlite3_backup` sayfa kilitleri ve concurrent checkpoint senaryoları Linux çekirdeğinde fiilen koşturulmamıştır.
- **Testlerin Statüsü:** `NS-18`, `NS-20` ve `OB-03` testlerinin tamamı **`NOT_RUN`** durumundadır.
- **Erteleme Beyanı:** Bu kanıt boşlukları A1 aşamasında giderilemez ve giderilmemelidir. İlgili ampirik testler, A1 kabulü ve insan operatör onayı sonrasında A2/A4 yetkili sentetik test ortamında yürütülecektir. Bu testler tamamlanıp tam PASS kanıtı sunulana kadar M3 / NORM-06 kapısı ve kurtarma işlemleri **`BLOCKED`** kalacaktır.

---

## 7. Kanonik Normların Korunması ve Ayrılmış Revizyon Önerileri

Mevcut kanonik normlar (`PROJECT_INSTRUCTIONS.md`, `PROJECT_STATE.md`, `QIT_M3_WP7_CONTRACT_01_V1_0.md`) hiçbir şekilde sessizce değiştirilmemiştir.
Aşağıdaki tabloda mevcut normlar ile bu tasarımda önerilen mimari revizyonlar ayrılmıştır:

| Norm Kodu | Mevcut Kanonik Metin | Tasarlanan Durum | Normatif Statü |
| :--- | :--- | :--- | :--- |
| **NORM-06** | A1-A5 kapıları tamamlanmadan M3/WP7 üretim yetkisi verilemez; 35 ampirik OS testi PASS olmadan kapatılamaz. | Aynen korunmuştur; testler A4'e ertelenmiş olup M3 kapısı `BLOCKED` tutulmaktadır. | **TAM KORUNDU (IMMUTABLE)** |
| **NORM-07** | Boolean beyanlar (`verified_cleanup = True/False`) kesinlikle yasaktır; fiziksel OS temizlik kanıtı şarttır. | Aynen korunmuştur; DB transaction'ı ile fiziksel OS temizliği ayrı katmanlar olarak modellenmiştir. | **TAM KORUNDU (IMMUTABLE)** |
| **NORM-08** | Monotonic State Integrity & Zero Retries: `max_retries = 0` katıdır; hiçbir başarısız/yetim vaka yeniden çalıştırılamaz. | Aynen korunmuştur; vaka terminal durumu değişmez mühürlüdür; doğrulama reddi vakayı yeniden çalıştırmaz. | **TAM KORUNDU (IMMUTABLE)** |
| **NORM-11** | `consumed_authorizations` tüketimi zorunludur ve kurtarma süreçleriyle atlatılamaz. | Aynen korunmuştur; token vaka başlangıcında (`claim_and_consume_case`) atomik tüketilir. | **TAM KORUNDU (IMMUTABLE)** |
| **NORM-12** | Tekil UID / ana bilgisayar ortamında bant içi otomatik kurtarma kilitlidir. | Aynen korunmuştur; kurtarma mekanizması `BLOCKED` statüsündedir. | **TAM KORUNDU (IMMUTABLE)** |
| **F-005 Kuralı (Zero-Lag)** | "Doğrulama anına kadar canlı defterde commit değişimi toleransı sıfırdır (zero-lag invariant)." | "Doğrulama, vakanın tamamlandığı andaki mühürlü `case_commit_sha` ve ilişkili manifestoya göre yapılır." | **`PROPOSED / NOT_APPROVED`**<br>*(Dış denetçi ve insan operatör onayına sunulmuş aday revizyondur)* |

---

## 8. Güvenlik, Çalışma Sınırları ve Özet Sonuç

1. **Yalnızca Dokümantasyon:** Bu çalışma kapsamında hiçbir kod dosyası düzenlenmemiş, hiçbir test koşturulmamış, hiçbir veritabanı veya sistem parametresi değiştirilmemiştir.
2. **İzole Worktree:** Tüm dokümantasyon işlemi `/home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency` izole çalışma ağacında yürütülmüştür; ana `/home/vest/QIT` çalışma ağacına dokunulmamıştır.
3. **Draft PR Zorunluluğu:** Değişiklikler taslak PR (Draft PR) olarak sunulacak, otomatik merge yapılmayacak ve insan operatörün incelemesine bırakılacaktır.
4. **Genel Durum Özeti:** A1 kapısı `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`, F-001..013 `OPEN`, A2–A5 `NOT_AUTHORIZED`, 35 test `NOT_RUN`, M3/NORM-06 `BLOCKED`, recovery `BLOCKED`, DEC-0025 `UNVERIFIED_LOCAL_INPUT` durumlarını tavizsiz korumaktadır.
