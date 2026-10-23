# QIT C5.2-B — Bağımsız Teknik Kabul Raporu

## 1. Oturum bağımsızlığı ve sınırlamaları

- Bu denetim, kullanıcının başlattığı yeni bir oturumda STRICT READ-ONLY olarak yürütüldü. Önceki denetim raporları kanıt olarak kullanılmadı. Tüm sonuçlar kaynak koddan, kanonik belgelerden ve bu oturumda çalıştırılan doğrulamalardan geliyor.
- **Bağımsızlık sınırları:**
  - Denetçi model Claude Opus 5.5'tir. Uygulamanın da aynı model veya aynı model ailesiyle yapılmış olabileceği dışlanamaz.
  - Denetim aynı host'ta ve aynı UID ile (`vest`) yapıldı.
  - Bu nedenle sağlanan şey oturum ayrılığıdır. Kurumsal veya insan bağımsızlığı yoktur.
- Depoya hiçbir dosya yazılmadı. Paket kurulmadı, sudo kullanılmadı. Geçici çıktıların tamamı scratchpad'de kaldı (`TMPDIR`, `--basetemp`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`).
- **Şeffaflık notu:** Sürüm durumunu görmek için `pip index versions cryptography` ile PyPI'ye bir kez salt okunur sorgu yapıldı. Bu sorgu kurulum yapmaz.
- **Kanıt eksikliği:** `GAP-C5.2-01` depoda hiçbir yerde tanımlı değil (`grep` boş döndü). Kapsamı belgeden doğrulanamadı. Aşağıdaki gözlemlerim bu yüzden yalnızca ampiriktir.

## 2. Depo başlangıç/bitiş bütünlüğü

| Öğe | Başlangıç | Bitiş |
|---|---|---|
| HEAD | `9efb1107cb1f…` (beklenenle aynı) | aynı |
| `git status --porcelain` | 25 satır (6 M, 19 ??) | aynı 25 satır, porcelain sha256 `dc50c5f5…` |
| `git diff` sha256 | `6038a303eab9…` (6 dosya, +2953/−412) | aynı |
| Korunan 21 yol: SHA-256 | kaydedildi | **birebir aynı** |
| Korunan 21 yol: boyut ve mtime | kaydedildi | **birebir aynı** |
| Depoda başlangıçtan yeni dosya (`find -newer`) | — | yok |

- **Korunan 21 yolun nasıl belirlendiği:** Önceki referans listeye erişimim yoktu. Listeyi başlangıç durumundan türettim: porcelain'deki 25 yoldan denetlenen 4 dosya çıkarıldı, 21 yol kaldı. Bu liste şunlardır:
  - Değiştirilmiş 2 belge: `TRACK1_ANALYTIC_PROTOCOL.md`, `TRACK4_COMPARISON_PROTOCOL.md`.
  - İzlenmeyen 19 yol, üç `budget.sqlite3` dahil.
  - Önceki referans listeyle aynı olup olmadığı **doğrulanamadı**.
- **Porcelain hash'i:** Başlangıçta porcelain çıktısı metin olarak kaydedildi, sha256'sı yalnızca bitişte hesaplandı. İçerik karşılaştırması birebir aynı.
- **`budget.sqlite3` dosyaları:** SQLite ile hiç açılmadı, yalnızca bayt düzeyinde hash alındı. Yanlarında `-wal` veya `-shm` dosyası oluşmadı.
- **Denetlenen 4 dosyanın SHA-256 değerleri (başlangıç = bitiş):**
  - `benchmark_ledger.py`: `3f73d4be…0019`
  - `test_benchmark_ledger.py`: `54afcab8…bd9`
  - `trusted_cleanup_proof.py`: `4b4e9af2…7ab338`
  - `requirements.txt`: `7c842453…9569`
- **Önemli:** C5.2-B commit edilmemiş, çalışma ağacında duruyor. Kabul edilen nesne yukarıdaki 4 hash'tir, `9efb110` değildir.

## 3. H1 denetimi — Güvenilir kanıt doğrulaması

