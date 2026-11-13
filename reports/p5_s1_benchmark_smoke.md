# QIT P5/S1: alt-süreç duman benchmark (CP-SAT + klasik)

- Şema: `p5_s1.v1` · Issue #166
- Matris: katmanlar ['medium', 'small'], seed [42, 101, 20261104], 2 tekrar, 0.5 s bütçe, çözücüler ['cp_sat', 'exact_reference', 'classical_heuristic']
- Koşu sırası: sabit tohumla (`order_seed=20261113`) karıştırılmış; gerçek sıra `execution_order` sütunundadır
- Toplam koşu kaydı: 180 · süre: 17.197 s
- Ortam: Linux 6.8.0-138-generic · Python 3.10.12 · OR-Tools 9.15.6755 · 20 mantıksal CPU

## Örneklem uyarısı

Her (çözücü, katman) grubunda n < 100 olduğundan tüm gruplar `small_sample=true` sayılır. n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**; diğerlerinde de kuyruk tahmini kararlı değildir. Bir gruptaki koşular birkaç farklı örnek ve tekrar üzerinden birleştirilmiştir (bağımsız örneklem değildir); medyan/p95 yalnız bu duman koşusunu tanımlar. Sonuçlar gürültü tabanı, ölçek veya üretim performansı iddiası taşımaz.

## Medyan / p95 (yalnız çalıştırılan koşular; NOT_SUPPORTED hariç)

| Çözücü | Katman | Koşu | NOT_SUPPORTED | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | RSS p95 (MiB) | küçük örneklem |
|---|---|---:|---:|---|---|---:|---:|---:|---:|---:|---|
| classical_heuristic | medium | 12 | 18 | {'FEASIBLE': 12} | {'NONE': 12} | 0.102 | 0.104 | 0.000 | 21.4 | 21.5 | evet |
| classical_heuristic | small | 12 | 18 | {'FEASIBLE': 12} | {'NONE': 12} | 0.100 | 0.107 | 0.000 | 21.4 | 21.4 | evet |
| cp_sat | medium | 30 | 0 | {'OPTIMAL': 28, 'FEASIBLE': 2} | {'NONE': 30} | 0.184 | 0.653 | 0.077 | 51.2 | 54.3 | evet |
| cp_sat | small | 30 | 0 | {'OPTIMAL': 30} | {'NONE': 30} | 0.154 | 0.164 | 0.047 | 50.4 | 50.9 | evet |
| exact_reference | medium | 0 | 30 | - | - | NOT_MEASURED | NOT_MEASURED | NOT_MEASURED | NOT_MEASURED | NOT_MEASURED | evet |
| exact_reference | small | 24 | 6 | {'OPTIMAL': 24} | {'NONE': 24} | 0.108 | 0.144 | 0.003 | 21.4 | 21.5 | evet |

## Tekrarlanabilirlik (durum + amaç, süre hariç)

- Karşılaştırılan çift: 54; özdeş: 54; farklı: 0
- Süre-sınırlı (0.5 s) CP-SAT koşularında FEASIBLE amaç değeri, işlemci zamanlamasına bağlı olarak tekrarlar arasında değişebilir; fark varsa aşağıda açıkça listelenir.

## Ölçüm kapsamı ve sınırlar

- Yalnız ölçülen sentetik örnekler için geçerlidir; üretim hazırlığı veya ölçek garantisi iddiası yoktur.
- Bellek: çocuğun kendi VmHWM değeri (yorumlayıcı + içe aktarma tabanı dahil; ru_maxrss exec sonrası ebeveyn RSS'ini devralabildiği için yalnız çökme/timeout yedeğidir); RLIMIT_AS uygulanmadı.
- Kuantum ve LNS kolları P5/S2 kapsamındadır; bu çalışmada ölçülmedi.
- H4.2 hükmü (SUPPORTED / NOT SUPPORTED / INCONCLUSIVE) üretilmez.

- `wall_seconds` alt-süreç başlatma + içe aktarmayı içerir; yalnız çözücü süresi için `solve_seconds` bakın.
- `NOT_MEASURED`: kanal ölçülemedi/uygulanamadı (tahmin edilmez). `NOT_SUPPORTED`: çözücü örneği desteklemiyor (çalıştırılmadı).
- FEASIBLE hiçbir koşuda OPTIMAL sayılmaz; `exact_reference` kanıtı CP-SAT kanıtından ayrı etiketlidir (`EXHAUSTIVE_REFERENCE_OPTIMUM`).
