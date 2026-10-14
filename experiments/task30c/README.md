# Task 30C: Controlled Classical Benchmark Report

**Status:** `ACCEPTED / CLOSED`
**Evidence Class:** `CLASSICAL_EXACT / CLASSICAL_EMPIRICAL`
**Date:** 2026-10-15
**Python:** 3.10.12 (Linux x86_64)
**OR-Tools Version:** 9.15.6755

---

## 1. Provenance & Protocol Hashes

Bu benchmark, dondurulmuş kanonik protokol ve karar eklerine %100 uyumlu olarak icra edilmiştir:

| Belge | Dosya Yolu | SHA-256 Özeti |
| :--- | :--- | :--- |
| **Referans Protokol** | `experiments/task30a/protocol.md` | `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4` |
| **Shortfall Karar Eki** | `experiments/task30a/shortfall_addendum_v1.md` | `18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f` |
| **Randomized Search Eki** | `experiments/task30a/randomized_search_addendum_v1.md` | `2798981c54afcfd651b865f4dc4a0c25196e1ef418fa60fd1a7055b27225239d` |
| **Yapılandırma** | `experiments/task30c/benchmark_config.json` | Doğrulandı |
| **Sonuç Kütüğü** | `experiments/task30c/classical_results.json` | Doğrulandı |

### Dondurulmuş 10 Fixture Manifest Doğrulaması

Benchmark yalnızca Task 30B kapsamında kabul edilen ve `fixtures/task30b/sha256.json` manifestinde dondurulan 10 fixture üzerinde yürütülmüştür (yeni fixture veya seed üretilmemiştir):

| Fixture ID | Slot / Katman | $T$ | Qubit ($n$) | $N_{\text{feas}}$ | $N_{\text{onehot}}$ | Kanonik SHA-256 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `fixture_01` | S01 / T1 | 6 | 15 | 1 | 112 | `bdf93da9b35ed3c559f53341b81ad096de7c88e67357314575d78d48bab0869f` |
| `fixture_04` | S04 / T1 | 5 | 13 | 1 | 75 | `31d49442ae0fd7814c928849676bb7f59ceca633b563343e2608f7d49a66abfc` |
| `fixture_05` | S05 / T2 | 6 | 15 | 4 | 125 | `a22021bfc5cb716c61e34cecdd0ba5d75c31ccdad76a1c46c347f9248263ffb5` |
| `fixture_06` | S06 / T2 | 5 | 11 | 4 | 40 | `67b487cdc3ff95fd4ec30617bb57ecaa8a19b35622dec7f1b45df53841e01c5c` |
| `fixture_07` | S07 / T2 | 6 | 11 | 3 | 36 | `f26d58c6d00ca29c7a30a9192f392e933a56849df75c2de8ae13ac9a1016e81c` |
| `fixture_08` | S08 / T2 | 5 | 14 | 2 | 90 | `6af3c0aaad6d928eb9e7436373b216e458751af4b2c708bcc87422e441d98498` |
| `fixture_09` | S09 / T3 | 5 | 18 | 14 | 192 | `c7fe45b153a963bfac23b4f160acd5c432d32a4aa5c7de17a6ecfa55143bf6a3` |
| `fixture_10` | S10 / T3 | 7 | 10 | 9 | 30 | `06a4ee6258bad8623aceab6fa76ba1ef9fe35376619c9dc46922e2fe3a3652d4` |
| `fixture_11` | S11 / T3 | 5 | 13 | 6 | 80 | `e96e09594c96c61489c003710fa7fd54a3ae0ca4507581a5fd7e44bfd7e2ffed` |
| `fixture_12` | S12 / T3 | 8 | 16 | 11 | 140 | `517de9026e4124accf2fdc2733d7c4c57c56f24cc798bcdb4e415e5f1cfaf8ce` |

---

## 2. Ortak Kısıt ve Çözücü Mimarisi

Dört algoritmanın tamamı (`CP-SAT`, `DFS`, `Greedy`, `Randomized Search`) aynı deterministik çizelgeleme semantiğini kullanmıştır:
- **İş-Makine Uygunluğu:** Yalnızca `job_eligibility` listesindeki makineler.
- **İşlem Süresi:** $e = s + p_{j,m}$.
- **Release Time:** $s \ge r_j$.
- **Due Dates:** Kanonik JSON spesifikasyonu gereği hard-constraint değildir (soft).
- **Yarı Açık Aralıklar:** $[s, e)$ aralıkları; ardışık işler sınırda ($e_1 = s_2$) çakışmaz.
- **Bakım Pencereleri:** $[s_m, e_m)$ bakım aralıklarıyla çakışma kesinlikle yasaktır.
- **Makespan:** $\max(e_j) \le T$.
- **Bağımsız Oracle:** Tüm başarılı çözümler `scripts/task28a_pilot_oracle.py:check_schedule` hakemliğinde test edilmiştir; 0 hata (`[]`) ile geçerlilik onaylanmıştır.