- **Refaktör:** Anahtar kontrolleri (4–6. adımlar) `_authorize_signing_key` fonksiyonuna çıkarıldı (`trusted_cleanup_proof.py:1054`). Doğrulama yolu bu fonksiyonu çağırıyor, sonra imzayı doğruluyor (`:1191`). Nonce yalnızca en sonda tüketiliyor (`:1249`). Yeni kalıcı-okuma API'si `authorize_persisted_proof_key` (`:1290`, `:1307`) yalnızca güvenilir saati kullanıyor (`verification_clock_utc=None`).
- **HEAD ile davranış eşdeğerliği:** HEAD sürümü ve çalışma ağacı aynı Ed25519 tohum anahtarıyla 17 senaryoda karşılaştırıldı. **Fark sayısı 0.** İstisna sınıfları, mesajlar ve nonce durumu birebir aynı.
  - Kapsanan senaryolar: geçerli kanıt, REVOKED durumu, `revoke_key`, EXPIRED, aktivasyondan önce atanmış attestation, `not_before` öncesi saat, `not_after` sonrası attestation ve saat, sınır eşitliği, yetki türü dışı anahtar, imzada bit çevirme, payload değiştirme, hex olmayan imza, +61 s gelecek (ret) / +60 s (kabul), bilinmeyen anahtar, replay.
- **Nonce:** Her başarısız doğrulamada `nonce_consumed=False`. Replay ikinci çağrıda `ProofReplayError` ile reddediliyor.
- **Kalıcı okuma (`get_trusted_cleanup_proof`):** REVOKED, EXPIRED, geçmiş `not_after`, gelecek `not_before`, izinsiz yetki türü ve aynı key_id'ye bağlı farklı açık anahtar durumlarının hepsi reddediliyor. Her durumda **DB dökümü değişmedi** ve `consumed_cleanups` sayısı değişmedi. `key_store=None` verildiğinde DB'ye dokunmadan `ProofKeyError` atılıyor.
- **Satır/payload tutarlılığı (`benchmark_ledger.py:1234`):** Sütun sapması, imza sapması ve kanonik olmayan JSON `ProofBindingMismatchError` veriyor. TEXT olmayan payload `ProofSchemaError` veriyor.

**Sonuç: H1 karşılanıyor.**

## 4. S-2 denetimi — Bağımlılık

