# QIT — Task 30: Benchmark Protocol Specification

**Protokol Sürümü:** `v1.0.0-canonical`
**Oluşturulma Tarihi:** 2026-10-14
**Kanonik Durum:** QIT Platform Bootstrap (M1/M2 CLOSED; Task 29A–29H CLOSED)
**Kapsam:** 12 Fixture, 3 Katmanlı Sentetik Çizelgeleme Kıyaslama ve Klasik Karşılaştırma Protokolü
**Kural:** Bu doküman dondurulabilir referans spesifikasyondur; sonraki görevler bu dosyanın SHA-256 özetine bağlanacaktır.

---

## 1. Amaç ve Kapsam

Bu protokol, Task 29H'de iki örnek üzerinde gözlemlenen sabit açılı QAOA transferini ($\gamma=5\pi/8, \beta=15\pi/8, p=1$), 12 kontrollü ve dondurulmuş held-out fixture üzerinde, güçlü klasik çözücüler (CP-SAT, DFS, Greedy, Randomized Search) ve one-hot uniform tabanı ile adil biçimde karşılaştıracak metodolojik sözleşmeyi tanımlar.

Kuantum avantajı varsayılmaz. Negatif sonuçlar ve hipotez reddi birinci sınıf bilimsel çıktıdır.

---

## 2. Deterministik Fixture Generator Spesifikasyonu

### 2.1. PRNG ve Ortam Sözleşmesi
- **PRNG Motoru:** Python standart kütüphanesi `random.Random(seed)` (Mersenne Twister MT19937).
- **Çalışma Ortamı:** Linux x86_64, Python `3.10.12`.
- **Harici Bağımlılık:** Generator aşamasında harici rassal paket (numpy.random vb.) kullanılmaz; yalnız `random.Random` kullanılır.

### 2.2. Slot, Attempt ve Seed İlerletme Sözleşmesi
- Toplam slot sayısı: 12 ($s \in \{1, 2, \dots, 12\}$).
  - Katman 1 (Ultra-Seyrek, $N_{\text{feas}} = 1$): Slot $s \in \{1, 2, 3, 4\}$.
  - Katman 2 (Seyrek, $2 \le N_{\text{feas}} \le 5$): Slot $s \in \{5, 6, 7, 8\}$.
  - Katman 3 (Ilımlı, $6 \le N_{\text{feas}} \le 20$): Slot $s \in \{9, 10, 11, 12\}$.
- Deneme sayacı: Her slot için $a \in \{0, 1, \dots, 99\}$ (Maksimum 100 deneme/slot).
- **Deterministik Seed Formülü:**
  $$\text{Seed}(s, a) = \Big(20271015 + 10000 \times (s - 1) + 7919 \times a\Big) \pmod{2^{31} - 1}$$
- Her $(s, a)$ adımı için bağımsız bir `rng = random.Random(Seed(s, a))` başlatılır.

### 2.3. Değişken Üretim Sırası ve Deterministik Dönüşüm
`rng` nesnesinden sayılar **kesinlikle aşağıdaki sıra ve sınırlarla** tüketilir:

1. **İş Kümesi ($J$):**
   $|J| = \text{rng.randint}(3, 4)$
   $J = [\text{"J1"}, \dots, \text{f"J}\{|J|\}\text{"}]$
2. **Makine Kümesi ($M$):**
   $|M| = \text{rng.randint}(2, 3)$
   $M = [\text{"M1"}, \dots, \text{f"M}\{|M|\}\text{"}]$
3. **Zaman Ufku ($H$):**
   $H = \text{rng.randint}(8, 12)$
4. **Makespan Eşiği ($T$):**
   $T = \text{rng.randint}(\max(4, H - 4), H - 1)$
5. **Release Times ($r_j$):**
   $j \in J$ indeks sırasıyla:
   $r_j = \text{rng.randint}(0, \max(0, T - 4))$
6. **Due Dates ($d_j$):**
   $j \in J$ indeks sırasıyla:
   $d_j = \text{rng.randint}(r_j + 2, H)$
   *(Not: Due date kısıt değildir; canonical JSON şeması gereği üretilir).*
