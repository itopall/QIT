# #507 — Gerçekçi Sentetik Pilot: Dönemli, Kesintili ve Kayan Ufuklu Ölçüm: Ön Kayıt (MÜHÜRLÜ)

- **Issue:** #507. İlgili: #380 (iş değeri ölçümü), #361 (K1 yük hedefi), #372 (K4 kullanıcı davranış modeli). Bu çalışma #380'in **gerçek veri protokolü değildir**, onun mührünün yerine geçmez ve #380'in kabul ölçütlerinin hiçbirini işaretlemez. #380 açık kalır.
- **Ad:** Issue bu çalışmayı "R3" diye anar. `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R3_PROTOCOL.md` adlı, PR #443 ve #447 ile biten başka bir R3 zaten vardır. Karışıklığı önlemek için bu belge çalışmayı **SP** (sentetik pilot, #507) diye anar. Ad kararı §0'daki K0'dadır.
- **Tarih:** 2026-12-17
- **Durum:** `SEALED` (2026-12-17, mühür tabanı `origin/main` `bd5e153`; ayrıntı aşağıdaki mühür kaydında). §0'da K0–K6 sahipçe kabul edildi (2026-12-17); K7 bekliyor. Üreteç, simülatör, koşucu ve analiz PR #509 ile `main`'e girdi (merge `8571447`). Kalibrasyon (§8.2 adım 4) 2026-12-17'de yalnız `5001..5012` tohumlarıyla yapıldı (PR #510, merge `bd5e153`); kararları §3.5'tedir. C1 için MDE 40 geçmişte 5 puanı aştı (5,44). Sahip K3 için (c1)'i seçti: 48 geçmiş, hücre başına 12, tohumlar `5101..5148` (2026-12-17, [PR #510 yorumu 7801184347](https://github.com/itopall/QIT/pull/510#issuecomment-7801184347)); 48 geçmişte C1 MDE 4,97 puandır. Değerlendirme tohumlarıyla (`5101..5148`) hiçbir örnek üretilmedi ve hiçbir koşu yapılmadı.
- **Taslağın yazıldığı taban:** `origin/main` `3baf6e9`. **Mühür tabanı:** `origin/main` `bd5e153`. Sınanan çözücü ve SP kod dosyalarının SHA-256 değerleri aşağıdaki mühür kaydındadır; koşucu aynı değerleri her koşunun manifestine de yazar.
- **Önceki koşular:** R1 (PR #429), R2 (PR #432), R3 (PR #443, #447), R4 (#430; PR #457, #458), #460 (PR #479). Sonuçları, kanıt dosyaları, koşucuları ve raporları **değişmez**. Bu belge onlara geriye dönük hiçbir şey eklemez. `AGENTS.md` §5 mühürlü kod kuralı gereği SP kendi üretecini, koşucusunu ve testini kullanır.
- **Yürütücü:** Claude (yürütücü oturum). Onay, inceleme ve merge koordinatör oturumunda ve insan operatördedir.

## Mühür kaydı

Bu belge §8.2 adım 5 ile 2026-12-17'de mühürlendi. Mühür tabanı `origin/main` `bd5e153` (`bd5e153e493667c419548d16ec9c97597cfb0e6e`, PR #510'un merge commit'i). Protokol (PR #508), üreteç, simülatör, koşucu ve analiz (PR #509) ve kalibrasyon (PR #510) bu commit'tedir. Mühür, belgenin bu sürümü mühür PR'ıyla `main`'e merge edildiğinde yürürlüğe girer.

**Sınanan çözücü dosyaları** (koşucunun `SOLVER_FILES` listesi; başlangıç denetimi bunların güncel SHA-256 değerlerinin bu belgede yazılı olmasını ister, §9.4 madde 16):

| Dosya | SHA-256 (`bd5e153`) |
|---|---|
| `qit_solver/scheduling.py` | `8d6004a306d39139aa95ed4f93ff22165186edcb9ef474b398d547103f71d274` |
| `qit_solver/dispatching.py` | `dcc8fd708d58d19924b974acd30b6d8e2c67a859f984650b941aaf935a522c3b` |

Bu değerler kalibrasyon koşusunun manifestindeki değerlerle aynıdır (§3.5): çözücü kalibrasyondan sonra değişmedi.

**SP kod dosyaları** (koşucunun `SP_FILES` listesi; koşucu bunları her çağrıda manifestin `sp_file_sha256` alanına yazar):

| Dosya | SHA-256 (mühürlü sürüm) |
|---|---|
| `scripts/gen_507_synthetic_pilot.py` | `b106df24fff1e9549790ff8613a0d94b34657d1becbeb5f681b89021cd23745e` |
| `scripts/sim_507_rolling_horizon.py` | `74dfdd0df4736fdfad033d6f062084435a4fc7070ff0594f5b4786abdf516b5c` |
| `scripts/run_507_synthetic_pilot.py` | `f306f39384b82c36346a741924dcb8f05751e2fd8cf622270a532856e5d9d0fb` |
| `scripts/analyze_507_synthetic_pilot.py` | `73cf7322c840247b51faf83fe51613dc9b3bc538e179d8b4bab28e34ca5f961c` |

Üreteç, simülatör ve analiz `bd5e153`'teki haliyle mühürlenir. Koşucu, mühür PR'ının incelemesinde (koordinatör bulgusu N1) tek bir değişiklikle mühürlenir: `--k7-approval` değeri artık bir yorum bağlantısı biçiminde olmalıdır (aşağıda). Koşucunun `bd5e153`'teki SHA-256 değeri `cd0a670d2caaa7cb611b25bf822fb64220577cc4ea524ea8014fcae2eb803f4b` idi. Mühür PR'ı başka bir SP betiğini ve çözücü dosyasını değiştirmez.

**Koşucunun mührü tanıması:** koşucu (`protocol_seal_status`) yukarıdaki `Durum` satırında `SEALED` geçtiğini ve `NOT_SEALED` geçmediğini, çözücü SHA-256 değerlerinin belgede yazılı olduğunu denetler. Çözücü dosyalarından biri değişirse değerlendirme tohumları reddedilir. Değerlendirme koşusu ayrıca temiz çalışma ağacı ve `--k7-approval` ile sahibin K7 onayının bağlantısını ister; bağlantı `https://github.com/itopall/QIT/(issues|pull)/<n>#issuecomment-<id>` biçiminde olmalıdır, değilse koşu başlamaz (§9.4 madde 16). Koşucu yalnız biçimi denetler; onayın gerçekten sahibe ait olduğunu koordinatör denetler.

**Mühürden sonra:**

- §1–§7 değişmez. Belgede mühürden sonra yapılan her değişiklik, hangi bölümde olursa olsun, sonuç raporunun sapma kaydına tarih, neden ve etkiyle yazılır (§6). Ölçüt, aile, düzeltme yöntemi ya da tohum değişmesi gerekirse yeni bir ön kayıt açılır.
- K7 onayı bu belgeye işlenmez; sonuç raporuna ve koşu manifestine (`--k7-approval`) yazılır. Böylece onay mühürlü belgeyi değiştirmez.
- Sayılan koşunun manifestindeki `solver_file_sha256` ve `sp_file_sha256` değerleri sonuç raporunda bu tablolarla karşılaştırılır. Fark varsa sapma kaydına yazılır.

---

## 0. Proje sahibinin kararı gereken noktalar

Her madde için bir öneri vardır. Kararlar mühürden önce verilir, mühürden sonra değiştirilemez.

**Onay:** Proje sahibi K0–K6'da önerilerin tamamını 2026-12-17'de kabul etti ([PR #508 yorumu 7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039), koordinatör oturumunun sahibin açık talimatıyla yazdığı yorum). K7 (çalıştırma) bu onayın kapsamında değildir; koşu mühürden sonra ayrı ve açık onayla başlar. K3 (c) koşullu kaldı: kalibrasyonda C1'in MDE'si 5 puanı aştı ve sahip 2026-12-17'de (c1)'i seçti ([PR #510 yorumu 7801184347](https://github.com/itopall/QIT/pull/510#issuecomment-7801184347)). Bu karar K7 onayı değildir.

| # | Karar | Öneri | Değerlendirilen seçenekler | Durum |
|---|---|---|---|---|
| K0 | Çalışmanın adı | **SP** (#507), dosya öneki `507_` | (a) SP · (b) issue'daki "R3" (önerilmez: `380_..._R3` ile çakışır) · (c) R5 (R1–R4 sırasını sürdürür ama #430 zincirine ait sanılabilir) | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) SP, önek `507_` |
| K1 | CP-SAT süre sınırı (her yeniden planlamada) | **10 s** (R1–R4 ile aynı) | (a) 10 s: en çok yaklaşık 16 saat koşu (§8) · (b) 30 s üretim varsayılanı: en çok yaklaşık 47 saat | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) 10 s, duvar saati; deterministik süre sınırı yok (§10.7) |
| K2 | Bellek tavanı ve iş parçacığı | **`RLIMIT_AS` 512 MiB, `num_workers = 1`** (#507 kapsamı ve `AGENTS.md` §4) | (a) 512 MiB, 1 iş parçacığı: R2 ayarı; üretim varsayılanı değildir · (b) 1 GiB, 2 iş parçacığı: #451'den beri HTTP çözücü varsayılanı; 2 iş parçacığı 512 MiB altında çöker (#448, `qit_solver/constants.py`) | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) 512 MiB, 1 iş parçacığı |
| K3 | Senaryo ızgarası ve geçmiş sayısı | **2 yük × 2 teslim sıkılığı = 4 hücre, hücre başına 10 geçmiş, toplam 40 geçmiş ve 320 sayılan dönem** (§3) | (a) 40 geçmiş · (b) 30 geçmiş (süre −%25, MDE büyür) · (c) kalibrasyondaki MDE 5 puanı aşarsa sahip geçmiş sayısını artırır | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) 40 geçmiş; kalibrasyonda C1'in MDE'si 5,44 puan çıktı (§3.5) ve sahip **(c1)'i seçti: hücre başına 12, toplam 48 geçmiş ve 384 sayılan dönem**, tohumlar `5101..5148`; MDE formülü ve analiz değişmez (sahip, 17 Ara 2026, [PR #510 yorumu 7801184347](https://github.com/itopall/QIT/pull/510#issuecomment-7801184347)) |
| K4 | Kollar | **EDD, SPT, BEST_RULE vekilleri ve QIT** (§4) | (a) dört kol · (b) BEST_RULE olmadan (önerilmez: R2'de kazancın bir kısmı "iki kuralın iyisini seçmek"ten geliyordu) | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) dört kol |
| K5 | Pratik eşik | **5 yüzde puanı** (R1–R3 ile aynı yer tutucu, şirket verisine dayanmaz) | (a) 5 puan · (b) başka bir değer | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) 5 puan |
| K6 | `ASSUMPTION` parametreleri | **Mühürden önce birincil kaynakla doğrulanabilenler kaynaklı yazılır, kalanlar `ASSUMPTION` olarak kalır ve iddia tavanına girer** (§3.3) | (a) öneri · (b) tümü `ASSUMPTION` kalır, kaynak taraması yapılmaz | kabul edildi (sahip, 17 Ara 2026, PR #508 yorumu [7798680039](https://github.com/itopall/QIT/pull/508#issuecomment-7798680039)); seçilen: (a) kaynak taraması (§3.3) |
| K7 | Çalıştırma | **Ayrı ve açık onay** (§8) | — | bekliyor |

## 1. İddialar

**Birincil ölçüt** #380 ile aynıdır: dönem başına zamanında teslim oranı (ağırlıksız) ve aynı dönemde QIT − taban farkı (yüzde puan). Tanım §5.1'dedir.

**H1 (birincil, doğrulayıcı):** §3'teki üreteçle üretilen 48 kesintili sentetik geçmişte, kayan ufukla yeniden planlanan sıcak başlangıçlı CP-SAT `min_tardy_jobs` (**QIT kolu**), sayılan dönemler üzerinden ortalama zamanında teslim oranında **EDD vekilinden (C1) ve SPT vekilinden (C2)** yüksektir.

**H2 (doğrulayıcı; aramanın katkısı):** Aynı geçmişlerde QIT kolu, her yeniden planlamada EDD ve SPT planlarından `min_tardy_jobs` bakımından iyi olanı uygulayan **BEST_RULE vekilinden (C3)** yüksektir.

**H2 neden kendiliğinden doğru değil:** Sıcak başlangıç, her tek çözümde CP-SAT'ı BEST_RULE planına eşit ya da daha iyi yapar (R4 H1, yapısal garanti). Ama SP kapalı döngüdür. Her çözüm o anda açık tüm işlerdeki geciken iş sayısını en aza indirir. Ölçüt ise teslim tarihi o döneme düşen işlere bakar. Bu yüzden çözüm bazında üstünlük dönem bazında üstünlüğü garanti etmez. Bugünü kurtaran bir plan, yarının işlerini geciktirebilir. Ayrıca makine arızası planı geçersiz kılar. Teşhiste (#430) hazırlık süreli büyük örneklerde CP-SAT kural tabanına eşit kaldı. Bu yüzden H2'nin desteklenmemesi gerçek bir olasılıktır.

**Çürütme:** İlgili eşleştirilmiş farkın ortalaması için §5.3'teki Holm kararı sıfır hipotezini reddetmezse o karşılaştırma desteklenmez.

**İddia tipi:** simülasyonda kapalı döngü davranışı (yeniden planlama politikalarının karşılaştırılması). Süre ve bellek ölçümleri bu donanıma bağlıdır ve betimleyicidir.

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: tohumlu üretilmiş iş akışı ve arıza olayları. Çözücüler gerçektir (doğrudan Python çağrısı; HTTP yığını yok). |
| Döngü | `closed`: bir kolun planı, sonraki yeniden planlamada görülen durumu (bekleyen işler, makine hazırlık durumu, devam eden işler) değiştirir. Kısaltma: `SIM`. |
| `sealed` | Mühürlü (`SEALED`, 2026-12-17, taban `bd5e153`; belge başındaki mühür kaydı). Mühür sayılan ilk koşudan önce yapıldı ve mühür PR'ı `main`'e merge edildiğinde yürürlüğe girer. |

**İddia tavanı — izin verilen en güçlü cümle:** "§3'teki `qit-507-sp-v1` üreteciyle üretilen 48 kesintili sentetik geçmişin 384 sayılan haftalık döneminde (simülasyon, kapalı döngü, ön kayıtlı), 10 s sınırlı ve tek iş parçacıklı sıcak başlangıçlı CP-SAT `min_tardy_jobs` ile kayan ufukta yeniden planlama, zamanında teslim oranında EDD **vekilinden** ortalama X, SPT **vekilinden** ortalama Y, BEST_RULE **vekilinden** ortalama Z yüzde puanı yüksektir (Bonferroni eşzamanlı %95 GA [a, b])."

**İzin verilmeyen cümleler:**

- **Yalnız sentetik veri ve vekil taban; gerçek şirket değeri iddiası yasaktır.** "QIT bir şirketin planlamasından iyidir", "bir fabrikada zamanında teslimi X puan artırır" ya da parasal kazanç cümlesi kurulamaz.
- EDD, SPT ve BEST_RULE **vekildir**; bir şirketin fiili planının ya da bir planlamacının kararlarının yerine geçmez. Planlamacının yargısı, modelin ifade edemediği gerçek kısıtlar ve planın uygulanabilirliği simüle edilmez.
- `ASSUMPTION` işaretli parametrelere (§3.3) dayanan her sonuç o varsayımlara koşulludur. Başka yük, arıza, acil sipariş ya da teslim tarihi desenlerine genelleme yapılamaz.
- Üretecin kapsamadığı özelliklere genelleme yapılamaz: çok operasyonlu rotalar, vardiya takvimleri, öncelik ağırlıkları, makineye bağlı hazırlık, `m ≠ 4`, planlamacının bilmediği arıza süreleri, iptal ve miktar değişikliği.
- **Bit düzeyinde tekrar üretilebilirlik iddia edilmez.** CP-SAT süre sınırı duvar saatine bağlıdır; aramanın nerede durduğu makine yüküne göre değişebilir. Aynı tohumla yeniden koşu başka bir plan verebilir ve kapalı döngüde fark sonraki dönemlere taşınır. Sonuç bu koşunun gözlemidir.
- Süre ölçümlerinden başka donanım için performans iddiası çıkarılamaz. K2 (a) seçildiği için sonuç üretim varsayılanı olan 2 iş parçacığı ve 1 GiB ayarı için **söylenemez**.
- SP, R1–R4 ve #460 farklı örneklerde ve farklı döngü türündedir. Aralarında "X puan iyileşme" cümlesi kurulamaz.
- #361 ve #372 için çıkan değerler yalnız **gerekçeli varsayım girdisidir**, ölçülmüş kullanıcı yükü değildir.
- Kuantum veya sezgisel (LNS) çözücü hakkında hiçbir iddia yoktur.
- **Doygunluğa yakın bölge:** (0,90, gevşek) hücresi doygunluğa yakındır. Kalibrasyonda gerçekleşen yükü 0,93 ve 0,95 olan akışlarda açık iş sayısı sayılan haftalar boyunca arttı (§3.5). Bu hücrenin sonucu durağan bir atölyenin uzun dönem ortalaması olarak yazılamaz; yalnız 2 ısınma ve 8 sayılan haftalık pencere için geçerlidir. Açık işin haftalık eğilimi bu hücre için betimleyici olarak raporlanır (§5.4).

## 3. Üreteç, senaryolar ve tohumlar

### 3.1 Örnekleme birimi ve bağımsızlık

- **Ölçüt birimi: dönem.** Dönem bir haftadır: 5 gün × 2 vardiya × 8 saat = **4800 çalışma dakikası**. Çalışılmayan zaman zaman ekseninden çıkarılmıştır (`ASSUMPTION`, §3.3).
- **Bağımsız birim: geçmiş.** Bir geçmiş, bir tohumla üretilen dışsal olay akışı (iş gelişleri, acil siparişler, arızalar) ve onun simülasyonudur. Aynı geçmişin dönemleri birbirinden bağımsız değildir: devreden işler ve makine durumu bir dönemden ötekine geçer. Bu yüzden belirsizlik **geçmiş düzeyinde kümelenerek** hesaplanır (§5.2). Etkin birim sayısı 384 dönem değil, **48 geçmiştir**.
- **Geçmiş uzunluğu:** 2 ısınma haftası + 8 sayılan hafta = 10 hafta. Isınma haftaları analize girmez.
- **Dönem sayısının gerekçesi:** #380 en az 8 geçmiş dönem ister; her geçmiş bu alt sınırı karşılar. Geçmiş sayısı ilk olarak süre bütçesiyle 40 seçildi; kalibrasyondaki MDE yüzünden sahip K3 (c1) ile 48'e çıkardı (§0). Saptanabilir en küçük etki (MDE) kalibrasyondan önce bilinmiyordu; kalibrasyonda, mühürden önce şu formülle hesaplandı: `MDE = (z_{1−α/6} + z_{0,80}) × σ_h / √n`, `n` planlanan geçmiş sayısıdır (K3 (c1) sonrası 48). Burada `σ_h`, kalibrasyon geçmişlerinde geçmiş başına ortalama farkın standart sapmasıdır, α = 0,05'tir ve 3 karşılaştırma için Bonferroni payı kullanılır. MDE 5 puanı aşarsa K3 (c) uygulanır ya da çalışma büyüklük bakımından keşif niteliğinde etiketlenir. **Kalibrasyon sonucu (§3.5):** `n = 40` ile C1 5,44 puan, C2 1,74 puan, C3 1,57 puan; C1 eşiği aştı ve K3 (c) sahibe gitti. Sahip (c1)'i seçti. **`n = 48` ile MDE: C1 4,97 puan, C2 1,59 puan, C3 1,43 puan;** üçü de 5 puanın altındadır. Formül değişmedi.

### 3.2 Senaryo ızgarası (4 hücre)

| Etken | Düzeyler |
|---|---|
| Hedef makine yükü `ρ` | 0,80 · 0,90 |
| Teslim tarihi sıkılığı (akış payı çarpanı `c`) | gevşek (`c = 6`) · sıkı (`c = 3`); §3.4 bant denetimi dört hücrede de sağlandı, `c` değişmedi (§3.5) |

Bütün hücrelerde sabit olanlar: `m = 4` ilişkisiz makine, sıraya bağlı aile hazırlığı açık, acil sipariş payı %10, arızalar açık. Hücre başına 12 değerlendirme geçmişi (K3 (c1)).

### 3.3 Üreteç (sürüm `qit-507-sp-v1`) ve parametre kaynakları

Her geçmişin tohumu: `int(sha256("qit-507-sp-v1|rho={ρ}|tightness={loose|tight}|seed={k}").hexdigest()[:16], 16)`. Bu değer `random.Random`'a verilir. Özette `c`'nin sayısal değeri değil sıkılık etiketi yer alır; böylece §3.4'teki bir `c` ayarı akışın geri kalanını değiştirmez. Olay akışı **dışsaldır**: kollardan bağımsız olarak bir kez üretilir ve dört kol aynı akışı görür (ortak rastgele sayılar).

**Yuvarlama kuralı (tek kural):** geliş anları (P1), arıza başlangıçları (P9), onarım süreleri (P10) ve teslim tarihleri (P7) sürekli değerlerden üretilir ve **dakikaya `round` edilir**. Süreler (işlem, hazırlık, onarım) en az 1 dakikadır. Kural dışsal akış üretilirken **bir kez** uygulanır; simülatör ve kollar yalnız bu tam sayı akışı görür ve yeniden yuvarlamaz. Gerekçe: takvimli model zamanları tam sayı ister (`qit_solver/scheduling.py:40`, `_safe_time`: `type(value) is int`), ve dört kolun aynı tam sayı akışı görmesi eşleştirmenin koşuludur. Yeniden planlamada `t0`'a kaydırılan zamanlar tam sayı farkı olduğu için tam sayı kalır.

Kaynak sütunu üç değer alır:

- **İÇ:** depodaki mühürlü bir üreteçten alınmıştır. Lisans sorunu yoktur.
- **KALİBRE:** değeri kalibrasyon tohumlarında belirlenir (§3.4).
- **`ASSUMPTION`:** birincil kaynakla doğrulanmamıştır. Literatürde yaygın bir kalıp olabilir, ama bu belge yazılırken kaynak okunup doğrulanmadı. Hiçbir harici veri kümesi ya da lisansı doğrulanmamış kod kullanılmaz; kaynaklar yalnız yöntem tanımı için anılır.

| # | Parametre | Değer | Kaynak | Not |
|---|---|---|---|---|
| P1 | İş geliş süreci | Poisson; `λ` iş/dakika, çalışma zamanı üzerinde | KAYNAK (kalıp: [S1]); gerçekçilik `ASSUMPTION` | Dinamik atölye çalışmalarında yaygın ve kabul gören bir varsayımdır [S1]; ama gerçeği temsil ettiği doğrulanmadı ve okunan bir çalışma onu kısıtlayıcı bulup Gamma dağılımı kullanır [S3]. Gelen iş aynı anda serbest bırakılır (`release = geliş`). Siparişin önceden bilinmesi modellenmez. |
| P2 | Geliş hızı `λ` | `λ = ρ × m × A / E[p̄]`, çarpan 1,0 (kalibrasyon kararı, §3.5) | KALİBRE | **Yük tanımı:** hedef yük `ρ = λ × E[p̄] / (m × A)`. Tanım arza dayalı ve dışsaldır: akıştan hesaplanır, kollardan bağımsızdır ve hazırlığı içermez. Sıraya bağlı hazırlık kolun politikasına bağlı olduğu için yüke katılırsa hücrenin tanımı kola göre değişirdi (PR #509 incelemesi, soru 5). `A` kullanılabilirlik (P9–P10), `E[p̄]` uygun makinelerdeki ortalama işlem süresi. Gerçekleşen kullanım (hazırlık dahil ve hariç) kol başına ikincil ölçüt olarak raporlanır (§5.4). Kalibrasyonun ±0,02 ölçütü ve sonucu §3.5'tedir. |
| P3 | Makine sayısı | `m = 4` | `ASSUMPTION` | R1–R4 ızgarası `m ∈ {3, 6}` aralığındadır |
| P4 | İşlem süreleri | `base_j ~ randint(10, 100) × 6` dakika; makine hız çarpanı `f_m ~ U[0,8, 1,2]`; `p_jm = max(1, round(base_j × f_m × U[0,9, 1,1]))` | İÇ (`qit-380-synth-v1` §3.2, ölçek `ASSUMPTION`) | R1 yapısı korunur, ölçek dakikaya ve iş başına 1–10 saate taşınır |
| P5 | Uygunluk | her (iş, makine) çifti 0,8 olasılıkla uygun; hiç uygun makine kalmazsa biri düzgün seçilir | İÇ (`qit-380-synth-v1` §3.2) | |
| P6 | Sıraya bağlı hazırlık | 4 aile; iş başına düzgün atama; `s(f, g) ~ randint(2, 10) × 6` dakika (`f ≠ g`), `s(f, f) = 0`; makineden bağımsız | İÇ (`qit-380-synth-v1` §3.2, ölçek `ASSUMPTION`) | Aile geçiş matrisi geçmiş başına bir kez çekilir |
| P7 | Teslim tarihi | `d_j = geliş_j + c × p̄_j`; `p̄_j` uygun makinelerdeki ortalama işlem süresi; `c = 6` (gevşek) ve `c = 3` (sıkı) (§3.2; kalibrasyonda değişmedi, §3.5) | KAYNAK (kalıp: [S1]), KALİBRE (`c` değeri) | İş içeriğiyle orantılı akış payı (TWK) kalıbı; kullanımı [S1]'de aktarılan sonuçlarla desteklenir. `c` yalnız §3.4'teki bant denetimi başarısız olursa, mühürden önce ve yalnız kalibrasyon tohumlarında ayarlanır. |
| P8 | Acil sipariş | gelen işin %10'u acildir; acil işte `c_acil = 1,5` | `ASSUMPTION` | Acil iş, P1 akışının parçasıdır; ayrı bir akış değildir |
| P9 | Arızalar arası süre | makine başına üstel, ortalama 4800 çalışma dakikası (makine başına haftada ortalama 1 arıza) | `ASSUMPTION` | Kaynak bulunamadı. Okunan tek kaynak üstel yerine Weibull kullanır (yıpranmayı yakalamak için) [S3]; üstel seçim bu yüzden basitleştirmedir. |
| P10 | Onarım süresi | üstel, ortalama 120 dakika; en çok 960 dakikaya kesilir | `ASSUMPTION` | Hedef kullanılabilirlik yaklaşık %97,6. Kaynak bulunamadı; okunan tek kaynak onarım süresini Normal dağılımla modeller [S3]. |
| P11 | Arızada iş | kesintiye uğrayan iş aynı makinede kalır ve onarımdan sonra **kalan süresiyle devam eder** (kesinti-devam) | `ASSUMPTION` | Yeniden başlama (kesinti-tekrar) modellenmez |
| P12 | Planlayıcının arıza bilgisi | arıza başladığı anda onarımın gerçek bitiş zamanı bilinir | `ASSUMPTION` | İyimser bilgi. Bütün kollar için aynıdır; kolları ayırmaz ama kesintinin etkisini küçük gösterebilir. |
| P13 | Yeniden planlama anları | her vardiya başı (günde 2, haftada 10) ve her arıza başlangıcı | KAYNAK (politika türü: [S2]); sıklık `ASSUMPTION` | Acil sipariş bir sonraki vardiya başını bekler (en çok 480 dakika) |
| P14 | Dondurulmuş bölge | yalnız başlamış işler dondurulur; başlamamış her iş yeniden planlanabilir | `ASSUMPTION` | Dondurma işlem başlangıcına göre yapılır; yarım kalan hazırlık yok sayılır ve bütün kollara aynı kural uygulanır (§9.4 madde 7; PR #509 incelemesi, soru 2). Plan oynaklığı ikincil ölçüt olarak sayılır (§5.4) |
| P15 | Isınma | 2 hafta, boş atölyeden | KALİBRE | Kalibrasyonda açık iş sayısının 2. haftadan sonra yatay seyrettiği denetlenir; seyretmiyorsa ısınma uzatılır ve sapma olarak değil, mühürden önceki kalibrasyon kararı olarak yazılır. **Kalibrasyon (§3.5):** ölçüt sıkı hücrelerde sağlandı, gevşek hücrelerde sağlanmadı. (0,90, gevşek) hücresindeki artış yük kaynaklı olduğu için ısınma 2 hafta bırakıldı. **Bu, bu satırdaki "uzatılır" kuralından açık bir sapmadır**; mühürden önceki kalibrasyon kararı olarak gerekçesiyle §3.5'te yazılıdır ve koordinatörce kabul edildi ([PR #510 yorumu 7800764807](https://github.com/itopall/QIT/pull/510#issuecomment-7800764807)). |
| P16 | Çalışma zamanı | vardiya dışı zaman eksenden çıkarılır; takvim modeli yalnız makine durumunu (devam eden iş, onarım) ifade etmek için kullanılır | `ASSUMPTION` | Vardiya takvimi modellenmez |

**KAYNAK** değeri: kaynak okunup doğrulandı, ama yalnız **kalıbı** (dağılım ailesi, kural türü, politika türü) gerekçelendirir. Sayısal değerler kaynaktan alınmadı; onlar `ASSUMPTION` ya da KALİBRE kalır.

#### 3.3.1 Kaynak taraması (K6 (a), 2026-12-17)

Sahip K6 (a)'yı seçti. Yürütücü P1, P7, P9, P10 ve P13 için kaynak aradı. Yalnız tam metni ya da ilgili bölümü okunabilen kaynaklar yazıldı. Kaynaklar yalnız yöntem gerekçesi olarak anılır. Hiçbir harici veri ya da kod alınmadı (`AGENTS.md` §4.4).

| Kod | Künye | Erişim | Neyi destekler |
|---|---|---|---|
| [S1] | Baker, K. R. ve Trietsch, D. *Research Notes for Chapter 15*, *Principles of Sequencing and Scheduling* (Wiley, 2009, 2019) kitabının araştırma notları dizisi. Telif © 2009, 2019 K. R. Baker ve D. Trietsch. Tuck School of Business sitesinde yazarların yayımladığı PDF: `https://faculty.tuck.dartmouth.edu/images/uploads/faculty/principles-sequencing-scheduling-2e/Notes2e15.pdf` | Tam metin okundu (2026-12-17) | P1: dinamik atölye kuyruk modellerinde Markov (üstel aralıklı) gelişlerin yaygın olduğu ve "bazen pratik" sayıldığı. P7: TWK teslim tarihi kuralının kullanımının Wein (1991) sonuçlarıyla desteklendiği. |
| [S2] | Kaplan, S. ve Rabadi, G. "Aerial Refueling Process Rescheduling Under Job Related Disruptions." *Selected Papers and Presentations Presented at MODSIM World 2010 Conference and Expo*, NASA NTRS 20110012102, 2011. Dağıtım: kamuya açık (`GOV_PUBLIC_USE_PERMITTED`). | Tam metin okundu (2026-12-17) | P13: sürekli, dönemsel ve olay güdümlü yeniden planlama tanımları; paralel makinede birleşik dönemsel + olay güdümlü yaklaşımın Church ve Uzsoy'a ait olduğu. |
| [S3] | Lassoued, S., Lier, S. ve Schwung, A. "Policy-Based Reinforcement Learning with Action Masking for Dynamic Job Shop Scheduling under Uncertainty: Handling Random Arrivals and Machine Failures." arXiv:2601.09293v1, 14 Ocak 2026. | HTML sürümünün ilk %95'i okundu (2026-12-17) | Karşı kanıt: gelişler için Gamma, arızaya kadar süre için Weibull, onarım için Normal dağılım kullanır. Poisson gelişleri kısıtlayıcı bulur. |

**Sonuç:**

| Parametre | Durum | Açıklama |
|---|---|---|
| P1 | KAYNAK (kalıp), `ASSUMPTION` (gerçekçilik) | Poisson yaygın bir modelleme varsayımıdır [S1]; gerçek bir atölyeyi temsil ettiği iddia edilmez ve buna karşı görüş vardır [S3]. `λ` KALİBRE kalır. |
| P7 | KAYNAK (kalıp), KALİBRE (`c`) | TWK kalıbı [S1]. `c` değerleri §3.4 ile kalibre edilir. |
| P9 | `ASSUMPTION` | Üstel arıza süresini destekleyen okunabilir kaynak bulunamadı; [S3] Weibull kullanır. |
| P10 | `ASSUMPTION` | Üstel onarım süresini destekleyen okunabilir kaynak bulunamadı; [S3] Normal kullanır. |
| P13 | KAYNAK (politika türü), `ASSUMPTION` (sıklık) | Dönemsel + olay güdümlü birleşik politika literatürde tanımlıdır [S2]. Vardiya başı sıklığı ve acil siparişin bir sonraki vardiyayı beklemesi varsayımdır. |

**Okunamadığı için anılmayan kaynaklar:** Baker, K. R. (1984), "Sequencing Rules and Due-Date Assignments in a Job Shop," *Management Science* 30(9):1093–1104, DOI `10.1287/mnsc.30.9.1093`: künye Crossref'te doğrulandı, ama tam metin erişime kapalı (yayıncı sayfası HTTP 403). Vieira, G. E., Herrmann, J. W. ve Lin, E. (2003), "Rescheduling Manufacturing Systems: A Framework of Strategies, Policies, and Methods," *Journal of Scheduling* 6(1):39–62, DOI `10.1023/A:1022235519958`: künye doğrulandı, tam metin ve özet erişime kapalı. Bu ikisi destek olarak sayılmaz.

### 3.4 Tohum planı

| Küme | Tohumlar | Kullanım |
|---|---|---|
| Yasak (başka çalışmalar) | `1..90`, `101..106`, `9001..9003`, `9101..9103` | R1–R4, #460 ve P6 S5. SP koşucusu bunları reddeder. Üreteç sürümü tohum özetine girdiği için örnekler zaten farklıdır; yine de çakışma kuralı tutarlılık için uygulanır. |
| Duman ve birim testi | `9201..9203` | Yalnız koşucu ve üreteç testleri. Analize girmez. |
| Kalibrasyon | `5001..5012` (hücre başına 3) | P2, P7'deki `c`, P15 ve MDE (§3.1) yalnız bunlarla belirlenir. Kollar burada koşabilir. Sonuçları H1 ve H2'ye girmez. |
| Değerlendirme | `5101..5148` (hücre başına 12; K3 (c1)) | Sayılan koşu. Mühürden önce üretilmez ve çözülmez. Hücre eşlemesi: `5101..5112` (0,80, gevşek) · `5113..5124` (0,80, sıkı) · `5125..5136` (0,90, gevşek) · `5137..5148` (0,90, sıkı). `5141..5148` yasak kümeyle, kalibrasyon ve duman tohumlarıyla çakışmaz (test). |

- **CP-SAT tohumu:** çözücü varsayılanı `20261015`.
- Değerlendirme tohumları bu koşuyla harcanır. Sonuç ne olursa olsun P2, `c` ya da P15'in yeniden kalibrasyonunda kullanılmaz.

**Kalibrasyon bant denetimi (tavan ve taban etkisine karşı):** Kalibrasyon tohumlarında her hücre için dört kolun sayılan dönemler üzerinden ortalama zamanında teslim oranlarının ortalaması hesaplanır. Bu değer **%20–%95 bandında** olmalıdır. Bant dışındaki hücrede yalnız o hücrenin `c` değeri ayarlanır: oran %20'nin altındaysa `c` artırılır, %95'in üstündeyse azaltılır. Ayar 0,5 adımlarla yapılır ve denetim aynı kalibrasyon tohumlarında yinelenir. Her ayar, eski ve yeni `c` değeriyle ve gözlenen oranla, P2 ve P15 gibi **mühürden önceki bir kalibrasyon kararı** olarak bu belgeye yazılır; sapma sayılmaz. Gevşek hücrenin `c` değeri sıkı hücreninkinden büyük kalmalıdır. Bant ayarla sağlanamazsa durum mühürden önce koordinatöre ve sahibe bildirilir. Değerlendirme tohumlarında hiçbir ayar yapılmaz.

### 3.5 Kalibrasyon kararları (§8.2 adım 4, 2026-12-17)

**Sınır:** Bu bölümdeki sayılar yalnız kalibrasyon tohumlarından (`5001..5012`, hücre başına 3 geçmiş) gelir. H1 ya da H2 için kullanılmaz ve hiçbir yerde iddia olarak yazılmaz. Kollar arası farklar yalnız MDE için `σ_h` hesabına girer. Değerlendirme tohumlarıyla (`5101..5148`) hiçbir akış üretilmedi ve hiçbir şey çözülmedi.

**Koşu:** `origin/main` `8571447` (temiz ağaç), `run_507_synthetic_pilot.py --seed-set calibration`; ön kayıtlı ayar (dört kol, 10 hafta, 2 ısınma, 10 s duvar saati, `num_workers = 1`, `RLIMIT_AS` 512 MiB). Koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında, ayrık süreç grubunda, arka planda yürüdü: 2026-12-17 08:43:45–08:56 UTC. 48 geçmiş × kol koşusunun 48'i `OK` oldu; süre 758 s (QIT kolu 753 s, üç vekil toplam 5 s). OR-Tools 9.15.6755, Python 3.10.12. Koşu başında yük ortalaması 2,6, çözümlerde en çok 18,4 oldu (aynı makinede başka oturumlar çalışıyordu). Ham çıktı depoya girmez; yer ve SHA-256 değerleri aşağıdadır.

**Ölçütler koşudan önce yazıldı.** Özet betiği `calib_507_summary.py` (aşağıda), çıktı okunmadan önce, 2026-12-17 11:45 +03'te P15 ve MDE ölçütleriyle birlikte yazıldı.

| Karar | Ölçüt | Gözlenen | Karar |
|---|---|---|---|
| P2 `λ` çarpanı | Dışsal yük `ρ̂ = Σ_j p̄_j / (m × H × Â)`, `Â` = ufuk içindeki onarım payı düşülmüş kullanılabilirlik; hedef ±0,02 | 12 akışta `ρ̂ / ρ` havuz ortalaması 0,972; geçmiş başına standart sapma 0,069; standart hata 0,020 (1'den farkı 1,4 standart hata). Hücre ortalamaları: (0,80, gevşek) 0,808 · (0,80, sıkı) 0,762 · (0,90, gevşek) 0,933 · (0,90, sıkı) 0,800 | **Çarpan 1,0, dört hücrede de** (`LAMBDA_MULTIPLIER` değişmez). Gerekçe aşağıda. |
| P7 `c` (§3.4 bant) | Hücre başına dört kolun ortalama zamanında teslim oranının ortalaması %20–%95 | (0,80, gevşek) %89,4 · (0,80, sıkı) %72,1 · (0,90, gevşek) %78,0 · (0,90, sıkı) %59,9 | **Dördü de bantta; `c` değişmez** (gevşek 6, sıkı 3). |
| P15 ısınma | Hücre × kol başına, vardiya başı açık iş sayısının haftalık ortalaması (3 geçmiş); 2–9. haftalarda en küçük kareler eğimi × 7, aynı haftaların ortalamasının %25'i içinde | Sıkı hücrelerin 8 kolunda ölçüt sağlandı (sapma payı en çok 0,16). (0,80, gevşek) dört kolda sağlanmadı (0,26–0,29). (0,90, gevşek) dört kolda sağlanmadı (QIT 0,38, EDD 0,65) | **Isınma 2 hafta kalır; P15 kuralından açık sapma** (kalibrasyon kararı, koordinatör kabulü [PR #510 yorumu 7800764807](https://github.com/itopall/QIT/pull/510#issuecomment-7800764807)). Gerekçe aşağıda. |
| MDE (§3.1) | `MDE = (z_{1−α/6} + z_{0,80}) × σ_h / √40`; `σ_h` = 12 kalibrasyon geçmişinde geçmiş başına ortalama farkın örneklem standart sapması | C1 `σ_h` = 10,64 → **MDE 5,44 puan**; C2 `σ_h` = 3,41 → 1,74 puan; C3 `σ_h` = 3,06 → 1,57 puan | **C1 için 5 puan aşıldı: durma koşulu.** Sahip **(c1)**'i seçti ([PR #510 yorumu 7801184347](https://github.com/itopall/QIT/pull/510#issuecomment-7801184347)): 48 geçmiş; `n = 48` ile C1 4,97, C2 1,59, C3 1,43 puan. |
| Tepe bellek (§8.1) | 512 MiB tavanı altında kalır | QIT çözüm alt süreçlerinde en çok 69,7 MiB | Tavanla sorun yok. |
| Sıcak plan geri dönüşü (§8.1) | QIT çözümlerinin %20'sini aşmaz | 1617 çözümün 0'ı `WARM_START_PLAN` (%0); 1611 `OPTIMAL`, 6 `FEASIBLE` (süre sınırında); `QIT_SOLVE_FAILURE` 0 | Durma koşulu yok. K1, K2 ve P3 yeniden açılmaz. |

**P2 gerekçesi.** Çarpan 1,0 ile tanımın beklenen değeri hedefe eşittir: `E[p̄] = 55 × 6 × E[f_m] × E[gürültü] = 330` dakika ve `A = 4800 / (4800 + 120)`. 960 dakikadaki kesme onarım ortalamasını yaklaşık 0,04 dakika düşürür; etkisi ihmal edilebilir. Gerçekleşen akışta `ρ̂` geçmişten geçmişe yaklaşık 0,06 oynar. Bunun kaynağı geçmiş başına bir kez çekilen makine hız çarpanları (P4) ve Poisson sayısıdır. 3 tohumluk hücre ortalamasının belirsizliği (yaklaşık ±0,035) ±0,02 toleransından büyüktür. Hücre başına çarpanı 3 akışa göre ayarlamak gürültüye uydurmak olur ve bu ayar değerlendirme akışlarına taşınmaz, çünkü onlar başka akışlardır. Havuzlanmış oran 1'den anlamlı biçimde farklı değildir. ±0,02 ölçütü bu yüzden tanımın beklenen değerine uygulanır; o değer kurgu gereği hedefe eşittir. Gerçekleşen `ρ̂` ve gerçekleşen kullanım (hazırlık dahil ve hariç) ikincil olarak raporlanır. Hazırlık dahil gerçekleşen kullanım kalibrasyonda (0,90, gevşek) hücresinde 0,94–0,95'e çıktı.

**P15 gerekçesi.** Boş atölyeden başlangıç geçişi ilk haftada biter: ρ = 0,80 hücrelerinde ve (0,90, sıkı) hücresinde 1. haftanın ortalaması 2–9. haftaların düzeyinde ya da üstündedir. (0,80, gevşek) hücresinde ölçüt düşük düzeydeki (haftalık ortalama 3,6–7,9 iş) tekdüze olmayan oynama yüzünden sağlanmadı; artan bir eğilim yoktur. (0,90, gevşek) hücresinde açık iş, gerçekleşen yükü 0,95 ve 0,93 olan iki akışta (5008, 5009) 9. haftaya kadar artar. Üçüncü akışta (5007, `ρ̂` = 0,91) 2. haftadaki tepe sonra düşer. Bu artış yük kaynaklıdır, ısınma kaynaklı değildir. Geçmiş içinde hiçbir ısınma uzunluğu onu yataylaştırmaz, çünkü artış 9. haftaya kadar sürer. Isınmayı uzatmak ya sayılan dönemleri azaltır ya geçmişleri uzatır; ikisi de seriyi düzleştirmez. Kollar aynı akışı gördüğü ve fark dönem içinde eşleştiği için bu durum eşleştirmeyi bozmaz. Yük sınırına yakın hücrede açık işin birikmesi ölçülmek istenen kapalı döngü etkisinin parçasıdır (§7, "Kapalı döngüde birikimli ayrışma"). **Sapma kaydı (mühürden önce):** Bu karar P15 satırındaki "seyretmiyorsa ısınma uzatılır" kuralından açıkça ayrılır. Koordinatör sapmayı bu gerekçeyle kabul etti ([PR #510 yorumu 7800764807](https://github.com/itopall/QIT/pull/510#issuecomment-7800764807)). Karşılığında (0,90, gevşek) hücresi §2'de "doygunluğa yakın bölge" olarak sınırlandı ve açık işin haftalık eğilimi hücre ayrımlı ikincil ölçüt olarak eklendi (§5.4, §9.4 madde 20). Kalibrasyon çıktısında bu eğilim (hafta başına açık iş) (0,90, gevşek) hücresinde kollara göre +0,7 ile +1,5 arasında, öteki üç hücrede −0,07 ile +0,21 arasında çıktı (betimleyici; iddia değildir).

**MDE ve K3 (c).** C1'deki büyük `σ_h` hücreler arası farktan gelir. ρ = 0,90 hücrelerinde EDD vekili açık iş biriktirir ve fark geçmiş başına 6–32 puana çıkar; ρ = 0,80'de 0–8 puanda kalır. Hücre içi havuzlanmış standart sapma 7,56'dır ve MDE'yi 3,87 puana indirir. §5.2'deki bootstrap hücre içinde katmanlıdır, bu yüzden hücreler arası fark aralığa girmez. Ama §3.1'deki formül düz standart sapmayı yazar; bu belge onu değiştirmez. Sahibin seçenekleri:

- **(c1)** Geçmiş sayısını artırmak. Formül değişmeden MDE ≤ 5 için `n ≥ ((2,394 + 0,842) × 10,64 / 5)² = 47,4`, yani hücre başına 12, toplam **48 geçmiş** (48 geçmişte MDE 4,97 puan). Değerlendirme tohumları `5101..5148` olur ve §3.4 ile §5.2 buna göre güncellenir. Tahmini süre kalibrasyonda ölçülen hızla yaklaşık 50–60 dakikadır (§8.1'deki 16 saatlik üst sınır gerçek süreden çok yüksektir).
- **(c2)** 40 geçmişte kalıp C1'i büyüklük bakımından keşif niteliğinde etiketlemek (§3.1). C2 ve C3 bu durumdan etkilenmez.
- **(c3)** §3.1 formülünde `σ_h` için hücre içi havuzlanmış standart sapmayı kullanmak (MDE 3,87). Bu seçenek formül tanımını mühürden önce değiştirir ve sahibin açık kararını gerektirir.

**Sahip kararı (2026-12-17):** (c1), 48 geçmiş, hücre başına 12, tohumlar `5101..5148` ([PR #510 yorumu 7801184347](https://github.com/itopall/QIT/pull/510#issuecomment-7801184347); koordinatör önerisi [PR #510 yorumu 7800764807](https://github.com/itopall/QIT/pull/510#issuecomment-7800764807)). Formül ve analiz değişmez; yalnız örneklem büyür. (c3) seçilmedi, çünkü formülü kalibrasyon sonucunu gördükten sonra değiştirmek sonucu görerek yöntem seçmek olurdu.

**Ham dosyalar** (`/home/vest/skill-staging/507-calibration/`, depoya girmez):

| Dosya | SHA-256 |
|---|---|
| `run/runs.jsonl` | `d4b04d9675f00359b2f8f2866b0d9cab05346301afcbf15f5899b96207c3b8f2` |
| `run/periods.jsonl` | `d932397e05ac1a0e8ca81453b2b875efef1d525c1ef43a13568d30e00825fba4` |
| `run/replans.jsonl` | `a0a401fc4046d6e73b0204944aad7e622c89d194aaf103f96d1f20c9a29d2f60` |
| `run/manifest.jsonl` | `0ab9027a3b823bf72ac3dbbfb7e20b0a32552ff43479426daddecc303432cfb5` |
| `run/calibration_summary.json` | `8f42e9b6c58db0f1b949f409dd8d59489fa9d35a2b15589e63c67ca300f4d9fd` |
| `calib_507_summary.py` (özet betiği) | `f293a7483e555014a314655c5b0c4028a4b5228437ca28c90eba5ca9b8c5a02b` |
| `run.log` | `c95db6f19ec199cb5c1250281ea23986a776fa48d16368a738ad8d203d504ada` |

Manifestteki dosya özetleri: `qit_solver/scheduling.py` `8d6004a306d39139aa95ed4f93ff22165186edcb9ef474b398d547103f71d274`, `qit_solver/dispatching.py` `dcc8fd708d58d19924b974acd30b6d8e2c67a859f984650b941aaf935a522c3b`. Kalibrasyondan sonraki kod değişiklikleri: analize hazırlık dahil kullanım ve açık iş eğilimi ikincil ölçütleri eklendi, `PLANNED_HISTORIES` 48 oldu (§9.4 madde 19–21). Üreteçte yalnız değerlendirme tohum kümesi ve hücre eşlemesi değişti (`5101..5148`, hücre başına 12); koşucuda yalnız bir hata iletisi değişti. Kalibrasyon akışlarını belirleyen kod (tohum özeti, çekiliş sırası, `ALLOWANCE`, `LAMBDA_MULTIPLIER`, kalibrasyon tohum eşlemesi) ve simülatör kalibrasyondaki haliyle aynıdır.

## 4. Kollar ve eşleştirme

| Kol | Her yeniden planlamada çağrı | Ad |
|---|---|---|
| EDD | `solve_scheduling_edd(p, "min_tardy_jobs")` | **EDD vekili** |
| SPT | `solve_scheduling_spt(p, "min_tardy_jobs")` | **SPT vekili** |
| BEST_RULE | EDD ve SPT planlarından geciken iş sayısı, eşitse toplam gecikmesi küçük olan; o da eşitse EDD | **BEST_RULE vekili** |
| QIT | `solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 10.0, "num_workers": 1})`, `warm_start` varsayılanı açık | QIT |

- **Vekil adlandırması:** Rapor, tablo ve özetlerde üç taban her yerde "vekil" sözcüğüyle anılır. "Şirket planı", "mevcut planlama" ya da "planlamacı" sözcükleri taban için kullanılmaz.
- **Eşleştirme:** dört kol aynı geçmişin aynı dışsal olay akışını görür. Kol içi durum (bekleyen işler, makine durumu) kapalı döngü gereği kollar arasında ayrışır. Bu ayrışma ölçülmek istenen etkidir.
- **Eşleşen bilgi:** her kol aynı anlarda (P13) yeniden planlar ve aynı bilgiyi görür. Hiçbir kol gelecekteki gelişleri ya da arızaları görmez.
- **Planın uygulanması:** her makine kendi sırasını planlanan sırayla uygular. Başlangıç, planlanan başlangıçtan ve makinenin, işin ve hazırlığın hazır olduğu andan geç olanıdır. Bir sonraki yeniden planlama anına kadar başlayan işler dondurulur.
- **Model girdisi:** her yeniden planlamada saat `t0` sıfıra kaydırılır. Devam eden iş ve bilinen onarım, makinenin `machine_calendars` takviminde `maintenance` aralığı olarak verilir. Makinenin son ailesi `initial_setup_times` ile verilir. Takvim alanı yüzünden her çözüm takvimli modeli kullanır (#438 takvimli sıcak başlangıç). Teslim tarihleri de `t0`'a kaydırılır. Teslim tarihi `t0`'dan önce geçmiş işin kaydırılmış teslim tarihi negatif olur ve 0'a kırpılır, çünkü takvimli model negatif zaman kabul etmez. Kırpılan iş her planda gecikmiş kalır. Geciken iş sayısı değişmez, toplam gecikmesi her planda aynı sabit kadar azalır. Bu yüzden planların sözlük sırası (önce geciken iş sayısı, sonra toplam gecikme) korunur (§9.4 madde 9; PR #509 incelemesi, soru 1). Dönem ölçütleri (§5.1) kırpılmamış gerçek teslim tarihleriyle hesaplanır.
- **Süre bütçesi:** kural vekilleriyle süre bütçesi **eşleşmez**. Rapor bunu "10 s CP-SAT bütçesi karşısında anlık kural" diye yazar. Gerçek bir planlamacının harcadığı süre ölçülmez.
- **Süreç yalıtımı:** her geçmiş × kol ayrı bir alt süreçte, `RLIMIT_AS` 512 MiB (K2 (a)) ile koşar. Koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında sıralı yürür.
- **Bağımsız doğrulama:** her plan, uygulanmadan önce `validate_scheduling_candidate` ile doğrulanır. Simülatörün ürettiği gerçekleşen çizelge, ayrı bir denetimle (makine çakışması yok, uygunluk, arıza ve onarım aralığında işlem yok, hazırlık süreleri) yeniden denetlenir.

## 5. Ölçütler, belirsizlik ve çoklu karşılaştırma

### 5.1 Birincil ölçüt

Sayılan dönem `t` için `J_t`, teslim tarihi `[başlangıç_t, bitiş_t)` aralığına düşen işlerdir. Teslim tarihleri dışsal olduğu için `J_t` dört kolda aynıdır (payda eşleşir).

`r_{h,t,a} = |{ j ∈ J_t : C_{j,a} ≤ d_j }| / |J_t|`

- Tam teslim tarihinde biten iş zamanındadır.
- Dönem sonunda bitmemiş iş, teslim tarihi geçtiği için geciken sayılır. Bu yüzden simülasyonun son sayılan dönemin sonundan öteye sürmesi gerekmez.
- `|J_t| = 0` olan dönem analizden çıkarılır ve sayılır (beklenmez).
- Eşleştirilmiş fark: `Δ_{h,t} = r_{h,t,QIT} − r_{h,t,taban}`, yüzde puan.
- Tahmin edilen nicelik: 384 sayılan dönemin eşit ağırlıklı ortalama farkı.

### 5.2 Doğrulayıcı aile ve belirsizlik

| Karşılaştırma | Fark | İddia |
|---|---|---|
| C1 | QIT − EDD vekili | H1 |
| C2 | QIT − SPT vekili | H1 |
| C3 | QIT − BEST_RULE vekili | H2 |

- **Yöntem:** eşleştirilmiş, **küme (geçmiş) düzeyinde ve hücre içinde katmanlı** yüzdelik bootstrap. Her yeniden örneklemede her hücreden 12 geçmiş yerine konarak çekilir ve seçilen geçmişlerin 8 sayılan dönemi birlikte alınır. 10 000 yeniden örnekleme, bootstrap tohumu `507`.
- **Büyüklük aralığı:** üç karşılaştırma için Bonferroni eşzamanlı %95 (her biri iki yanlı %98,33).

### 5.3 Çoklu karşılaştırma ve karar kuralı

- **Holm (doğrulayıcı aile, α = 0,05, 3 karşılaştırma).** Her karşılaştırma için bootstrap p değeri `p = min(1, 2 × min(P*(Δ̄* ≤ 0), P*(Δ̄* ≥ 0)))` olarak hesaplanır. p değerleri küçükten büyüğe sıralanır ve sırasıyla 0,05/3, 0,05/2, 0,05 düzeyinde sınanır. İlk reddedilmeyen karşılaştırmada durulur.

| Sonuç | Koşul |
|---|---|
| H1 `SUPPORTED` | C1 ve C2 Holm ile reddedildi ve ortalama farkları > 0 |
| H1 `PARTIALLY_SUPPORTED` | Yalnız biri (hangisi olduğu yazılır) |
| H1 `NOT_SUPPORTED` | İkisi de reddedilmedi ya da reddedilenin farkı < 0 |
| H2 `SUPPORTED` / `NOT_SUPPORTED` | C3 reddedildi ve fark > 0 / değil |
| `INCONCLUSIVE` (ilgili karşılaştırma) | §6'daki sınır aşılırsa |

- **Hüküm yalnız Holm kararından çıkar.** §5.2'deki Bonferroni eşzamanlı aralığı 0'ı içerse bile hüküm değişmez ve rapor bu durumu açıkça yazar. Holm sonraki karşılaştırmaları Bonferroni'den gevşek düzeyde sınadığı için bu durum olabilir. Aralık yalnız büyüklüğü ve büyüklük etiketini verir.
- **Büyüklük etiketi (K5):** eşzamanlı aralığın alt sınırı ≥ 5 yüzde puanı ise "pratik eşiğin üstünde", değilse "pozitif ama 5 puanlık pratik eşiğin altında". Eşik şirket verisine dayanmaz.
- Negatif ve anlamlı bir fark (QIT vekilden kötü) ayrı bir bulgu olarak raporlanır. Hükmün yönü ne olursa olsun sonuç raporu yazılır.

### 5.4 İkincil ölçütler (betimleyici, iddia desteklemez)

Her biri kol başına ortalama ve **düzeltilmemiş** %95 küme bootstrap aralığıyla raporlanır. Hiçbiri bir iddiayı desteklemez.

- Dönem başına toplam gecikme ve en büyük gecikme. `min_tardy_jobs`, zaten gecikmiş işleri öteleyebilir. Toplam gecikme eşitlik bozucusu bunu yalnız kısmen sınırlar. En büyük gecikme bu "aç kalma" riskinin göstergesidir.
- Dönem sonunda açık iş sayısı (WIP) ve ortalama akış süresi. Kayan ufukta makespan tanımsız olduğu için kullanılmaz.
- Toplam hazırlık süresi ve makine kullanım oranı. Kullanım hazırlık hariç (`utilization`) ve hazırlık dahil (`utilization + setup_time_total / (m × 4800)`) olarak iki biçimde raporlanır; ikisi de P2'deki dışsal yük tanımının yerine geçmez.
- Acil siparişlerin zamanında teslim oranı (alt grup).
- Plan oynaklığı: ardışık iki planda makinesi ya da sırası değişen başlamamış iş payı.
- Çözüm süresi; CP-SAT durum dağılımı (`OPTIMAL`, `FEASIBLE`, sıcak plan geri dönüşü `WARM_START_PLAN` ve nedeni); `warm_start.status` dağılımı; çözüm başına açık iş sayısı ve tepe bellek.
- Hücre başına ve yük × sıkılık ayrımlı birincil ölçüt.
- **Açık işin haftalık eğilimi (P15, §3.5):** her geçmiş × kol için sayılan haftalarda dönem sonu açık iş sayısının (`wip_end`) en küçük kareler eğimi; hücre × kol başına geçmişler üzerinden ortalama ve %95 küme bootstrap aralığı. **(0,90, gevşek) hücresi doygunluğa yakın bölgedir:** bu hücrede açık iş sayılan haftalar boyunca artabilir ve eğilim bu bölgeyi betimlemek için raporlanır. Hücrenin birincil ölçüt sonucu bu eğilimle birlikte okunur; eğilim hiçbir iddiayı desteklemez.

### 5.5 #361 ve #372 için girdi

Koşudan sonra, ölçülen çözüm süresi dağılımı ve yeniden planlama sıklığı (P13) #361 (K1 yük hedefi) ve #372 (K4 kullanıcı davranış modeli) için **gerekçeli varsayım** olarak yorumla aktarılır. Bu değerler `ASSUMPTION` olan P13'e dayanır ve kullanıcı davranışının ölçümü değildir.

## 6. Durdurma, dışlama ve sapma kuralları

- **Sabit örneklem:** 48 geçmişin tamamı bir kez koşar. Ara analiz yoktur. Sonuç görülerek geçmiş eklenmez ya da çıkarılmaz.
- **Kesinti:** koşucu aynı çıktı dosyasından devam eder ve tamamlanmış geçmiş × kol koşularını yeniden koşmaz. Her devam sapma kaydına yazılır.
- **QIT çözüm başarısızlığı** (istisna, bellek, çökme, doğrulama hatası, alt süreç süre aşımı): o yeniden planlamada QIT kolu **EDD vekilinin planını** uygular ve olay `QIT_SOLVE_FAILURE` olarak kaydedilir. Bu kural QIT'in aleyhinedir. CP-SAT'ın kendi sıcak plan geri dönüşü (`WARM_START_PLAN`) başarısızlık sayılmaz, çünkü üretim davranışıdır; sayısı raporlanır. `QIT_SOLVE_FAILURE` payı QIT çözümlerinin %1'ini aşarsa C1, C2 ve C3 `INCONCLUSIVE` olur.
- **Vekil başarısızlığı** (`DISPATCHING_NO_SCHEDULE`, doğrulama hatası): beklenmez. Olursa o geçmiş ilgili karşılaştırmalardan dışlanır ve listelenir. Birden çok geçmiş dışlanırsa (%2,5'i aşarsa) o karşılaştırma `INCONCLUSIVE` olur.
- **QIT geçmişinin düşmesi** (geçmiş × kol alt sürecinin süre aşımı ya da çökmesi, simülasyonun bağımsız denetim hatası): beklenmez. Olursa o geçmiş üç karşılaştırmanın hepsinden dışlanır ve listelenir. Düşen QIT geçmişi sayısı 48'in %2,5'ini aşarsa (birden çoksa) C1, C2 ve C3 `INCONCLUSIVE` olur. (Kural mühürden önce, PR #509 incelemesinde eklendi.)
- **%2,5 eşiği 48 geçmişte (K3 (c1)):** 1/48 = %2,08 eşiğin içinde, 2/48 = %4,17 eşiğin dışındadır. Bu yüzden vekil ve QIT geçmişi kurallarındaki %2,5 eşiği 48 geçmişte de "iki ya da daha fazla geçmiş düşerse" anlamına gelir; 40 geçmişteki anlamı değişmedi.
- **Ön koşul başarısızlığı:** koşucunun başlangıç denetimi geçmezse koşu başlamaz. Bu bir sapma değil, koşunun yapılmamasıdır.
- **Sessizce düşen koşu yoktur:** rapor 48 × 4 = 192 geçmiş × kol koşusunun ve bütün yeniden planlama çağrılarının durumunu sayar.
- **Sapma kaydı:** mühürden sonraki her değişiklik, devam ya da dışlama sonuç raporunun sapma kaydına tarih, neden ve etkiyle yazılır. Mühürden sonra ölçüt, aile, düzeltme yöntemi ya da tohum değişmez. Değişmesi gerekirse yeni bir ön kayıt açılır.

## 7. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Kalibrasyon ve değerlendirme arasında tohum paylaşımı | Temiz (tasarım): kalibrasyon `5001..5012`, değerlendirme `5101..5148`; değerlendirme mühürden önce üretilmez. Uygulamada koşucunun başlangıç denetimi ve testleri bunu sağlar. Kalibrasyonda yalnız `5001..5012` kullanıldı; değerlendirme tohumlarıyla akış üretilmedi (§3.5). |
| Önceki çalışmalarla tohum çakışması | Temiz (tasarım): yasak küme §3.4. `origin/main`'deki protokoller bu belgenin taslağı yazılırken tarandı: 1–90, 101–106, 9001–9003, 9101–9103 kullanılmış. |
| Doğru yanıtın yönteme ulaşması | Temiz (tasarım): kollar gelecekteki gelişleri ve arızaları görmez. Onarım bitişinin bilinmesi (P12) bütün kollara aynıdır. |
| Değerlendirme kümesinde ayarlanan eşik ya da parametre | Temiz (tasarım): P2, `c` ve P15 yalnız kalibrasyonda, MDE yalnız kalibrasyonda; süre, aile, eşik ve analiz bu belgede sabit. |
| Kollar arasında donanım ya da yük farkı | Kısmen: kollar ayrı alt süreçlerde art arda koşar; makine yükü değişebilir. Yük her çözüm için kaydedilir; etkisi `UNKNOWN`. Kural vekilleri süreye duyarsız olduğundan etki yalnız QIT kolunu etkiler. |
| Başarısız koşuların sessizce düşmesi | Temiz (tasarım): §6. |
| Sonuçtan sonra ölçüt ya da düzeltme değişikliği | Temiz (tasarım): §5 mühürle donar. |
| Üretecin bir kolu kayırması | `UNKNOWN`: teslim tarihi iş içeriğiyle orantılı (P7) olduğu için EDD ve SPT sıraları birbirine yaklaşır; bu SPT'yi kayırabilir. Acil siparişler EDD'yi kayırabilir. Hücre ayrımlı ikincil ölçüt bunu betimler. |
| Kapalı döngüde birikimli ayrışma | Var ve ölçülmek istenen etkidir: bir kolun kötü planı sonraki dönemlerde daha çok devreden iş bırakır. Geçmiş düzeyinde kümeleme bu bağımlılığı aralığa taşır. |
| Yöntemin sonuç görülerek seçilmesi | Temiz: QIT kolu `main`'deki varsayılan sıcak başlangıçlı çözücüdür; SP için yöntem ayarı yapılmaz. Sınanan çözücü kodu koşu boyunca değişmez (SHA-256 manifestte). |
| Sentetik parametrelerin gerçek bir şirketi temsil etmesi | Var ve giderilemez: §2 iddia tavanı ve §3.3 `ASSUMPTION` işaretleri. |

## 8. Yürütme planı, kaynak bütçesi ve ön koşullar

### 8.1 Kaynak bütçesi

- Yerel koşu, sunucu yok (kiralık sunucu bütçe nedeniyle ertelendi). `RLIMIT_AS` 512 MiB, `num_workers = 1` (K2 (a)).
- Geçmiş başına yaklaşık 10 hafta × (10 vardiya başı + yaklaşık 4 arıza) = yaklaşık 140 yeniden planlama.
- QIT kolu en çok 140 × 10 s ≈ 23 dakika/geçmiş. 40 geçmiş için en çok yaklaşık **16 saat**; aynı en kötü durum hesabıyla 48 geçmiş için en çok yaklaşık 18,4 saat. Kanıtlanmış en iyi çözümler erken biter. Vekil kollar saniyeler sürer. **Kalibrasyonda ölçülen:** 12 geçmişin QIT kolu toplam 753 s sürdü (geçmiş başına ortalama yaklaşık 63 s); çözümlerin ortancası 0,08 s, 95. yüzdeliği 1,07 s idi. Çözüm başına açık iş ortancası 6, en çok 32 oldu. **Ölçülen hızla 48 geçmiş (K3 (c1)) yaklaşık 50 dakika sürer** (753 s / 12 × 48 ≈ 3012 s; vekil kollar dahil). Bu tahmin süre sınırı değildir: ρ = 0,90 geçmişleri daha yavaştır ve makine yüküyle değişir. En kötü durum sınırı yukarıdaki gibi kalır.
- Çözüm başına açık iş sayısı `ρ = 0,90` hücresinde yaklaşık 40–80 beklenmişti. Kalibrasyonda ölçülen: bütün QIT çözümlerinde ortanca 6, en çok 32 (§3.5). Takvimli ve hazırlık süreli model 512 MiB ve 1 iş parçacığıyla bu boyutta ölçülmedi. Kalibrasyon tepe belleği ve sıcak plan geri dönüş payını ölçer. Geri dönüş payı kalibrasyonda %20'yi aşarsa bu, mühürden önce koordinatöre ve sahibe bildirilir; K1, K2 ya da P3 yeniden değerlendirilir. **Kalibrasyonda:** tepe bellek en çok 69,7 MiB, geri dönüş payı %0 (§3.5); K1, K2 ve P3 yeniden açılmadı.

### 8.2 Sıra

1. Protokol taslağı commit'lenir ve taslak PR olarak sunulur. **Yapıldı (PR #508).**
2. §0 kararları (K0–K6) sahip tarafından verilir ve bu belgeye işlenir. **Yapıldı (2026-12-17, PR #508; K3 (c1) PR #510).**
3. Üreteç, simülatör, koşucu ve analiz ayrı bir PR'da birim testleriyle yazılır (§9 arayüz taslağı). R1–R4 ve #460 koşucuları değişmez. **Yapıldı (PR #509).**
4. Kalibrasyon (`5001..5012`): P2, P15, MDE, tepe bellek ve geri dönüş payı ölçülür. §3.4 bant denetimi uygulanır ve gerekirse hücre başına `c` ayarlanır. Hepsi kalibrasyon kararı olarak bu belgeye işlenir. Kalibrasyon sonuçları H1 ve H2 için kullanılmaz. **Yapıldı (2026-12-17, PR #510), §3.5.**
5. **Mühür:** belge son haliyle `main`'e girer. Sınanan commit SHA'sı ve çözücü dosyalarının SHA-256 değerleri yazılır. Bundan sonra §1–§7 değişmez. **Yapıldı (2026-12-17): mühür kaydı belge başında; mühür PR'ı merge edildiğinde yürürlüğe girer.**
6. K7: çalıştırma için ayrı ve açık onay.
7. Sayılan koşu (`5101..5148`), `flock` altında, arka planda. Ham çıktı `reports/507_synthetic_pilot/` altına yazılır. **Koşu boyunca makinede başka benchmark ya da ağır hesap işi çalışmaz.** `flock` yalnız QIT koşularını sıraya koyar; başka işleri engellemez. Koşu başında ve boyunca yük ortalaması kaydedilir (§7).
8. Sonuç ve iddia denetimi raporu: `docs/reports/507_REALISTIC_SYNTHETIC_PILOT_RESULT.md`. Her ön kayıtlı ölçüt, bütün koşuların sayımı, sapma kaydı, ham dosyaların SHA-256 değerleri ve iddia denetimi yazılır. Hükmün yönü ne olursa olsun yazılır.
9. Ölçüm hattının pilot verisine yeniden kullanılabilir parçaları (§9.3) #380'e, §5.5 girdileri #361 ve #372'ye yorumla bağlanır.

## 9. Arayüz (PR #509 ile uygulandı)

Bu bölüm 3. adımdaki kod PR'ıyla (#507, dal `feat/507-synthetic-pilot-generator-runner`) uygulamaya göre güncellendi. Taslaktan sapmalar ve taslağın bıraktığı boşlukların nasıl doldurulduğu §9.4'tedir. §1–§8'de yalnız §6'ya, koordinatörün PR #509 incelemesindeki isteğiyle düşen QIT geçmişi kuralı eklendi.

### 9.1 Modüller

| Dosya | Sorumluluk |
|---|---|
| `scripts/gen_507_synthetic_pilot.py` | `generate_history(cell, seed, *, periods=10, rate=None) -> ExogenousStream`: iş gelişleri (geliş, aile, işlem süreleri, uygunluk, teslim, acil bayrağı), arıza olayları (makine, başlangıç, onarım süresi), aile geçiş matrisi. Saf ve deterministik; çözücü çağırmaz. Yasak tohumları reddeder (`ForbiddenSeedError`). Ayrıca `cell_for_seed`, `stream_sha256`, tohum kümeleri ve KALİBRE değerleri (`ALLOWANCE`, `LAMBDA_MULTIPLIER`). |
| `scripts/sim_507_rolling_horizon.py` | `simulate(stream, policy, *, periods=10, warmup=2, arm, fallback=None) -> HistoryRecord`: olay güdümlü simülatör. Yeniden planlama anlarında `build_problem(stream, pool, t0, block_end, last_family) -> dict` ile QIT girdi sözlüğünü kurar, `policy(problem) -> (candidate, info)` çağırır, planı `validate_scheduling_candidate` ile doğrular ve uygular. Başarısız plan `fallback` verilmişse (QIT kolunda EDD) onunla değiştirilir, verilmemişse `ArmFailure`. Sonda `audit_realized` gerçekleşen çizelgeyi çözücünün doğrulayıcısını kullanmadan denetler; `period_metrics` dönem kayıtlarını üretir. Kollar: `edd_policy`, `spt_policy`, `best_rule_policy`, `make_qit_policy`. |
| `scripts/run_507_synthetic_pilot.py` | Geçmiş × kol başına alt süreç (`RLIMIT_AS` 512 MiB); QIT kolunda her CP-SAT çözümü ayrıca çatallanmış bir alt süreçte (`run_in_fork`, aynı bellek tavanı, `num_workers = 1`, 10 s duvar saati, 50 s ek süre). Tezgâh kilidi, JSONL çıktı, devam, manifest (commit, kirli ağaç bayrağı, çözücü ve SP dosyalarının SHA-256'sı, protokolün SHA-256'sı, sürümler), başlangıç denetimi (`start_check`). |
| `scripts/analyze_507_synthetic_pilot.py` | §5 analizi: küme bootstrap (`cluster_bootstrap`), bootstrap p değeri, Holm, Bonferroni aralıkları, §6 `INCONCLUSIVE` kuralları, §5.3 hüküm tablosu, ikincil ölçütler, `mde` (§3.1), `analysis.json` ve `analysis.md`. |
| `tests/test_507_synthetic_pilot.py` | Üreteç tekrar üretilebilirliği, tohum yasakları, simülatör değişmezleri (çakışma yok, arızada işlem yok, kesinti-devam), dönem kesme ve ölçüt, analiz fonksiyonlarının küçük elle hesaplanmış örneklerde doğruluğu. |

### 9.2 Kayıt şeması (JSONL, satır başına bir sayılan dönem × kol)

`periods.jsonl`: `history_id`, `cell` (`rho`, `tightness`, `c`), `seed`, `arm`, `period_index` (mutlak hafta numarası, sayılan dönemlerde 2..9), `due_in_period`, `on_time`, `on_time_rate`, `total_tardiness`, `max_tardiness`, `censored_tardy`, `wip_end`, `mean_flow_time`, `setup_time_total`, `utilization`, `rush_due`, `rush_on_time`, `replans`, `qit_solve_failures`, `warm_start_plan_fallbacks`, `plan_nervousness`, `run_uid`.

`replans.jsonl` (satır başına bir yeniden planlama çağrısı): `history_id`, `arm`, `t0`, `trigger` (`SHIFT` / `BREAKDOWN`), `open_jobs`, `status` (`OK` / `QIT_SOLVE_FAILURE` / `EMPTY`), `failure`, `fallback`, `solution_source`, `solver_status`, `warm_start_status`, `warm_start_fallback_reason`, `rule`, `solve_seconds`, `peak_rss_mib`, `load_avg`, `frozen_jobs`, `plan_changed`, `plan_compared`, `run_uid`.

`runs.jsonl` (satır başına bitmiş bir geçmiş × kol): `history_id`, `seed`, `arm`, `run_uid`, `status` (`OK`, `ARM_FAILURE`, `CHILD_TIMEOUT`, `CHILD_EXIT_<kod>`), sayaçlar, `stream_sha256`, süre, başlangıçtaki yük ortalaması. `manifest.jsonl`: çağrı başına bir satır.

### 9.3 #380 pilot verisine yeniden kullanılabilir parçalar

- **Veri şeması:** iş tablosu (iş kimliği, sipariş/geliş tarihi, serbest bırakma, teslim tarihi, aile, uygun makineler, makine başına işlem süresi, fiili bitiş) ve makine olay tablosu (arıza, bakım, başlangıç, bitiş). Pilot verisi bu iki tabloya eşlenirse `build_problem` ve dönem kesme değişmeden çalışır.
- **Dönem kesme ve birincil ölçüt:** §5.1 tanımı, fiili planın gerçekleşen bitiş zamanlarına da uygulanır.
- **Analiz ve rapor:** küme bootstrap, Holm ve rapor tabloları. Pilot verisinde bağımsız birim, protokolde ayrıca tanımlanmalıdır.
- Simülatör ve sentetik üreteç pilot ölçümüne **girmez**: #380 geriye dönük bir karşılaştırmadır.

### 9.4 Uygulama notları ve taslaktan sapmalar (kod PR'ı)

Bu maddeler taslağın açık bıraktığı uygulama ayrıntılarını sabitler. Hiçbiri §1–§8'deki bir kararı değiştirmez; §4'e dokunan tek nokta (madde 9) PR'da koordinatöre açık soru olarak yazıldı.

1. **Tohum özeti biçimi:** `ρ` özete iki ondalıkla yazılır: `qit-507-sp-v1|rho=0.80|tightness=loose|seed=5001`.
2. **Tohum → hücre eşlemesi:** hücre sırası `(0,80, gevşek)`, `(0,80, sıkı)`, `(0,90, gevşek)`, `(0,90, sıkı)`. Kalibrasyon tohumları üçerli bloklarla (`5001..5003` ilk hücre), değerlendirme tohumları on ikişerli bloklarla dağıtılır (K3 (c1)): `5101..5112` (0,80, gevşek), `5113..5124` (0,80, sıkı), `5125..5136` (0,90, gevşek), `5137..5148` (0,90, sıkı). Duman tohumları sırayla dağıtılır.
3. **Çekiliş sırası:** ana `random.Random` önce makine hız çarpanlarını, sonra aile hazırlık matrisini çeker; ardından gelişler ve arızalar için iki alt tohum üretir. Böylece P2 (`λ`) ayarı arızaları, P7 (`c`) ayarı yalnız acil olmayan işlerin teslim tarihlerini değiştirir.
4. **Geliş hızı (P2):** başlangıç `λ = ρ × 4 × A / 330`; `A = 4800 / (4800 + 120)` nominal kullanılabilirlik, 330 dakika `E[p̄]` nominal değeri (`55 × 6`). Kalibrasyon hücre başına bir `λ` çarpanını (`LAMBDA_MULTIPLIER`, başlangıç 1,0) ayarlar.
5. **Arızalar (P9, P10):** bir makinenin sonraki arızası önceki onarımın bitişinden sonra üstel süreyle başlar; arıza ve onarım örtüşmez. Yuvarlanmış aralık en az 1 dakikadır (`başlangıç = önceki_bitiş + max(1, round(üstel))`), yani bir arıza önceki onarımın bittiği dakikada başlamaz. Bu kural PR #509 incelemesinde (N1) eklendi; sürüm adı `qit-507-sp-v1` kaldı, çünkü o sürümle hiçbir sayılan ya da kalibrasyon akışı üretilmemişti. Gerekçe: aynı dakikadaki ikinci arıza, kesintiden dönen işi tam devam anında keserdi; simülatör bu durumu artık açıkça reddeder (`AuditError`). Onarım süresi 960 dakikaya kesilir, sonra yuvarlanır (en az 1).
6. **Yeniden planlama anları (P13):** vardiya başları (`0, 480, …`) ve arıza başlangıçları. Bir arıza vardiya başına denk gelirse tek yeniden planlama yapılır ve `trigger = BREAKDOWN` yazılır. Açık iş yoksa çözücü çağrılmaz, satır `EMPTY` olarak yazılır ve yeniden planlama sayısına girmez.
7. **Dondurma (P14):** dondurma işlem başlangıcına göre yapılır; yarım kalan hazırlık yok sayılır ve bütün kollara aynı kural uygulanır. İşlem başlangıcı bir sonraki yeniden planlama anından önce olan iş dondurulur. Hazırlığı başlamış ama işlemi başlamamış iş dondurulmaz; o hazırlık gerçekleşen çizelgeye yazılmaz ve iş yeniden planlanır.
8. **Hazırlık:** gerçekleşen hazırlık süresi plandan okunmaz, akıştan hesaplanır: makinenin son dondurulan işinin ailesinden yeni işin ailesine `s(f, g)`; makinenin ilk işi için 0 (boş atölye, P15). Plan doğrulayıcısı aynı boşluğu zaten denetler.
9. **Gecikmiş işlerin teslim tarihi (§4 "Model girdisi"):** `t0`'a kaydırılınca negatif olan teslim tarihi 0'a kırpılır, çünkü takvimli model negatif zaman kabul etmez (`_safe_time`). İşin tamamlanma zamanı en az 1 olduğu için iş her planda gecikmiş kalır; geciken iş sayısı değişmez, toplam gecikmesi her planda aynı sabit kadar azalır. Sözlük sırası (önce geciken iş sayısı, sonra toplam gecikme) bu yüzden planları aynı sıraya koyar. §4 "Model girdisi" bu kırpmayı anlatır; dönem ölçütleri kırpılmamış gerçek teslim tarihleriyle hesaplanır.
10. **Makine durumu girdisi:** devam eden işin kalanı ile bilinen onarım, makinenin takviminde tek bir `maintenance` aralığı `[0, blok_sonu − t0)` olarak verilir. Makinenin son ailesi, makineye bağlı `initial_setup_times` satırı (`{makine: {aile: s(son, aile)}}`) olarak verilir; ailesi olmayan makine için satır yazılmaz (0). `horizon`, bütün açık işler en uzun süre ve en uzun hazırlıkla arka arkaya dizilse bile sığacak kadar büyük seçilir.
11. **Dönem ölçütleri:** zamanında teslim `C ≤ d`; ufukta bitmemiş iş gecikmiştir. Toplam ve en büyük gecikme ufukta sansürlenir (bitmemiş iş için `ufuk − d`), sansürlenen iş sayısı `censored_tardy` alanındadır. `utilization` yalnız işlem dakikalarıdır (hazırlık hariç), `m × 4800`'e bölünür. `wip_end`, dönem sonuna kadar gelmiş ve bitmemiş iş sayısıdır. `mean_flow_time`, dönemde biten işlerin `C − geliş` ortalamasıdır. `setup_time_total`, hazırlık başlangıcına göre döneme atanır.
12. **Plan oynaklığı:** iki ardışık planda da bulunan ve ikinci anda hâlâ açık olan işlerden, makinesi ya da o ortak işler arasındaki makine içi sırası değişenlerin payı; dönemdeki yeniden planlamalar üzerinden toplanır.
13. **BEST_RULE:** iki kural planı doğrulayıcıyla puanlanır; geciken iş sayısı, sonra toplam gecikme, sonra EDD.
14. **QIT çözüm başarısızlığı (§6):** istisna, bellek hatası, alt süreç çökmesi, 60 s alt süreç süre aşımı ya da doğrulama hatası `QIT_SOLVE_FAILURE` olur ve o yeniden planlamada EDD planı uygulanır. Geçmiş × kol alt sürecinin süre sınırı 4 saattir; aşılırsa koşu `CHILD_TIMEOUT` olarak kaydedilir.
15. **Devam (§6):** yalnız `runs.jsonl`'daki `OK` koşuların `run_uid`'ine sahip dönem ve yeniden planlama satırları analize girer. Yarıda kesilen koşu devamda yeniden koşulur; kayda geçmiş her koşu, başarısız olsa da, yeniden koşulmaz. Devam, manifestte `resumed: true` olarak görünür ve sonuç raporunun sapma kaydına yazılır.
16. **Başlangıç denetimi (§3.4, §8.2):** yasak tohumlar ve kümesi dışındaki tohumlar reddedilir. Değerlendirme tohumları (`5101..5148`) yalnız şu üç koşul birlikte sağlanırsa kabul edilir: protokolün `Durum` satırında `SEALED` geçer ve `NOT_SEALED` geçmez, `qit_solver/scheduling.py` ve `qit_solver/dispatching.py` dosyalarının güncel SHA-256 değerleri protokolde yazılıdır, çalışma ağacı temizdir; ayrıca `--k7-approval` ile sahibin K7 onayının bağlantısı `https://github.com/itopall/QIT/(issues|pull)/<n>#issuecomment-<id>` biçiminde verilir (biçim denetimi mühür PR'ının incelemesinde eklendi). Kalibrasyon ve değerlendirme koşularında kollar, tohumlar, süre sınırı ve dönem sayısı komut satırından değiştirilemez.
17. **Tezgâh kilidi:** koşucu `/home/vest/.cache/qit-bench.lock` kilidini kendisi bloklamadan alır ya da `/usr/bin/flock` ile o kilit altında başlatıldığını üst sürecinden tanır; kilit başkasındaysa başlamaz.
18. **Analiz:** her karşılaştırmanın bootstrap dağılımı aynı tohumla (`507`) ayrı çekilir. C1 ya da C2 `INCONCLUSIVE` ise H1 de `INCONCLUSIVE` yazılır. Düşen QIT geçmişleri (`runs.jsonl`'da QIT kolu `OK` olmayan geçmişler) §6'daki eşikle sayılır ve listelenir (`failed_qit_histories`). Holm ile reddedilen ve farkı negatif olan karşılaştırma `QIT_LOWER` olarak ayrı bulgu yazılır.
19. **Hazırlık dahil kullanım (P2, §5.4):** `utilization_incl_setup = utilization + setup_time_total / (m × 4800)`, dönem kaydından hesaplanan ikincil ölçüttür. Kalibrasyon PR'ında eklendi; dönem kaydı ve simülatör değişmedi.
20. **Açık iş eğilimi (P15, §5.4):** `wip_slope` geçmiş × kol başına `wip_end`'in sayılan haftalara göre en küçük kareler eğimini, `wip_trend` hücre × kol başına ortalamayı ve %95 küme bootstrap aralığını (tohum `507`) verir; çıktı `secondary.wip_trend` alanındadır. Kalibrasyon PR'ında koordinatör isteğiyle eklendi.
21. **Geçmiş sayısı (K3 (c1)):** `EVALUATION_SEEDS = 5101..5148`, hücre başına 12 (`EVALUATION_PER_CELL`); `PLANNED_HISTORIES = 48`. §6 eşikleri 48'e göre hesaplanır.

## 10. Açık sorular ve kararlar

Bütün sorular 2026-12-17'de karara bağlandı. Kaynak: PR #508 yorumu 7798680039 (sahip onayı).

1. **Ad (K0):** Karar verildi: **SP**, dosya öneki `507_`.
2. **Bellek ve iş parçacığı (K2):** Karar verildi: `RLIMIT_AS` 512 MiB, `num_workers = 1`. Sonuç üretim varsayılanı olan 1 GiB / 2 iş parçacığı ayarı için söylenemez (§2).
3. **BEST_RULE kolu (K4):** Karar verildi: dört kol; doğrulayıcı aile 3 karşılaştırmadır (§5.2).
4. **Senaryo ızgarası ve `m = 4` (K3, P3):** Karar verildi: 4 hücre, `m = 4`. Kalibrasyonda MDE 5 puanı aştığı için sahip K3 (c1)'i seçti: 48 geçmiş, 384 sayılan dönem ([PR #510 yorumu 7801184347](https://github.com/itopall/QIT/pull/510#issuecomment-7801184347)).
5. **Kaynak taraması (K6):** Karar verildi: (a). Sonuç §3.3'tedir.
6. **Takvimli model zorunluluğu:** Ayrı bir sahip kararı gerektirmez; tasarım korunur. §8.1'deki kural geçerlidir: kalibrasyonda sıcak plan geri dönüş payı %20'yi aşarsa mühürden önce koordinatöre ve sahibe bildirilir ve K1, K2 ya da P3 yeniden değerlendirilir. Kalibrasyonda pay %0 çıktı (§3.5); kural tetiklenmedi.
7. **CP-SAT deterministik süre sınırı (K1):** Karar verildi: deterministik süre sınırına geçilmez, çözücü kodu değişmez. Süre sınırı 10 s, duvar saatidir. Bit düzeyinde tekrar üretilebilirlik iddia edilmez (§2).
