# QIT Architecture — M1 platform sözleşmesi

**Durum:** Architecture tasarımı devre hazır; canonical projeye kaydedilmesi ve sorumlu workstream'lerce kabulü bekleniyor. Bu belge mevcut kaynakların yerine geçmez.

**Canonical doğrulama (2026-10-04):** `/home/vest/QIT/sources/AGENTS.md`, `PROJECT_STATE.md`, `README.md`, `QIT_ARCHITECTURE_START.md` okundu. Kaynaklarda `workstreams/architecture/STATE.md`, `decisions/` veya `experiments/` dosyası bulunmuyor. `QIT_ARCHITECTURE_START.md` çıkış ölçütü: Quantum Core ve Benchmark, modüller arası eksik semantik icat etmeden sözleşmelere göre uygulama yapabilmeli. `PROJECT_STATE.md` Architecture'ı ACTIVE, Quantum Core ve Benchmark'ı NEXT, IBM QPU'yu BLOCKED olarak gösteriyor. Devralınan 7 görevli/14 mantıksal qubit BNAO bulguları yalnız IDEAL_STATEVECTOR sınıfındadır; platform genellemesi veya QPU avantajı kanıtı değildir.

Kaynak SHA-256 özetleri: `AGENTS.md` `2753f022aab1`, `PROJECT_STATE.md` `6dadd861045c`, `README.md` `ba7d8498db42`, `QIT_ARCHITECTURE_START.md` `f69e640b41a9` (burada kısa gösterim; tam özetler canonical kayda alınmalıdır).

**Kapsam:** Problem/instance, aday/çözüm, kodlama, mixer, algoritma, backend/kanıt, doğrulayıcı, deney kaydı, metrikler, provenance ve depo sınırları. Gate-level mixer ve IBM Runtime uygulaması bu işin dışında. M1 tek küçük sonlu kombinatoryal instance ile başlar; otomatik decomposition ve genel problem kütüphanesi park edilmiş iş olarak kalır.

## 1. Mimari karar ilkeleri

1. **Tek doğruluk kaynağı:** Optimizasyon amacını, kısıtları ve uygulanabilirlik tanımını `Problem` belirler. Kuantum ve klasik yollar aynı problem sürümünü ve aynı `Validator`ı kullanır.
2. **Fiziksel aday ile iş adayı ayrımı:** Ölçüm bit dizisi yalnızca `Encoding.decode` ile alan adayına dönüşür. Decode başarısızlığı veya kısıt ihlali ayrı durumlar olarak kaydedilir; sessiz onarım yapılmaz.
3. **Backend bağımsız çekirdek:** Algoritma backend kabiliyetlerini önceden sorgular; backend belirli bir problem, kodlama veya skor semantiği bilmez.
4. **Tekrarlanabilir deney:** Çalıştırma girdileri, kod/sürüm kimlikleri, seed, shot sayısı, backend kimliği ve ham sonuç referansları birlikte saklanır. Aynı kimlikli immutable kayıt sonradan değiştirilmez.
5. **Karşılaştırılabilir metrik:** Amaç yönü, uygulanabilirlik paydası, shot sayısı, toplam maliyet ve belirsizlik tanımı kayıtla birlikte taşınır.

## 2. Modül sınırları ve akış

```mermaid
flowchart LR
  P[Problem] --> E[Encoding]
  P --> V[Validator]
  E --> M[Mixer specification]
  E --> A[Algorithm]
  M --> A
  A --> B[Backend]
  B --> A
  A --> D[Decode + candidates]
  E --> D
  D --> V
  V --> R[ExperimentRecord]
  A --> R
  R --> X[Metrics + provenance]
```

