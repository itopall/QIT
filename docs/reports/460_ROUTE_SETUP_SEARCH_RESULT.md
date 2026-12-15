# #460 — Rota + Hazırlık Hücrelerinde CP-SAT Araması: Sonuç Raporu

- **Issue:** #460. Ön kayıt: [`460_ROUTE_SETUP_SEARCH_PROTOCOL.md`](460_ROUTE_SETUP_SEARCH_PROTOCOL.md) (PR #479).
- **Mühür:** `9e8bbf60f5378aa9e98ed507a036a7495a930110`. Bu commit #479'un `main`'e merge commit'idir (2026-12-15T11:32:46Z). Mühür dosyasının SHA-256 değeri `12932b388ce99b0daab25e5b7a67a121f5f931db5d1fa3fcdcebe55d6a8d971a`.
- **Onaylar:**
  - K1–K5 sahip onayıyla (K4 = seçenek A): [yorum](https://github.com/itopall/QIT/pull/479#issuecomment-7733060081).
  - K6 (çalıştırma): [yorum](https://github.com/itopall/QIT/issues/460#issuecomment-7733560885).
- **Koşu:** 2026-12-15, 11:39:00–12:57:24 UTC (4 704 s). Kesinti olmadı. 160/160 örnek koşuldu, 480 kol koşusu yapıldı.
- **Yürütücü:** Claude (yürütücü oturum). İnceleme koordinatör oturumunda; merge proje sahibindedir.
- **Kanıt etiketi:** `synthetic` / `open` / `sealed`. Yalnız sentetik veri kullanıldı. Gerçek şirket değeri ya da kuantum iddiası kurulmaz.

## 1. Kararlar

Bonferroni uygulandı (aile 4 hipotez, her biri α = 0,0125). Aralıklar iki yanlı %98,75'tir.

| Hipotez | Katman | Sonuç | Aralık (%98,75) | Eşik | Karar |
|---|---|---|---|---|---|
| H1₃ | m=3 (80 örnek) | 68/80 arama (%85,0) | [0,725; 0,934] | alt sınır ≥ 0,80 | **`NOT_SUPPORTED`** |
| H1₆ | m=6 (80 örnek) | 74/80 arama (%92,5) | [0,819; 0,979] | alt sınır ≥ 0,80 | **`SUPPORTED`** |
| H2₃ | m=3 (80 örnek) | ortalama fark +0,225 puan; 16 örnek iyileşti, 0 örnek kötüleşti | [+0,100; +0,375] puan | alt sınır > 0 | **`SUPPORTED`**, pozitif ama 5 puanlık pratik eşiğin altında |
| H2₆ | m=6 (80 örnek) | ortalama fark +0,0625 puan; 5 örnek iyileşti, 0 örnek kötüleşti | [+0,0125; +0,1375] puan | alt sınır > 0 | **`SUPPORTED`**, pozitif ama 5 puanlık pratik eşiğin altında |

- H2'den hiçbir örnek dışlanmadı: kural kolu başarısızlığı 0, eksik kayıt 0.
- H2₆'daki 5/80 iyileşme, protokolün önceden yazdığı duyarlılık sınırındadır (§3, "≈5–6").
- Fark puan olarak verilir: 1 puan, zamanında teslim oranında 0,01'dir. n=100 olduğu için bir işlik iyileşme 1 puandır.

### 1.1 H1₃ için önceden sabitlenen yorum (protokol §5.5)

m=3 katmanında aramaya girmeyen 12 örneğin hepsi `WARM_START_PLAN` ile plana döndü. Geri dönüş nedeni `MODEL_SIZE_LIMIT` ve `outside_calibrated_region` dolu:

| Hücre | Geri dönüş | `SHARED_MACHINE_PAIRS` | `VARIABLE_COUNT` |
|---|---|---|---|
| m=3 takvimsiz | 2/40 | 2 | 0 |
| m=3 takvimli | 10/40 | 3 | 7 |

Baskın neden 12/12 ile "bölge dışı"dır. Protokolün sabitlediği yorum şudur: **ayar tohumlarından kalibre edilen bölge yeni örnekleri kapsamıyor.**

m=3 takvimli hücredeki 7 `VARIABLE_COUNT` geri dönüşü, protokol §5.4'te en dar paylı sınırlardan biri olarak işaretlenen değişken sınırıyla uyumludur (67 800; ayarda gözlenen en yüksek değer 67 773; pay 27).
- "CP-SAT bu hücrelerde arayamıyor" cümlesi kurulamaz.
- Hiçbir örnekte `CP_SAT_NO_SOLUTION_IN_TIME_LIMIT`, `CP_SAT_MEMORY_ERROR` ya da `MEMORY_ERROR` görülmedi.
- Protokoldeki sonraki adım: yeni ayar tohumlarıyla bölge çalışması, ardından tohumları ≥ 91 olan yeni bir ön kayıt. 51–90 tohumları harcanmıştır; yeniden kalibrasyonda kullanılmaz (§3).

m=6 katmanındaki 6 geri dönüşün hepsi `VARIABLE_COUNT` bölge dışıdır (takvimsiz 3, takvimli 3). H1₆ desteklendiği için §5.5 burada uygulanmaz.

## 2. Ön kayıtlı yapısal denetimler (§5.3)

Hepsinin beklentisi 0'dı; hepsi 0 çıktı.

| Denetim | Sonuç |
|---|---|
| CP-SAT kolu başarısız (çökme, `WORKER_TIMEOUT`, `MEMORY_ERROR`, geçersiz çizelge) | 0 |
| Sıcak başlangıç uygulanmadı ya da ipucu eksik | 0 |
| `d_i < 0` | 0 |
| Kaydın `instance_sha256` değeri mühürden farklı | 0 |
| Eksik kayıt / beklenmeyen kayıt | 0 / 0 |

## 3. Betimleyici ölçütler (§5.4; hiçbir iddiayı desteklemez)

| Hücre | Arama | Geri dönüş (neden) | Aramada iyileşen | Zamanında teslim (EDD / SPT / CP-SAT) | CP-SAT süresi (ort.) | En yüksek `VmPeak` | Tahmin / `VmPeak` (en küçük, ortanca) | Yük (ortanca, en büyük) |
|---|---|---|---|---|---|---|---|---|
| m=3 takvimsiz | 38/40 | 2 (`SHARED_MACHINE_PAIRS` 2) | 10 | 0,441 / 0,622 / 0,625 | 30,1 s | 424 MiB | 1,22; 1,23 | 2,6; 6,7 |
| m=3 takvimli | 30/40 | 10 (`SHARED_MACHINE_PAIRS` 3, `VARIABLE_COUNT` 7) | 6 | 0,354 / 0,569 / 0,570 | 25,3 s | 596 MiB | 1,09; 1,11 | 1,7; 5,5 |
| m=6 takvimsiz | 37/40 | 3 (`VARIABLE_COUNT` 3) | 5 | 0,447 / 0,626 / 0,627 | 30,0 s | 652 MiB | 1,08; 1,09 | 2,5; 8,0 |
| m=6 takvimli | 37/40 | 3 (`VARIABLE_COUNT` 3) | 0 | 0,374 / 0,579 / 0,579 | 31,7 s | 807 MiB | 1,05; 1,07 | 5,5; 10,9 |
| **Toplam** | **142/160** | **18** | **21** | 0,404 / 0,599 / 0,600 | 29,3 s | 807 MiB | 1,05; 1,09 | 3,1; 10,9 |

- **Bölge dışı payı:** toplamda 18/160 (%11,3). m=3'te 12/80 (%15), m=6'da 6/80 (%7,5). Bu, protokolün sıra istatistiğinden önceden yazdığı "hücre başına yaklaşık %9–18" beklentisiyle tutarlıdır (§5.4).
- **İş parçacığı:** 2 istendi. Kapı, aramaya giren 142 örneğin hepsinde 1'e indirdi (`worker_downgrade` 142/142).
- **Çözücü durumu:** 160 örneğin hepsi `FEASIBLE`. Kanıtlanmış optimum yok (0). Aramaya giren 142 örneğin hepsi süre sınırında durdu (`tie_breaker_status = NOT_RUN_TIME_LIMIT`). 18 geri dönüş örneğinde ikinci aşama koşmadı (`NOT_RUN_NO_CP_SAT_SOLUTION`).
- **Aramaya giren alt küme:** ortalama fark +0,162 puan, %95 GA [+0,099; +0,232], 142 örnekten 21'i iyileşti. Bu alt küme kapının kararıyla seçildiği için iddia kurulmaz.
- **Kurallara göre ayrı farklar (%95 GA):**
  - EDD'ye göre: +19,6 puan [+19,0; +20,2].
  - SPT'ye göre: +0,144 puan [+0,087; +0,206].
  - Bu örneklerde daha iyi kural büyük ölçüde SPT'dir.
- **Bellek:** en yüksek `VmPeak` 807 MiB, yani 1 GiB tavanın altında. Kapı tahmini ölçülen tepeden her örnekte yüksekti (oran ≥ 1,05). Bu ölçümler donanıma bağlıdır ve betimleyicidir.

## 4. Sapma kaydı

| # | Sapma | Etki |
|---|---|---|
| S1 | **Komut sarmalayıcısı.** §8'deki komutun önüne uyku engeli eklendi (`/usr/bin/systemd-inhibit --what=sleep:idle --mode=block`). `env` mutlak yoluyla (`/usr/bin/env`) yazıldı. Bunun nedeni, ajan ortamındaki komut denetiminin mutlak yol istemesidir. Koşucu argümanları (`--solver-commit 4d060e5…`, `--out …/results.jsonl`), kilit ve tüm ayarlar §8'deki gibidir. | Yok. Ayarlar ve örnekler değişmedi. |
| S2 | **Ön kontrol kilitsiz koşuldu.** `--preflight-only` ölçümden önce kilit dışında koşuldu (`PREFLIGHT_PASSED`). Bu adım R4'ün başlangıç denetimi için bir geliştirme örneğini çözer, değerlendirme örneği çözmez. Sayılan koşu kilit altındaydı (`bench_lock_held_at_start: true`). | Yok. |
| S3 | **Mühürlü kodun yeniden kullanımı** (`AGENTS.md` §5; protokol §7'de önceden yazılmıştı). R4'ün `run_arm` ve `preflight` işlevleri ile R4 üreteci değiştirilmeden içe aktarıldı. Tohum ve bütünlük denetimi yeni koşucudaydı. | Yok. Önceden beyan edilmişti. |
| S4 | **Makine yükü.** Örnek başına 1 dakikalık yük ortalaması en az 1,1, ortanca 3,1, en çok 10,9 oldu (20 çekirdek). Yük sınırı bir koşul değildi; etkisi `UNKNOWN` olarak kalır (§7). | Betimleyici. H1 yükten bağımsızdır: kapı kararı deterministiktir ve model boyutuna dayanır; bu koşuda süre kaynaklı geri dönüş (`CP_SAT_NO_SOLUTION_IN_TIME_LIMIT`) görülmedi. Yüksek yük büyük ölçüde m=6 takvimli hücrede toplanıyor (yük ortancası 5,5; öteki hücrelerde 1,7–2,6; `results.jsonl` `loadavg_1m_before`) ve H2 üzerindeki olası etkisi muhafazakâr yöndedir: yük, 30 s'de bulunan iyileşmeyi azaltabilir, artırmaz. |

Kesinti, yeniden başlatma, dışlama ya da eksik kayıt olmadı. Eşikler, analiz ve kod değiştirilmedi. 1–50 tohumlarına dokunulmadı.

## 5. İddia denetimi

| Cümle | Etiket | Durum |
|---|---|---|
| "R4 üreteciyle üretilen n=100, hazırlık süreli, iki operasyonlu rotalı 80 sentetik örnekte (m=6, açık döngü, ön kayıtlı), 30 s ve 1 GiB tavanla sıcak başlangıçlı CP-SAT `min_tardy_jobs`, örneklerin %92,5'inde kendi aramasının çözümünü döndürdü (%98,75 GA [0,819; 0,979]). 2 iş parçacığı istendi; kapı 74 örnekte 1'e indirdi." | synthetic/open/sealed | `SUPPORTED` |
| Aynı cümlenin m=3 için kurulması (68/80, %85,0, %98,75 GA [0,725; 0,934]) | synthetic/open/sealed | `NOT_SUPPORTED`. Yalnız gözlem olarak raporlanır; yorumu §1.1'dedir. |
| "Aynı örneklerde CP-SAT, EDD ve SPT'nin iyisine göre zamanında teslim oranını ortalama 0,225 puan (m=3; %98,75 GA [0,100; 0,375]) ve 0,0625 puan (m=6; [0,0125; 0,1375]) artırdı; pozitif ama 5 puanlık pratik eşiğin altında." | synthetic/open/sealed | `SUPPORTED` |
| "CP-SAT bu hücrelerde arayamıyor" | — | `NOT_SUPPORTED`. §5.5 bu cümleyi yasaklar. |
| R4 ile karşılaştırma ("R4'e göre X puan") | — | Kurulamaz (§2). R4'ten aktarılabilecek tek bilgi şudur: o koşuda bu hücrelerde arama 0/40 idi. |
| Gerçek şirket değeri, parasal kazanç, kuantum | — | Kapsam dışıdır (§2). |

## 6. Kanıt

| Öğe | Yer | SHA-256 |
|---|---|---|
| Ham sonuçlar (160 satır) | `reports/460_route_setup_search/results.jsonl` | `f6cc735640ce4857f4f9a2f1798cb7543c81d81a02179338f522f30e62125dcc` |
| Koşu manifesti | `reports/460_route_setup_search/results.manifest.jsonl` | `63d218832ed901d0fd120f164c7f9fb0a0793a6cea077a464ee741dac60e0037` |
| Koşu günlüğü | `reports/460_route_setup_search/run.log` | `42756ddcda171deeca8d8dc865a3f4a3e592f3737112ad2d93a2c26f6391739c` |
| Analiz çıktısı | `reports/460_route_setup_search/analysis.json` | `43942a77ef35ba825d8f4c556ecae6b67a8ef182be21ef4e0216d2caf4a6bf74` |
| Ön kayıt (mühürlü) | `docs/reports/460_ROUTE_SETUP_SEARCH_PROTOCOL.md` | `a75eff1174f5cfdb5b1e01ca8d238f11ae97f0fb1bf4566428ba92a1199585d1` |
| Mühür dosyası | `docs/reports/460_ROUTE_SETUP_SEARCH_SEAL.json` | `12932b388ce99b0daab25e5b7a67a121f5f931db5d1fa3fcdcebe55d6a8d971a` |

- **Manifest:**
  - `git_head` `9e8bbf6`, `tracked_tree_clean: true`, `solver_identity_check: PASSED` (`qit_solver/` = `4d060e5`), `bench_lock_held_at_start: true`.
  - OR-Tools 9.15.6755, 20 çekirdek.
  - Başlangıçta yük ortalaması 4,7 / 4,1 / 6,7.
- **Analiz:** mühür commit'indeki ağaçta koşuldu ve `seal_check` sonucu `MATCH` çıktı. Komut:

  ```bash
  cd /home/vest/QIT-worktrees/460-route-setup-search-run && env -u PYTHONPATH /usr/bin/python3 -E -B /home/vest/QIT-worktrees/460-route-setup-search-run/scripts/analyze_460_route_setup_search.py /home/vest/QIT-worktrees/460-route-setup-search-run/reports/460_route_setup_search/results.jsonl
  ```

- **Koşu komutu:**

  ```bash
  cd /home/vest/QIT-worktrees/460-route-setup-search-run && /usr/bin/systemd-inhibit --what=sleep:idle --who=qit-460-run --why="QIT #460 on kayitli kosu" --mode=block /usr/bin/flock /home/vest/.cache/qit-bench.lock /usr/bin/env -u PYTHONPATH /usr/bin/python3 -E -B /home/vest/QIT-worktrees/460-route-setup-search-run/scripts/run_460_route_setup_search.py --solver-commit 4d060e5da57ec687df8799a79118248385d6e24e --out /home/vest/QIT-worktrees/460-route-setup-search-run/reports/460_route_setup_search/results.jsonl
  ```

## 7. #460 ile ilişki

#460'ın kapanış şartı ön kayıtlı koşunun yapılmasıydı. Bu koşu ve rapor #460'ı kapanmaya **aday** yapar; kapanış sahibin kararıdır.

Bulguların özeti:
- Bu koşuda aramaya giren örnek sayısı 142/160 (betimleyici); ön kayıtlı karar katman düzeyindedir: m=6 destekli, m=3 desteklenmedi.
- m=3'te "büyük çoğunluk" eşiği aralık düzeyinde karşılanmadı. Protokolün önceden sabitlediği yorum (§5.5): kalibre bölge yeni örnekleri kapsamıyor (§1.1).
- Aramanın kural planına katkısı pozitif, ama çok küçük (< 0,25 puan).

Bölge genişletmesi istenirse protokolün öngördüğü yol yeni ayar tohumları ve tohumları ≥ 91 olan yeni bir ön kayıttır. Bu ayrı bir iştir ve sahibin kararına bağlıdır.
