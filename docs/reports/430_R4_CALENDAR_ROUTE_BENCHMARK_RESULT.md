# #430 — Takvimli ve Çok Operasyonlu Sentetik Karşılaştırma, R4: Sonuç ve İddia Denetimi

- **Ön kayıt:** `docs/reports/430_R4_CALENDAR_ROUTE_BENCHMARK_PROTOCOL.md` (PR #457, `main` `b4a9d10`). Koşudan sonra değişmedi. Belgenin `Durum` satırı mühürlendiği hâliyle (`AWAITING_RUN_APPROVAL`) kalır; K5 onayı aşağıda kayıtlıdır.
- **Evidence label:** `synthetic / open loop / pre-registered`. **Yalnız sentetik veri; gerçek şirket değeri iddiası değildir.**
- **Koşu:** 2026-12-14, 10:02:04–11:19:16 UTC (4631,7 s). Çalışma ağacı `main` `b4a9d10`, sınanan çözücü PR #456 merge commit'i `0c1fddd`. OR-Tools 9.15.6755, Python 3.10.12, i7-13650HX (20 CPU), `RLIMIT_AS` 1 GiB, 10 s, **2 iş parçacığı**, `flock` altında. Başlangıç denetimi `PASSED`, çözücü kimlik denetimi `PASSED`, izlenen ağaç temiz (`tracked_tree_clean: true`). Kesinti yok (`skipped_already_done: 0`).
- **K5 (çalıştırma onayı):** proje sahibi 2026-12-14'te sohbette "Evet, R4'ü koş" dedi ([#430 yorumu](https://github.com/itopall/QIT/issues/430#issuecomment-7694736036)). K1–K4 aynı gün, ön kayıt PR'ından önce onaylanmıştı. Bu satırı Claude yazdı.
- **Durum etiketi:** `AGENT_REPORTED`. İnceleme koordinatör oturumunda; merge ve kabul insan operatördedir.
- **Ham kanıt:** `reports/430_r4_calendar_routes/` — `results.jsonl` (SHA-256 `65b67103…07b6`), `results.manifest.jsonl` (`7ed25aa7…7ddb`), `summary.json` (`9edf6c84…b79c`), `run.log` (`1e9ac13b…6435`). Tam değerler §6'da.

## 1. Sonuç

480 örnek, 1440 kol koşusu kayıtlıdır: EDD 480/480, SPT 480/480 ve sıcak CP-SAT 480/480 `OK` ve `VALID`. Alt süreç zaman aşımı (`WORKER_TIMEOUT`) 0, sıfırdan farklı çıkış kodu 0.

**H1 `SUPPORTED`:** 480/480 `MET`, 0 `VIOLATION`, 0 `EXCLUDED`. Her örnekte:
1. CP-SAT bağımsız doğrulayıcıdan `VALID` çizelge döndürdü,
2. sıcak başlangıç tam ipucuyla uygulandı (`APPLIED`, `hinted_variables == model_variables`; ipucu kuralı 451 örnekte SPT, 29 örnekte EDD),
3. geciken iş sayısı min(EDD, SPT)'yi aşmadı.

Ön kayıttaki karar kuralına göre **#430 kapanmaya adaydır**; kapanış sahip kararıdır (§1).

### 1.1 `solution_source` ve geri dönüşler

| Grup | `CP_SAT_SEARCH` | `WARM_START_PLAN` |
|---|---|---|
| rota=1, takvim yok | 120 | 0 |
| rota=1, takvim var | 120 | 0 |
| rota=2, takvim yok | 100 | 20 |
| rota=2, takvim var | 100 | 20 |
| **Toplam** | **440** | **40** |

- 40 geri dönüşün **hepsinin** nedeni `MODEL_SIZE_LIMIT`. `CP_SAT_NO_SOLUTION_IN_TIME_LIMIT` ve `CP_SAT_MEMORY_ERROR` sıfır.
- Geri dönüşlerin hepsi dört hücrede: n=100, hazırlık var, rota=2 (m ∈ {3, 6}, takvim yok/var), hücre başına 10/10. Geliştirme ızgarasında da geri dönüşler aynı hücrelerdeydi.
- Bu 40 örnekte CP-SAT araması koşmadı. Model kuruldu ve ipucu uygulandı, ama boyut koruması tahmini tepe adres alanının bütçeyi (870,4 MiB = 1 GiB × 0,85) aştığını gördü ve doğrulanmış kural planı döndü. Bu örneklerde H1 yapısal olarak sağlanır: geciken iş sayısı 40/40 örnekte min(EDD, SPT)'ye eşittir.
- **Tahmin / bütçe oranı (`MODEL_SIZE_LIMIT`, n = 40):** en küçük 1,249, ortanca 1,390, en büyük 2,018. Rota=2 ve takvim yok: 1,340 / 1,390 / 1,424 (n = 20). Rota=2 ve takvim var: 1,249 / 1,624 / 2,018 (n = 20). CP-SAT aramasının koştuğu 440 örnekte en büyük oran 0,853 oldu. Eşiğe yakın sınır örneği yok: en yakın geri dönüş bütçenin %25 üstünde, aramanın koştuğu en yakın örnek %15 altında.

### 1.2 Betimleyici ölçütler (hiçbir iddiayı desteklemez)

Zamanında teslim oranı farkı, puan. Hücre içinde katmanlı yüzdelik bootstrap %95 aralığı (10 000 yeniden örnekleme, tohum 430).

| Grup | n | CP-SAT − EDD | CP-SAT − SPT |
|---|---|---|---|
| Tümü | 480 | +29,66 [29,04; 30,30] | +13,70 [13,41; 14,00] |
| rota=1, takvim yok | 120 | +22,13 [20,96; 23,32] | +14,47 [13,94; 15,02] |
| rota=1, takvim var | 120 | +29,97 [28,69; 31,26] | +14,40 [13,85; 14,97] |
| rota=2, takvim yok | 120 | +32,88 [31,55; 34,26] | +13,77 [13,15; 14,39] |
| rota=2, takvim var | 120 | +33,67 [32,50; 34,82] | +12,18 [11,53; 12,85] |

- Ortalama zamanında teslim: CP-SAT %77,45, SPT %63,75, EDD %47,79.
- CP-SAT 433/480 örnekte iki kuralın iyisinden kesin daha az geciken iş verdi. Kalan 47 örnekte eşittir; 40'ı geri dönüş örneğidir. Geri dönüşler çıkarılınca 433/440 örnekte kesin iyidir.
- CP-SAT durumu: 413 `FEASIBLE`, 67 `OPTIMAL`. `OPTIMAL` örneklerin 65'i rota=1 hücrelerinde.
- Ortalama CP-SAT süresi 9,54 s. Geri dönüş örnekleri 1,3–7,5 s'de biter (model kurulumu ve boyut tahmini), bu yüzden rota=2 grubunda ortalama düşüktür (8,70 s ve 9,50 s).
- En yüksek alt süreç RSS'i 453 304 KiB (≈ 443 MiB; rota=1, takvim var). 1 GiB tavanın altında; `bad_alloc` yok.

## 2. Ön kayıtlı denetimler

| Denetim | Sonuç |
|---|---|
| Örnek sayısı (§3) | 480 planlandı, 480 kayıtlı |
| Tohumlar (§3) | 31–40; manifestte `evaluation_seeds` |
| Ön koşul ve başlangıç denetimi (§8) | `preflight: PASSED` |
| Sınanan çözücünün kimliği (§8) | `solver_identity_check: PASSED`. `qit_solver/scheduling.py` `27a9d26f…e3`, `qit_solver/dispatching.py` `dcc8fd70…3b`; ikisi de `0c1fddd` ile aynı |
| İzlenen ağaç (§8) | `tracked_tree_clean: true` |
| Kaynak ve süre (K3) | `rlimit_as_bytes` 1073741824, `cp_sat_workers` 2, `cp_sat_time_limit` 10,0 |
| Kollar (K4) | EDD, SPT, CP_SAT; soğuk kol yok |
| Dışlama payı (§1) | 0 / 480 (sınır %1) |
| Kural tabanı başarısızlığı (§6) | 0 |

## 3. Sapma kaydı

- **Ölçüt, örneklem ve analiz:** sapma yok. §5 değişmedi; analiz `scripts/analyze_430_r4_calendar_routes.py` ile ön kayıttaki varsayılanlarla koşuldu.
- **Çalışma ağacı ile sınanan commit farkı:** koşu `main` `b4a9d10`'da yapıldı (PR #457 merge). Sınanan çözücü PR #456 merge commit'i `0c1fddd`. İki commit arasındaki fark yalnız R4'ün beş dosyası: protokol, üreteç, koşucu, analiz ve testler. `qit_solver/` altında fark yok (`git diff --stat 0c1fddd b4a9d10 -- qit_solver` boş). Bu, §8'in öngördüğü yoldur, sapma değildir. Koordinatör incelemesinde not edildiği için burada kayıtlıdır.
- **Makine yükü (§7):** koşu sırasında makinede başka işler çalıştı. Örnek başına kaydedilen 1 dakikalık yük ortalaması en düşük 1,54, ortanca 2,34, en yüksek 9,27 (20 CPU). Etkisi `UNKNOWN`. H1 bir yapısal garanti olduğu ve 0 ihlal çıktığı için yük H1 kararını değiştirmez. Betimleyici farklar ve süreler yüke duyarlı olabilir.
- **Boyut koruması katsayıları:** yalnız geliştirme tohumlarında (9101–9103) belirlendi ve değerlendirme tohumlarına bakılmadan donduruldu (§3, §7). Değerlendirme koşusundan sonra değiştirilmedi.

## 4. İddia denetimi

**Kurulabilen en güçlü cümle (ön kayıt §2):** "§3'teki üreteçle üretilen 480 sentetik örnekte (açık döngü, ön kayıtlı; takvimli ve iki aşamalı rotalı hücreler dahil), 10 s, 2 iş parçacığı ve 1 GiB tavanla sıcak başlangıçlı CP-SAT `min_tardy_jobs` hiçbir örnekte EDD ve SPT'nin iyisinden daha çok geciken iş vermedi."

Sınırlar:

- **Geri dönüş örnekleri:** 40 örnekte (n=100, hazırlık, rota=2) sonuç CP-SAT aramasının değil, boyut korumasının döndürdüğü EDD/SPT planının sonucudur. Bu örnekler için "CP-SAT çözdü" denemez. H1 bu örneklerde yapısal olarak kolay sağlanır (§7). Bu hücrelerde 1 GiB tavanla CP-SAT araması hiç koşmadı; CP-SAT'ın orada bir kazancı ölçülmedi.
- **Fark cümlesi kurulamaz:** "CP-SAT kurallardan X puan iyidir" denemez. §1.2'deki farklar betimleyicidir ve makine yüküne duyarlıdır.
- **Genelleme sınırı:** üretecin kapsamadığı özelliklere genelleme yapılamaz: serbest bırakma zamanları, ikiden çok aşamalı rota, öncelik ağırlıkları, makineye bağlı hazırlık, n > 100, m > 6, başka takvim desenleri, 1 GiB dışı tavan.
- **Tekrarlanabilirlik:** 2 iş parçacıklı CP-SAT koşuları tekrarlanamaz; sayılar bu koşunun gözlemidir.
- **Koşular arası karşılaştırma:** R1–R4 farklı örneklerdedir; koşular arası fark cümlesi kurulamaz.
- **Kanıt sınıfı:** HTTP yığını kullanılmadı (doğrudan Python çağrısı). Üretimde geri dönüş planı kanıtta `VALIDATED_FEASIBLE_HEURISTIC` olarak sınıflanır (PR #456); bu koşu o sınıflamayı ayrıca sınamaz.

## 5. Açıklar

- n=100, hazırlık ve rota=2 hücrelerinde 1 GiB tavanla CP-SAT araması koşamıyor; boyut koruması kural planına dönüyor. Bu hücrelerde CP-SAT'tan kazanç istenirse model küçültmesi ya da daha yüksek tavan gerekebilir. Bu ayrı bir iştir, #430'un kapanış ölçütü değildir.
- #430'un kapanışı sahip kararıdır. Bu rapor yalnız ön kayıtlı ölçütün sağlandığını gösterir.

## 6. Ham dosyaların SHA-256 değerleri

```
65b67103dc9be6a313e0b07b6614408036c729265d0a87aeff52a7a2dfb707b6  reports/430_r4_calendar_routes/results.jsonl
7ed25aa7ddf62ac64f545347cedfccef987b2441e68f30cf2eb456d7b50b7ddb  reports/430_r4_calendar_routes/results.manifest.jsonl
9edf6c848f295a18dc8ace589ce767572974c52662d61d9b2c8a6056b61bb79c  reports/430_r4_calendar_routes/summary.json
1e9ac13b6da010f1ea7c5aa1dbbcba9586339a7ae9a9a7af1b23e39b0aa06435  reports/430_r4_calendar_routes/run.log
```

`summary.json`, analiz betiğinin bu koşu üzerindeki çıktısıdır (`env -u PYTHONPATH /usr/bin/python3 -E -B scripts/analyze_430_r4_calendar_routes.py reports/430_r4_calendar_routes/results.jsonl`). `results_sha256` alanı `results.jsonl` değeriyle aynıdır.
