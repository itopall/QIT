# QIT — Task 30E: Scientific Synthesis and Evidence Closure Report (R1)

**Belge Türü:** Bilimsel Sentez ve Kanıt Kapanış Raporu (Scientific Synthesis & Evidence Closure)
**Revizyon:** R1 (Scientific Claims Correction & Nuance Alignment)
**Kanıt Sınıfları:** `CLASSICAL_EXACT` / `CLASSICAL_EMPIRICAL` / `IDEAL_STATEVECTOR`
**Referans Kapsam:** Task 29F – Task 30D Araştırma Zinciri
**Tarih:** 2026-10-15
**Yazar/Sistem:** QIT Bilimsel Araştırma Platformu
**Kanonik Durum:** QIT Platform Bootstrap (M1/M2 CLOSED; Task 29A–29H CLOSED; Task 30A–30E CLOSED)
**Nihai Karar (Final Verdict):** **PASS**

---

## 1. Yönetici Özeti ve Kanonik Bütünlük

Bu rapor; Task 29F parametre optimizasyonu, Task 29H iki örnekli sentetik transfer deneyi, Task 30A/B deterministik benchmark protokolü ve eksik kota (shortfall) süreci, Task 30C kontrollü klasik kıyaslaması ve Task 30D ideal QAOA transfer deneyinin tüm bilimsel bulgularını, negatif sonuçlarını, istatistiksel analizlerini ve metodolojik sınırlarını tek bir kanonik belgede birleştirmektedir. R1 revizyonu, kanıt gücünü aşan ifadeleri düzeltmekte, negatif transfer dinamiklerini test edilmemiş hipotez olarak netleştirmekte ve istatistiksel sınırları eksiksiz kaydetmektedir.

### 1.1. Git ve Hash Doğrulama Matrisi

