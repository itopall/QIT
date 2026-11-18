# P6/S5/S2-j — Smoke-Only cgroup v2 Güvenlik Adaptörü, Ortak Fail-Closed Kapı ve Ağsız Mock Testleri (NO_RUN)

**Kaynak:** Issue #213, PR #212 (`f1971fd94326687f879eb74b03dcbd19decc2bbc`).  
**Durum:** `NO_RUN / PREPARATION_ONLY_NOT_INTEGRATED / CANDIDATE_PREPARED_NOT_ACTIVE / NO_CONFIG_CHANGE / 108_RUN_NO_GO`.  
**Mevcut Yürütme Sınırı:** `RLIMIT_AS = 512 MiB` (Değiştirilmedi / Varsayılan Olarak Korunuyor).  
**Kanıt Sınıfı:** `AGENT_REPORTED / CI_UNVERIFIED` (Tamamen ağsız, alt-süreçsiz saf mock testleri; gerçek donanım/cgroup yazımı veya canlı süreç kanıtı değildir).

---

## 1. Kapsam ve Amaç

PR #212 sonrasında smoke Uvicorn sunucusu ve HTTP worker katmanları arasındaki kaynak yönetimini sağlamlaştırmak amacıyla Issue #213 kapsamında şu mimari bileşenler hazırlanmıştır:

1. **Tek, Açık ve Test Edilebilir Ortak Fail-Closed Bellek Kapısı:**
   `qit_solver/smoke_resource_guard.py` içindeki `validate_server_execution_guard` tek kanonik doğrulama kapısı yapılmış; `scripts/run_p6_s5_s2_two_run_smoke.py` içindeki yinelenen bellek kontrolü kaldırılarak doğrudan bu fonksiyona bağlanmıştır. 512 MiB varsayılanı korunmuş; Uvicorn–worker bellek uyuşmazlığı ve 1152 MiB canlı aktivasyon denemeleri `subprocess.Popen` öncesinde kesin olarak engellenmiştir.

2. **Smoke-Only cgroup v2 İzolasyon Adaptörü (Inert Adapter / Dependency Injection):**
   `qit_solver/smoke_cgroup_adapter.py` modülü tasarlanmıştır. Bu modül:
   - Ayrı yaprak cgroup (`leaf cgroup`),
   - Sert bellek tavanı (`memory.max`),
   - Swap kullanımının kesin olarak sıfırlanması (`memory.swap.max = 0`),
   - Süreç sayısı sınırı (`pids.max`),
   - Yetki ve denetleyici delegasyon denetimi (`memory`, `pids`),
   - Alt/torun süreçlerin otomatik kapsanması (`cgroup.procs` descendant containment),
   - Çekirdek atomik süreç ağacı sonlandırması (`cgroup.kill`, kernel ≥ 5.14),
   - İdempotent teardown ve fail-closed hata yönetimini içerir.

3. **NO_RUN ve Eylemsiz Backend Güvencesi:**
   Varsayılan backend `InertCgroupOperationsBackend` olarak tanımlanmıştır. Bu PR kapsamında hiçbir `/sys/fs/cgroup` yazma, `systemd-run`, canlı alt-süreç, HTTP veya çözücü çağrısı yapılmaz. Gerçek backend fonksiyonları otomatik olarak bağlanmaz.

4. **CPU Denetleyicisi ve Sayısal Kota Kısıtları:**
   Host incelemesinde unprivileged kullanıcı ortamında `cpu` controller delege edilmemiştir (`/sys/fs/cgroup/user.slice/cgroup.subtree_control` yalnızca `memory pids` barındırır). `cpu.max` kotası ASLA uygulanmış gibi gösterilmemiş; `UNAVAILABLE` olarak raporlanmıştır. CPU sınırlandırması için per-process `RLIMIT_CPU` ve duvar saati watchdog modeli (`SmokeProcessCpuWatchdog`) kullanılmıştır. Sayısal RAM (`384 MiB`), CPU (`10s`) ve pids (`8`) kotaları için onaysız varsayılanlar doğrudan kabul edilmez; zorunlu açık girdi talep edilir.

---

## 2. Mimari Bileşenler

