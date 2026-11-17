# P6/S5/S2-i — 1152 MiB Kaynak Muhafızı ve İki Katman İzolasyon Tasarımı (NO_RUN)

**Kaynak:** Issue #211, PR #210 (`7bdd6558ec89f43f8870a5283c2974b6cfef46c2`).  
**ChatGPT İncelemeleri:** [#6951711317](https://github.com/itopall/QIT/issues/211#issuecomment-6951711317), [#6951989803](https://github.com/itopall/QIT/issues/211#issuecomment-6951989803).  
**Durum:** `NO_RUN / IMPLEMENTATION_PREPARED / NO_CONFIG_CHANGE / 108_RUN_NO_GO`.  
**Mevcut Yürütme Sınırı:** `RLIMIT_AS = 512 MiB` (Değiştirilmedi / Varsayılan Olarak Korunuyor).  

---

## 1. Kapsam ve Değişiklik Sınırı

Bu PR, 1152 MiB sanal bellek adayının Uvicorn ve HTTP worker katmanlarında güvenli uygulanmasına yönelik koruma kurallarını, cgroup v2 delegasyon kısıtlarını, CPU sınırlarını ve süreç ağacı temizlik mekanizmasını içeren **yalnız güvenlik kodu ve ağsız mock testleri** sunar.

- **512 MiB sınırı varsayılan olarak korunmuştur:** `scripts/run_p6_s5_s2_two_run_smoke.py` içindeki `RLIMIT_AS_BYTES = 512 * 1024 * 1024` ve HTTP worker varsayılanı (`QIT_HTTP_SOLVER_MEMORY_MB = 512`) değiştirilmemiştir.
- **Canlı etkinleştirme YOKTUR:** Canlı ortamda 1152 MiB etkinleştirilmez; cgroup yazımı yapılmaz; gerçek alt-süreç, Uvicorn, HTTP, OR-Tools veya çözücü çalıştırılmaz.
- **108-run ve Deneyler Dondurulmuştur:** 108 koşuluk pilot, QAOA, M3, H4.2 ve production yolları dondurulmuş durumdadır.

---

## 2. Doğrulanan Host Kanıtları ve Mimari Çıkarımlar

Ubuntu host ortamında gerçekleştirilen salt-okunur ölçümlerle şu kanıtlar tespit edilmiştir:

| Alan | Ölçüm Değeri | Mimari Sonuç / Karar |
|---|---|---|
| **Fiziksel RAM** | `MemTotal: ~23.7 GiB`, `MemAvailable: ~6.13 GiB` | Host kapasitesi aday profili barındırmak için yeterlidir. |
| **Swap Durumu** | `SwapTotal: ~7.63 GiB`, `Used: ~7.61 GiB` (~%99.8 dolu) | Olası bir bellek taşmasında swap trashing riskini önlemek için cgroup seviyesinde `memory.swap.max = 0` zorunludur. |
| **CPU Çekirdekleri** | 20 mantıksal işlem birimi (Intel i7-13650HX) | Yeterli işlemci kapasitesi mevcuttur. |
| **cgroup v2 & Çekirdek** | `cgroup2fs`, Çekirdek `6.8.0-149-generic` (≥ 5.14) | Çekirdek düzeyinde `cgroup.kill` desteği tamdır. |
| **cgroup Delegasyonu** | `/sys/fs/cgroup/user.slice/cgroup.subtree_control`: `memory pids` | **`cpu` controller DELEGE EDİLMEMİŞTİR.** Unprivileged alanda `cpu.max` **UNAVAILABLE**'dır. |

### Kritik Güvenlik Çıkarımları:
1. **CPU Kotası İddia Edilemez:** Unprivileged kullanıcı (`vest`, uid 1000) alanında `cpu` controller bulunmadığından cgroup `cpu.max` kotası uygulanamaz. Bu durum `CPU_CONTROLLER_UNAVAILABLE` olarak raporlanmalı ve asla sahte bir cgroup kotası varsayılmamalıdır.
2. **`RLIMIT_CPU` vs. Wall Watchdog:** `RLIMIT_CPU` süreç başına (per-process) tüketilen işlemci zamanıdır; grup CPU kotası değildir ve duvar saati değildir. Bu nedenle asılı kalma ve spin durumlarına karşı tek savunma hattı süreç grubu temizliği ve Python/asyncio duvar saati zaman aşımı bekçisidir (`wall_clock_watchdog`).
3. **Süreç Ağacı Temizliği (`killpg` + `cgroup.kill`):** Uvicorn alt-süreci `start_new_session=True` ile başlatılarak süreç grubu lideri yapılır. Kapanışta `os.killpg(proc.pid, signal.SIGTERM)` ve `SIGKILL` ile süreç grubu temizliği güvenceye alınır. Cgroup yaprak düğümü üzerinden ise `cgroup.kill` ile kaçak torun süreçler engellenir.

---

## 3. Eklenen / Güncellenen Bileşenler

1. **`qit_solver/smoke_resource_guard.py`:**
   - İki katman kaynak profili veri modeli (`SmokeExecutionProfile`, `HostCapacityEvidence`).
   - Varsayılan profil oluşturucu (`build_default_smoke_profile`): 512 MiB korumalı.
   - Aday profil oluşturucu (`build_candidate_smoke_profile`): Yalnızca açık operatör onayı (`operator_approved_resource_profile=True` ve `operator_authorized_run=True`), delege edilmiş bellek ve pids kanıtı ile üretilir; eksiklik durumunda sessiz devam etmez, fail-closed `SmokeResourceGuardError` fırlatır.
   - İki katman uyum doğrulayıcısı (`validate_two_layer_profile_synchronization`): Uvicorn ve worker katmanlarının tam eşleştiğini, swap=0 ve grup temizliği şartlarını denetler.
   - Linux çekirdeği `cgroup.kill` desteği tespiti (`is_kernel_cgroup_kill_supported`).
2. **`scripts/run_p6_s5_s2_two_run_smoke.py`:**
   - `start_isolated_smoke_uvicorn_server` fonksiyonuna `worker_memory_mb: Optional[int] = None` desteği eklendi (varsayılan 512 MiB korunur).
   - Uvicorn alt-sürecine `start_new_session=True` eklendi.
   - Uvicorn sonlandırma bloğuna `os.killpg(proc.pid, signal.SIGTERM)` ve `os.killpg(proc.pid, signal.SIGKILL)` ile süreç grubu temizliği eklendi.
3. **`tests/test_p6_s5_s2i_resource_guard.py`:**
   - Tamamen ağsız ve süreçsiz 11 yeni saf fonksiyon ve mock birim testi.
   - Varsayılan 512 MiB koruması, aday profil ön-kapı kontrolleri, iki katman uyumsuzluk tespiti, swap 0 zorunluluğu, CPU UNAVAILABLE tespiti ve Uvicorn `start_new_session` + `killpg` mock doğrulaması.

---

## 4. Test ve Doğrulama Kanıtı

Worktree ortamında ağsız birim testleri çalıştırılmış ve tüm testler başarıyla geçmiştir:
- `tests/test_p6_s5_s2i_resource_guard.py`: 11 passed
- `tests/test_p6_s5_s2h_resource_candidate.py`: 23 passed
- `tests/test_p6_s5_s2d_two_run_smoke.py`: 87 passed
- `tests/test_p6_s5_s2_http_runner.py`: 42 passed
- **Toplam:** 163 passed / 0 failed (1.26 s)

---

## 5. Sıradaki Ayrı İnsan Karar Noktaları

Bu PR, hazırlık kodu ve ağsız testleri içerir; hiçbir canlı kaynak ayarını değiştirmez. Sonraki olası adımlar için birbirinin yerine geçmeyen ayrı insan kararları gereklidir:
1. **Karar 1:** Bu hazırlık PR'ının incelenmesi ve insan operatör tarafından merge edilmesi (ajan merge etmez).
2. **Karar 2:** Host ölçüm sonuçlarına dayalı olarak kesin fiziksel RAM (`memory.max`) ve CPU (`RLIMIT_CPU`) sayısal kotalarının onaylanması (384 MiB ve 10s onaylı değildir).
3. **Karar 3:** Yalnız ayrı üçlü onay bayraklarıyla bir defalık iki istekli gerçek smoke deneyinin çalıştırılmasına açık izin verilmesi.
