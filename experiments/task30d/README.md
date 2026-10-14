# Task 30D: Controlled Ideal QAOA Transfer Report

**Status:** `ACCEPTED / CLOSED`
**Evidence Class:** `IDEAL_STATEVECTOR`
**Scope:** `EXPLORATORY / LIMITED-SCOPE BENCHMARK`
**Date:** 2026-10-15
**Python:** 3.10.12 (Linux x86_64)
**Qiskit:** 2.5.2

---

## 1. Provenance & Protocol Hashes

Bu deney, Task 30A protokolü ve karar eklerine %100 uyumlu olarak, Task 30B'de dondurulan 10 fixture üzerinde sabit açılı ideal QAOA transferini test etmiştir:

| Belge | Dosya Yolu | SHA-256 Özeti |
| :--- | :--- | :--- |
| **Referans Protokol** | `experiments/task30a/protocol.md` | `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4` |
| **Shortfall Karar Eki** | `experiments/task30a/shortfall_addendum_v1.md` | `18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f` |
| **Randomized Search Eki** | `experiments/task30a/randomized_search_addendum_v1.md` | `2798981c54afcfd651b865f4dc4a0c25196e1ef418fa60fd1a7055b27225239d` |
| **Yapılandırma** | `experiments/task30d/transfer_config.json` | Doğrulandı |
| **Sonuç Kütüğü** | `experiments/task30d/transfer_results.json` | Doğrulandı |

---

## 2. Sabit QAOA Devre ve Parametre Sözleşmesi

Task 29F parametre optimizasyonu ve Task 29H sentetik transferinde doğrulanmış sabit açı ve devre mimarisi held-out 10 fixture üzerine doğrudan transfer edilmiştir:

- **Derinlik:** $p = 1$
- **Faz Açısı:** $\gamma = \frac{5\pi}{8} \approx 1.963495\text{ rad}$
- **Mikser Açısı:** $\beta = \frac{15\pi}{8} \approx 5.890486\text{ rad}$
- **Başlangıç Durumu:** Her iş $j \in J$'nin aday grubu için uniform $W_n$ durumu üretilerek $\bigotimes_j |W_{n_j}\rangle$ tensor çarpımı oluşturulmuştur. Başlangıç durumu one-hot altuzayında tam uniform süperpozisyondur (kaçak $\le 10^{-30}$).
- **Mikser:** One-hot altuzayını koruyan halka (ring) topolojili XY mikseri: $\prod_{(i,j) \in E} R_{xx}(\beta)_{ij} R_{yy}(\beta)_{ij}$.
- **Maliyet Hamiltonyeni:** Kanonik QUBO/Ising matrisi $H_C$.
- **Parametre Kilidi:** Açı optimizasyonu, parametre taraması veya yeniden tohumlama kesinlikle yapılmamıştır.

---

## 3. Bütçe ve İzolasyon Muhasebesi

- **İzole SQLite Kütüğü:** `experiments/task30d/budget.sqlite3` dosyası üzerinden fail-closed rezervasyon mekanizması işletilmiştir.
- **Fail-Closed Rezervasyon:** Her fixture için değerlendirme rezervasyonu diskte atomik olarak `used = used + 1` ile commit edildikten sonra durum vektörü simülasyonu başlatılmıştır.
- **Tüketim Muhasebesi:** 10 fixture'ın tamamı için tam olarak **1 / 1** bütçe harcanmıştır (Toplam $10$ değerlendirme). Tekrar deneme (retry) veya bütçe aşımı $0$'dır.
- **Tekrar Deneme Engeli:** Bütçe dolduktan sonra yapılacak çağrılar `TransferBudgetExceeded` hatası ile kilitlenmektedir.
- **Task 29H İzolasyonu:** `experiments/task29h/budget.sqlite3` dosyası $2/2$ durumunu eksiksiz korumuş, hiçbir mutasyona uğramamıştır.

---

## 4. 10 Fixture Sonuç Tablosu

