# #380 — Sentetik Zamanında Teslim Karşılaştırması, İkinci Koşu (Sıcak Başlangıçlı CP-SAT): Ön Kayıt

- **Issue:** #380 (iş değeri ölçümü), #430 (CP-SAT'ın hazırlık süreli örneklerdeki zayıflığı). Bu çalışma #380'in **gerçek veri protokolü değildir** ve onun mührünün yerine geçmez.
- **Tarih:** 2026-12-12
- **Önceki koşu (R1):** `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_PROTOCOL.md` ve `..._RESULT.md` (PR #429). R1'in `NOT_SUPPORTED` sonucu, kanıt dosyaları ve raporu **değişmez**; bu belge onlara geriye dönük hiçbir şey eklemez.
- **Durum:** `PREREGISTERED / EXECUTED`. Koşu 2026-12-12'de commit `753c1b0` üzerinde yapıldı; sonuç ve iddia denetimi: `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R2_RESULT.md`. Bu satır dışında belge koşudan sonra değişmedi.
- **Sınanacak çözücü:** PR #431'in (`fix/430-cp-sat-dispatching-warm-start-hint`) `main`'e girdiği sürüm. Bu belge yazılırken #429 ve #431 açıktı; ikisi de 2026-12-12'de `main`'e girdi (#431 → `7a7ff7c`, #429 → `8f1e132`) ve bu dal `origin/main` `8f1e132` ile güncellendi. Sınanan commit SHA'sı ve `qit_solver/scheduling.py` ile `qit_solver/dispatching.py` dosyalarının SHA-256 değerleri koşucu tarafından manifeste yazılır ve sonuç raporuna işlenir.
- **Yürütücü:** Claude (yürütücü oturum). Onay, inceleme ve merge koordinatör oturumunda ve insan operatördedir.

---

## 0. Proje sahibinin kararı gereken noktalar

Her madde için bir öneri vardır. Kararlar koşudan sonra değiştirilemez.

**Onay:** Proje sahibi 2026-12-12'de sohbette K1–K4 önerilerinin tamamını olduğu gibi kabul etti ("Önerileri onayla"). Bu kararlar bundan sonra değiştirilemez. K5 (çalıştırma) bu onayın kapsamında değildi; proje sahibi K5'i aynı gün, ön koşullar sağlandıktan sonra ayrıca onayladı ("Koşuyu başlat"). Onay, bu belgenin ilk commit'inden (`3d85f42`) ve koşucunun commit'inden (`990dba7`) sonra, sayılan koşudan önce işlenmiştir; onayla birlikte belgede yalnız durum satırı, bu paragraf, tablonun "Durum" sütunu ve §8'deki onay maddesi değişti.

| # | Karar | Öneri | Değerlendirilen seçenekler | Durum |
|---|---|---|---|---|
| K1 | CP-SAT süre sınırı | **10 s** (R1 ile aynı) | (a) 10 s: R1 ile karşılaştırılabilir, koşu en çok yaklaşık 2,1 saat · (b) 30 s üretim varsayılanı: en çok yaklaşık 6,2 saat | onaylandı |
| K2 | Örnek kümesi | **Yeni tohumlar `k = 11..20`**, aynı üreteç ve ızgara | (a) 11–20 · (b) 1–10 yeniden (önerilmez: teşhis ve düzeltme bu örnekler görülerek yapıldı) | onaylandı |
| K3 | Soğuk kol (`warm_start=false`) | **Eklenir**, doğrulayıcı üçüncü karşılaştırma olarak (§5) | (a) ekle: düzeltmenin etkisi aynı örneklerde eşleştirilmiş ölçülür, koşu süresi iki katına çıkar · (b) ekleme | onaylandı |
| K4 | Pratik eşik | **5 yüzde puanı** (R1 ile aynı yer tutucu) | (a) 5 puan · (b) başka bir değer | onaylandı |
| K5 | Çalıştırma | **Ayrı ve açık onay** (§8) | — | onaylandı |

## 1. İddialar

**H1 (birincil; sentetik örneklerde algoritma karşılaştırması, açık döngü):** §3'teki 360 yeni sentetik örnekte, 10 s süre sınırı ve tek iş parçacığıyla koşan **sıcak başlangıçlı** CP-SAT `min_tardy_jobs` (varsayılan ayar), EDD ve SPT kural tabanlarının her birinden daha yüksek ortalama zamanında teslim oranı verir.

**H2 (düzeltmenin etkisi):** Aynı örneklerde sıcak başlangıçlı CP-SAT, sıcak başlangıcı kapatılmış CP-SAT'tan (`warm_start=false`, R1'deki davranış) daha yüksek ortalama zamanında teslim oranı verir.

