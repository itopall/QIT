# QIT Quantum Core — M1 specification gate retry

**Durum:** Somut Quantum Core specification; gate incelemesine hazır.  
**Öneri:** **ACCEPT** — yalnız specification gate.  
**Tarih:** 2026-10-05.  
**Kapsam:** İki qubitlik kabul edilmiş M1 instance için başlangıç durumu, soyut mixer/phase operatörleri, test ve kaynak sözleşmesi. Gate-level devre, IBM Runtime ve tam Benchmark implementasyonu bu belgede yoktur.

## 1. Otorite ve değişmeyen instance girdileri

Güncel canonical kaynaklar: `/home/vest/QIT/sources/QIT_M1_REFERENCE_INSTANCE_SPEC.md` (SHA-256 `6d90780303532e1255fb9f81060e9e88ff96b4b2e4a004241b561940ed143277`), `PROJECT_STATE.md`, `QIT_ARCHITECTURE_M1_SPEC.md` (SHA-256 `9d1e58f4a41ac1d54739ddd000ac523d4bdf08f973f0ed7796937cb947b56b1e`), `workstreams/quantum-core/STATE.md`, `handoffs/2026-10-05-quantum-core-reference-instance.md`. Önceki `QIT_QUANTUM_CORE_M1_SPEC.md` taslağının `BLOCKED` nedeni, reference instance kabulüyle giderildi. Canonical state hâlâ Quantum Core `ACTIVE`, M1 `IN_PROGRESS`, IBM QPU `BLOCKED_BY` gösterir; bu dosya state'i ilerletmez.

| Canonical öğe | Değer |
|---|---|
| `instance_id` | `m1-reference-001` |
| `instance_digest` | `sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` |
| Encoding | `m1-two-bit-direct/1.0.0` |
| Basis/bit order | `|b_1b_0⟩=|b_1⟩⊗|b_0⟩`, `q_1↔x_A↔b_1`, `q_0↔x_B↔b_0` |
| Feasible set | `F={00,01,10}`; `11` yapısal olarak decode edilir ama `one_item_validator_v1` ile hard-infeasible |
| Exact feasible objective | `f(00)=4`, `f(01)=1`, `f(10)=2` `cost_point`, minimize |
| Proven optimum / incumbent | `01` / `1`; `10` / `2` |
| Validator | `one_item_validator_v1` |

Canonical vektör/matris baz sırası her yerde `(|00⟩,|01⟩,|10⟩,|11⟩)`; bit dizisinin tamsayı indeksi `2b_1+b_0`. Provider register çıktısı bu sıraya açık dönüşüm manifestiyle çevrilir. `P_F=diag(1,1,1,0)`. Aşağıdaki Quantum Core seçimleri reference instance'ın kendisini değiştirmez.

## 2. Primary seçim ve alternatifler

**Primary M1 initial state:** `initial_state_id=m1-uniform-feasible/1.0.0`; `|ψ_0⟩=(|00⟩+|01⟩+|10⟩)/√3`, gerçek ve pozitif amplitüdlerle; global faz konvansiyonu `|00⟩` katsayısı pozitif. Normu `3·(1/3)=1`, `⟨11|ψ_0⟩=0`. Incumbent `|10⟩` ayrı bir iş referansıdır; initial state değildir. Eşit süperpozisyon tüm feasible adaylara sıfır olmayan başlangıç olasılığı verir ve maliyet farklarının phase katmanında göreli faza dönüşmesini sağlar. `|10⟩` tek basis seed'i daha kolay hazırlanırdı, fakat `p=1` için ilk `H_C` onu yalnız global fazla değiştirir; bu fixture phase semantiğini yeterince sınamaz. Eşit süperpozisyonun hazırlanma maliyeti M1'in ölçmesi gereken gerçek bir maliyettir, sıfır varsayılmaz.

**Primary mixer:** `00↔01` ve `00↔10` arasında gerçek, birim ağırlıklı adjacency; diagonal ve `11` dış bloğu sıfır. Bu, feasible üç durumda tek-bit farkı olan iki geçişle bağlı bir graf verir. Tam üçgen mixer ek `01↔10` (iki bit farklı) geçişi ve farklı sentez yükümlülüğü getirirdi; weighted Laplacian diagonal terimleri ise farklı dinamik tanımlardı. Bu alternatifler bu M1 sözleşmesinde **seçilmedi**. Seçilen adjacency'nin düşük gate maliyetli olduğu iddia edilmez; uygulama aşaması maliyeti ölçecektir.

