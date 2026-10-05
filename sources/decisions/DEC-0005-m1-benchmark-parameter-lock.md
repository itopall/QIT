# DEC-0005 — M1 Benchmark Parameter Lock Gate

**Karar:** ACCEPT — ana orkestrasyon incelemesi, 2026-10-05.
**Kapsam:** Yalnız dondurulmuş M1 Benchmark Protokolü altındaki 25 noktalı Cartesian grid üzerinde birincil parametre kilidinin kabulü. Bu karar yeni bir shot, noise, transpilation veya QPU sonucu üretmez.

## Kabul edilen parametre kilidi ve kanıt özeti

- Protokol sözleşmesi: `../QIT_M1_BENCHMARK_PROTOCOL.md` (SHA-256 `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884`).
- Config sözleşmesi: `../QIT_M1_BENCHMARK_CONFIG.json` (canonical digest `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`, dosya SHA-256 `992879763c7acb85b41f9d35306df48e5a2a69f5f849fdbf369b2949fe351373`).
- Değerlendirme otoritesi: Bağımsız soyut ideal matematiksel referans (`../implementations/m1_gate_level/abstract_reference.py`, SHA-256 `060f66c37642eabff5a7841538289b11db1f0f10dab30c162259c26274f3e281`).
- Birincil seçim kriteri: Frozen kural `maximize P(01) = P(optimum)`; mutlak tolerans $10^{-12}$; tie-break en küçük $\gamma$ indeksi, sonra en küçük $\beta$ indeksi.
- Seçilen tek nokta: **Grid Index `11`** ($(\gamma_{\text{idx}}=2, \beta_{\text{idx}}=1)$):
  - $\gamma = \pi/2$ ($1.5707963267948966$ rad)
  - $\beta = \pi/(4\sqrt{2})$ ($0.5553603672697958$ rad)
  - $P(00) = \frac{1}{3} - \frac{\sqrt{2}}{6} \approx 0.09763107293781754$
  - $P(01) = \frac{1}{2} + \frac{\sqrt{2}}{12} \approx 0.6178511301977578$ ($P_{\text{optimum}} = P_{\text{improving}}$)
  - $P(10) = \frac{1}{6} + \frac{\sqrt{2}}{12} \approx 0.2845177968644247$
  - $P(11) = 0.0$ ($P_{\text{feasible}} = 1.0$)
  - $E[f|\mathcal{F}] = \frac{13}{6} - \frac{5\sqrt{2}}{12} \approx 1.5774110156778773\text{ cost_point}$
- İkinci en iyi adaylar: Index 12 ve Index 24 ($P(01) \approx 0.569036$); kazanan nokta $>0.0488$ marjla tekil olduğu için tie-break kuralı işletilmemiştir.
- 25 noktalı tablo canonical digest (`qit-m1-benchmark-json-v1`): **`35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`**.
- Immutable parameter-lock canonical digest (`qit-m1-parameter-lock-json-v1`): **`8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`**.
- Gate-level devre (`gate_circuits.py`) bağımsız doğrulama kontrolü olarak çalıştırıldı ($d_{\text{state}} = 5.39 \times 10^{-16}$, $\text{TV} = 4.44 \times 10^{-16}$, max olasılık farkı $5.55 \times 10^{-16}$); seçim otoritesi soyut referanstır.
- Kanıt arşivi: `../experiments/m1-parameter-lock/`.

## Kararın sonucu ve sınırı

M1 Benchmark Parameter Lock Gate **ACCEPTED**.

Bu kabul, downstream `IDEAL_SHOTS` (12×256 shot, seeds 2026100501–12), `NOISE_MODEL` (seeds 2026100601–12) ve hedef `TRANSPILED_RESOURCE` hazırlığı önündeki parameter lock gereksinimini kaldırır. Bu kanıt sınıfları kilitli noktada bağımsız/paralel olarak yürütülebilir; aralarında zorunlu ardışık kapı bağımlılığı yoktur. QPU veya simülatör sonuçlarına göre parametrelerin yeniden ayarlanması protokol ihlalidir.

M1 **IN_PROGRESS** kalır; IBM QPU, hedefe özgü devre transpilation'ı, donanım çalışma ortamı hazırlığı ve insan operatörün açık onayı (`AGENTS.md`) sağlanana kadar **BLOCKED** kalır. IBM QPU, `IDEAL_SHOTS` veya `NOISE_MODEL` simülasyonlarının tamamlanmasıyla bloklanmaz. Bu karar quantum advantage iddiası taşımaz.
