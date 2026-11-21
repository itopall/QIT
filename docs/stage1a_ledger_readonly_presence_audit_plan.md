# Stage 1A kanonik ledger varlık incelemesi — operatör planı (#256)

**Durum:** `PLAN_ONLY / READ_ONLY_LEDGER_AUDIT_APPROVAL_PENDING / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_RETRY`. Bu belge komut çalıştırma onayı değildir. Kullanıcının `<UID_HOME>/.local/state` için bildirdiği `0755` sonucu `PARENT_MODE_0755_OPERATOR_REPORTED` düzeyindedir; ACL ve güncel host durumu bağımsız doğrulanmadı. Son operatör gözleminde `qit` eksikti; güncel kök, marker ve claim durumu bilinmiyor.

19 Kasım 2026 tarihli [Issue #219 gerçek transient `/bin/sleep 20` denemesi](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111) ve [bağımsız incelemesi](https://github.com/itopall/QIT/issues/219#issuecomment-7023879407) önceki **tek raporlanmış** gerçek denemenin kaynaklarıdır. `stop rc=0` ve lider yokluğu bildirilmiş, aynı leaf üzerinde `cgroup.events populated=0` okunamamıştır. Sonuç `CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED`; gerçek deneme izni **tüketilmiştir**. Bu inceleme geçmişi yeniden yazmaz, claim üretmez ve yeni deneme hakkı açmaz. [PR #255 uzlaştırması](stage1a_ledger_historical_attempt_reconciliation.md) geçerlidir.

## Ayrı onay sonrasında operatörün tek komutu

Operatör yalnız **UID 1000 kanonik passwd HOME** hesabında, kendi gerçek Ubuntu terminalinde, aşağıdaki bloğu **bir kez** çalıştırabilir. Toplam `timeout` 60 saniyedir; hata, kesinti veya timeout sonrası tekrar yoktur. Komut `sudo`, servis, D-Bus, ağ, solver, `find`, dizin listeleme veya dosya içeriği okuma içermez. `stat` ve `namei` yerel metadata okur. Terminaldeki ham HOME, kullanıcı ve host bilgileri özel kalır; yalnız aşağıdaki redakte özet paylaşılır.

```bash
timeout --signal=TERM 60s bash <<'BASH'
set -u
uid=$(id -u) || exit 1
printf 'UID_CHECK=%s\n' "$([ "$uid" = 1000 ] && printf MATCH || printf MISMATCH)"
[ "$uid" = 1000 ] || exit 1
entry=$(getent passwd "$uid") || exit 1
IFS=: read -r account _ passwd_uid _ _ home _ <<< "$entry"
[ "$passwd_uid" = "$uid" ] && [ -n "$home" ] && [ "$home" != / ] && [ "${HOME-}" = "$home" ] || { printf 'HOME_MATCH=FAIL\n'; exit 1; }
case "$home" in /*) ;; *) printf 'HOME_MATCH=FAIL\n'; exit 1 ;; esac
printf 'HOME_MATCH=PASS\n'

check_dir() {
  label=$1; path=$2
  if [ -L "$path" ]; then printf '%s=SYMLINK_RISK\n' "$label"; return 1; fi
  if [ ! -e "$path" ]; then printf '%s=MISSING_OR_INACCESSIBLE\n' "$label"; return 1; fi
  stat -c "${label}: type=%F owner_uid=%u mode=%a" -- "$path" || return 1
  namei -l -- "$path" || return 1
  [ -d "$path" ] || return 1
}
check_file() {
  label=$1; path=$2
  if [ -L "$path" ]; then printf '%s=SYMLINK_RISK\n' "$label"; return 1; fi
  if [ ! -e "$path" ]; then printf '%s=MISSING_OR_INACCESSIBLE\n' "$label"; return 0; fi
  stat -c "${label}: type=%F owner_uid=%u mode=%a size=%s" -- "$path" || return 1
  [ -f "$path" ] || return 1
}
check_dir HOME_DIR "$home" || exit 1
check_dir LOCAL_DIR "$home/.local" || exit 1
check_dir STATE_DIR "$home/.local/state" || exit 1
check_dir QIT_DIR "$home/.local/state/qit" || exit 1
check_dir LEDGER_ROOT "$home/.local/state/qit/stage1a-once" || exit 1
check_file MARKER "$home/.local/state/qit/stage1a-once/.stage1a-ledger-v1" || exit 1
check_file CLAIM "$home/.local/state/qit/stage1a-once/stage1a-once.json" || exit 1
printf 'METADATA_ONLY=COMPLETE\n'
BASH
```

`namei -l` yalnız mevcut bilinen dizinler için çağrılır; her çağrı `/` ile hedef arasındaki bileşenleri gösterir. Operatör çıktıda `/`, HOME, `.local`, `state`, `qit`, `stage1a-once` bileşenlerinin tür, owner ve kipini ayrı değerlendirir. Herhangi bir bileşen symlink ise `SYMLINK_RISK`; owner root veya etkin UID dışında ise ya da grup/diğer yazma biti varsa `INVALID_OWNER_OR_MODE`. Root ayrıca UID 1000 sahibi ve `0700` kadar özel (grup/diğer için hiçbir bit yok) olmalıdır. Marker/claim varsa yalnız düzenli dosya, UID 1000 sahibi, grup/diğer erişimsiz ve en çok 4096 bayt olmalıdır. Bu `stat` çıktısı ACL, marker baytları, JSON geçerliliği veya claim kimliğini doğrulamaz; bunlara ihtiyaç çıkarsa ayrı, dar açık yetki gerekir. `namei` çıktısında eksik/izin reddi ayrıştırılamazsa `UNKNOWN` seçilir.

## Karar ve kanıt kaydı

| Gözlem | Sınıf | Karar |
| --- | --- | --- |
| `qit` yok | `MISSING_QIT` | `NO_RETRY / NO_LIVE_GO` |
| `stage1a-once` yok | `MISSING_ROOT` | `NO_RETRY / NO_LIVE_GO` |
| Marker yok | `MISSING_MARKER` | `NO_RETRY / NO_LIVE_GO` |
| Claim yok | `MISSING_CLAIM` | `NO_RETRY / NO_LIVE_GO`; `UNCLAIMED` veya host kullanılmamış sonucu çıkarılmaz |
| Claim var, içerik okunmadı | `CLAIM_PRESENT_UNINSPECTED` | `NO_RETRY / NO_LIVE_GO`; #219 ile operation/unit eşleşmesi bilinmez |
| Owner/kip/tür şartı bozuk | `INVALID_OWNER_OR_MODE` | `NO_RETRY / NO_LIVE_GO` |
| Herhangi bir symlink | `SYMLINK_RISK` | `NO_RETRY / NO_LIVE_GO` |
| UID/HOME uyuşmazlığı, izin reddi, komut hatası, timeout, yarış veya diğer belirsizlik | `UNKNOWN / UNVERIFIED / STOP` | `NO_RETRY / NO_LIVE_GO` |

Eksik üst dizin yüzünden alt marker/claim **gözlenemedi**; bunları ayrıca `MISSING` diye raporlamayın. Birden çok kusur gözlenirse tüm gözlenen sınıfları kaydedin. `METADATA_ONLY=COMPLETE` bile içerik veya tarihsel claim doğrulaması değildir. Operatör raporu `OPERATOR_REPORTED` etiketiyle; onay zamanı, tek çalışma zamanı, çıkış kodu (`124` timeout dahil), yalnız sınıflar ve redakte edilmiş owner/mode/tür/size özetiyle saklanır. Gerçek HOME, username, hostname, unit adı, özel yol ve ham `namei` çıktısı GitHub'a veya PR'a konmaz. Önceki denemeyle ileri eşleme yalnız Issue #219 kanıtlarıyla yapılır; farklı ledger kökleri veya tüm host geçmişi için keşif taraması yapılmaz.

## Ayrı salt okunur onay metni

> UID 1000 hesabımın passwd HOME'u için yukarıdaki **tam komut bloğunu** kendi gerçek Ubuntu terminalimde en fazla **bir kez**, `timeout 60s` sınırıyla çalıştırmaya ayrıca onay veriyorum. Kapsam yalnız kanonik `<UID_HOME>/.local/state/qit/stage1a-once` ve bilinen ata bileşenlerinin `id -u`, passwd HOME eşleşmesi, `stat`, `namei` metadata incelemesidir; marker ve claim içerikleri okunmaz. `sudo`, tekrar, `find` taraması, D-Bus/ağ, servis/solver, `mkdir`, `chmod`, marker/claim yazımı, silme veya bootstrap yoktur. İlk hata, izin reddi veya timeout `UNVERIFIED / STOP / NO_RETRY` üretir. Paylaşılan sonuç `OPERATOR_REPORTED` ve redakte edilmiş olur; gerçek HOME, username, hostname, unit ve özel yol yayımlanmaz. Bu onay gerçek servis denemesini veya `NO_LIVE_GO` kararını değiştirmez.

Önceki `chmod` bildirimi bu onayın yerine geçmez. Bu Issue kapsamında gerçek Ubuntu komutu yürütülmedi; host dosyası, izin, marker, claim, servis ve solver değiştirilmedi.
