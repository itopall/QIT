# QIT P6/S3 — CP-SAT ve Adaptive LNS (Matched) HTTP API Karşılaştırma Raporu (P6/S3-b Bağımsız Doğrulama)

- **Görev:** P6/S3 CP-SAT ve Adaptive LNS (Matched) Yöntemlerinin Karşılaştırılması & P6/S3-b Bağımsız Doğrulaması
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
> 1. **TestClient ile Gerçek Uvicorn Ağ Ölçümlerinin Ayrımı:** `fastapi.testclient.TestClient`, bellek-içi doğrudan ASGI yönlendirme simülasyonudur ve işletim sistemi ağ soketi (TCP) içermez. **TestClient ölçümleri gerçek ağ HTTP kanıtı olarak sunulamaz ve kabul edilmez.** Gerçek ağ HTTP kanıtı, yalnızca `127.0.0.1` üzerinde tek worker olarak başlatılan bağımsız Uvicorn HTTP sunucusuna TCP loopback soketi üzerinden yapılan gerçek HTTP istekleri ile toplanmıştır.
> 2. **Metrik Kaynaklarının Açık Ayrımı:**
>    - **HTTP Gecikmesi (`real_uvicorn_latency_ms`):** İstemci tarafı wall-clock süresi ile ölçülen `127.0.0.1` gerçek TCP bağlantı, istek aktarım, sunucu işleme ve yanıt okuma süresidir.
>    - **TestClient Süresi (`testclient_latency_ms`):** Doğrudan ASGI bellek-içi işleme süresidir; soket ek yükü içermez.
>    - **Çözücü Süresi (`solver_wall_seconds`):** İzole Linux alt-süreci içinde çözücü motorunun saf yürütme süresidir (`evidence.solver_wall_seconds`).
>    - **Bellek Metriği:** Linux alt-süreç `RLIMIT_AS 512 MiB` sanal adres tavanı ile sınırlandırılmıştır; HTTP yanıt şemasında dinamik RSS telemetrisi yer almadığından `NOT_MEASURED` olarak açıkça işaretlenmiştir.
> 3. **Tek Operatörlü Yerel Pilot Kapsamı:** Bu karşılaştırma, yalnızca tek operatörlü yerel ortamda (`127.0.0.1`), tek Uvicorn worker süreci, 512 MiB `RLIMIT_AS` sanal bellek tavanı, 30s varsayılan / 120s tavan zaman aşımı ve en fazla 2 eşzamanlı alt-süreç kısıtında çalışacak şekilde yürütülmüştür. Üretim dağıtımı (`production deployment`) veya çok kullanıcılı ağ erişimi onaylanmamıştır (`NO_GO`).
> 4. **Kuantum ve İstatistiksel Ayrım:** Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı kesinlikle yoktur. İstatistiksel üstünlük iddiasında bulunulmamıştır. CPU durum-vektörü QAOA (`lns_qaoa`), P5/S5-a bilimsel kararında belirlendiği üzere pilot kapsamı dışında bırakılmıştır (`NO_GO`).
> 5. **CP-SAT Varsayılan Motor:** CP-SAT birincil ve varsayılan çözücü motoru olmaya devam etmektedir (`DEFAULT_SOLVER_ID = "cp_sat"`). Adaptive LNS (Matched), yalnızca $n > 4$ kısıtlı kaynak atama problemi için hızlı bir alternatif sezgiseldir.
> 6. **Anti-Elevation Garantisi:** Adaptive LNS bir sezgisel yöntemdir (`VALIDATED_FEASIBLE_HEURISTIC`). Çözüm maliyeti CP-SAT optimumu ile aynı çıksa dahi sonuçlar asla `PROVEN_OPTIMAL` olarak işaretlenmez ve `proof_status="NONE"` döner.
> 7. **Korunan Ağaç ve Geçmiş Veriler:** H4.2 karar kılavuzu, `experiments/m3` ve dondurulmuş geçmiş deney verileri bit düzeyinde korunmuştur. Yeni 828 koşuluk deney veya ağır kıyaslama yapılmamıştır. [Issue #66](https://github.com/itopall/QIT/issues/66) ve [Issue #166](https://github.com/itopall/QIT/issues/166) açık (**OPEN**) bırakılmıştır.

---

## 1. Deney Tasarımı ve Metodoloji

P6/S3-b kapsamında, P6/S2 ile HTTP API'ye entegre edilen `adaptive_lns` (Matched) motoru ile sistemin varsayılan motoru olan `cp_sat`, gerçek ağ HTTP uç noktası (`POST /v1/solve`) üzerinden karşılaştırılmıştır.

### 1.1 Problem Seti
Adaptive LNS motorunun $k \in \{4, 6\}$ alt-problem komşuluk yapısı gereği $n > 4$ koşulu katı bir biçimde korunmuş ve aşağıdaki deterministik `constrained_resource_allocation` (CRA) problemleri kullanılmıştır:
- **CRA-06:** $n = 6$ görev, 3 kaynak ($R_1, R_2, R_3$; kapasite: 3), drop cezası: 250.0.
- **CRA-08:** $n = 8$ görev, 3 kaynak ($R_1, R_2, R_3$; kapasite: 3), drop cezası: 250.0.
- **CRA-10:** $n = 10$ görev, 4 kaynak ($R_1..R_4$; kapasite: 3), drop cezası: 250.0.
- **CRA-12:** $n = 12$ görev, 4 kaynak ($R_1..R_4$; kapasite: 4), drop cezası: 250.0.

### 1.2 Yürütme Parametreleri
- **Gerçek Ağ Sunucusu:** Uvicorn (`0.52.1`), `127.0.0.1`, tek worker, izole alt-süreç.
- **Gerçek Ağ İstemcisi:** Python standart kütüphanesi `urllib.request` (gerçek TCP loopback soketi üzerinden HTTP/1.1 POST).
- **Test İstemcisi:** `fastapi.testclient.TestClient` (`base_url="http://127.0.0.1"`, bellek-içi ASGI).
- **Tekrar ve Tohum:** Her problem boyutu ve çözücü için 3 tekrar (toplam 24 koşu), sabit tohum (`seed=42`).
- **Süre Sınırı:** Her iki çözücü için istek başına `time_limit = 5.0` saniye.
- **Adaptive LNS Yapılandırması:** `mode="adaptive_k4_k6"`, `policy="high_cost_priority"`, `budget=200`, `seed=42`.
- **CP-SAT Yapılandırması:** `random_seed=42`, `time_limit=5.0`.

---

## 2. Karşılaştırmalı Sonuçlar ve Bulgular

Tüm koşularda her iki çözücü de %100 geçerli (`validation_status="VALID"`) ve uygulanabilir (`is_feasible=True`) çözümler üretmiştir.

### 2.1 Sayısal Ölçüm Tablosu (24 Koşu)

| Problem ($n$) | Çözücü | Tekrar | Maliyet | Çözücü Süresi (s) | Gerçek Uvicorn Gecikmesi (ms) | TestClient Gecikmesi (ms) | Fizibilite | Kanıt Durumu (Proof) | Kanıt Sınıfı | Bellek |
|---|---|---|---|---|---|---|---|---|---|---|
| **$n=6$** | `cp_sat` | #1 | **72.0** | 0.0922s | 234.5ms | 239.3ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=6$** | `cp_sat` | #2 | **72.0** | 0.0765s | 203.1ms | 234.5ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=6$** | `cp_sat` | #3 | **72.0** | 0.0943s | 235.9ms | 216.7ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=6$** | `adaptive_lns_matched` | #1 | **72.0** | 0.7125s | 838.5ms | 802.9ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=6$** | `adaptive_lns_matched` | #2 | **72.0** | 0.6875s | 826.6ms | 780.8ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=6$** | `adaptive_lns_matched` | #3 | **72.0** | 0.6337s | 747.7ms | 844.1ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=8$** | `cp_sat` | #1 | **113.0** | 0.0717s | 191.5ms | 219.7ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=8$** | `cp_sat` | #2 | **113.0** | 0.0935s | 228.6ms | 233.9ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=8$** | `cp_sat` | #3 | **113.0** | 0.0739s | 191.9ms | 195.5ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=8$** | `adaptive_lns_matched` | #1 | **113.0** | 0.6615s | 790.9ms | 817.4ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=8$** | `adaptive_lns_matched` | #2 | **113.0** | 0.5749s | 702.4ms | 832.1ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=8$** | `adaptive_lns_matched` | #3 | **113.0** | 0.7226s | 859.6ms | 815.8ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=10$** | `cp_sat` | #1 | **98.0** | 0.0959s | 233.1ms | 222.0ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=10$** | `cp_sat` | #2 | **98.0** | 0.0965s | 230.0ms | 191.8ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=10$** | `cp_sat` | #3 | **98.0** | 0.0966s | 226.7ms | 187.3ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=10$** | `adaptive_lns_matched` | #1 | **98.0** | 0.7548s | 898.4ms | 844.1ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=10$** | `adaptive_lns_matched` | #2 | **98.0** | 0.7106s | 833.4ms | 910.3ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=10$** | `adaptive_lns_matched` | #3 | **98.0** | 0.7327s | 847.5ms | 743.1ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=12$** | `cp_sat` | #1 | **119.0** | 0.0973s | 230.5ms | 232.8ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=12$** | `cp_sat` | #2 | **119.0** | 0.0855s | 198.4ms | 200.7ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=12$** | `cp_sat` | #3 | **119.0** | 0.0975s | 237.9ms | 231.2ms | VALID | `PROVEN_OPTIMAL` | `VALIDATED_PROVEN_OPTIMAL` | NOT_MEASURED |
| **$n=12$** | `adaptive_lns_matched` | #1 | **119.0** | 0.7473s | 886.1ms | 861.6ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=12$** | `adaptive_lns_matched` | #2 | **119.0** | 0.7659s | 898.7ms | 920.0ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |
| **$n=12$** | `adaptive_lns_matched` | #3 | **119.0** | 0.7653s | 882.5ms | 806.2ms | VALID | `NONE` | `VALIDATED_FEASIBLE_HEURISTIC` | NOT_MEASURED |

### 2.2 Temel Analiz ve Gözlemler

1. **TestClient ve Gerçek Uvicorn Ağ Gecikmesi Karşılaştırması:**
   - Gerçek Uvicorn HTTP gecikmesi (`real_uvicorn_latency_ms`), CP-SAT için ortalama ~191–238ms, Adaptive LNS için ortalama ~702–898ms arasında ölçülmüştür.
   - TestClient gecikmesi (`testclient_latency_ms`), CP-SAT için ortalama ~187–239ms, Adaptive LNS için ortalama ~743–920ms arasındadır.
   - İki istemci tipi arasındaki fark, soket katmanı ve işletim sistemi TCP döngüsü ek yükünü yansıtmaktadır; TestClient tek başına gerçek ağ kanıtı sayılmamaktadır.
2. **Çözüm Maliyeti ve Kalitesi:** Küçük deterministik CRA problemlerinde ($n \in \{6, 8, 10, 12\}$), Adaptive LNS (Matched) CP-SAT ile tam olarak aynı maliyet değerlerine (72.0, 113.0, 98.0, 119.0) ulaşmıştır.
3. **Optimumluk Kanıtı Ayrımı (Anti-Elevation):**
   - CP-SAT, modelin tam sınırlarını kanıtladığı için `proof_status="PROVEN_OPTIMAL"` ve `evidence_class="VALIDATED_PROVEN_OPTIMAL"` statüsü kazanmıştır.
   - Adaptive LNS aynı maliyete ulaşsa dahi bir sezgisel arama olduğu için asla `PROVEN_OPTIMAL` ilan edilmemiş; `proof_status="NONE"` ve `evidence_class="VALIDATED_FEASIBLE_HEURISTIC"` olarak mühürlenmiştir. Anti-elevation güvencesi kusursuz işlemiştir.
4. **Çözücü Süresi:**
   - CP-SAT çözümleri tek aşamalı izole alt-süreçte ortalama ~0.071s–0.098s çözücü süresi almıştır.
   - Adaptive LNS ardışık komşuluk dekompozisyon adımları çalıştırdığı için ortalama ~0.57s–0.77s çözücü süresi üretmiştir.
5. **Fizibilite:** Bağımsız doğrulayıcı (`validator.validate_candidate_solution`) 24 koşunun tamamında kısıt ihlali olmadığını onaylamıştır (`is_feasible=True`, `validation_status="VALID"`).

---

## 3. Hata Senaryoları ve Kısıt Denetimi (Negatif Testler)

Kritik güvenlik ve mimari sınırlar hem gerçek Uvicorn HTTP istekleri hem de TestClient ile test edilmiş ve fail-closed koruması doğrulanmıştır:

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

- **Karşılaştırma Betiği:** [`scripts/run_p6_s3_cpsat_lns_comparison.py`](../../scripts/run_p6_s3_cpsat_lns_comparison.py) (24 ölçüm, gerçek Uvicorn + TestClient, 4 negatif senaryo, 4 UI kontrolü — %100 PASS).
- **Yeni Test Paketi:** [`tests/test_p6_s3_cpsat_lns_comparison.py`](../../tests/test_p6_s3_cpsat_lns_comparison.py) (12 passed in 5.40s).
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