**Primary phase:** feasible durumlarda raw minimizasyon objective'i, affine ölçek `a=1`, ofset `c=0`. `11` için phase enerjisi `0 cost_point` olarak açıkça tanımlanır. Bu bir fizibilite penaltısı veya `11`in diagnostic ham objective değeri `−1` değildir; tam Hilbert uzayında unitary hedefini tekil kılan matematiksel uzantıdır. Sızıntı olursa `11` yine Validator tarafından reddedilir.

## 3. State-preparation sözleşmesi

Soyut hazırlama hedefi iki data qubit'i `|00⟩`den `|ψ_0⟩`ye deterministik unitary ile taşımaktır. Postselection, reset/ölçümle koşullu başarı veya atılabilir başarısız deneme primary M1 hazırlamasında yoktur. Ara ancilla kullanılabilir, fakat her girişte başta `|0…0⟩`, sonda disentangled `|0…0⟩` olmalı; data state'inin global fazı dışında fark kalmamalıdır. Bu şartı sağlayamayan yöntem seçilen preparation sözleşmesine uymaz. Hazırlama devresi burada verilmez.

Gelecekteki implementation, `d_prep=min_φ |||ψ_prep⟩−e^{iφ}|ψ_0⟩||₂≤10⁻⁷` ve `P(11)≤10⁻⁸` koşullarını ideal noiseless statevector'da gösterecektir. Başlangıç `|00⟩`nin kendisi feasible olsa da hazırlama maliyeti `0` değildir: tüm işlemler, hazırlama sırasında kullanılan qubit/ancilla, iki-qubit gate sayısı, depth, süre ve varsa uncomputation kaydedilir. Hedef iki logical data qubit'tir; physical qubit sayısı ancak hedefe transpile edilince belirlenir.

## 4. Somut Hermitian mixer ve korunma kanıtı

`mixer_id=m1-feasible-star-adjacency`, `version=1.0.0`, `encoding_id=m1-two-bit-direct/1.0.0`. Tam dört boyutlu operatör:

`H_M=|00⟩⟨01|+|01⟩⟨00|+|00⟩⟨10|+|10⟩⟨00|`.

Baz sırasıyla:

```text
H_M = [[0,1,1,0],
       [1,0,0,0],
       [1,0,0,0],
       [0,0,0,0]]
```

Tüm nonzero ağırlıklar `+1` ve gerçektir; `H_M=H_M†`. Diagonal `0`; `11` diagonal `0`, `11` ile tüm coupling'ler `0`. Dolayısıyla `P_F H_M(I−P_F)=(I−P_F)H_M P_F=0` ve `[P_F,H_M]=0`. Üstel seri gereği tüm gerçek `β` için `[P_F,U_M(β)]=0`; `(I−P_F)U_M(β)|ψ⟩=0` her `|ψ⟩∈span(F)` için. Bu **soyut operatörün** tam subspace-preservation kanıtıdır; henüz bir devrenin kanıtı değildir.

`U_M(β)=exp(−iβH_M)`, `β` radyan, `β∈[0,2π/√2)` primary aralık. `H_M` özdeğerleri `{-√2,0,0,+√2}`; `H_M³=2H_M`. Bu nedenle bağımsız soyut referans için kapalı biçim:

`U_M(β)=I−i[sin(√2β)/√2]H_M+[(cos(√2β)−1)/2]H_M²`.

Bu ifade tam dört boyutta `U_M(β)|11⟩=|11⟩` verir. β aralığı özdeğerlerin ortak periyodunu bir kez kapsar; aralık dışı gerçek β için aynı üstel tanım geçerlidir. Farklı global faz konvansiyonu, işaret veya ağırlık implementation tarafından sessizce değiştirilemez.

## 5. Transition graph ve reachability

`G_F` düğümleri `{00,01,10}`; yönsüz kenarlar `{00,01}` ve `{00,10}`. Tek bağlı bileşeni tüm `F`dir; `01→00→10` yolu vardır. `11` tam uzayda izole düğümdür ve feasible grafın üyesi değildir. Bu graf bağlılığı subspace preservation'dan ayrı bir özelliktir.