| Modül | Sahip olduğu karar | Dışarı verdiği sözleşme | Sahip olmadığı iş |
|---|---|---|---|
| `Problem` | Değişkenler, alanlar, amaç yönü, sert/yumuşak kısıtlar, skor semantiği | Canonical problem kimliği, uygulanabilirlik ve objektif tanımı | Bit dizisi ve devre üretimi |
| `Encoding` | Alan adayı ↔ hesaplama temsili, geçerli durum altuzayı, bit sırası | Kodlama kimliği, boyut, encode/decode, başlangıç durumu şartları | Objektifin iş anlamı |
| `Mixer` | Korunacak invariantlar ve geçiş grafiği sözleşmesi | Mixer ailesi, giriş altuzayı, erişilebilirlik/koruma iddiası | Gate-level devre uygulaması |
| `Algorithm` | Parametreleme, bütçe, optimizasyon döngüsü ve aday seçimi | Çalıştırma isteği/sonuç protokolü | Backend iş ayrıntıları, iş kısıtı tanımı |
| `Backend` | Çalıştırma kabiliyetleri ve yürütme | Kabiliyet manifesti, iş kimliği, örnekleme sonucu | Decode, iş skoru ve geçerlilik kararı |
| `Validator` | Ortak fizibilite ve objektif hesaplama | Yapısal hata, kısıt ihlali, skor ve kanıt | Sonucu gizli onarma |
| `ExperimentSpec/Record` | Planlanan deney ve gerçekleşen immutable sonuç | Şema/sürüm, girdi özeti, sonuçlar, metrik ve provenance | Problem veya algoritma semantiği |

Bağımlılık yönü çekirdeğe doğrudur: adapterlar `Backend` sözleşmesini uygular; problem ve doğrulayıcı bir backend SDK'sına bağımlı olmaz. Bir run, `Problem` + `Encoding` + `Mixer` + `Algorithm` + `Backend` kimliklerini ve sürümlerini sabitler.

## 3. Veri sözleşmeleri

Tüm kayıtlar açık `schema_version` taşır. Kimlikler rastgele dosya adlarına değil, canonical serileştirilmiş içerik özeti + sürüme bağlanır. Sayısal değerler için birim, ölçek ve amaç yönü zorunludur; bilinmeyen değerler `null` ile gösterilir, sıfırla doldurulmaz.

**Ortak semantik:** M1 için tek skaler amaç zorunludur. Çok amaçlı bir problem ancak açık, sürümlü scalarization ile kabul edilir. `Problem`ın ham objective'i iş anlamını taşır; optimizasyon enerjisi ayrı bir dönüşümdür. Sert kısıt ihlali hiçbir pozitif skorla uygulanabilir aday sayılmaz. Sayısal karşılaştırmada eşitlik toleransı `ProblemSpec`te belirlenir; mutlak/farklı birimler karıştırılmaz. Tüm zamanlar UTC, süreler saniye; kimlik özetleri ve kanonik JSON serileştirme algoritması spec sürümünde sabitlenir. Bütün modüller `Result<T, TypedError>` döndürür; `null` başarısızlık göstergesi olarak kullanılmaz.

### `ProblemSpec`

```text
problem_id, schema_version, instance_id, instance_digest
variables: [{id, domain, unit?}]
objective: {sense: minimize|maximize, unit?, exact_evaluator_id}
constraints: [{id, kind: hard|soft, evaluator_id, tolerance?, penalty?}]
reference_data: [{uri_or_artifact_id, digest}]
```

İnvariantlar: değişken ve kısıt kimlikleri benzersizdir; sert kısıtlar penaltı ağırlığına indirgenmez; bir adayın nihai skoru yalnızca belirtilen exact evaluator ile üretilir. Yumuşak kısıt penaltıları raporda ayrı gösterilir. Değişken sırası canonical ve sürümlüdür.

`ProblemDefinition` aile düzeyindeki şema ve evaluator sürümüdür; `ProblemInstance` somut veri ve `instance_digest` taşır. Aynı problem ailesinden iki instance ayrı deneydir. `objective_value` alanın ham objective'idir; seçim karşılaştırması `sense` üzerinden yapılır. Exact referans optimumun kanıtı/solver durumu ayrıca tutulur; `best_known` ile `proven_optimum` karıştırılmaz.

### `Candidate` / `DecodedSolution` / `ValidatedSolution`

```text
RawCandidate: {run_id, source_evidence_class, sample_id, bitstring?,
               bit_order?, count_or_weight?, parameter_point_id?, artifact_ref}
DecodedSolution: {candidate_id, encoding_id, instance_digest,
                  assignments: [{variable_id, domain_value}], decode_status}
ValidatedSolution: {candidate_id, validator_id, hard_feasible,
                    objective_value?, violations[], validation_digest}
```