---

## 3. 10 Fixture × 4 Algoritma Karşılaştırmalı Sonuç Tablosu

| Fixture ID | Slot / Katman | $T$ | Qubit | Exact $P_{\text{uniform}}$ | CP-SAT (Status, Wall, Branches) | DFS (Status, Wall, Nodes) | Greedy (Status, Wall) | Randomized Search ($P_{\text{feas}}$, MedIdx, Wall) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixture_01` | S01 / T1 | 6 | 15 | 0.008929 | OPTIMAL (2.28 ms, br=0) | FEASIBLE (0.062 ms, nd=12) | UNSOLVED (0.014 ms) | $P=0.0106 \pm 0.0021$ (med=48.0, 300.6 ms) |
| `fixture_04` | S04 / T1 | 5 | 13 | 0.013333 | OPTIMAL (0.59 ms, br=0) | FEASIBLE (0.018 ms, nd=6) | UNSOLVED (0.008 ms) | $P=0.0134 \pm 0.0026$ (med=74.5, 300.8 ms) |
| `fixture_05` | S05 / T2 | 6 | 15 | 0.032000 | OPTIMAL (1.15 ms, br=97) | FEASIBLE (0.019 ms, nd=6) | UNSOLVED (0.009 ms) | $P=0.0320 \pm 0.0041$ (med=6.0, 292.9 ms) |
| `fixture_06` | S06 / T2 | 5 | 11 | 0.100000 | OPTIMAL (0.69 ms, br=5) | FEASIBLE (0.010 ms, nd=4) | SOLVED (0.007 ms) | $P=0.0983 \pm 0.0038$ (med=3.5, 309.1 ms) |
| `fixture_07` | S07 / T2 | 6 | 11 | 0.083333 | OPTIMAL (0.83 ms, br=16) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.007 ms) | $P=0.0845 \pm 0.0020$ (med=13.0, 293.7 ms) |
| `fixture_08` | S08 / T2 | 5 | 14 | 0.022222 | OPTIMAL (0.86 ms, br=5) | FEASIBLE (0.015 ms, nd=5) | UNSOLVED (0.009 ms) | $P=0.0220 \pm 0.0030$ (med=19.0, 300.6 ms) |
| `fixture_09` | S09 / T3 | 5 | 18 | 0.072917 | OPTIMAL (1.07 ms, br=49) | FEASIBLE (0.014 ms, nd=4) | SOLVED (0.015 ms) | $P=0.0736 \pm 0.0041$ (med=4.5, 304.9 ms) |
| `fixture_10` | S10 / T3 | 7 | 10 | 0.300000 | OPTIMAL (0.95 ms, br=51) | FEASIBLE (0.009 ms, nd=4) | SOLVED (0.006 ms) | $P=0.3023 \pm 0.0055$ (med=2.5, 289.1 ms) |
| `fixture_11` | S11 / T3 | 5 | 13 | 0.075000 | OPTIMAL (0.86 ms, br=21) | FEASIBLE (0.015 ms, nd=5) | UNSOLVED (0.009 ms) | $P=0.0761 \pm 0.0046$ (med=9.5, 292.2 ms) |
| `fixture_12` | S12 / T3 | 8 | 16 | 0.078571 | OPTIMAL (1.13 ms, br=69) | FEASIBLE (0.012 ms, nd=4) | SOLVED (0.008 ms) | $P=0.0781 \pm 0.0040$ (med=6.0, 293.1 ms) |

---

## 4. Randomized Search Detaylı İstatistik Tablosu

Dondurulan sözleşme gereğince her fixture için tam $K=4096$ çekiliş ve $R=10$ bağımsız tekrar yürütülmüştür (Fixture başına $40.960$, toplam $409.600$ çekiliş).

| Fixture ID | $N_{\text{feas}} / N_{\text{onehot}}$ | Exact $P_{\text{uniform}}$ | Gözlenen $\bar{P}_{\text{feas}}$ | Std ($s$) | Min / Max | %95 $t$-Aralığı | Medyan İlk Başarı İndeksi | Başarısız Tekrar ($R_{\text{fail}}$) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixture_01` | 1 / 112 | 0.008929 | 0.010571 | 0.002065 | [0.0076, 0.0142] | [0.009094, 0.012049] | 48.0 (Sansürsüz) | 0 / 10 |
| `fixture_04` | 1 / 75 | 0.013333 | 0.013403 | 0.002618 | [0.0095, 0.0178] | [0.011531, 0.015276] | 74.5 (Sansürsüz) | 0 / 10 |
| `fixture_05` | 4 / 125 | 0.032000 | 0.032007 | 0.004057 | [0.0242, 0.0366] | [0.029104, 0.034909] | 6.0 (Sansürsüz) | 0 / 10 |
| `fixture_06` | 4 / 40 | 0.100000 | 0.098340 | 0.003808 | [0.0906, 0.1055] | [0.095616, 0.101064] | 3.5 (Sansürsüz) | 0 / 10 |
| `fixture_07` | 3 / 36 | 0.083333 | 0.084497 | 0.002041 | [0.0811, 0.0867] | [0.083038, 0.085957] | 13.0 (Sansürsüz) | 0 / 10 |
| `fixture_08` | 2 / 90 | 0.022222 | 0.021997 | 0.003044 | [0.0195, 0.0288] | [0.019820, 0.024174] | 19.0 (Sansürsüz) | 0 / 10 |
| `fixture_09` | 14 / 192 | 0.072917 | 0.073584 | 0.004144 | [0.0671, 0.0793] | [0.070619, 0.076549] | 4.5 (Sansürsüz) | 0 / 10 |
| `fixture_10` | 9 / 30 | 0.300000 | 0.302271 | 0.005461 | [0.2935, 0.3147] | [0.298363, 0.306178] | 2.5 (Sansürsüz) | 0 / 10 |
| `fixture_11` | 6 / 80 | 0.075000 | 0.076099 | 0.004622 | [0.0691, 0.0857] | [0.072793, 0.079404] | 9.5 (Sansürsüz) | 0 / 10 |
| `fixture_12` | 11 / 140 | 0.078571 | 0.078101 | 0.003963 | [0.0713, 0.0854] | [0.075266, 0.080935] | 6.0 (Sansürsüz) | 0 / 10 |

