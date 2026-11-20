# Aşama 1A gerçek Ubuntu adaptörü: inceleme sınırı (#236, #238)

## #238 mock koordinatör dilimi

`Stage1ARealHostOps.fixed_ledger()` UID için sabit kökü
`GlobalOperationLedger(canonical_root=...)` ile açar; kök kanıt dizininden
alınmaz. Gerçek kullanıcı evinde dizin veya claim yaratmaz. İzole
`tmp_path` içinde bootstrap edilmiş ledger ile çalışan ayrı
`Stage1ACoordinator` varsayılan kapalıdır ve yalnız `mock_only=True` fake
backend kabul eder. Sıra: preflight, tek kalıcı claim, tek mock launch,
immutable limit/kimlik ve `populated 1`/READY kapısı, kilitli stop, 6 saniye
içinde iki kanallı kapanış. Claim sonrası veya kapanışta belirsizlik
`UNKNOWN / UNIT_MAY_EXIST / NO_SLOT_RELEASE` verir; kör cleanup yoktur.
Gerçek transport, cgroup FD, servis, OS sinyali ve solver bağlantısı yoktur.
Test sonuçları yalnız `MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED` kapsamındadır.
`LIVE_STAGE1A_NOT_AUTHORIZED / STAGE1A_NOT_PASSED /
HARD_KILL_CLEANUP_UNVERIFIED / 512_MIB_UNCHANGED / 1152_BLOCKED /
108_RUN_NO_GO / NEW_HUMAN_APPROVAL_REQUIRED` geçerlidir.

`qit_solver.p6_s5_stage1a_real_host_ops` ayrı ve varsayılan kapalıdır. Üretim
HTTP yürütücüsüne, `Stage1ASafeHarness` mock akışına veya CLI'ye bağlanmaz.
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