7. **Makine Uygunluğu ve Süreler ($E_j, p_{j, m}$):**
   $j \in J$ indeks sırasıyla:
   - $k_j = \text{rng.randint}(2, |M|)$
   - $E_j = \text{sorted}(\text{rng.sample}(M, k_j))$
   - Her $m \in E_j$ alfabetik sırasıyla:
     $p_{j, m} = \text{rng.randint}(2, \min(4, \max(2, T - r_j)))$
8. **Makine Takvimleri ($C_m$):**
   $m \in M$ alfabetik sırasıyla:
   - Available penceresi: her zaman $[[0, H]]$
   - $n_{\text{maint}} = \text{rng.randint}(0, 1)$
   - Eğer $n_{\text{maint}} == 1$:
     $d_{\text{maint}} = \text{rng.randint}(1, 2)$
     $s_{\text{maint}} = \text{rng.randint}(1, H - d_{\text{maint}} - 1)$
     $e_{\text{maint}} = s_{\text{maint}} + d_{\text{maint}}$
     Maintenance: $[[s_{\text{maint}}, e_{\text{maint}}]]$
   - Eğer $n_{\text{maint}} == 0$:
     Maintenance: $[]$

### 2.4. Kabul ve Red Kuralları
Üretilen aday problem `candidates(problem, T)` ve `oracle(problem, T, vars)` ile filtrelenir:
- **Kural 1 (Qubit Sınırı):** $n = \text{len}(\text{candidates}) \le 18$.
- **Kural 2 (Trivial Olmama):** Her iş için en az 2 aday bulunmalıdır ($\forall j \in J, |\text{candidates}(j)| \ge 2$).
- **Kural 3 (Oracle Kombinasyon Tavanı):** $\prod_{j \in J} |\text{candidates}(j)| \le 200.000$.
- **Kural 4 (Fizibilite ve Katman Kotası):** Bağımsız oracle ile bulunan geçerli çizelge sayısı $N_{\text{feas}}$:
  - Slot $s \in [1, 4]$ için: $N_{\text{feas}} == 1$ (Ultra-Seyrek).
  - Slot $s \in [5, 8]$ için: $2 \le N_{\text{feas}} \le 5$ (Seyrek).
  - Slot $s \in [9, 12]$ için: $6 \le N_{\text{feas}} \le 20$ (Ilımlı).
- Tüm kurallar sağlanırsa: durum `ACCEPTED`, fixture o slota atanır ve bir sonraki slota geçilir.
- Sağlanmazsa: durum `REJECTED`, red gerekçesi kaydedilir ve $a \to a + 1$ yapılır.
- Slot başına 100 denemede kota dolmazsa kural gevşetilemez; `SHORTFALL_REPORTED` verilir.
- **Kesin Yasak:** Fixture'lar asla QAOA simülasyonu sonucuna bakılarak seçilemez veya değiştirilemez.

### 2.5. Audit Kayıt Şeması
Tüm denemeler `experiments/task30b/generator_audit.json` kütüğüne kaydedilecektir:
```json
{
  "slot": 1,
  "tier": 1,
  "attempt": 0,
  "seed": 20271015,
  "status": "REJECTED",
  "reason": "REJECT_QUBIT_BOUND_EXCEEDED",
  "metrics": {
    "n_qubits": 25,
    "combinations": 1260,
    "n_feas": 22
  }
}
```

---

## 3. JSON Serileştirme ve Bütünlük Kuralları

1. **Kanonik JSON Serileştirmesi:**
   Her fixture `fixtures/task30b/fixture_XX/canonical.json` olarak kaydedilir.
   Bayt eşdeğerliği Python ile sağlanır:
   `json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")`
2. **SHA-256 Manifesti:**
   Tüm canonical dosyaların dosya ve kanonik serileştirme SHA-256 özetleri `fixtures/task30b/sha256.json` içinde dondurulur.
3. **Kör Dondurma (Blind Freeze):**
   Manifest oluşturulup git'e commit edilmeden önce hiçbir kuantum/QAOA veya çözücü deneyi çalıştırılamaz.

---

## 4. Klasik Çözücü ve Oracle Sözleşmesi

### 4.1. Bağımsız Oracle Hakemliği
`scripts/task28a_pilot_oracle.py:check_schedule(problem, solution)` fonksiyonu tüm çözücülerin (Klasik ve QAOA) bağımsız dış hakemidir. Çözücülerin iç mantığında kullanılamaz.