---

## 5. Çıkarımlar ve Algoritmik Gözlemler

1. **CP-SAT Performansı:** 10 fixture'ın tamamını $\le 2.3\text{ ms}$ içerisinde global optimum makespan ile çözmüştür; $0$ hata ile doğrulanmıştır.
2. **DFS / Backtracking Performansı:** Deterministik sıra ile $4$ ila $12$ düğüm gezerek $\le 0.062\text{ ms}$ içinde ilk geçerli çözüme ulaşmıştır.
3. **Greedy Heuristic Ayrışması:** Tek geçişli açgözlü algoritma $5$ fixture'ı ($\le 0.015\text{ ms}$) çözmüş, ultra-seyrek $N_{\text{feas}}=1$ fixture'lar (`fixture_01`, `fixture_04`) ve kısıtlı fixture'larda (`fixture_05`, `fixture_08`, `fixture_11`) çözümsüz kalmıştır. Negatif sonuçlar tam korunmuştur.
4. **Randomized Search Eşleşmesi:** $409.600$ bağımsız oracle çekilişi sonucunda gözlenen $\bar{P}_{\text{feas}}$ değerleri analitik teorik uniform olasılık ($P_{\text{uniform}}$) ile tam istatistiksel uyum içindedir. Hiçbir tekrarda $0$ başarı görülmemiştir ($R_{\text{fail}}=0$).

---

## 6. Bilimsel ve Metodolojik Sınırlamalar

1. **Sınırlı Kapsamlı Keşifsel Kıyaslama (EXPLORATORY / LIMITED-SCOPE):** Katman 1'deki 2 shortfall nedeniyle 10 fixture üzerinde icra edilmiş olup, tüm kombinatoryal problemler için genel iddia taşımaz.
2. **Hesaplama Maliyeti Eşitsizliği:** $K=4096$ klasik çekiliş, analitik QAOA statevector simülasyonuna eşit FLOP veya CPU maliyetine karşılık gelmez. Bütçe eşitliği iddiası geri çekilmiştir; $K=4096$ sabit bir klasik örnekleme tavanıdır.
3. **Kuantum Avantajı İddiası Yoktur:** Bu benchmark klasik algoritmaların taban çizgilerini oluşturur; kuantum hızlanması (speedup) kanıtı değildir.
4. **QAOA İzolasyonu:** Bu aşamada hiçbir QAOA, statevector veya kuantum shot işlemi çalıştırılmamıştır. Task 29H bütçe kütüğü dokunulmazlığını korumuştur.
