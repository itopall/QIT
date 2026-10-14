# QIT — Canonical Project State

Status: R&D platform bootstrap
Canonical date: 2026-10-14

## Solver MVP ürün durumu
Bu bölüm araştırma M1/M2 kilometre taşlarından ayrıdır. M1 ve M2 **ACCEPTED / COMPLETE / CLOSED** durumlarını korur; kuantum avantajı iddiası yoktur.

- Task 29A: **ACCEPTED**. Task 29B'nin kullandığı üç dondurulmuş canonical çizelgeleme fixture'ı (`base`, `variant_a`, `variant_b`) ve bağımsız Task 28A çizelge denetçisi kabul edilmiş girdilerdir.
- Task 29B: **ACCEPTED / CLOSED**. Üç canonical fixture üzerinde 12 fixture/eşik vakası, 110.736 bağımsız oracle kombinasyonu ve 4.600.352 ikili durum tarandı; yanlış pozitif **0**, yanlış negatif **0**. Bağımsız yeniden hesaplama başarılı. Kaydedilmiş tam regresyon **687 PASS / 1 SKIP**; bu logun bağımsız köken doğrulaması eksiktir. Kanıt ve sınırlar `experiments/task29b/` ile `reports/task29b_closure.md` içindedir. Kabul yalnız belirtilen sonlu fixture/eşik kümesindeki offline QUBO fizibilite kodlamasını kapsar; kuantum avantajı, QPU başarısı veya genel scheduling doğruluğu iddiası yoktur.
- Task 29C: **ACCEPTED / CLOSED**. Task 29B QUBO katsayılarından QUBO–Ising dönüşümü analitik olarak değerlendirildi; job-wise XY ring, X mixer ve tam fizibiliteyi koruyan mixer seçenekleri ile mantıksal qubit/terim ve kapı kaynak sınırları incelendi. Bu değerlendirme `reports/task29c_assessment.md` içindedir; fiziksel transpilation, gürültü veya QPU ölçümü değildir. Analitik tahminler gerçek donanım ölçümü sayılmaz.
- Task 29D: **TECHNICAL ACCEPTED / CLOSED**; research outcome **NOT SUPPORTED**. `base`, T=10, p=1, γ=π/4, β=π/8 ideal XY-QAOA deneyinde geçerli oranlar QAOA **403/4096**, uniform one-hot **1833/4096**; farkın %95 Newcombe–Wilson aralığı **[−0,366719; −0,331220]**. QUBO–Ising **2048/2048**, XY one-hot **54/54** ve düzeltilmiş OpenQASM2 R1 doğrudan round-trip **PASS**. Aynı seed ile **4096/4096** QAOA shot'u birebir tekrarlandı; R1 odaklı testler **2/2 PASS**. Tarihsel tam regresyon logu **687 PASS / 1 SKIP** bildirir, ancak bağımsız köken doğrulaması eksiktir ve R1'de tam regresyon yeniden çalıştırılmadı. Kanıt: `experiments/task29d/` ve `reports/task29d_closure.md`. Gerçek QPU, gürültü veya kuantum avantajı iddiası yoktur.
- Task 29E: **ACCEPTED / CLOSED**. `base`, T=10 için analitik one-hot kümesi **54** durumdan oluşur: **24 geçerli**, **30 geçersiz**; enerji sınıfları E=0 ve E=1. XY mixer geçiş grafı **54 düğüm, 189 kenar, tek bağlı bileşen**; geçerli durum altgrafı da bağlıdır. Task 29D'nin düşük sabit-açı performansının tek bir kesin nedeni kanıtlanmadı. Analiz, Task 29F parametre manzarası deneyinin gerekçesini oluşturdu; yeni QAOA ölçümü değildir. Kanıt: `reports/task29e_closure.md`.
- Task 29F: **TECHNICAL ACCEPTED / CLOSED WITH DOCUMENTED PROTOCOL DEVIATION**; research outcome **IMPROVED — IN-SAMPLE ONLY**. `base`, T=10, 11 qubit, p=1 sabit 16×16 gridin nihai tablosu **256 benzersiz nokta** içerir. Seçim γ=5π/8, β=15π/8; P_F=**0.9188235427441758**, beklenen enerji kayıtta **0.08117645725582577**. Teorik uniform one-hot taban **24/54**; Task 29D'nin farklı açıdaki dondurulmuş `IDEAL_SHOTS` sonucu **403/4096**. Bağımsız NumPy farkı yaklaşık **1.22e-15**; R2 odaklı testler **6 PASS**. `result.json` SHA-256: `61365cee7fe21c1597246706da2c08cfe743ec4f80d257873c50870a700958bb`. **RESULT INTEGRITY: VALID; PROTOCOL COMPLIANCE: DEVIATION CONFIRMED.** İzin verilen toplam 256; bildirilen gerçekleşen 258 = ham logu korunmayan başarısız ilk denemede 2 + nihai gridde 256. İlk denemenin gerçek kaynak tüketimi bağımsız doğrulanamadı; ilk iki değerlendirme nihai seçimde kullanılmadı. SQLite budget guard eklendi fakat geçmiş ihlali düzeltmez. Kapsam tek fixture üzerinde yerel ideal, örnek içi karşılaştırmadır; kuantum avantajı iddiası yoktur. Kanıt: `experiments/task29f/`, `reports/task29f_closure.md`.
- Sonraki kapı: **NEXT — kapsam tanımlanacak**. Uygulama başlatılmadı.
- Task 28 overall: **SYNTHETIC MVP PILOT ACCEPTED**. P01–P15 nihai bağımsız incelemede **15/15 VERIFIED**. Base exact optimum makespan **10**; CSV ve XLSX v2 tam canonical eşdeğer. P11'de görünür `operation_id` ayrışmasının nedeni HAR SHA-256 redaksiyonudur; geç gelen eski yanıt son seçilen M3 işlemini değiştirmedi. Task 28B ve 28D kanıt manifestleri sırasıyla **106/106** ve **50/50 SHA-256** doğrulandı. P14'te dondurulmuş performans eşikleri karşılandı ve temiz tekrardaki **175 plan** bağımsız denetimden geçti. P15'te farklı PID'lerle gerçek sunucu restart'ı, eski kimliğin reddi ve yeni zincirin kurtarılması doğrulandı. Tam regresyon **685 PASS / 1 SKIP**. Kabul yalnız `127.0.0.1` localhost, tek Uvicorn worker ve sentetik veri kapsamındadır; snapshot kalıcı değildir, çok worker desteklenmez. Gerçek işletme verisiyle başarı ve kurumsal güvenlik kabul edilmedi. Kanıtlar `reports/task28a_pilot_protocol.md`, `reports/task28a_fixture_evidence.md`, `reports/task28b_pilot_execution.md`, `reports/task28b_acceptance_evidence.md` ve `reports/task28d_pilot_evidence_rework.md` içindedir.
- Task 28A: **ACCEPTED / CLOSED**. Dondurulmuş P01–P15 protokolü, sentetik fixture'lar ve bağımsız oracle kabul edildi.
- Task 28B: **ACCEPTED / CLOSED**. İlk sentetik pilot yürütmesi ve korunmuş 106 dosyalık kanıt paketi kabul edildi; nihai karar Task 28E incelemesine dayanır.
- Task 28C: **REWORK_REQUIRED — historical independent audit**. O dönemde saptanan kanıt boşlukları Task 28D ile giderildi; tarihsel inceleme sonucu korunur.
- Task 28D: **ACCEPTED / CLOSED**. Ayrı yürütme olarak tutulan 50 dosyalık kanıt onarımı kabul edildi.
- Task 28E: **VERIFIED_15_OF_15 — independent final review**. Eski ve yeni yürütmeler ayrı değerlendirilerek P01–P15'in tümü doğrulandı.
- Task 23: **ACCEPTED**. Tek worker ve localhost üzerinde yerel ürün hazırlığı ile uçtan uca kullanıcı kabulü tamamlandı; kanıtlar `reports/task23_acceptance.md` ve `reports/task23_product_readiness.md` içindedir.
- Task 24: **ACCEPTED / CLOSED**. `v0.1.0` yerel pilot sürümünün sürüm kimliği, kurulum, Türkçe kılavuz, sürüm notları, pilot kontrol listesi ve kabul kanıtı kullanıcı onayıyla kapatıldı. Kabul kapsamı ve açık sınırlar `reports/task24_acceptance.md` içindedir.
- Task 25: **ACCEPTED / CLOSED**. `v0.1.0` üzerinde iki aileden 20 sentetik örnekle kontrollü yerel pilot kabul edildi; 144 bağımsız doğrulama ve kabul kapsamı `reports/task25_pilot_acceptance.md` içindedir. Gerçek işletme verisiyle başarı, üretim ölçeği ve kuantum avantajı kanıtlanmadı.
- Task 26: **ACCEPTED / CLOSED**. Kabul kapsamı mevcut Solver MVP'nin üretim çizelgeleme ürün uygunluğu analizi, yetenek matrisi, gelecekteki gerçek veri pilotu tasarımı ve öncelikli yol haritasıdır. Gerçek veri pilotu yapılmadı; işletme verisiyle başarı veya ürünün tam üretim uygunluğu kabul edilmedi. Mevcut ürün vardiya ve bakım zaman pencerelerini uygulamaz; önceliği çözüm hedefine katmaz, teslim hedeflerini saklasa da gecikme veya son teslim kısıtını uygulamaz. Kanıtlar `reports/task26_product_fit_assessment.md`, `reports/task26_capability_matrix.md`, `reports/task26_pilot_design.md` ve `reports/task26_roadmap.md` içindedir.
- Task 27B: **ACCEPTED / CLOSED (core implementation)**. Kabul, makine takvimi çekirdek uygulaması, bağımsız exact oracle/validator ve W03 What-If ayrımını kapsar; Task 26 ve 27A satırlarındaki takvimsiz ürün ifadeleri kendi kabul dönemlerinin durumudur. Kanıt: tam pytest **506 PASS / 1 SKIP**, dar regresyon **179 PASS**, bağımsız exact oracle **PASS**, W03 What-If **PASS**, `git diff --check` **PASS**; ayrıntılar `reports/task27b_implementation.md` ve `reports/task27b_acceptance_evidence.md` içindedir. CSV/XLSX v2 içe/dışa aktarımı ve tam takvim editörü **DEFERRED**; takvim verisi bu yollarda sessiz düşürülmemelidir. 2048 aralıklı çok dallı iş yükünde operasyonel performans ölçümü yapılmadı; kaydedilen küçük yerel ölçüm kapasite iddiası değildir.
- Task 27C-A: **ACCEPTED / CLOSED**. Dört tablolu CSV/XLSX v2 import, kaynak konumlu doğrulama, güvenli sunucu preview/approval ve aynı canonical baseline'a bağlı solve/compare/What-If/JSON export kabul edildi. A01–A24 **24 PASS**; bağımsız A08/A20/A24 son incelemesi **VERIFIED**; tam pytest **656 PASS / 1 SKIP**. Kanıt: `reports/task27ca_implementation.md` ve `reports/task27ca_acceptance_evidence.md`. Operasyonel sınırlar: Linux, localhost, tek Uvicorn worker ve tek eşzamanlı import; import CPU 5 s / wall 10 s / sanal adres alanı 512 MiB, dosya 2 MB, gövde 5 MB, oturum başına tek aktif snapshot ve preview/approval TTL 300/1800 s. Bu tavanlar genel üretim kapasitesi kanıtı değildir; gerçek işletme verisi pilotu yapılmadı. Sonraki görev: **Task 27C-B calendar editor UI**.
- Task 27C-B: **ACCEPTED / CLOSED**. Üretim çizelgeleme takvim editörü manuel ve CSV/XLSX v2 kaynaklarını aynı canonical modele bağlar; yalnız makine takvimleri ve ufuk düzenlenir, `minute` birimi ile diğer iş/makine alanları kayıpsız korunur. Sunucu tek aktif snapshot'ta atomik **EDITING → PREVIEWED → APPROVED** geçişini uygular; iki sekme, epoch ve geç/stale yanıt korumaları eski onay, sonuç ve indirmeleri kapatır. E01–E20 **20/20 VERIFIED**; E20 bağımsız gerçek Chrome doğrulaması **128 makine / 2048 aralık** üzerinde tamamlandı. XLSX şablon testi ZIP baytları yerine workbook içeriğini doğrular; hedef test **30/30** ayrı tekrarda geçti. Tam `python3 -m pytest -q`: **678 PASS / 1 SKIP**. Kanıt: `reports/task27cb_implementation.md` ve `reports/task27cb_acceptance_evidence.md`. Sınırlar: ilk aralıklı XLSX hatasının özgün izi olmadığı için kesin kök nedeni bilinmiyor; UI performansı tek yerel Chrome/donanım oturumunda ölçüldü, başka cihaz, çok worker veya gerçek işletme verisi için kapasite/başarı kanıtı değildir. Mevcut tek worker/localhost ve import kaynak sınırları geçerlidir.
- Task 27A: **ACCEPTED / CLOSED**. ChatGPT incelemesindeki kabul yalnızca tasarım sözleşmesi (`reports/task27_calendar_contract.md`), etki matrisi (`reports/task27_impact_matrix.md`) ve kabul testi sözleşmesi (`reports/task27_acceptance_tests.md`) içindir. Makine takvimi uygulaması henüz yapılmadı; ürün takvim pencerelerini hâlâ uygulamaz. Zaman birimi, takvim boyutu ve servis sonuç durumları Task 27B uygulama kapısında doğrulanacaktır.
- Desteklenen ürün biçimi: Linux, Python 3.10+, tek Uvicorn worker, `127.0.0.1` yerel erişimi. İş gücü atama ve üretim çizelgeleme; CSV/XLSX, çözüm karşılaştırması, What-If, bağımsız doğrulama ve JSON dışa aktarma.
- Açık sınırlar: manuel form hataları her zaman alan yanında görünmez; toplam süreç ağacı için cgroup bellek garantisi kanıtlanmadı; çok worker desteklenmez; küçük kaynak atama kuantum simülasyonu yalnızca deneysel seçenektir. Gerçek kullanıcı verisiyle pilot başarı henüz kanıtlanmadı.

