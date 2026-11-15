# P5/S4-c — 828 Koşuluk Ana Deney Hazırlığı, Deterministik Manifest ve Yürütme Altyapısı (Issue #166)

> **Bilimsel Sınır ve Kural Hatırlatması:** Bu çalışma kontrollü yerel bir **ana deney hazırlığıdır**; 828 koşuluk ana deney **KESİNLİKLE ÇALIŞTIRILMAMIŞTIR**. Kuantum avantajı, üstünlüğü veya üretime hazırlık iddiası **KESİNLİKLE YOKTUR**. **`lns_qaoa` yerel durum-vektörü simülatöründe (CPU) çalışır, QPU değildir**; ölçülen duvar saati simülasyon maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c ve S4-a/b ham kayıtları ile manifestleri bit düzeyinde korunmuştur.

---

## 1. Yönetici Özeti ve Karar

- **Karar:** **READY** (828 koşuluk manifest deterministik olarak donduruldu; S4-b WARN uyarısı çözüldü; 200 adımlık yapay tavan kaldırılarak yeterli S_max ile gerçek duvar saati eşleştirmesi uygulandı; kaynak ve bellek limitleri korundu; tam deney ayrı insan onayına tabidir).
- **Preflight:** 8 probe, **7,85 s** (üst sınır 110 s $\le$ 2 dk), hata 0, RLIMIT_AS 512 MiB uygulandı, VmPeak 334,4 MiB (headroom 177,6 MiB).
- **Kesinti ve Resume Doğrulaması:** JSONL kilitli CheckpointStore ile atomik yazma, kısmi kesinti ve kaldığı yerden devam yeteneği doğrulandı (`PASS`).
- **Tahmini Çalışma Süresi:** 828 koşuluk ana deney tek worker ve ardışık yürütme ile toplam **~1,49 saat** (5.370 saniye) sürecek olup 24 saatlik tavan sınırının oldukça altındadır.
- **Tahmini Bellek:** Tepe `VmPeak` ~334,4 MiB (RLIMIT_AS 512 MiB altında 177,6 MiB güvenlik payı; RSS ~65 MiB).

---

## 2. S4-b WARN Denetiminin Çözümü (Adım Kapağı ve Bütçe Eşlemesi)

### S4-b'deki Tespit (WARN Gerekçesi)
S4-b pilot denetiminde (`reports/p5_s4b_audit.json`), `adaptive_lns_matched` kolunun 200 adımlık pilot kapağı nedeniyle bütçenin yalnızca ~0,16 saniyesini kullanabildiği; 3s ve 10s duvar bütçesinin %95–98'inin atıl kaldığı tespit edilmişti.

### S4-c Düzeltmesi ve Çözüm Mimarisi
1. **200 Adım Sınırının Kaldırılması:** Pilot için geçici uygulanan 200 adım sınırı kaldırılmıştır.
2. **Yeterli S_max ile Gerçek Duvar Saati Eşleştirmesi:**
   - Ölçülen ortalama adım süresi $\approx 0,6\text{–}0,8\text{ ms}$ düzeyindedir.
   - $W = 3,0\text{ s}$ duvar bütçesi için: $S_{\max} = 7.000$ adım ($\sim 4,5\text{–}5,5\text{ s}$ sürer; 3,0s bütçeyi kesinlikle aşar).
   - $W = 10,0\text{ s}$ duvar bütçesi için: $S_{\max} = 22.000$ adım ($\sim 14,0\text{–}17,0\text{ s}$ sürer; 10,0s bütçeyi kesinlikle aşar).
   - QAOA kolu için $W=3\text{s} \to S_{\max}=16$ adım, $W=10\text{s} \to S_{\max}=40$ adım belirlenmiştir.
3. **`cost_at_wall` Bütçe Aşımı Dışlaması:**
   - Algoritma adımları koşulur; kümülatif süre $t = \text{init\_wall} + \sum \text{step\_wall}$ olarak hesaplanır.
   - $t + \text{step\_wall} > W$ olduğu anda o adım ve sonraki tüm adımlar **kesinlikle dışlanır**.
   - İncelenecek maliyet, $t \le W$ olan son adımın incumbent maliyetidir.
