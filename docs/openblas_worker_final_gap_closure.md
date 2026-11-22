# Issue #155 — Klasik HTTP Worker Import Açıklarının Kapatılması (Statik Çözümleme ve Kod Düzeltmesi)

- **Tarih:** 2026-11-22
- **Taban Commit:** `origin/main` `50f155c569e43fe810b68b40eac22644d07bff3c` (PR #276 merge commit'i)
- **İlişkili Kayıtlar:** Issue #155 (**OPEN**), Issue #66 (**OPEN / CONDITIONAL**), Issue #96 (**CLOSED** — mevcut durum değiştirilmedi), PR #156 (önceki `_cp_sat_lite` sıfır-NumPy adaptörü), PR #276 (`http_worker` → `evidence_classification` benchmark ayrıştırması)
- **Kapsam Sınırı:** Bu belge yalnızca statik AST analizi, minimal kod düzeltmeleri ve saf/mock test kanıtlarını kapsar. Gerçek worker, subprocess, HTTP, solver, benchmark, bellek probu veya host deneyi **çalıştırılmamıştır**.

---

## 1. Nihai Hüküm (İki Ayrı Statü)

| Değerlendirme Ekseni | Statü | Gerekçe |
| :--- | :--- | :--- |
| **Kod ve Statik Import Düzeltmesi** | **`STATIC_CODE_REMEDIATION_PASS`** | `qit_solver/__init__.py`, `qit_solver/adapter.py` ve `qit_solver/http_worker.py` üzerindeki kalan tüm gereksiz eager importlar kapatıldı; klasik worker açılış kapanışı 30 → 18 modüle indirildi; 127/127 saf/mock regresyon testi PASS. |
| **OpenBLAS Çalışma Zamanı Çözümü** | **`OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED`** | Gerçek dinamik ölçüm (`128/512 MiB` `RLIMIT_AS`, `OPENBLAS_NUM_THREADS=1/4`, `VmPeak` ve `.so` bellek haritası) bu görevde çalıştırılmamıştır. Dinamik kanıt olmadan `RESOLVED` ilan edilemez. |

> **Değişmeyen Sistem Kısıtları ve Kararlar:** `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`, `STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / CLEANUP_INDETERMINATE_UNKNOWN / GLOBAL_HOST_CLAIM_NOT_ENFORCED / BLOCKED / NO_RETRY / NO_LIVE_GO` ve Issue #155 (OPEN), Issue #66 (OPEN/CONDITIONAL), Issue #96 (CLOSED) statüleri bu değişiklikle değişmez.

---

## 2. Klasik Yol İçin Transitif Statik Import Grafiği (AST Analizi)

`http_execution.execute()` her HTTP çözücü isteği için Linux alt-sürecinde `sys.executable -m qit_solver.http_worker` komutunu başlatır (`qit_solver/http_execution.py`). Python paket yükleme kuralı gereği `qit_solver/__init__.py` modülü, `qit_solver/http_worker.py` çalıştırılmadan **önce** yürütülür.

### 2.1. Düzeltme Öncesi (`50f155c`) Saptanan Kalan Açıklar

PR #156 ve PR #276 sonrasında bile klasik worker açılışında 3 somut statik import açığı kalmıştı:

1. **`qit_solver/__init__.py` (20 eager alt-modül, 27 transitif iç modül):**
   - `python -m qit_solver.http_worker` başladığında `http_worker.py` satır 13–20'deki `OPENBLAS_NUM_THREADS=1` savunma bloğu çalışmadan **önce** `qit_solver/__init__.py` yürütülüyor ve worker'ın normal akışta hiç gereksinim duymadığı `adversarial_generator`, `scaling_generator`, `decomposition`, `intake`, `random_search`, `adapter` → `quantum_search` → `quantum_encoding` / `quantum_decoding` / `quantum_defaults` / `quantum_repair` zincirini yüklüyordu.
2. **`qit_solver/adapter.py` (satır 31 ve 35):**
   - `from qit_solver.random_search import random_candidate` ve `from qit_solver.quantum_search import quantum_candidate` üst düzeyde (eager) yükleniyordu. `http_worker` → `service` → `registry` → `adapter` zinciri nedeniyle her klasik istekte (`cp_sat`, `exact_reference`, `classical_heuristic`) 6 kuantum/rastgele modülü gereksiz yere yükleniyordu.
3. **`qit_solver/http_worker.py` (satır 24):**
   - `from qit_solver.decision import solve_and_analyze, compare_solvers, scenario` üst düzeyde (eager) yükleniyordu; oysa normal `kind="solve"` akışı `decision` modülünü hiç çağırmaz.

### 2.2. Düzeltme Sonrası Modül Bazlı Statik Import Haritası

| Modül | Üst Düzey (`eager`) İç Bağlar (`qit_solver.*`) | Tembel (`lazy`) İç Bağlar | Üçüncü Taraf / C Uzantısı Bağları |
| :--- | :--- | :--- | :--- |
| `qit_solver/__init__.py` | *(yok — 0 eager alt-modül)* | `_LAZY_EXPORTS` (PEP 562 `__getattr__`) | *(yok)* |
| `qit_solver/http_execution.py` | *(yok)* | *(yok)* | Yalnız stdlib (`asyncio`, `resource`, `signal`, `os`, `sys`) |
| `qit_solver/http_worker.py` | `constants`, `evidence_classification`, `exceptions`, `model`, `optimality`, `scheduling`, `service`, `validator` | `decision` (yalnız `decision_*` isteklerinde) | *(yok)* |
| `qit_solver/evidence_classification.py` | `constants`, `optimality` | *(yok)* | *(yok)* |
| `qit_solver/service.py` | `competition`, `constants`, `exceptions`, `execution_plan`, `model`, `optimality`, `registry`, `scheduling`, `selector`, `validator` | `scheduling_service` | *(yok)* |
| `qit_solver/registry.py` | `adapter`, `constants`, `exceptions` | *(yok)* | *(yok)* |
| `qit_solver/adapter.py` | `classical_heuristic`, `constants`, `cp_sat`, `exact_reference`, `exceptions`, `model`, `scheduling`, `validator` | `quantum_search`, `random_search`, `decomposition`, `p5_s4b_pilot` | *(yok)* |
| `qit_solver/scheduling.py` | `constants`, `exceptions`, `model`, `validator` | `cp_sat` | *(yok)* |
| `qit_solver/scheduling_service.py` | `exceptions`, `optimality`, `registry`, `scheduling` | *(yok)* | *(yok)* |
| `qit_solver/decision.py` | `exceptions`, `model`, `optimality`, `scheduling`, `service`, `validator` | *(yok)* | *(yok)* |
| `qit_solver/exact_reference.py` | `exceptions`, `model`, `validator` | *(yok)* | *(yok)* |
| `qit_solver/classical_heuristic.py` | `constants`, `exceptions`, `model`, `validator` | *(yok)* | *(yok)* |
| `qit_solver/cp_sat.py` | `constants`, `exceptions`, `model`, `validator` | `_cp_sat_lite` (yalnız `_get_cp_model()` çağrısında) | Üst düzeyde yalnız `importlib.util.find_spec("ortools")` (modül yüklemez) |
| `qit_solver/_cp_sat_lite.py` | *(yok)* | *(yok)* | `ortools.sat.python.cp_model_helper`, `ortools.util.python.sorted_interval_list` (resmi `cp_model` yok) |
| `qit_solver/lower_bound.py` *(worker dışı)* | `model` | *(yok)* | Tembel (işlev içi `lp_lower_bound()`): `numpy`, `scipy.optimize`, `scipy.sparse` |

### 2.3. Yürütme Akışlarına Göre Ayrım

1. **Normal klasik giriş (`kind="solve"` — `exact_reference` / `classical_heuristic`):**
   - `python -m qit_solver.http_worker` → `qit_solver/__init__.py` (0 alt-modül) → `http_worker.py` thread-guard (`OPENBLAS_NUM_THREADS=1` vb.) → 18 saf klasik Python modülü.
   - `ortools`, `numpy`, `scipy`, `pandas`, `qiskit`, `decision`, `benchmark`, `lower_bound`, `quantum_*`, `random_search` **hiç yüklenmez**.
2. **Klasik CP-SAT seçeneği (`kind="solve"`, `solver="cp_sat"` veya `auto` → CP-SAT):**
   - Başlangıç kapanışı aynı 18 saf klasik modüldür.
   - Yalnız çözücü çağrısı sırasında `cp_sat._get_cp_model()` → `qit_solver._cp_sat_lite` → `ortools.sat.python.cp_model_helper` ve `ortools.util.python.sorted_interval_list` yüklenir. QIT Python kaynak kodunda resmi `ortools.sat.python.cp_model`, `numpy`, `scipy` veya `pandas` importu yoktur.
3. **Karşılaştırma ve karar destek yolları (`kind="decision_solve" | "decision_compare" | "decision_scenario"`):**
   - `qit_solver.decision` yalnızca bu dallara girildiğinde tembel olarak yüklenir. `compare_solvers()` klasik yarışma planını kullanır (`quantum_included: False`).
4. **Adaptive LNS yolu (`solver="adaptive_lns"` / `"adaptive_lns_matched"`):**
   - `AdaptiveLNSAdapter.solve()` içinde `decomposition` ve (gerekirse) `p5_s4b_pilot` tembel olarak yüklenir; klasik `cp_sat` / `exact_reference` / `classical_heuristic` yollarını etkilemez.
5. **Deneysel `quantum_local` ve rastgele kontrol yolları (klasik yoldan ayrı):**
   - `QuantumLocalAdapter.solve()` → lazy `quantum_search` → lazy `quantum_execution` → `constraint_preserving_quantum` (`numpy`/`qiskit` yalnızca bu deneysel simülatör yolundadır).
   - `RandomRawAdapter.solve()` / `RandomRepairedAdapter.solve()` → lazy `random_search`.
   - Bu yollar klasik worker başlangıcına artık **hiç** dahil değildir ve klasik yol ile karıştırılmaz.

### 2.4. Üçüncü Taraf C Uzantılarında Statik Çıkarımın Sınırı

Statik AST incelemesi yalnızca QIT'in Python kaynak dosyalarındaki `import` deyimlerini kesin olarak doğrular. Kurulu üçüncü taraf ikili C++/pybind11 uzantılarının (`ortools.sat.python.cp_model_helper`, `ortools.util.python.sorted_interval_list` ve bunların `DT_NEEDED` zincirleri veya çalışma zamanı `dlopen`/`PyImport_ImportModule` çağrıları) `libscipy_openblas64_` ya da başka BLAS/NumPy ikililerini bellek alanına haritalayıp haritalamadığı **statik analizle kanıtlanamaz**. Bu nedenle OpenBLAS çalışma zamanı riski için ayrı, insan onaylı dinamik doğrulama protokolü (`docs/openblas_dynamic_validation_protocol_NO_RUN.md`) zorunludur.

---

## 3. Gerçekten Düzeltilenler ve Kalanlar

### Gerçekten Düzeltilenler (Bu Değişiklikte)
- **`qit_solver/__init__.py`:** 20 eager alt-modül importu PEP 562 `_LAZY_EXPORTS` + `__getattr__` + `__dir__` yapısına dönüştürüldü; `qit_solver.__all__` ve `from qit_solver import intake` (submodule import sonrası bile callable kalma) uyumluluğu korundu. Paket açılışındaki eager alt-modül sayısı **27 → 1** (`qit_solver`) oldu.
- **`qit_solver/adapter.py`:** `quantum_candidate` ve `random_candidate` üst düzey importları kaldırılarak lazy `_get_quantum_candidate()` / `_get_random_candidate()` ve geriye uyumlu `__getattr__` eklendi.
- **`qit_solver/http_worker.py`:** `decision` importu `decision_solve` / `decision_compare` / `decision_scenario` dallarına alındı.
- **Toplam statik daralma:** `python -m qit_solver.http_worker` eager transitif kapanışı **30 → 18** modüle düştü (12 gereksiz modül kaldırıldı); `http_worker.py` thread-guard bloğunun tüm `qit_solver.*` alt-modüllerinden önce çalışması garanti altına alındı.
- **Bağımlılık değişikliği yok:** `requirements.txt` veya paket sürümlerine dokunulmadı.

### Kalanlar (Dinamik Doğrulama Gerektirenler)
- Kurulu ortamda `128 MiB` ve `512 MiB` `RLIMIT_AS` + `OPENBLAS_NUM_THREADS=1/4` kombinasyonlarında gerçek alt-süreç `VmPeak`, `/proc/<pid>/maps` (`libscipy_openblas64_` izi) ve asılma (`HUNG_KILLED`) davranışının ölçülmesi.
- Bu ölçümler yürütülmeden Issue #155 kapatılamaz ve `OPENBLAS_RUNTIME_RESOLUTION` statüsü `RESOLVED` yapılamaz.

---

## 4. Saf ve Mock Regresyon Doğrulaması

- **Çalıştırılan tek test dosyası:** `tests/test_openblas_static_imports.py`
- **Komut:** `python3 -m pytest -q -p no:cacheprovider tests/test_openblas_static_imports.py`
- **Sonuç:** **127 passed, 0 failed, 0 skipped** (0.93s)
- **Güvenlik denetimi:** Test dosyası çalıştırılmadan önce satır satır incelendi; hiçbir test gerçek çözücü, gerçek alt-süreç, HTTP sunucusu, `TestClient` veya gerçek worker başlatmaz. Önceki yanlış `sci01` test seçimi tekrarlanmadı.
- **Kapsanan sözleşmeler:**
  1. `qit_solver/__init__.py` sıfır eager alt-modül sözleşmesi ve `http_worker` 18 modüllük klasik-only transitif AST kapanışı.
  2. `http_worker.py` thread-guard env bloğunun ilk `qit_solver.*` importundan önce gelmesi.
  3. `cp_sat.py` ve `_cp_sat_lite.py` içinde resmi `cp_model` / `numpy` / `scipy` / `pandas` bulunmaması.
  4. Eski API uyumluluğu: `qit_solver.__all__` ile `_LAZY_EXPORTS` + belgelenmiş 5 `_LEGACY_NON_ALL_EXPORTS` tam uzlaştırması; `_LAZY_EXPORTS` içindeki **tüm 97 sembol** için parametrik kanonik hedef çözümleme ve idempotence; `from qit_solver import *` sözleşmesi; `qit_solver.intake` vs `qit_solver.intake` alt-modülü çakışmasında **iki import sırası** ve idempotence; `adapter.__getattr__`; `benchmark.evidence_class is evidence_class` (14 parametrik kanıt sınıflandırma vakası).
  5. Geçersiz sonuç / sahte veya mint edilmemiş kanıtın `PROVEN_OPTIMAL` seviyesine terfi edememesi (`optimality.proof_status`, `http_worker._verify`).
  6. Sınırlı bellek (`>=128 MiB`, varsayılan `512 MiB`), zaman aşımı (`30s`/`120s`), eşzamanlılık (`max_active=2`), `503/504/507/500` HTTP hata eşleme ve mock süreç temizliği (`ExecutionConfig`, `SolverCapacity`, mock `http_execution.execute`, `api._execution_error`).
- **Sınırlamalar:** Bu testler gerçek C uzantısı yüklemesini, `libscipy_openblas64_` bellek haritalamasını, gerçek `RLIMIT_AS` çekirdek davranışını veya uçtan uca HTTP ağ bağlantısını ölçmez.
