# QIT P6/S2 — Adaptive LNS (Matched) HTTP API ve Web UI Entegrasyon Raporu

- **Görev:** P6/S2 Adaptive LNS (Matched) Motorunun HTTP API ve Web UI Entegrasyonu
- **Tarih:** 2026-11-16
- **Geliştirici Ajan:** Antigravity (Advanced Agentic Coding)
- **Taban Commit SHA:** `820296402d4d441d1ab263b16f3d7934e2e512a0` (`origin/main` — PR #191 merge sonrası)
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) (Solver MVP pilot kapısı — **OPEN**), [Issue #166](https://github.com/itopall/QIT/issues/166) (P5 Kıyaslama ve Karar Planı — **OPEN**)
- **Referans Dokümanlar:**
  - [`AGENTS.md`](../../AGENTS.md) (Ajan çalışma protokolü ve korunan ağaç kuralları)
  - [`PROJECT_STATE.md`](../../PROJECT_STATE.md) (Kanonik gerçeklik durumu ve 13 Kasım 2026 pilot kabul kararı)
  - [`PROJECT_STATUS.md`](../../PROJECT_STATUS.md) (Pusula paneli açık iş listesi)
  - [`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../p5/S5A_SCIENTIFIC_DECISION_REPORT.md) (P5/S5-a Bilimsel Karar ve Yöntem Seçimi Raporu)
  - [`docs/reports/P6_S1_PILOT_READINESS_AUDIT_REPORT.md`](P6_S1_PILOT_READINESS_AUDIT_REPORT.md) (P6/S1 Pilot Hazırlık Denetimi Raporu)

> [!IMPORTANT]
> **BİLİMSEL VE OPERASYONEL SINIR BEYANI:**
> 1. **Tek Operatörlü Yerel Pilot Kapsamı:** Bu entegrasyon, yalnızca tek operatörlü yerel ortamda (`127.0.0.1`), tek Uvicorn worker süreci, 512 MiB `RLIMIT_AS` sanal bellek tavanı, 30s/120s zaman aşımı ve en fazla 2 eşzamanlı alt-süreç kısıtında çalışacak şekilde tasarlanmıştır. Üretim dağıtımı (`production deployment`) veya çok kullanıcılı ağ erişimi onaylanmamıştır (`NO_GO`).
> 2. **Kuantum Ayrımı ve QAOA Dışlanması:** P5/S5-a bilimsel kararında belirlendiği üzere CPU durum-vektörü QAOA (`lns_qaoa`) pilot kapsamı dışında bırakılmıştır (`NO_GO`). Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı iddiası kesinlikle yoktur.
> 3. **CP-SAT Varsayılan Motor:** CP-SAT birincil ve varsayılan çözücü motoru olmaya devam etmektedir (`DEFAULT_SOLVER_ID = "cp_sat"`). Adaptive LNS, yalnızca kısıtlı kaynak atama problemi için alternatif bir sezgisel yöntem olarak sunulmuştur.
> 4. **Problem Ailesi Kısıtı ve Güvenli Hata (Fail-Closed):** Adaptive LNS motoru yalnızca `constrained_resource_allocation` (Kısıtlı Kaynak Atama, CRA) problem ailesini destekler ($k \in \{4, 6\}$ büyük komşuluk gereksinimi nedeniyle $n > 4$ görev koşuluyla). Paralel makine çizelgeleme (`parallel_machine_scheduling`) problemi kesinlikle desteklenmez; bu tür isteklerde API `422 UNSUPPORTED_CAPABILITY` hatası verir ve Web UI üzerinde ilgili seçenek otomatik olarak devre dışı bırakılır.
> 5. **Anti-Elevation Garantisi:** Adaptive LNS bir sezgisel yöntemdir (`VALIDATED_FEASIBLE_HEURISTIC`). Çözüm maliyeti teorik sınıra veya CP-SAT sonucuna eşit çıksa dahi sonuçlar asla `PROVEN_OPTIMAL` olarak işaretlenmez, `execution_proof` mühürlenmez ve `proof_status="NONE"` döner.
> 6. **Korunan Ağaç ve Geçmiş Veriler:** H4.2 karar kılavuzu, `experiments/m3` ve dondurulmuş geçmiş deney verileri bit düzeyinde korunmuştur. Yeni 828 koşuluk deney veya uzun benchmark çalıştırılmamıştır. [Issue #66](https://github.com/itopall/QIT/issues/66) ve [Issue #166](https://github.com/itopall/QIT/issues/166) açık (**OPEN**) bırakılmıştır.

---

## 1. Entegrasyon Mimarisi ve Tasarım İlkeleri

### 1.1 Çözücü Adaptörü (`AdaptiveLNSAdapter`)
`qit_solver/adapter.py` içinde `SolverAdapter` soyut sınıfından türetilen `AdaptiveLNSAdapter` oluşturulmuştur:
- **Kayıtlı Kimlikler:** `adaptive_lns` ve geriye dönük eşleştirme alias'ı `adaptive_lns_matched`.
- **Desteklenen Problem Ailesi:** Yalnızca `constrained_resource_allocation`.
- **Önkoşul Kontrolü (`can_solve`):** Problem tipi `constrained_resource_allocation` değilse veya problemdeki görev sayısı $n \le 4$ ise fail-closed prensibiyle `False` döner ve açıklayıcı gerekçe sunar.
- **Yürütme Mantığı (`solve`):**
  1. Başlangıç çözümü (incumbent) olarak `solve_classical_heuristic` veya drop açık ise tümü drop olan çözüm atanır.
  2. `run_adaptive_decomposition_harness` motoru çağrılarak k=4/k=6 CP-SAT alt-problem çözümüyle büyük komşuluk araması yürütülür.
  3. Çıktı `CandidateAssignment` nesnesi olarak paketlenir; `solver_status` kesinlikle `"FEASIBLE"` olarak ayarlanır.

### 1.2 Çözücü Kayıt Defteri (`qit_solver/registry.py`)
`create_default_registry()` fonksiyonuna `register_adaptive_lns_solver()` çağrısı eklenerek `adaptive_lns` ve `adaptive_lns_matched` çözücüleri kısıtlı kaynak atama ailesine kaydedilmiştir. Paralel makine çizelgeleme ailesine kesinlikle dahil edilmemiştir.

### 1.3 Çizelgeleme Hizmeti Tecriti (`qit_solver/scheduling_service.py`)
Çizelgeleme servisinin `scheduling_competition` fonksiyonuna `adaptive_lns` ve `adaptive_lns_matched` kontrolleri eklenmiştir. Çizelgeleme probleminde bu çözücüler seçildiğinde sistem sahte bir fallback yapmak yerine açıkça `SolverExecutionError("Unsupported capability: ... cannot solve parallel_machine_scheduling")` fırlatır (HTTP katmanında `422 UNSUPPORTED_CAPABILITY` olarak karşılanır).

### 1.4 HTTP API ve Alt-Süreç İzolasyonu
- `qit_solver/api.py`:
  - `/v1/solve`, `/v1/decision/solve` ve `/v1/business/allocation/solve` uç noktalarında `solver="adaptive_lns"` desteği eklenmiştir.
  - `_adaptive_lns_config` doğrulayıcısı eklenmiştir (`budget >= 1`, `time_limit > 0`, `mode in ('fixed_k4', 'fixed_k6', 'adaptive_k4_k6')`, `policy in ('high_cost_priority', 'consecutive_sliding_window', 'deterministic_lexicographical', 'pseudo_random_sample', 'cross_resource_diverse')`, `seed >= 0`). Bilinmeyen veya hatalı parametrelerde HTTP `400 INVALID_REQUEST` dönülür.
  - `/v1/capabilities` çıktısında `adaptive_lns` ve `adaptive_lns_matched` yalnızca `constrained_resource_allocation` altında sunulur; `parallel_machine_scheduling` altında sunulmaz.
- `qit_solver/http_execution.py` ve `qit_solver/http_worker.py`:
  - Alt-süreç istek zarfına `adaptive_lns` yapılandırma parametreleri eklenmiştir.
  - İşlem, 512 MiB `RLIMIT_AS` sanal bellek tavanı ve en fazla 2 eşzamanlı alt-süreç denetimi altında izole alt-süreçte çalıştırılır. Bağımsız `validate_candidate_solution` kontrolünden geçirilerek geçerlilik ve fizibilite onaylanır.

### 1.5 Web Kullanıcı Arayüzü (Web UI) Entegrasyonu
- `qit_solver/web/index.html`:
  - `#p2a-solver-select` (P2-A İş Modülü Kaynak Tahsisi) menüsüne `<option value="adaptive_lns">` eklenmiştir.
  - `#solver` (Teknik Çözücü Seçimi) menüsüne `<option value="adaptive_lns">` eklenmiştir.
  - `#json-solver` (JSON Problem Çözücü) menüsüne `<option value="adaptive_lns">` eklenmiştir.
- `qit_solver/web/app.js` (Teknik Arayüz Akışı):
  - `solvers` haritasına `adaptive_lns: 'Adaptive LNS'` ve `adaptive_lns_matched: 'Adaptive LNS (Matched)'` eklenmiştir.
  - `updateLnsOption()` fonksiyonu ile problem tipi Çizelgeleme (`parallel_machine_scheduling`) olduğunda `#solver` menüsündeki `adaptive_lns` seçeneği `disabled=true` yapılır ve metni `'Adaptive LNS (Çizelgelemede Desteklenmez)'` olarak güncellenir; $n \le 4$ görevli kaynak atama problemlerinde de `disabled=true` yapılır ve metni `'Adaptive LNS (Desteklenmez: n ≤ 4 görev)'` olarak güncellenir. Kullanıcı bunu seçmişse otomatik olarak `auto` seçeneğine geri alınır. `solve()` fonksiyonunda da fail-closed kontrol yer alır.
  - `solverExplanation()` fonksiyonuna Adaptive LNS için açıklayıcı metin eklenmiştir: *"Adaptive LNS: QIT büyük komşuluk arama sezgiseli kullandı. Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır."*
- `qit_solver/web/business_allocation.js` (P2-A İş Akışı):
  - `updateP2ALnsOption()` fonksiyonu ile içe aktarılan veya düzenlenen tabloda görev sayısı $n \le 4$ olduğunda `#p2a-solver-select` menüsündeki `adaptive_lns` seçeneği `disabled=true` yapılır ve metni `'Adaptive LNS (Desteklenmez: n ≤ 4 görev)'` olarak gösterilir.
  - `handleSolve()` ve `handleWhatIfSolve()` işleyicilerinde $n \le 4$ durumunda çözüm engellenir ve kullanıcıya açık hata mesajı sunulur.
- `qit_solver/web/json_solve.js` (JSON Akışı):
  - `updateJsonLnsOption()` fonksiyonu ile JSON metninde çizelgeleme veya $n \le 4$ görev tespit edildiğinde `#json-solver` menüsündeki `adaptive_lns` seçeneği `disabled=true` yapılır ve uygun uyarı metni gösterilir.
  - `solveJson()` fonksiyonunda $n \le 4$ görevli problemlerde doğrudan fail-closed engelleme sağlanır.

---

## 2. Doğrulama ve Test Kanıtları

Entegrasyon, hem yeni yazılan amaca özel deterministik testlerle hem de mevcut tüm sistem testleriyle katı şekilde doğrulanmıştır.

### 2.1 Yeni Deterministik Test Paketi (`tests/test_p6_s2_adaptive_lns.py`)
15 adet deterministik test senaryosu uygulanmıştır:
1. `test_p6_s2_capabilities`: `/v1/capabilities` çıktısında Adaptive LNS yalnızca CRA altında listelenir, PMS altında listelenmez (**PASSED**).
2. `test_p6_s2_solve_valid_cra`: $n=6$ görevli CRA probleminde HTTP 200, `validation_status="VALID"`, `solver_status="FEASIBLE"`, `evidence_class="VALIDATED_FEASIBLE_HEURISTIC"`, `proof_status="NONE"` (**PASSED**).
3. `test_p6_s2_solve_matched_alias`: `adaptive_lns_matched` alias'ı ile çözümün sorunsuz çalıştığı (**PASSED**).
4. `test_p6_s2_negative_parallel_machine_scheduling`: PMS probleminde HTTP 422 `UNSUPPORTED_CAPABILITY` dönüldüğü (**PASSED**).
5. `test_p6_s2_negative_small_cra_problem`: $n \le 4$ görevli küçük problemlerde $k=4$ gereği HTTP 422 `UNSUPPORTED_CAPABILITY` dönüldüğü (**PASSED**).
6-11. `test_p6_s2_negative_config_validation`: Geçersiz `time_limit`, `budget`, `mode` ve `policy` değerlerinde HTTP 400 `INVALID_REQUEST` dönüldüğü (**PASSED**, 6 parametrik test).
12. `test_p6_s2_business_allocation_api`: `/v1/business/allocation/solve` uç noktasında P2-A kaynak atama veri setiyle HTTP 200, `is_feasible=True`, `solver_status="FEASIBLE"` (**PASSED**).
13. `test_p6_s2_business_allocation_small_n_rejected`: `/v1/business/allocation/solve` uç noktasında $n \le 4$ probleminde HTTP 422 `UNSUPPORTED_CAPABILITY` dönüldüğü (**PASSED**).
14. `test_p6_s2_anti_elevation_and_proof_tamper`: Çözücü çıktısının ve minting fonksiyonunun `AdaptiveLNSAdapter` için asla `PROVEN_OPTIMAL` üretmediği, sahte `OPTIMAL` durumu iddia edilse dahi proof üretilmediği (**PASSED**).
15. `test_p6_s2_web_ui_options`: Web UI HTML ve JS (`app.js`, `business_allocation.js`, `json_solve.js`) dosyalarında çözücü tanımlarının ve $n \le 4$ / çizelgeleme devre dışı bırakma kurallarının eksiksiz yer aldığı (**PASSED**).

### 2.2 Sistem Regresyon Testleri
Yeni test paketi ve etkilenen tüm temel modüller birlikte çalıştırılmıştır:
```
python3 -m pytest -q tests/test_p6_s2_adaptive_lns.py tests/test_api.py tests/test_p6_s1_pilot_readiness_audit.py tests/test_business_api.py tests/test_p2a_s3_web_unit.py tests/test_scheduling.py tests/test_http_worker_reliability.py
```
**Sonuç:** **124 testin tamamı BAŞARILI (124 passed, 1 warning)**.

---

## 3. Değişen Dosyalar Özeti

| Dosya | Değişiklik Türü | Açıklama |
|---|---|---|
| `qit_solver/constants.py` | Değiştirildi | `ADAPTIVE_LNS_SOLVER_ID`, `ADAPTIVE_LNS_MATCHED_SOLVER_ID`, varsayılan LNS sabitleri ve `SUPPORTED_SOLVER_IDS` güncellemesi |
| `qit_solver/adapter.py` | Değiştirildi | `AdaptiveLNSAdapter` sınıfı, $n > 4$ CRA desteği, fail-closed `can_solve` ve `FEASIBLE` durumlu `solve` |
| `qit_solver/registry.py` | Değiştirildi | `register_adaptive_lns_solver` ve `create_default_registry` içinde adaptör kaydı |
| `qit_solver/scheduling_service.py` | Değiştirildi | `scheduling_competition` içinde PMS için `adaptive_lns` fail-closed reddi |
| `qit_solver/service.py` | Değiştirildi | `solve()` ve `solve_competition()` içinde `adaptive_lns_config` parametre yönlendirmesi |
| `qit_solver/http_worker.py` | Değiştirildi | Alt-süreç işçisine `adaptive_lns` yapılandırma aktarımı |
| `qit_solver/http_execution.py` | Değiştirildi | İşçi yürütme zarfında `adaptive_lns` alanının taşınması |
| `qit_solver/api.py` | Değiştirildi | Uç noktalara `adaptive_lns` parametresi, `_adaptive_lns_config` doğrulayıcısı, `_solve_options` ile P2-A ve doğrudan API'lerde 422 `UNSUPPORTED_CAPABILITY` kontrolü |
| `qit_solver/web/index.html` | Değiştirildi | `#p2a-solver-select`, `#solver` ve `#json-solver` menülerine `adaptive_lns` seçeneği |
| `qit_solver/web/app.js` | Değiştirildi | Teknik arayüz akışında $n \le 4$ ve çizelgeleme kısıtları, `updateLnsOption()` ve açıklama metni |
| `qit_solver/web/business_allocation.js` | Değiştirildi | P2-A iş akışında $n \le 4$ kısıtı ve `updateP2ALnsOption()` ile devre dışı bırakma |
| `qit_solver/web/json_solve.js` | Değiştirildi | JSON akışında $n \le 4$ kısıtı ve `updateJsonLnsOption()` ile devre dışı bırakma |
| `tests/test_api.py` | Değiştirildi | Yetenekler testinde CRA listesine `adaptive_lns` ve `adaptive_lns_matched` eklenmesi |
| `tests/test_p6_s1_pilot_readiness_audit.py` | Değiştirildi | Desteklenmeyen çözücü testinde `lns_qaoa` kullanılarak pilot dışlama kontrolü yapılması |
| `tests/test_p6_s2_adaptive_lns.py` | Eklendi | 15 senaryolu yeni P6/S2 entegrasyon ve anti-elevation test paketi |
| `docs/reports/P6_S2_ADAPTIVE_LNS_INTEGRATION_REPORT.md` | Eklendi | P6/S2 teknik ve mimari entegrasyon raporu |
| `reports/p6_s2_adaptive_lns_integration.md` | Eklendi | P6/S2 test ve doğrulama özeti |
| `reports/p6_s2_adaptive_lns_integration.json` | Eklendi | Makine tarafından okunabilir test kanıt verisi |

---

## 4. Kalan Riskler ve Kısıtlar

1. **Küçük Problem Kısıtı ($n \le 4$):** Adaptive LNS motoru, $k=4$ alt-problem ayrıştırmasına dayandığından 4 veya daha az görev içeren problemlerde komşuluk üretemez. Bu tür problemlerde API `422 UNSUPPORTED_CAPABILITY` döner. Kullanıcı bu tür küçük problemlerde CP-SAT veya Kesin Çözücü (`exact_reference`) kullanmalıdır.
2. **Çizelgeleme Desteği Yokluğu:** Adaptive LNS motoru bir iş sıralama ve çizelgeleme motoru değildir. Web UI üzerinde bu durum kullanıcıya açıkça bildirilmekte ve çizelgeleme modunda menüden devre dışı bırakılmaktadır.
3. **Tek Operatör Yerel Pilot Sınırı:** QIT Solver MVP v0.1.0 yalnızca tek operatörlü yerel ortamda (`127.0.0.1`), 512 MiB sanal bellek tavanında kullanılmalıdır. Çok kullanıcılı ağ dağıtımı yapılmamalıdır.
4. **İzlenen Açık Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) ve [Issue #166](https://github.com/itopall/QIT/issues/166) bilinçli olarak açık (**OPEN**) bırakılmıştır; insan operatör nihai kararı verene kadar kapatılmayacaktır.