Seçilen eşit initial state için **mixer-only** Krylov uzayı `span{|ψ_0⟩,H_M|ψ_0⟩,H_M²|ψ_0⟩}` boyut `2`dir: `|01⟩−|10⟩` antisymmetric sektörü başlangıçtan yalnız `H_M` ile üretilmez. Grafın bağlı olması tüm durum vektörlerinin mixer-only erişilebilir olduğunu göstermez. Bununla birlikte ilk `H_C` katmanı generic `γ` için leaf göreli fazını değiştirir; antisymmetric katsayı `(e^{−iγ}−e^{−i2γ})/√6`, `γ∉2πℤ` iken sıfır değildir. Böylece seçilen QAOA sırası mixer-only simetri kısıtını kaldırır. Bu gözlem tüm hedef state'lerin p=1 ile hazırlanabildiği, ergodiklik veya yüksek optimum olasılığı iddiası değildir. Başlangıçta her `b∈F` ölçüm olasılığı `1/3` olduğundan optimum bit dizisi sıfır olasılıklı değildir.

## 6. Cost/phase Hamiltonian ve M1 katman semantiği

`phase_id=m1-raw-cost-phase`, `version=1.0.0`. Feasible raw objective değerleri aynen enerji alınır: `E(00)=4`, `E(01)=1`, `E(10)=2` `cost_point`. Dış uzantı `E(11)=0 cost_point`tir. Tam matris:

```text
H_C = diag(4,1,2,0)
U_C(γ) = exp(−iγH_C)
       = diag(e^(−i4γ),e^(−iγ),e^(−i2γ),1)
```

`γ` birimi `radian/cost_point`; sayısal domain `[0,2π)`dir. Objective sense `minimize`, affine dönüşüm `(a,c)=(1,0)`; objective'i geri alma `f=E`dir. `H_C` diagonal olduğundan `[H_C,P_F]=0`. İki operatör ve preparation birlikte idealde `11`e sızmaz. `11` için `0`, hard constraint'i yumuşatmaz ve optimization candidate seçimi için kullanılmaz.

Primary M1 Quantum Core fixture `p=1`, **önce phase sonra mixer**:

`|ψ(γ,β)⟩=U_M(β)U_C(γ)|ψ_0⟩`.

Parametre vektörü sırası `(γ,β)`; `γ∈[0,2π)`, `β∈[0,2π/√2)`. Bu, çekirdek ve gate-level eşdeğerlik için dondurulmuş bir katmandır. Shot sayısı, optimizer, stochastic tekrar ve classical baseline bütçesi tam Benchmark protocol gate'inin konusudur; bunların yokluğu burada operatör semantiğini belirsiz bırakmaz. Inherited `p=2`, CVaR `α=0.25` bu instance'a taşınmaz.

## 7. Abstract ↔ gelecekteki gate-level karşılaştırma

Bağımsız abstract referans bölüm 4'teki dört boyutlu kapalı biçim ve bölüm 6'daki diagonal phase ile hesaplanır; gate-level sentezinin kendi decomposition'ı referans olamaz. Aynı canonical qubit sırası, instance/encoding/operatör sürümü, parameter pair ve başlangıç vektörü kullanılır. Mixer-only için dört baz girdisi ve `(|00⟩+|01⟩)/√2`, `(|01⟩+i|10⟩)/√2` gibi göreli-faz girdileri; preparation için `|00⟩`; full circuit için `|ψ_0⟩` sınanır. `11` girişi, dış blok kimliğinin/phase uzantısının açık testidir.

Sabit β grid'i `{0,π/(4√2),π/(2√2),π/√2,3π/(2√2)}`; γ grid'i `{0,π/4,π/2,π,3π/2}`. Full circuit bu grid'in 25 Cartesian pair'inde ve `k=1,…,20` için şu 20 ek deterministik pair'de sınanır: `γ_k=2π·((7k mod 23)/23)`, `β_k=(2π/√2)·((11k mod 29)/29)`. Pair üretimi tamsayı mod ve belirtilen formülden yapılır; rastgele üreteç yoktur. Sonlu noktalar tüm sürekli domain için ispat sayılmaz; `U_M`nin preservation kanıtı analitiktir. Sınırlar ve periyot eşdeğerliği ayrıca `β=2π/√2`, `γ=2π` noktalarında kontrol edilir.

Normalize ideal statevector için:

- `L(ψ)=||(|11⟩⟨11|)ψ_gate||²` tüm feasible başlangıçlar ve her ara/full blokta leakage olasılığıdır.
- `d_state(ψ_g,ψ_r)=min_φ||ψ_g−e^{iφ}ψ_r||₂=√(2−2|⟨ψ_r|ψ_g⟩|)`; tek global faz kaldırılır.
- `d_op(U_g,U_r)=min_φ||U_g−e^{iφ}U_r||₂` tam dört boyutlu operator spectral normudur; **tüm girişler için aynı** global faz kullanılır. Basis başına ayrı faz kabul edilmez.
- `TV=½Σ_(b∈{00,01,10,11})|P_g(b)−P_r(b)|`; `F`ye koşullu dağılım tam dağılımın yerine geçemez.