`RawCandidate` ölçüm veya algoritma çıktısıdır; kendi başına çözüm değildir. `candidate_id`, kaynak run + örnek + encoding sürümüyle tekildir. Tekrarlanan shot'lar aynı alan çözümüne decode olabilir; çokluk (`count`) ve tekil aday kimliği ayrı tutulur. `DecodedSolution.assignments` tam ve canonical değişken sırasındadır; eksik, fazla veya alan dışı değer decode hatasıdır. `ValidatedSolution` yalnız bağımsız `Validator`dan gelir. Kabul kuralı: mevcut incumbent ile aynı instance ve evaluator sürümü, `hard_feasible=true`, exact objective daha iyi (`sense` ve toleransla) ise `ACCEPT_IMPROVEMENT`; eşit/kötü veya geçersiz ise `REJECT` ve nedeni kaydedilir. Bir candidate'ın orijinal değeri saklanır; onarım/heuristic postprocess varsa ayrı aday ve ayrı provenance olarak kaydedilir.

### `EncodingSpec`

```text
encoding_id, version, problem_id, qubit_or_bit_count
bit_order, register_layout, domain_mapping
feasible_subspace_definition, initial_state_requirements
decode_policy: reject_invalid; invalid_reasons[]
```

`encode(candidate)` yalnız yapısal ve uygulanabilir adayları kabul eder. `decode(bitstring)` deterministiktir; tam uzunluk ve bit sırası kontrolünden sonra ya bir aday ya da tipli decode hatası döndürür. Kodlama ile `Problem` sürümü uyuşmazsa run başlamaz. Encoding’in altuzay iddiası Validator’ın iş fizibilitesiyle karıştırılmaz; eşdeğerlik ayrıca kanıtlanır veya test edilir.

M1'de hesaplama bazisi `|b_(n-1)…b_0⟩` açıkça tanımlanır; seri bit dizisi, qubit-index eşlemesi ve ölçüm provider çıktısından canonical diziye dönüşüm `bit_order` içinde sabittir. Bütün katmanlar aynı canonical bit dizisini kullanır. `encode`/`decode` round-trip şartı her desteklenen uygulanabilir alan adayı için `decode(encode(x)) = x`tir. Altuzay üyeliği, iş uygulanabilirliğiyle eşdeğer iddia ediliyorsa hem soundness (`decode(b)` uygulanabilir) hem completeness (her hedef uygulanabilir x için en az bir b) yükümlülüğü kaydedilir. Eşdeğerlik yoksa kapsam ve dışarıda kalan adaylar açıkça yazılır. Bu karar Quantum Core'un mixer için hangi durumları koruması gerektiğini belirler.

### `MixerSpec`

```text
mixer_id, version, encoding_id
invariant_ids[], allowed_transition_relation
initial_state_class, parameter_schema
claims: subspace_preservation, connectivity_scope, ergodicity_scope
evidence_refs[]
```

Bu aşamada yalnız **sözleşme ve kanıt yükümlülüğü** tanımlanır. Uygulama sonraki workstream'e kalır. Koruma iddiası, tüm desteklenen başlangıç durumları ve parametreler için geçerli olmalıdır. Bağlılık/erişilebilirlik iddiası ayrı ele alınır; koruma tek başına arama uzayının erişilebilir olduğunu göstermez.

**Ortak matematik tanımı:** Encoding'in canonical hesaplama bazisinde sonlu bir fizibil durum kümesi `F` olsun. `MixerSpec` ya Hermitian matris `H_M`nin sıfır olmayan elemanlarını/kenar ağırlıklarını ve diagonal terimlerini tam tanımlar ya da bunları üreten sürümlü deterministik kuralı taşır. Soyut hedef `U_M(β)=exp(-iβH_M)`dir; parametre `β` radyandır. `H_M`nin `F` ile `F` dışı arasındaki matris elemanları sıfır olmalıdır. Başlangıç desteği `F` içindedir. Global faz eşdeğer sayılır; altuzay sızıntısı ve dağılım uyuşmazlığı ayrı ölçülür. Kompleks ağırlık, yönlü kenar veya farklı işaret konvansiyonu ancak açık Hermitian kuralıyla kabul edilir. Gate-level devre bu tanıma ve belirlenmiş qubit sırasına karşı karşılaştırılır; kullanılan yaklaşım/Trotter adımları ve hata bütçesi kaydedilir. **Bu belge belirli BNAO graph mixer operatörünü veya gate dizisini icat etmez**; Quantum Core önce somut `MixerSpec`i doldurup kendi specification gate'inden geçirir.

### `AlgorithmSpec`

```text
algorithm_id, version, encoding_id, mixer_id?
ansatz_family, parameter_schema, optimizer_id
initial_parameters_or_seed, termination_rule
evaluation_budget, shot_policy, candidate_selection_rule
```

