# P6/S5/S2-l — Transient systemd Kullanıcı Servis Adaptörü, Bounded Stdio ve Doğrulanmış Cleanup Altyapısı (NO_RUN)

**Kaynak:** Issue #216, Issue #215 statik mimari kabul matrisi ve bağımsız incelemesi (`#6982190465`, `#6982410501`), PR #214 (`8b4411cc811237b9a26dec8bf270bf986c381890`).  
**Durum:** `NO_RUN / NO_CONFIG_CHANGE / 108_RUN_NO_GO / NO_MERGE / HOST_IMPLEMENTATION_UNVERIFIED / 1152_BLOCKED / 512_MIB_UNCHANGED`.  
**Mevcut Yürütme Sınırı:** `RLIMIT_AS = 512 MiB` (Değiştirilmedi / Varsayılan Olarak Korunuyor).  
**Kanıt Sınıfı:** `AGENT_REPORTED / CI_UNVERIFIED` (Tamamen ağsız, alt-süreçsiz, D-Bus'sız saf bellek mock testleri; gerçek donanım/cgroup yazımı, canlı systemd-run veya canlı HTTP sunucu kanıtı değildir).

---

## 1. Kapsam ve Dayanak

Issue #215 statik mimari incelemesi sonrasında; transient systemd kullanıcı servisi (`systemd-run --user`), sınırlı stdio veri akışı ve cgroup v2 tabanlı güvenli birim temizliği için Issue #216 kapsamında şu bileşenler geliştirilmiştir:

1. **İnert Sistem Operasyonları Protokolü ve Eylemsiz Varsayılan:**
   `qit_solver/smoke_systemd_adapter.py` içinde açık bağımlılık enjeksiyonlu `SystemdOperationsBackend` soyut arayüzü ve varsayılan eylemsiz `InertSystemdOperationsBackend` uygulanmıştır. Gerçek systemd, D-Bus, systemctl, systemd-run veya `/sys/fs/cgroup` çağrıları `SmokeSystemdExecutionBlockedError` ile reddedilir. Mevcut canlı üretim Uvicorn ve `http_execution.py` yürütme yoluna **bağlanmamıştır**.

2. **Statik Servis Sözleşmesi ve 512/1152 Sınır Kapısı:**
   `SystemdServiceContract` veri modeli ve `validate_systemd_service_contract` doğrulayıcısı oluşturulmuştur:
   - `Type=exec` yalnız execve başlangıcını gösterir (uygulama henüz hazır değildir).
   - `MemoryMax`, `MemorySwapMax=0`, `TasksMax`, `LimitAS=512 MiB`, `LimitCPU` (per-process), `KillMode=control-group`.
   - CPU controller unprivileged ortamda delege edilmemiştir (`UNAVAILABLE`).
   - 1152 MiB adayı kesinlikle `CANDIDATE_1152_BLOCKED` durumundadır; canlı aktivasyonu engellenmiştir.
   - Onaysız sayısal varsayılanlar otomatik olarak kabul edilmez.

3. **Sınırlı Stdio (Bounded Stdio) Modeli:**
   - Eşzamanlı stdin/stdout/stderr okuma/yazma, EOF ve zaman aşımı denetimi.
   - **Tek Katı JSON Yanıt Çerçevesi:** `parse_strict_single_json_frame` ile tam olarak tek bir sözlük JSON çerçevesi ayrıştırılır. JSON öncesi/sonrası fazlalık baytlar (`trailing bytes`) veya çoklu JSON yanıtları `TrailingBytesError` (HTTP 500 karşılığı) ile, bozuk JSON ise `InvalidJsonResponseError` ile fail-closed reddedilir.
   - **Stdout Limit+1 Aşımı:** Stdout tamponu yapılandırılan sınırı 1 bayt dahi aştığında (`limit + 1`) derhal `StdoutLimitExceededError` ile kesilir.
   - **Stderr 2048 Bayt Tanılama Ring Buffer:** Stderr toplam veri hacminden bağımsız olarak, son 2048 baytlık tanılama tamponu (`STDERR_DIAGNOSTIC_BUFFER_SIZE`) `collections.deque(maxlen=2048)` ile saklanır (örn. `b"MemoryError"` tespiti için).
   - Konuşulan 1 MiB stdin, 2 MiB stdout ve 64 KiB stderr tavanları `PROPOSED_CANDIDATE_UNAPPROVED` olarak işaretlenmiş; varsayılan yapılmamış, testlerde açık parametre olarak sınanmıştır.

4. **Birim Kimliği ve Yaşam Döngüsü Denetimi:**
   - Birim adı `^qit-solver-[a-zA-Z0-9_-]{8,64}\.service$` kanonik regexi ile doğrulanır; kabuk enjeksiyonu (`$`, `;`, `|` vb.) ve dizin geçişi (`..`, `/`) engellenir (`validate_unit_name`).
   - `systemd-run --wait` istemci çıkış kodu aldatmacasına karşı `verify_unit_exit_integrity` ile `ExecMainCode == "exited"`, `ExecMainStatus == 0` ve `Result == "success"` koşulları birlikte denetlenir; istemci 0 çıksa dahi OOM-kill veya sinyal durumları fail kabul edilir.
   - `--collect` seçeneğinin auto-GC yarışına yol açtığı ve birimin D-Bus üzerinden erken silinmesi durumunda temizliğin `CLEANUP_UNVERIFIED` sayıldığı modellenmiştir.
   - `systemctl reset-failed` komutunun GC garanti etmediği (`is_gc_guaranteed=False`), yalnızca başarısızlık bayrağını sıfırladığı açıkça kodlanmıştır.

5. **Hiyerarşik `cgroup.events populated=0` ile Doğrulanmış Temizlik:**
   - Yalnızca `ActiveState=inactive` veya `cgroup.procs==0` kontrolü yeterli kabul edilmez.
   - Hiyerarşik `cgroup.events populated=0` kanıtı, yetkili taban dizin altındaki sabit birim cgroup yolu (`AUTHORIZED_CGROUP_BASE`) ile eşleştirilerek doğrulanır.
   - Yaşayan torun süreçler (`populated=1`), bayat/uyumsuz cgroup yolu veya StopUnit başarısızlığında durum `CLEANUP_UNVERIFIED / NO_SLOT_RELEASE / NO_RETRY` olarak işaretlenir.

6. **İki-Koşuluk Slot ve Bütçe Yönetimi (`SystemdSlotManager`):**
   - En fazla 2 istek (G8).
   - İlk istekte herhangi bir hata (aşım, timeout, crash, doğrulanmamış temizlik) olması durumunda ikinci POST derhal engellenir (G7 kuralı: "İlk hatada ikinci POST yok").
   - Sağlık yoklaması yapılmaz (0 GET /health).
   - Dondurulmuş altın problem SHA-256 (`db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`) korunmuştur.

---

## 2. Test Sonuçları (Yalnız Ağsız / Saf Mock)

Geliştirilen test paketi `tests/test_p6_s5_s2l_systemd_adapter.py` tamamen ağsız, alt-süreçsiz ve saf mock tabanlıdır:

| Test Grubu | Test Sayısı | Durum | Açıklama |
| :--- | :--- | :--- | :--- |
| **Inert Backend Güvenlik Sözleşmesi** | 6 | PASS | NO_RUN altında tüm sistem, D-Bus, systemctl ve sysfs çağrıları engellenir. |
| **Statik Servis Sözleşmesi & 512/1152 Kapıları** | 10 | PASS | 1152 MiB adayı kesin BLOCKED; swap=0, kill-mode=control-group, CPU UNAVAILABLE, birim adı doğrulama. |
| **Sınırlı Stdio (Bounded Stdio) & JSON** | 10 | PASS | Katı tek JSON, trailing bytes ret, bozuk JSON ret, stdout limit+1 kesintisi, stderr 2048 ring buffer, timeout/cancel. |
| **Birim Kimliği, Exit Code & Auto-GC** | 3 | PASS | `systemd-run --wait` çıkış kodu aldatmacası engeli, auto-GC yarışı, reset-failed GC garantisizliği. |
| **Doğrulanmış Temizlik & Slot Yönetimi** | 7 | PASS | `cgroup.events populated=1` yaşayan torun engeli, bayat yol ret, StopUnit hata yönetimi, G7 ilk hatada 2. POST engeli, G8 max 2 istek bütçesi. |
| **Altın SHA Bütünlüğü** | 1 | PASS | G5 sabit problem hash korunumu. |
| **TOPLAM (Yeni)** | **37** | **PASS** | `AGENT_REPORTED / CI_UNVERIFIED` (0.08s) |
| **Regresyon Testleri (`s2j`, `s2i`, `s2h`)** | **78** | **PASS** | Eski mock testlerinde hiçbir regresyon veya bozulma yoktur (0.18s) |

---

## 3. Güvenlik ve Emniyet Matrisi

| Gereksinim / Kural | Tasarım ve Uygulama | Doğrulama Statüsü |
| :--- | :--- | :--- |
| **NO_RUN Kuralı** | Varsayılan backend `InertSystemdOperationsBackend` olarak tanımlanmıştır; hiçbir canlı çağrı yapılmaz. | `VERIFIED_MOCK` |
| **512 MiB Korunumu** | Varsayılan yürütme sınırı 512 MiB `RLIMIT_AS` olarak korunmuş; 1152 MiB adayı fail-closed engellenmiştir. | `VERIFIED_MOCK` |
| **1152 MiB Engellemesi** | `is_candidate_1152_active=True` veya memory >= 1152 MiB durumunda `SmokeSystemdBlockedError` fırlatılır. | `VERIFIED_MOCK` |
| **CPU Controller UNAVAILABLE** | Unprivileged ortamda CPU controller delege edilmediği için `UNAVAILABLE` bildirilmiştir. | `VERIFIED_MOCK` |
| **Tek Katı JSON & Trailing Bytes** | JSON sonrasındaki artık baytlar `TrailingBytesError` ile fail-closed 500'e eşlenir. | `VERIFIED_MOCK` |
| **Stderr 2048 Tanılama Tamponu** | Stderr hacminden bağımsız olarak son 2048 bayt tanı için ring buffer'da tutulur. | `VERIFIED_MOCK` |
| **Hiyerarşik Cleanup Doğrulaması** | `cgroup.events populated=0` yetkili birim cgroup yolu ile eşleşmeden slot salınmaz (`NO_SLOT_RELEASE`). | `VERIFIED_MOCK` |
| **G7 Kapısı (İlk Hatada 2. POST Yok)** | İlk solve çağrısı hata alırsa sonraki istekler `SmokeSystemdSlotBlockedError` ile engellenir (`NO_RETRY`). | `VERIFIED_MOCK` |
| **Üretim Entegrasyon Yasağı** | Canlı Uvicorn ve `http_execution.py` yollarına bağlanmamıştır; production kodu değiştirilmemiştir. | `ISOLATED_PREPARATION` |
