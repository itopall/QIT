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
  1. **`P1_IMPORT_ONLY`:** `python -m qit_solver.http_worker` import yüzeyi + geçersiz/boş minimal stdin ile fail-closed çıkış (çözücü motorunu çağırmadan yalnızca worker açılış import haritası).
  2. **`P2_CPSAT_MINIMAL`:** `python -m qit_solver.http_worker` üzerinden 2 görev / 2 kaynaklı tek deterministik sentetik `constrained_resource_allocation` problemi (`solver="cp_sat"`, `drop_enabled=False`, `time_limit=2.0`).

### 2.2. Hücre Matrisi (Toplam 8 Koşu, Tekrar = 1, İlk Başarısızlıkta DUR)

| Koşu ID | Hedef Yol | `RLIMIT_AS` | Ebeveyn `OPENBLAS_NUM_THREADS` | Beklenen İzinli Sonuç |
| :--- | :--- | :---: | :---: | :--- |
| `DYN-01` | `P1_IMPORT_ONLY` | `512 MiB` | `1` | `OK` (0 OpenBLAS haritası) |
| `DYN-02` | `P1_IMPORT_ONLY` | `512 MiB` | `4` | `OK` (0 OpenBLAS haritası) |
| `DYN-03` | `P1_IMPORT_ONLY` | `128 MiB` | `1` | `OK` veya fail-closed `RESOURCE_LIMIT` |
| `DYN-04` | `P1_IMPORT_ONLY` | `128 MiB` | `4` | `OK` veya fail-closed `RESOURCE_LIMIT` |
| `DYN-05` | `P2_CPSAT_MINIMAL` | `512 MiB` | `1` | `OK` (`VALID`, 0 OpenBLAS haritası) |
| `DYN-06` | `P2_CPSAT_MINIMAL` | `512 MiB` | `4` | `OK` (`VALID`, 0 OpenBLAS haritası) |
| `DYN-07` | `P2_CPSAT_MINIMAL` | `128 MiB` | `1` | `OK` veya fail-closed `RESOURCE_LIMIT` |
| `DYN-08` | `P2_CPSAT_MINIMAL` | `128 MiB` | `4` | `OK` veya fail-closed `RESOURCE_LIMIT` |

- **Fail-Fast / `NO_RETRY` Kuralı:** Herhangi bir koşuda `HUNG_KILLED`, `UNKNOWN`, `libscipy_openblas64_` haritalama tespiti veya residual child saptanırsa oturum **ilk başarısızlıkta derhal DURUR**. Otomatik yeniden deneme (`retry`) kesinlikle yapılmaz.

---

## 3. Dış Watchdog, Süre Sınırı ve Süreç Sahipliği Kontrolü

1. **Ayrı Dış Watchdog:** Her koşu, hedef worker sürecinden ayrı bir üst gözetmen (watchdog) süreci tarafından `start_new_session=True` (kendine ait yeni `PGID = child.pid`) ile başlatılır.
2. **Kesin Süre Sınırları:**
   - Koşu başına sert duvar saati sınırı: **`15.0 s`** (`P1_IMPORT_ONLY` için `10.0 s`, `P2_CPSAT_MINIMAL` için `15.0 s`).
   - Tüm 8 koşuluk oturum için toplam üst sınır: **`120.0 s`**.
3. **PID / PGID Sahiplik Doğrulaması:**
   - Süreç başlatıldığı anda `/proc/<pid>/stat` üzerinden `pid`, `pgid` ve `starttime` (field 22) kaydedilir.
   - Zaman aşımı veya temizlikte `SIGTERM` / `SIGKILL` göndermeden **önce** `/proc/<pid>/stat` tekrar okunarak `pgid == pid` ve `starttime` eşleşmesi doğrulanır (PID reuse koruması).
   - Yalnız sahipliği doğrulanan süreç grubuna (`os.killpg(pgid, SIGTERM)` → `0.5 s` bekleme → `os.killpg(pgid, SIGKILL)`) sinyal gönderilir.
4. **Residual Child Kontrolü:**
   - Her koşu bitiminde `pgid` altında yaşayan süreç kalmadığı (`/proc/*/stat` taraması ile `pgid` eşleşmesi = 0) doğrulanır ve kaydedilir.
   - Residual süreç kalırsa koşu durumu `UNKNOWN` olarak işaretlenir ve oturum derhal durdurulur.

---

## 4. Zorunlu Sonuç Durum Sözleşmesi (4 Ayrık Durum)