| Fixture ID | Slot / Katman | $T$ | Qubit ($n$) | $N_{\text{onehot}}$ | $N_{\text{feas}}$ | Exact $P_{\text{uniform}}$ | İdeal QAOA $P_F$ | Fark $\Delta P_F$ | İşaret | Zenginleşme ($P_F / P_{\text{unif}}$) | Simülasyon Süresi |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixture_01` | S01 / T1 | 6 | 15 | 112 | 1 | 0.008929 | 0.009747 | +0.000818 | **POZİTİF** | $1.092\times$ | 0.006 s |
| `fixture_04` | S04 / T1 | 5 | 13 | 75 | 1 | 0.013333 | 0.009862 | -0.003471 | **NEGATİF** | $0.740\times$ | 0.002 s |
| `fixture_05` | S05 / T2 | 6 | 15 | 125 | 4 | 0.032000 | 0.067789 | +0.035789 | **POZİTİF** | $2.118\times$ | 0.007 s |
| `fixture_06` | S06 / T2 | 5 | 11 | 40 | 4 | 0.100000 | 0.299635 | +0.199635 | **POZİTİF** | $2.996\times$ | 0.001 s |
| `fixture_07` | S07 / T2 | 6 | 11 | 36 | 3 | 0.083333 | 0.164235 | +0.080901 | **POZİTİF** | $1.971\times$ | 0.001 s |
| `fixture_08` | S08 / T2 | 5 | 14 | 90 | 2 | 0.022222 | 0.029994 | +0.007771 | **POZİTİF** | $1.350\times$ | 0.004 s |
| `fixture_09` | S09 / T3 | 5 | 18 | 192 | 14 | 0.072917 | 0.176446 | +0.103529 | **POZİTİF** | $2.420\times$ | 0.211 s |
| `fixture_10` | S10 / T3 | 7 | 10 | 30 | 9 | 0.300000 | 0.663625 | +0.363625 | **POZİTİF** | $2.212\times$ | 0.003 s |
| `fixture_11` | S11 / T3 | 5 | 13 | 80 | 6 | 0.075000 | 0.160158 | +0.085158 | **POZİTİF** | $2.135\times$ | 0.002 s |
| `fixture_12` | S12 / T3 | 8 | 16 | 140 | 11 | 0.078571 | 0.176804 | +0.098232 | **POZİTİF** | $2.250\times$ | 0.010 s |

---

## 5. Bağımsız Doğrulama ve Matematiksel Bütünlük

Tek değerlendirme bütçesi sınırları dahilinde, her fixture için aşağıdaki kontroller tamamlanmıştır:
1. **Norm Korunumu:** 10 fixture'ın tamamında durum vektörü normu $1.0000000000 \pm 10^{-14}$ mertebesinde korunmuştur ($|\|v\| - 1| \le 10^{-10}$ şartı PASS).
2. **One-Hot Kaçak Denetimi:** One-hot atama altuzayı dışındaki durumların genlik toplamı $\le 10^{-16}$ olup kaçak sıfırdır ($\le 10^{-12}$ şartı PASS).
3. **Qiskit vs. Bağımsız NumPy Ayrışması:** Qiskit Statevector simülasyonu ile bağımsız NumPy matris cebiri karşılaştırılmış; maksimum genlik sapması $< 10^{-14}$ olarak ölçülmüştür ($< 10^{-12}$ tolerans şartı PASS).
4. **QUBO ve Ising Eşdeğerliği:** 10 fixture'ın tümünde QUBO sıfır-enerji durumları bağımsız oracle geçerli durum kümesiyle birebir eşleşmiştir (0 False Positive, 0 False Negative).

---

## 6. Pozitif ve Negatif Transfer Bulguları

- **Pozitif Transfer (9 Fixture):** 9 fixture'da QAOA durum vektörü, geçerli çizelgeler üzerinde uniform dağılıma kıyasla belirgin olasılık yoğunlaşması (enrichment) sağlamıştır ($\Delta P_F > 0$). En yüksek zenginleşme $2.996\times$ ile `fixture_06`'da, en yüksek mutlak artış $+0.3636$ ile `fixture_10`'da görülmüştür.
- **Negatif Transfer (1 Fixture):** Katman 1'deki ultra-seyrek $N_{\text{feas}}=1$ fixture'ı olan `fixture_04`'te QAOA olasılığı uniform tabanın altına düşmüştür:
  $$P_F = 0.009862 < P_{\text{uniform}} = 0.013333 \quad (\Delta P_F = -0.003471, \ 0.740\times)$$
  Bu sonuç dondurulan sabit açıların her kombinatoryal yapıda zenginleşme garantisi taşımadığını gösteren birinci sınıf bir negatif bilimsel bulgudur; sansürlenmeden kayda geçirilmiştir.

---

## 7. Raporlama ve Önceki Bulguların Düzeltilmesi

1. **CP-SAT Modeli Doğrulaması:** CP-SAT çözücüsü makespan minimizasyonu değil, saf $C_{\max} \le T$ fizibilite kısıtını çözmektedir. OR-Tools CP-SAT bir amaç fonksiyonu tanımlanmadığında herhangi bir geçerli çizelgeyi `OPTIMAL` olarak etiketlemektedir.
2. **`fixture_01` Güven Aralığı Düzeltmesi:** Task 30C raporunda yer alan *"bütün fixture'larda $P_{\text{uniform}}$ %95 t-aralığının içindedir"* ifadesi `fixture_01` için düzeltilmiştir. $P_{\text{uniform}} = 0.008929$, sonlu $R=10$ tekrar varyansı nedeniyle $[0.009094, 0.012049]$ aralığının hemen altında ($1.65 \times 10^{-4}$ farkla) yer almıştır. Kodda herhangi bir hesaplama veya örnekleme hatası bulunmamaktadır.
3. **Ham Durum Vektörleri:** 18 qubitlik $262.144$ karmaşık sayı dizileri depo boyutunu korumak amacıyla diske yazılmamış; skalar özetler ve bağımsız doğrulama metrikleri korunmuştur (Task 29H ile aynı kanonik saklama sınırı).

---

## 8. Bilimsel Sınırlamalar

1. **Keşifsel Kapsam (EXPLORATORY / LIMITED-SCOPE):** Bu benchmark, Katman 1'deki shortfall nedeniyle 10 fixture ile sınırlı keşifsel bir kıyaslamadır.
2. **Kuantum Avantajı veya Hızlanması İddiası Yoktur:** İdeal statevector simülasyonları klasik CPU üzerinde çalışan matris cebiridir; gerçek kuantum işlemci (QPU), gürültü direnci veya kuantum hızlanması (speedup) kanıtı değildir.
3. **CPU Simülasyon Süreleri:** CPU simülasyon süreleri (0.001s – 0.211s) klasik çözücülere (CP-SAT, DFS, Greedy) karşı hesaplama hızlanması olarak kıyaslanamaz.
