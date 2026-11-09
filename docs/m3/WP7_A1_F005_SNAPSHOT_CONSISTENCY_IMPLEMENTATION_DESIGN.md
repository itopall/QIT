# WP7 A1 — A1-F-005 Snapshot Tazeliği ve Tutarlılık Gecikmesi Uygulanabilir Teknik Çözüm Tasarımı

**Belge Kimliği:** `docs/m3/WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md`
**Statü:** `PENDING` Mimari Mitigasyon ve Teknik Çözüm Tasarımı — Yalnızca Dokümantasyon
**Hedef Güvenlik Bulgusu:** `A1-F-005` (MEDIUM / REWORK) — Salt-Okunur Doğrulayıcıda Snapshot Tazeliği ve Tutarlılık Gecikmesi
**İlgili Kararlar ve Normlar:** C-03; NORM-06, NORM-08, NORM-09, NORM-11; NS-18, NS-20, OB-03; REWORK-03
**İkincil Bağımlılık:** `A1-F-013` (CRITICAL / NEEDS_EVIDENCE — A1 Tasarımı: Koşullu Ertelenen Doğrulama; Nihai M3/NORM-06: BLOCKED)
**Otorite ve Dayanak:** Bu belge, QIT M3/WP7 A1 Güvenlik Mimarisi Kapanış Paketi ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md) §3 F-005), İç Teknik Ön Denetim Raporu ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) §2.2, REWORK-03) ve Bağımsız Dış Denetçi Delta ve Karar Matrisi ([`WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md`](WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md) §2 F-005, §4.1) doğrultusunda hazırlanmış resmi teknik çözüm tasarımıdır.

---