Algoritma parametre vektörünün boyutunu ve bütçeyi run öncesi doğrular. Son aday seçimi yalnız geçerli adaylar arasından, belirtilen amaç yönüne göre yapılır. Hiç geçerli aday yoksa `no_feasible_candidate` sonucu döner; sahte optimum üretilmez.

M1 QAOA ailesi için faz operatörü sözleşmesi zorunludur: `H_C|b⟩=E(decode(b))|b⟩` (`b∈F`). `E` ham objective'den sürümlü, terslenebilir affine dönüşümle minimizasyon enerjisine çevrilir; ölçek, ofset ve `sense` saklanır. `F` dışındaki durumlara devre uygulanıyorsa enerji uzantısı da açıkça tanımlanır; ceza değeri sessiz varsayılmaz. Katman sırası, `p`, `γ/β` parametre sırası/birimleri, başlangıç durumunun amplitüdleri/fazları, CVaR kullanılıyorsa kuyruk yönü ve `α`, optimizer stop koşulu ve seed sabitlenir. Devralınan `p=2, α=0.25` yalnız önceki statevector benchmark konfigürasyonudur; M1'in platform varsayılanı yapılmaz. `Algorithm` bir değerlendirmeyi kaç devre/shot olarak saydığını ve toplam bütçenin içine state preparation/transpilation/calibration işlemlerinin girip girmediğini raporlar.

### `BackendCapabilities` ve `BackendResult`

```text
capabilities: {backend_id, provider, simulator_or_hardware, basis_or_operations,
               max_qubits?, max_shots?, dynamic_circuits?, parameter_binding?,
               topology?, calibration_timestamp?}
result: {job_id, status, submitted_at, completed_at?, shots_requested,
         shots_completed?, counts_or_samples_ref?, error_code?, raw_artifact_digest?}
```

Backend adapterı istekleri kabiliyet manifestine göre reddeder veya yürütür; sessizce shot/derinlik/işlem dönüşümü yapmaz. Transpilation veya dönüşüm varsa sürümü ve özetini provenance'a ekler. Timeout, iptal, kısmi sonuç ve backend hatası ayrık durumdur. IBM Runtime bu arayüzün ilerideki bir adapterıdır; bu taslakta entegrasyon yoktur.

### Kanıt sınıfları ve M1 aşamaları

Her `EvidenceArtifact` şu alanları taşır: `evidence_class`, `instance_digest`, `algorithm/config_digest`, `validator_version`, `status`, `artifact_digest`, `produced_at`, `method`, `limitations`. Bir run tek ana kanıt sınıfına aittir; örneğin transpile edilmiş QPU run'ında transpilation kaynakları ayrıca bağlı `TRANSPILED_RESOURCE` artifact'ı olarak tutulur. Sınıf yükseltmesi yapılamaz: bir statevector sonucu REAL_QPU olarak etiketlenemez. Boş/başarısız deneme için de status ve neden tutulur.

| Sınıf | Zorunlu ham/denetlenebilir veri | İzin verilen iddia |
|---|---|---|
| `CLASSICAL_EXACT` | Instance, solver/model sürümü, optimum kanıtı veya bound+gap, çalışma bütçesi | Kanıt varsa optimum; yoksa bound/best-known |
| `CLASSICAL_HEURISTIC` | Algoritma/seed/bütçe, ham adaylar ve validator sonucu | Gözlenen çözüm kalitesi; optimum/avantaj değil |
| `IDEAL_STATEVECTOR` | Başlangıç/operatör tanımları, amplitüd veya olasılık artifact'ı, normalizasyon ve konvansiyonlar | İdeal noiseless dağılım |
| `IDEAL_SHOTS` | Devre/config, shot isteği ve gerçekleşeni, ham counts, RNG seed | İdeal örnekleme dağılımının tahmini |
| `NOISE_MODEL` | Gürültü modeli/snapshot ve parametreleri, shot ve counts, kaynak tarihi | Belirtilen model altındaki sonuç |
| `TRANSPILED_RESOURCE` | Hedef backend/topoloji/basis, transpiler ve seed, özgün/dönüşmüş devre özetleri, gate/depth/routing ve preparation maliyeti | Belirtilen hedef için statik kaynak tahmini |
| `REAL_QPU` | Sağlayıcı/backend, job ID, calibration zamanı, gönderilen devre özeti, shots/counts, job durumu | Gerçek cihazda gözlenen sonuç |

