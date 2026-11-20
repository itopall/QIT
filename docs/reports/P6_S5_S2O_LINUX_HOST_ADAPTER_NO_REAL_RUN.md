# P6/S5/S2-o — Çift-Kanallı Linux Gözlemci Opt-In Host Adaptörü ve İkinci Aşama 1A Operatör Profili (NO_REAL_RUN)

- **İlgili Kayıtlar:** Issue #230, PR #231 (ChatGPT incelemeleri `#7025062696`, `#7025276287`, `#7025427439`, `#7025723645`), PR #229 (`0410f7f540ceb24e51d32900f45e51b01c42bdd2`), Issue #219 (`#6991681214`, `#6991715635`, `#7023573111`).
- **Durum:** `HOST_ADAPTER_PREPARED_NOT_EXECUTED / OPT_IN_DBUS_TRANSPORT_MOCK_ONLY / REAL_OS_UNVERIFIED / STAGE1A_NOT_PASSED / HARD_KILL_CLEANUP_UNVERIFIED / ENFORCEMENT_NOT_PROVEN / NO_REAL_RUN / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO`
- **Kanıt Sınıfı:** `MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED`
- **Kanonik Problem SHA-256 (değişmedi):** `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`

---

## 1. Dürüst Kanıt Sınırları ve Açık Bloker (`TRANSPORT_NOT_IMPLEMENTED / HOST_TEST_BLOCKED`)

> **D-BUS TAŞIYICI VE GERÇEK HOST SINIRI (S2O-03 / `#7025276287`):**
> - `qit_solver/p6_s5_linux_host_adapter.py` tek başına varsayılan olarak `UnavailableSystemdDbusTransport` (`TRANSPORT_NOT_IMPLEMENTED / HOST_TEST_BLOCKED`) kullanır ve harici D-Bus bağımlılığı içermez.
> - Ayrı opt-in modül **`qit_solver/p6_s5_systemd_dbus_transport.py`** (`OptInSystemdUserDbusTransport`, ayrı `DbusTransportApproval` onay kaydı ve varsayılan kapalı `JeepneySessionWireClient`) eklenmiştir; ancak yalnızca saf bellek mock tel istemcisi (`DbusSessionWireClient`) ile doğrulanmıştır. Gerçek `systemd --user` oturum veriyolu davranışı hâlâ **`REAL_OS_UNVERIFIED`** durumundadır ve ayrı insan onayı olmadan çalıştırılamaz.

Bu teslimat, PR #229'daki pasif `qit_solver/p6_s5_dual_channel_observer.py` korelatörünün `DualChannelBackend` sözleşmesini uygulayan **ayrı ve varsayılan olarak kapalı** `qit_solver/p6_s5_linux_host_adapter.py` modülünü ve tek toplam duvar saati bütçeli gözlem döngüsünü (`observe_post_stop_channels`) ekler.