### 4.2. CP-SAT Aday Modeli (ortools 9.15.6755)
- Her aday $c = (j, m, s, e) \in \text{candidates}(problem, T)$ için:
  - Karar değişkeni: `x[c] = model.NewBoolVar(f"x_{j}_{m}_{s}_{e}")`
  - Sabit opsiyonel aralık: `interval[c] = model.NewOptionalIntervalVar(s, e - s, e, x[c], f"opt_{j}_{m}_{s}_{e}")`
- İş başına tam bir aday: `model.AddExactlyOne([x[c] for c in candidates if c[0] == j])`
- Makine çakışmama (`AddNoOverlap`): Her makine $m$ için makineye ait `interval[c]` aralıkları ve varsa makinenin bakım pencereleri `model.NewIntervalVar(S_k, E_k - S_k, E_k, ...)` listeye eklenip `model.AddNoOverlap(intervals)` kısıtına bağlanır.
- Süre kısıtı: `solver.parameters.max_time_in_seconds = 10.0`.
- Raporlama: `solver.WallTime()`, `solver.deterministic_time` (property float) ve bulunan çözüm.
- **Kabul Kriteri:** CP-SAT çözümü oracle'a verilir; oracle hata dönerse veya çözümsüzlük çelişkisi olursa çözücü geçersiz (`FAIL`) sayılır.

### 4.3. Diğer Klasik Yöntemler
- **Greedy Heuristic:** Deterministik kural (en kısıtlı iş / en erken bitiş). Rapor: `SOLVED`/`UNSOLVED`, süre (ms), makespan.
- **Randomized Search:** Aday uzayında $K_{\text{samples}}$ adedi kadar örnekleme ($K$ bütçesi QAOA bütçesine eşitlenir). Rapor: $P_{\text{feas}}$, ilk geçerli çözüme ulaşma süresi.
- **DFS / Backtracking:** Deterministik kısıt yayılımlı sistematik arama. Rapor: Çözüldü/Çözülemedi, ziyaret edilen düğüm sayısı, süre (ms).

---

## 5. İstatistik Protokolü

### 5.1. İdeal Statevector $P_F$ Sayısal Doğası
`IDEAL_STATEVECTOR` simülasyonunda $P_F = \sum_{x \in \mathcal{F}} |\langle x | \psi \rangle|^2$ deterministik cebirsel bir sayıdır; örnekleme varyansı yoktur. Wilson / Newcombe güven aralıkları ideal statevector çıktısına uygulanamaz; yalnızca sonlu shot örneklemesine (`IDEAL_SHOTS` / `REAL_QPU` / Klasik Rassal Arama) uygulanabilir.

### 5.2. Birincil Analiz (Pre-registered Primary Analysis)
- **Metrik:** 12 fixture üzerindeki eşleştirilmiş farklar:
  $$\Delta P_{F, i} = P_{F, i}(\text{QAOA}) - P_{\text{uniform}, i}, \quad i \in \{1, \dots, 12\}$$
- **Birincil Test:** **Tek Taraflı Wilcoxon İşaretli Sıralar Testi (One-Sided Wilcoxon Signed-Rank Test)**:
  - $H_0^{(1)}: \text{Median}(\Delta P_F) \le 0$
  - $H_1^{(1)}: \text{Median}(\Delta P_F) > 0$
  - Anlamlılık düzeyi: $\alpha = 0.05$.
- **Varsayımlar:** Çiftlerin birbirinden bağımsız olması ve sıfır hipotezi altında farkların medyan etrafında simetrik dağılması.
- **Önceden Kayıtlı Sağlam Alternatif (Robust Fallback):** Simetri varsayımının sağlanamadığı veya tartışmalı olduğu durumlar için önceden tanımlanmış parametrik olmayan yedek test **Tek Taraflı İşaret Testi (One-Sided Sign Test)** olacaktır ($H_0: P(\Delta P_F > 0) \le 0.5$ vs. $H_1: P(\Delta P_F > 0) > 0.5$).

