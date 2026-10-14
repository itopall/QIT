# QIT — Task 30E: Research Limitations (Araştırma Sınırları)

**Belge Türü:** Bilimsel ve Metodolojik Sınırlamalar Raporu (Comprehensive Research Limitations)
**Tarih:** 2026-10-15
**Kapsam:** Task 29F – Task 30D Araştırma Zincirinin Bilimsel Sınırları, Kanıt Açıkları ve Düzeltmeleri
**Temel İlke:** `sources/AGENTS.md` gereğince kanıt sınıfları ayrık tutulur, kuantum avantajı varsayılmaz, eksik kanıtlar ve metodolojik açıklar sansürsüz belgelenir.

---

## 1. Örneklem ve Temsil Sınırlılıkları

### 1.1. Eksik Kota (Shortfall) ve Katman 1 Temsil Yetersizliği
- **12 Fixture Kotası Tamamlanmamıştır:** Task 30A protokolünde planlanan 12 fixture kotası, Task 30B deterministik üretiminde karşılanamamıştır ($10 / 12$). Slot 2 ve Slot 3'te izin verilen 100 deneme tüketilmiş ve $N_{\text{feas}}=1$ örneği bulunamamıştır.
- **Ultra-Seyrek Rejim Eksik Temsil Edilmektedir:** Katman 1 (Ultra-Seyrek, $N_{\text{feas}}=1$) hedefi 4 adet iken yalnızca 2 adet üretilebilmiştir (`fixture_01`, `fixture_04`). İki örnekli bir alt grup, ultra-seyrek arama uzaylarında kuantum transfer davranışını modellemek için istatistiksel güçten (statistical power) yoksundur.
- **Doğrulayıcı Değil, Keşifsel Statü:** Protokolün tam olarak tamamlanamaması nedeniyle, elde edilen bulgular önceden tescilli bir doğrulayıcı analiz (confirmatory analysis) olarak değil, **"Sınırlı Kapsamlı Keşifsel Kıyaslama" (Exploratory / Limited-Scope Benchmark)** olarak değerlendirilmek zorundadır.

### 1.2. Problem Ailesi ve Sentetik Boyut Kısıtı
- **Küçük Mantıksal Ölçek ($n \le 18$ Qubit):** İncelenen tüm fixture'lar 10 ila 18 mantıksal qubit arasındadır. Bu boyut klasik durum uzayında en fazla $2^{18} = 262.144$ durum demektir ve klasik CPU belleğinde mikrosaniyeler içinde taranabilmektedir.
- **Endüstriyel Genelleme Yapılamaz:** Sentetik fixture sonuçları, gerçek dünya üretim tesislerindeki yüzlerce iş, onlarca makine, dinamik siparişler, vardiyalar ve karmaşık öncelik kısıtları içeren büyük ölçekli NP-zor çizelgeleme problemlerine doğrudan genellenemez.

---

## 2. Hesaplama ve Karşılaştırma Eşitsizliği (Computational Incommensurability)

### 2.1. QAOA ve Klasik Rassal Arama Arasındaki Maliyet Ayrışması
- **Bütçe Eşitliği İddiasının İptali:** Orijinal Task 30A protokolündeki "K bütçesi QAOA bütçesine eşitlenir" ifadesi yanıltıcıdır. QAOA analitik $2^n$ boyutlu bir durum vektörünün tam deterministik üniter evrimidir (vektör-matris cebiri); klasik Rassal Arama (Randomized Search) ise sonlu ayrık $K=4096$ çekilişten oluşan bir Monte Carlo örneğidir.
- **Eşit Maliyet Varsayımı Yoktur:** İki yöntemin hesaplama karmaşıklığı, FLOP sayısı, bellek tüketimi veya işlemci süresi açısından doğrudan eşitlenmesi teorik olarak mümkün değildir. Task 30A Karar Eki v1 (`randomized_search_addendum_v1.md`) ile bütçe eşitliği iddiası kesin olarak geri çekilmiş, $K=4096$ bağımsız bir klasik heuristik parametresi olarak sınırlandırılmıştır.

### 2.2. CPU Statevector Süresi Kuantum Hızlanması Değildir
- QAOA evrim sürelerinin (0.001 – 0.211 saniye) klasik çözücülerle (CP-SAT $\le 0.0023$ s, DFS $\le 0.000062$ s) karşılaştırılması bir kuantum hızlanması (speedup) veya kuantum avantajı ölçümü değildir. Statevector simülasyonu klasik x86_64 CPU üzerinde çalışan NumPy/Qiskit matris cebiridir. Gerçek bir kuantum işlemcinin (QPU) donanım saat hızı veya yürütme süresiyle doğrudan ilişkisi yoktur.

---

## 3. Donanım ve Gürültü Kanıtı Eksikliği

### 3.1. Kanıt Sınıfı Kısıtı: Yalnızca `IDEAL_STATEVECTOR`
- Bu araştırma zincirindeki kuantum sonuçlarının tamamı (Task 29F, Task 29H, Task 30D) istisnasız **`IDEAL_STATEVECTOR`** kanıt sınıfındadır.
- Gürültü modelleri (`NOISE_MODEL`), donanıma uyarlanmış devre kaynakları (`TRANSPILED_RESOURCE`) veya gerçek kuantum işlemci (`REAL_QPU`) yürütmesi bu benchmark kapsamında yapılmamıştır.