### 2.1 Ortak Bellek Kapısı (`validate_server_execution_guard`)
- Uvicorn `RLIMIT_AS` (varsayılan 512 MiB) ile Worker `QIT_HTTP_SOLVER_MEMORY_MB` değerlerinin eşitliğini doğrular.
- 512 MiB dışındaki herhangi bir talepte veya 1152 MiB adayı başlatılmaya çalışıldığında `SmokeResourceGuardError` fırlatır (`PREPARATION_ONLY_NOT_INTEGRATED`).
- `start_isolated_smoke_uvicorn_server` başlatılmadan önce ilk adımda bu kapıyı çağırır; eşleşmeyen konfigürasyonda `subprocess.Popen` çağrılmadan süreç fail-closed olarak sonlanır.

### 2.2 Cgroup v2 Adaptörü (`SmokeCgroupV2Adapter`)
- **Bağımlılık Enjeksiyonu:** `CgroupOperationsBackend` soyut arayüzü sayesinde gerçek cgroup yazımı (`InertCgroupOperationsBackend`) tamamen engellenirken, testler için bellek-içi `MockCgroupOperationsBackend` enjekte edilebilir.
- **Descendant Containment:** Lider sürecin PID'si `cgroup.procs` içine eklendiğinde, Linux cgroup v2 semantiği gereği bu sürecin başlattığı tüm torun süreçler (ayrı PGID/session kullansalar dahi) aynı yaprak cgroup içine hapsedilir.
- **cgroup.kill ile Atomik Temizlik:** Lider erken çıksa veya torunlar yetim kalsa dahi, `cgroup.kill` dosyasına `1` yazılarak cgroup içindeki tüm süreçler atomik olarak sonlandırılır.
- **İdempotent Teardown:** Temizlik fonksiyonu arka arkaya birden fazla kez güvenle çağrılabilir; hata durumunda kısmi durum bırakılmaz.

### 2.3 İstek Bütçesi ve İlk Hata Sonrası İkinci POST Engeli (G7 Kuralı)
- İki koşuluk smoke planında ilk solve isteği başarısız olduğunda (çökme, HTTP 500, zaman aşımı vb.), G7 ön-kapısı gereği ikinci solve isteği (Adaptive LNS) kesinlikle gönderilmez (`BLOCKED_BY_PREVIOUS_FAILURE`).
- Çözüm öncesinde hiçbir `GET /health` isteği gönderilmez (0 GET); toplam solve istek sayısı en fazla 2 ile sınırlıdır (<= 2 POST).

### 2.4 Bağımsız İnceleme Bulguları ve Fail-Closed Düzeltmeleri (S2J-01 — S2J-06)
PR #214 üzerindeki bağımsız inceleme yorumları (#6979709015 ve #6980467927) doğrultusunda şu güvenlik sertleştirmeleri uygulanmıştır:

1. **S2J-01 (HIGH — Teardown Hata Gizleme Engeli ve İdempotent Retry):**
   - `SmokeCgroupV2Adapter.teardown()` içinde `kill()` ve `remove_cgroup_dir()` sırasında oluşan hatalar yutulmaz; hata varsa `is_torn_down = True` yapılmaz ve başarısızlık `SmokeCgroupTeardownError` ile fail-closed dışarı aktarılır.
   - Böylece temizlenmemiş leaf cgroup veya yaşayan süreç durumu "temizlendi" gibi gösterilmez ve sonraki idempotent retry çağrıları engellenmez.

2. **S2J-02 (HIGH — Non-Atomic Post-Popen Attach ve Gerçek Yol Koruması):**
   - `subprocess.Popen` sonrasında yapılan `cgroup_adapter.attach_pid` çağrısının süreç başlangıç importlarını ve ilk kaynak tahsislerini kapsayamayacağı (atomik pre-exec izolasyon sağlayamayacağı) açıkça modellenmiştir (`supports_atomic_pre_exec_isolation = False`).
   - Mock backend sentetik bellek-içi simülasyon (`is_simulation = True`) olarak etiketlenmiştir.

3. **S2J-03 (MEDIUM — Setup Sonrası Popen Öncesi Hatalarda Dış Try/Finally Kapsamı):**
   - Kurulumdan itibaren tüm akış dış `try ... finally` bloğu altına alınmıştır.
   - Ortam hazırlığı hatasında kurulmuş leaf cgroup anında temizlenir ve hata saydam şekilde yükseltilir.

