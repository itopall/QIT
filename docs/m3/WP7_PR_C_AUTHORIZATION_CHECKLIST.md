# WP7 PR-C karar ve yetkilendirme kontrol listesi

**Durum:** Tüm kararlar `PENDING`; tüm sentetik OS/uygulama testleri `NOT_RUN`. Issue #106 veya bu belge PR'ının merge edilmesi aşağıdaki onayların **hiçbiri değildir**; `DESIGN_READY` de değildir. [Mimari paket](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md) ve [test hazırlığı](WP7_PR_C_SYNTHETIC_TEST_READINESS.md) yalnız inceleme girdisidir.

## Ayrı insan kapıları

| Kapı | Operatörün ileride ayrı onaylayacağı işlem | Önkoşul / bağımsız inceleme | Durum |
| --- | --- | --- | --- |
| A1 | Mimari seçim: servis sahipliği, UID/GID, mount, IPC, FD, DB/WAL/SHM/yedek, cgroup, crash/iptal/restart politikası | C-01–08 kararları ve alternatifleri; ChatGPT mimari/kapsam incelemesi; bağımsız güvenlik denetçisinin tehdit ve yetki matrisi incelemesi | ☐ `PENDING` |
| A2 | Atılabilir sentetik test altyapısı hazırlığı | A1 kararı, izolasyon/fixture/cleanup planı, sahte anahtar ve DB sınırı, host kapsamı | ☐ `PENDING` |
| A3 | Sentetik NS-01–25 ve OB-01–10 koşusu | A2, tekil fixture/başlangıç-son snapshot yöntemi, bağımsız gözlemci; her alt-vaka için ayrı yetki | ☐ `PENDING`; testler `NOT_RUN` |
| A4 | PR-C uygulama işi | A1 ve ayrıca açık uygulama kapsamı; A3 sonuçları ile bağımsız güvenlik incelemesinin gerektirdiği düzeltmeler | ☐ `PENDING` |
| A5 | Production recovery ve persistent migration | Ayrı üretim mimarisi, yedek/restore, şema geçişi, GAP-C5.2-01, NORM-06 ve GAP-01/B1 kapanış kanıtı, NORM-07/12 değerlendirmesi | ☐ `PENDING`; recovery `BLOCKED`, migration `NOT_AUTHORIZED` |

Onaylar birbirinin yerine geçmez. DEC-0023'ün mimari kabulü, DEC-0024'ün sentetik kapsam kapanışı ve DEC-0026'nın saf doğrulayıcı sınırlı kabulü A1–A5'i açmaz. DEC-0025 yerel girdisi `UNVERIFIED_LOCAL_INPUT`; yetkili karar sahibi daha sonra karşılaştırmalıdır.

## Açık tehditler ve minimum kanıt paketi

Bağımsız denetçi aynı UID/ortak yazma grubu, parent dir ve yedek değiştirme, WAL/SHM yan etkisi, IPC taklidi/replay, miras FD, sentetik key exfiltration, cgroup delegation, pidfd/path reuse, pre-admission fork/crash, reboot, yetki yükseltme ve TOCTOU/fallback risklerini ayrı değerlendirmelidir. Root/kernel ele geçirilmesi bu aday tasarımın koruma iddiası dışındadır; bu varsayım açık yazılmalıdır.

Minimum paket: seçilmiş mimari ve onay kaydı; kaynak commit/fixture kimliği; aktör UID/GID/grup/capability/`NoNewPrivs` ve mount/ACL/FD/IPC envanteri; sentetik DB/WAL/SHM/parent/yedek ve ledger başlangıç/son farkı; pidfd/starttime ve cgroup FD/boot/mount/inode/nonce/üyelik gözlemleri; her NS/OB alt-vakasının beklenen ve gerçek state/yan etki sonucu; crash/restart/iptal kayıtları; bağımsız güvenlik görüşü ve operatörün ayrı kapı kararı. Gizli değerler redakte edilir; sahte anahtarın özel baytları bile rapora konmaz. Bir gözlem eksikse ilgili satır `BLOCKED`, koşulmadıysa `NOT_RUN` kalır.

**Durum kilidi:** M3 `BLOCKED`; `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` `OPEN`; G-M3-4B-EXEC `NOT_RUN`; production recovery `BLOCKED`; live L3/C6 ve persistent migration `NOT_AUTHORIZED`. Bu liste, üç belgenin yayınlanmasıyla değişmez.
