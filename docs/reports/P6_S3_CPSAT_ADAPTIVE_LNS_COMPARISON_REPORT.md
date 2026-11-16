# QIT P6/S3 — CP-SAT ve Adaptive LNS (Matched) HTTP API Karşılaştırma Raporu

- **Görev:** P6/S3 CP-SAT ve Adaptive LNS (Matched) Yöntemlerinin Karşılaştırılması
- **Tarih:** 2026-11-16
- **Geliştirici Ajan:** Antigravity (Advanced Agentic Coding)
- **Taban Commit SHA:** `e938460503c683f1da5a873a7ec1b27476a33590` (`origin/main` — PR #192 merge sonrası)
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) (Solver MVP pilot kapısı — **OPEN**), [Issue #166](https://github.com/itopall/QIT/issues/166) (P5 Kıyaslama ve Karar Planı — **OPEN**)
- **Referans Dokümanlar:**
  - [`AGENTS.md`](../../AGENTS.md) (Ajan çalışma protokolü ve korunan ağaç kuralları)
  - [`PROJECT_STATE.md`](../../PROJECT_STATE.md) (Kanonik gerçeklik durumu ve 13 Kasım 2026 pilot kabul kararı)
  - [`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../p5/S5A_SCIENTIFIC_DECISION_REPORT.md) (P5/S5-a Bilimsel Karar ve Yöntem Seçimi Raporu)
  - [`docs/reports/P6_S1_PILOT_READINESS_AUDIT_REPORT.md`](P6_S1_PILOT_READINESS_AUDIT_REPORT.md) (P6/S1 Pilot Hazırlık Denetimi Raporu)
  - [`docs/reports/P6_S2_ADAPTIVE_LNS_INTEGRATION_REPORT.md`](P6_S2_ADAPTIVE_LNS_INTEGRATION_REPORT.md) (P6/S2 Adaptive LNS Entegrasyon Raporu)

> [!IMPORTANT]
> **BİLİMSEL VE OPERASYONEL SINIR BEYANI:**
> 1. **Tek Operatörlü Yerel Pilot Kapsamı:** Bu karşılaştırma, yalnızca tek operatörlü yerel ortamda (`127.0.0.1`), tek Uvicorn worker süreci, 512 MiB `RLIMIT_AS` sanal bellek tavanı, 30s varsayılan / 120s tavan zaman aşımı ve en fazla 2 eşzamanlı alt-süreç kısıtında çalışacak şekilde yürütülmüştür. Üretim dağıtımı (`production deployment`) veya çok kullanıcılı ağ erişimi onaylanmamıştır (`NO_GO`).
> 2. **Kuantum ve İstatistiksel Ayrım:** Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı kesinlikle yoktur. İstatistiksel üstünlük iddiasında bulunulmamıştır. CPU durum-vektörü QAOA (`lns_qaoa`), P5/S5-a bilimsel kararında belirlendiği üzere pilot kapsamı dışında bırakılmıştır (`NO_GO`).
> 3. **CP-SAT Varsayılan Motor:** CP-SAT birincil ve varsayılan çözücü motoru olmaya devam etmektedir (`DEFAULT_SOLVER_ID = "cp_sat"`). Adaptive LNS (Matched), yalnızca $n > 4$ kısıtlı kaynak atama problemi için hızlı bir alternatif sezgiseldir.
> 4. **Anti-Elevation Garantisi:** Adaptive LNS bir sezgisel yöntemdir (`VALIDATED_FEASIBLE_HEURISTIC`). Çözüm maliyeti CP-SAT optimumu ile aynı çıksa dahi sonuçlar asla `PROVEN_OPTIMAL` olarak işaretlenmez ve `proof_status="NONE"` döner.
> 5. **Bellek Telemetrisi Beyanı:** HTTP API yanıt şemasında alt-süreç anlık RSS telemetrisi yer almadığından, bağımsız alt-süreç bellek ölçümü `NOT_MEASURED` olarak açıkça işaretlenmiştir (Linux alt-süreç `RLIMIT_AS 512 MiB` tavanı katı şekilde uygulanmaktadır).
> 6. **Korunan Ağaç ve Geçmiş Veriler:** H4.2 karar kılavuzu, `experiments/m3` ve dondurulmuş geçmiş deney verileri bit düzeyinde korunmuştur. Yeni 828 koşuluk deney veya ağır kıyaslama yapılmamıştır. [Issue #66](https://github.com/itopall/QIT/issues/66) ve [Issue #166](https://github.com/itopall/QIT/issues/166) açık (**OPEN**) bırakılmıştır.

---

## 1. Deney Tasarımı ve Metodoloji

P6/S3 kapsamında, P6/S2 ile HTTP API'ye entegre edilen `adaptive_lns` (Matched) motoru ile sistemin varsayılan motoru olan `cp_sat`, gerçek HTTP API uç noktası (`POST /v1/solve`) üzerinden karşılaştırılmıştır.

### 1.1 Problem Seti
Adaptive LNS motorunun $k \in \{4, 6\}$ alt-problem komşuluk yapısı gereği $n > 4$ koşulu katı bir biçimde korunmuş ve aşağıdaki deterministik `constrained_resource_allocation` (CRA) problemleri kullanılmıştır:
- **CRA-06:** $n = 6$ görev, 3 kaynak ($R_1, R_2, R_3$; kapasite: 3), drop cezası: 250.0.
- **CRA-08:** $n = 8$ görev, 3 kaynak ($R_1, R_2, R_3$; kapasite: 3), drop cezası: 250.0.
- **CRA-10:** $n = 10$ görev, 4 kaynak ($R_1..R_4$; kapasite: 3), drop cezası: 250.0.
- **CRA-12:** $n = 12$ görev, 4 kaynak ($R_1..R_4$; kapasite: 4), drop cezası: 250.0.

### 1.2 Yürütme Parametreleri
- **Test İstemcisi:** `fastapi.testclient.TestClient` (`base_url="http://127.0.0.1"`).
- **Tekrar ve Tohum:** Her problem boyutu ve çözücü için 3 tekrar (toplam 24 koşu), sabit tohum (`seed=42`).
- **Süre Sınırı:** Her iki çözücü için istek başına `time_limit = 5.0` saniye.
- **Adaptive LNS Yapılandırması:** `mode="adaptive_k4_k6"`, `policy="high_cost_priority"`, `budget=200`, `seed=42`.
- **CP-SAT Yapılandırması:** `random_seed=42`, `time_limit=5.0`.

---

## 2. Karşılaştırmalı Sonuçlar ve Bulgular

Tüm koşularda her iki çözücü de %100 geçerli (`validation_status="VALID"`) ve uygulanabilir (`is_feasible=True`) çözümler üretmiştir.

### 2.1 Sayısal Ölçüm Tablosu (24 Koşu)

| Problem ($n$) | Çözücü | Tekrar | Çözüm Maliyeti | Çözücü Süresi (s) | HTTP Gecikmesi (ms) | Fizibilite | Kanıt Durumu (Proof) | Kanıt Sınıfı | Bellek |
|---|---|---|---|---|---|---|---|---|---|
| **$n=6$** | `cp_sat` | #1 | **72.0** | 0.0472s | 132.3ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=6$** | `cp_sat` | #2 | **72.0** | 0.0469s | 127.2ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=6$** | `cp_sat` | #3 | **72.0** | 0.0465s | 121.5ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=6$** | `adaptive_lns_matched` | #1 | **72.0** | 0.3203s | 396.7ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=6$** | `adaptive_lns_matched` | #2 | **72.0** | 0.3180s | 388.6ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=6$** | `adaptive_lns_matched` | #3 | **72.0** | 0.3156s | 387.3ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=8$** | `cp_sat` | #1 | **113.0** | 0.0473s | 126.2ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=8$** | `cp_sat` | #2 | **113.0** | 0.0471s | 120.0ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=8$** | `cp_sat` | #3 | **113.0** | 0.0473s | 123.3ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=8$** | `adaptive_lns_matched` | #1 | **113.0** | 0.3214s | 395.3ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=8$** | `adaptive_lns_matched` | #2 | **113.0** | 0.3894s | 483.9ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=8$** | `adaptive_lns_matched` | #3 | **113.0** | 0.3266s | 399.9ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=10$** | `cp_sat` | #1 | **98.0** | 0.0493s | 126.9ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=10$** | `cp_sat` | #2 | **98.0** | 0.0507s | 125.8ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=10$** | `cp_sat` | #3 | **98.0** | 0.0479s | 123.6ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=10$** | `adaptive_lns_matched` | #1 | **98.0** | 0.3524s | 428.0ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=10$** | `adaptive_lns_matched` | #2 | **98.0** | 0.3992s | 470.8ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=10$** | `adaptive_lns_matched` | #3 | **98.0** | 0.3611s | 439.2ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=12$** | `cp_sat` | #1 | **119.0** | 0.0557s | 153.9ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=12$** | `cp_sat` | #2 | **119.0** | 0.0509s | 148.2ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=12$** | `cp_sat` | #3 | **119.0** | 0.0555s | 150.2ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=12$** | `adaptive_lns_matched` | #1 | **119.0** | 0.4063s | 495.0ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=12$** | `adaptive_lns_matched` | #2 | **119.0** | 0.3740s | 448.8ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=12$** | `adaptive_lns_matched` | #3 | **119.0** | 0.3973s | 469.4ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |

### 2.2 Temel Analiz ve Gözlemler

1. **Çözüm Maliyeti ve Kalitesi:** Küçük deterministik problemlerde ($n \in \{6, 8, 10, 12\}$), Adaptive LNS (Matched) CP-SAT ile aynı maliyet değerlerine (72.0, 113.0, 98.0, 119.0) ulaşmıştır.
2. **Optimumluk Kanıtı Ayrımı (Anti-Elevation):**
   - CP-SAT, modelin tam sınırlarını kanıtladığı için `proof_status="PROVEN_OPTIMAL"` ve `evidence_class="VALIDATED_PROVEN_OPTIMAL"` statüsü kazanmıştır.
   - Adaptive LNS aynı maliyete ulaşsa dahi bir sezgisel arama olduğu için asla `PROVEN_OPTIMAL` ilan edilmemiş; `proof_status="NONE"` ve `evidence_class="VALIDATED_FEASIBLE_HEURISTIC"` olarak mühürlenmiştir. Anti-elevation güvencesi kusursuz işlemiştir.
3. **Çözücü Süresi ve HTTP Gecikmesi:**
   - Küçük problemlerde doğrudan CP-SAT çözümü tek aşamalı olduğundan ortalama ~0.047s–0.055s çözücü süresi ve ~120ms–150ms HTTP gecikmesi ile sonuçlanmıştır.
   - Adaptive LNS ardışık komşuluk dekompozisyon adımları (başlangıç sezgiseli + iteratif alt-problem çözümleri) çalıştırdığı için ortalama ~0.315s–0.406s çözücü süresi ve ~387ms–495ms HTTP gecikmesi üretmiştir.
4. **Fizibilite:** Bağımsız doğrulayıcı (`validator.validate_candidate_solution`) 24 koşunun tamamında kısıt ihlali olmadığını onaylamıştır (`is_feasible=True`, `validation_status="VALID"`).

---

## 3. Hata Senaryoları ve Kısıt Denetimi (Negatif Testler)

Kritik güvenlik ve mimari sınırlar gerçek HTTP istekleri ile test edilmiş ve fail-closed koruması doğrulanmıştır:

| Test Senaryosu | İstek Tipi | Gönderilen Parametre | Beklenen HTTP Durumu | Dönen Hata Kodu | Doğrulama Durumu |
|---|---|---|---|---|---|
| **PMS Çizelgeleme Kısıtı** | `/v1/solve` | `parallel_machine_scheduling` + `solver="adaptive_lns"` | `422 Unprocessable Entity` | `UNSUPPORTED_CAPABILITY` | **PASS** |
| **CRA Küçük Boyut Kısıtı ($n=3$)** | `/v1/solve` | `n_tasks=3` + `solver="adaptive_lns"` | `422 Unprocessable Entity` | `UNSUPPORTED_CAPABILITY` | **PASS** |
| **CRA Küçük Boyut Kısıtı ($n=4$)** | `/v1/solve` | `n_tasks=4` + `solver="adaptive_lns"` | `422 Unprocessable Entity` | `UNSUPPORTED_CAPABILITY` | **PASS** |
| **P2-A Küçük Boyut Kısıtı ($n \le 4$)** | `/v1/business/allocation/solve` | 3 tasks + `solver="adaptive_lns"` | `422 Unprocessable Entity` | `UNSUPPORTED_CAPABILITY` | **PASS** |

---

## 4. Web UI ve API Çözücü Sözleşme Eşleşmesi

Web arayüzü dosyaları ile sunucu API çözücü tanımları arasındaki tutarlılık denetlenmiştir:
- `qit_solver/web/index.html`: `#p2a-solver-select`, `#solver` ve `#json-solver` menülerinde `cp_sat` (varsayılan) ve `adaptive_lns` seçenekleri mevcuttur (**PASS**).
- `qit_solver/web/app.js`: Çizelgeleme seçildiğinde veya $n \le 4$ olduğunda `adaptive_lns` seçeneği `disabled=true` yapılmakta ve uygun uyarı metni gösterilmektedir (**PASS**).
- `qit_solver/web/business_allocation.js`: `updateP2ALnsOption()` fonksiyonu ile tablo verisinde `taskCount <= 4` olduğunda LNS seçeneği devre dışı bırakılmaktadır (**PASS**).
- `qit_solver/web/json_solve.js`: `updateJsonLnsOption()` fonksiyonu ile JSON metninde PMS veya $n \le 4$ tespit edildiğinde LNS seçeneği devre dışı bırakılmaktadır (**PASS**).

---

## 5. Doğrulama Kanıtları ve Testler

- **Karşılaştırma Betiği:** [`scripts/run_p6_s3_cpsat_lns_comparison.py`](../../scripts/run_p6_s3_cpsat_lns_comparison.py) (24 ölçüm, 4 negatif senaryo, 4 UI kontrolü — %100 PASS).
- **Yeni Test Paketi:** [`tests/test_p6_s3_cpsat_lns_comparison.py`](../../tests/test_p6_s3_cpsat_lns_comparison.py) (10 passed in 4.15s).
- **P6/S2 Entegrasyon Paketi:** `tests/test_p6_s2_adaptive_lns.py` (15 passed).
- **Ham Veri Artefaktları:**
  - JSON: [`reports/p6_s3_cpsat_lns_comparison.json`](../../reports/p6_s3_cpsat_lns_comparison.json)
  - CSV: [`reports/p6_s3_cpsat_lns_comparison.csv`](../../reports/p6_s3_cpsat_lns_comparison.csv)
  - Markdown: [`reports/p6_s3_cpsat_lns_comparison.md`](../../reports/p6_s3_cpsat_lns_comparison.md)

---

## 6. Kalan Riskler ve Kapsam Sınırları

1. **Üretim Dağıtımı Kapsam Dışıdır:** QIT Solver MVP v0.1.0 yalnızca tek operatörlü kontrollü yerel pilot için `READY` statüsündedir; genel üretim ortamına dağıtım onaylanmamıştır (`NO_GO`).
2. **Bellek Telemetrisi Sınırı:** Alt-süreç başına anlık RSS telemetrisi HTTP yanıt şemasına dahil edilmemiştir (`NOT_MEASURED`). Güvenlik seviyesinde Linux alt-süreç `RLIMIT_AS 512 MiB` sınırı ile bellek tavanı zorlanmaktadır.
3. **Problem Ailesi Kısıtı:** Adaptive LNS yalnızca $n > 4$ kısıtlı kaynak atama problemlerinde desteklenir; paralel makine çizelgeleme için desteklenmez.
4. **Açık İş Takibi:** Issue #66 ve Issue #166 açık (**OPEN**) bırakılmıştır.