> [!CAUTION]
> **Önemli Güvenlik Sınırı ve Yetki Bildirimi:**
> 1. Bu belge **A1 veya A2 kararlarının resmi kabulü (ACCEPT) veya yetkilendirilmesi (AUTHORIZED) DEĞİLDİR**. Bağımsız dış denetim ve insan operatör onayının yerine geçmez.
> 2. Bu belge; işletim sistemi yapılandırması, systemd servisleri, kullanıcı/grup (UID/GID), SQLite veritabanı, çekirdek cgroup'ları, dosya sistemi bağlama noktaları veya gerçek snapshot/kurtarma (recovery) mekanizmaları üzerinde **hiçbir fiili değişiklik yapmaz ve çalıştırmaz**.
> 3. Kodlama, yazılım yaması, test çalıştırma, canlı DB göçü veya test suite icrası **KESİNLİKLE YOKTUR**.
> 4. `A1-F-005` bulgusu kapatılamaz (`CLOSED` yapılamaz); durumu `OPEN / REWORK` olarak kalır.
> 5. `A1-F-013` ilkesi uyarınca, A1 kapısı mimari bir değerlendirme kapısıdır; `NS-18`, `NS-20` ve `OB-03` testlerinin ampirik işletim sistemi kanıtları A4 aşamasına ertelenmiştir ve şu anda **35 testin tamamı `NOT_RUN` durumundadır**. Bu testler yetkili izole ortamda koşturulmadan ampirik olarak PASS sayılamaz ve nihai M3 / NORM-06 kapanışı **BLOCKED** kalmaya devam eder.
> 6. Hassas `DEC-0025` yerel girdisi ve gerçek yetkilendirme anahtarları `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş ve kopyalanmamıştır.

---

## 1. Kanonik Gereksinimler ve Mevcut Kod/Şema Akışının Doğrulanmış Haritası

### 1.1 Kanonik Dokümantasyon Gereksinimleri
Kanonik M3 belgelerinde doğrulayıcı (`qit-verifier`) ve snapshot mekanizması için tanımlanan temel ilkeler şunlardır:
1. **C-03 ve NORM-06 (Salt-Okunur İzolasyon):** Doğrulayıcı servis (`qit-verifier`), canlı deftere (`benchmark_ledger.sqlite3`) doğrudan yazamaz, şema değiştiremez ve yan etki üretemez.
2. **NORM-08 (Monotonik Durum Bütünlüğü ve Sıfır Tekrar):** `max_retries = 0` kuralı katıdır. Başarısız veya yetim kalan hiçbir vaka otomatik olarak yeniden çalıştırılamaz veya geriye dönük durum değiştirilemez.
3. **NORM-11 (Yetki Tüketiminin Korunması):** `consumed_authorizations` tablosundaki tüketim kaydı hiçbir kurtarma veya doğrulama işlemiyle atlatılamaz.
4. **Kanonik F-005 İddiası ([`WP7_A1_FINAL_DECISION_PACKAGE.md`](WP7_A1_FINAL_DECISION_PACKAGE.md) §3 F-005):**
   > *"Snapshot manifest hash'i ile canlı defter hash'i doğrulanır; doğrulama anına kadar canlı defter commit değişimi toleransı sıfırdır (`zero-lag invariant`)."*
5. **İç Ön Denetim Tespiti ([`WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md`](WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md) §2.2, REWORK-03):**
   > *"Eşzamanlı vaka akışında snapshot doğrulama süresi boyunca başka vakaların deftere commit girmesi doğaldır ve geçerli vakaların sürekli bayat sayılarak açlığa (`starvation`) düşme riskini doğurur. Doğrulama kuralı canlı tepe hash'i yerine vaka bazlı mühürlü commit SHA'sı ile sınırlandırılmalıdır."*

---

### 1.2 Gerçek Kod Tabanı Haritası (Salt-Okunur İnceleme)

Mevcut depoda SQLite defter işlemleri [`experiments/m3/benchmark_ledger.py`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py) modülünde yürütülmektedir. Bu modülün somut durumu doğrulanmıştır:

| Bileşen / İşlev | İlgili Dosya ve Satır Referansı | Mevcut Gerçek Davranış |
| :--- | :--- | :--- |
| **SQLite Bağlantı Pragmaları** | [`experiments/m3/benchmark_ledger.py#L38-L43`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L38-L43), [`#L280-L295`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L280-L295) | `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = FULL`, `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 60000`. |
| **Transaction Yönetimi** | [`experiments/m3/benchmark_ledger.py#L305-L318`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L305-L318) | `_transaction()` bağlam yöneticisi üzerinden serialized `BEGIN IMMEDIATE` çalıştırılır. |
| **İşlem Tabloları** | [`experiments/m3/benchmark_ledger.py#L140-L270`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L140-L270) | `benchmark_runs`, `case_records`, `consumed_authorizations`, `cleanup_proofs`, `consumed_cleanups` DDL tanımları. |
| **Vaka Başlatma Kaydı** | [`experiments/m3/benchmark_ledger.py#L370-L415`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L370-L415) | `record_case_start`: Token doğrulama, `consumed_authorizations` ve `case_records` (`PENDING -> RUNNING`) atomik transaction'ı. |
| **Vaka Sonlandırma Kaydı** | [`experiments/m3/benchmark_ledger.py#L550-L650`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L550-L650) | `record_case_completion`: Sonuç metriklerinin ve terminal durumunun (`COMPLETED`, `FAILED` vb.) mühürlenmesi. |
| **Cgroup Temizlik Tüketimi** | [`experiments/m3/benchmark_ledger.py#L655-L710`](file:///home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency/experiments/m3/benchmark_ledger.py#L655-L710) | `record_cleanup_proof`: DEC-0023 C5.2 `cleanup_proofs` tablosuna imza ve kanıt kaydı; `consumed_cleanups` atomik tüketimi. |

---

### 1.3 Kodda Kesinlikle MEVCUT OLMAYAN İşlevlerin Tespiti (No-Ghost-Features)
Denetlenebilirlik ve dürüstlük ilkesi gereğince, mimari belgelerde bahsi geçen ancak mevcut kod tabanında **henüz yer almayan** işlevler şunlardır:

1. **Snapshot Üretim Mekanizması:** Kodda `sqlite3_backup` çağrısı, `sqlite3.Connection.backup()`, anlık veritabanı kopyalama veya snapshot oluşturma (`create_snapshot`) işlevi **YOKTUR**.
2. **Snapshot Manifestosu:** `snapshot_manifest.json` şeması, oluşturulması, imzalanması veya ayrıştırılması için yazılmış hiçbir kod **YOKTUR**.
3. **Özel Hata Sınıfları:** Kod tabanında `SNAPSHOT_STALE_ERROR`, `SnapshotStaleError` veya snapshot zaman aşımı sınıfları **YOKTUR**.
4. **Defter Kriptografik Hash Zinciri:** `case_records` veya `benchmark_runs` tablolarında her commit'in SHA-256 Merkle bağlantısını tutan bir `commit_sha`, `parent_sha` veya `monotonic_event_seq` sütunu **YOKTUR** (yalnızca çalıştırma başında sabit `git_head` ve `protocol_sha256` kaydedilmektedir).
5. **İzole Doğrulayıcı RPC Servisi:** `/run/qit/verifier/verifier.sock` Unix soketini dinleyen bağımsız bir `qit-verifier` süreci veya RPC protokolü **YOKTUR**.

> [!IMPORTANT]
> A1-F-005, mevcut çalışan bir kodun düzeltilmesi değil; **tasarlanması gereken bir mimari standart ve şartnamedir**. Aşağıdaki çözüm tasarımı, ileride yapılacak kodlamaya temel teşkil edecek eksiksiz mimari spesifikasyondur.

---

## 2. Üç Snapshot ve Tutarlılık Seçeneğinin Karşılaştırmalı Analizi

İç teknik ön denetim ve bağımsız dış denetçi delta matrisi doğrultusunda üç mimari seçenek tanımlanmıştır:

1. **Seçenek 1 (Kanonik Tasarım):** Canlı Tepe Hash Sıfır Gecikme (`Zero-Lag Invariant`) Modeli.
2. **Seçenek 2 (İç Ön Denetim Adayı):** Vaka Bazlı Mühürlü Commit SHA Modeli.
3. **Seçenek 3 (Alternatif Kontrol):** Snapshot Sırasında Canlı Deftere Global Yazma Bariyeri (Transaction Freeze).

```mermaid
flowchart TD
    subgraph S1["Seçenek 1: Canlı Tepe Hash Zero-Lag"]
        direction TB
        A1["Snapshot Alındı (T1)<br>Head: SHA-A"] --> B1["Doğrulama Başladı"]
        B1 -.->|"Eşzamanlı Vaka Commit (T1.5)<br>Head -> SHA-B"| C1["Canlı Head Değişti!"]
        B1 --> D1["Doğrulama Bitişi (T2)"]
        D1 --> E1{"Snapshot SHA-A == Canlı SHA-B?"}
        E1 -- Hayır --> F1["FAIL-CLOSED: SNAPSHOT_STALE_ERROR<br>(Starvation / Açlık)"]
    end

    subgraph S2["Seçenek 2: Vaka Bazlı Mühürlü Commit SHA"]
        direction TB
        A2["Vaka-1 Commit Edildi (T1)<br>Vaka Commit SHA: SHA-X"] --> B2["Snapshot + Manifest (SHA-X)"]
        B2 --> C2["Doğrulama Başladı"]
        C2 -.->|"Eşzamanlı Vaka-2 Commit (T1.5)<br>Head -> SHA-Y"| D2["Canlı Head İlerledi"]
        C2 --> E2["Doğrulama Bitişi (T2)"]
        E2 --> F2{"Snapshot SHA-X == Vaka Commit SHA-X?"}
        F2 -- Evet --> G2["Doğrulama Başarılı (VALID)<br>5 Pencere Denetlendi"]
    end

    subgraph S3["Seçenek 3: Global Yazma Bariyeri"]
        direction TB
        A3["Snapshot Başlatıldı (T1)"] --> B3["Deftere Global Yazma Kilidi<br>(EXCLUSIVE Lock)"]
        B3 --> C3["Snapshot Alındı"]
        C3 --> D3["Kilit Açıldı (T1.5)"]
        B3 -.->|"Tüm Diğer Worker'lar Bekletilir"| E3["SQLITE_BUSY / Latency Spike"]
    end
```

### 2.1 Detaylı Karşılaştırma Matrisi

| Değerlendirme Boyutu | Seçenek 1: Canlı Tepe Hash Zero-Lag (Kanonik) | Seçenek 2: Vaka Bazlı Mühürlü Commit SHA (Aday) | Seçenek 3: Global Yazma Bariyeri (Kilit) |
| :--- | :--- | :--- | :--- |
| **Bütünlük Garantisi (Integrity)** | **Mutlak:** Doğrulama anındaki anlık defter tepe durumuyla tam örtüşme arar. | **Şartlı Yüksek:** Vakanın commit anındaki Merkle düğümünü doğrular; 5 tehdit penceresinin analizine dayanır. | **Yüksek:** Canlı veritabanı kilitlenerek anlık durum dondurulur. |
| **Tazelik Garantisi (Freshness)** | Anlık canlı tepe tazeliği iddiası kurar. | Vakanın commit anına ait deterministik durum tazeliği sağlar. | Snapshot anına ait donmuş tazelik sağlar. |
| **Eşzamanlılık ve Açlık (Starvation)** | **Yüksek Açlık Riski:** Paralel vaka akışında canlı tepe sürekli ilerler; doğrulama bitene kadar yeni commit gelirse vaka bayat sayılarak reddedilir. | **Açlık Yok:** Her vaka kendi commit durumuna göre doğrulanır; diğer vakaların commit'leri doğrulamayı geçersiz kılmaz. | **Açlık Yok:** Ancak sistem genelinde yazma kuyrukları birikir, vaka işlem süresi uzar. |
| **İş Yükü Duyarlılığı** | Seri ve seyrek vaka yüklerinde deterministik ve basit çalışır; yoğun paralel yükte kilitlenir. | Hem seri hem de yoğun eşzamanlı vaka yüklerinde ölçeklenebilir; kanıt zinciri yönetimi gerektirir. | Yalnızca çok düşük frekanslı işlerde uygulanabilir; üretim iş yüklerinde liveness kaybı yaratır. |
| **TOCTOU Dayanıklılığı** | **Düşük:** Snapshot alma ile doğrulama arasındaki zaman farkı doğrudan ret üretir. | **Yüksek:** Mühürlü SHA değişmez; iptal ve geri sarma durumları özel kontrollerle mühürlenir. | **Yüksek:** Kilit altında yarış durumu oluşmaz; ancak maliyeti yüksektir. |
| **Sistem Liveness / Verim (Throughput)** | Düşük (Mükerrer iptal ve ret döngüleri). | **Yüksek:** Doğrulama arka planda asenkron yürütülebilir, yazıcıları engellemez. | **Çok Düşük:** Tüm yazıcılar snapshot tamamlanana kadar bekletilir (`SQLITE_BUSY`). |
| **SQLite WAL Etkileşimi** | Standart okuma transaction'ı. | Standart okuma transaction'ı + atomik snapshot. | `BEGIN EXCLUSIVE` veya write kilidi; WAL checkpointing durur. |
| **Mimari Karmaşıklık** | Çok Düşük (Tek bir tepe hash karşılaştırması). | Orta (Vaka bazlı SHA zinciri, manifest doğrulayıcı ve 5 pencere kontrolü). | Düşük/Orta (Kilit yönetimi ve kilit zaman aşımı geri çekilmeleri). |
| **Normatif Durum** | Kanonik metinlerdeki mevcut ifade (`CONTRADICTION_IDENTIFIED`). | Aday mimari revizyon önerisi (`REWORK_REQUIRED / PROPOSED`). | Liveness kaybı nedeniyle tavsiye edilmeyen alternatif. |

---

### 2.2 Tercih ve Öneri Değerlendirmesi

> [!NOTE]
> **Mimari Tercih Önerisi (Tavsiye Niteliğinde — Normatif Karar Değildir):**
> - **Seçenek 1 (Zero-Lag):** Yalnızca tek iş parçacıklı, kesin sıralı ve vaka tamamlama aralıklarının doğrulama süresinden çok daha uzun olduğu senaryolarda işletilebilir. Çoklu worker veya eşzamanlı vaka akışında matematiksel olarak **açlığa (`starvation`) mahkumdur**.
> - **Seçenek 2 (Vaka Bazlı Mühürlü Commit SHA):** QIT'in üretim çizelgeleme ve çoklu vaka vizyonuyla uyumlu, starvation üretmeyen, asenkron doğrulamaya olanak tanıyan **en dengeli ve uygulanabilir aday modeldir**.
> - **Seçenek 3 (Yazma Bariyeri):** Snapshot süresince tüm sistemi kilitlediğinden, SLA ve liveness gereksinimlerini ihlal eder; önerilmez.
>
> *Nihai normatif tercih, bağımsız dış denetçinin ve insan operatörün onayına tabidir.*

---

## 3. Önerilen Protokolün Somut Tasarımı (Vaka Bazlı Mühürlü Commit SHA)

Önerilen model; defter durumunun Merkle/SHA-256 hash zinciriyle izlenmesini, vaka sonlanışında durumun vaka bazında mühürlenmesini, `sqlite3_backup` ile atomik kopya alınmasını ve salt-okunur doğrulayıcının bu mühür üzerinden çalışmasını tanımlar.

### 3.1 Durum Makinesi (State Machine)

```mermaid
stateDiagram-v2
    [*] --> PENDING: Vaka Kabul Edildi
    PENDING --> RUNNING: BEGIN IMMEDIATE + Token Tüketimi
    RUNNING --> COMMITTED_SEALED: Sonuç + Temizlik Kanıtı + Commit SHA Üretimi
    COMMITTED_SEALED --> SNAPSHOT_CAPTURING: sqlite3_backup Başlatıldı
    SNAPSHOT_CAPTURING --> SNAPSHOT_READY: Manifest İmzalandı (snapshot_manifest.json)
    SNAPSHOT_READY --> VERIFYING: Verifier Salt-Okunur İnceleme
    VERIFYING --> VERIFIED: 5 Pencere PASS + İmzalar Geçerli
    VERIFYING --> VERIFICATION_FAILED: Uyuşmazlık / Bayat İptal / Fail-Closed Ret
    VERIFIED --> [*]: Nihai Deftere Onay İşlendi
    VERIFICATION_FAILED --> [*]: NORM-08 (max_retries=0) Terminal Kilit
```

---

### 3.2 Yeni Veri Alanları ve Şema Önerileri (`PROPOSED / NOT_APPROVED`)

Kanonik şemayı sessizce değiştirmemek adına, aşağıdaki şema revizyonları **PROPOSED** olarak tanımlanmıştır:

#### 1. `case_records` Tablosuna Eklenecek Alanlar:
```sql
-- PROPOSED / NOT_APPROVED (Aday Şema Genişletmesi)
ALTER TABLE case_records ADD COLUMN case_commit_sha TEXT;
ALTER TABLE case_records ADD COLUMN monotonic_event_seq INTEGER;
ALTER TABLE case_records ADD COLUMN case_manifest_digest TEXT;
```

#### 2. Yeni `ledger_commit_chain` Tablosu (Merkle Hash Zinciri):
```sql
-- PROPOSED / NOT_APPROVED (Kriptografik Durum İzleme Tablosu)
CREATE TABLE IF NOT EXISTS ledger_commit_chain (
    event_seq INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_commit_sha TEXT NOT NULL,
    commit_sha TEXT NOT NULL UNIQUE,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK(event_type IN ('CASE_START', 'CASE_TERMINAL', 'CLEANUP_PROOF', 'KEY_REVOCATION', 'POLICY_UPDATE')),
    event_payload_digest TEXT NOT NULL,
    committed_at_utc TEXT NOT NULL,
    FOREIGN KEY (manifest_id) REFERENCES benchmark_runs(manifest_id)
);

CREATE INDEX IF NOT EXISTS idx_commit_chain_case
ON ledger_commit_chain (manifest_id, case_id);
```

#### 3. `snapshot_manifest.json` Veri Yapısı:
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

### 3.3 Commit Atomikliği ve İki Evreli Mühürleme
Defter yazıcısı (`qit-ledger`), bir vakanın tamamlanmasını aşağıdaki adımlarla tek bir serialized `BEGIN IMMEDIATE` işleminde mühürler:
1. `case_records` tablosunda vaka terminal duruma (`COMPLETED`, `FAILED`, `TIMEOUT` vb.) geçirilir.
2. `cleanup_proofs` ve `consumed_cleanups` kayıtları atomik olarak işlenir.
3. Son blokun `commit_sha`'sı okunur (`parent_commit_sha`).
4. Yeni durumun SHA-256 hash'i hesaplanır:
   $$\text{commit\_sha} = \text{SHA256}(\text{parent\_commit\_sha} \parallel \text{event\_seq} \parallel \text{case\_id} \parallel \text{payload\_digest} \parallel \text{timestamp})$$
5. `ledger_commit_chain` tablosuna yeni blok eklenir ve vaka kaydına `case_commit_sha` yazılır.
6. `COMMIT` çalıştırılır. Bu andan itibaren vaka mühürlenmiştir; sonraki vaka commit'leri bu vakanın `case_commit_sha`'sını değiştiremez.

---

### 3.4 SQLite WAL ve Checkpoint ile Etkileşim: `sqlite3_backup` Protokolü
Snapshot alınırken canlı SQLite veritabanında yarım kalmış sayfa (torn page) veya yarış durumlarını önlemek için:
1. **Yalın Dosya Kopyalama Yasağı:** `cp`, `rsync` veya `dd` gibi harici komutlarla WAL altındaki canlı `.sqlite3` dosyasının kopyalanması KESİNLİKLE YASAKTIR.
2. **Çıplak Checkpoint Yasağı:** `wal_checkpoint(TRUNCATE)` tek başına atomik bir snapshot oluşturmaz; checkpoint sırasında araya giren yazıcılar tutarsızlık yaratabilir.
3. **Standart `sqlite3_backup` Protokolü:**
   - Python `sqlite3.Connection.backup(target_conn)` API'si (C `sqlite3_backup_step()`) kullanılır.
   - Bu API, SQLite'ın sayfa düzeyindeki kilit mekanizmasını kullanarak çalışan yazıcıları engellemeden tutarlı, transaction bütünlüğüne sahip bağımsız bir snapshot veritabanı oluşturur.
   - Snapshot oluşturulduktan sonra hedef dosya salt-okunur (`0400`) olarak mühürlenir ve SHA-256 özeti hesaplanarak manifestoya yazılır.

---

## 4. Beş Tehdit Penceresinin Çözüm Gereksinimleri ve Analizi

Vaka bazlı mühürlü modelin güvenliği, vakanın commit edildiği an ($T_1$) ile bağımsız doğrulayıcının incelemeyi tamamladığı an ($T_2$) arasında açılan 5 kritik güvenlik penceresinin yönetimine bağlıdır:

```
 Zaman Akışı:
 [T1: Vaka Commit] ---------------- Pencere (T1 -> T2) ----------------> [T2: Doğrulama Bitişi]
    |                                                                         |
    +--> 1. Anahtar İptali Gerçekleşebilir mi?                                |
    +--> 2. Defter Eski Snapshot'a Geri Sarılabilir mi? (Rollback)           |
    +--> 3. Küresel Güvenlik Politikası Değişebilir mi?                        |
    +--> 4. Merkle Zincirinden Kopuk Sahte Commit Üretilebilir mi?            |
    +--> 5. Snapshot Alınırken WAL Checkpoint Sayfaları Bozabilir mi?         |
```

### 4.1 Pencere 1: Anahtar ve Yetki İptal Penceresi (Key Revocation Window)
- **Tehdit:** Vaka $T_1$'de geçerli bir operatör anahtarıyla commit edilmiş olabilir; ancak $T_1$ ile $T_2$ arasında o anahtarın güvenliği ihlal edildiği anlaşılıp iptal edilmiş (`REVOKED`) olabilir.
- **Çözüm Gereksinimi:**
  - Doğrulayıcı, snapshot içindeki statik anahtar listesiyle yetinmez.
  - Canlı defterdeki veya güvenli anahtar kütüğündeki (`key_registry`) güncel durum doğrulanır.
  - Eğer vakanın imzalandığı anahtar doğrulama anı ($T_2$) itibarıyla `REVOKED` ise ve iptal kaydı vakanın çalışma süresini kapsıyorsa, doğrulama derhal fail-closed reddedilir (`KEY_REVOCATION_ERROR`).

---

### 4.2 Pencere 2: Defter Geri Sarma Penceresi (Ledger Rollback Window)
- **Tehdit:** Saldırgan $T_1$'den sonra sistemi eski bir disk yedeğine veya sanal makine snapshot'ına geri yükleyerek defteri geri sarabilir. Bu durumda yerel mühürlü SHA tek başına yerel dosya sistemindeki manipülasyonu tespit edemez.
- **Çözüm Gereksinimi:**
  - `A1-F-012` mimarisiyle tam entegrasyon zorunludur.
  - Snapshot manifestosundaki `monotonic_event_seq` değeri, ana makinedeki harici güven çıpasıyla (TPM 2.0 NVRAM monoton sayacı veya uzak WORM append-only log) çapraz doğrulanır.
  - Defterin son onaylanan sıra numarası çıpadaki değerden küçükse geri sarma tespit edilir ve sistem fail-closed `LEDGER_ROLLBACK_DETECTED` durumuna kilitlenir.

---

### 4.3 Pencere 3: Küresel Politika Değişim Penceresi (Global Policy Window)
- **Tehdit:** $T_1$ ile $T_2$ arasında sistemin kaynak limitleri, izin verilen çözücü modları veya kabul kriterleri güncellenmiş olabilir.
- **Çözüm Gereksinimi:**
  - Deterministik Politika Mührü: Her vaka ve snapshot, çalıştığı andaki `policy_version` ve `policy_digest` ile etiketlenir.
  - Doğrulayıcı kuralı: Fonksiyonel çözücü doğrulaması vakanın ait olduğu politika sürümüne göre yapılır; ancak güvenlik ve yetki kurallarında geriye dönük sıkılaştırma varsa güncel katı politika üstün tutulur.

---

### 4.4 Pencere 4: Kanıt ve Merkle Zinciri Bütünlüğü Penceresi (Proof Chain Continuity)
- **Tehdit:** Saldırgan defter dışından meşru formatta sahte bir `case_records` satırı ve bağımsız bir commit SHA üreterek doğrulayıcıya sunabilir (orphan/floating proof).
- **Çözüm Gereksinimi:**
  - Doğrulayıcı tekil vaka SHA'sını doğrulamakla kalmaz; `ledger_commit_chain` tablosunda geriye doğru $N$ blok (veya Genesis bloğuna kadar) zincir sürekliliğini (`parent_commit_sha` zincir bağı) hesaplar.
  - Zincir bağı kopuk veya izole olan hiçbir commit geçerli kabul edilmez (`ORPHAN_COMMIT_ERROR`).

---

### 4.5 Pencere 5: Snapshot Atomicity ve SQLite Checkpoint Penceresi
- **Tehdit:** Snapshot alınırken eşzamanlı bir `wal_checkpoint(PASSIVE/RESTART)` veya yoğun yazma işlemi sayfa tablosunda parçalanmaya (torn page) veya veritabanı bozulmasına (`SQLITE_CORRUPT`) yol açabilir.
- **Çözüm Gereksinimi:**
  - `sqlite3_backup` API'si işlem süresince sayfa seviyesinde okuma kilidi tutarak tutarlılığı garanti eder.
  - Snapshot dosyası tamamlandıktan sonra doğrulayıcı açmadan önce SQLite bütünlük denetimini (`PRAGMA integrity_check`) ve sayfa sayısı doğrulamasını (`PRAGMA page_count`) çalıştırır. Bütünlük denetiminden geçmeyen snapshot derhal imha edilir (`CORRUPT_SNAPSHOT_ERROR`).

---

### 4.6 TOCTOU ve Liveness Karşılaştırmalı Analiz Özeti

| Tehdit Penceresi | Seçenek 1 (Zero-Lag) Davranışı | Seçenek 2 (Vaka Mühürlü SHA) Davranışı | Liveness / Güvenlik Ödünleşimi |
| :--- | :--- | :--- | :--- |
| **1. Anahtar İptali** | Canlı tepe kontrolü ile yakalanır ancak vaka gereksiz yere de reddedilebilir. | Canlı `key_registry` sorgusuyla doğrudan ve hedefli yakalanır. | Hedefli denetim, sıfır gereksiz açlık. |
| **2. Defter Rollback** | Yerel tepe hash geri sarmayı anlayamaz. | TPM NVRAM / Dış çıpa entegrasyonuyla kesin tespit edilir. | Dış bağımlılık gerektirir; mutlak güvenlik. |
| **3. Politika Değişimi** | Politika değiştiğinde tepe hash değişir, vaka reddedilir. | Politika sürüm mührüyle deterministik doğrulanır. | Deterministik yürütme. |
| **4. Zincir Kopukluğu** | Tepe hash eşleşirse geçer; iç zincire bakmaz. | Genesis'e kadar Merkle bağını doğrular. | Hesaplama maliyeti az artar; tam bütünlük. |
| **5. WAL Checkpoint** | Checkpoint anında canlı okuma kilitlenebilir. | `sqlite3_backup` ile sayfa düzeyinde atomik izole kopya. | Sıfır torn page riski; temiz izolasyon. |

---

## 5. Uygulama Dilimlerine Ayrılmış Değişiklik Planı

Geliştirme aşamasına geçildiğinde (A2/A3 yetkilendirmesi sonrası) uygulanacak modüler dilim planı aşağıdadır.
*(NOT: Bu aşamada hiçbir kod değişikliği yapılmamıştır; plan yalnızca şartname düzeyindedir).*

### Dilim 1: Defter Şeması ve Merkle Zinciri Altyapısı (Modül: `benchmark_ledger.py`)
- **Kapsam:** `case_records` tablosuna `case_commit_sha` ve `monotonic_event_seq` sütunlarının eklenmesi; `ledger_commit_chain` tablosu DDL tanımı.
- **Commit Mantığı:** `record_case_completion` fonksiyonu içinde `BEGIN IMMEDIATE` transaction'ına SHA-256 hash zinciri adımlarının entegre edilmesi.
- **Bağımlılıklar:** Yalnızca Python standart kütüphanesi (`hashlib`, `sqlite3`).
- **Kabul Ölçütü:** Her vaka tamamlandığında önceki commit SHA'sına kriptografik olarak bağlı yeni bir blok üretilmesi; `parent_commit_sha` sürekliliği.
- **Fail-Closed Davranış:** Hash hesaplama veya zincir yazma hatasında transaction derhal rollback edilir, vaka terminal duruma geçirilmez (`COMMIT_INTEGRITY_FAILURE`).

### Dilim 2: Atomik Snapshot Motoru (Yeni Modül: `experiments/m3/snapshot_engine.py`)
- **Kapsam:** `SnapshotEngine` sınıfı; `create_case_snapshot(case_id)` fonksiyonu.
- **Uygulama:** `sqlite3.Connection.backup()` ile `/var/lib/qit/snapshots/<snapshot_id>.sqlite3` kopyasının çıkarılması; `snapshot_manifest.json` dosyasının üretilip imzalanması.
- **İzinler:** Snapshot dizini `0700`, snapshot dosyaları `0400` (`qit-ledger:qit-ledger`).
- **Kabul Ölçütü:** Canlı veritabanı aktif yazma alırken dahi snapshot dosyasında `PRAGMA integrity_check == 'ok'` alınması.
- **Fail-Closed Davranış:** Backup API hatasında veya disk doluluğunda yarım dosya silinir (`unlink`), hata üst katmana fırlatılır.

### Dilim 3: Bağımsız Salt-Okunur Doğrulayıcı (Yeni Modül: `experiments/m3/snapshot_verifier.py`)
- **Kapsam:** `SnapshotVerifier` sınıfı; manifest doğrulama, hash teyidi, Merkle zinciri kontrolü.
- **Erişim Modeli:** Yalnızca salt-okunur snapshot dosyası (`file:...sqlite3?mode=ro`) ve canlı defterin yalnızca `key_registry` / RPC soketi.
- **Kabul Ölçütü:** Vakanın mühürlü SHA'sı ile snapshot veritabanındaki kayıtların birebir uyuşması; dış etkenlerin doğrulamayı bozamaması.
- **Fail-Closed Davranış:** En ufak imza, hash veya sıra numarası uyuşmazlığında sonuç `VERIFICATION_FAILED` döner; vaka asla onaylanmaz.

### Dilim 4: Deterministik Test Suite Tasarımı (Yalnızca Tasarım — Çalıştırma Yok)
A4 aşamasında icra edilmek üzere tasarlanan hedefli test senaryoları:
1. **`NS-18` (Snapshot Tutarlılığı ve Eşzamanlı Commit):** Vaka A doğrulanırken arka planda Vaka B, C, D'nin canlı deftere commit edilmesi; Vaka A'nın starvation almadan başarıyla doğrulanması testi.
2. **`NS-20` (Checkpoint Yarışı ve Torn Page Simülasyonu):** `sqlite3_backup` çalışırken eşzamanlı `PRAGMA wal_checkpoint(TRUNCATE)` ve yoğun yazma enjeksiyonu altında dosya bütünlüğünün bozulmadığının kanıtlanması.
3. **`OB-03` (Salt-Okunur İzolasyon):** Doğrulayıcı sürecin canlı deftere yazma (`INSERT`, `UPDATE`, `DROP`) denemesinde `sqlite3.OperationalError: attempt to write a readonly database` alarak engellendiğinin teyidi.

---

## 6. Bağımsız Dış Denetçiye Açık Karar Soruları ve A1 Kanıt Boşlukları

### 6.1 Dış Denetçiye Sunulan 5 Odaklı Karar Sorusu
1. **(Soru 1 - Starvation vs. Zero-Lag):** Eşzamanlı vaka trafiği altında doğrulamanın açlığa (`starvation`) düşmesini önlemek üzere, canlı defter tepe hash'i yerine vaka tamamlanma commit SHA'sının (`case_commit_sha`) mühürlenmesi mimari açıdan yeterli ve kabul edilebilir midir?
2. **(Soru 2 - İptal Denetimi Kapsamı):** Vaka bazlı mühürlü SHA modelinde, doğrulayıcının anlık canlı `key_registry` durumunu sorgulayarak iptal edilmiş anahtarları fail-closed reddetmesi kuralı, iptal penceresi (`revocation window`) riskini kapatmak için yeterli midir?
3. **(Soru 3 - Rollback Koruması):** Vaka mühürlü commit modelinin rollback saldırılarına karşı güvenliği, bağımsız bir dış güven çıpası (TPM NVRAM monoton sayaç veya harici WORM audit log) olmaksızın yerel dosya sistemi düzeyinde garanti edilebilir mi?
4. **(Soru 4 - Backup API Güvenilirliği):** SQLite WAL modunda çalışan bir defterde transaction bütünlüğünü sağlamak için `sqlite3_backup` API'si tek başına yeterli bir standart mıdır, yoksa snapshot anında kısa süreli `BEGIN IMMEDIATE` transaction kilidi zorunlu tutulmalı mıdır?
5. **(Soru 5 - RPC vs. Snapshot):** Doğrulayıcının izole Unix soket RPC servisi üzerinden sorgulama yapması modeli ile salt-okunur dosya snapshot'ı üzerinden çalışması modeli arasındaki ödünleşimde (RPC kuyruk gecikmesi vs. Snapshot disk I/O ek yükü), uzun vadeli M3 mimarisi için hangisi birincil standart olarak benimsenmelidir?

---

### 6.2 A1 Aşamasında Çözülemeyen Kanıt Boşlukları ve A4 Erteleme Beyanı
- **Ampirik OS Kanıt Yokluğu:** SQLite WAL `-shm` paylaşımlı bellek yarışları, `sqlite3_backup` sayfa kilitleri ve concurrent checkpoint senaryoları Linux çekirdeğinde fiilen koşturulmamıştır.
- **Testlerin Statüsü:** `NS-18`, `NS-20` ve `OB-03` testlerinin tamamı **`NOT_RUN`** durumundadır.
- **Erteleme Beyanı:** Bu kanıt boşlukları A1 aşamasında giderilemez ve giderilmemelidir. İlgili ampirik testler, A1 kabulü ve insan operatör onayı sonrasında A2/A4 yetkili sentetik test ortamında yürütülecektir. Bu testler tamamlanıp tam PASS kanıtı sunulana kadar M3 / NORM-06 kapısı **`BLOCKED`** kalacaktır.

---

## 7. Kanonik Normların Korunması ve Ayrılmış Revizyon Önerileri

Mevcut kanonik normlar (`PROJECT_INSTRUCTIONS.md`, `PROJECT_STATE.md`, `QIT_M3_WP7_CONTRACT_01_V1_0.md`) hiçbir şekilde sessizce değiştirilmemiştir.
Aşağıdaki tabloda mevcut normlar ile bu tasarımda önerilen mimari revizyonlar ayrılmıştır:

| Norm Kodu | Mevcut Kanonik Metin | Tasarlanan Durum | Normatif Statü |
| :--- | :--- | :--- | :--- |
| **NORM-06** | A1-A5 kapıları tamamlanmadan M3/WP7 üretim yetkisi verilemez; 35 ampirik OS testi PASS olmadan kapatılamaz. | Aynen korunmuştur; testler A4'e ertelenmiş olup M3 kapısı `BLOCKED` tutulmaktadır. | **TAM KORUNDU (IMMUTABLE)** |
| **NORM-08** | Monotonic State Integrity & Zero Retries: `max_retries = 0` katıdır; hiçbir başarısız/yetim vaka yeniden çalıştırılamaz. | Aynen korunmuştur; doğrulama hatası alan hiçbir vaka `PENDING`'e dönemez, terminal mühürlü kalır. | **TAM KORUNDU (IMMUTABLE)** |
| **NORM-11** | `consumed_authorizations` tüketimi zorunludur ve kurtarma süreçleriyle atlatılamaz. | Aynen korunmuştur; vaka başlatma ve sonlandırma transaction'larında token tüketimi atomik mühürlenir. | **TAM KORUNDU (IMMUTABLE)** |
| **F-005 Kuralı (Zero-Lag)** | "Doğrulama anına kadar canlı defterde commit değişimi toleransı sıfırdır (zero-lag invariant)." | "Doğrulama, vakanın tamamlandığı andaki mühürlü `case_commit_sha` ve ilişkili manifestoya göre yapılır." | **`PROPOSED / NOT_APPROVED`**<br>*(Dış denetçi ve insan operatör onayına sunulmuş aday kural revizyonudur)* |

---

## 8. Güvenlik, Çalışma Sınırları ve Özet Sonuç

1. **Yalnızca Dokümantasyon:** Bu çalışma kapsamında hiçbir kod dosyası düzenlenmemiş, hiçbir test koşturulmamış, hiçbir veritabanı veya sistem parametresi değiştirilmemiştir.
2. **İzole Worktree:** Tüm dokümantasyon işlemi `/home/vest/QIT-worktrees/task-121-m3-wp7-a1-f005-snapshot-consistency` izole çalışma ağacında yürütülmüştür; ana `/home/vest/QIT` çalışma ağacına dokunulmamıştır.
3. **Draft PR Zorunluluğu:** Değişiklikler taslak PR (Draft PR) olarak sunulacak, otomatik merge yapılmayacak ve insan operatörün incelemesine bırakılacaktır.
4. **Genel Durum Özeti:** A1 kapısı `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`, F-001..013 `OPEN`, A2–A5 `NOT_AUTHORIZED`, 35 test `NOT_RUN`, M3/NORM-06 `BLOCKED`, recovery `BLOCKED`, DEC-0025 `UNVERIFIED_LOCAL_INPUT` durumlarını tavizsiz korumaktadır.
