# Aşama 1A mock koordinatör köprüsü (#240)

`HarnessMockBridge`, `Stage1ACoordinator` içindeki UID başına tek ledger claim sonrasında
`Stage1ASafeHarness.run_once()` çağırır. Yaşam döngüsünün tek sahibi harness'tır:
tek fake unit oluşturur, mevcut `DualChannelCleanupObserver` üzerinden tek fake
`StopUnit` çağırır, cgroup ve D-Bus olaylarını korele eder, kanıtı yazar ve
kaynakları kapatır. Koordinatör ikinci bir launch/stop yapmaz.

Köprü yalnız enjekte edilmiş `mock_only` host, syscall ve D-Bus wire bileşenlerini
kabul eder. Gerçek host, socket, cgroup FD, süreç ve solver yolu bağlı değildir.
Başarı `MOCK_DUAL_CHANNEL_VERIFIED / MOCK_ONLY / NO_SLOT_RELEASE` olarak etiketlenir.
Başlatma sonrasında belirsizlik `UNKNOWN / UNIT_MAY_EXIST / OPERATOR_ALERT /
NO_SLOT_RELEASE` olur. Başarı yalnız gözlemcinin birleşik olumlu raporu, 6 saniyelik
monotonic bütçe, kapalı kanıt yazımı, disk baytlarının yazım anı SHA-256 özetleri ve
aynı operation ID, UID ve unit için ledger claim denetimiyle döner.

Bu sentetik test gerçek `STAGE1A_PASS` değildir. Gerçek Ubuntu servis oluşturma,
D-Bus bağlantısı, cgroup FD gözlemi, global host claim enforcement ve hard-kill
cleanup hâlâ yetkilendirme ve ayrı doğrulama gerektirir. `512_MIB_UNCHANGED`,
`1152_BLOCKED` ve `108_RUN_NO_GO` sınırları korunur.
