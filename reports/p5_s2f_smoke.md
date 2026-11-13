# QIT P5/S2-f: classical_heuristic + adaptive_lns_matched alt-süreç duman koşusu (S2-e kimlikleriyle)

- Şema: `p5_s2.v1` · Issue #166 · problem ailesi `constrained_resource_allocation` · amaç `total_cost`
- Tekrar: 2 · seed [42, 101] · sıra `order_seed=20261113` (sabit tohumlu karıştırma)
- Bütçeler (ayrı): CP-SAT 2.0 s · adaptive_lns 20 adım · lns_qaoa 8 adım · kuantum 1024 shot (≤ 1024)
- Sınırlar: süreç timeout 30.0 s (varsayılan 30.0, üst 120.0) · RLIMIT_AS istenen 512 MiB · iplik ortamı {'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}
- Toplam koşu kaydı: 36 · süre: 12.829 s
- Ortam: Linux 6.8.0-138-generic · Python 3.10.12 · OR-Tools 9.15.6755 · 20 mantıksal CPU

## Örneklem uyarısı

Her grupta n < 100; n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**. Sonuçlar gürültü tabanı, ölçek veya üretim performansı iddiası taşımaz.

## Gruplar (kuantum / LNS / LNS+QAOA ayrı) — medyan / p95

| Grup | Çözücü | Koşu | NOT_SUPPORTED | NOT_APPLICABLE | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | VmPeak med (MiB) |
|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|
| A_core_med | adaptive_lns | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 0.180 | 0.185 | 0.067 | 50.0 | 98.9 |
| A_core_med | adaptive_lns_matched | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 0.166 | 0.168 | 0.054 | 50.1 | 97.8 |
| A_core_med | classical_heuristic | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 0.108 | 0.109 | 0.001 | 21.0 | 35.1 |
| A_core_med | cp_sat | 4 | 0 | 0 | {'OPTIMAL': 4} | {'NONE': 4} | 0.156 | 0.158 | 0.045 | 50.0 | 97.9 |
| A_core_med | lns_qaoa | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 2.114 | 2.254 | 1.971 | 84.3 | 331.3 |
| small_low | adaptive_lns_matched | 0 | 0 | 4 | - | - | NOT_MEASURED | NOT_MEASURED | NOT_MEASURED | NOT_MEASURED | NOT_MEASURED |
| small_low | classical_heuristic | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 0.102 | 0.107 | 0.000 | 21.0 | 35.1 |
| small_low | cp_sat | 4 | 0 | 0 | {'OPTIMAL': 4} | {'NONE': 4} | 0.154 | 0.154 | 0.043 | 49.7 | 97.8 |
| small_low | quantum_local | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 0.213 | 0.246 | 0.109 | 25.0 | 38.6 |

## Koşu bazlı ayrıntı (bütçe, adım, exit code)

| run_id | durum | amaç | adım(kullanılan/bütçe) | shot | qubit | exit | hata |
|---|---|---:|---|---:|---:|---|---|
| `ra_s2e_core_med_s42|lns_qaoa|r2` | FEASIBLE | 36.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_s2e_small_low_s101|quantum_local|r2` | FEASIBLE | 24.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 15 | 0 | NONE |
| `ra_s2e_small_low_s42|quantum_local|r1` | FEASIBLE | 12.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_s2e_core_med_s101|lns_qaoa|r1` | FEASIBLE | 49.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_s2e_small_low_s42|adaptive_lns_matched|r1` | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE/8 | NOT_APPLICABLE | NOT_APPLICABLE | NOT_MEASURED | NONE |
| `ra_s2e_small_low_s101|adaptive_lns_matched|r1` | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE/8 | NOT_APPLICABLE | NOT_APPLICABLE | NOT_MEASURED | NONE |
| `ra_s2e_small_low_s42|adaptive_lns_matched|r2` | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE/8 | NOT_APPLICABLE | NOT_APPLICABLE | NOT_MEASURED | NONE |
| `ra_s2e_small_low_s42|classical_heuristic|r2` | FEASIBLE | 6.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s101|adaptive_lns|r2` | FEASIBLE | 48.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_small_low_s101|classical_heuristic|r2` | FEASIBLE | 18.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_small_low_s42|classical_heuristic|r1` | FEASIBLE | 6.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s42|classical_heuristic|r1` | FEASIBLE | 36.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_small_low_s101|classical_heuristic|r1` | FEASIBLE | 18.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_small_low_s42|quantum_local|r2` | FEASIBLE | 12.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_s2e_core_med_s42|adaptive_lns_matched|r2` | FEASIBLE | 36.000 | 8/8 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s101|adaptive_lns_matched|r2` | FEASIBLE | 48.000 | 8/8 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_small_low_s101|adaptive_lns_matched|r2` | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE/8 | NOT_APPLICABLE | NOT_APPLICABLE | NOT_MEASURED | NONE |
| `ra_s2e_core_med_s42|lns_qaoa|r1` | FEASIBLE | 36.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_s2e_core_med_s101|adaptive_lns_matched|r1` | FEASIBLE | 48.000 | 8/8 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s101|classical_heuristic|r2` | FEASIBLE | 49.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s42|adaptive_lns|r2` | FEASIBLE | 36.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s42|classical_heuristic|r2` | FEASIBLE | 36.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s101|lns_qaoa|r2` | FEASIBLE | 49.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_s2e_core_med_s101|adaptive_lns|r1` | FEASIBLE | 48.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s42|adaptive_lns_matched|r1` | FEASIBLE | 36.000 | 8/8 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_small_low_s101|quantum_local|r1` | FEASIBLE | 24.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 15 | 0 | NONE |
| `ra_s2e_core_med_s101|classical_heuristic|r1` | FEASIBLE | 49.000 | NOT_MEASURED/2500 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_s2e_core_med_s42|adaptive_lns|r1` | FEASIBLE | 36.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |

## Aynı örnekte CP-SAT referansına göre amaç farkı (total_cost)

- Referans: AYNI örnekte kanıtlı CP-SAT OPTIMAL. Satır sayısı: 32.
- OPTIMAL iddia eden ama referanstan farklı koşu: **0**
- `adaptive_lns`: n=4, sıfır fark=4, azami fark=0.000
- `adaptive_lns_matched`: n=4, sıfır fark=4, azami fark=0.000
- `classical_heuristic`: n=8, sıfır fark=6, azami fark=1.000
- `lns_qaoa`: n=4, sıfır fark=2, azami fark=1.000
- `quantum_local`: n=4, sıfır fark=0, azami fark=6.000

## Tekrarlanabilirlik (durum + amaç, süre hariç)

- Karşılaştırılan çift: 16; özdeş: 16; farklı: 0

## Ölçüm kapsamı ve sınırlar

- Yalnız ölçülen sentetik küçük RA örnekleri için geçerlidir; üretim hazırlığı, ölçek garantisi veya kuantum avantajı iddiası yoktur.
- Kuantum yolları YEREL simülatördür (qiskit-aer, ideal statevector); gerçek QPU kullanılmadı.
- Bütçe türleri ayrıdır: cp_sat saniye; adaptive_lns / lns_qaoa komşuluk-değerlendirme adımı; kuantum shot. Süreç timeout'u çözücü bütçesi değildir.
- CP-SAT referansı yalnız AYNI örnek ve AYNI total_cost amacı için kullanılır; gruplar arası karşılaştırma yapılmaz.
- Çalıştırılmayan kombinasyonlar NOT_SUPPORTED (sınır dışı) veya NOT_APPLICABLE (anlamsız) olarak kaydedilir; ölçüm kanalları NOT_MEASURED.
- Bellek: çocuğun VmHWM (peak_rss_mb) ve VmPeak (peak_vm_mb); RLIMIT_AS çocukta uygulanır ve OPENBLAS/OMP_NUM_THREADS=1 zorunludur.
- Amaç alanı bağımsız doğrulayıcının yeniden hesapladığı total_cost'tur; LNS/kuantum FEASIBLE asla OPTIMAL sayılmaz.
- H4.2 hükmü (SUPPORTED / NOT SUPPORTED / INCONCLUSIVE) üretilmez.

- `wall_seconds` alt-süreç başlatma + içe aktarmayı içerir; yalnız çözücü süresi için `solve_seconds` bakın.
- `NOT_MEASURED`: kanal ölçülemedi. `NOT_APPLICABLE`: kombinasyon anlamsız (örn. n ≤ k için LNS) veya alan o çözücüye uygulanmaz. `NOT_SUPPORTED`: sınır dışı (örn. >16 qubit), çalıştırılmadı.
