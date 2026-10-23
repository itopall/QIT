# QIT C5.2-B — Son Bağımsız Teknik Kabul Raporu

**Denetçi / bağımsızlık notu:** Bu denetimi Claude Opus 5.5 yaptı. Brif "en güçlü Codex modeli / Extra High" istiyordu; bu şart karşılanmadı. Oturum `/clear` sonrası açıldı ve önceki oturumlardan bağlam taşımıyor. Ancak uygulayıcıyla aynı model ailesinden olabileceğim için bağımsızlığı **kısmi** sayın. Önceki PASS/ACCEPT beyanlarını kanıt kabul etmedim. Bütün sonuçlar aşağıdaki kendi sondalarıma dayanıyor.

## 1. Başlangıç ve bitiş bütünlüğü

| Kontrol | Sonuç |
|---|---|
| HEAD | `9efb1107cb1f0bc59c5c054b04d121f6cc97f27c` (beklenenle aynı, değişmedi) |
| `git status --porcelain` | 6 değişmiş dosya + 19 untracked yol; öncesi ve sonrası birebir aynı |
| 25 yolun SHA-256'sı (korunan 21 yol + denetlenen 4 dosya) | Öncesi ve sonrası aynı (`diff` çıktısı boş) |
| `git diff` | Baytı baytına aynı (`cmp`) |
| Denetlenen dosyalar | `trusted_cleanup_proof.py` `4b4e9af2…`, `benchmark_ledger.py` `3f73d4be…`, `test_benchmark_ledger.py` `54afcab8…`, `requirements.txt` `7c842453…` |

