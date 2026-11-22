# Issue #155 — OpenBLAS Dinamik Doğrulama `MOCK_ONLY` Ölçüm Altyapısı Devir Raporu

- **Tarih:** 2026-11-22
- **Taban Commit:** `origin/main` `ea7e2ec484c319c2a4e844e37ff45bea17c1bd80` (PR #277 merge commit'i)
- **Görev Referansı:** Issue #155, Yorum `#7076144878`
- **İlişkili Kayıtlar:** Issue #155 (**OPEN**), Issue #66 (**OPEN**), Issue #96 (**CLOSED**)
- **Protokol Durumu:** `docs/openblas_dynamic_validation_protocol_NO_RUN.md` — **`NO_RUN / PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_HUMAN_APPROVAL`**

---

## 1. Kanıt Sınıflandırması ve Nihai Hüküm

| Eksen | Statü | Açıklama |
| :--- | :--- | :--- |
| **`MOCK_ONLY` Altyapı ve Kabul Mantığı** | **`MOCK_ONLY / SIMULATED_ACCEPTANCE_LOGIC_PASS`** | 8 hücreli saf veri planı, varsayılan inert backend, sahte telemetri durum makinesi, fail-closed kanıt doğrulayıcısı ve negatif regresyonlar doğrulandı. |
| **OpenBLAS Çalışma Zamanı Çözümü** | **`OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED`** | Bu görevde hiçbir gerçek süreç, worker, çözücü, HTTP sunucusu, `RLIMIT_AS` deneyi, `LD_DEBUG` uygulaması, `/proc` host taraması veya sinyal gönderimi **çalıştırılmamıştır**. `MOCK_ONLY` kanıtı asla gerçek çalışma zamanı `RESOLVED` vermez. |

> **Değişmeyen Sistem Sınırları:** Ana projede `RLIMIT_AS=512MiB` korunur; `1152_BLOCKED`, `108_RUN_NO_GO` ve Stage 1A statüsü (`STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / BLOCKED / NO_RETRY / NO_LIVE_GO`) değişmez. Issue #155 **OPEN**, Issue #66 **OPEN**, Issue #96 **CLOSED** kalır.

---

## 2. Görev Kapsamı ve Teslim Edilen Bileşenler

1. **Varsayılan İnert Saf Veri/Plan ve Durum Makinesi Modülü (`qit_solver/openblas_mock_validation.py`):**
   - `docs/openblas_dynamic_validation_protocol_NO_RUN.md` protokolündeki 8 hücreyi (`DYN-01`..`DYN-08`), `128/512 MiB` (`134217728` / `536870912` bayt), ebeveyn `OPENBLAS_NUM_THREADS=1/4`, `P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT` (`10.0 s`) ve `P2_CPSAT_MINIMAL` (`15.0 s`) hedeflerini ve `120.0 s` oturum tavanını saf değişmez veri (`ProtocolCell`, `CANONICAL_MATRIX`, `build_inert_protocol_plan()`) olarak tanımlar.
   - Gerçek alt-süreç başlatan, `os`/`subprocess`/`signal`/`resource`/`asyncio`/Stage 1A modüllerini içe aktaran hiçbir yürütme kodu içermez (statik AST testiyle korunur).
   - Varsayılan `InertMockBackend` her çağrıda `InertExecutionError` fırlatarak modülü tamamen inert tutar.
   - `ScriptedFakeBackend` ve saf durum makinesi (`evaluate_simulated_run`, `run_mock_validation_session`, `verify_pgid_ownership`, `classify_openblas_trace`) ile şu senaryoları deterministik olarak işler:
     - 4 ayrık durum: `OK`, `RESOURCE_LIMIT`, `HUNG_KILLED`, `UNKNOWN` (gerektiğinde `UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`).
     - OpenBLAS kütüphane izleme durumu: `OBSERVED_ZERO`, `OBSERVED_MATCH`, `NOT_OBSERVED` (eksik/kısmi iz asla `0` sayılmaz; `openblas_maps_match_count=None` ve `matched_libraries=None` kalır).
     - PID yeniden kullanımı (`starttime_ticks` uyuşmazlığı), PGID uyuşmazlığı, `/proc` örnekleme yarışı, zaman aşımı, erken watchdog ölümü/durdurulması, sinyal yetkisizliği (`EPERM`) ve canlı/belirsiz residual child durumları.
     - Sahiplik doğrulanamazsa **sıfır sinyal** gönderimi ve ilk başarısızlıkta derhal durma (`NO_RETRY`).
   - Fail-closed kanıt doğrulayıcısı (`validate_evidence_bundle`):
     - `git_head_sha`, sürüm bilgileri, 8/8 matris tamlığı, wall time, exit/status, VM metrikleri (`null` koruması), `stdout_sha256` / `stderr_sha256`, `stderr_tail_redacted <= 1024 B`, PGID sahipliği, residual child ve OpenBLAS iz bütünlüğünü denetler.
     - Sahte onay (`human_approval_granted=True`, `human_approval_token`), sahte birincil mod (`execution_mode != "MOCK_ONLY"`) veya `MOCK_ONLY` üzerinden `RESOLVED` iddiası (`REJECTED_FAIL_CLOSED`) fail-closed reddedilir; `real_runtime_resolved` her zaman `False`, `openblas_runtime_resolution` her zaman `"NOT_RESOLVED"` kalır.

2. **Saf/Mock ve Negatif Regresyon Test Paketi (`tests/test_openblas_mock_validation.py`):**
   - **37 yeni saf/mock test** (0 gerçek subprocess/solver/worker/HTTP/bellek/host eylemi):
     - Statik AST kaynak taraması (hem modül hem test dosyası için sıfır yasak import) ve varsayılan inertlik testi.
     - 8 hücreli saf plan sözleşmesi ve pozitif simüle kabul mantığı testleri (`SIMULATED_ACCEPTANCE_LOGIC_PASS`, `openblas_runtime_resolution == "NOT_RESOLVED"`).
     - Saf durum makinesi testleri: PID reuse, PGID uyuşmazlığı, `/proc` yarışı, doğrulanmış sahiplikte `HUNG_KILLED`, sinyal yetkisizliği (`EPERM`), erken watchdog kaybı, residual child (`1` ve `None`), `OBSERVED_MATCH` erken durdurma (`NO_RETRY`).
     - Zorunlu negatif regresyon testleri: 7/8 koşu, duplicate `run_id`, P1/P2 yanlış eşleme, 128/512 dışı `RLIMIT_AS` (`96/256/1152 MiB`), hatalı thread (`0/2/8`), `HUNG_KILLED`, `UNKNOWN`, `NOT_OBSERVED`, `128 MiB` `RESOURCE_LIMIT` altında eksik iz ve `0`'a zorlama girişimi, izlenemeyen kütüphane kimliği/kaynağı, residual child, belirsiz PGID sahipliği, erken watchdog kaybı, yanlış SHA-256 hash (biçim + içerik uyuşmazlığı), sahte onay/kanıt ve `RESOLVED` yükseltme girişimi.

---

## 3. Yalnız İzinli Test ve Doğrulama Sonuçları

Çalıştırılan tüm test dosyaları çalıştırma öncesinde satır satır denetlenmiş; gerçek subprocess, solver, worker, HTTP sunucusu, `TestClient`, bellek probu veya host `/proc`/sinyal işlemi içermedikleri doğrulanmıştır.

- **Komut:** `python3 -m pytest -v -p no:cacheprovider tests/test_openblas_mock_validation.py tests/test_openblas_static_imports.py`
- **Sonuç:** **164 passed, 0 failed, 0 skipped** (`0.62s`)
  - `tests/test_openblas_mock_validation.py`: **37/37 PASS** (`MOCK_ONLY` altyapı, durum makinesi, statik AST tarama ve negatif regresyonlar)
  - `tests/test_openblas_static_imports.py`: **127/127 PASS** (PR #277 statik import kapanışı ve sözleşme regresyonu)
- **Biçim Kontrolü:** `git diff --check origin/main` — **PASS (0 hata)**

---

## 4. Gerçek Dinamik Ölçüm İçin Kalan Eksikler

Bu `MOCK_ONLY` altyapısı, gerçek dinamik doğrulamanın **veri sözleşmesini, durum makinesini ve fail-closed kanıt kapısını** hazırlar; ancak gerçek çalışma zamanı kanıtı için aşağıdaki adımlar hâlâ **eksiktir** ve ayrı insan onayı olmadan uygulanamaz:

1. **Gerçek Yürütme Backend'i Yok:** `start_new_session=True` ile alt-süreç başlatan, `RLIMIT_AS` (`128/512 MiB`) ve `OPENBLAS_NUM_THREADS=1/4` uygulayan dış watchdog yürütücüsü bu PR'da kasıtlı olarak eklenmemiştir.
2. **Gerçek `LD_DEBUG=libs` ve `/proc` Gözlemcisi Yok:** İzole geçici dosyaya `LD_DEBUG=libs` yazımı, `/proc/<pid>/stat` (`pid`/`pgid`/`starttime`) okuma, `/proc/<pid>/status` (`VmPeak`/`VmSize`/`VmRSS`) örnekleme ve `/proc/*/stat` residual child doğrulaması henüz gerçek sistem üzerinde uygulanmamıştır.
3. **Gerçek C++/pybind11 İkili Yükleme Kanıtı Yok:** Kurulu `ortools.sat.python.cp_model_helper` ve `ortools.util.python.sorted_interval_list` ikililerinin gerçek Linux bellek alanında `libscipy_openblas64_` yükleyip yüklemediği ve `128 MiB` altında `HUNG_KILLED` üretip üretmediği henüz ölçülmemiştir.

---

## 5. Tek Açık İnsan Karar Kapısı

Aşağıdaki tek karar insan operatör tarafından açıkça verilmedikçe gerçek yürütme kodu eklenmez ve dinamik doğrulama protokolü **çalıştırılmaz**:

> **İnsan Operatör Kararı (Onay / Ret):**
> *"İzole disposable worktree/ortamda, çalışan yerel pilota dokunmadan, Stage 1A cgroup/systemd/ledger kullanmadan ve ilk başarısızlıkta duracak (`NO_RETRY`) şekilde `docs/openblas_dynamic_validation_protocol_NO_RUN.md` içindeki 8 koşuluk (`128/512 MiB`, `OPENBLAS_NUM_THREADS=1/4`) dinamik doğrulama protokolünün gerçek yürütme adaptörünün geliştirilmesini ve çalıştırılmasını **ONAYLIYORUM / REDDEDİYORUM**."*
