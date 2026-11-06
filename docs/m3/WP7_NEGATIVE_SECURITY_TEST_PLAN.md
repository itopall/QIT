# WP7 negatif güvenlik test planı

**Durum:** Tasarım; tüm uygulama testleri `NOT_RUN`. Yalnız gelecekte izinli sentetik/atılabilir DB ortamında uygulanabilir. Her deney öncesi/sırası/sonrası case, proof, token, WAL ve şema snapshot'ı karşılaştırılmalı; ret halinde atomik rollback, sıfır yeni tüketim ve sıfır terminal mühürleme ölçülmeli. Canlı worker/cgroup/namespace veya kalıcı migration çalıştırılmaz.

| Senaryo / ölçüm | Beklenen fail-closed sonuç |
| --- | --- |
| İmzalı kanıtta hiç verilmemiş `authorization_id`, yanlış manifest/case/execution veya token digest | Binding reddi; `RUNNING`, token/proof tüketimi yok |
| Aynı token, `proof_id` ya da `proof_nonce` ikinci kez, farklı case'e veya aynı case'e sunulur | `ConflictingLedgerError`; ikinci işlem rollback; terminal tekrar yok |
| Worker PID değişir, `starttime` değişir veya PID yeniden kullanılır | Kimlik uyuşmazlığı; pidfd sinyali sıfır; recovery yok |
| Pre-admission fork/crash, admission zamanı ya da kernel gözlemi eksik; cgroup boş görünür | `BLOCKED_UNADMITTED_CRASH`; case `RUNNING`, retry yok |
| Aynı path'te yeni cgroup; boot/mount/inode/nonce bileşenlerinden her biri tek tek değiştirilir | `CgroupIdentityMismatchError`; yeni nesneye sinyal/temizlik yok |
| Sahte `reaped`, `populated`, `procs`, `rmdir/ENOENT` veya imzalı zaman sırası | Proof reddi; fiziksel temizlik varsayılmaz |
| İmza baytı/JCS biçimi, payload sütunu, key ID, public key bytes veya authority identity/type bozulur | İmza/row/key/binding reddi; DB değişmez |
| İptal edilmiş, süresi geçmiş, henüz etkin olmayan anahtar; gelecekteki attestation; sentetik proof üretimde | Yetki reddi; `CRASH_ABORTED` yok |
| Claim commit öncesi, commit sonrası spawn öncesi, spawn sonrası admission öncesi crash | İlkinde spawn yok; son ikisi `MAY_HAVE_SPAWNED`, admission yoksa `BLOCKED_UNADMITTED_CRASH`; otomatik rollback-to-PENDING yok |
| Proof yazma, consume insert ve terminal update noktalarının her birinde hata/kill simülasyonu | Tek transaction rollback veya tümü commit; asla kısmi mühürleme |
| İmmutability trigger'ı `WHEN 0` yapılır, silinir ya da index kaybolur; init denenir | Şema uyumsuzluğu, otomatik onarım yok, DB değişmez |
| Salt-okunur getter yok DB/yok dizinde, rollback-journal DB'de, mevcut WAL olmadan çağrılır | DB/dizin/WAL/SHM oluşturulmaz, header/journal mode değişmez; yoksa açık hata |
| İzinsiz migration veya eski 13 sütunlu/kısmi `consumed_cleanups` şeması açılır | `IncompatibleSchemaError`; `ALTER`, tablo/trigger yaratma yok |
| `COMPLETED`, `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `FAILED`, `CRASH_ABORTED` için yeni veya aynı içerikli update/recovery | `TerminalStateImmutableError` veya conflict; satır ve proof tüketimi değişmez |
| OS ayrımı yok, aynı UID worker ledger/anahtara erişebilir | `BLOCKED_UNVERIFIED_CLEANUP`; `RUNNING`, production recovery devre dışı |

Kabul için her test hem beklenen hata sınıfını hem yan etkisizliği kanıtlamalı; bağımsız denetim ve insan kapısı ayrıca gerekir. Planın yazılması hiçbir güvenlik açığını kapatmaz.