| Durum | Kesin Tanım |
| :--- | :--- |
| **`OK`** | Süreç zaman aşımına uğramadan çıktı; beklenen geçerli JSON yanıtı (`P1` için kontrollü hata/çıkış, `P2` için `status=="ok"` + `validation_status=="VALID"`) alındı; 0 OpenBLAS kütüphane haritası; 0 residual child. |
| **`RESOURCE_LIMIT`** | Süreç zaman aşımına uğramadan fail-closed sonlandı ve açık bellek sınırı kanıtı (`MemoryError`, `ENOMEM`, `failed to map segment`, `Cannot allocate memory`, `std::bad_alloc` veya worker `kind=="resource_limit"`) gözlendi; 0 residual child. |
| **`HUNG_KILLED`** | Süreç sert watchdog süre sınırını (`10s`/`15s`) aştı ve dış watchdog tarafından sonlandırıldı. (OpenBLAS veya alt-süreç kilitlenmesi göstergesi → derhal DUR). |
| **`UNKNOWN`** | Yukarıdaki üç sınıfa girmeyen beklenmedik çökme, bozuk/eksik JSON, doğrulanamayan PID/PGID sahipliği veya temizlenemeyen residual child durumu (fail-closed → derhal DUR). |

---

## 5. Toplanacak Zorunlu Kanıt ve Telemetri Alanları

Her onaylı yürütme tek bir zaman damgalı JSON rapor dosyasına (hassas veri, token veya kişisel bilgi olmadan) aşağıdaki alanları yazar:

- **Ortam ve Sürüm İzleri:** `git_head_sha`, `python_version`, `platform`, `glibc_version`, `ortools_version`, `numpy_version` (kuruluysa, yalnızca metadata), `scipy_version` (kuruluysa, yalnızca metadata).
- **Koşu Parametreleri:** `run_id`, `target_path`, `rlimit_as_bytes`, `parent_openblas_num_threads`, `watchdog_timeout_seconds`.
- **Çalışma ve Bellek İzleri:** `wall_seconds`, `exit_code`, `signal`, `classification` (`OK | RESOURCE_LIMIT | HUNG_KILLED | UNKNOWN`), `/proc/<pid>/status` kaynaklı `VmPeak_kB`, `VmSize_kB`, `VmRSS_kB` (okunabildiyse; erken çıkışta `NOT_OBSERVED` olarak açıkça işaretlenir).
- **Haritalanan Kütüphane İzleri:** Süreç çıkışından hemen önce (veya `LD_DEBUG=libs` / `/proc/<pid>/maps` yakalamasıyla) `libscipy_openblas`, `libopenblas`, `libblas`, `numpy`, `scipy`, `pandas` eşleşme listesi ve eşleşme sayısı.
- **Bütünlük ve Temizlik:** `stdout_sha256`, `stderr_sha256`, `stderr_tail_redacted` (en fazla 1024 bayt), `pgid_ownership_verified` (`bool`), `residual_children_count` (`int`).

---

## 6. Karar Kapısı (`OPENBLAS_RUNTIME_RESOLUTION` Geçiş Kriteri)

Dinamik protokol insan onayıyla yürütüldükten sonra `OPENBLAS_RUNTIME_RESOLUTION` yalnızca şu koşulların **tümü** sağlanırsa `RESOLVED` olarak önerilebilir:

1. `DYN-01`..`DYN-08` koşularında `HUNG_KILLED = 0` ve `UNKNOWN = 0`.
2. Tüm `P1_IMPORT_ONLY` ve `P2_CPSAT_MINIMAL` koşularında `libscipy_openblas` / `libopenblas` eşleşme sayısı = `0`.
3. `512 MiB` koşularının tamamı (`DYN-01`, `DYN-02`, `DYN-05`, `DYN-06`) `OK`.
4. `128 MiB` koşularının tamamı (`DYN-03`, `DYN-04`, `DYN-07`, `DYN-08`) `OK` veya fail-closed `RESOURCE_LIMIT` (asılma yok).
5. Tüm koşularda `residual_children_count == 0` ve `pgid_ownership_verified == True`.

Herhangi bir koşul sağlanmazsa statü `NOT_RESOLVED` kalır ve Issue #155 kapatılmaz.

---

## 7. Gerçek Dinamik Doğrulama İçin Gereken Tek Açık İnsan Kararı

Aşağıdaki tek karar insan operatör tarafından açıkça verilmedikçe bu protokol **çalıştırılmaz**:

> **İnsan Operatör Kararı (Onay / Ret):**
> *"İzole disposable worktree/ortamda, çalışan yerel pilota dokunmadan, Stage 1A cgroup/systemd/ledger kullanmadan ve ilk başarısızlıkta duracak (`NO_RETRY`) şekilde `docs/openblas_dynamic_validation_protocol_NO_RUN.md` içindeki 8 koşuluk (`128/512 MiB`, `OPENBLAS_NUM_THREADS=1/4`) dinamik doğrulama protokolünün çalıştırılmasını **ONAYLIYORUM / REDDEDİYORUM**."*
