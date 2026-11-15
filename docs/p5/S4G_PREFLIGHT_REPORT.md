# P5/S4-g — Ön Kontrol, Düzeltilmiş Süre Yönetimi ve Deney Hazırlık Raporu (Issue #166)

> **BİLİMSEL FERAGAT VE KAPSAM SINIRI:** Bu çalışma kontrollü yerel bir araştırma ve geliştirme deney altyapısı hazırlığıdır. **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** Deneyde incelenen `lns_qaoa` yöntemi gerçek bir kuantum donanımı (QPU) değil, yerel CPU üzerinde çalışan durum-vektörü simülatörüdür (1024 shot); ölçülen tüm süreler yerel simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c, S4-a/b/c/d/e/f kayıtları ve önceki 828 koşuluk ham veri dosyaları (`reports/p5_s4d_raw.jsonl`, `reports/p5_s4d_results.csv`, `reports/p5_s4d_results.json`) dokunulmazdır ve bit düzeyinde korunmuştur.

---

## 1. Yönetici Özeti ve Nihai Karar

- **Görev:** P5/S4-g Ön Kontrol, Düzeltilmiş Süre Yönetiminin 828 Koşuluk Yürütücüye Bağlanması ve Deney Hazırlığı.
- **Referans PR'lar ve Belgeler:**
  - [PR #180](https://github.com/itopall/QIT/pull/180) (`task/p5-s4d-experiment`) — S4-d 828 Koşuluk İlk Ana Deney
  - [PR #181](https://github.com/itopall/QIT/pull/181) (`task/p5-s4e-audit`) — S4-e Bağımsız Bilimsel Denetim Raporu
  - [PR #182](https://github.com/itopall/QIT/pull/182) (`task/p5-s4f-fair-timing`) — S4-f Süre Yönetimi ve Adil Karşılaştırma Düzeltmesi
  - [`docs/p5/S4F_FAIR_TIMING_REPORT.md`](docs/p5/S4F_FAIR_TIMING_REPORT.md)
  - [`reports/p5_s4f_pilot.json`](reports/p5_s4f_pilot.json)
- **Çalışma Alanı / Dalı:** İzole worktree `/home/vest/QIT-worktrees/task-p5-s4g-preflight` (`task/p5-s4g-preflight`), `origin/main` HEAD commit'inden (`a52dec7`) dallandırıldı; korunan ana repo ve açık PR'lara dokunulmadı.
- **İlişkili Kayıtlar:** [Issue #166](https://github.com/itopall/QIT/issues/166) (AÇIK), [Issue #66](https://github.com/itopall/QIT/issues/66) (AÇIK).
- **Nihai Karar:** **PASS (Ön Kontroller Tamamlandı — Tam 828 Koşuluk Adil Deney İnsan Operatör Onayına Hazır)**.

---

## 2. Süre Yönetimi Entegrasyonu (WARN-01 ve WARN-02 Giderimi)

P5/S4-e denetiminde saptanan ve P5/S4-f pilotunda çözümü doğrulanan iki metodolojik uyarının 828 koşuluk yürütme motoruna entegrasyonu tamamlanmıştır:

1. **WARN-01 Düzeltmesi (Klasik LNS Duvar Süresi Aşımının Engellenmesi):**
   - Eski S4-d yürütücüsünde `adaptive_lns_matched` iç döngüsü duvar bütçesi kontrolü yapmaksızın tüm adımları (7000 veya 22000) çalıştırıyor ve post-hoc `cost_at_wall` ile budanıyordu. Bu durum 10s bütçeli koşularda alt-sürecin ~20 saniye çalışmasına ve 5 koşunun timeout almasına sebep olmuştu.
   - S4-g yürütücüsünde (`qit_solver/p5_s4g_experiment.py`) `run_isolated_fair_task` üzerinden `run_adaptive_decomposition_harness` motoruna aktif `wall_budget` parametresi aktarılmıştır. Arama döngüsü her adım öncesinde `perf_counter` ile duvar bütçesini denetler; bütçe dolduğu an döngü `stopped_by_wall_budget = True` ile derhal ve güvenle sonlandırılır.
   - Adım aşımı `budget_overshoot_seconds` ile şeffaf biçimde telemetriye kaydedilir (hiçbir adım silinmez).

2. **WARN-02 Düzeltmesi (QAOA Sabit 16/40 Adım Erken Duruşunun Kaldırılması):**
   - Eski S4-d manifestinde `lns_qaoa` için tanımlanan $S_{\max}=16$ (3s) ve $S_{\max}=40$ (10s) sınırları, adımlar hızlı tamamlandığında algoritmayı bütçe bitmeden erken durduruyordu.
   - S4-g manifestinde (`reports/p5_s4g_manifest.json`) bu yapay sınırlar kaldırılarak yerlerine güvenli yüksek tavanlar ($S_{\max}=500$ [3s], $S_{\max}=1000$ [10s]) yerleştirilmiştir (`calculate_s_max_fair`).
   - Algoritmanın asıl durdurma mekanizması monotonic `perf_counter` aktif duvar bütçesi olmuştur (`early_stopping_by_step_cap = False`).

---

## 3. Deney Manifesti ve Bütünlük (S4-c ile 1-e-1 Eşleşme)

Yeni deney manifesti (`reports/p5_s4g_manifest.json`), önceki S4-c manifestinin tüm problem ve seed eşleşmelerini bit düzeyinde korur:

- **120 Bağımsız Problem:** 3 katman (`ctl_n60_low`, `mid_n100_low`, `hard_n120_low`) × 40 seed ($20261200 + 11111 \cdot i$).
- **3 Çözücü:** `cp_sat`, `adaptive_lns_matched`, `lns_qaoa`.
- **2 Duvar Saati Bütçesi:** `tight` (3.0s), `standard` (10.0s).
- **720 Birincil Koşu:** 120 problem × 3 çözücü × 2 bütçe (`is_timing_replicate = False`).
- **108 Süre Tekrarı:** İlk 6 seed × 3 katman × 3 çözücü × standard (10s) × 2 ek tekrar (`r1`, `r2`).
- **Toplam:** 828 deterministik koşu.
- **Sıralama:** S4-c'deki `ORDER_SEED = 20261202` SEEDED_SHUFFLE sıralaması ve tüm `run_key` değerleri birebir aynıdır.
- **Dondurulmuş Hash'ler:**
  - `matrix_sha256`: `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1` (S4-c ile %100 özdeş)
  - `manifest_sha256`: `0a797ca986a7844f61aa2776737efdc3753ccb37d81447e2e38e601b821dd1c5`
  - `design_sha256`: `c0bf1aabf4c976fd045c88cb431426aa9f1ca30195610eaa1f09cc928eb4a712`
- **Ayrı Çıktı Dosyaları:**
  - Checkpoint / Ham JSONL: `reports/p5_s4g_raw.jsonl`
  - Sonuç CSV: `reports/p5_s4g_results.csv`
  - İstatistik JSON: `reports/p5_s4g_results.json`
  - Ön Kontrol JSON: `reports/p5_s4g_preflight.json`
  *(S4-d verilerine dokunulmaz, üzerine yazılmaz).*

---

## 4. 9 Kritik Başlangıç Öncesi Kapı Kontrolü (Preflight Gates)

Tüm kontroller otomatik olarak çalıştırılmış ve 9/9 PASS alınmıştır:

| Kapı | Kontrol Edilen Özellik | Beklenti | Ölçülen / Doğrulanan | Durum |
|---|---|---|---|---|
| **Gate 1** | `frozen_artifacts_verified` | Manifest, Matrix ve Design SHA bütünlüğü; 828 tekil koşu; adil S_max değerleri | Manifest SHA, Matrix SHA ve Design SHA eşleşti; 0 eski 16/40/7000/22000 sınırı | **PASS** |
| **Gate 2** | `disk_space_sufficient` | Boş disk alanı $\ge 1\text{ GiB}$ | 36.87 GiB boş alan mevcut | **PASS** |
| **Gate 3** | `rlimit_512_applied` | Alt-süreçte `RLIMIT_AS` 512 MiB sanal bellek tavanı | 512 MiB fail-closed uygulandı, peak RSS 51.3 MiB | **PASS** |
| **Gate 4** | `single_worker_single_thread` | Çevre değişkenleri ile tek iş parçacığı | `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1` | **PASS** |
| **Gate 5** | `checkpoint_resume_verified` | `CheckpointStore` `flock` dosya kilidi ve mükerrer önleme | Atomik append, çift kayıt yok, hash doğrulaması başarılı | **PASS** |
| **Gate 6** | `independent_validator_verified` | Bağımsız çözüm doğrulayıcısı fail-closed çalışma | Geçerli aday $\to$ VALID; Geçersiz aday $\to$ INVALID | **PASS** |
| **Gate 7** | `weak_initial_solution_matched` | Zayıf başlangıç çözümü `all_drop` determinizmi | Matched ve QAOA kolları aynı atama SHA ve aynı başlangıç maliyetini aldı | **PASS** |
| **Gate 8** | `fair_timing_wiring_verified` | Aktif duvar süresi kontrolü ve telemetri ayrımı | LNS duvar süresinde durdu; QAOA erken durmadı; `proc_wall` ve `solve_seconds` ayrıldı | **PASS** |
| **Gate 9** | `deterministic_reproducibility` | İki bağımsız koşuda sonuç determinizmi | Çözüm ve amaç değeri birebir özdeş | **PASS** |

---

## 5. Deterministik Hafif Smoke Test Sonuçları

Tam 828 koşuyu başlatmadan önce 3 çözücü ile 0.5 saniyelik hafif dikey dilim testi gerçekleştirilmiştir:

| Çözücü | Problem | Bütçe | Alt-Süreç Duvarı (`proc_wall`) | Çözücü Süresi (`solve_sec`) | Başlatma Ek Maliyeti | Amaç | Doğrulama |
|---|---|---|---|---|---|---|---|
| `cp_sat` | `ctl_n60_low_s20261200` | 0.5s | 0.63 s | 0.47 s | 0.16 s | 173.0 | **VALID (OPTIMAL)** |
| `adaptive_lns_matched` | `ctl_n60_low_s20261200` | 0.5s | 0.66 s | 0.50 s | 0.16 s | 175.0 | **VALID (FEASIBLE)** |
| `lns_qaoa` | `ctl_n60_low_s20261200` | 0.5s | 0.87 s | 0.67 s | 0.20 s | 810.0 | **VALID (FEASIBLE)** |

- **Toplam Smoke Süresi:** 2.17 saniye.
- **Geçerlilik:** 3/3 VALID (%100).
- **Bulgu:** Hat uçtan uca kesintisiz çalışmaktadır.

---

## 6. Tam Deney Kaynak ve Süre İhtiyacı Tahmini (828 Koşu)

S4-f pilotunda doğrulanmış ampirik birim sürelere dayanarak tam 828 koşunun kaynak ihtiyacı:

| Algoritma ve Bütçe | Koşu Sayısı | Birim `proc_wall` (Ortalama) | Alt Toplam (Saniye) | Alt Toplam (Dakika) |
|---|---|---|---|---|
| `cp_sat` (tight 3s) | 138 | 2.76 s | 380.9 s | 6.3 dk |
| `cp_sat` (standard 10s) | 138 | 6.78 s | 935.6 s | 15.6 dk |
| `adaptive_lns_matched` (tight 3s) | 138 | 3.66 s | 505.1 s | 8.4 dk |
| `adaptive_lns_matched` (standard 10s) | 138 | 10.72 s | 1479.4 s | 24.7 dk |
| `lns_qaoa` (tight 3s) | 138 | 3.81 s | 525.8 s | 8.8 dk |
| `lns_qaoa` (standard 10s) | 138 | 10.99 s | 1516.6 s | 25.3 dk |
| **GENEL TOPLAM** | **828** | — | **5,343.4 saniye** | **~89.1 dakika (~1.48 saat)** |

### Kaynak İhtiyacı ve Tasarruf Özeti:
- **Tahmini Toplam Süre:** **~1.5 saat** (~90–95 dakika).
- **S4-d Karşılaştırması:** S4-d toplam süresi ~8,700 saniye (~2.42 saat) idi. Aktif duvar süresi kesintisi sayesinde **~3,350 saniye (~%38.6) net süre tasarrufu** sağlanacaktır.
- **Beklenen Timeout Sayısı:** **0** (S4-d'de timeout alan 5 koşu, S4-f pilotunda kanıtlandığı üzere ~3.2–3.6s bandında başarıyla kurtarılacaktır).
- **İşlemci (CPU):** Tek çekirdek / tek thread (`num_workers=1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`).
- **Bellek (RAM):** Alt-süreç başına 512 MiB `RLIMIT_AS` (beklenen en yüksek RSS ~90 MiB, 422 MiB güvenlik payı).
- **Disk Alanı:** $< 5\text{ MB}$ (JSONL raw ~1.5 MB, CSV ~200 KB, JSON ~500 KB). Mevcut serbest disk alanı: 36.87 GiB.

---

## 7. Kalan Bilimsel Riskler ve Tam Deney Onay Talebi

### Kalan Bilimsel Riskler:
1. **Simülasyon Hesaplama Asimetrisi:** CP-SAT alt-çözücüsü adım başına ~0.5 ms harcarken, QAOA durum-vektörü simülasyonu adım başına ~250–350 ms harcamaktadır. Duvar süresi eşitlenmiş olsa bile arama derinliği farkı korunacaktır. Bu durum yöntemsel bir üstünlük/eksiklik değil, yerel simülasyon hesaplama maliyetinin doğasıdır.
2. **Kuantum Donanımı (QPU) Yokluğu:** Deney yerel simülatörde yürütülmektedir; fiziksel donanım gürültüsü, kubit eşleme veya kontrol gecikmesi içermez.

> [!IMPORTANT]
> **İNSAN OPERATÖR ONAY TALEBİ:**
> Kullanıcı talimatı ve AGENTS.md protokolü gereğince, **tam 828 koşuluk yeni deney bu oturumda ÇALIŞTIRILMAMIŞTIR**.
> Altyapı, manifest, dondurulmuş SHA'lar, ön kontrol testleri ve çalıştırma betiği (`scripts/run_p5_s4g_experiment.py`) eksiksiz olarak hazırlanmış ve doğrulanmıştır.
> Tam deneyin yürütülmesi yalnızca insan operatör onayı sonrası ayrı bir oturumda gerçekleştirilmelidir.
