# Aşama 1A Ubuntu operatör bulguları ve ledger engeli (#250)

**Kanıt sınıfı:** `OPERATOR_REPORTED_OBSERVED`. Aşağıdakiler kullanıcının kendi Ubuntu terminalinden aktardığı salt okunur çıktılardır; ajan, CI veya bağımsız denetim ölçümü değildir. Bu belge `PLAN_ONLY / BLOCKED_LEDGER_PATH / DBUS_OWNER_UNVERIFIED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_REAL_RUN / NO_FS_MUTATION` durumundadır. Önceki gerçek deneme ve izni tüketilmiş sayılır; yeni deneme kararı verilmez.

## Bildirilen gözlemler ve engeller

| Kaynak | Operatörün bildirdiği gözlem | Kanıt sınırı / karar |
| --- | --- | --- |
| `identity`, `manager` | Etkin UID `1000`; Linux `6.8.0-149-generic`; `systemctl --user is-system-running` sonucu `running`; `loginctl` oturumu `State=active`, runtime `/run/user/1000`. `user@1000.service`: `LoadState=loaded`, `ActiveState=active`, `ControlGroup=/user.slice/user-1000.slice/user@1000.service`. | Aynı manager ve gerçek D-Bus benzersiz owner kimliği doğrulanmadı. |
| `bus`, `systemd_binding`, `dbus_binding` | `/run/user/1000/bus` socket, owner UID `1000`, mode `0666`; üst dizin owner UID `1000`, mode `0700`. | Socket tipi, sahibi ve modu gerçek `org.freedesktop.systemd1` unique owner'ını veya bağlantının doğru UID ile kimlik doğrulamasını kanıtlamaz. `DBUS_OWNER_UNVERIFIED`. |
| `cgroup`, `cgroup_binding` | Mount `cgroup2`; kök controllers içinde `memory pids`; ilgili user cgroup'da `cgroup.controllers` ve `cgroup.subtree_control` ayrı ayrı `memory pids`. | UID alt ağacında delegasyon görünürlüğü `OPERATOR_REPORTED`; transient leaf, uygulanan limit, hard kill veya cleanup kanıtı değildir. |
| `ledger`, `ledger_binding` | Kanonik kök `<UID_HOME>/.local/state/qit/stage1a-once`; `namei -l` aktarımında kullanıcıya ait `.local/state` mode `0775` (grup yazabilir), `qit` dizini yok. | `BLOCKED_LEDGER_PATH`. Root, marker ve claim mevcut/sağlıklı sayılmaz; önceki attempt geçmişi bilinmiyor. |
| `target`, `inventory` | `qit-stage1a-*.service` için `list-units --all`: `0 loaded units`; `list-unit-files`: `0 unit files`. | Hedef operation ID / exact unit doğrulanmadı. Liste boşluğu tarihsel deneme yokluğunu, GC görmüş bir unit'i veya claim durumunu kanıtlamaz. |
| `profile`, `observers` | Canlı profile karşılaştırması ve iki gözlemcinin uçtan uca readiness kaydı aktarılmadı. | Statik sözleşme dışında `READINESS_UNVERIFIED`; canlı StopUnit/JobRemoved ve leaf `cgroup.events populated=0` bu aşamada doğrulanamaz. |

Bu tablo [13 kaynaklı salt okunur plan](stage1a_live_readonly_probe_plan.md) için kısmi, operatör kaynaklı bir ektir. Kaynak başına operation/unit eşlemesi, gözlem zamanı ve provenance manifesti yoktur; 13/13 gerçek kanıt tamamlandı denemez. Önceki cleanup sonucu `CLEANUP_INDETERMINATE_UNKNOWN` kalır: başarılı stop bildirimi veya boş unit listesi, aynı leaf üzerinde `populated=0` gözlemi yerine geçmez. `STAGE1A_NOT_PASSED`.

## Ledger engeli ve yalnız tasarım düzeyinde düzeltme

`GlobalOperationLedger._open_dir` (`qit_solver/p6_s5_stage1a_contract.py`) her bileşeni `O_DIRECTORY | O_NOFOLLOW` ile açar; owner'ın root veya etkin UID olmasını ve root-owned sticky ortak ata istisnası dışında `st_mode & 0o022 == 0` koşulunu ister. Son ledger dizini ayrıca etkin UID'ye ait ve `st_mode & 0o077 == 0` olmalıdır. Bu nedenle bildirilen kullanıcı sahipliğindeki `0775` `.local/state` **grup yazma biti nedeniyle reddedilir**. Eksik `qit` bileşeni de `ENOENT` ile fail-closed durur. Marker eksik veya geçersizse `_checked_dir` engeller; `inspect` claim yokluğunu `ledger claim absent; no attempt is proven` olarak reddeder. Mock bootstrap/claim yöntemleri gerçek host için izin değildir.

