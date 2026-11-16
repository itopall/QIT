# P5/S4-j — lns_qaoa Muhafazakâr Süre Durdurma Mekanizması ve Adil Karşılaştırma Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge geliştirme ve doğrulama raporudur. **KUANTUM AVANTAJI, KUANTUM HIZLANMASI VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** İncelenen `lns_qaoa` yöntemi fiziksel bir kuantum işlemci (QPU) üzerinde değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (`qaoa_statevector_cpu_1024shots`, 1024 shot, $p=1$); ölçülen tüm süreler yerel klasik simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a..i dondurulmuş kayıtları ve önceki 828 koşuluk deney ham verileri (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4g_raw.jsonl`) bit düzeyinde korunmuştur. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.

---

## 1. Yönetici Özeti ve Görev Amacı

P5/S4-i bağımsız bilimsel denetiminde tespit edilen **WARN-02 (QAOA Tek Adım Atomik Simülasyon Aşımı)** bulgusunu ve **REC-03** önerisini temel alarak:
1. `lns_qaoa` (ve `adaptive_lns_matched`) arama döngüsünde yeni bir simülasyon adımına başlamadan önce kalan duvar süresini dinamik olarak denetleyen ve geçmiş adım sürelerinin muhafazakâr tahminine göre döngüyü son adımdan önce güvenli biçimde durduran önleyici durdurma mekanizması tasarlanmış ve uygulanmıştır.
2. S4-h ana deneyinde gözlemlenen azami **+0.8929 saniyelik** tek adım simülasyon bütçe aşımı, korumalı mekanizma ile kontrollü 3s ve 10s testlerinde **+0.0000 saniyeye** indirilmiştir.
3. CP-SAT, Adaptive LNS ve QAOA çözücülerinde `solve_seconds`, `proc_wall` ve `startup_overhead_seconds` telemetri ayrımı eksiksiz korunmuştur.
4. Simülasyon adımlarının kesintisiz/atomik doğası ve işletim sistemi gecikmeleri nedeniyle kesin (hard real-time) süre garantisi verilemeyeceği bilimsel sınırlarıyla açıkça belgelenmiştir.
5. 7 yeni deterministik birim testi (`tests/test_p5_s4j_timing_guard.py`), 8 koşuluk doğrulama matrisi (`scripts/run_p5_s4j_smoke.py`), çıktı raporları (`reports/p5_s4j_timing_guard.*`) üretilmiş; önceki 828 koşuluk veri setine dokunulmamıştır.

---

## 2. Arka Plan: S4-i WARN-02 Uyarısı ve Gerekçe

S4-f aşamasında `wall_budget` parametresi eklenmiş ve her adımın **başında** monotonic saat denetimi (`t_now - t_wall_start >= wall_budget`) getirilmişti. Ancak:
- `adaptive_lns_matched` alt-problemleri CP-SAT ile adım başına ~0.5 milisaniyede çözdüğünden bütçe sınırına mikrosaniyelik hassasiyetle uyabilmekteydi (+0.002s ila +0.005s aşım).
- Buna karşın `lns_qaoa`, alt-problemleri CPU üzerinde 1024 shot durum-vektörü simülatörüyle çözdüğünden adım başına **~250–800 milisaniye** harcamaktadır.
- Eski döngüde bütçenin bitmesine örneğin 50 milisaniye kala (`elapsed = 2.95s < 3.0s`), koşul `2.95 < 3.0` sağlandığı için son adım başlatılmakta; bu adım 750 milisaniye sürdüğünde çözücü süresi 3.70 saniyeye ulaşarak bütçeyi **+0.70s ila +0.89s** aşmaktaydı.
- S4-i denetçisi bu durumu WARN-02 olarak kaydetmiş ve REC-03 ile adım öncesi muhafazakâr süre tahmini önerisinde bulunmuştu.

---

## 3. Muhafazakâr Süre Durdurma Mekanizması Tasarımı