## Mission
Build a general-purpose experimental hybrid quantum optimization platform that measures when quantum methods help, do not help, or fail for combinatorial optimization. Quantum advantage is not assumed.

## Evidence classes
`CLASSICAL_EXACT` | `CLASSICAL_HEURISTIC` | `IDEAL_STATEVECTOR` | `IDEAL_SHOTS` | `NOISE_MODEL` | `TRANSPILED_RESOURCE` | `REAL_QPU`

Claims from different classes must never be silently merged.

## Validated inherited baseline
- Hybrid classical/quantum workflow exists conceptually: classical solution -> decomposition -> small combinatorial subproblem -> feasible-subspace quantum search -> exact validation -> accept only feasible improvement.
- Previous BNAO benchmark used 7-task neighborhoods; a 3-resource + DROP encoding used 14 logical qubits.
- Frozen statevector benchmark: p=2 CVaR-QAOA, alpha=0.25; 45 synthetic instances -> 105 neighborhoods -> 29 exact-improvable neighborhoods.
- On those 29, the simulated QAOA distribution beat uniform-feasible sampling on the recorded P(optimum) and P(improving) enrichment metrics.
- These are simulation results, not evidence of quantum advantage or QPU speedup.

## Known gap / not yet validated in the current general-purpose approach
- Current Qiskit/IBM Runtime end-to-end adapter on the M1 reference instance: **VALIDATED ON HARDWARE** (`REAL_QPU` completed on `ibm_fez`); generality across instances remains unvalidated.
- Further real-QPU experiments for the broader solver remain open research; the frozen M1 primary campaign is closed.
- Unified strong classical-vs-quantum benchmark harness across problem families.
- General automatic decomposition policy beyond the inherited prototype.

