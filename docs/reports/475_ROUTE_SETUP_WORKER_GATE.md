# #475 — Rota + hazırlık modellerinde çok iş parçacıklı bellek kapısı

**Durum:** teşhis ve ayar ölçümü, ön kayıtlı deney değil. **Kanıt etiketi:** `synthetic` / `AGENT_REPORTED`. Ölçümler yerel makinede koştu (20 çekirdek), sunucu ölçümü değildir.
**Taban:** `origin/main` `0e54653`, OR-Tools 9.15.6755.
**Tohumlar:** yalnız **41–50** (ayar verisi). 1–40 kullanılmadı (betik reddeder); ≥ 51 gelecekteki ön kayıtlı koşuya ayrılmıştır.
**Betik:** `scripts/measure_460_model_size.py` (değişmedi), `/usr/bin/flock /home/vest/.cache/qit-bench.lock` altında.
**Ham kayıt** (`reports/475_route_setup_worker_gate/`):

| dosya | satır | SHA-256 |
|---|---|---|
| `peaks_unlimited.jsonl` | 120 | `040229ae87a38e3b5d65cd6cb87d218187bc0f262f7dd9711c458d503554d7ae` |
| `acceptance_guard_on.jsonl` | 40 | `9962ed351712024bc4164deca57d9f33376bfd8002fccaca6aed7bcac7723b72` |

**İyileşme iddiası yoktur.** Bu belge bellek ölçümüdür. Değişiklik bazı modellerde 2 yerine 1 iş parçacığıyla arar; bunun çözüm kalitesine etkisi ölçülmedi ve iddia edilmez. Böyle bir iddia ≥ 51 tohumlu ön kayıtlı koşu ister.

## 1. Sorun

İlk boyut kapısı (`cp_sat_model_size_check`) tahmini `60 + 150 × iş p. + k × değişken` MiB olarak hesaplar ve `RLIMIT_AS` 1 GiB × 0,85 = 870,4 MiB bütçeyle karşılaştırır. Rota + hazırlık modellerinde ikinci iş parçacığı tepeyi 150 MiB değil, yaklaşık iki katına çıkarıyor. Bu yüzden ilk kapıyı 2 iş parçacığıyla geçen bazı modeller 1 GiB'te `std::bad_alloc` ile çöküyor ya da `CP_SAT_MEMORY_ERROR` ile plana dönüyordu (#475 kanıtı, PR #472 incelemesi).

## 2. Ölçüm: sınırsız tepe, 1 ve 2 iş parçacığı

R4 üreticisi, hazırlık süreli, rota=2, `min_tardy_jobs`, 30 s, `RLIMIT_AS` yok (koruma kendiliğinden kapalı), 120 koşu, 0 çöküş. Izgara tohum 41; #475'in dört hücresi tohum 41–50. «İlk kapı» ve «1 iş p. tahmini» 1 GiB'e göre hesaplanmıştır (MiB).