4. **Erken Durdurmama Kanıtı:**
   - Alt-süreç düzeyinde yapılan testlerde (`test_live_adaptive_lns_matched_step_cap_not_stopping_early`), algoritmanın adım kapağıyla değil bütçe süresiyle durdurulduğu (`stopped_by_wall_clock: True`) ve bütçeyi aşan adımların elendiği doğrudan doğrulanmıştır.

---

## 3. Deterministik 828 Koşuluk Manifest Yapısı

Manifest (`reports/p5_s4c_manifest.json`), 120 problem örneği ve 828 deterministik koşudan oluşur:

### Problem Katmanları ve Seed Kuralları
- Üretici: `generate_scaling_instance(n, 'LOW', seed)` (Kaynak atama modeli).
- Katmanlar:
  1. `ctl_n60_low` ($n=60$, LOW bandı): 40 bağımsız tohum
  2. `mid_n100_low` ($n=100$, LOW bandı): 40 bağımsız tohum
  3. `hard_n120_low` ($n=120$, LOW bandı): 40 bağımsız tohum
- Tohum formülü: $\text{seed}_i = 20261200 + 7919 \cdot i$ ($i = 0, \dots, 39$). İlk tohum: 20261200, son tohum: 20570041. Sonuçtan bağımsızdır.

### Koşu Dağılımı (828 Koşu)
1. **Birincil Koşular (720 Koşu):**
   - 120 örnek $\times$ 3 algoritma (`cp_sat`, `adaptive_lns_matched`, `lns_qaoa`) $\times$ 2 duvar bütçesi (`tight`=3s, `standard`=10s) = **720 koşu** (`replicate_index = 0`).
2. **Süre Gürültüsü Tekrarları (108 Koşu):**
   - İlk 6 tohum ($i = 0, \dots, 5$) $\times$ 3 katman $\times$ 3 algoritma $\times$ standard bütçe (10s) $\times$ 2 ek tekrar (`replicate_index = 1` ve `2`) = **108 koşu**.
3. **Toplam:** $720 + 108 = \mathbf{828\text{ koşu}}$.

### Sıralama ve Kriptografik Özetler
- Yürütme Sıralaması: `SEEDED_SHUFFLE` (tohum `20261202`) ile 1..828 sırası deterministik olarak dondurulmuştur.
- **Manifest SHA-256:** `99b447798e65b440b010bb59f79b8fd8df361e9318863d0533db8a08c0407878`
- **Matrix SHA-256:** `9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1`
- **Design SHA-256:** `b1c68cce1bd72261921d6619a424e15427530b35b40462ff96b00fda4a7afef6`

---

## 4. Kaynak İzolasyonu ve Ayrı Telemetri Muhasebesi

Her üç çözücü algoritması için gerçek süreler ve hesaplama maliyetleri birbirinden bağımsız ve açık olarak raporlanır:

| Algoritma | Duvar Süresi Muhasebesi | Hesaplama Maliyeti Telemetrisi |
|---|---|---|
| **CP-SAT** | `solve_seconds`, `proc_wall` | `optimality_gap`, `best_bound`, OPTIMAL kanıt durumu, CP-SAT motor içi dal/düğüm istatistikleri |
| **adaptive_lns_matched** | `cost_at_wall` (`used_time`), `solve_seconds`, `proc_wall` | `steps_executed`, `improved_steps`, alt-problem CP-SAT süreleri, adım kapağı yeterlilik bayrağı (`stopped_by_wall_clock`) |
| **lns_qaoa** | `cost_at_wall` (`used_time`), `solve_seconds`, `proc_wall` | `steps_executed`, `improved_steps`, QAOA 1024 shot CPU durum-vektörü simülasyon süresi |

### Kaynak Sınırları
- `RLIMIT_AS`: 512 MiB sanal bellek tavanı (fail-closed alt-süreç seviyesinde).
- Tek işçi süreci (`num_workers = 1`), tek iş parçacığı (`OPENBLAS/OMP/MKL_NUM_THREADS = 1`).
- Alt-süreç zaman aşımı: $\min(3 \cdot W, 120\text{ s})$.

