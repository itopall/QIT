# P5/S4-k — lns_qaoa Muhafazakâr Süre Koruması Bağımsız Bilimsel Denetim Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge süreci için bağımsız bilimsel ve teknik süre koruması denetim raporudur. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** İncelenen `lns_qaoa` yöntemi fiziksel kuantum işlemci (QPU) üzerinde değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (`qaoa_statevector_cpu_1024shots`, 1024 shot, $p=1$); ölçülen tüm süreler yerel klasik simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a..i dondurulmuş kayıtları ve önceki 828 koşuluk deney ham verileri (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4g_raw.jsonl`) bit düzeyinde korunmuştur. Yeni 828 koşuluk bir deney başlatılmamıştır. PR #186 merge edilmemiş veya değiştirilmemiştir. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.

---

## 1. Denetim Özeti ve Nihai Karar

- **Denetlenen PR:** [Pull Request #186](https://github.com/itopall/QIT/pull/186) (`task/p5-s4j-timing-guard`)
- **Denetlenen HEAD SHA:** `2260b4e847ad9f83979a6dfca54806d0c0c5080f`
- **Taban SHA (`origin/main`):** `579b0e3bcc89ad02c1e0e035d40b4633ae4f4b75`
- **İzole Denetim Çalışma Alanı:** `/home/vest/QIT-worktrees/p5-s4k-timing-audit` (`task/p5-s4k-timing-audit`)
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (**OPEN**), [Issue #66](https://github.com/itopall/QIT/issues/66) (**OPEN**)
- **Referans Belgeler:** [PR #184](https://github.com/itopall/QIT/pull/184) (S4-h Ana Deney), [PR #185](https://github.com/itopall/QIT/pull/185) (S4-i Bağımsız Denetim), [PR #186](https://github.com/itopall/QIT/pull/186) (S4-j Süre Koruması).
- **Nihai Bilimsel Denetim Kararı:** **PASS_WITH_WARNINGS (Teknik ve Algoritmik Olarak Onaylandı — 4 Bilimsel Uyarı / WARN ile)**

### Kritik Denetim Kapıları Özeti:

| No | Denetim Kapısı | Beklenen Kriter | Gerçekleşen Sonuç | Karar |
|---|---|---|---|---|
| 1 | **PR #186 HEAD SHA ve Taban Bütünlüğü** | HEAD `2260b4e` ve main `579b0e3` dondurulmalı, izole worktree kullanılmalı | Tam eşleşti, PR #186 merge edilmedi, izole worktree kuruldu | **PASS** |
| 2 | **PR #186 Artefakt Tutarlılığı** | 6 artefakt dosyası mevcut olmalı, JSON/CSV 8 koşu içermeli | 6/6 dosya mevcut, SHA-256'lar doğrulandı, 8 koşu eksiksiz | **PASS** |
| 3 | **conservative_step_guard Mekanizması** | max(step_durations) * gamma ile gelecek adım tahmini ve güvenli durdurma | Mekanizma başarıyla doğrulandı; aşımı +0.000s'ye indirdi | **PASS** |
| 4 | **Sınır Durumları (Edge Cases)** | safety_margin clamping, initial_step_estimate >0 / <=0, dar ve sıfır bütçe | 7 sınır durumu test edildi; fallback ve kırpmalar tam korundu | **PASS** |
| 5 | **Karşı Örneklerin Yeniden Üretilmesi** | Kesin süre garantisi verilemeyeceğinin karşı örneklerle kanıtlanması | 2 bağımsız karşı örnek (ilk adım aşımı & karmaşıklık sıçraması) üretildi | **PASS** |
| 6 | **Telemetri Ayrımı** | proc_wall == solve_seconds + startup_overhead (<1e-4) | 8/8 koşuda ve taze testlerde formül bit düzeyinde doğrulandı | **PASS** |
| 7 | **Çözüm Geçerliliği ve Determinizm** | %100 VALID doğrulama, tohum determinizmi, 0 adım fallback incumbent | Wilson %95 GA [%98.4, %100] VALID; tohumlar bit-tam örtüştü | **PASS** |
| 8 | **Bilimsel Sınırlar ve Uyarılar** | Gerçek aşımlar gizlenmemeli, bilimsel sınırlar açık tutulmalı | 4 bilimsel uyarı (WARN-01..04) eksiksiz belgelendi | **WARN** |

---

## 2. PR #186 Kod İncelemesi ve Süre Koruması Tasarımı

PR #186 kapsamında `qit_solver/decomposition.py` ve `qit_solver/p5_s4f_timing.py` modüllerinde geliştirilen süre koruması mekanizması incelenmiştir:

```python
# qit_solver/decomposition.py
if wall_budget is not None:
    elapsed_now = t_now - t_wall_start
    if elapsed_now >= wall_budget:
        stopped_by_wall_budget = True
        break
    remaining_budget = wall_budget - elapsed_now
    if conservative_step_guard:
        if step_durations:
            est_next = max(step_durations) * max(1.0, safety_margin)
            last_step_estimate_seconds = est_next
            if remaining_budget < est_next:
                stopped_by_wall_budget = True
                stopped_by_conservative_guard = True
                break
        elif initial_step_estimate is not None and initial_step_estimate > 0:
            last_step_estimate_seconds = initial_step_estimate
            if remaining_budget < initial_step_estimate:
                stopped_by_wall_budget = True
                stopped_by_conservative_guard = True
                break
```

### Tasarımın Güçlü Yönleri:
1. **Muhafazakâr Tahmin Modeli:** Gelecek adım süresi ortalama yerine $\max(D_{k-1}) \times \max(1.0, \gamma)$ olarak modellenmiştir. Bu formül, gözlemlenen en kötü durum adımını baz alarak ve üzerine en az %15 emniyet payı ekleyerek durağan koşullarda son adım aşımını etkili biçimde engellemektedir.
2. **Defansif Çarpan Kırpması:** `safety_margin < 1.0` (ör. 0.5) girilse dahi `max(1.0, safety_margin)` ile çarpan 1.0'a çekilerek gözlemlenen maksimumun altına inilmesi engellenmiştir.
3. **Telemetri Zenginliği:** `DecompositionCampaignResult` ve alt-süreç çıktılarına `stopped_by_conservative_guard` ve `last_step_estimate_seconds` alanları eklenmiş; durdurmanın reaktif mi (duvar saati bitti) yoksa önleyici mi (muhafazakâr tahminle durduruldu) olduğu ayrıştırılmıştır.
4. **Geriye Dönük Uyumluluk:** `wall_budget=None` veya `conservative_step_guard=False` durumlarında eski adım bütçesi ve reaktif durdurma semantiği %100 korunmuştur.

---

## 3. Sınır Durumları ve Yeniden Üretilebilir Karşı Örnekler (Counter-Examples)

Kullanıcı talimatının 6. maddesi uyarınca, tahmin tabanlı guard'ın kesin (hard real-time) bir süre garantisi vermediği iki adet bağımsız ve deterministik karşı örnekle kanıtlanmıştır:

### 3.1. Karşı Örnek 1: İlk Adım Aşımı (Initial Step Overshoot — `WARN-01`)
- **Koşul:** `initial_step_estimate = None` (varsayılan) ve $W < d_1$ (duvar bütçesi ilk adım süresinden küçük).
- **Mekanizma:** Döngü 1. adımın başında `step_durations` boş olduğu ve `initial_step_estimate` tanımlanmadığı için guard devreye giremez (`elapsed_now < wall_budget` sağlandığı sürece 1. adım başlatılır).
- **Test Kanıtı:** 10 ms bütçe ($W=0.01$s) verilen ve ilk adımı 51.7 ms süren simülasyonda:
  - `steps_executed`: 1
  - `total_wall_clock_seconds`: 0.0517s
  - `budget_overshoot_seconds`: **+0.0417s (+41.7 ms / bütçenin %417'si)**
  - `stopped_by_wall_budget`: `True`
  - `stopped_by_conservative_guard`: `False`
- **Bilimsel Çıkarım:** Başlangıç tahmini olmaksızın, ilk adım süresinden daha kısa bütçelerde bütçe aşımı kaçınılmazdır; çünkü Qiskit durum-vektörü simülasyonu atomiktir ve adım ortasında kesilemez.

### 3.2. Karşı Örnek 2: Komşuluk Karmaşıklığı Sıçraması (Complexity Spike — `WARN-02`)
- **Koşul:** `conservative_step_guard = True`, `safety_margin = 1.15`.
- **Mekanizma:** 1. ve 2. adımlar 10 ms sürmüştür. Guard 3. adım için $\max(10, 10) \times 1.15 = 11.5$ ms tahmin üretir. Kalan bütçe 35 ms (>11.5 ms) olduğu için guard 3. adıma izin verir. Ancak 3. adımda seçilen komşuluk daha fazla qubit gerektirdiğinde veya CPU frekansı düştüğünde adım 60 ms sürer.
- **Test Kanıtı:** $W = 0.055$s (55 ms) bütçede:
  - `steps_executed`: 3
  - `total_wall_clock_seconds`: 0.1045s
  - `budget_overshoot_seconds`: **+0.0445s (+44.5 ms)**
  - `stopped_by_wall_budget`: `True`
  - `stopped_by_conservative_guard`: `False`
- **Bilimsel Çıkarım:** Geçmiş adımların maksimumuna dayanan tahmin, arama uzayındaki karmaşıklık sıçramalarını matematiksel olarak garanti edemez.

### 3.3. Karşı Örnek 3 / Gerçek CPU Jitter Aşımı (Flaky Test Bulgusu — `WARN-04`)
- **Koşul:** PR #186 içindeki `tests/test_p5_s4j_timing_guard.py::test_qaoa_overshoot_comparison_with_and_without_guard` testi ($W=1.5$s, $n=60$, seed=20261205).
- **Gözlem:** Pytest çalıştırıldığında test zaman zaman `AssertionError: assert False is True` hatası ile başarısız olmaktadır.
- **Kök Neden:** Gerçek Linux CPU yükü ve frekans dalgalanması altında 3. adım tamamlandığında toplam süre $1.50355$s'ye ulaşmış ve bütçeyi **+3.55 ms** aşmıştır. Döngü başına dönüldüğünde:
  ```python
  if elapsed_now >= wall_budget: # 1.50355 >= 1.50000 -> True!
      stopped_by_wall_budget = True
      break
  ```
  koşulu `conservative_step_guard` bloğundan **önce** yer aldığı için döngü reaktif duvar durdurması ile sonlanmış, `stopped_by_conservative_guard` alanı `False` kalmıştır. PR #186 testindeki `assert res_with_guard.stopped_by_conservative_guard is True` varsayımı kırılmıştır.

---

## 4. QAOA 3s ve 10s Bütçe Karşılaştırması ve Süre Aşımı Analizi

PR #186 tarafından üretilen duman testi verileri (`reports/p5_s4j_timing_guard.json`) ve bağımsız taze çalıştırmalar karşılaştırılmıştır:

| Senaryo | Çözücü | Bütçe | Guard | Durum | Doğrulama | `solve_seconds` | `proc_wall` | Overhead | Süre Aşımı (`overshoot`) | Adım | Guard Durdurma |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `cp_sat_3s` | `cp_sat` | 3.0s | OFF | **OPTIMAL** | `VALID` | 0.876s | 1.182s | 0.306s | **+0.0000s** | 0 | False |
| `cp_sat_10s` | `cp_sat` | 10.0s | OFF | **OPTIMAL** | `VALID` | 0.720s | 0.978s | 0.258s | **+0.0000s** | 0 | False |
| `adaptive_lns_3s` | `adaptive_lns_matched` | 3.0s | ON | **FEASIBLE** | `VALID` | 2.917s | 3.196s | 0.280s | **+0.0000s** | 1,496 | True |
| `adaptive_lns_10s` | `adaptive_lns_matched` | 10.0s | ON | **FEASIBLE** | `VALID` | 9.912s | 10.208s | 0.296s | **+0.0000s** | 5,063 | True |
| `qaoa_3s_no_guard` | `lns_qaoa` | 3.0s | OFF | **FEASIBLE** | `VALID` | 3.724s | 4.152s | 0.428s | **+0.7240s** | 4 | False |
| `qaoa_10s_no_guard` | `lns_qaoa` | 10.0s | OFF | **FEASIBLE** | `VALID` | 10.741s | 11.123s | 0.382s | **+0.7409s** | 12 | False |
| `qaoa_3s_guarded` | `lns_qaoa` | 3.0s | ON | **FEASIBLE** | `VALID` | 1.424s | 1.815s | 0.391s | **+0.0000s** | 1 | True |
| `qaoa_10s_guarded` | `lns_qaoa` | 10.0s | ON | **FEASIBLE** | `VALID` | 8.981s | 9.268s | 0.287s | **+0.0000s** | 16 | True |

### Temel Değerlendirmeler:
1. **Süre Aşımının Önlenmesi:** Korumasız durumda QAOA bütçeyi +0.724s (3s bütçesinde %24.1 aşım) ve +0.741s (10s bütçesinde %7.4 aşım) aşarken, muhafazakâr koruma ile durağan koşullarda aşım **+0.0000 saniyeye** inmiştir.
2. **Çözüm Kalitesi Etkileşimi:** 3s bütçesinde korumasız QAOA 4 adım atarak 746.0 objektifine ulaşmış; korumalı QAOA ise bütçeye tam uymak için 1 adımdan sonra durmuş ve 768.0 objektifinde kalmıştır. Bu durum guard'ın bir hatası değil, adil bütçe kısıtına uymanın doğal bir sonucudur (korumasız koşu bütçeyi %24 aşarak haksız avantaj elde etmekteydi).
3. **Telemetri Bütünlüğü:** Tüm 8 koşuda `proc_wall == solve_seconds + startup_overhead_seconds` bağıntısı bit düzeyinde doğrulanmıştır ($\Delta < 10^{-4}$s).

---

## 5. Çözüm Geçerliliği, Tohum Determinizmi ve Fallback Mekanizması

1. **Bağımsız Doğrulama:** Tüm test ve duman koşularında üretilen aday atamalar `validate_candidate_solution` bağımsız doğrulayıcısı ile denetlenmiş; **%100.0 VALID** onaylanmıştır (0 INVALID, 0 UNKNOWN).
2. **Tohum Determinizmi:** Aynı rastgele tohum (`seed=424242` ve `seed=99999`) ile ikişer kez yinelenen çalıştırmalarda:
   - Adım sayıları özdeş çıkmıştır.
   - Son amaç değerleri (`final_objective`) bit düzeyinde eşit bulunmuştur.
   - Atama sözlükleri (`final_assignment`) birebir örtüşmüştür.
3. **0 Adım Fallback Güvenliği:** Aşırı dar bütçe veya büyük `initial_step_estimate` nedeniyle 0 adım atıldığı durumlarda:
   - Döngü çökmeksizin sonlanmıştır.
   - `initial_incumbent` bozulmadan `final_assignment` olarak döndürülmüştür.
   - Doğrulayıcı fallback çözümünü `VALID` olarak onaylamıştır.

---

## 6. Bilimsel Uyarılar (Warnings) ve İyileştirme Önerileri

Denetim sonucunda 4 adet bilimsel ve teknik uyarı kayıt altına alınmıştır:

### [WARN-01] İlk Adım Aşımı Riski (Initial Step Overshoot)
- **Bulgu:** `initial_step_estimate` parametresi verilmediğinde (`None`), ilk adımdan önce geçmiş adım verisi bulunmadığı için guard ilk adımı durduramaz. $W < d_1$ durumunda kaçınılmaz ilk adım aşımı oluşur (Karşı Örnek 1).
- **Öneri:** Dar bütçeli ($W < 1.0$s) `lns_qaoa` çağrılarında `initial_step_estimate=0.5` parametresi varsayılan veya önerilen olarak geçilmelidir.

### [WARN-02] Komşuluk Karmaşıklığı ve Süre Sıçraması (Non-stationary Step Spikes)
- **Bulgu:** Gelecek adım tahmini geçmiş adımların maksimumuna ($\max(D) \times \gamma$) dayandığından, arama sırasında ani karmaşıklık artışı yaşayan adımlarda (büyük qubitli komşuluk, CPU frekans düşüşü) bütçe aşımı gerçekleşebilir (Karşı Örnek 2).
- **Öneri:** Kritik bütçelerde emniyet katsayısı $\gamma$ (`safety_margin`) 1.15'ten 1.25 seviyesine çekilebilir.

### [WARN-03] Kesin Hard Real-Time Süre Garantisi Yokluğu
- **Bulgu:** Kuantum simülasyon adımları C++ durum-vektörü çekirdeğinde atomik olarak yürütülür; simülasyon ortasında kesinti (preemption) yapılamaz. Genel amaçlı Linux üzerinde çalışan tahmin tabanlı koruma mutlak/kesin hard real-time garanti sağlayamaz.
- **Öneri:** Dokümantasyonda ve API belgelerinde bu sınır açıkça ifade edilmeli; "kesin süre garantisi değil, en iyi çaba muhafazakâr tahminidir" ifadesi korunmalıdır.

### [WARN-04] Gerçek CPU Jitter Aşımı ve Test Kırılganlığı
- **Bulgu:** PR #186 içindeki `test_qaoa_overshoot_comparison_with_and_without_guard` testi gerçek CPU süresine bağlı olarak çalıştığından, 3.55 ms'lik ufak bir jitter aşımında dahi döngü reaktif `elapsed_now >= wall_budget` ile sonlanmakta ve `stopped_by_conservative_guard` alanı `False` kalarak testi kırmaktadır.
- **Öneri:** İlgili birim testte deterministik sahte saat kullanılmalı veya iddia `assert res_with_guard.stopped_by_wall_budget is True and res_with_guard.budget_overshoot_seconds <= 0.05` biçiminde esnetilmelidir.

---

## 7. Bağımsız Doğrulama ve Tekrar Üretme Komutları

Bu rapordaki tüm bulgular aşağıdaki komutlarla bağımsız olarak yeniden üretilebilir:

1. **Bağımsız Denetim Betiğini Çalıştırma:**
   ```bash
   cd /home/vest/QIT-worktrees/p5-s4k-timing-audit
   ./scripts/run_p5_s4k_audit.py
   ```

2. **S4-k Regresyon Test Paketini Çalıştırma (10 test, ~0.6s):**
   ```bash
   cd /home/vest/QIT-worktrees/p5-s4k-timing-audit
   python3 -m pytest tests/test_p5_s4k_timing_audit.py -v
   ```

3. **Karşı Örnek 1'i Tek Başına Yeniden Üretme (İlk Adım Aşımı):**
   ```bash
   python3 -c "
   import qit_solver.p5_s4c_prep as s4c
   from qit_solver.decomposition import run_decomposition_harness
   from unittest.mock import patch
   import time, qit_solver.decomposition as decomp

   p, c = s4c.parse_problem_dict(s4c.generate_scaling_instance(30, 'LOW', 20261200, 't')), s4c.construct_weak_initial_solution(s4c.parse_problem_dict(s4c.generate_scaling_instance(30, 'LOW', 20261200, 't')), strategy='all_drop')
   orig = decomp.extract_neighborhood
   with patch('qit_solver.decomposition.extract_neighborhood', side_effect=lambda *a, **k: (time.sleep(0.04), orig(*a, **k))[1]):
       r = run_decomposition_harness(problem=p, initial_incumbent=dict(c.assignment), solver_type='enumeration', budget=10, seed=20261200, wall_budget=0.01, conservative_step_guard=True, initial_step_estimate=None)
       print('Aşım:', r.budget_overshoot_seconds, 'Adım:', len(r.steps), 'Guard:', r.stopped_by_conservative_guard)
   "
   ```

4. **Karşı Örnek 2'yi Tek Başına Yeniden Üretme (Karmaşıklık Sıçraması):**
   ```bash
   python3 -c "
   import qit_solver.p5_s4c_prep as s4c
   from qit_solver.decomposition import run_decomposition_harness
   from unittest.mock import patch
   import time, qit_solver.decomposition as decomp

   p, c = s4c.parse_problem_dict(s4c.generate_scaling_instance(30, 'LOW', 20261200, 't')), s4c.construct_weak_initial_solution(s4c.parse_problem_dict(s4c.generate_scaling_instance(30, 'LOW', 20261200, 't')), strategy='all_drop')
   orig = decomp.extract_neighborhood
   step = 0
   def spike(*a, **k):
       global step; step += 1
       res = orig(*a, **k)
       time.sleep(0.06 if step == 3 else 0.01)
       return res
   with patch('qit_solver.decomposition.extract_neighborhood', side_effect=spike):
       r = run_decomposition_harness(problem=p, initial_incumbent=dict(c.assignment), solver_type='enumeration', budget=10, seed=20261200, wall_budget=0.055, conservative_step_guard=True, safety_margin=1.15, initial_step_estimate=0.01)
       print('Aşım:', r.budget_overshoot_seconds, 'Adım:', len(r.steps), 'Guard:', r.stopped_by_conservative_guard)
   "
   ```

5. **PR #186 JSON Raporunu Bağımsız İnceleme:**
   ```bash
   jq '.results[] | {label, solver, wall_budget, solve_seconds, proc_wall, budget_overshoot_seconds, stopped_by_conservative_guard}' reports/p5_s4j_timing_guard.json
   ```

---

## 8. Sonuç ve Önerilen Sıradaki Adım

1. PR #186 (`task/p5-s4j-timing-guard`, HEAD `2260b4e847ad9f83979a6dfca54806d0c0c5080f`) algoritma ve telemetri ayrımı açısından **teknik olarak başarılı ve güvenilirdir**.
2. Ancak tahmin tabanlı bir yaklaşımın kesin süre garantisi veremeyeceği (WARN-01..03) ve donanım jitter'ı altında birim testlerin kırılabileceği (WARN-04) bilimsel bir gerçek olarak tescil edilmiştir.
3. Bu denetim raporu (`docs/p5/S4K_TIMING_AUDIT_REPORT.md`), denetim JSON'u (`reports/p5_s4k_timing_audit.json`), markdown özeti (`reports/p5_s4k_timing_audit.md`), test paketi (`tests/test_p5_s4k_timing_audit.py`) ve çalıştırıcı betikler (`scripts/audit_p5_s4k.py`, `scripts/run_p5_s4k_audit.py`) izole `task/p5-s4k-timing-audit` dalında yeni bir PR olarak operatör incelemesine sunulacaktır.
4. Hiçbir PR otomatik merge edilmeyecek; Issue #166 ve Issue #66 açık tutulacaktır.
