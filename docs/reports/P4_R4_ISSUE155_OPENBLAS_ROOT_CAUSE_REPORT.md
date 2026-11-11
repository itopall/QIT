# P4/R4 — Issue #155: OpenBLAS `RLIMIT_AS` Kilitlenmesi Kök Neden Raporu

**Tarih:** 2026-11-11  
**İlgili Issue'lar:** `#155` (kök neden çözümü), `#96` (OpenBLAS `RLIMIT_AS` kalıcı risk takibi — açık kalır), `#66` (pilot kapısı — `CONDITIONAL`)  
**Baz Alınan Referans:** `origin/main` (`571eed7`)  
**Yürütülen Dal / Worktree:** `task/155-openblas-rlimit-root-cause`  

---

## 1. Yönetici Özeti

QIT'in üretim HTTP worker mimarisi (`qit_solver.http_worker`), klasik çözücüler (`exact_reference`, `classical_heuristic`) için sıfır BLAS/NumPy/OpenBLAS yükü taşırken **CP-SAT** (`cp_sat`, `auto`, `compare`, `decision_*`) çağrılarında yalnızca `ortools.sat.python.cp_model` modülünü import ettiği için `numpy`, `pandas` ve `libscipy_openblas64_` paylaşımını process adres uzayına çekiyordu. Linux `RLIMIT_AS` (`80–104 MiB`) bandında OpenBLAS'ın C ELF constructor'ı (`gotoblas_init -> blas_memory_alloc`), iç tampon ayırma başarısızlığı / çoklu thread geri dönüşü sırasında kilitlenmeye (`HUNG_KILLED`, timeout'a kadar `rc=-9`) yol açıyordu.

Yapılan kontrollü deneyler sonunda **`(a2/b)` Sıfır-NumPy/Sıfır-Pandas `cp_model_helper` Adaptörü (`qit_solver/_cp_sat_lite.py`)** en düşük riskli, bağımlılık eklemeyen ve kalıcı çözüm olarak seçilip uygulandı:

