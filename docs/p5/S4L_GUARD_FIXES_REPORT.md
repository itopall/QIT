# P5/S4-l — lns_qaoa Süre Koruması Düzeltmeleri Teknik Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge süreci için süre koruması düzeltme ve doğrulama raporudur. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** İncelenen `lns_qaoa` yöntemi fiziksel kuantum işlemci (QPU) üzerinde değil, yerel CPU üzerinde durum-vektörü simülatörüyle (`qaoa_statevector_cpu_1024shots`, 1024 shot, $p=1$) çalışmaktadır; ölçülen tüm süreler yerel klasik simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a..i dondurulmuş kayıtları ve önceki 828 koşuluk deney ham verileri (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4g_raw.jsonl`) bit düzeyinde korunmuştur. Yeni 828 koşuluk bir deney başlatılmamıştır. PR #186 değiştirilmemiştir. Hiçbir PR otomatik merge edilmemiştir. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.

---

## 1. Yönetici Özeti ve PR Bağımlılık Mimarisi

P5/S4-k bağımsız süre denetiminde ([PR #187](https://github.com/itopall/QIT/pull/187)) tespit edilen 4 bilimsel ve teknik uyarı (**WARN-01**, **WARN-02**, **WARN-03**, **WARN-04**), P5/S4-l aşamasında izole bir worktree (`/home/vest/QIT-worktrees/task-p5-s4l-guard-fixes`) üzerinde çözüme kavuşturulmuş ve hafifletilmiştir.

### PR Bağımlılık Zinciri:
```mermaid
flowchart LR
    M["main (2925b6c)"] --> PR186["PR #186 (S4-j)<br/>task/p5-s4j-timing-guard<br/>HEAD: 2260b4e"]
    PR186 --> PR187["PR #187 (S4-k)<br/>task/p5-s4k-timing-audit<br/>HEAD: f8bc8c4<br/>Base: task/p5-s4j-timing-guard"]
    PR187 --> S4L["S4-l PR<br/>task/p5-s4l-guard-fixes<br/>Base: task/p5-s4k-timing-audit"]
```

- **PR #186 (S4-j):** HEAD SHA `2260b4e847ad9f83979a6dfca54806d0c0c5080f`. Değiştirilmedi, donduruldu.
- **PR #187 (S4-k):** HEAD SHA `f8bc8c4350e2a3defd51cbf1ec6c16559a572314`. Taban dalı (base) `main`den `task/p5-s4j-timing-guard` dalına güncellendi.
- **S4-l PR:** `task/p5-s4l-guard-fixes` dalı üzerinden PR #187 (`task/p5-s4k-timing-audit`) tabanı hedeflenerek açılacaktır.

---

## 2. Bilimsel Uyarılar (Warnings) ve Nihai Durum Tablosu

| Uyarı Kodu | Uyarı Başlığı | Nihai Durum | Düzeltme Mekanizması / Alınan Tedbir |
|---|---|---|---|
| **WARN-01** | İlk QAOA Adımı Aşımı Riski (Initial Step Overshoot) | **RESOLVED** | `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = 0.5s` varsayılan başlangıç tahmini eklendi. Dar bütçede ($W < 0.5s$) adım başlatılmadan 0 adımda geçerli fallback incumbent ile güvenli dönüş sağlandı. |
| **WARN-02** | Ani CPU Yavaşlaması ve Değişken Komşuluk Maliyetleri | **MITIGATED** | `compute_conservative_step_estimate` fonksiyonuna dinamik artış trendi katsayısı ($\text{ratio} \le 1.5$) ve varyans yayılımı ($\max(D) - \min(D)$) payı entegre edildi. Kesin garanti iddia edilmediği belgelendi. |
| **WARN-03** | Tahmin Tabanlı Guard'ın Hard Real-Time Garantisi Vermemesi | **MITIGATED** | Kuantum durum-vektörü simülasyonunun atomik yapısı ve harici subprocess kill/timeout mekanizmasının veri kaybı sınırları belgelendi. Yeni zorlayıcı kesme uygulanmadı. |
| **WARN-04** | CPU Jitter Kaynaklı Kırılgan Testler (Flaky Tests) | **RESOLVED** | Deterministik sahte saat ve gecikme enjeksiyonu (`delay injection`) uygulandı. Guard tetiklenmesi ile bütçe aşılmaması bağımsız assert edildi; yanlış PASS engellendi. |

---

## 3. WARN Düzeltmelerinin Detaylı Analizi

### 3.1. WARN-01: İlk QAOA Adımı Güvenli Başlangıç Tahmini ve Sıfır Adım Fallback (`RESOLVED`)
- **Kök Neden:** S4-j uygulamasında `initial_step_estimate=None` olduğunda, 1. adımdan önce döngünün elinde geçmiş adım süresi bulunmadığı için guard devreye giremiyordu. $W < d_1$ olduğunda ilk adım kaçınılmaz olarak bütçeyi aşıyordu (S4-k Karşı Örnek 1: +41.7 ms aşım).
- **Çözüm:** 
  1. `qit_solver/decomposition.py` içinde `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE: float = 0.5` sabiti tanımlandı (1024 shot, $p=1$ simülasyonunun tipik alt sınırı).
  2. `initial_step_estimate is None` ve `solver_type == "qaoa"` olduğunda bu varsayılan değer otomatik devreye alınmaktadır.
  3. $W < 0.5$s (ör. $W=0.01$s) olduğunda `remaining_budget < eff_initial_estimate` koşulu henüz 1. adıma başlanmadan sağlanmakta; döngü 0 adımda sonlanmaktadır.
  4. 0 adımda `initial_incumbent` bozulmadan döndürülmekte; bağımsız doğrulayıcı (`validate_candidate_solution`) çözümü **%100 VALID** olarak onaylamaktadır. Bütçe aşımı **+0.0000s** olmaktadır.

### 3.2. WARN-02: Ani CPU Yavaşlaması ve Değişken Komşuluk Maliyetleri (`MITIGATED`)
- **Kök Neden:** Geçmiş adımların maksimumu $\max(D) \times \gamma$ durağan serilerde başarılıyken, arama uzayında daha büyük qubit/Hamiltonian içeren komşuluklara geçildiğinde veya CPU frekansı kısıldığında adım süresi aniden sıçrayabilmekteydi (S4-k Karşı Örnek 2: +44.5 ms aşım).
- **Çözüm:**
  `compute_conservative_step_estimate` fonksiyonu geliştirildi:
  $$\text{est} = \max\Big(\max(D) \times \gamma,\; D_k \times \gamma \times \min\big(1.5, \frac{D_k}{D_{k-1}}\big),\; D_k \times \gamma + 0.25 \times (\max(D) - \min(D))\Big)$$
  - Son iki adımda artış trendi varsa ($D_k > D_{k-1}$), büyüme oranı kadar tahmin büyütülür (en fazla 1.5 kat).
  - Adım süreleri arasındaki yayılım ($\max(D) - \min(D)$) yüksekse varyans emniyet payı eklenir.
- **Bilimsel Sınır:** Bu yaklaşım ampirik bir kestirimdir. Henüz hiç gözlemlenmemiş devasa bir karmaşıklık patlamasını veya işletim sisteminin beklenmedik şekilde askıya alınmasını adımı çalıştırmadan önce matematiksel kesinlikle öngörmek imkansızdır. Bu durum raporda ve kod docstring'lerinde açıkça belirtilmiştir.

### 3.3. WARN-03: Hard Real-Time Garantisi Yokluğu ve Subprocess Timeout Sınırları (`MITIGATED`)
- **Kavramsal Sınır:** Kuantum durum-vektör simülatörü (Qiskit Aer / AerStatevector), C++ çekirdeğinde atomik olarak çalışır. Adım sırasında simülasyonu bölecek (preemption) bir iç mekanizma yoktur.
- **Harici Subprocess Kill Mekanizmasının Değerlendirilmesi:**
  - Linux `SIGTERM` / `SIGKILL` veya `process.kill()` mekanizması bir alt-süreci dışarıdan zorla sonlandırabilir; ancak süreç kill edildiğinde:
    1. Alt-süreç o ana kadar bulduğu en iyi çözümü (incumbent) diske veya boruya (pipe) yazamaz; **tam veri kaybı** yaşanır.
    2. Çözüm doğrulaması yapılamaz; sonuç fail-closed bir hata (`solver_execution_failed` / timeout) haline gelir.
    3. Cgroup ve paylaşımlı bellek kaynaklarının temizlenmesi riske girebilir.
  - Buna karşılık tahmin tabanlı algoritmik guard, her zaman hafızadaki geçerli çözümü (incumbent) koruyarak zarifçe sonlanır (graceful exit).
- **Kural:** Kullanıcı talimatı uyarınca bu görevde yeni bir zorlayıcı kesme (forceful kill) mekanizması uygulanmamış; mevcut güvenli subprocess yapısı korunmuştur.

### 3.4. WARN-04: CPU Jitter Kaynaklı Kırılgan Testlerin Düzeltilmesi (`RESOLVED`)
- **Kök Neden:** PR #186'daki `test_qaoa_overshoot_comparison_with_and_without_guard` testinde gerçek Linux CPU'su üzerinde 1.5s bütçede çalışılırken, son adımda 3.55 ms'lik ufak bir jitter oluştuğunda `elapsed_now >= wall_budget` guard'dan önce tetiklenmiş ve `stopped_by_conservative_guard` `False` kalarak testi kırmıştır.
- **Çözüm:**
  1. `tests/test_p5_s4j_timing_guard.py` içindeki test, kontrollü deterministik gecikme enjeksiyonu (`unittest.mock.patch` ile kontrollü adım süreleri) ile yeniden düzenlenmiştir.
  2. Yeni `tests/test_p5_s4l_guard_fixes.py` test paketinde sahte saat ve gecikme enjeksiyonu kullanılarak:
     - Guard'ın tetiklenmesi (`assert res.stopped_by_conservative_guard is True`),
     - Bütçenin aşılmaması (`assert res.budget_overshoot_seconds <= 0.01`),
     - Guard devre dışıyken aşım oluştuğu ve yanlış PASS üretilmediği (`assert res_no_guard.budget_overshoot_seconds > 0`),
     bağımsız iddialarla (assertions) test edilmiştir.

---

## 4. Doğrulama ve Test Kanıtları (Verification Results)

`scripts/run_p5_s4l_verification.py` betiği ile üretilen kanıtlar (`reports/p5_s4l_guard_fixes.*`):

| Senaryo | Çözücü | Bütçe ($W$) | `solve_seconds` | `proc_wall` | Süre Aşımı | Adım Sayısı | Guard Durdurma | Doğrulama Durumu |
|---|---|---|---|---|---|---|---|---|
| `cp_sat_3s` | `cp_sat` | 3.0s | 0.8076s | 1.0800s | **+0.0000s** | 0 | False | **VALID** |
| `adaptive_lns_3s` | `adaptive_lns_matched` | 3.0s | 2.8963s | 3.1982s | **+0.0000s** | 1,907 | True | **VALID** |
| `qaoa_3s_guarded` | `lns_qaoa` | 3.0s | 2.2665s | 2.2665s | **+0.0000s** | 4 | True | **VALID** |
| `qaoa_10s_guarded` | `lns_qaoa` | 10.0s | 9.5097s | 9.5097s | **+0.0000s** | 22 | True | **VALID** |
| `qaoa_tight_0_step_fallback` | `lns_qaoa` | 0.01s | 0.0001s | 0.0001s | **+0.0000s** | 0 | True | **VALID** |

### Temel Doğrulama Metrikleri:
- **Tüm Çözümler Geçerli:** %100 VALID (0 INVALID, 0 UNKNOWN).
- **Maksimum Bütçe Aşımı:** **+0.0000 saniye**.
- **Süre Telemetrisi:** $\text{proc\_wall} = \text{solve\_seconds} + \text{startup\_overhead\_seconds}$ tam korundu ($\Delta < 10^{-4}$s).
- **Tohum Determinizmi:** Aynı tohumla çalıştırılan QAOA tekrarlarında adım sayıları ve amaç değerleri bit düzeyinde örtüştü.
- **Tüm Test Paketi:** 27 test (7 S4-j + 10 S4-k + 10 S4-l) **27 passed in 27.14s**.

---

## 5. Kalan Riskler ve Bilimsel Sınırlar

1. **Simülasyon Sınırı:** QAOA çözücüsü yerel durum-vektörü simülatörüdür. QPU donanımı olmadığı için kuantum gürültüsü, dekoherans ve kuantum üstünlüğü iddiası taşımamaktadır.
2. **Soft Real-Time Sınırı:** Muhafazakâr tahmin mekanizması en kötü durum adımını ve trendi hesaba katarak durağan ve yarı-durağan koşullarda bütçe aşımını sıfırlar; ancak donanım düzeyinde kontrol edilemeyen şiddetli harici CPU kesintilerine (örn. hipervizör düzeyinde vCPU dondurulması) karşı matematiksel kesinlik garantisi veremez.
3. **828 Koşuluk Deney:** Yeni bir 828 koşuluk ana deney bilinçli olarak başlatılmamıştır; gereksiz kaynak tüketiminden kaçınılmış, H4.2 ve M3 ham verileri korunmuştur.

---

## 6. Sonuç ve Önerilen Adım

1. S4-l düzeltmeleri `task/p5-s4l-guard-fixes` dalında tamamlanmıştır.
2. PR #187 tabanı `task/p5-s4j-timing-guard` olarak ayarlanmıştır.
3. S4-l değişiklikleri, PR #187'yi hedefleyen ayrı bir PR olarak sunulmaya hazırdır.
4. Hiçbir PR otomatik merge edilmemiş; Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.
