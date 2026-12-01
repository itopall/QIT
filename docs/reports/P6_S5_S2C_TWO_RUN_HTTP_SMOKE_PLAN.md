# [P6/S5/S2-c] İki Koşuluk Sınırlı Gerçek HTTP Smoke — Yöntem, Ön-Kapı ve Kanıt Planı

**Issue:** #201 · **Taban:** `main` `a6884f0` (PR #200 merge) · **Referanslar:** Issue #195, #197, #199; PR #196, #198, #200
**Durum:** `PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL` · **Evidence:** `PLAN_ONLY` (gerçek ağ kanıtı yok)

> [!IMPORTANT]
> Bu belge **bir çalıştırma izni değildir**. Bu görevde gerçek HTTP isteği, gerçek çözücü, Uvicorn
> benchmark'ı, 2 koşuluk smoke ve 108 koşuluk pilot **çalıştırılmamıştır**
> (`NO_REAL_HTTP`, `NO_REAL_SOLVER`, `NO_UVICORN_BENCHMARK`, `NO_2_RUN_SMOKE`, `NO_108_RUN_PILOT`, `NO_AUTO_MERGE`).
> 2 koşuluk smoke için **ayrı, açık insan kararı** gerekir. **108 koşuluk pilot, smoke onayından bağımsız olarak ayrıca onay ister**; smoke PASS'i 108 koşu izni doğurmaz.

## 1. Değişmeyen bilimsel sınırlar

- CP-SAT varsayılan motordur. Adaptive LNS (Matched) sezgiseldir; `proof_status=NONE`, hiçbir optimum kanıt yükseltmesi yoktur.
- QAOA ve production `NO_GO`; M3/WP7 A1 `PENDING`, M3 `BLOCKED`, A2–A5 yetkisiz.
- `experiments/m3`, H4.2, P6/S4 ve P6/S5/S1 golden artefaktları salt okunur.
- İki bağımsız eksen: `instance_seed` (problem SHA) ve `solver_seed`. Aynı problem SHA iki çözücüye eşlenir (matched instance).
- Issue #66/#166/#195/#197/#199 durumları ve eski kanonik dosyalar bu görevde değiştirilmez.

## 2. Önerilen en küçük eşleşmiş çift (yürütme YOK)

| # | Alan | Koşu 1 | Koşu 2 |
|---|------|--------|--------|
| 1 | `problem_id` | `cra_n20_balanced_inst101` | `cra_n20_balanced_inst101` |
| 2 | Problem SHA-256 | `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` | aynı |
| 3 | `instance_seed` / `solver_seed` | 101 / 42 | 101 / 42 |
| 4 | Çözücü | `cp_sat` | `adaptive_lns_matched` |
| 5 | Süre bütçesi | 5 s (`cp_sat.time_limit`) | 5 s (`adaptive_lns.time_limit`), `budget=50`, `adaptive_k4_k6`, `high_cost_priority` |

Tutarlılık: P6/S5/S1 golden kaydı aynı çift için CP-SAT `OPTIMAL/PROVEN_OPTIMAL` (cost 201.0) ve LNS `FEASIBLE/NONE` (cost 201.0)
göstermiştir; smoke bu SHA ile **birebir aynı problem baytlarını** üretmeli, sapma durumunda koşu başlamadan durur.
Sonuç eşitliği **beklenti değil gözlemdir**. CP-SAT 5 s içinde optimumu kanıtlayamazsa `FEASIBLE` (`proof_status=NONE`) dönebilir; bu, planın **kabul kriteri** (§3.1) altında geçerli bir *feasible result* olabilir, fakat **mevcut 108 yürütücü bunu hata sayar** (§3.1) ve `OPTIMAL`/`PROVEN_OPTIMAL` ile asla karıştırılmaz.

### 2.1 Düşük maliyetli tek-çözücü readiness checkpoint'i (önerilen 0. adım)

