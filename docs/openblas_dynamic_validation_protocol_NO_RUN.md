# Issue #155 — OpenBLAS Dinamik Doğrulama Protokolü (`NO_RUN` — Gelecekteki Onay Aday Planı)

> **DURUM: `NO_RUN` / `PREPARED_NOT_EXECUTED` / `AWAITING_EXPLICIT_HUMAN_APPROVAL`**
>
> Bu belge **çalıştırılmamış** bir gelecekteki doğrulama protokolüdür; Issue #155 kapanış görevinin yürütülen testi **değildir**. Bu görevde hiçbir gerçek worker, çözücü, alt-süreç, HTTP sunucusu, bellek probu, `systemd-run`, D-Bus veya cgroup işlemi **çalıştırılmamıştır**. Protokolün uygulanması için insan operatörün ayrı ve açık yürütme onayı zorunludur.

---

## 1. Kapsam, Yalıtım ve Kesin Yasaklar

- **Amaç:** Statik kod düzeltmeleri (`PR #156`, `PR #276` ve bu kapanış PR'ı) sonrasında klasik worker (`python -m qit_solver.http_worker`) ve sıfır-NumPy CP-SAT adaptörünün (`qit_solver._cp_sat_lite`) gerçek Linux `RLIMIT_AS` altında `libscipy_openblas64_` yükleyip yüklemediğini ve `HUNG_KILLED` asılması üretip üretmediğini sınırlı, tek seferlik, güvenli bir ölçümle doğrulamak.
- **Stage 1A Protokolünden Tam Ayrım:** Stage 1A'nın `systemd-run`, D-Bus, cgroup v2 yazma, host claim/ledger veya marker mekanizmaları bu protokolde **yeniden kullanılmaz**.
- **Ortam Yalıtımı:**
  - Yeni, izole bir git worktree (veya geçici disposable venv/konteyner) içinde çalıştırılır.
  - Korunan `/home/vest/QIT` ana çalışma ağacına dokunulmaz (`checkout`, `reset`, `clean`, `stash`, dosya değişikliği yasak).
  - Çalışan yerel pilot (`127.0.0.1:8000`) ve kullanıcı verileri kesinlikle etkilenmez; protokol HTTP sunucusu başlatmaz ve 8000 portuna bağlanmaz.
- **Kapsam Dışı:** `quantum_local`, `108` koşu, `1152 MiB` (`1152_BLOCKED`), QPU, yük testi ve otomatik yeniden deneme (`NO_RETRY`) kesinlikle kapsam dışındadır.

---

## 2. Somut Sayısal Deney Matrisi

### 2.1. Değişkenler
- **`RLIMIT_AS` sınırları (yalnız 2 değer):** `128 MiB` (`134217728` bayt) ve `512 MiB` (`536870912` bayt).
- **Ebeveyn `OPENBLAS_NUM_THREADS` değerleri (yalnız 2 değer):** `1` ve `4` (worker'ın kendi iç/dış thread-guard davranışını test etmek için ebeveyn ortamında açıkça verilir).
- **Test edilen iki dar hedef yol:**
  1. **`P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT`:** `python -m qit_solver.http_worker` süreç başlangıcı + paket/modül import yüzeyi + geçersiz/boş minimal stdin ile fail-closed JSON hata çıkışını birlikte sınar (çözücü motorunu çağırmaz, ancak yalnızca salt import değil, worker'ın başlangıç ve fail-closed giriş/çıkış döngüsünü de kapsar).
  2. **`P2_CPSAT_MINIMAL`:** `python -m qit_solver.http_worker` üzerinden kanonik `http_worker.run()` zarfı (`{"kind": "solve", "solver": "cp_sat", "problem": {...}, "cp_sat": {"time_limit": 2.0}}`) ile 2 görev / 2 kaynaklı tek deterministik sentetik `constrained_resource_allocation` problemi (`drop_enabled=False`).
- **Bellek Arena Tutarlılığı (`MALLOC_ARENA_MAX`):** Gelecekteki yürütme adaptörü, `qit_solver/http_execution.py` üretim yürütücüsüyle birebir hizalı olacak şekilde çocuk süreç ortamında **`MALLOC_ARENA_MAX=2`** tanımlar.

### 2.2. Hücre Matrisi (Toplam 8 Koşu, Tekrar = 1, İlk Başarısızlıkta DUR)

| Koşu ID | Hedef Yol | `RLIMIT_AS` | Ebeveyn `OPENBLAS_NUM_THREADS` | Beklenen İzinli Sonuç |
| :--- | :--- | :---: | :---: | :--- |
| `DYN-01` | `P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT` | `512 MiB` | `1` | `OK` (`openblas_maps_status == OBSERVED_ZERO`) |
| `DYN-02` | `P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT` | `512 MiB` | `4` | `OK` (`openblas_maps_status == OBSERVED_ZERO`) |
| `DYN-03` | `P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT` | `128 MiB` | `1` | `OK` veya fail-closed `RESOURCE_LIMIT` |
| `DYN-04` | `P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT` | `128 MiB` | `4` | `OK` veya fail-closed `RESOURCE_LIMIT` |
| `DYN-05` | `P2_CPSAT_MINIMAL` | `512 MiB` | `1` | `OK` (`VALID`, `openblas_maps_status == OBSERVED_ZERO`) |
| `DYN-06` | `P2_CPSAT_MINIMAL` | `512 MiB` | `4` | `OK` (`VALID`, `openblas_maps_status == OBSERVED_ZERO`) |
| `DYN-07` | `P2_CPSAT_MINIMAL` | `128 MiB` | `1` | `OK` veya fail-closed `RESOURCE_LIMIT` |
| `DYN-08` | `P2_CPSAT_MINIMAL` | `128 MiB` | `4` | `OK` veya fail-closed `RESOURCE_LIMIT` |

- **Fail-Fast / `NO_RETRY` Kuralı:** Herhangi bir koşuda `HUNG_KILLED`, `UNKNOWN`, `OPERATOR_ALERT / NO_NEXT_RUN`, `openblas_maps_status == OBSERVED_MATCH` veya residual child saptanırsa oturum **ilk başarısızlıkta derhal DURUR**. Otomatik yeniden deneme (`retry`) kesinlikle yapılmaz.

---

## 3. Dış Watchdog, Süre Sınırı ve Süreç Sahipliği Güvenlik Kuralı

1. **Ayrı Dış Watchdog ve Watchdog Ölümü Koruması (`PR_SET_PDEATHSIG`):**
   - Her koşu, hedef worker sürecinden ayrı bir üst gözetmen (watchdog) süreci tarafından `start_new_session=True` (kendine ait yeni `PGID = child.pid`) ile başlatılır; `RLIMIT_AS` yalnızca hedef worker alt-sürecine uygulanır, watchdog sürecine uygulanmaz.
   - Watchdog sürecinin kendisi `SIGKILL`/OOM/çökme ile ölürse ayrılmış hedef sürecin yetim (orphan) kalarak yerel pilotu etkilemesini önlemek için, gelecekteki gerçek yürütme adaptörü çocuk süreçte `exec` öncesi **`prctl(PR_SET_PDEATHSIG, SIGKILL)`** ve hemen ardından **`getppid() != expected_ppid`** yarış kontrolünü zorunlu kılar (`pdeathsig_configured == true`). Bu koruma kurulamazsa koşu fail-closed **`UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`** olur.
2. **Kesin Süre Sınırları:**
   - Koşu başına sert duvar saati sınırı: **`10.0 s`** (`P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT`) ve **`15.0 s`** (`P2_CPSAT_MINIMAL`).
   - Tüm 8 koşuluk oturum için toplam üst sınır: **`120.0 s`**.
3. **PID / PGID Sahiplik Doğrulaması ve Reap-Öncesi `/proc` Kuralı (Fail-Closed Sinyal Yasağı):**
   - Süreç başlatıldığı anda ve **reap (`wait`/`communicate`) çağrısından önce** (`proc_stat_read_before_reap == true`; veya Linux `pidfd_open()` / `waitid(WNOWAIT)` ile) `/proc/<pid>/stat` üzerinden `pid`, `pgid` ve `starttime` (alan 22) kaydedilir.
   - `/proc/<pid>/stat` ayrıştırması, `comm` (alan 2) içindeki olası boşluk veya parantez karakterlerine karşı **son `)` karakterinden** (`rfind(')')`) sonraki alanlardan yapılır.
   - Zaman aşımı veya temizlikte `SIGTERM` / `SIGKILL` göndermeden **önce** `/proc/<pid>/stat` tekrar okunarak `pgid == pid` ve `starttime` eşleşmesi doğrulanır (PID yeniden kullanımı koruması).
   - **Sahiplik belirsizse veya doğrulanamazsa sinyal GÖNDERİLMEZ** (ilgisiz süreçleri sonlandırma riskine karşı fail-closed). Bu durumda koşu derhal **`UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`** durumuna alınır, kalan matris iptal edilir (`NO_RETRY`) ve gözlenen `pid`/`pgid`/`starttime` bilgileri insan operatör incelemesi için kaydedilir.
   - Yalnız sahipliği kesin doğrulanan süreç grubuna (`os.killpg(pgid, SIGTERM)` → `0.5 s` bekleme → `os.killpg(pgid, SIGKILL)`) sinyal gönderilir.
4. **Residual Child Kontrolü, PGID Kaçış Sınırı ve Zorunlu Durdurma:**
   - Her koşu bitiminde (reap sonrası) `pgid` altında yaşayan süreç kalmadığı (`/proc/*/stat` taraması ile `pgid` eşleşmesi = 0) doğrulanır ve kaydedilir.
   - **Bilinen PGID Kaçış Sınırı:** Bu protokol Stage 1A cgroup/systemd kullanmadığından, bir torun (grandchild) süreç kendi içinde `setsid()` veya `setpgid()` çağırarak başka bir PGID'e geçerse salt `pgid == target_pgid` taraması onu göremez. Gelecekteki yürütme adaptörü mümkünse `PR_SET_CHILD_SUBREAPER` ile desteklenir ve bu sınır kanıt raporunda açıkça taşınır.
   - Olası canlı residual süreç saptanırsa (veya yokluğu kesin doğrulanamazsa) koşu derhal **`UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`** olarak işaretlenir, oturum hemen durdurulur ve insan operatör müdahalesi ile ayrı yeni onay olmadan bir sonraki koşu başlatılmaz.

---

## 4. Zorunlu Sonuç Durum Sözleşmesi (4 Ayrık Durum)

| Durum | Kesin Tanım |
| :--- | :--- |
| **`OK`** | Süreç zaman aşımına uğramadan çıktı; beklenen geçerli JSON yanıtı (`P1` için kontrollü fail-closed JSON hata çıkışı, `P2` için `http_worker.py` kanonik zarfına uygun `status=="ok"` + iç nesnede `result.validation_status=="VALID"`) alındı; `pgid_ownership_verified == true`; `residual_children_count == 0`. *(Not: `OK` tek başına OpenBLAS yokluğunu kanıtlamaz; bunun için ayrıca `openblas_maps_status == OBSERVED_ZERO` gerekir.)* |
| **`RESOURCE_LIMIT`** | Süreç zaman aşımına uğramadan fail-closed sonlandı ve açık, vaka duyarsız + bağlam geçerli bellek sınırı kanıtı (`memoryerror`, `enomem`, `[errno 12]`, `failed to map segment`, `cannot allocate memory`, `out of memory`, `std::bad_alloc` — ilgisiz `WARNING:`/`UserWarning:`/`INFO:`/`DEBUG:` satırları hariç — veya worker `kind=="resource_limit"`) gözlendi; `residual_children_count == 0`. *(Not: Bu durumda kütüphane izi eksik/kesikse `openblas_maps_status` zorunlu olarak `NOT_OBSERVED` yazılır; asla `0` eşleşme olarak sunulmaz.)* |
| **`HUNG_KILLED`** | Süreç sert watchdog süre sınırını (`10s`/`15s`) aştı ve sahipliği doğrulanmış dış watchdog tarafından sonlandırıldı (asılma göstergesi → derhal DUR, `NO_RETRY`). |
| **`UNKNOWN`** *(gerekirse `UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`)* | Yukarıdaki üç sınıfa girmeyen beklenmedik çökme, bozuk/eksik JSON, doğrulanamayan PID/PGID sahipliği (sinyal gönderilmeden) veya canlı/belirsiz residual süreç durumu (fail-closed → derhal DUR, `OPERATOR_ALERT`, `NO_NEXT_RUN`). |

---

## 5. Kütüphane Haritalama Gözlemlenebilirliği ve Kanıt Sınırları

### 5.1. `/proc/<pid>/maps` ve `LD_DEBUG=libs` Kapsam Sınırı
- **`/proc/<pid>/maps` sınırı:** `/proc/<pid>/maps` yalnızca sürecin canlı olduğu örnekleme anındaki bellek haritasını gösterir. Hızlı çıkan veya `RLIMIT_AS` altında erken sonlanan bir süreçte dış gözetmen `/proc/<pid>/maps` okuyamadan süreç sonlanabilir; bu durum **gözlem yokluğudur (`NOT_OBSERVED`)**, "0 eşleşme" değildir.
- **`LD_DEBUG=libs` kapsamı, dosya adlandırması, boyut sınırı ve nesnel tamlık ölçütü:**
  - Koşu başına izole geçici alt dizinde `LD_DEBUG=libs` ve `LD_DEBUG_OUTPUT=<run_dir>/ld_debug.log` kullanılır. glibc dinamik bağlayıcısı (`ld-linux`) çıktıyı her süreç için **`<run_dir>/ld_debug.log.<pid>`** biçiminde yazar.
  - Yürütücü `<run_dir>/ld_debug.log.<worker_pid>` dosyasını ve koşu sırasında doğabilecek tüm alt-süreçlerin kanonik pozitif sayısal `.PID` sonekli **`<run_dir>/ld_debug.log.<child_pid>`** dosyalarının tamamını tarar ve koşu bitiminde izole geçici dizini temizler.
  - **Beklenmedik Dosya Adı Politikası (Fail-Closed):** `<run_dir>` içinde `ld_debug.log` önekiyle başlayan ancak geçerli `<run_dir>/ld_debug.log.<pozitif_pid>` biçimine uymayan herhangi bir dosya (örneğin soneksiz `ld_debug.log`, boş sonekli `ld_debug.log.`, sayısal olmayan sonekli `ld_debug.log.abc` / `ld_debug.log.20002.tmp`, sıfır/başında sıfır bulunan `ld_debug.log.0` / `ld_debug.log.01` veya `ld_debug.log_extra`) saptanırsa koşu izi **fail-closed olarak `openblas_trace_complete = false` ve `openblas_maps_status = "NOT_OBSERVED"`** sınıflandırılır (asla yok sayılmaz ve `OBSERVED_ZERO` sayılmaz).
  - **Boyut ve Kesinti Sınırı (Koşu Toplamı):** Koşu başına **`16 MiB`** (`16777216` bayt) üst sınırı, ilgili koşudaki **tüm `<run_dir>/ld_debug.log.<pid>` dosyalarının (worker + tüm gözlenen çocuk `.PID` dosyaları) kümülatif toplam baytına** uygulanır; herhangi bir dosyanın boş kalması, kesilmesi (`truncated`) veya toplam boyutun `16 MiB`'ı aşması halinde tüm koşu izi **kesinlikle `openblas_trace_complete = false` ve `openblas_maps_status = "NOT_OBSERVED"`** olur (asla `0` sayılmaz).
  - **Nesnel Tamlık Ölçütü (`openblas_trace_complete == true`):**
    1. **Normal çıkış (`OK`):** `<run_dir>/ld_debug.log.<worker_pid>` (ve varsa gözlenen tüm `<run_dir>/ld_debug.log.<child_pid>` dosyaları) mevcut, boş değil, koşu toplamı `<= 16 MiB` ile kesilmemiş ve her biri glibc kapanış olayı **`calling fini:`** içeriyor olmalıdır. *(Yalnızca `transferring control:` başlangıç bağlamasını gösterir, çalışma zamanı `dlopen()` çağrılarını kanıtlamaz.)*
    2. **Erken `128 MiB` `RESOURCE_LIMIT` çıkışı:** Süreç erken `ENOMEM`/`RLIMIT_AS` ile `calling fini:` yazamadan sonlandıysa, iz **yalnızca** `<run_dir>/ld_debug.log.<worker_pid>` **ve gözlenen her `<run_dir>/ld_debug.log.<child_pid>`** dosyasının ayrı ayrı boş olmaması, koşu toplam `16 MiB` tavanı içinde kesilmemiş olması **ve her birinin bağımsız olarak** ya kendi `calling fini:` kapanışını ya da kendi dinamik bağlayıcı yükleme akışı (`calling init:` / `find library=` / `file=`) ile birlikte açık `failed to map segment` / `cannot allocate memory` / `ENOMEM` bağlayıcı hatasını kaydetmesi durumunda `ENOMEM_WITH_BINDER_INIT_AND_NO_TRUNCATION` olayıyla tam kabul edilebilir. **Tek worker `ENOMEM` izi, eksik veya tamamlanmamış bir çocuk `.PID` izini asla aklayamaz ve `OBSERVED_ZERO` saydıramaz.** Herhangi bir gözlenen dosyada bu nesnel kayıt yoksa iz **daima `NOT_OBSERVED`** kalır ve `OPENBLAS_RUNTIME_RESOLUTION = RESOLVED` kesinlikle yasaktır.
  - **Gözlemlenebilirlik Sınırları (Statik Bağlama ve Çocuk/Torun PID Sınırı):** Statik olarak bağlanmış kodu kapsamaz (OpenBLAS/NumPy/SciPy Linux tekerleklerinde dinamik `.so` olarak yüklendiğinden `LD_DEBUG=libs` ile yakalanır). Ayrıca glibc `ld-linux`, `<run_dir>/ld_debug.log.<pid>` dosyasını yalnızca `LD_DEBUG`/`LD_DEBUG_OUTPUT` ortam değişkenlerini koruyarak dinamik bağlantılı bir ikiliye `execve()` yapan süreçler için oluşturur; `execve()` yapmadan yalnızca `fork()` yapan, ortam değişkenlerini temizleyen (`unset`/`clearenv`) veya `SIGKILL`/erken ölüm nedeniyle `ld-linux` tamponu yazılmadan sonlanan çocuk/torun süreçler `.PID` dosyası bırakmaz. Dolayısıyla `<run_dir>` içinde ek `.PID` dosyası görülmemesi, çocuk/torun süreç doğmadığını tek başına **kanıtlamaz**; eksik/kesik izler zorunlu olarak `NOT_OBSERVED` sınıflandırılır.
- **Sıfır Sayma Yasağı:** Ölçülemeyen veya eksik kalan hiçbir kütüphane/bellek izi `0` olarak yazılmaz:
  - `openblas_maps_status`: **`"OBSERVED_ZERO"` | `"OBSERVED_MATCH"` | `"NOT_OBSERVED"`**
  - `openblas_maps_match_count`: `OBSERVED_ZERO` için `0`, `OBSERVED_MATCH` için `>= 1`, `NOT_OBSERVED` için **`null`** (asla `0` değil).
  - `openblas_trace_source`: `"ld_debug_libs_verified" | "proc_maps_verified" | "none"`
  - `openblas_trace_complete`: `bool` (`false` ise `openblas_maps_status` zorunlu olarak `"NOT_OBSERVED"` olur).

### 5.2. Toplanacak Zorunlu Kanıt ve Telemetri Alanları
Her onaylı yürütme tek bir zaman damgalı JSON rapor dosyasına (hassas veri, token veya kişisel bilgi olmadan) şu alanları yazar:
- **Ortam ve Sürüm İzleri:** `git_head_sha`, `python_version`, `platform`, `glibc_version`, `ortools_version`, `numpy_version` (kuruluysa, yalnızca metadata), `scipy_version` (kuruluysa, yalnızca metadata).
- **Koşu Parametreleri:** `run_id`, `target_path`, `rlimit_as_bytes`, `parent_openblas_num_threads`, `watchdog_timeout_seconds`.
- **Çalışma ve Bellek İzleri:** `wall_seconds`, `exit_code`, `signal`, `classification` (`OK | RESOURCE_LIMIT | HUNG_KILLED | UNKNOWN`), `operator_alert` (`bool`), `no_next_run` (`bool`), `/proc/<pid>/status` kaynaklı `VmPeak_kB`, `VmSize_kB`, `VmRSS_kB` (okunamadıysa `null` + `vm_metrics_status: "NOT_OBSERVED"`).
- **Haritalanan Kütüphane İzleri:** `openblas_maps_status`, `openblas_maps_match_count`, `openblas_trace_source`, `openblas_trace_complete`, `matched_libraries` (`libscipy_openblas`, `libopenblas`, `libblas`, `numpy`, `scipy`, `pandas` eşleşmeleri; `NOT_OBSERVED` durumunda `null`).
- **Bütünlük ve Temizlik:** `stdout_sha256`, `stderr_sha256`, `stderr_tail_redacted` (yerel ev dizinleri `/home/<user>`, `/Users/<user>`, `C:\Users\<user>`, `/root/...`, `user=`/`username=` kullanıcı adları, Bearer/API/GitHub/AWS anahtarları ve parola/token çiftleri gerçek redaksiyonla maskelenmiş ve doğrulayıcı tarafından simetrik denetlenmiş, en fazla 1024 bayt), `pdeathsig_configured` (`bool`), `proc_stat_read_before_reap` (`bool`), `malloc_arena_max` (zorunlu tam sayı `2`; `bool`, eksik veya farklı değer fail-closed `REJECTED_FAIL_CLOSED`), `pgid_ownership_verified` (`bool`), `residual_children_count` (`int | null`; doğrulanamadıysa `null` + `OPERATOR_ALERT`).

---

## 6. Katı Karar Kapısı (`OPENBLAS_RUNTIME_RESOLUTION` Geçiş Kriteri)

Dinamik protokol insan onayıyla yürütüldükten sonra `OPENBLAS_RUNTIME_RESOLUTION` **yalnızca** aşağıdaki koşulların **tümü eksiksiz** sağlanırsa `RESOLVED` olarak önerilebilir:

1. `DYN-01`..`DYN-08` koşularında `HUNG_KILLED = 0`, `UNKNOWN = 0`, `operator_alert = false` ve `no_next_run = false`.
2. **Tüm 8 koşuda** `openblas_trace_complete == true` ve `openblas_maps_status == "OBSERVED_ZERO"` (`openblas_maps_match_count == 0`). Herhangi bir koşuda (özellikle `128 MiB` `RESOURCE_LIMIT` sırasında) `openblas_maps_status == "NOT_OBSERVED"` oluşursa OpenBLAS yokluğu **kanıtlanmış sayılmaz** ve statü `NOT_RESOLVED` kalır.
3. `512 MiB` koşularının tamamı (`DYN-01`, `DYN-02`, `DYN-05`, `DYN-06`) `OK`.
4. `128 MiB` koşularının tamamı (`DYN-03`, `DYN-04`, `DYN-07`, `DYN-08`) `OK` veya fail-closed `RESOURCE_LIMIT` (asılma yok, doğrulanmış `OBSERVED_ZERO` izi ile).
5. Tüm koşularda `pgid_ownership_verified == true` ve `residual_children_count == 0`.

Herhangi bir koşul sağlanmazsa (veya tek bir `NOT_OBSERVED` bile varsa) statü `NOT_RESOLVED` kalır ve Issue #155 kapatılmaz.

---

## 7. Gerçek Dinamik Doğrulama İçin Gereken Tek Açık İnsan Kararı

Aşağıdaki tek karar insan operatör tarafından açıkça verilmedikçe bu protokol **çalıştırılmaz**:

> **İnsan Operatör Kararı (Onay / Ret):**
> *"İzole disposable worktree/ortamda, çalışan yerel pilota dokunmadan, Stage 1A cgroup/systemd/ledger kullanmadan ve ilk başarısızlıkta duracak (`NO_RETRY`) şekilde `docs/openblas_dynamic_validation_protocol_NO_RUN.md` içindeki 8 koşuluk (`128/512 MiB`, `OPENBLAS_NUM_THREADS=1/4`) dinamik doğrulama protokolünün çalıştırılmasını **ONAYLIYORUM / REDDEDİYORUM**."*
