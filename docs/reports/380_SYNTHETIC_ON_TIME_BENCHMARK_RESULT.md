# #380 — Sentetik Örneklerde Zamanında Teslim Karşılaştırması: Sonuç ve İddia Denetimi

- **Issue:** #380. Bu rapor #380'in gerçek veri ölçümü **değildir**; kabul ölçütlerinin hiçbirini karşılamaz.
- **Ön kayıt:** `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_PROTOCOL.md`, commit `86ef462` (koşucu kodundan ve koşudan önce).
- **Koşucu kodu:** commit `ff0effb` (`scripts/gen_380_synthetic_instances.py`, `scripts/run_380_synthetic_on_time.py`, `scripts/analyze_380_synthetic_on_time.py`). Koşu manifestindeki `git_head` bu SHA'dır.
- **Sınanan çözücü:** `origin/main` `cbc7f1a` üzerindeki `qit_solver/` (bu dalda değişmedi).
- **Koşu:** 2026-12-12 13:54:06–14:47:47 UTC, 3221 s, tek çağrı, kesinti ve devam yok.
- **Kanıt etiketi:** `synthetic` / `open` / ön kayıtlı.
- **İddia tavanı:** **yalnız sentetik veri; gerçek şirket değeri iddiası değildir.**

## 1. Sonuç

**Birincil iddia `NOT_SUPPORTED`.** 360 sentetik örnekte, 10 s sınırlı tek iş parçacıklı CP-SAT `min_tardy_jobs`, ortalama zamanında teslim oranında EDD'den de SPT'den de **düşük** kaldı. İki eşzamanlı aralığın üst sınırı bile 0'ın altındadır.

| Karşılaştırma | Ortalama fark (yüzde puanı) | Eşzamanlı %95 GA (her biri %97.5) | CP-SAT iyi / eşit / kötü | Karar |
|---|---|---|---|---|
| CP-SAT − EDD | −3.71 | [−4.54, −2.90] | 238 / 5 / 117 | desteklenmedi |
| CP-SAT − SPT | −10.22 | [−10.88, −9.57] | 240 / 0 / 120 | desteklenmedi |

Ortalama zamanında teslim oranı: EDD %62.88, SPT %69.40, CP-SAT %59.18 (iki başarısız CP-SAT koşusu ön kayıt gereği 0 sayıldı).

Farkların standart sapması 0.43 (EDD) ve 0.38 (SPT) çıktı; ön kayıttaki 0.15 varsayımı tutmadı. Dağılım iki tepelidir (§3): CP-SAT örneklerin üçte ikisinde iyi, üçte birinde çok kötüdür.

## 2. Koşu sayımı

360 örnek × 3 kol = 1080 kol koşusu; hepsi kayıtlı, dışlanan örnek yok.

| Kol | Başarılı | Başarısız |
|---|---|---|
| EDD | 360 | 0 |
| SPT | 360 | 0 |
| CP-SAT | 358 | 2 |

- CP-SAT başarısızlıkları: `n=100|m=6|tf=0.2|setup=1|seed=4` ve `n=100|m=6|tf=0.4|setup=1|seed=1`; ikisi de `TIMEOUT_UNKNOWN` (10 s içinde uygun çözüm yok).
- CP-SAT durumu (358 başarılı koşu): 97 `PROVEN_OPTIMAL`, 261 `FEASIBLE` (süre sınırı). Eşitlik bozucu aşaması 261 koşuda süre kalmadığı için çalışmadı (`NOT_RUN_TIME_LIMIT`), 63 koşuda kanıtlı en iyi, 34 koşuda `FEASIBLE`.
- Alt süreç çıkış kodu 360 örnekte 0; bellek sınırı (512 MiB `RLIMIT_AS`) hatası yok. 360 örnek özeti (`instance_sha256`) birbirinden farklı.
- Bütün çizelgeler `validate_scheduling_candidate` ile `VALID`; ölçütler doğrulayıcıdan alındı.

## 3. Hücre düzeyi (keşif amaçlı, iddia desteklemez)

Zamanında teslim oranı, hücre başına 10 örneğin ortalaması:

