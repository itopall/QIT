# P6/S5/S2 — 108 Koşuluk CP-SAT / Adaptive LNS (Matched) Gerçek HTTP Deneyi: Sonuç ve İddia Denetimi

- **Issue:** #197
- **Protokol:** `docs/reports/P6_S5_S2_108_RUN_PROTOCOL.md`. PR #304 ile koşudan önce birleşti; ön kayıt mühürlü.
- **Kod:** PR #305 (B1–B4 düzeltmeleri) sonrası `origin/main` `16f47fcc3a6fb4a69d3d1edd0888e0ad6955dc80`.
- **Koşu:**
  - `run_id`: `run_1796196896879_3250828`
  - Zaman: 2026-12-02T07:34:18Z → 07:34:56Z (38 s)
- **Onay:** Proje sahibi 2026-12-02'de sohbette "Evet, koşuyu başlat" dedi. Ajan (Claude Code) bu açık talimatla, `QIT_ALLOW_REAL_EXPERIMENT_108=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED` ortam değişkeni ile `--authorize-run --confirm-real-run --time-limit 5.0` bayraklarını vererek çalıştırdı.
- **Kanıt sınıfı:** `REAL_NETWORK_EVIDENCE` (`REAL_UVICORN_HTTP`).
  - Ajan raporu: `AGENT_REPORTED`.
  - CI'da tekrarlanmadı: `CI_UNVERIFIED`.
  - Durum: `EXECUTED_AWAITING_HUMAN_REVIEW`.

---

## 1. Özet

| | |
|---|---|
| Koşu sonucu | 108/108 `COMPLETED`, bütünlük kapısı geçti, 0 zaman aşımı, 0 HTTP 200 dışı yanıt |
| Birincil metrik (27 örnek) | Ortalama `gap` **+%7.29** (LNS daha pahalı) |
| 95% bootstrap aralığı | **[%2.25, %13.33]** |
| Ön kayıtlı eşik (üst sınır ≤ %1) | **NOT_SUPPORTED** |
| Farklı maliyet bulunan örnek | 15/27 (hepsinde LNS daha pahalı; LNS hiçbir örnekte daha ucuz değil) |

**İzin verilen iddia cümlesi:**

> Bu makinede, 27 sentetik CRA örneğinde (n ≤ 60), 5 s bütçeyle ve yerel gerçek HTTP üzerinden, açık döngü ve ön kayıtlı koşullarda, Adaptive LNS (Matched) CP-SAT'tan ortalama %7.3 daha yüksek maliyet buldu (95% aralık %2.3–%13.3); %1 non-inferiority iddiası desteklenmedi.

## 2. Ön kontroller (protokol §8, adım 5)

| Kontrol | Sonuç |
|---|---|
| `git status --porcelain` | 0 satır; HEAD `16f47fc` |
| `--dry-run` | 27 örnek / 108 koşu. 27 SHA protokol §3.1 tablosuyla **birebir eşleşti** (otomatik karşılaştırma) |
| Önceden kalmış kanonik 108 dosyası | yok |
| Sunucu açılışı (`metadata.server_startup`) | `ready=True`, 0.518 s, stderr boş, kapanışta stderr boş |

## 3. Köken (`metadata.provenance`)

| Alan | Değer |
|---|---|
| Git HEAD | `16f47fcc3a6fb4a69d3d1edd0888e0ad6955dc80`, worktree temiz |
| Python | 3.10.12 |
| Paketler | ortools 9.15.6755, fastapi 0.141.1, uvicorn 0.52.1, pydantic 2.13.4, numpy 2.2.6 |
| Donanım | 13th Gen Intel Core i7-13650HX, 20 mantıksal çekirdek, 23 737 MiB RAM |
| Platform | Linux 6.8.0-149-generic x86_64 |
| Sınırlar | 127.0.0.1, tek Uvicorn worker, çözücü worker'ında 512 MiB `RLIMIT_AS`, Uvicorn sınırsız (bilinçli tercih, #205) |
| Yürütme sırası | `COUNTERBALANCED_BY_SOLVER_SEED`: tohum 42'de CP-SAT önce, 52'de LNS önce |