## Platform principles
1. Backend-independent experiment definitions.
2. Independent exact validation of candidates.
3. Reproducible seeds/configuration and immutable experiment records.
4. Strong classical baselines; no weak-baseline advantage claims.
5. Negative results are first-class results.
6. Resource metrics accompany solution-quality metrics.
7. Agent/model-independent documentation and handoff.

## First research milestone — M1
Demonstrate the same small combinatorial instance through:
`exact reference -> abstract/ideal statevector -> gate-level statevector -> ideal shots -> noise model -> transpiled hardware resources -> real IBM QPU`, with independent validation and comparable metrics.

M1 is NOT complete until all evidence classes actually attempted are labeled and reproducible; REAL_QPU is required for M1 completion.

M1 status: **ACCEPTED / COMPLETE** under the bounded provenance exception recorded in `decisions/DEC-0012-m1-real-qpu-provenance-disposition.md` and the separate milestone closure decision `decisions/DEC-0013-m1-milestone-closure.md`. The M1 Architecture specification was a design gate, not experimental completion by itself.

Current gate statuses: Architecture = ACCEPTED; Reference Instance = ACCEPTED; Quantum Core Specification = ACCEPTED; Gate-Level = ACCEPTED; Benchmark Protocol = ACCEPTED/FROZEN; Parameter Lock = ACCEPTED/CANONICAL; TRANSPILED_RESOURCE = ACCEPTED/CANONICAL; IDEAL_SHOTS = ACCEPTED/CANONICAL; NOISE_MODEL Freeze = ACCEPTED/CANONICAL; NOISE_MODEL = ACCEPTED/CANONICAL; REAL_QPU Readiness & Pre-Execution Freeze = ACCEPTED/CANONICAL; REAL_QPU = ACCEPTED/CANONICAL; REAL_QPU provenance exception = ACCEPTED/DOCUMENTED. M1 = ACCEPTED/COMPLETE; Quantum Advantage Claim = NONE.