- Üretim klasik ve CP-SAT çözüm yollarının tamamından (`exact_reference`, `classical_heuristic`, `cp_sat`, `auto`, `compare`, `decision_*`) `numpy`, `pandas`, `scipy` ve `libscipy_openblas64_` tamamen çıkarıldı.
- Tek başına `http_worker` + CP-SAT çizelgeleme çözümünün tepe sanal bellek ayak izi **`1,002,236 kB` (~979 MiB, yalnızca resmi `cp_model` import'u) -> `99,968 kB` (~98 MiB, uçtan uca `http_worker` + `cp_sat` çözümü)** düzeyine (~10× azalma) indirildi.
- Direct `http_worker` altında `80, 96, 104, 128, 256, 512 MiB` × `OPENBLAS_NUM_THREADS=1/4` matrisindeki **24/24 çalıştırmada `0` kilitlenme (`HUNG_KILLED = 0`)** doğrulandı; `104–512 MiB` arası tüm çalıştırmalar `ok:VALID`, `80–96 MiB` arası çalıştırmalar hızlı fail-closed (`0.074–0.126 s`) verdi.
- Deneysel `quantum_local` çözücüsü Qiskit/SciPy/NumPy nedeniyle hâlâ OpenBLAS taşır; bunu korumak için `qit_solver/http_execution.py` içinde `solver == "quantum_local"` ve `memory_mb < 512` durumları subprocess başlatılmadan fail-closed **HTTP `507 solver_resource_limit`** ile reddedildi ve glibc `cannot allocate memory for thread-local data: ABORT` çıktısının `507` eşlemesi case-insensitive hâle getirildi.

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

1. **[`qit_solver/_cp_sat_lite.py`](../../qit_solver/_cp_sat_lite.py):** `ortools.sat.python.cp_model_helper` ve `ortools.util.python.sorted_interval_list` üzerine kurulu sıfır-NumPy/sıfır-Pandas `CpModel`, `CpSolver`, `Constraint` uyumluluk adaptörü eklendi (`Ct.offset` kaydırması `Domain.addition_with` ile tam korunur).
2. **[`qit_solver/cp_sat.py`](../../qit_solver/cp_sat.py):** `_get_cp_model()` ilk CP-SAT kullanımında artık `ortools.sat.python.cp_model` yerine `qit_solver._cp_sat_lite` döndürür. `scheduling.py` de `_get_cp_model()` kullandığı için hem kaynak atama hem çizelgeleme (takvim, çoklu operasyon, asimetrik kurulum, `AddCircuit`, `AddMaxEquality`, ağırlıklı gecikme) yolları aynı anda kapsanır.
3. **[`qit_solver/http_execution.py`](../../qit_solver/http_execution.py):**
   - `solver == "quantum_local"` ve `config.memory_mb < 512` olduğunda subprocess başlatılmadan fail-closed `ExecutionFailure("resource_limit")` (`507 solver_resource_limit`) döndürülür.
   - `stderr` bellek tükenmesi belirteç eşleştirmesi case-insensitive hâle getirilerek glibc'nin lowercase `cannot allocate memory for thread-local data: ABORT` çıktısının da deterministik olarak `507` ile eşlenmesi sağlandı (`500` yerine).
4. **Test Güncellemeleri ve Kalıcı Regresyon Kapıları:**
   - [`tests/test_cp_sat_solver.py`](../../tests/test_cp_sat_solver.py): sahte `CpSolver` test hedefleri aktif `_get_cp_model().CpSolver` üzerine taşındı.
   - [`tests/test_http_worker_reliability.py`](../../tests/test_http_worker_reliability.py):
     - `128 MiB` `auto`/`cp_sat` testleri (parent `OPENBLAS_NUM_THREADS=4` dahil) yeni gerçekliği doğrulayacak şekilde güncellendi (`200 VALID`, `<5 s`).
     - Yeni regresyon testleri: `test_cp_sat_and_classical_workers_never_load_numpy_pandas_or_openblas`, `test_direct_http_worker_low_rlimit_never_hangs_across_80_to_512_mib` (`80–512 MiB` × `T=1/4` = 24 kombinasyon), `test_quantum_local_below_512mib_fails_closed_507_without_spawn`, `test_glibc_tls_enomem_marker_maps_to_507_resource_limit`.
   - [`tests/test_task20_execution.py`](../../tests/test_task20_execution.py): `128 MiB` altında klasik/CP-SAT yolun `200 VALID`, `quantum_local` yolunun ise fail-closed `507 solver_resource_limit` (`bellek`) döndürdüğü doğrulandı.

---

## 5. Doğrulama Sonuçları (Son Kod Düzenlemesi Sonrası)

### 5.1 Bellek Ayak İzi Ölçümü

| Profil | `VmPeak` | `VmSize` | `VmRSS` | `numpy` / `pandas` / `openblas` |
| :--- | ---: | ---: | ---: | :---: |
| Ham `python3` | `23,180 kB` | `23,180 kB` | `9,404 kB` | Yok / Yok / Yok |
| `import qit_solver.http_worker` | `32,732 kB` | `32,732 kB` | `18,784 kB` | Yok / Yok / Yok |
| Yalnızca resmi `ortools.sat.python.cp_model` import'u | `1,002,236 kB` | `1,002,236 kB` | `86,092 kB` | `True` / `True` / `True` |
| **Düzenleme sonrası `http_worker` + `sched cp_sat` çözümü** | **`99,968 kB`** | **`99,968 kB`** | **`51,444 kB`** | **`False` / `False` / `False`** |

### 5.2 Doğrudan `qit_solver.http_worker` `RLIMIT_AS` Matrisi (`timeout=3.0 s`)

Hem `alloc_cp_sat` (`examples/resource_allocation_sample.json`, `auto`) hem `sched_cp_sat` (`fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json`, `cp_sat`), her ikisi için `OPENBLAS_NUM_THREADS=1` ve `4`:

| `RLIMIT_AS` | `alloc_cp_sat` (`T=1`, `T=4`) | `sched_cp_sat` (`T=1`, `T=4`) | Kilitlenme |
| :---: | :--- | :--- | :---: |
| `80 MiB` | `rc=0`, `error:resource_limit` (`0.074–0.077 s`) | `rc=0`, `error:resource_limit` (`0.078–0.081 s`) | `0` |
| `96 MiB` | `rc=127`, `cannot allocate memory for thread-local data: ABORT` (`0.100–0.105 s`, HTTP `507` eşlenir) | `rc=1`, `MemoryError` (`0.114–0.126 s`, HTTP `507` eşlenir) | `0` |
| `104 MiB` | `rc=0`, `ok:VALID` (`0.115–0.119 s`) | `rc=0`, `ok:VALID` (`0.130–0.132 s`) | `0` |
| `128 MiB` | `rc=0`, `ok:VALID` (`0.118–0.129 s`) | `rc=0`, `ok:VALID` (`0.127–0.129 s`) | `0` |
| `256 MiB` | `rc=0`, `ok:VALID` (`0.115–0.119 s`) | `rc=0`, `ok:VALID` (`0.126–0.128 s`) | `0` |
| `512 MiB` | `rc=0`, `ok:VALID` (`0.119–0.120 s`) | `rc=0`, `ok:VALID` (`0.137–0.139 s`) | `0` |

### 5.3 Parite ve Regresyon Testleri

- **Resmi `cp_model` vs `_cp_sat_lite` Paritesi:** `resource_allocation_sample.json` (`OPTIMAL`, `14.0`, özdeş atama) ve geçerli imalat senaryoları A (`260`), B (`170.0`), C (`105.0`), D (`115.0`) üzerinde bire bir aynı `OPTIMAL` statü ve amaç değeri doğrulandı; Scenario E aynı `NO_FEASIBLE_SCHEDULE` hatasını üretti.
- **Güvenilirlik + Task 20 Testleri:** `python3 -m pytest -q tests/test_http_worker_reliability.py tests/test_task20_execution.py -p no:cacheprovider` -> `38 passed` (`10.56 s`).
- **Tam Regresyon Paketi:** `python3 -m pytest -q tests/ -rs -p no:cacheprovider` -> `1428 passed, 1 skipped` (`341.10 s`; atlanan 1 test: `tests/test_openai_live.py:19`, canlı API anahtarı gerektirdiği için).

---

## 6. Kalan Sınırlar ve Issue #96 / #66 Önerisi

1. **Klasik & CP-SAT Üretim Yolları:** `exact_reference`, `classical_heuristic`, `cp_sat`, `auto`, `compare` ve `decision_*` yolları için OpenBLAS / `RLIMIT_AS` kilitlenmesi kök nedeninden tamamen arındırılmıştır (`numpy`/`pandas`/`openblas` yüklenmez).
2. **Deneysel `quantum_local` Yolu:** Qiskit ve SciPy nedeniyle `libscipy_openblas64_` bağımlılığı sürer. HTTP yolunda `<512 MiB` istekleri fail-closed `507` ile bloklanır ve `>=512 MiB` varsayılan altında `OPENBLAS_NUM_THREADS=1` ile korunur; yine de farklı gelecek sürümlerde cgroup v2 (`memory.max`) opsiyonel iyileştirme olarak değerlendirilebilir.
3. **Süreç / Kapı Notu:** Issue `#96` için *"üretim klasik/CP-SAT yollarında RESOLVED; deneysel `quantum_local` `<512 MiB` fail-closed `507` korumasıyla sınırlandırılmış"* önerisi sunulur. Mevcut P4/R3 tek operatör UAT belgesindeki `UAT-14` (`QIT_HTTP_SOLVER_MEMORY_MB=128`) artık klasik/CP-SAT isteklerinde `507` yerine `200 VALID` döndüreceğinden (beklenen bellek sınırı testi için `quantum_local` gerekir), UAT metni güncellemesi operatör/mimari onayı gerektirir. `#96` ve `#66` bu onay ve PR incelemesi tamamlanana kadar açık tutulur.