- **Gerçek host kanıtı YOKTUR:** Linux `systemd 249` altında `cgroup.events` açık FD `poll(POLLPRI|POLLERR)` + `pread(0)` davranışı, D-Bus `Subscribe`/`JobRemoved`/`PropertiesChanged`/`UnitRemoved` zamanlama yarışı ve erken transient unit GC davranışı **`UNVERIFIED`** durumundadır.
- **Sorun çözüldü iddiası YOKTUR:** Önceki Aşama 1A koşusundaki `CLEANUP_INDETERMINATE_UNKNOWN` / `CGROUP_LEAF_GC_GONE` yarışının gerçek hostta aşıldığı bu mock testlerle kanıtlanmamıştır.
- **Varsayılan kesin güvenlik:** `LinuxHostAdapterConfig(enabled=False, allow_real_os_calls=False, authorization=None)`. Üretim yürütücüsüne (`qit_solver/http_execution.py`, `ExecutionConfig`) bağlanmamıştır; `RLIMIT_AS = 512 MiB` korunur (`1152_BLOCKED`).
- **Sıfır zorunlu ek bağımlılık:** Harici D-Bus kütüphaneleri zorunlu kılınmaz; gerçek D-Bus taşıyıcısı uygulanmadığı sürece adaptör `UnavailableSystemdDbusTransport` (`TRANSPORT_NOT_IMPLEMENTED / HOST_TEST_BLOCKED`) üzerinden fail-closed inert kalır.
- **Tek Toplam Zaman Bütçesi ve Eşzamanlı/Dönüşümlü Gözlem (S2O-04):** `DualChannelCleanupObserver.observe_controlled_stop`, seri `window + window` (`6s + 6s = 12s`) yerine `DualChannelBackend.observe_post_stop_channels(..., timeout_seconds=window)` çağrısı ile **tek birleşik `6.0 s` duvar saati deadline'ı** uygular. `LinuxHostDualChannelAdapter`, ilk cgroup poll öncesinde ve kısa `poll_slice_seconds` (`0.05 s`) dilimleri arasında `pump_events(0.0)` çalıştırır ve eşzamanlı callback sinyallerini iş parçacığı güvenli (`self._lock`) biçimde tamponlar.
- **Çevrimdışı Jeepney API/Tel Uyumluluğu ve Fail-Closed Bağımlılık Koruması (S2O-05 / `#7025427439`):** `JeepneySessionWireClient`, hedef Ubuntu Python 3.10 / `jeepney 0.7.1` sözleşmesiyle soketsiz olarak doğrulandı: `DBusConnection.send(msg, serial=serial)` dönüşünün `None` olması nedeniyle açık `outgoing_serial` tahsisi, `open_dbus_connection(bus="SESSION", auth_timeout=...)` zaman aşımı aktarımı ve `monotonic_fn` saat tutarlılığı düzeltildi. Opsiyonel `jeepney` paketi eksikse (`DBUS_DEPENDENCY_MISSING`) veya API simgeleri uyumsuzsa (`DBUS_DEPENDENCY_INCOMPATIBLE`) ham `ModuleNotFoundError` yerine fail-closed `DualChannelObserverBlockedError` üretilir (`D07`, `J01–J05`). Bu testler soketsiz ve çevrimdışıdır; gerçek oturum veriyolu davranışı hâlâ `REAL_OS_UNVERIFIED` durumundadır.
- **Parçalı `PropertiesChanged` Riski ve Kimliği Doğrulanmış Terminal Snapshot (S2O-06 / S2O-07 / `#7025427439`, `#7025723645`):** Gerçek `systemd` D-Bus akışında `ActiveState`/`SubState`/`InvocationID` (`org.freedesktop.systemd1.Unit`) ile `Result` (`org.freedesktop.systemd1.Service`) farklı arayüz sinyallerinde parçalı yayınlanabilir. Kısmi `PropertiesChanged` olaylarının birleştirilmesi (splicing) yasağı (DC-01 / T14) **gevşetilmeden korunmuştur**; bunun yerine `UnitRemoved` öncesinde `GetAll(Unit)` → `GetAll(Service)` → `Get(Unit, InvocationID)` (zorunlu ön+son `InvocationID` TOCTOU kilidi ve araya giren `UnitRemoved` iptali) ile üretilen tekil kimlikli `EVENT_TERMINAL_SNAPSHOT` yolu eklenmiştir (`T17`, `D08`, `J04`). S2O-07 uyarınca hem `invocation_id == lock.invocation_id` hem `snapshot_invocation_id_post == lock.invocation_id` zorunludur; eksik (`None`), boş, bozuk hex/bayt veya uyuşmayan herhangi bir kimlik, `UnitRemoved` anı/sonrası, Stop öncesi, eksik alan veya `NoSuchUnit` durumlarının tamamı fail-closed reddedilir.

---

## 2. İkinci Gerçek Aşama 1A Tekrarı İçin Aday Profil (Henüz Onaylı Değil — `HOST_TEST_BLOCKED / NEW_HUMAN_APPROVAL_REQUIRED`)

> **UYARI (S2O-01):** Önceki tek Aşama 1A gerçek çalıştırma onayı tüketilmiştir. Aşağıdaki profil **mevcut onaylı 1A güvenlik sınırlarını koruyan aday referans profilidir**; **yeni gerçek çalıştırma henüz onaylı değildir** ve `TRANSPORT_NOT_IMPLEMENTED / HOST_TEST_BLOCKED` blokeri kalkmadan çalıştırılamaz. Aşağıdaki sayısal değerlerden herhangi biri değiştirilecek olursa ayrıca açık insan onayına sunulması zorunludur.

