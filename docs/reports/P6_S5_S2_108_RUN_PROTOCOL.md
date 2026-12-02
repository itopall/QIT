# P6/S5/S2 — 108 Koşuluk CP-SAT / Adaptive LNS (Matched) Gerçek HTTP Deneyi: Ön Kayıtlı Koşu Protokolü

- **Issue:** #197
- **Tarih:** 2026-12-02
- **Test edilen kod:** `origin/main` `c9846039bd5060df8085b118d2eb7d3e873f6ee9`. Ön koşul düzeltmeleri (§7) birleşince bu SHA güncellenir.
- **Durum:** `PLAN_ONLY / NO_REAL_RUN / 108_RUN_NO_GO`. Bu belge çalıştırma yetkisi vermez.
- **Dayanak:**
  - P6/S5/S1 üreteci;
  - `docs/reports/P6_S5_S2_108_INFRASTRUCTURE_REPORT.md`;
  - PR #290 (512 MiB sınırı yalnız worker'da);
  - iki koşuluk smoke PASS (PR #292);
  - P6/S4 ölçek raporu.

Bu belgedeki her karar ilk sayılan koşudan **önce** dondurulur. Koşudan sonra yapılan her sapma §9'daki sapma kaydına yazılır.

---

## 1. İddia

**Birincil iddia (performans karşılaştırması, açık döngü):** Aynı 27 sentetik `constrained_resource_allocation` örneği aynı 5.0 s bütçe ile verildiğinde, Adaptive LNS (Matched) doğrulanmış amaç maliyetinde CP-SAT'tan anlamlı ölçüde kötü değildir. Ölçek n = 20, 40, 60; profiller `balanced`, `tight_constrained` ve `heterogeneous_bottleneck`. Ortam bu makinedeki gerçek yerel HTTP'dir: `127.0.0.1`, tek Uvicorn worker, çözücü worker'ında 512 MiB `RLIMIT_AS`.

**Çürütme:** LNS'in göreli maliyet farkının üst 95% sınırı, §3.4'teki eşiği aşarsa iddia `NOT_SUPPORTED` olur.

**İddia tipi:**
- algoritma karşılaştırması: sentetik örnekler üzerinde;
- süre ölçümleri: belirli donanıma bağlı performans.

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler ve HTTP yığını gerçektir (`REAL_UVICORN_HTTP`). |
| Döngü | `open`: bir koşunun çıktısı sonraki koşunun girdisini değiştirmez. |
| `sealed` | Hedef: evet. Protokol koşu öncesi birleşir, koşu sonrası yeniden seçim yapılmaz. |

**İzin verilen en güçlü cümle:**

> "Bu makinede, 27 sentetik CRA örneğinde (n ≤ 60), 5 s bütçeyle ve yerel gerçek HTTP üzerinden, açık döngü ve ön kayıtlı koşullarda, Adaptive LNS (Matched) ile CP-SAT arasındaki göreli maliyet farkı [aralık] idi."

**İzin verilmeyen iddialar:**
- gerçek üretim verisinde performans;
- n > 60 ya da başka donanım için genelleme;
- istatistiksel üstünlük, ya da süre farkının kalıcı bir algoritma özelliği olduğu;
- kuantum avantajı;
- üretim hazırlığı (`production NO_GO` kalır).

Kanıt sınıfı ajan tarafından raporlanır (`AGENT_REPORTED`). Koşu CI'da tekrarlanmaz (`CI_UNVERIFIED`).

## 3. Ön kayıt

### 3.1 Matris (değişmez)

**3 ölçek × 3 profil × 3 örnek tohumu × 2 çözücü tohumu × 2 çözücü = 108 koşu.**

| Eksen | Değerler |
|---|---|
| Ölçek | 20, 40, 60 |
| Profil | `balanced`, `tight_constrained`, `heterogeneous_bottleneck` |
| Örnek tohumu | 101, 102, 103 |
| Çözücü tohumu | 42, 52 |
| Çözücü | `cp_sat`, `adaptive_lns_matched` |

27 tekil örneğin SHA-256 değerleri `--dry-run` ile 2026-12-02'de üretildi. İlk 16 hanesi:

| Örnek | n=20 | n=40 | n=60 |
|---|---|---|---|
| balanced/101 | `db9d68444ca2c202` | `1e7bc138fa853a8a` | `ec799de289135a00` |
| balanced/102 | `14b17b6c42999e3f` | `ca72f33492a7c42b` | `d60ab31ae5d094ea` |
| balanced/103 | `1cb4bf59270883db` | `51c92f5553a877ed` | `4318bc7399fbf7ca` |
| tight/101 | `d8bdab565c6062a6` | `7a93d4daa253d87e` | `95ee19eb8f924b52` |
| tight/102 | `698dd0018843dff1` | `44d6e60ebeae6500` | `1ce8b4440d8c790f` |
| tight/103 | `d2479889a5fa2970` | `1994c8da8cb3030c` | `621fd9f493747ff5` |
| hetero/101 | `eb98d7e37c8d9b51` | `404598ee91f7b3ae` | `c590897c3704438d` |
| hetero/102 | `45899990c4a162cb` | `dbe469422a373663` | `2a2e28289bcf1759` |
| hetero/103 | `03f78b2ef950c878` | `9d3bdfbac7f48445` | `681a33dc2fec0024` |

Koşu anında bu değerlerden biri farklı çıkarsa matris bütünlük kapısı koşuyu `INVALID_STRUCTURE` olarak reddeder.

### 3.2 Örnekleme birimi

**Problem örneği (27 birim).** İki çözücü tohumu, örneğin içinde iç içe tekrardır; bağımsız birim sayılmaz. Bir örneğin her çözücü için iki tohumdaki maliyetinin ortalaması alınır. Karşılaştırma eşleşmelidir: aynı örnek, aynı SHA, iki çözücü.

### 3.3 Birincil metrik

Her örnek *i* için:

`gap_i = (mean_seed(cost_LNS,i) − mean_seed(cost_CPSAT,i)) / mean_seed(cost_CPSAT,i)`

Maliyetler yalnız `validation_status == VALID` ise sayılır. Pozitif `gap_i`, LNS'in daha kötü olduğu anlamına gelir.

### 3.4 Başarı eşiği (onaylandı)

- **Eşik:** non-inferiority marjı **%1**. İddia, ortalama `gap` için **üst 95% sınır ≤ 0.01** ise `SUPPORTED` sayılır; aşarsa `NOT_SUPPORTED`.
- **Onay:** Proje sahibi 2026-12-02'de sohbette kabul etti ("%1 marj kabul"). Eşik koşudan sonra değiştirilemez.
- `gap_i` hesaplanabilen örnek sayısı 27'nin altına düşerse (§4), aralık kalan örneklerle hesaplanır ve eksik sayı iddia cümlesinde belirtilir.

### 3.5 Belirsizlik yöntemi

- **Yöntem:** Örnek düzeyinde (27 birim) eşleşmiş bootstrap, 10 000 yeniden örnekleme, yüzdelik 95% aralık. Bootstrap tohumu `20261202` olarak sabittir.
- **Bağlar:** P6/S4'te n ≤ 60'ta iki çözücü aynı maliyeti buldu. `gap_i = 0` bağları beklenir ve aralığı daraltır. Bu nedenle sıfırdan farklı `gap_i` sayısı da ayrıca raporlanır.
- **En küçük saptanabilir etki:** 27 birimle küçük farklar güvenilir biçimde saptanamaz. Çalışma **düşük bütçeli bir pilottur**. Sonuç, bu 27 örnek için betimleyici bir kıyas olarak sunulur.

### 3.6 İkincil metrik ailesi (betimleyici)

İkincil metrikler hiçbir iddiayı tek başına desteklemez:

1. `solver_wall_seconds`: çözücü başına medyan ve IQR, ölçek × profil kırılımı;
2. `real_uvicorn_latency_ms`: medyan ve IQR;
3. CP-SAT `PROVEN_OPTIMAL` oranı. LNS için `proof_status` her zaman `NONE` olmalıdır (anti-elevation).
4. `gap_i`'nin profil kırılımı. Bu bir alt küme karşılaştırmasıdır. Herhangi bir profil için iddia kurulacaksa üç profil Holm ile düzeltilir; düzeltilmemiş sonuç yalnız betimleyicidir.
5. Başarısız, `NOT_RUN` ve `BLOCKED` koşu sayıları.

RSS ölçülmez (`NOT_MEASURED`).

### 3.7 Referans optimum kuralı

- CP-SAT sonucu ancak `PROVEN_OPTIMAL` ise optimum referansı sayılır.
- CP-SAT `FEASIBLE` dönerse o örnekte "LNS optimuma ulaştı" denmez; yalnız iki maliyet karşılaştırılır.
- LNS hiçbir zaman `PROVEN_OPTIMAL` iddia etmez.

### 3.8 Taban çizgisi eşleşmesi

| Boyut | Durum |
|---|---|
| Örnek | Eşleşmiş: aynı SHA |
| Süre bütçesi | **Kısmen eşleşmiş.** İki çözücü de `time_limit = 5.0 s` alır, ama P6/S4'te LNS bütçeyi kullanmadan ~0.2 s'de kendiliğinden durdu. Bu "eşit bütçe, eşit harcanan süre değil" olarak raporlanır. |
| Donanım ve sınırlar | Eşleşmiş: aynı süreç, aynı sunucu, aynı 512 MiB worker sınırı |
| Yürütme sırası | **Eşleşmemiş** (bkz. §7 B3) |

## 4. Durma ve dışlama kuralları

- **Ölçek durdurma:** Bir koşu `status_code != 200`, `validation_status != VALID` veya zaman aşımı verirse aynı ve daha büyük ölçekteki kalan bütün koşular `BLOCKED_BY_PREVIOUS_FAILURE` olur. Yürütücü bunu zaten uygular (`stop_on_scale_failure=True`).
- **Yeniden koşu yok.** Başarısız koşu tekrarlanmaz, üzerine yazılmaz, raporlamadan çıkarılmaz.
- **Dışlama yok.** 108 kaydın hepsi raporlanır. `gap_i` yalnız iki çözücünün de iki tohumda `VALID` olduğu örneklerde hesaplanır; dışarıda kalan örnekler sayı ve neden ile raporlanır.
- **Sunucu açılamazsa:** 108 koşunun hepsi `UVICORN_STARTUP_FAILED / NOT_RUN` olur. Deney tekrarı ayrı bir insan kararıdır.
- **Elle durdurma:** Koşu sırasında 5xx, 504, çökme ya da bellek baskısı gözlenirse operatör durdurur. Durum `FAIL` kaydedilir.

## 5. Bütçe

| Kalem | Tahmin | Dayanak |
|---|---|---|
| Koşu başına HTTP süresi | 0.15–0.45 s | P6/S4, n ≤ 60 |
| Beklenen toplam | **~1 dk** | 108 × ~0.4 s, artı sunucu açılışı |
| Kötü durum | **~6 dk** | 54 CP-SAT koşusunun hepsi 5 s sınırına dayanırsa. P6/S4'te bu yalnız n=80 tight'ta oldu. |
| Kesin üst sınır | **~27 dk** | 108 × (5 s + 10 s HTTP zaman aşımı) |
| Bellek | Tek seferde bir worker, ≤ 512 MiB sanal adres. Uvicorn sınırsız (bilinçli tercih, #205). | Makine: 20 çekirdek, 23.7 GiB RAM, ~10 GiB kullanılabilir (2026-12-02) |
| Ortam | Python 3.10.12, OR-Tools 9.15.6755 | 2026-12-02 yerel ölçüm |

Koşu kısa sürdüğü için parçalara bölünmez; tek oturumda, ana ağaç dışındaki temiz bir worktree'de çalıştırılır.

## 6. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Tohum yeniden kullanımı (ayar ↔ değerlendirme) | **Temiz.** Bu matris için hiçbir çözücü parametresi ayarlanmadı. P6/S4 farklı çözücü tohumları (52, 62) ve farklı örnekler kullandı. |
| Doğru cevabın yönteme sızması | **Temiz.** LNS'e CP-SAT sonucu verilmez; doğrulama bağımsız `validate`'tir. |
| Değerlendirme kümesinde eşik ayarı | **Temiz.** §3.4 eşiği koşudan önce, 2026-12-02'de onaylandı. |
| Kollar arasında sıcak önbellek / sıra etkisi | **Var.** Her eşleşmede CP-SAT her zaman LNS'ten önce koşar (§7 B3). |
| Farklı donanım | **Temiz.** Tek makine, tek oturum. |
| Başarısız koşuların düşmesi (survivorship) | **Var, ciddi.** Bir koşu başarısız olursa tüm paket kaydedilmeden atılır (§7 B1). |
| Koşu sonrası metrik veya düzeltme değişikliği | **Temiz**, bu belge koşudan önce birleşirse. |
| Yeni profil (`heterogeneous_bottleneck`) | **UNKNOWN.** Hiç gerçek HTTP koşusu görmedi; ilk gerçek davranışı bu deneyde görülecek. |

## 7. Koşudan önce gereken kod düzeltmeleri

Bu düzeltmeler ayrı bir kod PR'ı ister; CI ve inceleme gerekir.

- **B1 — Başarısız koşu kanıtı kayboluyor (engelleyici):**
  - `main()` matris kapısı geçmezse `return 1` yapar.
  - `save_108_reports()` yalnız `COMPLETED / REAL_NETWORK_EVIDENCE` paketi yazar.
  - Bu yüzden tek bir başarısız koşu 108 kaydın **hiçbirinin** kaydedilmemesine yol açar. §4 ve #197 raporlama sözleşmesi ise başarısızlıkların raporlanmasını ister.
  - **Düzeltme:** Başarısız ya da kısmi sonuç, kanonik olmayan ayrı bir dizine (ör. `reports/p6_s5_s2_108/failed/<run_id>/`) manifest ve SHA ile yazılsın. Kanonik dosyalar ezilmesin.
- **B2 — Köken bilgisi eksik:** Metadata'da git HEAD SHA, Python / OR-Tools / FastAPI / Uvicorn sürümleri, CPU modeli, çekirdek sayısı, RAM, başlangıç–bitiş zamanı ve `run_id` yok. Bunlar eklensin.
- **B3 — Sabit sıra:**
  - Her eşleşmede CP-SAT önce koşar.
  - **Düzeltme:** Sıra, çözücü tohumuna göre dengelensin: tohum 42'de CP-SAT önce, 52'de LNS önce.
  - Düzeltme yapılmazsa bu sapma olarak raporlanır.
- **B4 — Sunucu açılış tanısı yok (önerilen):** 108 yürütücüsü Uvicorn stderr'ini atar (`DEVNULL`) ve `/health` için 6 s bekler. Smoke yürütücüsündeki sınırlı stderr kuyruğu ve çıkış kodu kaydı buraya da alınsın.

Düzeltmeler mock ve dry-run testleriyle doğrulanır. Gerçek koşu yapılmaz.

## 8. Onay kapısı ve yürütme adımları

1. **Kapı zincirinin güncellenmesi: tamam** (proje sahibi 2026-12-02'de sohbette kabul etti: "Evet, kabul").
   - 19 Kasım planı, 108 koşu için #219 (gerçek OS süreç güvenliği) ve #226'nın (tek n20 gerçek testi) PASS olmasını şart koşuyordu.
   - İkisi 2 Aralık'ta `NOT_PLANNED` kapandı. Bu şartın yerine iki koşuluk smoke PASS (PR #292) geçer.
   - Gerekçe: Smoke, #226'nın amacını, yani gerçek çözücüyü HTTP üzerinden kontrollü koşturmayı karşıladı. #219, sunucuya sınır uygulanacağı varsayımına dayanıyordu. PR #290 sonrası 108 yürütücüsü, pilot ve P6/S1–S4 ile aynı modeli kullanır: sınır yalnız worker'da. P6/S4 bu modelle 32/32 gerçek HTTP koşusunu tamamladı.
2. §3.4 eşiğinin onayı: **tamam** (2026-12-02, %1 marj).
3. Bu protokolün PR ile birleşmesi: ön kayıt mühürlenir.
4. §7 düzeltmelerinin PR ile birleşmesi.
5. **Ayrı ve açık çalıştırma onayı.** Ardından temiz bir worktree'de:
   - `git status --porcelain` 0 satır olmalı; HEAD, düzeltmelerin merge SHA'sı olmalı.
   - `--dry-run`: 27 SHA §3.1 ile eşleşmeli.
   - `QIT_ALLOW_REAL_EXPERIMENT_108=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED python3 scripts/run_p6_s5_cpsat_lns_108.py --authorize-run --confirm-real-run --time-limit 5.0`
6. Kanıt paketi ve iddia denetimi (§9) için ayrı bir PR.

## 9. Koşu sonrası iddia denetimi (şablon)

- 108 kaydın sayımı: `COMPLETED`, `FAIL`, `TIMEOUT`, `BLOCKED`, `NOT_RUN`.
- Birincil metrik: ortalama `gap`, 95% aralık, sıfırdan farklı `gap_i` sayısı.
- İkincil ailenin tamamı, betimleyici olarak.
- Sapma kaydı: bu protokolden her fark, nedeniyle birlikte.
- Her iddia cümlesi için `SUPPORTED`, `SUPPORTED_AT_LOWER_LABEL`, `NOT_SUPPORTED` ya da `UNKNOWN`.

## 10. Beklenti notu (sonucu belirlemez)

P6/S4'te n ≤ 60'taki 16 eşleşmenin hepsinde iki çözücü aynı maliyeti buldu. CP-SAT optimumu 0.3 s altında kanıtladı.

- **Olası sonuç:** `balanced` ve `tight_constrained` profillerinde `gap = 0`, süre farkı ise küçük olur.
- **Bilgi taşıması beklenen kısım:** Daha önce hiç koşmamış `heterogeneous_bottleneck` profili.
- Bu not yalnız bütçe tahmini içindir. Eşiği veya metriği belirlemez.
