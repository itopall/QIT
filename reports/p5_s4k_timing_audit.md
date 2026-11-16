# P5/S4-k: Bağımsız Süre Koruması Denetim Özeti

- **Denetlenen PR:** #186 (`task/p5-s4j-timing-guard`)
- **HEAD SHA:** `2260b4e847ad9f83979a6dfca54806d0c0c5080f`
- **Taban SHA (main):** `579b0e3bcc89ad02c1e0e035d40b4633ae4f4b75`
- **Nihai Karar:** **`PASS_WITH_WARNINGS`**
- **Denetim Süresi:** 0.551 saniye

## Alt Kararlar

| Kontrol Alanı | Karar |
|---|---|
| PR #186 Artefakt Bütünlüğü | `PASS` |
| Sınır Durumları ve safety_margin / initial_step_estimate | `PASS` |
| Karşı Örneklerin Yeniden Üretilmesi | `PASS` |
| Deterministik QAOA Korumalı/Korumasız Kıyas | `PASS` |
| Telemetri Ayrımı (proc_wall, solve_sec, overhead) | `PASS` |
| Seed Determinizmi ve Fallback Çözüm Geçerliliği | `PASS` |

## Süre Aşımı ve Çözüm Geçerliliği Özeti

- **PR #186 Korumasız Maksimum Aşım:** `+0.7409s`
- **PR #186 Korumalı Maksimum Aşım:** `+0.0000s`
- **Çözüm Geçerlilik Oranı:** %100.0 (`VALID`)

## Bilimsel Uyarılar (Warnings)

### [WARN-01] İlk Adım Aşımı Riski (Initial Step Overshoot)
- **Bulgu:** initial_step_estimate parametresi verilmediğinde (None), döngü öncesinde geçmiş süre verisi olmadığından guard ilk adımı durduramaz. Eğer duvar bütçesi ilk adım süresinden küçükse (W < d_1), ilk adım kesintisiz tamamlanır ve kaçınılmaz bir bütçe aşımı oluşur (Karşı Örnek 1 ile kanıtlandı).
- **Öneri:** Dar bütçeli lns_qaoa çağrılarında initial_step_estimate (ör. 0.5s) parametresi kullanılmalıdır.

### [WARN-02] Komşuluk Karmaşıklığı ve Süre Sıçraması (Non-stationary Step Spikes)
- **Bulgu:** Guard gelecek adım süresini geçmiş adımların maksimumu (max(D) * gamma) üzerinden tahmin eder. Eğer arama sırasında daha karmaşık bir alt-problem seçilirse veya CPU/GC gecikmesi yaşanırsa, adım süresi tahmini aşabilir ve bütçe aşımı gerçekleşebilir (Karşı Örnek 2 ile kanıtlandı).
- **Öneri:** gamma emniyet payı (safety_margin) kritik bütçelerde 1.25 seviyesine çekilebilir.

### [WARN-03] Kesin Hard Real-Time Süre Garantisi Yokluğu
- **Bulgu:** Kuantum durum-vektörü simülasyon adımları atomik ve kesintisizdir (non-preemptible). Genel amaçlı Linux üzerinde çalışan tahmin tabanlı guard pratik aşımı sıfıra indirse de kesin/mutlak bir hard real-time garanti sağlayamaz. Bu sınır bilimsel olarak korunmalıdır.
- **Öneri:** Dökümantasyon ve API açıklamalarında 'kesin garanti verilmez, en iyi çaba muhafazakâr tahminidir' feragati korunmalıdır.

### [WARN-04] Gerçek CPU Jitter Aşımı ve Test Kırılganlığı (Jitter-Induced Reactive Wall Stop)
- **Bulgu:** PR #186 test_p5_s4j_timing_guard.py içindeki test_qaoa_overshoot_comparison_with_and_without_guard testinde 1.5s bütçede gerçek CPU dalgalanması yaşandığında, adım süresi muhafazakâr tahmini milisaniye düzeyinde (ör. +3.55ms) aşabilmektedir. Bu durumda döngü başına dönüldüğünde elapsed_now >= wall_budget koşulu önce tetiklenmekte; döngü muhafazakâr guard yerine reaktif duvar durdurmasıyla çıkmakta ve stopped_by_conservative_guard alanı False kalabilmektedir. Bu durum testin stokastik olarak AssertionError üretmesine yol açmaktadır.
- **Öneri:** Birim testlerde donanım/saat bağımsızlığı için deterministik mock saat kullanılmalı veya test iddiası `res_with_guard.stopped_by_wall_budget is True` ve `budget_overshoot_seconds <= 0.05` olarak esnetilmelidir.