Çift çalışmadan önce, **yalnız CP-SAT** ile `/health` + tek `/v1/solve` (aynı n=20 örneği) önerilir. Amaç: Uvicorn başlangıcı, RLIMIT_AS altında
import/çözüm, loopback RTT ve temiz kapanışın çalıştığını görmek. Bu da ayrı onay kalemidir ve **108 koşu izni değildir**. Checkpoint başarısızsa çift çalıştırılmaz.

## 3. Mevcut kodun durumu — önemli boşluk

`scripts/run_p6_s5_cpsat_lns_108.py` içinde gerçek yol **yalnız 108 koşuluk matrisi** çalıştırır (`run_108_benchmark`); 2 koşuluk bir
`--smoke-pair` modu **yoktur**. `validate_108_matrix_integrity` da 108 koşu bekler. Bu nedenle:

1. 108 yolu 2 koşu için **kullanılamaz** (kullanılırsa ölçek bloklaması/matris kapısı yanlış anlam taşır, ya da 108 koşu başlar).
2. Smoke için ayrı, bu planı birebir uygulayan **dar bir mod** gerekir: sabit 2 koşu, 108 matrisini ve 108 kanonik dosyalarını asla yazmayan ayrı çıktı adı/pointer.
3. Bu mod **bu PR'da eklenmemiştir** (davranış değişikliği, ayrı kod incelemesi ve ayrı onay gerektirir). Sonraki görev kapsamıdır; etkisi: mevcut 108 yolu, golden artefaktlar ve mock testleri değiştirilmemelidir.

Bu PR yalnız plan, kapı tanımı ve ağsız deterministik regresyon testi ekler; mevcut kod davranışı değişmemiştir.

### 3.1 CP-SAT `FEASIBLE` / `OPTIMAL` ayrımı — mevcut yürütücü uyumsuzluğu (S2C-01)

**Mevcut davranış (`a6884f0`, değiştirilmedi):** `parse_solve_response` CP-SAT için `valid_proof = (proof_status == "PROVEN_OPTIMAL")` koşulunu
her durumda uygular; `solver_status=FEASIBLE` + `proof_status=NONE` yanıtı, validator `VALID` ve maliyet geçerli olsa bile
`validation_status=ERROR / solver_status=FAILED / error_code=INVALID_PROOF_STATUS` olarak sınıflanır. `validate_108_matrix_integrity` de
CP-SAT için `proof_status != PROVEN_OPTIMAL` durumunu başarısızlık sayar. Bu, 108 deneyi için tutarlı bir *sıkı* kuraldır ama
bu planın "FEASIBLE hata değildir" ilkesiyle **uyumsuzdur**. Ayrıca `OPTIMAL` ↔ `PROVEN_OPTIMAL` karşılıklı tutarlılığı ayrıca denetlenmez.
**Sonuç: mevcut 108 yürütücü smoke-ready değildir**; 108 runner bu PR'da değiştirilmez.

**Sonraki ayrı smoke yürütücüsü için kabul kriteri (CP-SAT):**

| `solver_status` | `proof_status` | Validator / maliyet | Smoke sonucu | Sınıf |
|---|---|---|---|---|
| `OPTIMAL` | `PROVEN_OPTIMAL` | `VALID`, maliyet sayısal | PASS | `PROVEN_OPTIMAL_RESULT` (optimum referansı olabilir) |
| `FEASIBLE` | `NONE` | `VALID`, maliyet sayısal | PASS (kabul edilebilir) | `FEASIBLE_RESULT`; **optimum/PROVEN_OPTIMAL/referans sayılmaz**, ayrı raporlanır |
| `OPTIMAL` | `NONE` veya `PROVEN_OPTIMAL` dışı | herhangi | FAIL | `INCONSISTENT_PROOF` |
| `FEASIBLE` | `PROVEN_OPTIMAL` | herhangi | FAIL | `INCONSISTENT_PROOF` |
| herhangi | herhangi | validator `INVALID`/`ERROR`, maliyet yok/geçersiz | FAIL | `INVALID_RESULT` |
| 422 / 5xx / 504 / timeout / bozuk JSON / bağlantı hatası / çökme / bellek baskısı | — | — | FAIL + **dur** (G6/G7) | bilinen hata sınıfı |

