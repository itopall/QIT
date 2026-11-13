# P5/S2-e — Eşleştirilmiş deney planı (Issue #166)

Kapsam: yalnız **tasarım + ≤2 dk ön doğrulama**. S2-d altyapısı, üretim çözücüleri, H4.2 ve `experiments/m3` değişmedi. Kuantum avantajı / üretime hazırlık / ölçek iddiası yoktur.

## Karşılaştırma matrisi (aynı `constrained_resource_allocation` örnekleri)
Örnek kimliği tüm kollarda ortaktır: `ra_s2e_<katman>_s<seed>`. Seed: 42, 101, 20261104. Tekrar ≥5. Her koşu ayrı alt-süreç, `RLIMIT_AS`=512 MiB (uygulanamazsa çözücü başlatılmaz), sıra seed'li karıştırma.

| Kol | Çözücüler | Katmanlar | Durum |
|---|---|---|---|
| A_core | cp_sat, classical_heuristic, adaptive_lns, lns_qaoa (S2-d varsayılan bütçeleri) | n=10 LOW/MED/HIGH; n=14 MED/HIGH; n=20 MED | planlı, ağır |
| A2_matched_lns | cp_sat, adaptive_lns_matched, lns_qaoa — aynı başlangıç, politika (`high_cost_priority`), k=4, 8 adım | A ile aynı | planlı, ağır |
| B_quantum_small | cp_sat, classical_heuristic, quantum_local (≤16 qubit, 1024 shot) | n=4 LOW/HIGH | planlı, küçük |
| C_walltime | cp_sat, adaptive_lns, lns_qaoa — eşit duvar-saati (örn. 10 s) | core_med/high | **yalnız öneri, çalıştırılmadı** |

n=4 MED üreteçte kalibre edilemez; quantum_local n≥10'da >16 qubit olduğu için yalnız B kolundadır.

## Bütçeler (eşdeğer DEĞİL)
saniye (cp_sat 2 s), adım (heuristic 5×500; adaptive_lns 20; matched/lns_qaoa 8), shot (1024), bellek (512 MiB), süreç timeout (30 s, ≤120 s). Çevrim yapılmaz; duvar-saati eşitliği yalnız C kolunda.

## İstatistik
Çözücü×katman: medyan, IQR, p95 (wall ve amaç), başarı oranı (OPTIMAL/FEASIBLE ∧ VALID). Eşleştirilmiş maliyet farkı = çözücü − CP-SAT, örnek başına (tekrarların medyanı); medyan/IQR, CP-SAT'a eşit-veya-iyi oranı, tam işaret testi, bootstrap %95 GA. FEASIBLE asla OPTIMAL sayılmaz; "optimale uzaklık" yalnız CP-SAT'ın OPTIMAL kanıtladığı örneklerde.

## Karşılaştırılabilirlik bulguları (denetlendi)
- OK: aynı (n, band, seed) içeriği; başlangıç çözümü üç LNS yolunda aynı deterministik `classical_heuristic` çıktısı (ön doğrulamada özdeş).
- **WARN:** S2-d varsayılanında adaptive_lns (`cross_resource_diverse`, 20 adım) ile lns_qaoa (`high_cost_priority`, 8 adım) politika ve adım bakımından **farklı** → doğrudan kıyas karıştırıcı; A2 kolu eklendi (alt-çözücü tek fark).
- S2-d'de grup adı örnek kimliğine giriyordu; S2-e ortak kimlik kullanır.

## Ağır koşu için gerekli adımlar
S2-d işçisi `classical_heuristic` ve `adaptive_lns_matched` çalıştırmaz (ön doğrulamada süreç içi ölçüldü). Ağır koşu öncesi ayrı küçük PR: işçiye bu iki çözücü + politika parametresi (geriye uyumlu varsayılan) eklenmeli.

## Kaba kaynak tahmini (ölçülmedi)
720 koşu, sıralı ≈1 saat, 1 çekirdek/koşu, VmPeak ≤≈331 MiB, disk <5 MiB. Paralel koşu wall-time ölçümünü bozar. Tahmin; ağır katmanlar ×2 varsayımıdır.
