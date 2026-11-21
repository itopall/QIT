# Stage 1A ledger izin etki analizi ve insan onay paketi (#252)

**Durum:** `PLAN_ONLY / READONLY_AUDIT_APPROVAL_PENDING / LEDGER_PATH_BLOCKED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED`. Bu belge bir host ölçümü veya izin değişikliği kaydı değildir. Kaynak: [operatör bulguları](stage1a_operator_readonly_findings.md), Issue #250 ve merge edilmiş PR #251. Kullanıcının bildirdiği UID `1000`, kullanıcıya ait `<UID_HOME>/.local/state` kipinin `0775` olduğu ve `qit` alt dizininin bulunmadığı bilgisi `OPERATOR_REPORTED_OBSERVED` sınıfındadır; bağımsız doğrulanmadı.

## Etki ve karar sınırı

`GlobalOperationLedger._open_dir` (`qit_solver/p6_s5_stage1a_contract.py`) yol bileşenlerini `O_DIRECTORY | O_NOFOLLOW` ile açar, owner için root veya etkin UID ister ve root sahipli sticky ortak ata istisnası dışında `st_mode & 0o022` değerini reddeder. Son ledger dizini ayrıca etkin UID'ye ait ve `st_mode & 0o077 == 0` olmalıdır. Bildirilen `0775` grup yazma biti ile eksik `qit` bileşeni ayrı fail-closed engellerdir. Üst dizin izinlerinin uygun çıkması ledger root, marker veya claim'i oluşturmaz; geçmiş tek deneme hakkının kullanılmadığını kanıtlamaz.

| Olası sonraki değişiklik; bu belgede uygulanmaz | Erişim etkisi ve risk | Geri alma önkoşulu |
| --- | --- | --- |
| `.local/state` için `0775 → 0755` | Grup yazma/oluşturma hakkı kalkar; grup okuma ve geçiş hakkı kalır. Bu parent'ı kullanan başka uygulamalar yazma hatası alabilir. Diğer kullanıcıların mevcut okuma/geçiş hakkı kalır. | Önceki owner, kip, access/default ACL, bağımlı uygulama ve bakım penceresi kayıtları; geri dönüş yetkisi için ayrı karar. Ara işlemler geri alınmaz. |
| `.local/state` için `0775 → 0700` | Grubun yazma yanında okuma/geçişi, diğer kullanıcıların okuma/geçişi de kalkar. Mevcut alt yollara erişim ve başka uygulamalar etkilenebilir. | Aynı ön kayıtlar ve bağımlılıkların yeniden doğrulanması; erişim kesintisi ve ara yazımlar otomatik düzelmez. |

POSIX access ACL maskesi `chmod` ile yeniden hesaplanabilir; named user/group erişimi beklenenden farklılaşabilir. Default ACL yeni alt nesnelere miras kalır ve salt kip bitlerinden anlaşılamaz. Bu nedenle ACL veya bağımlılık envanteri eksikse, başka uygulama kullanımı belirsizse, hedef/owner uyuşmazsa ya da çıktı hata verirse karar `NO_MUTATION` olur. Hiçbir seçenek otomatik seçilmez. `qit/stage1a-once`, marker ve claim hazırlığı bu analizden ayrı, daha sonraki açık insan yetkisi gerektirir; aynı onayla yapılmaz.

## Ayrı onaydan sonra operatörün yürütebileceği salt okunur paket

**Bu blok yalnız teklif metnidir; Codex çalıştırmadı.** Hedef: operatörün belirlediği Ubuntu hostundaki UID `1000` hesabının passwd kaydında tanımlı kanonik home'u. Operatör hedef hostu ve hesabı yerel olarak teyit eder; GitHub'a kullanıcı adı, hostname, gerçek HOME, özel dosya adı, stdout/stderr ham dökümü koymaz. Tek deneme; toplam en çok 60 saniye; hata veya süre aşımında tekrar yok. Terminalden yalnız ilgili UID'nin oturumunda, ağ/DBus/systemd/servis/solver erişimi olmadan yürütülmesi için tasarlanmıştır. `sudo` kullanılmaz.