- `requirements.txt:10-12` satırlarında `cryptography>=3.4.8` tanımlı. Kurulu sürüm Ubuntu paketi `3.4.8-1ubuntu2.4` (OpenSSL 3.0.2). Ed25519 imzalama ve doğrulama API'leri çalışıyor.
- **Eksik bağımlılık testi** (`cryptography` import'u engellenerek):
  - Import edilemeyenler: `trusted_cleanup_proof`, `benchmark_ledger`, `cgroup_lifecycle_guard`, `guarded_case_runner`, `run_l2_smoke_tests`. Hata açık bir `ModuleNotFoundError`, yani fail-closed.
  - Etkilenmeyenler: `worker`, `resource_guard`, `l2_authorization`, `benchmark_runner`.
  - **Yeni bağlılık:** HEAD'deki `benchmark_ledger` cryptography olmadan import ediliyordu (doğrulandı). Bağlılığı yeni getiren satır `benchmark_ledger.py:48`'deki `from cryptography.exceptions import InvalidSignature` import'udur. Bu bağlılık L2 ve guard zincirine geçişli olarak yayılıyor.
- **Sürüm güvenliği belirsizlikleri:**
  - Üst sınır yok. Dosyadaki diğer girdiler `<N` sınırı kullanıyor. Temiz bir ortamda test edilmemiş bir sürüm kurulur; PyPI'de en güncel sürüm 50.0.2.
  - Upstream 3.4.8 sürümünün bilinen CVE'leri var. Ubuntu'nun yamaları geri taşıyıp taşımadığı doğrulanmadı. Satır 11'deki yorum bunu dürüstçe belirtiyor.

## 5. H2-A denetimi — Migration izolasyonu

- **Üretim modülü:** `BenchmarkLedger` içinde `migr` içeren hiçbir öznitelik yok. `initialize_schema` (`:1379-1399`) eski C1 tablosuna dokunmuyor. Bilinmeyen veya kısmi şemayı reddediyor.
- **Göç yalnızca test düzeneğinde:**
  - `DisposableMigrationHarness` (`test_benchmark_ledger.py:1122`) dosyayı `O_CREAT|O_EXCL|O_NOFOLLOW, 0600` ile kendisi oluşturuyor (`:1148`). Çağıranın yol vermesi reddediliyor.
  - Tek ALTER ifadesi: `ADD COLUMN proof_payload TEXT NOT NULL`, DEFAULT yok (`:1053`).
- **Ampirik sonuçlar (yalnızca geçici DB'ler):**

| Senaryo | Sonuç | DB değişti mi | Sütun |
|---|---|---|---|
| Boş/yeni DB | `CREATED_CANONICAL_SCHEMA` | evet | 14 |
| Boş C1 | `MIGRATED_EMPTY_C1_TABLE` | evet | 14 |
| Dolu C1 | `IncompatibleSchemaError` | hayır | 13 |
| Eksik trigger veya eksik indeks | `IncompatibleSchemaError` | hayır | 13 |
| Kısmi tablo veya yalnızca `consumed_cleanups` | `IncompatibleSchemaError` | hayır | — |
| FK ihlali (yetim case) | `LedgerIntegrityError` | hayır | 13 |
| ALTER sonrası enjekte edilen hata | rollback | hayır | 13 |
| Zaten kanonik | `ALREADY_CANONICAL` | hayır | 14 |

- **Kanonik şema:** 14 sütunlu tablo (`benchmark_ledger.py:210-228`) DEC-0023 §4.2 ile birebir uyumlu.
- **Mevcut veritabanları:** Hiçbir mevcut veritabanı değiştirilmedi (bkz. §2).

**Sonuç: H2-A karşılanıyor.**

## 6. Sentetik kurtarma düzeneği (`DisposableMockRecoveryHarness`)

Her ret durumunda DB dökümünün değişmediği tek tek doğrulandı.

- **Geçerli kurtarma:** `CRASH_ABORTED` oluyor, satır sayıları (1, 1).
- **Policy B:** `CRASH_ABORTED` durumundaki case'e yeni ve geçerli kanıtla tekrar denendiğinde `TerminalStateImmutableError` atılıyor (`test_benchmark_ledger.py:682`). Yanlış türde girdi `CrashRecoveryPreconditionError` veriyor.
- **Replay:** Büyük harfe çevrilmiş nonce, aynı `proof_id` ve başka case'i sertifikalayan kanıtın üçü de `ConflictingLedgerError` veriyor (nonce taraması `:814`).
- **Bağlamalar:**
  - Yanlış `execution_id` → `ProofBindingMismatchError` (`:705`, `:763`).
  - Yanlış `cgroup_nonce` veya `boot_id` → `CgroupIdentityMismatchError` (`:741`).
  - İmzalı admission zamanı ile kalıcı kayıt farklı → `ProofBindingMismatchError`.
  - Değiştirilmiş imza, revoke edilmiş anahtar ve kayıtsız anahtar → ilgili ret hataları.
  - PENDING durumundaki case → `InvalidStateTransitionError`.
- **Üretim yolu:** `BenchmarkLedger.recover_orphaned_case(V1)` ve `recover_all_orphaned_cases` çağrıları `BlockedUnverifiedCleanupError` veriyor (`:2448`, `:2475`). `reset_case_to_pending` her zaman hata veriyor.
- **GAP-C5.2-01 kapsamındaki açık bağlamalar (tamamlanmış sayılmadı).** Aşağıdakilerin her biri sentetik düzenekte **kabul edilip** case'i `CRASH_ABORTED` yapıyor:
  - Hiç verilmemiş bir `authorization_id`. `consumed_authorizations` tablosunda bu sütun yok ve doğrulamaya `expected_authorization_id` geçilmiyor.
  - Rastgele `primary_pid`/`primary_starttime`. `case_records` tablosunda worker kimliği tutulmuyor.
  - Rastgele `cgroup_path`.
  - Rastgele `authority_identity`.

## 7. H2-6 değerlendirmesi — Otomatik başlatma

HEAD ve çalışma ağacı yalnızca geçici DB'lerde, yan yana çalıştırıldı.

| # | Senaryo | HEAD | WORK | Sınıf |
|---|---|---|---|---|
| 1 | Yeni yolda iç içe dizin ve dosya oluşturma (`:1326`, `auto_initialize=True` `:1301/:1311`) | oluşturuyor | oluşturuyor | Önceden mevcut |
| 2 | İlgisiz DB'ye 20 nesne ekleme ve WAL'e çevirme (`:1335`) | evet | evet | Önceden mevcut |
| 3 | Eski `case_records` tablosunda ALTER (`:1446`) | evet | evet | Önceden mevcut |
| 4 | Eksik trigger ve indeksi sessizce onarma | evet | evet: `_create_schema` (`:1398`) sınıflandırmadan (`:1399`) **önce** çalışıyor | Önceden mevcut; yeni trigger doğrulaması init yolunda eksikliği tespit edemiyor |
| 5–6 | Kısmi veya hatalı tipli şema | `OperationalError` / hatalı tipli şemayı **kabul ediyor** | `IncompatibleSchemaError`, mantıksal şema değişmiyor | İyileşme. Ancak WAL başlık baytı yine değişiyor (önceden mevcut) |
| 7–8 | `get_cleanup_proof` okumasının fiziksel yan etkisi | dosya oluşturma + WAL | aynı | Önceden mevcut |
| 9–10 | Yeni "read-only" `get_trusted_cleanup_proof` | yok | dosya/dizin oluşturuyor, DB'yi WAL'e çeviriyor | **C5.2-B'nin getirdiği yeni risk (düşük).** Aynı mekanizma yeni bir API yüzeyine taşınıyor |
| 11 | `key_store=None` | — | DB'ye dokunmadan ret | Doğru |

**Kapanışa etkisi:** H2-6, sentetik C5.2-B kapanışını **engellemiyor**:
- Mekanizma HEAD'de zaten var.
- Üretim kurtarma yolu bloklu.
- Kalıcı hiçbir DB'ye dokunulmadı.
- Göç yalnızca geçici düzenekte yapılabiliyor.

Ancak kalıcı bir ledger açılmadan önce (WP7.3/C6) kapatılması zorunludur.

## 8. Regresyon testleri

`test_benchmark_ledger` (158), `test_trusted_cleanup_proof` (66), `test_cgroup_lifecycle_guard` (143), `test_guarded_case_runner` (104) ve `test_resource_guard` (37) çalıştırıldı.

- **Sonuç: 508 passed, 14.24 s.** Referans değerle aynı.
- 508'in bu beş dosyadan oluştuğunu sayılardan çıkardım. Referans kompozisyon kayıtlı değil.
- `test_l2_acceptance` fiziksel cgroup üzerinde worker başlattığı için çalıştırılmadı.

## 9. Bulgular

- **P0:** Yok.
- **P1:** Yok (C5.2-B'nin sentetik kapsamı için).
- **P2:**
  1. **Yeni read-only API'nin fiziksel yan etkisi.** `get_trusted_cleanup_proof` (`benchmark_ledger.py:1401`, `:1326`, `:1335`) dosya ve dizin oluşturuyor, DB'yi WAL'e çeviriyor (H2-6, yeni risk).
  2. **Geçişli bağımlılık ve sınırsız sürüm.** `benchmark_ledger.py:48` ile `cryptography` tüm L2/guard zincirine zorunlu hale geliyor. `requirements.txt:12` satırında üst sınır yok ve güvenlik durumu doğrulanmamış.
  3. **Init yolu doğrulamadan önce onarıyor.** `benchmark_ledger.py:1398-1399` trigger ve indeksi önce yeniden oluşturup sonra doğruluyor. Bu nedenle eksik bir immutability trigger'ı init yolunda tespit edilemiyor (önceden mevcut).
- **P3:**
  1. GAP-C5.2-01 bağlamaları (`authorization_id`, worker pid/starttime, `cgroup_path`, `authority_identity`) bilinen açık durumda.
  2. Gelecek attestation için 60 s tolerans (`trusted_cleanup_proof.py:1098`) belgelenmiş ama DEC-0023 §3.3'te tanımlı değil.
  3. Boş C1 göçü SQLite ≥3.37 davranışına dayanıyor (`ADD COLUMN NOT NULL` boş tabloda). Sürüm 3.37.2'de doğrulandı.

## 10. Açık güvenlik riskleri

- **OS düzeyinde ayrılmış yetki (NORM-06) uygulanmamış.** Düzenekler aynı UID altında yalnızca test izolasyonu sağlıyor.
- **GAP-01, B1 ve GAP-C5.2-01 açık.**
- **Kalıcı replay koruması yalnızca sentetik DB'de var.** InMemory tracker yalnızca test içindir.
- **Otomatik başlatma riski açık.** Kalıcı ledger yolları için H2-6 riskleri sürüyor.

## 11. Yönetişim eksikleri

1. `PROJECT_STATE.md` ve `workstreams/benchmark/STATE.md` dosyalarında DEC-0023, C5.1 veya C5.2 hiç geçmiyor. Bir sonraki gate hâlâ `M3_WP7_3_SCOPING_AND_AUDIT`.
2. DEC-0023'ün durumu `PROPOSED / PENDING INDEPENDENT AUDIT` (satır 3). Buna karşın HEAD commit mesajı "ratify DEC-0023" diyor.
3. D1 feragati (DEC-0023 §6) kanonik kayıtta yok. Konuşma kaydı kanonik değil (AGENTS.md).
4. GAP-C5.2-01 depoda tanımlı değil.
5. C5.2-B commit edilmemiş. 508 testin referans kompozisyonu kayıtlı değil.
6. *Kapsam dışı gözlem, genişletilmedi:* `PROJECT_STATE.md:153` satırındaki dondurulmuş TRACK4 SHA'sı (`a0dc9e…`) commit edilmemiş çalışma kopyasıyla eşleşiyor. HEAD'deki sürümün hash'i `497b8f…`.

## 12. C5.2-B kapanış önerisi

Kapanıştan önce yapılması gerekenler:
- 4 dosya yukarıdaki hash'lerle commit edilmeli.
- D1, D2, bu denetimin bağımsızlık sınırları ve GAP-C5.2-01'in tanımı kanonik kayda geçmeli.
- P2-1 ve P2-3, kalıcı ledger kullanımından önce kapatılacak işler olarak açılmalı.

| Boyut | Sonuç |
|---|---|
| **TEKNİK** | **ACCEPT** (yalnızca sentetik/geçici kapsam, yukarıdaki 4 hash için) |
| **DENETİM BAĞIMSIZLIĞI** | **PARTIAL** (oturum ayrı; model ailesi, host ve UID ortak olabilir) |
| **YÖNETİŞİM** | **PENDING** |
| **ÜRETİM** | **BLOCKED** |
| **C5.2-B KAPANIŞ ÖNERİSİ** | **CLOSE_AFTER_GOVERNANCE** |

Güvenlik değişmezlerinin tamamı korunuyor:
- Production recovery: BLOCKED.
- Live L3: BLOCKED.
- Kalıcı DB migration: NOT AUTHORIZED.
- `max_retries=0`.
- Policy B: terminal durumlar değiştirilemez.
- GAP-01: OPEN.
- GAP-C5.2-01: OPEN.
- OS-separated authority: NOT IMPLEMENTED.
- DEC-0023 güvenlik denetimi: PENDING.

Bu rapor yeni bir üretim yetkisi oluşturmaz.