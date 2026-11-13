# QIT P5/S2-d: kaynak atama quantum_local / adaptive_lns / lns_qaoa alt-süreç duman benchmark

- Şema: `p5_s2.v1` · Issue #166 · problem ailesi `constrained_resource_allocation` · amaç `total_cost`
- Tekrar: 2 · seed [42, 101, 20261104] · sıra `order_seed=20261113` (sabit tohumlu karıştırma)
- Bütçeler (ayrı): CP-SAT 2.0 s · adaptive_lns 20 adım · lns_qaoa 8 adım · kuantum 1024 shot (≤ 1024)
- Sınırlar: süreç timeout 30.0 s (varsayılan 30.0, üst 120.0) · RLIMIT_AS istenen 512 MiB · iplik ortamı {'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}
- Toplam koşu kaydı: 32 · süre: 14.224 s
- Ortam: Linux 6.8.0-138-generic · Python 3.10.12 · OR-Tools 9.15.6755 · 20 mantıksal CPU

## Örneklem uyarısı

Her grupta n < 100; n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**. Sonuçlar gürültü tabanı, ölçek veya üretim performansı iddiası taşımaz.

## Gruplar (kuantum / LNS / LNS+QAOA ayrı) — medyan / p95

| Grup | Çözücü | Koşu | NOT_SUPPORTED | NOT_APPLICABLE | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | VmPeak med (MiB) |
|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|
| lns_n10 | adaptive_lns | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 0.191 | 0.203 | 0.070 | 50.0 | 98.3 |
| lns_n10 | cp_sat | 4 | 0 | 0 | {'OPTIMAL': 4} | {'NONE': 4} | 0.166 | 0.174 | 0.048 | 50.0 | 97.9 |
| lns_qaoa_n10 | cp_sat | 4 | 0 | 0 | {'OPTIMAL': 4} | {'NONE': 4} | 0.165 | 0.174 | 0.045 | 49.9 | 97.9 |
| lns_qaoa_n10 | lns_qaoa | 4 | 0 | 0 | {'FEASIBLE': 4} | {'NONE': 4} | 2.173 | 2.322 | 2.019 | 84.4 | 331.4 |
| quantum_n4 | cp_sat | 8 | 0 | 0 | {'OPTIMAL': 8} | {'NONE': 8} | 0.161 | 0.164 | 0.046 | 49.7 | 97.8 |
| quantum_n4 | quantum_local | 8 | 0 | 0 | {'FEASIBLE': 8} | {'NONE': 8} | 0.261 | 0.271 | 0.143 | 26.6 | 40.2 |

## Koşu bazlı ayrıntı (bütçe, adım, exit code)

| run_id | durum | amaç | adım(kullanılan/bütçe) | shot | qubit | exit | hata |
|---|---|---:|---|---:|---:|---|---|
| `ra_lns_n10_med_s42|adaptive_lns|r2` | FEASIBLE | 36.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_lns_n10_med_s101|adaptive_lns|r1` | FEASIBLE | 48.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_quantum_n4_low_s20261104|quantum_local|r1` | FEASIBLE | 22.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_quantum_n4_high_s20261104|quantum_local|r1` | FEASIBLE | 43.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_quantum_n4_low_s20261104|quantum_local|r2` | FEASIBLE | 22.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_quantum_n4_low_s42|quantum_local|r1` | FEASIBLE | 12.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_lns_n10_med_s42|adaptive_lns|r1` | FEASIBLE | 36.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_lns_qaoa_n10_med_s101|lns_qaoa|r1` | FEASIBLE | 49.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_lns_qaoa_n10_med_s42|lns_qaoa|r1` | FEASIBLE | 36.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_quantum_n4_high_s42|quantum_local|r1` | FEASIBLE | 34.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_lns_qaoa_n10_med_s101|lns_qaoa|r2` | FEASIBLE | 49.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_quantum_n4_high_s42|quantum_local|r2` | FEASIBLE | 34.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_lns_n10_med_s101|adaptive_lns|r2` | FEASIBLE | 48.000 | 20/20 | NOT_APPLICABLE | NOT_APPLICABLE | 0 | NONE |
| `ra_quantum_n4_low_s42|quantum_local|r2` | FEASIBLE | 12.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |
| `ra_lns_qaoa_n10_med_s42|lns_qaoa|r2` | FEASIBLE | 36.000 | 8/8 | 1024 | 16 | 0 | NONE |
| `ra_quantum_n4_high_s20261104|quantum_local|r2` | FEASIBLE | 43.000 | NOT_APPLICABLE/NOT_APPLICABLE | 1024 | 16 | 0 | NONE |

## Aynı örnekte CP-SAT referansına göre amaç farkı (total_cost)

- Referans: AYNI örnekte kanıtlı CP-SAT OPTIMAL. Satır sayısı: 32.
- OPTIMAL iddia eden ama referanstan farklı koşu: **0**
- `adaptive_lns`: n=4, sıfır fark=4, azami fark=0.000
- `lns_qaoa`: n=4, sıfır fark=2, azami fark=1.000
- `quantum_local`: n=8, sıfır fark=0, azami fark=24.000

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
