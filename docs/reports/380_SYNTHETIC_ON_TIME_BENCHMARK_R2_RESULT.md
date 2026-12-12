# #380 — Sentetik Zamanında Teslim Karşılaştırması, İkinci Koşu (Sıcak Başlangıçlı CP-SAT): Sonuç ve İddia Denetimi

- **Issue:** #380, #430. Bu rapor #380'in gerçek veri ölçümü **değildir**; kabul ölçütlerinin hiçbirini karşılamaz.
- **Ön kayıt:** `docs/reports/380_SYNTHETIC_ON_TIME_BENCHMARK_R2_PROTOCOL.md`, commit `3d85f42` (koşucu kodundan ve koşudan önce). Sonraki üç commit (`83f33b6`, `d7b867f`, `753c1b0`) yalnız onay ve ön koşul kayıtlarını işledi (§6, S1).
- **Koşucu ve analiz kodu:** commit `990dba7`; koşudan önce yazıldı, koşudan sonra değişmedi.
- **Sınanan çözücü:** commit `753c1b0` (manifestteki `git_head`); `origin/main` `8f1e132`'yi, dolayısıyla PR #431'in sıcak başlangıcını (`7a7ff7c`) içerir. `qit_solver/scheduling.py` SHA-256 `1838478ae67e3ea737bf5816b01bcd5386b00c7d92d73787d5ff4daa30122562`, `qit_solver/dispatching.py` SHA-256 `4f0f478e8cbfc821a50d0dbfe21cdb95db13cfb5270df71e417c24d5b9951dd5`.
- **Koşu:** 2026-12-12 16:57:39–18:43:52 UTC, 6373 s, tek çağrı, kesinti ve devam yok. Başlangıç denetimi `PASSED`.
- **Kanıt etiketi:** `synthetic` / `open` / ön kayıtlı.
- **İddia tavanı:** **yalnız sentetik veri; gerçek şirket değeri iddiası değildir.**
- **R1 ile ilişki:** R1'in (`380_SYNTHETIC_ON_TIME_BENCHMARK_RESULT.md`) `NOT_SUPPORTED` sonucu geçerliliğini korur. R1 ve R2 farklı örneklerdedir; aralarında "X puan iyileşme" cümlesi kurulamaz.

---

## 1. Sonuç

| İddia | Karar |
|---|---|
| **H1:** sıcak başlangıçlı CP-SAT `min_tardy_jobs`, zamanında teslim oranında EDD'den ve SPT'den yüksektir | **`SUPPORTED`** |
| **H2:** aynı örneklerde sıcak CP-SAT, soğuk CP-SAT'tan yüksektir | **`SUPPORTED`** |

Doğrulayıcı aile (360 eşleştirilmiş örnek; hücre içinde katmanlı bootstrap, 10 000 yeniden örnekleme, tohum 380; üç karşılaştırmada Bonferroni, her biri iki yanlı %98,33; aile düzeyinde %95):

| Karşılaştırma | Ortalama fark | Eşzamanlı %95 GA | İyi / eşit / kötü (örnek) | Büyüklük etiketi |
|---|---|---|---|---|
| C1: sıcak CP-SAT − EDD | **+19,15 puan** | [+18,51, +19,79] | 311 / 49 / 0 | pratik eşiğin (5 puan) üstünde |
| C2: sıcak CP-SAT − SPT | **+12,41 puan** | [+11,99, +12,82] | 292 / 68 / 0 | pratik eşiğin üstünde |
| C3: sıcak CP-SAT − soğuk CP-SAT | **+22,53 puan** | [+21,86, +23,23] | 189 / 147 / 24 | pratik eşiğin üstünde |

Ortalama zamanında teslim oranı: EDD %62,90, SPT %69,64, sıcak CP-SAT %82,05, soğuk CP-SAT %59,52.