M1 aynı `instance_digest` ve aynı exact Validator ile `CLASSICAL_EXACT → IDEAL_STATEVECTOR (soyut ve gate-level ayrı artifact) → IDEAL_SHOTS → NOISE_MODEL → TRANSPILED_RESOURCE → REAL_QPU` izini ister. Tamamlanma için REAL_QPU gereklidir. Denenmiş sınıfların başarısız/kısmi sonuçları da tekrarlanabilir kayıtla raporlanır; başarısız REAL_QPU denemesi başarılı deney olarak sunulmaz. `CLASSICAL_HEURISTIC` güçlü baseline protokolünün parçasıdır ve exact referansı ikame etmez. Sınıflar arası karşılaştırma yalnız aynı instance, validator, amaç, bütçe ve raporlanmış kaynak koşullarıyla yapılır; pratik kuantum avantajı iddiası için ayrıca uçtan uca maliyet ve güçlü klasik baseline gerekir.

### `ValidationResult`

```text
candidate_id, decode_status
structural_validity, hard_feasible, violations: [{constraint_id, magnitude, unit?}]
objective_value?, soft_penalty_components?, total_score?
evaluator_id, evaluator_version, input_digest
```

`objective_value` yalnız başarılı decode ve değerlendirilebilir aday için üretilir. `hard_feasible=false` adayların skorları tanısal amaçla saklanabilir, fakat en iyi uygulanabilir aday sıralamasına alınmaz. Toleranslar problem sözleşmesinden gelir ve sonuçta izlenebilir.

### `ExperimentSpec` ve `ExperimentRecord`

```text
spec: {experiment_id, schema_version, hypothesis_or_purpose, problem_ref,
       encoding_ref, mixer_ref?, algorithm_ref, backend_ref, seeds[], budget,
       baseline_refs[], acceptance_metric_defs[]}
record: {run_id, spec_digest, status, start/end_time, resolved_config_digest,
         environment, backend_job_refs[], artifacts[], sample_summary,
         validation_summary, metrics, provenance, failures[]}
```

`ExperimentSpec` planlanan girdidir; `ExperimentRecord` gözlenen sonuçtur. Record append-only / immutable yayımlanır. Tekrar deneme yeni `run_id` alır ve önceki run'a `retry_of` ile bağlanır. Kısmi ve başarısız run'lar da kayıt olur. Ham örnekler/ölçümler büyükse içerik özetiyle adreslenen artifact olarak tutulur; yalnız özet saklamak yeniden doğrulamayı engellememelidir.

### Modüller arası çağrı ve hata protokolü

```text
Problem.load(instance_ref) -> ProblemInstance | ContractError
Encoding.encode(instance, validated_domain_candidate) -> CanonicalBitstring | ContractError
Encoding.decode(instance, canonical_bitstring) -> DecodedSolution | DecodeError
Mixer.describe(instance, encoding) -> MixerSpec | ContractError
Algorithm.prepare(spec, backend_capabilities) -> ExecutableRequest | CapabilityError
Backend.run(request) -> BackendResult | BackendError
Validator.validate(instance, decoded_solution) -> ValidationResult | ContractError
Metrics.compute(record, validation_results) -> SolutionMetrics + ResourceMetrics | ContractError
```

Ortak hata kodları: `SCHEMA_VERSION_UNSUPPORTED`, `INSTANCE_MISMATCH`, `ENCODING_MISMATCH`, `INVALID_BIT_LENGTH`, `INVALID_BIT_ORDER`, `INVALID_CODEWORD`, `INCOMPLETE_ASSIGNMENT`, `DOMAIN_VALUE_INVALID`, `CAPABILITY_UNSUPPORTED`, `BUDGET_EXCEEDED`, `BACKEND_TIMEOUT`, `BACKEND_PARTIAL`, `BACKEND_FAILED`, `ARTIFACT_MISSING`, `DIGEST_MISMATCH`, `VALIDATOR_MISMATCH`, `METRIC_UNDEFINED`. Her hata `code`, `message`, `module`, `run_id?`, `details?` taşır. Beklenen decode/kabiliyet hataları deney kayıtlarında veri olarak korunur; exception metni tek sözleşme değildir. İş uygulanabilirliği ihlali hata kodu değil, `ValidationResult.hard_feasible=false` sonucudur.

