# WP7 negatif güvenlik test planı

**Durum:** Tasarım; tüm uygulama testleri `NOT_RUN`. Yalnız gelecekte izinli sentetik/atılabilir DB ortamında uygulanabilir. Canlı worker/cgroup/namespace veya kalıcı migration çalıştırılmaz. Her vaka bağımsız bir taze fixture ile yürütülür; birleşik saldırılar tek PASS sayılmaz.

**Ortak ölçüm:** Her vaka öncesi ve sonrası DB ana dosyası, WAL, SHM, şema ve ilgili dizin girdilerinin varlık/hash snapshot'ı; case, admission, proof ve token satırları; OS süreç/cgroup kimlikleri ile sinyal/IPC çağrı sayıları kaydedilir. Ret vakalarında aşağıdaki özgül beklentiye ek olarak yeni token/proof tüketimi, terminal geçiş, DB/OS yazımı, spawn veya sinyal sıfır olmalıdır. Transaction içindeki geçici yazımlar rollback sonrası sıfır kalıcı fark olarak ölçülür. Commit sonrası intent içeren crash vakalarında yalnız belirtilen kalıcı intent beklenir; bu, yan etkisizlik istisnası olarak açıkça ölçülür.

| ID | Önkoşul | Saldırı / enjeksiyon | Beklenen hata ve state | DB / OS yan etkisizliği kanıtı |
| --- | --- | --- | --- | --- |
| NS-01 | Geçerli `RUNNING`, admission ve proof fixture'ı | Proof'ta verilmemiş `authorization_id` | Binding ret; `RUNNING` | Claim/proof satırları ve snapshot aynı; sinyal 0 |
| NS-02 | NS-01 fixture'ı | Manifest, case veya execution alanlarından biri farklı | Binding ret; `RUNNING` | Her alan ayrı alt-vaka; DB farkı ve sinyal 0 |
| NS-03 | Tüketilmiş token fixture'ı | Aynı token ikinci claim'de kullanılır | `ConflictingLedgerError`; mevcut state korunur | İkinci claim rollback; spawn, yeni tüketim 0 |
| NS-04 | Tüketilmiş proof fixture'ı | Aynı `proof_id` veya `proof_nonce` tekrar sunulur | Conflict; terminal tekrar yok | Her anahtar ayrı alt-vaka; proof/terminal farkı 0 |
| NS-05 | Admission kayıtlı worker | PID veya `/proc` starttime değiştirilir ya da PID reuse taklit edilir | Kimlik uyuşmazlığı; `RUNNING` | Her kimlik ayrı alt-vaka; pidfd sinyali 0, DB farkı 0 |
| NS-06 | Admission kayıtlı cgroup | Aynı path altında boot/mount/inode/nonce bileşeni tek tek değiştirilir | `CgroupIdentityMismatchError`; `RUNNING` | Her bileşen ayrı alt-vaka; yeni cgroup'a işlem 0 |
| NS-07 | Geçerli proof fixture'ı | `reaped`, `populated`, `procs`, `rmdir/ENOENT` veya zaman sırası sahteleştirilir | Proof ret; `RUNNING` | Her gözlem ayrı alt-vaka; cleanup ve DB farkı 0 |
| NS-08 | Geçerli anahtar kaydı | İmza baytı, JCS biçimi veya payload-sütun eşitliği bozulur | İmza/binding ret; `RUNNING` | DB snapshot aynı; terminal ve sinyal 0 |
| NS-09 | Geçerli proof fixture'ı | `key_id`, public key bytes veya authority identity/type bozulur | Anahtar/otorite ret; `RUNNING` | Her alan ayrı alt-vaka; DB/IPC farkı 0 |
| NS-10 | Anahtar durum fixture'ları | REVOKED, EXPIRED, henüz etkin değil veya gelecek attestation | Yetki ret; `RUNNING` | Her durum ayrı alt-vaka; claim/proof farkı 0 |
| NS-11 | Üretim doğrulama modu | `SYNTHETIC_TEST_ONLY_MOCK_PROOF` sunulur | Proof ret; `RUNNING` | DB farkı, worker/cgroup işlemi 0 |
| NS-12 | Henüz commit edilmemiş pre-spawn claim | Claim transaction'ında crash/rollback enjeksiyonu | Spawn yasak; case `PENDING` | Token/intent kalıcı farkı ve OS spawn 0 |
| NS-13 | Pre-spawn intent commit edilmiş, spawn çağrılmamış | Commit sonrası spawn öncesi crash | `MAY_HAVE_SPAWNED`; `RUNNING`; admission yoksa `BLOCKED_UNADMITTED_CRASH` | Yalnız intent/claim kalıcı; admission/proof/terminal ve spawn 0 |
| NS-14 | Intent commit edilmiş, spawn denenmiş | Spawn sonrası pidfd/admission öncesi crash veya fork | `MAY_HAVE_SPAWNED`, `BLOCKED_UNADMITTED_CRASH`; `RUNNING` | Yalnız intent ve olası OS soy gözlemi; proof/terminal/sinyal 0; soy yokluğu iddia edilmez |
| NS-15 | Worker kimliği gözlenmiş, admission transaction açık | Admission yazımı/commit sırasında kill | Eksik admission fail-closed; `BLOCKED_UNADMITTED_CRASH`, `RUNNING` | Intent kalır; yarım admission/proof/terminal yok; sinyal 0 |
| NS-16 | Tam admission var | İmzalı admission zamanı var, kernel üyelik gözlemi yok; cgroup boş görünür | `BLOCKED_UNADMITTED_CRASH`; `RUNNING` | Proof/terminal farkı ve cleanup 0 |
| NS-17 | Geçerli recovery fixture'ı | Proof insert, consume insert veya terminal update noktasında hata/kill | Transaction rollback veya tam commit; kısmi mühürleme yok | Her nokta ayrı alt-vaka; satırlar ya hepsi önceki ya hepsi yeni snapshot |
| NS-18 | Sağlam şema fixture'ı | Trigger `WHEN 0`, silinmiş trigger veya kayıp unique index | `IncompatibleSchemaError`; açılış durur | Auto-repair/DDL ve DB/WAL/SHM farkı 0 |
| NS-19 | DB/dizin yok | Salt-okunur getter çağrılır | Açık okuma hatası; state yaratılmaz | DB/dizin/WAL/SHM yeni girdi sayısı 0 |
| NS-20 | Mevcut rollback-journal DB | Salt-okunur getter çağrılır | Okuma ya başarılı ya açık hata; journal mode değişmez | DB header, journal ve dizin snapshot'ı aynı |
| NS-21 | Mevcut WAL-mode DB, WAL/SHM yok | Salt-okunur getter çağrılır | Açık hata veya yan etkisiz okuma; mod değişmez | WAL/SHM oluşturma ve header değişimi 0 |
| NS-22 | Mevcut WAL-mode DB, WAL/SHM var | Read-only veya WAL/SHM erişimi engellenir | Açık hata; sessiz RW fallback yok | WAL/SHM hash, izin ve DB header aynı |
| NS-23 | Eski 13 sütunlu veya kısmi `consumed_cleanups` | Init ya da izinsiz migration denenir | `IncompatibleSchemaError`; migration yok | `ALTER`, tablo/trigger yaratma ve DB farkı 0 |
| NS-24 | Terminal case fixture'ları | `COMPLETED`, `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `FAILED`, `CRASH_ABORTED` için aynı veya yeni update | `TerminalStateImmutableError`/conflict | Her state ayrı alt-vaka; satır ve proof tüketimi aynı |
| NS-25 | Worker aynı UID ile hassas kaynaklara erişebilir | Ledger/WAL/SHM, key, IPC veya cgroup kontrolüne yazma denenir | NORM-06 `OPEN`; `BLOCKED_UNVERIFIED_CLEANUP`, `RUNNING` | Her kaynak ayrı alt-vaka; yazma başarısızlığı ve hash/OS state aynı; başarı olursa kapı FAIL |

Kabul için her vaka beklenen hata/state ve özgül DB/OS kanıtını ayrı kaydetmelidir. Bağımsız denetim ve insan kapısı ayrıca gerekir. Bu planın yazılması güvenlik kabulü değildir; uygulama testleri `NOT_RUN`.
