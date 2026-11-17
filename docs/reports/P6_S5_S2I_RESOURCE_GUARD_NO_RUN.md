# P6/S5/S2-i — 1152 MiB Kaynak Muhafızı ve İki Katman İzolasyon Tasarımı (NO_RUN / REWORK)

**Kaynak:** Issue #211, PR #212 (`618507feb1a6ce402113b5ae91602f51994d1835`).  
**ChatGPT İncelemeleri:** [#6951711317](https://github.com/itopall/QIT/issues/211#issuecomment-6951711317), [#6951989803](https://github.com/itopall/QIT/issues/211#issuecomment-6951989803), [#6952362293](https://github.com/itopall/QIT/pull/212#issuecomment-6952362293).  
**Durum:** `NO_RUN / PREPARATION_ONLY_NOT_INTEGRATED / CANDIDATE_PREPARED_NOT_ACTIVE / NO_CONFIG_CHANGE / 108_RUN_NO_GO`.  
**Mevcut Yürütme Sınırı:** `RLIMIT_AS = 512 MiB` (Değiştirilmedi / Varsayılan Olarak Korunuyor).  
**Kanıt Sınıfı:** `AGENT_REPORTED / CI_UNVERIFIED` (Yalnızca ağsız saf birim ve mock testleri; gerçek izolasyon veya donanım kanıtı değildir).

---

## 1. Kapsam ve Değişiklik Sınırı

Bu çalışma, ChatGPT inceleme yorumundaki (#6952362293) S2I-01, S2I-02, S2I-03 ve S2I-04 bulgularını düzeltmeye yönelik **hedefli bir rework** sunar:

- **512 MiB sınırı varsayılan olarak korunmuştur:** `scripts/run_p6_s5_s2_two_run_smoke.py` içindeki `RLIMIT_AS_BYTES = 512 * 1024 * 1024` sabiti ve HTTP worker varsayılanı (`QIT_HTTP_SOLVER_MEMORY_MB = 512`) kesinlikle değiştirilmemiştir.
- **Canlı etkinleştirme YOKTUR (PREPARATION_ONLY_NOT_INTEGRATED):** Canlı sistemde veya sunucu başlatma yolunda 1152 MiB etkinleştirilmez; cgroup yazımı yapılmaz; gerçek alt-süreç, Uvicorn, HTTP veya çözücü çalıştırılmaz.
- **108-run ve Deneyler Dondurulmuştur:** 108 koşuluk pilot, QAOA, M3, H4.2 ve production yolları dondurulmuş durumdadır.

---

## 2. ChatGPT İnceleme Bulgularının Düzeltilmesi

### S2I-01: Güvenlik Muhafızı Gerçek Başlatma Yolunda Kullanılmıyor (Çözüldü - HIGH)
- **Sorun:** `worker_memory_mb` parametresi sunucu yoluna keyfi olarak geçirilebiliyor ve `rlimit_as_bytes` ile uyumsuzluk denetlenmeden alt-süreç açılabiliyordu.
- **Düzeltme:**
  - `start_isolated_smoke_uvicorn_server` fonksiyonuna işlem başlatılmadan önce çalışan **fail-closed** doğrulama kapısı eklendi.
  - `worker_memory_mb` ile `rlimit_as_bytes // MIB` uyuşmazlığı durumunda (örn. `rlimit_as_bytes=512MiB, worker_memory_mb=1152`) `SmokeGateError` fırlatılır; `subprocess.Popen` kesinlikle çağrılmaz.
  - 1152 MiB aday profili `PREPARATION_ONLY_NOT_INTEGRATED` olarak işaretlendiğinden, sunucu başlatma çağrısında 512 MiB dışındaki herhangi bir talep `Popen` çağrılmadan önce fail-closed olarak engellenir.
  - `validate_server_execution_guard` yardımcı fonksiyonu ile iki katman bellek senkronizasyonu güvenceye alındı.

### S2I-02: `killpg` Süreç Ağacı Temizlik Garantisi Sağlanmıyor (Düzeltildi - HIGH)
- **Sorun:** Lider süreç erken çıkmışsa (`proc.poll() is not None`) `killpg` çağrılmıyordu. Ayrıca HTTP worker `start_new_session=True` kullandığından Uvicorn PGID'sine sinyal göndermek worker torunlarını temizlemez.
- **Düzeltme ve Kısıtların Açıkça Belirtilmesi:**
  - **`cgroup isolation not implemented`:** Bu aşamada gerçek yaprak cgroup oluşturma veya cgroup üzerinden süreç sonlandırma uygulanmamıştır; yalnızca mimari plan seviyesindedir.
  - **`full descendant cleanup not proven`:** HTTP worker'ın kendi bağımsız oturumunda (`start_new_session=True`) çalışabilmesi sebebiyle, Uvicorn PGID'sine gönderilen `killpg` sinyalinin tüm torun süreçleri sonlandırdığı kanıtlanmamıştır ve garanti edilemez.
  - `finally` bloğu lider sürecin erken çıkmış olması durumunda bile süreç grubuna `SIGTERM` ve ardından `SIGKILL` gönderecek şekilde yeniden yapılandırıldı; `ProcessLookupError` güvenle bertaraf edilir.

### S2I-03: Onaysız Sayısal Limitler Onaylı Gibi Varsayılıyor (Düzeltildi - MEDIUM)
- **Sorun:** `build_candidate_smoke_profile()` fonksiyonunda `physical_memory_limit_mib=384`, `cpu_budget_seconds=10` ve `pids_max=8` değerleri kullanıcı onayı olmaksızın varsayılan parametre yapılmıştı; nesne `is_candidate_1152_active=True` olarak dönüyordu.
- **Düzeltme:**
  - Onaysız varsayılanlar kaldırıldı; `physical_memory_limit_mib`, `cpu_budget_seconds` ve `pids_max` parametreleri `None` varsayılanıyla **zorunlu açık girdi** haline getirildi. Açık değer verilmediğinde fail-closed `SmokeResourceGuardError` fırlatılır.
  - `unprivileged_scope_writable`, Linux çekirdeği `cgroup.kill` desteği (≥ 5.14) ve mevcut boş RAM (`mem_available_mib`) kontrolleri aday profil kapısına zorunlu şart olarak bağlandı.
  - Profil sonucu yanıltıcı `is_candidate_1152_active=True` yerine kesin olarak `is_candidate_1152_active=False`, `candidate_status="CANDIDATE_PREPARED_NOT_ACTIVE"` ve `is_execution_authorized=False` (PR #210 sözleşmesi) olarak etiketlendi; canlı cgroup/AS/CPU etkinleştirilmez.

### S2I-04: Test ve Kanıt Sınıfı (Düzeltildi - LOW)
- **Sorun:** Yalnızca tek bir başarı senaryosu mocklanmıştı; liderin erken ölümü, eşleşmeyen bellek reddi ve açık parametre zorunluluğu test edilmemişti.
- **Düzeltme:**
  - 11 yeni negatif ve uç durum mock testi eklendi:
    1. Bellek sınırı uyumsuzluğunda `Popen` öncesi fail-closed ret testi (`rlimit_as_bytes=512MiB, worker_memory_mb=1152`).
    2. Entegre edilmemiş 1152 başlatma girişiminde `Popen` öncesi ret testi.
    3. Zorunlu açık girdi eksikliklerinde (fiziksel bellek, CPU, pids) ret testleri.
    4. Unprivileged scope yazılamaz veya çekirdek < 5.14 durumunda ret testleri.
    5. Mevcut RAM yetersizliğinde ret testi.
    6. Lider erken çıkışında dahi `killpg(SIGTERM)` ve `killpg(SIGKILL)` tetiklenme testi.
    7. `os.killpg` `ProcessLookupError` ve `PermissionError` hata yönetimi testleri.
  - Kanıt sınıfı açıkça belirtildi: **174 passed test saf mock ve model doğrulamasıdır (`AGENT_REPORTED / CI_UNVERIFIED`); gerçek donanım/kaynak izolasyonu kanıtı değildir.**

---

## 3. Doğrulanan Host Kanıtları ve Mimari Çıkarımlar

Ubuntu host ortamında gerçekleştirilen salt-okunur ölçümlerle şu kanıtlar tespit edilmiştir:

| Alan | Ölçüm Değeri | Mimari Sonuç / Karar |
|---|---|---|
| **Fiziksel RAM** | `MemTotal: ~23.7 GiB`, `MemAvailable: ~6.13 GiB` | Host kapasitesi aday profili barındırmak için yeterlidir. |
| **Swap Durumu** | `SwapTotal: ~7.63 GiB`, `Used: ~7.61 GiB` (~%99.8 dolu) | Olası bir bellek taşmasında swap trashing riskini önlemek için cgroup seviyesinde `memory.swap.max = 0` zorunludur. |
| **CPU Çekirdekleri** | 20 mantıksal işlem birimi (Intel i7-13650HX) | Yeterli işlemci kapasitesi mevcuttur. |
| **cgroup v2 & Çekirdek** | `cgroup2fs`, Çekirdek `6.8.0-149-generic` (≥ 5.14) | Çekirdek düzeyinde `cgroup.kill` desteği tamdır. |
| **cgroup Delegasyonu** | `/sys/fs/cgroup/user.slice/cgroup.subtree_control`: `memory pids` | **`cpu` controller DELEGE EDİLMEMİŞTİR.** Unprivileged alanda `cpu.max` **UNAVAILABLE**'dır. |

---

## 4. Test ve Doğrulama Kanıtı

Worktree ortamında tamamen ağsız ve alt-süreçsiz birim testleri çalıştırılmıştır:
- `tests/test_p6_s5_s2i_resource_guard.py`: 22 passed
- `tests/test_p6_s5_s2h_resource_candidate.py`: 23 passed
- `tests/test_p6_s5_s2d_two_run_smoke.py`: 87 passed
- `tests/test_p6_s5_s2_http_runner.py`: 42 passed
- **Toplam:** **174 passed / 0 failed (1.33 s)**

> [!NOTE]
> Kanıt sınıfı: `AGENT_REPORTED / CI_UNVERIFIED`. GitHub Actions workflow çalıştırılmamıştır; canlı alt-süreç veya HTTP isteği gönderilmemiştir.

---

## 5. Korunan Sınırlar ve İnsan Karar Noktaları

1. **Varsayılan Limitler Değiştirilmedi:** 512 MiB RLIMIT_AS sabiti ve HTTP worker varsayılanı yürürlüktedir.
2. **108 Pilot ve Merge Yasak:** Gerçek 108 koşuluk pilot, canlı HTTP sunucusu veya solver çalıştırılmamıştır; ajan PR'ı merge etmez.
3. **Sıradaki Karar:** Bu PR'daki mock ve hazırlık kodlarının insan operatör tarafından incelenmesi. Sayısal kotalar (fiziksel bellek, CPU) ileride ayrı bir onaylı entegrasyon PR'ı ile belirlenecektir.
