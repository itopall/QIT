# #460 — Rota + Hazırlık Hücrelerinde CP-SAT Araması: Ön Kayıt

- **Issue:** #460 (n=100, hazırlık süreli, iki operasyonlu rotalarda 1 GiB tavanla arama koşmuyor). Kaynak koşu: #430 R4 (ön kayıt PR #457, sonuç PR #458). İlgili kod: PR #463 (tek iş parçacıklı ikinci kapı), PR #472 (model küçültme), PR #477 (#475, çok iş parçacıklı kapı). İlgili: #380 (iş değeri ölçümü). Bu çalışma #380'in **gerçek veri protokolü değildir**.
- **Tarih:** 2026-12-15
- **Durum:** `PREREGISTERED / OWNER_APPROVED`. Koordinatör 2. turda `ACCEPT` verdi. Proje sahibi §0'daki K1–K5'i 15 Aralık 2026'da onayladı; K4'te seçenek A seçildi ([onay yorumu](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081)). K6 (çalıştırma) ayrı onay ister ve **bekliyor**. Merge de ayrı onaya bağlıdır. **Koşu yapılmadı.** Bu belge, koşucu, analiz ve testler taslak PR'dadır.
- **Mühür:** iki katmanlıdır (§10).
  - PR içinde: [`460_ROUTE_SETUP_SEARCH_SEAL.json`](460_ROUTE_SETUP_SEARCH_SEAL.json). Bu belgenin, koşucunun, analizin, üreteçlerin ve içe aktarılan #380 yardımcılarının SHA-256 değerlerini, sınanan çözücü commit'ini ve 160 değerlendirme örneğinin SHA-256 değerlerini tutar.
  - Asıl mühür: bu PR'ın `main`'e merge commit'idir (P6/S5 #335 ve R4 ile aynı kural). Merge'den sonra §0–§9'da hiçbir alan değişmez. Mühür SHA'sı sonuç raporuna yazılır.
