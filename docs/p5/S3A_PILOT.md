# P5/S3-a — 80 koşuluk eşleştirilmiş pilot (Issue #166)

Kapsam: S2-e kimlikleri + S2-f alt-süreç işçisiyle **80 koşu**. Üretim çözücüleri, S2-d/S2-f altyapısı, H4.2 ve `experiments/m3` değişmedi. Kuantum üstünlüğü/üretim hazırlığı/ölçek iddiası yok; saniye/adım/shot bütçeleri eşdeğer sayılmaz.

## Matris (2 kol, 3 katman, 4 tekrar)
| Kol | Katman | Seed | Çözücüler |
|---|---|---|---|
| A2_core | core_med (n=10) | 42, 101 | cp_sat, classical_heuristic, adaptive_lns_matched, lns_qaoa |
| B_quantum_small | small_low, small_high (n=4, ≤16 qubit) | 42, 20261104 | cp_sat, classical_heuristic, quantum_local |

32 + 48 = 80 koşu. n=4 HIGH seed 101 üreteçte kalibre edilemediği için küçük kolda seed 20261104 kullanılır. Her (örnek, tekrar) için kolun tüm çözücüleri vardır; CP-SAT referansı her örnektedir (`validate_matrix`, `validate_pairing`). `lns_qaoa` ↔ `adaptive_lns_matched`: başlangıç SHA ve komşuluk dizisi SHA eşitliği koşu başına doğrulanır.

## Kapı (preflight)
Tek worker, thread=1, RLIMIT_AS 512 MiB (alt-süreç probu ile doğrulanır), timeout 30 s (≤120 s). Tahmin ölçülmüş S2-f smoke'tan: ∑ çözücü başına maks wall × 1.5 ≤ 120 s, gözlenen VmPeak < 512 MiB, bellek/disk yeterli; aksi halde `BLOCKED` ve pilot çalıştırılmaz.

Çalıştırma: `python3 scripts/run_p5_s3a_pilot.py [--preflight-only]` → `reports/p5_s3a_pilot.{json,csv,md}`.
