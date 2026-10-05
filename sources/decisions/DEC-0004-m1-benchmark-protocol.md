# DEC-0004 — M1 Benchmark Protocol Gate

**Karar:** ACCEPT — ana orkestrasyon incelemesi, 2026-10-05.  
**Kapsam:** Yalnız M1 Benchmark deney ve karşılaştırma protokolünün kabulü/dondurulması. Bu karar parameter selection çalıştırması veya herhangi bir yeni deney sonucu değildir.

## Kabul edilen immutable sözleşme

- `../QIT_M1_BENCHMARK_PROTOCOL.md`, dosya SHA-256 `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884`.
- `../QIT_M1_BENCHMARK_CONFIG.json`, dosya SHA-256 `992879763c7acb85b41f9d35306df48e5a2a69f5f849fdbf369b2949fe351373`.
- Config'in `qit-m1-benchmark-json-v1` canonical SHA-256 özeti: **`1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`**. Anahtarlar ASCII sıralı, boşluksuz `,`/`:` ayraçlı, ASCII kaçışlı UTF-8 JSON; `NaN/Infinity` yasak; trailing newline yok. Config içindeki `status=PROPOSED_FOR_MAIN_ORCHESTRATION_REVIEW`, karar anındaki immutable artifact'ın alanıdır; kabul bu karar kaydıyla bağlanır, config byte'ları değiştirilmez.

Instance digest `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`, accepted exact/Quantum Core/gate-level sözleşmeleri, bit sırası ve Validator korunur. Parametre seçimi 25 noktalı bağımsız abstract ideal grid üzerinde önceden yazılı kuralla yapılacak; seçilen tek point sonuçlardan önce ayrı immutable `parameter_lock` artifact'ında tutulacak. IDEAL_SHOTS, NOISE_MODEL ve REAL_QPU için her sınıfta 12×256 shot, toplam 9.216 primary shot planlanmıştır. `11` onarılmaz. Exact enumeration otorite, uniform-feasible `P(optimum)=1/3` dağılımsal kontroldür. M1'in amacı quantum advantage kanıtı değildir.

## Kararın sonucu ve sınırı

Benchmark Protocol Gate **ACCEPTED/FROZEN**. Bu kabul, mevcut gate-level `IDEAL_STATEVECTOR` kanıtını başka sınıfa yükseltmez; IDEAL_SHOTS, NOISE_MODEL, TRANSPILED_RESOURCE ve REAL_QPU henüz koşulmuş sayılmaz. M1 **IN_PROGRESS**; IBM QPU **BLOCKED**. QPU açılmadan önce immutable parameter lock ve target-specific transpilation/hardware preparation gereklidir. Parametre yeniden tuning'i, sonuca göre metrik/eşik/shot değişikliği veya sessiz sürüm değiştirme yasaktır; değişiklik yeni sürüm, digest ve önceki kayda açık bağ gerektirir.

DEC-0003, canonical'da Quantum Core Specification kararına aittir ve değiştirilmez. Bu Benchmark kararı DEC-0004'tür.