- **19 untracked yol listesi:** Önceki C5.2-B brifindeki tam listeye repoda erişemedim. Bu yüzden listeyi o brifle karşılaştıramadım; yalnızca kendi başlangıç kaydımla tutarlılığı doğrulayabildim.
- **Usul sapması (benden kaynaklı):** Bir sondayı `python3 -I` ile çalıştırdım. `-I`, `PYTHONDONTWRITEBYTECODE` değişkenini yok sayıyor. Sonuç olarak yoksayılan `experiments/m3/__pycache__/` dizininde iki `.pyc` dosyası yazıldı ya da üzerine yazıldı: `benchmark_ledger.cpython-310.pyc` ve `test_benchmark_ledger.cpython-310.pyc`. Git durumu etkilenmedi. Bu dosyalar önceden var olmuş olabileceği için silmedim.
- Kalan her şey (sonda betikleri, scratch DB'ler) repo dışında, scratchpad ve `/tmp` altında oluşturuldu ve temizlendi. `TMPDIR` repo içine yönlendirilmedi. Gerçek `budget.sqlite3` dosyalarından hiçbiri açılmadı.

## 2. Regresyon

```
508 passed in 14.46s
```
**REPRODUCED.** Beklenen 508 PASS ile aynı. Test çalışması sonrasında repoda yeni dosya yok (`find -newer` boş) ve git durumu değişmedi.

## 3. H1 — Güvenilir kanıt okuma: KABUL

Bağımsız sonda 49/50 geçti. Tek sapma okuma sırasındaki dosya baytı değişimi; bkz. P3-1.

- **Refactor eşdeğerliği (REPRODUCED):** HEAD'deki `trusted_cleanup_proof.py`'yi ayrı bir modül olarak yükleyip çalışma ağacıyla 192 senaryoluk bir matriste karşılaştırdım. Matris; anahtar durumunu, `not_before`/`not_after` için ±1 µs sınırlarını, yetki kümelerini, revoke ve sahte anahtar durumlarını ve gelecek tarihli onayın +60 s / +60 s+1 µs sınırını kapsıyor. İstisna tipi, mesaj ve nonce durumu açısından **0 fark** çıktı. `_authorize_signing_key` (`trusted_cleanup_proof.py:1054-1132`) eski 4-6. adımları birebir taşıyor.
- **REVOKED ve EXPIRED (REPRODUCED):** Hem `status` alanıyla hem `revoke_key()` ile iptal edilen anahtar, kalıcılaştırmadan sonra bile reddediliyor.
- **Zaman sınırları (REPRODUCED):** `nb == v` geçiyor, `nb = v+1µs` reddediliyor. `na == clock` geçiyor, `na = clock-1µs` reddediliyor. Çift saat kuralı çalışıyor: `na == v < clock` olduğunda da reddediliyor.
- **Yetki bağlaması (REPRODUCED):** `allowed_authority_types` doğrulayıcı tarafında `ProofKeyError` veriyor. İmzalama tarafı da aynı kuralı ayrıca uyguluyor.
- **Ed25519 (REPRODUCED):** Sahte açık anahtar ve tutarlı biçimde değiştirilmiş payload `ProofSignatureError` veriyor. Sütun sapması ve payload içindeki boşluk değişikliği `ProofBindingMismatchError` veriyor.
- **Nonce (REPRODUCED):** Okuma nonce tüketmiyor; sonrasında yapılan doğrulama başarılı.
- **DB değişmezliği (REPRODUCED):** Başarısız doğrulamaların hiçbirinde DB'nin mantıksal dökümü, `schema_version` değeri ya da db/-wal/-shm baytları değişmedi.

## 4. S-2 — cryptography: KABUL (belirsizlik korunarak)

- `requirements.txt:10-12` bağımlılığı ve "güvenlik güncelliği doğrulanmadı" notunu içeriyor (SOURCE-BASED).
- **Kurulu sürüm:** `cryptography 3.4.8` (Ubuntu paketi `3.4.8-1ubuntu2.4`), OpenSSL 3.0.2. Kullanılan API'ler çalışıyor: üretim, Raw açık anahtar baytları, `from_public_bytes`, imzalama/doğrulama ve `InvalidSignature`. RFC 8032 test vektörü 1 doğru çıktı (REPRODUCED).
- **Bağımlılık eksikliği:** Her iki modül de açık bir `ImportError` ile çöküyor (REPRODUCED). Yan etki: `benchmark_ledger.py:48` artık cryptography'yi doğrudan içe aktarıyor. Bu nedenle `cgroup_lifecycle_guard.py` dahil ledger'ı kullanan her modül cryptography'ye zorunlu olarak bağımlı hale geldi.
- **Sürüm güvenliği (UNVERIFIED):** `>=3.4.8` alt sınırı, bilinen CVE'leri bulunan sürümlere izin veriyor (örn. CVE-2023-23931, CVE-2023-49083). Bu açıklar kullanılmayan API'lerde. Bu bilgi çevrimiçi doğrulanmadı; Ubuntu yamaları da incelenmedi. Belirsizlik doğru biçimde açık bırakılmış.

## 5. H2-A — Migration ayrımı: KABUL

Sonda 24/25 geçti. Tek "FAIL" yanlış pozitif: aramam `MIGRATED_C5_2_CLEANUP_PROOFS_COLUMNS` adlı sabite takıldı.

- **Üretim modülü (REPRODUCED):** Üretim modülünde `ALTER TABLE cleanup_proofs`, `ADD COLUMN proof_payload`, `migrate*` metodu ya da `INSERT INTO cleanup_proofs` yok. Migration yalnızca test dosyasında: `test_benchmark_ledger.py:1049-1188`.
- **Harness izolasyonu (REPRODUCED):** Harness yol veya dizin argümanlarını `ValueError` ile reddediyor. Kendi izole DB'sini kuruyor: dizin 0700, dosya 0600, `O_EXCL|O_NOFOLLOW`. Kapanışta dizini siliyor.
- **Migration sonuçları (REPRODUCED):**

| Durum | Sonuç |
|---|---|
| Boş DB | `CREATED_CANONICAL_SCHEMA`; tekrar çalıştırmada `ALREADY_CANONICAL` |
| Boş HEAD-C1 tablosu | `MIGRATED_EMPTY_C1_TABLE`: 14 sütun, 4 trigger korunuyor, şema kanonik sınıflanıyor |
| Dolu C1 tablosu | `IncompatibleSchemaError`, mutasyon yok |
| FK ihlali | `LedgerIntegrityError`, geri alma |
| Eksik/etkisizleştirilmiş trigger, düşürülmüş indeks | `IncompatibleSchemaError`, mutasyon yok |

- **Normal oluşturma (REPRODUCED):** 14 sütunlu şema oluşuyor; son sütun `proof_payload`.
- **Production recovery (REPRODUCED):** Geçerli bir V1 kanıtıyla bile `recover_orphaned_case` ve `recover_all_orphaned_cases` `BlockedUnverifiedCleanupError` veriyor (`benchmark_ledger.py:2448`, `2475`). `reset_case_to_pending` `InvalidStateTransitionError` veriyor.

## 6. H2-6 — Otomatik başlatma güvenliği

HEAD ve çalışma ağacı, aynı disposable dosyalar üzerinde yan yana çalıştırıldı (REPRODUCED). Satır referansları: `__init__` `benchmark_ledger.py:1298-1311` (`auto_initialize=True` varsayılan); `_open_connection` parent `mkdir` `:1326`, `journal_mode=WAL` `:1335`. Bunların her ikisi HEAD'de de aynı (HEAD `:943-956`).

| # | Durum | HEAD | Çalışma ağacı (C5.2-B) | Kaynak |
|---|---|---|---|---|
| 1 | Var olmayan yol | Üst dizin ve dosya oluşuyor; tam şema; WAL | Aynı (cleanup_proofs artık 14 sütunlu) | Önceden mevcut |
| 1b | Var olmayan yol, `auto_initialize=False` + okuma | `get_cleanup_proof`/`get_case_record` de dosya ve dizin oluşturuyor | `get_trusted_cleanup_proof` 0 tablolu WAL dosyası ve üst dizin oluşturup sonra `IncompatibleSchemaError` veriyor | Mekanizma önceden mevcut, **yeni API bunu miras alıyor** |
| 2 | İlgisiz tablolar | Ledger tabloları ekleniyor; başlık 1/1 → 2/2 (WAL) | Aynı | Önceden mevcut |
| 3 | Eski `case_records` | `ALTER TABLE` ile 7 sütun ekleniyor, tablolar oluşuyor, WAL | Aynı | Önceden mevcut |
| 3b | HEAD ile oluşturulmuş C1 DB | Değişiklik yok | **Değişiklik yok**, LEGACY_C1 olarak kabul | — |
| 4 | Eksik trigger/indeks | Sessizce yeniden oluşturuluyor (kendi kendini onarma) | Aynı; `auto_initialize=False` ile okumada ise fail-closed | Önceden mevcut |
| 5a | Salt okunur niyet (journal modu DB'de okuma) | `get_cleanup_proof` de başlığı WAL'a çeviriyor | `get_trusted_cleanup_proof` başlığı 1/1 → 2/2 yapıyor, change counter +1 | Önceden mevcut mekanizma |
| 5b | `chmod 0444` dosya | `BenchmarkLedgerError`, değişiklik yok | Aynı | — |
| 6a/6b | Kısmi/bozuk C1 | **Sessizce kabul edip tamamlıyor** | `IncompatibleSchemaError`, şema geri alınıyor; yalnız WAL başlığı kalıcı | **C5.2-B iyileştirmesi** |
| 6c | `cleanup_proofs` olmadan `consumed_cleanups` | Ham `OperationalError`, geri alma | Aynı | Önceden mevcut |

**Değerlendirme:**
- **Önceden bilinen davranışlar:** Dosya/dizin oluşturma, WAL'a dönüştürme, `case_records` ALTER'ları, trigger/indeks onarımı ve ilgisiz DB'ye tablo ekleme. Bunların hepsi HEAD'de de aynen var ve C5.2-B regresyonu değil.
- **C5.2-B'nin getirdiği:** Yeni yetki ya da saldırı yüzeyi yok. Bozuk C1 şemalarını fail-closed yapması net bir iyileştirme. Tek yenilik: "read-only" diye belgelenen yeni okuma API'si, önceden mevcut dosya düzeyi yan etkileri miras alıyor (P3-1).
- **İleride gerekenler:** Bu davranış Adendum §9.1.3 ile gerilim içinde. O madde kalıcı DB'lerin denetlenmiş bir plan olmadan değiştirilmesini yasaklıyor; otomatik başlatma ise eski bir ledger'ı WAL'a çevirip sütun ekleyebiliyor. Kalıcı DB için ayrı bir tasarım kapısı gerekiyor: açık `auto_initialize`, salt okunur açılış (`mode=ro`), sürümlü migration ve trigger onarımı yerine fail-closed davranış.
- **C5.2-B sentetik teknik kabulünü engelliyor mu?** Hayır.

## 7. Bulgular

C5.2-B'ye özgü **P0/P1/P2 bulgu yok.**

| ID | Önem | Bulgu | Kanıt | Etiket |
|---|---|---|---|---|
| P3-1 | P3 | `get_trusted_cleanup_proof` "read-only" olarak belgelenmiş. Mantıksal durumu değiştirmiyor, ancak üst dizin ve boş WAL dosyası oluşturabiliyor, journal modundaki DB başlığını WAL'a çeviriyor. | `benchmark_ledger.py:1407`, `:1326`, `:1335` | REPRODUCED (HEAD'deki `get_cleanup_proof` da aynı) |
| P3-2 | P3 | Trigger doğrulaması alt dize eşleşmesine dayanıyor: `WHEN 0` eklenip etkisizleştirilmiş bir trigger kabul ediliyor ve DELETE başarılı oluyor. Aynı UID'li saldırgan zaten tam yazma yetkisine sahip (§12.1); bu nedenle derinlemesine savunma eksiği. | `benchmark_ledger.py:1095-1108` | REPRODUCED |
| P3-3 | P3 | `_synthetic_migrate_empty_cleanup_proofs_table(ledger)` herhangi bir `BenchmarkLedger` kabul ediyor; yol izolasyonu yalnızca harness sınıfının kullanım kuralına dayanıyor. Fonksiyon yalnızca test modülünde. | `test_benchmark_ledger.py:1073` | SOURCE-BASED |
| P3-4 | P3 | Kısmi `consumed_cleanups` şeması tipli hata yerine ham `sqlite3.OperationalError` veriyor (geri alma çalışıyor, fail-closed). | 6c senaryosu | REPRODUCED (HEAD ile aynı) |
| BİLGİ | — | Otomatik başlatma eksik immutability trigger'larını sessizce yeniden oluşturuyor; bu da kurcalama izini siliyor. | §6 senaryo 4 | REPRODUCED (önceden mevcut) |
| BİLGİ | — | cryptography alt sınırı CVE'li sürümlere izin veriyor; ledger artık cryptography'ye sert bağımlı. | `requirements.txt:12`, `benchmark_ledger.py:48` | UNVERIFIED / REPRODUCED |

## 8. Güvenlik değişmezleri

| Değişmez | Durum | Etiket |
|---|---|---|
| Production recovery | BLOCKED | REPRODUCED |
| `max_retries=0` | Korunuyor | REPRODUCED |
| Live L3 | `BLOCKED_BY_AUTHORITY_DESIGN` (Adendum §12.2) | SOURCE-BASED |
| GAP-01 | OPEN (Adendum §12.2; `benchmark_ledger.py:2446`) | SOURCE-BASED |
| Policy B | Yalnız test docstring'lerinde ve harness'ta (`test_benchmark_ledger.py:654`, `:4475`); **kanonik belgede tanımlı değil** | SOURCE-BASED |
| GAP-C5.2-01 | Hiçbir kanonik dosyada yok → **açık eksik** | SOURCE-BASED |
| DEC-0023 | Durumu `PROPOSED / PENDING INDEPENDENT AUDIT`. HEAD commit mesajı "ratify DEC-0023" diyor; bu tutarsızlık. Onaylanmış sayılmadı. | SOURCE-BASED |
| DEC-0024 | Mevcut değil | SOURCE-BASED |
| OS düzeyinde ayrılmış yetki | Uygulanmadı (DEC-0023 §6.2, Adendum §12.3) | SOURCE-BASED |

## 9. Kabul soruları

1. **H1, S-2, H2-A kabul edilebilir mi?** Evet. Üçü de bağımsız sondalarla doğrulandı; S-2'deki sürüm güvenliği belirsizliği açık olarak korunuyor.
2. **H2-6 kapanışı engelliyor mu?** Hayır. Gözlenen bütün yan etkiler önceden mevcut ve HEAD'de de aynen var (REPRODUCED). C5.2-B yeni yetki ya da migration yüzeyi açmıyor, aksine bozuk C1 şemalarını fail-closed yapıyor. Risk gerçek, ancak kalıcı DB tasarım kapısına ait.
3. **C5.2-B'ye özgü P0/P1/P2 var mı?** Yok. Yalnızca P3-1…P3-4 var.
4. **Sonraki kapılara devredilebilecek riskler:**
   - Kalıcı DB için otomatik başlatma, WAL ve trigger onarımı tasarımı (§9.1.3).
   - Salt okunur açılış modu (P3-1).
   - Trigger gövdelerinin tam doğrulanması (P3-2).
   - cryptography sürüm alt sınırı ve CVE incelemesi.
   - OS düzeyinde ayrılmış yetki ve GAP-01.
5. **Eksik yönetişim kayıtları:**
   - `sources/workstreams/benchmark/STATE.md` ve `PROJECT_STATE.md` içinde C5.1/C5.2 kaydı yok.
   - GAP-C5.2-01 kaydı yok.
   - DEC-0023 statüsü ile commit mesajı tutarsız; bağımsız denetim kapısı (`DEC-0023_INDEPENDENT_SECURITY_AUDIT`) kapatılmamış.
   - DEC-0024 yok.
   - Adendum statüsü "IMPLEMENTATION NOT AUTHORIZED" ve C5.2-B için insan uygulama yetkisini gösteren bir kayıt repoda bulunamadı.
   - Policy B kanonik belgede tanımlı değil.
   - Handoff kaydı yok.

## 10. Kararlar

- **TEKNİK: ACCEPT** (yalnız P3 notlarıyla)
- **YÖNETİŞİM: PENDING**
- **ÜRETİM: BLOCKED**

**C5.2-B KAPANIŞ ÖNERİSİ: KAPATILAMAZ**

**Gerekçe:** Teknik olarak bu iş kabul edilebilir durumda. Ancak `sources/AGENTS.md`'ye göre kabul edilmiş bir iş, kanonik durum ve gerekli kayıtlar güncellenmeden kapanmış sayılmaz. Şu an bu kayıtlar eksik:
- STATE/PROJECT_STATE güncellemesi,
- GAP-C5.2-01 kaydı,
- DEC-0023 statüsünün netleştirilmesi,
- C5.2-B uygulama yetkisinin belgelenmesi.

Bu kayıtlar insan operatörün onayıyla tamamlanınca, yeni bir teknik incelemeye gerek kalmadan kapatılabilir. Teknik kabul hiçbir üretim yetkisi vermez: production recovery, live L3 ve kalıcı DB migration BLOCKED kalır.

Sonda betikleri `/tmp/claude-1000/-home-vest-QIT/e28cbe2d-ef63-420b-84cb-ffe88d6e3162/scratchpad/` altında duruyor: `probe_h1.py`, `probe_h26.py`, `probe_h26b.py`, `probe_h2a.py`, `probe_trg.py`, `baseline.txt`, `after.txt`.

Denetim burada sona eriyor.