**Dondurulmuş noiseless eşikler:** `d_prep≤10⁻⁷`; her `U_M(β)` ve `U_C(γ)` için `d_op≤10⁻⁷`; her ara ve full state için `L≤10⁻⁸`; full state için `d_state≤10⁻⁶`, `TV≤10⁻⁶`. Çift duyarlıklı bağımsız referansın sayısal öz-denetim hatası `≤10⁻¹²` olmalıdır; aksi halde test altyapısı geçersizdir. Bir hazırlama ve iki unitary blokta operator/state hata bütçelerinin üçgen eşitsizliği en fazla yaklaşık `3·10⁻⁷` verir; `10⁻⁶` full eşik sayısal marj bırakır. `TV` ayrıca bit-order veya olasılık çıkarımı hatalarını doğrudan yakalar. Bu eşikler bilimsel avantaj iddiası veya gürültülü donanım doğruluk hedefi değildir. Yaklaşım/Trotter kullanılırsa hata bu bütçeye dahildir; eşik sessiz değiştirilemez.

Her gate-level test sonucu, parametre, sürüm, devre ve abstract artifact digest'i, transpilation aşaması, numeric precision, ölçüler ve PASS/FAIL nedeni ile ayrı `IDEAL_STATEVECTOR` artifact'ına yazılır. Abstract ve gate-level artifact ayrı tutulur. Shot, noise, transpiled resource ve real QPU sonuçları bu noiseless eşiklerle sınıf yükseltemez; kendi kanıt sınıflarında raporlanır. Her ölçülen bit dizisi canonical dönüşümden sonra bağımsız `one_item_validator_v1`e verilir; `11` onarılmaz.

### Reproducible exact fixture

Şu tek satır ASCII JSON, anahtarları sıralı ve boşluksuz UTF-8 olarak SHA-256 ile hash'lendiğinde `977293d93ed5aef7d946b322eab8dc72b5c7d9bf2ac3320789519451beb572d6` verir. Sembolik `1/sqrt(3)` ifadeleri floating JSON sayısı değildir; implementation değerlendirmede en az float64 kullanır.

```json
{"basis":["00","01","10","11"],"encoding":"m1-two-bit-direct/1.0.0","h_c_diagonal":[4,1,2,0],"h_m":[[0,1,1,0],[1,0,0,0],[1,0,0,0],[0,0,0,0]],"initial_amplitudes":["1/sqrt(3)","1/sqrt(3)","1/sqrt(3)","0"],"instance_digest":"4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed","p":1}
```

Negatif fixture'lar: feasible girişten `11`e leakage ve ölçülen `11`in Validator reddi; `q_0q_1` olarak yanlış çevrilmiş `01↔10` swap; basis başına ayrı fazla maskelenen relative-phase hatası; `H_C(11)=−1` yanlış diagnostic uzantısı; yalnız uniform initial ölçülüp phase/mixer uygulanmayan devre. Bu hatalar beklenen FAIL nedenleri olarak testte açık kodlanır.

## 8. Resource metric sınırları

Resource sayıları devre ortaya çıkmadan tahmin olarak sunulmaz. Ölçümün sınırı ve birimi şimdi dondurulur. Native/canonical devre ile hedef-backend transpiled devre ayrı artifact'tır; aynı isim altında gate/depth sayıları birleştirilmez. Depth, qubit bağımlılıklarına göre eşzamanlı uygulanabilir operasyon katmanı sayısıdır; `unitary_depth` ve reset/measurement içeren `total_depth` ayrı verilir. Tek-qubit, two-qubit ve varsa daha yüksek ariteli gate sayıları gate adıyla kaydedilir.

| Segment | Başlangıç/bitiş ve dahil maliyet | Zorunlu ölçüm |
|---|---|---|
| Preparation | `|00⟩|0_anc⟩ → |ψ_0⟩|0_anc⟩`; tüm ara ancilla ve uncomputation | logical data/ancilla sayısı, gate counts, two-qubit gates, unitary/total depth, duration, `d_prep`, leakage; postselection yok |
| Tek phase | `U_C(γ)`nin tam dört-baz uzantısı; phase hesaplama/uncomputation | γ, gate counts/depth, ancilla, `d_op`, duration |
| Tek mixer | `U_M(β)`nin tam dört-baz gerçekleşimi; sentez/Trotter, cleanup | β, synthesis yöntemi/adımı, gate counts/depth, ancilla, `d_op`, leakage, duration |
| Full p=1 circuit | Preparation → phase → mixer → measurement; her değerlendirmede preparation tekrar sayılır | tüm gate/depth, `shots_requested/completed`, circuit evaluations, classical/transpile/queue/QPU/total wall time, failures ve maliyet sınırı |