| n | m | TF | Hazırlık | EDD % | SPT % | CP-SAT % | CP-SAT kanıtlı en iyi (10 üzerinden) | CP-SAT başarısız | CP-SAT ort. süre (s) |
|---|---|---|---|---|---|---|---|---|---|
| 20 | 3 | 0.2 | yok | 89.5 | 84.0 | 98.0 | 10 | 0 | 3.3 |
| 20 | 3 | 0.2 | var | 90.5 | 81.5 | 99.0 | 8 | 0 | 5.4 |
| 20 | 3 | 0.4 | yok | 62.5 | 70.0 | 85.5 | 10 | 0 | 8.4 |
| 20 | 3 | 0.4 | var | 56.5 | 66.5 | 85.0 | 1 | 0 | 10.1 |
| 20 | 3 | 0.6 | yok | 33.0 | 51.5 | 70.0 | 10 | 0 | 6.9 |
| 20 | 3 | 0.6 | var | 27.0 | 52.0 | 71.0 | 3 | 0 | 10.1 |
| 20 | 6 | 0.2 | yok | 83.5 | 77.5 | 98.0 | 9 | 0 | 3.6 |
| 20 | 6 | 0.2 | var | 86.5 | 76.0 | 97.5 | 5 | 0 | 7.4 |
| 20 | 6 | 0.4 | yok | 49.5 | 64.0 | 83.5 | 9 | 0 | 7.9 |
| 20 | 6 | 0.4 | var | 58.0 | 62.5 | 84.0 | 1 | 0 | 10.1 |
| 20 | 6 | 0.6 | yok | 29.5 | 47.0 | 66.5 | 10 | 0 | 6.9 |
| 20 | 6 | 0.6 | var | 30.0 | 48.0 | 67.0 | 1 | 0 | 10.1 |
| 50 | 3 | 0.2 | yok | 95.2 | 85.4 | 99.0 | 5 | 0 | 5.2 |
| 50 | 3 | 0.2 | var | 98.0 | 84.4 | 32.8 | 0 | 0 | 10.2 |
| 50 | 3 | 0.4 | yok | 65.6 | 73.4 | 86.4 | 0 | 0 | 10.1 |
| 50 | 3 | 0.4 | var | 66.2 | 72.4 | 28.2 | 0 | 0 | 10.2 |
| 50 | 3 | 0.6 | yok | 29.2 | 56.2 | 72.4 | 0 | 0 | 10.1 |
| 50 | 3 | 0.6 | var | 28.8 | 55.4 | 23.0 | 0 | 0 | 10.2 |
| 50 | 6 | 0.2 | yok | 93.0 | 83.2 | 98.8 | 4 | 0 | 6.3 |
| 50 | 6 | 0.2 | var | 97.2 | 85.0 | 16.8 | 0 | 0 | 10.2 |
| 50 | 6 | 0.4 | yok | 66.2 | 71.0 | 86.2 | 0 | 0 | 10.1 |
| 50 | 6 | 0.4 | var | 65.6 | 68.8 | 6.2 | 0 | 0 | 10.2 |
| 50 | 6 | 0.6 | yok | 28.0 | 53.8 | 70.8 | 0 | 0 | 10.1 |
| 50 | 6 | 0.6 | var | 33.8 | 56.0 | 7.8 | 0 | 0 | 10.3 |
| 100 | 3 | 0.2 | yok | 98.6 | 87.9 | 99.5 | 6 | 0 | 5.0 |
| 100 | 3 | 0.2 | var | 98.8 | 86.3 | 0.0 | 0 | 0 | 10.4 |
| 100 | 3 | 0.4 | yok | 68.0 | 73.5 | 82.3 | 0 | 0 | 10.1 |
| 100 | 3 | 0.4 | var | 66.9 | 75.1 | 0.0 | 0 | 0 | 10.4 |
| 100 | 3 | 0.6 | yok | 32.5 | 57.6 | 65.4 | 0 | 0 | 10.1 |
| 100 | 3 | 0.6 | var | 35.2 | 58.5 | 0.0 | 0 | 0 | 10.4 |
| 100 | 6 | 0.2 | yok | 97.7 | 86.1 | 99.5 | 5 | 0 | 6.9 |
| 100 | 6 | 0.2 | var | 99.8 | 86.6 | 0.0 | 0 | 1 | 10.7 |
| 100 | 6 | 0.4 | yok | 69.2 | 74.8 | 84.5 | 0 | 0 | 10.1 |
| 100 | 6 | 0.4 | var | 69.3 | 73.2 | 0.0 | 0 | 1 | 10.7 |
| 100 | 6 | 0.6 | yok | 32.2 | 56.3 | 65.7 | 0 | 0 | 10.1 |
| 100 | 6 | 0.6 | var | 32.8 | 56.9 | 0.0 | 0 | 0 | 10.7 |

### 3.1 Ön kayıtta olmayan alt küme özeti (koşudan sonra seçildi)

Bu ayrım sonuç görüldükten sonra yapıldı; düzeltme uygulanmadı ve **hiçbir iddiayı desteklemez**. Yalnız bir sonraki ön kayıtlı çalışma için hipotez üretir.

