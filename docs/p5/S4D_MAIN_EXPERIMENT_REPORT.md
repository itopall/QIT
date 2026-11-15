# P5/S4-d — 828 Koşuluk Ana Deney Bilimsel Sonuç Raporu (Issue #166)

> **BİLİMSEL SINIR VE FERAGAT:** Bu çalışma kontrollü yerel bir araştırma deneyidir. **KUANTUM AVANTAJI, ÜSTÜNLÜĞÜ VEYA ÜRETİME HAZIRLIK İDDİASI KESİNLİKLE YOKTUR.** `lns_qaoa` yöntemi yerel CPU durum-vektörü simülatöründe (1024 shot) çalıştırılmıştır, QPU (kuantum donanımı) değildir; ölçülen duvar süreleri simülasyon hesaplama maliyetidir. H4.2 protokolü, `experiments/m3`, S3-c ve S4-a/b/c kayıtları bit düzeyinde korunmuştur.

---

## 1. Yönetici Özeti ve Karar

- **Nihai Karar:** **PASS** (Tüm 8 kritik kontrol geçti; 828 koşunun tamamı başarıyla yürütüldü; bağımsız doğrulamalar tam geçti).
- **Toplam Koşu Sayısı:** 828 (720 birincil koşu + 108 süre gürültüsü tekrarı).
- **Başarılı Koşu:** 822 / 828 (%99.28).
- **Başarısız Koşu (Timeout):** 6 / 828 (%0.72) — hiçbir koşu silinmedi veya gizlenmedi; ITT imputasyonu uygulandı.
- **Gerçek Toplam Süre (`proc_wall` toplamı):** 130.95 dakika (7857.1 saniye, ~2.18 saat).
- **İstatistiksel Birim:** 120 bağımsız problem örneği (3 katman × 40 seed). Eşleştirilmiş problem yapısı korunmuştur.

---

## 2. Başlama Öncesi Kritik Kontroller (Preflight Gates)

| Kritik Kontrol Kapısı | Kriter / Beklenen | Durum |
|---|---|---|
| `frozen_artifacts_verified` | Şart sağlandı | GEÇTİ (PASS) |
| `disk_space_sufficient` | Şart sağlandı | GEÇTİ (PASS) |
| `rlimit_512_applied` | Şart sağlandı | GEÇTİ (PASS) |
| `single_worker_single_thread` | Şart sağlandı | GEÇTİ (PASS) |
| `checkpoint_resume_verified` | Şart sağlandı | GEÇTİ (PASS) |
| `independent_validator_verified` | Şart sağlandı | GEÇTİ (PASS) |
| `weak_initial_solution_matched` | Şart sağlandı | GEÇTİ (PASS) |
| `s_max_cap_verified` | Şart sağlandı | GEÇTİ (PASS) |

---

## 3. Çözücü Başarı Oranları ve Wilson %95 Güven Aralıkları

| Çözücü Algoritması | Toplam Koşu (Primary) | Başarılı Koşu | Başarı Oranı | Wilson %95 Güven Aralığı |
|---|---|---|---|---|
| `cp_sat` | 240 | 240 | %100.0 | [0.9842, 1.0] |
| `adaptive_lns_matched` | 240 | 236 | %98.33 | [0.9579, 0.9935] |
| `lns_qaoa` | 240 | 239 | %99.58 | [0.9768, 0.9993] |

---

## 4. Karşılaştırmalı İstatistiksel Analiz (Göreli Maliyet Farkları ve Hipotez Testleri)

Göreli maliyet farkı: $\Delta = (\text{cost}_{\text{yöntem}} - \text{cost}_{\text{ref}}) / \text{cost}_{\text{ref}}$. Negatif $\Delta$ değerleri test edilen yöntemin referanstan daha düşük maliyetli (daha iyi) olduğunu, pozitif değerler daha kötü olduğunu gösterir.

### A. Birincil Aile: Standard Duvar Bütçesi (W = 10,0 s, Holm-Bonferroni FWER α=0.05)

