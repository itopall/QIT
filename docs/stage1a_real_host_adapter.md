# Aşama 1A gerçek Ubuntu adaptörü: inceleme sınırı (#236, #238)

## #238 mock koordinatör dilimi

`Stage1ARealHostOps.fixed_ledger()` UID için sabit kökü
`GlobalOperationLedger(canonical_root=...)` ile açar; kök kanıt dizininden
alınmaz. Gerçek kullanıcı evinde dizin veya claim yaratmaz. İzole
`tmp_path` içinde bootstrap edilmiş ledger ile çalışan ayrı
`Stage1ACoordinator` varsayılan kapalıdır ve yalnız `mock_only=True` fake
backend kabul eder. Sıra: preflight, tek kalıcı claim, tek mock launch,
immutable limit/kimlik ve `populated 1`/READY kapısı, kilitli stop, 6 saniye
içinde iki kanallı kapanış, zorunlu kanıt dosyalarının SHA-256 ve
operasyon/UID/InvocationID doğrulaması. Dosyalar `Stage1AEvidenceWriter`
ile izole test dizinine yazılıp kapatılır; ledger `inspect()` kaydı aynı
operasyona bağlanmadan olumlu sonuç üretilemez. Eski genel contract-only
backend olumlu durumda `MOCK_CONTRACT_VERIFIED /
CONTRACT_ONLY_NOT_INTEGRATED / NO_SLOT_RELEASE` taşır. PR #241 ile eklenen
`HarnessMockBridge` ise `Stage1ASafeHarness` ile fake D-Bus/cgroup gözlem
yolunu koordinatöre bağlar; entegre fake yolun başarısı
`MOCK_DUAL_CHANNEL_VERIFIED / MOCK_ONLY / NO_SLOT_RELEASE` durumudur.
Her iki sonuç da gerçek cleanup veya üretim slot serbest bırakma iddiası
değildir. Claim sonrası
veya kapanışta belirsizlik
`UNKNOWN / UNIT_MAY_EXIST / NO_SLOT_RELEASE` verir; kör cleanup yoktur.
Eski genel backend'in gözlemciyle uçtan uca bağlantısı halen
`CONTRACT_ONLY_NOT_INTEGRATED` durumundadır. `HarnessMockBridge` ise mevcut
fake transport, Linux adapter ve `DualChannelCleanupObserver` gözlem yoluyla
entegredir; `CompletionSnapshot` yalnız fake kaynaklardan üretilir. Bu nedenle
`MOCK_DUAL_CHANNEL_VERIFIED` gerçek OS veya canlı çift kanal kanıtı değildir.
Global kilit de yalnız mock `tmp_path` ledger içinde
doğrulandı: `GLOBAL_HOST_CLAIM_NOT_EXECUTED/NOT_ENFORCED`. Farklı kanıt
dizinleri, yeniden denemeler ve eşzamanlı iki koordinatör aynı mock ledger
claim'ini aşamaz; farklı
kanonik ledger kökleri arasında host çapında kilit garanti edilmez.
Gerçek transport, cgroup FD, servis, OS sinyali ve solver bağlantısı yoktur.
Test sonuçları yalnız `MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED` kapsamındadır.
`LIVE_STAGE1A_NOT_AUTHORIZED / STAGE1A_NOT_PASSED /
HARD_KILL_CLEANUP_UNVERIFIED / 512_MIB_UNCHANGED / 1152_BLOCKED /
108_RUN_NO_GO / NEW_HUMAN_APPROVAL_REQUIRED` geçerlidir.