| Parametre | Değer | Açıklama |
| :--- | :--- | :--- |
| `stage` | `STAGE_1A_REPEAT_NOOP_ONLY` | Yalnız no-op `/bin/sleep 20` transient user-service; solver yok |
| `unit_count` | `1` | Tekil transient unit, ardışık deneme yok (`max_retries = 0`) |
| `service_type` | `exec` | `Type=exec` (`simple` yerine — bkz. §3 gerekçesi) |
| `MemoryMax` | `64M` | Önceki kabul edilen 1A bellek güvenlik sınırı (zorunlu) |
| `MemorySwapMax` | `0` | Swap kullanımı kesin olarak kapalı (zorunlu) |
| `TasksMax` | `4` | Süreç/görev üst sınırı (zorunlu) |
| `LimitAS` | `512M` | `512_MIB_UNCHANGED` (`1152_BLOCKED`, zorunlu) |
| `RuntimeMaxSec` | `30s` | Azami çalışma tavanı (zorunlu) |
| `TimeoutStopSec` | `5s` | Kontrollü stop zaman aşımı sınırı (zorunlu) |
| `KillMode` | `control-group` | Tüm cgroup süreçlerinin birlikte sonlandırılması |
| `probe_payload` | `/bin/sleep 20` | Önceki 1A sözleşmesiyle uyumlu no-op payload (`30s` değil; yeni süre ayrı onay gerektirir) |
| `stop_timeout_seconds` | `5.0` | `StopUnit` + `poll(POLLPRI\|POLLERR)` ana penceresi |
| `confirm_grace_seconds` | `1.0` | Ek onay payı (tek birleşik toplam duvar saati bütçesi: `6.0 s`) |
| `hard_kill_enabled` | `False` | Aşama 1B (`SIGKILL`) bu profilde **yasaktır** |
| `solver_execution` | `False` | Issue #226 solver ve Issue #197 108 koşu **yasaktır** |

---

## 3. Gerçek Çalışma Başlatma Şablonu (Aday Referans — `NOT_EXECUTED / HOST_TEST_BLOCKED`)

**`Type=exec` vs `Type=simple` Gerekçesi (S2O-01):**
Önceki onaylı 1A sözleşmesiyle uyumlu olarak `--service-type=exec` kullanılır. `Type=simple` servis yöneticisinin `fork()` sonrası `execve()` tamamlanmadan birimi hemen `active/running` saymasına neden olarak ikili başlatma hatalarını gizleyebilir veya erken yarış yaratabilir; `Type=exec` ise `/bin/sleep 20` için `execve()` başarıyla tamamlanana kadar bekler ve sahiplik kilidi için daha deterministik başlangıç sağlar.

Yalnızca (a) gerçek D-Bus taşıyıcısı ayrı PR ile uygulandıktan ve (b) ayrı açık insan onayı alındıktan sonra, korunan `/home/vest/QIT` ağacına dokunmadan izole çıktı dizininde referans alınabilir:

```bash
set -euo pipefail

# 0) Kanıt dizini ve benzersiz birim adı hazırla
export RUN_TS="$(date -u +%Y%m%dT%H%M%SZ)"
export EVID_DIR="${HOME}/qit_stage1a_repeat_${RUN_TS}"
export UNIT_NAME="qit-stage1-noop-repeat-${RUN_TS}.service"
mkdir -p "${EVID_DIR}"

# 1) Salt-okunur ön kontrol — başarısızlıkta ZERO_TOUCH / ABORT (hata gizlenmez)
SYSTEMD_STATE="$(systemctl --user is-system-running)"
printf '%s\n' "${SYSTEMD_STATE}" > "${EVID_DIR}/preflight_systemd.txt"
if [ "${SYSTEMD_STATE}" != "running" ]; then
  echo "ZERO_TOUCH/ABORT: systemd --user durumu 'running' değil: ${SYSTEMD_STATE}" >&2
  exit 1
fi

CGROUP_FS="$(stat -fc %T /sys/fs/cgroup)"
printf '%s\n' "${CGROUP_FS}" > "${EVID_DIR}/preflight_cgroup_fs.txt"
if [ "${CGROUP_FS}" != "cgroup2fs" ]; then
  echo "ZERO_TOUCH/ABORT: cgroup v2 unified tespit edilemedi: ${CGROUP_FS}" >&2
  exit 1
fi

LOAD_STATE_BEFORE="$(systemctl --user show "${UNIT_NAME}" -p LoadState --value)"
printf '%s\n' "${LOAD_STATE_BEFORE}" > "${EVID_DIR}/preflight_load_state.txt"
if [ "${LOAD_STATE_BEFORE}" != "not-found" ]; then
  echo "ZERO_TOUCH/ABORT: birim zaten mevcut (${LOAD_STATE_BEFORE}); hiçbir mutasyon yapılmaz." >&2
  exit 1
fi

# 2) Tekil no-op transient user-service başlat (solver YOK, --collect YOK, tüm 1A sınırları zorunlu)
systemd-run --user \
  --unit="${UNIT_NAME}" \
  --service-type=exec \
  --property=MemoryMax=64M \
  --property=MemorySwapMax=0 \
  --property=TasksMax=4 \
  --property=LimitAS=512M \
  --property=RuntimeMaxSec=30s \
  --property=TimeoutStopSec=5s \
  --property=KillMode=control-group \
  /bin/sleep 20

# 3) Stop öncesi sahiplik kilidi (MainPID, InvocationID, ControlGroup, /proc/<pid>/stat)
systemctl --user show "${UNIT_NAME}" \
  -p Id -p MainPID -p InvocationID -p ControlGroup -p ActiveState -p SubState \
  > "${EVID_DIR}/ownership_lock.env"
MAIN_PID="$(awk -F= '/^MainPID=/{print $2}' "${EVID_DIR}/ownership_lock.env")"
if [ -z "${MAIN_PID}" ] || [ "${MAIN_PID}" -le 0 ]; then
  echo "NO_MUTATION/OPERATOR_ALERT: geçerli MainPID okunamadı." >&2
  exit 1
fi
cat "/proc/${MAIN_PID}/stat" > "${EVID_DIR}/proc_stat_pre.txt"
```

Opt-in adaptör aktivasyonu için kod tarafında şu 4 koşulun tamamı birlikte sağlanmalıdır:
1. `DualChannelObserverConfig(enabled=True, stop_timeout_seconds=5.0, confirm_grace_seconds=1.0, rlimit_as_mib=512)`
2. `SingleOperationAuthorization.from_ownership_lock(lock, operation_id=RUN_TS, operator_approved=True)`
3. `LinuxHostAdapterConfig(enabled=True, allow_real_os_calls=True, authorization=auth)`
4. `qit_solver/p6_s5_systemd_dbus_transport.py` içindeki `OptInSystemdUserDbusTransport`'un ayrı `DbusTransportApproval(dbus_transport_approved=True)` + `SystemdUserDbusTransportConfig(enabled=True, allow_real_dbus_io=True, ...)` ile açıkça enjekte edilmesi (**şu an `REAL_OS_UNVERIFIED / NEW_HUMAN_APPROVAL_REQUIRED`**; enjekte edilmezse adaptör `UnavailableSystemdDbusTransport` ile fail-closed kalır).

---

## 4. Stop, Timeout ve Salt-Okunur Durum Denetimi / Rollback Prosedürü (S2O-02)

1. **Kontrollü Stop Akışı:**
   - Stop öncesinde `cgroup.events` salt-okunur açılır (`O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW`) ve `populated 1` doğrulanır.
   - D-Bus `Subscribe` + match kuralları + `READY` bariyeri kurulur.
   - `/proc/<MainPID>/stat` ile PID, PGID, SID ve `starttime` yeniden doğrulanır (uyuşmazlıkta `NO_MUTATION / STOP`).
   - D-Bus `StopUnit(UNIT_NAME, "replace")` çağrılır; `called_mono` ve `response_mono` kaydedilir; senkron `JobRemoved` olayları tamponlanır.
   - **Tek birleşik `6.0 s` duvar saati penceresi** (`observe_post_stop_channels`) içinde kısa dilimli `poll(POLLPRI | POLLERR)` + `pread(0)` ve dönüşümlü D-Bus pompası/callback tamponu birlikte yürütülür; seri `6s + 6s` bekleme yapılmaz.
2. **Timeout / Fail-Closed STOP Kuralı:**
   - `populated 0` çekirdekten okunamazsa veya `ENOENT` / `ENODEV` / `EOF` / `POLLHUP` / `POLLNVAL` görülürse karar derhal **`STOP / CLEANUP_UNVERIFIED`** olur.
   - `UnitRemoved` öncesi tekil tutarlı `PropertiesChanged` (`ActiveState=inactive`, `SubState=dead`, `Result=success` + eşleşen `InvocationID`) ve `JobRemoved(done)` kanıtlanamazsa karar **`STOP`** olur.
   - Otomatik yeniden deneme veya Aşama 1B hard-kill **yapılmaz**.
