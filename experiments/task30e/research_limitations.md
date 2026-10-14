# QIT — Task 30E: Research Limitations (Araştırma Sınırları - R1)

**Belge Türü:** Bilimsel ve Metodolojik Sınırlamalar Raporu (Comprehensive Research Limitations)
**Revizyon:** R1 (Scientific Claims Correction & Nuance Alignment)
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
- **Bütçe Eşitliği İddiasının İptali:** Orijinal Task 30A protokolündeki "K bütçesi QAOA bütçesine eşitlenir" ifadesi geri çekilmiştir. QAOA analitik $2^n$ boyutlu bir durum vektörünün tam deterministik üniter evrimidir (vektör-matris cebiri); klasik Rassal Arama (Randomized Search) ise sonlu ayrık $K=4096$ çekilişten oluşan bir Monte Carlo örneğidir.
- **Eşit Maliyet Varsayımı Yoktur:** İki yöntemin hesaplama karmaşıklığı, FLOP sayısı, bellek tüketimi veya işlemci süresi açısından doğrudan eşitlenmesi teorik olarak mümkün değildir. Task 30A Karar Eki v1 (`randomized_search_addendum_v1.md`) ile bütçe eşitliği iddiası kesin olarak geri çekilmiş, $K=4096$ bağımsız bir klasik heuristik parametresi olarak sınırlandırılmıştır.

### 2.2. CPU Statevector Süresi Kuantum Hızlanması Değildir
- QAOA evrim sürelerinin (0.001 – 0.211 saniye) klasik çözücülerle (CP-SAT $\le 0.0023$ s, DFS $\le 0.000062$ s) karşılaştırılması bir kuantum hızlanması (speedup) veya kuantum avantajı ölçümü değildir. Statevector simülasyonu klasik x86_64 CPU üzerinde çalışan NumPy/Qiskit matris cebiridir. Gerçek bir kuantum işlemcinin (QPU) donanım saat hızı veya yürütme süresiyle doğrudan ilişkisi yoktur.

### 2.3. Başlangıç Optimizasyon Maliyeti (Initial Optimization Overhead)
- Transfer deneylerinde "sıfır optimizasyon maliyeti" ifadesi yanıltıcı biçimde yorumlanmamalıdır: Held-out fixture'larda yeni bir parametre taraması veya yerel optimizasyon yapılmamıştır (zero additional optimization per held-out fixture); ancak Task 29F'de `base` fixture'ı üzerinde harcanan 256 evaluasyonluk ızgara arama maliyeti amortize edilmemiş başlangıç yatırımı olarak sistemik mevcudiyetini korur.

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
- Bu nedenle parametrik olmayan ve simetri varsayımı gerektirmeyen önceden tescilli yedek test olan **Tek Taraflı İşaret Testi (One-Sided Sign Test, $p = 0.010742$)** esas alınmalıdır; ancak bu test de çoklu test düzeltmesi olmadan doğrulayıcı kanıt değil, keşifsel gösterge olarak sunulmalıdır.

### 5.4. Fizibilite Yoğunluğu Korelasyonu ve Eşik Değeri Sınırı
- Kayıtlı verilerden yeniden hesaplanan korelasyon katsayıları:
  - $\phi_F$ ile $\Delta P_F$: Spearman $\rho_s = 0.8788$ ($p = 0.0008$), Pearson $r = 0.9672$ ($p < 0.0001$).
  - $\phi_F$ ile Zenginleşme Oranı: Spearman $\rho_s = 0.7212$ ($p = 0.0186$), Pearson $r = 0.4726$ ($p = 0.1678$).
- Bu korelasyonlar $N=10$ küçük örneklemli keşifsel bir örüntüdür.
- Raporlarda yer alan **0.015 değeri doğrulanmış bir fiziksel veya matematiksel faz geçişi eşiği değildir.** Yalnızca Katman 1 (`fixture_01`: 0.0089, `fixture_04`: 0.0133) ile Katman 2 (`fixture_08`: 0.0222) arasına düşen ampirik ve sonradan tanımlanmış (post-hoc) bir bölme noktasıdır.

### 5.5. Negatif Transfer Mekanizması Henüz Test Edilmemiş Bir Hipotezdir
- `fixture_04`'te gözlenen negatif transfer ($\Delta P_F = -0.003471 < 0$), ampirik bir ölçümdür.
- Bu baskılanmanın mikser-faz etkileşiminin yıkıcı girişim (destructive interference) üretmesinden veya Hamiltonian spektrumundaki yerel asimetrilerden kaynaklandığı yönündeki iddialar **kanıtlanmış dinamik mekanizmalar değil, test edilmemiş teorik hipotezlerdir.**

### 5.6. Pratik Üstünlük İddiasının Sınırlandırılması
- "Kuantumun klasik yöntemlere karşı hiçbir pratik değeri yoktur" gibi evrensel ve mutlak ifadeler bilimsel kanıt sınırlarını aşmaktadır.
- Doğru bilimsel sınırlandırma şudur: **Bu deneylerde test edilen problem boyutlarında ($n \le 18$) ve sentetik vakalarda, QAOA'nın klasik çözücülere (özellikle CP-SAT ve DFS) karşı pratik bir üstünlüğü, hızlanması veya hesaplama avantajı gösterilememiştir / gözlenmemiştir.**

---

## 6. Test Muhasebesi ve Sayı Ayrışmasının Açıklaması

Task 30D raporunda 28 regresyon testinin geçtiği belirtilirken, Task 30E ilk raporunda 26 testin raporlanmış olması bir test kaybı veya dosya silinmesi değildir. Durum salt-okunur test kütüğü incelemesiyle tamamen açıklanmıştır:

1. **Task 30 Test Paketi Kapsamı (28 Test):**
   - [`experiments/task30b/test_generator.py`](file:///home/vest/QIT/experiments/task30b/test_generator.py): **6 test** (generator determinizmi, seed ilerletme, audit kütüğü).
   - [`experiments/task30c/test_classical_benchmark.py`](file:///home/vest/QIT/experiments/task30c/test_classical_benchmark.py): **12 test** (klasik çözücüler, CP-SAT/DFS/Greedy doğrulaması, Randomized Search).
   - [`experiments/task30d/test_qaoa_transfer.py`](file:///home/vest/QIT/experiments/task30d/test_qaoa_transfer.py): **10 test** (norm korunumu, zero-leakage, bütçe kütüğü, negatif transfer dokunulmazlığı).
   - **Toplam:** $6 + 12 + 10 = \mathbf{28\text{ test}}$ (`28 passed in 1.05s`). Task 30D'de icra edilen tam regresyon kümesi budur.
2. **Task 30E İlk Çalıştırmasındaki Seçim (26 Test):**
   - Task 30E raporlama aşamasında çalıştırılan komut:
     `pytest experiments/task29h/test_result.py experiments/task29h/test_budget.py experiments/task30c/test_classical_benchmark.py experiments/task30d/test_qaoa_transfer.py`
   - Bu komut, Task 30B'nin 6 testini çalıştırmamış; buna karşılık Task 29H'nin 4 testini (`test_result.py`: 2 test, `test_budget.py`: 2 test) dahil etmiştir.
   - **Sonuç:** $28 - 6 + 4 = \mathbf{26\text{ test}}$.
3. **Bütünlük Teyidi:**
   Depoda hiçbir test kaybı, dosya hasarı veya atlanmış test bulunmamaktadır. Tüm testler (Task 29H: 4 test, Task 30B/C/D: 28 test, toplam 32 test) depoda eksiksiz mevcuttur ve yeşil (`PASS`) durumdadır.
