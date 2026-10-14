# Task 29H — Fixed-Angle Held-Out Transfer Experiment

Evidence class: `IDEAL_STATEVECTOR`. Status: **CLOSED / VERIFIED**; research outcome: **TRANSFER OBSERVED (SYNTHETIC BENCHMARK ONLY)**.
Pre-registered parameter transfer: $p=1$, $\gamma=5\pi/8$, $\beta=15\pi/8$ (inherited strictly from Task 29F in-sample selection).

## A. Başlangıç Bütünlüğü

- Preflight HEAD: `fc9460ff72de51a8016f811a575ceef402c5ab22` (Task 29G-F2-R2 dondurma commiti).
- Branch: `main`, temiz çalışma ağacı.
- Kaynaklar: [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md).
- Manifest SHA-256: `f72e67c23b0831a06c5fcb026434c4e0316d1b08feadd121616f6b8abe41fa5a`.
- Fixture dosyaları:
  - `heldout_alpha`: dosya SHA-256 `77d75b4519afa1acae40f8a0bf00ab2a874dafcafdf64200ea289d4d25ae7680`, canonical SHA-256 `2aa3e35289aac66abe3240eb0414c1a1128744f4039758615e7980499a7dd419`.
  - `heldout_beta`: dosya SHA-256 `b7a86f2a53efbfa87857b6326d2b68aa990edea4e0cf90672908aa5acd3b9c40`, canonical SHA-256 `ad3a5d482c1cade7e97a8076a0372791a476ea03d95742011e6fed74b55d1d8d`.

## B. Bütçe ve Protokol

- Kalıcı SQLite bütçe mekanizması (`budget.py`) hesaplamadan önce `BEGIN IMMEDIATE` ile rezervasyonu commit etmiştir.
- Fixture başına izin verilen değerlendirme: **1**.
- Toplam bütçe tavanı: **2**.
- Harcanan bütçe: `heldout_alpha: 1/1`, `heldout_beta: 1/1` (toplam 2 değerlendirme).
- Açı taraması, optimizasyon, yeniden deneme veya parametre ayarı kesinlikle yapılmamıştır.

## C. Sonuçlar

### 1. `heldout_alpha` ($T=6$, $n=15$, gruplar `[7, 3, 2, 3]`):
- One-hot durum uzayı: **126**
- Exact oracle geçerli durum sayısı ($N_{\text{feas}}$): **1** (`SPARSE_UNIQUE_WITNESS`)
- Uniform baseline ($P_{\text{uniform}}$): $1 / 126 \approx \mathbf{0.00793651}$ (%0.7937)
- QAOA geçerli durum izdüşümü ($P_F(\text{QAOA})$): $\mathbf{0.07013464}$ (%7.0135)
- Zenginleşme farkı ($\Delta P_F$): $\mathbf{+0.06219814}$ (+6.22 yüzde puanı)
- Zenginleşme oranı (Enrichment ratio): $\mathbf{8.837\times}$
- Beklenen enerji ($\langle H_C \rangle$): $\mathbf{1.41365}$
- Durum vektörü normu: $1.000000000000$ (hata $< 10^{-14}$)
- One-hot dışı kaçak (Leakage): $2.82 \times 10^{-31}$
- Karar: **TRANSFER_OBSERVED**

### 2. `heldout_beta` ($T=5$, $r_4=1$, $n=15$, gruplar `[6, 3, 4, 2]`):
- One-hot durum uzayı: **144**
- Exact oracle geçerli durum sayısı ($N_{\text{feas}}$): **10** (`MODERATE_FEASIBLE`)
- Uniform baseline ($P_{\text{uniform}}$): $10 / 144 \approx \mathbf{0.06944444}$ (%6.9444)
- QAOA geçerli durum izdüşümü ($P_F(\text{QAOA})$): $\mathbf{0.25644299}$ (%25.6443)
- Zenginleşme farkı ($\Delta P_F$): $\mathbf{+0.18699854}$ (+18.70 yüzde puanı)
- Zenginleşme oranı (Enrichment ratio): $\mathbf{3.693\times}$
- Beklenen enerji ($\langle H_C \rangle$): $\mathbf{0.78041}$
- Durum vektörü normu: $1.000000000000$ (hata $< 10^{-14}$)
- One-hot dışı kaçak (Leakage): $1.02 \times 10^{-31}$
- Karar: **TRANSFER_OBSERVED**

## D. Matematiksel Doğrulama ve Çapraz Kontrol

- İki fixture için de tüm $2^{15} = 32.768$ bit-mask durumu üzerinde QUBO ve Ising enerjileri birebir eşleşmiştir ($\max |E_{\text{QUBO}} - E_{\text{Ising}}| = 0.0$).
- $E=0$ QUBO durum kümesi ile oracle geçerli çizelge kümesi tam küme eşitliği ($Z == F$) sağlamıştır; yanlış pozitif 0, yanlış negatif 0'dır.
- Qiskit `Statevector` devresi ile bağımsız NumPy açık XY rotasyonları (`independent_selected`) $10^{-12}$ toleransında birebir doğrulanmıştır.

## E. Kaynak ve Telemetri

- Tavanlar: RSS $\le 1024$ MiB, Wall-time $\le 30.0$ s.
- Fiili ölçümler:
  - `heldout_alpha`: evrim süresi $0.0061$ s, toplam fixture süresi $0.4188$ s, peak RSS $403.704$ KiB.
  - `heldout_beta`: evrim süresi $0.0053$ s, toplam fixture süresi $0.3830$ s, peak RSS $403.704$ KiB.
  - Toplam deney süresi: $0.8086$ s (< 30s tavanı).
- `result.json` SHA-256: `e6ee2f45a07de6bd9cffd8f63e0ec7f1c615cd6d836a5d4ed9c5528bbd7b906b`.

## F. Sınırlar ve Bilimsel Çıkarım

Bu deney salt ideal durum vektörü simülasyonudur (`IDEAL_STATEVECTOR`). Gürültü modeli, kuantum donanımı (QPU), transpiled kaynak analizi veya evrensel istatistiksel genelleme iddiası taşımaz. Gözlenen zenginleşme ($\Delta P_F > 0$) yalnızca Task 29F'den devralınan sabit açının bu iki sentetik held-out test örneğinde uniform tabana kıyasla pozitif aktarıldığını gösterir.
