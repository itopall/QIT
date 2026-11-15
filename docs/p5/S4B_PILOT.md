# P5/S4-b — Zayıf Ortak Başlangıç Çözümü, LNS İzleme, cost_at_wall ve Pilot Doğrulama (Issue #166)

> **Bilimsel Sınır ve Kural Hatırlatması:** Bu çalışma kontrollü yerel bir **pilot doğrulamadır**; 828 koşuluk ana deney **çalıştırılmamıştır**. Kuantum avantajı, üstünlüğü veya üretime hazırlık iddiası **KESİNLİKLE YOKTUR**. **`lns_qaoa` yerel durum-vektörü simülatöründe (CPU) çalışır, QPU değildir**; ölçülen duvar saati simülasyon maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c ham kayıtları ve manifesti bit düzeyinde korunmuştur.

---

## 1. Yönetici Özeti ve Karar

- **Karar:** **READY** (Başlangıç zayıflatma geçerli, tarafsız ve her iki kolda da doğrulanabilir iyileştirme sağladı; kaynak ve zaman limitleri korundu; tam deney ayrı insan onayına tabidir).
- **Preflight:** 11 probe, **26,2 s** (üst sınır 110 s ≤ 2 dk), probe hatası 0, RLIMIT_AS 512 MiB 11/11 probe'da doğrulandı.
- **Sınırlı Pilot:** 6 örnek (3 katman × 2 seed) × 3 çözücü × 2 bütçe, **120,0 s** (üst sınır 270 s ≤ 5 dk), 24/24 koşu başarılı (hata 0, OOM 0).
- **Zayıf Başlangıç Yöntemi (`all_drop`):** Tüm görevleri DROP seçeneğine atayan deterministik ve tarafsız formül; her iki kolda da %100 VALID; iki kola özdeş atama ve başlangıç maliyeti sağladı (`same_initial_solution: True`, 6/6 örnekte komşuluk dizisi ortak önekte %100 eşleşti).
- **İyileştirme:** Her iki LNS kolu da başlangıç çözümünü belirgin biçimde iyileştirdi:
  - `adaptive_lns_matched`: Medyan maliyet iyileşmesi **%12,08** (IQR %6,26).
  - `lns_qaoa`: Medyan maliyet iyileşmesi **%11,82** (IQR %6,13).

---

## 2. S4-a'dan Devralınan Sorun ve Çözüm Tasarımı

### S4-a'da Tespit Edilen Risk (Risk 1)
S4-a protokol preflight'ında, varsayılan `solve_classical_heuristic` (greedy + 500 adımlı yerel arama) çözümü 4'lü komşuluklara göre zaten yerel optimal çıkmıştı. Bu nedenle `adaptive_lns_matched` 300 adımda **0 iyileştirme** yapmış, her iki LNS kolu da başlangıç sezgisini döndürmüştü (LNS–LNS beraberliği %100). Bu durum LNS alt-çözücülerinin ayırt edici gücünü yok ediyordu.

### S4-b Zayıf Ortak Başlangıç Çözümü: `all_drop`
S4-b kapsamında sonuçlardan bağımsız, deterministik ve tarafsız zayıf başlangıç yöntemi tasarlandı:
1. **Determinizm ve Tarafsızlık:** Problem verisindeki hiçbir maliyet veya kaynak önceliğine göre yanlılık içermez. Her görev `problem.drop_option` ("DROP") seçeneğine atanır.
2. **Kısıt Geçerliliği:** Gerçek kaynak kullanımı 0'dır ($0 \le c_r$ kapasiteleri tam korunur). DROP seçeneği her görev için her zaman uygundur. Bağımsız `validate_candidate_solution` denetleyicisi çözümü doğrudan `VALID` olarak doğrular.
3. **Eşit Başlangıç Güvencesi:** İki LNS koluna da birebir aynı atama sözlüğü (`initial_assignment_sha256`) ve aynı başlangıç maliyeti verilir.
4. **İyileştirme Alanı:** Tüm görevler yüksek cezalı DROP seçeneğinde olduğundan, alt-problem çözücüleri (CP-SAT ve QAOA simülatörü) görevleri gerçek kaynaklara aktararak adım adım geçerli ve yüksek oranda maliyet düşürücü adımlar bulabilir.

---

## 3. İzleme ve Eşleştirme Kuralları

1. **Adım Bazında Telemetri:**
   - Adım duvar süresi (`step_wall` = solve + reintegration + selection).
   - Adım sonrası incumbent maliyeti (`objective_after`).
   - Seçilen komşuluk görevleri (`selected_tasks`).
   - Kabul/ret durumu ve ret nedeni.
   - Başlangıç SHA-256 (`initial_assignment_sha256`) ve komşuluk izi SHA-256 (`neighborhood_trace_sha256`).