| Gelecekteki seçenek (uygulanmadı) | Önce gereken etki analizi ve ayrı onay | Geri alma / kalıcı sınır |
| --- | --- | --- |
| `.local/state` için `0775 → 0755` | Sahiplik ve gerçek kip yeniden salt okunur doğrulansın; aynı gruba bağlı başka uygulamaların dosya oluşturma/değiştirme ihtiyacı, ACL, varsayılan ACL ve paylaşılan dizin beklentisi incelensin. Grup yazması kalkacağı için diğer uygulamalar hata alabilir. | Önceki owner, kip ve ACL kaydıyla `0775` geri konabilir; aradaki işlemler ve oluşmuş içerikler otomatik geri alınmaz. |
| `.local/state` için `0775 → 0700` | Aynı analiz, ayrıca grup/diğer kullanıcıların okuma ve dizin geçiş ihtiyacı incelensin. Bu seçenek daha geniş erişim kaybı yaratabilir. | Kayıtlı önceki owner, kip ve ACL'ye dönüş mümkündür; hizmet kesintisi veya ara yazımlar geriye dönük silinmez. |
| İzin değişikliğinden sonra eksik `qit/stage1a-once` yolunu hazırlama | Yalnız kanonik `<UID_HOME>` altında, mevcut bileşenler ve symlink/owner/kip ayrı denetlenerek; `qit` kullanıcı sahipliğinde başka uygulama kullanımı varsa çakışma araştırılarak; son ledger kökü kullanıcı sahipliğinde private `0700` olarak tasarlansın. Marker formatı ve ilk claim için ayrıca insan kararı gerekir. | Yalnız yeni ve boş olduğu kanıtlanan dizinlerin kaldırılması düşünülebilir. Marker/claim yaratılmışsa silme veya tekrar kullanma yapılmaz; geçmiş attempt belirsizliği devam eder. |

`0755` ve `0700` otomatik öneri/uygulama değildir. İzinleri değiştirmeden önce diğer uygulamaların grup erişimi, ACL ve mevcut içerik sahipliği için hedef hostta **ayrı onaylı salt okunur etki analizi** gerekir. Owner değiştirme, alternatif HOME veya başka ledger kökü seçme, eksik yolu otomatik oluşturma güvenlik sözleşmesini aşar. Dosya sistemi düzeltilse bile geçmiş gerçek attempt'in yokluğu kanıtlanmaz.

## Claim ayrımı ve onay kapıları

| Gözlenebilecek durum | Yorum |
| --- | --- |
| Root veya marker `missing` | Sağlıklı ledger yok; `UNCLAIMED` diye yorumlanamaz. Bootstrap yok. |
| Sağlıklı root/marker, claim `UNCLAIMED` (dosya yok) | Yalnız anlık yokluk; geçmiş host attempt'i veya önceki farklı kökü dışlamaz. Canlı koşuya izin vermez. |
| Geçerli `CLAIMED_NO_RETRY` claim | Kimlik ve kayıt incelenir; yeni attempt/retry yok. |
| Corrupt, partial, stale veya kimlik uyuşmaz claim | Fail-closed, insan incelemesi; silme/yeniden yazma yok. |

1. **Ledger dosya sistemi değişikliği:** `.local/state` kip değişimi, dizin/marker hazırlığı ve geri alma kapsamı için, etki analizi sonrasında ayrı açık insan onayı gerekir.
2. **Gerçek host salt okunur sorguları:** Tam komut/yol, hedef UID/host, D-Bus bağlantısı ve redaction içeren [#248 onay şablonu](stage1a_live_readonly_probe_plan.md) için bundan bağımsız açık onay gerekir.
3. **Transient servis:** Sayısal profil, tek operation/unit, claim ve cleanup prosedürü için daha sonra ayrıca açık insan onayı gerekir. İlk iki onay bunu kapsamaz.

Bu işte hiçbir host izni, ledger claim'i, servis, D-Bus, cgroup veya solver çalıştırılmadı. `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO` ve golden problem SHA `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` değişmedi.