### 5.3. İkincil Analizler (Secondary Analyses)
1. **Katman Bazında Zenginleşme:** 3 katman için alt grup ortalamaları ve tanımlayıcı aralıklar.
2. **Fizibilite Yoğunluğu Moderatör Analizi:** $\phi_{F, i} = N_{\text{feas}, i} / |\mathcal{S}_{\text{one-hot}, i}|$ ile zenginleşme oranı ($P_F / P_{\text{uniform}}$) arasındaki Spearman sıra korelasyon katsayısı ($\rho_s$).

### 5.4. Çoklu Test Düzeltmesi (Multiple Testing Correction)
- Yöntem: **Holm-Bonferroni Metodu** ($\alpha = 0.05$, FWER kontrolü).
- Test aileleri:
  - Aile 1 (Kuantum Fizibilite Yoğunlaşması): 1 genel birincil + 3 katman ikincil = 4 hipotez.
  - Aile 2 (Klasik Çözücü Karşılaştırma): 4 klasik çözücü karşılaştırması = 4 hipotez.

### 5.5. Örneklem Sınırları ve TTS Kuralı
- $N=12$ küçük bir örneklem olup, bulgular tüm kombinatoryal problemler için evrensel genelleme olarak değil, dondurulmuş 12 vaka içi kanıt olarak sunulacaktır.
- **Deterministik Çözücülere TTS Yasağı:** Bernoulli TTS formülü deterministik çözücülere (CP-SAT, DFS, Greedy) kesinlikle uygulanamaz. Bu çözücüler için doğrudan ölçülen tekil duvar saati süresi (wall-time) ve deterministik zaman raporlanır.

---

## 6. Sabit Kaynak ve Bütçe Sözleşmesi

- **Qubit Sınırı:** $n \le 18$.
- **Oracle Kombinasyon Sınırı:** $\prod |\text{candidates}(j)| \le 200.000$.
- **Bellek Tavanı (Max RSS):** $\le 1024\text{ MiB}$ (Linux `RUSAGE_SELF`).
- **QAOA Statevector Süre Tavanı:** $\le 30.0\text{ s}$ / fixture.
- **CP-SAT Süre Tavanı:** $\le 10.0\text{ s}$ / fixture.
- **DFS / Greedy Süre Tavanı:** $\le 5.0\text{ s}$ / fixture.
- **Değerlendirme Bütçesi:** Fixture başına tam olarak **1 değerlendirme** (fail-closed kalıcı SQLite sayacı ile; 0 yeniden deneme, 0 parametre taraması).
- **Task 29H İzolasyonu:** `experiments/task29h/` içeriği ve bütçe veri tabanı değiştirilemez; Task 30 izole `experiments/task30b/budget.sqlite3` veri tabanını kullanır.

---

## 7. Negatif Sonuçların Korunması ve Dürüstlük İlkeleri

- Herhangi bir fixture'da $\Delta P_F \le 0$ çıkması veya $H_0$ hipotezinin reddedilememesi durumunda sonuçlar sansürlenemez.
- Klasik çözücülerin (CP-SAT vb.) QAOA'dan daha hızlı ve kesin çözüme ulaştığı durumlar "pratik kuantum avantajı yokluğu" olarak açıkça kayda geçirilir.

---

## 8. Task 30B Kabul Kriterleri

Task 30B icrası ancak aşağıdaki koşulların eksiksiz sağlanmasıyla kabul edilebilir:
1. **Manifest ve Hash:** Task 30B raporunda bu `experiments/task30a/protocol.md` dosyasının SHA-256 özeti referans verilmeli ve doğrulanmalıdır.
2. **12 Fixture Kotası:** Katman 1 (4 adet), Katman 2 (4 adet), Katman 3 (4 adet) tam 12 fixture üretilmeli; eksik kalırsa kural gevşetilmeyip eksik kota raporlanmalıdır.
3. **Audit Kütüğü:** `experiments/task30b/generator_audit.json` tüm denemeleri eksiksiz içermelidir.
4. **Kör Dondurma (Zero-QAOA):** Fixture'lar QAOA çalıştırılmadan önce git'e commit edilerek dondurulmalıdır.
5. **Oracle ve CP-SAT Kabulü:** 12 fixture'ın tümünde oracle ile tam eşdeğerlik ve CP-SAT çözümlerinin bağımsız oracle onayı doğrulanmalıdır.
