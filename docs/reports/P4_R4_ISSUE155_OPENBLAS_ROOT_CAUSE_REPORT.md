# P4/R4 — Issue #155: OpenBLAS `RLIMIT_AS` Kilitlenmesi Kök Neden Raporu

**Tarih:** 2026-11-11  
**İlgili Issue'lar:** `#155` (kök neden çözümü), `#96` (OpenBLAS `RLIMIT_AS` kalıcı risk takibi — açık kalır), `#66` (pilot kapısı — `CONDITIONAL`)  
**Baz Alınan Referans:** `origin/main` (`571eed7`)  
**Yürütülen Dal / Worktree:** `task/155-openblas-rlimit-root-cause`  

---

## 1. Yönetici Özeti

QIT'in üretim HTTP worker mimarisi (`qit_solver.http_worker`), klasik çözücüler (`exact_reference`, `classical_heuristic`) için sıfır BLAS/NumPy/OpenBLAS yükü taşırken **CP-SAT** (`cp_sat`, `auto`, `compare`, `decision_*`) çağrılarında yalnızca `ortools.sat.python.cp_model` modülünü import ettiği için `numpy`, `pandas` ve `libscipy_openblas64_` paylaşımını process adres uzayına çekiyordu. Linux `RLIMIT_AS` (`80–104 MiB`) bandında OpenBLAS'ın C ELF constructor'ı (`gotoblas_init -> blas_memory_alloc`), iç tampon ayırma başarısızlığı / çoklu thread geri dönüşü sırasında kilitlenmeye (`HUNG_KILLED`, timeout'a kadar `rc=-9`) yol açıyordu.

Yapılan kontrollü deneyler sonunda **`(a2/b)` Sıfır-NumPy/Sıfır-Pandas `cp_model_helper` Adaptörü (`qit_solver/_cp_sat_lite.py`)** en düşük riskli, bağımlılık eklemeyen ve kalıcı çözüm olarak seçilip uygulandı:

