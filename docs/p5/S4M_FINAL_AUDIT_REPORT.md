# P5/S4-m — Bağımsız Son Bilimsel Denetim Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge süreci için bağımsız son bilimsel ve teknik süre denetim raporudur. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** İncelenen `lns_qaoa` yöntemi fiziksel bir kuantum işlemci (QPU) üzerinde değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (`qaoa_statevector_cpu_1024shots`, 1024 shot, $p=1$); ölçülen tüm süreler yerel klasik simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a..l dondurulmuş kayıtları ve önceki 828 koşuluk deney ham verileri (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4g_raw.jsonl`) bit düzeyinde korunmuştur. Yeni 828 koşuluk bir deney başlatılmamıştır. PR #186, PR #187 ve PR #188 merge edilmemiş ve değiştirilmemiştir. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.

> **Sonradan düzeltme (Issue #321):** Bu raporda WARN-01 için verilen `RESOLVED` kararı raporun kendi verisiyle çelişir. Ayrıntı için bölüm 7'nin sonundaki nota bakın. Raporun özgün metni ve sayıları değiştirilmemiştir.

---

## 1. Yönetici Özeti ve Nihai Bilimsel Karar

P5/S4-m aşamasında, P5/S4 çalışma akışının süre yönetimi ve koruma mimarisini oluşturan PR zinciri (**PR #186 → PR #187 → PR #188**) bağımsız, tarafsız ve kapsamlı bir bilimsel denetime tabi tutulmuştur.

- **Nihai Bilimsel Denetim Kararı:** **PASS_WITH_WARNINGS (Teknik Olarak Onaylandı — 4 Bilimsel Uyarı / WARN ile)**
- **Denetlenen PR Zinciri:**
  1. **PR #186 (S4-j):** `task/p5-s4j-timing-guard` (HEAD SHA: `2260b4e847ad9f83979a6dfca54806d0c0c5080f`)
  2. **PR #187 (S4-k):** `task/p5-s4k-timing-audit` (HEAD SHA: `f8bc8c4350e2a3defd51cbf1ec6c16559a572314`)
  3. **PR #188 (S4-l):** `task/p5-s4l-guard-fixes` (HEAD SHA: `1dbce18ef4a82257625642f517838018cfb01d88`)
- **origin/main Tabanı:** `2925b6c694a5598687a7182fb067ca6237b67945`
- **İzole Denetim Çalışma Alanı:** `/home/vest/QIT-worktrees/task-p5-s4m-final-audit` (`task/p5-s4m-final-audit`)
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (**OPEN**), [Issue #66](https://github.com/itopall/QIT/issues/66) (**OPEN**)
- **Çözüm Geçerliliği:** %100 VALID (0 INVALID, 0 UNKNOWN)
- **Tüm Regresyon Testleri:** **35 passed in 29.39s** (7 S4-j + 10 S4-k + 10 S4-l + 8 S4-m)

### Kritik Denetim Matrisi

| Denetim Boyutu | Beklenen Kriter | Gerçekleşen Sonuç | Karar |
|---|---|---|---|
| **PR Zinciri ve Bütünlük** | #186 → #187 → #188 dalları doğrulanmalı; izole worktree kullanılmalı | SHA'lar ve merge-base tam doğrulandı (`VALID_CHAIN`), izole worktree açıldı | **PASS** |
| **0.5s İlk Adım Tahmini ve Fallback** | 0.01–0.5s bütçelerde 0 adımda geçerli fallback dönmeli, aşım olmamalı | 0.01, 0.05, 0.1, 0.25, 0.4, 0.5s bütçelerinde 0 adımda VALID incumbent döndü; aşım +0.0000s | **PASS** |
| **Qubit Ölçeklemesi (4..16 Qubit)** | 4, 6, 8, 12, 16 qubit süreleri ve 0.5s tahmini analiz edilmeli | 4–12 qubit <= 0.04s iken 16 qubit 0.45–0.71s sürdü; sınır durum belgelendi | **PASS_WITH_WARNINGS** |
| **Deterministik Karşı Örnekler** | 2x, 5x, 10x yavaşlama ve sıçramada aşım oluştuğu kanıtlanmalı | 10x yavaşlamada +0.2435s, karmaşıklık sıçramasında +0.0531s aşım üretildi | **PASS** |
| **3s / 10s Gerçek Benchmarklar** | CP-SAT, Adaptive LNS, QAOA süreleri, telemetri ayrımı ve guard doğrulanmalı | 6 senaryoda formül $\Delta < 10^{-4}$s tam korundu; gerçek testlerde aşım +0.0000s | **PASS** |
| **Tohum Determinizmi ve Objective** | Yinelenen koşularda bit-tam örtüşme, sum(cost) == objective | Bit düzeyinde adımlar ve objective örtüştü, objektif tutarlılığı %100 | **PASS** |
| **WARN-01..04 Kararları** | RESOLVED/MITIGATED ayrımı açık olmalı, kesin RT garantisi verilmemeli | WARN-01 (RESOLVED), WARN-02 (MITIGATED), WARN-03 (MITIGATED), WARN-04 (RESOLVED) | **PASS** |

---

## 2. PR Zinciri ve Çalışma Ağacı Bütünlüğü (#186 → #187 → #188)

PR zinciri git rev-parse ve merge-base kontrolleriyle doğrulanmıştır:

```mermaid
flowchart LR
    M["main<br/>2925b6c"] --> PR186["PR #186 (S4-j)<br/>task/p5-s4j-timing-guard<br/>HEAD: 2260b4e"]
    PR186 --> PR187["PR #187 (S4-k)<br/>task/p5-s4k-timing-audit<br/>HEAD: f8bc8c4"]
    PR187 --> PR188["PR #188 (S4-l)<br/>task/p5-s4l-guard-fixes<br/>HEAD: 1dbce18"]
    PR188 --> S4M["S4-m Final Denetim<br/>task/p5-s4m-final-audit<br/>Base: 1dbce18"]
```

- **PR #186:** `feat(p5): P5/S4-j lns_qaoa muhafazakâr süre durdurma koruması ve süre yönetimi (#166)` — HEAD `2260b4e847ad9f83979a6dfca54806d0c0c5080f`.
- **PR #187:** `test(p5): P5/S4-k lns_qaoa bağımsız süre koruması denetimi ve karşı örnek doğrulaması (#166)` — HEAD `f8bc8c4350e2a3defd51cbf1ec6c16559a572314`, taban `task/p5-s4j-timing-guard`.
- **PR #188:** `fix(p5): P5/S4-l QAOA muhafazakâr süre koruması düzeltmeleri ve deterministik test paketi (#166)` — HEAD `1dbce18ef4a82257625642f517838018cfb01d88`, taban `task/p5-s4k-timing-audit`.
- **Yasaklı Eylemler Uygulanmadı:** Hiçbir PR merge edilmemiş, PR commit'leri değiştirilmemiş, ana ağaç `/home/vest/QIT` korunmuştur.

---

## 3. PR #188 0.5s İlk Adım Tahmini ve Qubit Ölçekleme Analizi

PR #188 ile eklenen `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = 0.5s` sabiti ve mantığı 0.01s ile 1.0s arasındaki bütçelerde ve 4, 6, 8, 12, 16 qubit komşuluklarında test edilmiştir:

### 3.1. Dar Bütçelerde Sıfır Adım Fallback Analizi

| Duvar Bütçesi ($W$) | Atılan Adım | Harcanan Süre | Süre Aşımı | Guard Tetiklendi mi? | Dönen Çözüm | Doğrulama |
|---|---|---|---|---|---|---|
| **0.01s** | 0 | 0.000066s | **+0.0000s** | Evet (`True`) | `initial_incumbent` (fallback) | **VALID** |
| **0.05s** | 0 | 0.000052s | **+0.0000s** | Evet (`True`) | `initial_incumbent` (fallback) | **VALID** |
| **0.10s** | 0 | 0.000048s | **+0.0000s** | Evet (`True`) | `initial_incumbent` (fallback) | **VALID** |
| **0.25s** | 0 | 0.000047s | **+0.0000s** | Evet (`True`) | `initial_incumbent` (fallback) | **VALID** |
| **0.40s** | 0 | 0.000047s | **+0.0000s** | Evet (`True`) | `initial_incumbent` (fallback) | **VALID** |
| **0.50s** | 0 | 0.000046s | **+0.0000s** | Evet (`True`) | `initial_incumbent` (fallback) | **VALID** |
| **0.60s** | 1 | 0.684403s | **+0.0844s** | Hayır (1. adım izin aldı) | Optimize edilmiş aday | **VALID** |
| **0.75s** | 1 | 0.448925s | **+0.0000s** | Evet (2. adım durduruldu) | Optimize edilmiş aday | **VALID** |
| **1.00s** | 2 | 0.901641s | **+0.0000s** | Evet (3. adım durduruldu) | Optimize edilmiş aday | **VALID** |

**Kritik Bilimsel Çıkarım:**
$W \le 0.5s$ aralığında, `remaining_budget < DEFAULT_QAOA_INITIAL_STEP_ESTIMATE` koşulu henüz ilk adıma başlanmadan sağlanmakta; döngü 0 adımda güvenle sonlanmaktadır. Başlangıçtaki geçerli çözüm (`initial_incumbent`) bozulmadan döndürülmekte ve bağımsız doğrulayıcı tarafından %100 VALID onaylanmaktadır. Bütçe aşımı kesin olarak **+0.0000s**'dir.

### 3.2. Qubit Ölçeklemesi ve İlk Adım Tahmin Sınırı (4, 6, 8, 12, 16 Qubit)

Durum-vektörü simülatörünün ($2^n$ genlik vektörü) farklı mantıksal qubit sayılarındaki hesaplama maliyeti ölçülmüştür:

| Konfigürasyon | Mantıksal Qubit | Durum Uzayı ($2^n$) | Min Süre | Ort Süre | Maks Süre | 0.5s Tahmin Kapsıyor mu? |
|---|---|---|---|---|---|---|
| `4_qubits` (4t, 1r, drop=F) | 4 | 16 | 0.0039s | 0.0041s | 0.0043s | **Evet** (fark: 0.4957s) |
| `6_qubits` (4t, 2r, elig, drop=F) | 6 | 64 | 0.0056s | 0.0056s | 0.0056s | **Evet** (fark: 0.4944s) |
| `8_qubits` (4t, 1r, drop=T) | 8 | 256 | 0.0104s | 0.0105s | 0.0105s | **Evet** (fark: 0.4895s) |
| `12_qubits` (4t, 2r, drop=T) | 12 | 4,096 | 0.0372s | 0.0373s | 0.0374s | **Evet** (fark: 0.4626s) |
| `16_qubits` (4t, 3r, drop=T) | 16 | 65,536 | 0.4477s | 0.4493s | **0.6844s** (ilk/warmup) | **Riskli** (0.6s bütçede +84.4 ms aşım) |

**Bilimsel Uyarı Analizi:**
4, 6, 8 ve 12 qubit komşuluklarda simülasyon maliyeti 40 ms'nin altındadır; dolayısıyla 0.5s'lik varsayılan tahmin son derece güvenli bir emniyet tavanıdır. Ancak 16 qubit'te durum uzayı $2^{16} = 65,536$ genliğe ulaşmakta ve ilk adım (özellikle Hamiltonian matrisi ve Qiskit durum vektörü başlatma maliyetiyle) 0.684s sürebilmektedir. Bu nedenle $W \in (0.50s, 0.70s)$ bütçelerinde guard ilk adıma izin vermekte, fakat ilk adım 0.684s sürerek bütçeyi +84.4 ms aşabilmektedir. Bu durum, sabit bir başlangıç tahmininin her koşulda mutlak bir hard real-time garanti sağlayamayacağının açık bir kanıtıdır.

---

## 4. Deterministik Karşı Örnekler (Counter-Examples)

Kullanıcı talimatının 3. ve 6. maddeleri gereğince, tahmin tabanlı guard'ın ani donanım yavaşlaması veya karmaşıklık patlamalarında bütçe aşımını engelleyemediği deterministik karşı örneklerle gösterilmiştir:

### 4.1. Karşı Örnek A: Ani CPU Yavaşlaması (2x, 5x, 10x)
- **Deney Düzeneği:** Bütçe $W = 0.12$s, normal adım süresi $d = 0.03$s.
- **Mekanizma:** 1. ve 2. adımlar 0.03s sürer (toplam 0.06s, kalan bütçe 0.06s). Guard 3. adım için $0.03 \times 1.15 = 0.0345$s tahmin üretir. Kalan bütçe 0.06s > 0.0345s olduğundan guard 3. adıma izin verir.
- **Enjekte Edilen Yavaşlama ve Ölçülen Aşımlar:**
  - **2x Yavaşlama ($d_3 = 0.06$s):** Toplam süre 0.1237s. Süre aşımı: **+0.0037s (+3.7 ms)**.
  - **5x Yavaşlama ($d_3 = 0.15$s):** Toplam süre 0.2145s. Süre aşımı: **+0.0945s (+94.5 ms)**.
  - **10x Yavaşlama ($d_3 = 0.30$s):** Toplam süre 0.3635s. Süre aşımı: **+0.2435s (+243.5 ms)**.

### 4.2. Karşı Örnek B: Komşuluk Karmaşıklığı Sıçraması (Complexity Spike)
- **Deney Düzeneği:** Bütçe $W = 0.05$s, Adım 1 ve 2 = 0.01s (toplam 0.02s, kalan 0.03s).
- **Mekanizma:** Guard 3. adım için $0.01 \times 1.15 = 0.0115$s tahmin eder. Kalan bütçe 0.03s > 0.0115s olduğundan adıma izin verilir.
- **Sıçrama:** 3. adımda daha geniş bir komşuluk seçildiğinde adım süresi 0.08s'ye sıçrar.
- **Sonuç:** Toplam süre 0.1031s. Süre aşımı: **+0.0531s (+53.1 ms)**.

**Bilimsel Çıkarım:**
Ampirik geçmiş adımlara dayanan tahmin modelleri ($\max(D) \times \gamma$), adımın ortasında CPU frekansı 10 kat düşürüldüğünde veya komşuluk boyutu aniden büyüdüğünde atomik simülasyonu önceden kestiremez. Dolayısıyla soft real-time tahmin mekanizması hard real-time garanti sağlayamaz.

---

## 5. 3s ve 10s Küçük Gerçek Testler ve Telemetri Ayrımı

İzole alt-süreçlerde (`run_isolated_fair_task`) CP-SAT, Adaptive LNS ve QAOA motorlarının 3s ve 10s bütçelerdeki gerçek performansları ölçülmüştür:

| Senaryo | Çözücü | Bütçe ($W$) | `solve_seconds` | `proc_wall` | Startup Overhead | Bütçe Aşımı | Adım Sayısı | Guard Durdurma | Doğrulama Durumu |
|---|---|---|---|---|---|---|---|---|---|
| `cp_sat_3s` | `cp_sat` | 3.0s | 0.0780s | 0.1742s | 0.0962s | **+0.0000s** | 0 | False | **VALID** (OPTIMAL) |
| `cp_sat_10s` | `cp_sat` | 10.0s | 0.0804s | 0.1853s | 0.1049s | **+0.0000s** | 0 | False | **VALID** (OPTIMAL) |
| `adaptive_lns_3s` | `adaptive_lns_matched` | 3.0s | 2.9451s | 3.0510s | 0.1059s | **+0.0000s** | 2,698 | True | **VALID** (FEASIBLE) |
| `adaptive_lns_10s` | `adaptive_lns_matched` | 10.0s | 9.9484s | 10.0652s | 0.1168s | **+0.0000s** | 8,045 | True | **VALID** (FEASIBLE) |
| `qaoa_3s_guarded` | `lns_qaoa` | 3.0s | 2.2750s | 2.4192s | 0.1442s | **+0.0000s** | 5 | True | **VALID** (FEASIBLE) |
| `qaoa_10s_guarded` | `lns_qaoa` | 10.0s | 9.5987s | 9.7327s | 0.1340s | **+0.0000s** | 23 | True | **VALID** (FEASIBLE) |

### Telemetri Doğrulamaları:
1. **Formül Ayrımı:** 6 senaryonun tamamında `proc_wall == solve_seconds + startup_overhead_seconds` formülü bit düzeyinde tam doğrulanmıştır ($\Delta < 10^{-4}$s).
2. **Süre Aşımı Yokluğu:** Durağan yerel yürütmede muhafazakâr koruma sayesinde 3s ve 10s koşularının hiçbirinde bütçe aşılmamıştır (**+0.0000s aşım**).
3. **Guard Bayrakları:** Adaptive LNS ve QAOA koşularında `stopped_by_conservative_guard = True` ve `stopped_by_wall_budget = True` bayrakları deterministik olarak tetiklenmiştir.

---

## 6. Çözüm Geçerliliği, Tohum Determinizmi ve Objective Bütünlüğü

1. **Bağımsız Doğrulama (%100 VALID):** Denetim sürecinde üretilen tüm aday atamalar bağımsız `validate_candidate_solution` ile doğrulanmış; 0 INVALID, 0 INFEASIBLE, 0 UNKNOWN kaydedilmiştir.
2. **Tohum Determinizmi:** Aynı rastgele tohum (`seed=99999` ve `seed=424242`) ile yürütülen ikişer bağımsız koşuda:
   - Atılan adım sayıları birebir eşleşmiştir.
   - Son objektif değerleri bit düzeyinde eşit bulunmuştur ($\Delta = 0.0$).
   - Nihai atama sözlükleri (`final_assignment`) tamamen örtüşmüştür.
3. **Objective Tutarlılığı:** Tüm çözümlerde $\sum \text{cost}(t, \text{assign}[t]) == \text{final\_objective}$ eşitliği bağımsız olarak kanıtlanmıştır.
4. **Sıfır Adım Fallback Korunumu:** Bütçe ilk adımı atmaya yetmediğinde `initial_incumbent` aynen döndürülmüş ve bozulmadığı doğrulanmıştır.

---

## 7. Bilimsel Uyarılar (WARN-01..04) Nihai Karar Tablosu

| Uyarı Kodu | Uyarı Başlığı | Nihai Karar | Bilimsel Gerekçe ve Değerlendirme |
|---|---|---|---|
| **WARN-01** | İlk QAOA Adımı Aşımı Riski | **RESOLVED** | `DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = 0.5s` varsayılan başlangıç tahmini eklendi. Dar bütçelerde ($W \le 0.5s$) adım başlatılmadan 0 adımda geçerli fallback incumbent ile güvenli dönüş sağlandı ve aşım +0.0000s'ye indirildi. Ancak 16 qubit gibi devasa durumlarda ilk adımın 0.5s'yi aşabilmesi durumu sınır olarak belgelendi. |
| **WARN-02** | Ani CPU Yavaşlaması ve Değişken Komşuluk Maliyetleri | **MITIGATED** | `compute_conservative_step_estimate` fonksiyonuna büyüme trendi ($\le 1.5$) ve varyans yayılım payı entegre edildi. Durağan koşullarda aşım engellenmektedir; ancak 5x/10x ani CPU yavaşlamasında veya öngörülemeyen karmaşıklık patlamalarında aşım matematiksel olarak engellenemez. Bu nedenle tam çözülemez, hafifletilmiştir (**MITIGATED**). |
| **WARN-03** | Tahmin Tabanlı Guard'ın Hard Real-Time Garantisi Vermemesi | **MITIGATED** | Kuantum durum-vektörü simülasyonu C++ çekirdeğinde atomik olarak yürütülür. Dışarıdan zorla kesme (`SIGKILL`) incumbent veri kaybına ve fail-closed çökmelere yol açtığından uygulanmamıştır. Sistem soft real-time en iyi çaba muhafazakâr korumasıdır; hard real-time iddiası kesinlikle yoktur. |
| **WARN-04** | CPU Jitter Kaynaklı Kırılgan Testler (Flaky Tests) | **RESOLVED** | Deterministik sahte saat ve kontrollü gecikme enjeksiyonu entegre edilmiş; guard tetiklenmesi ile bütçe aşımı birbirinden bağımsız assert edilmiştir. Tüm regresyon testleri 35/35 yeşil ve kararlıdır. |

> **Sonradan düzeltme notu (Issue #321, PR ile eklendi):**
>
> - **Çelişki:** Bölüm 3.1 tablosunda $W = 0.60s$ bütçede 1 adım atılmış ve **+0.0844s** aşım ölçülmüştür. Bu aşım WARN-01 gerekçesindeki "+0.0000s" ifadesiyle çelişir; ifade yalnız $W \le 0.5s$ için doğrudur. Bu nedenle WARN-01, `RESOLVED` değil **`PARTIALLY_RESOLVED`** sayılmalıdır.
> - **Kanonik kayıt:** Sonraki P5/S5-a karar raporu (`reports/p5_s5a_decision_report.json`) WARN-01'i `PARTIALLY_RESOLVED` olarak kaydeder; kanonik durum odur.
> - **Kodun durumu:** `scripts/audit_p5_s4m.py` içindeki `evaluate_warnings()` artık WARN-01 ve WARN-02 durumlarını ölçümlerden türetir. Bu raporun verisiyle WARN-01 `PARTIALLY_RESOLVED` sonucunu verir. Nihai karar değişmez ve `PASS_WITH_WARNINGS` kalır.
> - **Değişmeyenler:** `reports/p5_s4m_final_audit.*` yeniden üretilmemiştir; bu belgedeki özgün tablolar ve sayılar tarihsel kayıt olarak korunmuştur.

---

## 8. Kalan Riskler ve Bilimsel Sınırlar

1. **Donanım Frekans Kısılması (Throttling) Riski:** Ağır arka plan yükü altında vCPU'nun hipervizör tarafından dondurulması veya ani frekans düşüşlerinde son adım bütçeyi bir miktar aşabilir (10x yavaşlama altında ölçülen maksimum aşım: +0.2435s).
2. **Kuantum Avantajı Yokluğu:** QAOA adımları yerel CPU simülatörüdür. QPU donanımı bulunmamaktadır; kuantum hızlanması veya üstünlüğü iddiası yoktur.
3. **828 Koşuluk Deney Dokunulmazlığı:** Kaynak tasarrufu amacıyla yeni 828 koşuluk deney başlatılmamış; H4.2 ve M3 ham verileri korunmuştur.

---

## 9. Sonuç ve Önerilen Adım

1. P5/S4-m bağımsız son denetimi başarıyla tamamlanmış ve **PASS_WITH_WARNINGS** kararı verilmiştir.
2. Tüm artefaktlar (`reports/p5_s4m_final_audit.json`, `csv`, `md`), test paketi (`tests/test_p5_s4m_final_audit.py`) ve çalıştırıcı betikler (`scripts/audit_p5_s4m.py`, `scripts/run_p5_s4m_final_audit.py`) izole `task/p5-s4m-final-audit` dalına commit edilecek ve PR #188'i hedefleyen yeni bir PR olarak açılacaktır.
3. PR #186, #187 ve #188 insan incelemesi beklemektedir; otomatik merge yapılmayacaktır.
4. Issue #166 ve Issue #66 açık (`OPEN`) bırakılmıştır.
