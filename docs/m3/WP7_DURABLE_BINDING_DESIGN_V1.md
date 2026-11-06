# WP7 kalıcı yürütme bağı — tasarım v1

**Durum:** ÖNERİ / yalnız belge. GAP-C5.2-01 `OPEN`; üretim güvenliği `BLOCKED`. Bu belge kod, canlı yürütme, kalıcı veritabanı migration veya recovery yetkisi vermez. DEC-0025 yerel girdisi incelenmedi; uyumluluk `UNVERIFIED_LOCAL_INPUT`.

## Güven sınırı ve sahiplik

Bağımsız yetki otoritesi, insan onayını `authorization_id`, `manifest_id`, `case_id`, `execution_id`, tek kullanımlık token özeti, izinli otorite ve anahtar kimliğiyle imzalar. İmzalı JCS (RFC 8785) baytları Ed25519 ile doğrulanır; bilinmeyen alan, sürüm, anahtar, kapsam veya imza reddedilir. Özel anahtar yalnız ayrı OS yetki alanındaki otoritededir; ledger ve doğrulayıcı yalnız açık anahtar taşır. Anahtar kaydı `key_id`, ham 32 bayt açık anahtar, izinli `authority_type`, `authority_identity`, etkinlik penceresi ve `ACTIVE/REVOKED/EXPIRED` durumunu sabitler. Yenileme yeni `key_id` üretir; iptal geri alınmaz. Güvenilir UTC saatinde hem attestation hem doğrulama anı sınanır; gelecekteki attestation reddedilir. Sentetik `SYNTHETIC_TEST_ONLY_MOCK_PROOF` asla üretim yetkisi değildir.

NORM-06 için worker'ın ledger, WAL, SHM, anahtar ve otorite soketine yazamadığı **doğrulanmış** ayrı UID, mount namespace veya bağımsız daemon sınırı gerekir. Aynı UID içindeki Python sınıfı, izin kontrolü veya imza tek başına güven sınırı değildir. Sınır yoksa `BLOCKED_UNVERIFIED_CLEANUP`, `RUNNING` korunur. Üretimde in-band recovery NORM-12 uyarınca devre dışıdır. Bağımsız denetim ve insan kararı ayrı kapıdır.

## Önerilen kalıcı kayıtlar ve sıralama

Sürüm 1 önerisi: `execution_admissions` tekil `(manifest_id, case_id, execution_id)` üzerinde yetki kimliği, token digest, worker PID, `/proc/<pid>/stat` field 22 `starttime`, cgroup `(boot_id, mount_id, stx_ino, cgroup_nonce, path)`, admission zamanı/kanıt kaynağı, `authority_identity/type/key_id` ve değişmez `schema_version` tutar. Her alan `NOT NULL` veya açık pre-admission durumuyla modellenir; kör `NULL` eşleşmesi kabul edilmez. İmzalı proof payload içindeki manifest/case/execution/authorization, worker, cgroup, authority ve proof nonce bu kayda **tam eşit** karşılaştırılır. `cgroup_path` tek başına kimlik değildir. `cleanup_proofs` içindeki yinelenen sütunlar imzalı payload ile birebir eşleşir; `consumed_cleanups` tekil proof ID, proof nonce ve case/execution bağı içerir. Yabancı anahtarlar açık, benzersiz kısıtlar ve terminal-state trigger'ları etkin olmalıdır.

Önce `BEGIN IMMEDIATE` içinde yetki imzası ve kapsamı denetlenip `consumed_authorizations` için tekil claim, case `PENDING → RUNNING`, `spawn_intent_committed=TRUE`, `MAY_HAVE_SPAWNED`, execution ve cgroup kimliği atomik yazılıp commit edilir. **Commit başarısızsa spawn yoktur.** Token tekrarında veya çakışan execution'da rollback. Worker spawn sonrası pidfd açılır; spawn PID/starttime ve kimlik bilgileri karşılaştırılır. Admission, açık cgroup dizin FD'sine bağlı `(boot_id,mount_id,stx_ino,nonce)` ve kernel kaynaklı üyelik gözlemiyle kaydedilir; yalnız imzalı `admitted_at_utc` bağımsız admission kanıtı değildir. Pre-admission fork veya crash belirsizliğinde `BLOCKED_UNADMITTED_CRASH`, case `RUNNING` kalır. Yeniden başlatmada eski pidfd numarası kullanılamaz. Sinyaller yalnız doğrulanmış pidfd'ye gönderilir; `cgroup.kill`, `killpg` ve negatif PID yasaktır.

