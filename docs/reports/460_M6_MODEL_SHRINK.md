# #460 — m=6 hücreleri: rota + hazırlık modellerinin küçültülmesi

**Durum:** teşhis ve ayar ölçümü, ön kayıtlı deney değil. **Kanıt etiketi:** `synthetic` / `AGENT_REPORTED`. Ölçümler yerel makinede koştu, sunucu ölçümü değildir (K4).
**Kaynak:** #460; proje sahibi m=6 hücreleri için bellek tavanını artırmak yerine **model küçültme** yönünü seçti (14 Aralık 2026). Önceki teşhis: [`460_MODEL_SIZE_LIMIT_DIAGNOSIS.md`](460_MODEL_SIZE_LIMIT_DIAGNOSIS.md) (PR #463).
**Taban:** `origin/main` `8b8a5cf`, OR-Tools 9.15.6755, 20 çekirdek.
**Tohumlar:** yalnız **41–50** (ayar verisi). 1–40 kullanılmadı (betikler reddeder); ≥ 51 gelecekteki ön kayıtlı koşuya ayrılmıştır.
**Betikler:** `scripts/measure_460_model_size.py` (ölçüm), `scripts/analyze_460_model_size.py` (tablolar), `scripts/check_460_model_equivalence.py` (eski/yeni model karşılaştırması).
**Ham kayıt** (`reports/460_model_size_limit/`):

| dosya | satır | SHA-256 |
|---|---|---|
| `shrink_guard_off.jsonl` | 80 | `5fc65d19d008abb3555426a29b3be80ce78ecface6360e4c663b15c9e7a7cd70` |
| `shrink_region_guard_on.jsonl` | 120 | `13a1a530e012908d5bf84ec8c7ef73c01d74436e18d3e611ceccf675fab0f239` |

**İyileşme iddiası yoktur.** Bu belge bellek ve eşdeğerlik ölçümüdür. CP-SAT'ın bu sınıfta geciken iş sayısında kazanç sağladığı iddiası ancak ≥ 51 tohumlu ayrı ön kayıtlı koşuyla kurulabilir.

## 1. Bellek neyden geliyordu