| Kanonik Kaynak Belgesi | Dosya Konumu | SHA-256 Özeti | Statü / Durum |
| :--- | :--- | :--- | :--- |
| **Referans Protokol** | [`experiments/task30a/protocol.md`](file:///home/vest/QIT/experiments/task30a/protocol.md) | `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4` | `v1.0.0-canonical` Donduruldu |
| **Shortfall Karar Eki** | [`experiments/task30a/shortfall_addendum_v1.md`](file:///home/vest/QIT/experiments/task30a/shortfall_addendum_v1.md) | `18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f` | `SHORTFALL_CONFIRMED` |
| **Randomized Search Eki** | [`experiments/task30a/randomized_search_addendum_v1.md`](file:///home/vest/QIT/experiments/task30a/randomized_search_addendum_v1.md) | `2798981c54afcfd651b865f4dc4a0c25196e1ef418fa60fd1a7055b27225239d` | Bütçe sözleşmesi revize edildi |
| **Task 29F Sonuç Kütüğü** | [`experiments/task29f/result.json`](file:///home/vest/QIT/experiments/task29f/result.json) | `61365cee7fe21c1597246706da2c08cfe743ec4f80d257873c50870a700958bb` | 256 tekil grid noktası ($p=1$) |
| **Task 29H Sonuç Kütüğü** | [`experiments/task29h/result.json`](file:///home/vest/QIT/experiments/task29h/result.json) | `e6ee2f45a07de6bd9cffd8f63e0ec7f1c615cd6d836a5d4ed9c5528bbd7b906b` | 2 held-out fixture ($2/2$ bütçe) |
| **Task 30B Kapanış Raporu**| [`experiments/task30b/closure.md`](file:///home/vest/QIT/experiments/task30b/closure.md) | `c92013d831b9896c596e667d464684e07702dadbd5f35a62bde7eaf0fc6a3e4b` | 10 fixture, 385 audit kaydı |
| **Task 30C Klasik Sonuç** | [`experiments/task30c/classical_results.json`](file:///home/vest/QIT/experiments/task30c/classical_results.json) | `ec48bafac1f5be84372cbe49cb3f95c3efd902c03247bbef819effe81c9c5672` | 10 fixture × 4 algoritma |
| **Task 30D Transfer Sonuç**| [`experiments/task30d/transfer_results.json`](file:///home/vest/QIT/experiments/task30d/transfer_results.json) | `c0473ee59f9e9a823e4092ad989923d419e5112cd0781758cebe959f32c2519c` | 10 fixture ($10/10$ bütçe) |
| **Kanonik Proje Durumu** | [`sources/PROJECT_STATE.md`](file:///home/vest/QIT/sources/PROJECT_STATE.md) | Doğrulandı | Canonical state |

*Çalışma başlangıç HEAD: `b29fe00dcb35ed30e88fabe114cc76831da70079`. Depoda Task 30D-R2 adında ek bir bağımsız denetim commiti veya izole kanıt dosyası bulunmamaktadır; Task 30D doğrudan dondurulmuş kanıtla kapatılmıştır.*

---

## 2. Araştırma Sorusu

Task 29F – 30D araştırma zincirinin temel sorusu şudur:
> *"Küçük ölçekli tek bir sentetik paralel makine çizelgeleme problemi örneği üzerinde optimize edilen QAOA açıları ($p=1$), aynı problem modelleme ailesine ait fakat farklı boyut, kısıt yapısı ve fizibilite yoğunluğuna sahip daha önce görülmemiş (held-out) örneklere hedef örnek başına yeni bir açı optimizasyonu yapılmaksızın aktarıldığında (zero additional optimization per held-out fixture), geçerli çözüm altuzayında uniform one-hot örneklemeye kıyasla tutarlı bir olasılık yoğunlaşması (probability enrichment) sağlar mı; ve bu yoğunlaşmanın güçlü klasik çözücüler karşısında pratik bir değeri gösterilebilir mi?"*

---

## 3. Yöntem

1. **Problem Modellemesi ve Kodlama:**
   - Problem ailesi: Takvim kısıtlı (bakım pencereli), işlem süresi, release time ve makespan eşiği ($T$) içeren özdeş/paralel makine çizelgeleme problemi.
   - Değişken kodlaması: Aday tabanlı one-hot kodlama. Her iş $j$ için geçerli $[s, s+p_{jm})$ aralıkları $c \in \text{candidates}(j)$ olarak listelenir ($n = \sum_j |\text{candidates}(j)|$ mantıksal qubit).
   - Altuzay koruması: Her işin aday grubu için bağımsız bir XY halka (ring) mikseri tanımlanır:
     $$H_M = \sum_{j \in J} \sum_{(u, v) \in \text{Ring}(j)} \frac{1}{2}(X_u X_v + Y_u Y_v)$$
     Bu mikser, başlangıç durumu olarak hazırlanan uniform $W$-durumu süperpozisyonunun ($\bigotimes_j |W_{|V_j|}\rangle$) one-hot Hamming ağırlığını korur; one-hot dışı durumlara kaçak sıfırdır ($< 10^{-30}$).
   - Maliyet Hamiltonyeni ($H_C$): Çakışma kısıtları kanonik ceza katsayıları ile QUBO formunda yazılır ve analitik olarak Ising spin matrisine ($Z$-tabanlı) dönüştürülür.
2. **Sabit Parametre Transfer Mimarisi:**
   - Derinlik: $p=1$.
   - Açılar: Task 29F'de `base` fixture'ı ($T=10$, 11 qubit) üzerinde $16 \times 16$ grid ($k, l \in [0, 15]$, adımlar $\pi/8$) taranarak seçilen global maksimum nokta dondurulmuştur:
     $$\gamma = \frac{5\pi}{8} \approx 1.963495\text{ rad}, \quad \beta = \frac{15\pi}{8} \approx 5.890486\text{ rad}$$
   - Transfer ilkesi: Bu açılar hedef held-out fixture'larda yeni bir parametre taraması veya yerel optimizasyon yapılmadan doğrudan devreye uygulanmıştır. Ancak Task 29F'deki başlangıç optimizasyon maliyeti (256 değerlendirme) sistemik olarak mevcuttur; "sıfır optimizasyon maliyeti" ifadesi yalnızca hedef fixture başına yeni optimizasyon yapılmadığı anlamındadır.
3. **Fail-Closed Bütçe Kütüğü:**
   - Deney başına bütçe aşımı veya gizli parametre taramasını önlemek amacıyla kalıcı SQLite bütçe mekanizması (`budget.sqlite3`) kullanılmış; her değerlendirme öncesinde rezervasyon atomik olarak commit edilmiştir.

---

## 4. Deney Tasarımı

Araştırma tasarımı aşamalı ve kontrollü bir hiyerarşiye dayanır:

```mermaid
flowchart TD
    T29F["Task 29F: In-Sample Grid Optimization (base, T=10, 11q)"] -->|Dondurulan Açılar: γ=5π/8, β=15π/8| T29H["Task 29H: Held-Out Transfer Pilot (2 fixture, 15q)"]
    T29H -->|Pilot Doğrulama: 2/2 Pozitif| T30A["Task 30A: Canonical 12-Fixture Protocol Freeze"]
    T30A --> T30B["Task 30B: Deterministic Fixture Generation (Shortfall: 10/12)"]
    T30B --> T30C["Task 30C: Controlled Classical Benchmark (CP-SAT, DFS, Greedy, RS)"]
    T30B --> T30D["Task 30D: Ideal QAOA Transfer (10 fixture, p=1)"]
    T30C --> T30E["Task 30E: Scientific Synthesis & Evidence Closure"]
    T30D --> T30E
```

- **Task 29F:** 1 fixture (`base`), 256 benzersiz grid değerlendirmesi, örnek-içi en iyi nokta seçimi.
- **Task 29H:** 2 held-out fixture (`heldout_alpha`: $N_{\text{feas}}=1$; `heldout_beta`: $N_{\text{feas}}=10$), 15 qubit, bütçe 2/2.
- **Task 30A/B:** 3 katmanlı (Tier 1: ultra-seyrek $N_{\text{feas}}=1$; Tier 2: seyrek $2 \le N_{\text{feas}} \le 5$; Tier 3: ılımlı $6 \le N_{\text{feas}} \le 20$), 12 slot hedefi. Slot 2 ve Slot 3'te 100 denemede $N_{\text{feas}}=1$ bulunamadığı için eksik kota (`SHORTFALL_REPORTED`) dondurulmuş ve 10 fixture ile sınırlı keşifsel benchmark çerçevesine geçilmiştir.
- **Task 30C:** 10 dondurulmuş fixture üzerinde 4 klasik algoritma: CP-SAT (`ortools 9.15.6755`), DFS Backtracking, Greedy Heuristic ve Randomized Search ($K=4096, R=10$, toplam 409.600 çekiliş).
- **Task 30D:** 10 dondurulmuş fixture üzerinde ideal QAOA statevector simülasyonu ($10/10$ bütçe).

---

## 5. Sonuçlar

### 5.1. QAOA ve Uniform One-Hot Karşılaştırması

Tüm transfer deneylerinde ($2$ adet Task 29H + $10$ adet Task 30D = $12$ bağımsız held-out fixture) elde edilen sonuçlar:

| Görev / Fixture ID | Katman / Tür | $T$ | Qubit ($n$) | $N_{\text{onehot}}$ | $N_{\text{feas}}$ | $P_{\text{uniform}}$ | $P_F(\text{QAOA})$ | Fark ($\Delta P_F$) | Zenginleşme ($P_F / P_{\text{unif}}$) | Transfer Kararı |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **T29H** `heldout_alpha` | Held-out | 6 | 15 | 126 | 1 | 0.007937 | 0.070135 | +0.062198 | **8.837×** | TRANSFER_OBSERVED |
| **T29H** `heldout_beta` | Held-out | 5 | 15 | 144 | 10 | 0.069444 | 0.256443 | +0.186999 | **3.693×** | TRANSFER_OBSERVED |
| **T30D** `fixture_01` | Tier 1 | 6 | 15 | 112 | 1 | 0.008929 | 0.009747 | +0.000818 | **1.092×** | TRANSFER_OBSERVED |
| **T30D** `fixture_04` | Tier 1 | 5 | 13 | 75 | 1 | 0.013333 | 0.009862 | **-0.003471** | **0.740×** | **NEGATIVE_TRANSFER** |
| **T30D** `fixture_05` | Tier 2 | 6 | 15 | 125 | 4 | 0.032000 | 0.067789 | +0.035789 | **2.118×** | TRANSFER_OBSERVED |
| **T30D** `fixture_06` | Tier 2 | 5 | 11 | 40 | 4 | 0.100000 | 0.299635 | +0.199635 | **2.996×** | TRANSFER_OBSERVED |
| **T30D** `fixture_07` | Tier 2 | 6 | 11 | 36 | 3 | 0.083333 | 0.164235 | +0.080901 | **1.971×** | TRANSFER_OBSERVED |
| **T30D** `fixture_08` | Tier 2 | 5 | 14 | 90 | 2 | 0.022222 | 0.029994 | +0.007771 | **1.350×** | TRANSFER_OBSERVED |
| **T30D** `fixture_09` | Tier 3 | 5 | 18 | 192 | 14 | 0.072917 | 0.176446 | +0.103529 | **2.420×** | TRANSFER_OBSERVED |
| **T30D** `fixture_10` | Tier 3 | 7 | 10 | 30 | 9 | 0.300000 | 0.663625 | +0.363625 | **2.212×** | TRANSFER_OBSERVED |
| **T30D** `fixture_11` | Tier 3 | 5 | 13 | 80 | 6 | 0.075000 | 0.160158 | +0.085158 | **2.135×** | TRANSFER_OBSERVED |
| **T30D** `fixture_12` | Tier 3 | 8 | 16 | 140 | 11 | 0.078571 | 0.176804 | +0.098232 | **2.250×** | TRANSFER_OBSERVED |

### 5.2. Soru 1 Cevabı: QAOA'nın Olasılığı Artırdığı Fixture'lar
QAOA'nın uniform one-hot tabanına göre geçerli çözüm olasılığını artırdığı ($\Delta P_F > 0$) gözlemlenen fixture'lar:
1. **Task 29H:** `heldout_alpha` ($\Delta P_F = +0.062198$, $8.837\times$), `heldout_beta` ($\Delta P_F = +0.186999$, $3.693\times$).
2. **Task 30D (9 Pozitif Fixture):** `fixture_01` ($+0.000818$), `fixture_05` ($+0.035789$), `fixture_06` ($+0.199635$), `fixture_07` ($+0.080901$), `fixture_08` ($+0.007771$), `fixture_09` ($+0.103529$), `fixture_10` ($+0.363625$), `fixture_11` ($+0.085158$), `fixture_12` ($+0.098232$).
*(Ayrıca örnek-içi referans olarak Task 29F `base`: $\Delta P_F = +0.474379$, $2.067\times$).*

---

## 6. Klasik Karşılaştırma

Task 30C kapsamında 10 dondurulmuş fixture üzerinde icra edilen klasik çözücü karşılaştırması tablosu:

| Fixture ID | Qubit | Exact $P_{\text{uniform}}$ | CP-SAT (Durum / Süre / Dal) | DFS (Durum / Süre / Düğüm) | Greedy (Durum / Süre) | Randomized Search ($\bar{P}_{\text{feas}} \pm s$ / MedIdx / Süre) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixture_01` | 15 | 0.008929 | OPTIMAL / 2.28 ms / br=0 | FEASIBLE / 0.062 ms / nd=12 | UNSOLVED / 0.014 ms | $0.010571 \pm 0.002065$ / 48.0 / 300.6 ms |
| `fixture_04` | 13 | 0.013333 | OPTIMAL / 0.59 ms / br=0 | FEASIBLE / 0.018 ms / nd=6 | UNSOLVED / 0.008 ms | $0.013403 \pm 0.002618$ / 74.5 / 300.8 ms |
| `fixture_05` | 15 | 0.032000 | OPTIMAL / 1.15 ms / br=97 | FEASIBLE / 0.019 ms / nd=6 | UNSOLVED / 0.009 ms | $0.032007 \pm 0.004057$ / 6.0 / 292.9 ms |
| `fixture_06` | 11 | 0.100000 | OPTIMAL / 0.69 ms / br=5 | FEASIBLE / 0.010 ms / nd=4 | SOLVED / 0.007 ms | $0.098340 \pm 0.003808$ / 3.5 / 309.1 ms |
| `fixture_07` | 11 | 0.083333 | OPTIMAL / 0.83 ms / br=16 | FEASIBLE / 0.011 ms / nd=4 | SOLVED / 0.007 ms | $0.084497 \pm 0.002041$ / 13.0 / 293.7 ms |
| `fixture_08` | 14 | 0.022222 | OPTIMAL / 0.86 ms / br=5 | FEASIBLE / 0.015 ms / nd=5 | UNSOLVED / 0.009 ms | $0.021997 \pm 0.003044$ / 19.0 / 300.6 ms |
| `fixture_09` | 18 | 0.072917 | OPTIMAL / 1.07 ms / br=49 | FEASIBLE / 0.014 ms / nd=4 | SOLVED / 0.015 ms | $0.073584 \pm 0.004144$ / 4.5 / 304.9 ms |
| `fixture_10` | 10 | 0.300000 | OPTIMAL / 0.95 ms / br=51 | FEASIBLE / 0.009 ms / nd=4 | SOLVED / 0.006 ms | $0.302271 \pm 0.005461$ / 2.5 / 289.1 ms |
| `fixture_11` | 13 | 0.075000 | OPTIMAL / 0.86 ms / br=21 | FEASIBLE / 0.015 ms / nd=5 | UNSOLVED / 0.009 ms | $0.076099 \pm 0.004622$ / 9.5 / 292.2 ms |
| `fixture_12` | 16 | 0.078571 | OPTIMAL / 1.13 ms / br=69 | FEASIBLE / 0.012 ms / nd=4 | SOLVED / 0.008 ms | $0.078101 \pm 0.003963$ / 6.0 / 293.1 ms |

### 6.1. Soru 5 Cevabı: Klasik Sonuçlar QAOA'nın Pratik Değeri Hakkında Ne Söylüyor?
Klasik çözücülerin sergilediği performans, QAOA'nın bu problem sınıfındaki pratik değerinin sınırlarını net biçimde ortaya koymaktadır:
1. **Deterministik Klasik Başarı:** CP-SAT 10 fixture'ın tamamını $\le 2.28$ milisaniyede, DFS Backtracking ise $\le 0.062$ milisaniyede (en fazla 12 düğüm açarak) kesin fizibilite ile çözmüştür.
2. **Örnekleyici vs. Doğrudan Çözücü:** QAOA bir optimizasyon çözücüsü değil, olasılıksal bir durum hazırlayıcıdır. İdeal durumda dahi QAOA geçerli çözüm olasılığını en fazla $\%66.36$'ya (`fixture_10`) veya $\%0.97$'ye (`fixture_01`) çıkarabilmektedir; tek başına deterministik çözüm garantisi vermemektedir.
3. **Pratik Üstünlük Gösterilememiştir:** Klasik çözücüler mikrosaniye/milisaniye düzeyinde sıfır hata ile kesin çözüme ulaşırken, QAOA'nın CPU üzerindeki ideal statevector matris simülasyonu 1 ila 211 ms arasında sürmüştür. **Bu deneylerde test edilen problem ölçeğinde ($n \le 18$) ve sentetik vakalarda QAOA'nın klasik çözücülere (özellikle CP-SAT ve DFS) karşı pratik bir üstünlüğü, hızlanması veya hesaplama avantajı gösterilememiştir.** QAOA'nın mevcut değeri operasyonel hızlanma değil, transfer edilebilir kuantum durum girişiminin temel parametrik özelliklerinin araştırılmasıdır.

---

## 7. İstatistiksel Değerlendirme

Kaydedilmiş skalar veriler üzerinden gerçekleştirilen bağımsız istatistiksel hesaplamalar:

### 7.1. Genel ve Katman Bazında Tanımlayıcı İstatistikler

- **Genel Örneklem ($N = 10$ Fixture):**
  - Ortalama $\Delta P_F$: **$+0.09719873$** (+9.72 puan)
  - Medyan $\Delta P_F$: **$+0.08302961$** (+8.30 puan)
  - Minimum $\Delta P_F$: **$-0.00347139$** (`fixture_04`)
  - Maksimum $\Delta P_F$: **$+0.36362475$** (`fixture_10`)
  - Pozitif Transfer Sayısı: **9**
  - Negatif Transfer Sayısı: **1**
  - Sıfır Transfer Sayısı: **0**
  - Zenginleşme Oranı ($P_F / P_{\text{uniform}}$): Minimum **$0.740\times$**, Maksimum **$2.996\times$**, Ortalama **$1.928\times$**, Medyan **$2.127\times$**.
- **Katman 1 (Ultra-Seyrek, $N_{\text{feas}} = 1$, $N=2$):**
  - Ortalama $\Delta P_F$: **$-0.00132658$**
  - Medyan $\Delta P_F$: **$-0.00132658$**
  - Dağılım: `fixture_01` ($+0.000818$, $1.092\times$), `fixture_04` ($-0.003471$, $0.740\times$).
- **Katman 2 (Seyrek, $2 \le N_{\text{feas}} \le 5$, $N=4$):**
  - Ortalama $\Delta P_F$: **$+0.08102402$**
  - Medyan $\Delta P_F$: **$+0.05834496$**
  - Min / Max $\Delta P_F$: $[+0.00777137, +0.19963479]$
  - Zenginleşme Aralığı: $1.350\times$ ila $2.996\times$.
- **Katman 3 (Ilımlı, $6 \le N_{\text{feas}} \le 20$, $N=4$):**
  - Ortalama $\Delta P_F$: **$+0.16263609$**
  - Medyan $\Delta P_F$: **$+0.10088077$**
  - Min / Max $\Delta P_F$: $[+0.08515805, +0.36362475]$
  - Zenginleşme Aralığı: $2.135\times$ ila $2.420\times$.

### 7.2. Hipotez Testleri ve Simetri Değerlendirmesi

1. **Tek Taraflı Wilcoxon İşaretli Sıralar Testi ($H_0: \text{Median}(\Delta P_F) \le 0$):**
   - Pozitif sıralar toplamı: $W^+ = 53.0$ ($W^- = 2.0$, $N=10$).
   - Hesaplanan $p$-değeri (tek taraflı): **$p = 0.002930$** (iki taraflı $p = 0.005859$).
   - **Simetri Varsayımı Değerlendirmesi:** Wilcoxon testi, sıfır hipotezi altında farkların medyan etrafında simetrik dağıldığını varsayar. Farklar serisinin çarpıklık (skewness) katsayısı **$+1.4228$** olarak hesaplanmıştır. Dağılım belirgin biçimde sağa çarpıktır (negatif uç $-0.00347$'de kalırken pozitif uç $+0.3636$'ya kadar uzanmaktadır). Küçük örneklemde ($N=10$) simetri varsayımı **DOĞRULANAMAMAKTADIR**.
2. **Önceden Kayıtlı Sağlam Alternatif — İşaret Testi (Sign Test):**
   - Protokolün 5.2 maddesinde simetri varsayımının sağlanamadığı durumlar için önceden tanımlanan yedek test: Binom testi ($n=10, k=9, p=0.5$).
   - Hesaplanan $p$-değeri (tek taraflı):
     $$p = \sum_{i=9}^{10} \binom{10}{i} 0.5^{10} = \frac{10 + 1}{1024} = \frac{11}{1024} \approx \mathbf{0.010742}$$
     (iki taraflı $p = 22 / 1024 \approx 0.021484$).
   - İşaret testi simetri varsayımı gerektirmez; ancak bu analiz, $N=10$ eksik kotalı veri seti üzerinde doğrulayıcı bir kanıt değil, **keşifsel (exploratory) bir eğilim göstergesi** olarak yorumlanmalıdır.
3. **Çoklu Test Düzeltmesi Uyarısı (Multiple Testing Warning):**
   - Orijinal protokolün 5.4 maddesi Holm-Bonferroni yöntemi ile Aile 1 (1 birincil + 3 katman ikincil = 4 hipotez) ve Aile 2 (4 klasik karşılaştırma = 4 hipotez) aile kontrolü öngörmektedir.
   - Örneklem 12 yerine 10 fixture ile tamamlandığından, bu çalışma birincil tescilli doğrulayıcı analiz (confirmatory analysis) değil, **sınırlı kapsamlı keşifsel analiz (exploratory benchmark)** statüsündedir. Düzeltilmemiş tekil $p$-değerleri doğrulayıcı anlamlılık iddiası olarak sunulamaz.

---

## 8. Negatif Bulgular ve Hipotezler

### 8.1. Soru 2 Cevabı: Negatif Transferin Önemi
`fixture_04` (Katman 1, Slot 4, $T=5, n=13, N_{\text{feas}}=1, N_{\text{onehot}}=75$):
- $P_{\text{uniform}} = 1/75 \approx 0.013333$ (%1.33)
- $P_F(\text{QAOA}) = 0.009862$ (%0.99)
- $\Delta P_F = \mathbf{-0.00347139}$ ($0.740\times$ baskılanma)

Bu negatif bulgunun bilimsel önemi şunlardır:
1. **Evrensellik İddiasının Sınırlandırılması:** Sabit açılı QAOA transferinin her türlü kısıt yapısında ve boyutta otomatik pozitif zenginleşme getirmediğini ampirik olarak göstermiştir.
2. **Negatif Transfer Mekanizması Henüz Test Edilmemiş Bir Hipotezdir:** `fixture_04`'te gözlenen negatif transfer ampirik bir ölçümdür. Ancak bu duruma yol açan fiziksel/dinamik mekanizma (örneğin mikser-faz etkileşiminin yıkıcı girişim üretmesi veya peyzaj asimetrisi) ispatlanmış bir fiziksel olgu değil, **henüz doğrudan test edilmemiş/doğrulanmamış bir hipotezdir**. Ara durum evrimleri ve spektral dekompozisyon doğrudan incelenmemiştir.
3. **Yayın Yanlılığının (Publication Bias) Önlenmesi:** Yalnızca pozitif sonuçların raporlandığı yanıltıcı literatür eğilimine karşı negatif sonuçların birinci sınıf bilimsel bulgu olarak korunmasını sağlamıştır.

### 8.2. Soru 3 Cevabı: Katmanlar Arasındaki Farklar ve Keşifsel Hipotezler
Katman 1 (ort. $\Delta P_F = -0.0013$), Katman 2 (ort. $+0.0810$) ve Katman 3 (ort. $+0.1626$) arasındaki performans ayrışması aşağıdaki keşifsel hipotezleri doğurmaktadır:
- **Hipotez A — Fizibilite Yoğunluğu ile Zenginleşme Eğilimi (Exploratory Correlation):**
  - Kayıtlı 10 fixture verisi üzerinden yapılan bağımsız hesaplamada:
    - Fizibilite yoğunluğu $\phi_F$ ile $\Delta P_F$ arasındaki korelasyon: Spearman $\rho_s = \mathbf{0.8788}$ ($p = 0.0008$), Pearson $r = \mathbf{0.9672}$ ($p < 0.0001$).
    - Fizibilite yoğunluğu $\phi_F$ ile Zenginleşme Oranı ($P_F / P_{\text{uniform}}$) arasındaki korelasyon: Spearman $\rho_s = \mathbf{0.7212}$ ($p = 0.0186$), Pearson $r = \mathbf{0.4726}$ ($p = 0.1678$).
  - **Metodolojik Uyarı:** Bu korelasyonlar küçük bir keşifsel veri setinden ($N=10$) elde edilmiş ampirik ilişkilerdir. Literatürde veya raporlarda geçen **0.015 değeri doğrulanmış fiziksel veya matematiksel bir faz geçişi eşiği değildir.** Bu değer, Katman 1 (`fixture_01`: 0.0089, `fixture_04`: 0.0133) ile Katman 2 (`fixture_08`: 0.0222) arasına düşen, sonradan oluşturulmuş (post-hoc) ampirik bir bölme noktasıdır.
- **Hipotez B — Spektral Simetri ve Çoklu Yol Girişimi Hipotezi (Untested Dynamic Hypothesis):**
  Katman 2 ve 3'te birden fazla geçerli çözüm bulunması, halka mikseri üzerinde yapıcı girişim oluşturabilecek alternatif durum yolları sağlamış olabilir. Tekil çözümde ise arama uzayındaki asimetrilerin genliği geçerli durumun dışına kaydırmış olabileceği varsayılmaktadır; bu mekanizma henüz spektral olarak test edilmemiştir.

### 8.3. Soru 4 Cevabı: Task 29F Açı Seçimi ile Transfer Deneyleri İlişkisi
- **Task 29F:** `base` fixture'ı üzerinde 256 noktalı kaba bir ızgara optimizasyonudur ($16 \times 16$). Seçilen $(\gamma=5\pi/8, \beta=15\pi/8)$ açıları yerel bir örnek-içi (in-sample) maksimumdur.
- **Task 29H & Task 30D:** Bu açılar bir referans parametresi olarak alınmış ve hedef held-out fixture'larda yeni bir parametre taraması yapılmaksızın aktarılmıştır. Bu ilişki, tek bir küçük örnekten belirlenen açıların aynı yapısal modelleme ailesindeki diğer problemlerde ne ölçüde genelleşebildiğini araştıran aşamalı bir parametre transfer edilebilirliği (parameter transferability) deney zinciridir.

---

## 9. Zorunlu Bilimsel Düzeltmeler

Aşağıdaki hususlar önceki raporlama alışkanlıklarına ve aşırı iddialara karşı açıkça düzeltilmiş ve kayda geçirilmiştir:

1. **CP-SAT "OPTIMAL" Statüsü Bir Makespan Minimizasyonu Garantisi Değildir:**
   Modelde $C_{\max}$ amaç fonksiyonu olarak tanımlanmamış, yalnızca $C_{\max} \le T$ şeklinde bir fizibilite kısıtı olarak kodlanmıştır. OR-Tools CP-SAT çözücüsü, amaç fonksiyonu bulunmayan modellerde ilk bulduğu geçerli çözümü teknik olarak `OPTIMAL` statüsüyle döndürür. Bu durum global minimum makespan kanıtı değil, saf kısıt sağlama (feasibility) kanıtıdır.
2. **`fixture_01` İçin $P_{\text{uniform}}$ Güven Aralığı Düzeltmesi:**
   Task 30C raporundaki *"tüm fixture'larda teorik uniform olasılık %95 t-aralığının içindedir"* genellemesi `fixture_01` için geçersizdir. `fixture_01` için exact $P_{\text{uniform}} = 0.008929$ olup, sonlu $R=10$ tekrarın Monte Carlo varyansı nedeniyle raporlanan %95 $t$-aralığının ($[0.009094, 0.012049]$) hemen solunda kalmıştır ($1.65 \times 10^{-4}$ fark). Bu durum sonlu örneklem varyansının doğal sonucudur.
3. **QAOA ile Klasik Rassal Arama Arasında Eşit Hesaplama Maliyeti Yoktur:**
   Orijinal protokoldeki "K bütçesi QAOA bütçesine eşitlenir" ifadesi geri çekilmiştir. QAOA analitik tek bir durum vektörü evrimi (vektör-matris cebiri) yaparken, Randomized Search 4096 bağımsız ayrık çekiliş yapmaktadır. İki yöntem arasında FLOP, bellek veya CPU süresi açısından eşit maliyet varsayımı yoktur ve iddia edilemez.
4. **CPU Statevector Simülasyon Süresi Kuantum Hızlanması Değildir:**
   QAOA evrim sürelerinin 0.001 – 0.211 saniye sürmesi, klasik bir CPU üzerinde çalışan NumPy/Qiskit lineer cebir işlemidir. Kuantum işlemci (QPU) hızı, kuantum hızlanması (speedup) veya kuantum avantajı kanıtı sayılamaz.
5. **Ham Durum Vektörleri Saklanmamıştır:**
   Depo boyutunu kontrol altında tutmak amacıyla 18 qubitlik $262.144$ karmaşık sayı genlik dizileri diske yazılmamıştır. Dolayısıyla bağımsız üçüncü şahıslar genlik toplamını post-hoc doğrudan yeniden toplayamaz; skalar çıktılara ve kayıtlı regresyon testlerine dayanmak durumundadır.
6. **Sentetik Fixture Sonuçları Gerçek Endüstriyel Dünyaya Genellenemez:**
   İncelenen problemler $n \le 18$ mantıksal qubit ile sınırlı, küçük ölçekli ve sentetik olarak üretilmiş basitleştirilmiş vakalardır. Yüzlerce iş ve makine içeren gerçek endüstriyel çizelgeleme problemlerine doğrudan teşmil edilemez.

---

## 10. Kanıt Durumu ve Eksik Kanıtlar

### 10.1. Soru 6 Cevabı: Matematiksel Olarak Kesin vs. Keşifsel Sonuçlar

| Kanıt Alanı | Kesin (Exact / Analytical) | Keşifsel (Exploratory / Empirical) |
| :--- | :--- | :--- |
| **QUBO-Ising Eşdeğerliği** | Tüm ikili durumlarda fark $0.0$ (Tam analitik eşdeğer). | — |
| **Oracle Fizibilite Sayıları ($N_{\text{feas}}$)** | Durum uzayı tam tarandı; $N_{\text{feas}}$ matematiksel olarak kesindir. | — |
| **Teorik Uniform Taban ($P_{\text{uniform}}$)** | $N_{\text{feas}} / N_{\text{onehot}}$ cebirsel olarak kesindir. | — |
| **İdeal Kuantum Koruması** | Norm hatası $< 10^{-14}$, one-hot kaçak $\le 10^{-16}$. | — |
| **Klasik Çözüm Doğruluğu** | CP-SAT ve DFS çözümleri bağımsız oracle ile 0 hata ile doğrulandı. | — |
| **Sabit Açı Transfer Edilebilirliği** | — | İncelenen 10 fixture ile sınırlı deneysel bulgu; genel kural değildir. |
| **İstatistiksel Hipotez Testleri** | — | $N=10$ eksik kota ve sağa çarpıklık nedeniyle keşifseldir. |
| **Katman Etkisi (Hipotezler A ve B)** | — | Hipotez doğuran ampirik örüntüdür; ispatlanmış teori değildir. |
| **Randomized Search Örneklemesi** | — | $K=4096, R=10$ sonlu Monte Carlo tahminidir. |

### 10.2. Soru 7 Cevabı: Hangi Kanıtlar Eksiktir?
1. **Tam 12 Fixture Kotası Eksiktir:** Katman 1'de Slot 2 ve Slot 3 shortfall olarak kalmıştır; ultra-seyrek rejim eksik temsil edilmektedir ($N=2$).
2. **Ham Statevector Genlik Dizileri Eksiktir:** Diske kaydedilmediğinden post-hoc bağımsız genlik integrasyonu yapılamamaktadır.
3. **Fiziksel Donanım (REAL_QPU) Kanıtı Eksiktir:** Gürültü, dekoherans ve kapı hatalarının sabit açı transferini nasıl bozduğu bilinmemektedir.
4. **Çok Katmanlı ($p > 1$) QAOA Kanıtı Eksiktir:** $p=2, 3$ derinliklerinde transferin iyileşip iyileşmediği ölçülmemiştir.
5. **Farklı Fixture'ların Yerel Açı Manzaraları Eksiktir:** Hedef fixture'ların kendi gerçek optimum açılarının nerede olduğu bilinmemektedir.

---

## 11. Bilimsel Katkı ve Sonuç

Bu araştırma zinciri:
1. One-hot altuzayını koruyan XY halka mikserli QAOA devrelerinde, tek bir küçük örnek üzerinde optimize edilen açıların farklı boyut ve kısıt yapısındaki held-out örneklere aktarılabileceğini (10 held-out vakanın 9'unda pozitif zenginleşme) ampirik olarak göstermiştir.
2. Ancak bu transferin evrensel olmadığını; ultra-seyrek bir kısıt rejiminde negatif transferin (`fixture_04`) meydana gelebileceğini açıkça kayda geçirmiştir. Negatif transferin kesin fiziksel mekanizması henüz test edilmemiş bir hipotezdir.
3. Bu deneylerde test edilen sentetik ölçekte ($n \le 18$), güçlü klasik çözücüler (CP-SAT $\le 2.3$ ms, DFS $\le 0.062$ ms) karşısında QAOA'nın pratik bir hızlanma veya hesaplama avantajı gösterilememiştir.
4. Çalışma; tescilli hipotez doğrulaması olarak değil, kuantum parametre transferi sınırlarını ve kısıt yoğunluğu etkileşimini tanımlayan titiz bir **"Sınırlı Kapsamlı Keşifsel Kıyaslama" (Exploratory Benchmark)** olarak kapatılmıştır.