M1 reference instance: ACCEPTED for specification use. `QIT_M1_REFERENCE_INSTANCE_SPEC.md` fixes the two-qubit instance (`instance_digest=4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`) and has separate `CLASSICAL_EXACT` exhaustive evidence. This reference result alone does not complete M1.

M1 Quantum Core specification: ACCEPTED. `QIT_QUANTUM_CORE_M1_SPEC.md` freezes the initial state, mixer, phase, equivalence tests and resource boundaries; QC-01–QC-09 passed the specification review.

M1 gate-level implementation/validation: ACCEPTED by main orchestration review. The archived implementation and independent reference are in `implementations/m1_gate_level/`; immutable `IDEAL_STATEVECTOR` evidence is in `experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`. The recorded ideal run passed 9/9 unit tests and 675/675 validation checks. Its logical/native resources do not constitute target-transpiled or hardware evidence.

M1 Benchmark Protocol Gate: ACCEPTED/FROZEN by main orchestration review. `QIT_M1_BENCHMARK_PROTOCOL.md` and `QIT_M1_BENCHMARK_CONFIG.json` define the pre-result comparison contract; canonical config SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`. Decision: `decisions/DEC-0004-m1-benchmark-protocol.md`.

M1 Benchmark Parameter Lock Gate: ACCEPTED by main orchestration review. Independent abstract ideal reference evaluated all 25 grid points under the frozen protocol. Primary winning point strictly selected: Grid Index 11, γ=π/2 (1.570796 rad, index 2), β=π/(4√2) (0.555360 rad, index 1), P(optimum)=0.6178511301977578, E[obj|F]=1.577411 cost_point. Table canonical digest: `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`; parameter-lock canonical digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`. Decision: `decisions/DEC-0005-m1-benchmark-parameter-lock.md`; evidence: `experiments/m1-parameter-lock/`. This removes the parameter lock prerequisite from downstream sampling and transpilation evidence classes, but does not itself produce shot, noise, transpilation or QPU evidence.