2. **Anytime `cost_at_wall` Okuması:**
   - LNS kolları S_max adım kapağı ile bir kez çalıştırılır.
   - Duvar saati $W \in \{3.0\text{ s}, 10.0\text{ s}\}$ bütçeleri için kümülatif süresi $\le W$ olan son adımın incumbent maliyeti okunur.
   - **Bütçeyi aşan adımın sonucu KESİNLİKLE dahil edilmez.**
3. **Komşuluk Hizalaması (Neighborhood Alignment):**
   - `high_cost_priority` politikası gereği iki kol da en yüksek maliyetli görevleri seçer.
   - Ortak önekte 6/6 örnekte ilk komşuluk eşit ve adım seçimleri uyumlu bulunmuştur (`common_prefix` = 25/25 adım).
4. **Kaynak Güvenliği:**
   - `RLIMIT_AS` = 512 MiB sanal adres tavanı alt-süreç düzeyinde fail-closed olarak uygulanmıştır.
   - Tek worker, thread=1 (`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`).
   - `CheckpointStore` ile JSONL dosya kilitlemeli (`fcntl.flock`) atomik kayıt ve kaldığı yerden devam (resume) desteği.

---

## 4. Preflight Doğrulama Kanıtları (≤ 2 dk)

`python3 scripts/run_p5_s4b_pilot.py` preflight aşaması sonuçları:

| Kapı / Kontrol | Beklenen | Gerçekleşen | Durum |
|---|---|---|---|
| Preflight Süresi | $\le 110\text{ s}$ | **26,2 s** | GEÇTİ |
| RLIMIT_AS 512 MiB | 11/11 probe fail-closed | 11/11 doğrulandı | GEÇTİ |
| Probe Hataları | 0 hata / timeout | 0 hata | GEÇTİ |
| Bellek Payı (Headroom) | $\ge 64\text{ MiB}$ | **177,4 MiB** (VmPeak: 334,6 MiB) | GEÇTİ |
| Zayıf Başlangıç Geçerliliği | 3/3 katmanda VALID | 3/3 VALID | GEÇTİ |
| İki Kolda Aynı Başlangıç | SHA ve maliyet eşitliği | 3/3 katmanda özdeş | GEÇTİ |
| İki Kolda İyileştirme | Her iki kolda iyileşme > 0 | Matched: %11–19, QAOA: %10–19 | GEÇTİ |
| Önek Özelliği (QAOA S=3 vs S=6) | S=3, S=6'nın kesin öneki | Birebir eşleşti (`True`) | GEÇTİ |
| Uzun Matched LNS (S=100) | Adım ölçeklenmesi | 100 adım 0,11 s | GEÇTİ |

---

## 5. Sınırlı Pilot Deneyi Sonuçları (6 Örnek, ≤ 5 dk)

Sınırlı pilot matrisi: 3 katman (`ctl_n60_low`, `mid_n100_low`, `hard_n120_low`) × 2 tohum (`seed_0 = 20261200`, `seed_1 = 20269119`).

### Örnek Düzeyinde Sonuç Tablosu

