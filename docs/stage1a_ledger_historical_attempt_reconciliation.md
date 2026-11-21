# Stage 1A ledger ve tarihsel deneme uzlaştırması (#254)

**Karar:** `PLAN_ONLY / PARENT_PERMISSION_FIXED_OPERATOR_REPORTED / LEDGER_NOT_INITIALIZED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_REAL_RUN / NO_FS_MUTATION`. Bu belgedeki `NO_REAL_RUN` ve `NO_FS_MUTATION` yalnız **bu görev** içindir; 19 Kasım'daki gerçek denemeyi inkâr etmez.

## Kanıt ve ayrı durumlar

- Kullanıcı, kendi Ubuntu terminalinde UID 1000 hesabının `<UID_HOME>/.local/state` kipini `0775` → `0755` değiştirdiğini ve `stat` sonucunda `755` ile owner/group eşleşmesi gördüğünü bildirdi: `PARENT_MODE_0755_OPERATOR_REPORTED`. Bu yalnız `OPERATOR_REPORTED` kanıttır; ajan veya bağımsız ölçüm değildir. Önceki `BLOCKED_LEDGER_PARENT_PERMISSION` alt engeli bu rapora göre giderilmiş sayılır. ACL, diğer ata bileşenleri ve güncel host durumu ayrıca doğrulanmadı.
- `<UID_HOME>/.local/state/qit/stage1a-once` kökü, `.stage1a-ledger-v1` marker'ı ve `stage1a-once.json` claim'i için varlık, owner, kip veya bütünlük kanıtı yoktur: `LEDGER_ROOT_MARKER_CLAIM_UNVERIFIED / LEDGER_NOT_INITIALIZED`. [Önceki operatör bulgusu](stage1a_operator_readonly_findings.md) `qit` bileşenini eksik bildirmişti. Üst dizinin `0755` olması bunları oluşturmaz veya doğrulamaz.
- [Issue #219 gerçek host yürütme raporu](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111), [tek deneme onayı](https://github.com/itopall/QIT/issues/219#issuecomment-7011425262) ve [bağımsız sonuç incelemesi](https://github.com/itopall/QIT/issues/219#issuecomment-7023879407) önceki **bir raporlanmış** gerçek transient `/bin/sleep 20` servis denemesinin kaynağıdır. Raporda `stop rc=0`, liderin yokluğu ve limit dosyaları gözlemi bulunur; aynı leaf'in `cgroup.events populated=0` değeri GC/unload yüzünden okunamamıştır. Kanıt sınıfı gerçek host **ajan yürütme raporu ve inceleme yorumu**dur; bu görevde yeniden ölçülmedi. Sonuç `CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_RETRY`; o onay tüketilmiştir.
- Rapordaki unit adı kaynak yorumda kayıtlıdır; bunu yeni claim kimliği olarak türetmiyoruz. Bu denemenin ledger `operation_id` eşlemesi, o sırada hangi kanonik veya başka ledger kökünün kullanıldığı, claim bulunup bulunmadığı ve **tüm host geçmişindeki toplam deneme sayısı** kanıtlanmış değildir: `UNKNOWN / NO_RETRY`. Tek raporlanmış gerçek deneme, başka deneme olmadığı anlamına gelmez.

## Tek-deneme kuralı ve karar matrisi

[`GlobalOperationLedger` sözleşmesi](../qit_solver/p6_s5_stage1a_contract.py) her yol bileşeninde `O_NOFOLLOW`, owner ve `st_mode & 0o022` denetler; son kökte etkin UID sahipliği ve `st_mode & 0o077 == 0` ister. `_checked_dir` marker'ı, `inspect` geçerli claim'i zorunlu tutar. `bootstrap_for_mock_test` ve `claim_once_for_mock_test` yalnız yalıtılmış mock test içindir; gerçek host claim'i veya geçmiş deneme kaydı değildir. Farklı `canonical_root` seçimi host çapında tek-deneme güvencesi sağlamaz.

| Salt okunur incelemede olası durum | Yorum ve karar |
| --- | --- |
| `MISSING_ROOT/MARKER` | Ledger sağlığı yok; `UNCLAIMED` veya kullanılmamış deneme değildir. `STOP / NO_RETRY`; otomatik bootstrap yok. |
| `VALID_UNCLAIMED` | Sağlıklı root/marker altında claim dosyasının anlık yokluğu geçmişte deneme yapılmadığını kanıtlamaz. Bilinen tarihsel deneme tüketilmiştir: `STOP / NO_RETRY`. |
| `CLAIMED_NO_RETRY` | Geçerli claim'in UID, operation ve unit kimliği kaynak kayıtla karşılaştırılmalı; eşleşse de tekrar yok. Uyuşmazlıkta geçmiş `UNKNOWN / NO_RETRY`. |
| `CORRUPT_OR_STALE` | Kısmi, bozuk, eski veya kimliği uyuşmayan claim fail-closed engeldir. Silme, onarma veya yeniden yazma yok; `STOP / NO_RETRY`. |
| `HISTORICAL_ATTEMPT_ALREADY_CONSUMED` | Issue #219'daki gerçek deneme, disk claim'i bulunmasa da belgesel olarak `HISTORICAL_ATTEMPT_CONSUMED` kabul edilir. Bu bir dosya kaydı veya `CLAIMED_NO_RETRY` iddiası değildir. `STOP / NO_RETRY`. |

Hiçbir satır otomatik `LIVE_GO` vermez. Eksik marker/claim'i şimdi yazmak veya yeni kök seçmek deneme saatini sıfırlamaz. Kayıp/belirsiz kayıt başarılı cleanup, kullanılmamış hak veya geçmişte hiç servis denenmediği şeklinde yorumlanamaz. Mock claim ile gerçek host claim'i ayrı kalır; `GLOBAL_HOST_CLAIM_NOT_ENFORCED`.

## Ayrı sonraki karar kapıları

1. **Salt okunur operatör incelemesi:** Ayrı açık onayla, kanonik UID home ve kök yolun mevcut bileşenleri, marker/claim durumu, olası önceki kökler ve Issue #219 kanıtının operation/unit eşlemesi incelenir. Kapsam ve redaksiyon [salt okunur plan](stage1a_live_readonly_probe_plan.md) üzerinden önceden sabitlenir. Eksik kanıt `UNKNOWN / NO_RETRY` kalır. Bu belge komut yürütme yetkisi değildir.
2. **Dosya sistemi kararı:** Ancak ayrı insan onayı ve tarihsel deneme uzlaştırması sonrasında dizin/marker için kapsamlı karar verilebilir. Kullanıcının `chmod` işlemi `mkdir`, marker, claim veya servis yetkisi değildir. Geçmişi temsil eden sahte claim üretilmez; claim silinmez veya yeniden kullanılmaz. Yeni gerçek deneme ayrı kapı gerektirir ve mevcut tüketilmiş izinle açılamaz.

`RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO` ve golden problem SHA `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` korunur. Bu görevde gerçek Ubuntu komutu, ledger/host değişikliği, servis veya solver çalıştırılmadı.