Fiziksel temizlik kanıtı, ana worker reap, ilgili tüm alt süreçlerin yokluğu, aynı cgroup nesnesinde `populated=0`, boş `cgroup.procs`, `rmdir` ve sonrasında `ENOENT` gözlemlerini taşır. Path yeniden kullanımı veya kernel gözlemi eksikliği kanıt sayılmaz. NORM-06 sınırı doğrulanmış olsa bile admission ve bağımsız denetim eksikse otomatik mühürleme yoktur.

Recovery tasarımında `BEGIN IMMEDIATE` içinde şema/anahtar/imza/zaman, imzalı payload ↔ satır ↔ `execution_admissions` tam eşleşmesi, `RUNNING` ve admission, proof ID/nonce tüketilmemişliği doğrulanır. Ardından proof kaydı, `consumed_cleanups` ve `RUNNING → CRASH_ABORTED` ile run `ABORTED` tek commit'te gerçekleşir. Her hata tüm işlemi geri alır; proof/token tüketimi ve terminal geçişi kısmi kalmaz. `max_retries=0`; terminal durumların aynı içerikle yeniden yazılması dahi reddedilir. Bu akış **öneridir**, mevcut üretim recovery yetkisi değildir.

## Şema ve açılış güvenliği

Yalnız okuma API'si `file:...?mode=ro` ile mevcut DB'yi açar; dizin/DB/WAL yaratmaz, `journal_mode` değiştirmez, schema kurmaz. Init önce `user_version`, tablo, index, FK, trigger tanımları ve beklenen digest/semantik bütünlüğü kontrol eder; eksik veya `WHEN 0` ile etkisiz trigger'ı otomatik tamir etmez. Bilinmeyen DB, kısmi `consumed_cleanups` veya eski 13 sütunlu şema `IncompatibleSchemaError` ile durur. Migration ayrı sürümlü, yedek ve rollback planlı, bağımsız denetimli ve insan onaylı olmalıdır; burada uygulanmaz. WAL/SHM yan etkisi, izinsiz `ALTER`, otomatik tablo oluşturma ve sentetik migration yardımcısının kalıcı DB'ye erişimi fail-closed durdurulur.

## Açık kararlar ve riskler

- HIGH-1: Aynı UID altında ledger/anahtar erişimi; gerçek OS ayrımı seçimi ve denetimi açık. HIGH-2: Spawn ile admission arasındaki soy belirsizliği; kernel kaynaklı güvenli admission stratejisi açık.
- MEDIUM-1: Read-only API ve WAL/başlık yan etkileri; `mode=ro` ve yan etki yokluğu tasarlandı, uygulanmadı. MEDIUM-2: Trigger bozma/auto-repair; açılış öncesi tam şema denetimi tasarlandı, uygulanmadı.
- DEC-0024 §9 P2-2 bağımlılık/CVE doğrulaması, P3 zaman toleransı ve SQLite sürüm uyumu; anahtar iptalinde geçmiş kanıt politikası; cgroup mount kimliğinin kernel doğrulama yöntemi; proof nonce ömrü ve crash sonrası manuel işlem protokolü ayrı karara muhtaçtır.
- Kök `PROJECT_STATE.md` `origin/main` SHA'sını `15b30fc...` gösterirken bu dalın doğrulanmış başlangıcı `cfec2ecfa704d21a442211987d5af7c0141fa8c6`; `SESSION_HANDOFF.md` hâlâ P4/R3 ve `d32ea95...` bildirir. Bunlar kapsam dışı kanonik güncelleme ihtiyacıdır; P4 belgeleri değiştirilmedi.

Kaynaklar: `QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md` §§3–10; `DEC-0023` §§3–7; `DEC-0024` §§7–11,13; `DEC-0026` §§4–6.