- **Sınanacak çözücü:** `origin/main` `4d060e5da57ec687df8799a79118248385d6e24e` (PR #478 merge'ü). #463, #472 ve #477 bu commit'te birleşiktir. Koşulan `qit_solver/` dizini bu commit'tekiyle bayt bayt aynı olmalıdır (§8). Dosya SHA-256'ları mühür dosyasındadır.
- **Yürütücü:** Claude (yürütücü oturum). İnceleme koordinatör oturumunda; onay ve merge proje sahibindedir.

---

## 0. Proje sahibinin kararı gereken noktalar

K1–K5 önerildiği gibi onaylandı; K4'te seçenek A seçildi. Kararlar mühürden sonra değiştirilemez.

| # | Karar | Öneri | Durum |
|---|---|---|---|
| K1 | Soru ve birincil ölçüt | H1: arama girişi payı (`solution_source == "CP_SAT_SEARCH"`). H2: zamanında teslim oranında iki kuralın iyisine göre fark (`min_tardy_jobs` ile tutarlı; #380 R1–R3 ölçütü). | sahip onayladı (15 Ara 2026, [yorum](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081)) |
| K2 | Örnek kümesi | R4'ün geri dönüş hücreleri (n=100, hazırlık, rota=2, m ∈ {3, 6}, takvim yok/var); **tohum `k = 51..90`**, hücre başına 40, toplam 160 örnek | sahip onayladı (15 Ara 2026, [yorum](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081)) |
| K3 | Kaynak ve süre | CP-SAT **30 s** (üretim varsayılanı `DEFAULT_CP_SAT_TIME_LIMIT`), **2 iş parçacığı istenir** (R4 ile aynı açık `num_workers`; kapı 1'e indirebilir ve kaydeder), `RLIMIT_AS` **1 GiB**, CP-SAT tohumu varsayılan `20261015` | sahip onayladı (15 Ara 2026, [yorum](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081)) |
| K4 | Eşikler | **Seçenek A.** H1: Clopper–Pearson alt sınırı ≥ 0,80 (80 örnekte en az 73; B, C ve güç tablosu §5.2'de, gerekçe §1'de). H2: bootstrap alt sınırı > 0. Büyüklük etiketi 5 yüzde puanı. | sahip onayladı (15 Ara 2026, [yorum](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081)); seçenek A |
| K5 | Çoklu karşılaştırma | 4 hipotezlik aile (H1 ve H2, her biri m=3 ve m=6), **Bonferroni** α = 0,05 / 4 | sahip onayladı (15 Ara 2026, [yorum](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081)) |
| K6 | Çalıştırma | Ayrı ve açık onay (§8) | **bekliyor** |

**K3 için değerlendirilen seçenek:** R4'ün 10 s ayarı. Teşhiste (tohum 41–50) 10 s'nin büyük kısmı presolve'a gitti; takvimli m=6'da arama hiç başlamadı (`460_MODEL_SIZE_LIMIT_DIAGNOSIS.md` §3.2, §4). 10 s ile H1 soruyu değil süre sınırını ölçerdi. Üretim varsayılanı 30 s'dir, kapı kalibrasyonu da 30 s ile yapıldı. Bu yüzden 30 s önerilir. Sonuç R4 koşusuyla süre bakımından eşleşmez (§2).

## 1. İddialar

**Arka plan.** R4'te bu dört hücrenin 40 örneğinin hepsinde CP-SAT araması koşmadı. Boyut koruması `MODEL_SIZE_LIMIT` ile EDD/SPT planını döndürdü (PR #458). Ardından üç değişiklik birleşti:
- #463: rota + hazırlık modelleri için S tabanlı, tek iş parçacıklı ikinci kapı ve ölçülen bölge sınırı.
- #472: model küçültme ve m=6 bölgesi.
- #477: çok iş parçacıklı kapı.

Bu değişikliklerin ölçümleri yalnız ayar tohumları 41–50'de yapıldı ve iyileşme iddiası kurmadı. Bu ön kayıt, ilk kez görülmemiş örneklerde iki soruyu sınar.

**H1 (doğrulayıcı; arama girişi).** §3'teki m ∈ {3, 6} katmanlarının her birinde, 30 s, 2 iş parçacığı isteği ve 1 GiB tavanla koşan sıcak başlangıçlı `solve_scheduling_cp_sat(objective="min_tardy_jobs")` örneklerin büyük çoğunluğunda kendi aramasının çözümünü döndürür.
- Olay: CP-SAT kolu `VALID` bir çizelge döndürür ve `solution_source == "CP_SAT_SEARCH"` olur.
- Geri dönüş planı (`WARM_START_PLAN`; nedeni ne olursa olsun) ve kol başarısızlığı olay **değildir**.
- Hipotez katman başına iki tanedir: H1₃ (m=3, 80 örnek) ve H1₆ (m=6, 80 örnek).

**"Büyük çoğunluk" neden 0,80 (K4).** Bu gerekçe kullanım sorusundan gelir, ayar sonuçlarından gelmez.
- #460'ın kusuru "bu hücre sınıfında arama koşmuyor" idi. Giderildi diyebilmek için, n=100, rota + hazırlık problemi gönderen bir kullanıcının aramayı bu sınıfın olağan davranışı olarak görebilmesi gerekir.
- Plana dönüş beş örnekte birden seyrekse istisna sayılır, daha sıksa sınıfın olağan davranışıdır. 0,80 bu sınırdır.
- 0,5 yalnız "çoğunluk" cümlesini taşır. İki örnekten biri hâlâ kural planına dönebileceği için "arama koşuyor" cümlesini taşımaz.
- Eşik **Clopper–Pearson alt sınırına** uygulanır. İddia böylece aile hata düzeyinde "gerçek pay en az 0,80" olur. Bu belgedeki öteki kararlar da aralık sınırına dayanır (R3 ile aynı).
- Bunun bedeli güçtür: 80 örnekte X ≥ 73 gerekir ve test fiilen p ≳ 0,90'ı ayırt eder. Gerçek pay 0,80–0,88 arasındaysa H1 büyük olasılıkla `NOT_SUPPORTED` çıkar (güç tablosu §5.2). Bu, tasarımın bilerek kabul ettiği sonuçtur.
- Seçenekler (A: alt sınır ≥ 0,80; B: nokta tahmin ≥ 0,80; C: alt sınır > 0,5) §5.2'dedir. Sahip K4'te seçenek A'yı seçti (15 Aralık 2026). Ayar tohumlarındaki 40/40 sonucu bu belge yazılırken biliniyordu (§7). Gerekçe o sayıya dayanmaz.

**H2 (doğrulayıcı; aramanın kural planına göre etkisi).** Aynı katmanlarda CP-SAT kolunun zamanında teslim oranı, aynı örnekteki EDD ve SPT'nin iyisinden ortalamada yüksektir.
- Hipotez katman başına iki tanedir: H2₃ ve H2₆.
- Fark, aramaya giren ve girmeyen **bütün** örnekler üzerinden alınır (niyet-tedavi). Geri dönüş örneğinde fark 0'dır.

**Çürütme:**
- H1_m: Clopper–Pearson aralığının alt sınırı 0,80'in altındaysa desteklenmez. 80 örnekte bu, 73'ten az arama demektir (§5.2). `NOT_SUPPORTED` sonucunun yorumu, geri dönüş nedenine göre §5.5'te önceden sabittir.
- H2_m: bootstrap aralığının alt sınırı 0'dan büyük değilse desteklenmez.

**İddia tipi:** sentetik örneklerde algoritma ve koruma davranışı. Süre ve bellek ölçümleri bu donanıma bağlıdır ve betimleyicidir.

**Kapanış ilişkisi:** #460'ın kapanış şartı bu ön kayıtlı koşunun yapılmasıdır. Sonuç ne olursa olsun koşu ve sonuç raporu #460'ı kapanmaya **aday** yapar. Kapanış sahip kararıdır.

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler gerçektir (doğrudan Python çağrısı; HTTP yığını yok). |
| Döngü | `open` |
| `sealed` | Bu belge ve mühür dosyası koşudan önce commit'lenir. Mühür merge commit'idir (§10). Mühürden sonra §0–§9 değişmez. |

**İddia tavanı — izin verilen en güçlü cümleler:**

- H1: "R4 üreteciyle üretilen n=100, hazırlık süreli, iki operasyonlu rotalı 80 sentetik örnekte (m = …, açık döngü, ön kayıtlı), 30 s ve 1 GiB tavanla sıcak başlangıçlı CP-SAT `min_tardy_jobs` örneklerin %X'inde kendi aramasının çözümünü döndürdü (%98,75 GA [a, b]). 2 iş parçacığı istendi; kapı Y örnekte 1'e indirdi."
- H2: "Aynı örneklerde CP-SAT, EDD ve SPT'nin iyisine göre zamanında teslim oranını ortalama X yüzde puanı artırdı (%98,75 GA [a, b])." Etiket: alt sınır ≥ 5 puan ise "pratik eşiğin üstünde", değilse "pozitif ama 5 puanlık pratik eşiğin altında".

**İzin verilmeyen cümleler:**

- **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.** Parasal kazanç ya da "bir şirkette zamanında teslimi X puan artırır" iddiası çıkarılamaz.
- **Kuantum iddiası yoktur.** Bu çalışma yalnız klasik CP-SAT ve kural tabanlarını karşılaştırır.
- R4 ile karşılaştırma cümlesi ("R4'e göre X puan") kurulamaz. Örnekler (31–40 ↔ 51–90), süre sınırı (10 s ↔ 30 s) ve çözücü farklıdır. R4'ten yalnız "o koşuda bu hücrelerde arama 0/40 idi" bilgisi aktarılır.
- Geri dönüş örneklerinde (`WARM_START_PLAN`) sonuç EDD/SPT planıdır; bu örnekler için "CP-SAT çözdü" denemez.
- Üretecin ve bu dört hücrenin dışına genelleme yapılamaz: n ≠ 100, m ∉ {3, 6}, makineye bağlı hazırlık, başka uygunluk desenleri, ikiden çok aşamalı rota, 1 GiB'tan farklı tavan, 30 s'den farklı süre. Kapının kabul bölgesi tohum 41–50'den kalibre edildi (`460_M6_MODEL_SHRINK.md` §4); bölge dışı örnekler tasarım gereği plana döner.
- Koşular süre sınırı yüzünden tam tekrarlanamaz: 1 iş parçacığında bile 30 s'de bulunan çözüm makine yüküne bağlıdır. Sayılar bu koşunun gözlemidir.
- Aramaya giren alt kümedeki fark (§5.4) betimleyicidir. Alt küme kapının kararıyla seçilir; bu farktan iddia kurulamaz.

## 3. Örnekler

Örnekleme birimi **örnektir**.

- **Üreteç:** `scripts/gen_430_r4_instances.py`, sürüm `qit-430-r4-v1`. Değiştirilmeden kullanılır. TF 0,4, uygunluk olasılığı 0,8, iki operasyonlu rota, makineden bağımsız aile hazırlığı. Takvimli hücrede makine başına 120 birimde 10 birimlik bakım vardır.
- **Hücreler (4):** n=100, hazırlık var, rota=2, m ∈ {3, 6}, takvim yok/var. Bunlar R4'ün `MODEL_SIZE_LIMIT` ile 40/40 geri döndüğü hücrelerdir.
- **Değerlendirme tohumları:** `k = 51..90`. Hücre başına 40 örnek, **toplam 160 örnek**. Katman başına (m) 80 örnek.
- **Yasak tohumlar:** `k = 1..50`.
  - 1–40: R1–R4 değerlendirme tohumları.
  - 41–50: #460/#463/#472/#475/#477 ayar tohumları. Kapı katsayıları ve bölge sınırları bunlardan kalibre edildi.
  - Koşucu bu tohumları değerlendirme koşusunda reddeder.
- **51–90 bu koşuyla harcanır.** Sonuç ne olursa olsun bu tohumlar kapı katsayılarının ya da bölge sınırlarının yeniden kalibrasyonunda **kullanılmaz**. Bölge genişletmesi ya da yeniden kalibrasyon yeni ayar tohumları ister. Ardından gelen doğrulama da tohumları ≥ 91 olan yeni bir ön kayıt ister.
- **Geliştirme verisi:** yalnız 41–50 (duman koşuları için, `--seeds development`). Sayılmaz.
- **Dondurulmuş örnekler:** 160 örneğin SHA-256 değerleri mühür dosyasındadır. Örnekler yalnız özetlenmek için üretildi; **hiçbiri çözülmedi**, özellikleri (S, değişken sayısı, bölge kararı) incelenmedi. Değerlendirme koşusunda biri farklıysa koşu başlamaz.
- **Örneklem büyüklüğü:** 40 tohum/hücre, süre bütçesiyle (§8) seçildi. Saptanabilir etkiler:
  - H1: 80 örnekte en az 73 arama (alt sınır 0,803). Bu, gerçek pay p ≳ 0,90 için güçlüdür (güç tablosu §5.2).
  - H2: tek işlik iyileşmelerle 80 örnekten ≈5–6'sında iyileşme. %98,75 yüzdelik bootstrap'ta 5/80 sınırdadır: hiç iyileşme içermeyen yeniden örnekleme olasılığı ≈ e⁻⁵ ≈ 0,0067 > 0,00625. Ortalama fark yaklaşık 0,06–0,08 puan olur; bu büyüklükte tek iş = 1 puan.
  - Büyüklük bakımından 5 puanlık pratik eşik için güç hesabı yapılmadı (`UNKNOWN`).

## 4. Kollar ve yürütme

| Kol | Çağrı |
|---|---|
| EDD | `solve_scheduling_edd(p, "min_tardy_jobs")` (operasyon düzeyi) |
| SPT | `solve_scheduling_spt(p, "min_tardy_jobs")` (operasyon düzeyi) |
| CP-SAT sıcak (`CP_SAT`) | `solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 30.0, "num_workers": 2})`; `warm_start` varsayılanı açık |

- **Kol çağrıları:** R4 koşucusunun `run_arm` işlevi değiştirilmeden içe aktarılır (`scripts/run_430_r4_calendar_routes.py`). Bu işlev 2 iş parçacığını kendi sabitinden geçirir; eşitlik testte denetlenir.
- **Eşleşmiş taban:** üç kol aynı örnekte, aynı alt süreçte ve aynı 1 GiB tavan altında koşar. Karşılaştırma örnek başına eşleştirilmiştir.
  - Taban "iki kuralın iyisi"dir. Bu, CP-SAT'ın sıcak başlangıç planı ve geri dönüşte döndürdüğü plandır.
  - Kurallarla süre bütçesi **eşleşmez**: kurallar milisaniyeler, CP-SAT 30 s kullanır.
- **İş parçacığı:** 2 istenir. Kapı (#475/#463) rota + hazırlık modellerinde 1'e indirebilir ve `model_size_check.worker_downgrade` alanına yazar. İndirilen sayı koşunun parçasıdır, sapma değildir.
- **Süreç yalıtımı:** örnek başına tek alt süreç, `RLIMIT_AS` 1 GiB. Kollar EDD, SPT, CP-SAT sırasıyla koşar ve her biri sonucunu hemen yazar.
  - Alt süreç sonunda `VmPeak` ve `VmHWM` (`/proc/self/status`) yazılır.
  - Alt süreç süresi 30 + 90 = 120 s'yi aşarsa süreç durdurulur ve kayda `WORKER_TIMEOUT` yazılır.
- **Sıralama ve kilit:** koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında, sıralı ve arka planda yürür. Örnek sırası sabittir: m, takvim, tohum.
- **Bağımsız doğrulama:** her çizelge `validate_scheduling_candidate` ile doğrulanır. Ölçütler doğrulayıcıdan alınır.
- **Kayıt (CP-SAT):** `solver_status`, `is_optimal`, `warm_start`, `solution_source`, `warm_start_fallback_reason`, `model_size_check` (ilk kapı, `route_setup_multi_worker`, `route_setup_single_worker` ve bölge kararı, `worker_downgrade`), `tie_breaker_status`, süre, RSS. Örnek başına ayrıca 1 dakikalık yük ortalaması tutulur.
- **Değişmeyenler:** `RLIMIT_AS`, `MemoryMax`, `DEC-0035`, güvenlik payı 0,85, kapı katsayıları ve bölge sınırları. Çözücü koduna dokunulmaz.

## 5. Ölçütler

### 5.1 Tanımlar

- Zamanında teslim oranı: `r_i,a = (n_i − geciken_iş_sayısı_i,a) / n_i`, n_i = 100.
- Başarısız ya da geçersiz CP-SAT kolu `r = 0` sayılır ve olay değildir. Örnek dışlanmaz.
- Fark: `d_i = r_i,CP_SAT − max(r_i,EDD, r_i,SPT)`.
- Arama olayı: `E_i = 1` ⇔ CP-SAT kolu `VALID` ve `solution_source == "CP_SAT_SEARCH"`.

### 5.2 Doğrulayıcı aile ve karar kuralları

- **Aile:** {H1₃, H1₆, H2₃, H2₆}. Bonferroni ile aile α = 0,05; her hipotez α = 0,0125, iki yanlı %98,75 aralık. Holm yerine Bonferroni seçildi: kararlar aralık sınırına dayanır ve R3 ile tutarlıdır. Bonferroni daha muhafazakârdır.
- **H1_m:** `X_m = Σ E_i` (katmanda 80 örnek). Kesin (Clopper–Pearson) iki yanlı %98,75 aralık.
  - Alt sınır ≥ 0,80 ise `SUPPORTED`, değilse `NOT_SUPPORTED`.
  - Eşik 80 örnekte X ≥ 73'e karşılık gelir (72/80 → 0,787; 73/80 → 0,803).
  - **K4 için eşik seçenekleri** (gerekçe §1). Sahip seçenek A'yı seçti; analiz A'yı uygular. B ve C yalnız karar kaydı için tabloda kalır.

    | Seçenek | Kural | 80 örnekte geçme | Taşıdığı cümle | Bedel |
    |---|---|---|---|---|
    | **A (seçildi)** | Clopper–Pearson %98,75 alt sınırı ≥ 0,80 | X ≥ 73 | Gerçek pay en az 0,80 (aile hata düzeyinde) | Güç düşük: p 0,80–0,88 arasında büyük olasılıkla `NOT_SUPPORTED` |
    | B | Nokta tahmin ≥ 0,80; aralık yalnız raporlanır | X ≥ 64 | Gözlenen pay en az 0,80 | Hata kontrolü yok; p = 0,80'de geçme olasılığı 0,57 |
    | C | Clopper–Pearson %98,75 alt sınırı > 0,5 | X ≥ 52 | Örneklerin çoğunluğu aramaya giriyor | "Arama koşuyor" cümlesini taşımaz |

  - **Güç** (gerçek pay p iken H1_m'nin geçme olasılığı, 80 örnek, binom):

    | p | 0,70 | 0,75 | 0,80 | 0,85 | 0,88 | 0,90 | 0,92 | 0,95 |
    |---|---|---|---|---|---|---|---|---|
    | A (X ≥ 73) | 0,00 | 0,00 | 0,01 | 0,07 | 0,24 | 0,45 | 0,69 | 0,95 |
    | B (X ≥ 64) | 0,03 | 0,18 | 0,57 | 0,92 | 0,99 | 1,00 | 1,00 | 1,00 |
    | C (X ≥ 52) | 0,86 | 0,98 | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 | 1,00 |
- **H2_m:** katmandaki `d_i` ortalaması.
  - Yöntem: eşleştirilmiş, hücre içinde katmanlı yüzdelik bootstrap; 10 000 yeniden örnekleme; bootstrap tohumu `460`; birim örnektir; iki yanlı %98,75.
  - Alt sınır > 0 ise `SUPPORTED`, değilse `NOT_SUPPORTED`.
  - Büyüklük etiketi §2'deki gibidir.
- **Dışlama:** kural kolu başarısızsa (EDD ya da SPT `OK` ve `VALID` değil) örnek H2'den dışlanır ve listelenir. Dışlanan pay planlanan 160 örnek üzerinden hesaplanır ve eksik kayıtları da içerir. Pay %1'i aşarsa, yani en az 2 örnek dışlanırsa, iki H2 de `INCONCLUSIVE` olur. H1 kurallara bağlı değildir; dışlanmaz.
- **Eksik kayıt:** 160 planlı örnekten kaydı olmayan her örnek listelenir ve sapma kaydına yazılır. Eksik örnek H1'de olay değildir (muhafazakâr) ve H2'den dışlanmış sayılır.
- **Yapısal not:** CP-SAT sıcak başlangıcı iki kuralın iyisinden alır ve geri dönüşte onu döndürür. Bu yüzden başarısızlık olmadıkça `d_i ≥ 0` olur (R4 H1, 480/480). Sonuç olarak H2'nin "alt sınır > 0" ölçütü, iyileşmenin seyrek olmadığını sınar (yaklaşık ≥ 5/80 örnek). Büyüklük ayrıca etiketlenir.

### 5.3 Ön kayıtlı yapısal denetimler (beklenti 0; her durum örnek kimliğiyle listelenir)

- CP-SAT kolu başarısız: çökme, `WORKER_TIMEOUT`, `MEMORY_ERROR` istisnası, geçersiz çizelge.
- Sıcak başlangıç uygulanmadı ya da ipucu eksik (`warm_start.status != "APPLIED"` veya `hinted_variables != model_variables`).
- `d_i < 0`: CP-SAT iki kuralın iyisinden daha çok geciken iş verdi.
- Kaydın `instance_sha256` değeri mühürdeki değerden farklı. Analiz her kaydı mühürle karşılaştırır. Ön kontrol bunu koşu başında yapar; bu denetim, devam eden bir koşuda örnek değişirse farkı gösterir.

### 5.4 Betimleyici (hiçbir iddiayı desteklemez)

Toplam ve hücre başına raporlanır:
- `solution_source` sayımı ve geri dönüş nedenleri: `MODEL_SIZE_LIMIT`, `CP_SAT_NO_SOLUTION_IN_TIME_LIMIT`, `CP_SAT_MEMORY_ERROR`.
- Bölge dışı nedenleri: `outside_calibrated_region` = `MACHINE_COUNT` | `OPERATION_COUNT` | `SHARED_MACHINE_PAIRS` | `VARIABLE_COUNT` | `MACHINE_DEPENDENT_SETUP`.
- `worker_downgrade` sayısı.
- Aramaya giren örneklerde `d` ortalaması (%95 aralık) ve iyileşen örnek sayısı. Seçilmiş alt kümedir; iddia kurmaz.
- CP-SAT'ın EDD'ye ve SPT'ye göre ayrı farkları (%95 aralık).
- `solver_status`, `tie_breaker_status` ve kanıtlanmış optimum sayısı. Ortalama oranlar, ortalama CP-SAT süresi.
- Kapının kullanılan iş parçacığına göre tahmini / ölçülen `VmPeak` oranı (aramaya giren örneklerde en küçük ve ortanca). En yüksek `VmPeak`.
- Örnek başına yük ortalaması (en küçük, ortanca, en büyük).

Analiz: `scripts/analyze_460_route_setup_search.py`.

**Ayar verisinden beklenti (karar kuralı değildir).** Tohum 41–50, n=100, 30 s, koruma açık üretim yolu (`460_M6_MODEL_SHRINK.md` §3.2):
- 40/40 örnek aramaya girdi.
- Kural planından iyi olan örnekler: m=3'te 8/20, m=6'da 0/20.

Bu sayılar, kapı bölgesi aynı tohumlardan kalibre edildiği için iyimserdir:
- **Sıra istatistiği beklentisi.** Bölge sınırları hücre başına 10 ayar tohumunun zarfından kalibre edildi. Bazı sınırlar gözlenen uç değere çok yakındır (#479 koordinatör incelemesi):

  | Hücre | Sınır | Bölge sınırı | Gözlenen uç | Pay |
  |---|---|---|---|---|
  | m=3 takvimli | S üst | 82 100 | 82 028 | 72 |
  | m=3 takvimli | değişken | 67 800 | 67 773 | 27 |
  | m=6 takvimsiz | S alt | 142 000 | 142 034 | 34 |
  | m=6 takvimsiz | değişken | 44 900 | 44 891 | 9 |
  | m=6 takvimli | S üst | 165 700 | 165 614 | 86 |

  Değiştirilebilir (exchangeable) yeni bir örneğin 10 örneğin en uç değerini aşma olasılığı 1/11 ≈ %9'dur. Hücre başına bir ya da iki sıkı sınır olduğundan **hücre başına yaklaşık %9–18 bölge dışı** (geri dönüş) beklenir. Bu, katman payını ≈ 0,82–0,91'e indirir. O aralıkta seçenek A ile H1'in geçme olasılığı yaklaşık 0,02–0,57'dir.
- **64/120 bağlamı.** #472'nin kabul ölçümündeki 64/120 bu hücrelerle çelişmez. Bölge dışı kalan 56 koşunun hepsi n=94/96 hücrelerindedir ve nedenleri `SHARED_MACHINE_PAIRS`'tır. n=100 hücreleri 40/40 kabul edildi. Bu sayı yine de bölge sınırının örnek özelliklerine duyarlı olduğunu gösterir.
- H2₆'nın desteklenmemesi olası bir sonuçtur ve öyle raporlanır.

### 5.5 `NOT_SUPPORTED` sonucunun önceden sabitlenen yorumu

H1_m desteklenmezse, katmandaki aramaya girmeyen örneklerin geri dönüş nedenleri sayılır. Örneklerin yarısından çoğunu oluşturan neden **baskın** sayılır ve yorum ona göre yapılır:

| Baskın neden | Yorum | Yorum olarak kurulamayan cümle | Sonraki adım |
|---|---|---|---|
| `MODEL_SIZE_LIMIT`, `outside_calibrated_region` dolu (`SHARED_MACHINE_PAIRS`, `VARIABLE_COUNT` vb.) | Ayar tohumlarından kalibre edilen bölge yeni örnekleri kapsamıyor. | "CP-SAT bu hücrelerde arayamıyor." | Yeni ayar tohumlarıyla bölge çalışması ve ≥ 91 tohumlu yeni ön kayıt (§3) |
| `MODEL_SIZE_LIMIT`, bölge içinde ama tahmin tavanı aşıyor | Kapı tahmini bu örneklerde 1 GiB'ı aşıyor; arama bellek tavanıyla sınırlı. | "Bölge yetersiz." | Kapı ya da model boyutu çalışması |
| `CP_SAT_NO_SOLUTION_IN_TIME_LIMIT` | Kapı aramayı kabul etti, ama 30 s'de çözüm bulunamadı (presolve ya da arama süresi). | "Bellek kapısı engelliyor." | Süre ve presolve çalışması |
| `CP_SAT_MEMORY_ERROR` geri dönüşü ya da `MEMORY_ERROR` kol başarısızlığı | Kapı, 1 GiB'ı aşan bir tepeyi kabul etti. Bu bir **güvenlik bulgusudur**. | "Arama güvenle koşuyor." | Ayrı hata kaydı (issue); kapı katsayıları yeniden incelenir |
| Baskın neden yok | Nedenler sayılarıyla raporlanır; tek yorum kurulmaz. | Tek nedenli açıklama | Sahip kararı |

Bu yorumlar betimleyicidir ve ek bir hipotez sınamaz. 51–90 tohumları hangi durumda da olsa yeniden kalibrasyonda kullanılmaz (§3).

## 6. Durdurma ve dışlama kuralları

- Sabit örneklem (160). Ara analiz ve erken durma yoktur.
- Kesintide aynı çıktı dosyasından devam edilir; tamamlanan örnekler atlanır. Kesinti sapma kaydına yazılır.
- CP-SAT kolunun her başarısızlığı sayılır: `r = 0`, `E = 0`. Örnek dışlanmaz.
- Kural kolu başarısızlığı beklenmez (R4: 0/960). Olursa §5.2'ye göre işlenir.
- Ön koşul (§8) başarısızsa koşu başlamaz (`PREFLIGHT_FAILED`). Bu durumda hiçbir değerlendirme örneği çözülmez.
- 160 × 3 = 480 kol koşusunun tamamı raporlanır.

## 7. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Ayar ve değerlendirme arasında tohum paylaşımı | Temiz. Kapı katsayıları, bölge sınırları ve iş parçacığı kuralı 41–50'de ayarlandı. `main`'deki ham kayıtlar (`reports/460_model_size_limit/*.jsonl`, `reports/475_route_setup_worker_gate/*.jsonl`) bu oturumda tarandı: yalnız 41–50 içerirler. Değerlendirme 51–90'dır. |
| Değerlendirme örneklerinin önceden görülmesi | Kısmen, yazılı. 160 örnek mühür için yalnız üretilip özetlendi; çözülmedi, özellikleri incelenmedi. |
| Doğru yanıtın yönteme ulaşması | Temiz. Kollar yalnız problemi görür. |
| Değerlendirme kümesinde ayarlanan eşik | Temiz. Süre, iş parçacığı, eşikler, aile ve analiz bu belgede sabittir; mühürle dondurulur. H1 eşiği 0,80 yazılırken ayar tohumlarındaki 40/40 biliniyordu; gerekçe o sayıya değil kullanım sorusuna dayanır (§1) ve seçenekler sahibe sunulur (§5.2). |
| Yöntemin sonuç görülerek seçilmesi | Var, yazılı. #463/#472/#477 R4 sonucu görüldükten sonra yapıldı. Bu yüzden koşu yeni tohumlarda yapılır. 30 s seçimi ayar ölçümlerine dayanır (§0 K3). |
| Kapının ölçütü etkilemesi | Var, yazılı. Bölge dışı örnek tasarım gereği plana döner. H1 tam olarak bunu ölçer. H2'de geri dönüş `d = 0` sayılır; bu, H2'yi kolaylaştırmaz, zorlaştırır. Aramaya giren alt kümedeki fark seçilmiş olduğu için yalnız betimleyicidir. |
| Süre sınırı ve makine yükü | Kısmen. 30 s içinde bulunan çözüm ve presolve'un bitip bitmemesi yüke duyarlıdır (teşhis §2, §6). Koşu `flock` altında yürür; yük örnek başına kaydedilir; yük sınırı koşul değildir. Etkisi `UNKNOWN`. |
| İş parçacığı sayısının kollar arasında farklılaşması | Kısmen. Kapı bazı örneklerde 1 iş parçacığı kullanır; sayı kaydedilir. Kural kollarında iş parçacığı yoktur. |
| Donanım ve kütüphane | Yerel 20 çekirdekli makine, OR-Tools 9.15.6755 (manifest kaydeder). Başka sürüm veya glibc arena ayarı (#448) bellek tepesini değiştirebilir. |
| Başarısız koşuların sessizce düşmesi | Temiz (§6). |
| Sonuçtan sonra ölçüt değişikliği | Temiz. §5 sabittir; her sapma sonuç raporunun sapma kaydına yazılır. |
| Mühürlü kodun yeniden kullanımı (`AGENTS.md` §5) | R4 koşucusunun değerlendirme yolu 31–40'a sabittir. Bu deney o yolu çağırmaz. R4'ün `run_arm` ve `preflight` işlevleri ile R4 üreteci değiştirilmeden içe aktarılır. Tohum ve bütünlük denetimi yeni koşucu ve `tests/test_460_route_setup_search.py` içindedir. Bu not sonuç raporunun sapma kaydına da yazılır. |

## 8. Yürütme planı ve ön koşullar

1. Bu belge, mühür dosyası, koşucu, analiz ve testler taslak PR ile commit'lenir (`Refs #460`).
2. **Ön koşullar (hepsi sağlanmadan koşu başlamaz):**
   - [x] Koordinatör incelemesi `ACCEPT` (2. tur, 15 Aralık 2026).
   - [x] K1–K5 sahip onayıyla belgeye işlenmiş (15 Aralık 2026; K4 = seçenek A).
   - [ ] Bu PR `main`'de. Merge commit'i mühürdür.
   - [ ] K6: çalıştırma için ayrı ve açık onay.
   - **Koşucunun değerlendirme ön kontrolleri** (`--preflight-only` ile ayrıca sınanabilir):
     - İzlenen dosyalarda değişiklik yok (`git status --porcelain --untracked-files=no` boş).
     - `--solver-commit` mühürdeki commit'e eşit.
     - Çalışma ağacının `qit_solver/` dizini o commit'le aynı (`git diff --quiet <commit> -- qit_solver`).
     - Mühürdeki dosya SHA-256'ları ve 160 örnek SHA-256'sı eşleşiyor.
     - R4'ün başlangıç denetimi bir geliştirme örneğinde geçiyor: EDD/SPT rotayı operasyon düzeyinde çizelgeliyor, CP-SAT ipucunu tam uyguluyor.
   - **Çözücü değişirse:** merge'den sonra `main`'de `qit_solver/` değiştiyse koşu, mühür commit'inde açılmış ayrık ve temiz bir worktree'de yapılır. Mühür dosyası ve koşucu o ağaçta aynıdır; `qit_solver/` `4d060e5` ile aynı değilse koşu başlamaz.
3. **Sayılan koşu:** 160 örnek, `flock` altında, arka planda. Komut:

   ```bash
   cd <mühür commit'inde temiz worktree> && /usr/bin/flock /home/vest/.cache/qit-bench.lock \
     env -u PYTHONPATH /usr/bin/python3 -E -B <worktree>/scripts/run_460_route_setup_search.py \
     --solver-commit 4d060e5da57ec687df8799a79118248385d6e24e \
     --out <worktree>/reports/460_route_setup_search/results.jsonl
   ```

   - **Tahmini süre:** yaklaşık 1,5–2 saat. Ayar ölçümlerinde n=100, 30 s CP-SAT kolu 31,5–34,7 s sürdü; kurallar, örnek üretimi ve alt süreç başlatma birkaç saniye ekler. 160 × ~36 s ≈ 96 dakika olur; geri dönüş örnekleri daha kısa sürer.
   - Kilidi tutan başka bir ölçüm varsa koşu onu bekler.
   - Koşucu başlarken kilidin tutulduğunu denetler ve manifeste yazar (`bench_lock_held_at_start`). Kilit tutulmuyorsa uyarı verir. Bu denetim, kilidi wrapper'ın mı yoksa başka bir ölçümün mü tuttuğunu ayırt edemez.
4. **Analiz:** `env -u PYTHONPATH /usr/bin/python3 -E -B <worktree>/scripts/analyze_460_route_setup_search.py <worktree>/reports/460_route_setup_search/results.jsonl`.
   - Analiz **mühür commit'inde** ya da mühürlü dosyaları mühür SHA'larıyla doğrulanmış bir ağaçta koşulur. Merge'den sonra `main`'de değişen bir mühürlü dosya (örneğin `scripts/analyze_380_synthetic_on_time.py`) H2 kararını değiştirebilir.
   - Analiz betiği mühürlü dosyaların SHA-256 değerlerini mühürle karşılaştırır. Biri farklıysa `SEAL_CHECK_FAILED` ile çıkar (kod 2) ve sonuç üretmez. Her kaydın `instance_sha256` değerini de mühürle karşılaştırır (§5.3).
5. **Sonuç raporu:** `docs/reports/460_ROUTE_SETUP_SEARCH_RESULT.md`. İçeriği:
   - H1 ve H2 kararları ve aralıkları.
   - Her yapısal denetim bulgusu, dışlama ve eksik kayıt.
   - Betimleyici ölçütler.
   - Sapma kaydı.
   - Mühür SHA'sı, koşu manifesti, ham dosyaların SHA-256 değerleri ve iddia denetimi.

   Taslak PR (`Refs #460`) açılır. Ready, inceleme ve merge koordinatör oturumunda ve proje sahibindedir.

## 9. Kanıt

| Öğe | Yer |
|---|---|
| Ön kayıt | `docs/reports/460_ROUTE_SETUP_SEARCH_PROTOCOL.md` (bu belge) |
| Mühür dosyası | `docs/reports/460_ROUTE_SETUP_SEARCH_SEAL.json` |
| Koşucu | `scripts/run_460_route_setup_search.py` |
| Analiz | `scripts/analyze_460_route_setup_search.py` |
| Testler | `tests/test_460_route_setup_search.py`: tohumlar, hücreler, mühür eşleşmesi ve kapsamı, ön kontrol, kilit denetimi, koşucu (enjekte yürütücü), karar kuralları ve analizin mühür ve örnek SHA denetimi (uydurma kayıtlar). Değerlendirme örneği çözülmez. |
| Sınanan çözücü | `4d060e5da57ec687df8799a79118248385d6e24e` (`qit_solver/`) |
| Ham çıktı (koşudan sonra) | `reports/460_route_setup_search/results.jsonl` ve `results.manifest.jsonl` |
| Sonuç raporu (koşudan sonra) | `docs/reports/460_ROUTE_SETUP_SEARCH_RESULT.md` |

## 10. Mühür

- **Mühür dosyası** (`460_ROUTE_SETUP_SEARCH_SEAL.json`) koşucunun `seal_payload()` işleviyle üretilir. İçeriği:
  - bu belgenin, koşucunun, analizin, iki üretecin, R4 koşucusunun ve içe aktarılan #380 yardımcılarının (`scripts/analyze_380_synthetic_on_time.py`: `stratified_bootstrap_ci`, `load_records`; `scripts/run_380_synthetic_on_time.py`: `load_done`, `_git_head`, `_cpu_model`) SHA-256 değerleri;
  - `qit_solver/scheduling.py`, `dispatching.py` ve `constants.py` SHA-256 değerleri ve çözücü commit'i;
  - 160 değerlendirme örneğinin SHA-256 değerleri;
  - hücreler, tohum aralığı, amaç, süre, iş parçacığı ve tavan.
- `tests/test_460_route_setup_search.py::test_seal_file_matches_protocol_code_generator_and_instances` dosyanın içerikle eşleştiğini denetler. Bu belgede yapılan her değişiklik mühür dosyasının yeniden üretilmesini gerektirir; aksi hâlde test düşer.
- **Analiz de mühüre bağlıdır:** analiz mühür commit'inde ya da bu SHA'larla doğrulanmış bir ağaçta koşulur; analiz betiği bunu kendisi denetler (§8 adım 4).
- **Mühür anındaki karar durumu:** K1–K5 sahip onaylı (K4 = seçenek A), K6 bekliyor (§0, §8).
- **Asıl mühür** bu PR'ın merge commit'idir. Merge'den sonra yazılacak mühür kaydı (merge SHA'sı, tarih) sonuç raporunda tutulur. Bu belge değiştirilmez.