**İzin verilen en güçlü cümle:** "`qit-380-synth-v1` üreteciyle üretilen 360 sentetik örnekte (açık döngü, ön kayıtlı), 10 s sınırlı ve tek iş parçacıklı sıcak başlangıçlı CP-SAT `min_tardy_jobs`, zamanında teslim oranında EDD'den ortalama 19,15 (eşzamanlı %95 GA [18,51, 19,79]), SPT'den ortalama 12,41 ([11,99, 12,82]) yüzde puanı yüksektir."

**Bu sonucu doğru okumak için iki sınır (ikisi de §3–§4'te sayılarla):**

1. **H1 her kuralla ayrı ayrı karşılaştırır; "iki kuralın iyisinin üstüne çıkma" daha küçüktür.** Sıcak başlangıç CP-SAT'ı iki kuralın iyisinden başlatır. EDD gevşek teslim tarihlerinde, SPT sıkı teslim tarihlerinde daha iyi olduğu için, yalnızca "ikisinin iyisini seçmek" bile her birine karşı ortalama fark üretir. Sıcak CP-SAT örnek bazında iki kuralın iyisini 246 örnekte geçti, 114 örnekte ona eşit kaldı, hiçbirinde altına düşmedi (ön kayıtlı iyileştirme payı).
2. **Hazırlık süreli ve `n ≥ 50` örneklerde CP-SAT kural tabanına eşit kalıyor.** Bu 120 örneğin 112'sinde sıcak CP-SAT iki kuralın iyisiyle aynı geciken iş sayısını verdi; 8'inde geçti. Bu bölgede kazanç CP-SAT'ın aramasından değil, başlangıç planından gelir. #430'daki model boyutu sorunu çözülmedi; sıcak başlangıç onu görünmez kılan bir tabandır.

## 2. Koşu sayımı

| Kol | Koşu | `OK` | Başarısız |
|---|---|---|---|
| EDD | 360 | 360 | 0 |
| SPT | 360 | 360 | 0 |
| CP-SAT sıcak | 360 | 360 | 0 |
| CP-SAT soğuk | 360 | 360 | 0 |
| **Toplam** | **1440** | **1440** | **0** |

- Dışlanan örnek: 0. `r = 0` sayılan CP-SAT kolu: 0. Alt süreç çıkış kodları 360 örneğin tamamında `(0, 0)`; zaman aşımına uğrayan alt süreç yok.
- 1440 çizelgenin tamamı `validate_scheduling_candidate` ile `VALID`.
- CP-SAT durumları: sıcak 120 `OPTIMAL` / 240 `FEASIBLE`; soğuk 98 `OPTIMAL` / 262 `FEASIBLE`. R1'de görülen `TIMEOUT_UNKNOWN` bu koşuda hiçbir kolda görülmedi.
- En uzun CP-SAT kol süresi: sıcak 10,94 s, soğuk 10,87 s (sınır 10 s; fark model kurma ve doğrulama süresidir).
- Makine yükü (1 dakikalık ortalama, her örnekten önce): başlangıçta 2,58; ortalama 1,91, ortanca 1,88, %95'lik 2,54, en çok 3,53 (20 çekirdek). R1'de ortalama 4,98, en çok 11,70 idi.

## 3. Ön kayıtlı denetimler (§5.4)

| Denetim | Beklenti | Gözlenen |
|---|---|---|
| Düzeltme başarısızlığı: sıcak CP-SAT'ın geciken iş sayısı `min(EDD, SPT)` değerinden büyük ya da çözüm yok | 0 | **0** |
| `warm_start.status != "APPLIED"` | 0 | **0** (219 örnekte SPT planı, 141 örnekte EDD planı ipucu oldu) |
| İpucu eksik (`hinted_variables < model_variables`) | 0 | **0** |
| Soğuk kolda sıcak başlangıç kapalı | 360 | 360 (`NOT_APPLIED / DISABLED`) |
| İyileştirme payı: sıcak CP-SAT iki kuralın iyisinden kesin olarak iyi | — | **246 / 360** (eşit 114, kötü 0) |

İyileştirme payının dağılımı (iyi / eşit / kötü):

| `n` | Hazırlık yok | Hazırlık var |
|---|---|---|
| 20 | 59 / 1 / 0 | 60 / 0 / 0 |
| 50 | 60 / 0 / 0 | **7 / 53 / 0** |
| 100 | 59 / 1 / 0 | **1 / 59 / 0** |

## 4. Betimleyici sonuçlar (iddia desteklemez)

### 4.1 Hazırlık var/yok ayrımı (ön kayıtlı, betimleyici)

| Alt küme | Örnek | EDD | SPT | Sıcak CP-SAT | Soğuk CP-SAT | Kanıtlı en iyi (sıcak / soğuk) |
|---|---|---|---|---|---|---|
| Hazırlık yok | 180 | %61,94 | %69,28 | %85,22 | %84,03 | 81 / 76 |
| Hazırlık var | 180 | %63,86 | %70,01 | %78,88 | %35,00 | 39 / 22 |

Soğuk kol R1'deki çöküşü yeni örneklerde yineledi: hazırlık süreli `n = 100` hücrelerinin altısında da zamanında teslim %0,0; 66 örnekte tüm işler gecikti. Sıcak kolda tüm işlerin geciktiği örnek yok.

### 4.2 Hücre ortalamaları (zamanında teslim, %)

| n | m | TF | Hazırlık | EDD | SPT | Sıcak | Soğuk | Kanıtlı en iyi sıcak | Kanıtlı en iyi soğuk |
|---|---|---|---|---|---|---|---|---|---|
| 20 | 3 | 0.2 | yok | 91.0 | 80.5 | 98.5 | 98.5 | 10/10 | 10/10 |
| 20 | 3 | 0.2 | var | 89.0 | 85.0 | 99.0 | 99.0 | 8/10 | 8/10 |
| 20 | 3 | 0.4 | yok | 63.0 | 67.5 | 85.0 | 85.0 | 10/10 | 10/10 |
| 20 | 3 | 0.4 | var | 65.0 | 72.5 | 85.5 | 86.5 | 0/10 | 1/10 |
| 20 | 3 | 0.6 | yok | 29.0 | 57.0 | 72.0 | 72.0 | 10/10 | 10/10 |
| 20 | 3 | 0.6 | var | 28.0 | 51.5 | 69.5 | 69.5 | 2/10 | 2/10 |
| 20 | 6 | 0.2 | yok | 82.5 | 74.5 | 97.0 | 97.0 | 10/10 | 10/10 |
| 20 | 6 | 0.2 | var | 83.5 | 76.5 | 98.0 | 98.0 | 7/10 | 7/10 |
| 20 | 6 | 0.4 | yok | 53.5 | 61.5 | 83.5 | 83.5 | 10/10 | 10/10 |
| 20 | 6 | 0.4 | var | 56.5 | 62.5 | 84.0 | 85.0 | 0/10 | 0/10 |
| 20 | 6 | 0.6 | yok | 31.5 | 46.5 | 65.0 | 65.0 | 10/10 | 10/10 |
| 20 | 6 | 0.6 | var | 31.0 | 50.5 | 69.0 | 68.0 | 3/10 | 4/10 |
| 50 | 3 | 0.2 | yok | 93.4 | 84.8 | 98.4 | 98.8 | 3/10 | 4/10 |
| 50 | 3 | 0.2 | var | 97.4 | 85.8 | 97.4 | 32.4 | 4/10 | 0/10 |
| 50 | 3 | 0.4 | yok | 66.0 | 72.8 | 87.2 | 86.6 | 0/10 | 0/10 |
| 50 | 3 | 0.4 | var | 64.8 | 72.8 | 74.0 | 28.2 | 0/10 | 0/10 |
| 50 | 3 | 0.6 | yok | 30.2 | 56.2 | 73.0 | 72.6 | 0/10 | 0/10 |
| 50 | 3 | 0.6 | var | 33.0 | 54.6 | 56.0 | 21.0 | 0/10 | 0/10 |
| 50 | 6 | 0.2 | yok | 94.8 | 84.0 | 99.8 | 98.8 | 9/10 | 4/10 |
| 50 | 6 | 0.2 | var | 96.8 | 85.0 | 96.8 | 22.4 | 1/10 | 0/10 |
| 50 | 6 | 0.4 | yok | 65.4 | 71.4 | 86.8 | 86.2 | 0/10 | 0/10 |
| 50 | 6 | 0.4 | var | 68.2 | 70.4 | 72.4 | 10.2 | 0/10 | 0/10 |
| 50 | 6 | 0.6 | yok | 27.8 | 55.0 | 72.0 | 71.4 | 0/10 | 0/10 |
| 50 | 6 | 0.6 | var | 34.6 | 57.6 | 57.6 | 9.8 | 0/10 | 0/10 |
| 100 | 3 | 0.2 | yok | 98.0 | 87.3 | 99.3 | 99.3 | 3/10 | 4/10 |
| 100 | 3 | 0.2 | var | 99.7 | 86.9 | 99.7 | 0.0 | 7/10 | 0/10 |
| 100 | 3 | 0.4 | yok | 64.2 | 74.4 | 87.2 | 86.0 | 0/10 | 0/10 |
| 100 | 3 | 0.4 | var | 68.2 | 74.3 | 74.9 | 0.0 | 0/10 | 0/10 |
| 100 | 3 | 0.6 | yok | 30.1 | 56.8 | 71.1 | 63.8 | 0/10 | 0/10 |
| 100 | 3 | 0.6 | var | 31.7 | 55.5 | 55.5 | 0.0 | 0/10 | 0/10 |
| 100 | 6 | 0.2 | yok | 97.0 | 86.0 | 99.5 | 99.2 | 6/10 | 4/10 |
| 100 | 6 | 0.2 | var | 99.7 | 88.2 | 99.7 | 0.0 | 7/10 | 0/10 |
| 100 | 6 | 0.4 | yok | 66.2 | 72.9 | 87.0 | 83.6 | 0/10 | 0/10 |
| 100 | 6 | 0.4 | var | 69.0 | 73.3 | 73.6 | 0.0 | 0/10 | 0/10 |
| 100 | 6 | 0.6 | yok | 31.3 | 57.9 | 71.6 | 65.3 | 0/10 | 0/10 |
| 100 | 6 | 0.6 | var | 33.3 | 57.3 | 57.3 | 0.0 | 0/10 | 0/10 |

"Kanıtlı en iyi" sütunları çözücünün `is_optimal` bayrağını sayar. Hazırlık süreli `n ≥ 50` örneklerde sıcak kolun 19 kanıtının 19'u da kural planının hiç gecikme vermediği (geciken iş 0) örneklerdedir; bu örneklerde alt sınır zaten 0'dır ve kanıt aramadan değil başlangıç planından gelir.

### 4.3 İkincil ölçütler (ortalama; farklar düzeltilmemiş %95 bootstrap aralığıyla)

| Ölçüt | EDD | SPT | Sıcak | Soğuk | Sıcak − EDD | Sıcak − SPT | Sıcak − soğuk |
|---|---|---|---|---|---|---|---|
| Geciken iş sayısı | 20,13 | 16,30 | 10,46 | 28,39 | −9,67 [−9,93, −9,40] | −5,84 [−5,98, −5,70] | −17,93 [−18,24, −17,63] |
| Toplam gecikme | 1859,9 | 2202,5 | 2048,4 | 11161,4 | **+188,5** [+153,7, +222,7] | −154,2 [−185,3, −126,0] | −9113,1 [−9458,1, −8783,0] |
| Makespan | 424,4 | 435,4 | 448,4 | 712,2 | **+24,1** [+21,2, +27,1] | +13,0 [+10,1, +15,9] | −263,8 [−276,0, −251,7] |
| Çözüm süresi (s) | 0,0003 | 0,0003 | 8,57 | 8,96 | +8,57 | +8,57 | −0,39 [−0,55, −0,23] |

Dikkat çeken yan etki: sıcak CP-SAT daha az işi geciktirir ama **toplam gecikmesi ve makespan'i EDD'den ortalama olarak yüksektir**. `min_tardy_jobs` amacı önce geciken iş sayısını en aza indirir; geciken işlerin ne kadar geciktiği ikinci aşamada ele alınır ve sıcak kolun 360 koşusunun 241'inde ikinci aşama süre sınırı yüzünden koşmadı (`tie_breaker_status = NOT_RUN_TIME_LIMIT`). Süre bütçesi kural tabanlarıyla eşleşmez: kurallar anlık, CP-SAT kolları 10 s sınırlıdır.

### 4.4 Ön kayıtta olmayan ek bakışlar (koşudan sonra seçildi; iddia desteklemez)

- **İki kuralın iyisine karşı ortalama fark** (`r_sıcak − max(r_EDD, r_SPT)`): tümü +8,92 puan; hazırlık yok +12,43; hazırlık var +5,41. Hazırlık süreli örneklerde `n = 20` +15,67, `n = 50` +0,53, `n = 100` +0,02 puan. Bu ölçüt ön kayıtlı değildir ve aralığı hesaplanmamıştır.
- **Sıcak kolun soğuk koldan kötü kaldığı 24 örnek:** hepsinde fark tam 1 iştir. Dağılım: `n = 20` hazırlık var 10; `n = 50` hazırlık yok 9; `n = 100` hazırlık yok 5. Dokuzunda soğuk kol en iyiyi kanıtlamıştır; hiçbirinde sıcak kol en iyiyi kanıtlamamıştır. Yani sıcak başlangıç bu örneklerde 10 s içinde aramayı biraz daha zayıf bir yerde bırakmıştır; tutarsızlık değildir.
- **Tutarlılık denetimi:** `is_optimal` bildiren hiçbir kol, başka bir kol tarafından geciken iş sayısında geçilmedi (0 çelişki). İki CP-SAT kolunun ikinci aşamayı da kanıtladığı 55 örnekte geciken iş sayısı ve toplam gecikme iki kolda aynıdır.
- **Kanıt bütünlüğü:** 360 örnek kimliği beklenen ızgarayla (tohum 11–20) birebir ve sırayla eşleşir; her örnek yeniden üretildiğinde kayıttaki `instance_sha256` ile aynıdır (0 uyuşmazlık).

## 5. Sızıntı ve karıştırıcı taraması (koşu sonrası)

| Madde | Durum |
|---|---|
| Ayar ve değerlendirme arasında tohum paylaşımı | Temiz: düzeltme `k = 1..10` ve `9001..9003` görülerek geliştirildi; koşu `k = 11..20` üzerindedir. Koşudan önceki duman denemeleri yalnız `9001..9003` tohumlarını kullandı. |
| Doğru yanıtın yönteme ulaşması | Temiz. |
| Değerlendirme kümesinde ayarlanan eşik | Temiz: süre sınırı, eşik, ızgara ve analiz koşudan önce sabitti. |
| Kollar arasında donanım ve yük farkı | Kısmen: iki CP-SAT kolu art arda, ayrı alt süreçlerde koştu. Yük ölçüldü (§2) ve R1'e göre düşüktü; kollar arasındaki etkisi `UNKNOWN`. C3'teki fark (22,5 puan) hazırlık süreli büyük örneklerdeki çöküşten gelir ve yük dalgalanmasıyla açıklanacak büyüklükte değildir; hazırlıksız örneklerdeki 1 işlik farklar yükten etkilenmiş olabilir. |
| Başarısız koşuların sessizce düşmesi | Temiz: 1440 koşunun tamamı sayıldı, başarısız yok. |
| Sonuçtan sonra ölçüt veya düzeltme değişikliği | Temiz: analiz kodu `990dba7`'den beri değişmedi. §4.4 ek bakışları ayrı ve etiketlidir. |
| Üretecin bir kolu kayırması | `UNKNOWN` (ön kayıttaki gerekçe). Teslim tarihleri EDD anahtarıdır; hazırlık süreleri makineden bağımsız ve 4 ailelidir. |
| Yöntemin sonuç görülerek seçilmesi | Var ve yazılı: sıcak başlangıç R1'den sonra tasarlandı; bu yüzden R2 yeni örneklerde koştu. |

## 6. Sapma kaydı

| # | Sapma | Etki |
|---|---|---|
| S1 | Ön kayıt belgesi ilk commit'inden (`3d85f42`) sonra üç kez değişti: K1–K4 onayı (`83f33b6`), sağlanan ön koşullar (`d7b867f`), K5 onayı (`753c1b0`). Değişen satırlar durum satırı, onay paragrafı, karar tablosunun durum sütunu, "Sınanacak çözücü" satırındaki merge SHA'ları ve §8'deki "Sağlandı" notlarıdır (13 satır eklendi, 11 satır çıktı). İddia, örnekler, kollar, ölçüt, analiz ve dışlama kuralları değişmedi. Koşudan sonra, bu raporla aynı commit'te yalnız durum satırı `PREREGISTERED / EXECUTED` yapıldı. | Tasarıma etkisi yok; `git diff 3d85f42 753c1b0` ile denetlenebilir. |
| S2 | Koşucu ve analiz ön kayıttan sonra, koşudan önce yazıldı (`990dba7`); ön kaydın §8 adım 2'sine uygundur. | Yok. |
| S3 | Dal, koşudan önce `origin/main` `8f1e132` ile merge edildi (`5cf10b4`); sınanan çözücü bu merge ile geldi. Ön kaydın §8 ön koşuludur. | Yok; çözücü dosyalarının SHA-256 değerleri manifesttedir. |
| S4 | Yük sınırı konmadı (ön kayıtta böyle). Koşudan yaklaşık 3 dakika önce aynı makinede hızlı test paketi bitti; başlangıç yükü 2,58 idi. Koşu sırasında başka oturumların makinede ne çalıştırdığı bilinmiyor. | `UNKNOWN`; ölçülen yük düşük (§2). |
| S5 | Koşudan önce geliştirme tohumlarıyla (`9001..9003`) duman denemeleri yapıldı: PR #431 ağacıyla süreç içi 4 örnek, güncel dalda alt süreç yoluyla 3 örnek. | Değerlendirme örneklerine dokunulmadı. |
| S6 | Bu rapordaki §4.4 ek bakışları ön kayıtta yoktur. | Etiketlendi; iddia desteklemez. |
| S7 | Ön kayıt, sıcak ve soğuk kolun sırasını örnek içinde sabit tutar (önce sıcak grup, sonra soğuk). Sıra rastgeleleştirilmedi. | Kollar arası sistematik sıra etkisi dışlanamaz; büyüklüğü `UNKNOWN`, C3'ün yönünü değiştirecek düzeyde bir mekanizma bilinmiyor. |

Kesinti, devam, dışlama ve yeniden koşu yoktur.

## 7. İddia denetimi

| Cümle | Karar | Gerekçe |
|---|---|---|
| "360 sentetik örnekte (açık döngü, ön kayıtlı) 10 s sınırlı sıcak başlangıçlı CP-SAT `min_tardy_jobs`, zamanında teslim oranında EDD'den ortalama 19,15 puan [18,51, 19,79], SPT'den 12,41 puan [11,99, 12,82] yüksektir." | `SUPPORTED` | C1 ve C2 alt sınırları > 0; H1 karar kuralı. |
| "Aynı örneklerde sıcak başlangıç, sıcak başlangıçsız CP-SAT'a göre zamanında teslim oranını ortalama 22,53 puan [21,86, 23,23] artırır." | `SUPPORTED` | C3 alt sınırı > 0; H2 karar kuralı. Fark hazırlık süreli `n ≥ 50` örneklerde yoğunlaşır (§4.1). |
| "Sıcak başlangıçlı CP-SAT hiçbir örnekte iki kuralın iyisinden kötü değildir." | `SUPPORTED` (bu 360 örnek için, ön kayıtlı denetim) | Düzeltme başarısızlığı 0 / 360. |
| "CP-SAT, hazırlık süreli büyük örneklerde kural tabanını geçer." | `NOT_SUPPORTED` | Hazırlık süreli `n ≥ 50` örneklerin 112 / 120'sinde iki kuralın iyisine eşit; ortalama fark +0,53 ve +0,02 puan (ön kayıtsız). |
| "#430 çözüldü." | `NOT_SUPPORTED` | Soğuk kol çöküşü yineledi; sıcak başlangıç tabanı garanti eder, aramayı hızlandırmaz. Model boyutu ve iş parçacığı sayısı kararları açıktır. |
| "CP-SAT her ölçütte kurallardan iyidir." | `NOT_SUPPORTED` | Toplam gecikme ve makespan EDD'den ortalama olarak yüksektir (§4.3, betimleyici). |
| "Bir şirkette zamanında teslimi X puan artırır" ya da parasal kazanç | `NOT_SUPPORTED` | İddia tavanının dışında: veri sentetiktir. |
| "R1'e göre X puan iyileşme" | `NOT_SUPPORTED` | R1 ve R2 farklı örneklerdedir; düzeltmenin etkisi yalnız C3'ten okunur. |
| Süre ölçümlerinden başka donanım için çıkarım | `NOT_SUPPORTED` | Tek makine (13. nesil i7-13650HX, 20 çekirdek), betimleyici. |

## 8. Ham dosyalar

| Dosya | SHA-256 |
|---|---|
| `reports/380_synthetic_on_time_r2/results.jsonl` | `392355ea47f6b1494d11435e57ce9bd8f9356a822dbb1620d600af2a775c059f` |
| `reports/380_synthetic_on_time_r2/results.manifest.jsonl` | `0350049e64231a7bc6bf16d4eddca2062d234ac510ac5cd9224cc1126e41e0cb` |
| `reports/380_synthetic_on_time_r2/summary.json` | `5dcae232df79f736f0fe6e55071f88c918cc61e1c29dbd92f13138915fe8d83c` |

Yeniden üretim:

```bash
/usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/python3 -E -B scripts/run_380_synthetic_on_time_r2.py --out <yeni_dosya>.jsonl
```

```bash
/usr/bin/python3 -E -B scripts/analyze_380_synthetic_on_time_r2.py reports/380_synthetic_on_time_r2/results.jsonl
```

Ortam: Python 3.10.12, OR-Tools 9.15.6755, Linux 6.8.0-149-generic, alt süreç başına `RLIMIT_AS` 512 MiB, CP-SAT tek iş parçacığı, tohum `20261015`. CP-SAT süre sınırı duvar saatine bağlı olduğu için yeniden koşuda `FEASIBLE` sonuçlar birebir aynı çıkmayabilir.

## 9. Bu sonuç ne işe yarar, sıradaki adım önerileri

- Sıcak başlangıç, varsayılan `min_tardy_jobs` çözümünü sentetik örneklerde kural tabanlarının altına düşmekten korudu ve hazırlıksız örneklerde ile küçük örneklerde tabanın belirgin üstüne çıktı.
- Hazırlık süreli `n ≥ 50` örneklerde CP-SAT'ın katkısı yok denecek kadar azdır. #430'da açık kalan kararlar (model boyutunun küçültülmesi, 512 MiB sınırı altında iş parçacığı sayısı) bu bölge için hâlâ belirleyicidir; karar proje sahibinde ve koordinatördedir.
- `min_tardy_jobs` amacının toplam gecikme ve makespan üzerindeki yan etkisi (§4.3), gerçek veri protokolünde ikincil ölçütlerin neden ayrı raporlanması gerektiğini gösterir.
- Bu rapor #380'in gerçek veri ölçümünün yerine geçmez; pilot şirket verisi olmadan iş değeri sorusu açık kalır.
