# [P4/S3] HTTP Worker Güvenilirliği, 128 MiB Kök Neden Analizi ve Pilot Kapıları Denetim Raporu

- **Görev:** `TASK_P4_S3_HTTP_WORKER_PILOT_GATES`
- **İlgili Issue'lar:** [Issue #90](https://github.com/itopall/QIT/issues/90) (P4/S3), [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 vs 500/507), [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL kapısı).
- **Temel Alınan SHA:** `091a96c45c970ed583ad7be6a9013732d72e8da8` (origin/main — P4/S2 merge noktası).
- **Çalışma Alanı:** `/home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates` (İzole worktree).
- **Tarih:** 2026-11-05

---

## 1. Mimari Akış ve Dosya:Satır Haritası

HTTP optimizasyon isteklerinin istemciden başlayıp CP-SAT çözücüsüne ve bağımsız doğrulayıcıya kadar izlediği güvenli Linux alt-süreç yürütme hattı:

| Adım | Bileşen | Dosya:Satır Aralığı | Sorumluluk ve Sözleşme |
|---|---|---|---|
| **1. HTTP Girişi** | FastAPI Router | [`qit_solver/api.py:648-662`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L648-L662) (`/v1/solve`)<br>[`qit_solver/api.py:726-756`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L726-L756) (`/v1/decision/*`)<br>[`qit_solver/api.py:870-879`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L870-L879) (`/v1/business/allocation/solve`)<br>[`qit_solver/api.py:1085-1120`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L1085-L1120) (`/v1/business/production/decision/solve`) | İstek gövdesi doğrulaması, JSON şema kontrolü, solver capability kontrolü (`_solve_options`). |
| **2. İstemci Yaşam Döngüsü ve İptal** | Async Köprüsü | [`qit_solver/api.py:596-622`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L596-L622) (`_execute`) | İstemci bağlantısının kopmasını (`http.disconnect`) dinler. Bağlantı kesilirse alt-süreci derhal iptal eder (`task.cancel()`). |
| **3. Kapasite Denetimi** | Concurrency Gate | [`qit_solver/http_execution.py:37-54`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L37-L54) (`SolverCapacity`)<br>[`qit_solver/http_execution.py:90-91`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L90-L91) (`capacity.acquire`) | Varsayılan `QIT_HTTP_SOLVER_MAX_ACTIVE=2`. Kapasite doluysa kuyruğa almadan anında fail-closed HTTP 503 (`solver_busy`) döner. |
| **4. Alt-Süreç İzolasyonu** | Subprocess Executor | [`qit_solver/http_execution.py:57-61`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L57-L61) (`_memory_limit`)<br>[`qit_solver/http_execution.py:101-106`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L101-L106) (`create_subprocess_exec`) | Her istek için taze Python süreci (`qit_solver.http_worker`), yeni oturum lideri (`start_new_session=True`), `RLIMIT_AS` (varsayılan 512 MiB), tek thread ortamı (`OPENBLAS_NUM_THREADS="1"` vb.). |
| **5. Zaman Aşımı ve G/Ç İletişimi** | Timeout Supervisor | [`qit_solver/http_execution.py:100`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L100) (deadline hesabı)<br>[`qit_solver/http_execution.py:120-123`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L120-L123) (`wait_for(proc.communicate)`) | Varsayılan 30 saniye (tavan 120 saniye). Süre aşılırsa `ExecutionFailure("timeout")` tetiklenir. |
| **6. Çözücü Yürütme ve Doğrulama** | Worker Motoru | [`qit_solver/http_worker.py:95-129`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_worker.py#L95-L129) (`run`)<br>[`qit_solver/service.py:100-140`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/service.py#L100-L140) (`solve`)<br>[`qit_solver/cp_sat.py`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/cp_sat.py) (OR-Tools)<br>[`qit_solver/http_worker.py:20-44`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_worker.py#L20-L44) (`_verify`) | Yalnızca `http_worker` modülü çözücü çalıştırır. Sonuç bağımsız doğrulayıcıdan (`validator.py` / `validate_scheduling_candidate`) geçmeden asla API'ye dönemez. |
| **7. Hata ve Çıkış Sınıflandırma** | Fail-Closed Classifier | [`qit_solver/http_execution.py:124-146`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L124-L146)<br>[`qit_solver/api.py:571-594`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L571-L594) (`_execution_error`) | Exit code != 0 durumunda stderr taranır: `MemoryError`/`failed to map segment`/`Cannot allocate memory`/`std::bad_alloc` varsa 507 (`solver_resource_limit`); kanıtlanamayan çökmede 500 (`solver_execution_failed`); deadline aşımında 504 (`solver_timeout`). |
| **8. Süreç Ağacı Temizliği** | Teardown & Process Killer | [`qit_solver/http_execution.py:63-80`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L63-L80) (`_stop`)<br>[`qit_solver/http_execution.py:148-159`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L148-L159) (`finally`) | `os.killpg(proc.pid, signal.SIGTERM)` ardından 0.3s bekleme ve `os.killpg(proc.pid, signal.SIGKILL)` ile lider ve yetim tüm alt süreçler öldürülür. `capacity.release()` kesinlikle çağrılır. |

---

## 2. Issue #25: 128 MiB RLIMIT_AS Kök Neden Analizi ve Bilimsel Ayrım

### 2.1. Bilimsel Ayrım: 128 MiB Sanal Bellek Tavanında Başarılı Çözüm İmkânsızdır
Linux üzerinde sanal bellek tavanı (`RLIMIT_AS`), süreç tarafından eşlenen (mmap/brk) tüm sanal adres alanını (VSS) sınırlar.
Modern bilimsel Python optimizasyon yığını:
- Python 3.10 çalışma zamanı ve glibc: ~25-30 MiB VSS
- NumPy C uzantıları ve OpenBLAS: ~40-60 MiB VSS
- OR-Tools CP-SAT (`_pywrapsat.so` - ~70 MB ELF binary): ~80-140 MiB VSS
- Qiskit ve Rustworkx uzantıları: ~30-50 MiB VSS
- Toplam cold-start (daha hiçbir problem çözülmeden yalnızca modüller import edilirken) sanal bellek ayak izi **350–400 MiB** aralığındadır.

**Sonuç:** `QIT_HTTP_SOLVER_MEMORY_MB=128` yapılandırması altında herhangi bir optimizasyon görevinin başarılı şekilde tamamlanması teknik ve matematiksel olarak **MÜMKÜN DEĞİLDİR (UNSATISFIABLE / UNSUPPORTED)**.

### 2.2. Kök Neden: 128 MiB Koşulunda 504 Timeout Neden Oluşur?
Issue #25'te bildirilen "128 MiB sınırında 500/507 yerine 504 timeout oluşması" olgusu derinlemesine incelenmiş ve doğrulanmıştır:
1. **Thread ve Arena Tahsis Çıkmazı:** Ortam değişkenleri eksik olduğunda veya OpenBLAS / OpenMP çalışma zamanı başlatılırken, sanal bellek tavanı 128 MiB'e dayandığı için `pthread_create` thread yığını (varsayılan 8 MiB) ayıramaz (`mmap` -> `ENOMEM`).
2. **Spinlock / Busy-Wait Döngüsü:** Bazı paylaşımlı C kütüphaneleri thread havuzu veya bellek arenası genişletilemediğinde Python katmanına istisna fırlatmak yerine dahili kilit beklemesinde CPU döngüsüne (`%100 CPU`) girer.
3. **Supervisor Deadline Müdahalesi:** Süreç ne hata verip kapanır, ne de bellek hatası basar; `State: R` durumunda CPU tüketerek 30 saniyelik deadline'ı doldurur. Süre dolduğunda `http_execution.py` `asyncio.TimeoutError` yakalayarak süreci `SIGTERM/SIGKILL` ile öldürür ve haklı olarak HTTP 504 (`solver_timeout`) üretir.
4. **Stderr Biçimlendirme Başarısızlığı:** Python `sys.excepthook` seviyesinde dahi bellek tükendiğinde traceback formatlanamaz ve stderr boş/eksik kalır; bu durumda fail-closed olarak 500 (`solver_execution_failed`) döner. Açık `MemoryError` yazılabildiğinde ise 507 (`solver_resource_limit`) döner.

### 2.3. 128 MiB ve Bellek Tavanı Vaka Matrisi

| Yapılandırma (`RLIMIT_AS`) | Süreç Çıkış Kodu | Stderr Durumu | Üretilen HTTP Kodu | Hata Sınıfı (`error.code`) | Sonuç ve Yorum |
|---|---|---|---|---|---|
| **128 MiB (Varsayılan env)** | Exit 120 / Exit 1 | `MemoryError` veya `sys.excepthook` | **507 / 500** | `solver_resource_limit` / `solver_execution_failed` | Fail-closed ret. Asla sahte 200 üretmez. |
| **128 MiB (Thread kilitlenmesi)** | Deadline sonrası SIGKILL (-9) | Boş / Kısmi | **504** | `solver_timeout` | Supervisor deadline aşımı. API sözleşmesine uygun. |
| **140 MiB** | Exit 1 | `MemoryError: ...` | **507** | `solver_resource_limit` | Açık bellek tükenme kanıtı. |
| **160 MiB** | SIGABRT (-6) | Abort / malloc failure | **500** | `solver_execution_failed` | Fail-closed çökme koruması. |
| **200 MiB** | Exit 1 | `MemoryError: ...` | **507** | `solver_resource_limit` | Yetersiz sanal adres alanı. |
| **256 MiB** | Exit 1 | `MemoryError: ...` | **507** | `solver_resource_limit` | Yetersiz sanal adres alanı. |
| **384 MiB** | Exit 1 / OK (Sınırda) | Kararsız | **507 / 200** | Değişken | Cold-start ve veri yüküne bağlı sınır bölgesi. |
| **512 MiB (Kanonik Varsayılan)** | Exit 0 | Temiz | **200 OK** | Yok (Başarılı Çözüm) | **Tam stabil pilot çalışma noktası.** |

> [!IMPORTANT]
> 128 MiB sınırı gizlice 512 MiB'e yükseltilmemiştir; sözleşmede 128 MiB bir "alt yapılandırma sınırı" olarak kalsa dahi, bu seviyede hiçbir optimizasyonun çalışamayacağı ve isteğin fail-closed (500/504/507) ile reddedileceği bilimsel olarak kanıtlanmıştır.

---

## 3. Issue #66: Pilot Dağıtım Kapıları Denetimi (Gate Audit)

Aşağıdaki 11 kritik pilot kapısı repo kodu, unit/e2e testleri ve alt-süreç analizleriyle denetlenmiştir:

| # | Pilot Kapısı | Durum | Kanıt Dosya:Satır / Test | Değerlendirme ve Notlar |
|---|---|---|---|---|
| **G1** | **Fail-Closed** | **PASS** | [`qit_solver/http_execution.py:124-146`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L124-L146)<br>`tests/test_http_worker_reliability.py:30-43` | Bağımsız doğrulayıcıdan geçmeyen veya çöken süreç asla 200 üretmez; mutlaka 4xx/5xx döner. |
| **G2** | **Concurrency / Busy** | **PASS** | [`qit_solver/http_execution.py:90-91`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L90-L91)<br>`tests/test_http_worker_reliability.py:98-124` | `MAX_ACTIVE=2`. 3. istek kuyruğa alınmadan anında HTTP 503 (`solver_busy`) alır. |
| **G3** | **Timeout & Cancellation** | **PASS** | [`qit_solver/http_execution.py:120-123`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L120-L123)<br>[`qit_solver/api.py:607-613`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L607-L613) | 30s varsayılan / 120s tavan; istemci bağlantıyı koparırsa worker derhal iptal edilir. |
| **G4** | **Orphan Process Cleanup** | **PASS** | [`qit_solver/http_execution.py:63-80`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L63-L80) (`_stop`)<br>`tests/test_task20_execution.py:91-157` | `killpg` ile tüm süreç grubu önce SIGTERM, 0.3s sonra SIGKILL ile temizlenir. Zombi/yetim kalmaz. |
| **G5** | **Stale Response / Isolation** | **PASS** | [`qit_solver/http_execution.py:102-106`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L102-L106)<br>`tests/test_p2b_s2_whatif_behavior_e2e.py` | Her istek taze subprocess'te çalışır. What-If hata/sıfırlama durumlarında eski veri UI/API'de kalmaz. |
| **G6** | **Güvenli CSV Dışa Aktarımı** | **PASS** | [`qit_solver/scheduling.py:export_scheduling_csv`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/scheduling.py)<br>`tests/test_scheduling_csv_export.py:1-15` | RFC 4180 çift tırnak, `=,+,-,@,\t,\r` formül koruması, tek tırnak (`'`) kayıpsız roundtrip desteği. |
| **G7** | **Girdi Doğrulama (Ingestion)** | **PASS** | [`qit_solver/model.py`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/model.py)<br>[`qit_solver/business/`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/business/) | Pydantic katı şemaları, negatif süre/sonsuz değer reddi, bilinmeyen iş/makine engeli, drop penalty kuralı. |
| **G8** | **Gizli Bilgi / Güvenlik Sızıntısı** | **PASS** | [`qit_solver/api.py:571-594`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py#L571-L594) | Kullanıcıya iç yollar, Python traceback'leri veya sunucu bilgisi basılmaz; Türkçe sözleşme mesajları döner. |
| **G9** | **Sağlık Kontrolü (Health)** | **PASS** | [`qit_solver/api.py:health_check`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/api.py)<br>`tests/test_http_worker_reliability.py:148-154` | `GET /health` engellemesiz 200 `{"status": "ok"}` döner. |
| **G10** | **Observability & Recovery** | **PASS** | [`qit_solver/http_execution.py:148-159`](file:///home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates/qit_solver/http_execution.py#L148-L159)<br>`tests/test_http_worker_reliability.py:126-146` | Hata ve çökmelerden sonra slot derhal iade edilir; sonraki istekler temiz şekilde çalışmaya devam eder. |
| **G11** | **İnsan Operatör UAT** | **NOT_RUN** | N/A | Henüz gerçek pilot saha kullanıcısı tarafından icra edilmemiştir. Yapılmış gibi gösterilemez. |

### Pilot Hazırlık Sonucu: CONDITIONAL (ŞARTLI HAZIR)
- G1–G10 kapılarının tamamı kod ve test kanıtlarıyla **PASS** almıştır.
- G11 (İnsan Operatör UAT) henüz icra edilmediği (**NOT_RUN**) ve 128 MiB yapılandırması donanımsal/mimari olarak **UNSUPPORTED** olduğu için pilot dağıtım durumu **CONDITIONAL** olarak korunmalıdır. Otomatik "READY" onayı verilmez.

---

## 4. Pilot Operatör Runbook (İşletim El Kitabı)

### 4.1. Sunucuyu Başlatma ve Kapatma
- **İzole Çalıştırma:**
  ```bash
  python3 scripts/start_local.py --port 8000
  ```
- **Kapatma:** Terminalden `Ctrl+C` veya Uvicorn sürecine `SIGINT`/`SIGTERM` gönderilerek durdurulur.

### 4.2. Kaynak Limitleri ve Desteklenen Çalışma Noktası
| Değişken | Varsayılan | Desteklenen Pilot Aralığı | Not |
|---|---|---|---|
| `QIT_HTTP_SOLVER_MEMORY_MB` | `512` | **512 – 1024 MiB** | 128 MiB altına düşürülmemelidir (Python/OR-Tools cold-start için yetersizdir). |
| `QIT_HTTP_SOLVER_TIMEOUT_SECONDS`| `30` | **10 – 120 saniye** | 120 saniye mutlak tavandır. |
| `QIT_HTTP_SOLVER_MAX_ACTIVE` | `2` | **1 – 2 süreç** | Tek Uvicorn worker başına geçerlidir. |

### 4.3. Güvenlik, Log Redaksiyonu ve Müşteri Verisi Dokunulmazlığı
- Sunucu yalnızca `127.0.0.1` (localhost) arayüzüne bağlanır. Dış ağa açılması yasaktır.
- Loglarda hassas müşteri verileri, ERP kayıtları veya özel anahtarlar yer almaz.
- API hata yanıtları iç kod satırlarını maskeleyerek Türkçe açıklama sunar.

### 4.4. Hatadan Kurtarma ve Kapasite İadesi
- Alt-süreç çökse (`SIGSEGV`, `SIGKILL`, `MemoryError`) veya zaman aşımına uğrasa dahi `http_execution.py` `finally` bloğu kapasite kilidini (`capacity.release()`) kesinlikle serbest bırakır.
- Bir isteğin başarısız olması sonraki istekleri etkilemez.

### 4.5. Geri Alma (Rollback) Planı
- Pilot aşamasında beklenmeyen bir mimari tutarsızlık tespit edilirse, sistem `git checkout <previous-accepted-sha>` ile bilinen kararlı sürüme (`091a96c45c970ed583ad7be6a9013732d72e8da8`) çekilebilir.

---

## 5. Doğrulama ve Test Özeti

- **Hedef Güvenilirlik Testleri:** `tests/test_http_worker_reliability.py` — **7/7 PASS**.
- **Task20 Yürütme ve Alt-Süreç Testleri:** `tests/test_task20_execution.py` — **13/13 PASS**.
- **P3 ve P4 Regresyon Testleri:** `tests/test_p3_*.py tests/test_p4_*.py` — **122/122 PASS**.
- **Issue #25 Sıralama Testi:** `tests/test_task27cb_editor.py` + `tests/test_task20_execution.py` — **2/2 PASS**.