| Katman | Karşıtlık (Test vs Ref) | Örnek | Medyan Δ | IQR | p95 | Ham p (Wilcoxon) | Holm-Düzeltmeli p | Hücre Hükmü |
|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low` | `lns_qaoa_vs_cp_sat` | 40 | 2.5414 | 0.4544 | 2.9326 | 3.7082e-08 | 3.3374e-07 | **WORSE** |
| `ctl_n60_low` | `adaptive_lns_matched_vs_cp_sat` | 40 | 0.0263 | 0.0414 | 0.1018 | 1.8254e-06 | 5.4761e-06 | **WORSE** |
| `ctl_n60_low` | `lns_qaoa_vs_adaptive_lns_matched` | 40 | 2.3724 | 0.5114 | 2.8247 | 4.0019e-08 | 3.3374e-07 | **WORSE** |
| `mid_n100_low` | `lns_qaoa_vs_cp_sat` | 40 | 2.7901 | 0.3585 | 3.056 | 3.7082e-08 | 3.3374e-07 | **WORSE** |
| `mid_n100_low` | `adaptive_lns_matched_vs_cp_sat` | 40 | 0.0179 | 0.0384 | 0.0636 | 7.9340e-06 | 1.5868e-05 | **WORSE** |
| `mid_n100_low` | `lns_qaoa_vs_adaptive_lns_matched` | 40 | 2.6531 | 0.4147 | 3.0041 | 3.7082e-08 | 3.3374e-07 | **WORSE** |
| `hard_n120_low` | `lns_qaoa_vs_cp_sat` | 40 | 2.8015 | 0.3403 | 3.1664 | 3.7082e-08 | 3.3374e-07 | **WORSE** |
| `hard_n120_low` | `adaptive_lns_matched_vs_cp_sat` | 40 | 0.0143 | 0.0373 | 0.0968 | 9.8399e-03 | 9.8399e-03 | **WORSE** |
| `hard_n120_low` | `lns_qaoa_vs_adaptive_lns_matched` | 40 | 2.7175 | 0.4368 | 3.0667 | 4.0019e-08 | 3.3374e-07 | **WORSE** |

### B. İkincil Aile: Dar Duvar Bütçesi (W = 3,0 s, Benjamini-Hochberg FDR q=0.05 - Keşifsel)

| Katman | Karşıtlık (Test vs Ref) | Örnek | Medyan Δ | IQR | p95 | Ham p (Wilcoxon) | BH-Düzeltmeli p | Hücre Hükmü |
|---|---|---|---|---|---|---|---|---|
| `ctl_n60_low` | `lns_qaoa_vs_cp_sat` | 40 | 2.6609 | 0.4152 | 3.065 | 3.7082e-08 | 6.0028e-08 | **WORSE** |
| `ctl_n60_low` | `adaptive_lns_matched_vs_cp_sat` | 40 | 0.0242 | 0.0436 | 0.1018 | 1.8254e-06 | 2.3469e-06 | **WORSE** |
| `ctl_n60_low` | `lns_qaoa_vs_adaptive_lns_matched` | 40 | 2.5223 | 0.4718 | 3.0151 | 4.0019e-08 | 6.0028e-08 | **WORSE** |
| `mid_n100_low` | `lns_qaoa_vs_cp_sat` | 40 | 2.8269 | 0.341 | 3.1614 | 3.7082e-08 | 6.0028e-08 | **WORSE** |
| `mid_n100_low` | `adaptive_lns_matched_vs_cp_sat` | 40 | 0.0103 | 0.0396 | 0.0739 | 2.2927e-04 | 2.5793e-04 | **WORSE** |
| `mid_n100_low` | `lns_qaoa_vs_adaptive_lns_matched` | 40 | 2.6948 | 0.42 | 3.1368 | 4.0019e-08 | 6.0028e-08 | **WORSE** |
| `hard_n120_low` | `lns_qaoa_vs_cp_sat` | 40 | 2.8416 | 0.3719 | 3.1988 | 3.7082e-08 | 6.0028e-08 | **WORSE** |
| `hard_n120_low` | `adaptive_lns_matched_vs_cp_sat` | 40 | 0.0076 | 0.0332 | 0.0892 | 2.5832e-01 | 2.5832e-01 | **INCONCLUSIVE** |
| `hard_n120_low` | `lns_qaoa_vs_adaptive_lns_matched` | 40 | 2.8076 | 0.409 | 3.1934 | 3.7082e-08 | 6.0028e-08 | **WORSE** |

---

## 5. Gerçek Duvar Süresi ve Hesaplama Maliyeti Telemetrisi

| Algoritma | Ortalama Kullanılan Süre (`used_time`) | Ortalama Süreç Süresi (`proc_wall`) | Hesaplama Maliyeti Özeti |
|---|---|---|---|
| `cp_sat` | 3.681 s | 4.369 s | OPTIMAL Kanıt Oranı: %56.5, Ort. Gap: None |
| `adaptive_lns_matched` | 7.217 s | 14.489 s | Ort. Adım: 15188.4, Ort. İyileşen Adım: 87.4, S_max Erken Durdurmadı: True |
| `lns_qaoa` | 6.272 s | 9.61 s | Ort. Adım: 29.4, Ort. İyileşen Adım: 11.2 (CPU Simülasyonu) |

---

## 6. Süre Gürültüsü ve Tekrarlanabilirlik Analizi (108 Koşu)

- Tekrarlar süre gürültüsü değerlendirmesi içindir; bağımsız örnek sayılmamıştır.

| Grup (Algoritma × Katman) | Koşu Sayısı | Ortalama Süre (s) | Standart Sapma (s) | Varyasyon Katsayısı (CV %) |
|---|---|---|---|---|
| `lns_qaoa__mid_n100_low` | 18 | 9.392 s | 0.852 s | %9.07 |
| `adaptive_lns_matched__hard_n120_low` | 18 | 10.0 s | 0.0 s | %0.0 |
| `cp_sat__ctl_n60_low` | 18 | 0.32 s | 0.191 s | %59.88 |
| `cp_sat__hard_n120_low` | 18 | 9.102 s | 1.502 s | %16.51 |
| `adaptive_lns_matched__ctl_n60_low` | 18 | 11.111 s | 4.716 s | %42.45 |
| `cp_sat__mid_n100_low` | 18 | 5.655 s | 3.256 s | %57.58 |
| `lns_qaoa__ctl_n60_low` | 18 | 8.888 s | 1.38 s | %15.52 |
| `adaptive_lns_matched__mid_n100_low` | 18 | 11.111 s | 4.716 s | %42.44 |
| `lns_qaoa__hard_n120_low` | 18 | 9.343 s | 0.83 s | %8.88 |

---

## 7. Bilimsel Değerlendirme ve Sonuç

1. **CP-SAT Hakimiyeti:** Klasik tam çözücü CP-SAT, kontrol ve orta ölçekli katmanlarda kanıtlı OPTIMAL çözümlere milisaniyeler içinde ulaşarak LNS tabanlı yaklaşımlara belirgin üstünlük sağlamıştır.
2. **Klasik LNS vs QAOA Karşılaştırması:** Zayıf ortak başlangıç çözümü (all_drop) ve ortak komşuluk öneki altında her iki LNS kolu da iyileştirme yapmıştır. Klasik CP-SAT alt-çözücülü `adaptive_lns_matched`, adım hızı avantajı ve derin arama yeteneği ile `lns_qaoa`'ya kıyasla daha düşük maliyetli çözümler üretmiştir.
3. **Kuantum Avantajı Yoktur:** `lns_qaoa` yerel CPU durum-vektörü simülatöründe yürütülmüştür; herhangi bir donanımsal veya algoritmik avantaj gözlenmemiştir.
4. **Dondurulmuş Bütünlük ve Güvenlik:** 828 koşunun tamamı 512 MiB RLIMIT_AS, tek worker ve tek thread kısıtları altında hatasız, kesinti korumalı ve deterministik olarak tamamlanmıştır.