## 4. Birincil analiz (protokol §3.2–§3.5)

- **Yöntem:** Örnek düzeyinde iki tohumun ortalaması alındı ve `gap_i = (LNS − CP-SAT) / CP-SAT` hesaplandı.
  - Bütün 27 örnek dahil edildi; dışlanan yok.
  - Bootstrap: 10 000 yeniden örnekleme, yüzdelik yöntem, tohum `20261202`.
- **Yeniden üretim:**
  - `python3 scripts/analyze_p6_s5_s2_108_primary.py reports/p6_s5_s2_108_benchmark.json`
  - `tests/test_p6_s5_s2_108_real_result.py` aynı sayıları doğrular.

| Örnek | CP-SAT ort. maliyet | LNS ort. maliyet | `gap` | CP-SAT optimumu kanıtladı mı |
|---|---:|---:|---:|---|
| `cra_n20_balanced_inst101` | 201.0 | 201.0 | +0.00% | evet |
| `cra_n20_balanced_inst102` | 223.0 | 223.0 | +0.00% | evet |
| `cra_n20_balanced_inst103` | 223.0 | 223.0 | +0.00% | evet |
| `cra_n20_heterogeneous_bottleneck_inst101` | 755.0 | 755.0 | +0.00% | evet |
| `cra_n20_heterogeneous_bottleneck_inst102` | 838.0 | 838.0 | +0.00% | evet |
| `cra_n20_heterogeneous_bottleneck_inst103` | 886.0 | 886.0 | +0.00% | evet |
| `cra_n20_tight_constrained_inst101` | 647.0 | 648.0 | +0.15% | evet |
| `cra_n20_tight_constrained_inst102` | 621.0 | 621.0 | +0.00% | evet |
| `cra_n20_tight_constrained_inst103` | 568.0 | 574.0 | +1.06% | evet |
| `cra_n40_balanced_inst101` | 373.0 | 373.0 | +0.00% | evet |
| `cra_n40_balanced_inst102` | 366.0 | 366.0 | +0.00% | evet |
| `cra_n40_balanced_inst103` | 385.0 | 385.0 | +0.00% | evet |
| `cra_n40_heterogeneous_bottleneck_inst101` | 1835.0 | 2228.0 | +21.42% | evet |
| `cra_n40_heterogeneous_bottleneck_inst102` | 1834.0 | 1881.0 | +2.56% | evet |
| `cra_n40_heterogeneous_bottleneck_inst103` | 1816.0 | 1838.0 | +1.21% | evet |
| `cra_n40_tight_constrained_inst101` | 1148.0 | 1623.0 | +41.38% | evet |
| `cra_n40_tight_constrained_inst102` | 1154.0 | 1635.0 | +41.68% | evet |
| `cra_n40_tight_constrained_inst103` | 1147.0 | 1182.0 | +3.05% | evet |
| `cra_n60_balanced_inst101` | 491.0 | 491.0 | +0.00% | evet |
| `cra_n60_balanced_inst102` | 463.0 | 463.0 | +0.00% | evet |
| `cra_n60_balanced_inst103` | 480.0 | 481.0 | +0.21% | evet |
| `cra_n60_heterogeneous_bottleneck_inst101` | 2665.0 | 2706.0 | +1.54% | evet |
| `cra_n60_heterogeneous_bottleneck_inst102` | 2519.0 | 2544.0 | +0.99% | evet |
| `cra_n60_heterogeneous_bottleneck_inst103` | 2491.0 | 2515.0 | +0.96% | evet |
| `cra_n60_tight_constrained_inst101` | 1777.0 | 2248.0 | +26.51% | evet |
| `cra_n60_tight_constrained_inst102` | 1869.0 | 2847.0 | +52.33% | **hayır** |
| `cra_n60_tight_constrained_inst103` | 2356.0 | 2395.0 | +1.66% | evet |

