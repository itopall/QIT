# [P4/R1] Issue #25 Tarihsel 128 MiB/504 Yeniden Üretim, Kök Neden ve HTTP Disconnect Güvenilirlik Kapanışı

- **Görev:** `TASK_P4_R1_ISSUE25_HTTP_DISCONNECT` — [Issue #94](https://github.com/itopall/QIT/issues/94)
- **İlgili:** [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB / 504), [Issue #66](https://github.com/itopall/QIT/issues/66) (pilot `CONDITIONAL`), [PR #91](https://github.com/itopall/QIT/pull/91) (P4/S3), [PR #93](https://github.com/itopall/QIT/pull/93) (P4/S4)
- **Baz:** `origin/main` = `6919d5bc43b31099ae8c85a4d8ad414805781c76` (PR #93 squash merge) — doğrulandı.
- **Worktree / dal:** `/home/vest/QIT-worktrees/task-p4-r1-issue25-http-disconnect` / `task/p4-r1-issue25-http-disconnect`
- **Ortam:** Linux x86_64, CPython 3.10, numpy wheel OpenBLAS `libscipy_openblas64_-56d6093b.so`; localhost, gerçek veri/ERP/dış ağ/ücretli API/QPU yok.
- **Tarih:** 2026-11-05

Kanıt etiketleri: **PROVEN** (bu ortamda tekrarlanabilir ölçüm/iz ile gösterildi), **HYPOTHESIS** (tutarlı ama doğrudan kanıtlanmadı), **NOT_REPRODUCED**, **NOT_RUN**.

---

## Özet

| Bulgu | Statü |
|---|---|
| 504'ün mekanizması: OpenBLAS `gotoblas_init` ELF constructor'ında 32 MiB tampon tahsisinin `ENOMEM` sonrası çıkışsız yeniden deneme döngüsü (tek iş parçacığı, `State R`, CPU = duvar süresi, ~28 MiB RSS) → 30 s deadline → gerçek **504** | **PROVEN** |
| Uygulama kusuru: `qit_solver/__init__.py` zinciri kullanılmayan `qiskit`/`qiskit_aer`'i worker `main()` öncesi eager yüklüyor; 128 MiB'de OpenBLAS tamponu için yalnızca ~164 KiB pay bırakıyordu | **PROVEN** |
| Tarihsel 128 MiB/504 vakası güncel baz kodda (`6919d5b`) **gerçek HTTP** üzerinden yeniden üretildi (≤128 KiB ortam değişkeni sapmasıyla) | **PROVEN** (tetikleyici sınıfı) |
| PR #24 koşusundaki *birebir* sapma kaynağının ortam boyutu/ASLR hizalaması olduğu | **HYPOTHESIS** (o ortam yeniden kurulamaz) |
| Düzeltme sonrası 128 MiB'de 504/spin | **NOT_REPRODUCED** (ortam sapması 0–1024 KiB, 18/18 deterministik 507) |
| Standart ortamda, saf baz kodda tarihsel iki-test sırası ile 504 | **NOT_REPRODUCED** (baz kod 128 MiB'de bu ortamda 500/507 verdi) |

---

## A — Kök Neden ve Tekrarlanabilirlik

### A.1 Tarihsel test sırası (izole, tek başına ve ardışık)

| Sürüm | Komut | Sonuç |
|---|---|---|
| Tarihsel PR #24 (`7938da8`, Issue #25) | editor testi → `test_http_success_paths_and_turkish_resource_error` | 504 timeout (~28 MiB RSS, %100 tek çekirdek) — *tarihsel kayıt, yeniden koşulmadı* |
| PR #91 (`15b30fc`) 3×7 matris | `scripts/measure_memory_limits.py` | 128 MiB: 500 (`rc=120`) ve 507 (`rc=1`) karışık; 0 × 504 |
| Baz `6919d5b` (snapshot) | tek başına ve ardışık iki test | 2/2 PASS; 128 MiB dalı 500/507 kabul ettiği için PASS — 504 bu ortamda **NOT_REPRODUCED** |
| Bu dal | aynı iki test, tek başına + ardışık + `test_post_editor_import_csv_xlsx_then_128mib_and_512mib_sequence` | PASS; 128 MiB → 507 |

Farklı sürümlerin sonuçları karıştırılmadı; baz ölçümleri `git archive origin/main` snapshot'ı üzerinde, düzeltme ölçümleri bu worktree'de alındı.

### A.2 Kod yolu (`dosya:satır`, baz `6919d5b`)

| Aşama | Konum | Davranış |
|---|---|---|
| Kapasite | `qit_solver/http_execution.py:37-54`, `:90-91` | `max_active` (varsayılan 2) dolu → anında `busy` → 503; `finally` (`:148-159`) slotu süreç grubu gerçekten bitene kadar tutar. |
| RLIMIT_AS / lansman | `http_execution.py:57-61`, `:94-106` | `preexec_fn` ile `RLIMIT_AS = memory_mb MiB`; `start_new_session=True`; `OPENBLAS_NUM_THREADS=1`, `MALLOC_ARENA_MAX=2` vb. Konfig alt sınırı `memory_mb >= 128` (`:25-27`). |
| Timeout | `http_execution.py:118-123` | `wait_for(proc.communicate, deadline)` → `timeout` → 504 `solver_timeout`. |
| Hata eşleme | `http_execution.py:124-137` | `rc != 0`: stderr'de `MemoryError` / `failed to map segment` / `Cannot allocate memory` / `std::bad_alloc` → 507; aksi halde 500 (fail-closed). |
| Temizlik | `http_execution.py:63-80` | `killpg(SIGTERM)` → 0.3 s → `killpg(SIGKILL)` → `wait()`. |
| Disconnect | `qit_solver/api.py:596-622` | `request.receive()` `http.disconnect` → `solver_task.cancel()` → temizlik beklenir → `CancelledError`. |
| **Kusur** | `qit_solver/__init__.py:5` → `adapter.py` → `quantum_search.py:14-17` → `quantum_execution.py:8-10` (`qiskit`, `qiskit_aer`) | `python -m qit_solver.http_worker` paket `__init__`'ini çalıştırır; worker `main()`'e girmeden qiskit/Aer ve numpy/OpenBLAS adres alanına haritalanır. |

### A.3 Ölçümler (ham veri: [`reports/p4_r1_issue25_independent_repro.json`](../../reports/p4_r1_issue25_independent_repro.json))

Araç: [`scripts/probe_issue25_rlimit.py`](../../scripts/probe_issue25_rlimit.py) `<kök> <limitler> <asılma_eşiği_s>` — worker'ı `http_execution` ile aynı env ve `tests/test_task20_execution.py` yüküyle çalıştırır, eşiği aşan süreci `/proc` anlık görüntüsü alıp `killpg(SIGKILL)` ile sonlandırır. Yol redaksiyonlu, sır içermez.

1. **Başlangıç VSS** (`import qit_solver.http_worker`, limitsiz): baz `VmSize 1,313,456 kB / VmRSS 97,204 kB`; düzeltme `32,680 kB / 18,652 kB`. Baz worker'da qiskit + qiskit_aer yüklü, düzeltmede değil.
2. **Baz RLIMIT taraması** (5 s eşik): 120/124/126 MiB → `HUNG_KILLED`, `State R`, `Threads 1`, `VmSize 97,072–98,096 kB`, `VmRSS ~28 MiB`, `cpu_s ≈ wall_s` (5.0/5.0). 128–140 MiB → `MemoryError` rc=1 (0.16 s). 160 → SIGABRT; 200/256 → numpy import hatası; 512 → 200 OK.
3. **Native backtrace** (asılı baz worker, 124 MiB, gdb): `gotoblas_init → blas_thread_init → blas_thread_init.part → blas_memory_alloc → alloc_malloc(33,558,528) / alloc_mmap → brk/mmap`, `_dl_init` (ELF constructor) altında. İki ayrı örnekte döngünün iki ayağı (`alloc_malloc`, `alloc_mmap`) yakalandı.
4. **Disassembly** (`objdump`, `blas_memory_alloc+0xd0..0x10e`): `42fe56–42fe61` tablodaki ayırıcıyı çağırır (`call *%rax`), `42fe69–42fe6c` sonraki giriş varsa ve sonuç `-1` ise devam eder, `42fe6e jmp 42fe30`: sonuç hâlâ `-1` ise `base_address=0` yapıp tablonun başından tekrar dener. Çıkış, bekleme veya hata dönüşü yok (OpenBLAS `memory.c` `do { … } while (map_address == -1)`). *Not: önceki taslakta yer alan opcode listesi bu ikiliyle eşleşmiyordu ve değiştirildi.*
5. **128 MiB ortam sapması** (baz, 4 s eşik; `QIT_ENV_PAD*` 64 KiB parçalar): 0 KiB → rc=1 `MemoryError`; 64–128 KiB → rc=120 (PR #91'in 500'ü) veya **spin**; 256–512 KiB → SIGSEGV; 768–1024 KiB → **spin**. Aynı pad farklı koşularda farklı sonuç verebiliyor (ASLR hizalaması) → baz kodda 128 MiB sonucu kaotik.
6. **Gerçek HTTP uçtan uca** (TestClient → `api.py` → `http_execution` → gerçek worker; 128 MiB, +128 KiB env, varsayılan 30 s):
   - Baz: **HTTP 504 `solver_timeout`, 30.04 s**, `capacity.active` sonrası 0.
   - Düzeltme: **HTTP 507 `solver_resource_limit`, 0.13 s**, "Çözüm bellek sınırını aştı.", `capacity.active` 0.
   - Sonrasında artık `qit_solver.http_worker` süreci yok (zombi/yetim yok).
7. **Düzeltme RLIMIT taraması** (64–260 MiB, 4 MiB adım + 384/512; 4 s eşik): 112–220 MiB → 507 (rc=0, 0.15–0.36 s); 224 MiB+ → 200 OK; **80–104 MiB → hâlâ spin** (`VmSize 77,464 kB`); 108 → SIGSEGV; 64–76 → 422 `solver_error`. 80–108 ve <80 değerleri konfig alt sınırı (`memory_mb >= 128`) tarafından reddedildiği için HTTP üzerinden erişilemez.
8. **Düzeltme 128 MiB ortam sapması** (0–1024 KiB): **18/18** rc=0 `resource_limit`, 0.15–0.16 s.
9. Kontrol grubu: [`scripts/measure_memory_limits.py`](../../scripts/measure_memory_limits.py) 3×7 matris ([`reports/p4_r1_issue25_http_reliability_evidence.json`](../../reports/p4_r1_issue25_http_reliability_evidence.json)/[`.csv`](../../reports/p4_r1_issue25_http_reliability_evidence.csv)) bu dalda yeniden üretildi: 128/140/160/200 MiB → 12× 507; 256/384/512 MiB → 9× 200 VALID.

"Spinlock" iddiası yapılmıyor: kanıtlanan şey kilitsiz, çıkışsız bir **ayırıcı yeniden deneme döngüsü**dür; CPU %100 iddiası `/proc/<pid>/stat` utime+stime ≈ duvar süresi ölçümüne dayanır.

---

## B — Dar Düzeltme ve Regresyon

### B.1 Kod değişiklikleri

1. **Lazy qiskit importu** — `qit_solver/quantum_encoding.py` (`SparsePauliOp`, `PauliEvolutionGate` ilk Hamiltonian kurulumunda; PEP 562 `__getattr__` ile geriye dönük öznitelik erişimi), `qit_solver/quantum_search.py` (`execute_local_quantum_pipeline` ilk simülasyonda; monkeypatch uyumlu), `qit_solver/random_search.py`.
2. **Tek kaynak sabitler** — yeni `qit_solver/quantum_defaults.py` (`DEFAULT_SHOTS/SEED/GAMMA/BETA/QUANTUM_BACKEND`); `quantum_execution.py` bunları yeniden dışa aktarır, `quantum_search.py`/`random_search.py` qiskit'siz buradan alır (sabit kopyası/sapma riski yok).
3. **`service.py` `solve_competition`** — aday çözücüde `MemoryError` artık genel `except Exception` ile "başarısız aday" kaydına yutulmaz, yükseltilir; worker bunu `resource_limit` (507) olarak raporlar. Kanıt: doğrudan `MemoryError` nesnesi.
4. **`http_worker.py`** — `SolverExecutionError` mesajında dinamik bağlayıcı/OS tahsis hatası (`failed to map segment`, `Cannot allocate memory`, `Out of memory`, `std::bad_alloc`) varsa 422 yerine 507. Bunlar `http_execution.py`'deki mevcut stderr işaretleriyle aynı sınıftır.
5. **Bilinçli olarak YAPILMAYAN:** önceki taslaktaki `rc == 120 && "Error in sys.excepthook"` → 507 kuralı **kaldırıldı**. Bu stderr orijinal istisnayı içermediği için bellek tükenmesinin kanıtı değildir; düzeltmeden sonra ölçümlerde rc=120 hiç görülmedi. Bu durum fail-closed **500** olarak kalır (test: `test_rc120_without_allocation_marker_fails_closed_500`). 504 hiçbir yerde 500/507'ye çevrilmedi; 512 MiB varsayılanı, 128 MiB alt sınırı, 30 s/120 s ve `max_active=2` değişmedi.

### B.2 Hata kodu sözleşmesi (değişmedi)

| Durum | HTTP | Kod |
|---|---|---|
| Gerçek deadline aşımı | 504 | `solver_timeout` |
| Açık bellek/ENOMEM kanıtı | 507 | `solver_resource_limit` |
| Kanıtsız çöküş/sinyal/rc≠0, bozuk çıktı, spawn hatası | 500 | `solver_execution_failed` |
| Kapasite dolu | 503 | `solver_busy` |

### B.3 Testler (`tests/test_http_worker_reliability.py`)

| Test | Kapsam | Gerçek/Mock |
|---|---|---|
| `test_http_worker_import_does_not_map_qiskit` | Kök neden koruması; **baz kodda FAIL** (`['qiskit','qiskit_aer']`), düzeltmede PASS | gerçek alt-süreç |
| `test_128mib_ceiling_fails_closed_without_corrupt_solution` | 128 MiB → deterministik 507, < 5 s (bu ortamda baz kodda da 507 — ayırt edici test yukarıdaki) | gerçek worker |
| `test_512mib_control_group_succeeds_with_valid_solution` | 512 MiB → 200 VALID/MATCH | gerçek worker (CP-SAT) |
| `test_post_editor_import_csv_xlsx_then_128mib_and_512mib_sequence` | Tarihsel sıra | gerçek worker |
| `test_real_worker_deadline_returns_504_and_cleans_process_group` | **Mock'suz** gerçek deadline → 504, sonra 200, slot 0 | gerçek worker |
| `test_rc120_without_allocation_marker_fails_closed_500` | Kanıtsız rc=120 → 500 | mock süreç |
| `test_concurrency_gate_two_mock_workers_third_503_and_cleanup` | 2 aktif + 3. → 503, slot temizliği | mock süreç (kapasite kapısı; gerçek çözüm iddiası yok) |
| `test_asgi_receive_http_disconnect_cancels_mock_worker_tree_and_kills_process_group` | ASGI `receive` → `http.disconnect` | mock worker süreç ağacı (gerçek çözücü hesaplaması yok) |
| `test_live_uvicorn_tcp_disconnect_cancels_mock_worker_tree_and_kills_process_group` | **Gerçek uvicorn + loopback TCP kapatma** → `http.disconnect` → killpg, slot 0, `/health` 200 | mock worker süreç ağacı (oturum lideri + uyuyan çocuk; gerçek çözücü hesaplaması yok) |

**Mutasyon kontrolü (G3b):** baz snapshot'ta `api._execute` içindeki disconnect gözcüsü devre dışı bırakıldığında iki disconnect testi de **FAIL**, geri alınınca **PASS** — testler `task.cancel()` değil gerçek `http.disconnect` yolunu sınıyor.

**G3b kapsam sınırı:** G3b'nin "gerçek" olan kısmı HTTP sunucusu (uvicorn), loopback TCP kapatma ve `api._execute` → `killpg` yoludur. Worker, `qit_solver.http_worker` yerine konmuş bir **mock süreç ağacıdır**; disconnect anında gerçek bir çözücü hesaplaması çalışmıyor. Dolayısıyla G3b, gerçek çözüm sırasında disconnect davranışını değil, iptal/temizlik yaşam döngüsünü kanıtlar.

Mock süreçli testler yalnızca yaşam döngüsü/kapasite kapısını kanıtlar; gerçek çözüm sonucu ayrı (`512mib_control`, `test_task20_execution.py`) testlerle kanıtlanır, aynı kapı olarak sunulmaz.

### B.4 Doğrulama komutları

Tam regresyon, **temiz çalışma ağacında commit edilmiş SHA** üzerinde koşuldu (koşu öncesi ve sonrası `git rev-parse HEAD` aynı, `git status --porcelain` boş). Ortam: CPython 3.10.12, Node v22.23.2, Linux x86_64; baz `origin/main` = `6919d5b` (merge-base doğrulandı).

| Komut | SHA | Süre | Sonuç |
|---|---|---|---|
| `python3 -m pytest -q tests/ -rs -p no:cacheprovider` | `31fa39bcf49f54dfbe6c6f8016a4da6e4b919d2c` | 353.86 s (duvar 354.44 s) | **1408 PASS / 0 FAIL / 1 SKIP / 2 warnings**, rc=0 |
| `node --check qit_solver/web/app.js` | `31fa39b` | – | PASS |
| `git diff --check origin/main` | `31fa39b` | – | PASS (çıktı yok) |

- SKIP: `tests/test_openai_live.py:19` — `LIVE_NOT_RUN` (`OPENAI_API_KEY` ve `QIT_RUN_OPENAI_LIVE=1` gerektirir; canlı API bilerek kapalı).
- Warnings (ikisi de bu PR'dan bağımsız, önceden mevcut): `fastapi/testclient.py` `StarletteDeprecationWarning` (httpx → httpx2); `tests/test_task27ca_v2.py::test_a17_a18_real_file_body_text_zip_member_limits` `zipfile` `UserWarning: Duplicate name: 'x'` (test kasıtlı yinelenen ZIP üyesi üretir).
- Bu rapor yalnızca bu kanıt bölümünü ekleyen sonraki bir commit ile güncellendi; o commit kod/test değiştirmez. Son PR HEAD'i ile bu SHA arasındaki fark ve son HEAD üzerindeki yeniden koşu PR açıklamasında raporlanır.

---

## C — Kalan Risk ve Kapanış Kapısı

- **Kalan risk (PROVEN, bu ortam):** OpenBLAS'ın çıkışsız yeniden deneme döngüsü bir üçüncü taraf kusurudur ve ortadan kalkmadı; düzeltme uçurumu 128 MiB'den **80–104 MiB**'e (konfig alt sınırının ~24 MiB altına) taşıdı. Farklı numpy/OpenBLAS/OR-Tools sürümlerinde bu pay değişebilir (**HYPOTHESIS**). Koruma: `test_http_worker_import_does_not_map_qiskit` + 128 MiB 507 testi. Daha güçlü bir savunma (ör. numpy yüklenmeden önce adres alanı payı ön kontrolü veya numpy/OpenBLAS sürüm sabitleme) ayrı bir karar konusudur; bu PR'da uygulanmadı.
- **Issue #25 kapanış önerisi — kapsam ve artık risk değerlendirmesi:**
  - *Kanıtlanan:* 504 mekanizması (OpenBLAS çıkışsız ENOMEM döngüsü) ve uygulama kusuru (eager qiskit importu) **PROVEN**; tetikleyici sınıfı güncel baz kodda gerçek HTTP ile 504 olarak yeniden üretildi (≤128 KiB env sapması); düzeltme sonrası aynı koşulda 507, regresyon testiyle bağlı.
  - *Kanıtlanmayan (saklanmaz):* Tarihsel PR #24 koşusunun **birebir** ortamı yeniden kurulamadı; o koşudaki sapma kaynağının env boyutu/ASLR hizalaması olduğu **HYPOTHESIS**. Standart ortamda, saf baz kodda tarihsel iki-test sırası ile 504 **NOT_REPRODUCED** (500/507 görüldü). Yani tarihsel vakayla *aynı mekanizma* gösterildi, *aynı koşu* değil.
  - *Artık risk:* OpenBLAS döngüsü üçüncü taraf kusuru olarak duruyor. Bu ortamda uçurum 80–104 MiB'de; konfig alt sınırı (128 MiB) ile arada yalnızca ~24 MiB pay var. Farklı numpy/OpenBLAS/OR-Tools/CPython sürümü, farklı başlangıç importları (ör. ileride worker yoluna giren yeni bir ağır bağımlılık), daha büyük ortam/ASLR sapması veya farklı çekirdek/libc koşullarında başlangıç VmSize'ı büyürse uçurum tekrar 128 MiB'e (veya üstüne) kayabilir ve 504 **yeniden tetiklenebilir** (HYPOTHESIS; bu ortamda gözlenmedi). Erken uyarı: `test_http_worker_import_does_not_map_qiskit` (yalnız qiskit/Aer'i yakalar) + 128 MiB 507 testi (yalnız bu ortamda/sürümde). Genel bir koruma (numpy öncesi adres alanı payı ön kontrolü, alt sınırı yükseltme veya bağımlılık sürüm sabitleme) uygulanmadı; ayrı karar konusudur.
  - *Öneri:* Kapanış kriterinin ilk koşulu (tarihsel sapma mekanizmasıyla yeniden üretildi, düzeltildi, regresyonla bağlandı) karşılanıyor. Issue #25'in yukarıdaki HYPOTHESIS/NOT_REPRODUCED notları ve artık risk açıkça kayda geçirilerek kapatılması, artık riskin ayrı bir izleme maddesi olarak açılması *önerilir*. **Otomatik kapatılmadı**; Issue #25 ve #94 ChatGPT incelemesi + insan onayı sonrasına kadar **OPEN — fix proposed**.
- **Issue #66:** G3b `NOT_RUN` → `INTEGRATION_PASS` (gerçek uvicorn + loopback TCP kapatma; worker mock süreç ağacı, gerçek çözücü hesaplaması değil). G11 insan UAT **NOT_RUN**; pilot **CONDITIONAL**. READY ilanı yok.
