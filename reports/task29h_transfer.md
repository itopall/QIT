# QIT — Task 29H: Fixed-Angle Held-Out Transfer Experiment Raporu

**GÖREV TÜRÜ:** KONTROLLÜ İDEAL STATEVECTOR TRANSFER DENEYİ<br>
**KANIT SINIFI:** `IDEAL_STATEVECTOR`<br>
**CANONICAL STATE:** QIT Platform Bootstrap (Milestone M1 & M2 CLOSED; Task 29A–29G CLOSED)<br>
**TARİH:** 2026-10-14<br>
**FINAL VERDICT:** **TRANSFER OBSERVED (SYNTHETIC BENCHMARK ONLY)**

---

### A. Başlangıç Bütünlüğü

1. **Git ve Çalışma Ağacı:**
   - Aktif dal: `main`
   - Başlangıç `HEAD`: `fc9460ff72de51a8016f811a575ceef402c5ab22` (Task 29G-F2-R2 dondurma commiti ile birebir eşleşti).
   - `origin/main` durumu: `4b04ffa3dc87b541837a79d2bde4d7213fb3747d` (3 commit geride: [`2d8a15f`](file:///home/vest/QIT/reports/task29d_closure.md), [`bcc43ec`](file:///home/vest/QIT/reports/task29f_closure.md) ve [`fc9460f`](file:///home/vest/QIT/fixtures/task29h/sha256.json)).
   - Çalışma ağacı: Görev başlangıcında tamamen temizdir (`nothing to commit, working tree clean`).
2. **Kanonik Durum ve Kısıtlar:**
   - [`sources/AGENTS.md:12-16`](file:///home/vest/QIT/sources/AGENTS.md#L12-L16) gereği kuantum avantajı/üstünlüğü varsayılmamış, kanıt sınıfları kesinlikle ayrık tutulmuştur.
   - [`sources/PROJECT_STATE.md:9-15`](file:///home/vest/QIT/sources/PROJECT_STATE.md#L9-L15) incelendi: Task 29A–29G kapalıdır.
   - Hiçbir üretim kodu veya mevcut Task 28A fixture'ı değiştirilmemiştir.

---

### B. Freeze Hash Doğrulaması

[`fixtures/task29h/sha256.json`](file:///home/vest/QIT/fixtures/task29h/sha256.json) manifestindeki tüm SHA-256 özetleri fiziksel dosyalar ve kanonik serileştirme üzerinden bağımsız olarak doğrulanmıştır:

- **Manifest SHA-256:** `f72e67c23b0831a06c5fcb026434c4e0316d1b08feadd121616f6b8abe41fa5a`
- **`heldout_alpha`:**
  - Dosya SHA-256: `77d75b4519afa1acae40f8a0bf00ab2a874dafcafdf64200ea289d4d25ae7680` (**MATCH**)
  - Kanonik SHA-256: `2aa3e35289aac66abe3240eb0414c1a1128744f4039758615e7980499a7dd419` (**MATCH**)
- **`heldout_beta`:**
  - Dosya SHA-256: `b7a86f2a53efbfa87857b6326d2b68aa990edea4e0cf90672908aa5acd3b9c40` (**MATCH**)
  - Kanonik SHA-256: `ad3a5d482c1cade7e97a8076a0372791a476ea03d95742011e6fed74b55d1d8d` (**MATCH**)

---

### C. Bütçe Rezervasyonları

Kalıcı SQLite bütçe sayacı ([`experiments/task29h/budget.py`](file:///home/vest/QIT/experiments/task29h/budget.py)) ile:
- `heldout_alpha`: İzin verilen limit = 1, harcanan = 1/1.
- `heldout_beta`: İzin verilen limit = 1, harcanan = 1/1.
- Toplam değerlendirme bütçesi: **2/2** tamamlanmıştır.
- Her iki rezervasyon da statevector evrimi hesaplanmadan önce `BEGIN IMMEDIATE` ile diskteki `budget.sqlite3` veri tabanına commit edilmiştir.
- Başarısız deneme olmamıştır; açı optimizasyonu, yeniden deneme veya parametre taraması kesinlikle yapılmamıştır.

---

### D. İki Fixture'ın Sonuçları

Dondurulmuş Task 29F sabit açıları ($\gamma = 5\pi/8$, $\beta = 15\pi/8$, $p=1$) ile elde edilen ölçüm sonuçları:

| Metrik | `heldout_alpha` ($T=6$) | `heldout_beta` ($T=5, r_4=1$) |
| :--- | :---: | :---: |
| **Qubit Sayısı ($n$)** | 15 | 15 |
| **Mixer Grupları** | `[7, 3, 2, 3]` (4 halka, 14 kenar) | `[6, 3, 4, 2]` (4 halka, 14 kenar) |
| **One-Hot Durum Sayısı** | 126 | 144 |
| **Exact Oracle Çözüm Sayısı ($N_{\text{feas}}$)** | 1 (`SPARSE_UNIQUE_WITNESS`) | 10 (`MODERATE_FEASIBLE`) |
| **Uniform Baseline ($P_{\text{uniform}}$)** | **%0.7937** ($0.00793651$) | **%6.9444** ($0.06944444$) |
| **QAOA Başarı Olasılığı ($P_F(\text{QAOA})$)** | **%7.0135** ($0.07013464$) | **%25.6443** ($0.25644299$) |
| **Zenginleşme Farkı ($\Delta P_F$)** | **+0.06219814** (+6.22 puan) | **+0.18699854** (+18.70 puan) |
| **Zenginleşme Oranı ($P_F / P_{\text{uniform}}$)** | **8.837×** | **3.693×** |
| **Beklenen Enerji ($\langle H_C \rangle$)** | 1.41365 | 0.78041 |
| **Kuantum Normu** | 1.000000000000 | 1.000000000000 |
| **One-Hot Kaçak (Leakage)** | $2.82 \times 10^{-31}$ | $1.02 \times 10^{-31}$ |
| **Transfer Kararı** | **TRANSFER_OBSERVED** | **TRANSFER_OBSERVED** |

---

### E. Uniform Baseline Karşılaştırması

1. **`heldout_alpha` (Seyrek Tekil Çözüm Rejimi):**
   - $P_{\text{uniform}} = 1 / 126 \approx 0.007937$ (%0.79).
   - $P_F(\text{QAOA}) = 0.070135$ (%7.01).
   - Sabit açılı QAOA, tek geçerli çizelgenin genliğini uniform rastgele seçime kıyasla **8.84 kat** artırmıştır ($\Delta P_F = +0.0622 > 0$).
2. **`heldout_beta` (Ilımlı Çoklu-Çözüm Rejimi):**
   - $P_{\text{uniform}} = 10 / 144 \approx 0.069444$ (%6.94).
   - $P_F(\text{QAOA}) = 0.256443$ (%25.64).
   - Sabit açılı QAOA, geçerli çizelge alt uzayının izdüşümünü uniform seçime kıyasla **3.69 kat** zenginleştirmiştir ($\Delta P_F = +0.1870 > 0$).

Her iki held-out fixture üzerinde de başarı ölçütü ($\Delta P_F > 0$) karşılanmıştır.

---

### F. Norm, Leakage, Enerji ve Oracle Eşdeğerliği

1. **Norm Korunumu:**
   - `heldout_alpha`: $\|\|\psi\|\| = 0.9999999999999915$ (Norm hatası $< 10^{-14}$).
   - `heldout_beta`: $\|\|\psi\|\| = 0.9999999999999937$ (Norm hatası $< 10^{-14}$).
2. **Kaçak Oranı (Leakage):**
   - One-hot dışındaki durumların toplam olasılık ağırlığı:
     - `heldout_alpha`: $2.82 \times 10^{-31} \approx 0$.
     - `heldout_beta`: $1.02 \times 10^{-31} \approx 0$.
   - XY ring mixer'ın Hamming ağırlığını ve one-hot alt uzayını %100 koruduğu kanıtlanmıştır.
3. **Beklenen Enerji Tutarlılığı:**
   - `heldout_alpha`: $\langle H_C \rangle = 1.41365$ ($P_F = 7.01\%$, geçersiz one-hot durumların enerjisi $E \in \{1, 2\}$).
   - `heldout_beta`: $\langle H_C \rangle = 0.78041$ ($P_F = 25.64\%$, $E=0$ durumu baskınlaşmıştır).
4. **Oracle Küme Eşitliği:**
   - Her iki fixture için de tüm 32.768 durumda $E_{\text{QUBO}}(x) = E_{\text{Ising}}(x)$ özdeşliği ($0.0$ farkla) ve sıfır enerjili durum kümesi ile oracle çözüm kümesi arasında $Z == F$ tam küme eşitliği doğrulanmıştır (0 false positive, 0 false negative).
5. **Bağımsız NumPy Çapraz Doğrulaması:**
   - [`experiments/task29f/run.py:48-64`](file:///home/vest/QIT/experiments/task29f/run.py#L48-L64) `independent_selected` ile bağımsız hesaplanan durum vektörü ile Qiskit devresi arasında maksimum mutlak fark $< 10^{-12}$'dir.

---

### G. Kaynak Ölçümleri

- **Önceden Kayıtlı Tavanlar:** Max RSS $\le 1024$ MiB, Max Wall-time $\le 30.0$ s / fixture.
- **Fiili Ölçümler:**
  - `heldout_alpha`:
    - Saf statevector evrim süresi: **0.0061 saniye**.
    - Toplam fixture hazırlık ve doğrulama süresi: **0.4188 saniye**.
    - Pik süreç RSS: **403.704 KiB** (~394 MiB).
  - `heldout_beta`:
    - Saf statevector evrim süresi: **0.0053 saniye**.
    - Toplam fixture hazırlık ve doğrulama süresi: **0.3830 saniye**.
    - Pik süreç RSS: **403.704 KiB** (~394 MiB).
  - Toplam deney süresi: **0.8086 saniye** (30 saniye tavanının oldukça altında).
  - Statevector veri boyutu alt sınırı: $2^{15} \times 16 \text{ bayt} = \mathbf{512.0 \text{ KiB}}$.

---

### H. Dosyalar ve SHA-256

Görev kapsamında yalnızca izin verilen konumlarda dosyalar oluşturulmuştur:

- [`experiments/task29h/budget.py`](file:///home/vest/QIT/experiments/task29h/budget.py) (Kalıcı SQLite bütçe yöneticisi).
- [`experiments/task29h/run.py`](file:///home/vest/QIT/experiments/task29h/run.py) (Deney yürütücü ve doğrulama motoru).
- [`experiments/task29h/result.json`](file:///home/vest/QIT/experiments/task29h/result.json) (Ham deney sonuçları).
  - SHA-256: `e6ee2f45a07de6bd9cffd8f63e0ec7f1c615cd6d836a5d4ed9c5528bbd7b906b`
- [`experiments/task29h/budget.sqlite3`](file:///home/vest/QIT/experiments/task29h/budget.sqlite3) (Kalıcı sayaç veri tabanı).
- [`experiments/task29h/test_budget.py`](file:///home/vest/QIT/experiments/task29h/test_budget.py) (Bütçe tavan testleri, 2/2 PASS).
- [`experiments/task29h/test_result.py`](file:///home/vest/QIT/experiments/task29h/test_result.py) (Sonuç ve invaryant testleri, 2/2 PASS).
- [`experiments/task29h/README.md`](file:///home/vest/QIT/experiments/task29h/README.md) (Deney dokümantasyonu).
- [`reports/task29h_transfer.md`](file:///home/vest/QIT/reports/task29h_transfer.md) (Bu doğrulama ve sonuç raporu).

---

### I. Protokol Sapmaları

- **HİÇBİR PROTOKOL SAPMASI YOKTUR.**
- Bütçe harcaması tam olarak planlandığı gibi 1+1 = 2 değerlendirmedir.
- Başarısız deneme veya log kaybı yaşanmamıştır.
- Parametre taraması yapılmamıştır.

---

### J. Bilimsel Değerlendirme ve Sınırlar

1. **Transfer Bulgusu:**
   - Task 29F'de `base` ($T=10$) örneği üzerinde seçilen $(\gamma=5\pi/8, \beta=15\pi/8)$ parametreleri, daha önce görülmemiş iki bağımsız held-out fixture'a aktarıldığında her iki örnekte de pozitif zenginleşme sağlamıştır:
     - `heldout_alpha`: $\Delta P_F = +6.22\%$ ($8.84\times$ zenginleşme)
     - `heldout_beta`: $\Delta P_F = +18.70\%$ ($3.69\times$ zenginleşme)
2. **Açık Sınırlar:**
   - Bu sonuç yalnızca iki kontrollü sentetik held-out test örneğindeki yerel ideal durum vektörü simülasyonunu (`IDEAL_STATEVECTOR`) kapsamaktadır.
   - Bu bulgu genel bir kuantum avantajı, donanım/QPU başarısı, gürültü direnci, hızlanma (speedup) veya evrensel bir çizelgeleme başarısı iddiası **değildir**.
   - Her iki fixture da aynı deterministik paralel makine çizelgeleme kural ailesine aittir; evrensel bir rassal dağılım genellemesi sayılamaz.

---

### K. FINAL VERDICT

**TRANSFER OBSERVED (SYNTHETIC BENCHMARK ONLY)**

Task 29H sabit açılı transfer deneyi sıfır protokol sapmasıyla tamamlanmış; iki dondurulmuş held-out fixture üzerinde uniform tabana kıyasla pozitif zenginleşme ($\Delta P_F > 0$) gözlenmiş ve kanıt paketi eksiksiz olarak üretilmiştir.

---

### L. Git Durumu

**UNCOMMITTED / NOT PUSHED**
- Talimat gereği otomatik commit atılmamış, insan incelemesi için durulmuştur.
- Aktif dal: `main`, HEAD: `fc9460ff72de51a8016f811a575ceef402c5ab22`.
- `origin/main` farkı: 3 commit ileride (`fc9460f`).
- Uzak sunucuya (origin) **HİÇBİR PUSH YAPILMAMIŞTIR**.
- Oluşturulan dosyalar çalışma ağacında incelemeye hazırdır (`untracked: experiments/task29h/, reports/task29h_transfer.md`).