**Çürütme:** İlgili eşleştirilmiş farkın ortalaması için §5'teki eşzamanlı aralığın alt sınırı 0'dan büyük değilse o karşılaştırma desteklenmez.

**İddia tipi:** sentetik örneklerde algoritma karşılaştırması. Süre ölçümleri bu donanıma bağlıdır ve yalnız betimleyicidir.

**H1 neden kendiliğinden doğru değil:** sıcak başlangıç, ipucu ön çözümlemede kabul edilirse CP-SAT'ı iki kuralın iyisine eşitler; yani "kötü değil" tasarım gereği beklenir. H1 bunun ötesini sınar: CP-SAT kural tabanının **üstüne** çıkıyor mu ve ne kadar. Teşhiste (#430) büyük ve sıkı bir örnekte CP-SAT tabana eşit kaldı; H1'in desteklenmemesi gerçek bir olasılıktır. Ayrıca ipucunun süre içinde kabul edilmediği her örnek (CP-SAT, iki kuralın iyisinden kötü ya da çözümsüz) **düzeltme başarısızlığı** olarak sayılır ve raporlanır (§5.4).

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler gerçektir (doğrudan Python çağrısı; HTTP yığını yok). |
| Döngü | `open` |
| `sealed` | Bu belge koşudan önce commit'lenir; §0 kararları onaylandıktan sonra hiçbir alan değişmez. |

**İddia tavanı — izin verilen en güçlü cümle:** "§3'teki üreteçle üretilen 360 sentetik örnekte (açık döngü, ön kayıtlı), 10 s sınırlı sıcak başlangıçlı CP-SAT `min_tardy_jobs` zamanında teslim oranında EDD/SPT'den ortalama X yüzde puanı yüksektir (eşzamanlı %95 GA [a, b])."

**İzin verilmeyen cümleler:**

- **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.** Parasal kazanç, pilot değer ya da "bir şirkette zamanında teslimi X puan artırır" iddiası çıkarılamaz.
- Üretecin kapsamadığı özelliklere (serbest bırakma zamanları, takvim/bakım, çok operasyonlu rota, öncelik ağırlıkları, makineye bağlı hazırlık, n > 100, m > 6) genelleme yapılamaz. Sıcak başlangıç takvimli modelde ve çok operasyonlu rotalarda uygulanmaz; bu koşu onlar hakkında hiçbir şey söylemez.
- EDD/SPT bir şirketin fiili planının yerine geçmez.
- Süre ölçümlerinden başka donanım için performans iddiası çıkarılamaz.
- R1 ile R2 farklı örneklerdedir; "R1'e göre X puan iyileşme" cümlesi kurulamaz. Düzeltmenin etkisi yalnız H2'den (aynı örnekler, eşleştirilmiş) okunur.
- Kuantum veya sezgisel (LNS) çözücü hakkında hiçbir iddia yoktur.

## 3. Örnekler

Örnekleme birimi **örnektir**.

- **Üreteç:** R1 ile aynı, sürüm `qit-380-synth-v1` (`scripts/gen_380_synthetic_instances.py`; tanım R1 ön kaydı §3.2). Üreteç koduna dokunulmaz.
- **Izgara:** R1 ile aynı 36 hücre: `n ∈ {20, 50, 100}`, `m ∈ {3, 6}`, `TF ∈ {0.2, 0.4, 0.6}`, hazırlık yok/var.
- **Değerlendirme tohumları:** `k = 11..20`; **36 × 10 = 360 örnek**. Tohum örnek özetine girdiği için bu örnekler R1'dekilerden farklıdır.
- **Geliştirme verisi:** R1'in `k = 1..10` örnekleri ve `k = 9001..9003`. Teşhis ve düzeltme bunlar görülerek yapıldı; bu koşunun analizine girmezler. `k = 11..20` örnekleri sayılan koşudan önce üretilip çözülmez.
- **CP-SAT tohumu:** çözücü varsayılanı `20261015`.

## 4. Kollar ve eşleştirme

| Kol | Çağrı |
|---|---|
| EDD | `solve_scheduling_edd(p, "min_tardy_jobs")` |
| SPT | `solve_scheduling_spt(p, "min_tardy_jobs")` |
| CP-SAT sıcak (`CP_SAT`) | `solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 10.0, "num_workers": 1})` — `warm_start` varsayılanı açık |
| CP-SAT soğuk (`CP_SAT_COLD`) | aynı çağrı, `"warm_start": False` |

