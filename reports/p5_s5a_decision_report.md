# P5/S5-a Bilimsel Karar Raporu Özeti

- **Yetkili Doküman:** [`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md)
- **JSON Kanıtı:** [`reports/p5_s5a_decision_report.json`](p5_s5a_decision_report.json)
- **İlişkili Kayıtlar:** Issue #166 (OPEN), Issue #66 (OPEN)

## 1. Nihai Karar Özeti

| Kullanım Amacı | OR-Tools CP-SAT | Adaptive LNS (Matched) | CPU Statevector QAOA (`lns_qaoa`) |
|---|---|---|---|
| **Üretim Çizelgeleme Çekirdeği** | **GO** (Varsayılan Üretim Motoru) | **CONDITIONAL_GO** (Büyük Ölçek / Fallback) | **NO_GO** (Üretime Uygun Değil) |
| **Kontrollü Yerel Pilot** | **GO** (Doğrulanmış Motor) | **GO** (Hızlı Sezgisel Motor) | **NO_GO** (Pilot Kapsamı Dışı) |
| **Kontrollü Yerel Ar-Ge / Kıyaslama** | **GO** (Zemin Gerçeği Referansı) | **GO** (Klasik Sezgisel Referans) | **CONDITIONAL_GO** (Yalnızca Yerel Ar-Ge) |

## 2. Doğrulanan Temel Sayısal Bulgular

1. **828/828 Başarı ve 0 Timeout:** S4-h ana deneyinde 828 koşunun 828'i de başarıyla sonuçlanmış (%100 VALID), S4-d'deki 6 timeout sıfırlanmıştır.
2. **Çözüm Kalitesi:** CP-SAT koşularının %55.07'sinde küresel model optimumunu kanıtlamıştır (`OPTIMAL`). Adaptive LNS CP-SAT'a %1.01–%2.42 yakınlık sağlamıştır. QAOA maliyeti CP-SAT'a kıyasla +%253.93 ile +%284.58 daha kötüdür ($p_{\text{adj}} < 10^{-6}$).
3. **Süre ve Bütçe Tasarrufu:** Toplam alt-süreç süresi S4-d'deki 7,857.1 saniyeden 5,699.0 saniyeye inerek 2,158.2 saniye (%27.5) net tasarruf sağlamıştır. Gerçek oturum süresi (5,716s) ile tahmin (5,670s) arasındaki sapma yalnızca +%0.80'dir.
4. **Hesaplama Asimetrisi:** 10s bütçede Adaptive LNS ortalama 6,744.8 adım atarken (0.5 ms/adım), CPU durum-vektörü simülasyonu çalıştıran QAOA ortalama 23.0 adım atabilmiştir (250–800 ms/adım).
5. **Süre Koruması ve Sınırlar:** S4-j..m koruması durağan yerel testlerde bütçe aşımını +0.0000s'ye indirmiştir. Ancak 10x ani CPU yavaşlamasında (+0.2435s), karmaşıklık sıçramasında (+0.0531s) ve 16 qubit warmup adımında (0.68s) bütçe aşım riski deterministik olarak kanıtlanmıştır.

## 3. Bilimsel Kapsam ve Feragat

Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı kesinlikle yoktur. İncelenen `lns_qaoa` yöntemi yerel CPU üzerinde çalışan klasik durum-vektörü simülatörüdür.