3. **Rollback ve Artakalan Birim Denetimi (S2O-02 — `reset-failed` YASAKTIR):**
   - Issue #219 / S2N-08 / S2O-02 sözleşmesi gereği **`systemctl --user reset-failed` kullanımı ve kimliği/sahipliği doğrulanmamış herhangi bir birime körlemesine müdahale (`stop`, `kill`, `reset-failed`) kesinlikle YASAKTIR.**
   - Kanıt dosyaları kaydedildikten sonra yalnızca tam sahiplik kanıtına (`Id`, `InvocationID`, `ControlGroup`) bağlı hedef birim salt-okunur olarak denetlenir:
     ```bash
     # Yalnızca salt-okunur sahiplik ve durum denetimi (mutasyon YOK, reset-failed YOK)
     systemctl --user show "${UNIT_NAME}" \
       -p Id -p LoadState -p ActiveState -p SubState -p Result -p InvocationID -p ControlGroup \
       > "${EVID_DIR}/post_show_readonly.env"
     ```
   - Birim hâlâ aktifse, `InvocationID`/`ControlGroup` sahipliği doğrulanamıyorsa veya durum belirsizse betik hiçbir mutasyon yapmadan **`NO_MUTATION / OPERATOR_ALERT`** üretir ve insan operatör incelemesine devreder.
   - `/home/vest/QIT` ana çalışma ağacı değiştirilmez (`git status` temizliği/korunumu korunur), `RLIMIT_AS=512 MiB` ve üretim yapılandırması değiştirilmez.

---

## 5. Kanıt Toplama Yöntemi

Operatör, karar incelemesi için `${EVID_DIR}` altında aşağıdaki tüm dosyaları saklar:

| Dosya | İçerik |
| :--- | :--- |
| `preflight_systemd.txt`, `preflight_cgroup_fs.txt`, `preflight_load_state.txt` | `systemd --user`, `cgroup2fs` ve `LoadState=not-found` ön doğrulaması (`ZERO_TOUCH/ABORT`) |
| `ownership_lock.env` | Stop öncesi `MainPID`, `InvocationID`, `ControlGroup` |
| `proc_stat_pre.txt`, `proc_stat_post.txt` | Stop öncesi/sonrası `/proc/<MainPID>/stat` ham çıktısı (veya `ABSENT` kaydı) |
| `cgroup_events_initial.txt`, `cgroup_events_post.txt` | Açık FD `pread(0)` ham metni, `(st_dev, st_ino)`, `revents` ve olası `errno` |
| `dbus_events.jsonl` | `CLOCK_MONOTONIC` damgalı `JobRemoved`, `PropertiesChanged`, `UnitRemoved` dökümü |
| `observer_report.json` | `DualChannelObservationReport` çıktısı (`outcome`, `reason`, zaman damgaları) |
| `post_show_readonly.env` | Stop sonrası hedef birimin salt-okunur `show` dökümü (`reset-failed` yok) |
| `systemd_user_journal.log` | `journalctl --user -u "${UNIT_NAME}" --no-pager` çıktısı |

---

## 6. Ayrı Açık Onay Gerektiren Kapalı Kapılar

Aşağıdaki adımların hiçbiri bu PR kapsamında çalıştırılmamış veya yetkilendirilmemiştir; her biri ayrı ve açık insan onayı (ve 1. madde için öncelikle gerçek D-Bus taşıyıcısının uygulanması) gerektirir:

1. **Gerçek Opt-In `SystemdDbusTransport` Uygulaması** (`TRANSPORT_NOT_IMPLEMENTED` blokerinin kapatılması — saf mock testli ayrı PR).
2. **İkinci Gerçek Aşama 1A Koşusu** (yukarıdaki 1A güvenlik sınırlarına sahip no-op profil ile canlı `systemd 249` host doğrulaması — şu an `HOST_TEST_BLOCKED`).
3. **Aşama 1B Hard-Kill Koşusu** (ayrılmış oturumda torun süreç + `SIGKILL` temizliği).
4. **Issue #226 Solver Koşusu** (canlı çözücü entegrasyonu).
5. **Issue #197 108 Koşuluk Deney** (`108_RUN_NO_GO`).