4. **S2J-04 (MEDIUM — Cgroup Dizin Yolu Doğrulama ve Sentetik Mock Sınırı):**
   - `SmokeCgroupConfig` içinde `leaf_name` için katı doğrulama eklenmiştir (path traversal `..`, mutlak yollar `/`, `\\`, ayrıcılar ve geçersiz karakterler reddedilir; `SmokeCgroupPathValidationError`).
   - `parent_cgroup_path` mutlak olmak zorundadır ve `..` içeremez.
   - `MockCgroupOperationsBackend` açıkça sentetik simülasyon olarak sınıflandırılmıştır; host unprivileged ortamında `cpu` controller delegasyonu bulunmadığı (`UNAVAILABLE`) korunmuştur.

5. **S2J-05 (HIGH — Başarısız cgroup.kill Sonrasında Dizin Silme Yasağı ve Yaşayan Süreç Koruması):**
   - `SmokeCgroupV2Adapter.teardown()` içinde `kill()` başarısız olursa **asla `remove_cgroup_dir()` aşamasına geçilmez**; yaşayan süreç varken leaf silinmeye çalışılmaz (EBUSY önleme ve yaşayan süreç kanıt koruması).
   - `kill()` sonrasında `read_procs()` ile cgroup boşluğu doğrulanır; yaşayan PID tespit edilirse dizin silinmez ve `SmokeCgroupTeardownError` yükseltilir.
   - `MockCgroupOperationsBackend.remove_cgroup_dir` içinde yaprak cgroup'ta yaşayan PID varsa gerçek çekirdek semantiğine uygun olarak `OSError(EBUSY)` fırlatılır.
   - `dir_created` state takibi ile kısmi kurulumda sorumluluk durumu doğru tutulur.

6. **S2J-06 (HIGH — Mock Backend ile Gerçek Popen Başlatma Yolu Engeli):**
   - Üretim `start_isolated_smoke_uvicorn_server` fonksiyonu içine açık kapı konulmuştur: `cgroup_adapter` parametresi verildiğinde gerçek `subprocess.Popen` yoluna geçilmeden **koşulsuz fail-closed** olarak `SmokeCgroupExecutionBlockedError` fırlatılır (0 Popen çağrısı).
   - Mock backend verilerek gerçek bir Uvicorn sürecinin fiziksel cgroup koruması olmaksızın başlatılması kesin olarak engellenmiştir.
   - Cgroup yaprak ömür döngüsü testleri saf, alt-süreç ve soket açmayan `simulate_cgroup_server_lifecycle` simülatörüne taşınmıştır.

---

## 3. Test ve Doğrulama Kanıtı

Worktree ortamında tamamen ağsız, alt-süreçsiz saf birim ve mock testleri yürütülmüştür:

```bash
PYTHONPATH=. python3 -m pytest tests/test_p6_s5_s2j_cgroup_isolation.py \
    tests/test_p6_s5_s2i_resource_guard.py \
    tests/test_p6_s5_s2h_resource_candidate.py \
    tests/test_p6_s5_s2d_two_run_smoke.py \
    tests/test_p6_s5_s2_http_runner.py
```

### Sonuçlar
- `tests/test_p6_s5_s2j_cgroup_isolation.py`: 33 passed (+13 fail-closed / cgroup.kill koruması / mock Popen engeli / path validation mock testi)
- `tests/test_p6_s5_s2i_resource_guard.py`: 22 passed
- `tests/test_p6_s5_s2h_resource_candidate.py`: 23 passed
- `tests/test_p6_s5_s2d_two_run_smoke.py`: 87 passed
- `tests/test_p6_s5_s2_http_runner.py`: 42 passed
- **Toplam:** **207 passed / 0 failed (2.05 s)**

> [!NOTE]
> Kanıt sınıfı: `AGENT_REPORTED / CI_UNVERIFIED`.
> Canlı işletim sistemi cgroup yazımı, gerçek `systemd-run`, ağ soketleri veya harici HTTP çağrıları yapılmamıştır.

---

## 4. Değiştirilemez Sınırlar ve Operatör Karar Noktaları

1. **Varsayılan Limitler Korunmuştur:** Genel `qit_solver/http_execution.py` ve `scripts/run_p6_s5_s2_two_run_smoke.py` içindeki 512 MiB sanal bellek tavanı korunmuştur; 1152 MiB etkinleştirilmemiştir.
2. **NO_RUN Güvencesi:** Gerçek subprocess, systemd-run, cgroup yazımı, Uvicorn, HTTP veya çözücü çalıştırılmamıştır.
3. **108 Pilot ve Merge Yasağı:** 108 pilotu başlatılmamış, PR otomatik merge edilmemiştir.
4. **Sıradaki Adım:** Ayrı draft PR üzerinden insan operatör ve ChatGPT koordinatör incelemesi.
