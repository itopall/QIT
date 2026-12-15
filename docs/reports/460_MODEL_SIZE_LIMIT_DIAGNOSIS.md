# #460 — CP-SAT boyut koruması (`MODEL_SIZE_LIMIT`): rota=2 + hazırlık modellerinde teşhis

**Durum:** teşhis ölçümü, ön kayıtlı deney değil. **Kanıt etiketi:** `synthetic` / `AGENT_REPORTED`. Ölçümler yerel makinede koştu, sunucu ölçümü değildir (K4).
**Kaynak issue:** #460 (R4 koşusu, PR #458; koruma PR #456). **Taban:** `origin/main` `93bec65`, OR-Tools 9.15.6755, 20 çekirdek.
**Tohumlar:** yalnız **41–50** (teşhis/ayar verisi). R4 değerlendirme tohumları (31–40) ve önceki 1–40 kullanılmadı. Betikler 1–40'ı reddeder.
**Betikler:** `scripts/measure_460_model_size.py`, `scripts/probe_460_cp_sat_params.py`, `scripts/analyze_460_model_size.py` (bu belgedeki tabloları üretir).
**Ham kayıt** (`reports/460_model_size_limit/`):

| dosya | satır | SHA-256 |
|---|---|---|
| `baseline_guard_off.jsonl` | 160 | `0f0f1a3b1752aae929c8de84399693699697df91fa252eeb60fe09860e0e6626` |
| `probes_guard_off.jsonl` | 120 | `d86d03c0980cb11b7de43ab4ff6bb13d78ace4f4d040856221c987efb8dfccaa` |
| `fixed_guard_on.jsonl` | 40 | `10beda825fb63175fbd8b9e8bbe5c625031e549db7c4188c685f89d388ca4d87` |
| `region_guard_on.jsonl` (#463 REWORK) | 60 | `ab4b6b37d10199c80c7e8fc5bbfbe679ac6e41e40ce3ffaeb62de4753bb6cd72` |

**Sonraki iş (m=6 model küçültme):** [`460_M6_MODEL_SHRINK.md`](460_M6_MODEL_SHRINK.md). Rota + hazırlık modelleri küçültüldü ve ikinci kapı yeniden kalibre edildi. Bu belgedeki §3.3 ve §5 katsayıları (320 MiB + 4,5 KiB × S, yalnız m=3 bölgesi) küçültme öncesi modele aittir; güncel değerler o belgededir.

**#463 REWORK (koordinatör incelemesi) sonrası değişenler:**
- İkinci kapı artık yalnız ölçülen bölgede kabul ediyor (§5).
- Bölge ölçümü eklendi (§3.5).
- §3.3'e veri boşluğu notu eklendi.
- §5–§8 metinleri kodla ve incelemeyle tutarlı hâle getirildi.

## 1. Soru

R4'te 40 örnekte CP-SAT araması hiç koşmadı (n=100, hazırlık, rota=2, m ∈ {3, 6}, takvim yok/var). Koruma, tahmini tepe adres alanını 870,4 MiB bütçenin 1,25–2,02 katı buldu ve EDD/SPT planını döndürdü. Teşhisin iki sorusu var:

1. Tahmin gerçek tepeye göre ne kadar muhafazakâr?
2. Koruma kapatılırsa bu hücrelerde CP-SAT 1 GiB altında koşabiliyor ve bir şey kazandırıyor mu?

## 2. Yöntem

- Örnekler R4 üreticisinden (`qit-430-r4-v1`) gelir: n=100, hazırlık süreli, rota=2, m ∈ {3, 6}, takvim yok/var, tohum 41–50. Her hücrede 10 örnek vardır.
- Her ölçüm ayrı bir alt süreçte koşar ve yalnız sıcak başlangıçlı CP-SAT kolunu çalıştırır (`min_tardy_jobs`).
  - **Sınırsız** koşuda `RLIMIT_AS` yoktur ve koruma kendiliğinden devre dışıdır.
  - **1 GiB** koşuda `RLIMIT_AS` = 1024 MiB uygulanır ve koruma geçici olarak kapatılır (`exceeds=False`). Böylece aramanın o tavanda gerçekten çöküp çökmediği görülür.
- Alt süreç şunları yazar: değişken sayısı, korumanın 1 GiB için hesapladığı tahmin, `VmPeak` (sanal adres tepesi) ve `VmHWM` (RSS tepesi).
- **İyileşme**, CP-SAT aramasının döndürdüğü geciken iş sayısının sıcak başlangıç planının değerinden kesin küçük olmasıdır.
- Tüm koşular `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında, 2 paralel alt süreçle koştu.
- Ölçümler sırasında başka yük de vardı: süre/presolve denemelerinin bir kısmı hızlı test paketiyle aynı anda koştu. Bu, presolve süresini ve dolayısıyla «arama / plan» sayılarını etkileyebilir. Bellek tepelerinin bundan etkilenmesi beklenmez.

## 3. Sonuçlar

### 3.1 Temel ölçüm, koruma kapalı, 10 s (R4 ayarı), 160 koşu

| m | takvim | iş p. | `RLIMIT_AS` | n | çöküş | değişken (ortanca) | tahmin@1 GiB ortanca [en az–en çok] | `VmPeak` ortanca [en çok] | `VmHWM` en çok | tahmin/gerçek ortanca [en az–en çok] | arama / plan | iyileşme |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | yok | 1 | sınırsız | 10 | 0 | 41856 | 1028 [1009–1038] | 480 [598] | 530 | 2.14 [1.73–2.38] | 4 / 6 | 0 |
| 3 | yok | 1 | 1024 MiB | 10 | 0 | 41856 | 1028 [1009–1038] | 578 [598] | 531 | 1.78 [1.73–2.22] | 8 / 2 | 0 |
| 3 | yok | 2 | sınırsız | 10 | 0 | 41856 | 1178 [1159–1188] | 735 [1008] | 617 | 1.82 [1.18–2.64] | 5 / 5 | 0 |
| 3 | yok | 2 | 1024 MiB | 10 | 0 | 41856 | 1178 [1159–1188] | 984 [1008] | 623 | 1.19 [1.17–2.54] | 7 / 3 | 1 |
| 3 | var | 1 | sınırsız | 10 | 0 | 105698 | 984 [970–1024] | 569 [595] | 516 | 1.73 [1.70–1.75] | 9 / 1 | 0 |
| 3 | var | 1 | 1024 MiB | 10 | 0 | 105698 | 984 [970–1024] | 569 [594] | 501 | 1.73 [1.70–1.75] | 10 / 0 | 0 |
| 3 | var | 2 | sınırsız | 10 | 0 | 105698 | 1134 [1120–1174] | 1011 [1078] | 771 | 1.12 [1.06–1.99] | 9 / 1 | 0 |
| 3 | var | 2 | 1024 MiB | 10 | 0 | 105698 | 1134 [1120–1174] | 1006 [1017] | 777 | 1.13 [1.10–1.40] | 10 / 0 | 0 |
| 6 | yok | 1 | sınırsız | 10 | 0 | 44945 | 1088 [1084–1091] | 893 [918] | 816 | 1.22 [1.19–1.91] | 8 / 2 | 0 |
| 6 | yok | 1 | 1024 MiB | 10 | 0 | 44945 | 1088 [1084–1091] | 888 [917] | 814 | 1.23 [1.19–1.58] | 7 / 3 | 0 |
| 6 | yok | 2 | sınırsız | 10 | 0 | 44945 | 1238 [1234–1241] | 1163 [1286] | 835 | 1.06 [0.96–1.80] | 8 / 2 | 0 |
| 6 | yok | 2 | 1024 MiB | 10 | **7** | 44819 | 1235 [1234–1237] | 697 [1024] | 737 | 1.77 [1.20–1.80] | 1 / 2 | 0 |
| 6 | var | 1 | sınırsız | 10 | 0 | 184186 | 1559 [1508–1647] | 868 [920] | 789 | 1.79 [1.77–1.82] | 0 / 10 | 0 |
| 6 | var | 1 | 1024 MiB | 10 | 0 | 184186 | 1559 [1508–1647] | 865 [919] | 805 | 1.79 [1.77–1.82] | 0 / 10 | 0 |
| 6 | var | 2 | sınırsız | 10 | 0 | 184186 | 1709 [1658–1797] | 868 [920] | 793 | 1.96 [1.94–2.00] | 0 / 10 | 0 |
| 6 | var | 2 | 1024 MiB | 10 | 0 | 184186 | 1709 [1658–1797] | 868 [919] | 805 | 1.96 [1.94–1.99] | 0 / 10 | 0 |

- 7 çöküşün hepsi m=6, takvimsiz, 2 iş parçacığı, 1 GiB hücresinde. Tohumlar 41, 42, 43, 44, 45, 47, 49; çıkış kodu −6, stderr `std::bad_alloc`. Aynı hücrede sınırsız `VmPeak` en çok 1286 MiB.
- Okuma notu: `VmPeak` koşunun hangi aşamaya ulaştığına bağlıdır. Arama başlamadığında (takvimli m=6: 0/20) ikinci iş parçacığı yer ayırmaz. Bu yüzden takvimli m=6'da 1 ve 2 iş parçacığının tepesi aynı görünür.

### 3.2 Süre ve presolve denemeleri: 1 iş parçacığı, 1 GiB, koruma kapalı, 120 koşu

`t30_default`: 30 s (üretim varsayılanı `DEFAULT_CP_SAT_TIME_LIMIT`). `t10_probe0` / `t30_probe0`: 10 / 30 s, `cp_model_probing_level=0`, `symmetry_level=0`.

| deneme | m | takvim | n | rc≠0 | arama | iyileşme | `VmPeak` en çok | geçersiz |
|---|---|---|---|---|---|---|---|---|
| t10_probe0 | 3 | yok | 10 | 0 | 10 | 4 | 618 | 0 |
| t10_probe0 | 3 | var | 10 | 0 | 10 | 0 | 600 | 0 |
| t10_probe0 | 6 | yok | 10 | 0 | 10 | 0 | 937 | 0 |
| t10_probe0 | 6 | var | 10 | 0 | 10 | 0 | 934 | 0 |
| t30_default | 3 | yok | 10 | 0 | 10 | 4 | 597 | 0 |
| t30_default | 3 | var | 10 | 0 | 10 | 0 | 608 | 0 |
| t30_default | 6 | yok | 10 | 0 | 10 | 0 | 929 | 0 |
| t30_default | 6 | var | 10 | 0 | 10 | 0 | 943 | 0 |
| t30_probe0 | 3 | yok | 10 | 0 | 10 | 4 | 618 | 0 |
| t30_probe0 | 3 | var | 10 | 0 | 10 | 1 | 603 | 0 |
| t30_probe0 | 6 | yok | 10 | 0 | 10 | 0 | 938 | 0 |
| t30_probe0 | 6 | var | 10 | 0 | 10 | 0 | 956 | 0 |

Çözücü günlüğü iki örnekte açıldı (tohum 41, 10 s, 1 iş parçacığı):

- m=3 takvimsiz: presolve ve model yükleme 8,1 s sürdü. Sıcak başlangıç çözümü 8,12 s'de alındı, arama 10,0 s'de başladı.
- m=6 takvimli: model presolve'dan sonra 182 625 değişken ve 342 928 kısıt içeriyordu. Günlük «Stopped after presolve» diye bitti, arama hiç başlamadı. Zamanın büyük kısmı `Probe` (her geçişte 2,1–2,4 s) ve `PresolveToFixPoint` adımlarında geçti.

### 3.3 Tepe bellek neyi izliyor: 1 iş parçacıklı koşular, 200 koşu

Değişken ve kısıt sayısı tepeyi açıklamıyor. Takvimsiz m=3 ve m=6 modelleri neredeyse aynı büyüklükte, ama tepeleri çok farklı. Takvimli m=6 modeli ise 4 kat değişkenle takvimsiz m=6 ile aynı tepeye çıkıyor:

| hücre | değişken | kısıt | 1 iş p. `VmPeak` en çok (MiB) |
|---|---|---|---|
| m=3, takvimsiz | 41 856 | 80 560 | 618 |
| m=6, takvimsiz | 44 945 | 85 351 | 938 |
| m=3, takvimli | 105 698 | 211 654 | 608 |
| m=6, takvimli | 184 186 | 344 810 | 956 |

Değişken ve kısıt sayıları tohum 41–50 ortancasıdır.

Tepeyi izleyen büyüklük, ortak uygun makinesi olan sıralı operasyon çifti sayısıdır:

S = Σ_(i≠j) |uygun(i) ∩ uygun(j)| = Σ_m k_m (k_m − 1), burada k_m = makine m'de uygun operasyon sayısı.

| m | takvim | S en az–en çok | `VmPeak` en çok (MiB) | yeni tahmin en az–en çok (MiB) |
|---|---|---|---|---|
| 3 | yok | 68566–79612 | 618 | 621–670 |
| 3 | var | 75440–82028 | 608 | 652–680 |
| 6 | yok | 142034–159826 | 938 | 944–1022 |
| 6 | var | 147484–165614 | 956 | 968–1048 |

- Tüm noktalar, eğim 4,5 KiB/çift ile 268 MiB taban altında kalıyor. Kodda taban 320 MiB alındı (~50 MiB pay).
- Yeni tahminin gerçeğe en küçük oranı 1,06'dır (m=6 takvimli, 30 s, 956 MiB).
- **Veri boşluğu:** 82k–142k arasında hiç ölçüm yok. 870 MiB bütçesinin S tahminiyle kabul eşiği (S < ~125k) tam bu boşlukta kalıyor.
- **S tek başına yeterli değil.** Koordinatör incelemesi (#463) bu hücrelerin dışında S'nin tepeyi sınırlamadığını gösterdi: tohum 41, 1 örnek/hücre.
  - n=150, m=2, takvimli: tahmin 852 MiB, ölçülen `VmPeak` 923 MiB (oran 0,92).
  - n=100, m=4, takvimsiz: 731 MiB. Bu, yukarıdaki zarfın (o noktada 704 MiB) üstünde.
  - Bu yüzden ikinci kapı ölçülen bölgeyle sınırlandı (§5).

### 3.4 Düzeltilmiş koruma açık: 1 GiB, 2 iş parçacığı istendi (R4 ayarı), 10 s, 40 koşu

| m | takvim | n | çöküş | `VmPeak` ortanca [en çok] | arama / plan | iyileşme |
|---|---|---|---|---|---|---|
| 3 | yok | 10 | 0 | 582 [598] | 10 / 0 | 0 |
| 3 | var | 10 | 0 | 569 [594] | 5 / 5 | 0 |
| 6 | yok | 10 | 0 | 162 [163] | 0 / 10 | 0 |
| 6 | var | 10 | 0 | 340 [353] | 0 / 10 | 0 |

- m=3 hücrelerinde aramalar 1 iş parçacığıyla koştu. Takvimli m=3'te 5 örnek 10 s içinde presolve'u bitiremedi ve `CP_SAT_NO_SOLUTION_IN_TIME_LIMIT` geri dönüşüne düştü; sessiz çökme olmadı.
- m=6 hücreleri `MODEL_SIZE_LIMIT` geri dönüşünde kaldı. Çözücü koşmadığı için `VmPeak` düşüktür.
- Bu ölçüm bölge sınırı eklenmeden önceki kodla koştu. Bu 40 örneğin tümü yeni bölgenin içindedir (m=3: S, operasyon ve değişken sınırları içinde) ya da m=6 olduğu için dışındadır. Bu yüzden yeni kodla kararlar aynı kalır.

### 3.5 Bölge ölçümü (#463 REWORK): koruma açık, 1 GiB, 2 iş parçacığı istendi, 30 s, 60 koşu

Koşu üretim yolunda, bölge sınırlı kodla yapıldı. Hücreler: m=3, hazırlık, rota=2, n ∈ {94, 96, 100}, takvim yok/var, tohum 41–50. «Kabul» satırları ikinci kapının kabul ettiği örneklerdir.

| n | takvim | koşu | çöküş | bölgede / kabul | S en az–en çok (kabul) | değişken en çok (kabul) | `VmPeak` en çok (kabul) | tahmin/gerçek en küçük (kabul) | arama / plan (kabul) | bölge dışı nedenleri |
|---|---|---|---|---|---|---|---|---|---|---|
| 94 | yok | 10 | 0 | 3 / 3 | 69234–70126 | 37571 | 547 | 1.15 | 3 / 0 | SHARED_MACHINE_PAIRS 7 |
| 94 | var | 10 | 0 | 3 / 3 | 68006–68870 | 93719 | 534 | 1.16 | 3 / 0 | SHARED_MACHINE_PAIRS 7 |
| 96 | yok | 10 | 0 | 9 / 9 | 68918–76146 | 39073 | 576 | 1.14 | 9 / 0 | SHARED_MACHINE_PAIRS 1 |
| 96 | var | 10 | 0 | 8 / 8 | 68912–76704 | 104672 | 577 | 1.14 | 8 / 0 | SHARED_MACHINE_PAIRS 2 |
| 100 | yok | 10 | 0 | 10 / 10 | 68566–79612 | 42375 | 598 | 1.12 | 10 / 0 | – |
| 100 | var | 10 | 0 | 10 / 10 | 75440–82028 | 111075 | 613 | 1.11 | 10 / 0 | – |

- Kabul edilen 43 koşunun tümü bir iş parçacığıyla aramaya girdi (`worker_downgrade` = `{"requested": 2, "used": 1}`). Çöküş yok.
- Kabul edilen her hücrede en küçük tahmin/gerçek oranı ≥ 1,11.
- Bölge dışı kalan 17 koşu `MODEL_SIZE_LIMIT` ile planı döndürdü.
- Bölge taraması (`analyze_460_model_size.py`, model kurmadan): n ∈ {50, 100, 150, 200} × m ∈ {2, 3, 4, 6, 8, 12} × takvim yok/var, tohum 41–50. Bölgeye yalnız **n=100, m=3** hücreleri giriyor (10/10).
  - Koordinatörün sorun bulduğu tüm hücreler artık bölge dışı: n=150 m=2, n=100 m=4, n=100 m=2, n=50 m=12.

## 4. Teşhis

1. **Tahmin bu sınıfta muhafazakâr, ama 2 iş parçacığı için koruma haklı.**
   - Değişken sayısına dayalı tahmin, 1 iş parçacığında gerçek tepenin 1,2–2,4 katı. m=3 hücrelerinde ~2 kat, takvimli m=6'da ~1,8 kat.
   - Buna karşılık m=6 takvimsiz, 2 iş parçacığı, 1 GiB hücresinde koruma kapatılınca 10 örnekten 7'si `std::bad_alloc` ile çöktü. Bu hücrede korumanın engellemesi doğru.
   - Kötü olan, tahminin büyüklüğü değil biçimi: değişken sayısı makine sayısıyla büyüyen bellek kullanımını yakalamıyor (§3.3).
2. **1 iş parçacığı her hücrede çökmeden koşuyor**: 0/200 çöküş (160'ı 1 GiB altında).
   - m=3 tepeleri ≤ 618 MiB, bütçenin (870,4 MiB) rahatça altında.
   - m=6 tepeleri 917–956 MiB. Bu değerler bütçenin üstünde ve 1 GiB'in %90–93'ü kadar. Marj ince.
3. **Bellek tek engel değil, süre de bir engel.**
   - R4 ayarında (10 s) koruma kapalıyken bile arama yalnız 1/160 koşuda planı iyileştirdi. 10 s'nin büyük kısmı presolve ve model yüklemesine gidiyor; takvimli m=6'da arama hiç başlamıyor.
   - Üretim varsayılanı 30 s'de aramalar 40/40 başladı. İyileşme yalnız takvimsiz m=3'te görüldü (4/10).
   - Hafif presolve ayarı (`cp_model_probing_level=0`, `symmetry_level=0`) 10 s'de 30 s'nin sonucunu verdi.
   - Bu sayılar betimleyicidir: tohum 41–50 ayar verisidir ve bir iddiayı desteklemez.

## 5. Yapılan değişiklik (en küçük doğru düzeltme)

`qit_solver/scheduling.py` dosyasına rota + hazırlık modelleri için **tek iş parçacıklı ikinci boyut kontrolü** eklendi:

- Mevcut değişken tahmini (`cp_sat_model_size_check`) değişmedi ve ilk kapı olarak kaldı. Onun kabul ettiği her model eskisi gibi koşar.
- Tahmin bütçeyi aşarsa ve model hem çok operasyonlu hem hazırlık süreliyse, `cp_sat_route_setup_single_worker_check` hesaplanır: 320 MiB + 4,5 KiB × S, aynı bütçeye (0,85 × `RLIMIT_AS`) karşı.
- İkinci kapı yalnız **ölçülen bölgede** kabul eder. Bölge `route_setup_calibrated_region` ile koddadır:

  | sınır | değer | kaynak |
  |---|---|---|
  | makine sayısı | tam 3 | kabul edilen ölçülen hücrelerin hepsi m=3 |
  | operasyon sayısı | ≤ 200 | n=100, rota=2 |
  | S | 68 000 – 82 100 | ölçülen m=3 aralığı 68 006 – 82 028 |
  | değişken sayısı | ≤ 42 400 (takvimsiz) / ≤ 111 100 (takvimli) | ölçülen en çok 42 375 / 111 075 |

  Bölge dışındaki her model, bütçe ikinci tahmini kabul etse bile eskisi gibi `MODEL_SIZE_LIMIT` ile planı döndürür. Hangi sınırın aşıldığı kanıta yazılır: `model_size_check.route_setup_single_worker.outside_calibrated_region` = `MACHINE_COUNT` | `OPERATION_COUNT` | `SHARED_MACHINE_PAIRS` | `VARIABLE_COUNT`.
- **Bölgede ve sığarsa:** CP-SAT bir iş parçacığıyla koşar; `min_tardy_jobs` iki aşamasının ikisi de bir iş parçacığı kullanır. Kanıta `model_size_check.route_setup_single_worker` yazılır; `worker_count` 1 olur.
  - İstenen iş parçacığı 1'den fazlaysa ayrıca `worker_downgrade` = `{"requested": N, "used": 1}` yazılır.
  - İstenen zaten 1 ise `worker_downgrade` yazılmaz.
- **Sığmazsa ya da bölge dışındaysa:** davranış değişmez. Doğrulanmış sıcak başlangıç planı `MODEL_SIZE_LIMIT` ile döner, sessiz çökme olmaz.
- Diğer model sınıfları ikinci kontrole girmez: tek operasyonlu, hazırlıksız ve rotasız modeller.
- Bölge tarama ızgarasında (§3.5) yalnız n=100, m=3 hücreleri bölgeye giriyor. 82k–142k boşluğundaki modeller (ör. n=100, m=4) ve S < 68k modeller (ör. n=100, m=2) bölge dışıdır.
- **Değişmeyenler:** `RLIMIT_AS` 1 GiB tavanı, `MemoryMax`, `DEC-0035`, `CP_SAT_VM_SAFETY_FRACTION` (0,85), varsayılan iş parçacığı sayıları ve çözücü parametreleri. Hafif presolve ayarı uygulanmadı.
- Beklenen etki (R4 tohumlarında ölçülmedi, sınıf düzeyinde öngörü):
  - R4'ün 40 `MODEL_SIZE_LIMIT` örneğinden m=3'tekiler (20) bölge sınırları içinde kalırsa 1 iş parçacığıyla aramaya girer.
  - m=6'dakiler (20) geri dönüşte kalır.
  - 10 s'de bunun geciken iş sayısına etkisi §3.4'te ayar tohumlarında 0/40'tır.

## 6. Sınırlar

- Yalnız sentetik veri ve yalnız n=100, rota=2, hazırlık süreli dört hücre. Gerçek şirket verisinde bu hücrelerin sıklığı bilinmiyor (#380).
- Katsayılar 41–50 tohumlarında ölçülen 200 koşunun üst zarfıdır. Tüm ölçümlerde en kötü tahmin/gerçek oranı 1,06'dır (m=6; bölge dışı).
- Kabul edilen bölgede oran ≥ 1,08 (§3.3) ve üretim yolunda ≥ 1,11 (§3.5). Mutlak marj 1 GiB'e karşı ≥ 400 MiB.
- Bölge, R4 üreticisinin yapısına (uygunluk olasılığı 0,8, iki operasyonlu rota) göre ölçüldü. Gerçek veride aynı sınırlar içindeki farklı bir yapı (ör. başka bir uygunluk deseni) ölçülmedi.
- Yerel makine, OR-Tools 9.15.6755. Başka bir OR-Tools sürümü veya glibc arena ayarı tepeyi değiştirebilir (#448: `MALLOC_ARENA_MAX`).
- «Arama / plan» sayıları CPU yüküne ve süreye duyarlıdır. Ölçümlerin bir kısmı başka yükle aynı anda koştu.

## 7. Sahip kararı gerektiren açık noktalar (yalnız öneri)

1. **m=6 hücreleri:** 1 iş parçacığının gerçek tepesi 1 GiB'in %90–93'ü. Bu hücrelerde CP-SAT ancak şunlardan biriyle koşabilir:
   - `RLIMIT_AS` artışı (K1 / `DEC-0035` / `MemoryMax`), ya da
   - modelin küçültülmesi (takvimli dalın makine başına `AddCircuit` yapısını takvimsiz daldaki gibi tek `AddMultipleCircuit` yapısına taşımak; ayrı kod işi), ya da
   - güvenlik payının 0,85'ten yükseltilmesi (önerilmez: marj %7–10'a düşer).
2. **Süre:** R4 ayarı olan 10 s, bu boyutta presolve için yetersiz. Üretim varsayılanı 30 s'dir. Hafif presolve ayarı 10 s'de 30 s'nin sonucunu verdi.
   - Ayarın başka sınıflardaki arama kalitesine etkisi ölçülmedi. Bu yüzden şu an karar değil, ölçüm önerisidir: önce diğer R4 sınıflarında ölçülmeli.
   - Üretim varsayılanını ya da çözücü parametrelerini değiştirmek ürün davranışını değiştirir; o aşamada sahip kararı gerekir.
3. **Bölgeyi genişletmek** (m=2/4, n > 100) yeni hücrelerin ölçülmesini ve yeniden kalibrasyonu ister. Takvim veya n terimi gerekiyor (§3.3). Öncelik sahibindir.

## 8. Sonraki adım

Bu belge bir **iyileşme iddiası kurmaz**. CP-SAT'ın bu sınıfta kazanç sağladığı iddiası ancak ayrı ve ön kayıtlı bir koşuyla yapılabilir.

Bu koşu #460'ın kendi şartıdır: «Herhangi bir değişiklik yeni tohumlarla ön kayıtlı bir ölçüm ister.» #460 kapanmadan ve bu sınıf için herhangi bir iddiadan önce **zorunludur**; sahibe kalan yalnız zamanlaması ve önceliğidir. Bu PR #460'ı kapatmaz. Koşu şu koşulları taşımalı:

- yeni tohumlar (≥ 51);
- protokol bu PR'dan sonra mühürlenir;
- süre sınırı ve iş parçacığı sayısı önceden yazılır;
- ölçüt kural planına karşı geciken iş sayısıdır.

Koşu, kabul bölgesini (§5) olduğu gibi kullanmalıdır.
