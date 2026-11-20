# Aşama 1A gerçek Ubuntu adaptörü: inceleme sınırı (#236)

`qit_solver.p6_s5_stage1a_real_host_ops` ayrı ve varsayılan kapalıdır. Üretim
HTTP yürütücüsüne, `Stage1ASafeHarness` mock akışına veya CLI'ye bağlanmaz.
`SubprocessCommandRunner` gerçek subprocess API'sini sunar; otomatik kurulmaz.
Bu PR'da hiçbir gerçek host komutu, D-Bus bağlantısı, cgroup FD, OS sinyali,
solver veya servis başlatma çalıştırılmadı. `launch` gerçek ledger claim'i
olmadığı için `NO_MUTATION` ile kapanır. `enabled=True` yeterli değildir;
operasyon/UID/birim/süreye bağlı açık insan onayı gerekir.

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
