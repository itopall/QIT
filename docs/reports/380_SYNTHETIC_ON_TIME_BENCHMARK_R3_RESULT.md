# #380 / #430 — Sentetik Zamanında Teslim Karşılaştırması, R3: Sonuç ve İddia Denetimi

- **Ön kayıt:** `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R3_PROTOCOL.md` (PR #443, `main` `c8a1328`). Koşudan sonra değişmedi.
- **Evidence label:** `synthetic / open loop / pre-registered`. **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.**
- **Koşu:** 2026-12-13, 15:59–17:34 UTC (5662 s), `main` `c8a1328`, OR-Tools 9.15.6755, Python 3.10.12, i7-13650HX (20 CPU), `RLIMIT_AS` 512 MiB, 10 s, **2 iş parçacığı**, `flock` altında. Başlangıç denetimi `PASSED`.
- **K5 (çalıştırma onayı):** proje sahibi 2026-12-13'te sohbette "K5 onaylıyorum" dedi; K1–K4 aynı gün, ön kayıt PR'ından önce onaylanmıştı. Bu satırı Claude yazdı.
- **Durum etiketi:** `AGENT_REPORTED`. Merge ve kabul insan operatördedir.
- **Ham kanıt:** `reports/380_synthetic_on_time_r3/` — `results.jsonl` (SHA-256 `76552564…eddca`), `results.manifest.jsonl` (`dcdd31dc…246d0`), `summary.json` (`4909a22a…b1059`), `run.log` (`274848bd…b901e26`).

## 1. Sonuç

360 örnek, 1440 kol koşusu kayıtlıdır (EDD 360/360 ve SPT 360/360 `OK`; sıcak CP-SAT 354 `OK` + 6 `FAILED`; soğuk CP-SAT 333 `OK` + 27 `FAILED`). Başarısız CP-SAT kolu `r = 0` sayıldı (§6; örnek dışlanmadı).

| Karşılaştırma | Ortalama fark (puan) | %98,33 Bonferroni aralığı | Karar | Büyüklük etiketi |
|---|---|---|---|---|
| C1: sıcak CP-SAT − EDD | +20,79 | [19,30; 22,13] | alt sınır > 0 | pratik eşiğin (5 puan) üstünde |
| C2: sıcak CP-SAT − SPT | +13,97 | [12,50; 15,22] | alt sınır > 0 | pratik eşiğin üstünde |
| C3: sıcak − soğuk CP-SAT | +6,35 | [4,96; 7,62] | alt sınır > 0 | pozitif ama pratik eşiğin altında (alt sınır 4,96 < 5; ortalama 6,35) |

- **H1 `SUPPORTED`** (C1 ve C2). **H2 `SUPPORTED`** (C3), büyüklük etiketi "pozitif ama 5 puanlık pratik eşiğin altında".
- Ortalama zamanında teslim oranı: sıcak CP-SAT 0,830; soğuk 0,767; EDD 0,623; SPT 0,691.

## 2. Ön kayıtlı denetimler

- **Düzeltme başarısızlığı sayımı (beklenti 0):** **6 örnek** — hepsi `n=100, m=6, hazırlık var` hücrelerinde (tf 0,2: 3; tf 0,4: 2; tf 0,6: 1). Hepsinde sıcak CP-SAT çözüm vermedi (`WORKER_EXIT_-6`); kimlikler `summary.json` → `checks.fix_failures`. `hint_problems` boş: ipucu verilen her koşuda `warm_start.status == APPLIED` ve ipucu tam.
- **İyileştirme payı:** sıcak CP-SAT iki kuralın iyisinden kesin olarak 338/360 örnekte iyi.

## 3. Sapma ve bulgu: `std::bad_alloc` (512 MiB `RLIMIT_AS`, 2 iş parçacığı)

Beklenmeyen bir bulgudur ve ön kayıtlı beklentiyi (0 çökme) bozar.

- Çöken 33 CP-SAT kol koşusunun hepsinde `n=100, m=6, hazırlık var` hücreleri: **sıcak 6/30, soğuk 27/30**; diğer 35 hücrede çökme yok. Çıkış kodu −6; stderr: `terminate called after throwing an instance of 'std::bad_alloc'`.
- Neden (**hipotez, ölçülmedi**): 512 MiB `RLIMIT_AS` sınırı bu hücrelerde 2 iş parçacıklı çözücü belleğine yetmiyor; sıcak kolun daha az çökme nedeni bilinmiyor. #436'daki "512 MiB altında çökme yok (en yüksek RSS 422 MB)" ölçümü (3+3 örnek, `tf=0.6`) bu 60 örneklik hücrede **genellenemedi**.
- Etki: C1–C3'te bu örnekler `r = 0` (CP-SAT kolu) sayıldı; yön ve aralıklar bu kuralla hesaplandı. Çöküşsüz örneklerle yapılacak bir duyarlılık analizi **ön kayıtlı değildir** ve yapılmadı.
- **Üretim anlamı (kanıt değil, gözlem):** varsayılan 2 iş parçacığı ve 512 MiB bellek tavanı birlikte, büyük hazırlık süreli problemlerde çözücü sürecini düşürebilir. Karar K1/K4 (boyutlandırma) ve #430'dadır.

## 4. İddia denetimi

| İddia | Durum |
|---|---|
| H1: sıcak CP-SAT, EDD'den ve SPT'den yüksek zamanında teslim oranı verir (360 sentetik örnek, 10 s, 2 iş parçacığı) | **Desteklenir**, eşzamanlı %95 aralık alt sınırı > 0; 6 örnekte çökme `r = 0` sayıldı |
| H2: sıcak başlangıç soğuğa göre daha yüksektir | **Desteklenir**; etki 5 puanlık pratik eşiğin altında etiketlenir (alt sınır 4,96); çökme farkının (27 soğuk, 6 sıcak) etkiyi büyüttüğü **bilinir**, boyutu ölçülmedi |
| "Gerçek şirkette X puan kazandırır" | **Yapılamaz**: yalnız sentetik veri |
| Takvimli ve çok operasyonlu sıcak başlangıç (#438, #440) | **Bu koşuda sınanmadı**; üreteç bunları üretmez |
| R2'ye göre iyileşme | **Yapılamaz**: farklı örnekler ve farklı iş parçacığı sayısı |
| Tekrarlanabilirlik | Yok: 2 iş parçacıklı koşular tekrarlanamaz (#436) |

Betimleyici notlar (iddia desteklemez): sıcak CP-SAT'ın makespan'i EDD'den ortalama +56,6, SPT'den +46,0 yüksek; geciken iş sayısı ortalaması sıcak 8,76, soğuk 9,59, EDD 20,32, SPT 16,46; hazırlıksız 180 örnekte sıcak 0,851, soğuk 0,846; hazırlıklı 180 örnekte sıcak 0,810, soğuk 0,688. Yük (1 dk) koşu başında ortalama 4,18, en çok 10,38; yük sınırı koşul değildi, etkisi `UNKNOWN`.

## 5. Açıklar

- `std::bad_alloc` çöküşünün bellek eşiği ve iş parçacığı sayısıyla ilişkisi ölçülmedi.
- Takvimli ve çok operasyonlu modellerin kural tabanına göre durumu hâlâ bilinmiyor.
- #430 çözülmedi.