**`cra_n60_tight_constrained_inst102` (§3.7):** CP-SAT bu örnekte iki tohumda da 5 s sınırına dayandı ve `FEASIBLE / NONE` döndü (maliyetler 1876 ve 1862). Örnek için optimum referansı yoktur. Buradaki `gap`, kanıtlanmış optimuma göre değil, iki maliyet arasında hesaplanmıştır. Çalışmadaki tek tohuma bağlı maliyet farkı da bu örnekte, CP-SAT'tadır.

## 5. İkincil metrikler (betimleyici; hiçbiri iddia desteklemez)

**Profil kırılımı (`gap`).** Profil bazında iddia kurulmadığı için Holm düzeltmesi uygulanmadı.

| Profil | n | Ortalama `gap` | Farklı maliyetli örnek |
|---|---:|---:|---:|
| `balanced` | 9 | +0.02% | 1 |
| `heterogeneous_bottleneck` | 9 | +3.19% | 6 |
| `tight_constrained` | 9 | +18.65% | 8 |

**Süreler:**

| Metrik | CP-SAT | Adaptive LNS |
|---|---|---|
| `solver_wall_seconds` medyan [IQR], maks | 0.051 [0.048, 0.065], 5.058 | 0.111 [0.102, 0.127], 0.165 |
| `real_uvicorn_latency_ms` medyan [IQR], maks | 135.8 [129.5, 152.5], 5141.2 | 194.4 [183.4, 207.8], 249.4 |
| `solver_wall_seconds` medyanı, n = 20 / 40 / 60 | 0.047 / 0.054 / 0.065 | 0.100 / 0.111 / 0.134 |

**Kanıt durumu:**
- CP-SAT, 54 koşunun 52'sinde `OPTIMAL / PROVEN_OPTIMAL`; 2'sinde `FEASIBLE / NONE` (yukarıdaki örnek) döndü.
- LNS 54/54 koşuda `FEASIBLE / NONE` döndü. Anti-elevation ihlali yok.
- Başarısız, `NOT_RUN` ya da `BLOCKED` koşu: 0.
- RSS ölçülmedi (`NOT_MEASURED`).

**Bütçe kullanımı:** LNS, 5 s bütçenin en fazla 0.165 s'sini kullanıp kendiliğinden durdu. Protokol §3.8'de öngörülen "eşit bütçe, eşit harcanan süre değil" durumu gerçekleşti. Bu nedenle sonuç, "5 s içinde LNS'in ulaşabileceği en iyi değer" olarak okunmamalıdır. Ölçülen şey, LNS'in mevcut durdurma ölçütüyle ürettiği sonuçtur.

## 6. Sapma kaydı

