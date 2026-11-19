# P6/S5/S2-o — Çift-Kanallı Linux Gözlemci Opt-In Host Adaptörü ve İkinci Aşama 1A Operatör Profili (NO_REAL_RUN)

- **İlgili Kayıtlar:** Issue #230, PR #229 (`0410f7f540ceb24e51d32900f45e51b01c42bdd2`), Issue #219 (`#7023573111`).
- **Durum:** `HOST_ADAPTER_PREPARED_NOT_EXECUTED / STAGE1A_NOT_PASSED / HARD_KILL_CLEANUP_UNVERIFIED / ENFORCEMENT_NOT_PROVEN / NO_REAL_RUN / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO`
- **Kanıt Sınıfı:** `MOCK_ONLY_AGENT_REPORTED / CI_UNVERIFIED`
- **Kanonik Problem SHA-256 (değişmedi):** `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`

---

## 1. Dürüst Kanıt Sınırları (`UNVERIFIED`)

Bu teslimat, PR #229'daki pasif `qit_solver/p6_s5_dual_channel_observer.py` korelatörünün `DualChannelBackend` sözleşmesini uygulayan **ayrı ve varsayılan olarak kapalı** `qit_solver/p6_s5_linux_host_adapter.py` modülünü ekler.

- **Gerçek host kanıtı YOKTUR:** Linux `systemd 249` altında `cgroup.events` açık FD `poll(POLLPRI|POLLERR)` + `pread(0)` davranışı, D-Bus `Subscribe`/`JobRemoved`/`PropertiesChanged`/`UnitRemoved` zamanlama yarışı ve erken transient unit GC davranışı **`UNVERIFIED`** durumundadır.
- **Sorun çözüldü iddiası YOKTUR:** Önceki Aşama 1A koşusundaki `CLEANUP_INDETERMINATE_UNKNOWN` / `CGROUP_LEAF_GC_GONE` yarışının gerçek hostta aşıldığı bu mock testlerle kanıtlanmamıştır.
- **Varsayılan kesin güvenlik:** `LinuxHostAdapterConfig(enabled=False, allow_real_os_calls=False, authorization=None)`. Üretim yürütücüsüne (`qit_solver/http_execution.py`, `ExecutionConfig`) bağlanmamıştır; `RLIMIT_AS = 512 MiB` korunur (`1152_BLOCKED`).
- **Sıfır zorunlu ek bağımlılık:** İsteğe bağlı D-Bus kütüphaneleri sistemde yoksa modül temiz biçimde içe aktarılır ve `UnavailableSystemdDbusTransport` üzerinden fail-closed inert kalır.

---

## 2. İkinci Gerçek Aşama 1A Tekrarı İçin Ayrı Sayısal Profil (Yalnız Ayrı İnsan Onayı Sonrası)

> **UYARI:** Önceki tek Aşama 1A gerçek çalıştırma onayı tüketilmiştir. Aşağıdaki profil bu görevde **çalıştırılmamıştır**; yalnızca operatörün ayrı ve açık yazılı onayı verildikten sonra uygulanabilir.

| Parametre | Değer | Açıklama |
| :--- | :--- | :--- |
| `stage` | `STAGE_1A_REPEAT_NOOP_ONLY` | Yalnız no-op `/bin/sleep` transient user-service; solver yok |
| `unit_count` | `1` | Tekil transient unit, ardışık deneme yok (`max_retries = 0`) |
| `probe_sleep_seconds` | `30` | Stop öncesi yeterli gözlem penceresi |
| `stop_timeout_seconds` | `5.0` | `StopUnit` + `poll(POLLPRI\|POLLERR)` ana penceresi |
| `confirm_grace_seconds` | `1.0` | Ek onay penceresi (toplam gözlem penceresi: `6.0 s`) |
| `rlimit_as_mib` | `512` | `512_MIB_UNCHANGED` (`1152_BLOCKED`) |
| `hard_kill_enabled` | `False` | Aşama 1B (`SIGKILL`) bu profilde **yasaktır** |
| `solver_execution` | `False` | Issue #226 solver ve Issue #197 108 koşu **yasaktır** |

---

## 3. Gerçek Çalışma Başlatma Komutu (Operatör Referansı — `NOT_EXECUTED`)

Yalnızca ayrı insan onayı alındıktan sonra, korunan `/home/vest/QIT` ağacına dokunmadan izole bir çıktı dizininde çalıştırılır:

```bash
# 0) Kanıt dizini ve benzersiz birim adı hazırla
export RUN_TS="$(date -u +%Y%m%dT%H%M%SZ)"
export EVID_DIR="${HOME}/qit_stage1a_repeat_${RUN_TS}"
export UNIT_NAME="qit-stage1a-repeat-${RUN_TS}.service"
mkdir -p "${EVID_DIR}"

# 1) Salt-okunur ön kontrol (systemd --user ve cgroup v2)
systemctl --user is-system-running > "${EVID_DIR}/preflight_systemd.txt" 2>&1 || true
stat -fc %T /sys/fs/cgroup > "${EVID_DIR}/preflight_cgroup_fs.txt"

# 2) Tekil no-op transient user-service başlat (solver YOK, --collect YOK)
systemd-run --user \
  --unit="${UNIT_NAME}" \
  --service-type=simple \
  --property=KillMode=control-group \
  /bin/sleep 30

# 3) Stop öncesi sahiplik kilidi (MainPID, InvocationID, ControlGroup, /proc/<pid>/stat)
systemctl --user show "${UNIT_NAME}" \
  -p Id -p MainPID -p InvocationID -p ControlGroup -p ActiveState -p SubState \
  > "${EVID_DIR}/ownership_lock.env"
MAIN_PID="$(awk -F= '/^MainPID=/{print $2}' "${EVID_DIR}/ownership_lock.env")"
cat "/proc/${MAIN_PID}/stat" > "${EVID_DIR}/proc_stat_pre.txt"
```