Önceki teşhis tepe belleğin S = Σ_m k_m (k_m − 1) büyüklüğünü izlediğini bulmuştu (k_m: makine m'de uygun operasyon sayısı). Hangi kısıtların bu büyüklüğü taşıdığı ayrı varyantlarla ölçüldü (n=100, m=6, tohum 41–42, 1 iş parçacığı, sınırsız, 30 s; ön deneme, ham kaydı tutulmadı):

| varyant | takvimsiz `VmPeak` | takvimli `VmPeak` |
|---|---|---|
| mevcut model | 895–898 | 902–906 |
| ardıl yayında makine eşitliği → cümleler | 636–643 | 900–911 (takvimli dal tek devreye taşındı, değişken 183k → 69k) |
| + takvimli dalda öncelik ve hazırlık operasyon düzeyinde | 633–645 | 766–791 |
| + makine `NoOverlap` kaldırıldı (uygulanmadı) | 551–552 | 855–857 (bu satır operasyon düzeyi olmadan) |

- **Takvimsiz dal:** model zaten tek `AddMultipleCircuit` kullanıyordu. Tepeyi taşıyan, her ardıl yayındaki `mach_i == mach_j` koşullu eşitliğiydi. Presolve bu eşitliği makine değerleri üzerinden açıyor ve büyüklük S'yi izliyor.
- **Takvimli dal:** makine başına `AddCircuit` vardı. Her (çift, makine) için bir ardıl değişkeni ve iki koşullu kısıt kuruluyordu (S tane). Yalnız değişkenleri azaltmak tepeyi düşürmedi. Belirleyici olan, öncelik ve hazırlık kısıtlarının (çift, makine) yerine çift başına yazılmasıydı.
- `NoOverlap` kaldırmak ek ~85 MiB kazandırıyor. Uygun çözüm uzayını değiştirmez (her makinenin operasyonları tek sıradadır), ama yayılımı ve aramayı değiştirebilir. Bu yüzden uygulanmadı.

## 2. Değişiklik (`qit_solver/scheduling.py`)

1. **Takvimsiz hazırlık modeli:** ardıl yayında aynı makine kuralı, makine indis değişkenlerinin koşullu eşitliği yerine atama değişkenleri üzerinde cümlelerle yazılır: `succ_ij ∧ assigned(i,m) ⇒ assigned(j,m)`; m j'ye uygun değilse `succ_ij ⇒ ¬assigned(i,m)`. Makine indis değişkenleri kaldırıldı.
2. **Takvimli hazırlık modeli:** makine başına `AddCircuit` yerine takvimsiz daldaki gibi tek `AddMultipleCircuit` kullanılır.
   - Ortak aday makinesi olan her sıralı çift için tek ardıl değişkeni; aynı makine kuralı (1)'deki cümlelerle.
   - Her makine en çok bir rota açar (`route` değişkenleri, `AddAtMostOne`). İlk hazırlık rotayı açan operasyona uygulanır.
   - Hazırlık makineye bağlı değilse öncelik (`op_start[j] ≥ op_end[i] + s`) ve hazırlık (`setup_in[j] ≥ s`) çift başına bir kez, operasyon düzeyindeki değişkenlerle yazılır. `setup_in` operasyon başına tek değişkendir. Pencere kısıtı (`start ≥ pencere başı + setup_in`) değişmedi.
   - Makineye bağlı hazırlıkta bu iki kısıt (çift, ortak makine) başına kalır.
3. **İlk boyut kapısı aynı kararı verir.** Değişken sayısına dayalı ilk tahmin küçültme öncesi modellerle kalibre edilmişti. Küçülen takvimli model bu kapıdan 2 iş parçacığıyla geçiyordu, ama 1 GiB'i doldurup `CP_SAT_MEMORY_ERROR` geri dönüşüne düşüyordu (§3.1, m=3 takvimli 2 iş p.). Bu yüzden ilk kapı küçültme öncesi değişken sayısını okur (`pre_shrink_variables`, kanıtta `model_size_check` altında; modelin kendi sayısı `model_variables`). Bu sayı 134 örnekte eski modelin değişken sayısıyla birebir aynı çıktı: R4 n=100 m ∈ {3, 6} hücreleri ve testlerdeki küçük üreticiler. Böylece ilk kapının kabul/ret kararları değişmez.
4. **İkinci kapı yeni modele göre yeniden kalibre edildi** (§4).
5. Sıcak başlangıç ipucu yeni değişkenleri de kapsar (`hinted_variables == model_variables`).

**Değişmeyenler:** `RLIMIT_AS` 1 GiB, `MemoryMax`, `DEC-0035`, güvenlik payı 0,85, varsayılan iş parçacığı sayıları, süre sınırı ve çözücü parametreleri.

## 3. Ölçümler

### 3.1 Koruma kapalı, 1 GiB, 30 s, 80 koşu

| m | takvim | iş p. | n | çöküş | S en az–en çok | değişken en az–en çok | `VmPeak` en az–en çok | `VmHWM` en çok | ikinci tahmin en az–en çok | tahmin/gerçek en küçük | arama / plan | iyileşme |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | yok | 1 | 10 | 0 | 68566–79612 | 40709–42175 | 392–419 | 362 | 487–514 | 1.22 | 10 / 0 | 4 |
| 3 | yok | 2 | 10 | 0 | 68566–79612 | 40709–42175 | 855–993 | 692 | 487–514 | 0.49 | 10 / 0 | 10 |
| 3 | var | 1 | 10 | 0 | 75440–82028 | 65166–67773 | 576–614 | 548 | 644–660 | 1.07 | 10 / 0 | 4 |
| 3 | var | 2 | 10 | 0 | 75440–82028 | 65166–67773 | 1024–1024 | 863 | 644–660 | 0.63 | 0 / 10 (`CP_SAT_MEMORY_ERROR` 10) | 0 |
| 6 | yok | 1 | 10 | 0 | 142034–159826 | 44535–44891 | 610–658 | 593 | 667–710 | 1.08 | 10 / 0 | 0 |
| 6 | yok | 2 | 10 | **10** | – | – | – | – | – | – | – | – |
| 6 | var | 1 | 10 | 0 | 147484–165614 | 67313–71259 | 755–800 | 720 | 820–864 | 1.06 | 10 / 0 | 0 |
| 6 | var | 2 | 10 | **10** | – | – | – | – | – | – | – | – |

- Önceki modelle karşılaştırma (aynı tohumlar, 1 iş parçacığı, 1 GiB; önceki teşhisin §3.1–3.2 tabloları, 10 s ve 30 s): m=6 takvimsiz 917–938 → 610–658 MiB; m=6 takvimli 919–956 → 755–800 MiB; m=3 takvimsiz ≤ 618 → ≤ 419 MiB; m=3 takvimli ≤ 608 → ≤ 614 MiB (değişmedi).
- 2 iş parçacığı m=6'da 20/20 `std::bad_alloc` ile çöktü; m=3 takvimli 2 iş parçacığı adres alanını doldurdu ve `MemoryError` ile plana döndü. Koruma açıkken bu modeller 2 iş parçacığıyla koşmaz: ilk kapı reddeder, ikinci kapı 1 iş parçacığına indirir (§3.2).
- «İyileşme» sütunu betimleyicidir (tohum 41–50 ayar verisidir) ve iddia değildir. 2 iş parçacıklı m=3 takvimsiz satırı koruma kapalı bir koşudur; üretim yolunda bu modeller 1 iş parçacığıyla koşar.

### 3.2 Üretim yolu: koruma açık, 1 GiB, 2 iş parçacığı istendi, 30 s, 120 koşu

| n | m | takvim | koşu | çöküş | kabul | S en az–en çok (kabul) | değişken en çok (kabul) | `VmPeak` en çok (kabul) | tahmin/gerçek en küçük (kabul) | arama / plan (kabul) | bölge dışı |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 94 | 3 | yok | 10 | 0 | 3 | 69234–70126 | 37383 | 384 | 1.28 | 3 / 0 | SHARED_MACHINE_PAIRS 7 |
| 94 | 3 | var | 10 | 0 | 3 | 68006–68870 | 59085 | 537 | 1.17 | 3 / 0 | SHARED_MACHINE_PAIRS 7 |
| 94 | 6 | yok | 10 | 0 | 1 | 142130–142130 | 39927 | 594 | 1.12 | 1 / 0 | SHARED_MACHINE_PAIRS 9 |
| 94 | 6 | var | 10 | 0 | 0 | – | – | – | – | 0 / 0 | SHARED_MACHINE_PAIRS 10 |
| 96 | 3 | yok | 10 | 0 | 9 | 68918–76146 | 38881 | 400 | 1.26 | 9 / 0 | SHARED_MACHINE_PAIRS 1 |
| 96 | 3 | var | 10 | 0 | 8 | 68912–76704 | 64882 | 576 | 1.12 | 8 / 0 | SHARED_MACHINE_PAIRS 2 |
| 96 | 6 | yok | 10 | 0 | 2 | 143608–144628 | 41539 | 605 | 1.11 | 2 / 0 | SHARED_MACHINE_PAIRS 8 |
| 96 | 6 | var | 10 | 0 | 3 | 142428–143718 | 64807 | 732 | 1.10 | 3 / 0 | SHARED_MACHINE_PAIRS 7 |
| 100 | 3 | yok | 10 | 0 | 10 | 68566–79612 | 42175 | 425 | 1.20 | 10 / 0 | – |
| 100 | 3 | var | 10 | 0 | 10 | 75440–82028 | 67773 | 613 | 1.07 | 10 / 0 | – |
| 100 | 6 | yok | 10 | 0 | 10 | 142034–159826 | 44891 | 651 | 1.08 | 10 / 0 | – |
| 100 | 6 | var | 10 | 0 | 10 | 147484–165614 | 71259 | 810 | 1.06 | 10 / 0 | – |

- 120 koşu, 0 çöküş. Kabul edilen 64 koşunun hepsi bir iş parçacığıyla aramaya girdi (`worker_downgrade` = `{"requested": 2, "used": 1}`).
- Kabul edilen her koşuda tahmin/gerçek ≥ **1,059** (en küçük: n=100, m=6, takvimli, `VmPeak` 810 MiB). Bölge dışı kalan 56 koşu `MODEL_SIZE_LIMIT` ile planı döndürdü.
- Bölge taraması (model kurmadan, n ∈ {50, 100, 150, 200} × m ∈ {2, 3, 4, 6, 8, 12} × takvim, tohum 41–50): bölgeye yalnız n=100, m ∈ {3, 6} hücreleri giriyor (10/10).

## 4. İkinci kapı (yeniden kalibrasyon)

Tahmin: **taban + 2,5 KiB × S**; taban takvimsiz 320 MiB, takvimli 460 MiB. §3.1'in 1 iş parçacıklı 40 noktasını kapsayan en küçük taban 268 / 419 MiB'tir; eklenen pay ~50 / ~40 MiB. Bütçe değişmedi: 0,85 × `RLIMIT_AS` = 870,4 MiB.

Kabul bölgesi (`CP_SAT_ROUTE_SETUP_REGIONS`, `route_setup_calibrated_region`):

| sınır | m=3 | m=6 | kaynak |
|---|---|---|---|
| S | 68 000 – 82 100 | 142 000 – 165 700 | ölçülen aralıklar; 82k–142k boşluğu ölçülmedi, kabul edilmez |
| operasyon | ≤ 200 | ≤ 200 | n ≤ 100, rota=2 |
| değişken (takvimsiz / takvimli) | ≤ 42 400 / ≤ 67 800 | ≤ 44 900 / ≤ 71 300 | ölçülen en çok 42 175 / 67 773 ve 44 891 / 71 259 |
| hazırlık | makineden bağımsız | makineden bağımsız | makineye bağlı hazırlıklı modeller ölçülmedi (`MACHINE_DEPENDENT_SETUP`) |

- Diğer makine sayıları `MACHINE_COUNT` ile bölge dışıdır.
- #463 bölgesine göre daralma: makineye bağlı hazırlıklı m=3 modelleri artık bölge dışıdır (ölçülmemişti). Genişleme: m=6 hücreleri.
- Takvimli m=6'da marj incedir: tahmin 820–864 MiB, bütçe 870,4 MiB. En yüksek S'li örnekler bütçenin hemen altındadır; S > 165 700 bölge dışıdır.

## 5. Eşdeğerlik

- **Kaba kuvvet karşılaştırması** (`tests/test_460_route_setup_model_shrink.py`): 3 iş × 2 operasyon, m ∈ {2, 3}, takvim yok/var, makineye bağlı/bağımsız hazırlık, `makespan` / `min_total_tardiness` / `min_weighted_tardiness`. Her makine ataması ve her makine sırası en erken başlangıçla çizelgelenir (düzenli amaçlarda en iyisi budur). 36 parametre birleşiminde CP-SAT optimumu, sıcak başlangıçlı ve başlangıçsız, bu değere eşit; üç makineli 2 durum da eşit.
- **Eski/yeni model** (`scripts/check_460_model_equivalence.py`, eski model `origin/main` `8b8a5cf` `scheduling.py`): 140 örnek (n=5 m=3 rota, takvim yok/var, iki hazırlık türü; n=6 m=3 takvimli ve takvimsiz rota). 140/140'ta iki model de optimum kanıtladı, **0 uyuşmazlık**.
- Yapı testi: ardıl değişkeni sayısı ortak makineli sıralı çift sayısına eşit (S'ye değil).
- Mevcut #430/#460 testleri değişmeden geçiyor: tek operasyonlu takvimli hazırlık modelinin tam arama optimumu, sıcak başlangıç, geri dönüş.

## 6. Sınırlar

- Yalnız sentetik veri, R4 üreticisinin yapısı (uygunluk olasılığı 0,8, iki operasyonlu rota), n ∈ {94, 96, 100}. Gerçek veride bu hücrelerin sıklığı bilinmiyor (#380).
- Katsayılar 41–50 tohumlarında 40 + 120 koşunun zarfıdır. Takvimli m=6'da en küçük oran 1,059'dur.
- `VmPeak` koşunun ulaştığı aşamaya bağlıdır; ölçümler 30 s ile, aramanın başladığı koşullarda alındı. Başka bir OR-Tools sürümü veya glibc arena ayarı tepeyi değiştirebilir (#448).
- Model yapısının değişmesi aynı süre içindeki arama yolunu değiştirebilir. Uygun çözüm uzayı ve amaç aynıdır (§5), ama bu ölçüm arama kalitesini karşılaştırmaz.
- 2 iş parçacığı bu hücrelerde 1 GiB altında hâlâ sığmıyor.

## 7. Sahip kararı gerektiren açık noktalar (yalnız öneri)

1. **≥ 51 tohumlu ön kayıtlı koşu:** #460'ın kapanış şartıdır. Bu PR'dan sonra mühürlenen protokolle m ∈ {3, 6} hücrelerinde kural planına karşı geciken iş sayısı ölçülmeli. Zamanlaması sahibindir.
2. **`NoOverlap`'ı hazırlık modellerinde kaldırmak** ek ~85 MiB kazandırır (m=6 takvimli 1 iş p. tahmini ~700 MiB). Çözüm uzayı aynı kalır, ama arama davranışını etkileyebilir. Ayrı ölçüm ister; şu an öneri değil.
3. Bölgeyi genişletmek (m=2/4, n > 100, makineye bağlı hazırlık) yeni hücrelerin ölçülmesini ister.