| Alt küme | Örnek | EDD % | SPT % | CP-SAT % | CP-SAT, EDD'den / SPT'den kötü | CP-SAT'ta bütün işler gecikmiş |
|---|---|---|---|---|---|---|
| Hazırlık yok | 180 | 62.4 | 69.6 | 84.0 | 0 / 0 | 0 |
| Hazırlık var | 180 | 63.4 | 69.2 | 34.3 | 117 / 120 | 68 |
| Hazırlık var, n=20 | 60 | 58.1 | 64.4 | 83.9 | 0 / 0 | 0 |
| Hazırlık var, n=50 | 60 | 64.9 | 70.3 | 19.1 | 57 / 60 | 10 |
| Hazırlık var, n=100 | 60 | 67.1 | 72.8 | 0.0 | 60 / 60 | 58 |

Gözlem: hazırlık süresi olmayan 180 örneğin hepsinde CP-SAT iki tabandan da iyi veya eşittir (süre sınırına takılan `FEASIBLE` çözümler dahil). Hazırlık süresi olan örneklerde n=20'de aynı üstünlük görülür; n=50 ve n=100'de CP-SAT'ın 10 s içinde bulduğu çözüm kural tabanlarının çok gerisindedir ve n=100'de 60 örneğin 58'inde bütün işler gecikmiştir (kalan 2 örnekte çözüm bulunamadı).

**Neden:** `UNKNOWN`. Bu çalışma teşhis yapmadı. Sıraya bağlı hazırlık modelinin 10 s ve tek iş parçacığıyla ilk uygun çözümden öteye geçememesi olası bir açıklamadır, doğrulanmamıştır.

## 4. İkincil ölçütler (betimleyici, düzeltilmemiş, iddia desteklemez)

Ortalamalar; CP-SAT için 358 başarılı koşu. Eşleştirilmiş fark CP-SAT − taban, %95 düzeltilmemiş bootstrap aralığı.

| Ölçüt | EDD | SPT | CP-SAT | CP-SAT − EDD | CP-SAT − SPT |
|---|---|---|---|---|---|
| Geciken iş sayısı | 19.90 | 16.35 | 28.15 | +8.22 [7.85, 8.61] | +11.82 [11.53, 12.11] |
| Toplam gecikme | 1833.5 | 2181.0 | 11100.1 | +9260.0 [9005.9, 9515.1] | +8917.3 [8664.8, 9171.7] |
| Makespan | 425.0 | 435.6 | 711.3 | +286.9 [275.6, 298.8] | +276.3 [264.6, 288.4] |
| Çözüm süresi (s) | < 0.001 | < 0.001 | 8.85 | +8.85 [8.62, 9.07] | +8.85 [8.62, 9.07] |

- Kural tabanlarının en uzun koşusu 0.9 ms; CP-SAT ortancası 10.07 s, en uzunu 10.81 s. Süre bütçesi ön kayıtta belirtildiği gibi eşleşmemiştir.
- Süreler bu donanıma (13th Gen Intel Core i7-13650HX, 20 mantıksal çekirdek, Linux 6.8.0-149, Python 3.10.12, OR-Tools 9.15.6755) bağlıdır.

## 5. Sapma kaydı

| # | Sapma | Etki |
|---|---|---|
| 1 | Koşu sırasında makinede başka yük vardı: koşu öncesi 1 dakikalık yük ortalaması ortalama 4.98, en çok 11.70 (20 çekirdek). Koşu `flock` altındaydı, ama kilidi kullanmayan süreçler çalışıyordu. | CP-SAT süre sınırı duvar saatine bağlıdır; yük, `FEASIBLE` çözümlerin kalitesini düşürmüş olabilir. Büyüklüğü ölçülmedi (`UNKNOWN`). Hazırlık süresiz 180 örnekte CP-SAT'ın hiç geride kalmaması, hazırlıklı büyük örneklerdeki çöküşün yalnız yükle açıklanmasını zayıflatır; bu bir çıkarımdır, kanıt değil. |
| 2 | Koşu sürerken kullanıcı durum sordu; ilerleme için satır sayısı ve günlüğün son üç satırı (n=20 örnekleri) okundu. | Ara analiz yapılmadı, hiçbir karar veya ayar değişmedi, koşu kesilmedi. |
| 3 | §3.1'deki hazırlık var/yok ayrımı ön kayıtta yoktu. | Yalnız keşif amaçlı raporlandı; karar kuralına girmedi. |
| 4 | İkincil ölçütlerin bootstrap tohumu ön kayıtta yazmıyordu; her ölçüt için birincil analizle aynı tohum (380) kullanıldı. | Yalnız betimleyici aralıkları etkiler. |
| 5 | Manifest dosyası ön kayıtta adlandırılmamıştı: `results.manifest.jsonl`. | Yok. |

Örnek kümesi, kollar, süre sınırı, birincil ölçüt, aralık yöntemi, düzeltme ve karar kuralı ön kayıttaki gibi uygulandı. Geliştirme tohumlarıyla (9001–9003) yapılan duman denemeleri analize girmedi; bu denemelerde hazırlıklı büyük örneklerde CP-SAT'ın geride kaldığı görüldü ve ön kayıt buna rağmen değiştirilmedi.

