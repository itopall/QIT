# P5/S2-e deney tasarımı ve ön doğrulama (Issue #166)

> Kuantum avantajı, üretime hazırlık veya ölçek iddiası YOKTUR. H4.2 hükmü üretilmez.

## Manifest
- SHA-256: `f4d0b9d1e83c61b9a19180752cc339ded9da6e7beaec70f41e4e6743a103c0c3`
- Tekrar ≥ 5, seed: [42, 101, 20261104], planlı koşu (C hariç): 720

| Kol | Durum | Hücre | Koşu |
|---|---|---|---|
| A_core | PLANNED_HEAVY | 72 | 360 |
| A2_matched_lns | PLANNED_HEAVY | 54 | 270 |
| B_quantum_small | PLANNED_SMALL | 18 | 90 |
| C_walltime | PROPOSED_NOT_RUN | 18 | 90 |

Ağır koşu kaba tahmini: ≈0.94 saat sıralı, 1 çekirdek/koşu (tahmin; ölçülmedi).

## Ön doğrulama
- Süre: 12.74 s (tavan 110.0 s, tavan içinde: True)
- Atlanan: yok

### Karşılaştırılabilirlik denetimi
| Seviye | Kod | Bulgu |
|---|---|---|
| OK | SAME_INSTANCE_CONTENT | S2-d'de farklı grup kimlikli örnekler aynı (n, band, seed) içeriğini üretir; S2-e tek ortak instance_id kullanır. |
| OK | SAME_INITIAL_SOLUTION | adaptive_lns, adaptive_lns_matched ve lns_qaoa aynı deterministik classical_heuristic başlangıç çözümünü kullanır (başlangıç amacı 49.0). |
| WARN | POLICY_MISMATCH | S2-d varsayılanında komşuluk politikası farklı: adaptive_lns=cross_resource_diverse, lns_qaoa=high_cost_priority → doğrudan kıyas karıştırıcı; A2 kolunda adaptive_lns_matched ile giderildi. |
| WARN | STEP_BUDGET_MISMATCH | S2-d varsayılan adım bütçesi farklı: adaptive_lns=20, lns_qaoa=8; A2 kolunda her ikisi 8. |
| WARN | SUBSOLVER_DIFFERS | Alt-çözücü bilerek farklıdır (CP-SAT vs QAOA p=1); duvar-saati ve shot bütçesi eşdeğer değildir → C kolu ayrı. |
| OK | MATCHED_ARM_ALIGNED | adaptive_lns_matched ile lns_qaoa aynı politika/k/adım ile koştu; başlangıç amacı özdeş. |

### CP-SAT'a göre eşleştirilmiş maliyet farkı (pozitif = daha kötü)
| Çözücü | Çift | Medyan fark | IQR | Eşleşme oranı | İşaret testi p |
|---|---|---|---|---|---|
| adaptive_lns | 2 | 0.0 | 0.0 | 1.0 | None |
| lns_qaoa | 2 | 0.5 | 0.5 | 0.5 | 1.0 |
| quantum_local | 2 | 14.0 | 8.0 | 0.0 | 0.5 |

### Sınırlamalar
- Tekrar=2 ve 2 seed: yalnız boru hattı/karşılaştırılabilirlik doğrulaması; istatistiksel çıkarım için YETERSİZ.
- classical_heuristic süreç içinde (izole değil) ölçüldü; ağır koşuda alt-süreç + RLIMIT_AS altında koşacak.
- adaptive_lns_matched ve hizalama denetimi süreç içi; RLIMIT_AS altında ölçülmedi.
- Kuantum avantajı, üretim hazırlığı veya ölçek iddiası yoktur; H4.2 hükmü üretilmez.
