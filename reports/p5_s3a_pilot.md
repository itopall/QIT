# P5/S3-a pilot raporu (Issue #166)

> Kuantum üstünlüğü/avantajı, üretime hazırlık veya ölçek iddiası YOKTUR. H4.2 hükmü üretilmez. Saniye, adım ve shot bütçeleri eşdeğer sayılmaz.

**Durum:** COMPLETED · **Preflight:** RUN

## Preflight (pilot öncesi)
- Koşu: 80 · tek worker · thread=1 · RLIMIT_AS 512 MiB fail-closed (probe: OK)
- Tahmini toplam süre (smoke ölçümünden): tipik 29.1 s · en kötü gözlenen 29.7 s · ihtiyatlı (×1.5) 44.6 s · sınır 120 s
- Zaman aşımı: koşu başı 30 s (üst sınır 120 s); yapısal en kötü durum 2400 s (yalnız her koşu zaman aşımına uğrarsa)
- Bellek: gözlenen maks VmPeak 331.4 MiB (< 512); boş bellek 9140 MiB
- Disk: tahmini 1.3 MiB; boş 14161 MiB
- Ortam: Linux-6.8.0-138-generic-x86_64-with-glibc2.35 · Python 3.10.12 · 20 CPU

## Matris
- Planlı koşu: 80 · denge/eşleştirme denetimi: OK
- Kol: {'A2_core': 32, 'B_quantum_small': 48} · çözücü: {'adaptive_lns_matched': 8, 'classical_heuristic': 24, 'cp_sat': 24, 'lns_qaoa': 8, 'quantum_local': 16}
- Katman: {'core_med': 32, 'small_high': 24, 'small_low': 24} · seed: {'42': 40, '101': 16, '20261104': 24} · tekrar: {'1': 20, '2': 20, '3': 20, '4': 20}
- Bütçe türü: {'seconds': 24, 'shots': 16, 'steps': 32, 'steps+shots': 8}

## 80 koşunun dağılımı (gerçekleşen)
- Gerçek toplam süre: 29.394 s
- Toplam kayıt: 80 · kol: {'A2_core': 32, 'B_quantum_small': 48}
- Çözücü: {'adaptive_lns_matched': 8, 'classical_heuristic': 24, 'cp_sat': 24, 'lns_qaoa': 8, 'quantum_local': 16}
- Durum: {'FEASIBLE': 56, 'OPTIMAL': 24} · error_class: {'NONE': 80} · exit code: {'0': 80}
- Desteklenmeyen/uygulanamaz koşu: 0

## Eşleştirme ve tekrarlanabilirlik
- Eşleştirme denetimi: OK (80 kayıt)
- LNS hizalama (matched ↔ lns_qaoa): 8/8 (başlangıç çözümü SHA + komşuluk dizisi SHA özdeş)
- Tekrarlanabilirlik (aynı örnek+çözücü, tekrarlar arası durum+amaç): 20/20 hücre özdeş

## Kaynak ve amaç istatistikleri (çözücü × katman; medyan / IQR / p95)
| Çözücü | Katman | Koşu | Wall s (med/IQR/p95) | CPU s (med) | VmHWM MiB (med/maks) | VmPeak MiB (maks) | Amaç (med/IQR/p95) |
|---|---|---|---|---|---|---|---|
| adaptive_lns_matched | core_med | 8 | 0.169/0.003/0.170 | 0.164 | 50.1/50.2 | 98.9 | 42.00/12.00/48.00 |
| classical_heuristic | core_med | 8 | 0.108/0.005/0.117 | 0.107 | 21.0/21.0 | 35.1 | 42.50/13.00/49.00 |
| classical_heuristic | small_high | 8 | 0.111/0.006/0.123 | 0.108 | 21.0/21.1 | 35.1 | 15.50/7.00/19.00 |
| classical_heuristic | small_low | 8 | 0.108/0.002/0.118 | 0.107 | 21.0/21.1 | 35.1 | 8.00/4.00/10.00 |
| cp_sat | core_med | 8 | 0.160/0.006/0.174 | 0.156 | 50.0/50.1 | 97.9 | 42.00/12.00/48.00 |
| cp_sat | small_high | 8 | 0.160/0.004/0.165 | 0.157 | 49.7/49.7 | 97.8 | 15.50/7.00/19.00 |
| cp_sat | small_low | 8 | 0.159/0.008/0.170 | 0.157 | 49.8/49.8 | 97.8 | 8.00/4.00/10.00 |
| lns_qaoa | core_med | 8 | 2.166/0.225/2.323 | 2.160 | 84.5/84.5 | 331.4 | 42.50/13.00/49.00 |
| quantum_local | small_high | 8 | 0.252/0.006/0.263 | 0.248 | 26.4/26.5 | 39.9 | 38.50/9.00/43.00 |
| quantum_local | small_low | 8 | 0.254/0.006/0.260 | 0.251 | 26.3/26.4 | 39.9 | 17.00/10.00/22.00 |

## CP-SAT'a göre eşleştirilmiş maliyet farkı (çözücü − CP-SAT; pozitif = daha kötü)
Örnek başına tekrar medyanı; küçük örneklem (çift sayısı <10) uyarılıdır.
| Çözücü | Çift | Medyan fark | IQR | p95 | CP-SAT'a eşit/iyi oranı | OPTIMAL kanıtlı çift | İşaret testi p |
|---|---|---|---|---|---|---|---|
| adaptive_lns_matched | 2 | 0.00 | 0.00 | 0.00 | 1.00 | 2 | — |
| classical_heuristic | 6 | 0.00 | 0.00 | 0.75 | 0.83 | 6 | 1.000 |
| lns_qaoa | 2 | 0.50 | 0.50 | 0.95 | 0.50 | 2 | 1.000 |
| quantum_local | 4 | 17.00 | 12.00 | 23.70 | 0.00 | 4 | 0.125 |

## Sınırlamalar
- 2 seed × 4 tekrar: boru hattı/eşleştirme pilotu; istatistiksel çıkarım için YETERSİZ (örneklem ≪ 10).
- `lns_qaoa` ile `adaptive_lns_matched` yalnız alt-çözücüde farklıdır (QAOA p=1/1024 shot yerel simülatör ↔ CP-SAT); bütçe türleri (adım+shot ↔ adım) eşdeğer değildir.
- `quantum_local` yalnız n=4 (≤16 qubit) kolunda; yerel simülasyondur, QPU değildir. Klasik kanıtla karıştırılmaz.
- `classical_heuristic` adım sayacı raporlamaz (`steps_executed=NOT_MEASURED`).
- CP-SAT OPTIMAL yalnız kanıtlanan örneklerde 'optimale uzaklık' sayılır; FEASIBLE asla OPTIMAL değildir.
- Kuantum üstünlüğü/avantajı, üretim hazırlığı veya ölçek garantisi iddiası yoktur.