Şema uyumluluğu: aynı major sürüm içinde yeni opsiyonel alan okunabilir; bilinmeyen zorunlu alan veya major sürüm ret alır. Digest için `sha256` ve sürümlü `canonicalization_id` kullanılır; anahtar sırası/Unicode/sayı gösterimi farkından doğan sahte kimlikler için canonicalization test vektörü depoda tutulur. Özellikle float `NaN`/`Infinity` serileştirilmez. Ham artifact ile özet kayıt birbirine digest üzerinden bağlanır.

## 4. `SolutionMetrics` ve `ResourceMetrics`

Her metrik `name`, `definition_version`, `value`, `unit`, `numerator?`, `denominator?`, `aggregation`, `confidence_interval?`, `missing_reason?` taşır. Denominator sıfırsa oran `null` ve `missing_reason=zero_denominator` olur. Statevector olasılık kütlesi ile shot frekansı farklı ölçümlerdir; farklı adlar ve hata çubukları kullanılır.

| `SolutionMetrics` | Tanım |
|---|---|
| `decode_success_rate` | Başarılı decode sayısı / tamamlanan shot sayısı; statevector için karşılığı `decode_success_probability_mass` |
| `feasible_sample_rate` | Validator'a göre uygulanabilir örnek sayısı / tamamlanan shot sayısı; statevector karşılığı `feasible_probability_mass` |
| `feasible_unique_count` | Tekil uygulanabilir alan aday sayısı; shot oranı değildir |
| `best_feasible_objective` | Uygulanabilir tekil adaylar arasında, amaç yönüne göre en iyi ham exact objective; yoksa `null` |
| `probability_of_improvement` | Doğrulanmış incumbent'tan sıkı daha iyi uygulanabilir durumların olasılık kütlesi; shot için ayrı `improvement_sample_rate` |
| `probability_of_optimum` | Ancak kanıtlanmış optimum ve aynı instance varsa optimum durumların olasılık kütlesi |
| `optimality_gap` | Yalnız kanıtlanmış optimum ve açık normalizasyon varsa; `best_known` ile hesaplanmaz |
| `time_to_first_feasible` | Run başlangıcından ilk doğrulanmış uygulanabilir adaya geçen saniye; yoksa `null` |

| `ResourceMetrics` | Tanım |
|---|---|
| `logical_qubits`, `physical_qubits` | İkisi ayrı; fiziksel sayı yalnız eşleme yapılmışsa |
| `state_preparation_depth`, `mixer_depth`, `full_circuit_depth` | Özgün ve transpile edilmiş varyantlar ayrı; depth tanımı/dependency yöntemi belirtilir |
| `gate_counts`, `two_qubit_gate_count` | Gate ailesi ve transpilation hedefiyle birlikte |
| `shots_requested`, `shots_completed`, `circuit_evaluations` | Kısmi job ve optimizer maliyeti görünür |
| `classical_wall_time_s`, `queue_time_s`, `qpu_execution_time_s`, `total_wall_time_s` | Ölçülebilen bileşenler ayrı; bilinmeyen `null` |
| `monetary_cost` | Para birimi ve fiyat varsayımıyla; tahmin/gerçekleşen ayrı |
| `failure_rate` | Başarısız run / başlatılmış run; shot başarısızlığı ile birleştirilmez |

Kıyaslamada aynı instance digest, validator sürümü, amaç yönü, hesap bütçesi, aday seçimi ve dahil edilen maliyet sınırları kullanılır. Farklı koşullar yan yana verilebilir ama eşit koşullu üstünlük iddiası kurulmaz. Stokastik sonuçlarda seed, bağımsız tekrar sayısı, merkezi eğilim ve yayılım raporlanır. Güçlü klasik referansın bütçesi ve tuning maliyeti de görünür olmalıdır. `p=2`/CVaR gibi parametre araması değerlendirme bütçesine dahil edilir.

## 5. Provenance, durum ve depo sınırları

Zorunlu provenance: canonical kaynak belge sürümleri/özetleri; kod commit'i veya paket sürümü; Problem/Encoding/Mixer/Algorithm/Validator sürümleri; veri özeti; seed'ler; backend sağlayıcı/cihaz/simülatör ve kabiliyet anlık görüntüsü; transpiler sürümü ve dönüştürülmüş devre özeti (varsa); UTC zaman damgaları; shot isteği/gerçekleşeni; ham artifact özetleri; environment bağımlılık kilidi.

Run durum makinesi: `planned → validated → submitted → running → completed|partial|failed|cancelled`. Terminal durum geriye alınmaz. Yeniden çalıştırma yeni run'dır. Kimlik/sürüm eşleşmeyen veya eksik artifact özetli kayıt yayımlanamaz.