- **Örnek eşleştirmesi:** dört kol aynı 360 örnekte koşar.
- **Süreç yalıtımı:** örnek başına iki alt süreç; ilki EDD, SPT ve sıcak CP-SAT'ı, ikincisi yalnız soğuk CP-SAT'ı koşar. Her alt süreçte `RLIMIT_AS` 512 MiB. Koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında sıralı yürür.
- **Süre bütçesi:** iki CP-SAT kolu aynı 10 s sınırı alır (eşleşmiş). Sıcak kolun kural planlarını üretme süresi 10 s'nin dışındadır (milisaniye düzeyi) ve kol süresine dahil ölçülür. Kural tabanlarıyla süre bütçesi **eşleşmez**; R1'deki gibi "10 s CP-SAT bütçesi karşısında anlık kural" olarak raporlanır.
- **Bağımsız doğrulama:** her çizelge `validate_scheduling_candidate` ile doğrulanır; ölçütler doğrulayıcıdan alınır.
- **Sıcak başlangıç kaydı:** her sıcak koşu için `metadata["warm_start"]` (durum, kural, ipucu verilen ve toplam değişken sayısı) kaydedilir.

## 5. Ölçütler, belirsizlik ve çoklu karşılaştırma

### 5.1 Birincil ölçüt

R1 ile aynı: `r_i,a = (n_i − geciken_iş_sayısı_i,a) / n_i`.

### 5.2 Doğrulayıcı aile (üç karşılaştırma)

| Karşılaştırma | Fark | İddia |
|---|---|---|
| C1 | `r_i,CP_SAT − r_i,EDD` | H1 |
| C2 | `r_i,CP_SAT − r_i,SPT` | H1 |
| C3 | `r_i,CP_SAT − r_i,CP_SAT_COLD` | H2 |

- **Yöntem:** eşleştirilmiş, hücre içinde katmanlı yüzdelik bootstrap; 10 000 yeniden örnekleme; bootstrap tohumu `380`; birim örnektir (R1 ile aynı işlev).
- **Çoklu karşılaştırma:** üç karşılaştırma üzerinde **Bonferroni**: her biri için iki yanlı %98,33 aralık (α = 0,05 / 3); aile düzeyinde %95.
- **Etkin birim sayısı:** 360 eşleştirilmiş örnek.
- **Saptanabilir en küçük etki:** C1 ve C2 için `UNKNOWN`. R1'de farkların standart sapması 0,43 ve 0,38 idi, ama o dağılım düzeltmeden önceki çöküşü içeriyordu ve burada geçerli sayılamaz. Katmanlı bootstrap hücre içi değişkenliği kullandığı için aralık genişliği raporda gözlenen değerle verilir. Çalışma bu yüzden büyüklük bakımından keşif niteliğindedir; yön kararı §5.3'e göre verilir.

### 5.3 Karar kuralı

| Sonuç | Koşul |
|---|---|
| H1 `SUPPORTED` | C1 ve C2'de alt sınır > 0 |
| H1 `PARTIALLY_SUPPORTED` | Yalnız birinde alt sınır > 0 (hangisi olduğu yazılır) |
| H1 `NOT_SUPPORTED` | İkisinde de alt sınır ≤ 0 |
| H2 `SUPPORTED` / `NOT_SUPPORTED` | C3'te alt sınır > 0 / ≤ 0 |
| `INCONCLUSIVE` (ilgili karşılaştırma) | §6'daki dışlama sınırı aşılırsa |

Büyüklük etiketi (K4): alt sınır ≥ 5 yüzde puanı ise "pratik eşiğin üstünde", değilse "pozitif ama 5 puanlık pratik eşiğin altında". Eşik bir şirket verisine dayanmaz.

### 5.4 Ön kayıtlı denetimler ve ikincil ölçütler (betimleyici)

