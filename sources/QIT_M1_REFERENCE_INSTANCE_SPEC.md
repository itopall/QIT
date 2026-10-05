# QIT M1 — Reference Instance Package Specification

**Durum:** Benchmark Reference Instance Gate için önerilen, tam sayımla doğrulanmış paket.  
**Gate önerisi:** **ACCEPT** (yalnız bu reference instance paketi; canonical kabul ve Quantum Core gate'i ayrıca değerlendirilir).  
**Tarih:** 2026-10-05.  
**Kanıt sınıfı:** `CLASSICAL_EXACT`; kuantum deney sonucu değildir.

## 1. Otorite, amaç ve seçim gerekçesi

Sırayla okunan canonical kaynaklar: `/home/vest/QIT/sources/AGENTS.md`, `PROJECT_STATE.md`, `QIT_ARCHITECTURE_M1_SPEC.md`, `workstreams/benchmark/STATE.md`, `handoffs/2026-10-05-benchmark-start.md`. Architecture spec SHA-256: `9d1e58f4a41ac1d54739ddd000ac523d4bdf08f973f0ed7796937cb947b56b1e`. Güncel canonical state: Architecture `ACCEPTED`, Quantum Core `ACTIVE`, Benchmark `READY_PARALLEL`, M1 `IN_PROGRESS`, IBM QPU `BLOCKED_BY` gate-level circuit ve benchmark protokolü.

Architecture, küçük tek bir M1 instance'ı Benchmark'a seçtirir; inherited BNAO'nun tam problem semantiğini vermez. Bu paket BNAO sonucundan **türetilmiş olduğu iddiasını taşımaz**. Yeni ve açıkça tanımlı bir sentetik referans instance'dır: bir öğe ya seçenek A'ya, ya B'ye gider, ya da DROP edilir. İki mantıksal qubit ve dört olası bit dizisi exhaustive doğrulamayı ucuz kılar. Üç feasible durum ve bir infeasible durum, hem feasible-subspace mixer için gerçek bir sınır hem de bağımsız Validator'ın önemi için negatif fixture verir. M1 burada büyük problem performansını veya kuantum avantajını sınamaz; aynı küçük problemde kanıt sınıfları ve veri akışının uçtan uca doğrulanmasını hedefler.

## 2. ProblemDefinition ve tek M1 instance'ı

| Alan | Sabit değer |
|---|---|
| `problem_id` | `one-item-two-options-or-drop` |
| `instance_id` | `m1-reference-001` |
| `schema_version` | `1.0.0` |
| `instance_digest` | `sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` |
| Canonical değişken sırası | `x_A`, `x_B` |
| Domainler | Her ikisi de tam sayı `{0,1}`; boole, float veya string kabul edilmez |
| İş anlamı | `10=A`, `01=B`, `00=DROP`; `11` çifte atamadır |
| Objective | `minimize f(x_A,x_B)=4−2x_A−3x_B`, birim `cost_point` |
| Exact evaluator | `linear_int_v1`; yalnız tamsayı aritmetiği, tolerans `0` |
| Hard constraint | `at_most_one`: `x_A+x_B≤1`, tolerans `0` |
| Soft constraint | Yok |
| Reference data | Boş liste; bütün instance verisi aşağıdaki canonical JSON içindedir |

Objective'in hard-feasible seçenekler üzerindeki iş maliyetleri `DROP=4`, `A=2`, `B=1`dir. `11` için formülün verdiği `−1` yalnız tanısal ham değerdir; hard constraint ihlalini telafi etmez ve optimum hesabına giremez. Böylece negatif ham skorun yanlışlıkla çözüm seçilmesi açıkça test edilebilir.

### İçerik kimliği ve canonical serileştirme

`qit-m1-ascii-json-v1`: JSON nesne anahtarları artan ASCII sırasıyla; diziler verilen sırada; boşluk ve satır sonu yok; ayraçlar `,` ve `:`; sayılar yalnız ondalık tamsayı; `NaN`/`Infinity` yasak; ASCII dışı karakterler kaçırılarak UTF-8 byte dizisine çevrilir. Aşağıdaki **tek satır** UTF-8 içeriğe trailing newline eklenmeden SHA-256 uygulanır. Digest alanı kendini hash'lemez. Bu kural Architecture'ın sürümlü `canonicalization_id` şartının bu paket için somut tanımıdır; proje çapı varsayılanı ilan edilmez.

```json
{"canonicalization_id":"qit-m1-ascii-json-v1","constraints":[{"id":"at_most_one","kind":"hard","relation":"le","rhs":1,"terms":[{"coefficient":1,"variable_id":"x_A"},{"coefficient":1,"variable_id":"x_B"}],"tolerance":0}],"instance_id":"m1-reference-001","objective":{"constant":4,"exact_evaluator_id":"linear_int_v1","sense":"minimize","terms":[{"coefficient":-2,"variable_id":"x_A"},{"coefficient":-3,"variable_id":"x_B"}],"unit":"cost_point"},"problem_id":"one-item-two-options-or-drop","reference_data":[],"schema_version":"1.0.0","variables":[{"domain":[0,1],"id":"x_A"},{"domain":[0,1],"id":"x_B"}]}
```

## 3. Exact evaluator ve bağımsız Validator

`linear_int_v1` tam, sıralı `(x_A,x_B)` tamsayı adayında `4−2x_A−3x_B` hesaplar. Objective evaluation ve feasibility ayrı işlemlerdir. `exactly_one` adlı bir koşul **yoktur**; `DROP=00` izinlidir.

`one_item_validator_v1`, kuantum çekirdeği/backend veya Encoding'in `F` listesine güvenmeden aşağıdaki sırayla çalışır:

1. `instance_digest`, evaluator sürümü ve adayın değişken kimlik/sırasını denetler. Uyuşmazlıkta tipli `INSTANCE_MISMATCH`, `VALIDATOR_MISMATCH` veya `INCOMPLETE_ASSIGNMENT` döndürür.
2. Her değerin `type=int` ve `{0,1}` içinde olduğunu doğrular. Eksik/fazla/domain dışı değer yapısal hatadır; objective üretilmez.
3. `s=x_A+x_B` ve `violation=max(0,s−1)` hesaplar. `hard_feasible=(violation=0)`; constraint kimliği `at_most_one`, ihlal birimi `count`.
4. Yapısal olarak doğru adayda exact objective'i hesaplar. Hard-infeasible adayın objective'i yalnız tanısaldır; `ValidatedSolution` en iyi feasible aday listesine sokmaz. Ayrı `hard_feasible=false` ve ihlal nedeni kaydeder.

Mimari kabul akışı `RawCandidate → Encoding.decode → Validator.validate → ACCEPT/REJECT`tir. `Validator` hiçbir adayı onarmaz. `01` gibi bir ölçüm kendi başına optimum iddiası değildir; aynı instance/evaluator sürümüyle bağımsız doğrulama gerekir. Incumbent `10` için doğrulanmış skor `2`dir; `01` skor `1` ile sıkı iyileşmedir, `00` skor `4` ile değildir; `11` skor `−1`e rağmen reddedilir.

## 4. Exhaustive enumeration ve optimum kanıtı

Tüm domain uzayı `D={0,1}×{0,1}`; tam dört aday vardır. Canonical `b_1b_0` sırasıyla lexicographic enumeration sonucu:

| `b_1b_0` | `(x_A,x_B)` | İş karşılığı | `s` | Hard-feasible | İhlal | Ham `f` | Optimum hesabı |
|---|---:|---|---:|---|---:|---:|---|
| `00` | `(0,0)` | DROP | 0 | evet | 0 | 4 | dahil |
| `01` | `(0,1)` | B | 1 | evet | 0 | 1 | dahil |
| `10` | `(1,0)` | A | 1 | evet | 0 | 2 | dahil |
| `11` | `(1,1)` | çifte atama | 2 | hayır | 1 | −1 | dışlandı |

Dolayısıyla feasible domain solution set tam olarak `{(0,0),(0,1),(1,0)}`; `|F|=3`. **Proven optimum `1 cost_point`; tek optimum solution `(0,1)` / `01`.** Gap, bu instance için optimumu bilen exact referansta `0`dır. Kanıt, tüm dört domain adayını tüketir; solver best-known durumuna veya stokastik çalışmaya dayanmaz. Bağımsız ikinci kontrol, üç iş seçeneğini doğrudan `{DROP:4,A:2,B:1}` olarak sayar ve feasible enumeration ile aynı eşlemeyi verir.

### Yeniden üretim

Aşağıdaki standart Python 3 kodu tabloyu, feasible küme/optimumu ve canonical JSON'un digest'ini doğrular. `payload` değeri bölüm 2'deki JSON satırıdır; satır sonu digest'e dahil edilmez. Bu kod bu görevde çalıştırılmıştır; çıktı `F=['00','01','10']`, `optimum=1`, `optima=['01']`, digest `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` olmuştur.

```python
import hashlib, itertools, json
payload = json.loads('''{"canonicalization_id":"qit-m1-ascii-json-v1","constraints":[{"id":"at_most_one","kind":"hard","relation":"le","rhs":1,"terms":[{"coefficient":1,"variable_id":"x_A"},{"coefficient":1,"variable_id":"x_B"}],"tolerance":0}],"instance_id":"m1-reference-001","objective":{"constant":4,"exact_evaluator_id":"linear_int_v1","sense":"minimize","terms":[{"coefficient":-2,"variable_id":"x_A"},{"coefficient":-3,"variable_id":"x_B"}],"unit":"cost_point"},"problem_id":"one-item-two-options-or-drop","reference_data":[],"schema_version":"1.0.0","variables":[{"domain":[0,1],"id":"x_A"},{"domain":[0,1],"id":"x_B"}]}''')
wire = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                  allow_nan=False).encode('utf-8')
assert hashlib.sha256(wire).hexdigest() == '4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed'
rows = []
for a, b in itertools.product((0, 1), repeat=2):
    bitstring, score, feasible = f'{a}{b}', 4-2*a-3*b, a+b <= 1
    rows.append((bitstring, feasible, score, max(0, a+b-1)))
assert rows == [('00', True, 4, 0), ('01', True, 1, 0),
                ('10', True, 2, 0), ('11', False, -1, 1)]
valid = [(bits, score) for bits, feasible, score, _ in rows if feasible]
best = min(score for _, score in valid)
assert best == 1 and [bits for bits, score in valid if score == best] == ['01']
assert dict(valid) == {'00': 4, '01': 1, '10': 2}  # independent choice check
```

## 5. EncodingSpec ve computational-basis set

| Alan | Sabit değer |
|---|---|
| `encoding_id` / `version` | `m1-two-bit-direct` / `1.0.0` |
| `problem_id` / `instance_digest` | Bölüm 2'deki kimliklerle birebir eşleşir |
| `qubit_or_bit_count` | `2` mantıksal qubit |
| Canonical basis | `|b_1b_0⟩=|b_1⟩⊗|b_0⟩`; `q_1↔x_A↔b_1`, `q_0↔x_B↔b_0` |
| Seri bit dizisi | Soldan sağa `b_1b_0`, tamsayı indeks `2b_1+b_0` |
| Register layout | Veri qubitleri `q_0,q_1`; bu encoding'de ancilla yok; provider çıktısı canonical diziye açık dönüşümle çevrilir |
| Domain → bitstring | `(0,0)→00`, `(0,1)→01`, `(1,0)→10`; `(1,1)` için `encode` reddi |
| `F` | `{00,01,10}` ve `span(F)=span{|00⟩,|01⟩,|10⟩}` |
| Altuzay projektörü | `P_F=|00⟩⟨00|+|01⟩⟨01|+|10⟩⟨10|` |

`decode` uzunluğu tam 2 ve karakterleri `0/1` olan her canonical diziyi deterministik olarak `(x_A=b_1,x_B=b_0)` yapısal adayına çevirir. `11` yapısal olarak çözümlenebilir, fakat `Validator` tarafından `hard_feasible=false` ile reddedilir; `decode` bu iş kısıtını gizli biçimde onarmaz veya optimuma sokmaz. Uzunluk hatası `INVALID_BIT_LENGTH`, farklı/eksik sıra manifesti `INVALID_BIT_ORDER`, ikili olmayan karakter `INVALID_CODEWORD` olur. `encode` yalnız bağımsız doğrulanmış feasible alan adayında çalışır; `(1,1)` için typed `ContractError` döner. Desteklenen üç adayda `decode(encode(x))=x`.

Bu encoding için **soundness**: `F`nin üç elemanının her biri `s≤1` sağlar. **Completeness**: bağımsız Validator'ın kabul ettiği tüm domain adayları tam sayım tablosundaki üç elemandır ve üçü de `F`dedir. Böylece bu instance'da `F` ile iş fizibilitesi birebirdir. Gelecekteki provider'ın register endian düzeni bu sözleşmeden çıkarılamaz; adapter, iki qubit için `q_1q_0→b_1b_0` test vektörlerini kaydetmelidir.

## 6. Quantum Core'a minimum devretme sözleşmesi

Quantum Core şu sabit girdileri alır: `instance_digest`, değişken/domain/constraint/objective tanımı, `one_item_validator_v1`, `m1-two-bit-direct/1.0.0`, canonical `q_1q_0` sırası, `F={00,01,10}`, dış durum `11`, exact objective tablosu ve incumbent `|10⟩`e karşılık gelen alan adayı `(1,0)` (skor 2). Bu paket, **hazırlanacak kuantum başlangıç durumunu seçmez**; `|10⟩` doğrulanmış feasible seed olarak kullanılabilir ama uniform süperpozisyon dahil başka destek `F` içi seçenekler Quantum Core gate'inde seçilmeli ve hazırlanma maliyetiyle kaydedilmelidir. Benchmark'ın incumbent adayı ile kuantum initial state'i aynı nesne değildir.

Quantum Core artık somut `H_M` için `F` içi kenar/ağırlık/diagonal ve `11` dış bloğunu, `U_M(β)` korunmasını, connectivity/reachability'yi ve gate-level testlerini bağımsızca belirleyebilir. **Bu dosya mixer Hamiltonian, state-preparation devresi veya gate dizisi tanımlamaz.** Faz Hamiltonian sözleşmesi için exact feasible objective değerleri `E(00)=4`, `E(01)=1`, `E(10)=2` olarak ham minimizasyon maliyetidir; herhangi bir affine ölçek/ofset ve `11` için dış uzantı Quantum Core tarafından açıkça sürümlenmelidir. `11`in tanısal `−1`i otomatik faz enerjisi değildir. Aynı `instance_digest` ve exact Validator bütün sonraki evidence sınıflarında korunmalıdır.

## 7. Reference Instance Gate acceptance matrisi

| ID | Ölçüt | Bu paketteki kanıt | Durum |
|---|---|---|---|
| RI-01 | Tek küçük, sonlu, açık problem | İki binary değişken, dört aday, bir hard constraint | PASS |
| RI-02 | Objective/constraint/evaluator ayrımı | Bölüm 2–3; `linear_int_v1`, `one_item_validator_v1`, tolerans 0 | PASS |
| RI-03 | Exhaustive feasible set ve optimum | Dört satırlı tablo + çalıştırılmış yeniden üretim ve bağımsız üç-seçenek kontrolü | PASS |
| RI-04 | Kimlik ve provenance | Canonical JSON, sürümlü serileştirme, SHA-256, problem/instance/evaluator kimlikleri | PASS |
| RI-05 | Encoding/bit sırası ve `F` | Bölüm 5; tüm encode/decode eşleşmeleri, `F`, soundness/completeness | PASS |
| RI-06 | Negatif/invalid yollar | `11` hard-infeasible, bozuk bit dizileri typed decode hatası, infeasible ham `−1` sıralama dışı | PASS |
| RI-07 | Quantum Core devri ve scope | Bölüm 6; incumbent, phase girdileri, açık initial-state/mixer kararları | PASS |
| RI-08 | Cross-evidence iddia sınırı | Yalnız `CLASSICAL_EXACT`; QPU/advantage iddiası yok | PASS |

Bu matris **reference instance package specification** içindir. Tam Benchmark protokolü henüz exact/strong heuristic karşılaştırıcıların uygulama sürümlerini, tekrarlama ve bütçe planını, shot istatistiğini, hedef backend kaynak sınırlarını dondurmaz. Quantum Core specification ve gate-level doğrulama da ayrı gate'lerdir.

## 8. Karar ve canonical sonraki adımlar

**Öneri: ACCEPT** — yalnız M1 reference instance paketinin Benchmark gate'ine alınması için. Tüm dört domain ataması gerçekten sayıldı; optimum ve `F` veriye dayalıdır. Quantum Core'un önceki **instance/Validator/Encoding/F eksikliği**, bu paket canonical olarak kabul edildiğinde giderilebilir. Bu, Quantum Core gate'inin kabulü veya IBM QPU blokajının kalkması anlamına gelmez.

Bu oturumda `/home/vest/QIT/sources/` altında hiçbir dosya değiştirilmedi. Ana orkestrasyon incelemesinden sonra bu dosya canonical depoya taşınmalı; Benchmark `STATE.md` içine instance kararı, digest ve kalan protokol gate'i; Quantum Core `STATE.md`/handoff'una sabit instance girdileri; `decisions/` altına seçim gerekçesi; `experiments/` altına `CLASSICAL_EXACT` exhaustive kayıt ve script/digest bağları eklenmelidir. `PROJECT_STATE.md` yalnız gerçek proje durumu değiştiğinde güncellenmeli; M1 IN_PROGRESS ve IBM QPU BLOCKED_BY korunmalıdır. `AGENTS.md` değişmemelidir.