Kaynak sayıları segment bazında ve full circuit için ayrıca ölçülür; full depth, segment depth toplamı varsayılmaz (scheduling bağımlılığı vardır). Optimizer/tuning ve başarısız koşuların toplamı Benchmark protokolüyle ayrıca bağlanır. Physical qubit, coupling/routing, native basis, transpiled depth/two-qubit count ve parasal maliyet yalnız belirli hedef backend/topoloji/kalibrasyon/derleyici sürümüyle raporlanır; bilinmeyen `null` ve nedeni olur. Bu specification bir gate sayısı veya QPU maliyeti uydurmaz.

## 9. QC specification gate matrisi

Buradaki PASS, **sözleşme ve bağımsız matematiksel fixture'ın belirlenmesi** anlamındadır; gate-level implementation'ın test edildiği anlamına gelmez.

| ID | Kriter | Bu sürümde kanıt | Spec gate |
|---|---|---|---|
| QC-01 | Instance/evaluator/Validator ve tam `F` | Canonical digest, `one_item_validator_v1`, dört adayın exact kaydı, `F={00,01,10}` | **PASS** |
| QC-02 | Encoding, bit-order, round-trip, soundness/completeness | Canonical `m1-two-bit-direct/1.0.0`; accepted reference instance sözleşmesi, bölüm 1 | **PASS** |
| QC-03 | Initial amplitüd/faz/norm/destek ve hazırlama şartı | Eşit feasible süperpozisyon, deterministik cleanup, bölüm 2–3 | **PASS** |
| QC-04 | Somut Hermitian `H_M`, dış blok ve preservation | Tam matris, Hermiticity, `[P_F,H_M]=0`, üstel kanıt, bölüm 4 | **PASS** |
| QC-05 | Graf ve ayrı erişilebilirlik değerlendirmesi | Bağlı star grafı; mixer-only rank 2 ve phase ile simetri kırılması, bölüm 5 | **PASS** |
| QC-06 | `H_C`, dış uzantı, katman/parametre sırası | `diag(4,1,2,0)`, `p=1`, `U_MU_C`, domain/birim, bölüm 6 | **PASS** |
| QC-07 | Abstract/gate-level protokolü ve tolerans | Kapalı biçim referans, tüm-operator global faz, leakage/state/TV eşikleri, bölüm 7 | **PASS** |
| QC-08 | Preparation/mixer/phase/full-circuit resource sınırları | Bölüm 8'de segment, transpilation ve toplam maliyet ayrımı | **PASS** |
| QC-09 | Tekrarlanabilir fixture/provenance ve negatif yollar | Exact JSON/digest, grid, karşılaştırma girdileri ve negatif fixture'lar, bölüm 7 | **PASS** |

**Spec gate sonucu önerisi: ACCEPT; FAIL: yok.** Matrisin her PASS'i tasarım sözleşmesine ilişkindir. Gate-level circuit, onun equivalence testleri ve gerçek kaynak sayıları henüz yoktur; bunlar sonraki implementation/validation gate'inde ayrıca PASS/FAIL alacaktır. Benchmark'ın tam protokol gate'i ve IBM QPU blokajı açık kalır. Inherited BNAO statevector sonuçları bu yeni tasarımın doğrulaması veya kuantum avantajı değildir.

## 10. Canonical kayıt önerisi

Bu dosya `outputs/` altında güncellendi; `/home/vest/QIT/sources` ve canonical state değiştirilmedi. Ana orkestrasyon incelemesinde kabul edilirse kabul edilen spec/digest canonical yere alınmalı, `workstreams/quantum-core/STATE.md` specification gate kararını ve sıradaki implementation/validation gate'ini göstermeli, `decisions/` içinde somut initial/mixer/phase/tolerans seçimi kalıcılaştırılmalı ve gate-level iş için yeni handoff oluşturulmalıdır. `PROJECT_STATE.md` yalnız proje-geneli gerçek gate değişimi için güncellenmeli; M1 IN_PROGRESS ve IBM QPU BLOCKED_BY korunmalıdır. `AGENTS.md` değişmez.