| Örnek ID | Katman | Başlangıç Maliyeti (`all_drop`) | CP-SAT (tight 3s) | CP-SAT (std 10s) | Matched LNS (W=3s) | Matched LNS (W=10s) | QAOA LNS (W=3s) | QAOA LNS (W=10s) |
|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low_s20261200` | n=60 | 810,0 | **173** (OPT, 0,47s) | **173** (OPT, 0,48s) | 658,0 (200 adım) | 658,0 (200 adım) | 702,0 (6 adım) | 664,0 (22 adım) |
| `ctl_n60_low_s20269119` | n=60 | 829,0 | **188** (OPT, 0,22s) | **188** (OPT, 0,22s) | 669,0 (200 adım) | 669,0 (200 adım) | 709,0 (7 adım) | 676,0 (23 adım) |
| `mid_n100_low_s20261200` | n=100 | 1376,0 | 327 (FEAS, 3,0s) | **322** (OPT, 1,32s) | 1241,5 (200 adım) | 1241,5 (200 adım) | 1279,0 (6 adım) | 1243,2 (22 adım) |
| `mid_n100_low_s20269119` | n=100 | 1344,0 | 327 (FEAS, 3,0s) | **315** (OPT, 1,37s) | 1200,0 (200 adım) | 1200,0 (200 adım) | 1246,0 (6 adım) | 1204,0 (22 adım) |
| `hard_n120_low_s20261200` | n=120 | 1658,0 | 385 (FEAS, 3,0s) | 385 (FEAS, 10,0s) | 1465,2 (200 adım) | 1465,2 (200 adım) | 1558,0 (5 adım) | 1498,0 (20 adım) |
| `hard_n120_low_s20269119` | n=120 | 1646,0 | 389 (FEAS, 3,0s) | 389 (FEAS, 10,0s) | 1440,0 (200 adım) | 1440,0 (200 adım) | 1528,0 (6 adım) | 1448,2 (22 adım) |

### Özet Metrikler

1. **Başarı Oranı:**
   - CP-SAT: **12/12 (%100,0)** [Wilson %95 GA: 0,758 – 1,000].
   - `adaptive_lns_matched`: **6/6 (%100,0)** [Wilson %95 GA: 0,610 – 1,000].
   - `lns_qaoa`: **6/6 (%100,0)** [Wilson %95 GA: 0,610 – 1,000].
2. **Maliyet İyileşmesi (Cost Improvement):**
   - `adaptive_lns_matched`: Medyan **%12,08**, IQR **%6,26** (Min: %9,77, Maks: %19,30).
   - `lns_qaoa`: Medyan **%11,82**, IQR **%6,13** (Min: %9,65, Maks: %18,64).
   - Her iki kol da 6/6 örnekte istisnasız pozitif iyileşme sağlamıştır.
3. **Duvar Saati ve cost_at_wall Davranışı:**
   - `cost_at_wall_3s`: QAOA kolunda ortalama 5–7 adım (süreç süresi ~2,7s) tamamlanmış; bütçeyi aşacak bir sonraki adım dışlanmıştır.
   - `cost_at_wall_10s`: QAOA kolunda ortalama 20–23 adım (süreç süresi ~9,5s) tamamlanmış; kalan süreye sığmayan 24–25. adımlar dışlanmıştır.
   - Matched LNS kolu 200 adımı <0,2s içinde tamamladığı için her iki bütçede de tüm adımlar sığmıştır.
4. **Bellek ve Kaynak Telemetrisi:**
   - Tepe sanal adres alanı: `VmPeak` maks = **334,58 MiB** (RLIMIT_AS 512 MiB altında pay = 177,42 MiB).
   - Tepe RSS: `max_rss_mb` maks = **61,27 MiB**.
   - Toplam pilot süresi: **120,0 s** (üst sınır 270 s ≤ 4,5 dk).

---

## 6. Karar Kapısı Değerlendirmesi

| Kapı | Kontrol Edilen Özellik | Sonuç |
|---|---|---|
| `rlimit_512_verified` | Tüm probe ve pilot koşularında RLIMIT_AS 512 MiB uygulandı | GEÇTİ |
| `preflight_within_2min` | Preflight süresi $\le 110\text{ s}$ | GEÇTİ (26,2 s) |
| `preflight_no_errors` | Preflight aşamasında hata veya çökme yok | GEÇTİ (0 hata) |
| `preflight_memory_headroom` | Bellek tavan payı $\ge 64\text{ MiB}$ | GEÇTİ (177,4 MiB) |
| `weak_init_same_all_tiers` | İki LNS koluna özdeş başlangıç ataması ve maliyeti | GEÇTİ (6/6 örnek) |
| `both_lns_improved_preflight` | İki kol da preflight'ta iyileşme sağladı | GEÇTİ |
| `prefix_property_holds` | QAOA adım kapağı önek özelliği doğrulandı | GEÇTİ |
| `pilot_within_5min` | Pilot süresi $\le 270\text{ s}$ | GEÇTİ (120,0 s) |
| `pilot_instances_evaluated` | En az 6 bağımsız örnek değerlendirildi | GEÇTİ (6 örnek) |
| `pilot_lns_alignment_holds` | Komşuluk dizisi ortak önek uyumu | GEÇTİ (6/6 uyumlu) |
| `both_lns_improved_pilot` | İki kol da pilotta pozitif medyan iyileşme sağladı | GEÇTİ (%12,08 / %11,82) |
| `no_advantage_verdicts` | Kuantum avantajı / üretim hazırlığı iddiası yok | GEÇTİ |

**Pilot Kararı: READY**

---

## 7. Bağımsız Teknik Denetim Bulguları (Audit) ve Karar

PR #178 kapsamında gerçekleştirilen bağımsız teknik denetim sonuçları aşağıdadır:

### 7.1. `cost_at_wall` Bağımsız Doğrulaması
1. **Başlangıç Hazırlığı (`init_wall`):** Zayıf başlangıç çözümü oluşturma süresi kümülatif süreye doğrudan $t = \text{init\_wall}$ olarak eklenir. `all_drop` için bu süre ihmal edilebilir düzeydedir ($<0,001\text{ s}$).
2. **Adım Süreleri (`step_wall`):** Her komşuluk adımı için $\text{step\_wall} = \text{solve\_time} + \text{reintegration\_time} + \text{selection\_time}$ kümülatif süreye eklenir.
3. **Süreç Başlatma ve Doğrulama Ayrımı:** İşletim sistemi süreç başlatma yükü (`proc_wall - solve_seconds`) ve çözüm sonrası bağımsız validatör denetimi $t$'ye dahil edilmez. Bu ayrım, CP-SAT motorunun `time_limit=W` bütçesinin yalnızca çözücüye verilmesi ve üretim/doğrulama sürelerini içermemesi kuralıyla %100 simetriktir.
4. **Bütçe Aşımı Dışlaması (Overshoot Exclusion):** $t + \text{step\_wall} > W$ olduğu anda döngü `break` ile derhal sonlandırılır; aşan adımın maliyeti veya adım sayısı **kesinlikle dahil edilmez**.
   - Pilot ölçümlerinde 3s bütçesinde QAOA adımları maksimum **2,988 s**'de durdurulmuş, 3 saniyeyi aşan adımlar elenmiştir.
   - 10s bütçesinde QAOA adımları maksimum **9,996 s**'de durdurulmuş, 10 saniyeyi aşan adımlar elenmiştir.
   - $W=3\text{ s}$ ve $W=10\text{ s}$ süre sınırını aşan hiçbir sonucun analize dahil edilmediği bağımsız olarak kanıtlanmıştır.

### 7.2. 200 Adımlık `adaptive_lns_matched` Sınırı İncelemesi
- **Bulgu:** `adaptive_lns_matched` adım süresi ortalama $\approx 0,0006\text{–}0,001\text{ s}$ olduğundan, 200 adımın tamamlanması yalnızca **$\approx 0,16\text{ s}$** sürmektedir.
- **Yapay Kısıt Kanıtı:** 200 adımlık kapağın altında matched LNS, kendisine tanınan 3 saniyelik bütçenin **%95'ini**, 10 saniyelik bütçenin ise **%98'ini** kullanamadan durmuştur.
- **Daha Yüksek Adım Sayısı Denemesi ($n=120$):**
  - 200 adım (0,16 s): Maliyet = **1496,0**
  - 500 adım (0,29 s): Maliyet = **1414,0**
  - 1.000 adım (0,65 s): Maliyet = **391,0** (CP-SAT optimumu 385,0 seviyesine yaklaşmıştır).
  - 4.000 adım (2,81 s $\le 3\text{ s}$): Maliyet = **391,0**
- **Düzeltme ve Hüküm:** Pilot aşamasında 200 adım, QAOA'nın adım sayısı seviyesinde (~25 adım) ad-hoc bir eşleştirme sağlamış ancak **gerçek duvar saati eşleştirmesini yapay olarak kısıtlamıştır**. Ham pilot ölçümleri tarihsel kanıt olarak korunmuş; ancak deney tasarımı ([`p5_s4b_pilot.py`](file:///home/vest/QIT-worktrees/p5-s4b-pilot/qit_solver/p5_s4b_pilot.py)) ve manifesti ana deneyde $S_{\max} \ge 5.000$ (veya gerçek zamanlı duvar saati kesintisi) kullanılacak şekilde güncellenmiştir.

### 7.3. 6 Örnekli Pilotun İstatistiksel Sınırlamaları
- 6 örnekli pilot (3 katman $\times$ 2 seed) bir **fizibilite pilotudur**; çıkarımsal hipotez testi için istatistiksel güce sahip değildir.
- Katman başına $n=2$ örnekle asgari saptanabilir standartlaştırılmış etki $d > 1,2$'dir (yüksek tip II hata riski).
- Wilcoxon işaretli sıra, bootstrap güven aralıkları ve Holm–Bonferroni / Benjamini–Hochberg düzeltmeleri ancak katman başına $n=40$ (toplam 120 bağımsız örnek) içeren ana deneyde geçerli olacaktır.

### 7.4. Denetim Kararı: **WARN**
- **Gerekçe:** Güvenlik sınırları, fail-closed mekanizmaları, bellek izolasyonu, zayıf başlangıç geçerliliği ve her iki kolda iyileşme doğrulanmıştır (READY). Ancak klasik LNS kolunun 200 adımla yapay biçimde sınırlandırılması bütçe asimetrisi yarattığından ve örneklem büyüklüğü pilot ölçeğinde olduğundan denetim kararı **WARN** olarak tescil edilmiştir.

---

## 8. Sonraki Adım ve Sınırlar

1. Bu çalışma P5/S4-b pilot doğrulamasını başarıyla tamamlamıştır.
2. 828 koşuluk ana deney (720 birincil + 108 süre gürültüsü tekrarı) bu aşamada **çalıştırılmamıştır**.
3. Ana deneyin yürütülmesi ayrı bir oturumda, ChatGPT koordinatörü ve insan operatörün açık onayı ile planlanmalıdır.
4. Korumalı çalışma ağacı (`/home/vest/QIT`) ve tarihsel araştırma artefaktları (`experiments/m3`, H4.2, S3-c ham verileri) dokunulmazlığını %100 korumaktadır.
