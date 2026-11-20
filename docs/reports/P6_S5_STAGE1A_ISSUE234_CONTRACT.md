# Issue #234 — Aşama 1A küresel tekillik ve kanıt sözleşmesi

Durum: **MOCK_ONLY / LIVE_INTEGRATION_NOT_EXECUTED / REAL_OS_UNVERIFIED / STAGE1A_NOT_PASSED / HARD_KILL_CLEANUP_UNVERIFIED / NO_STAGE_1B / NO_SOLVER / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO / NEW_HUMAN_APPROVAL_REQUIRED**.

`qit_solver/p6_s5_stage1a_contract.py` canlı giriş noktası sağlamaz. PR #233'ün `Stage1ASafeHarness` modülü ve `mock_only` kapısı değişmemiştir. Gelecekteki gerçek host entegrasyonu ayrı onay ve bağımsız inceleme gerektirir.

## Tekil işlem

Kullanıcı kapsamlı ledger kökü operatör tarafından önceden hazırlanmış, sahibinin UID'siyle eşleşen ve yalnız sahibine açık (`0700`) dizindir. Kod yolu kökü otomatik oluşturmaz. `bootstrap_for_mock_test` yalnız izole `tmp_path` testleri içindir. İşaretçi eksik veya bozuksa durur. Tek `stage1a-once.json` dosyası `O_EXCL|O_NOFOLLOW` ile yaratılır; `operation_id + unit_name + uid` ve `CLAIMED_NO_RETRY` durumunu taşır. Dosya ve dizin `fsync` edilir. Başka kanıt dizini, farklı operasyon kimliği, çakışma veya yeniden başlatma bu claim'i aşamaz. Claim hiçbir zaman silinmez veya serbest bırakılmaz. Çökme sonrası kısmi kayıt, eksik dosya, bozuk şema, yanlış izin/sahiplik ve I/O hatası insan incelemesine kadar STOP'tur. Gelecekteki entegrasyon ledger claim'ini herhangi bir host mutasyonundan önce zorunlu kılmalıdır.

## Host sırası ve kanıt

Önce `systemd --user`, cgroup v2, `memory` ve `pids`, boş çakışma envanteri, user bus ve tek unit doğrulanır. Başlatma ancak bu preflight ile tasarlanabilir. Başlatma sonrası unit/UID/InvocationID/cgroup ve lider PID, starttime, PGID, SID kilitlenir; sabit `/bin/sleep 20`, `Type=exec`, `MemoryMax=64M`, `MemorySwapMax=0`, `TasksMax=4`, `LimitAS=512M`, `RuntimeMaxSec=30s`, `TimeoutStopSec=5s`, `KillMode=control-group` profili okunarak doğrulanır. İlk `populated 1` ve D-Bus Subscribe, AddMatch, READY tamamlanmadan StopUnit yasaktır. Stop öncesi kilitli kimlik tekrar doğrulanmalıdır. Tek 6.0 saniye içinde `populated 0`, eşleşen `JobRemoved(done)`, `inactive/dead/success`, iki InvocationID eşitliği ve lider yokluğu birlikte gerekir. GC/ENOENT/EOF/timeout ve herhangi bir yazma/kapatma hatası STOP / NO_SLOT_RELEASE üretir.

`EvidenceManifest` tüm zorunlu artefaktları aynı operasyon ve InvocationID'ye bağlar, SHA-256 bütünlüğü ve yazma/kapatma tamamlanmasını denetler. Bu sürüm yalnız `MOCK_ONLY` kabul eder; sentetik veriden gerçek `STAGE1A_PASS` çıkmaz. Gelecekteki canlı yolun kanıt sınıfı ve güven kökü ayrı PR'da tanımlanmalıdır. `--collect`, `reset-failed`, SIGKILL, cgroup yazımı, tekrar, solver ve 108 koşu kapsam dışıdır.

## İnceleme #7034063353 sonrası sınırlar

**GLOBAL_ONE_TEST_PER_UID_FOREVER:** Aynı kanonik ledger kökü içinde UID başına tek kalıcı deneme vardır. Aynı işlem tekrarı, farklı `operation_id` ile aynı unit ve farklı unit için işlem engellenir. Bu bilinçli tek test kapısıdır; farklı unit'lerde bağımsız deneme desteklenmez. Gerçek host ledger kökünün oluşturulması kapsam dışıdır.

`validate_before_stop` yalnız verilen snapshot'ları saf biçimde karşılaştırır: kanonik `cgroup2fs`, UID ile tam kullanıcı cgroup yolu ve kilitli lider PID/PGID/SID/starttime ile ayrı `pre_stop_ownership` snapshot'ı eşleşmelidir. Bu modül `/proc` okumaz ve canlı stop öncesi tekrar okumayı gerçekleştirmez; gelecekteki host entegrasyonu bu snapshot'ı taze okumalardan üretmelidir.

Kanıt doğrulayıcı claim, manifest ve beklenen `OperationIdentity` eşitliğini ve `ownership_lock.env` içindeki işlem, unit, UID, InvocationID, cgroup ve lider kimliğini denetler. Hash ve bu bağ yalnız verilen mock baytların tutarlılığını kanıtlar; gerçek host kaynağını doğrulamaz. `MOCK_ONLY` gerçek `STAGE1A_PASS` değildir.

## S2Q-05/06 mock entegrasyon ve ledger kökü sınırı

PR #233 `Stage1ASafeHarness` mock backend'i ile `Stage1AEvidenceWriter` tarafından `tmp_path` altında gerçekten yazılan tüm sentetik dosyalar, #235 `EvidenceManifest` doğrulayıcısına SHA-256 özetleriyle verilir. Pozitif geçiş ile işlem, unit, UID ve InvocationID değişimi; eksik artefakt, bozuk hash, boş/çift alan ve başarısız kapatma negatifleri test edilir. Bunlar yalnız mock entegrasyon kanıtıdır.

`GlobalOperationLedger` artık `canonical_root` bağımsız yapılandırma kimliğini zorunlu alır; seçilen kök bununla eşleşmezse engeller. `GLOBAL_ONE_TEST_PER_UID_FOREVER` yalnız **aynı UID ve değişmez, güvenilir kanonik ledger kökü içinde** sağlanır. Aynı UID için farklı bir `canonical_root` yapılandırılırsa iki bağımsız claim mümkündür; mock test bu riski açıkça gösterir. Gelecekteki canlı entegrasyon, UID başına tek kanonik kökü operatör denetiminde sabitlemeden bu tekillik garantisini veya host mutasyon iznini ileri süremez. Bu PR gerçek host kökü oluşturmaz veya işletmez.