Adaptive LNS kriteri değişmez: `FEASIBLE` + `proof_status=NONE` + validator `VALID`; `PROVEN_OPTIMAL` → `ANTI_ELEVATION_VIOLATION`.
`FEASIBLE_RESULT` bir CP-SAT koşusu ile LNS maliyet karşılaştırmasında "CP-SAT optimumu" gibi kullanılamaz; yorum yalnız "CP-SAT en iyi bulunan çözüm" olarak yapılır.

## 4. Ön-kapı planı (hepsi geçmeden hiçbir istek gönderilmez)

| Kapı | Gereksinim | Mevcut kod karşılığı |
|------|------------|----------------------|
| G0 | Açık insan onayı (chat/Issue yorumu) + `QIT_ALLOW_REAL_EXPERIMENT_*` ortam değişkeni + `--authorize-run` + `--confirm-real-run` | 108 yolunda var; smoke modunda yeniden yazılacak |
| G1 | Temiz git ağacı, doğru HEAD SHA, golden SHA'lar değişmemiş | test + elle kontrol |
| G2 | Yalnız `127.0.0.1`, tek worker, dinamik port | `start_isolated_uvicorn_server` |
| G3 | `RLIMIT_AS` 512 MiB, uygulanamazsa **fail-closed** (#205 güncellemesi: sınır yalnız çözücü worker'a uygulanır, Uvicorn'a uygulanmaz; bkz. S2-e G3) | S2B-03 (`RuntimeError`, worker ≠ 512 MiB ise `Popen` öncesi) |
| G4 | Çözücü bütçesi 5 s; startup timeout, socket timeout (≥ bütçe + pay) ve `terminate→wait→kill` cleanup | mevcut |
| G5 | Problem SHA'sı golden ile eşit (§2) ve iki istek aynı SHA'yı taşıyor | `build_solve_payload` + SHA karşılaştırma |
| G6 | **Durdurma ölçütleri:** geçersiz JSON (502), HTTP 422, 5xx, 504/timeout, bağlantı hatası, sunucu çökmesi (süreç çıkışı), bellek baskısı (`MemoryError`/OOM/137/`-9`), validator `INVALID`, LNS `PROVEN_OPTIMAL` | `parse_solve_response`, ölçek bloklaması |
| G7 | Koşu 1 başarısızsa koşu 2 **gönderilmez** (`BLOCKED_BY_PREVIOUS_FAILURE`); yeniden deneme yok | S2B-04 |
| G8 | Hiçbir koşulda 2 koşudan fazlası, n=40/60, PMS veya n≤4 için gerçek istek yok | smoke modunda sabit |

Ölçek büyütme yasağı: güvenli minimum 2 koşu dışında ölçek/örnek/tohum/çözücü eklenmez; ek koşu yeni Issue + yeni onay gerektirir.

## 5. Kanıt sözleşmesi

- **Ağ ile çözücü süresi ayrı:** `real_uvicorn_latency_ms` (loopback RTT, gövde okunduktan sonra) ≠ `solver_wall_seconds` (çözücü). Birbirinden türetilmez.
- **Validator durumları:** her koşu için bağımsız validator sonucu (`VALID`/`INVALID`/`NOT_RUN`) ayrı alan.
- **CP-SAT:** `OPTIMAL` (`PROVEN_OPTIMAL`) ile `FEASIBLE` ayrı raporlanır; `FEASIBLE` optimum sayılmaz.
- **LNS anti-elevation:** `proof_status=NONE` zorunlu; `PROVEN_OPTIMAL` → `ANTI_ELEVATION_VIOLATION`, koşu `FAIL`.
- **RSS:** `NOT_MEASURED` (HTTP şeması RSS taşımaz); `RLIMIT_AS` sınır olup ölçüm değildir.
- **Yazım:** run-id altında immutable paket + SHA-256 manifest + **tek atomik pointer** (`os.replace`). Başarısızlıkta kanonik/pointer yazılmaz; `run_id` tekrar kullanılamaz.
- **Etiketler:** test kanıtı `AGENT_REPORTED`; bağımsız CI `CI_UNVERIFIED` (ayrı tutulur). Smoke sonucu `REAL_NETWORK_EVIDENCE` yalnız gerçek Uvicorn soketiyle alınırsa; fixture/mock/TestClient asla bu sınıfa yükseltilmez.
- **Negatif deney (yalnız plan):** PMS ve n≤4 için gerçek 422 `UNSUPPORTED_CAPABILITY` deneyi **kaydedilmiştir, çalıştırılmayacaktır**; şimdilik yalnız mock sözleşmesi (`--verify-negative-mock`) geçerlidir.

## 6. S2B-06 takip notlarının gerçek smoke öncesi durumu

| Takip notu | Durum (`a6884f0`) | Smoke öncesi kabul kriteri |
|------------|-------------------|-----------------------------|
| Manifest SHA alanını zorunlu kılma | **AÇIK** — `resolve_current_108_package` yalnız `manifest_sha256` varsa karşılaştırır (`if expected_manifest_sha and ...`) | Alan yoksa/boşsa `ValueError`; regresyon testi |
| Üç beklenen dosya ve boyut kontrolü | **AÇIK** — pointer'daki dosyalar doğrulanır, ama `.json/.csv/.md` üçlüsü zorunlu değil; `size_bytes` yazılıyor, doğrulanmıyor | Tam üç dosya şart + boyut eşitliği; eksik/fazla/boyut uyuşmazlığında fail-closed |
| Gerçek ağ vs fixture/mock provenans | **KISMEN** — `evidence_class` yazılıyor ve çapraz doğrulanıyor; okuyucu mock sınıfını gerçek paket olarak reddetmiyor | Gerçek yol okuyucusu `REAL_NETWORK_EVIDENCE` dışını reddeder |
| `fsync` yoksa power-loss iddiası yok | **KARŞILANDI (iddia sınırı)** — kodda `fsync` yok; belge yalnız crash-safe görünürlük iddia ediyor | Bu planda da power-loss dayanıklılığı iddia edilmez |
| Legacy kök üçlü authoritative değil | **KARŞILANDI (belge)** — yetkili kaynak pointer + immutable paket | Smoke yalnız pointer'dan okur |

İlk iki satır ve üçüncü satır gerçek smoke öncesi **ön koşul olarak açıktır**; kod değişikliği ayrı onay/PR gerektirir ve bu PR'da yapılmamıştır.

## 7. Onay kapısı ve sonraki adım

1. İnsan bu planı inceler. Gerekirse sonraki PR: `--smoke-pair` modu + §6 açık maddeleri (yalnız mock testle).
2. İnsan, açık ve ayrı bir kararla (a) readiness checkpoint'i ve (b) 2 koşuluk smoke'u onaylar. Onay metni HEAD SHA'yı ve §2 çiftini adlandırmalıdır.
3. 108 koşuluk pilot: **ayrı onay**; smoke sonucuna otomatik bağlı değildir.

Durum: `PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL`.

## 8. Test raporu (rev. S2C-01) — `AGENT_REPORTED`, `CI_UNVERIFIED`

- Komut: `python3 -m pytest tests/test_p6_s5_s2c_smoke_plan.py tests/test_p6_s5_s2_http_runner.py tests/test_p6_s5_s2_comparison_infra.py tests/test_p6_s5_generator_smoke.py -q`
- Sonuç: **101 passed**, 0 failed, 1 uyarı (starlette deprecation). Yerel, ajan raporlu; bağımsız CI çalıştırması yoktur.
- Yeni testler (S2-c dosyasında toplam 7): mevcut yürütücünün CP-SAT `OPTIMAL/PROVEN_OPTIMAL`'ı kabul ettiği, `FEASIBLE/NONE`'u `INVALID_PROOF_STATUS` ile reddettiği (belgelenmiş uyumsuzluk) ve §3.1 kabul kriteri ifadelerinin dokümanda bulunduğu.
- Testler ağ/süreç erişimini engeller; gerçek HTTP, çözücü, Uvicorn, 2 koşuluk smoke ve 108 pilot çalıştırılmadı. `scripts/run_p6_s5_cpsat_lns_108.py` değiştirilmedi.
