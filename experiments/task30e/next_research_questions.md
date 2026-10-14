# QIT — Task 30E: Next Research Questions (Gelecek Araştırma Yönleri)

**Belge Türü:** Öncelikli Araştırma Yönleri ve Deney Tasarımı Spesifikasyonu
**Tarih:** 2026-10-15
**Kapsam:** Task 30E Sentezi Sonrası En Fazla Üç Öncelikli Araştırma Önerisi
**Kural:** Bu doküman gelecekteki araştırmalar için test edilebilir hipotez sözleşmelerini tanımlar. **YENİ DENEY ÇALIŞTIRILMAMIŞTIR VE OTOMATİK OLARAK YETKİLENDİRİLMEMİŞTİR.**

---

## Öncelikli Araştırma Yönü 1: Ultra-Seyrek Rejimde Fizibilite Yoğunluğu Eşiği ve Negatif Transfer Mekanizması

### 1.1. Arka Plan ve Gerekçe
Task 30D'de gözlenen tek negatif transfer (`fixture_04`, $\Delta P_F = -0.003471$, $0.740\times$), $N_{\text{feas}}=1$ olan ultra-seyrek Katman 1'de gerçekleşmiştir. Ayrıca Katman 1'deki 4 slotun 2'si shortfall olarak kalmıştır ($N=2$). Sabit açıların tekil çözüm barındıran kısıtlı uzaylarda neden çöktüğünün anlaşılması, transfer edilebilirliğin teorik sınırlarını belirlemek için kritik öneme sahiptir.

### 1.2. Test Edilebilir Hipotez
> **Hipotez 1 (Fizibilite Yoğunluğu Eşiği Hipotezi):**
> *"Tek katmanlı ($p=1$) XY-QAOA sabit açı transferinde $\Delta P_F \le 0$ (negatif veya nötr transfer) görülme olasılığı, arama uzayı fizibilite yoğunluğu $\phi_F = N_{\text{feas}} / N_{\text{onehot}} \le 0.015$ olan ultra-seyrek problemlerde, $\phi_F \ge 0.030$ olan ılımlı problemlere kıyasla istatistiksel olarak anlamlı biçimde daha yüksektir ($p < 0.05$)."*

### 1.3. Gerekli Yeni Deney
- Deterministik PRNG generator deneme tavanı $a_{\max} = 500$'e çıkarılarak, tam dengeli iki grup held-out fixture üretilecektir:
  - Grup A (Ultra-Seyrek, $\phi_F \le 0.015, N_{\text{feas}}=1$): 16 adet bağımsız fixture.
  - Grup B (Ilımlı, $\phi_F \ge 0.030, N_{\text{feas}} \ge 6$): 16 adet bağımsız fixture.
- Toplam 32 fixture üzerinde Task 29F sabit açıları ($\gamma=5\pi/8, \beta=15\pi/8, p=1$) ile izole SQLite bütçeli ideal statevector simülasyonu icra edilecektir (fixture başına tam 1 rezervasyon).

### 1.4. Klasik Karşılaştırma Yöntemi
- **CP-SAT ve DFS Backtracking:** İlk geçerli çözüme ulaşma süresi ve taranan dal/düğüm sayısı.
- **Randomized Search:** $K=4096, R=10$ çekiliş ile ilk başarı indeksi (time-to-first-solution).

### 1.5. Başarı / Başarısızlık Kriteri
- **Başarı Kriteri:** Grup A'da negatif transfer oranı $\ge \%25$ ($4/16$) iken, Grup B'de negatif transfer oranı $\le \%6.25$ ($1/16$) çıkarsa ve iki grup arasındaki negatif transfer oranı farkı Fisher Exact Test ile anlamlı bulunursa ($p < 0.05$), hipotez **DESTEKLENİR**.
- **Başarısızlık Kriteri:** Grup A'da negatif transfer gözlenmezse veya her iki grupta transfer başarı oranları farksız çıkarsa ($p \ge 0.05$), hipotez **REDDEDİLİR** (negatif transferin fizibilite yoğunluğundan bağımsız yerel kısıt simetrisi kaynaklı olduğu kabul edilir).

### 1.6. Tahmini Kaynak İhtiyacı
- 32 fixture $\times 1$ durum vektörü değerlendirmesi = 32 simülasyon.
- CPU süresi: $< 15$ saniye (x86_64, tek çekirdek).
- Bellek (Max RSS): $< 1024$ MiB.

---

## Öncelikli Araştırma Yönü 2: Çok Katmanlı ($p=2, 3$) QAOA Transfer Ölçeklenmesi ve Açı Konsantrasyonu

### 1.1. Arka Plan ve Gerekçe
Mevcut tüm deneyler en sığ derinlik olan $p=1$ ile yürütülmüştür. Literatürde QAOA derinliği arttıkça arama uzayındaki genlik yoğunlaşmasının iyileştiği, ancak parametre optimizasyonunun zorlaştığı bilinmektedir. $p \ge 2$ katmanlarında tek bir fixture üzerinde optimize edilen açıların held-out fixture'lara transfer edilebilirliği ve negatif transferi onarıp onarmadığı henüz test edilmemiştir.

### 1.2. Test Edilebilir Hipotez
> **Hipotez 2 (Çok Katmanlı Transfer Onarımı Hipotezi):**
> *"Devre derinliği $p=1$'den $p=2$ ve $p=3$'e çıkarıldığında, referans fixture üzerinde optimize edilen $(\vec{\gamma}, \vec{\beta})$ parametre vektörleri transfer edildiğinde, $p=1$'de negatif transfer gösteren `fixture_04` pozitif zenginleşmeye ($\Delta P_F > 0$) dönüşür ve 10 fixture'ın ortalama zenginleşme oranı $E[P_F / P_{\text{uniform}}]$ monoton olarak artar."*

