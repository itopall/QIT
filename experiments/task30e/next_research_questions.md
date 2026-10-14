# QIT — Task 30E: Next Research Questions (Gelecek Araştırma Yönleri - R1)

**Belge Türü:** Öncelikli Araştırma Yönleri ve Deney Tasarımı Spesifikasyonu
**Revizyon:** R1 (Scientific Claims Correction & Nuance Alignment)
**Tarih:** 2026-10-15
**Kapsam:** Task 30E Sentezi Sonrası En Fazla Üç Öncelikli Araştırma Önerisi
**Kural:** Bu doküman gelecekteki araştırmalar için test edilebilir hipotez sözleşmelerini tanımlar. **YENİ DENEY ÇALIŞTIRILMAMIŞTIR VE OTOMATİK OLARAK YETKİLENDİRİLMEMİŞTİR.**

---

## Öncelikli Araştırma Yönü 1: Ultra-Seyrek Rejimde Fizibilite Yoğunluğu ve Negatif Transfer Mekanizması

### 1.1. Arka Plan ve Gerekçe
Task 30D'de gözlenen tek negatif transfer (`fixture_04`, $\Delta P_F = -0.003471$, $0.740\times$), $N_{\text{feas}}=1$ olan ultra-seyrek Katman 1'de gerçekleşmiştir. Ayrıca Katman 1'deki 4 slotun 2'si shortfall olarak kalmıştır ($N=2$). Sabit açıların tekil çözüm barındıran kısıtlı uzaylarda neden çöktüğünün anlaşılması, transfer edilebilirliğin teorik sınırlarını belirlemek için kritik öneme sahiptir.

### 1.2. Test Edilebilir Hipotez
> **Hipotez 1 (Fizibilite Yoğunluğu Etkisi Hipotezi):**
> *"Tek katmanlı ($p=1$) XY-QAOA sabit açı transferinde $\Delta P_F \le 0$ (negatif veya nötr transfer) görülme olasılığı, arama uzayı fizibilite yoğunluğu çok düşük olan ultra-seyrek problemlerde, daha yüksek fizibilite yoğunluğuna sahip ılımlı problemlere kıyasla istatistiksel olarak anlamlı biçimde daha yüksektir ($p < 0.05$)."*

*(Not: Önceki taslaklarda geçen 0.015 değeri doğrulanmış bir matematiksel/fiziksel eşik değildir; post-hoc ampirik bir bölme noktasıdır).*

### 1.3. Gerekli Yeni Deney ve Örneklem Tasarımı Sınırları
- **Örneklem Tasarımı:** İki karşılaştırma grubu tasarlanacaktır:
  - Grup A (Ultra-Seyrek, $N_{\text{feas}}=1$): 16 adet bağımsız fixture.
  - Grup B (Ilımlı, $N_{\text{feas}} \ge 6$): 16 adet bağımsız fixture.
- **Fizibilite ve Shortfall Riski:** Task 30B'de Slot 2 ve Slot 3'te 100 denemede $N_{\text{feas}}=1$ bulunamadığı kanıtlanmıştır. Deneme tavanını 500'e çıkarmanın 16 ultra-seyrek fixture üretmeyi garanti edeceği varsayılamaz; generator'ın bu rejimdeki red oranı çok yüksek olabilir. Bu nedenle deney öncesinde generator'ın red dağılımı karakterize edilmeli, kör dondurma (blind freeze) ilkelerine tam uyulmalıdır.
- **Yürütme:** 32 dondurulmuş fixture üzerinde Task 29F sabit açıları ($\gamma=5\pi/8, \beta=15\pi/8, p=1$) ile izole SQLite bütçeli ideal statevector simülasyonu icra edilecektir.

### 1.4. Klasik Karşılaştırma Yöntemi
- **CP-SAT ve DFS Backtracking:** İlk geçerli çözüme ulaşma süresi ve taranan dal/düğüm sayısı.
- **Randomized Search:** $K=4096, R=10$ çekiliş ile ilk başarı indeksi (time-to-first-solution).