| # | Protokol | Gerçekleşen | Etki |
|---|---|---|---|
| D1 | Test edilen kod `c984603`; §7 düzeltmeleri birleşince güncellenir | Koşu `16f47fc` üzerinde (PR #305 sonrası) | Protokolün öngördüğü güncelleme; sapma değil, kayıt için yazıldı. |
| D2 | §7 B1 örnek başarısızlık dizini `reports/p6_s5_s2_108/failed/` | Uygulanan yol `<output-dir>/failed_runs/` | Bu koşuda başarısızlık olmadı, dizin kullanılmadı. Etkisi yok. |
| D3 | §10 beklenti notu: n ≤ 60'ta `gap = 0` olası | 15/27 örnekte `gap > 0` | Beklenti notu sonucu belirlemiyordu. Eşik ve metrik değişmedi. P6/S4 örnekleri ve profil kümesi bu deneyden farklıydı. |

Bunların dışında sapma yok:
- Metrik, eşik, bootstrap tohumu ve dışlama kuralları değişmedi.
- Hiçbir koşu yeniden çalıştırılmadı ve hiçbir kayıt dışlanmadı.

## 7. İddia denetimi (protokol §9)

| İddia | Gereken kanıt | Mevcut kanıt | Hüküm |
|---|---|---|---|
| 108 koşu ön kayıtlı protokole uygun yürütüldü; tüm kayıtlar raporlandı | Mühürlü protokol, sayım, sapma kaydı | PR #304, 108/108, §6 | **SUPPORTED** |
| Adaptive LNS, CP-SAT'tan %1'den fazla kötü değildir (non-inferiority) | Üst 95% sınır ≤ 0.01 | Üst sınır 0.1333 | **NOT_SUPPORTED** |
| Bu 27 örnekte LNS ortalamada CP-SAT'tan daha yüksek maliyet buldu | Betimleyici; aralık sıfırın üstünde | Ortalama +%7.29, 95% [%2.25, %13.33] | **SUPPORTED_AT_LOWER_LABEL**: yalnız bu makine, bu 27 sentetik örnek ve 5 s bütçe için. Önceden kaydedilmiş bir üstünlük hipotezi olmadığından keşifsel. |
| Fark `tight_constrained` ve `heterogeneous_bottleneck` profillerinde yoğunlaşıyor | Holm ile düzeltilmiş profil karşılaştırması | Yalnız betimleyici kırılım | **NOT_SUPPORTED** (iddia olarak). Yalnız gözlem olarak raporlanır. |
| CP-SAT, LNS'ten daha hızlı çözüyor | Süre iddiası için ön kayıtlı metrik ve aralık | Yalnız betimleyici medyanlar | **NOT_SUPPORTED** (iddia olarak). Betimleyici: CP-SAT medyanı 0.05 s, LNS medyanı 0.11 s. |
| LNS anti-elevation korundu | 54 LNS koşusunda `proof_status = NONE` | 54/54 | **SUPPORTED** |
| Sonuç üretim verisine, n > 60'a veya başka donanıma genellenir | — | Yok | **NOT_SUPPORTED** |

## 8. Karar ve sınırlar

- P6/S5/S2 108 koşuluk pilot **yürütüldü** ve ön kayıtlı birincil iddia **desteklenmedi**.
- CP-SAT'ın varsayılan çözücü olması bu sonuçla tutarlıdır. Adaptive LNS `VALIDATED_FEASIBLE_HEURISTIC` sınıfında kalır.
- `production NO_GO` ve `QAOA NO_GO` değişmez. S3'e veya üretime otomatik geçiş yoktur.
- **Açık sorular** (yeni deney ve ayrı onay ister):
  - LNS'in erken durdurma ölçütü bütçeyi kullanacak biçimde ayarlanırsa fark kapanır mı? Bu bir ayar çalışmasıdır; bu 27 örnek artık değerlendirme kümesidir ve ayar için kullanılmamalıdır.
  - n > 60 için davranış ne olur?
  - RSS ölçümü.

## 9. Kanıt dosyaları

Kanonik paket (`reports/`):

| Dosya | SHA-256 |
|---|---|
| `p6_s5_s2_108_benchmark.json` | `3077ad72310bbdc2c03b5b9afe65f37fa831e9c5da7b163368ca083f0141fb0a` |
| `p6_s5_s2_108_benchmark.csv` | `f1265234f627efaf20cf7d3fece9ad72cfb240fd4e7f4866a4b5dd6f617e8d75` |
| `p6_s5_s2_108_benchmark.md` | `fcbaf68e7a34d69a082775449eb284615e5064873980e1c9a9973b24492f1e91` |
| `runs/run_1796196896879_3250828/manifest.json` | `5d5aca04a861dde3ea5c78f045a8ff7a9a51731462b696c7801c8a1a1570b294` (`current_108_manifest.json` içindeki `manifest_sha256`) |

`resolve_current_108_package(reports/)` paketi `COMPLETED / REAL_NETWORK_EVIDENCE` olarak çözer. Kökteki üç dosya, run kopyasıyla bayt düzeyinde aynıdır (test ediliyor). Pakette ev dizini yolu veya kişisel bilgi yoktur.