| n | m | takvim | tohum | S | ilk kapı (2 iş p.) | 1 iş p. tahmini | VmPeak 1 iş p. | VmPeak 2 iş p. | 2 iş p./1 iş p. | yeni karar (1 GiB, 2 iş p. istenir) |
|---|---|---|---|---|---|---|---|---|---|---|
| 30 | 2 | yok | 41 | 4736 | 441 | 291 | 138 | 267 | 1.93 | 2 iş p. |
| 30 | 2 | var | 41 | 4520 | 416 | 266 | 148 | 336 | 2.27 | 2 iş p. |
| 30 | 4 | yok | 41 | 9520 | 452 | 302 | 150 | 339 | 2.25 | 2 iş p. |
| 30 | 4 | var | 41 | 9614 | 458 | 308 | 158 | 433 | 2.74 | 2 iş p. |
| 30 | 8 | yok | 41 | 20090 | 469 | 319 | 170 | 449 | 2.64 | 2 iş p. |
| 30 | 8 | var | 41 | 19506 | 542 | 392 | 181 | 467 | 2.57 | 2 iş p. |
| 30 | 12 | yok | 41 | 26032 | 481 | 331 | 175 | 464 | 2.64 | 2 iş p. |
| 30 | 12 | var | 41 | 25926 | 597 | 447 | 188 | 497 | 2.64 | 1 iş p. |
| 50 | 2 | yok | 41 | 13284 | 567 | 417 | 193 | 428 | 2.22 | 2 iş p. |
| 50 | 2 | var | 41 | 14490 | 523 | 373 | 225 | 547 | 2.44 | 2 iş p. |
| 50 | 4 | yok | 41 | 24858 | 587 | 437 | 206 | 492 | 2.39 | 1 iş p. |
| 50 | 4 | var | 41 | 23920 | 599 | 449 | 240 | 653 | 2.72 | 1 iş p. |
| 50 | 8 | yok | 41 | 54100 | 619 | 469 | 280 | 638 | 2.28 | 1 iş p. |
| **50** | **8** | **var** | 41–50 | 48446–53644 | 791–836 | 641–686 | 299–322 | 679–756 | 2.17–2.45 | 1 iş p. |
| 50 | 12 | yok | 41 | 74564 | 641 | 491 | 348 | 718 | 2.06 | 1 iş p. |
| 50 | 12 | var | 41 | 77606 | 1022 | 872 | 352 | 791 | 2.25 | ilk kapı reddeder (#460 yolu) |
| 70 | 2 | yok | 41 | 26222 | 753 | 603 | 243 | 634 | 2.61 | 1 iş p. |
| 70 | 2 | var | 41 | 27390 | 673 | 523 | 336 | 783 | 2.33 | 1 iş p. |
| 70 | 4 | yok | 41 | 50186 | 789 | 639 | 289 | 746 | 2.58 | 1 iş p. |
| **70** | **4** | **var** | 41–50 | 48284–54534 | 818–875 | 668–725 | 356–380 | 779–824 | 2.15–2.23 | 1 iş p.; ilk kapıyı aşan tohumda (46) #460 yolu |
| **70** | **8** | **yok** | 41–50 | 95856–106046 | 828–831 | 678–681 | 425–446 | 831–933 | 1.93–2.14 | 1 iş p. |
| 70 | 8 | var | 41 | 104868 | 1265 | 1115 | 523 | 1061 | 2.03 | ilk kapı reddeder (#460 yolu) |
| **70** | **12** | **yok** | 41–50 | 144444–154534 | 862–866 | 712–716 | 509–586 | 894–1111 | 1.73–1.92 | 1 iş p. |
| 70 | 12 | var | 41 | 147686 | 1600 | 1450 | 576 | 1172 | 2.04 | ilk kapı reddeder (#460 yolu) |

Kalın satırlar #475'in dört hücresidir.

- İkinci iş parçacığı tepeyi **1,73–2,74 kat** artırıyor; ilk kapı ona yalnız 150 MiB ayırıyor. n=70 m=12 takvimsiz 2 iş parçacıklı tepe 894–1111 MiB, yani 1 GiB'i aşıyor (#475'teki çöküşler).
- 1 iş parçacığında ilk kapının kendi tahmini (`60 + 150 + k × değişken`) her noktada tepeyi karşılıyor: **tahmin/gerçek ≥ 1,219** (en küçük n=70 m=12 takvimsiz, tohum 42: 714,9 / 586).

## 3. Tasarım ve gerekçe

Seçilen kural (`qit_solver/scheduling.py`, `cp_sat_route_setup_multi_worker_check`):

> Rota + hazırlık modeli ilk kapıyı w > 1 iş parçacığıyla geçerse, her iş parçacığına 1 iş parçacıklı ilk kapı tahminin tamamı yüklenir: tahmin = w × (60 + 150 + k × değişken). Bu bütçeyi aşarsa CP-SAT 1 iş parçacığıyla koşar (`worker_downgrade`, `route_setup_multi_worker.exceeds = true`). Aşmazsa istenen iş parçacığı sayısı korunur.

- 1 iş parçacığına inildiğinde kullanılan tahmin, az önce geçen tahminden küçüktür ve ölçülen her 1 iş parçacıklı tepeyi ≥ 1,219 katla karşılamıştır.
- Kuralın 2 iş parçacığı bıraktığı 9 ızgara noktasında 2 × tahmin ≥ **1,362** × 2 iş parçacıklı tepe (en küçük n=50 m=2 takvimli: 745 / 547).
- İlk kapının **reddettiği** modeller değişmeden #460 yoluna (S tabanlı tek iş parçacıklı ikinci kapı, ölçülmüş bölge, aksi halde `MODEL_SIZE_LIMIT`) gider. #460'ın üretim yolu kaydındaki 120 koşunun (`reports/460_model_size_limit/shrink_region_guard_on.jsonl`) hepsinde ilk kapı reddetmişti; yeni dal o hücrelerde hiç devreye girmez.
- Değerlendirilen seçenek: S tabanlı bir 2 iş parçacıklı tahmini kalibre etmek. Izgarada 2 iş p./1 iş p. oranı geniş (1,73–2,74) ve S ile düzgün ilerlemiyor; daha fazla ölçüm ve yeni bir bölge tanımı ister. Seçilen kural yeni katsayı eklemez, mevcut ölçülmüş tahmini kullanır.
- Değişmeyenler: `RLIMIT_AS` 1 GiB, `MemoryMax`, `DEC-0035`, 0,85 payı, varsayılan iş parçacığı sayıları (takvimsiz 2, takvimli 1), süre sınırı, çözücü parametreleri ve diğer model sınıfları (rota yok ya da hazırlık yok).

**Sınırlar:** yalnız w = 2 ölçüldü; w > 2 istenirse aynı kural uygulanır ama ölçülmedi. Ölçülen bölge R4 üreticisi, n ≤ 70 (≤ 140 operasyon), m ≤ 12, makineden bağımsız hazırlık. Gerçek veride bu hücrelerin sıklığı bilinmiyor (#380).

## 4. Kabul ölçümü: üretim yolu, koruma açık

`RLIMIT_AS` 1 GiB, 2 iş parçacığı istendi, 30 s, `--guard on`, tohum 41–50, 40 koşu. «Kullanılan tahmin» koşunun gerçekten kullandığı iş parçacığı sayısına göre tahmindir.

| n | m | takvim | koşu | çöküş | `CP_SAT_MEMORY_ERROR` | arama | `MODEL_SIZE_LIMIT` | 1 iş p.'e iniş | kullanılan iş p. | kullanılan tahmin (MiB) | `VmPeak` (MiB) | tahmin/gerçek en küçük |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 8 | var | 10 | 0 | 0 | 10 | 0 | 10 | 1 | 641–686 | 300–321 | 2.076 |
| 70 | 4 | var | 10 | 0 | 0 | 9 | 1 | 9 | 1 | 668–711 | 354–380 | 1.864 |
| 70 | 8 | yok | 10 | 0 | 0 | 10 | 0 | 10 | 1 | 678–681 | 423–446 | 1.527 |
| 70 | 12 | yok | 10 | 0 | 0 | 10 | 0 | 10 | 1 | 712–716 | 509–586 | 1.219 |

- **0 çöküş, 0 `CP_SAT_MEMORY_ERROR`.** 39 koşu bütçe içinde 1 iş parçacığıyla aradı; n=70 m=4 takvimli tohum 46 ilk kapıyı aştı (875,2 > 870,4) ve m=4 #460 bölgesinde olmadığı için `MODEL_SIZE_LIMIT` ile doğrulanmış planı döndürdü (önceki davranışla aynı).
- Kabul edilen her noktada tahmin/gerçek ≥ 1,219 (ölçüt ≥ 1,05). 40 koşunun hepsi `VALID`.
- Tahmin ve ölçüm aynı tohumlardan (41–50) geldiği için bu bir genelleme kanıtı değil, ayar verisidir.