`validated` burada yalnız **run isteğinin şema/kabiliyet doğrulaması** anlamındadır; bilimsel sonuç `VALIDATED` anlamına gelmez. `ExperimentRecord` gerçekleşen konfigürasyonu, planlanandan tüm sapmaları ve `status` nedenini taşır. Eksik REAL_QPU denemesi M1 tamamlandı olarak işaretlenemez. Artifact içerikleri immutable olmalı ve digest tekrar hesaplanabilmelidir. Hassas sağlayıcı kimlik bilgileri/proxy token'ları provenance'a yazılmaz; kimliksiz provider/job referansları yeterlidir.

Önerilen minimal repo sınırı (klasör isimleri değişebilir; bağımlılık yönü değişmez):

```text
qit/
  contracts/          # versioned shared schemas, typed errors, evidence enum
  problem/            # problem + instance + exact evaluator API
  encoding/           # encode/decode and basis convention
  quantum_core/       # mixer/phase/algorithm abstract and gate implementations
  backends/           # statevector, shots, noise, transpile, QPU adapters
  validation/         # independent exact candidate validator
  benchmark/          # baselines, metrics, matched-budget comparison
  experiments/        # spec, immutable record and artifact store
docs/
  workstreams/architecture/STATE.md
  decisions/
  experiments/
  handoffs/
```

`contracts` hiçbir SDK'ya bağımlı değildir. `validation` kuantum çekirdeğine veya backend'e bağımlı değildir. `benchmark` yalnız public contracts üzerinden core/backends/validation sonuçlarını toplar. `quantum_core` somut IBM Runtime istemcisini import etmez. Backend adapterı provider'a özgü bit sırasını canonical `EncodingSpec`e çevirir ve dönüşüm manifestini kaydeder. Bu sınırlar Quantum Core ve Benchmark'ın birbirinin iç veri yapısını bilmesini gerektirmez.

## 6. Architecture acceptance ve devretme testi

| ID | Kriter | Kabul kanıtı |
|---|---|---|
| A1 | Tüm gerekli contracts ve sahiplikleri mevcut | Bölüm 2–5; `Problem`, `Candidate`, `Encoding`, `Mixer`, `Algorithm`, `Backend`, `Validator`, `Experiment`, metrik/provenance şeması |
| A2 | Ham adayın çözüme dönüşümünde gizli kabul yok | `RawCandidate → DecodedSolution → ValidatedSolution → ACCEPT/REJECT`; hatalar tipli |
| A3 | Quantum Core operatörü iş semantiği icat etmeden tanımlayabilir | Basis/bit sırası, `F`, `H_M`, `U_M`, `H_C`, başlangıç durumu, global faz ve karşılaştırma yükümlülüğü açık |
| A4 | Benchmark aynı veriyi adil ve yeniden üretilebilir kıyaslayabilir | Evidence sınıfları, ortak Validator, exact/heuristic referans, bütçe/metrik/payda kuralları açık |
| A5 | Backend hata ve kısmi iş durumu kaybolmaz | Kabiliyet ret, timeout, partial, failed, cancelled için tipli sonuç ve immutable kayıt |
| A6 | Kanıt sınıfları birbirine yükseltilmez | Statevector, ideal shots, noise, transpilation ve QPU için ayrı artifact ve sınıf |
| A7 | Tek bir run baştan sona tekrar doğrulanabilir | `spec_digest → config+source digest → raw artifact → decode → Validator → metrics` zinciri |
| A8 | Null/boş uç durumlar belirli | Sıfır shot, sıfır uygulanabilir, decode hatası, kısmi shot, optimum yok, farklı bütçe için tanımlı rapor |
| A9 | Kapsam ve gate ayrımı korunur | Bu belgede uygulama yok; somut mixer operatörü Quantum Core specification gate'inde doldurulacak |

**Uçtan uca sözleşme yürüyüşü (şema örneği; bilimsel veri değildir):** İki bitlik one-hot örnekte `F={01,10}`, canonical bit sırası `b1b0`, `decode(01)=A`, `decode(10)=B`, `00/11=invalid_encoding` olsun. Exact `Problem` minimizasyon objective'i A için 1, B için 0 dönsün. `RawCandidate(10)` → `DecodedSolution(B)` → `Validator(hard_feasible=true, objective=0)` olur. A incumbent'ı 1 ise B `ACCEPT_IMPROVEMENT` alır. `RawCandidate(11)` decode hatasıyla reddedilir; objective/iyileşme hesaplanmaz. 100 shot'ta 40 kez `10`, 30 kez `01`, 30 kez `11` ölçülürse `decode_success_rate=0.70`, `feasible_sample_rate=0.70`, `best_feasible_objective=0`, `improvement_sample_rate=0.40` olur. Bir statevector artifact'ında aynı sayılar yalnız olasılık kütlesi adlarıyla raporlanır, shot başarısı olarak yazılmaz.

