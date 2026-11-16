# P5/S5-a — QIT Bilimsel Karar Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:**
> Bu belge, QIT P5 (S1–S4-m) kıyaslama, süre yönetimi ve bağımsız denetim çalışma hattının tek kanonik bilimsel karar ve yöntem seçim raporudur. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ, FİZİKSEL QPU KULLANIMI VEYA KUANTUM YÖNTEMLERİ İÇİN ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.**
> Deneylerde incelenen `lns_qaoa` yöntemi fiziksel bir kuantum işlemcisi (QPU) üzerinde değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (`qaoa_statevector_cpu_1024shots`, 1024 shot, tek katman $p=1$ varyasyonel ansatz); ölçülen tüm süreler yerel klasik simülasyon hesaplama maliyetidir.
> **ÇÖZÜCÜ SEÇİMİ VE ÜRETİM DAĞITIMI SINIRI:** OR-Tools CP-SAT için verilen `GO` kararı, kontrollü kıyaslama deneyleriyle desteklenen bir **mimari çözücü motoru seçimidir**; **genel sistem üretim dağıtım onayı (production deployment approval) DEĞİLDİR**. QIT genel sisteminin üretim hazırlığı henüz onaylanmamıştır (PILOT_READINESS = `READY` yalnızca kontrollü yerel pilot kapsamındadır; Issue #66 OPEN).
> H4.2 protokolü, `experiments/m3`, S3-c, S4-a..m dondurulmuş kayıtları ve 828 koşuluk ana deney ham verileri (`reports/p5_s4g_raw.jsonl`, `reports/p5_s4g_results.csv`, `reports/p5_s4g_results.json`, `reports/p5_s4m_final_audit.json`) bit düzeyinde korunmuştur. Yeni bir benchmark veya 828 koşuluk deney çalıştırılmamıştır. [Issue #166](https://github.com/itopall/QIT/issues/166) ve [Issue #66](https://github.com/itopall/QIT/issues/66) açık (`OPEN`) bırakılmıştır.

---

## 1. Yönetici Özeti ve Nihai Karar Matrisi

P5 çalışma akışı (S1–S4-m), QIT platformunun kısıtlı kaynak atama (`constrained_resource_allocation`) ve paralel üretim çizelgeleme problemlerinde üç ana optimizasyon yaklaşımını (Kesin CP-SAT, Klasik Adaptive LNS ve Hibrit CPU Durum-Vektörü QAOA) adil bütçe, katı kaynak izolasyonu (`RLIMIT_AS 512 MiB`), istatistiksel anlamlılık ve süre koruması boyutlarında karşılaştırmalı olarak incelemiştir.

828 koşuluk düzeltilmiş ana deney (S4-h), bağımsız denetimler (S4-i, S4-k, S4-m) ve süre koruması geliştirme aşamalarından (S4-j, S4-l) elde edilen doğrulanmış kanıtlara dayanarak kullanım amacına göre ayrıştırılmış nihai kararlar aşağıdadır:

### Nihai Karar Matrisi (Kullanım Amacına Göre)

| Yöntem | Üretim Çizelgeleme Çekirdeği (Operational Core) | Kontrollü Yerel Pilot (Local Pilot) | Kontrollü Yerel Ar-Ge / Kıyaslama Platformu (R&D) |
|---|---|---|---|
| **OR-Tools CP-SAT** | **GO** (Çözücü Seçimi — Dağıtım Onayı Değildir) | **GO** (Birincil Motor) | **GO** (Zemin Gerçeği / Kesin Referans) |
| **Adaptive LNS (Matched)** | **CONDITIONAL_GO** (Büyük Ölçek / Fallback) | **GO** (Hızlı Sezgisel Alternatif) | **GO** (Sezgisel Referans Modeli) |
| **CPU Statevector QAOA (`lns_qaoa`)** | **NO_GO** (Üretime Uygun Değil) | **NO_GO** (Pilota Dahil Edilmez) | **CONDITIONAL_GO** (Yalnızca Kontrollü Yerel Araştırma) |

### Karar Özeti ve Gerekçeler:
1. **OR-Tools CP-SAT → `GO` (Çözücü Motoru Seçimi & Pilot):** 276 koşunun %55.07'sinde küresel model optimumunu kanıtlamış (`OPTIMAL`), ortalama 3.86 saniyede çözüme ulaşmış, 512 MiB bellek sınırına ve Linux alt-süreç izolasyonuna eksiksiz uymuştur. Matematiksel kesinlik, determinizm ve kanıtlanabilirlik (`PROVEN_OPTIMAL`) sağlayan yegane yöntemdir.
   - **ÖNEMLİ BİLİMSEL VE OPERASYONEL SINIR:** Bu `GO` kararı, kontrollü kıyaslama deneyleriyle desteklenen bir **mimari çözücü seçimi** anlamına gelir (operasyonel çekirdek için belirlenen birincil/varsayılan kesin çözücü tercihi); **genel sistem üretim dağıtım onayı (production deployment approval) DEĞİLDİR**. QIT genel sisteminin üretim hazırlığı henüz onaylanmamıştır (PILOT_READINESS = `READY` yalnızca tek operatörlü kontrollü yerel pilot kapsamındadır; Issue #66 OPEN).
2. **Adaptive LNS (Matched) → `CONDITIONAL_GO` (Üretim) / `GO` (Pilot & Ar-Ge):** CP-SAT'a kıyasla çözüm kalitesinde yalnızca +%1.01 ile +%2.42 aralığında ihmal edilebilir bir farkla yaklaşmış; ortalama 6,744.8 adım ve 88.9 başarılı iyileştirme kaydetmiştir. CP-SAT'ın zaman aşımına uğrayabileceği devasa ölçekli problemlerde veya anlık What-If senaryolarında hızlı yaklaşık çözüm motoru olarak kullanılabilir.
3. **CPU Statevector QAOA (`lns_qaoa`) → `NO_GO` (Üretim & Pilot) / `CONDITIONAL_GO` (Yalnızca Ar-Ge):**
   - **Üretim / Pilot Açısından `NO_GO`:** Çözüm maliyeti CP-SAT'a kıyasla **+%253.93 ile +%284.58**, Adaptive LNS'e kıyasla **+%237.24 ile +%280.76** daha kötüdür ($p_{\text{adj}} < 10^{-6}$). Durum-vektörü simülasyonunun yerel CPU üzerindeki ağır hesaplama maliyeti (adım başına ~250–800 ms), 10 saniyelik bütçede algoritmanın yalnızca ortalama 23.0 adım atabilmesine izin vermekte; bu durum arama derinliğini klasik alternatife göre ~300–500 kat daraltmaktadır. Üretim ortamında kesinlikle kullanılamaz.
   - **Ar-Ge Açısından `CONDITIONAL_GO`:** Yalnızca yerel NISQ varyasyonel dekompozisyon mekanizmalarını araştırmak, simülatör hızlandırma tekniklerini test etmek ve alternatif kuantum ansatz'ları modellemek amacıyla kullanılabilir. Geçerlilik şartları: (1) `RLIMIT_AS 512 MiB` tavanı, (2) `conservative_step_guard` süre koruması, (3) minimum 1.0s duvar bütçesi ve (4) kuantum avantajı iddiası bulunmamasıdır.

---

## 2. İncelenen PR ve Çalışma Hattı Kronolojisi (PR #166–#189)

P5 çalışma akışı, kontrollü ve aşamalı bir mühendislik disipliniyle yürütülmüştür:

```mermaid
flowchart TD
    subgraph S1_S2["P5/S1 & P5/S2 — Altyapı ve Eşleştirilmiş İşçiler"]
        PR167["PR #167 (S1)<br/>Alt-Süreç Benchmark Modülü"]
        PR168["PR #168 (S2-a)<br/>Ortak Şema p5_s2.v1"]
        PR169["PR #169 (S2-b)<br/>Kaynak Atama Benchmark İşçisi"]
        PR170["PR #170 (S2-c)<br/>LNS & Qubit Destek Denetimi"]
        PR171["PR #171 (S2-d)<br/>Quantum & LNS Alt-Süreç İşçileri"]
        PR172["PR #172 (S2-e)<br/>Eşleştirilmiş Deney Tasarımı"]
        PR173["PR #173 (S2-f)<br/>Adaptive LNS Matched İşçisi"]
    end

    subgraph S3["P5/S3 — 720 Koşuluk İlk Ana Deney"]
        PR174["PR #174 (S3-a)<br/>80 Koşuluk Pilot"]
        PR175["PR #175 (S3-b)<br/>Hazırlık Denetimi (Seed 8020)"]
        PR176["PR #176 (S3-c/d)<br/>720 Koşuluk Deney & Denetim"]
    end

    subgraph S4_Exp["P5/S4-a..h — 828 Koşuluk Düzeltilmiş Ana Deney"]
        PR177["PR #177 (S4-a)<br/>Protokol & Fizibilite"]
        PR178["PR #178 (S4-b)<br/>Zayıf Başlangıç (all_drop) Pilot"]
        PR179["PR #179 (S4-c)<br/>828 Koşuluk Manifest Hazırlığı"]
        PR180["PR #180 (S4-d)<br/>İlk 828 Koşu (6 Timeout)"]
        PR181["PR #181 (S4-e)<br/>S4-d Bağımsız Denetimi"]
        PR182["PR #182 (S4-f)<br/>Adil Süre Yönetimi (wall_budget)"]
        PR183["PR #183 (S4-g)<br/>Dondurulmuş Ön Kontrol"]
        PR184["PR #184 (S4-h)<br/>Düzeltilmiş 828 Koşu (0 Timeout)"]
        PR185["PR #185 (S4-i)<br/>S4-h Bağımsız Bilimsel Denetimi"]
    end

    subgraph S4_Guard["P5/S4-j..m — Muhafazakâr Süre Koruması Hattı"]
        PR186["PR #186 (S4-j)<br/>Muhafazakâr Süre Koruması"]
        PR187["PR #187 (S4-k)<br/>Süre Koruması Bağımsız Denetimi"]
        PR188["PR #188 (S4-l)<br/>0.5s İlk Tahmin & Dinamik Trend"]
        PR189["PR #189 (S4-m)<br/>Son Denetim & Qubit Analizi"]
    end

    PR167 --> PR168 --> PR169 --> PR170 --> PR171 --> PR172 --> PR173
    PR173 --> PR174 --> PR175 --> PR176
    PR176 --> PR177 --> PR178 --> PR179 --> PR180 --> PR181 --> PR182 --> PR183 --> PR184 --> PR185
    PR185 --> PR186 --> PR187 --> PR188 --> PR189
```

### Aşama Detayları:
- **P5/S1 (PR #167):** Bağımsız alt-süreç duman kıyaslama mimarisi (`qit_solver/p5_benchmark.py`) kuruldu.
- **P5/S2-a..f (PR #168–#173):** Ortak telemetri şeması (`p5_s2.v1`), kaynak atama işçisi, 512 MiB sanal bellek tavanının alt-süreç düzeyinde fail-closed güvencesi (`RLIMIT_AS`), `quantum_local` ve `lns_qaoa` işçileri geliştirildi; adil kıyaslama için `adaptive_lns_matched` işçisi eklendi.
- **P5/S3-a..d (PR #174–#176):** 80 koşuluk pilot ve 720 koşuluk ana deney yürütüldü; bağımsız denetimle sonuçlar doğrulandı.
- **P5/S4-a..d (PR #177–#180):** Adilliği sağlamak amacıyla çözücüler zayıf ortak başlangıç çözümüyle (`all_drop`) başlatıldı; 828 koşuluk ilk deney yürütüldü.
- **P5/S4-e..g (PR #181–#183):** S4-d'de LNS'in iç döngüde bütçeyi denetlememesi nedeniyle ortaya çıkan 6 adet 30s timeout vakası tespit edildi. Monotonic duvar saati bütçesi (`wall_budget`) ve adım tavanı esnetmesi getirilerek ön kontroller tamamlandı.
- **P5/S4-h..i (PR #184–#185):** Düzeltilmiş 828 koşuluk ana deney yürütüldü. 6 timeout sıfırlandı (%100 başarı), toplam süre %27.5 kısaldı. S4-i denetiminde 3 bilimsel uyarı (WARN-01, WARN-02, WARN-03) tescil edildi ve raporda giderildi.
- **P5/S4-j..m (PR #186–#189):** S4-i'deki WARN-02 (atomik adım aşımı) üzerine muhafazakâr süre koruması (`conservative_step_guard`) geliştirildi. S4-k'da karşı örneklerle sınır durumlar belgelendi. S4-l'de `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = 0.5s` ve dinamik trend tahmini eklendi. S4-m bağımsız son denetimi ile qubit ölçeklemesi ve deterministik test paketi donduruldu.

---

## 3. Üç Yöntemin Karşılaştırmalı Bilimsel Analizi

Ham deney verileri (`reports/p5_s4g_results.json`, `reports/p5_s4m_final_audit.json`) üzerinden CP-SAT, Adaptive LNS (Matched) ve CPU Statevector QAOA (`lns_qaoa`) yöntemlerinin karşılaştırmalı analizi:

| Boyut / Kriter | OR-Tools CP-SAT | Adaptive LNS (Matched) | CPU Statevector QAOA (`lns_qaoa`) |
|---|---|---|---|
| **Temel Algoritmik Yaklaşım** | Tam dal-sınır (Branch-and-Cut) ve kısıt yayılımı | Büyük komşuluk arama sezgiseli (CP-SAT alt-çözücülü) | Büyük komşuluk arama sezgiseli ($p=1$ QAOA durum-vektörü simülatörlü) |
| **Alt-Problem Çözücüsü** | Yok (Doğrudan tüm modeli çözer) | Kesin CP-SAT (alt-boyut $\le 4$ görev) | Yerel CPU Durum-Vektörü (1024 shot, $\le 16$ qubit) |
| **Toplam Koşu & Başarı Oranı** | 276 / 276 (%100.0 VALID) | 276 / 276 (%100.0 VALID) | 276 / 276 (%100.0 VALID) |
| **Zaman Aşımı (Timeout)** | 0 (%0.0) | 0 (%0.0) | 0 (%0.0) |
| **Optimallik Kanıtı Oranı** | **%55.07** (152 / 276 koşuda `OPTIMAL`) | %0.0 (Yalnızca `FEASIBLE` üretir) | %0.0 (Yalnızca `FEASIBLE` üretir) |
| **Ortalama Optimality Gap** | **33.692** | Model bound'u CP-SAT'a aittir | Model bound'u CP-SAT'a aittir |
| **Maliyet Farkı (CP-SAT'a Göre)** | **0.00% (Referans / En İyi)** | **+%1.01 ile +%2.42** (Medyan fark) | **+%253.93 ile +%284.58** (Medyan fark) |
| **Maliyet Farkı (LNS'e Göre)** | -%1.01 ile -%2.42 (Daha İyi) | **0.00% (Referans)** | **+%237.24 ile +%280.76** (Medyan fark) |
| **İstatistiksel Anlamlılık** | Ezici üstünlük ($p_{\text{adj}} < 10^{-5}$) | 5 hücrede WORSE, 1 hücrede INCONCLUSIVE | 12 hücrenin tamamında ezici **WORSE** ($p_{\text{adj}} < 10^{-6}$) |
| **Ortalama Adım Başı Süre** | Tekil çözümleme | **~0.5 milisaniye** | **~250–800 milisaniye** |
| **Ortalama Atılan Adım (10s Bütçe)** | Yok | **6,744.8 adım** | **23.0 adım** |
| **Ortalama Başarılı İyileştirme** | Yok | **88.9 adım** | **9.9 adım** |
| **Ort. Çözücü Süresi (`solve_seconds`)** | 3s: 2.05s / 10s: 5.26s | 3s: 3.00s / 10s: 10.00s | 3s: 3.22s / 10s: 10.21s |
| **Ort. Süreç Duvar Süresi (`proc_wall`)** | 3s: 2.92s / 10s: 6.12s | 3s: 3.85s / 10s: 10.90s | 3s: 4.14s / 10s: 11.13s |
| **Ortalama Startup Overhead** | 0.85–0.87 saniye | 0.85–0.90 saniye | 0.91–0.92 saniye |
| **S4-h Maksimum Bütçe Aşımı** | +0.193 saniye | +0.0053 saniye | **+0.8929 saniye** (Atomik simülasyon aşımı) |
| **S4-j..m Korumalı Bütçe Aşımı** | Yok | +0.0000 saniye | **+0.0000 saniye** (Durağan yerel testlerde) |
| **Ani Yavaşlamada Aşım Riski** | Yok | Düşük | **+0.05s ile +0.24s** (Karşı örnek kanıtlı) |
| **Bellek Tüketimi (RLIMIT_AS 512)** | Tepe RSS: 88.66 MiB | Tepe RSS: 88.66 MiB | Tepe RSS: 88.66 MiB, VmPeak: 334.86 MiB |
| **Güvenlik Marjı (512 MiB'e Göre)** | 177.14 MiB emniyet payı | 177.14 MiB emniyet payı | 177.14 MiB emniyet payı |

---

## 4. Doğrulanan Sayısal Bulgular ve İstatistiksel Analiz

### 4.1. 18 Hücre Eşleştirmesi ve Karşılaştırma Matrisi
120 bağımsız problem birincil analiz birimi olarak tanımlanmış; 720 birincil koşu üzerinden eşleştirilmiş Wilcoxon signed-rank testi uygulanmıştır:
- **Standard Bütçe (10s):** Holm-Bonferroni FWER ($\alpha=0.05$) kontrolü.
- **Tight Bütçe (3s):** Benjamini-Hochberg FDR ($q=0.05$, keşifsel) kontrolü.

| Katman | Bütçe | Karşıtlık (Contrast) | Hüküm | Medyan Fark (%) | IQR (%) | Bootstrap %95 GA | Düzeltilmiş $p$ ($p_{\text{adj}}$) | Düzeltme Yöntemi |
|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low` | 3s (tight) | `lns_qaoa_vs_cp_sat` | **WORSE** | +270.60% | 37.58% | [+253.62%, +275.36%] | 5.56e-08 | Benjamini-Hochberg |
| `ctl_n60_low` | 3s (tight) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +2.37% | 4.20% | [+1.54%, +3.90%] | 2.35e-06 | Benjamini-Hochberg |
| `ctl_n60_low` | 3s (tight) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +256.25% | 41.77% | [+239.25%, +267.67%] | 5.56e-08 | Benjamini-Hochberg |
| `mid_n100_low` | 3s (tight) | `lns_qaoa_vs_cp_sat` | **WORSE** | +284.58% | 38.17% | [+273.33%, +293.57%] | 5.56e-08 | Benjamini-Hochberg |
| `mid_n100_low` | 3s (tight) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +1.03% | 3.96% | [+0.14%, +2.61%] | 3.15e-04 | Benjamini-Hochberg |
| `mid_n100_low` | 3s (tight) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +273.08% | 35.42% | [+262.40%, +290.00%] | 5.56e-08 | Benjamini-Hochberg |
| `hard_n120_low` | 3s (tight) | `lns_qaoa_vs_cp_sat` | **WORSE** | +282.51% | 31.38% | [+274.16%, +296.49%] | 5.56e-08 | Benjamini-Hochberg |
| `hard_n120_low` | 3s (tight) | `adaptive_lns_matched_vs_cp_sat` | **INCONCLUSIVE** | +0.76% | 3.41% | [-0.56%, +1.44%] | 3.43e-01 | Benjamini-Hochberg |
| `hard_n120_low` | 3s (tight) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +280.76% | 38.71% | [+269.60%, +296.59%] | 5.56e-08 | Benjamini-Hochberg |
| `ctl_n60_low` | 10s (standard) | `lns_qaoa_vs_cp_sat` | **WORSE** | +253.93% | 44.10% | [+230.79%, +263.11%] | 3.34e-07 | Holm-Bonferroni |
| `ctl_n60_low` | 10s (standard) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +2.42% | 3.99% | [+1.72%, +3.90%] | 5.48e-06 | Holm-Bonferroni |
| `ctl_n60_low` | 10s (standard) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +237.24% | 46.94% | [+224.62%, +253.32%] | 3.34e-07 | Holm-Bonferroni |
| `mid_n100_low` | 10s (standard) | `lns_qaoa_vs_cp_sat` | **WORSE** | +279.32% | 34.78% | [+266.03%, +285.64%] | 3.34e-07 | Holm-Bonferroni |
| `mid_n100_low` | 10s (standard) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +1.79% | 3.92% | [+0.44%, +3.36%] | 1.72e-05 | Holm-Bonferroni |
| `mid_n100_low` | 10s (standard) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +265.61% | 41.62% | [+254.66%, +281.21%] | 3.34e-07 | Holm-Bonferroni |
| `hard_n120_low` | 10s (standard) | `lns_qaoa_vs_cp_sat` | **WORSE** | +280.30% | 33.50% | [+272.93%, +291.91%] | 3.34e-07 | Holm-Bonferroni |
| `hard_n120_low` | 10s (standard) | `adaptive_lns_matched_vs_cp_sat` | **WORSE** | +1.01% | 3.60% | [-0.41%, +1.72%] | 2.17e-02 | Holm-Bonferroni |
| `hard_n120_low` | 10s (standard) | `lns_qaoa_vs_adaptive_lns_matched` | **WORSE** | +275.25% | 40.97% | [+263.66%, +284.74%] | 3.34e-07 | Holm-Bonferroni |

### 4.2. Süre Yönetimi, Tasarruf ve Bütçe Uyumu (S4-h Bulguları)
- **Net Süre Tasarrufu:** Toplam alt-süreç süresi (`proc_wall`), S4-d'deki 7,857.1 saniyeden S4-h'de **5,698.97 saniyeye** inerek **2,158.17 saniye (%27.47 tasarruf)** sağlamıştır.
- **Oturum Süresi Sapması:** Deney öncesi tahmin **5,670 saniye** (~94.5 dk) iken, gerçekleşen oturum süresi **5,716 saniye** (95.26 dk) olmuştur (sapma yalnızca **+%0.80**).
- **Zaman Aşımının Sıfırlanması:** S4-d'deki 6 timeout vakasının tamamı S4-h'de başarıyla çözülmüş ve çözümler bağımsız doğrulayıcı tarafından %100 VALID olarak onaylanmıştır.

### 4.3. Qubit Ölçeklemesi ve Durum Uzayı Büyümesi (S4-m Bulguları)
Durum-vektörü simülatörünün ($2^n$ genlik vektörü) hesaplama süresi mantıksal qubit sayısına göre üstel büyümektedir:
- **4 Qubit ($2^4 = 16$):** Ortalama 0.0042 saniye
- **6 Qubit ($2^6 = 64$):** Ortalama 0.0058 saniye
- **8 Qubit ($2^8 = 256$):** Ortalama 0.0111 saniye
- **12 Qubit ($2^{12} = 4,096$):** Ortalama 0.0381 saniye
- **16 Qubit ($2^{16} = 65,536$):** Ortalama **0.4615 saniye** (İlk ısınma/warmup adımı: **0.6844 saniye**)

---

## 5. Desteklenmeyen İddialar ve Bilimsel Redaksiyon

QIT bilimsel dürüstlük prensipleri doğrultusunda, literatürde veya erken hipotezlerde yer alıp bu çalışmada desteklenmeyen iddialar açıkça reddedilmiş ve düzeltilmiştir:

1. **"QAOA veya Hibrit Yöntemlerle Kuantum Avantajı / Hızlanması Sağlanmıştır" İddiası:**
   - **DURUM: KESİNLİKLE REDDEDİLMİŞTİR (UNSUPPORTED / REFUTED).**
   - **Gerekçe:** Deneylerde fiziksel kuantum donanımı (QPU) kullanılmamıştır. Kullanılan yerel CPU durum-vektörü simülatörü, klasik CP-SAT'a kıyasla maliyet açısından %250'den fazla daha kötü sonuç üretmiş; işlem süresi açısından ise adım başına ~500 kat daha yavaş kalmıştır. Kuantum üstünlüğü, kuantum avantajı veya kuantum hızlanması iddiası sıfırdır.
2. **"QAOA Çözücüsü Üretim Çizelgeleme Dağıtımına Hazırdır" İddiası:**
   - **DURUM: KESİNLİKLE REDDEDİLMİŞTİR (NOT PRODUCTION-READY).**
   - **Gerekçe:** Çözüm kalitesindeki devasa uçurum (%250+ daha pahalı atamalar) ve adım sürelerinin atomik gecikmesi, yöntemin üretim ortamlarında SLA gereksinimlerini karşılamasını imkansız kılmaktadır.
3. **"Performans Farkının Yegane Nedeni Arama Derinliği Asimetrisidir" İddiası (WARN-03 Redaksiyonu):**
   - **DURUM: BİLİMSEL OLARAK YUMUŞATILMIŞ VE DÜZELTİLMİŞTİR (REVISED).**
   - **Gerekçe:** S4-h raporundaki *"arama derinliği yegane nedendir"* ifadesi S4-i denetiminde aşırı kesin bulunmuştur. Performans farkı üç bileşenin ortak ürünüdür: (1) Durum-vektörü simülasyonunun yerel CPU üzerindeki ağır hesaplama yükü, (2) bu yük nedeniyle kısıtlı bütçede arama derinliğinin daralması (23 adım vs 6,745 adım) ve (3) $p=1$ katmanlı yaklaşık varyasyonel kuantum örnekleme kalitesinin, alt-problemi kesin çözen CP-SAT'a kıyasla stokastik ve zayıf kalması.
4. **"Tahmin Tabanlı Süre Koruması Kesin Hard Real-Time Garanti Sağlar" İddiası (WARN-03 Redaksiyonu):**
   - **DURUM: REDDEDİLMİŞTİR; SOFT REAL-TIME OLARAK DÜZELTİLMİŞTİR.**
   - **Gerekçe:** C++ durum-vektörü simülasyonu adımları atomiktir. Dışarıdan zorla öldürme (`SIGKILL`) incumbent verisini yok edeceğinden uygulanamaz. Tahmin tabanlı koruma bir soft real-time önlemidir; matematiksel kesinlik garantisi veremez.

---

## 6. Kalan Riskler ve Kırılganlıklar

P5 çalışma hattından miras kalan ve sonraki aşamalarda dikkatle izlenmesi gereken artık riskler:

1. **İlk Adım Aşım Riski (Initial Step Overshoot — WARN-01: `PARTIALLY_RESOLVED`):**
   - **Kalan Risk ve Bilimsel Sınır:** `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = 0.5s` sayesinde $W \le 0.5s$ bütçelerinde algoritma 0 adımda güvenli fallback (`initial_incumbent`) ile sonlanmakta ve bütçe aşımı +0.0000s olmaktadır.
   - Ancak 16 qubitlik geniş durum uzayında ilk adım (özellikle matris kurulumu ve Qiskit durum-vektörü ilk yüklemesi/warmup ile) **0.6844 saniyeye** kadar çıkabilmektedir (S4-m bulgusu: $W=0.6s$ koşusunda ilk adım 0.6844s sürmüş ve +0.0844s / ~84.4 ms bütçe aşımı gerçekleşmiştir).
   - Dolayısıyla $W \in (0.50s, 0.70s)$ gibi dar bütçe pencerelerinde guard ilk adıma izin verecek, fakat ilk adım 0.68s sürerek bütçeyi ~84 ms aşabilecektir.
   - **Sonuç:** 16-qubit ilk adım aşımı nedeniyle WARN-01 **tamamen çözülmüş (RESOLVED) sayılamaz**; $W \le 0.5s$ koşullarında giderilmiş olmakla birlikte, 16-qubit durum uzayında dar bütçe pencerelerinde ($0.5s < W < 0.7s$) ilk adım aşım riski (residual risk) devam etmektedir (`PARTIALLY_RESOLVED`).
2. **Ani CPU Yavaşlaması ve Karmaşıklık Sıçraması (Spike & Slowdown — WARN-02):**
   - Çok kiracılı sanal makinelerde (vCPU steal) veya termal frekans kısılmasında (thermal throttling) CPU aniden 5x–10x yavaşlarsa, adım başlamadan önce geçmiş adımlardan hesaplanan tahmin yetersiz kalır. Deterministik karşı örneklerde 10x yavaşlamada **+0.2435 saniye**, karmaşıklık sıçramasında **+0.0531 saniye** bütçe aşımı kanıtlanmıştır.
3. **Subprocess Fork ve Başlatma Ek Yükü (~0.85–0.92s):**
   - Linux alt-süreç çatallanması, Python modül içe aktarımı ve JSON serileştirmesi tüm çözücülerde ~0.85–0.92 saniye sabit bir ek yük oluşturmaktadır. Bu süre çözücü algoritmasının süresi (`solve_seconds`) olmayıp süreç duvar süresine (`proc_wall`) yansımaktadır.
4. **Canlı Süre Bağımlı Test Kırılganlığı (Timing Flakiness — WARN-04):**
   - Canlı duvar saati ile çalışan testler işlemci yük dalgalanmalarına duyarlıdır. Deterministik test paketlerinde sahte saat (mock clock) ve kontrollü gecikme enjeksiyonu kullanılması zorunludur.

---

## 7. Yöntem Seçimi ve Mimari Konumlandırma

P5 bulguları ışığında QIT Solver MVP mimarisindeki yöntem rolleri kesinleştirilmiştir:

```mermaid
flowchart TD
    Req["Gelen Çizelgeleme / Kaynak Atama İsteği"] --> Router{"Problem Boyutu & Kapsam"}
    
    Router -->|"Standart & Karmaşık Üretim Vakaları<br/>(N <= 150 Görev)"| CPSAT["OR-Tools CP-SAT Motoru<br/>[BİRİNCİL ÇÖZÜCÜ SEÇİMİ — DAĞITIM ONAYI DEĞİLDİR]<br/>- Kesin Model Optimumu (%55+ PROVEN)<br/>- Sıkı Kısıt Sağlama<br/>- 512 MiB Güvenli İzolasyon"]
    
    Router -->|"Büyük Ölçekli / Acil What-If<br/>(N > 150 veya Zaman Dar)"| LNS["Adaptive LNS (Matched)<br/>[SEZGİSEL ALTERNATİF / FALLBACK]<br/>- CP-SAT'a %1-2 Yakınlık<br/>- Yüksek Hız (0.5 ms/adım)<br/>- Sıfır Bütçe Aşımı"]
    
    subgraph ArGe["Ayrık Ar-Ge ve Kıyaslama Hattı (Üretim Dışı)"]
        QAOA["CPU Statevector QAOA (lns_qaoa)<br/>[YALNIZCA DENEYSEL AR-GE]<br/>- NISQ Ansatz Araştırmaları<br/>- Kuantum Algoritma Kıyaslama<br/>- 0 QPU, 0 Kuantum Avantajı"]
    end
```

1. **OR-Tools CP-SAT (Operasyonel Çekirdek Çözücü Seçimi):**
   - QIT Solver MVP'nin deneysel verilerle desteklenen varsayılan, kanonik ve birincil kesin çözücü seçimidir.
   - **Önemli Kapsam Sınırı:** Bu seçim deneysel kıyaslamalara dayalı mimari bir çözücü motoru seçimidir; **genel sistem üretim dağıtım onayı (production deployment approval) DEĞİLDİR**. QIT genel sisteminin üretim hazırlığı henüz onaylanmamıştır (PILOT_READINESS = `READY` yalnızca tek operatörlü kontrollü yerel pilot kapsamındadır; Issue #66 OPEN).
   - Tüm üretim çizelgeleme, iş-makine atama, takvimli bakım, hazırlık süreleri ve gecikme cezası optimizasyonlarında birincil olarak çalıştırılır.
2. **Adaptive LNS Matched (Operasyonel Sezgisel Alternatif):**
   - CP-SAT'ın zaman aşımına uğrayabileceği çok büyük ölçekli problemlerde veya anlık operatör What-If simülasyonlarında ikincil/fallback motor olarak konumlandırılmıştır.
   - Çözüm kalitesi CP-SAT'a son derece yakındır (%1–2 fark) ve bütçe riayeti mükemmeldir.
3. **CPU Statevector QAOA (`lns_qaoa`) (Ayrık Ar-Ge Hattı):**
   - Kesinlikle üretim hattına veya pilot dağıtıma dahil edilmez.
   - Yalnızca izole Ar-Ge ortamında kuantum oyun kuramı, varyasyonel devre tasarımı ve hibrit dekompozisyon araştırma çalışmalarında kıyaslama amacıyla tutulur.

---

## 8. Sonraki Araştırma ve Geliştirme Önerileri

P5 aşamasının tamamlanmasıyla birlikte, gelecekteki Ar-Ge ve ürünleştirme adımları için önerilen yol haritası:

### 8.1. Klasik Optimizasyon Hattı İçin:
1. **LNS Paralel Portföy Çözücüsü:** Alt-problemlerin çok çekirdekli sistemlerde paralel CP-SAT alt-süreçleriyle çözülmesi ve komşuluk aramasının hızlandırılması.
2. **Dinamik Komşuluk Adaptasyonu:** Çözüm uzayında takılmaları (local optima) aşmak için komşuluk boyutunun ($k=2,3,4,5$) arama başarısına göre dinamik büyütülmesi.
3. **Büyük Ölçekli Gerçek Fabrika Doğrulaması:** 200–500 iş içeren sentetik ve anonimleştirilmiş gerçekçi endüstriyel senaryolarda CP-SAT ve LNS sınırlarının test edilmesi.

### 8.2. Kuantum ve Hibrit Ar-Ge Hattı İçin:
1. **Çok Katmanlı Ansatz ($p \ge 2$) Simülasyonu:** Tek katmanlı $p=1$ yapısının ifade gücü kısıtlıdır; $p=2, 3$ katmanlarının yerel simülasyondaki adım kalitesine etkisi araştırılmalıdır (ancak simülasyon süresinin katlanacağı unutulmamalıdır).
2. **Warm-Start QAOA:** LNS'in bulduğu klasik geçerli çözümün kuantum başlangıç durumuna (initial state preparation) kodlanması ve varyasyonel aramanın bu noktadan başlatılması.
3. **Tensor Network / MPS Simülatörleri:** 16+ qubit durum uzayında durum-vektörünün bellek patlamasını engellemek için Matrix Product State (MPS) yaklaşımlarının incelenmesi.
4. **Fiziksel QPU Entegrasyonu Şartı:** Yalnızca insan operatör tarafından yetkilendirilmiş bir kapı (M3/G-M3-4B) açıldığında ve kurumsal bütçe sağlandığında IBM Quantum veya benzeri bir QPU ile hataya dayanıklı entegrasyon denenmelidir.

---

## 9. Nihai Bilimsel Karar ve Kullanım Amacı Şartları

Tüm deneysel veriler, istatistiksel testler ve bağımsız denetim raporları doğrultusunda P5/S5-a nihai kararları:

### 1. Üretim Çizelgeleme Çekirdeği (Operational Production Core):
- **OR-Tools CP-SAT:** **`GO`** (Deneysel olarak desteklenen birincil kesin çözücü seçimi; **genel üretim dağıtım onayı değildir**, Issue #66 OPEN).
- **Adaptive LNS (Matched):** **`CONDITIONAL_GO`** (Büyük ölçekli problemler, What-If analizleri veya CP-SAT zaman aşımı fallback'i olarak koşullu onaylı).
- **CPU Statevector QAOA (`lns_qaoa`):** **`NO_GO`** (Kesinlikle üretime dahil edilemez; çözüm kalitesi yetersiz, işlem maliyeti aşırı yüksek).

### 2. Kontrollü Yerel Pilot Dağıtımı (Single-Operator Local Pilot — Issue #66):
- **OR-Tools CP-SAT:** **`GO`** (Pilot motoru olarak doğrulanmıştır).
- **Adaptive LNS (Matched):** **`GO`** (Pilot What-If paneli için doğrulanmıştır).
- **CPU Statevector QAOA:** **`NO_GO`** (Pilot kapsamı dışındadır).

### 3. Kontrollü Yerel Ar-Ge ve Kıyaslama Platformu (Local R&D Benchmarking):
- **OR-Tools CP-SAT:** **`GO`** (Temel kesin referans çözücü).
- **Adaptive LNS (Matched):** **`GO`** (Klasik sezgisel referans modeli).
- **CPU Statevector QAOA:** **`CONDITIONAL_GO`** (Yalnızca aşağıdaki 4 koşulun eksiksiz sağlanması şartıyla kontrollü Ar-Ge için onaylı):
  1. *Kaynak Sınırı:* `RLIMIT_AS 512 MiB` sanal adres tavanı ve tek iş parçacığı kuralına kesinlikle uyulması.
  2. *Süre Koruması:* `conservative_step_guard = True` ve `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = 0.5s` mekanizmalarının devrede olması.
  3. *Bütçe Eşiği:* İlk adım aşım riskini engellemek için arama bütçesinin en az $W \ge 1.0s$ olarak belirlenmesi.
  4. *Bilimsel Dürüstlük:* Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı iddiasında bulunulmaması.

---

## 10. İlgili Kayıtlar ve Değişmezlik Güvencesi

1. **Açık Issue'lar:** [Issue #166](https://github.com/itopall/QIT/issues/166) ve [Issue #66](https://github.com/itopall/QIT/issues/66) açık (`OPEN`) tutulmuştur; kapatma yetkisi yalnızca insan mühendise aittir.
2. **Dokunulmaz Dosyalar:** H4.2 protokolü, `experiments/m3`, S3-c, S4 ham verileri (`reports/p5_s4g_raw.jsonl`, `reports/p5_s4g_results.csv`, `reports/p5_s4g_results.json`) bit düzeyinde korunmuştur.
3. **Yeni Deney Yasağı:** Gereksiz CPU ve bellek tüketimini önlemek adına yeni bir benchmark veya 828 koşuluk deney çalıştırılmamıştır.
4. **İzole Dal ve PR Kuralı:** Bu çalışma izole `/home/vest/QIT-worktrees/task-p5-s5a-decision-report` dizininde hazırlanmış; ayrı bir PR ile insan operatör onayına sunulacaktır. Ajanlar tarafından PR merge (`gh pr merge`) kesinlikle çalıştırılmayacaktır.
