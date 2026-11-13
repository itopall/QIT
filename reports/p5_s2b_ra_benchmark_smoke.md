# QIT P5/S2-b: kaynak atama alt-süreç duman benchmark (CP-SAT + klasik)

- Şema: `p5_s2.v1` · Issue #166 · problem ailesi `constrained_resource_allocation` · amaç `total_cost`
- Matris: katmanlar ['small'], seed [42, 101, 20261104], 6 örnek, 2 tekrar, cp_sat bütçesi 0.5 s, çözücüler ['cp_sat', 'classical_heuristic', 'exact_reference']
- Koşu sırası: sabit tohumla (`order_seed=20261113`) karıştırılmış; gerçek sıra `execution_order` sütunundadır
- Toplam koşu kaydı: 36 · süre: 4.213 s
- Ortam: Linux 6.8.0-138-generic · Python 3.10.12 · OR-Tools 9.15.6755 · 20 mantıksal CPU

## Örneklem uyarısı

Her grupta n < 100; n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**. Bir gruptaki koşular farklı örnek ve tekrarlardan birleştirilmiştir (bağımsız örneklem değil). Sonuçlar gürültü tabanı, ölçek veya üretim performansı iddiası taşımaz.

## Medyan / p95 (NOT_SUPPORTED hariç)

| Çözücü | Katman | Koşu | NOT_SUPPORTED | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | VmPeak med (MiB) |
|---|---|---:|---:|---|---|---:|---:|---:|---:|---:|
| classical_heuristic | small | 12 | 0 | {'FEASIBLE': 12} | {'NONE': 12} | 0.103 | 0.109 | 0.000 | 21.2 | 35.3 |
| cp_sat | small | 12 | 0 | {'OPTIMAL': 12} | {'NONE': 12} | 0.149 | 0.149 | 0.043 | 49.6 | 97.7 |
| exact_reference | small | 12 | 0 | {'OPTIMAL': 12} | {'NONE': 12} | 0.102 | 0.108 | 0.002 | 21.2 | 35.3 |

## Referansa göre amaç farkı (total_cost)

- Referans: örnek başına kanıtlı OPTIMAL (exact_reference, yoksa CP-SAT). Satır sayısı: 36.
- OPTIMAL iddia eden ama referanstan farklı koşu: **0**
- `classical_heuristic`: n=12, sıfır fark=12, azami fark=0.000
- `cp_sat`: n=12, sıfır fark=12, azami fark=0.000
- `exact_reference`: n=12, sıfır fark=12, azami fark=0.000

## Tekrarlanabilirlik (durum + amaç, süre hariç)

- Karşılaştırılan çift: 18; özdeş: 18; farklı: 0

## Ölçüm kapsamı ve sınırlar

- Yalnız ölçülen sentetik küçük RA örnekleri için geçerlidir; üretim hazırlığı veya ölçek garantisi iddiası yoktur.
- Bütçe türleri ayrıdır: cp_sat saniye (time_limit); classical_heuristic adım (yeniden başlatma × yineleme); exact_reference bütçesiz.
- Bellek: çocuğun kendi VmHWM (peak_rss_mb) ve VmPeak (peak_vm_mb, sanal adres); RLIMIT_AS uygulanmadı.
- LNS ve quantum_local bu çalışmada ÇALIŞTIRILMADI (sonraki S2 adımları); QPU kullanılmaz.
- Amaç alanı bağımsız doğrulayıcının yeniden hesapladığı total_cost'tur; FEASIBLE asla OPTIMAL sayılmaz.
- H4.2 hükmü (SUPPORTED / NOT SUPPORTED / INCONCLUSIVE) üretilmez.

- `wall_seconds` alt-süreç başlatma + içe aktarmayı içerir; yalnız çözücü süresi için `solve_seconds` bakın.
- `NOT_MEASURED`: kanal ölçülemedi (tahmin edilmez). `NOT_APPLICABLE`: alan o çözücü için anlamsız (örn. sezgisel için saniye bütçesi). `NOT_SUPPORTED`: örnek desteklenmiyor, çalıştırılmadı.
