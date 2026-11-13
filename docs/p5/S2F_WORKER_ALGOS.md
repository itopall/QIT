# P5/S2-f — `classical_heuristic` ve `adaptive_lns_matched` işçi desteği (Issue #166)

`qit_solver/p5_ext_benchmark.py` alt-süreç işçisine iki çözücü **geriye uyumlu** eklendi (S2-d çözücüleri, varsayılanları ve CSV sütunları değişmedi).

- `classical_heuristic`: `ClassicalHeuristicAdapter`, 5 yeniden başlatma × 500 yineleme (RA kolu ile aynı), durum `FEASIBLE`, optimalite iddiası yok.
- `adaptive_lns_matched`: `lns_qaoa` ile **aynı** problem, **aynı** deterministik `classical_heuristic` başlangıç çözümü, k=4, `high_cost_priority` politikası, adım sınırı (varsayılan 8) ve seed; alt-çözücü CP-SAT (1 s, 1 worker).
- Uygunluk: `adaptive_lns_matched` n ≤ 4 → `NOT_APPLICABLE`; `classical_heuristic` yalnız kaynak atama. Desteklenmeyen/uygulanamaz koşuda çözücü **çalıştırılmaz**.
- Korunanlar: RLIMIT_AS 512 MiB (fail-closed), süreç timeout'u 30 s / üst sınır 120 s, `OPENBLAS/OMP_NUM_THREADS=1`, bağımsız doğrulayıcı ile amaç yeniden hesabı.
- LNS kollarının JSON kaydında `budget_detail.alignment`: başlangıç çözümü SHA-256, `k_per_step`, seçilen komşuluk dizisi ve SHA-256 (eşleştirme kanıtı).

## Eşleştirilmiş LNS ↔ `lns_qaoa`: gerçek farklar
1. **Alt-çözücü**: kesin CP-SAT vs. yerel simülatörde QAOA p=1 (1024 shot, ideal statevector). Asıl karşılaştırılan fark budur.
2. **Bütçe türleri**: matched yalnız adım; `lns_qaoa` adım + shot. Saniye/adım/shot eşdeğer sayılmaz.
3. **Kod yolu**: matched `run_adaptive_decomposition_harness(fixed_k4)`, `lns_qaoa` `run_decomposition_harness`; ikisi de komşulukları aynı `select_neighborhoods(policy, seed, k=4)` ile başlangıç çözümünden önceden üretir (testte dizi eşitliği doğrulanır). Aday havuzu adım sayısından kısaysa adaptif harness komşulukları döngüyle tekrarlar, QAOA harness kısalır; `steps_executed` gerçek sayıyı kaydeder.
4. **Maliyet/süre**: wall/CPU/VmPeak yapısal olarak farklıdır (qiskit-aer yüklemesi); süre kıyası alt-çözücü maliyetini içerir.
5. `adaptive_lns` (S2-d varsayılanı: `cross_resource_diverse`, 20 adım) ile `lns_qaoa` arasında politika/adım farkı sürer; doğrudan kıyas için `adaptive_lns_matched` kullanılmalıdır.

Sonuçlar yalnız ölçülen sentetik örnekler içindir; kuantum avantajı, üretim hazırlığı veya ölçek iddiası yoktur.