M1 `TRANSPILED_RESOURCE`: ACCEPTED by main orchestration review for the captured `ibm_fez` physical Heron r2 target (156 qubits). Frozen target snapshot digest `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`; corrected transpiler configuration digest `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`; resource result digest `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`. At locked Grid Index 11, the observed circuit uses physical qubits 0 and 1, 14 native CZ gates, 0 SWAPs and measured depth 69. Offline reproduction, exact saved QASM, bit order and semantic checks passed. Decision: `decisions/DEC-0006-m1-transpiled-resource.md`; evidence: `experiments/m1-transpiled-resource/`. This is static compilation evidence, not shots, noise simulation or QPU execution.

M1 `IDEAL_SHOTS`: ACCEPTED/CANONICAL by main orchestration review. The frozen 12 independent seeds × 256 ideal Aer shots produced 3,072 observations, pooled canonical `b₁b₀` counts `(00,01,10,11)=(292,1947,833,0)`, `P(optimum)=0.6337890625`, and `P(feasible)=1`. Locked ideal `P(optimum)=0.6178511301977578`; the finite-shot difference is `+0.0159379323`. Per-seed payload digest `cf3e16524fba7a6efdf7cc8548a6d45466743bbe2d5473637f6e844bcd78782a`; result payload digest `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1`. Exact-count offline replay passed. Decision: `decisions/DEC-0007-m1-ideal-shots.md`; evidence and resolved timestamp provenance: `experiments/m1-ideal-shots/`. This is ideal simulation evidence, not noise, QPU, speedup, or quantum advantage.

