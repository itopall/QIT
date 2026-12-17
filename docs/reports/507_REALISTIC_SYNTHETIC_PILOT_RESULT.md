# #507 — Gerçekçi Sentetik Pilot (SP): Sonuç ve İddia Denetimi

- **Ön kayıt:** `docs/reports/507_REALISTIC_SYNTHETIC_PILOT_PROTOCOL.md`, `Durum: SEALED`. Mühür PR #511 (merge `5dfb86b`), mühür tabanı `bd5e153`. Koşudan sonra değişmedi: koşu manifestindeki `protocol_sha256` (`3a533ea43ce525b7bee6d9519541726a356a63e2b859a406940ebdaf3075dfae`), `5dfb86b`'deki dosyanın SHA-256 değeriyle aynıdır.
- **Kanıt etiketi:** `synthetic / closed loop / sealed` (`SIM`). **Yalnız sentetik veri ve vekil taban. Gerçek şirket değeri iddiası değildir.**
- **K7 (çalıştırma onayı):** proje sahibi, 2026-12-17 ([#507 yorumu 7802984794](https://github.com/itopall/QIT/issues/507#issuecomment-7802984794); yorumu koordinatör oturumu sahibin açık talimatıyla yazdı). Aynı bağlantı koşu manifestinde `start_check.k7_approval` alanındadır.
- **Koşu:** 2026-12-17, 10:39:56–12:39:00 UTC (7143,9 s ≈ 1 sa 59 dk). Çalışma ağacı `origin/main` `5dfb86b` (`git_dirty: false`), OR-Tools 9.15.6755, Python 3.10.12, i7-13650HX (20 CPU), `RLIMIT_AS` 512 MiB, 10 s duvar saati, 1 iş parçacığı, `flock` altında (`HELD_BY_PARENT_FLOCK`). Başlangıç denetimi: `seal: SEALED`, `seed_set: evaluation`. Kesinti yok (`resumed: false`, `skipped_already_done: 0`).
- **Durum etiketi:** `AGENT_REPORTED`. Raporu yürütücü Claude oturumu yazdı. İnceleme koordinatör oturumunda, kabul ve merge insan operatördedir.

## 1. Hüküm

| Karşılaştırma | Ortalama fark (puan) | Bonferroni eşzamanlı %95 GA | Bootstrap p | Holm | Büyüklük (K5) |
|---|---|---|---|---|---|
| C1: QIT − EDD **vekili** | **16,18** | [12,09, 21,08] | 0 | ret | pratik eşiğin üstünde |
| C2: QIT − SPT **vekili** | **6,08** | [5,37, 6,82] | 0 | ret | pratik eşiğin üstünde |
| C3: QIT − BEST_RULE **vekili** | **5,08** | [4,24, 5,93] | 0 | ret | pozitif ama 5 puanlık pratik eşiğin altında |

- **H1 `SUPPORTED`** (C1 ve C2 Holm ile reddedildi, ikisinin de farkı > 0).
- **H2 `SUPPORTED`** (C3 Holm ile reddedildi, fark > 0).
- **p değeri:** 10 000 yeniden örneklemenin hiçbirinde ortalama fark ≤ 0 çıkmadı. Bu yüzden p = 0'dır. Yöntemin çözünürlüğü 2/10 000'dir; p'yi bundan küçük okumak doğru olmaz.
- **Holm ile aralık uyumu:** üç Bonferroni aralığının hiçbiri 0'ı içermiyor (`interval_contains_zero_despite_holm: false`). "Holm reddetti ama aralık 0'ı içeriyor" durumu oluşmadı.
- **C3'ün büyüklük etiketi:** nokta tahmini (5,08) 5 puanın üstündedir, ama K5 etiketi aralığın alt sınırına bakar (§5.3). Alt sınır 4,24 olduğu için C3 "pozitif ama 5 puanlık pratik eşiğin altında" etiketini alır. 5 puanlık eşik şirket verisine dayanmaz.
- **`INCONCLUSIVE` kuralları (§6):** hiçbiri tetiklenmedi. `QIT_SOLVE_FAILURE` payı %0, düşen QIT geçmişi 0, vekil başarısızlığı 0, boş dönem 0.
- **Negatif ve anlamlı fark (`QIT_LOWER`):** yok.

**İddia tavanı cümlesi, sayılarla (§2):** "§3'teki `qit-507-sp-v1` üreteciyle üretilen 48 kesintili sentetik geçmişin 384 sayılan haftalık döneminde (simülasyon, kapalı döngü, ön kayıtlı), 10 s sınırlı ve tek iş parçacıklı sıcak başlangıçlı CP-SAT `min_tardy_jobs` ile kayan ufukta yeniden planlama, zamanında teslim oranında EDD **vekilinden** ortalama 16,18, SPT **vekilinden** ortalama 6,08, BEST_RULE **vekilinden** ortalama 5,08 yüzde puanı yüksektir (Bonferroni eşzamanlı %95 GA sırasıyla [12,09, 21,08], [5,37, 6,82], [4,24, 5,93])."

Bu cümle yalnız bu koşunun gözlemidir. Bit düzeyinde tekrar üretilebilirlik iddia edilmez. Sınırlar §6'dadır.

## 2. Sayım (§6: sessizce düşen koşu yok)

| Birim | Planlanan | Kayıtlı | Durum |
|---|---|---|---|
| Geçmiş × kol koşusu | 192 (48 × 4) | 192 | EDD vekili 48/48, SPT vekili 48/48, BEST_RULE vekili 48/48, QIT 48/48 `OK`. `ARM_FAILURE`, `CHILD_TIMEOUT`, `CHILD_EXIT_*` 0. |
| Sayılan dönem × kol | 1536 (384 × 4) | 1536 | Hepsi `OK` koşulara ait. Dönemler 2..9; `due_in_period = 0` olan dönem 0 (en az 31 iş). |
| Yeniden planlama satırı | — | 26 588 | `OK` 25 988 (EDD vekili 6498, SPT vekili 6491, BEST_RULE vekili 6500, QIT 6499); `EMPTY` 600 (açık iş yok, çözücü çağrılmadı). `QIT_SOLVE_FAILURE` 0. |
| QIT çözümü | — | 6499 | `CP_SAT_SEARCH` 6499. Sıcak plan geri dönüşü (`WARM_START_PLAN`) 0. `warm_start_status: APPLIED` 6499. Çözücü durumu `OPTIMAL` 6494, `FEASIBLE` 5. |

- **Eşleştirme:** her geçmişin dört kolunda `stream_sha256` aynıdır (48/48). Dört kol aynı dışsal akışı gördü.
- **Tepe bellek:** QIT çözüm alt süreçlerinde en çok 94,9 MiB. 512 MiB tavanının altında kaldı.

## 3. Hücre ayrımı (betimleyici)

Fark: hücre içi küme bootstrap, düzeltilmemiş %95 aralığı, 12 geçmiş. Oran: kolun 96 sayılan döneminin ortalama zamanında teslim oranı. Hiçbiri bir iddiayı desteklemez.

| Hücre (ρ, sıkılık) | QIT | EDD vekili | SPT vekili | BEST_RULE vekili | C1 | C2 | C3 |
|---|---|---|---|---|---|---|---|
| (0,80, gevşek) | %89,7 | %88,0 | %87,5 | %89,3 | 1,77 [−0,10, 5,16] | 2,28 [1,90, 2,70] | 0,40 [−0,19, 1,29] |
| (0,80, sıkı) | %72,5 | %53,5 | %65,5 | %65,6 | 18,95 [14,12, 24,65] | 6,98 [5,62, 8,39] | 6,92 [5,90, 7,88] |
| (0,90, gevşek) † | %88,1 | %76,5 | %83,7 | %85,3 | 11,54 [3,61, 23,01] | 4,34 [3,40, 5,27] | 2,80 [1,48, 4,20] |
| (0,90, sıkı) | %69,0 | %36,6 | %58,3 | %58,8 | 32,45 [23,70, 41,39] | 10,72 [9,21, 12,43] | 10,20 [8,17, 12,28] |

- Farkın büyük kısmı sıkı teslim tarihli hücrelerden gelir. (0,80, gevşek) hücresinde C1 ve C3 aralıkları 0'ı içerir; bu hücrede kollar birbirine yakındır.
- C1'in büyüklüğü, EDD vekilinin yüksek yükte ve sıkı teslimde açık iş biriktirmesiyle büyür. Bu, kalibrasyonda (§3.5) görülen deseni izler.

**† Doygunluğa yakın bölge (§2):** (0,90, gevşek) hücresi doygunluğa yakındır. Bu hücrenin sonucu durağan bir atölyenin uzun dönem ortalaması olarak okunamaz; yalnız 2 ısınma ve 8 sayılan haftalık pencere için geçerlidir. Açık işin haftalık eğilimi aşağıdadır.

### 3.1 Açık işin haftalık eğilimi (P15, §5.4; betimleyici)

Hafta başına `wip_end` eğimi, hücre × kol başına 12 geçmişin ortalaması ve %95 küme bootstrap aralığı.

| Hücre | QIT | EDD vekili | SPT vekili | BEST_RULE vekili |
|---|---|---|---|---|
| (0,80, gevşek) | −0,29 [−0,51, −0,06] | −0,25 [−0,47, −0,03] | −0,27 [−0,50, −0,05] | −0,25 [−0,47, −0,02] |
| (0,80, sıkı) | −0,35 [−0,65, −0,04] | −0,33 [−0,62, −0,06] | −0,31 [−0,57, −0,03] | −0,34 [−0,62, −0,05] |
| (0,90, gevşek) † | +0,68 [−0,03, +1,44] | +0,95 [−0,04, +2,14] | +0,60 [−0,06, +1,32] | +0,62 [−0,08, +1,36] |
| (0,90, sıkı) | +1,19 [−0,36, +3,07] | +1,44 [−0,60, +3,80] | +0,83 [−0,49, +2,35] | +0,87 [−0,48, +2,44] |

- (0,90, gevşek) hücresinde açık iş, dört kolda da ortalamada haftada yaklaşık 0,6–1,0 iş artar. Bu, kalibrasyondaki eğilimle (+0,7 ile +1,5) aynı yöndedir.
- **Not (protokolde öngörülmemiş gözlem):** (0,90, sıkı) hücresinde de ortalama eğim pozitiftir (+0,83 ile +1,44), ama aralıkların dördü de 0'ı içerir. Kalibrasyonda (3 geçmiş) bu hücre P15 ölçütünü sağlamıştı. Protokol "doygunluğa yakın bölge" notunu yalnız (0,90, gevşek) hücresi için koyar; bu rapor notu genişletmez. Ama bu hücrenin sonucu da eğilimle birlikte okunmalıdır. Bu bir iddia değildir; hücrede durağanlık bu koşuyla gösterilmiş değildir.

## 4. İkincil ölçütler (§5.4; betimleyici, düzeltilmemiş %95 küme bootstrap aralığı, iddia desteklemez)

Dönem başına, 384 sayılan dönem üzerinden kol ortalaması.

| Ölçüt | QIT | EDD vekili | SPT vekili | BEST_RULE vekili |
|---|---|---|---|---|
| Zamanında teslim oranı | %79,8 [78,9, 80,8] | %63,7 [58,9, 67,9] | %73,8 [72,5, 75,0] | %74,8 [73,3, 76,2] |
| Toplam gecikme (dk) | 9793 [5770, 14 709] | 14 600 [8305, 22 336] | 13 242 [9190, 18 029] | 10 960 [6875, 15 930] |
| En büyük gecikme (dk) | 2133 [1360, 3067] | 785 [612, 994] | 3933 [2888, 5124] | 2649 [1654, 3834] |
| Dönem sonu açık iş | 11,5 [10,2, 13,0] | 12,7 [10,8, 14,9] | 11,4 [10,2, 12,8] | 11,5 [10,3, 12,9] |
| Ortalama akış süresi (dk) | 1028 [962, 1100] | 1195 [1048, 1368] | 991 [940, 1047] | 1001 [947, 1059] |
| Toplam hazırlık (dk) | 1071 [1035, 1108] | 1133 [1096, 1170] | 1131 [1093, 1170] | 1136 [1095, 1178] |
| Kullanım, hazırlık hariç | 0,816 [0,803, 0,830] | 0,818 [0,805, 0,832] | 0,818 [0,805, 0,832] | 0,818 [0,805, 0,832] |
| Kullanım, hazırlık dahil | 0,872 [0,859, 0,885] | 0,877 [0,864, 0,891] | 0,877 [0,864, 0,891] | 0,877 [0,864, 0,891] |
| Acil siparişte zamanında teslim | %25,2 [22,8, 27,6] | %18,4 [16,0, 20,9] | %9,9 [8,3, 11,6] | %19,2 [17,0, 21,7] |
| Plan oynaklığı | 0,435 [0,408, 0,464] | 0,379 [0,355, 0,404] | 0,435 [0,414, 0,456] | 0,410 [0,388, 0,433] |

- **En büyük gecikme ("aç kalma" göstergesi):** QIT kolunun en büyük gecikmesi EDD vekilinden yüksektir (2133 dk ve 785 dk). `min_tardy_jobs` zaten gecikmiş işleri öteleyebilir; protokol (§5.4) bu riski bu ölçütle izlemeyi öngörmüştü. Bu gözlem birincil hükmü değiştirmez. Ama pilot veride geciken işin ne kadar geciktiği önemliyse ayrıca değerlendirilmelidir.
- **Acil siparişler:** dört kolda da acil siparişlerin çoğu gecikir (%10–%25). Acil işin teslim payı `c_acil = 1,5` (P8, `ASSUMPTION`) ve acil siparişin bir sonraki vardiya başını beklemesi (P13, `ASSUMPTION`) bu düzeye katkı verir.
- **Plan oynaklığı:** QIT kolunun planı ardışık yeniden planlamalarda EDD ve BEST_RULE vekillerinden daha çok değişir; SPT vekiline eşittir.

### 4.1 Çözücü ve yeniden planlama

| Ölçüt | QIT | EDD vekili | SPT vekili | BEST_RULE vekili |
|---|---|---|---|---|
| Çözüm süresi ortancası / p95 / en çok (s) | 0,086 / 10,10 / 10,55 | 0,0001 / 0,0005 / 0,006 | 0,0001 / 0,0004 / 0,009 | 0,0003 / 0,0010 / 0,009 |
| Çözümde açık iş ortancası / en çok | 6 / 57 | 6 / 76 | 6 / 47 | 6 / 50 |
| Tepe bellek (MiB) | 94,9 | 29,7 | 29,8 | 29,7 |
| Tetik: vardiya / arıza | 4700 / 1799 | 4697 / 1801 | 4696 / 1795 | 4698 / 1802 |

- BEST_RULE vekili 6500 yeniden planlamanın 5035'inde EDD, 1465'inde SPT planını seçti.
- **10 s sınırına ulaşan QIT çözümleri:** 580/6499 (%8,9). Hücreye göre: (0,80, gevşek) 2, (0,80, sıkı) 41, (0,90, gevşek) 136, (0,90, sıkı) 401. Bunların 575'inin çözücü durumu `OPTIMAL`, 5'inin `FEASIBLE`'dır. `min_tardy_jobs` sözlük sıralıdır (`qit_solver/scheduling.py:793`); süre büyük olasılıkla toplam gecikme eşitlik bozucusu aşamasında doldu. Bu rapor bunu doğrulamadı (açık soru 3).
- **QIT kolunun geçmiş başına süresi (hücreye göre toplam / ortanca / en çok, s):** (0,80, gevşek) 184 / 10,2 / 71,7; (0,80, sıkı) 741 / 24,4 / 213,5; (0,90, gevşek) 1606 / 15,9 / 897,2; (0,90, sıkı) 4587 / 332,0 / 1041,2. Üç vekil kolun toplamı 23,6 s.

## 5. Sapma kaydı (§6)

| # | Tarih (UTC) | Ne oldu | Neden | Etki |
|---|---|---|---|---|
| D1 | 2026-12-17 10:39:40 | İlk başlatma denemesi, koşucu `import ortools` satırında (`run_507_synthetic_pilot.py:460`) `ModuleNotFoundError` ile durdu. | Başlatıcı, `python3 -I` ile çağırmıştı. `-I` kullanıcı `site-packages` dizinini kapatır; OR-Tools orada kurulu. | Çıktı dizini oluşmadı, hiçbir akış üretilmedi ve çözülmedi. Manifestte bu denemenin satırı yoktur. §6'ya göre bu, koşu değil ön koşul başarısızlığıdır. 16 s sonra aynı argümanlarla `python3 -E -B` kullanılarak başlatıldı (10:39:56). Kayıt: `launch_attempt1_import_error.log` (§7). |
| D2 | 10:40–12:39 | Koşu boyunca makinede başka oturumların ağır işleri çalıştı. Dakikalık 119 örneğin 102'sinde bir PyTorch eğitim işinin veri işçileri (`pt_data_worker`), 75'inde eğitim süreci (`python`, %100'ü aşan CPU), 10'unda `llama-server` ve birkaç örnekte başka test ikilileri %50'nin üstünde CPU kullandı. 1 dakikalık yük ortalaması: ortanca 4,88, en çok 19,14 (20 CPU). | §8.2 adım 7 koşu boyunca başka ağır işin çalışmamasını ister. `flock` yalnız QIT koşularını sıraya koyar. Bu süreçler yürütücü oturumun değildi ve yürütücü onlara dokunmadı. Koşu başında makine boştu: yürütücü 10 dakika bekledi ve iki ardışık ölçümde yük < 4 iken, %50'nin üstünde CPU kullanan süreç yokken başlattı (`wait_quiet.log`). | **Etki: sınırlı; yön büyük olasılıkla QIT aleyhine; büyüklüğü ölçülmedi** (§7, "Kollar arasında donanım ya da yük farkı"). Yük her çözümle kaydedildi (QIT çözümlerinde 1 dk yük ortanca 1,27, en çok 19,61). Vekil kollar süreye duyarsızdır. **Koordinatör analizi ([PR #512 yorumu 7806870756](https://github.com/itopall/QIT/pull/512#issuecomment-7806870756), ham `replans.jsonl`'dan):** 6499 QIT çözümünün 6494'ünde çözücü durumu `OPTIMAL`; `min_tardy_jobs` sözlük sıralı olduğu için bu, birinci aşamanın (geciken iş sayısı) kanıtlanmış en iyi olduğunu gösterir. Yük bu çözümlerde geciken iş sayısını değiştiremez; yalnız eşitlik bozucu aşamasını (toplam gecikme) ve 5 `FEASIBLE` çözümü etkileyebilir. Açık iş ≥ 20 olan çözümlerde 10 s sınırına ulaşma oranı yük bandına göre %84 (yük < 2), %94 (2–5), %100 (≥ 5). Bu ilişki problem boyutuyla karışıktır, nedensel değildir. Eşitlik bozucusunun daha az iyileştirilmesi QIT'i kötüleştirebilir ama iyileştiremez; bu yüzden yön büyük olasılıkla QIT aleyhinedir. Kapalı döngüde bu kesin kanıtlanamaz. Koordinatör sapmayı kabul etti; hüküm geçerli. Sonuç bu koşunun gözlemidir (§2). |
| D3 | — | Koşu 7143,9 s sürdü; kalibrasyondan çıkan tahmin yaklaşık 50 dakikaydı. | (0,90, sıkı) hücresinin QIT kolu kalibrasyondan çok daha yavaştı (4587 s, geçmiş başına en çok 1041 s). | Sapma değildir: protokol tahmini süre sınırı saymaz (§8.1). Hiçbir geçmiş × kol 4 saatlik alt süreç sınırına yaklaşmadı. |
| D4 | — | Ham çıktı protokolün belirttiği `reports/507_synthetic_pilot/` altına yazıldı, ama depoya commit'lenmedi; depo dışına kopyalandı (§7). | Koordinatör görev tanımı ham dosyaların depoya girmemesini istedi. R3 ve R4 ham dosyalarını commit'lemişti. | Protokol sapması değildir: protokol yazma yerini belirtir, commit'i belirtmez. `reports/507_synthetic_pilot/` `.gitignore`'a eklendi; ham dosyalar `/home/vest/qit_archives/` altında arşivlendi (§7). |

**Değişmeyenler:** mühürden sonra §1–§7 değişmedi; protokol koşudan sonra hiç değişmedi. Ölçüt, aile, düzeltme yöntemi, tohum, süre sınırı ve kollar değişmedi. Hiçbir geçmiş eklenmedi ya da çıkarılmadı. Koşu bir kez yapıldı (D1 koşu değildir). Ara analiz yapılmadı.

## 6. İddia denetimi

| Cümle | Gerektirdiği etiket | Durum |
|---|---|---|
| §1'deki iddia tavanı cümlesi (sayılarla) | `SIM`, sealed | `SUPPORTED`: ön kayıtlı aile, Holm kararı ve Bonferroni aralıkları |
| "H1 `SUPPORTED`, H2 `SUPPORTED`" | `SIM`, sealed | `SUPPORTED` (bu üreteç, bu 48 geçmiş, bu ayarlar) |
| "QIT aramanın katkısı, kural seçmenin ötesindedir" (H2'nin anlamı) | `SIM`, sealed | `SUPPORTED_AT_LOWER_LABEL`: yalnız "bu sentetik geçmişlerde BEST_RULE **vekilinden** yüksek" biçiminde söylenebilir |
| İkincil ölçütler ve hücre ayrımı | — | Betimleyici, düzeltilmemiş; hiçbir iddiayı desteklemez |
| "QIT bir şirketin planlamasından X puan iyidir" ya da parasal kazanç | `LIVE` ya da gerçek veri | `NOT_SUPPORTED`, **yasak** (§2). Bu raporda yoktur. |
| Üretim ayarı (1 GiB, 2 iş parçacığı) için sonuç | o ayarda koşu | `NOT_SUPPORTED`: K2 (a) 512 MiB, 1 iş parçacığı (§2) |
| SP ile R1–R4 ya da #460 arasında "X puan iyileşme" | aynı örnekler ve döngü | `NOT_SUPPORTED` (§2) |
| (0,90, gevşek) hücresinin uzun dönem ortalaması | durağan bölge | `NOT_SUPPORTED`: doygunluğa yakın bölge, yalnız 8 sayılan haftalık pencere |

**Denetim kontrolleri:**

- Taban her yerde "vekil" sözcüğüyle anılır. "Şirket planı", "mevcut planlama" ve "planlamacı" sözcükleri taban için kullanılmaz.
- `ASSUMPTION` işaretli parametrelere (P1 gerçekçiliği, P3, P8–P14, P16) dayanan her sonuç o varsayımlara koşulludur. Başka yük, arıza, acil sipariş ya da teslim tarihi desenlerine ve üretecin kapsamadığı özelliklere (çok operasyonlu rotalar, vardiya takvimi, öncelik ağırlıkları, makineye bağlı hazırlık, `m ≠ 4`, bilinmeyen onarım süreleri, iptal) genelleme yapılmaz.
- Bit düzeyinde tekrar üretilebilirlik iddia edilmez: 10 s sınırı duvar saatidir ve koşu sırasında makine yükü değişti (D2).
- Süre ve bellek ölçümleri bu donanıma özgüdür ve betimleyicidir.
- Kuantum ya da sezgisel (LNS) çözücü hakkında hiçbir iddia yoktur.
- Rapordaki her iddia cümlesi `SIM` etiketinin tavanında ya da altındadır.

## 7. Ham dosyalar ve SHA-256

Ham dosyalar depoya girmez; `reports/507_synthetic_pilot/` `.gitignore`'dadır.

- **Kalıcı arşiv (`AGENTS.md` §6):** `/home/vest/qit_archives/qit_507_sp_result_20261217.tar.zst` (452 KiB), SHA-256 `4057741644f1a3a5c26f221963ad520f22512fe3ce5d22ec89a551d2e2066bd8`. Arşiv `/home/vest/skill-staging/507-result/` dizinini (`pr_body.md` hariç) içerir. Doğrulama: `zstd -t` PASS, `tar --zstd --compare` PASS, geçici dizine çıkarılan iç `MANIFEST.sha256` 14/14 `OK`. Özet `/home/vest/qit_archives/ARCHIVE_MANIFEST.sha256`'da, kayıt `/home/vest/qit_archives/ARCHIVE_INDEX.md` §1 satır 4'te. Açmadan listeleme: `tar --zstd -tf /home/vest/qit_archives/qit_507_sp_result_20261217.tar.zst`.
- **Çalışma kopyaları:** koşucunun yazdığı yer (`reports/507_synthetic_pilot/`, izlenmez) ve `/home/vest/skill-staging/507-result/` (silinmedi). Kopyanın `MANIFEST.sha256` dosyası `sha256sum -c` ile denetlendi: 14/14 `OK`.

Aşağıdaki yollar arşivin içinde `507-result/` önekiyle yer alır.

| Dosya | SHA-256 |
|---|---|
| `run/runs.jsonl` (192 satır) | `3ffdbabe668c7908ebb784d9921bc15f1ae611f6c0fd53e99a8bc78148cfb6dd` |
| `run/periods.jsonl` (1536 satır) | `818f483804c34a289823e116dbdc2aade58a6078c4fbdbf1385b73f863f94b2e` |
| `run/replans.jsonl` (26 588 satır) | `87cdde5225269e893169684a8f35aaafce1a92f119245585332f13da6afd27c7` |
| `run/manifest.jsonl` (1 satır) | `ab30fc9dbe487265889e512d8a0ab2ea1fe2d56c6916e33e7d7937a3ba89d453` |
| `run/analysis.json` | `91176fef517347ee3661c48f07ffff8cc317ec2c8d821507eab21fd4d3a8d25b` |
| `run/analysis.md` | `be97207fd05a3ffeb475f55587bf7c6f8a826438bfd2948fc4b26246dd21a0be` |
| `run.log` (koşucu çıktısı) | `636685fed081543765870c2612d1fd2719bc03fe80ce531778351ec2b1f1b1c7` |
| `launch_attempt1_import_error.log` (D1) | `4e06319f42a3e77eb5ba86922ad6b4e338386546cb5589b3071b271b30be8241` |
| `loadavg_start.txt` | `c84161e34baa00be2f63f947ba84bb0742449a4bbe1bffa74ecc7fb29dfb45e6` |
| `loadavg_during.log` (D2) | `3a56a94d494e31642697e387f0f8e8034bfae40284e85e026a8d0eebb1431c05` |
| `wait_quiet.log` | `0a9c7ab291d0bae2b6eaeb5741d8d58bc1a4d84a944f88be7d7a998b121eb698` |
| `launch.sh` (başlatıcı) | `da5a3c66cecf91f37658e4419869deefeb521800afb0bb22efe741cbcf3726af` |
| `loadwatch.sh` | `150b3ae3d044749b03862c8f6aec2e7522e0f022abc998e1761170c73ffe33a7` |
| `wait_quiet.sh` | `df1b81ba354f327ca72d76cefc8f74702c7d17be3349c80030f7d56b48656b33` |

**Manifest ve mühür tablosu karşılaştırması:**

| Dosya | Koşu manifesti (mühür tablosundaki tam değerle aynı) |
|---|---|
| `qit_solver/scheduling.py` | `8d6004a306d39139aa95ed4f93ff22165186edcb9ef474b398d547103f71d274` |
| `qit_solver/dispatching.py` | `dcc8fd708d58d19924b974acd30b6d8e2c67a859f984650b941aaf935a522c3b` |
| `scripts/gen_507_synthetic_pilot.py` | `b106df24fff1e9549790ff8613a0d94b34657d1becbeb5f681b89021cd23745e` |
| `scripts/sim_507_rolling_horizon.py` | `74dfdd0df4736fdfad033d6f062084435a4fc7070ff0594f5b4786abdf516b5c` |
| `scripts/run_507_synthetic_pilot.py` | `f306f39384b82c36346a741924dcb8f05751e2fd8cf622270a532856e5d9d0fb` |
| `scripts/analyze_507_synthetic_pilot.py` | `73cf7322c840247b51faf83fe51613dc9b3bc538e179d8b4bab28e34ca5f961c` |

Altı değer de mühür tablosundaki tam değerlerle karakter karakter aynıdır. Koşudan önce aynı altı değer çalışma ağacında `sha256sum` ile ayrıca denetlendi. Analiz aynı mühürlü betikle, mühürlü ayarlarla (10 000 yeniden örnekleme, tohum 507) bir kez çalıştırıldı.

## 8. Yeniden kullanım için çıktılar

### 8.1 #380 (§9.3: pilot verisine yeniden kullanılabilir parçalar)

Bu koşu hattın uçtan uca çalıştığını gösterir: üreteç → kayan ufuk simülatörü → dönem kesme → küme bootstrap ve Holm → rapor. 192 koşunun hepsi `OK`, bağımsız denetim hatası 0. Pilot verisine geçerken:

- **Değişmeden kullanılabilir:** §5.1 dönem kesme ve birincil ölçüt (fiili bitiş zamanlarına uygulanır), `analyze_507_synthetic_pilot.py` içindeki küme bootstrap, bootstrap p değeri, Holm ve Bonferroni fonksiyonları, rapor tablolarının biçimi.
- **Eşleme gerekir:** iş tablosu (iş kimliği, geliş/serbest bırakma, teslim, aile, uygun makineler, makine başına işlem süresi, fiili bitiş) ve makine olay tablosu (arıza, bakım). `build_problem` bu iki tabloyla çalışır.
- **Kullanılmaz:** sentetik üreteç ve simülatör. #380 geriye dönük bir karşılaştırmadır.
- **Bu koşudan ders:** en büyük gecikme QIT kolunda EDD vekilinden yüksek çıktı (§4). Pilot protokolünde bu ölçütün ikincil olarak tutulması önerilir. Pilotta bağımsız birim ayrıca tanımlanmalıdır.

### 8.2 #361 ve #372 (§5.5: gerekçeli varsayım girdileri)

Bu değerler `ASSUMPTION` olan P13'e (vardiya başı + arıza anında yeniden planlama) dayanır. Kullanıcı davranışının ya da gerçek yükün ölçümü değildir; bu donanımda, 10 s ve 1 iş parçacığıyla ölçülmüştür.

- **Yeniden planlama sıklığı:** geçmiş-hafta başına 13,85 çağrı (`EMPTY` dahil), 13,54 çözüm. Haftalık 10 vardiya başı ve ortalama yaklaşık 3,7 arıza tetiği. Çözümlerin %72'si vardiya, %28'i arıza tetiklidir. Bu, 4 makineli bir atölyede günde yaklaşık 2,7 çözücü çağrısıdır.
- **Çözüm süresi dağılımı (QIT, 6499 çözüm):** ortanca 0,086 s, p90 3,69 s, p95 10,10 s, p99 10,24 s, en çok 10,55 s. %8,9'u 10 s sınırına ulaştı; yükün yüksek ve teslimin sıkı olduğu (0,90, sıkı) hücresinde bu oran %24'tür (401/1658).
- **Çözüm başına açık iş:** ortanca 6, en çok 57. Tepe bellek en çok 94,9 MiB.
- **#361 (K1 yük hedefi) için yorum:** bu sıklıkta istek yükü çok düşüktür; eşzamanlılık tavanı (2 çözücü alt süreci) bu senaryoda bağlayıcı olmaz. Ama p95 süre sınıra dayanır: kullanıcı yaklaşık 20 isteğin 1'inde 10 s bekler.
- **#372 (K4 kullanıcı davranış modeli) için yorum:** olay güdümlü yeniden planlamada istek anları vardiya başlarında kümelenir; arıza tetikleri düzensizdir. Bu bir varsayım modelidir.

## 9. Koşulan ve koşulmayanlar

- **Koşulan:** ön kontrol (disk 69 GB boş, kilit boşta, 6 SHA-256 eşleşmesi, temiz ağaç `5dfb86b`, makine boşken başlatma); sayılan koşu (bir kez, 192/192 `OK`); mühürlü analiz (bir kez); ham dosyaların kopyası ve `sha256sum -c` denetimi; `.tar.zst` arşivi ve doğrulaması (§7); yetim süreç denetimi (süreç grubu bittikten sonra grupta süreç yok, kilit boş).
- **Koşulmayan:** birim test paketi (kod değişmedi; mühürlü kod PR #509 ve #511'de sınanmıştı); 575 `OPTIMAL` ama 10 s'ye ulaşan çözümün aşama ayrımı (açık soru 3); D2 yükünün sonuca etkisini ölçen bir deney (koşu ikinci kez yapılmaz).

## 10. Açık sorular

1. **D2 (yabancı yük):** koordinatör, §8.2 adım 7'nin ihlalini kabul ediyor mu? Protokol bu durum için bir `INCONCLUSIVE` kuralı koymaz; hüküm Holm kararından çıkar. **Yanıt:** koordinatör kabul etti, hüküm geçerli ([PR #512 yorumu 7806870756](https://github.com/itopall/QIT/pull/512#issuecomment-7806870756); gerekçe D2 satırında).
2. **(0,90, sıkı) hücresindeki pozitif açık iş eğilimi:** bu gözlem #380'in pilot protokolünde ya da sonraki bir ön kayıtta hücre tanımına girmeli mi? Bu rapor protokoldeki notu genişletmedi. **Yanıt (koordinatör):** bu raporda not olarak kalır; #380'in pilot protokolü yazılırken açık iş eğilimi hücre tanımına girer (PR gövdesindeki #380 yorum taslağına eklendi).
3. **10 s'ye ulaşan `OPTIMAL` çözümler (575):** süre gerçekten eşitlik bozucusu aşamasında mı doldu? Gerekirse ayrı bir teşhis issue'su açılabilir; bu raporun hükmünü etkilemez. **Yanıt (koordinatör):** ham veri `tie_breaker_status` alanını tutmadığı için bu varsayım bu koşudan doğrulanamaz; ayrı issue kararı sahibindir, bu PR'da yapılacak bir şey yok.
4. **Ham dosyalar:** `reports/507_synthetic_pilot/` `.gitignore`'da değil. R3 ve R4 ham dosyalarını commit'lemişti; SP'de commit'lenmedi. Kalıcı arşiv yeri (`/home/vest/qit_archives/` `.tar.zst` standardı) koordinatörün kararıdır. **Yanıt (koordinatör):** dizin `.gitignore`'a eklendi ve ham dosyalar arşivlendi (§7).