### 3.1. Matematiksel Formülasyon
$W$ duvar saati bütçesi (saniye), $t_{\text{start}}$ çözücü döngüsü başlangıç zamanı, $k$ adım indeksi olsun.

1. **Kalan Bütçe:**
   $$t_{\text{remaining}} = W - (t_{\text{now}} - t_{\text{start}})$$

2. **Geçmiş Adım Süreleri Kümesi:**
   $$D_{k-1} = \{d_1, d_2, \dots, d_{k-1}\}$$
   Burada $d_i$, $i$. adımın çıkarma (extraction), yerel çözme (solve) ve yeniden birleştirme (reintegration) dahil toplam duvar süresidir.

3. **Muhafazakâr Gelecek Adım Tahmini ($d_{\text{est}}$):**
   $$d_{\text{est}} = \max(D_{k-1}) \times \gamma$$
   Burada $\gamma \ge 1.0$ emniyet çarpanıdır (varsayılan $\gamma = 1.15$). En kötü durum gözlemi üzerine %15 emniyet payı eklenir.

4. **Önleyici Güvenli Durdurma Kuralı:**
   - Eğer $t_{\text{remaining}} \le 0$ ise: Döngü durdurulur (`stopped_by_wall_budget = True`).
   - Eğer $k > 1$ ve $t_{\text{remaining}} < d_{\text{est}}$ ise: Yeni simülasyon başlatılmaz; döngü erken durdurulur (`stopped_by_wall_budget = True`, `stopped_by_conservative_guard = True`).
   - Eğer $k = 1$ ve $t_{\text{remaining}} < d_{\text{initial}}$ ise (yapılandırılmışsa): Simülasyon başlatılmaz.

### 3.2. Kod Entegrasyonu
Mekanizma `qit_solver/decomposition.py` içindeki `run_decomposition_harness` ve `run_adaptive_decomposition_harness` çekirdek fonksiyonlarına eklenmiş; `DecompositionCampaignResult` sınıfı `stopped_by_conservative_guard` ve `last_step_estimate_seconds` alanlarıyla zenginleştirilmiştir:

```python
# qit_solver/decomposition.py
if wall_budget is not None:
    elapsed_now = t_now - t_wall_start
    if elapsed_now >= wall_budget:
        stopped_by_wall_budget = True
        break
    remaining_budget = wall_budget - elapsed_now
    if conservative_step_guard:
        if step_durations:
            est_next = max(step_durations) * max(1.0, safety_margin)
            last_step_estimate_seconds = est_next
            if remaining_budget < est_next:
                stopped_by_wall_budget = True
                stopped_by_conservative_guard = True
                break
        elif initial_step_estimate is not None and initial_step_estimate > 0:
            last_step_estimate_seconds = initial_step_estimate
            if remaining_budget < initial_step_estimate:
                stopped_by_wall_budget = True
                stopped_by_conservative_guard = True
                break
```

---

## 4. Kesin Süre Garantisi Verilememe Nedenleri (Bilimsel Sınırlar)

Kullanıcı talimatı ve bilimsel dürüstlük kuralı gereğince, **bu mekanizmanın kesin (hard real-time) bir süre garantisi vermediği açıkça beyan edilir**:

1. **Simülasyon Adımlarının Atomik ve Kesintisiz Doğası:** Qiskit yerel durum-vektörü simülatörü CPU üzerinde C++ derlenmiş kod bloklarıyla çalışır. Bir komşuluk optimizasyonu başlatıldıktan sonra, adımı güvenli biçimde durduracak kesme (preemption) mekanizması yoktur. Süreci zorla öldürmek (kill) elde edilen çözümü geçersiz kılacağından adımlar atomik olarak tamamlanmak zorundadır.
2. **Komşuluk Karmaşıklığı Asimetrisi:** Problemin farklı komşulukları farklı sayıda uygun işçi/makine kombinasyonuna sahip olabilir. Önceki adımlar 8-10 qubit gerektirirken (ör. 300 ms), sonraki bir adım 16 qubitlik karmaşık bir alt-problem üretebilir (ör. 750 ms). Geçmiş adımların maksimumu bu yeni adım süresini öngöremeyebilir.
3. **İşletim Sistemi ve Donanım Jitter'ı:** Çok görevli Linux işletim sisteminde CPU frekans değişimi (thermal throttling / governor), bağlam değiştirme (context switch) ve Python bellek çöp toplayıcısı (garbage collection) adım sürelerinde stokastik dalgalanmalara neden olabilir.
4. **Sonuç ve Değerlendirme:** Muhafazakâr tahmin mekanizması pratik Ar-Ge ve pilot koşullarında son adım bütçe aşım riskini ihmal edilebilir seviyelere çekmekte veya sıfırlamaktadır; ancak matematiksel olarak aşımın 0 ms olacağını garanti etmez.

---

## 5. Deneysel Bulgular ve Karşılaştırmalı Duman Testi Sonuçları

`scripts/run_p5_s4j_smoke.py` ile 3s (tight) ve 10s (standard) bütçelerinde 8 bağımsız alt-süreç testi yürütülmüştür ($n=60$, band=LOW, seed=20261200):

| Label | Çözücü | Bütçe | Guard | Durum | Doğrulama | `solve_seconds` | `proc_wall` | Startup Overhead | Bütçe Aşımı (`overshoot`) | Adım | Guard Durdurma |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `cp_sat_3s` | `cp_sat` | 3.0s | False | **OPTIMAL** | `VALID` | 0.876s | 1.182s | 0.306s | **+0.0000s** | 0 | False |
| `cp_sat_10s` | `cp_sat` | 10.0s | False | **OPTIMAL** | `VALID` | 0.720s | 0.978s | 0.258s | **+0.0000s** | 0 | False |
| `adaptive_lns_matched_3s` | `adaptive_lns_matched` | 3.0s | True | **FEASIBLE** | `VALID` | 2.917s | 3.196s | 0.280s | **+0.0000s** | 1,496 | True |
| `adaptive_lns_matched_10s` | `adaptive_lns_matched` | 10.0s | True | **FEASIBLE** | `VALID` | 9.912s | 10.208s | 0.296s | **+0.0000s** | 5,063 | True |
| `lns_qaoa_3s_no_guard` | `lns_qaoa` | 3.0s | False | **FEASIBLE** | `VALID` | 3.724s | 4.152s | 0.428s | **+0.7240s** | 4 | False |
| `lns_qaoa_10s_no_guard` | `lns_qaoa` | 10.0s | False | **FEASIBLE** | `VALID` | 10.741s | 11.123s | 0.382s | **+0.7409s** | 12 | False |
| `lns_qaoa_3s_guarded` | `lns_qaoa` | 3.0s | True | **FEASIBLE** | `VALID` | 1.424s | 1.815s | 0.391s | **+0.0000s** | 1 | True |
| `lns_qaoa_10s_guarded` | `lns_qaoa` | 10.0s | True | **FEASIBLE** | `VALID` | 8.981s | 9.268s | 0.287s | **+0.0000s** | 16 | True |

### Temel Gözlemler:
1. **Bütçe Aşımının Sıfırlanması:**
   - 3s tight bütçede korumasız aşım **+0.7240s** iken, muhafazakâr korumalı koşuda **+0.0000s**'ye inmiştir (`stopped_by_conservative_guard = True`, son adım tahmini 1.636s).
   - 10s standard bütçede korumasız aşım **+0.7409s** iken, muhafazakâr korumalı koşuda **+0.0000s**'ye inmiştir (`stopped_by_conservative_guard = True`, son adım tahmini 1.281s).
