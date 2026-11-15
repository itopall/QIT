# P5/S4-e — P5/S4-d 828 Koşuluk Ana Deney Bağımsız Bilimsel Denetim Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge deneyinin bağımsız bilimsel denetimidir. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** Deneyde kullanılan `lns_qaoa` yöntemi gerçek bir kuantum donanımı (QPU) değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (1024 shot); ölçülen tüm süreler yerel simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c ve S4-a/b/c kayıtları bit düzeyinde korunmuştur.

---

## 1. Denetim Özeti ve Nihai Karar

- **Denetlenen PR:** [Pull Request #180](https://github.com/itopall/QIT/pull/180) (`task/p5-s4d-experiment`)
- **Sabitlenen HEAD SHA:** `58086396cd3e177c6ec04af885868a4d0568f8e4`
- **İzole Denetim Çalışma Alanı:** `/home/vest/QIT-worktrees/p5-s4e-audit` (`task/p5-s4e-audit`)
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (OPEN), [Issue #66](https://github.com/itopall/QIT/issues/66) (OPEN)
- **Nihai Denetim Kararı:** **PASS (Teknik ve Bilimsel Bulgularla Doğrulandı — 2 Bilimsel WARN Uyarısı ile)**
- **Kritik Denetim Kapıları:**
  - 1. Manifest ve SHA-256 Dondurulmuş Bütünlük: **PASS**
  - 2. Ham JSONL, CSV ve JSON Çapraz Bütünlüğü (828 Koşu): **PASS**
  - 3. Başarı / Timeout Dağılımı ve ITT Duyarlılık Analizi (18 Hücre): **PASS**
  - 4. İstatistiksel Yeniden Hesaplama ve Çoklu Hipotez Düzeltmesi: **PASS**
  - 5. Süre Bütçesi, `cost_at_wall`, `proc_wall` ve S_max Davranışı: **WARN** (2 Bilimsel Uyarı)
  - 6. Algoritmik Bileşen Ayrıştırması ve Performans Analizi: **PASS**
  - 7. Güvenlik, RLIMIT_AS 512 MiB ve Bağımsız Doğrulayıcı: **PASS**

---

## 2. Dondurulmuş Bütünlük ve Manifest Doğrulaması

S4-c aşamasında dondurulan manifest, matris ve tasarım özetleri bağımsız olarak yeniden hash'lenmiş ve SHA-256 değerlerinin tam korunduğu doğrulanmıştır:

| Belge / Varlık | Beklenen Dondurulmuş SHA-256 | Bağımsız Hesaplanan SHA-256 | Durum |
|---|---|---|---|
| Manifest (`reports/p5_s4c_manifest.json`) | `99b447798e65b440b010bb59f79b8fd8df361e9318863d0533db8a08c0407878` | `99b447798e65b440b010bb59f79b8fd8df361e9318863d0533db8a08c0407878` | **PASS** |
| Koşu Matrisi (`runs[].run_key`) | `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1` | `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1` | **PASS** |
| Deney Tasarımı (`reports/p5_s4c_design.json`) | `b1c68cce1bd72261921d6619a424e15427530b35b40462ff96b00fda4a7afef6` | `b1c68cce1bd72261921d6619a424e15427530b35b40462ff96b00fda4a7afef6` | **PASS** |
| Track 4 Protokolü (`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`) | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` | **PASS** |

- **Toplam Koşu Sayısı:** 828 (720 birincil koşu + 108 süre gürültüsü tekrarı).
- **Mükerrer / Eksik Kayıt:** 0 mükerrer kayıt, 0 eksik kayıt. Manifestteki sıra anahtarları (`matrix_keys`) ile ham JSONL dosyasındaki `run_key` dizisi birebir örtüşmektedir.
- **CSV ve JSON Uyumu:** `reports/p5_s4d_results.csv` tam 828 satır veri ve 1 başlık satırından oluşmakta; JSONL ve JSON özetleriyle tam uyumludur.

---

## 3. Başarı Oranları, 6 Timeout Analizi ve ITT Duyarlılığı

### A. Çözücü Başarı Oranları (Wilson %95 Güven Aralığı)

| Çözücü Algoritması | Birincil Koşu | Başarılı Koşu | Başarı Oranı | Wilson %95 Güven Aralığı |
|---|---|---|---|---|
| `cp_sat` | 240 | 240 | **%100.0** | [0.9842, 1.0000] |
| `adaptive_lns_matched` | 240 | 236 | **%98.33** | [0.9579, 0.9935] |
| `lns_qaoa` | 240 | 239 | **%99.58** | [0.9768, 0.9993] |

### B. 6 Başarısızlık (Timeout) Vakası Tekil Dağılımı

Hiçbir koşu silinmemiş, gizlenmemiş veya ayıklanmamıştır. Başarısız 6 koşunun tamamı alt-süreç zaman aşımına (`timed_out: True`, `status: UNKNOWN`) uğramıştır:

| Koşu Anahtarı | Çözücü | Katman | Seed | Bütçe | Koşu Türü | `proc_wall` | Hata Durumu |
|---|---|---|---|---|---|---|---|
| `ctl_n60_low_s20435418__adaptive_lns_matched__tight__r0` | `adaptive_lns_matched` | `ctl_n60_low` | 20435418 | tight (3s) | Birincil (r0) | 9.014 s | TIMEOUT (3*W) |
| `mid_n100_low_s20308714__adaptive_lns_matched__tight__r0` | `adaptive_lns_matched` | `mid_n100_low` | 20308714 | tight (3s) | Birincil (r0) | 9.014 s | TIMEOUT (3*W) |
| `ctl_n60_low_s20300795__adaptive_lns_matched__standard__r0` | `adaptive_lns_matched` | `ctl_n60_low` | 20300795 | standard (10s) | Birincil (r0) | 30.041 s | TIMEOUT (3*W) |
| `hard_n120_low_s20514608__adaptive_lns_matched__standard__r0` | `adaptive_lns_matched` | `hard_n120_low` | 20514608 | standard (10s) | Birincil (r0) | 30.040 s | TIMEOUT (3*W) |
| `mid_n100_low_s20269119__adaptive_lns_matched__standard__r1` | `adaptive_lns_matched` | `mid_n100_low` | 20269119 | standard (10s) | Tekrar (r1) | 30.033 s | TIMEOUT (3*W) |
| `hard_n120_low_s20443337__lns_qaoa__standard__r0` | `lns_qaoa` | `hard_n120_low` | 20443337 | standard (10s) | Birincil (r0) | 30.031 s | TIMEOUT (3*W) |

### C. İkame (Imputation) Duyarlılık Analizi (Sensitivity Analysis)

PR #180'deki ITT (Intention-To-Treat) kuralı, başarısız olan koşuyu başlangıç maliyetiyle (`initial_objective`) cezalandırmaktadır. Bağımsız denetim kapsamında, bu politikanın sonuçlara etkisi iki alternatif senaryoyla karşılaştırılmıştır:
1. **Complete-Case (CC):** Herhangi bir çözücüsü başarısız olan problem örneklerini veri setinden tamamen çıkarma ($n=38..39$).
2. **Worst-Case (WC):** Başarısız koşuya başlangıç maliyetinin 2 katı ($2 \times \text{initial\_objective}$) ceza puanı yükleme.

Tüm 18 hücrede hesaplanan medyan fark ($\text{Medyan } \Delta$) ve Wilcoxon p-değerleri:

| Bütçe | Katman | Karşıtlık | ITT Medyan (p) | Complete-Case Medyan (p) | Worst-Case Medyan (p) | Duyarlılık Kararı |
|---|---|---|---|---|---|---|
| standard | `ctl_n60_low` | `lns_qaoa vs cp_sat` | +2.5414 (3.7e-8) | +2.5414 (3.7e-8) [n=40] | +2.5414 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| standard | `ctl_n60_low` | `adaptive_lns_matched vs cp_sat` | +0.0263 (1.8e-6) | +0.0245 (2.7e-6) [n=39] | +0.0263 (1.8e-6) | **SARSILMAZ (ROBUST)** |
| standard | `ctl_n60_low` | `lns_qaoa vs adaptive_lns_matched` | +2.3724 (4.0e-8) | +2.3927 (5.5e-8) [n=39] | +2.3724 (4.0e-8) | **SARSILMAZ (ROBUST)** |
| standard | `mid_n100_low` | `lns_qaoa vs cp_sat` | +2.7901 (3.7e-8) | +2.7901 (3.7e-8) [n=40] | +2.7901 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| standard | `mid_n100_low` | `adaptive_lns_matched vs cp_sat` | +0.0179 (7.9e-6) | +0.0179 (7.9e-6) [n=40] | +0.0179 (7.9e-6) | **SARSILMAZ (ROBUST)** |
| standard | `mid_n100_low` | `lns_qaoa vs adaptive_lns_matched` | +2.6531 (3.7e-8) | +2.6531 (3.7e-8) [n=40] | +2.6531 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| standard | `hard_n120_low` | `lns_qaoa vs cp_sat` | +2.8015 (3.7e-8) | +2.7995 (5.5e-8) [n=39] | +2.8015 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| standard | `hard_n120_low` | `adaptive_lns_matched vs cp_sat` | +0.0143 (9.8e-3) | +0.0140 (1.6e-2) [n=39] | +0.0143 (9.8e-3) | **SARSILMAZ (ROBUST)** |
| standard | `hard_n120_low` | `lns_qaoa vs adaptive_lns_matched` | +2.7175 (4.0e-8) | +2.7175 (8.1e-8) [n=38] | +2.7175 (4.0e-8) | **SARSILMAZ (ROBUST)** |
| tight | `ctl_n60_low` | `lns_qaoa vs cp_sat` | +2.6609 (3.7e-8) | +2.6609 (3.7e-8) [n=40] | +2.6609 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| tight | `ctl_n60_low` | `adaptive_lns_matched vs cp_sat` | +0.0242 (1.8e-6) | +0.0238 (2.7e-6) [n=39] | +0.0242 (1.8e-6) | **SARSILMAZ (ROBUST)** |
| tight | `ctl_n60_low` | `lns_qaoa vs adaptive_lns_matched` | +2.5223 (4.0e-8) | +2.5297 (5.5e-8) [n=39] | +2.5223 (4.0e-8) | **SARSILMAZ (ROBUST)** |
| tight | `mid_n100_low` | `lns_qaoa vs cp_sat` | +2.8269 (3.7e-8) | +2.8269 (3.7e-8) [n=40] | +2.8269 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| tight | `mid_n100_low` | `adaptive_lns_matched vs cp_sat` | +0.0103 (2.3e-4) | +0.0092 (3.9e-4) [n=39] | +0.0103 (2.3e-4) | **SARSILMAZ (ROBUST)** |
| tight | `mid_n100_low` | `lns_qaoa vs adaptive_lns_matched` | +2.6948 (4.0e-8) | +2.7351 (5.5e-8) [n=39] | +2.6948 (4.0e-8) | **SARSILMAZ (ROBUST)** |
| tight | `hard_n120_low` | `lns_qaoa vs cp_sat` | +2.8416 (3.7e-8) | +2.8416 (3.7e-8) [n=40] | +2.8416 (3.7e-8) | **SARSILMAZ (ROBUST)** |
| tight | `hard_n120_low` | `adaptive_lns_matched vs cp_sat` | +0.0076 (2.6e-1) | +0.0076 (2.6e-1) [n=40] | +0.0076 (2.6e-1) | **SARSILMAZ (ROBUST)** |
| tight | `hard_n120_low` | `lns_qaoa vs adaptive_lns_matched` | +2.8076 (3.7e-8) | +2.8076 (3.7e-8) [n=40] | +2.8076 (3.7e-8) | **SARSILMAZ (ROBUST)** |

**Sonuç:** 18 karşılaştırma hücresinin tamamında medyan işaretleri ve istatistiksel anlamlılık seviyeleri değişmemiştir. ITT yaklaşımı raporlanan sonuçları saptırmamış, bulguların bilimsel geçerliliği tam doğrulanmıştır.

---

## 4. İstatistiksel Karşılaştırmalı Bulgular

120 bağımsız problem (3 katman × 40 seed) tekil analiz birimi olarak eşleştirilmiştir. 108 süre tekrarı birincil analize karıştırılmamış, bağımsız örnek sayılmamıştır.

### A. Birincil Aile: Standard Duvar Bütçesi ($W = 10,0\text{ s}$, Holm-Bonferroni FWER $\alpha=0.05$)

- **Tüm Katmanlarda `lns_qaoa vs cp_sat`:** Medyan $\Delta$: `+2.5414` ile `+2.8015` (%254 ile %280 maliyet fazlası), Holm $p < 10^{-6}$ $\rightarrow$ **WORSE**
- **Tüm Katmanlarda `adaptive_lns_matched vs cp_sat`:** Medyan $\Delta$: `+0.0143` ile `+0.0263` (%1.4 ile %2.6 maliyet fazlası), Holm $p \le 0.0098$ $\rightarrow$ **WORSE**
- **Tüm Katmanlarda `lns_qaoa vs adaptive_lns_matched`:** Medyan $\Delta$: `+2.3724` ile `+2.7175` (%237 ile %272 maliyet fazlası), Holm $p < 10^{-6}$ $\rightarrow$ **WORSE**

### B. İkincil Aile: Dar Duvar Bütçesi ($W = 3,0\text{ s}$, Benjamini-Hochberg FDR $q=0.05$, Keşifsel)

- `hard_n120_low` katmanında `adaptive_lns_matched vs cp_sat`: Medyan $\Delta = +0.0076$, BH $p = 0.2583$ $\rightarrow$ **INCONCLUSIVE** (CP-SAT 3 saniyede zor katmanda henüz küresel optimumu kanıtlayamadığı için iki yaklaşım başa baş kalmıştır).
- Diğer tüm hücreler (8 hücre) $\rightarrow$ **WORSE**

---

## 5. Süre Bütçesi, `cost_at_wall`, `proc_wall` ve S_max Denetimi (WARN Bulguları)

Denetim sırasında ölçülen hesaplama ve telemetri metrikleri:

| Algoritma | Bütçe | Ort. Duvar Süresi (`used_time`) | Ort. Süreç Süresi (`proc_wall`) | Başlatma ve Ek Maliyet | Ort. Adım Sayısı |
|---|---|---|---|---|---|
| `cp_sat` | tight (3s) | 1.974 s | 2.658 s | 0.684 s (Python + import) | — |
| `cp_sat` | standard (10s) | 4.993 s | 5.685 s | 0.691 s (Python + import) | — |
| `adaptive_lns_matched` | tight (3s) | 3.000 s | 6.826 s | 3.827 s (Adım aşımı + IO) | 7,000.0 |
| `adaptive_lns_matched` | standard (10s) | 10.000 s | 20.166 s | 10.167 s (Adım aşımı + IO) | 22,000.0 |
| `lns_qaoa` | tight (3s) | 2.755 s | 5.483 s | 2.728 s (Qiskit + Sim) | 16.0 |
| `lns_qaoa` | standard (10s) | 8.842 s | 12.673 s | 3.831 s (Qiskit + Sim) | 40.0 |

### Bilimsel Uyarılar (WARN)

> [!WARNING]
> **WARN-01 (`adaptive_lns_matched` Post-Hoc `cost_at_wall` Aşımı):**
> `adaptive_lns_matched` alt-sürecinde iç arama döngüsü dinamik `time.perf_counter() <= W` kontrolüyle durdurulmamış; bunun yerine S_max adımlarının tamamı (7000 veya 22000 adım) çalıştırıldıktan sonra `cost_at_wall` fonksiyonu ile geriye dönük budama yapılmıştır.
> - Bu nedenle alt-süreç 10 saniyelik bütçede gerçekte **ortalama 20.17 saniye** (`proc_wall`) çalışmıştır.
> - Kümülatif süresi $t \le W$ olan son durum (`cost_at_wall`) doğru şekilde ayıklandığından çözüme fazladan süre avantajı yansımamıştır.
> - Ancak alt-süreçlerin $3 \times W$ öldürme sınırına (9s ve 30s) dayanması, **5 koşunun timeout almasının doğrudan kök nedenidir**.

> [!WARNING]
> **WARN-02 (`lns_qaoa` S_max Tavanı Erken Tükenmesi):**
> `lns_qaoa` için belirlenen $S_{\max}=16$ (3s) ve $S_{\max}=40$ (10s) adım tavanları, hızlı koşan simülasyon adımlarında duvar süresi dolmadan tükenmiştir.
> - 3s bütçesinde koşuların **%19.2**'sinde, 10s bütçesinde ise koşuların **%41.9**'unda 40 adım bütçeden önce tamamlanmış (ortalama kullanılan süre 8.84 s) ve kalan bütçe değerlendirilememiştir.
> - Buna rağmen, QAOA'nın klasik çözücülere kıyasla %250+ daha kötü maliyette kaldığı dikkate alındığında, bu durumun nihai karşılaştırma kararlarını etkilemediği saptanmıştır.

---

## 6. Algoritmik Performans Farkının Kök Nedenleri

CP-SAT, klasik `adaptive_lns_matched` ve `lns_qaoa` arasındaki devasa performans farkı bileşen düzeyinde şu şekilde açıklanmıştır:

1. **Ortak Başlangıç Çözümü Eşleşmesi:** Her iki LNS çözücüsü de deterministik `all_drop` başlangıç sezgisiyle başlatılmıştır. Başarılı olan 235 ortak örneğin tamamında (`%100`) başlangıç atama SHA-256'sı ve başlangıç maliyeti birebir eşleşmiştir.
2. **Komşuluk Seçimi Eşliği:** Ortak `high_cost_priority` kuralı ve deterministik tohumlama ile her iki LNS kolu ilk komşuluklarda aynı alt-problemleri seçmiştir.
3. **Alt-Çözücü ve Simülasyon Hesaplama Maliyeti:**
   - `adaptive_lns_matched`: Klasik CP-SAT alt-çözücüsü ile 4 değişkenli alt-problemleri milisaniyenin altında (~0.5 ms) çözerek 10 saniyede **22,000 adım** atabilmiştir.
   - `lns_qaoa`: Yerel CPU durum-vektörü simülasyonu (1024 shot, 16 qubit) adım başına **200–300 ms** harcamış ve 10 saniyede yalnızca **40 adım** atabilmiştir.
   - Aradaki **516 katlık arama derinliği farkı**, klasik LNS'in neden QAOA'ya kıyasla çok daha üstün çözümler ürettiğini matematiksel olarak izah etmektedir.

---

## 7. Güvenlik, Bellek ve Korunan Ağaç Bütünlüğü

- **512 MiB RLIMIT_AS:** Alt-süreç işçisi başlatıldığında bellek tavanının içe aktarmalardan önce uygulandığı ve `VmPeak` değerinin 334 MiB seviyesinde kalarak ~178 MiB güvenlik payı bıraktığı doğrulanmıştır.
- **Bağımsız Çözüm Doğrulayıcısı (`validate_candidate_solution`):** 822 geçerli koşunun tamamı bağımsız olarak doğrulanmış (VALID); kural dışı ve geçersiz çözümleri kesin olarak reddettiği onaylanmıştır.
- **Checkpoint Deposu:** `fcntl.flock` dosya kilidi ve `record_sha256` ile korunduğu, kesintiden sonra çift kayıt üretmeksizin kaldığı yerden devam edebildiği doğrulanmıştır.
- **Korunan Ağaç:** `/home/vest/QIT` ana ağacındaki korunan durum ve dosyalar değiştirilmemiştir; denetim izole worktree üzerinde yürütülmüştür.

---

## 8. Düzeltme Önerileri (Recommendations)

- **REC-01 (LNS İçi Aktif Süre Kesintisi):** `run_adaptive_decomposition_harness` içindeki döngüye her adım başında `time.perf_counter() - t0 >= wall_budget` kontrolü eklenmelidir. Böylece gereksiz adımlar koşturulmayacak, `proc_wall` bütçeyi aşmayacak ve timeout riski ortadan kalkacaktır.
- **REC-02 (QAOA Dinamik Adım Tavanı):** `lns_qaoa` için sabit $S_{\max}=16/40$ yerine daha esnek ve yüksek bir tavan verilerek arayışın erken sonlanması önlenmelidir.
- **REC-03 (Timeout Durumu Açıklığı):** Alt-süreç kesildiğinde durum alanına `UNKNOWN` yerine açıkça `TIMEOUT` ve `NOT_VALIDATED` yazılmalıdır.

---

## 9. Bağımsız Denetim Sonuç Tablosu

| No | Denetim Maddesi | Hedef / Kriter | Gerçekleşen Sonuç | Karar |
|---|---|---|---|---|
| 1 | Manifest ve Dondurulmuş SHA-256 | Manifest, Matrix, Design SHA tam eşleşmeli | 4/4 tam eşleşti | **PASS** |
| 2 | Ham Veri Bütünlüğü | 828 koşu, 0 mükerrer, tam CSV/JSON uyumu | 828/828 tam uyumlu, 0 mükerrer | **PASS** |
| 3 | Başarı ve Timeout Doğrulaması | 822 valid, 6 timeout, ITT duyarlılığı | 822 valid, 6 timeout; ITT/CC/WC sarsılmaz | **PASS** |
| 4 | İstatistiksel Yeniden Hesaplama | Eşleşik 120 problem, medyan/IQR/p95, Holm/BH | Bağımsız hesaplama tam doğrulandı | **PASS** |
| 5 | Süre Bütçesi ve S_max | Bütçe dışlaması, adil süre kullanımı | cost_at_wall doğru; S_max aşımı ve erken duruş | **WARN** |
| 6 | Algoritmik Bileşen Ayrıştırması | Ortak başlangıç, komşuluk, alt-çözücü maliyeti | all_drop %100 eşleşti; 516x adım farkı saptandı | **PASS** |
| 7 | Güvenlik ve Doğrulayıcı | 512 MiB RLIMIT_AS, bağımsız validatör | 8/8 preflight, 822 VALID tam onay | **PASS** |

**Nihai Karar:** **PASS_WITH_WARNINGS (Bağımsız Bilimsel Denetim Onaylandı — 2 Bilimsel Uyarı ile)**
