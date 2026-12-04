# [P4/S3] HTTP Worker Güvenilirliği, 128 MiB Kök Neden Analizi ve Pilot Kapıları Denetim Raporu

- **Görev:** `TASK_P4_S3_HTTP_WORKER_PILOT_GATES`
- **İlgili Issue'lar:** [Issue #90](https://github.com/itopall/QIT/issues/90) (P4/S3), [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 vs 500/507 - BLOCKED/UNRESOLVED), [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL kapısı).
- **Temel Alınan SHA:** `091a96c45c970ed583ad7be6a9013732d72e8da8` (origin/main — P4/S2 merge noktası).
- **Çalışma Alanı:** `/home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates` (İzole worktree).
- **Tarih:** 2026-11-05

---

## 1. Mimari Akış ve Dosya:Satır Haritası

HTTP optimizasyon isteklerinin istemciden başlayıp CP-SAT çözücüsüne ve bağımsız doğrulayıcıya kadar izlediği güvenli Linux alt-süreç yürütme hattı:

| Adım | Bileşen | Dosya:Satır Aralığı | Sorumluluk ve Sözleşme |
|---|---|---|---|
| **1. HTTP Girişi** | FastAPI Router | [`qit_solver/api.py:648-662`](qit_solver/api.py#L648-L662) (`/v1/solve`)<br>[`qit_solver/api.py:726-756`](qit_solver/api.py#L726-L756) (`/v1/decision/*`)<br>[`qit_solver/api.py:870-879`](qit_solver/api.py#L870-L879) (`/v1/business/allocation/solve`)<br>[`qit_solver/api.py:1085-1120`](qit_solver/api.py#L1085-L1120) (`/v1/business/production/decision/solve`) | İstek gövdesi doğrulaması, JSON şema kontrolü, solver capability kontrolü (`_solve_options`). |
| **2. İstemci Yaşam Döngüsü ve İptal** | Async Köprüsü | [`qit_solver/api.py:596-622`](qit_solver/api.py#L596-L622) (`_execute`) | İstemci bağlantısının kopmasını (`http.disconnect`) dinler. Bağlantı kesilirse alt-süreci derhal iptal eder (`task.cancel()`). |
| **3. Kapasite Denetimi** | Concurrency Gate | [`qit_solver/http_execution.py:37-54`](qit_solver/http_execution.py#L37-L54) (`SolverCapacity`)<br>[`qit_solver/http_execution.py:90-91`](qit_solver/http_execution.py#L90-L91) (`capacity.acquire`) | Varsayılan `QIT_HTTP_SOLVER_MAX_ACTIVE=2`. Kapasite doluysa kuyruğa almadan anında fail-closed HTTP 503 (`solver_busy`) döner. |
| **4. Alt-Süreç İzolasyonu** | Subprocess Executor | [`qit_solver/http_execution.py:57-61`](qit_solver/http_execution.py#L57-L61) (`_memory_limit`)<br>[`qit_solver/http_execution.py:101-106`](qit_solver/http_execution.py#L101-L106) (`create_subprocess_exec`) | Her istek için taze Python süreci (`qit_solver.http_worker`), yeni oturum lideri (`start_new_session=True`), `RLIMIT_AS` (varsayılan 512 MiB), tek thread ortamı (`OPENBLAS_NUM_THREADS="1"` vb.). |
| **5. Zaman Aşımı ve G/Ç İletişimi** | Timeout Supervisor | [`qit_solver/http_execution.py:100`](qit_solver/http_execution.py#L100) (deadline hesabı)<br>[`qit_solver/http_execution.py:120-123`](qit_solver/http_execution.py#L120-L123) (`wait_for(proc.communicate)`) | Varsayılan 30 saniye (tavan 120 saniye). Süre aşılırsa `ExecutionFailure("timeout")` tetiklenir. |
| **6. Çözücü Yürütme ve Doğrulama** | Worker Motoru | [`qit_solver/http_worker.py:95-129`](qit_solver/http_worker.py#L95-L129) (`run`)<br>[`qit_solver/service.py:100-140`](qit_solver/service.py#L100-L140) (`solve`)<br>[`qit_solver/cp_sat.py`](qit_solver/cp_sat.py) (OR-Tools)<br>[`qit_solver/http_worker.py:20-44`](qit_solver/http_worker.py#L20-L44) (`_verify`) | Yalnızca `http_worker` modülü çözücü çalıştırır. Sonuç bağımsız doğrulayıcıdan (`validator.py` / `validate_scheduling_candidate`) geçmeden asla API'ye dönemez. |
| **7. Hata ve Çıkış Sınıflandırma** | Fail-Closed Classifier | [`qit_solver/http_execution.py:124-146`](qit_solver/http_execution.py#L124-L146)<br>[`qit_solver/api.py:571-594`](qit_solver/api.py#L571-L594) (`_execution_error`) | Exit code != 0 durumunda stderr taranır: `MemoryError`/`failed to map segment`/`Cannot allocate memory`/`std::bad_alloc` varsa 507 (`solver_resource_limit`); kanıtlanamayan çökmede 500 (`solver_execution_failed`); deadline aşımında 504 (`solver_timeout`). |
| **8. Süreç Ağacı Temizliği** | Teardown & Process Killer | [`qit_solver/http_execution.py:63-80`](qit_solver/http_execution.py#L63-L80) (`_stop`)<br>[`qit_solver/http_execution.py:148-159`](qit_solver/http_execution.py#L148-L159) (`finally`) | `os.killpg(proc.pid, signal.SIGTERM)` ardından 0.3s bekleme ve `os.killpg(proc.pid, signal.SIGKILL)` ile lider ve yetim tüm alt süreçler öldürülür. `capacity.release()` kesinlikle çağrılır. |

---

## 2. Issue #25: 128 MiB RLIMIT_AS Kök Neden Analizi ve Gerçek Ölçümler

### 2.1. Sanal Bellek Tavanı (RLIMIT_AS) ve Gerçek VSS Ölçümleri

Linux üzerinde sanal bellek tavanı (`RLIMIT_AS`), süreç tarafından talep edilen tüm sanal adres alanını (VSS) sınırlar.
Sistemde `/proc/self/status` üzerinden yapılan **doğrudan ölçüm sonuçları** (Ölçüm betiği: [`scripts/measure_memory_limits.py`](scripts/measure_memory_limits.py)):

- **Çalışma Ortamı:** `Linux-6.8.0-138-generic-x86_64-with-glibc2.35`, Python `3.10.12`, OR-Tools `9.15.6755`.
- **Temel Python 3.10 VSS (`VmSize`):** `23,180 kB` (~22.6 MiB)
- **`qit_solver.http_worker` İçe Aktarımı Sonrası VSS (`VmSize`):** `2,085,304 kB` (~2,036 MiB sanal adres alanı rezervasyonu).
  - Bu alan glibc, OpenBLAS, OR-Tools C++ uzantıları (`_pywrapsat.so`) ve Rustworkx paylaşımlı kütüphanelerinin sanal adres haritalamasını (mmap) içerir.

### 2.2. Tekrarlanabilir Ölçüm Matrisi: Bellek Tavanına Göre Alt-Süreç ve HTTP Davranışı

Doğrulama harness'ı ([`scripts/measure_memory_limits.py`](scripts/measure_memory_limits.py)) ile her seviye için 3'er bağımsız tekrarlı ölçüm yapılmış ve ham kanıtlar [`reports/p4_s3_memory_limits_evidence.json`](reports/p4_s3_memory_limits_evidence.json) ile [`reports/p4_s3_memory_limits_evidence.csv`](reports/p4_s3_memory_limits_evidence.csv) dosyalarına kaydedilmiştir:

| Yapılandırma (`RLIMIT_AS`) | Tekrar | Alt-Süreç Çıkış Kodu (`rc`) | Geçen Süre (`elapsed`) | Son Stderr Satırı | Doğrudan Ölçülen HTTP Kodu | HTTP Hata Kodu / Durum |
|---|---|---|---|---|---|---|
| **128 MiB (Env sınırlı)** | 3/3 | `1` / `120` | `0.087s - 0.139s` | `Traceback / MemoryError` | **507 / 500** | `solver_resource_limit` / `solver_execution_failed` |
| **140 MiB** | 3/3 | `1` | `0.142s - 0.210s` | `MemoryError` | **507** | `solver_resource_limit` |
| **160 MiB** | 3/3 | `-6 (SIGABRT)` | `1.264s - 1.463s` | `memory allocation failed` | **500** | `solver_execution_failed` |
| **200 MiB** | 3/3 | `1` | `0.114s - 0.216s` | `MemoryError` | **507** | `solver_resource_limit` |
| **256 MiB** | 3/3 | `1` | `0.106s - 0.148s` | `MemoryError` | **507** | `solver_resource_limit` |
| **384 MiB** | 3/3 | `0` (stdout: `solver_error`) | `0.421s - 0.729s` | Boş | **500** (Doğrudan HTTP TestClient ile ölçüldü) | `solver_execution_failed` |
| **512 MiB (Kanonik Varsayılan)** | 3/3 | `0` (stdout: `status: ok`) | `0.535s - 1.037s` | Boş | **200 OK** | **Başarılı Çözüm** |

### 2.3. Hipotezler ve Kanıt Durumu

1. **Kanıtlanan Gerçek:** Ölçülen Linux/Python/OR-Tools ortamında 128 MiB `RLIMIT_AS` tavanı altında çalışan alt-süreç hiçbir zaman başarılı bir optimizasyon çözümü (200 OK) üretememektedir; yetersiz sanal adres alanı nedeniyle süreç 0.1s içinde çökerek veya bellek hatası basarak fail-closed (500 veya 507) ile sonlanmaktadır.
2. **384 MiB Davranışı:** 384 MiB seviyesinde alt-süreç çıkış kodu 0 olsa dahi stdout'a `{"status": "error", "kind": "solver_error"}` basmakta ve FastAPI katmanında doğrudan **HTTP 500** (`solver_execution_failed`) üretmektedir. Bu sonuç bir çıkarım değil, `TestClient` ile doğrudan ölçülen deneysel veridir.
3. **Kısıtlı Ortam vs Standart Ortam Sapması (Issue #25 İncelemesi):**
   - Thread sınırlama ortam değişkenleri (`OPENBLAS_NUM_THREADS="1"`, `OMP_NUM_THREADS="1"`, `MALLOC_ARENA_MAX="2"`) devredeyken süreç 0.1s içinde fail-closed çıkış yapmaktadır.
   - Bu ortam değişkenleri bulunmadığında, 128 MiB altında başlatılan alt-süreç 3.0 saniye üzerinde zaman aşımına uğramaktadır (`TIMEOUT`).
4. **Spinlock Nedenselliği:** `NOT_RUN / KANITLANAMAMIŞ HİPOTEZ`. Thread tahsisi sırasında glibc/OpenBLAS içinde spinlock döngüsüne girildiği iddiası sistem trace/ebpf düzeyinde bağımsız kanıtlanmadığı için raporda nedensellik iddiası kaldırılmış ve kanıtlanmamış hipotez olarak sınıflandırılmıştır.
> **P4/R1 eki ([Issue #94](https://github.com/itopall/QIT/issues/94)):** Madde 4'teki hipotezin yerini alan kök neden (OpenBLAS `blas_memory_alloc` çıkışsız ENOMEM yeniden deneme döngüsü + eager qiskit importu) ve düzeltme için bkz. [`P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md`](P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md). Bu rapor P4/S3 anındaki durumu korur.

5. **Issue #25 Durumu:** **BLOCKED / UNRESOLVED (AÇIK)**. Bellek limitinde 504 dönmesi durumu testlerde normalize edilmemiştir (`test_128mib_ceiling_fails_closed_without_corrupt_solution` yalnızca 500 ve 507 beklemektedir; 504 yalnızca gerçek deadline testi olan `test_deterministic_504_on_worker_timeout` ile sınanmaktadır). Issue #25 çözülmüş gibi kapatılamaz; bağımsız kusur olarak izlenmeye devam etmektedir.

---

## 3. Issue #66: Pilot Dağıtım Kapıları Denetimi (Gate Audit)

Tüm pilot kapıları kanıt kapsamına göre (`INTEGRATION_PASS`, `UNIT_PASS`, `NOT_RUN`, `BLOCKED`) sınıflandırılmıştır:

| # | Pilot Kapısı | Kanıt Kapsamı | Kanıt Dosya:Satır / Test | Değerlendirme ve Notlar |
|---|---|---|---|---|
| **G1** | **Fail-Closed** | **INTEGRATION_PASS** | [`qit_solver/http_execution.py:124-146`](qit_solver/http_execution.py#L124-L146)<br>`tests/test_http_worker_reliability.py:32-46` | Bağımsız doğrulayıcıdan geçmeyen veya çöken süreç asla 200 üretmez; mutlaka 500/507 döner. |
| **G2** | **Concurrency / Busy** | **INTEGRATION_PASS** | [`qit_solver/http_execution.py:90-91`](qit_solver/http_execution.py#L90-L91)<br>`tests/test_http_worker_reliability.py:132-171` | İki eşzamanlı aktif worker slotu tutarken 3. istek anında HTTP 503 (`solver_busy`) alır; tüm süreçler bittiğinde slot sızıntısı kalmaz (`capacity.active == 0`). (Kapasite tavanı ve HTTP 503 geçidi; gerçek CP-SAT çözümü bağımsız olarak `tests/test_task20_execution.py` ile kanıtlanmaktadır). |
| **G3a** | **Supervisor Timeout & Task Cancellation** | **INTEGRATION_PASS** | [`qit_solver/http_execution.py:120-123`](qit_solver/http_execution.py#L120-L123)<br>`tests/test_http_worker_reliability.py:173-221` | 30s varsayılan deadline; istek iptal edildiğinde (`task.cancel()`) oturum lideri ve çocuk süreç grubu killpg ile sonlandırılır (`stat in ('Z', 'gone')`) ve slot derhal serbest bırakılır. (Kısa süreli zombi durumları container/init tarafından tamamen reap edilene kadar süreç çalışmaz/non-runnable durumdadır). |
| **G3b** | **Wire-level ASGI Client Disconnect** | **NOT_RUN** | [`qit_solver/api.py:596-622`](qit_solver/api.py#L596-L622) (`_execute`) | `http.disconnect` köprüsü kod seviyesinde mevcuttur; ancak TestClient üzerinde canlı soket kopması simülasyonu çalıştırılmamıştır. |
| **G4** | **Orphan Process Cleanup** | **INTEGRATION_PASS** | [`qit_solver/http_execution.py:63-80`](qit_solver/http_execution.py#L63-L80) (`_stop`)<br>`tests/test_task20_execution.py:91-157`<br>`tests/test_http_worker_reliability.py:173-221` | `killpg` ile süreç grubu SIGTERM ardından SIGKILL ile sonlandırılır. Yetim/aktif süreç kalmaz. |
| **G5** | **Stale Response / Isolation** | **INTEGRATION_PASS** | [`qit_solver/http_execution.py:102-106`](qit_solver/http_execution.py#L102-L106)<br>`tests/test_p2b_s2_whatif_behavior_e2e.py` | Her istek taze subprocess'te çalışır. What-If hata/sıfırlama durumlarında eski veri UI/API'de kalmaz. |
| **G6** | **Güvenli CSV Dışa Aktarımı** | **UNIT_PASS** | [`qit_solver/scheduling.py`](qit_solver/scheduling.py)<br>`tests/test_scheduling_csv_export.py:1-15` | RFC 4180 çift tırnak, `=,+,-,@,\t,\r` formül koruması, tek tırnak (`'`) kayıpsız roundtrip desteği. |
| **G7** | **Girdi Doğrulama (Ingestion)** | **UNIT_PASS** | [`qit_solver/model.py`](qit_solver/model.py)<br>[`qit_solver/business/`](qit_solver/business/) | Pydantic katı şemaları, negatif süre/sonsuz değer reddi, bilinmeyen iş/makine engeli, drop penalty kuralı. |
| **G8** | **Gizli Bilgi Redaksiyonu** | **INTEGRATION_PASS** | [`qit_solver/api.py:571-594`](qit_solver/api.py#L571-L594)<br>`tests/test_http_worker_reliability.py:223-249` | Alt-süreç stderr çıktısındaki traceback, iç dosya yolları (`/home/vest/...`) veya sistem detayları API yanıtına sızdırılmaz. |
| **G9** | **Sağlık Kontrolü (Health)** | **INTEGRATION_PASS** | [`qit_solver/api.py:health_check`](qit_solver/api.py)<br>`tests/test_http_worker_reliability.py:277-283` | `GET /health` engellemesiz 200 `{"status": "ok"}` döner. |
| **G10** | **Observability & Recovery** | **INTEGRATION_PASS** | [`qit_solver/http_execution.py:148-159`](qit_solver/http_execution.py#L148-L159)<br>`tests/test_http_worker_reliability.py:251-275` | Hata ve çökmelerden sonra kapasite slotu derhal iade edilir; sonraki istekler temiz şekilde başarıya ulaşır. |
| **G11** | **İnsan Operatör UAT** | **NOT_RUN** | N/A | Gerçek pilot saha kullanıcısı tarafından icra edilmemiştir; test edilmiş gibi gösterilemez. |
| **—** | **Issue #25 (128 MiB HTTP Worker)** | **BLOCKED / UNRESOLVED** | [Issue #25](https://github.com/itopall/QIT/issues/25) | 128 MiB sınırında yük/sıralama bağımlı davranış riski nedeniyle açık tutulmaktadır. |

### Pilot Hazırlık Değerlendirmesi: CONDITIONAL (ŞARTLI)
- Otomatik pilot onayı ("READY") verilmez; dağıtım kararı **CONDITIONAL** statüsündedir.
- G11 (İnsan Operatör UAT) icra edilmediği (**NOT_RUN**) ve Issue #25 bağımsız olarak açık kaldığı (**BLOCKED/UNRESOLVED**) için nihai yetki insan operatöre aittir.

---

## 4. Pilot Operatör Runbook (İşletim El Kitabı)

### 4.1. Sunucuyu Başlatma ve Kapatma
- **İzole Çalıştırma:**
  ```bash
  python3 scripts/start_local.py --port 8000
  ```
- **Kapatma:** Terminalden `Ctrl+C` veya Uvicorn sürecine `SIGINT`/`SIGTERM` gönderilerek durdurulur.

### 4.2. Kaynak Yapılandırması ve Kanıtlanmış Çalışma Noktası
| Değişken | Kanıtlanmış Varsayılan | Notlar |
|---|---|---|
| `QIT_HTTP_SOLVER_MEMORY_MB` | `512` | Doğrulanmış kararlı çalışma noktası. 128 MiB alt yapılandırma sınırıdır ancak optimizasyon için yetersizdir (fail-closed ret). |
| `QIT_HTTP_SOLVER_TIMEOUT_SECONDS`| `30` | 120 saniye mutlak tavandır (`QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS`). |
| `QIT_HTTP_SOLVER_MAX_ACTIVE` | `2` | Tek Uvicorn worker süreci başına eşzamanlı aktif alt-süreç sayısı. |

### 4.3. Güvenlik ve Veri Gizliliği
- Sunucu yalnızca `127.0.0.1` (localhost) arayüzüne bağlanır; dış ağa açılmaz.
- Loglarda müşteri iş verisi veya özel anahtarlar tutulmaz.
- Hata yanıtlarında dahili sistem yolları ve traceback'ler redakte edilir.

### 4.4. Hatadan Kurtarma ve Kapasite İadesi
- Alt-süreç çökse (`SIGSEGV`, `MemoryError`) veya zaman aşımına uğrasa dahi `http_execution.py` `finally` bloğu kapasite kilidini (`capacity.release()`) kesinlikle serbest bırakır.
- Bir isteğin başarısız olması sonraki isteklerin slotunu bloke etmez.

### 4.5. Geri Alma (Rollback) Prosedürü

> [!CAUTION]
> **Korunan Çalışma Ağacı Uyarısı:**
> `/home/vest/QIT` ana çalışma ağacı üzerinde asla `git checkout`, `git switch`, `git reset`, `git clean` veya `git stash` çalıştırılamaz. Ana ağaçtaki yerel değişiklikler ve araştırma dosyaları dokunulmazdır.

- **Dağıtım Rollback Prosedürü:**
  1. Sunucu sürecini durdurun: `kill -TERM <uvicorn-pid>`
  2. Rollback işlemi yalnızca izole deploy dizininde veya bağımsız release worktree'sinde gerçekleştirilir:
     ```bash
     cd /path/to/deploy-worktree
     git checkout 091a96c45c970ed583ad7be6a9013732d72e8da8
     ```
  3. Servisi yeniden başlatın ve sağlık kontrolünü doğrulayın:
     ```bash
     curl -s http://127.0.0.1:8000/health
     ```

---

## 5. Doğrulama ve Test Özeti

- **Hedef Güvenilirlik Testleri:** `tests/test_http_worker_reliability.py` — **10/10 PASS**.
  - `test_128mib_ceiling_fails_closed_without_corrupt_solution`: PASS (500/507 fail-closed)
  - `test_deterministic_507_on_explicit_memory_error`: PASS
  - `test_deterministic_500_on_unexplained_worker_abort`: PASS
  - `test_deterministic_504_on_worker_timeout`: PASS
  - `test_concurrency_gate_active_capacity_returns_503`: PASS
  - `test_real_concurrent_http_requests_gate_and_cleanup`: PASS (2 eşzamanlı istek + 3. 503 + temizlik)
  - `test_client_cancellation_and_process_cleanup`: PASS (killpg & slot release)
  - `test_error_response_sanitization_no_internal_traceback_leak`: PASS (güvenli redaksiyon)
  - `test_recovery_after_failure_releases_capacity_slot`: PASS
  - `test_health_check_endpoint`: PASS
- **Task20 Alt-Süreç Testleri:** `tests/test_task20_execution.py` — **13/13 PASS**.
- **Biçim ve Bütünlük:** `git diff --check origin/main` — PASS (0 whitespace error).