## 6. İddia denetimi

| İddia cümlesi | Etiket | Karar |
|---|---|---|
| "360 sentetik örnekte 10 s sınırlı CP-SAT `min_tardy_jobs`, zamanında teslim oranında EDD ve SPT'den yüksektir." | synthetic / open / ön kayıtlı | `NOT_SUPPORTED` |
| "Bu 360 sentetik örnekte 10 s sınırlı CP-SAT `min_tardy_jobs`, ortalama zamanında teslim oranında EDD'den 3.7, SPT'den 10.2 yüzde puanı düşüktür (eşzamanlı %95 GA sırasıyla [−4.54, −2.90] ve [−10.88, −9.57])." | synthetic / open / ön kayıtlı | `SUPPORTED` (ön kayıtlı karşılaştırmanın ters yönü; yalnız bu üreteç, bu süre sınırı ve bu donanım için) |
| "Hazırlık süresi olmayan örneklerde CP-SAT EDD/SPT'den iyidir." | synthetic / open / **koşudan sonra seçilmiş alt küme** | `UNKNOWN`: gözlem tutarlı (180/180), ama doğrulayıcı değil; yeni ön kayıtlı koşu gerekir |
| "CP-SAT `min_tardy_jobs`, sıraya bağlı hazırlık süresinde n ≥ 50 için kullanılamaz." | — | `NOT_SUPPORTED` bu genellikte: yalnız 10 s, tek iş parçacığı ve bu üreteç sınandı; 30 s üretim varsayılanı ve neden sınanmadı |
| "QIT bir şirkette zamanında teslimi artırır / azaltır." | — | `NOT_SUPPORTED`: sentetik veri bu iddiayı taşıyamaz |
| Kuantum veya sezgisel çözücü hakkında herhangi bir cümle | — | Kapsam dışı; bu çalışmada koşmadı |

## 7. Ham dosyalar

| Dosya | SHA-256 |
|---|---|
| `reports/380_synthetic_on_time/results.jsonl` (360 satır, koşucunun yazdığı ham kayıt) | `093b35a0d5f157cb46670ff906bdef2eb1a0c24a8ddde65712ab55b76522e2fe` |
| `reports/380_synthetic_on_time/results.manifest.jsonl` (koşu manifesti) | `1a1a87af2f58b9f7f5ac983f723dbb00125901c8c7150a50725358ad96fc88ae` |
| `reports/380_synthetic_on_time/summary.json` (analiz çıktısı) | `2a7d85a9fb767e309409481eed0935a0de96a54ecd9419359b03e6945ba97148` |

Yeniden üretim:

- Koşu: `/usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B <worktree>/scripts/run_380_synthetic_on_time.py --out <çıktı>.jsonl` (çıkış 0). Örnekler tohumdan deterministik üretilir; CP-SAT `FEASIBLE` sonuçları duvar saatine bağlı olduğu için bayt bayt aynı çıkmayabilir.
- Analiz: `/usr/bin/python3 -E -B <worktree>/scripts/analyze_380_synthetic_on_time.py reports/380_synthetic_on_time/results.jsonl --out <özet>.json` (çıkış 0; deterministik).

## 8. Bu sonuç ne işe yarar, sıradaki adım önerileri

Karar proje sahibi ve koordinatördedir; aşağıdakiler öneridir, bu PR'da yapılmadı.

1. **Teşhis (ayrı issue önerisi):** hazırlık süreli n ≥ 50 örneklerde `min_tardy_jobs` CP-SAT çözümünün neden kural tabanının gerisinde kaldığı (`diagnosing-bugs`). Yeniden üretim örneği: `n=100|m=3|tf=0.2|setup=1|seed=1` (EDD %98.8 düzeyinde bir hücre, CP-SAT %0).
2. **Olası çözücü iyileştirmesi:** CP-SAT'a EDD/SPT çizelgesini başlangıç ipucu (`AddHint`) olarak vermek; böylece CP-SAT en kötü durumda kural tabanı kadar iyi olur. Çözücü değişikliğidir, ayrı karar ve PR gerektirir.
3. **Yeni ön kayıtlı koşu:** 30 s üretim varsayılanı ve varsa iyileştirilmiş çözücüyle, yeni tohumlarla (bu 360 örnek artık geliştirme verisi sayılmalıdır).
4. **#380 gerçek veri protokolü için girdi:** pilot şirketin verisinde sıraya bağlı hazırlık varsa bu zayıflık ölçümü doğrudan etkiler; protokol mühründen önce çözülmesi ya da açıkça kayda geçmesi gerekir.