Opt-in adaptör aktivasyonu için kod tarafında şu 4 koşulun tamamı birlikte sağlanmalıdır:
1. `DualChannelObserverConfig(enabled=True, stop_timeout_seconds=5.0, confirm_grace_seconds=1.0, rlimit_as_mib=512)`
2. `SingleOperationAuthorization.from_ownership_lock(lock, operation_id=RUN_TS, operator_approved=True)`
3. `LinuxHostAdapterConfig(enabled=True, allow_real_os_calls=True, authorization=auth)`
4. Onaylı bir `SystemdDbusTransport` (gerçek `systemd --user` oturum veriyolu istemcisi) enjekte edilmesi.

---

## 4. Stop, Timeout ve Rollback Prosedürü

1. **Kontrollü Stop Akışı:**
   - Stop öncesinde `cgroup.events` salt-okunur açılır (`O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW`) ve `populated 1` doğrulanır.
   - D-Bus `Subscribe` + match kuralları + `READY` bariyeri kurulur.
   - `/proc/<MainPID>/stat` ile PID, PGID, SID ve `starttime` yeniden doğrulanır (uyuşmazlıkta `NO_MUTATION / STOP`).
   - D-Bus `StopUnit(UNIT_NAME, "replace")` çağrılır; `called_mono` ve `response_mono` kaydedilir; senkron `JobRemoved` olayları tamponlanır.
   - Toplam `6.0 s` pencere içinde açık FD üzerinde `poll(POLLPRI | POLLERR)` + `pread(0)` ile çekirdekten gerçek `populated 0` aranır.
2. **Timeout / Fail-Closed STOP Kuralı:**
   - `populated 0` çekirdekten okunamazsa veya `ENOENT` / `ENODEV` / `EOF` / `POLLHUP` / `POLLNVAL` görülürse karar derhal **`STOP / CLEANUP_UNVERIFIED`** olur.
   - `UnitRemoved` öncesi tekil tutarlı `PropertiesChanged` (`ActiveState=inactive`, `SubState=dead`, `Result=success` + eşleşen `InvocationID`) ve `JobRemoved(done)` kanıtlanamazsa karar **`STOP`** olur.
   - Otomatik yeniden deneme veya Aşama 1B hard-kill **yapılmaz**.
3. **Rollback:**
   - Tüm kanıt dosyaları kaydedildikten sonra artakalan birim varsa:
     ```bash
     systemctl --user status "${UNIT_NAME}" --no-pager > "${EVID_DIR}/post_status.txt" 2>&1 || true
     systemctl --user reset-failed "${UNIT_NAME}" 2>/dev/null || true
     ```
   - `/home/vest/QIT` ana çalışma ağacı değiştirilmez (`git status` temizliği/korunumu korunur), `RLIMIT_AS=512 MiB` ve üretim yapılandırması değiştirilmez.

---

## 5. Kanıt Toplama Yöntemi

Operatör, karar incelemesi için `${EVID_DIR}` altında aşağıdaki tüm dosyaları saklar:

| Dosya | İçerik |
| :--- | :--- |
| `preflight_systemd.txt`, `preflight_cgroup_fs.txt` | `systemd --user` ve `cgroup2fs` ön doğrulaması |
| `ownership_lock.env` | Stop öncesi `MainPID`, `InvocationID`, `ControlGroup` |
| `proc_stat_pre.txt`, `proc_stat_post.txt` | Stop öncesi/sonrası `/proc/<MainPID>/stat` ham çıktısı (veya `ABSENT` kaydı) |
| `cgroup_events_initial.txt`, `cgroup_events_post.txt` | Açık FD `pread(0)` ham metni, `(st_dev, st_ino)`, `revents` ve olası `errno` |
| `dbus_events.jsonl` | `CLOCK_MONOTONIC` damgalı `JobRemoved`, `PropertiesChanged`, `UnitRemoved` dökümü |
| `observer_report.json` | `DualChannelObservationReport` çıktısı (`outcome`, `reason`, zaman damgaları) |
| `systemd_user_journal.log` | `journalctl --user -u "${UNIT_NAME}" --no-pager` çıktısı |

---

## 6. Ayrı Açık Onay Gerektiren Kapalı Kapılar

Aşağıdaki adımların hiçbiri bu PR kapsamında çalıştırılmamış veya yetkilendirilmemiştir; her biri ayrı ve açık insan onayı gerektirir:

1. **İkinci Gerçek Aşama 1A Koşusu** (yukarıdaki no-op profil ile canlı `systemd 249` host doğrulaması).
2. **Aşama 1B Hard-Kill Koşusu** (ayrılmış oturumda torun süreç + `SIGKILL` temizliği).
3. **Issue #226 Solver Koşusu** (canlı çözücü entegrasyonu).
4. **Issue #197 108 Koşuluk Deney** (`108_RUN_NO_GO`).
