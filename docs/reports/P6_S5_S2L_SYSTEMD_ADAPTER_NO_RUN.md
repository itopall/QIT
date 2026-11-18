# P6/S5/S2-l — Transient systemd Kullanıcı Servis Adaptörü, Bounded Stdio ve Doğrulanmış Cleanup Altyapısı (NO_RUN)

**Kaynak:** Issue #216, Issue #215 statik mimari kabul matrisi ve bağımsız incelemesi (`#6982190465`, `#6982410501`), PR #214 (`8b4411cc811237b9a26dec8bf270bf986c381890`), ChatGPT PR #217 bağımsız statik inceleme yorumları (`#6984312564`, `#6986747772`).  
**Durum:** `NO_RUN / NO_CONFIG_CHANGE / 108_RUN_NO_GO / NO_MERGE / HOST_IMPLEMENTATION_UNVERIFIED / 1152_BLOCKED / 512_MIB_UNCHANGED`.  
**Mevcut Yürütme Sınırı:** `RLIMIT_AS = 512 MiB` (Değiştirilmedi / Varsayılan Olarak Korunuyor).  
**Kanıt Sınıfı:** `AGENT_REPORTED / CI_UNVERIFIED` (Tamamen ağsız, alt-süreçsiz, D-Bus'sız saf bellek mock testleri; gerçek donanım/cgroup yazımı, canlı systemd-run veya canlı HTTP sunucu kanıtı değildir).

---

## 1. Kapsam ve İnceleme Düzeltmeleri (S2L-01..S2L-08)

ChatGPT bağımsız kod incelemelerinde (`#6984312564`, `#6986747772`) belirlenen bulgular inert adaptör ve saf mock katmanında fail-closed ilkelerle düzeltilmiştir:

### S2L-01 (HIGH) — Doğrulanmış Unit Kimliği, ControlGroup Snapshot ve StopUnit Denetimi
- `SmokeSystemdAdapter.verify_and_cleanup_unit` akışı 5 adımlı katı doğrulamaya dönüştürülmüştür:
  1. `validate_unit_name` ve `validate_cgroup_path_authority` kontrolleri.
  2. **Ön-Denetim:** `query_unit_properties` ile birim kimliği (`unit_name`) ve `control_group` snapshot doğrulaması; boş yol veya yol uyuşmazlığında derhal `CLEANUP_UNVERIFIED / NO_SLOT_RELEASE`.
  3. **StopUnit Doğrulaması:** `StopUnitResult.success == True` kontrolü; **yanlış servis kimliği (`stop_res.unit_name != unit_name`) kesinlikle engellenir**; geçerli `job_path` tamamlanma kanıtı aranır.
  4. **Son-Denetim (Post-Stop):** Birim durdurulduktan sonra tekrar sorgulanır; ara aşamada kaybolursa (`NoSuchUnit / vanished`) sahte PASS engellenir ve fail-closed `CLEANUP_UNVERIFIED` döner; birim hâlâ `active` veya `running` ise slot salınmaz (`NO_SLOT_RELEASE`).
  5. **Hiyerarşik `cgroup.events populated=0`:** Yalnızca tüm adımlar ve `populated == 0` birlikte kanıtlandığında `CLEANUP_VERIFIED / SLOT_RELEASED` döner.

### S2L-02 (HIGH) — Katı Segment ve Parent Boundary Doğrulaması (Cgroup Yolu)
- Cgroup yolu doğrulaması (`validate_cgroup_path_authority`) gevşek `startswith`/`endswith` kontrolünden katı segment ve tekil üst dizin (parent boundary) eşitliğine geçirilmiştir:
  - `app.slice-malicious` gibi yetkisiz prefix sahtecilikleri reddedilir.
  - Taban dizin ile birim adı arasına eklenmiş ara/alt dizinler (`/app.slice/extra/...`) reddedilir.
  - Normalizasyon denetimi: Dizin geçişi (`..`), göreli (`.`), çift bölü (`//`) ve son bölü (`/`) fail-closed engellenir.
  - UID=1000 tabanı bir mock test parametresi olarak `authorized_base` parametresiyle taşınabilir hale getirilmiştir; gerçek çekirdek garantisi olmadığı ve symlink/TOCTOU risklerinin NO_RUN kapsamında doğrulanmamış kaldığı belgelenmiştir.

### S2L-03 (HIGH) — Bounded Stdio, Stdin Sınırları ve Eşzamanlı Çift Akış
- `async_read_bounded_stream`: `limit_bytes` pozitif tamsayı zorunlu kılınmış, sınırsız (`None`) canlı akış engellenmiştir. Stderr tamponunda tüm veri bayt dizisinde tutulmaz; yalnızca son 2048 baytlık tanılama ring buffer'ı (`STDERR_DIAGNOSTIC_BUFFER_SIZE`) saklanır.
- `process_bounded_stdio_mock`: `stdout_limit_bytes` ve `stderr_limit_bytes` zorunlu kılınmış; `stdin_data` tavanı (`stdin_limit_bytes`) ve sayaç kontrolü eklenmiştir (`StdinLimitExceededError`).
- `async_run_bounded_stdio_streams_mock`: Eşzamanlı çift akış okuma (`asyncio.gather`), küçük parçalarla EOF ve limit+1 tespiti, zaman aşımı ve iptal durumunda temizlik hook'unun (`cleanup_hook`) tetiklenmesi mock üzerinden kanıtlanmıştır.

### S2L-04 (MEDIUM) — Slot Durum Tutarlılığı ve Eşzamanlı İstek Engeli
- `SystemdSlotManager`:
  - `max_requests > 2` sözleşme ihlali olarak reddedilir (G8 tavanı).
  - **Tek Aktif Slot:** İlk istek tamamlanmadan (`release_slot_verified` çağrılmadan) **ikinci bir isteğe kesinlikle izin verilmez** (`active_slot` koruması).
  - Temizlik aşamasında oluşabilecek herhangi bir istisna slotu derhal `SLOT_BLOCKED` durumuna alır ve yeniden denemeyi engeller (G7 "İlk hatada 2. POST yok").
  - Aktif birim kimliği uyuşmazlıkları ve sahipsiz slot salımları fail-closed engellenir.

### S2L-05 (MEDIUM) — Sözleşme Sayısal Kontrolleri ve İnsan Onayı Ayrımı
- `SystemdServiceContract`:
  - `memory_max_bytes` varsayılanı `None` olarak değiştirilmiştir; onaysız fiziksel MemoryMax varsayılanı atanmaz.
  - Mevcut yürütme sınırı **512 MiB RLIMIT_AS** korunur; `limit_as_bytes <= 0` ve `memory_max_bytes <= 0` reddedilir.
  - `tasks_max <= 0` ve `limit_cpu_seconds <= 0` reddedilir.
  - `cpu_controller_status` yalnızca `UNAVAILABLE` veya `AVAILABLE` olabilir; unprivileged ortamda `AVAILABLE` beyanı sözleşme ihlalidir.
  - Açık insan onayı (`has_human_approval_for_physical_limits`) olmaksızın gerçek aktif sözleşme üretilemez; yalnız `is_simulation_draft=True` kabul edilir.

### S2L-06 (HIGH) — Ara Durum ve Tamamlanmamış StopUnit İle Slot Salımı Engeli
- `APPROVED_TERMINAL_STATES = {("inactive", "dead"), ("failed", "failed"), ("failed", "dead")}` kümesi tanımlanmıştır.
- `StopUnitResult.job_completed: bool` ve `job_result: str` alanları eklenmiştir; `job_completed=False` veya `job_result != "done"` durumunda temizlik fail-closed reddedilir.
- `cgroup.events populated=0` olsa dahi birim onaylı terminal durumlardan birinde değilse (`deactivating`, `activating`, `reloading` vb. ara durumlarda) slot salınmaz (`CLEANUP_UNVERIFIED`).
- `MockSystemdOperationsBackend` ara durum simülasyonu (`intermediate_state_units`) desteği ile genişletilmiştir.

### S2L-07 (HIGH) — JSON Hatası, İptal, Zaman Aşımı ve İstisnalarda Bounded Stdio Cleanup Garantisi
- `async_run_bounded_stdio_streams_mock` işlevi `try...except BaseException...finally` bloğu ile tek çatı altında fail-closed temizlik garantisine kavuşturulmuştur.
- İster `InvalidJsonFrameError` veya `TrailingBytesError`, ister `TimeoutError` veya görev iptali (`asyncio.CancelledError`), ister beklenmeyen `BaseException` olsun, kayıtlı `cleanup_hook` deterministik olarak çalıştırılır.
- Temizlik hook'unun kendisi hata verirse veya doğrulanmamış dönerse `SmokeSystemdCleanupUnverifiedError` fırlatılır.

### S2L-08 (MEDIUM) — Mock Onay Bayraklarının Test Sentineli Olarak Netleştirilmesi
- `has_human_approval_for_physical_limits=True` verilse dahi `is_simulation_draft=False` durumunda `SmokeSystemdBlockedError` fırlatılması kuralı uygulanmıştır.
- Mock onaylarının, `allow_unbounded=True` parametresinin ve UID=1000 tabanının gerçek üretim yetkisi veya donanım izni olmadığı, salt ağsız ve alt-süreçsiz test sentinelleri olduğu açıkça belgelenmiştir.

---

## 2. Test Sonuçları (Yalnız Ağsız / Saf Mock)

Geliştirilen test paketi `tests/test_p6_s5_s2l_systemd_adapter.py` tamamen ağsız, alt-süreçsiz, D-Bus'sız ve saf mock tabanlıdır:

| Test Grubu | Test Sayısı | Durum | Açıklama |
| :--- | :--- | :--- | :--- |
| **Inert Backend Güvenlik Sözleşmesi** | 6 | PASS | NO_RUN altında tüm sistem, D-Bus, systemctl ve sysfs çağrıları engellenir. |
| **Statik Servis Sözleşmesi & 512/1152 Kapıları** | 18 | PASS | 1152 MiB adayı kesin BLOCKED; 512 MiB RLIMIT_AS korunumu; swap=0, kill-mode=control-group, CPU UNAVAILABLE, negatif/sıfır sayısal denetimler, simülasyon taslağı ayrımı, mock onay sentineli netleştirmesi (S2L-08). |
| **Sınırlı Stdio (Bounded Stdio), Stdin, JSON & Cleanup** | 20 | PASS | Katı tek JSON, trailing bytes ret, bozuk JSON ret, stdout limit+1 kesintisi, stdin limit/sayaç kontrolü, stderr 2048 ring buffer, çift akış mock, JSON hatası/zaman aşımı/iptal/istisna altında temizlik garantisi (S2L-07). |
| **Birim Kimliği, Exit Code & Auto-GC** | 3 | PASS | `systemd-run --wait` çıkış kodu aldatmacası engeli, auto-GC yarışı, reset-failed GC garantisizliği. |
| **Doğrulanmış Temizlik & StopUnit Denetimleri** | 20 | PASS | Yanlış servis kimliğinde temizlik engeli, kötü stop cevabı, tamamlanmamış stop job ret, ara durumlarda (`deactivating/activating/reloading`) populated=0 olsa dahi slot salımı engeli (S2L-06), kaybolan unit (vanished) ret, henüz aktif unit ret, cgroup.events populated=1 yaşayan torun engeli, katı ebeveyn ve prefix sahteciliği ret. |
| **Slot Yönetimi (G7 / G8 Tutarlılığı)** | 10 | PASS | İlk istek tamamlanmadan 2. istek engeli, max_requests > 2 ret, temizlik istisnası sonrası slot blokajı, ara durum ret sonrası slot koruması, G7 ilk hatada 2. POST engeli, G8 max 2 istek bütçesi. |
| **Altın SHA Bütünlüğü** | 1 | PASS | G5 sabit problem hash korunumu. |
| **TOPLAM (Yeni Mock Testleri)** | **78** | **PASS** | `AGENT_REPORTED / CI_UNVERIFIED` (0.25s) |
| **Tam Regresyon Paketi (`test_p6_s5_*.py`)** | **277** | **PASS** | Eski mock testlerinde sıfır regresyon (355/355 genel PASS, 6.80s) |

---

## 3. Güvenlik ve Emniyet Matrisi

| Gereksinim / Kural | Tasarım ve Uygulama | Doğrulama Statüsü |
| :--- | :--- | :--- |
| **NO_RUN Kuralı** | Varsayılan backend `InertSystemdOperationsBackend` olarak tanımlanmıştır; hiçbir canlı çağrı yapılmaz. | `VERIFIED_MOCK` |
| **512 MiB Korunumu** | Varsayılan yürütme sınırı 512 MiB `RLIMIT_AS` olarak korunmuş; 1152 MiB adayı fail-closed engellenmiştir. | `VERIFIED_MOCK` |
| **1152 MiB Engellemesi** | `is_candidate_1152_active=True` veya memory >= 1152 MiB durumunda `SmokeSystemdBlockedError` fırlatılır. | `VERIFIED_MOCK` |
| **CPU Controller UNAVAILABLE** | Unprivileged ortamda CPU controller delege edilmediği için `UNAVAILABLE` bildirilmiştir. | `VERIFIED_MOCK` |
| **Tek Katı JSON & Trailing Bytes** | JSON sonrasındaki artık baytlar `TrailingBytesError` ile fail-closed 500'e eşlenir. | `VERIFIED_MOCK` |
| **Stdin / Stdout / Stderr Sınırları** | Bounded stdio akışında `None` kabul edilmez; stdin sayaç/tavan kontrolü yapılır; son 2048 bayt tanı ring buffer'da tutulur. | `VERIFIED_MOCK` |
| **Katı Cgroup Segment Doğrulaması** | Gevşek startswith/endswith kaldırılmış; katı ebeveyn (parent boundary) ve normalizasyon zorunlu tutulmuştur. | `VERIFIED_MOCK` |
| **StopUnit Kimlik Denetimi** | StopUnit yanıtında birim kimliği doğrulanmadan veya durum ara aşamada kaybolursa temizlik onaylanmaz. | `VERIFIED_MOCK` |
| **G7 Kapısı (İlk Hatada 2. POST Yok)** | İlk solve çağrısı hata alırsa veya temizlik kanıtlanamazsa sonraki istekler `SmokeSystemdSlotBlockedError` ile engellenir (`NO_RETRY`). | `VERIFIED_MOCK` |
| **Eşzamanlı İstek Engeli** | İlk slot doğrulanmış şekilde salınmadan ikinci bir istek alınamaz (`active_slot` koruması). | `VERIFIED_MOCK` |
| **Üretim Entegrasyon Yasağı** | Canlı Uvicorn ve `http_execution.py` yollarına bağlanmamıştır; production kodu değiştirilmemiştir. | `ISOLATED_PREPARATION` |