- Üretim klasik ve CP-SAT çözüm yollarının tamamından (`exact_reference`, `classical_heuristic`, `cp_sat`, `auto`, `compare`, `decision_*`) ve deneysel `quantum_local` çözüm yolundan `numpy`, `pandas`, `scipy`, `qiskit` ve `libscipy_openblas64_` / `libopenblas` tamamen çıkarıldı.
- Tek başına `http_worker` + CP-SAT çizelgeleme çözümünün tepe sanal bellek ayak izi **`1,002,236 kB` (~979 MiB, yalnızca resmi `cp_model` import'u) -> `99,968 kB` (~98 MiB, uçtan uca `http_worker` + `cp_sat` çözümü)** düzeyine (~10× azalma); `http_worker` + `quantum_local` çözümünün sanal bellek ayak izi ise **`1,392,280 kB` (~1.33 GiB) -> `33,160 kB` (~32.4 MiB)** düzeyine (~42× azalma, `VmRSS: 19,496 kB`) indirildi.
- Direct `http_worker` altında `alloc_cp_sat`, `sched_cp_sat` ve `alloc_quantum_local` için `80, 96, 104, 128, 256, 512 MiB` × `OPENBLAS_NUM_THREADS=1/4` matrisindeki **36/36 çalıştırmada `0` kilitlenme (`HUNG_KILLED = 0`)** doğrulandı; `quantum_local` `80–512 MiB` aralığının tamamında `ok:VALID` (`0.098–0.104 s`), CP-SAT ise `104–512 MiB` aralığında `ok:VALID` ve `80–96 MiB` aralığında hızlı fail-closed (`0.074–0.126 s`) verdi.
- `qit_solver/http_execution.py` içindeki geçici `memory_mb < 512` pre-spawn engeli kaldırıldı; `quantum_local` artık `128 MiB`, `256 MiB` ve `512 MiB` sınırlarında gerçek `http_worker` alt sürecinde OpenBLAS yüklemeden çalışır ve gerçek bellek tükenmesi (`MemoryError` / düşük `RLIMIT_AS`) durumunda deterministik **HTTP `507 solver_resource_limit`** üretir.

---

## 2. Kök Neden Kanıtı

`origin/main` (`571eed7`) üzerinde `python3 -X importtime`, `ldd`, `strings` ve `/proc/self/maps` incelemeleriyle doğrulanan zincir:

1. `qit_solver.http_worker` import'u tek başına hiçbir BLAS/OR-Tools/Qiskit modülü yüklemez (`VmSize: 32,732 kB`, `VmRSS: 18,784 kB`).
2. `exact_reference` ve `classical_heuristic` yolları `numpy`/`pandas`/`ortools` yüklemeden `80–512 MiB` aralığında `0.062–0.082 s` içinde `OK` döner.
3. `libortools.so.9` ve `ortools/sat/python/cp_model_helper.cpython-310-x86_64-linux-gnu.so` ikililerinde **sıfır** `DT_NEEDED` OpenBLAS/BLAS/Fortran/NumPy bağımlılığı vardır (`ldd` ile doğrulandı).
4. OpenBLAS yalnızca **iki üst katman** yüzünden CP-SAT sürecine girmektedir:
   - Python katmanı: `ortools/sat/python/cp_model.py` (`ortools 9.15.6755`) üst seviyesinde koşulsuz `import numpy as np` ve `import pandas as pd` yapar (`numpy 2.2.6` -> `libscipy_openblas64_-56d6093b.so`).
   - C++ pybind11 katmanı: `cp_model_helper.CpBaseModel.__init__()` sınıfı `pybind11/numpy.h` ile derlenmiştir (`strings`: `FAILURE obtaining numpy _ARRAY_API pointer.`) ve Python stub'ı aşsa bile C++ içinden `PyImport_ImportModule("numpy")` çağırır.
5. QIT'in `cp_sat.py` ve `scheduling.py` modülleri ise hiçbir NumPy/Pandas veri tipi (`ndarray`, `pd.Series`) kullanmaz; yalnızca saf tam sayı değişken/kısıt/çözüm ilkel sınıflarını (`CpModelProto`, `IntVar`, `IntervalVar`, `LinearExpr`, `BoundedLinearExpression`, `SolveWrapper`, `SatParameters`, `ResponseHelper`, `Domain`) kullanır.

---

## 3. Kontrollü Karşılaştırmalı Deneyler `(a)–(d)`

Tüm deneyler aynı makine, aynı `examples/resource_allocation_sample.json` ve `fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json` örnekleri üzerinde `RLIMIT_AS` altında (`80–512 MiB`) ve `OPENBLAS_NUM_THREADS=1/4` ile yürütüldü:

| Seçenek | Yöntem Özeti | Ölçülen Sonuç | Karar |
| :--- | :--- | :--- | :--- |
| **Baseline (`origin/main`)** | Resmi `ortools.sat.python.cp_model` + `OPENBLAS_NUM_THREADS=1` | `80–104 MiB` bandında CP-SAT `HUNG_KILLED` (`2.014–2.020 s`, `rc=-9`); `128 MiB` `RESOURCE_LIMIT`; `256–512 MiB` `OK` | Kök sorun devam ediyor |
| **(a1) Yalnızca Python Stub** | `cp_model` import'u etrafında geçici `numpy`/`pandas` stub'ı | `80 MiB` `ImportError` (`0.082 s`), `96 MiB` `MemoryError` (`0.122 s`), `104–128 MiB` `solver_error` (C++ `CpBaseModel` hâlâ `numpy` aradı) | Yetersiz (reddedildi) |
| **(a2/b) Sıfır-NumPy `cp_model_helper` Adaptörü (`_cp_sat_lite.py`)** | `CpModelProto` + `SolveWrapper` doğrudan sarmalayıcısı; `numpy`/`pandas` yok | **24/24 çalıştırmada `0 HUNG_KILLED`**; `numpy: False`, `pandas: False`, `openblas: False`; `104–512 MiB` `ok:VALID` (`0.115–0.139 s`); `VmPeak` ~98 MiB | **Seçildi ve uygulandı** |
| **(c) Alternatif BLAS/NumPy Sürümü (izole venv)** | İzole venv içinde `numpy==1.26.4` (`OpenBLAS 0.3.26`) | `T=1`: `96–128 MiB OK`; ancak `T=4`: **`80–128 MiB HUNG_KILLED` (`2.004–2.005 s`)**; `scipy 1.15.3` ayrıca `libscipy_openblas64_` taşır | Kök çözüm değil (reddedildi) |
| **(d) cgroup v2 `memory.max` + `MemorySwapMax=0`** | `user@1000.service` altında sanal adres yerine fiziksel RAM limiti | `http_worker` `48M–512M OK`, `32M` OOM `rc=-9` (`0.183 s`); `quantum_local` `64M–512M OK`; kilitlenme yok | Taşınabilirlik kısıtı (Docker/minimal CI'da user delegation garanti değil) |

---

## 4. Yapılan Kod ve Test Değişiklikleri

1. **[`qit_solver/_cp_sat_lite.py`](../../qit_solver/_cp_sat_lite.py):** `ortools.sat.python.cp_model_helper` ve `ortools.util.python.sorted_interval_list` üzerine kurulu sıfır-NumPy/sıfır-Pandas `CpModel`, `CpSolver`, `Constraint` uyumluluk adaptörü eklendi ve Issue `#157` kapsamında sertleştirildi:
   - `Ct.offset` kaydırması `Domain.addition_with` ile tam korunur.
   - `OnlyEnforceIf`, `NewOptionalIntervalVar`, `AddCircuit`, `AddBoolOr`, `AddBoolAnd`, `AddAtMostOne`, `AddExactlyOne` hem `IntVar`/`_NotBooleanVariable` hem de sabit `bool`/`0`/`1` literal değerlerini (`_get_or_make_boolean_index`) resmi `cp_model.py` ile bire bir aynı semantikle destekler.
   - `AddMaxEquality` hem liste (`AddMaxEquality(target, [e1, e2])`) hem varargs (`AddMaxEquality(target, e1, e2)`) çağrılarını destekler.
   - Sabit tam sayı/bool amaç fonksiyonlarında (`Minimize(0)`, `Maximize(0)`, `Maximize(-17)`) resmi `cp_model.py` ile özdeş `offset = float(int(obj))` ve `scaling_factor = 1.0` davranışı sağlandı.
   - `CpModel.Validate()` / `validate()`, `HasObjective()` / `has_objective()`, `ClearObjective()` / `clear_objective()` ve `ModelStats()` / `model_stats()` gerçek `CpSatHelper` doğrulayıcısına bağlandı.
2. **[`qit_solver/cp_sat.py`](../../qit_solver/cp_sat.py):** `_get_cp_model()` ilk CP-SAT kullanımında artık `ortools.sat.python.cp_model` yerine `qit_solver._cp_sat_lite` döndürür. `scheduling.py` de `_get_cp_model()` kullandığı için hem kaynak atama hem çizelgeleme (takvim, çoklu operasyon, asimetrik kurulum, `AddCircuit`, `AddMaxEquality`, ağırlıklı gecikme) yolları aynı anda kapsanır.
3. **[`qit_solver/quantum_execution.py`](../../qit_solver/quantum_execution.py) ve [`qit_solver/quantum_search.py`](../../qit_solver/quantum_search.py):**
   - `quantum_execution.py` üst seviyesindeki koşulsuz `qiskit` ve `qiskit_aer` import'ları (Rust `_accelerate.abi3.so` içinden `PyImport_ImportModule("numpy")` + `libscipy_openblas64_` + `libopenblas` yükleyen zincir) lazy `__getattr__` yapısına alındı.
   - $\le 16$ kübitlik derinlik-1 QAOA durum vektörü evrimi ($|+\rangle^{\otimes n} \to e^{-i\gamma H_{\text{total}}} \to \bigotimes_q R_x(2\beta)_q$) iki-durumlu polinom enerji ayrıştırması ve $O(n 2^n)$ hızlı kelebek (butterfly) dönüşümü ile saf Python/`cmath` olarak (`_qaoa_p1_probabilities`), örneklem (shot sampling) aşaması ise `AerSimulator` C++ `std::mt19937_64` üreteciyle bire bir aynı `_MT19937_64` sınıfıyla gerçeklendi.
   - Qiskit `Statevector` olasılıklarıyla maksimum farkın $< 5\times 10^{-16}$ olduğu ve 8 benchmark örneği × 4 `(gamma, beta)` noktasında (`32` durum) `AerSimulator` shot sayımları ile `run_quality_suite()` çıktısının **%100 bit-for-bit özdeş** olduğu doğrulandı.
   - `quantum_search.py` içinde gerçek bellek tükenmesi (`MemoryError`) yakalandığında yutulmayıp doğrudan yükseltilmesi sağlandı (`http_worker` -> `resource_limit` -> HTTP `507`).
4. **[`qit_solver/http_execution.py`](../../qit_solver/http_execution.py):**
   - `quantum_local` artık OpenBLAS yüklemediği için geçici `memory_mb < 512` pre-spawn engeli kaldırıldı.
   - `stderr` bellek tükenmesi belirteç eşleştirmesi case-insensitive hâle getirilerek glibc'nin lowercase `cannot allocate memory for thread-local data: ABORT` çıktısının da deterministik olarak `507` ile eşlenmesi sağlandı (`500` yerine).
5. **Test Güncellemeleri, Diferansiyel Parite ve Kalıcı Regresyon Kapıları:**
   - [`tests/test_cp_sat_solver.py`](../../tests/test_cp_sat_solver.py):
     - `test_cp_sat_lite_primitives_and_edge_cases_parity_with_official_cp_model`: izole alt süreçte resmi `ortools.sat.python.cp_model` ile `_cp_sat_lite` arasında tüm ilkel yapıların (`OnlyEnforceIf` bool/Not/sabitler, `AddCircuit` self-loop/opsiyonel/boş hata, `AddMaxEquality` liste/varargs, `NewOptionalIntervalVar`/`AddNoOverlap`, `FlatIntExpr` ofsetleri, negatif ve $10^{12}$ katsayılar, sabit amaçlar, gerçek `Validate()` ile `MODEL_INVALID` ve `INFEASIBLE`) bire bir paritesini doğrular.
     - `test_cp_sat_lite_differential_random_allocation_and_scheduling_parity`: deterministik rastgele 25 kaynak atama problemi × 2 tohum (`50` koşu, uygun ve uygunsuz örnekler dahil) ile imalat çizelgeleme senaryolarında (`makespan`, `min_total_tardiness`, `min_weighted_tardiness`) resmi `cp_model` ve `_cp_sat_lite` sonuçlarının bire bir özdeş olduğunu doğrular.
   - [`tests/test_http_worker_reliability.py`](../../tests/test_http_worker_reliability.py) ve [`tests/test_task20_execution.py`](../../tests/test_task20_execution.py):
     - Hem klasik/CP-SAT hem de `quantum_local` worker süreçlerinin sıfır `numpy`/`pandas`/`scipy`/`qiskit` modülü ve sıfır `openblas` yerel kütüphanesi yüklediği doğrulandı.
     - `80–512 MiB` × `T=1/4` matrisinde `alloc_cp_sat`, `sched_cp_sat` ve `alloc_quantum_local` için toplam **36 kombinasyonda `0` kilitlenme** ve `128/256/512 MiB` altında gerçek `quantum_local` HTTP `200 VALID` başarısı doğrulandı.

---

## 5. Doğrulama Sonuçları (Son Kod Düzenlemesi Sonrası)

### 5.1 Bellek Ayak İzi Ölçümü

| Profil | `VmPeak` | `VmSize` | `VmRSS` | `numpy` / `pandas` / `scipy` / `qiskit` / `openblas` |
| :--- | ---: | ---: | ---: | :---: |
| Ham `python3` | `23,180 kB` | `23,180 kB` | `9,404 kB` | Yok |
| `import qit_solver.http_worker` | `32,732 kB` | `32,732 kB` | `18,784 kB` | Yok |
| Önceki resmi `ortools.sat.python.cp_model` import'u | `1,002,236 kB` | `1,002,236 kB` | `86,092 kB` | `numpy`/`pandas`/`openblas: True` |
| Önceki `http_worker` + `quantum_local` (Qiskit/Aer) | `1,392,280 kB` | `1,392,280 kB` | `110,384 kB` | Tümü `True` (2× OpenBLAS) |
| **Sonrası `http_worker` + `sched cp_sat` çözümü** | **`99,968 kB`** | **`99,968 kB`** | **`51,444 kB`** | **Tümü `False`** |
| **Sonrası `http_worker` + `quantum_local` çözümü** | **`33,160 kB`** | **`33,160 kB`** | **`19,496 kB`** | **Tümü `False`** |

### 5.2 Doğrudan `qit_solver.http_worker` `RLIMIT_AS` Matrisi (`timeout=3.0 s`, 36/36 Hücre)

`alloc_cp_sat` (`auto`), `sched_cp_sat` (`cp_sat`) ve `alloc_quantum_local` (`quantum_local`), her biri için `OPENBLAS_NUM_THREADS=1` ve `4`:

| `RLIMIT_AS` | `alloc_cp_sat` (`T=1`, `T=4`) | `sched_cp_sat` (`T=1`, `T=4`) | `alloc_quantum_local` (`T=1`, `T=4`) | Kilitlenme |
| :---: | :--- | :--- | :--- | :---: |
| `80 MiB` | `rc=0`, `error:resource_limit` (`0.074–0.077 s`) | `rc=0`, `error:resource_limit` (`0.078–0.081 s`) | `rc=0`, `ok:VALID` (`0.098–0.101 s`) | `0` |
| `96 MiB` | `rc=127`, `cannot allocate memory...` (`0.100–0.105 s`, HTTP `507`) | `rc=1`, `MemoryError` (`0.114–0.126 s`, HTTP `507`) | `rc=0`, `ok:VALID` (`0.099–0.102 s`) | `0` |
| `104 MiB` | `rc=0`, `ok:VALID` (`0.115–0.119 s`) | `rc=0`, `ok:VALID` (`0.130–0.132 s`) | `rc=0`, `ok:VALID` (`0.099–0.103 s`) | `0` |
| `128 MiB` | `rc=0`, `ok:VALID` (`0.118–0.129 s`) | `rc=0`, `ok:VALID` (`0.127–0.129 s`) | `rc=0`, `ok:VALID` (`0.099–0.104 s`) | `0` |
| `256 MiB` | `rc=0`, `ok:VALID` (`0.115–0.119 s`) | `rc=0`, `ok:VALID` (`0.126–0.128 s`) | `rc=0`, `ok:VALID` (`0.098–0.103 s`) | `0` |
| `512 MiB` | `rc=0`, `ok:VALID` (`0.119–0.120 s`) | `rc=0`, `ok:VALID` (`0.137–0.139 s`) | `rc=0`, `ok:VALID` (`0.099–0.104 s`) | `0` |

*(Not: `quantum_local` için çok düşük `24–32 MiB` `RLIMIT_AS` sınırında süreç `0.02–0.06 s` içinde kilitlenmeden `MemoryError` / `resource_limit` ile temiz biçimde sonlanır ve HTTP katmanında `507 solver_resource_limit` olarak eşlenir).*

### 5.3 OR-Tools Sürüm Sabitleme ve Özel API Riski Değerlendirmesi

- `qit_solver/_cp_sat_lite.py`, `ortools.sat.python.cp_model_helper` (`CpModelProto`, `IntVar`, `IntervalVar`, `FlatIntExpr`, `SolveWrapper`, `CpSatHelper`, `ResponseHelper`) ve `ortools.util.python.sorted_interval_list.Domain` pybind11 bağlamalarını kullanır (`ortools.sat.python.cp_model` aynı sınıfları sarmalar).
- Bu ortamda **`ortools==9.15.6755`** (`CPython 3.10.12`) ile tam diferansiyel parite doğrulandı; farklı OR-Tools majör/minör sürümleri bu ortamda test edilmemiştir (**`NOT_TESTED`**).
- İlerideki OR-Tools sürüm geçişlerinde olası private pybind11 API değişikliklerini anında yakalamak için `tests/test_cp_sat_solver.py` içindeki `test_cp_sat_lite_primitives_and_edge_cases_parity_with_official_cp_model` ve `test_cp_sat_lite_differential_random_allocation_and_scheduling_parity` testleri her CI koşusunda resmi `ortools.sat.python.cp_model` ile `_cp_sat_lite` çıktısını doğrudan karşılaştırır.

---

## 6. Kalan Sınırlar ve Issue #96 / #66 Önerisi

1. **Tüm Desteklenen Çözücülerde Kök Neden Kapanışı:** `exact_reference`, `classical_heuristic`, `cp_sat`, `auto`, `compare`, `decision_*` ve `quantum_local` yollarının tamamında OpenBLAS / `RLIMIT_AS` kilitlenmesi kök nedeninden tamamen kaldırılmıştır (`0 HUNG_KILLED`, sıfır OpenBLAS/NumPy yükü).
2. **UAT-14 Güncellemesi:** `docs/PILOT_SINGLE_OPERATOR_UAT_TR.md` ve ilgili kanıt raporlarında `UAT-14` adımı 2 aşamalı olarak netleştirilmiştir: (a) `QIT_HTTP_SOLVER_MEMORY_MB=128` düşük bellek sınırında hem klasik/CP-SAT hem `quantum_local` isteklerinin kilitlenmeden `HTTP 200 VALID` döndürmesi, (b) gerçek bellek tükenmesi (`96 MiB` CP-SAT veya `32 MiB` `quantum_local`) altında deterministik `HTTP 507 solver_resource_limit` döndürmesi. İnsan operatör UAT durumu dürüstçe `NOT_RUN` (`PARTIAL_WITH_UNVERIFIED_GAPS`) olarak korunmuştur.
3. **Issue #96 ve #66 Önerisi:** Issue `#96` teknik kök neden açısından tüm desteklenen çözücülerde **RESOLVED (kapatılmaya hazır)** durumdadır; karar ve kapanış işlemi insan operatör / koordinatör onayına bırakılmıştır. Issue `#66` ise yalnızca insan operatör tarayıcı UAT (`NOT_RUN`) kapısı tamamlandığında kapatılmalıdır.
