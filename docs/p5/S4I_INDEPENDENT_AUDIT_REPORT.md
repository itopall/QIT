# P5/S4-i — P5/S4-h Düzeltilmiş 828 Koşuluk Ana Deney Bağımsız Bilimsel Denetim Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge deneyinin bağımsız bilimsel denetimidir. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** Deneyde incelenen `lns_qaoa` yöntemi fiziksel bir kuantum donanımı (QPU) değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (1024 shot, `qaoa_statevector_cpu_1024shots`); ölçülen tüm süreler yerel simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a/b/c/d/e/f/g kayıtları ve önceki 828 koşuluk ham veri dosyaları (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4d_results.csv`, `reports/p5_s4d_results.json`) bit düzeyinde korunmuştur. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.

---

## 1. Denetim Özeti ve Nihai Karar

- **Denetlenen PR:** [Pull Request #184](https://github.com/itopall/QIT/pull/184) (`task/p5-s4h-experiment`)
- **Sabitlenen HEAD SHA:** `515edc0e11e9ce91e8d5161d151e44592a8a68eb`
- **İzole Denetim Çalışma Alanı:** `/home/vest/QIT-worktrees/p5-s4i-audit` (`task/p5-s4i-audit`)
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (**OPEN**), [Issue #66](https://github.com/itopall/QIT/issues/66) (**OPEN**)
- **Referans Belgeler:** [PR #180](https://github.com/itopall/QIT/pull/180) (S4-d İlk Deney), [PR #181](https://github.com/itopall/QIT/pull/181) (S4-e Denetim), [PR #182](https://github.com/itopall/QIT/pull/182) (S4-f Süre Yönetimi), [PR #183](https://github.com/itopall/QIT/pull/183) (S4-g Ön Kontrol & Hazırlık), [PR #184](https://github.com/itopall/QIT/pull/184) (S4-h Ana Deney).
- **Nihai Bilimsel Denetim Kararı:** **PASS_WITH_WARNINGS (Teknik ve Bilimsel Bulgularla Doğrulandı — 3 Bilimsel Uyarı / WARN ile; S4-h Raporunda Giderildi/Raporlandı)**

### Kritik Denetim Kapıları Özeti:
| No | Denetim Kapısı | Beklenen Kriter | Gerçekleşen Sonuç | Karar | Düzeltme Durumu |
|---|---|---|---|---|---|
| 1 | **Manifest ve Dondurulmuş SHA-256 Bütünlüğü** | Dondurulmuş SHA-256'lar bit düzeyinde eşleşmeli | 4/4 hash özdeş, PR #184 HEAD SHA sabitlendi | **PASS** | Geçerli |
| 2 | **Ham JSONL, CSV ve JSON Çapraz Bütünlüğü** | 828 koşu, 720 ana, 108 tekrar, 0 mükerrer, 828 VALID, 0 timeout | 828/828 VALID (%100), 0 timeout, 0 mükerrer | **PASS** | Geçerli |
| 3 | **S4-d Eşleşmesi ve 6 Timeout Kurtarılması** | S4-d'deki 6 timeout FEASIBLE/VALID olmalı, eksik veri analizi | 6/6 başarıyla kurtarıldı; eksik veri = 0 | **PASS** | Geçerli |
| 4 | **18 Hücre İstatistiğinin Bağımsız Hesaplanması** | Medyan, IQR, p95, bootstrap %95 GA, Wilcoxon, Holm/BH | Bağımsız hesaplama tam doğrulandı; 17 WORSE, 1 INCONCLUSIVE | **PASS** | Geçerli |
| 5 | **Süre Tasarrufu ve Oturum Duvar Süresi** | 95.26 dk oturum, 5699.0s yeni vs 7857.1s eski, %27.5 net tasarruf | 5698.97s vs 7857.14s (%27.47 tasarruf); 95.26 dk doğrulandı | **PASS** | Geçerli |
| 6 | **Aktif Bütçe, Overhead ve Kaynak İzolasyonu** | 3s/10s aktif süre, tek adım aşımı, startup overhead, RLIMIT 512 | RLIMIT 512 uygulandı; QAOA'da <0.893s atomik adım aşımı | **WARN** | **REPORTED (Bölüm 4.5)** |
| 7 | **Bilimsel İddialar ve Nedensellik Kanıt Düzeyi** | CP-SAT üstünlüğü, kuantum avantajı yokluğu, nedensellik | CP-SAT ve kuantum yokluğu PASS; 'yegane neden' ifadesi aşırı kesin | **WARN** | **RESOLVED (Bölüm 6.3)** |
| 8 | **Raporlama ve Tablo Başlığı Ayrımı** | Holm ve BH düzeltmelerinin açık etiketlenmesi | Tabloda tight satırlarında BH değerleri Holm sütununda gösterilmiş | **WARN** | **RESOLVED (Tablo 5.1)** |

---

## 2. Dondurulmuş Manifest ve SHA-256 Bütünlüğü Doğrulaması

S4-g aşamasında dondurulan manifest, matris, tasarım özetleri ve Track 4 protokolü bağımsız kodla yeniden hash'lenmiş ve tüm SHA-256 değerlerinin eksiksiz korunduğu doğrulanmıştır:

| Belge / Varlık | Beklenen Dondurulmuş SHA-256 | Bağımsız Hesaplanan SHA-256 | Durum |
|---|---|---|---|
| **Manifest** (`reports/p5_s4g_manifest.json`) | `0a797ca986a7844f61aa2776737efdc3753ccb37d81447e2e38e601b821dd1c5` | `0a797ca986a7844f61aa2776737efdc3753ccb37d81447e2e38e601b821dd1c5` | **PASS** |
| **Koşu Matrisi** (`runs[].run_key`) | `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1` | `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1` | **PASS** |
| **Deney Tasarımı** (`reports/p5_s4g_design.json`) | `c0bf1aabf4c976fd045c88cb431426aa9f1ca30195610eaa1f09cc928eb4a712` | `c0bf1aabf4c976fd045c88cb431426aa9f1ca30195610eaa1f09cc928eb4a712` | **PASS** |
| **Track 4 Protokolü** (`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`) | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | **PASS** |

- **Denetlenen PR #184 HEAD SHA:** `515edc0e11e9ce91e8d5161d151e44592a8a68eb` (donduruldu ve sabitlendi).
- **Toplam Manifest Koşusu:** 828 koşu.
- **Sıralama:** Belirlenen `SEEDED_SHUFFLE` deterministik permütasyon sırası ham JSONL kayıtlarıyla bit düzeyinde örtüşmektedir.

---

## 3. Ham Veri Bütünlüğü, Başarı Oranları ve 0 Timeout Doğrulaması

Ham JSONL (`reports/p5_s4g_raw.jsonl`), CSV (`reports/p5_s4g_results.csv`) ve JSON (`reports/p5_s4g_results.json`) dosyaları bağımsız denetim betiği ile satır satır çapraz kontrol edilmiştir:

- **Toplam Ham Kayıt Sayısı:** 828 (720 birincil koşu + 108 süre gürültüsü tekrarı).
- **Benzersiz `run_key` Sayısı:** 828 (0 mükerrer kayıt, 0 eksik kayıt).
- **Çözücü Dağılımı:**
  - `cp_sat`: 276 koşu (240 birincil + 36 tekrar)
  - `adaptive_lns_matched`: 276 koşu (240 birincil + 36 tekrar)
  - `lns_qaoa`: 276 koşu (240 birincil + 36 tekrar)
- **Doğrulama ve Başarı Durumu:**
  - `validation_status == "VALID"`: **828 / 828 (%100.0)** (Wilson %95 GA: [%98.42, %100.0])
  - `validation_status == "INVALID"`: **0**
  - `validation_status == "UNKNOWN"`: **0**
  - `timed_out == True`: **0 (%0.0)**
  - `is_success == True`: **828 / 828 (%100.0)**
  - Durum dağılımı: 152 `OPTIMAL` (%18.36, tamamı CP-SAT), 676 `FEASIBLE` (%81.64).

---

## 4. S4-d ile Eşleşik Karşılaştırma ve 6 Timeout'un Kurtarılması

S4-d ilk deneyinde alt-süreç döngüsünün içten kesilmemesi ve 30s alt-süreç kill sınırına dayanması sebebiyle zaman aşımına uğrayan 6 koşunun S4-h'deki durumu birebir incelenmiştir:

| Koşu Anahtarı | Algoritma & Bütçe & Katman | S4-d Süre & Durum | S4-h `proc_wall` | S4-h `solve_seconds` | S4-h Durum | S4-h Doğrulama | S4-h Amaç Değeri |
|---|---|---|---|---|---|---|---|
| `ctl_n60_low_s20435418__adaptive_lns_matched__tight__r0` | `adaptive_lns_matched` / 3s / `ctl_n60_low` | 9.01s (TIMEOUT) | 3.16s | 3.001s | FEASIBLE | **VALID** | 223.0 |
| `mid_n100_low_s20308714__adaptive_lns_matched__tight__r0` | `adaptive_lns_matched` / 3s / `mid_n100_low` | 9.00s (TIMEOUT) | 3.64s | 3.000s | FEASIBLE | **VALID** | 326.0 |
| `hard_n120_low_s20443337__lns_qaoa__standard__r0` | `lns_qaoa` / 10s / `hard_n120_low` | 30.01s (TIMEOUT) | 11.71s | 10.393s | FEASIBLE | **VALID** | 1441.0 |
| `ctl_n60_low_s20300795__adaptive_lns_matched__standard__r0` | `adaptive_lns_matched` / 10s / `ctl_n60_low` | 30.01s (TIMEOUT) | 10.19s | 10.001s | FEASIBLE | **VALID** | 215.0 |
| `hard_n120_low_s20514608__adaptive_lns_matched__standard__r0` | `adaptive_lns_matched` / 10s / `hard_n120_low` | 30.01s (TIMEOUT) | 11.26s | 10.000s | FEASIBLE | **VALID** | 347.0 |
| `mid_n100_low_s20269119__adaptive_lns_matched__standard__r1` | `adaptive_lns_matched` / 10s / `mid_n100_low` | 30.01s (TIMEOUT) | 10.69s | 10.001s | FEASIBLE | **VALID** | 318.0 |

### Eksik Veri ve ITT Duyarlılık Analizi
- S4-d veri setinde 6 timeout bulunduğu için S4-e denetiminde ITT, Complete-Case ve Worst-Case karşılaştırmaları yapılmıştı.
- S4-h veri setinde ise 828 koşunun 828'i de başarıyla sonuçlandığından (**0 eksik veri, %100 gözlem**), ITT, Complete-Case ve Worst-Case analizleri matematiksel olarak **birebir özdeştir**. Eksik veriden kaynaklanan hiçbir belirsizlik kalmamıştır.

---

## 5. İstatistiksel Bulgular ve 18 Hücre Eşleştirmesi

120 bağımsız problem (3 katman × 40 seed) birincil analiz birimi olarak eşleştirilmiştir. 720 birincil koşu üzerinden eşleştirilmiş Wilcoxon signed-rank testi, Holm-Bonferroni FWER ($\alpha=0.05$) ve Benjamini-Hochberg FDR ($q=0.05$) uygulanmıştır.

### Bağımsız Yeniden Hesaplanan 18 Hücre Karşılaştırma Matrisi:
| Katman | Bütçe | Karşıtlık | Medyan Fark (%) | IQR (%) | p95 (%) | Bootstrap %95 GA | Ham $p$ | Holm $p$ | BH $p$ | Hüküm |
|---|---|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low` | tight (3s) | `lns_qaoa_vs_cp_sat` | +270.60% | 37.58% | +329.52% | [+253.62%, +275.36%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `ctl_n60_low` | tight (3s) | `adaptive_lns_matched_vs_cp_sat` | +2.37% | 4.20% | +9.79% | [+1.54%, +3.90%] | 1.83e-06 | 5.48e-06 | 2.35e-06 | **WORSE** |
| `ctl_n60_low` | tight (3s) | `lns_qaoa_vs_adaptive_lns_matched` | +256.25% | 41.77% | +317.88% | [+239.25%, +267.67%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `mid_n100_low` | tight (3s) | `lns_qaoa_vs_cp_sat` | +284.58% | 38.17% | +320.95% | [+273.33%, +293.57%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `mid_n100_low` | tight (3s) | `adaptive_lns_matched_vs_cp_sat` | +1.03% | 3.96% | +6.36% | [+0.14%, +2.61%] | 2.80e-04 | 5.60e-04 | 3.15e-04 | **WORSE** |
| `mid_n100_low` | tight (3s) | `lns_qaoa_vs_adaptive_lns_matched` | +273.08% | 35.42% | +314.36% | [+262.40%, +290.00%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `hard_n120_low` | tight (3s) | `lns_qaoa_vs_cp_sat` | +282.51% | 31.38% | +323.30% | [+274.16%, +296.49%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `hard_n120_low` | tight (3s) | `adaptive_lns_matched_vs_cp_sat` | +0.76% | 3.41% | +8.90% | [-0.56%, +1.44%] | 3.43e-01 | 3.43e-01 | 3.43e-01 | **INCONCLUSIVE** |
| `hard_n120_low` | tight (3s) | `lns_qaoa_vs_adaptive_lns_matched` | +280.76% | 38.71% | +320.23% | [+269.60%, +296.59%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `ctl_n60_low` | standard (10s) | `lns_qaoa_vs_cp_sat` | +253.93% | 44.10% | +284.80% | [+230.79%, +263.11%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `ctl_n60_low` | standard (10s) | `adaptive_lns_matched_vs_cp_sat` | +2.42% | 3.99% | +9.79% | [+1.72%, +3.90%] | 1.83e-06 | 5.48e-06 | 2.35e-06 | **WORSE** |
| `ctl_n60_low` | standard (10s) | `lns_qaoa_vs_adaptive_lns_matched` | +237.24% | 46.94% | +280.27% | [+224.62%, +253.32%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `mid_n100_low` | standard (10s) | `lns_qaoa_vs_cp_sat` | +279.32% | 34.78% | +305.60% | [+266.03%, +285.64%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `mid_n100_low` | standard (10s) | `adaptive_lns_matched_vs_cp_sat` | +1.79% | 3.92% | +6.36% | [+0.44%, +3.36%] | 8.62e-06 | 1.72e-05 | 9.70e-06 | **WORSE** |
| `mid_n100_low` | standard (10s) | `lns_qaoa_vs_adaptive_lns_matched` | +265.61% | 41.62% | +300.41% | [+254.66%, +281.21%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `hard_n120_low` | standard (10s) | `lns_qaoa_vs_cp_sat` | +280.30% | 33.50% | +308.63% | [+272.93%, +291.91%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |
| `hard_n120_low` | standard (10s) | `adaptive_lns_matched_vs_cp_sat` | +1.01% | 3.60% | +8.93% | [-0.41%, +1.72%] | 2.17e-02 | 2.17e-02 | 2.17e-02 | **WORSE** |
| `hard_n120_low` | standard (10s) | `lns_qaoa_vs_adaptive_lns_matched` | +275.25% | 40.97% | +307.10% | [+263.66%, +284.74%] | 3.71e-08 | 3.34e-07 | 5.56e-08 | **WORSE** |

> [!WARNING]
> **WARN-01 (Tablo Başlığı Ayrımı):**
> S4H_EXPERIMENT_REPORT.md Tablo 5.1'deki sütun başlığı genel olarak "Holm p-değeri" şeklinde etiketlenmiş olmakla birlikte, tight bütçe (3s) satırlarına kodun protokol gereği hesapladığı Benjamini-Hochberg FDR $q$-değerleri konulmuştur. Hem Holm hem BH düzeltmeleri altında istatistiksel anlamlılık eşikleri ve nihai hükümler (17 WORSE, 1 INCONCLUSIVE) %100 özdeş kalmaktadır; ancak rapor tablosunda bütçe ailesi ayrımının açıkça belirtilmesi önerilir.

---

## 6. Süre Tasarrufu, Alt-Süreç Duvar Süresi ve Oturum Süresi Ayrımı

Denetim, toplam oturum duvar süresi ile bağımsız alt-süreç sürelerinin (`proc_wall`) kesin olarak ayrıştırıldığını doğrulamıştır:

- **Alt-Süreç Duvar Süresi Toplamı (`proc_wall`):**
  - S4-d İlk Deney Toplamı: **7,857.1 saniye** (2.18 saat)
  - S4-h Düzeltilmiş Deney Toplamı: **5,699.0 saniye** (exact: 5698.97 s / 1.58 saat)
  - **Net Süre Tasarrufu:** $7857.14 - 5698.97 = \mathbf{2,158.17\text{ saniye}}$ ($\mathbf{\%27.47 \approx \%27.5}$).
- **Gerçek Oturum Duvar Süresi (Orchestrator Session Wall):**
  - Gerçekleşen Oturum Süresi: **5,716.0 saniye** (**95.26 dakika** / 1.59 saat).
  - S4-g Ön Kontrol Tahmini: **5,670 saniye** (94.5 dakika / 1.58 saat).
  - Tahmin Sapması: $\frac{5716 - 5670}{5670} \times 100 = \mathbf{+\%0.80}$.
- **Orchestrator Ek Yükü:** Toplam oturum süresi (5,716s) ile alt-süreçlerin saf toplam süresi (5,699s) arasındaki 17 saniyelik fark, 828 koşu boyunca ana Python sürecinin döngü yönetimi, disk checkpoint yazımı ve süreç başlatma maliyetidir (koşu başına ~0.02s).

---

## 7. Aktif Bütçe Riayeti, Tek Adım Aşımı ve Bellek İzolasyonu

Alt-süreç bazında çözücü süresi (`solve_seconds`), süreç süresi (`proc_wall`) ve startup overhead incelenmiştir:

| Algoritma & Bütçe | Koşu Sayısı | Ort. `solve_seconds` | Max `solve_seconds` | Ort. `proc_wall` | Max `proc_wall` | Ort. Startup Overhead | Bütçe Aşımı Sayısı | Max Aşım |
|---|---|---|---|---|---|---|---|---|
| `cp_sat` (3.0s) | 120 | 2.048 s | 3.193 s | 2.918 s | 8.474 s | 0.870 s | 67 / 120 | +0.1927 s |
| `cp_sat` (10.0s) | 156 | 5.261 s | 10.114 s | 6.115 s | 12.891 s | 0.853 s | 57 / 156 | +0.1140 s |
| `adaptive_lns_matched` (3.0s) | 120 | 3.001 s | 3.002 s | 3.848 s | 5.489 s | 0.847 s | 120 / 120 | +0.0024 s |
| `adaptive_lns_matched` (10.0s) | 156 | 10.001 s | 10.005 s | 10.900 s | 12.788 s | 0.900 s | 156 / 156 | +0.0053 s |
| `lns_qaoa` (3.0s) | 120 | 3.221 s | 3.829 s | 4.142 s | 6.206 s | 0.921 s | 120 / 120 | +0.8293 s |
| `lns_qaoa` (10.0s) | 156 | 10.212 s | 10.893 s | 11.127 s | 13.538 s | 0.914 s | 156 / 156 | +0.8929 s |

### Bulgular ve Uyarılar:
1. **Startup Overhead:** Tüm çözücülerde `proc_wall` ortalama olarak `solve_seconds`'tan ~0.85–0.92 saniye fazladır. Bu süre Linux alt-süreç fork işlemi, Python kütüphane içe aktarma, seed üzerinden problem üretimi ve çözüm serileştirmesinden kaynaklanmaktadır.
2. **LNS Matched Başarısı:** S4-f düzeltmesi sayesinde `adaptive_lns_matched` bütçeyi kesinlikle aşmamış; döngü 3s bütçede azami +2.4 ms, 10s bütçede azami +5.3 ms farkla tam zamanında durmuştur.

> [!WARNING]
> **WARN-02 (QAOA Tek Adım Atomik Simülasyon Aşımı):**
> `lns_qaoa` alt-sürecinde durum-vektörü simülasyonu adımlarının atomik hesaplama maliyeti (~250–800 ms) nedeniyle, döngü sonlandırma kontrolü (`elapsed >= wall_budget`) gerçekleştiğinde son adım bütçeyi tight bütçede azami **+0.829 saniye**, standard bütçede azami **+0.893 saniye** aşmıştır. Bu aşım gizlenmemiş, telemetride açıkça belgelenmiştir; ancak adım öncesi süre tahminiyle döngünün daha erken kırılması önerilir.

### Kaynak İzolasyonu:
- **`RLIMIT_AS 512 MiB`:** 828 koşunun 828'inde (%100) alt-süreç başlatılır başlatılmaz sanal adres tavanı uygulanmıştır.
- **Bellek Tepe Değerleri:** Tepe RSS (`max_rss_mb`) 88.66 MiB, tepe sanal bellek (`VmPeak`) 334.86 MiB seviyesinde kalmış; 512 MiB tavanına karşı **177.14 MiB net güvenlik payı** korunmuştur.
- **İş Parçacığı İzolasyonu:** `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1` ile tek worker / tek thread kuralı eksiksiz yürütülmüştür.

---

## 8. Bilimsel İddiaların ve Nedensellik Düzeyinin Değerlendirilmesi

Raporda öne sürülen iddialar kanıt düzeylerine göre denetlenmiştir:

1. **CP-SAT Üstünlüğü:** **DOĞRULANDI (PASS)**. CP-SAT 276 koşunun %55.07'sinde kesin optimum kanıtı vermiş; maliyet karşılaştırmalarında LNS ve QAOA'ya karşı istatistiksel olarak ezici üstünlük göstermiştir ($p_{\text{adj}} < 10^{-5}$).
2. **Kuantum Avantajı Yokluğu:** **DOĞRULANDI (PASS)**. Fiziksel kuantum donanımı kullanılmadığı, yerel CPU durum-vektörü simülatörünün klasik çözücülere kıyasla %250+ daha kötü sonuç ürettiği açık feragatnamelerle belgelenmiştir.
3. **Algoritmik Asimetri ve 'Yegane Neden' İfadesi:** **UYARI (WARN)**.

> [!WARNING]
> **WARN-03 (Nedensel Aşırı Kesinlik Uyarısı):**
> S4H_EXPERIMENT_REPORT.md Bölüm 6.3'te yer alan *"Bu 500 kattan fazla arama derinliği farkı, performans farkının asıl ve yegane bilimsel nedenidir"* ifadesi nedensel kanıt düzeyi açısından aşırı kesindir.
> - `adaptive_lns_matched` alt-problemleri tam çözücü (CP-SAT) ile optimize ederken, `lns_qaoa` $p=1$ katmanlı yaklaşık varyasyonel kuantum örneklemesi yapmaktadır.
> - Arama derinliği (adım sayısı) temel bir faktör olmakla birlikte, adım başına alt-çözücü çözüm kalitesi deneysel olarak izole edilmeden arama derinliğinin "yegane neden" olduğu öne sürülemez. İfadenin bilimsel olarak yumuşatılması gerekir.

---

## 9. Düzeltme ve İyileştirme Önerileri (Recommendations)

- **REC-01 (Tablo Başlığı Ayrımı):** `S4H_EXPERIMENT_REPORT.md` Tablo 5.1'deki sütun başlığı "Holm / BH Düzeltilmiş p-değeri" olarak güncellenmeli veya bütçe bazındaki ayrım (10s için Holm FWER, 3s için BH FDR) açık bir dipnotla belirtilmelidir.
- **REC-02 (Algoritmik Asimetri İfadesinin Yumuşatılması):** Bölüm 6.3'teki "yegane bilimsel nedenidir" ifadesi yerine, "arama derinliği farkının yanı sıra alt-çözücülerin yapısından kaynaklanan kalite bileşenlerinin de katkıda bulunduğu birincil belirleyici etkendir" ifadesi kullanılmalıdır.
- **REC-03 (QAOA Tek Adım Süre Tahmini ile Önleyici Durdurma):** `lns_qaoa` döngüsünde adım başlatılmadan önce kalan bütçe ($W - t_{\text{elapsed}}$) önceki adımların p95 süresinden küçükse yeni adım başlatılmayarak tek adım bütçe aşımı (<0.89s) sıfırlanabilir.

---

## 10. Uyarıların Giderilme ve Raporlanma Durumu (Resolution Status)

Denetim sonrasında `docs/p5/S4H_EXPERIMENT_REPORT.md` belgesinde gerçekleştirilen güncellemeler bağımsız denetçi tarafından incelenmiş ve doğrulanmıştır:

| No | Tarihsel Uyarı Konusu | S4-h Raporundaki Düzenleme | Güncel Durum |
|---|---|---|---|
| **WARN-01** | Tablo başlığında Holm ve BH düzeltmelerinin ayrıştırılmaması | Tablo 5.1'de `Holm FWER p` ve `BH FDR q` sütunları bağımsız olarak eklenmiş; standard bütçe (10s) için Holm FWER, tight bütçe (3s) için BH FDR bağlayıcılığı dipnotla açıklanmıştır. Sayısal sonuçlar değiştirilmemiştir. | **RESOLVED (Giderildi)** |
| **WARN-02** | QAOA tek adım simülasyon aşımının (+0.893s) ve overhead'in metin içinde açık olmaması | Rapor Bölüm 4.5 eklenmiş; CP-SAT, Matched LNS ve QAOA için ortalama/maksimum `solve_seconds`, azami bütçe aşımı (+0.8929s QAOA için) ve ortalama startup overhead (~0.85-0.92s) tam tablo halinde şeffafça belgelenmiştir. Yeni algoritmik kod müdahalesi yapılmamıştır. | **REPORTED (Şeffafça Raporlandı)** |
| **WARN-03** | Performans farkında arama derinliğinin 'yegane neden' olarak sunulması | Bölüm 6.3 yeniden düzenlenmiş; 'yegane neden' ifadesi kaldırılarak (1) durum-vektörü simülasyon hesaplama maliyeti, (2) arama derinliği asimetrisi (23 vs 6745 adım) ve (3) kesin CP-SAT alt-çözücüye karşılık $p=1$ yaklaşık varyasyonel kuantum örnekleme kalitesi olmak üzere 3 bileşenli bilimsel açıklama getirilmiştir. | **RESOLVED (Giderildi)** |

---

## 11. Bağımsız Bilimsel Denetim Sonuç Tablosu

| No | Denetim Kriteri | Kapsam ve Eşik | Sonuç | Tarihsel Karar | Güncel Durum |
|---|---|---|---|---|---|
| 1 | Manifest & HEAD SHA | Dondurulmuş 4 SHA-256 ve PR #184 HEAD (`515edc0`) | Bit düzeyinde eşleşti | **PASS** | Geçerli |
| 2 | Ham Veri Bütünlüğü | 828 kayıt, 720 ana, 108 tekrar, 0 mükerrer, %100 VALID | 828/828 VALID, 0 timeout | **PASS** | Geçerli |
| 3 | S4-d Eşleşmesi & Timeout Kurtarma | 6 timeout'un FEASIBLE/VALID olması, 0 eksik veri | 6/6 kurtarıldı, ITT sarsılmaz | **PASS** | Geçerli |
| 4 | 18 Hücre İstatistiği | Medyan, IQR, p95, bootstrap GA, Wilcoxon, Holm/BH | Bağımsız hesaplama tam doğrulandı | **PASS** | Geçerli |
| 5 | Süre Tasarrufu & Oturum Duvarı | %27.5 tasarruf (5699s vs 7857s), 95.26 dk oturum | %27.47 tasarruf ve 95.26 dk doğrulandı | **PASS** | Geçerli |
| 6 | Aktif Bütçe & Kaynak İzolasyonu | 3s/10s bütçe, startup overhead, 512 MiB RLIMIT_AS | RLIMIT uygulandı; QAOA'da <0.893s aşım | **WARN** | **REPORTED (Bölüm 4.5)** |
| 7 | Bilimsel İddialar & Nedensellik | CP-SAT üstünlüğü, kuantum yokluğu, nedensellik | İddialar geçerli; 'yegane neden' aşırı kesin | **WARN** | **RESOLVED (Bölüm 6.3)** |
| 8 | Rapor Tablo Başlığı | Holm ve BH ailelerinin ayrımı | Tabloda tight satırlarında BH değerleri gösterilmiş | **WARN** | **RESOLVED (Tablo 5.1)** |

- **Tarihsel Denetim Kararı:** **PASS_WITH_WARNINGS (3 Bilimsel Uyarı)**
- **Son Düzeltmeler Sonrası Durum:** **PASS (3 Bilimsel Uyarı S4-h Raporunda Eksiksiz Giderildi ve Belgelendi; 0 BLOCKED)**
