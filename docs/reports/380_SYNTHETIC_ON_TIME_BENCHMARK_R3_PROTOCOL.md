# #380 / #430 — Sentetik Zamanında Teslim Karşılaştırması, Üçüncü Koşu (R3, Güncel Varsayılanlı CP-SAT): Ön Kayıt

- **Issue:** #430 (CP-SAT'ın hazırlık süreli örneklerdeki zayıflığı), #380 (iş değeri ölçümü). Bu çalışma #380'in **gerçek veri protokolü değildir** ve onun mührünün yerine geçmez.
- **Tarih:** 2026-12-13
- **Önceki koşular:** R1 (`..._PROTOCOL.md`, `..._RESULT.md`, PR #429) ve R2 (`..._R2_PROTOCOL.md`, `..._R2_RESULT.md`, PR #432). Sonuçları, kanıt dosyaları ve raporları **değişmez**; bu belge onlara geriye dönük hiçbir şey eklemez.
- **Durum:** `PREREGISTERED / AWAITING_RUN_APPROVAL`. §0'daki K1–K3 proje sahibince 2026-12-13'te sohbette seçildi; K4 ve K5 aşağıda belirtildiği gibidir. Koşu henüz yapılmadı.
- **Sınanacak çözücü:** `origin/main` `7fd8b5c` sürümü (PR #434 model küçültme, #436 iki iş parçacığı varsayılanı, #438 takvimli sıcak başlangıç, #440 çok operasyonlu sıcak başlangıç dahil). Koşucu, sınanan commit SHA'sını ve `qit_solver/scheduling.py` ile `qit_solver/dispatching.py` dosyalarının SHA-256 değerlerini manifeste yazar.
- **Yürütücü:** Claude (yürütücü oturum). Onay, inceleme ve merge koordinatör oturumunda ve insan operatördedir.

---

## 0. Proje sahibinin kararı gereken noktalar

Her madde için bir öneri vardır. Kararlar koşudan sonra değiştirilemez.

| # | Karar | Seçim | Durum |
|---|---|---|---|
| K1 | CP-SAT süre sınırı | **10 s** (R1, R2 ile aynı) | onaylandı (2026-12-13, sohbet) |
| K2 | Örnek kümesi | **Yeni tohumlar `k = 21..30`**, aynı üreteç ve ızgara | onaylandı (2026-12-13, sohbet) |
| K3 | CP-SAT iş parçacığı | **2** (#436'dan beri takvimsiz modellerde `solve_scheduling_cp_sat` varsayılanı; R2 1 ile koştu) | onaylandı (2026-12-13, sohbet) |
| K4 | Soğuk kol (`warm_start=false`) ve pratik eşik | Soğuk kol **eklenir** (C3); eşik **5 yüzde puanı** (R2 ile aynı) | **öneri; onay bekliyor** |
| K5 | Çalıştırma | **Ayrı ve açık onay** (§8) | **bekliyor** |

## 1. İddialar

**H1 (birincil; sentetik örneklerde algoritma karşılaştırması, açık döngü):** §3'teki 360 yeni sentetik örnekte, 10 s süre sınırı ve **2 iş parçacığıyla** (güncel varsayılan) koşan sıcak başlangıçlı CP-SAT `min_tardy_jobs`, EDD ve SPT kural tabanlarının her birinden daha yüksek ortalama zamanında teslim oranı verir.

**H2 (sıcak başlangıcın etkisi):** Aynı örneklerde sıcak başlangıçlı CP-SAT, sıcak başlangıcı kapatılmış CP-SAT'tan (`warm_start=false`; aynı 2 iş parçacığı) daha yüksek ortalama zamanında teslim oranı verir.

**Çürütme:** İlgili eşleştirilmiş farkın ortalaması için §5'teki eşzamanlı aralığın alt sınırı 0'dan büyük değilse o karşılaştırma desteklenmez.

**İddia tipi:** sentetik örneklerde algoritma karşılaştırması. Süre ölçümleri bu donanıma bağlıdır ve yalnız betimleyicidir.

**Neden bir R3:** R2'den sonra model küçüldü, varsayılan iş parçacığı 2 oldu ve sıcak başlangıç takvimli ve çok operasyonlu modellere genişledi. R3, **bugünkü varsayılan ayarın** yeni, görülmemiş örneklerde kural tabanlarına göre durumunu ölçer. R2'de sıcak kolun kazancı çoğunlukla başlangıç planından geliyordu (hazırlık süreli `n ≥ 50` örneklerin 112/120'sinde); R3 bunu da ön kayıtlı betimleyici olarak yeniden sayar (§5.4).

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler gerçektir (doğrudan Python çağrısı; HTTP yığını yok). |
| Döngü | `open` |
| `sealed` | Bu belge koşudan önce commit'lenir; §0 kararları tamamlandıktan sonra hiçbir alan değişmez. |

**İddia tavanı — izin verilen en güçlü cümle:** "§3'teki üreteçle üretilen 360 sentetik örnekte (açık döngü, ön kayıtlı), 10 s sınırlı ve 2 iş parçacıklı sıcak başlangıçlı CP-SAT `min_tardy_jobs` zamanında teslim oranında EDD/SPT'den ortalama X yüzde puanı yüksektir (eşzamanlı %95 GA [a, b])."

**İzin verilmeyen cümleler:**

- **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.** Parasal kazanç, pilot değer ya da "bir şirkette zamanında teslimi X puan artırır" iddiası çıkarılamaz.
- Üretecin kapsamadığı özelliklere (serbest bırakma zamanları, takvim/bakım, **çok operasyonlu rota**, öncelik ağırlıkları, makineye bağlı hazırlık, n > 100, m > 6) genelleme yapılamaz. **Bu koşu PR #438 ve #440 ile eklenen takvimli ve çok operasyonlu sıcak başlangıçları sınamaz**; üreteç bu modelleri üretmez.
- EDD/SPT bir şirketin fiili planının yerine geçmez.
- R1, R2 ve R3 farklı örneklerdedir; "R2'ye göre X puan iyileşme" cümlesi kurulamaz. R3 ve R2 farklı iş parçacığı sayısıyla koştu; fark bu belgeden okunamaz. Sıcak başlangıcın etkisi yalnız H2'den (aynı örnekler, eşleştirilmiş) okunur.
- **Tekrarlanamazlık:** 2 iş parçacıklı CP-SAT koşuları tekrarlanamaz (eşit en iyi çizelge değişebilir; #436). Sonuç bu koşunun gözlemidir; yeniden koşuda sayılar değişebilir.
- Kuantum veya sezgisel (LNS) çözücü hakkında hiçbir iddia yoktur.

## 3. Örnekler

Örnekleme birimi **örnektir**.

- **Üreteç:** R1 ile aynı, sürüm `qit-380-synth-v1` (`scripts/gen_380_synthetic_instances.py`). Üreteç koduna dokunulmaz.
- **Izgara:** R1/R2 ile aynı 36 hücre: `n ∈ {20, 50, 100}`, `m ∈ {3, 6}`, `TF ∈ {0.2, 0.4, 0.6}`, hazırlık yok/var.
- **Değerlendirme tohumları:** `k = 21..30`; **36 × 10 = 360 örnek**. Tohum örnek özetine girdiği için bu örnekler R1 (`k = 1..10`) ve R2 (`k = 11..20`) örneklerinden farklıdır.
- **Geliştirme verisi:** R1'in `k = 1..10`, R2'nin `k = 11..20` örnekleri ve `k = 9001..9003`. `k = 21..30` örnekleri sayılan koşudan önce üretilip çözülmez; bu çalışmada #440'ın ölçümü de bu tohumları kullanmadı (tohum 7, rotalı örnek).
- **CP-SAT tohumu:** çözücü varsayılanı `20261015`.

## 4. Kollar ve eşleştirme

| Kol | Çağrı |
|---|---|
| EDD | `solve_scheduling_edd(p, "min_tardy_jobs")` |
| SPT | `solve_scheduling_spt(p, "min_tardy_jobs")` |
| CP-SAT sıcak (`CP_SAT`) | `solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 10.0, "num_workers": 2})` — `warm_start` varsayılanı açık |
| CP-SAT soğuk (`CP_SAT_COLD`) | aynı çağrı, `"warm_start": False` |

- **Örnek eşleştirmesi:** dört kol aynı 360 örnekte koşar.
- **Süreç yalıtımı:** örnek başına iki alt süreç (R2 ile aynı): ilki EDD, SPT ve sıcak CP-SAT'ı, ikincisi yalnız soğuk CP-SAT'ı koşar. Her alt süreçte `RLIMIT_AS` 512 MiB. Koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında sıralı yürür.
- **Süre bütçesi:** iki CP-SAT kolu aynı 10 s sınırı ve aynı 2 iş parçacığını alır (eşleşmiş). Kural tabanlarıyla süre bütçesi **eşleşmez**.
- **Bağımsız doğrulama:** her çizelge `validate_scheduling_candidate` ile doğrulanır; ölçütler doğrulayıcıdan alınır.
- **Sıcak başlangıç kaydı:** her sıcak koşu için `metadata["warm_start"]` kaydedilir.

## 5. Ölçütler, belirsizlik ve çoklu karşılaştırma

R2 §5 ile aynıdır; yalnız koşu etiketi değişir.

- **Birincil ölçüt:** `r_i,a = (n_i − geciken_iş_sayısı_i,a) / n_i`.
- **Doğrulayıcı aile:** C1 `r_CP_SAT − r_EDD` (H1), C2 `r_CP_SAT − r_SPT` (H1), C3 `r_CP_SAT − r_CP_SAT_COLD` (H2).
- **Yöntem:** eşleştirilmiş, hücre içinde katmanlı yüzdelik bootstrap; 10 000 yeniden örnekleme; bootstrap tohumu `380`; birim örnektir. **Bonferroni** (α = 0,05 / 3): her karşılaştırma için iki yanlı %98,33 aralık.
- **Karar kuralı:** H1 `SUPPORTED` (C1 ve C2 alt sınırı > 0), `PARTIALLY_SUPPORTED` (yalnız biri), `NOT_SUPPORTED` (ikisi de ≤ 0); H2 C3 alt sınırı > 0 ise `SUPPORTED`. Büyüklük etiketi: alt sınır ≥ 5 puan ise "pratik eşiğin üstünde", değilse "pozitif ama 5 puanlık pratik eşiğin altında".
- **Saptanabilir en küçük etki:** `UNKNOWN`; çalışma büyüklük bakımından keşif niteliğindedir.

### 5.4 Ön kayıtlı denetimler ve ikincil ölçütler (betimleyici)

- **Düzeltme başarısızlığı sayımı:** sıcak CP-SAT'ın geciken iş sayısı `min(EDD, SPT)` değerinden büyük ya da çözümsüz olan örnek sayısı; `warm_start.status != "APPLIED"` ya da ipucu eksik olan koşu sayısı. Beklenti 0; 0'dan büyük her değer örnek kimlikleriyle listelenir.
- **İyileştirme payı:** sıcak CP-SAT'ın iki kuralın iyisinden kesin olarak iyi olduğu örnek sayısı; **hazırlık süreli `n ≥ 50` örneklerde ayrıca** (R2'de 112/120'sinde kazanç başlangıç planındandı).
- Geciken iş sayısı, toplam gecikme, makespan, çözüm süresi, `PROVEN_OPTIMAL` payı, hücre başına ortalamalar, hazırlık var/yok ayrımı, bellek zirvesi (RSS).

Bunlar **betimleyicidir** ve hiçbir iddiayı desteklemez.

## 6. Durdurma ve dışlama kuralları

R2 §6 ile aynıdır: sabit örneklem (ara analiz yok); kesintide aynı çıktıdan devam ve sapma kaydı; başarısız CP-SAT kolu `r = 0` (örnek dışlanmaz); kural tabanı başarısızlığı beklenmez, olursa o karşılaştırmadan dışlanır ve 3 örneği aşarsa `INCONCLUSIVE`; ön koşul başarısızlığında koşu başlamaz; 360 × 4 = 1440 kol koşusunun tamamı sayılır.

## 7. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Ayar ve değerlendirme arasında tohum paylaşımı | Temiz: ayar `k = 1..10`, `11..20` ve 9001–9003 üzerinde; değerlendirme `21..30` koşudan önce üretilmez. |
| Doğru yanıtın yönteme ulaşması | Temiz: kollar yalnız problemi görür. |
| Değerlendirme kümesinde ayarlanan eşik | Temiz: süre, iş parçacığı sayısı, eşikler ve analiz bu belgede sabit. |
| 2 iş parçacığı ve makine yükü | Kısmen: 2 iş parçacıklı CP-SAT koşuları tekrarlanamaz ve makine yüküne duyarlıdır. Yük her örnek için kaydedilir; yük sınırı koşul **değildir**; etkisi `UNKNOWN`. Koşu `flock` altında tek başına yürür. |
| Başarısız koşuların sessizce düşmesi | Temiz: §6. |
| Sonuçtan sonra ölçüt değişikliği | Temiz: §5 sabit; sapma raporun sapma kaydına yazılır. |
| Üretecin bir kolu kayırması | `UNKNOWN` (R1/R2 ile aynı); sıcak başlangıç EDD/SPT'ye dayandığı için teslim tarihlerinin EDD anahtarı olması sıcak kolu da etkiler. |
| Yöntemin sonuç görülerek seçilmesi | Var ve yazılı: model küçültme, iş parçacığı ve sıcak başlangıç R1/R2 sonuçlarından sonra tasarlandı; bu yüzden R3 yeni örneklerde koşar. |

## 8. Yürütme planı ve ön koşullar

1. Bu belge ve R3 koşucusu/analizi/testleri taslak PR ile commit'lenir (R1 ve R2 dosyaları değişmez).
2. **Ön koşullar (hepsi sağlanmadan koşu başlamaz):**
   - Bu PR `main`'de ve K4 proje sahibince onaylı ve belgeye işli.
   - K5: çalıştırma için ayrı ve açık onay.
   - Koşucunun başlangıç denetimi geçer: bir geliştirme örneğinde sıcak kol `APPLIED` ve ipucu tam; soğuk kol `NOT_APPLIED / DISABLED`.
3. Sayılan koşu: 360 örnek, `flock` altında, arka planda; tahmini süre R2 gibi yaklaşık 2,1 saat. Ham çıktı `reports/380_synthetic_on_time_r3/` altına yazılır.
4. Analiz ve sonuç raporu: `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R3_RESULT.md`; her ön kayıtlı ölçüt, 1440 kol koşusunun durumu, sapma kaydı, ham dosyaların SHA-256 değerleri ve iddia denetimi.
5. Taslak PR (`Refs #380`, `Refs #430`). Ready, CI ve merge koordinatör oturumunda ve insan operatördedir.