### 1.5. Başarı / Başarısızlık Kriteri
- **Başarı Kriteri:** Grup A'da negatif transfer oranı Grup B'ye kıyasla Fisher Exact Test ile istatistiksel olarak anlamlı biçimde yüksek çıkarsa ($p < 0.05$), hipotez **DESTEKLENİR**.
- **Başarısızlık Kriteri:** Grup A'da negatif transfer gözlenmezse veya iki grup arasında transfer yönelimi farksız çıkarsa ($p \ge 0.05$), hipotez **REDDEDİLİR**.

### 1.6. Tahmini Kaynak İhtiyacı
- 32 fixture $\times 1$ durum vektörü değerlendirmesi = 32 simülasyon.
- CPU süresi tahmini: Kaba mühendislik tahmini olarak $< 30$ saniye (bağlayıcı olmayan kaba kestirim).
- Bellek (Max RSS): $< 1024$ MiB.

---

## Öncelikli Araştırma Yönü 2: Çok Katmanlı ($p=2, 3$) QAOA Transfer Ölçeklenmesi ve Açı Konsantrasyonu

### 1.1. Arka Plan ve Gerekçe
Mevcut tüm deneyler en sığ derinlik olan $p=1$ ile yürütülmüştür. $p \ge 2$ katmanlarında tek bir fixture üzerinde optimize edilen açıların held-out fixture'lara transfer edilebilirliği ve negatif transferi onarıp onarmadığı henüz test edilmemiştir.

### 1.2. Test Edilebilir Hipotez
> **Hipotez 2 (Çok Katmanlı Transfer Onarımı Hipotezi):**
> *"Devre derinliği $p=1$'den $p=2$ ve $p=3$'e çıkarıldığında, referans fixture üzerinde optimize edilen $(\vec{\gamma}, \vec{\beta})$ parametre vektörleri transfer edildiğinde, $p=1$'de negatif transfer gösteren `fixture_04` pozitif zenginleşmeye ($\Delta P_F > 0$) dönüşür ve 10 fixture'ın ortalama zenginleşme oranı $E[P_F / P_{\text{uniform}}]$ monoton olarak artar."*

### 1.3. Gerekli Yeni Deney ve Veri Sızıntısı (Data Leakage) Koruması
- **Veri Sızıntısı ve İleriye Bakma Yanlılığı (Lookahead Bias) Riski:**
  Eğer $p=2$ ve $p=3$ için açılar seçilirken hedef held-out fixture'ların performansından veya hata geribildiriminden yararlanılırsa, bu durum açık bir **veri sızıntısı (data leakage)** oluşturur ve transfer iddiasını geçersiz kılar. Açı optimizasyonu **kesinlikle yalnızca izole referans fixture (`base`) üzerinde yapılmalı**, held-out fixture'lar optimizasyon sürecinden tamamen gizlenmeli (tam körleme) ve açılar deney öncesinde dondurulmalıdır.
- **Yürütme:** Dondurulan açılar Task 30B'nin 10 held-out fixture'ına aktarılacak ve $p=2, 3$ ideal statevector transfer simülasyonu icra edilecektir.

### 1.4. Klasik Karşılaştırma Yöntemi
- **DFS Backtracking ve CP-SAT:** Değişken ve kısıt yayılım derinliği ile QAOA katman derinliği ($p$) eşleştirmesi; katman başına eklenen kuantum simülasyon karmaşıklığına karşılık klasik arama maliyeti.

### 1.5. Başarı / Başarısızlık Kriteri
- **Başarı Kriteri:** $p=2$ veya $p=3$'te `fixture_04` için $\Delta P_F > 0$ olması VE 10 fixture'ın ortalama $\Delta P_F$ değerinin $p=1$'e göre istatistiksel olarak anlamlı biçimde artması.
- **Başarısızlık Kriteri:** $p=2, 3$'te `fixture_04` negatif kalmaya devam ederse veya artan derinlikle birlikte açı konsantrasyonu bozulup held-out zenginleşme ortalaması düşerse, hipotez **REDDEDİLİR**.

### 1.6. Tahmini Kaynak İhtiyacı
- Optimizasyon bütçesi: `base` üzerinde $p=2$ için kaba tahminle 200–500, $p=3$ için 500–1000 durum vektörü değerlendirmesi (optimizasyon algoritmasına bağlıdır, kesin taahhüt değildir).
- Transfer bütçesi: 10 fixture $\times 2$ derinlik = 20 değerlendirme.
- CPU süresi: Kaba mühendislik kestirimi olarak $< 180$ saniye.
- Bellek: $< 1024$ MiB.

