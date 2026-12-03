# P6/S5 #335 — Süre Bütçesi Bağlayıcı CP-SAT / Adaptive LNS (Matched) Deneyi: Sonuç ve İddia Denetimi

- **Issue:** #335
- **Protokol:** `docs/reports/P6_S5_335_LNS_WALL_BINDING_PROTOCOL.md`. PR #338 ile koşudan önce birleşti. Mühür SHA'sı PR #340 ile belgeye işlendi (§11).
- **Kod:** mühür SHA'sı `0b682265b01240a13179759b1faef7942433b08a`. Koşu, bu SHA'da ayrılmış (detached) temiz bir worktree'de yapıldı. Mühürden sonra birleşen PR #339 (`6103699`, #336) koşulan kodda yoktur (K5).
- **Koşu:**
  - `run_id`: `run_1796285199718_687855`
  - Zaman: 2026-12-03T08:01:37Z → 08:06:39Z (5 dk 2 s)
- **Onay (K7):** Proje sahibi 2026-12-03'te sohbette "#335 deneyini çalıştır" dedi. Ajan (Claude Code) bu açık talimatla, `QIT_ALLOW_REAL_EXPERIMENT_335=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED` ortam değişkeni ile `--authorize-run --confirm-real-run` bayraklarını vererek çalıştırdı.
- **Kanıt paketi:** `reports/p6_s5_335/run_1796285199718_687855/p6_s5_335_benchmark.json`, SHA-256 `6c8f408411ef0cda57f95a9c35ce0e3aec6876a2d5d7edb7655ed0d8d3657711`. Koşucunun yazdığı dosyadır; bayt bayt aynen kopyalandı.
- **Kanıt sınıfı:** `REAL_NETWORK_EVIDENCE` (`REAL_UVICORN_HTTP`).
  - Ajan raporu: `AGENT_REPORTED`.
  - CI'da tekrarlanmadı: `CI_UNVERIFIED`.
  - Durum: `EXECUTED_AWAITING_HUMAN_REVIEW`.

---

## 1. Özet

| | |
|---|---|
| Koşu sonucu | 108/108 `COMPLETED`, hepsi `VALID`, 0 zaman aşımı, 0 HTTP 200 dışı yanıt |
| Manipülasyon kontrolü | 54/54 LNS koşusu süre bütçesiyle durdu (`CONSERVATIVE_GUARD`), 0 `STEP_BUDGET`; `wall_binding_holds = true` |
| Birincil metrik (27 örnek) | Ortalama `gap` **+%7.43** (LNS daha pahalı) |
| 95% bootstrap aralığı | **[%1.44, %15.08]** |
| Ön kayıtlı eşik (üst sınır ≤ %1) | **`NOT_SUPPORTED`** |
| Sıfırdan farklı `gap_i` | 14/27; hepsinde LNS daha pahalı, LNS hiçbir örnekte daha ucuz değil |

**İzin verilen iddia cümlesi (protokol §2):**