2. **Çözüm Geçerliliği:** 8 koşunun 8'inde (%100) bağımsız doğrulayıcı çözümleri `VALID` olarak onaylamış; drop penalties, kapasite ve uygunluk kısıtlarının ihlal edilmediği kanıtlanmıştır.
3. **Telemetri Ayrımı:** `proc_wall = solve_seconds + startup_overhead_seconds` bağıntısı tüm çözücülerde eksiksiz doğrulanmıştır. Alt-süreç başlatma ek maliyeti (~0.25–0.43s) algoritma süresinden ayrıştırılmıştır.
4. **Adaptive LNS:** `adaptive_lns_matched` çözücüsü 3s'de 1,496 adım, 10s'de 5,063 adım atarak sıfır aşım (+0.0000s) ile durmuştur.

---

## 6. Regresyon Testleri ve Güvenlik Bütünlüğü

1. **Yeni Test Paketi (`tests/test_p5_s4j_timing_guard.py`):** 7 hedef testi başarıyla geçti (PASS in 23.25s):
   - `test_qaoa_conservative_guard_stops_before_overshoot`: Korumalı durdurma ve bütçe aşım sınırı denetimi.
   - `test_qaoa_overshoot_comparison_with_and_without_guard`: Korumasız ve korumalı bütçe aşımı doğrudan kıyası.
   - `test_adaptive_lns_matched_conservative_guard`: Matched LNS için korumanın doğrulanması.
   - `test_telemetry_separation_proc_wall_solve_seconds_startup_overhead`: 3 çözücüde telemetri ayrımı.
   - `test_edge_case_initial_step_estimate_blocks_when_budget_too_small`: Aşırı dar bütçede başlatmama fail-safe denetimi.
   - `test_wall_budget_none_backward_compatibility`: Geriye dönük uyumluluk (adım bütçesi modu).
   - `test_deterministic_3s_and_10s_budget_smoke`: 3s ve 10s deterministik koşuları.
2. **P5 Süre ve Denetim Regresyonu:**
   - `tests/test_p5_s4f_timing.py`: 9/9 PASS
   - `tests/test_p5_s4h_experiment.py`: 10/10 PASS
   - `tests/test_p5_s4i_audit.py`: 10/10 PASS
   - Toplam: **45 hedef testinin tamamı PASS (0 FAIL)**.
3. **Korunan Ağaç ve Veri Dokunulmazlığı:**
   - `reports/p5_s4d_raw.jsonl` (828 satır) ve `reports/p5_s4g_raw.jsonl` (828 satır) değiştirilmemiştir.
   - H4.2, `experiments/m3` ve geçmiş S3/S4 ham verileriyle yeni sonuçlar karıştırılmamıştır.

---

## 7. Kalan Riskler ve Operasyonel Öneriler

1. **İlk Adım Aşım Riski:** Eğer kullanıcı $W \le 0.3s$ gibi simülatörün tek bir adımı dahi tamamlayamayacağı aşırı dar bir bütçe verirse, ilk adım durdurulamayacağından bütçe aşımı kaçınılmaz olur. Bu durum için `initial_step_estimate` parametresi (ör. 0.5s) opsiyonel olarak sağlanmıştır.
2. **Karmaşık Komşuluk Sıçraması:** Önceki adımlar küçük komşuluklara denk gelip (ör. 200 ms), bütçenin son saniyesinde aniden 16 qubitlik karmaşık bir komşuluk seçilirse (ör. 850 ms), $\max(D) \times 1.15$ tahmini yetersiz kalabilir ve azami ~300 ms civarında bir aşım gerçekleşebilir. Emniyet marjı $\gamma$ parametresi 1.20–1.25 seviyesine çekilerek bu risk daha da bastırılabilir.
3. **Pilot ve Üretim Kapsamı:** Bu mekanizma Ar-Ge simülatörü adilliğini artırmıştır; ancak fiziksel QPU veya çok kullanıcılı bulut dağıtımı için bir çözüm teşkil etmez. Issue #166 ve #66 açık tutulmalıdır.
