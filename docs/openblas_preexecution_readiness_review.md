# Issue #155 — OpenBLAS Dinamik Doğrulama Yürütme Öncesi Hazırlık İncelemesi (`NO_RUN`)

> **DURUM: `NO_RUN` / `B1_B2_B3_REWORK_CLOSED_MOCK_ONLY` / `AWAITING_SEPARATE_HUMAN_APPROVAL`**
>
> Bu belge, Issue #155 bağımsız `READ_ONLY` güvenlik denetiminde (`#7085425416`) saptanan **B1, B2 ve B3** engellerinin yalnızca saf kod, `MOCK_ONLY` testler ve `NO_RUN` protokol düzeltmeleriyle kapatıldığını belgeler. Bu çalışma **gerçek süreç, worker, çözücü, HTTP, `RLIMIT_AS`, `LD_DEBUG`, `/proc`, `prctl`, OS sinyali, watchdog, cgroup/systemd/D-Bus veya QPU/108 yürütmesi içermez** ve tek başına deney yürütme izni **değildir**.

- **Taban Commit:** `main` = `9b9ed37c2d78d4e68d8c72a3b7fa1afc99e14b40` (PR #278 `MERGED`)
- **Görev Referansları:** Issue #155 — Denetim `#7085425416`, REWORK Görevi `#7085983426`
- **Korunan Kayıt Durumları:** Issue #155 **OPEN**, Issue #66 **OPEN**, Issue #96 **CLOSED**
- **Çalışma Zamanı Çözümü:** **`OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED`**
- **Değişmeyen Sistem Sınırları:** `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`, Stage 1A `STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / BLOCKED / NO_RETRY / NO_LIVE_GO`.

---

## 1. B1 / B2 / B3 Kapanış Matrisi (`MOCK_ONLY` + `NO_RUN` Protokol)

| Blocker | Denetim Bulgusu (`#7085425416`) | Uygulanan Saf / `MOCK_ONLY` / Doküman Kapanışı | Doğrulama Kanıtı |
| :---: | :--- | :--- | :--- |
| **B1** | `P2` stdout JSON'unda üst-seviye `validation_status` beklentisi (`http_worker.py:150` iç `result.validation_status` üretir); `P2` girdi zarfı uyumsuzluğu; case-sensitive `RESOURCE_LIMIT` kontrolü nedeniyle glibc küçük harfli `cannot allocate memory` kaçırılması ve ilgisiz uyarı metinlerinden sahte olumlu riski. | `qit_solver/openblas_mock_validation.py`: `validate_target_stdout_json(TARGET_P2)` artık yalnızca kanonik `{"status":"ok","result":{"validation_status":"VALID",...}}` biçimini kabul eder, düz/eski veya çelişkili (`is_feasible=False`, `objective_integrity_status!="MATCH"`) çıktıları fail-closed reddeder. `get_p2_cpsat_minimal_problem_spec()` ve `validate_p2_request_envelope()` saf veri olarak `http_worker.run()` (`kind`/`solver`/`problem`/`cp_sat`) şemasıyla hizalandı. `has_explicit_resource_limit_evidence()` `http_execution.py:130-140` ile uyumlu vaka duyarsız (`cannot allocate memory`, `out of memory`, `failed to map segment`, `std::bad_alloc`, `memoryerror`, `enomem`) ve satır-bağlam duyarlı hale getirildi (ilgisiz `WARNING:`/`UserWarning:`/`INFO:`/`DEBUG:` satırları sahte `RESOURCE_LIMIT` üretmez). | `tests/test_openblas_mock_validation.py` B1 testleri (`test_b1_*`) — **PASS** (`MOCK_ONLY`) |
| **B2** | `LD_DEBUG_OUTPUT=<prefix>` dosyasının glibc tarafından `<prefix>.<pid>` biçiminde yazılması, alt-süreç `.PID` dosyalarının taranması, boyut/kesinti sınırı ve `OK` vs erken `128 MiB` `RESOURCE_LIMIT` için nesnel tamlık olayının tanımlanmaması. | `docs/openblas_dynamic_validation_protocol_NO_RUN.md` (Bölüm 5.1) ve `qit_solver/openblas_mock_validation.py` (`evaluate_ld_debug_trace_bundle`, `LD_DEBUG_MAX_TRACE_BYTES=16 MiB`): `<run_dir>/ld_debug.log.<worker_pid>` + tüm `<run_dir>/ld_debug.log.<child_pid>` dosyalarının taranması, 16 MiB boyut/kesinti sınırı ve nesnel tamlık kuralları (`OK` için tüm dosyalarda `calling fini:`, erken `128 MiB` `RESOURCE_LIMIT` için **worker ve her çocuk iz dosyasında bağımsız** `calling fini:` veya kendi kesintisiz bağlayıcı init/file + `ENOMEM`/`failed to map segment`/`cannot allocate memory` kaydı; tek worker ENOMEM'i eksik çocuk izini asla `OBSERVED_ZERO` sayamaz, aksi halde **daima `NOT_OBSERVED`**, `RESOLVED` yasak) tanımlandı. | `tests/test_openblas_mock_validation.py` B2 testleri (`test_b2_*`) — **PASS** (`MOCK_ONLY`) |
| **B3** | Watchdog ölümü/yetim süreç riskine karşı `PR_SET_PDEATHSIG` + `getppid()` koruması yok; hızlı çıkışta reap öncesi `/proc/<pid>/stat` okuması ve `rfind(')')` ayrıştırması tanımlı değil; PGID'den kaçan child sınırı ve `MALLOC_ARENA_MAX=2` tutarlılığı eksik; `bounded_stderr_tail()` gerçek redaksiyon yapmıyor. | `docs/openblas_dynamic_validation_protocol_NO_RUN.md` (Bölüm 2.1, 3, 5.2) ve `qit_solver/openblas_mock_validation.py`: gelecekteki adaptör için `PR_SET_PDEATHSIG=SIGKILL` + `getppid()`, reap öncesi `/proc/<pid>/stat` + `parse_proc_stat_line()` (`rfind(')')`), PGID kaçış sınırı (`PR_SET_CHILD_SUBREAPER` notu), `MALLOC_ARENA_MAX=2` tutarlılığı ve her hücrede zorunlu `pdeathsig_configured` / `proc_stat_read_before_reap` (eksik anahtar veya bool dışı değer `REJECTED_FAIL_CLOSED`) fail-closed kontrolleri eklendi. `bounded_stderr_tail()` artık `redact_sensitive_text()` ile yerel ev dizinlerini, kullanıcı adlarını, Bearer/API/GitHub/AWS anahtarlarını ve parola/token çiftlerini maskeler; `validate_evidence_bundle()` maskelenmemiş sızıntıyı `STDERR_TAIL_UNREDACTED_SENSITIVE_DATA` ile reddeder. | `tests/test_openblas_mock_validation.py` B3 testleri (`test_b3_*`) — **PASS** (`MOCK_ONLY`) |

---

## 2. Yeniden Denetim İçin Karar Desteği (`STATIC_AUDIT_PASS` vs `REWORK_REQUIRED`)

- **Üretim Kodu Dokunulmazlığı:** `qit_solver/http_worker.py`, `qit_solver/http_execution.py`, çözücüler ve HTTP API dosyalarında **hiçbir değişiklik yapılmamıştır**.
- **Statik İzolasyon ve İnertlik:** `qit_solver/openblas_mock_validation.py` ve `tests/test_openblas_mock_validation.py` statik AST taramasıyla `subprocess`, `os`, `signal`, `resource`, `ctypes`, `socket`, `http`, `asyncio`, `ortools`, `numpy`, `scipy`, `qiskit` ve Stage 1A modüllerinden tamamen arındırılmıştır; varsayılan `InertMockBackend` her çağrıda `InertExecutionError` fırlatır.
- **Saf/Mock Test Kanıtı:** `tests/test_openblas_mock_validation.py` (**89/89 PASS**) + `tests/test_openblas_static_imports.py` (**127/127 PASS**) = **216/216 PASS** (0 gerçek süreç/worker/solver/HTTP/host eylemi).
- **Önerilen Yeniden Denetim Kapısı:** Bağımsız inceleyici B1/B2/B3 kapanışını doğruladığında statik hazırlık kapısı `REWORK_REQUIRED` durumundan **`STATIC_AUDIT_PASS` / `GO_FOR_SEPARATE_APPROVAL_REVIEW`** düzeyine yükseltilebilir; yeni bir teknik engel görülürse `REWORK_REQUIRED` sürdürülür.

---

## 3. Kalan Riskler ve Ayrı Açık İnsan Onayı Zorunluluğu

1. **Çalışma Zamanı Kanıtı Hâlâ Yok:** Gerçek Linux `RLIMIT_AS` (`128/512 MiB`), gerçek `LD_DEBUG=libs`, gerçek `/proc` gözlemi ve kurulu `ortools` C++/pybind11 ikililerinin gerçek bellek haritası henüz ölçülmemiştir (`OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED`).
2. **Gerçek Yürütme Adaptörü Eklenmemiştir:** `start_new_session=True`, `prctl(PR_SET_PDEATHSIG, SIGKILL)`, reap öncesi `/proc` ve `LD_DEBUG_OUTPUT` toplayıcısını uygulayan gerçek yürütme kodu bu PR'da yoktur.
3. **PGID Kaçış Sınırı:** Stage 1A cgroup/systemd yeniden kullanılmadığından, bir torun sürecin `setsid()`/`setpgid()` ile PGID değiştirmesi salt PGID taramasının kapsamı dışındadır (gelecekteki adaptörde `PR_SET_CHILD_SUBREAPER` ile azaltılacak ve kanıt raporunda açıkça taşınacaktır).
4. **Ayrı Açık İnsan Onayı Zorunluluğu:** `STATIC_AUDIT_PASS` / `GO_FOR_SEPARATE_APPROVAL_REVIEW` dahi tek başına **yürütme yetkisi değildir**. Gerçek yürütme adaptörünün geliştirilmesi ve `docs/openblas_dynamic_validation_protocol_NO_RUN.md` içindeki 8 koşuluk tek seferlik (`NO_RETRY`, `120 s` tavan, izole worktree, yerel pilota ve `/home/vest/QIT` ağacına dokunmadan) protokolün çalıştırılması için **insan operatörün ayrı ve açık onayı** zorunludur.
