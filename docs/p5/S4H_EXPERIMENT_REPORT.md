# P5/S4-h — Düzeltilmiş 828 Koşuluk Ana Deney ve Bilimsel Sonuç Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir algoritma kıyaslama ve süre yönetimi araştırma deneyidir. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** Deneyde incelenen `lns_qaoa` yöntemi fiziksel kuantum donanımı (QPU) değil, yerel CPU üzerinde çalışan 1024 shot durum-vektörü simülatörüdür (`qaoa_statevector_cpu_1024shots`); ölçülen tüm duvar ve çözücü süreleri yerel simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a/b/c/d/e/f/g kayıtları ve önceki 828 koşuluk ham veri dosyaları (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4d_results.csv`, `reports/p5_s4d_results.json`) dokunulmazdır ve bit düzeyinde korunmuştur. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.

---

## 1. Yönetici Özeti ve Temel Bulgular

- **Görev:** P5/S4-h: S4-g dondurulmuş manifesti ve S4-f süre yönetimi düzeltmeleri (WARN-01 ve WARN-02 giderimi) altında 828 koşuluk düzeltilmiş ana deneyin yürütülmesi, sonuçların doğrulanması ve S4-d ile eşleşik bilimsel karşılaştırması.
- **Çalışma Alanı / Dalı:** İzole worktree `/home/vest/QIT-worktrees/task-p5-s4h-experiment` (`task/p5-s4h-experiment`), `origin/main` HEAD commit'i (`c21c641`) üzerinden oluşturuldu; korunan ana ağaç (`/home/vest/QIT`) ve geçmiş veriler korunmuştur.
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (**OPEN**), [Issue #66](https://github.com/itopall/QIT/issues/66) (**OPEN**).
- **Referans PR'lar:** [PR #180](https://github.com/itopall/QIT/pull/180) (S4-d İlk Deney), [PR #181](https://github.com/itopall/QIT/pull/181) (S4-e Denetim), [PR #182](https://github.com/itopall/QIT/pull/182) (S4-f Süre Yönetimi), [PR #183](https://github.com/itopall/QIT/pull/183) (S4-g Ön Kontrol & Hazırlık).
- **Temel Sonuçlar:**
  1. **%100 Başarı ve Sıfır Timeout:** 828 koşunun 828'i de başarıyla tamamlanmış ve bağımsız doğrulayıcı tarafından **VALID** olarak onaylanmıştır (828/828 geçerli; başarı oranı %100, Wilson %95 GA: [%98.42, %100.0]). S4-d'deki **6 timeout'un tamamı sıfırlanmıştır (0 timeout)**.
  2. **Yüksek İsabetli Süre Modellemesi:** Deney öncesi S4-f ampirik birim süreleriyle tahmin edilen toplam süre **~94.5 dakika (1.58 saat)** iken, deneyin gerçek oturum duvar süresi **95.26 dakika (5,716 saniye = 1.59 saat)** olarak gerçekleşmiştir. Tahmin ile gerçek arasındaki sapma yalnızca **+%0.80**'dir.
  3. **Net Süre Tasarrufu:** Toplam alt-süreç duvar süresi (`proc_wall`) toplamı S4-d'deki 7,857.1 saniyeden (2.18 saat) **5,699.0 saniyeye (1.58 saat)** düşürülerek **2,158.2 saniye (%27.5 net tasarruf)** sağlanmıştır.
  4. **Algoritmik Hükümlerin Sarsılmazlığı:** 18 hücre karşılaştırmasının tamamında (3 katman × 2 bütçe × 3 kontrast) S4-d'de elde edilen yönsel hükümler (%100) korunmuştur:
     - `adaptive_lns_matched_vs_cp_sat`: 5 hücrede `WORSE` (medyan fark +%1.01 ile +%2.42), 1 hücrede `INCONCLUSIVE` (hard_n120_low tight bütçede medyan fark +%0.76, p_adj=0.343).
     - `lns_qaoa_vs_cp_sat`: 6 hücrenin tamamında `WORSE` (medyan fark +%253.93 ile +%284.58; p_adj < 10⁻⁶).
     - `lns_qaoa_vs_adaptive_lns_matched`: 6 hücrenin tamamında `WORSE` (medyan fark +%237.24 ile +%280.76; p_adj < 10⁻⁶).
  5. **Regresyon Bütünlüğü:** 10 yeni S4-h regresyon testi eklenmiş; toplam 295 P5 hedef testinin tamamı **PASS** (0 fail) vermiştir.

---

## 2. Dondurulmuş Manifest ve Başlangıç Öncesi Doğrulama (Preflight Gates)

Deney yürütülmeden önce S4-g manifestinin dondurulmuş SHA-256 imzaları ve 9 kritik ön kontrol kapısı otomatik olarak denetlenmiş ve eksiksiz **PASS** almıştır:

- **Dondurulmuş Hash Değerleri:**
  - `manifest_sha256`: `0a797ca986a7844f61aa2776737efdc3753ccb37d81447e2e38e601b821dd1c5` (**DOĞRULANDI**)
  - `matrix_sha256`: `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1` (S4-c ile %100 özdeş, **DOĞRULANDI**)
  - `design_sha256`: `c0bf1aabf4c976fd045c88cb431426aa9f1ca30195610eaa1f09cc928eb4a712` (**DOĞRULANDI**)
- **9 Kritik Preflight Kapısı:**
  1. `frozen_artifacts_verified` -> **PASS**
  2. `disk_space_sufficient` -> **PASS** (36.87 GiB boş alan)
  3. `rlimit_512_applied` -> **PASS** (Alt-süreçte 512 MiB sanal adres tavanı uygulandı; tepe RSS 51.3 MiB)
  4. `single_worker_single_thread` -> **PASS** (`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`)
  5. `checkpoint_resume_verified` -> **PASS** (`flock` kilitli CheckpointStore, çift kayıt önleme)
  6. `independent_validator_verified` -> **PASS** (Geçerli aday VALID, geçersiz aday fail-closed ret)
  7. `weak_initial_solution_matched` -> **PASS** (Matched ve QAOA kolları ortak `all_drop` başlangıç maliyeti ve atama SHA'sı ile başladı)
  8. `fair_timing_wiring_verified` -> **PASS** (Aktif duvar süresi kontrolü, `proc_wall` ve `solve_seconds` ayrımı)
  9. `deterministic_reproducibility` -> **PASS** (İki bağımsız koşu birebir özdeş sonuç verdi)
- **Hafif Smoke Testi (0.5s):** 3 çözücü × 0.5s -> 3/3 VALID (%100), toplam 2.16 saniye.

---

## 3. 828 Koşuluk Deney Yürütmesi ve Veri Bütünlüğü

Kullanıcı onayı kapsamında 828 koşu `reports/p5_s4g_raw.jsonl` atomik checkpoint dosyasına yazılmıştır.

| Metrik | S4-d (İlk Deney) | S4-h / S4-g (Düzeltilmiş Deney) | Değişim / Durum |
|---|---|---|---|
| **Toplam Koşu** | 828 | **828** | Eksiksiz (%100) |
| **Birincil Koşu (Primary)** | 720 (120 problem × 3 çözücü × 2 bütçe) | **720** | Birebir eşleşti |
| **Zamanlama Tekrarı (Replicate)** | 108 (18 problem × 3 çözücü × 2 tekrar) | **108** | Birebir eşleşti |
| **Başarılı / Geçerli Koşu (VALID)** | 822 (%99.28) | **828 (%100.0)** | +6 koşu artış |
| **Zaman Aşımı (Timeout)** | 6 (%0.72) | **0 (%0.0)** | **-6 timeout (Tümü çözüldü)** |
| **Mükerrer Kayıt** | 0 | **0** | Sıfır mükerrer |
| **Manifest Sıralaması** | SEEDED_SHUFFLE | **SEEDED_SHUFFLE** | %100 Uyumlu |

### S4-d'deki 6 Timeout Koşusunun S4-h Kurtarılma Detayı:
S4-d'de `adaptive_lns_matched` döngüsünün durmaksızın tüm adımları çalıştırması ve 30s alt-süreç tavanını aşması nedeniyle timeout alan 6 koşunun S4-h'deki durumu:

| Run Key | Problem & Algoritma & Bütçe | S4-d Durumu (Süre) | S4-h Durumu (Süre) | S4-h Doğrulama & Amaç |
|---|---|---|---|---|
| `ctl_n60_low_s20435418` | `adaptive_lns_matched` (tight 3s) | TIMEOUT (9.01s) | **FEASIBLE (3.16s)** | VALID (obj=223.0) |
| `mid_n100_low_s20308714` | `adaptive_lns_matched` (tight 3s) | TIMEOUT (9.00s) | **FEASIBLE (3.64s)** | VALID (obj=326.0) |
| `hard_n120_low_s20443337` | `lns_qaoa` (standard 10s) | TIMEOUT (30.01s) | **FEASIBLE (11.71s)** | VALID (obj=1441.0) |
| `ctl_n60_low_s20300795` | `adaptive_lns_matched` (standard 10s) | TIMEOUT (30.01s) | **FEASIBLE (10.19s)** | VALID (obj=215.0) |
| `hard_n120_low_s20514608` | `adaptive_lns_matched` (standard 10s) | TIMEOUT (30.01s) | **FEASIBLE (11.26s)** | VALID (obj=347.0) |
| `mid_n100_low_s20269119` | `adaptive_lns_matched` (standard 10s) | TIMEOUT (30.01s) | **FEASIBLE (10.69s)** | VALID (obj=318.0) |

---

## 4. Süre Yönetimi Düzeltmeleri ve Performans Analizi (S4-h vs S4-d)

### 4.1. WARN-01 Giderimi (LNS Duvar Bütçesi Riayeti)
- **Eski Durum (S4-d):** LNS döngüsü duvar saatini denetlemediği için 3s bütçeli koşularda ortalama 6.12s, 10s bütçeli koşularda ortalama 19.41s çözücü süresi harcıyor ve süreci ~20.36 saniyede tamamlıyordu.
- **Yeni Durum (S4-h):** Monotonic `perf_counter` aktif bütçe kontrolü sayesinde 3s bütçede ortalama çözücü süresi **3.00s** (ortalama `proc_wall` **3.85s**); 10s bütçede ortalama çözücü süresi **10.00s** (ortalama `proc_wall` **10.90s**) olmuştur.
- **Sonuç:** Fazladan çalışan gereksiz 10 saniyelik CPU israfı tamamen ortadan kaldırılmıştır.

### 4.2. WARN-02 Giderimi (QAOA Güvenli Yüksek S_max Tavanı)
- **Eski Durum (S4-d):** Sabit $S_{\max}=16$ (3s) ve $S_{\max}=40$ (10s) tavanları nedeniyle QAOA adımları erken bittiğinde algoritma bütçe dolmadan sonlanıyordu.
- **Yeni Durum (S4-h):** $S_{\max}=500$ (3s) ve $S_{\max}=1000$ (10s) güvenli yüksek tavanları tanımlanmış (`early_stopping_by_step_cap = False`), durdurma kararı tamamen aktif duvar süresi bütçesine devredilmiştir.

### 4.3. Çözücü Bazında Ortalama Süre Karşılaştırması

| Çözücü | Duvar Bütçesi | S4-d `proc_wall` (Ortalama) | S4-h `proc_wall` (Ortalama) | S4-d `solve_seconds` | S4-h `solve_seconds` |
|---|---|---|---|---|---|
| `cp_sat` | 3.0s | 2.66 s | 2.92 s | 1.97 s | 2.05 s |
| `cp_sat` | 10.0s | 5.68 s | 6.11 s | 4.99 s | 5.26 s |
| `adaptive_lns_matched` | 3.0s | 6.86 s | **3.85 s** | 6.12 s | **3.00 s** |
| `adaptive_lns_matched` | 10.0s | 20.36 s | **10.90 s** | 19.41 s | **10.00 s** |
| `lns_qaoa` | 3.0s | 5.48 s | **4.14 s** | 4.76 s | **3.22 s** |
| `lns_qaoa` | 10.0s | 12.78 s | **11.13 s** | 11.95 s | **10.21 s** |

### 4.4. Gerçek Süre vs Tahmini Süre Sapması
- **Ön Kontrol Tahmini:** 5,670 saniye (~94.5 dakika / ~1.58 saat).
- **Gerçek Oturum Süresi:** 5,716 saniye (95.26 dakika / 1.59 saat).
- **Sapma:** $\frac{5716 - 5670}{5670} \times 100 = \mathbf{+\%0.80}$.
- **Açıklama:** S4-f pilotundan elde edilen ampirik birim süre modeli, 828 koşunun tamamında olağanüstü yüksek bir doğrulukla gerçekleşmiştir. Küçük 46 saniyelik fark, alt-süreç fork ve IPC başlatma gecikmelerindeki mikro dalgalanmalardan kaynaklanmaktadır.

### 4.5. Aktif Çözücü Bütçe Riayeti, Tek Adım Aşımı ve Startup Overhead Detayı (WARN-02 Açıklığı)

Süreç duvar süresi (`proc_wall`) ile çözücü duvar süresi (`solve_seconds`) arasındaki fark ve tek adım granülaritesinden kaynaklanan bütçe aşımları bağımsız denetim standartlarına uygun olarak şeffaf biçimde aşağıda belgelenmiştir:

| Algoritma | Bütçe | Koşu | Ort. `solve_seconds` | Max `solve_seconds` | Max Bütçe Aşımı | Ort. `proc_wall` | Ort. Startup Overhead |
|---|---|---|---|---|---|---|---|
| `cp_sat` | tight (3.0s) | 120 | 2.048 s | 3.193 s | +0.1927 s | 2.918 s | 0.870 s (Python + import + init) |
| `cp_sat` | standard (10.0s) | 156 | 5.261 s | 10.114 s | +0.1140 s | 6.115 s | 0.853 s (Python + import + init) |
| `adaptive_lns_matched` | tight (3.0s) | 120 | 3.001 s | 3.002 s | +0.0024 s | 3.848 s | 0.847 s (Python + import + init) |
| `adaptive_lns_matched` | standard (10.0s) | 156 | 10.001 s | 10.005 s | +0.0053 s | 10.900 s | 0.900 s (Python + import + init) |
| `lns_qaoa` | tight (3.0s) | 120 | 3.221 s | 3.829 s | **+0.8293 s** | 4.142 s | 0.921 s (Python + import + init) |
| `lns_qaoa` | standard (10.0s) | 156 | 10.212 s | 10.893 s | **+0.8929 s** | 11.127 s | 0.914 s (Python + import + init) |

**Temel Bulgular ve Bütçe Aşımı Analizi:**
1. **Startup Overhead:** Tüm çözücülerde `proc_wall`, `solve_seconds` değerinden ortalama ~0.85–0.92 saniye büyüktür. Bu fark; Linux alt-süreç çatallanması (fork), Python kütüphane içe aktarımı, tohumdan problem üretimi ve bağımsız çözüm doğrulama/serileştirme maliyetidir.
2. **Adaptive LNS Bütçe Hassasiyeti:** S4-f adil süre yönetimi sayesinde `adaptive_lns_matched` döngüsü bütçe sınırına mikrosaniyelik duyarlılıkla uymuş; 3s bütçede azami +2.4 ms, 10s bütçede azami +5.3 ms sapmayla durmuştur (S4-d'deki post-hoc budama ve timeout riski tamamen sıfırlanmıştır).
3. **QAOA Tek Adım Atomik Simülasyon Aşımı (+0.893s):** `lns_qaoa` kolunda yerel CPU durum-vektörü simülasyonu (1024 shot, 16 qubit) adım başına ~250–800 ms sürmektedir. Arama döngüsü bütçe kontrolünü adım sonrasında yaptığından (`elapsed >= wall_budget`), son adım tamamlandığında `solve_seconds` standard bütçede azami **+0.8929 saniye**, tight bütçede azami **+0.8293 saniye** bütçe tavanını aşmıştır. Bu aşım, simülasyonun kesintisiz atomik doğasından kaynaklanmakta olup sonuçlarda gizlenmemiştir. CP-SAT'ın dahili thread senkronizasyonunda da benzer şekilde +0.193s'ye kadar tek adım payı gözlenmiştir.

---

## 5. İstatistiksel ve Bilimsel Sonuçlar (18 Hücre Eşleştirmesi)

120 bağımsız problem birincil analiz birimi kabul edilmiş; 720 birincil koşu üzerinden eşleştirilmiş Wilcoxon signed-rank testi ve iki ayrı çoklu hipotez düzeltme ailesi uygulanmıştır:
- **Birincil Aile (Standard Bütçe, 10s):** 9 test üzerinde Holm-Bonferroni aile-bazı hata oranı (FWER $\alpha=0.05$) kontrolü.
- **İkincil Aile (Tight Bütçe, 3s):** 9 test üzerinde Benjamini-Hochberg yanlış keşif oranı (FDR $q=0.05$, keşifsel) kontrolü.

### 18 Hücre Karşılaştırma Matrisi (Holm FWER ve BH FDR Ayrımlı):

| Katman | Bütçe | Karşılaştırma | Hüküm | Medyan Fark (%) | IQR (%) | p95 (%) | Bootstrap %95 GA (%) | Ham $p$ | Holm FWER $p$ | BH FDR $q$ |
|---|---|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low` | 3s (tight) | `lns_qaoa_vs_cp_sat` | **WORSE** | +270.60% | 37.58% | +329.52% | [+253.62%, +275.36%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `ctl_n60_low` | 3s (tight) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +2.37% | 4.20% | +9.79% | [+1.54%, +3.90%] | 1.83e-06 | 5.48e-06 | 2.35e-06 |
| `ctl_n60_low` | 3s (tight) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +256.25% | 41.77% | +317.88% | [+239.25%, +267.67%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `mid_n100_low` | 3s (tight) | `lns_qaoa_vs_cp_sat` | **WORSE** | +284.58% | 38.17% | +320.95% | [+273.33%, +293.57%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `mid_n100_low` | 3s (tight) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +1.03% | 3.96% | +6.36% | [+0.14%, +2.61%] | 2.80e-04 | 5.60e-04 | 3.15e-04 |
| `mid_n100_low` | 3s (tight) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +273.08% | 35.42% | +314.36% | [+262.40%, +290.00%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `hard_n120_low` | 3s (tight) | `lns_qaoa_vs_cp_sat` | **WORSE** | +282.51% | 31.38% | +323.30% | [+274.16%, +296.49%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `hard_n120_low` | 3s (tight) | `adaptive_lns_matched_vs_cp_sat` | **INCONCLUSIVE** | +0.76% | 3.41% | +8.90% | [-0.56%, +1.44%] | 3.43e-01 | 3.43e-01 | 3.43e-01 |
| `hard_n120_low` | 3s (tight) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +280.76% | 38.71% | +320.23% | [+269.60%, +296.59%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `ctl_n60_low` | 10s (standard) | `lns_qaoa_vs_cp_sat` | **WORSE** | +253.93% | 44.10% | +284.80% | [+230.79%, +263.11%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `ctl_n60_low` | 10s (standard) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +2.42% | 3.99% | +9.79% | [+1.72%, +3.90%] | 1.83e-06 | 5.48e-06 | 2.35e-06 |
| `ctl_n60_low` | 10s (standard) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +237.24% | 46.94% | +280.27% | [+224.62%, +253.32%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `mid_n100_low` | 10s (standard) | `lns_qaoa_vs_cp_sat` | **WORSE** | +279.32% | 34.78% | +305.60% | [+266.03%, +285.64%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `mid_n100_low` | 10s (standard) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +1.79% | 3.92% | +6.36% | [+0.44%, +3.36%] | 8.62e-06 | 1.72e-05 | 9.70e-06 |
| `mid_n100_low` | 10s (standard) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +265.61% | 41.62% | +300.41% | [+254.66%, +281.21%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `hard_n120_low` | 10s (standard) | `lns_qaoa_vs_cp_sat` | **WORSE** | +280.30% | 33.50% | +308.63% | [+272.93%, +291.91%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |
| `hard_n120_low` | 10s (standard) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +1.01% | 3.60% | +8.93% | [-0.41%, +1.72%] | 2.17e-02 | 2.17e-02 | 2.17e-02 |
| `hard_n120_low` | 10s (standard) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +275.25% | 40.97% | +307.10% | [+263.66%, +284.74%] | 3.71e-08 | 3.34e-07 | 5.56e-08 |

*Not:* Standart 10s bütçesinde birincil hipotezler için Holm FWER sütunu, dar 3s bütçesinde ikincil keşifsel analiz için BH FDR sütunu bağlayıcıdır. Her iki düzeltme yöntemi altında da yönsel hükümler (17 WORSE, 1 INCONCLUSIVE) eksiksiz örtüşmektedir.

---

## 6. Algoritmik Dinamikler ve Hesaplama Asimetrisi Analizi

Deney sonuçları, çözücülerin iç dinamiklerine dair önemli kanıtlar sunmaktadır:

1. **CP-SAT Hakimiyeti:** CP-SAT, 276 koşunun tamamında geçerli çözümler üretmiş; %55.07 oranında küresel optimum kanıtı (`OPTIMAL`) vermiştir. Ortalama optimality gap 33.69 seviyesindedir.
2. **LNS İyileştirme Verimliliği:** `adaptive_lns_matched`, ortalama **6,744.8 adım** atarak ortalama **88.9 başarılı iyileştirme** kaydetmiştir. CP-SAT'a kıyasla maliyet farkı yalnızca +%1.0 ile +%2.4 arasındadır.
3. **Hesaplama Asimetrisi ve Performans Farkı Bileşenleri (WARN-03 Düzenlemesi):**
   - Her iki LNS algoritması da özdeş `all_drop` başlangıç çözümüyle ve ortak komşuluk sırasıyla başlamaktadır.
   - Ancak `adaptive_lns_matched` alt-problemleri yerel CP-SAT çözücüsüyle çözerken adım başına yalnızca **~0.5 milisaniye** harcamaktadır.
   - Buna karşılık `lns_qaoa`, alt-problemleri yerel CPU üzerinde 1024 shot durum-vektörü simülatörüyle çözdüğünden adım başına **~250–350 milisaniye** (karmaşık komşuluklarda ~800 ms'ye kadar) harcamaktadır.
   - Bu nedenle aynı 10 saniyelik duvar bütçesi içinde `adaptive_lns_matched` ~10,000–15,000 adım atabilirken, `lns_qaoa` ortalama yalnızca **23.0 adım** atabilmekte ve yalnızca **9.9 iyileştirme** gerçekleştirebilmektedir.
   - **Kanıt Düzeyine Uygun Bilimsel Açıklama:** Gözlemlenen performans farkı tekil bir faktörün ("yegane neden") sonucu değildir; aşağıdaki üç bileşenin birleşik etkisidir:
     1. **Yerel CPU Simülasyon Maliyeti:** Durum-vektörü simülasyonunun klasik yerel CPU üzerindeki yüksek hesaplama yükü, algoritmanın zaman birimi başına atabileceği adım kapasitesini doğrudan daraltmaktadır.
     2. **Arama Derinliği Asimetrisi:** Zaman bütçesi altında simülasyon gecikmesi arama derinliğini ~500 kat azaltmakta; LNS'in çözüm uzayında yeterince ilerlemesini engellemektedir.
     3. **Alt-Çözücü Çözüm Kalitesi:** `adaptive_lns_matched` her adımda alt-problemi klasik CP-SAT ile kesin yerel optimuma çözerken, `lns_qaoa` $p=1$ katmanlı yaklaşık varyasyonel kuantum durum-vektörü dağılımından stokastik örnekleme yapmaktadır. Tek katmanlı varyasyonel ansatz'ın ifade gücü ve örnekleme gürültüsü de adım başına kaliteye doğrudan etki etmektedir.
   - Dolayısıyla duvar süresi eşitliği sağlansa dahi yerel simülasyon hesaplama yükü ve ansatz yapısı kuantum yönteminin arama uzayını tarama kabiliyetini ortaklaşa sınırlamaktadır.

---

## 7. Regresyon Testleri ve Güvenlik Bütünlüğü

1. **Test Paketi:** `tests/test_p5_s4h_experiment.py` (10 hedef testi):
   - 828 kayıt eksiksizliği, mükerrersizlik, manifest eşleşmesi.
   - 0 timeout, %100 VALID doğrulama, CP-SAT/LNS/QAOA eşit dağılımı.
   - WARN-01 ve WARN-02 düzeltme doğrulaması.
   - S4-d'deki 6 timeout'un kurtarılma denetimi.
   - S4-d'ye kıyasla %27.5 süre tasarrufu denetimi.
   - 18 hücre istatistiği bütünlüğü.
2. **P5 Toplam Test Paketi:** 295/295 PASS (43.51 saniye).
3. **Sistem Sınırları ve İzolasyon:** Alt-süreç `RLIMIT_AS 512 MiB`, tek iş parçacığı (`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`) ve `CheckpointStore` `flock` dosya kilitleri tam olarak korunmuştur.

---

## 8. Kanonik Durum, Sıradaki Adım ve Handoff

1. **Ayrı PR Açılması:** Tüm S4-h artefaktları (`docs/p5/S4H_EXPERIMENT_REPORT.md`, `tests/test_p5_s4h_experiment.py`, `reports/p5_s4g_raw.jsonl`, `reports/p5_s4g_results.csv`, `reports/p5_s4g_results.json`) izole worktree üzerinde ayrı bir dal (`task/p5-s4h-experiment`) ile GitHub'a push edilmeli ve PR açılmalıdır.
2. **Merge Kuralı:** Ajanlar tarafından PR merge edilmez (`gh pr merge` çalıştırılmaz). Karar ve inceleme insan operatöre aittir.
3. **Açık Issue'lar:** [Issue #166](https://github.com/itopall/QIT/issues/166) ve [Issue #66](https://github.com/itopall/QIT/issues/66) açık (`OPEN`) tutulacaktır.
