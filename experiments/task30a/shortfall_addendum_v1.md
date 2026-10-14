# QIT — Task 30: Shortfall Protocol Decision Addendum (v1)

**Belge Türü:** Metodolojik Karar Eki (Protocol Decision Addendum)
**Sürüm:** `v1.0.0-addendum`
**Tarih:** 2026-10-14
**Referans Protokol:** `experiments/task30a/protocol.md` (Sürüm `v1.0.0-canonical`)
**Protokol SHA-256:** `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4`
**Temel Commit:** `065cf911d10ad75bcfd42f893d2a3ec682fa871a`
**Kapsam:** Task 30B Eksik Kota (Shortfall) Sonrası Sınırlı Keşifsel Kıyaslama Çerçevesi

---

## 1. Amaç ve Hukuki Statü

Bu karar eki, Task 30B'de dondurulan 10 fixture, 385 audit kaydı ve Katman 1'deki 2 adet eksik kota (`SHORTFALL_REPORTED`) bulgusu doğrultusunda, orijinal protokolün bütünlüğünü bozmadan sonraki aşamaların sınırlarını belirler.

1. **Orijinal Protokol Değişmezliği:** `experiments/task30a/protocol.md` metni ve SHA-256 özeti kesinlikle değiştirilmemiştir; bağlayıcılığını korur.
2. **12 Fixture Hedefi Karşılanmamıştır:** Dondurulmuş deterministik PRNG sözleşmesi altında 100 deneme tavanı içinde Slot 2 ve Slot 3'te $N_{\text{feas}}=1$ örneği bulunamamıştır.
3. **Eksik Temsil Beyanı:** Katman 1 (Ultra-Seyrek) hedeflenen 4 adet yerine yalnızca 2 adet (`fixture_01`, `fixture_04`) üretilebilmiştir. Bu yapısal eksiklik tüm downstream raporlarda açıkça beyan edilecektir.

---

## 2. Metodolojik Kararlar ve Sınırlar

1. **Yalnızca Dondurulmuş 10 Fixture:** Kıyaslama yalnızca `fixtures/task30b/` altında dondurulan 10 adet fixture (`fixture_01`, `fixture_04`–`fixture_12`) üzerinde yürütülecektir.
2. **Yeniden Örnekleme ve Taramama Yasağı:** Kota doldurmak amacıyla yeni seed aranmayacak, deneme sayısı artırılmayacak ve ek fixture üretilmeyecektir.
3. **Analiz Statüsü (EXPLORATORY / LIMITED-SCOPE):** Yürütülecek analizler önceden kayıtlı 12 fixture'lık birincil doğrulayıcı analiz (confirmatory analysis) olarak değil, **"Sınırlı Kapsamlı Keşifsel Kıyaslama" (Exploratory / Limited-Scope Benchmark)** olarak etiketlenecektir.
4. **Negatif Sonuçların Birinci Sınıflığı:** Klasik çözücülerin QAOA'yı geçtiği veya QAOA zenginleşmesinin sıfır/negatif olduğu tüm durumlar sansürsüz biçimde raporlanacaktır.
5. **Kuantum Avantajı İddiası Yoktur:** İdeal statevector simülasyonları klasik CPU üzerinde gerçekleştirilen matris cebiridir; gerçek donanım (QPU), gürültü direnci veya kuantum hızlanması (speedup) kanıtı sayılamaz.
6. **Açı ve Parametre Kilidi:** QAOA açıları Task 29F'den devralınan $(\gamma=5\pi/8, \beta=15\pi/8, p=1)$ değerlerinde sabit kalacaktır. Açı optimizasyonu veya parametre taraması yapılmayacaktır.
7. **Değerlendirme Bütçesi:** QAOA değerlendirme bütçesi fixture başına kesinlikle en fazla **1** olacaktır. Rezervasyonlar fail-closed SQLite bütçe kütüğüne önceden commit edilecektir.
8. **Geçmiş Kanıt Dokunulmazlığı:** Task 29H ve önceki araştırma adımlarının kanıt kütükleri (`experiments/task29h/`) kesinlikle değiştirilmeyecektir.
9. **Görev Ayrılığı:** Klasik çözücü uygulamaları ile QAOA kuantum simülasyonları bağımsız ve ayrı görevler olarak icra edilecektir.

---

## 3. Yetkilendirme Kapıları

- **Task 30C (Klasik Çözücü Kıyaslama Uygulaması):** **AUTHORIZED**.
  - 10 dondurulmuş fixture üzerinde CP-SAT (`ortools 9.15.6755`), DFS, Greedy ve Randomized Search algoritmalarının ortak semantikle uygulanması ve bağımsız oracle ile doğrulanması yetkilendirilmiştir.
  - QAOA çalıştırılması kesinlikle yasaktır.
- **Task 30D (QAOA Statevector Transfer Deneyi):** **NOT AUTHORIZED**.
  - Task 30C kabul edilip raporu dondurulmadan Task 30D açılamaz.
- **Task 30E (Karşılaştırmalı Sentez ve Nihai Rapor):** **NOT AUTHORIZED**.
  - Task 30C ve Task 30D kapanışları gerçekleşmeden yetkilendirilemez.