> Bu makinede, 27 yeni sentetik CRA örneğinde (n ≤ 60), 5 s bütçeyle, LNS adım sınırı bağlayıcı değilken (koşuların 54/54'ü süre bütçesinde durdu), yerel gerçek HTTP üzerinden, açık döngü ve ön kayıtlı koşullarda, Adaptive LNS (Matched) ile CP-SAT arasındaki göreli maliyet farkı ortalama +%7.43 (95% aralık +%1.44, +%15.08) idi; %1 non-inferiority iddiası desteklenmedi.

## 2. Ön kontroller (protokol §8 adım 4)

| Kontrol | Sonuç |
|---|---|
| `git status --porcelain` | 0 satır |
| `git rev-parse HEAD` | `0b682265b01240a13179759b1faef7942433b08a` (mühür) |
| `--dry-run` | `[OK] 27 SHA ön kayıtla eşleşti. Hiçbir çözücü çalıştırılmadı.` |
| Koşu öncesi yük | `/proc/loadavg` 1.30 1.48 2.16 (20 mantıksal çekirdek) |
| Sunucu açılışı (`metadata.server_startup`) | `ready=True`, 0.62 s, stderr boş, kapanışta stderr boş |
| Koşucu çıkış kodu | 0 |

## 3. Köken (`metadata.provenance`)

| Alan | Değer |
|---|---|
| Git HEAD | `0b682265b01240a13179759b1faef7942433b08a`, worktree temiz (`git_dirty_paths = 0`) |
| Python | 3.10.12 (`/usr/bin/python3`) |
| Paketler | ortools 9.15.6755, fastapi 0.141.1, uvicorn 0.52.1, pydantic 2.13.4, numpy 2.2.6 |
| Donanım | 13th Gen Intel Core i7-13650HX, 20 mantıksal çekirdek, 23 737 MiB RAM |
| Platform | Linux 6.8.0-149-generic x86_64 |
| Sınırlar | 127.0.0.1, tek Uvicorn worker, çözücü worker'ında 512 MiB `RLIMIT_AS` |
| Yürütme sırası | `COUNTERBALANCED_BY_SOLVER_SEED`: tohum 42'de CP-SAT önce, 52'de LNS önce |
| LNS yükü | `budget` 1 000 000, `time_limit` 5.0, `adaptive_k4_k6`, `high_cost_priority` |

## 4. Kayıt sayımı (protokol §9)

| Sınıf | Sayı |
|---|---:|
| `COMPLETED` (`VALID`, HTTP 200) | 108 |
| `FAIL` | 0 |
| `TIMEOUT` | 0 |
| `BLOCKED_BY_PREVIOUS_FAILURE` | 0 |
| `NOT_RUN` | 0 |

Sonuç sınıfları: `PROVEN_OPTIMAL_RESULT` 51 (hepsi CP-SAT), `FEASIBLE_RESULT` 57 (54 LNS + 3 CP-SAT).

**Yapısal denetim:** 108 koşucusunun `validate_108_matrix_integrity` kapısı 101–103 örnek tohumlarına sabittir ve bu pakete uygulanamaz. 335 koşucusu bu kapıyı çağırmaz. Yapısal denetim bu PR'daki `tests/test_p6_s5_335_real_result.py` içinde 104–106 için ayrıca yapılır: 108 tekil (ölçek, profil, örnek tohumu, çözücü tohumu, çözücü) birleşimi, her kaydın SHA'sının ön kayıtlı tabloyla eşleşmesi, HTTP 200, `VALID` ve zaman aşımı yokluğu.

## 5. Manipülasyon kontrolü (protokol §3.7)

`metadata.wall_binding`:

| Alan | Değer |
|---|---|
| Geçerli LNS koşusu | 54 |
| `stop_reason` dağılımı | `CONSERVATIVE_GUARD` 54 |
| Süre bütçesiyle duran | 54 |
| `STEP_BUDGET` ile duran | 0 |
| En çok değerlendirilen adım | 5 788 (tavan 1 000 000) |
| `wall_binding_holds` | `true` |

Her LNS kaydında `lns_step_budget_exhausted = false`, `lns_stopped_by_conservative_guard = true`, `lns_wall_budget_seconds = 5.0`. CP-SAT kayıtlarının hepsinde `lns_stop_reason = NOT_APPLICABLE`. `summarize_wall_binding` kayıtlardan yeniden hesaplandığında `metadata.wall_binding` ile aynıdır (test sabitler).

## 6. Birincil analiz (protokol §3.4–§3.5)

- **Yöntem:** Değiştirilmemiş `scripts/analyze_p6_s5_s2_108_primary.py`. Her örnekte iki tohumun ortalaması alındı ve `gap_i = (LNS − CP-SAT) / CP-SAT` hesaplandı.
  - Bütün 27 örnek dahil edildi; dışlanan yok.
  - Bootstrap: 10 000 yeniden örnekleme, yüzdelik yöntem, tohum `20261202`.
- **Yeniden üretim:**
  - `python3 scripts/analyze_p6_s5_s2_108_primary.py reports/p6_s5_335/run_1796285199718_687855/p6_s5_335_benchmark.json`
  - `tests/test_p6_s5_335_real_result.py` aynı sayıları doğrular.

| Örnek | CP-SAT ort. maliyet | LNS ort. maliyet | `gap` | CP-SAT optimumu kanıtladı mı |
|---|---:|---:|---:|---|
| `cra_n20_balanced_inst104` | 310.0 | 310.0 | +0.00% | evet |
| `cra_n20_balanced_inst105` | 259.0 | 259.0 | +0.00% | evet |
| `cra_n20_balanced_inst106` | 262.0 | 262.0 | +0.00% | evet |
| `cra_n20_heterogeneous_bottleneck_inst104` | 852.0 | 852.0 | +0.00% | evet |
| `cra_n20_heterogeneous_bottleneck_inst105` | 781.0 | 781.0 | +0.00% | evet |
| `cra_n20_heterogeneous_bottleneck_inst106` | 865.0 | 865.0 | +0.00% | evet |
| `cra_n20_tight_constrained_inst104` | 552.0 | 552.0 | +0.00% | evet |
| `cra_n20_tight_constrained_inst105` | 504.0 | 524.0 | +3.97% | evet |
| `cra_n20_tight_constrained_inst106` | 559.0 | 559.0 | +0.00% | evet |
| `cra_n40_balanced_inst104` | 427.0 | 427.0 | +0.00% | evet |
| `cra_n40_balanced_inst105` | 313.0 | 313.0 | +0.00% | evet |
| `cra_n40_balanced_inst106` | 361.0 | 361.0 | +0.00% | evet |
| `cra_n40_heterogeneous_bottleneck_inst104` | 1770.0 | 1777.0 | +0.40% | evet |
| `cra_n40_heterogeneous_bottleneck_inst105` | 1841.0 | 1851.0 | +0.54% | evet |
| `cra_n40_heterogeneous_bottleneck_inst106` | 1794.0 | 1805.0 | +0.61% | evet |
| `cra_n40_tight_constrained_inst104` | 1144.0 | 1604.0 | +40.21% | evet |
| `cra_n40_tight_constrained_inst105` | 1177.0 | 1177.0 | +0.00% | evet |
| `cra_n40_tight_constrained_inst106` | 1741.0 | 2591.0 | +48.82% | evet |
| `cra_n60_balanced_inst104` | 519.0 | 520.0 | +0.19% | evet |
| `cra_n60_balanced_inst105` | 499.0 | 499.0 | +0.00% | evet |
| `cra_n60_balanced_inst106` | 500.0 | 502.0 | +0.40% | evet |
| `cra_n60_heterogeneous_bottleneck_inst104` | 2647.0 | 2660.0 | +0.49% | evet |
| `cra_n60_heterogeneous_bottleneck_inst105` | 2659.0 | 2690.0 | +1.17% | evet |
| `cra_n60_heterogeneous_bottleneck_inst106` | 2617.0 | 2633.0 | +0.61% | evet |
| `cra_n60_tight_constrained_inst104` | 1670.5 | 1712.0 | +2.48% | hayır (iki tohumda `FEASIBLE`) |
| `cra_n60_tight_constrained_inst105` | 1782.0 | 2212.0 | +24.13% | kısmen (bir tohumda) |
| `cra_n60_tight_constrained_inst106` | 1696.0 | 2994.0 | +76.53% | evet |

| | Değer |
|---|---|
| Ortalama `gap` | 0.074282 |
| 95% aralık | [0.014399, 0.150837] |
| Sıfırdan farklı `gap_i` | 14 |
| Negatif `gap_i` | 0 |
| Hüküm | `NOT_SUPPORTED` |

**Referans optimum kuralı (§3.8):** `cra_n60_tight_constrained_inst104` ve `inst105` için CP-SAT her tohumda optimumu kanıtlamadı. Bu iki örnekte `gap`, kanıtlı optimuma değil CP-SAT'ın bulduğu en iyi maliyete göredir; "LNS optimuma ulaştı/ulaşamadı" denmez.

## 7. İkincil metrikler (protokol §3.6, betimleyici; hiçbiri iddia desteklemez)

### 7.1 LNS durma nedeni ve adım sayısı

Bütün ölçek × profil hücrelerinde 6/6 `CONSERVATIVE_GUARD`. `steps_evaluated`: medyan 4 869, IQR [4 044, 5 346], en az 3 323, en çok 5 788.

| Ölçek | `balanced` medyan (min–maks) | `tight_constrained` | `heterogeneous_bottleneck` |
|---|---|---|---|
| n20 | 5 212 (4 354–5 476) | 4 292 (3 893–4 468) | 4 310 (4 032–5 052) |
| n40 | 3 970 (3 323–4 035) | 5 624 (5 461–5 788) | 5 026 (4 863–5 217) |
| n60 | 3 574 (3 490–3 615) | 5 526 (5 371–5 666) | 5 214 (4 728–5 272) |

### 7.2 Süre ve gecikme

| Çözücü | `solver_wall_seconds` medyan [IQR] (maks) | `real_uvicorn_latency_ms` medyan [IQR] (maks) |
|---|---|---|
| Adaptive LNS (Matched) | 4.967 [4.961, 4.984] (5.010) | 5 050 [5 046, 5 065] (5 107) |
| CP-SAT | 0.056 [0.048, 0.070] (5.045) | 141 [132, 162] (5 131) |

### 7.3 Kanıt durumu

- CP-SAT: 51/54 `PROVEN_OPTIMAL` (`OPTIMAL`), 3/54 `NONE` (`FEASIBLE`). Üçü de `cra_n60_tight_constrained` 104 (iki tohum) ve 105 (bir tohum).
- LNS: 54/54 `proof_status = NONE`, `solver_status = FEASIBLE`. **Anti-elevation korundu.**

### 7.4 Profil kırılımı (düzeltilmemiş, betimleyici)

| Profil | n | Ortalama `gap` | Sıfırdan farklı |
|---|---:|---:|---:|
| `balanced` | 9 | +0.07% | 2 |
| `heterogeneous_bottleneck` | 9 | +0.42% | 6 |
| `tight_constrained` | 9 | +21.79% | 6 |

Profil düzeyinde iddia kurulmadı; Holm düzeltmesi uygulanmadı. Ortalamanın büyük kısmı dört `tight_constrained` örneğinden gelir: n60 inst106 (+%76.5), n40 inst106 (+%48.8), n40 inst104 (+%40.2), n60 inst105 (+%24.1).

### 7.5 Tohum tekrarları

- LNS: iki tekrar arasında maliyeti farklı örnek **0/27**. Süre bağlayıcıyken adım sayısı tekrarlar arasında değişti, ama `high_cost_priority` her örnekte aynı maliyete vardı.
- CP-SAT: iki tohum arasında maliyeti farklı örnek 2/27 (`cra_n60_tight_constrained` 104 ve 105; optimumun kanıtlanmadığı iki örnek).

### 7.6 Başarısız koşular ve yük

- Başarısız, `NOT_RUN` ve `BLOCKED` koşu: 0.
- `metadata.host_load_average`: başta 1.18 / 1.45 / 2.14, sonda 2.13 / 1.96 / 2.18 (1/5/15 dk; 20 mantıksal çekirdek).
- Koşu sırasında masaüstü uygulamaları (tarayıcı, Claude masaüstü) açıktı. Ayrı ağır iş başlatılmadı. Diğer yükün LNS adım sayısına etkisi **`UNKNOWN`**.
- RSS ölçülmedi (`NOT_MEASURED`).

## 8. Sapma kaydı

| Madde | Durum |
|---|---|
| Kod, matris, metrik, eşik, durma ve dışlama kuralları | Sapma yok. Koşu mühür SHA'sında yapıldı. |
| Koşu komutu | Protokoldeki `python3` yerine `/usr/bin/python3` yazıldı. Aynı yorumlayıcı (`metadata.provenance.python_executable`). |
| Yapısal bütünlük kapısı | 108 kapısı bu pakete uygulanamaz (§4). Denetim bu PR'daki teste taşındı; koşucu değişmedi. Protokol bu kapıyı şart koşmuyordu. |
| Yeniden koşu, dışlama | Yok. |
| Koşu sırasında yük | Protokol §4 "başka ağır iş çalıştırılmaz" der. Ağır iş başlatılmadı, ama masaüstü uygulamaları açıktı (§7.6). |

## 9. İddia hükümleri

| İddia | Hüküm | Gerekçe |
|---|---|---|
| Birincil: LNS, adım sınırı bağlayıcı değilken, CP-SAT'tan %1'den fazla kötü değildir (27 örnek, 5 s) | **`NOT_SUPPORTED`** | Üst 95% sınır 0.1508 > 0.01 |
| "LNS adım sınırı bağlayıcı değilken" koşulu | **`SUPPORTED`** | 54/54 `CONSERVATIVE_GUARD`, 0 `STEP_BUDGET` |
| Anti-elevation: LNS `PROVEN_OPTIMAL` iddia etmez | **`SUPPORTED`** | 54/54 `NONE` |
| "Adım bütçesini artırmak açığı kapattı / daralttı" (108 koşuyla kıyas) | **İzin verilmez** | Farklı örnekler; eşleşmiş karşılaştırma değil (protokol §2, K6) |
| Profil düzeyinde iddia | **`UNKNOWN`** | Kurulmadı; yalnız betimleyici |
| n > 60, gerçek üretim verisi, başka donanım, istatistiksel üstünlük, kuantum avantajı, üretim hazırlığı | **İzin verilmez** | Protokol §2. `production NO_GO` kalır. |

## 10. Yorum sınırları

- Bu sonuç, mühür SHA'sındaki `high_cost_priority` LNS içindir. PR #339'un isteğe bağlı havuz yenileme ve `high_cost_anchored_random` seçenekleri bu koşuda yoktu; etkileri ölçülmedi. Onlar için iddia ancak yeni, ön kayıtlı bir deneyle kurulabilir.
- LNS tekrarlarının 0/27 örnekte farklı maliyet vermesi, ek sürenin `high_cost_priority` havuzunda yeni iyileşme bulmadığı yorumuyla tutarlıdır (#336, protokol §10). Bu bir gözlemdir; nedensel iddia değildir.
- 108 koşu deneyinin `NOT_SUPPORTED` sonucu, koşucusu ve raporları değişmedi.