**Devretme testi:** Quantum Core, aynı şemalarla (i) somut `MixerSpec`te `F` ve `H_M`yi doldurabilir, (ii) soyut/gate-level devre kıyasını global faz, sızıntı ve dağılım hatasıyla tanımlayabilir, (iii) state-preparation/mixer kaynaklarını ayrı ölçebilir. Benchmark, (i) exact referansı ve güçlü klasik heuristic'i ayrı kaydedebilir, (ii) tüm kanıt sınıflarına aynı Validator'ı uygulayabilir, (iii) eşlenmiş bütçelerde metrik ve maliyet raporu üretebilir. Bu işlerin kendisi Architecture kapısının içinde uygulanmaz.

**Architecture gate değerlendirmesi:** Canonical `QIT_ARCHITECTURE_START.md`in tek exit gate'i, ortak modül semantiği icat edilmeden Quantum Core ve Benchmark'ın başlayabilmesidir. Bu belge ortak şema, matematik konvansiyonları, geçerlilik, hata, metrik ve kanıt semantiğini tanımlayarak *tasarım düzeyinde* kapıyı karşılar. Proje kaydına alınıp sahiplerince kabul edilene kadar canonical durum `architecture — ACTIVE` kalmalıdır; M1 veya Quantum Core gate'i tamamlandı denmez.

## 7. Canonical dosyalara yapılması gereken güncellemeler

Kaynak dizini çalışma alanının dışında olduğu için bu oturumda doğrudan değiştirilmedi. Onaylanan sürüm canonical depoya alındığında:

1. `workstreams/architecture/STATE.md` **oluşturulmalı**: Bu spec'in sürümü/digest'i, Architecture exit gate kararı, Quantum Core ve Benchmark'a devredilen işler, açık riskler.
2. `decisions/` içinde mimari karar kaydı **oluşturulmalı**: Ortak sözleşmelerin ve evidence modelinin gerekçesi ile sürümleme/değişiklik kuralları. Tam spec canonical depoda referanslanmalı veya taşınmalı.
3. `PROJECT_STATE.md` **güncellenmeli**: Yalnız kabulden sonra Architecture `DONE/ACCEPTED`, Quantum Core ve Benchmark `ACTIVE/NEXT` olarak gerçek çalışma planına göre işaretlenmeli; IBM QPU blokajı aynı kalmalı.
4. `README.md` **güncellenmeli**: Architecture spec, workstream state ve karar kaydı için keşif yolu eklenmeli.
5. `QIT_ARCHITECTURE_START.md` **güncellenmeli veya bir kapanış handoff'u eklenmeli**: Exit gate değerlendirmesi ve belge bağlantıları; handoff dosyasının özgün başlangıç metni korunabilir.
6. `AGENTS.md` **değiştirilmesine gerek yok**: Mevcut router, bilimsel kurallar ve kayıt sorumluluğu bu iş için yeterli.

## 8. Sonraki workstream'lerin kendi specification gate'lerinde dolduracağı alanlar

- İlk M1 instance ve aile seçimi ile exact/heuristic referansları; seçim Benchmark'ın donmuş protokolünde kaydedilir.
- Somut constraint-preserving `F`, başlangıç durumu, `H_M`, gate sentezi, tolerans ve maliyet bütçesi; Quantum Core'un specification gate'inde sabitlenir.
- Hedef cihaz, topoloji, provider kabiliyetleri, noise snapshot ve gerçek job kimlikleri; ilgili evidence run'ında kaydedilir.
- Benchmark'ın istatistiksel örneklem/replikasyon planı ve güçlü klasik karşılaştırıcıların spesifik sürümleri; kıyas protokolünde sabitlenir.

Bu alanlar Architecture katmanının çapraz modül semantiği değildir; ilgili workstream'lerin deney konfigürasyonudur. Bunlar olmadan M1 tamamlanamaz, ancak ortak arayüzleri tasarlamak için somut değerlerini burada uydurmak gerekmez.
