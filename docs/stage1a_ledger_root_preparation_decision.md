# Stage 1A ledger kökü hazırlama kararı (#258)

**Karar önerisi: A — `NO_MUTATION`.** Durum: `PLAN_ONLY / QIT_DIR_MISSING_OR_INACCESSIBLE_OPERATOR_REPORTED / ROOT_MARKER_CLAIM_NOT_OBSERVED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_RETRY / NO_LIVE_GO`.

## Kanıt sınırı

Kullanıcı, [#256 planındaki](stage1a_ledger_readonly_presence_audit_plan.md) tek kullanımlık kontrolün kendi Ubuntu terminalindeki çıktısını bildirdi: `UID_CHECK=MATCH`, `HOME_MATCH=PASS`, `HOME_DIR` UID 1000/`0750`, `LOCAL_DIR` UID 1000/`0755`, `STATE_DIR` UID 1000/`0755`, ardından `QIT_DIR=MISSING_OR_INACCESSIBLE`. Bu `OPERATOR_REPORTED` kayıttır; `PARENT_0755_OBSERVED` yalnız operatörün o andaki metadata gözlemidir. `MISSING_OR_INACCESSIBLE` yokluk ile erişim reddini ayırmaz. Betik ilk hatada durduğu için `stage1a-once` kökü, `.stage1a-ledger-v1` marker'ı ve `stage1a-once.json` claim'i `NOT_OBSERVED` kalır. Tek kullanımlık salt okunur kontrol yetkisi tüketildi; otomatik tekrar yoktur. Bu rapor ACL, yarışsız yol kimliği veya güncel durum için bağımsız kanıt değildir.

[Issue #219 gerçek host raporundaki](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111) 19 Kasım 2026 tarihli `/bin/sleep 20` transient servis denemesi ve [bağımsız incelemesi](https://github.com/itopall/QIT/issues/219#issuecomment-7023879407) esas alınır. Aynı leaf için `cgroup.events populated=0` doğrulanmadığından `CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED`. Bu **raporlanmış gerçek deneme tüketilmiştir**; toplam host deneme geçmişi ve ledger operation/unit eşlemesi bilinmez. [#254 / PR #255 uzlaştırması](stage1a_ledger_historical_attempt_reconciliation.md) korunur.

## Seçenekler ve karar

| Seçenek | Somut fayda | Ön koşul ve risk | Stage 1A sonucu |
| --- | --- | --- | --- |
| **A — `NO_MUTATION`**: #219 kanıt bağlantısı ve tüketilmiş deneme belgesel kayıtta kalır | Mevcut soruyu ek host etkisi olmadan kapatır; gerçek deneme hakkı hakkında yanlış sinyal üretmez | Diskte doğrulanmış global claim oluşmaz; bu sınır açıkça `GLOBAL_HOST_CLAIM_NOT_ENFORCED` kalır | `BLOCKED / NO_RETRY / NO_LIVE_GO` |
| **B — yalnız ayrı onayla dizin hazırlığı**: kanonik HOME altında `qit` ve özel `stage1a-once` dizinleri | İleride güvenli metadata/kanıt arşivleme için ayrılmış yer sağlayabilir | `MISSING_OR_INACCESSIBLE` ayrımı, mevcut nesne/ACL/symlink/owner ve yol kimliği önce hedefe sınırlı doğrulanmalı; yaratma kısmi kalabilir, isim yarışı/TOCTOU ve başka uygulamayla çakışma doğurabilir; onay ve rollback planı gerekir | Dizinler hazırlansa da `BLOCKED / NO_RETRY / NO_LIVE_GO` |

**Gerekçe:** Şimdiki amaç geçmiş gerçek denemenin güvenilir kaydını ve güvenlik kapısını korumaktır. Dizin oluşturmak geçmiş claim'i kanıtlamaz, cleanup belirsizliğini çözmez veya yeni gerçek test izni vermez. Bu yüzden A uygulanabilir ve yeterli karardır. B ancak somut bir **metadata/kanıt arşivleme ihtiyacı** doğar ve insan operatör ayrı hedefe özgü dosya sistemi yetkisi verirse değerlendirilebilir; otomatik sonraki adım değildir.

## B için gelecekteki karar kapısı — yürütme talimatı değil

Önce aynı UID'nin kanonik passwd HOME'u ve yalnız hedeflenen bileşenlerin kimliği doğrulanmalı; `QIT_DIR=MISSING_OR_INACCESSIBLE` ayrımı gerekirse **ayrı onaylı, tek hedefe sınırlı salt okunur metadata kontrolüyle** yapılmalıdır. Mevcut kanıt A kararı için yeterlidir; #256'nın 60 saniyelik paketi tekrarlanmaz. İzin reddi, bilinmeyen nesne, symlink, beklenmeyen owner/mode veya ACL varsa `STOP`; var olan dizin üstüne yazma yoktur.

İnsan onayı B'yi seçerse onay, kesin host/UID/kanonik yolu, yalnız iki hedef dizini, başlangıç metadata kaydını, `umask 077` ve son kök için UID sahipliğinde `0700` kuralını, mevcut nesneye çarpmada fail-closed atomik yaratma stratejisini, işlem sonrası aynı inode/yol kimliği ile owner/mode/ACL doğrulamasını, kısmi başarıda **yalnız yeni ve boş olduğu kanıtlanan** dizinler için geri alma kararını ve kanıt redaksiyonunu önceden belirtmelidir. Üst dizin ve mevcut dosyalar değiştirilmez; kaybolan/çelişkili kimlikte otomatik rollback yapılmaz, insan incelemesine durulur. Bu belge kendiliğinden çalıştırılacak komut bloğu veya filesystem yetkisi vermez.

[`GlobalOperationLedger`](../qit_solver/p6_s5_stage1a_contract.py) kanonik mevcut özel kök, `O_NOFOLLOW`, owner/mode ve geçerli marker/claim sözleşmesi kurar; `bootstrap_for_mock_test` ile `claim_once_for_mock_test` **yalnız yalıtılmış mock** içindir ve gerçek hostta yasaktır. Dizin hazırlığı marker veya claim hazırlığı değildir. #219 denemesinin gerçek atomik host claim kaydı yoksa, yalnız operatör beyanından geriye dönük sahte claim yazılamaz. Marker/claim için ayrıca tarihsel eşleme ve ayrı insan kararı gerekir; farklı kök seçmek veya yeni kök yaratmak deneme hakkını sıfırlamaz. `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO` korunur.

Bu Issue'da gerçek Ubuntu komutu, dizin/izin değişikliği, marker/claim, systemd/D-Bus/cgroup, servis veya solver çalıştırılmadı.