### 1.3. Gerekli Yeni Deney
- `base` fixture'ı ($T=10$) üzerinde $p=2$ (4 parametre: $\gamma_1, \gamma_2, \beta_1, \beta_2$) ve $p=3$ (6 parametre) için global optimizasyon (örneğin Bayesian Optimization veya çoklu rastgele başlangıçlı Nelder-Mead) çalıştırılarak referans açı vektörleri dondurulacaktır.
- Dondurulan açılar Task 30B'nin mevcut 10 held-out fixture'ına aktarılacak ve $p=2, 3$ ideal statevector transfer simülasyonu icra edilecektir.

### 1.4. Klasik Karşılaştırma Yöntemi
- **DFS Backtracking ve CP-SAT:** Değişken ve kısıt yayılım derinliği ile QAOA katman derinliği ($p$) eşleştirmesi; katman başına eklenen kuantum kaynak maliyetine karşılık klasik arama maliyeti.

### 1.5. Başarı / Başarısızlık Kriteri
- **Başarı Kriteri:** $p=2$ veya $p=3$'te `fixture_04` için $\Delta P_F > 0$ olması VE 10 fixture'ın ortalama $\Delta P_F$ değerinin $p=1$'e göre istatistiksel olarak anlamlı biçimde artması ($\Delta \bar{P}_{F, p=2} \ge 1.5 \times \Delta \bar{P}_{F, p=1}$).
- **Başarısızlık Kriteri:** $p=2, 3$'te `fixture_04` negatif kalmaya devam ederse veya artan derinlikle birlikte açı konsantrasyonu bozulup held-out zenginleşme ortalaması düşerse, hipotez **REDDEDİLİR**.

### 1.6. Tahmini Kaynak İhtiyacı
- Optimizasyon bütçesi: `base` üzerinde $p=2$ için 200, $p=3$ için 500 durum vektörü değerlendirmesi.
- Transfer bütçesi: 10 fixture $\times 2$ derinlik = 20 değerlendirme.
- CPU süresi: $< 120$ saniye.
- Bellek: $< 1024$ MiB.

---

## Öncelikli Araştırma Yönü 3: Fiziksel Donanım Gürültüsü ve Kapı Bozulması Altında Transfer Direnci

### 1.1. Arka Plan ve Gerekçe
Task 29F–30D sonuçları gürültüsüz `IDEAL_STATEVECTOR` simülasyonlarına dayanmaktadır. Süperiletken kuantum donanımlarında iki-qubit kapı hataları ve dekoherans nedeniyle transfer edilen açıların ürettiği girişim deseni hızla bozulabilir. `fixture_01` ($+0.000818$) ve `fixture_08` ($+0.007771$) gibi zayıf pozitif transferlerin fiziksel gürültü altında korunup korunamayacağı bilinmemektedir.

### 1.2. Test Edilebilir Hipotez
> **Hipotez 3 (Gürültü Tabanı Altında Transfer Bozulması Hipotezi):**
> *"Gerçekçi süperiletken kuantum işlemci gürültü modeli (IBM Heron / `ibm_fez` kalibrasyon verisi) altında transpiled devre simülasyonu yapıldığında, ideal durumda zayıf transfer gösteren ($\Delta P_F < 0.02$) fixture'larda kuantum zenginleşmesi tamamen silinir ve gürültülü başarı olasılığı uniform tabanın altına düşer ($P_F(\text{noisy}) \le P_{\text{uniform}}$)."*

### 1.3. Gerekli Yeni Deney
- 10 dondurulmuş fixture devresi, dondurulmuş `ibm_fez` hedef topolojisine (156 qubit, CZ bazlı yerel kapılar) transpile edilecektir (`TRANSPILED_RESOURCE`).
- Qiskit Aer gürültü simülatörü kullanılarak, dondurulmuş Heron gürültü modeli altında her fixture için $R=10$ bağımsız tohum $\times 1024$ shot ($10.240$ shot/fixture) icra edilecektir (`NOISE_MODEL`).

### 1.4. Klasik Karşılaştırma Yöntemi
- **Greedy Heuristic ve Randomized Search:** Eşit duvar saati (wall-clock) süresi veya klasik örnekleme eşdeğerliğinde başarı oranları.

### 1.5. Başarı / Başarısızlık Kriteri
- **Başarı Kriteri:** Zayıf transferli fixture'larda (`fixture_01`, `fixture_08`) $P_F(\text{noisy}) \le P_{\text{uniform}}$ çıkması VE 10 fixture genelinde pozitif transfer sayısının 9'dan 4 veya daha aza düşmesi durumunda hipotez **DESTEKLENİR** (transferin gürültüye karşı kırılgan olduğu kanıtlanır).
- **Başarısızlık Kriteri:** Gürültüye rağmen $\ge 8$ fixture'da $\Delta P_F(\text{noisy}) > 0$ korunursa, hipotez **REDDEDİLİR** (sabit açılı transfer girişiminin gürültüye dirençli olduğu kabul edilir).

### 1.6. Tahmini Kaynak İhtiyacı
- 10 fixture $\times 10.240$ shot = $102.400$ Aer shot simülasyonu.
- CPU süresi: Yaklaşık 10–15 dakika.
- Bellek: $< 4096$ MiB.
- Gerçek QPU erişim maliyeti: $0$ (yerel kalibrasyonlu Aer simülatörü kullanılacaktır; gerçek QPU bütçesi harcanmayacaktır).
