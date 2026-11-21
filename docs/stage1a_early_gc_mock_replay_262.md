# Issue #262 — erken GC için sentetik gözlem replay'i

**Sınır:** `MOCK_ONLY / NO_REAL_RUN / NO_RETRY / CI_NOT_RUN`. 19 Kasım denemesi `HISTORICAL_ATTEMPT_CONSUMED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED` kalır. PR #259 açık Draft durumundadır.

## Olay çizelgesi

Gözlemci önce `cgroup.events` FD'sini açıp `populated=1` okur; ardından D-Bus Subscribe/match/listener READY bariyerini ve lider PID, PGID, SID, starttime kimliğini doğrular. Sonra `StopUnit` çağırır. Tek `stop_timeout_seconds + confirm_grace_seconds` penceresinde FD okuması, `JobRemoved(done)`, terminal durum/InvocationID, isteğe bağlı `UnitRemoved` ve lider PID yokluğu korele edilir. Açık FD, silinen cgroup leaf için `populated=0` kanıtını **garantilemez**. `ENOENT`, `ENODEV`, `EOF`, `POLLHUP` eksik kanıttır.

## Test matrisi

| Replay | Önceki kapsamdan farkı | Beklenen |
| --- | --- | --- |
| Terminal `PropertiesChanged` 6 saniyeyi 0.001 s aşar; JobRemoved zamanındadır | #261 ve önceki testlerde geç cgroup/JobRemoved vardı, geç terminal yoktu | `CLEANUP_INDETERMINATE_UNKNOWN` |
| StopUnit cevabı 6 saniyeyi 0.001 s aşar; diğer kanallar zamanındadır | Stop yanıtının bütçeye katılması sınanmamıştı | `CLEANUP_INDETERMINATE_UNKNOWN` |
| `UnitRemoved` 6 saniyeyi 0.001 s aşar | Geç ek D-Bus olayının zaman denetimi yoktu | `CLEANUP_INDETERMINATE_UNKNOWN` |
| FD, terminal, JobRemoved ve cevap tam sınırdadır | Eşitlik kuralı ayrı sınanmamıştı | yalnız `CLEANUP_VERIFIED_MOCK` |

Mevcut testler `populated=0`/`UnitRemoved` sırası, erken GC hata türleri, eksik/geç `JobRemoved`, D-Bus kopması, InvocationID ve FD inode uyuşmazlığı, PID yokken eksik cgroup kanıtı, NaN/inf/geriye zaman ve kanal çelişkisini zaten kapsar. Bu senaryolar tekrarlanmadı. Yeni iki test ilk çalıştırmada `CLEANUP_VERIFIED_MOCK` ile **başarısız** oldu; dar düzeltme tüm hedef D-Bus olaylarını ve StopUnit cevabını aynı deadline'a bağladı.

## Kanıt ve açık kapılar

Gerçek Ubuntu/systemd 249 altında FD'nin leaf GC'den önce `populated=0` yakalayıp yakalayamayacağı, D-Bus olaylarının gerçek sırası ve cleanup garantisi mock ile kanıtlanamaz. Bu yüzden cgroup kanıtı yoksa, D-Bus eksik/geç/kopuksa veya kimlik/zaman çelişkisi varsa `UNKNOWN / NO_RETRY` sürer. Host claim kodunun mock doğrulaması gerçek hostta atomik küresel sahiplik uygulandığını göstermez; `GLOBAL_HOST_CLAIM_NOT_ENFORCED` kalır. `RLIMIT_AS=512MiB`, kanonik SHA ve canlı yürütme kapıları değişmedi.

## Yerel doğrulama

`python3 -m pytest -q tests/test_p6_s5_dual_channel_observer.py tests/test_p6_s5_stage1a_ledger_hardening_260.py tests/test_p6_s5_systemd_dbus_transport.py tests/test_p6_s5_linux_host_adapter.py`: **59 passed / 0 failed / 0 skipped**. `git diff --check`: PASS. GitHub Actions: `CI_NOT_RUN`.

İlgili Stage 1A/observer/transport/host adapter/cleanup supervision mock regresyonu: `python3 -m pytest -q tests/test_p6_s5_dual_channel_observer.py tests/test_p6_s5_systemd_dbus_transport.py tests/test_p6_s5_linux_host_adapter.py tests/test_p6_s5_s4b_cleanup_supervision.py tests/test_p6_s5_stage1a_bridge.py tests/test_p6_s5_stage1a_contract.py tests/test_p6_s5_stage1a_coordinator.py tests/test_p6_s5_stage1a_harness.py tests/test_p6_s5_stage1a_ledger_hardening_260.py tests/test_p6_s5_stage1a_preflight_242.py tests/test_p6_s5_stage1a_readonly_observation_246.py tests/test_p6_s5_stage1a_ubuntu_fake_probe_244.py`: **345 passed / 0 failed / 0 skipped**.