M1 `NOISE_MODEL`: ACCEPTED/CANONICAL by main orchestration review. Freeze established in `decisions/DEC-0008-m1-noise-model-freeze.md` (source subset digest `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662`, freeze config digest `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4`). Frozen campaign executed on target-transpiled circuit (SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`): 12 independent seeds × 256 density-matrix Aer shots produced 3,072 observations, pooled canonical `b₁b₀` counts `(00,01,10,11)=(476,1613,874,109)`, `P(optimum)=0.5250651042`, `P(feasible)=0.9645182292`, `P(leakage)=0.0354817708`, and `E[f|F]=1.7769152886`. Model-predicted degradation is `-0.0927860260` vs. ideal statevector ($0.617851$) and `-0.1087239583` vs. ideal shots ($0.633789$); enrichment over uniform baseline ($1/3$) is `1.5751953125×`. Per-seed payload digest `54eb48a7c2e4c8dbf07b2b906c09700460441598fa0039bc3c4ec68d1ad710e7`; result payload digest `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54`. Exact-count offline replay passed. Decision: `decisions/DEC-0009-m1-noise-model.md`; evidence: `experiments/m1-noise-model/`. This is classical simulation evidence, not measured hardware fidelity, speedup, or quantum advantage.

M1 `REAL_QPU` Readiness & Pre-Execution Freeze: ACCEPTED/CANONICAL. Freeze in `experiments/m1-real-qpu/REAL_QPU_READINESS.md`, execution config digest `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2`, backend snapshot digest `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be`, target QASM SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`. DEC-0010 and `handoffs/2026-10-06-m1-real-qpu-execution-freeze-closure.md` preserve the prior pre-execution state.

M1 `REAL_QPU`: ACCEPTED/CANONICAL after main-orchestration scientific and canonical-adoption reviews. **REAL_QPU execution occurred and completed.** The frozen `ibm_fez` SamplerV2 `job_mode` campaign completed 12 independent primary jobs × 256 shots = 3,072 valid observations, without probes, retries, retranspilation, retuning, shopping, or mitigation. Pooled `(00,01,10,11,decode_error)=(264,2135,558,115,0)`; `P(feasible)=0.962565`, `P(optimum)=0.694987`, `P(leakage)=0.037435`, `E[f|F]=1.456544`. Exploratory Optimization Signal: PASS; Quantum Advantage Claim: NONE. Raw manifest digest `772477842ba706a51cd1e3ed8adb2b14818fc721e2e7f3ff4462bff15d36cef4`; result digest `962c23307324295428b54880af46e21b975feccef9a396fc1c47ce9de4b0b12f`; per-job digest `769dbb6120eb4baadf2e8a452f456d981595f57e919768f059f9ba72f4112b5a`. Decision: `decisions/DEC-0011-m1-real-qpu.md`; evidence: `experiments/m1-real-qpu/REAL_QPU.md`; handoff: `handoffs/2026-10-06-m1-real-qpu-closure.md`.

M1 closure rework: frozen per-repeat Wilson and cross-class t/Welch reporting was completed offline from retained evidence in `experiments/m1-real-qpu/CLOSURE_REWORK.md` and its machine-readable statistics. **Original full `raw_primitive_result` and per-job calibration timestamps were not retained.** Later read-only retrieval of the same 12 completed jobs recovered PrimitiveResult shot arrays that match all original counts (`POST_EXECUTION_PROVENANCE_RECOVERY`); historical backend properties give additional calibration context but do not prove exact per-job calibration. Main orchestration accepted these two **auditability deficiencies for M1 only** as `ACCEPT_WITH_DOCUMENTED_PROVENANCE_EXCEPTION` (DEC-0012). The original retention requirements remain not satisfied. DEC-0013 closes M1 with this permanent disclosure. M1 establishes a small-instance end-to-end path, not quantum advantage, speedup, scaling or production superiority.

M1 status: **ACCEPTED / COMPLETE / CLOSED** under the bounded provenance exception recorded in `decisions/DEC-0012-m1-real-qpu-provenance-disposition.md` and the milestone closure decision `decisions/DEC-0013-m1-milestone-closure.md`. M1 remains closed and is not reopened.

## Second research milestone — M2

Milestone: `M2 — Multi-Instance Generalization and Scaling Characterization`
Status: **ACCEPTED / COMPLETE / CLOSED** under formal milestone closure decision `decisions/DEC-0021-m2-milestone-closure.md`.
Governing decisions: `decisions/DEC-0014-m2-protocol-architecture-freeze.md`, `decisions/DEC-0015-m2-milestone-opening.md`, `decisions/DEC-0016-m2-instance-set-freeze.md`, `decisions/DEC-0017-m2-stage5-parameter-freeze.md`, `decisions/DEC-0018-m2-real-qpu-readiness.md`, `decisions/DEC-0019-m2-stage9-provenance-stop.md`, `decisions/DEC-0020-m2-stage9-real-qpu-completion.md`, and `decisions/DEC-0021-m2-milestone-closure.md`.
Specification: `QIT_M2_BENCHMARK_PROTOCOL.md`; configuration: `QIT_M2_BENCHMARK_CONFIG.json`.

Scientific Structure:
- A — PRIMARY: Multi-instance generalization of feasible-subspace QAOA across 25 matrix slots and 3 constraint pressure bands.
- B — LIMITED: Scaling and compilation resource characterization up to $N=8$ ($32$ logical qubits).
- C — MANDATORY: Strong classical controls (exact classical reference + classical heuristic baseline).

Boundary conditions:
- Quantum Advantage Claim: **NONE**. Quantum advantage is not assumed and was not observed.
- M2 is NOT a speedup experiment.
- Decomposition remains PARKED for M3.

Stage 1 status: **ACCEPTED / FROZEN**.
- Primary Family: Constrained Resource Allocation ($N$ tasks, 3 real resources, DROP alternative, $C(r) \ge 1$ for all real resources, independent classical validator).
- Encoding Baseline: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER` (initial probe `ENCODING_GATE_INCONCLUSIVE`; follow-up `ONE_HOT_SUBSPACE_MIXER_RECOMMENDED`; zero claim of universal superiority).
- Pressure Bands: $\phi_F = |\mathcal{F}| / 4^N$; HIGH ($\le 0.30$), MEDIUM ($0.30 < \phi_F \le 0.60$), LOW ($> 0.60$).
- Instance Acceptance Architecture: Gates G1–G5, deterministic reseeding $S^{(k+1)} = (S^{(k)} + 10000) \pmod{2^{31} - 1}$. Matrix slots define only initial candidate seeds. No accepted seeds, instance IDs, or instance digests exist prior to Stage 2/3.
- Classical Heuristic Policy: Policy A pre-frozen formula $K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$. Wall-clock is telemetry only; DEV $k^*$ profiling is diagnostic and must not alter $K_{\text{budget}}$.
- QOE: Descriptive multidimensional empirical operating region; measurement dimensions frozen in Stage 5, with no advantage or speedup threshold.
- Transpiler Policy: Probe baseline `optimization_level=1, seed_transpiler=20261005`. DEV may compare alternatives; freeze before EVAL.
- REAL_QPU Slots: Pre-pinned by metadata (`SLOT-EVAL-N3-MED-01`, `SLOT-EVAL-N4-MED-01`). No outcome-based substitution. Stage 8 approved only the verified free Open instance. Stage 9 executed under Free-Only Open plan constraints with full result-time provenance verification.
- Provenance Remediation: Mandatory execution-time capture of raw PrimitiveResults, job IDs, calibration timestamps, QASM, layouts, and backend snapshots per DEC-0012 lessons. Fully validated and operational.

## Active workstreams
- architecture — M1 COMPLETE; M2 Stage 1 Protocol Architecture ACCEPTED / FROZEN; M2 COMPLETE / CLOSED.
- quantum-core — M1 COMPLETE; baseline encoding (`ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`) accepted for M2; M2 COMPLETE / CLOSED.
- benchmark — **M1 CLOSED; M2 CLOSED / COMPLETE** (`DEC-0021`). See `workstreams/benchmark/STATE.md`.
- ibm-qpu — PRIMARY_CAMPAIGN_CLOSED for M1 and M2. M2 hardware campaign closed with full verified provenance on `ibm_fez`. No further hardware campaign authorized.
- decomposition — PARKED pending M3 scoping.
- problem-library — PARKED pending next-milestone scoping.
- research-lab — PARKED pending next-milestone scoping.

## Immediate next gate
`M3_REQUIRES_SCOPING`. Milestone M2 is **ACCEPTED / COMPLETE / CLOSED**. All nine experimental stages achieved canonical completion. Quantum Advantage Claim = **NONE**. Milestone M3 is **NOT ACTIVE**; platform research is parked pending formal scoping and charter approval.
