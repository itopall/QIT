# #430 — Takvimli ve Çok Operasyonlu Sentetik Karşılaştırma, Dördüncü Koşu (R4): Ön Kayıt

- **Issue:** #430 (CP-SAT'ın hazırlık süreli örneklerdeki zayıflığı). İlgili: #380 (iş değeri ölçümü). Bu çalışma #380'in **gerçek veri protokolü değildir** ve onun mührünün yerine geçmez.
- **Tarih:** 2026-12-14
- **Önceki koşular:** R1 (PR #429), R2 (PR #432), R3 (PR #443 ön kayıt, PR #447 sonuç). Sonuçları, kanıt dosyaları ve raporları **değişmez**; bu belge onlara geriye dönük hiçbir şey eklemez.
- **Durum:** `PREREGISTERED / AWAITING_RUN_APPROVAL`. §0'daki K1–K4 proje sahibince 2026-12-14'te sohbette onaylandı ([K1](https://github.com/itopall/QIT/issues/430#issuecomment-7693606119), [K2–K4](https://github.com/itopall/QIT/issues/430#issuecomment-7693642165)); K5 (çalıştırma) bekliyor. Mühür: bu belge `main`'e girdiğinde; sonra hiçbir alan değişmez. Koşu henüz yapılmadı.
- **Sınanacak çözücü:** #430 takvimli çok operasyonlu sıcak başlangıç PR'ı (dal `feat/430-calendar-multi-operation-warm-start`) `main`'e girdikten sonraki `main`; koşulan `qit_solver/scheduling.py` ve `qit_solver/dispatching.py` o PR'ın merge commit'indekilerle bayt bayt aynı olmalıdır (§8). Bu PR'ın içeriği: takvimli rotalarda tam ipucu, operasyon düzeyi EDD/SPT, takvimli hazırlık modeli küçültmesi, CP-SAT çözümsüz kalırsa sıcak plan geri dönüşü, adres alanı boyut koruması. Koşucu, sınanan commit SHA'sını ve `qit_solver/scheduling.py` ile `qit_solver/dispatching.py` dosyalarının SHA-256 değerlerini manifeste yazar.
- **Yürütücü:** Claude (yürütücü oturum). Onay, inceleme ve merge koordinatör oturumunda ve insan operatördedir.

---

## 0. Proje sahibinin kararı gereken noktalar

Her madde için bir öneri vardır. Kararlar koşudan sonra değiştirilemez.

| # | Karar | Öneri | Durum |
|---|---|---|---|
| K1 | Kapanış ölçütü | **Her örnekte sıcak CP-SAT geciken iş sayısı ≤ min(EDD, SPT)** (yapısal garanti). Fark raporlanır ama kapanış koşulu değildir. CP-SAT'ın geri dönüş planı döndürmesi (`WARM_START_PLAN`) ihlal değildir. | onaylandı (2026-12-14, sohbet; [#430 yorumu](https://github.com/itopall/QIT/issues/430#issuecomment-7693606119)) |
| K2 | Örnek kümesi | Yeni üreteç `qit-430-r4-v1`; 48 hücre (rota × takvim × hazırlık × n × m, TF 0,4); **yeni tohumlar `k = 31..40`**; 480 örnek | onaylandı (2026-12-14, sohbet; [#430 yorumu](https://github.com/itopall/QIT/issues/430#issuecomment-7693642165)) |
| K3 | Kaynak ve süre | CP-SAT 10 s, **2 iş parçacığı** (takvimli modeller dahil, açık `num_workers`), alt süreç başına `RLIMIT_AS` **1 GiB** (#451 üretim varsayılanı) | onaylandı (2026-12-14, sohbet; [#430 yorumu](https://github.com/itopall/QIT/issues/430#issuecomment-7693642165)) |
| K4 | Kollar | EDD, SPT, sıcak CP-SAT. Soğuk kol **yok** (R3'te ölçüldü; süre bütçesi) | onaylandı (2026-12-14, sohbet; [#430 yorumu](https://github.com/itopall/QIT/issues/430#issuecomment-7693642165)) |
| K5 | Çalıştırma | Ayrı ve açık onay (§8) | **bekliyor** |

## 1. İddialar

**H1 (birincil, doğrulayıcı; #430 kapanış ölçütü):** §3'teki 480 yeni sentetik örneğin **her birinde**, 10 s, 2 iş parçacığı ve 1 GiB adres alanı tavanıyla koşan `solve_scheduling_cp_sat(objective="min_tardy_jobs")`:
1. bağımsız doğrulayıcıdan `VALID` bir çizelge döndürür,
2. sıcak başlangıcı tam ipucuyla uygular (`warm_start.status == "APPLIED"`, `hinted_variables == model_variables`),
3. geciken iş sayısı aynı örnekteki EDD ve SPT değerlerinin küçüğünü aşmaz.

**Karar kuralı:** ihlal sayısı 0 ise `SUPPORTED`; en az 1 ihlal varsa `NOT_SUPPORTED` (ihlaller örnek kimliğiyle listelenir). Bir kural tabanı başarısız olursa o örnek H1'den dışlanır ve listelenir; dışlanan örnek payı %1'i aşarsa `INCONCLUSIVE`.

**Çürütme:** tek bir ihlal H1'i çürütür. CP-SAT kolunun başarısızlığı (çökme, zaman aşımı, geçersiz çizelge) ihlaldir. Buradaki **zaman aşımı koşucunun alt süreç süresidir**: `time_limit + WORKER_GRACE_SECONDS` = 10 + 90 = 100 s dolarsa süreç durdurulur ve kayıtta `WORKER_TIMEOUT` olur. CP-SAT'ın kendi 10 s sınırında çözüm bulamayıp doğrulanmış sıcak planı döndürmesi (`solution_source` `WARM_START_PLAN`, neden `CP_SAT_NO_SOLUTION_IN_TIME_LIMIT`) zaman aşımı sayılmaz ve ihlal değildir (K1).

**H1 desteklenirse:** #430 kapanmaya **aday** olur; kapanış sahip kararıdır.

**İddia tipi:** sentetik örneklerde yapısal garanti denetimi. Süre ve bellek ölçümleri bu donanıma bağlıdır ve betimleyicidir.

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler gerçektir (doğrudan Python çağrısı; HTTP yığını yok). |
| Döngü | `open` |
| `sealed` | Bu belge koşudan önce commit'lenir; §0 kararlarından sonra hiçbir alan değişmez. |

**İddia tavanı — izin verilen en güçlü cümle:** "§3'teki üreteçle üretilen 480 sentetik örnekte (açık döngü, ön kayıtlı; takvimli ve iki aşamalı rotalı hücreler dahil), 10 s, 2 iş parçacığı ve 1 GiB tavanla sıcak başlangıçlı CP-SAT `min_tardy_jobs` hiçbir örnekte EDD ve SPT'nin iyisinden daha çok geciken iş vermedi."

**İzin verilmeyen cümleler:**

- **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.**
- "CP-SAT kural tabanlarından X puan daha iyidir" cümlesi H1'den kurulamaz; fark yalnız betimleyicidir (§5.2).
- Geri dönüş planı döndürülen örneklerde (`solution_source == "WARM_START_PLAN"`) sonuç CP-SAT aramasının değil EDD/SPT planının sonucudur; bu örnekler için "CP-SAT çözdü" denemez.
- Üretecin kapsamadığı özelliklere (serbest bırakma zamanları, ikiden çok aşamalı rota, öncelik ağırlıkları, makineye bağlı hazırlık, n > 100, m > 6, başka takvim desenleri, 1 GiB'tan farklı tavan) genelleme yapılamaz.
- 2 iş parçacıklı CP-SAT koşuları tekrarlanamaz; sayılar bu koşunun gözlemidir.
- R1–R4 farklı örneklerdedir; koşular arası fark cümlesi kurulamaz.

## 3. Örnekler

Örnekleme birimi **örnektir**.

- **Üreteç:** `scripts/gen_430_r4_instances.py`, sürüm `qit-430-r4-v1`. Her örnek R1 üretecinden (`qit-380-synth-v1`, TF 0,4, aynı `k`) başlar; böylece aynı (n, m, hazırlık, k) için dört rota × takvim varyantı aynı işleri, işlem sürelerini, uygunluğu, hazırlık matrisini ve teslim tarihlerini paylaşır. Ayrı bir rastgele akış (üreteç sürümü + tam hücre + tohum):
  - **rota = 2:** her iş iki operasyona bölünür; 1. operasyon işlem süresinin 0,3–0,7 arası rastgele payını ve işin uygunluğunu alır, 2. operasyon kalanını yeniden çekilen uygunlukla (olasılık 0,8) alır; 2. operasyon 1.'den sonra gelir. Hazırlıkta 1. operasyon işin ailesini korur, 2. operasyon aile çeker.
  - **takvim = 1:** her makinede tek uygunluk aralığı `[0, ufuk)` ve makine başına rastgele kaydırmalı, her 120 birimde 10 birimlik bakım. Ufuk = 4 × (en kısa işlem süreleri toplamı + operasyon başına en büyük hazırlık) / m, 120'nin katına yukarı yuvarlanır.
- **Izgara:** `n ∈ {20, 50, 100}`, `m ∈ {3, 6}`, hazırlık yok/var, rota ∈ {1, 2}, takvim yok/var; TF sabit 0,4; **48 hücre**.
- **Değerlendirme tohumları:** `k = 31..40`; **48 × 10 = 480 örnek**. Bu tohumlar R1–R3'te (1–30) ve onların geliştirme tohumlarında (9001–9003) kullanılmadı.
- **Geliştirme verisi:** `k = 9101..9103`. Boyut korumasının katsayıları ve üreteç kalibrasyonu yalnız bunlarla yapıldı. `k = 31..40` örnekleri sayılan koşudan önce üretilip çözülmez.
- **Geliştirme ızgarası (ön kayıt değil, kanıt değil):** 14 Aralık 2026'da bu koşucu, #430 kod dalının çözücüsüyle (`d4eab35`) geliştirme tohumlarında 48 hücre × 3 = 144 örnekte çalıştırıldı: 144/144 `MET`, 0 ihlal, 0 dışlama; 12 örnekte geri dönüş, hepsi `MODEL_SIZE_LIMIT` (n=100, hazırlık, rota = 2 hücreleri); kural tabanı başarısızlığı 0. Bu sayılar yalnız koşucunun ve tasarımın çalıştığını gösterir; H1 için kullanılmaz.
- **CP-SAT tohumu:** çözücü varsayılanı `20261015`.

## 4. Kollar ve yürütme

| Kol | Çağrı |
|---|---|
| EDD | `solve_scheduling_edd(p, "min_tardy_jobs")` (rotalarda operasyon düzeyi) |
| SPT | `solve_scheduling_spt(p, "min_tardy_jobs")` (rotalarda operasyon düzeyi) |
| CP-SAT sıcak (`CP_SAT`) | `solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 10.0, "num_workers": 2})`; `warm_start` varsayılanı açık |

- **Süreç yalıtımı:** örnek başına tek alt süreç, `RLIMIT_AS` 1 GiB; kollar EDD, SPT, CP-SAT sırasıyla koşar ve her biri sonucunu hemen yazar (CP-SAT çökerse kural sonuçları kaybolmaz). Koşu `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında sıralı yürür.
- **Bağımsız doğrulama:** her çizelge `validate_scheduling_candidate` ile doğrulanır; ölçütler doğrulayıcıdan alınır.
- **Kayıt:** CP-SAT için `solver_status`, `warm_start`, `solution_source`, `warm_start_fallback_reason`, `model_size_check` (boyut korumasının tahmini tepe adres alanı, tavan ve bütçe, MiB; koruma koştuysa), süre ve süreç RSS zirvesi kaydedilir.

## 5. Ölçütler

### 5.1 Doğrulayıcı (H1)

§1'deki üç koşul, örnek başına `MET` / `VIOLATION` / `EXCLUDED`. Analiz: `scripts/analyze_430_r4_calendar_routes.py`.

### 5.2 Betimleyici (hiçbir iddiayı desteklemez)

- Zamanında teslim farkı `r_CP_SAT − r_EDD` ve `r_CP_SAT − r_SPT`: ortalama ve hücre içinde katmanlı yüzdelik bootstrap %95 aralık (10 000 yeniden örnekleme, tohum 430); tümü ve rota × takvim grubu başına.
- Sıcak CP-SAT'ın iki kuralın iyisinden kesin iyi olduğu örnek sayısı.
- `solution_source` sayımı (`CP_SAT_SEARCH` / `WARM_START_PLAN`) ve geri dönüş nedenleri (`CP_SAT_NO_SOLUTION_IN_TIME_LIMIT`, `CP_SAT_MEMORY_ERROR`, `MODEL_SIZE_LIMIT`).
- `MODEL_SIZE_LIMIT` geri dönüşlerinde `model_size_check` tahmini / bütçe oranının dağılımı (örnek sayısı, en küçük, ortanca, en büyük). Koruma H1'i yapısal olarak kolaylaştırdığı için (§7) bu dağılım her durumda raporlanır.
- CP-SAT durum sayıları, ortalama süre, en yüksek RSS.

## 6. Durdurma ve dışlama kuralları

- Sabit örneklem (480); ara analiz yok.
- Kesintide aynı çıktı dosyasından devam edilir (tamamlanan örnekler atlanır); kesinti sapma kaydına yazılır.
- CP-SAT kolunun her başarısızlığı (çökme, `WORKER_TIMEOUT` = 100 s alt süreç süresi, geçersiz çizelge) ihlaldir; örnek dışlanmaz. CP-SAT'ın 10 s içinde çözüm bulamayıp `WARM_START_PLAN` döndürmesi başarısızlık değildir (§1).
- Kural tabanı başarısızlığı beklenmez (geliştirme ızgarasında 0/144); olursa §1'e göre dışlanır.
- Ön koşul (§8) başarısızsa koşu başlamaz.

## 7. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Ayar ve değerlendirme arasında tohum paylaşımı | Temiz: boyut koruması katsayıları ve üreteç kalibrasyonu `k = 9101..9103` üzerinde; değerlendirme `31..40` koşudan önce üretilmez. |
| Doğru yanıtın yönteme ulaşması | Temiz: kollar yalnız problemi görür. |
| Yöntemin sonuç görülerek seçilmesi | Var ve yazılı: geri dönüş, takvimli model küçültmesi ve boyut koruması geliştirme tohumlarında görülen zaman aşımı ve çökmelerden sonra eklendi. Bu yüzden R4 yeni tohumlarda koşar. |
| Boyut korumasının ölçütü kolaylaştırması | Var ve yazılı: koruma CP-SAT'ı atlayıp kural planını döndürür; bu H1'i yapısal olarak kolaylaştırır. Bu yüzden geri dönüş sayısı ve nedeni zorunlu olarak raporlanır ve iddia tavanı (§2) bu örneklerde "CP-SAT çözdü" cümlesini yasaklar. |
| 2 iş parçacığı ve makine yükü | Kısmen: tekrarlanamaz ve yüke duyarlı. Yük her örnek için kaydedilir; etkisi `UNKNOWN`. |
| Başarısız koşuların sessizce düşmesi | Temiz: §6. |
| Sonuçtan sonra ölçüt değişikliği | Temiz: §5 sabit; sapma raporun sapma kaydına yazılır. |

## 8. Yürütme planı ve ön koşullar

1. Bu belge, üreteç, koşucu, analiz ve testler taslak PR ile commit'lenir.
2. **Ön koşullar (hepsi sağlanmadan koşu başlamaz):**
   - #430 takvimli çok operasyonlu sıcak başlangıç PR'ı `main`'de.
   - **Sınanan çözücünün kimliği:** değerlendirme koşusu `--solver-commit <PR'ın merge commit'i>` ile başlatılır. Koşucu, çalışma ağacındaki `qit_solver/scheduling.py` ve `qit_solver/dispatching.py` dosyalarının SHA-256 değerlerini o commit'teki değerlerle karşılaştırır ve izlenen dosyalarda değişiklik olmadığını (`git status --porcelain --untracked-files=no` boş) denetler. Uyuşmazlık ya da kirli ağaçta **koşu başlamaz** (`PREFLIGHT_FAILED`). Sonraki bir `main` commit'i çözücü dosyalarını değiştirdiyse koşu, merge commit'inde açılmış ayrık bir worktree'de yapılır ya da önce sahip onaylı bir sapma kaydı yazılır; hiçbir değerlendirme verisi uyuşmayan çözücüyle üretilmez. Manifest `solver_commit`, `solver_identity_check` ve `tracked_tree_clean` alanlarını kaydeder.
   - Bu PR `main`'de (K1–K4 onaylı ve belgeye işli).
   - K5: çalıştırma için ayrı ve açık onay.
   - Koşucunun başlangıç denetimi geçer: bir geliştirme örneğinde (n=8, m=2, hazırlık, rota, takvim) EDD ve SPT rotayı operasyon düzeyinde çizelgeler, sıcak CP-SAT ipucunu tam uygular.
3. Sayılan koşu: 480 örnek, `flock` altında, arka planda; tahmini süre yaklaşık 1,5–2 saat. Ham çıktı `reports/430_r4_calendar_routes/` altına yazılır.
4. Analiz ve sonuç raporu: `docs/reports/430_R4_CALENDAR_ROUTE_BENCHMARK_RESULT.md`; H1 kararı, her ihlal ve dışlama, betimleyici ölçütler, sapma kaydı, ham dosyaların SHA-256 değerleri ve iddia denetimi.
5. Taslak PR (`Refs #430`). Ready, CI ve merge koordinatör oturumunda ve insan operatördedir.
