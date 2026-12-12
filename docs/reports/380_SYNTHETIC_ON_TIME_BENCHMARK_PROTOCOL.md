# #380 — Sentetik Örneklerde Zamanında Teslim Karşılaştırması (CP-SAT `min_tardy_jobs` / EDD / SPT): Ön Kayıt

- **Issue:** #380 (iş değeri ölçümü). Bu çalışma #380'in **gerçek veri protokolü değildir** ve onun mührünün yerine geçmez; o protokol pilot şirket bulunduğunda ayrıca yazılır ve mühürlenir.
- **Tarih:** 2026-12-12
- **Taban:** `origin/main` `cbc7f1a` (PR #428 merge commit'i). Sınanan çözücü kodu bu SHA'daki `qit_solver/scheduling.py` (`solve_scheduling_cp_sat`, amaç `min_tardy_jobs`, PR #382) ve `qit_solver/dispatching.py` (`solve_scheduling_edd`, `solve_scheduling_spt`, PR #386) dosyalarıdır. Bu çalışma `qit_solver/` altında hiçbir dosyayı değiştirmez.
- **Durum:** `PREREGISTERED / EXECUTED`. Koşu 2026-12-12'de koşucu commit'i `ff0effb` ile yapıldı; sonuç ve iddia denetimi `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_RESULT.md`. Ön kayıt commit'i `86ef462`; koşudan sonra bu belgede yalnız bu durum satırı değişti. Bu belge, üreteç, koşucu ve analiz betikleri yazılmadan ve sayılan ilk koşudan önce commit'lenmiştir. Koşucunun commit SHA'sı sonuç raporuna yazılır.
- **Yürütücü:** Claude (yürütücü oturum). Onay, inceleme ve merge koordinatör oturumunda ve insan operatördedir.
- **Dayanak kararlar (proje sahibi, 4 Aralık 2026, #380):** birincil ölçüt zamanında teslim oranı; fiili plan yoksa taban EDD/SPT; çözücü amacı `min_tardy_jobs`.

---

## 1. İddia

**Birincil iddia (sentetik örneklerde algoritma karşılaştırması, açık döngü):** §3'te tanımlanan 360 sentetik paralel makine çizelgeleme örneğinde, 10 s süre sınırı ve tek iş parçacığıyla koşan CP-SAT `min_tardy_jobs`, aynı örneklerde EDD ve SPT kural tabanlarının her birinden daha yüksek ortalama **zamanında teslim oranı** verir.

**Çürütme:** Örnek başına eşleştirilmiş oran farkının (CP-SAT − taban) ortalaması için §5'teki eşzamanlı güven aralığının alt sınırı, iki tabandan herhangi biri için 0'dan büyük değilse iddia o taban için desteklenmez.

**İddia tipi:** sentetik örneklerde algoritma karşılaştırması. Süre ölçümleri bu donanıma bağlı performanstır ve yalnız betimleyicidir.

**Neden önemsiz değil:** CP-SAT kanıtlı en iyi çözümde geciken iş sayısında hiçbir çizelgeden kötü olamaz. Süre sınırına takılan büyük örneklerde ise `FEASIBLE` çözüm kural tabanından kötü olabilir veya hiç çözüm bulunamayabilir. Deney bu durumu da sayar (§6).

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler gerçektir (doğrudan Python çağrısı; HTTP yığını yok). |
| Döngü | `open` |
| `sealed` | Bu belge koşudan önce commit'lenir; koşudan sonra örnek, ölçüt veya eşik yeniden seçilmez. |

**İddia tavanı — izin verilen en güçlü cümle:** "§3'teki üreteçle üretilen 360 sentetik örnekte (açık döngü, ön kayıtlı), 10 s sınırlı CP-SAT `min_tardy_jobs` zamanında teslim oranında EDD/SPT'den ortalama X yüzde puanı yüksektir (eşzamanlı %95 GA [a, b])."

**İzin verilmeyen cümleler:**

- **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.** Bu sonuçtan "QIT bir şirkette zamanında teslimi X puan artırır", parasal kazanç veya pilot değer iddiası çıkarılamaz.
- Üretecin kapsamadığı özelliklere (serbest bırakma zamanları, takvim/bakım, çok operasyonlu rota, öncelik ağırlıkları, makineye bağlı hazırlık, n > 100, m > 6) genelleme yapılamaz.
- EDD/SPT bir şirketin fiili planının yerine geçmez; "fiili plana göre iyileşme" iddiası kurulamaz.
- Süre ölçümlerinden başka donanım veya üretim sunucusu için performans iddiası çıkarılamaz.
- Kuantum veya sezgisel (LNS) çözücü hakkında hiçbir iddia yoktur; bu çalışmada yalnız klasik CP-SAT ve iki kural tabanı koşar.

## 3. Örnek üreteci ve parametre ızgarası

Örnekleme birimi **örnektir** (bir problem). Bir örneğin içindeki işler bağımsız birim sayılmaz.

### 3.1 Izgara (tam faktöriyel, 36 hücre)

| Etken | Düzeyler |
|---|---|
| İş sayısı `n` | 20, 50, 100 |
| Makine sayısı `m` | 3, 6 |
| Teslim tarihi sıkılığı `TF` | 0.2 (gevşek), 0.4 (orta), 0.6 (sıkı) |
| Sıraya bağlı hazırlık süresi | yok, var |

Her hücrede 10 değerlendirme tohumu (`k = 1..10`): **36 × 10 = 360 örnek**.

### 3.2 Üreteç (sürüm `qit-380-synth-v1`)

Her örnek için tohum: `int(sha256("qit-380-synth-v1|n={n}|m={m}|tf={tf}|setup={0|1}|seed={k}").hexdigest()[:16], 16)`; bu değer `random.Random`'a verilir. Çekilişler aşağıdaki sırayla yapılır:

1. **Makine hız çarpanı:** her makine için `f_m ~ U[0.8, 1.2]`.
2. **İşlem süreleri (ilişkisiz makineler):** her iş için `base_j ~ randint(5, 50)`; her makine için `p_jm = max(1, round(base_j × f_m × U[0.9, 1.1]))`. Bütün süreler tam sayıdır.
3. **Uygunluk:** her (iş, makine) çifti 0.8 olasılıkla uygundur; hiç uygun makine kalmazsa bir makine düzgün dağılımla seçilir.
4. **Hazırlık (yalnız "var" hücrelerinde):** 4 aile (`F1..F4`); her iş bir aileye düzgün dağılımla atanır. Aile geçiş süresi `s(f, g) ~ randint(2, 10)` (`f ≠ g`), `s(f, f) = 0`. Makineden bağımsızdır; başlangıç hazırlığı yoktur.
5. **Teslim tarihleri:** `L = (Σ_j ortalama_uygun(p_j) + n × s̄) / m`; `s̄`, hazırlık varsa `(aile dışı geçişlerin ortalaması) × 3/4`, yoksa 0. `RDD = 0.4`. `d_j = max(min_uygun(p_j), round(U[L(1 − TF − RDD/2), L(1 − TF + RDD/2)]))`.

Sabit tutulanlar: serbest bırakma zamanı 0, öncelik ağırlığı yok, takvim/bakım yok, tek operasyonlu işler. Bunlar çözücünün desteklediği ama bu çalışmada kapsanmayan özelliklerdir (§2).

### 3.3 Tohum planı

- **Değerlendirme tohumları:** `k = 1..10`. Birincil ve ikincil analiz yalnız bunları kullanır.
- **Geliştirme tohumları:** `k = 9001..9003`. Yalnız koşucunun duman denemesi ve birim testleri içindir; analize girmez. Bu çalışmada ayarlanan bir yöntem parametresi yoktur (ayar tohumu gerekmez).
- **CP-SAT tohumu:** çözücü varsayılanı `20261015`, bütün örneklerde aynı.

## 4. Kollar ve eşleştirme

| Kol | Çağrı | Ayar |
|---|---|---|
| CP-SAT | `solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 10.0, "num_workers": 1})` | varsayılan tohum; eşitlik bozucu toplam gecikme (çözücünün kendi iki aşaması, aynı 10 s içinde) |
| EDD | `solve_scheduling_edd(p, "min_tardy_jobs")` | — |
| SPT | `solve_scheduling_spt(p, "min_tardy_jobs")` | — |

- **Örnek eşleştirmesi:** üç kol aynı 360 örnekte koşar (eşleştirilmiş tasarım).
- **Donanım ve sınırlar:** aynı makine; örnek başına bir alt süreç; alt süreçte `RLIMIT_AS` 512 MiB; koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında sıralı yürür.
- **Süre bütçesi eşleşmez ve eşleştirilemez:** kural tabanları milisaniyeler içinde biter, CP-SAT 10 s'ye kadar kullanır. Karşılaştırma "10 s CP-SAT bütçesi karşısında anlık kural" olarak raporlanır; taban bu eksende **eşleşmemiş** kabul edilir.
- **Süre sınırı gerekçesi:** üretim varsayılanı 30 s'dir (`DEFAULT_CP_SAT_TIME_LIMIT`). 10 s, koşunun en kötü durumda yaklaşık 1 saatte bitmesi için seçildi ve CP-SAT'ın aleyhine bir seçimdir. Değer koşudan önce sabitlenmiştir; sonuç görüldükten sonra değiştirilmez.
- **Bağımsız doğrulama:** her kolun çizelgesi `validate_scheduling_candidate(p, candidate, "min_tardy_jobs")` ile doğrulanır. Bütün ölçütler doğrulayıcının yeniden hesapladığı `metrics` alanından alınır; çözücünün bildirdiği değer kullanılmaz.

## 5. Ölçütler, belirsizlik ve çoklu karşılaştırma

### 5.1 Birincil ölçüt

Örnek `i`, kol `a` için **zamanında teslim oranı** `r_i,a = (n_i − geciken_iş_sayısı_i,a) / n_i`. Bir iş, tamamlanma zamanı teslim tarihini aşarsa gecikmiştir.

Birincil istatistik: `D_i,taban = r_i,CP-SAT − r_i,taban`; `taban ∈ {EDD, SPT}`. Raporlanan değer 360 örnek üzerinden ortalama `D̄_taban`'dır (yüzde puanı).

### 5.2 Güven aralığı ve çoklu karşılaştırma

- **Yöntem:** eşleştirilmiş, hücre içinde katmanlı yüzdelik (percentile) bootstrap; 10 000 yeniden örnekleme; bootstrap tohumu `380`. Yeniden örneklenen birim örnektir.
- **Doğrulayıcı aile:** iki karşılaştırma (CP-SAT−EDD, CP-SAT−SPT). **Bonferroni** düzeltmesi: her biri için iki yanlı %97.5 aralık; aile düzeyinde %95.
- **Etkin birim sayısı:** 360 eşleştirilmiş örnek (hücre başına 10).
- **Saptanabilir en küçük etki (varsayıma dayalı):** farkların standart sapması 0.15 varsayılırsa, %97.5 aralık ve %80 güçte yaklaşık 2.4 yüzde puanı. Standart sapma koşudan önce bilinmiyor (`UNKNOWN`); gerçek değer raporda verilir.

### 5.3 Karar kuralı

| Sonuç | Koşul |
|---|---|
| `SUPPORTED` | İki tabanda da eşzamanlı aralığın alt sınırı > 0 |
| `PARTIALLY_SUPPORTED` | Yalnız bir tabanda alt sınır > 0 (hangisi olduğu yazılır) |
| `NOT_SUPPORTED` | İki tabanda da alt sınır ≤ 0 |
| `INCONCLUSIVE` | §6'daki dışlama sınırı aşılırsa |

Ek etiket (iddiayı güçlendirmez, yalnız büyüklüğü niteler): alt sınır ≥ 5 yüzde puanı ise "pratik eşiğin üstünde", değilse "pozitif ama 5 puanlık pratik eşiğin altında". 5 puanlık eşik bir şirket verisine dayanmaz; yürütücünün ön kayıtta seçtiği bir yer tutucudur.

### 5.4 İkincil ölçütler (betimleyici aile)

Geciken iş sayısı, toplam gecikme, makespan, çözüm süresi (kol çağrısının `perf_counter` süresi). Ayrıca: CP-SAT `PROVEN_OPTIMAL` payı, CP-SAT'ın tabandan kötü olduğu örnek sayısı, hücre başına ortalamalar. Bunlar ortalama ve düzeltilmemiş %95 bootstrap aralığıyla **betimleyici** olarak raporlanır; **hiçbir iddiayı desteklemez**. Hücre düzeyi sonuçlar keşif amaçlıdır.

Not: `min_tardy_jobs` geciken iş sayısını en aza indirir; toplam gecikme yalnız eşitlik bozucudur, makespan en iyilenmez. CP-SAT'ın bu iki ölçütte tabandan kötü çıkması beklenen bir olasılıktır ve olduğu gibi raporlanır.

## 6. Durdurma ve dışlama kuralları

- **Sabit örneklem:** 360 örneğin tamamı bir kez koşar. Ara analiz yok; sonuca bakıp örnek eklemek veya çıkarmak yok.
- **Kesinti:** altyapı kesintisinde (süreç öldürülmesi, makine kapanması) koşucu aynı çıktı dosyasından devam eder ve tamamlanmış örnekleri yeniden koşmaz. Her devam, sapma kaydına yazılır.
- **CP-SAT kolu başarısızlığı** (süre sınırında çözüm yok `TIMEOUT_UNKNOWN`, bellek sınırı, çökme, doğrulama hatası): örnek dışlanmaz. Birincil analizde `r_i,CP-SAT = 0` sayılır (CP-SAT aleyhine en kötü durum). İkincil ölçütlerde o örnek CP-SAT için eksik sayılır ve sayısı raporlanır.
- **Taban kolu başarısızlığı:** beklenmez (takvim yok). Olursa örnek o karşılaştırmadan dışlanır ve raporlanır. Bir karşılaştırmada dışlanan örnek 360'ın %1'ini (3 örnek) aşarsa sonuç `INCONCLUSIVE` olur.
- **Üreteç hatası** (örnek doğrulamadan geçmezse): koşu başlamadan düzeltilir. Sayılan koşu başladıktan sonra üreteç değişmez.
- Sessizce düşürülen koşu yoktur: rapor 360 × 3 = 1080 kol koşusunun tamamının durumunu sayar.

## 7. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Ayar ve değerlendirme arasında tohum paylaşımı | Temiz: ayarlanan parametre yok; geliştirme tohumları (9001–9003) ayrık. |
| Doğru yanıtın yönteme ulaşması | Temiz: kollar yalnız problemi görür; ölçütler bağımsız doğrulayıcıdan gelir. |
| Değerlendirme kümesinde ayarlanan eşik | Temiz: süre sınırı, eşikler ve ızgara bu belgede koşudan önce sabit. Risk: 10 s sınırı ön deneme yapılmadan seçildi; uygun olmayabilir, yine de değiştirilmez. |
| Kollar arasında sıcak önbellek veya donanım farkı | Kısmen: her örnek kendi alt sürecinde EDD → SPT → CP-SAT sırasıyla koşar. Süre ölçümü yalnız betimleyicidir; kalite ölçütleri bundan etkilenmez. CP-SAT süre sınırı duvar saatine bağlıdır; makine yükü sonucu etkileyebilir, bu yüzden koşu `flock` altında yapılır ve yük ortalaması rapora yazılır. |
| Başarısız koşuların sessizce düşmesi | Temiz: §6. |
| Sonuçtan sonra ölçüt veya düzeltme değişikliği | Temiz: §5 sabit; sapma olursa raporun sapma kaydına yazılır. |
| Üretecin bir kolu kayırması | `UNKNOWN`: teslim tarihleri EDD'nin sıralama anahtarıdır ve yük tahmini `L` kaba bir yaklaşımdır. Sıkılık düzeyleri gerçek atölye dağılımına ayarlanmamıştır; bu, iddia tavanının sentetik kapsamla sınırlı olmasının nedenlerinden biridir. |

## 8. Yürütme planı

1. Bu belge commit'lenir (koşudan önce).
2. Üreteç, koşucu ve analiz betikleri ile birim testleri yazılır ve commit'lenir. Mühürlü koşuculara ve `qit_solver/` dosyalarına dokunulmaz.
3. Geliştirme tohumlarıyla duman denemesi (analize girmez).
4. Sayılan koşu: 360 örnek, `flock` altında, arka planda. Ham çıktı `reports/380_synthetic_on_time/` altına yazılır.
5. Analiz ve sonuç raporu: `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_RESULT.md`; her ön kayıtlı ölçüt, 1080 kol koşusunun durumu, sapma kaydı, ham dosyaların SHA-256 değerleri ve iddia denetimi.
6. Taslak PR (`Refs #380`). Ready, CI ve merge koordinatör oturumunda ve insan operatördedir.