`qit_solver.p6_s5_stage1a_real_host_ops` ayrı ve varsayılan kapalıdır. Üretim
HTTP yürütücüsüne, `Stage1ASafeHarness` mock akışına veya CLI'ye bağlanmaz.
`CONTRACT_ONLY_NOT_MEASURED`: olumlu `HostPreflightSnapshot` yalnız fake
provider'ın iddialarını değerlendirir. Gerçek ledger `inspect`, exact kaynak
dosyaları, kullanıcı alt ağacındaki controller delegation ve bus identity
ölçülmez. Korunmuş `readonly_preflight` da yalnız fake runner kabul eder.
Bu nedenle olumlu sonuç da `PREFLIGHT_PARTIAL_READONLY / NOT_READY_FOR_LIVE`
ve `REAL_OS_UNVERIFIED` olarak kalır.
Bu sürüm gerçek subprocess runner içermez; yalnız `mock_only=True` enjekte
runner'ı kabul eder. Gerçek komut API'si ayrı inceleme ve insan onayı gerektirir.
Bu PR'da hiçbir gerçek host komutu, D-Bus bağlantısı, cgroup FD, OS sinyali,
solver veya servis başlatma çalıştırılmadı. `launch` gerçek ledger claim'i
olmadığı için `NO_MUTATION` ile kapanır. `enabled=True` yeterli değildir;
operasyon/UID/birim/süreye bağlı açık insan onayı gerekir. Monotonic saat ve
token bitişi sonlu, negatif olmayan sayı olmalı; token kalan süresi en fazla
60 saniyedir. `planned_argv` da aynı exact operasyon/UID/birim onayını arar.

## Canlı koşudan önce gereken ayrı inceleme

- UID için kök, `pwd.getpwuid(uid).pw_dir` üzerinden sabit
  `.local/state/qit/stage1a-once` yoludur; kanıt dizini parametresi bunu
  değiştiremez. Her yol bileşeni güvenli FD yürüyüşüyle, sahiplik/mod ve
  symlink korumasıyla doğrulanmalı; eksik, uyuşmayan veya bozuk kayıt `ABORT`
  olmalıdır. Gerçek başlangıç ve atomik tek seferlik claim bu PR'da yoktur.
- Salt okunur preflight sonrasında tek transient `/bin/sleep 20` birimi
  onaylı profil ile başlatılmalı. Başlatma hatası veya sonrasındaki herhangi
  belirsizlik `OPERATOR_ALERT / NO_SLOT_RELEASE` üretmeli; servis kalmış
  olabilir, `ZERO_TOUCH` denmemeli ve kör cleanup yapılmamalıdır.
- Mevcut `readonly_preflight` yalnız root cgroup controller listesini ve birkaç
  systemd okumasını fake runner ile örnekler. UID alt cgroup delegation, user
  bus socket, ledger sağlık/claim ve tam çakışma envanterini doğrulamaz. Bu
  yüzden başarılı örnek bile `PREFLIGHT_PARTIAL_READONLY / NOT_READY_FOR_LIVE`
  döner; eksik delegasyon, socket veya ledger canlı hazırlık sayılmaz.
- Başlatma ardından `InvocationID`, `ControlGroup`, `ExecMainPID`, `/proc`
  PID/PGID/SID/starttime ve tüm kaynak sınırları birlikte kilitlenmelidir.
  Stop öncesi açık cgroup FD üzerinde `populated 1`, D-Bus
  `Subscribe/AddMatch/READY` gerekir. Stop yalnız kilitli hedefe gönderilir.
  Ortak 6 saniye monotonic bütçede `populated 0`, `JobRemoved(done)`,
  `inactive/dead/success`, iki `InvocationID` ve lider yokluğu birlikte
  görülmeden slot serbest bırakılmaz. GC/ENOENT/EOF/timeout `UNKNOWN` kalır.
- Sonraki aşama ayrı kod incelemesi ve ayrı insan onaylı tek gerçek host
  koşusudur. Bu PR `MOCK_ONLY / LIVE_ADAPTER_NOT_EXECUTED /
  STAGE1A_NOT_PASSED / REAL_OS_UNVERIFIED / HARD_KILL_CLEANUP_UNVERIFIED /
  ENFORCEMENT_NOT_PROVEN / 512_MIB_UNCHANGED / 1152_BLOCKED /
  108_RUN_NO_GO / NEW_HUMAN_APPROVAL_REQUIRED` durumundadır.