```bash
# YALNIZ AYRI AÇIK İNSAN ONAYINDAN SONRA; UID=1000 oturumunda, tek deneme.
# stdout ve stderr yalnız operatörün yerel incelemesi içindir.
timeout 60s bash -c '
  set -uo pipefail
  test "$(id -u)" = 1000 || exit 20
  entry=$(getent passwd 1000) || exit 21
  test "$(printf "%s" "$entry" | cut -d: -f3)" = 1000 || exit 22
  uid_home=$(printf "%s" "$entry" | cut -d: -f6)
  test -n "$uid_home" && test "${uid_home#/}" != "$uid_home" || exit 23
  test "$HOME" = "$uid_home" || exit 24
  target="$uid_home/.local/state"
  printf "UID=%s; HOME eşleşti; hedef=<UID_HOME>/.local/state\n" "$(id -u)"
  printf "grup GID listesi: "; id -G || exit 25
  stat -c "tip=%F owner_uid=%u group_gid=%g mode=%a mount=%m" -- "$uid_home" "$uid_home/.local" "$target" || exit 26
  namei -l -- "$target" || exit 27
  if command -v getfacl >/dev/null 2>&1; then
    getfacl -cp -- "$target" || exit 28
    getfacl -cp -- "$uid_home/.local" || exit 29
  else
    printf "ACL=UNVERIFIED (getfacl yok; kurulum yok)\n"
    exit 30
  fi
  # İsim/içerik basmadan yalnız birinci seviye metadata dağılımı.
  find "$target" -mindepth 1 -maxdepth 1 -printf "%U %G %m %y\n" | sort | uniq -c || exit 31
'
```

`namei` veya `find` yoksa, eksik path, symlink, mount sınırı, izin hatası, beklenmeyen owner/mode, grup üyeliği belirsizliği ya da `timeout` çıkışı varsa **durdur ve `UNVERIFIED / NO_MUTATION`**. `getfacl` yoksa kurulum yapılmaz; ACL etkisi `UNVERIFIED` kalır. `find` özeti yalnız birinci seviye nesne tip/owner GID/kip sayısıdır; uygulama bağımlılığını veya açık dosya kullanımını kanıtlamaz. `stat` içindeki mount değeri, `namei` içindeki gerçek yol ve `getfacl` çıktı başlıkları hassas olabilir: ham stdout **ve stderr** yerel kalır; yalnız redakte edilmiş sınıflandırma raporlanır. Özel adlar, içerikler, kullanıcı adı, hostname, gerçek HOME, mount yolu, ACL named-principal adları ve hata iletilerindeki yollar GitHub'a aktarılmaz. Redaction sonrası bile yeniden tanımlama riski varsa yalnız `UNVERIFIED` yazılır.

## İnsan onay metni ve sonuç formu

> **READ_ONLY_AUDIT onayı (ayrı, henüz verilmedi):** Hedef, operatörün yerelde doğrulayacağı Ubuntu hostu ve UID `1000` hesabının passwd kaydındaki kanonik `<UID_HOME>` ile sınırlıdır. Yukarıdaki `timeout 60s bash -c` bloğundaki tam komutları, tek sefer ve tekrar olmadan, en çok 60 saniye için yetkilendiriyorum. Kapsam yalnız kimlik/home eşleşmesi, sayısal grup üyeliği, `.local/state` ile doğrudan atasının stat/namei/ACL bilgisi ve `.local/state` birinci seviye isim içermeyen metadata dağılımıdır. Ağ, DBus, systemd, servis, cgroup, solver, dosya içeriği ve daha derin tarama yoktur. Dizin/dosya oluşturma, sahiplik/kip/ACL değişikliği, marker/claim yaratma, rollback ve tekrar deneme bu onayda yoktur. stdout/stderr yerel incelenir; yalnız redakte edilmiş sınıflandırma paylaşılır. Hata, eksik araç, uyumsuz kimlik veya 60 saniye sınırında durulur ve `UNVERIFIED / NO_MUTATION` kaydedilir.

Operatör bu metni hedef host ve UID'yi **özel kanalda** doğruladıktan sonra ayrıca açıkça kabul etmelidir. Bu belge veya Draft PR tek başına yürütme onayı değildir. Bulgular: `UID_HOME_MATCH={YES|NO|UNVERIFIED}`, `PARENT_OWNER_MODE={VERIFIED|MISMATCH|UNVERIFIED}`, `SYMLINK_MOUNT={CLEAR|RISK|UNVERIFIED}`, `ACL={REVIEWED|RISK|UNVERIFIED}`, `DEPENDENCY={REVIEWED|RISK|UNVERIFIED}`, `STDERR={NONE|REDACTED_ERROR|UNVERIFIED}`, `DECISION=NO_MUTATION` biçiminde, ham veri olmadan özetlenir. Daha sonra izin değişikliği, ledger hazırlığı ve transient servis için birbirinden ayrı açık insan kararları gerekir.