---

## 5. Preflight Doğrulama Kanıtları (7,85 saniye)

`python3 scripts/run_p5_s4c_prep.py` preflight aşaması sonuçları:

| Kontrol Kapısı | Beklenen | Gerçekleşen | Sonuç |
|---|---|---|---|
| `rlimit_512_applied` | RLIMIT_AS 512 MiB fail-closed | 512 MiB uygulandı | GEÇTİ |
| `all_drop_valid_all_tiers` | 3 katmanda all_drop başlangıcı VALID | 3/3 VALID | GEÇTİ |
| `same_initial_solution_both_lns` | İki kolda aynı atama ve başlangıç maliyeti | %100 özdeş SHA | GEÇTİ |
| `prefix_agreement_first_equal` | Ortak komşuluk öneki uyumu | İlk komşuluk ve önek eşit | GEÇTİ |
| `step_cap_not_stopping_early` | S_max'ın algoritmayı erken durdurmaması | Bütçe aşımı dışlandı, süreyle durdu | GEÇTİ |
| `lns_qaoa_executed_without_error` | Simülatör hatasız çözüm ve geçerlilik | FEASIBLE + VALID | GEÇTİ |
| `memory_headroom_sufficient` | Bellek güvenlik payı $\ge 64\text{ MiB}$ | 177,6 MiB (VmPeak: 334,4 MiB) | GEÇTİ |
| `preflight_within_cap` | Preflight süresi $\le 110\text{ s}$ | **7,85 s** | GEÇTİ |

---

## 6. Tahmini Çalışma Süresi ve Bellek Modeli

### Süre Modeli (Toplam: 828 Koşu)
- **CP-SAT (276 koşu):**
  - 120 koşu (3s tight): ortalama 0,5s $\to$ 60 s
  - 120 koşu (10s standard): ortalama 1,5s $\to$ 180 s
  - 36 tekrar (10s standard): ortalama 1,5s $\to$ 54 s
  - *CP-SAT Alt Toplam:* **294 s** (~4,9 dakika)
- **adaptive_lns_matched (276 koşu):**
  - 120 koşu (3s tight, $S_{\max}=7.000$): ortalama 4,5s $\to$ 540 s
  - 120 koşu (10s standard, $S_{\max}=22.000$): ortalama 14,0s $\to$ 1.680 s
  - 36 tekrar (10s standard): ortalama 14,0s $\to$ 504 s
  - *Matched LNS Alt Toplam:* **2.724 s** (~45,4 dakika)
- **lns_qaoa (276 koşu):**
  - 120 koşu (3s tight, $S_{\max}=16$): ortalama 4,0s $\to$ 480 s
  - 120 koşu (10s standard, $S_{\max}=40$): ortalama 12,0s $\to$ 1.440 s
  - 36 tekrar (10s standard): ortalama 12,0s $\to$ 432 s
  - *QAOA LNS Alt Toplam:* **2.352 s** (~39,2 dakika)
- **GENEL TOPLAM SÜRE:** **5.370 saniye** ($\approx \mathbf{1,49\text{ saat}}$).

### Bellek Modeli
- Alt-süreç sanal adres alanı: `VmPeak` maks $\approx 334,4\text{ MiB}$.
- Güvenlik payı: $\mathbf{177,6\text{ MiB}}$ ($512 - 334,4$).
- RSS tepe değeri: $\approx 62\text{–}65\text{ MiB}$.

---

## 7. Sonuç ve Sonraki Adım

1. P5/S4-c ana deney hazırlığı, 828 koşuluk manifest, tasarım belirtimi ve doğrulama altyapısı eksiksiz tamamlanmıştır.
2. Karar: **READY**.
3. **828 koşuluk ana deney bu aşamada ÇALIŞTIRILMAMIŞTIR.**
4. Ana deneyin yürütülmesi ayrı bir insan operatör onayıyla başlatılmalıdır.
5. Korumalı çalışma ağacı (`/home/vest/QIT`) ve tarihsel araştırma verileri (`experiments/m3`, H4.2, S3-c ham kayıtları) korunmuştur.