---

## Öncelikli Araştırma Yönü 3: Fiziksel Donanım Gürültüsü ve Transpilasyon Altında Transfer Direnci

### 1.1. Arka Plan ve Gerekçe
Task 29F–30D sonuçları gürültüsüz `IDEAL_STATEVECTOR` simülasyonlarına dayanmaktadır. Süperiletken kuantum donanımlarında iki-qubit kapı hataları ve dekoherans nedeniyle transfer edilen açıların ürettiği girişim deseni bozulabilir. `fixture_01` ($+0.000818$) ve `fixture_08` ($+0.007771$) gibi zayıf pozitif transferlerin fiziksel gürültü altında korunup korunamayacağı bilinmemektedir.

### 1.2. Test Edilebilir Hipotez
> **Hipotez 3 (Gürültü Tabanı Altında Transfer Bozulması Hipotezi):**
> *"Gerçekçi süperiletken kuantum işlemci gürültü modeli (IBM Heron / `ibm_fez` kalibrasyon anlık görüntüsü) altında transpiled devre simülasyonu yapıldığında, ideal durumda zayıf transfer gösteren ($\Delta P_F < 0.02$) fixture'larda kuantum zenginleşmesi tamamen silinir ve gürültülü başarı olasılığı uniform tabanın altına düşer ($P_F(\text{noisy}) \le P_{\text{uniform}}$)."*

### 1.3. Gerekli Yeni Deney, Transpilasyon ve Kalibrasyon Sınırları
- **10–18 Mantıksal Qubit ile 156 Fiziksel Qubit Ayrımı:**
  Bu deney 156 qubitlik bir kuantum algoritması çalıştırmak anlamına gelmez. Problem devreleri 10 ila 18 mantıksal qubitten oluşur; bu mantıksal qubitler 156 qubitlik ağır-altıgen (heavy-hex) mimari üzerine bir altgrafik olarak yerleştirilir (embedding). Transpilasyon sırasında sınırlı bağlantısallık nedeniyle SWAP kapı zincirleri eklenir, devre derinliği artar ve seyirci qubit (spectator) gürültüsü devreye girer. Mantıksal ve fiziksel qubit ayrımı net tutulmalıdır.
- **Donanım Kalibrasyonu Değişkenliği:** Gerçek kuantum donanımlarının kalibrasyon parametreleri saatlik ve günlük olarak kaymaktadır (drift). Dondurulmuş bir kalibrasyon anlık görüntüsü durağan (stationary) bir donanım garantisi değildir; o anki kalibrasyon koşullarını temsil eden bir model simülasyonudur.
- **Yürütme:** Qiskit Aer gürültü simülatörü kullanılarak her fixture için $R=10 \times 1024$ shot ($10.240$ shot/fixture) icra edilecektir (`NOISE_MODEL`).

### 1.4. Klasik Karşılaştırma Yöntemi
- **Greedy Heuristic ve Randomized Search:** Eşit duvar saati (wall-clock) süresi veya klasik örnekleme eşdeğerliğinde başarı oranları.

### 1.5. Başarı / Başarısızlık Kriteri
- **Başarı Kriteri:** Zayıf transferli fixture'larda (`fixture_01`, `fixture_08`) $P_F(\text{noisy}) \le P_{\text{uniform}}$ çıkması VE 10 fixture genelinde pozitif transfer sayısının 9'dan 4 veya daha aza düşmesi durumunda hipotez **DESTEKLENİR**.
- **Başarısızlık Kriteri:** Gürültüye rağmen $\ge 8$ fixture'da $\Delta P_F(\text{noisy}) > 0$ korunursa, hipotez **REDDEDİLİR**.

### 1.6. Tahmini Kaynak İhtiyacı
- 10 fixture $\times 10.240$ shot = $102.400$ Aer shot simülasyonu.
- CPU süresi: Kaba mühendislik tahmini olarak 10–20 dakika (kesin taahhüt değildir; simülatör yoğunluğuna bağlıdır).
- Bellek: $< 4096$ MiB.
- Gerçek QPU harcaması: $0$ (yerel gürültü simülasyonudur; gerçek QPU bütçesi harcanmayacaktır).
