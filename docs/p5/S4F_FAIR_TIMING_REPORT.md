# P5/S4-f — Süre Yönetimi ve Adil Karşılaştırma Düzeltme Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir Ar-Ge deney altyapısı düzeltmesidir. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** Deneyde kullanılan `lns_qaoa` yöntemi gerçek bir kuantum donanımı (QPU) değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (1024 shot); ölçülen tüm süreler yerel simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a/b/c/d/e kayıtları ve önceki 828 koşuluk ham veri dosyaları bit düzeyinde korunmuştur.

---

## 1. Yönetici Özeti ve Nihai Karar

- **Görev:** P5/S4-f Süre Yönetimi ve Adil Karşılaştırma Düzeltmesi (WARN-01 ve WARN-02 giderimi).
- **Referans PR'lar ve Belgeler:**
  - [PR #180](https://github.com/itopall/QIT/pull/180) (`task/p5-s4d-experiment`) — S4-d 828 Koşuluk Ana Deney
  - [PR #181](https://github.com/itopall/QIT/pull/181) (`task/p5-s4e-audit`) — S4-e Bağımsız Bilimsel Denetim Raporu
  - [`docs/p5/S4E_INDEPENDENT_AUDIT_REPORT.md`](docs/p5/S4E_INDEPENDENT_AUDIT_REPORT.md)
  - [`reports/p5_s4e_audit.json`](reports/p5_s4e_audit.json)
- **Çalışma Alanı / Dalı:** İzole worktree `/home/vest/QIT-worktrees/p5-s4f-fair-timing` (`task/p5-s4f-fair-timing`), PR #181 HEAD commit'inden (`31c3e44`) dallandırıldı; `main` ve açık PR'lara dokunulmadı.
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (AÇIK), [Issue #66](https://github.com/itopall/QIT/issues/66) (AÇIK).
- **Nihai Karar:** **PASS (Adil Süre Altyapısı ve Pilot Doğrulaması Başarılı — Tam 828 Koşuluk Deney İnsan Onayına Hazır)**.

---

## 2. Denetim Bulgularının Düzeltilmesi (WARN-01 ve WARN-02)

P5/S4-e bağımsız bilimsel denetiminde tespit edilen iki metodolojik uyarı (WARN-01 ve WARN-02) kökten çözülmüştür:

### A. WARN-01 Düzeltmesi (`adaptive_lns_matched` Aktif Duvar Süresi Kontrolü)

- **Kök Neden (S4-d):** Klasik `adaptive_lns_matched` kolunda iç arama döngüsü dinamik `time.perf_counter() <= wall_budget` kontrolü ile durdurulmamış; $S_{\max}=7000$ (3s) veya $S_{\max}=22000$ (10s) adımların tamamı çalıştırıldıktan sonra geriye dönük `cost_at_wall` fonksiyonu ile budanmıştı. Bu durum 10 saniyelik bütçede alt-sürecin ortalama 20.17 saniye çalışmasına ve 5 koşunun $3 \times W$ (30s) öldürme sınırına takılarak TIMEOUT almasına yol açmıştı.
- **Uygulanan Düzeltme:**
  - `qit_solver/decomposition.py` içindeki `run_adaptive_decomposition_harness` fonksiyonuna `wall_budget` parametresi eklendi.
  - Arama döngüsünde her adım **öncesinde** `time.perf_counter() - t_wall_start >= wall_budget` kontrolü uygulandı. Bütçe dolduğu anda döngü hemen ve güvenli biçimde sonlandırılır (`stopped_by_wall_budget = True`).
  - Her adım tamamlandığında geçen süre denetlenir; adımların bütçeyi aşması durumunda bu aşım `budget_overshoot_seconds` ile açıkça telemetriye işlenir (hiçbir adım geriye dönük silinmez veya gizlenmez).
- **Doğrulama Sonucu:**
  - 10 saniyelik standart bütçede ortalama `proc_wall` süresi **20.29 saniyeden 10.72 saniyeye indi** (%47.2 tasarruf).
  - Süreç süresi, algoritma bütçesi (10.0s) + başlatma ek maliyeti (~0.66s) + doğrulama süresi (~0.06s) ile tam örtüşmektedir.
  - S4-d'de timeout alan `ctl_n60_low_s20435418` ve `mid_n100_low_s20308714` problemleri S4-f altında sırasıyla 3.16s ve 3.63s'de başarıyla tamamlandı (TIMEOUT = 0).

### B. WARN-02 Düzeltmesi (`lns_qaoa` Sabit Adım Tavanı Erken Duruşu)

- **Kök Neden (S4-d):** `lns_qaoa` için belirlenen $S_{\max}=16$ (3s) ve $S_{\max}=40$ (10s) sabit adım sınırları, adımların hızlı tamamlandığı durumlarda bütçe tükenmeden algoritmayı erken durdurmuştu (3s'de %19.2, 10s'de %41.9 erken duruş oranı).
- **Uygulanan Düzeltme:**
  - `qit_solver/decomposition.py` içindeki `run_decomposition_harness` fonksiyonuna `wall_budget` parametresi eklendi.
  - Sabit 16/40 tavanı yerine güvenli yüksek adım tavanları ($S_{\max}=500$ [3s], $S_{\max}=1000$ [10s]) tanımlandı (`calculate_s_max_fair`).
  - Aday komşuluk havuzunun adım sayısından küçük olduğu durumlarda deterministik indeks döngüsü (`(step_idx - 1) % len(neighborhood_tuples)`) kurularak algoritmanın bütçe dolana kadar kesintisiz çalışması sağlandı.
  - Her adım öncesinde monotonic `perf_counter` ile duvar süresi kontrolü uygulandı; erken duruş tespiti (`early_stopping_by_step_cap`) telemetriye eklendi.
- **Doğrulama Sonucu:**
  - Pilottaki tüm `lns_qaoa` koşularında erken duruş oranı **%0.0'a indirildi**.
  - 10 saniyelik standart bütçede QAOA çözücüsü tam bütçe boyunca çalıştı (ortalama `solve_seconds` = 10.21s, `proc_wall` = 10.99s); adım sayısı 24–25 adımda güvenli biçimde bütçeyi doldurdu.

---

## 3. Ayrıştırılmış Telemetri ve Süreç Maliyetleri

S4-f protokolünde, süreç başlatma ve algoritma süreleri birbirinden kesin olarak ayrılmıştır:

1. **`solve_seconds` (Algoritma Çalışma Süresi):** Yalnızca çözücü motorunun (`CPSATSolverAdapter`, `run_adaptive_decomposition_harness` veya `run_decomposition_harness`) çalıştığı aktif süredir.
2. **`proc_wall` (Toplam Alt-Süreç Duvar Süresi):** Python yorumlayıcısının başlatılması, kütüphane içe aktarımları, `RLIMIT_AS` uygulanması, problem üretimi, zayıf başlangıç çözümü oluşturma, algoritma çözümü ve JSON çıktısının yazılması dahil tüm süreç süresidir.
3. **`startup_overhead_seconds` (Başlatma ve Hazırlık Maliyeti):** $\text{proc\_wall} - \text{solve\_seconds}$ farkıdır.
   - Pilotta ölçülen ortalama süreç başlatma maliyeti: **0.660 saniye**.
4. **`budget_overshoot_seconds` (Tek Adım Aşımı):** Bir adım başladığında bütçe dolmamışken, adımın bitişiyle bütçenin aşılması durumundaki farktır. Pilotta ölçülen maksimum adım aşımı **0.3922 saniye** (bir QAOA simülasyon adımı) olup, sonuçlar geriye dönük budanmaksızın açıkça kaydedilmiştir.
5. **`cost_at_wall`:** $t \le wall\_budget$ anındaki incumbent durumu hem adil geriye dönük karşılaştırma hem de anytime analiz için saklanmaya devam etmektedir.

---

## 4. Pilot Karşılaştırma Sonuçları (S4-f vs S4-d)

Pilot deney, 3 katman (`ctl_n60_low`, `mid_n100_low`, `hard_n120_low`), 3 çözücü (`cp_sat`, `adaptive_lns_matched`, `lns_qaoa`), 2 bütçe (3s, 10s) ve 2 timeout regresyon problemi üzerinde toplam 20 koşu ile yürütülmüştür:

| Problem / Koşu Anahtarı | Çözücü | Bütçe | S4-d `proc_wall` | S4-f `proc_wall` | S4-f `solve_sec` | S4-f Startup | S4-f Amaç | Durum |
|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low_s20261200` | `cp_sat` | tight (3s) | 2.65 s | 2.76 s | 2.56 s | 0.20 s | 223.0 | **VALID** |
| `ctl_n60_low_s20261200` | `cp_sat` | standard (10s) | 2.66 s | 2.76 s | 2.56 s | 0.20 s | 223.0 | **VALID** |
| `ctl_n60_low_s20261200` | `adaptive_lns_matched` | tight (3s) | 5.56 s | 3.20 s | 3.00 s | 0.20 s | 223.0 | **VALID** |
| `ctl_n60_low_s20261200` | `adaptive_lns_matched` | standard (10s) | 20.30 s | **10.27 s** | 10.00 s | 0.27 s | 223.0 | **VALID** |
| `ctl_n60_low_s20261200` | `lns_qaoa` | tight (3s) | 7.15 s | 3.35 s | 3.16 s | 0.19 s | 702.0 | **VALID** |
| `ctl_n60_low_s20261200` | `lns_qaoa` | standard (10s) | 16.92 s | 10.50 s | 10.31 s | 0.19 s | 659.0 | **VALID** |
| `mid_n100_low_s20261200` | `cp_sat` | tight (3s) | 2.73 s | 2.76 s | 2.10 s | 0.66 s | 326.0 | **VALID** |
| `mid_n100_low_s20261200` | `cp_sat` | standard (10s) | 6.75 s | 6.78 s | 6.12 s | 0.66 s | 326.0 | **VALID** |
| `mid_n100_low_s20261200` | `adaptive_lns_matched` | tight (3s) | 6.22 s | 3.66 s | 3.00 s | 0.66 s | 326.0 | **VALID** |
| `mid_n100_low_s20261200` | `adaptive_lns_matched` | standard (10s) | 19.95 s | **10.66 s** | 10.00 s | 0.66 s | 326.0 | **VALID** |
| `mid_n100_low_s20261200` | `lns_qaoa` | tight (3s) | 7.54 s | 3.81 s | 3.15 s | 0.66 s | 1256.0 | **VALID** |
| `mid_n100_low_s20261200` | `lns_qaoa` | standard (10s) | 17.28 s | 10.84 s | 10.16 s | 0.68 s | 1216.0 | **VALID** |
| `hard_n120_low_s20261200` | `cp_sat` | tight (3s) | 2.77 s | 2.80 s | 1.57 s | 1.23 s | 390.0 | **VALID** |
| `hard_n120_low_s20261200` | `cp_sat` | standard (10s) | 7.64 s | 7.67 s | 6.44 s | 1.23 s | 390.0 | **VALID** |
| `hard_n120_low_s20261200` | `adaptive_lns_matched` | tight (3s) | 6.88 s | 4.24 s | 3.00 s | 1.24 s | 392.0 | **VALID** |
| `hard_n120_low_s20261200` | `adaptive_lns_matched` | standard (10s) | 20.61 s | **11.23 s** | 10.00 s | 1.23 s | 390.0 | **VALID** |
| `hard_n120_low_s20261200` | `lns_qaoa` | tight (3s) | 8.21 s | 4.66 s | 3.36 s | 1.30 s | 1545.0 | **VALID** |
| `hard_n120_low_s20261200` | `lns_qaoa` | standard (10s) | 18.41 s | 11.62 s | 10.39 s | 1.23 s | 1498.0 | **VALID** |
| `ctl_n60_low_s20435418` (Reg.) | `adaptive_lns_matched` | tight (3s) | **9.01 s (TIMEOUT)** | **3.16 s** | 3.00 s | 0.16 s | 223.0 | **VALID (Kurtarıldı)** |
| `mid_n100_low_s20308714` (Reg.) | `adaptive_lns_matched` | tight (3s) | **9.00 s (TIMEOUT)** | **3.63 s** | 3.00 s | 0.63 s | 326.0 | **VALID (Kurtarıldı)** |

### Başlıca Bulgular:
1. **Sıfır Timeout (0/20):** S4-d'de zaman aşımına uğrayan 2 sorunlu problem, aktif süre kesintisi sayesinde 3.16s ve 3.63s'de başarıyla çözüldü ve doğrulandı.
2. **Sıfır Erken Duruş (0/20, %0.0):** Sabit 16/40 tavanı kalktığı için QAOA bütçeyi tam kullandı; hiçbir koşu erken durmadı.
3. **Çözüm Kalitesi Eşliği:** Klasik çözücülerin ulaştığı amaç fonksiyonu değerleri S4-d ile tamamen özdeş kaldı (çünkü S4-d'de `cost_at_wall` zaten $t \le W$ anını alıyordu).
4. **Süreç Zamanı Tasarrufu:** 10 saniyelik bütçede klasik LNS için süreç duvar süresi ortalama 20.29 saniyeden 10.72 saniyeye inerek %47.2 tasarruf sağlandı.

---

## 5. Güvenlik, Bellek ve Korunan Ağaç Kriterleri

- **512 MiB RLIMIT_AS:** Tüm alt-süreçlerde bellek sınırı içe aktarmalardan önce uygulanmış, maksimum RSS 89.5 MiB seviyesinde kalarak 422 MiB güvenlik payı bırakmıştır.
- **Fail-Closed Doğrulayıcı:** 20 pilot koşusunun tamamı bağımsız `validate_candidate_solution` doğrulayıcısından `VALID` onayı almıştır; kural dışı çözümlerin reddedildiği test edilmiştir.
- **Kesinti ve Resume Güvencesi:** `CheckpointStore` `fcntl.flock` dosya kilidi ile çalışmış, kesintiden sonra çift koşu üretmeksizin kaldığı yerden devam etmiştir.
- **Önceki Verilerin Dokunulmazlığı:** S4-d'nin 828 satırlık ham `reports/p5_s4d_raw.jsonl`, `p5_s4d_results.csv` ve `p5_s4d_results.json` dosyaları bit düzeyinde korunmuştur; üzerine yazılmamıştır.
- **Tam Test Paketi:** 1711 passed / 1 skipped / 0 failed.

---

## 6. Kalan Bilimsel Riskler ve Tam Deney Onay Talebi

### Kalan Bilimsel Riskler:
1. **Simülasyon Hesaplama Asimetrisi:** `adaptive_lns_matched` CP-SAT alt-çözücüsü ile adım başına ~0.6 ms harcarken, `lns_qaoa` yerel durum-vektörü simülasyonu ile adım başına ~250–350 ms harcamaktadır. Duvar saati eşit olsa bile arama derinliği farkı (~500 kat) korunmaktadır. Bu fark algoritmik değil, yerel simülatör hesaplama maliyetidir.
2. **Kuantum Donanımı (QPU) Yokluğu:** Deney gerçek kuantum gürültüsü, dekoherans veya donanım gecikmesi içermemektedir.

> [!IMPORTANT]
> **İNSAN OPERATÖR ONAY TALEBİ:**
> Tam 828 koşuluk yeni adil deney yürütmesi otomatik olarak **başlatılmamıştır**.
> Bu pilot doğrulaması, altyapı düzeltmeleri ve test paketi insan onayına sunulmuştur. Tam 828 koşuluk deney yalnızca insan operatör onayı sonrası ayrı bir oturumda yürütülmelidir.