- **Düzeltme başarısızlığı sayımı:** sıcak CP-SAT'ın geciken iş sayısının `min(EDD, SPT)` değerinden büyük olduğu ya da çözüm vermediği örnek sayısı; ayrıca `warm_start.status != "APPLIED"` olan ve ipucu verilen değişken sayısı toplam değişken sayısından küçük olan koşu sayısı. Beklenti 0'dır; 0'dan büyük her değer raporda örnek kimlikleriyle listelenir.
- **İyileştirme payı:** sıcak CP-SAT'ın iki kuralın iyisinden kesin olarak iyi olduğu örnek sayısı (tabanın üstüne çıkma).
- Geciken iş sayısı, toplam gecikme, makespan, çözüm süresi; CP-SAT `PROVEN_OPTIMAL` payı (iki kol); hücre başına ortalamalar; hazırlık var/yok ayrımı (R1'de koşudan sonra seçilmişti, burada önceden kayıtlıdır ama yine betimleyicidir).

Bunlar ortalama ve düzeltilmemiş %95 bootstrap aralığıyla **betimleyici** olarak raporlanır ve **hiçbir iddiayı desteklemez**.

## 6. Durdurma ve dışlama kuralları

- **Sabit örneklem:** 360 örneğin tamamı bir kez koşar; ara analiz yok.
- **Kesinti:** koşucu aynı çıktı dosyasından devam eder, tamamlanmış örnekleri yeniden koşmaz; her devam sapma kaydına yazılır.
- **CP-SAT kolu başarısızlığı** (sıcak ya da soğuk; `TIMEOUT_UNKNOWN`, bellek, çökme, doğrulama hatası): örnek dışlanmaz; o kol için `r = 0` sayılır. Bu kural C3'te iki yöne de aynı uygulanır.
- **Kural tabanı başarısızlığı:** beklenmez. Olursa örnek o karşılaştırmadan dışlanır; dışlanan örnek 360'ın %1'ini (3 örnek) aşarsa o karşılaştırma `INCONCLUSIVE` olur.
- **Ön koşul başarısızlığı:** koşucunun başlangıç denetimi (§8, adım 3) geçmezse koşu başlamaz; bu bir sapma değil, koşunun yapılmamasıdır.
- Sessizce düşürülen koşu yoktur: rapor 360 × 4 = 1440 kol koşusunun tamamının durumunu sayar.

## 7. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Ayar ve değerlendirme arasında tohum paylaşımı | Temiz, K2 (a) seçilirse: düzeltme `k = 1..10` görülerek geliştirildi; değerlendirme `k = 11..20` üzerindedir ve koşudan önce üretilmez. |
| Doğru yanıtın yönteme ulaşması | Temiz: kollar yalnız problemi görür. Sıcak kol kural planlarını kendisi üretir; bu yöntemin parçasıdır, sızıntı değildir. |
| Değerlendirme kümesinde ayarlanan eşik | Temiz: süre sınırı, eşikler, ızgara ve analiz bu belgede sabit. |
| Kollar arasında sıcak önbellek veya donanım farkı | Kısmen: iki CP-SAT kolu ayrı alt süreçlerde ve art arda koşar; makine yükü kollar arasında değişebilir. R1'de yük ortalaması ortalama 4,98, en çok 11,70 idi. Yük her örnek için kaydedilir; koşu başlangıcındaki ve koşu boyunca yük rapora yazılır. Yük sınırı bir koşul olarak **konmamıştır**; etkisi `UNKNOWN` kalır. |
| Başarısız koşuların sessizce düşmesi | Temiz: §6. |
| Sonuçtan sonra ölçüt veya düzeltme değişikliği | Temiz: §5 sabit; sapma olursa raporun sapma kaydına yazılır. |
| Üretecin bir kolu kayırması | `UNKNOWN`: R1 ile aynı gerekçe; ayrıca sıcak başlangıç EDD/SPT'ye dayandığı için teslim tarihlerinin EDD anahtarı olması sıcak kolu da etkiler. |
| Yöntemin sonuç görülerek seçilmesi | Var ve açıkça yazılı: sıcak başlangıç R1'in sonucundan sonra tasarlandı. Bu yüzden R2 yeni örneklerde koşar ve R1 sonucu değişmez. |

## 8. Yürütme planı ve ön koşullar

1. Bu belge commit'lenir.
2. İkinci koşunun koşucusu ve analizi yazılır, birim testleriyle commit'lenir (R1 koşucusu ve analizi değişmez).
3. **Ön koşullar (hepsi sağlanmadan koşu başlamaz):**
   - PR #429 (üreteç ve R1 kanıtı) ve PR #431 (sıcak başlangıç) `main`'de; bu dal ikisini de içerecek biçimde güncel. **Sağlandı (2026-12-12, `origin/main` `8f1e132`).**
   - §0'daki K1–K4 kararları proje sahibince onaylı ve bu belgeye işli. **Sağlandı (2026-12-12).**
   - Koşucunun başlangıç denetimi geçer (güncel dalda geliştirme tohumlarıyla 2026-12-12'de geçti; sayılan koşunun başında yeniden çalışır): bir geliştirme örneğinde sıcak kol `warm_start.status == "APPLIED"` ve ipucu tam; soğuk kol `NOT_APPLIED / DISABLED` verir. Böylece düzeltmesiz bir çözücüyle yanlışlıkla koşu yapılamaz.
   - K5: çalıştırma için ayrı ve açık onay. **Sağlandı (2026-12-12).**
4. Sayılan koşu: 360 örnek, `flock` altında, arka planda. Ham çıktı `reports/380_synthetic_on_time_r2/` altına yazılır.
5. Analiz ve sonuç raporu: `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R2_RESULT.md`; her ön kayıtlı ölçüt, 1440 kol koşusunun durumu, sapma kaydı, ham dosyaların SHA-256 değerleri ve iddia denetimi.
6. Taslak PR (`Refs #380`, `Refs #430`). Ready, CI ve merge koordinatör oturumunda ve insan operatördedir.