### 3.2. Fiziksel Gürültü Duyarlılığı Bilinmemektedir
- Gerçek süperiletken kuantum işlemcilerde iki-qubit kapı hataları (CZ/CX infidelity), relaksasyon ($T_1$), dekoherans ($T_2^*$) ve okuma hataları (readout error) bulunmaktadır.
- İdeal simülasyonda gözlenen küçük olasılık artışlarının (örneğin `fixture_01`'de $+0.000818$ veya `fixture_08`'de $+0.007771$), fiziksel donanım gürültüsü altında tamamen silinmesi (girişim deseninin gürültü tabanı altında kaybolması) kuvvetle muhtemeldir. Bu benchmark gürültü direnci kanıtı sunmamaktadır.

---

## 4. Veri Bütünlüğü ve Tekrarlanabilirlik Sınırları

### 4.1. Ham Durum Vektörleri Saklanmamıştır
- Depo boyutunu ve Git geçmişini korumak amacıyla, 18 qubite kadar uzanan $262.144$ karmaşık sayı genlik dizileri (statevector dizileri) diske kaydedilmemiştir.
- **Sonuç:** Bağımsız bir araştırmacı diskteki kütüklere bakarak post-hoc biçimde tüm durum genliklerini yeniden toplayamaz; sistemin kaydettiği skalar değerlere (`p_feasible_qaoa`, `delta_p_f`, `statevector_norm`) ve kayıtlı regresyon testlerine güvenmek durumundadır.

### 4.2. Tek Açı Çifti ve Yerel Manzara Bilgisizliği
- Tüm transfer deneyleri Task 29F'de tek bir örnek (`base`, $T=10$) üzerinde bulunan sabit açı çifti ($\gamma=5\pi/8, \beta=15\pi/8, p=1$) ile yürütülmüştür.
- Test edilen 10 held-out fixture'ın kendi yerel parametre manzaraları taranmamıştır. Dolayısıyla bu açıların hedef fixture'ların gerçek optimum açılarına ne kadar yakın olduğu veya hedef fixture'larda $P_F$'nin daha yüksek bir tepe noktasının bulunup bulunmadığı bilinmemektedir.

### 4.3. Tek Katman ($p=1$) Kısıtı
- QAOA derinliği tüm deneylerde $p=1$ olarak sabit tutulmuştur. $p=2, 3$ gibi daha derin devrelerde transfer edilebilirliğin artıp artmadığı, açı konsantrasyonunun (angle concentration) korunup korunmadığı incelenmemiştir.

---

## 5. Çözücü Semantiği ve İstatistiksel Analiz Düzeltmeleri

### 5.1. CP-SAT "OPTIMAL" Statüsü Bir Makespan Minimizasyonu Değildir
- Klasik kıyaslamada CP-SAT modeline bir optimizasyon hedefi (makespan minimizasyonu) verilmemiştir. Model yalnızca:
  $$\forall j \in J, \sum_{c \in \text{candidates}(j)} x_c = 1 \quad \text{ve} \quad \text{NoOverlap}(\text{intervals})$$
  kısıtlarını içeren saf bir fizibilite modelidir.
- OR-Tools CP-SAT motoru amaç fonksiyonu içermeyen kısıt modellerinde geçerli bir atama bulduğunda `OPTIMAL` durum kodu döndürmektedir. Bu etiket matematiksel olarak minimum makespan garantisi değil, saf fizibilite kanıtıdır.

### 5.2. `fixture_01` İçin $P_{\text{uniform}}$ Güven Aralığı Düzeltmesi
- Task 30C raporunda yer alan *"bütün fixture'larda analitik $P_{\text{uniform}}$, Randomized Search %95 t-aralığının içindedir"* ifadesi `fixture_01` için ampirik olarak yanlıştır.
- `fixture_01` için analitik değer $P_{\text{uniform}} = 0.008929$ iken, $R=10$ bağımsız tekrarın %95 $t$-aralığı $[0.009094, 0.012049]$'dır. Analitik değer aralığın $1.65 \times 10^{-4}$ solunda kalmıştır. Bu durum Monte Carlo sonlu örneklem varyansının doğal sonucudur ve algoritmik bir hata değildir; ancak raporlama kesinliği açısından düzeltilmesi zorunludur.

### 5.3. Wilcoxon İşaretli Sıralar Testi Simetri Varsayımı İhlali
- Task 30A protokolü birincil analiz olarak tek taraflı Wilcoxon işaretli sıralar testini ($p = 0.002930$) belirlemiştir.
- Ancak Wilcoxon testi, sıfır hipotezi altında farkların medyan etrafında simetrik dağıldığını varsayar. Farklar serisinin ($\Delta P_F$) çarpıklık katsayısı **$+1.4228$** olup belirgin sağa çarpıktır.
- $N=10$ gibi küçük bir örneklemde simetri varsayımı **DOĞRULANAMAMAKTADIR**.
- Bu nedenle parametrik olmayan ve simetri varsayımı gerektirmeyen önceden tescilli yedek test olan **Tek Taraflı İşaret Testi (One-Sided Sign Test, $p = 0.010742$)** esas alınmalıdır.

### 5.4. Çoklu Test Düzeltmesi (Multiple Testing Correction)
- Protokolde tanımlanan 8 hipotezlik test ailesi (4 kuantum, 4 klasik), Holm-Bonferroni düzeltmesi gerektirmektedir.
- Çalışma keşifsel statüde olduğundan, düzeltilmemiş tekil $p$-değerleri kesin istatistiksel anlamlılık iddiası olarak sunulamaz.
