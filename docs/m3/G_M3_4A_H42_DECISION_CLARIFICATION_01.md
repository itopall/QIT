# Milestone M3 — Gate G-M3-4A Clarification & Boundary Guidance Note (Rev 1.0)
## Forward-Looking Decision Matrix & Edge-Case Clarification for Hypothesis H4.2

**Document Type:** Forward-Looking Interpretative Guidance and Decision Boundary Clarification  
**Status:** `PROPOSED / AWAITING_HUMAN_APPROVAL` (Öneri / İnsan Operatör Onayı Bekliyor)  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE` (Post-Freeze Clarification)  
**Related GitHub Issues:** [#28](https://github.com/itopall/QIT/issues/28), [#29](https://github.com/itopall/QIT/issues/29), [#30](https://github.com/itopall/QIT/issues/30), [#31](https://github.com/itopall/QIT/pull/31), [#32](https://github.com/itopall/QIT/issues/32)  
**Task ID:** `TASK_M3_G4A_PR31_REWORK_01`  
**Author/Target Agent:** `antigravity`  
**Cryptographic Immutability Confirmation:**  
- **Canonical Frozen Protocol:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)  
  - SHA-256: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` (**UNMODIFIED / BIT-LEVEL FROZEN**)
- **Historical Freeze Record:** [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](G_M3_4A_FREEZE_RECORD.md)  
  - SHA-256: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8` (**UNMODIFIED / BIT-LEVEL FROZEN**)

---

## 1. Amaç ve Bilimsel Gerekçe

Bu kılavuz notu, Milestone M3 Gate G-M3-4A kapsamında kriptografik olarak dondurulan Track 4 Rekabetçi Kıyaslama Protokolü'nde yer alan **Hipotez H4.2 (Enrichment-to-Practical Advantage Translation)** karar kurallarının sınır koşullarını (boundary conditions, edge cases) ve olası istatistiksel belirsizliklerini ileriye dönük (forward-looking) olarak aydınlatmak amacıyla hazırlanmıştır.

### Ön-Kayıt (Pre-Registration) İlkesi
Bilimsel araştırmalarda hipotez testi kuralları veri toplanmadan önce netleştirilmelidir. Veri toplandıktan veya benchmark yürütüldükten sonra karar sınırlarını belirlemek (post-hoc rationalization, p-hacking) sonuçların tarafsızlığını zedeler. Dondurulmuş protokol metninin (`TRACK4_COMPARISON_PROTOCOL.md`) SHA-256 özeti bit düzeyinde değişmezdir. Bu nedenle işbu belge:
1. Orijinal dondurulmuş metni, onay tarihini veya dondurma SHA özetlerini geriye dönük **kesinlikle değiştirmez**.
2. Karar kuralındaki matematiksel boşlukları ve sınır durumları açıkça tanımlar.
3. Çözüm için önerilen normatif kuralları **`PROPOSED / AWAITING_HUMAN_APPROVAL`** (Öneri / İnsan Onayı Bekliyor) statüsünde tanımlar ve insan operatörün onayına sunar.

---

## 2. Dondurulmuş H4.2 Ön-Kayıt Metni

Dondurulan normatif protokolün (§8.2 ve §8.3.2) H4.2 ile ilgili hükümleri şunlardır:

- **Önerme (Proposition):**  
  > *The probability enrichment observed in Task 31D ($\Delta P_F > 0$) does not translate into practical expected cost superiority ($\mathbb{E}[C_{\text{success}}]$) over classical heuristics (Greedy or Randomized Search) once decoding ($C_5$), verification, and batch retries ($C_6$) are included.*
- **Dondurulmuş Karar Kuralları (Frozen Decision Rules):**
  - **SUPPORTED:** $\mathbb{E}[C_{\text{success}}](\text{QAOA}) > \mathbb{E}[C_{\text{success}}](\text{Classical})$ across $\ge 80\%$ (at least 26/32) of fixtures where all cost components are empirically measured.
  - **NOT SUPPORTED:** QAOA achieves lower expected cost than classical heuristics on $> 20\%$ of fixtures under complete empirical telemetry.
  - **INCONCLUSIVE (Mandatory Telemetry Rule):** If quantum sampling, decoding, or execution times are missing or labeled `NOT_MEASURED`, the outcome must evaluate strictly to **`INCONCLUSIVE`**. Inferring algorithmic superiority or inferiority from unmeasured channels is prohibited.

---

## 3. Tespit Edilen Boşluklar ve Sınır Durum Analizi (Boundary Gaps & Edge Cases)

Mevcut dondurulmuş metin analiz edildiğinde aşağıdaki metodolojik boşluklar ve belirsizlikler tespit edilmiştir:

### 3.1 Eşitlik Durumu (Ties / Exact Numeric Equivalence)
- **Sorun:** Karar kuralında SUPPORTED için kesin büyüklük ($\mathbb{E}[C_{\text{QAOA}}] > \mathbb{E}[C_{\text{Classical}}]$), NOT SUPPORTED için ise QAOA'nın daha düşük maliyetli olması ($\mathbb{E}[C_{\text{QAOA}}] < \mathbb{E}[C_{\text{Classical}}]$) tanımlanmıştır.
- **Boşluk:** İki algoritmanın beklenen maliyeti birbirine eşit çıkarsa ($\mathbb{E}[C_{\text{QAOA}}] = \mathbb{E}[C_{\text{Classical}}]$) veya ölçüm hassasiyeti / jitter gürültüsü içinde ayırt edilemezse, bu durum ne SUPPORTED şartını ne de NOT SUPPORTED şartını sağlar. Eşitliklerin nasıl sınıflandırılacağı dondurulmuş metinde tanımsızdır.

### 3.2 İki Eşik Arasındaki Gri Bölge (Indeterminate Region: %20 ile %80 Arası)
- **Sorun:** 32 fikstür üzerinden:
  - Klasik üstünlüğü: $\ge 26/32$ (%81.25, $\ge 80\%$) $\implies$ SUPPORTED.
  - QAOA üstünlüğü: $> 6.4/32$ ($\ge 7/32$, $> 20\%$) $\implies$ NOT SUPPORTED.
- **Boşluk:** Sonuçların bu iki eşiğin ortasında kalması mümkündür:
  - *Örnek Senaryo:* Klasik 25 fikstürde (%78.125), QAOA 6 fikstürde (%18.75) üstünlük sağlamış, 1 fikstürde ise eşitlik oluşmuş olsun.
  - Bu durumda Klasik $\ge 80\%$ şartını sağlayamadığı için **SUPPORTED değildir**; QAOA da $> 20\%$ şartını sağlayamadığı için **NOT SUPPORTED değildir**.
  - Orijinal protokol bu gri bölgede nihai sonucun ne olacağını (`INCONCLUSIVE`, `SPLIT_RESULT` vb.) açıkça belirtmemiştir.

### 3.3 Değerlendirilebilir Fikstür Sayısının 32'den Az Olması ($N_{\text{eval}} < 32$)
- **Sorun:** Orijinal metinde "$\ge 80\%$ (at least 26/32)" ifadesi yer almaktadır.
- **Boşluk:** Donanım hataları, ağ kesintisi, telemetri eksikliği veya UNSAT fikstürler nedeniyle tam telemetriye sahip fikstür sayısı $N_{\text{eval}} < 32$ olursa:
  - Oran mı (%80) yoksa mutlak sayı mı (at least 26) esas alınacaktır? Örneğin $N_{\text{eval}} = 20$ ise, %80 oranı 16 fikstüre karşılık gelirken, mutlak 26 koşulunun sağlanması imkânsız hale gelir.
  - Ayrıca $N_{\text{eval}}$ çok küçük olduğunda (ör. $N_{\text{eval}} \le 10$) istatistiksel temsil gücü çöker. Asgari değerlendirilebilir fikstür tabanı ($N_{\min}$) tanımlanmamıştır.

### 3.4 Tanımsız ve Sonsuz Maliyetler ($P_F = 0$, `null` / `UNDEFINED`)
- **Sorun:** Protokol Tablo 3 satır 222 uyarınca, hiçbir geçerli çözüm bulunamazsa ($P_F = 0$) veya problem UNSAT ise $\mathbb{E}[C_{\text{success}}]$ değeri `UNDEFINED` / `null` / $\infty$ olarak kaydedilir.
- **Boşluk:**
  - Eğer QAOA bir fikstürde $P_F = 0$ verip klasik sezgisel geçerli bir çözüm bulursa, $\mathbb{E}[C_{\text{QAOA}}] = \infty > \mathbb{E}[C_{\text{Classical}}]$ sayılarak Klasik üstünlüğü kabul edilecek midir?
  - Eğer her iki algoritma da $P_F = 0$ verirse bu bir eşitlik mi yoksa değerlendirme dışı (inconclusive fixture) bir durum mudur?

### 3.5 Kısmi / Eksik Telemetri Kuralının Kapsamı
- **Sorun:** Dondurulmuş kural "where all cost components are empirically measured" demekte ve eksik telemetride `INCONCLUSIVE` zorunluluğu getirmektedir.
- **Boşluk:** 32 fikstürün örneğin 30'unda tam telemetri varken 2 fikstürde quantum telemetrisi eksik kalırsa:
  - Yalnızca o 2 fikstür mü değerlendirme dışı bırakılır, yoksa eksik telemetri nedeniyle tüm H4.2 hipotezi mi `INCONCLUSIVE` değerlendirilir?

### 3.6 Klasik Sezgisel Seçimi (Greedy vs. Randomized Search)
- **Sorun:** Önerme metninde *"over classical heuristics (Greedy or Randomized Search)"* ifadesi yer almaktadır.
- **Boşluk:**
  - QAOA'nın maliyeti her iki klasik sezgiselden de mi büyük olmalıdır ($\mathbb{E}[C_{\text{QAOA}}] > \max(\mathbb{E}[C_{\text{Greedy}}], \mathbb{E}[C_{\text{Randomized}}])$)?
  - Yoksa fikstür bazındaki en rekabetçi klasik sezgisel baseline ($\min(\mathbb{E}[C_{\text{Greedy}}], \mathbb{E}[C_{\text{Randomized}}])$) mı referans alınacaktır?

---

## 4. Önerilen İleriye Dönük Karar Matrisi (Decision Matrix)

Aşağıdaki karar matrisi, dondurulmuş protokol kuralları çerçevesinde yukarıdaki sınır durumlar için bilimsel olarak tutarlı ve fail-closed sınıflandırma kurallarını tanımlar.

| Durum Kimliği | Değerlendirilebilir Fikstür Sayısı ($N_{\text{eval}}$) | Klasik Üstünlük ($N_{\text{classical}} / N_{\text{eval}}$) | QAOA Üstünlük ($N_{\text{qaoa}} / N_{\text{eval}}$) | Eşitlik / Tanımsız ($N_{\text{tie}} + N_{\text{undef}}$) | Hipotez H4.2 Nihai Kararı | Gerekçe ve Bilimsel Kural |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **D1: Net Klasik Hakimiyet** | $N_{\text{eval}} = 32$ | $\ge 26$ ($\ge 81.25\%$) | $\le 6$ ($\le 18.75\%$) | Herhangi | **`SUPPORTED`** | Dondurulmuş ön-kayıt şartı tam sağlanır ($\ge 80\%$, en az 26/32). |
| **D2: Net Kuantum Avantajı** | $N_{\text{eval}} = 32$ | Herhangi | $\ge 7$ ($> 20\%$) | Herhangi | **`NOT_SUPPORTED`** | QAOA $> 20\%$ fikstürde daha düşük maliyet üretmiştir. |
| **D3: Gri / Belirsiz Bölge (Split / Indeterminate)** | $N_{\text{eval}} = 32$ | $< 26$ ($< 80\%$) | $\le 6$ ($\le 20\%$) | $\ge 0$ | **`INCONCLUSIVE`** *(Keyfi sınıflandırma yasaktır)* | Ne Klasik %80 eşiğine ulaşabilmiş ne de QAOA %20 eşiğini aşabilmiştir. Bilimsel olarak hipotez karara bağlanamaz. |
| **D4: Eksik Telemetri (Tüm Kampanya)** | $N_{\text{telemetry\_missing}} > 0$ | N/A | N/A | N/A | **`INCONCLUSIVE`** | Zorunlu Telemetri Kuralı (§8.3.2): Eksik kanallardan çıkarım yapılamaz. |
| **D5: Kısmi Geçerli Fikstür ($26 \le N_{\text{eval}} < 32$)** | $26 \le N_{\text{eval}} < 32$ | $\ge 0.80 \times N_{\text{eval}}$ ve $N_{\text{classical}} \ge 26$ | $\le 0.20 \times N_{\text{eval}}$ | Herhangi | **`SUPPORTED`** *(Öneri / İnsan Onayı Bekliyor)* | Hem %80 oranı hem de mutlak 26 fikstür tabanı sağlanmıştır. |
| **D6: Yetersiz Örneklem ($N_{\text{eval}} < 26$)** | $N_{\text{eval}} < 26$ | Herhangi | $\le 0.20 \times N_{\text{eval}}$ | Herhangi | **`REQUIRES_PROTOCOL_AMENDMENT`** | Mutlak 26/32 eşiğinin matematiksel olarak sağlanması imkânsızdır. Protokol tadili gereklidir. |
| **D7: Çift Başarısızlık ($P_F(\text{QAOA}) = 0 \land P_F(\text{Klasik}) = 0$)** | Fikstür bazında | N/A | N/A | Her ikisi de çözüm bulamadı | **`EXCLUDED_FROM_EVALUATION`** | Hiçbir algoritma çözüm üretemediği için maliyet kıyaslaması yapılamaz; fikstür paydadan düşülür. |
| **D8: Kuantum Başarısızlık ($P_F(\text{QAOA}) = 0 \land P_F(\text{Klasik}) > 0$)** | Fikstür bazında | Klasik çözüm buldu | QAOA 0 çözüm | N/A | **`COUNTED_AS_CLASSICAL_SUPERIOR`** | Klasik sonlu maliyetle çözüm bulurken QAOA çözümsüz kalmıştır ($\mathbb{E}[C_{\text{success}}] = \infty$). |
| **D9: Eşitlik / Sayısal Fark Yok ($|\Delta \mathbb{E}[C]| \le \epsilon$)** | Fikstür bazında | Fark yok | Fark yok | Eşit | **`TIE_NEUTRAL`** | Eşitlik ne Klasik ne de QAOA hanesine üstünlük olarak yazılamaz; paydada kalır fakat sayaçlara eklenmez. |

---

## 5. İnsan Operatör Onayına Sunulan Normatif Noktalar (Normative Amendment Proposals)

> [!IMPORTANT]
> Aşağıdaki maddeler, gelecekte Gate G-M3-4B benchmark icrası öncesinde **insan operatörün bağımsız incelemesine ve yazılı onayına (`HUMAN_APPROVED`)** sunulan resmi önerilerdir. İnsan onayı verilmeden bu kurallar dondurulmuş protokol yerine geçemez.

1. **[PROPOSAL-H42-01] Fail-Closed Belirsizlik İlkesi:**  
   Sonuçların %20 ile %80 eşikleri arasında kalması durumunda (Tablo Durum D3), hiçbir taraf lehine keyfi yorum yapılamaz; sonuç resmi olarak **`INCONCLUSIVE`** olarak raporlanır.
2. **[PROPOSAL-H42-02] Eşitliklerin Nötr Sayılması:**  
   Sayısal gürültü / jitter toleransı ($\epsilon = 1.0\text{ ms}$ veya %1 bağıl fark) dahilinde kalan maliyet eşitlikleri, "üstünlük" kabul edilmez ve taraflardan birinin üstünlük sayacına dahil edilemez.
3. **[PROPOSAL-H42-03] Mutlak 26 Fikstür Tabanı:**  
   Değerlendirilebilir fikstür sayısı $N_{\text{eval}} < 26$ olduğu takdirde, H4.2 hipotezi doğrudan `SUPPORTED` ilan edilemez; süreç durdurularak insan operatörden protokol tadili (`REQUIRES_PROTOCOL_AMENDMENT`) talep edilir.
4. **[PROPOSAL-H42-04] En Rekabetçi Klasik Baseline Referansı:**  
   Önermede geçen "Greedy or Randomized Search" ifadesi, fikstür bazında en düşük beklenen maliyeti veren klasik sezgisel ($\min(\mathbb{E}[C_{\text{success}}](\text{Greedy}), \mathbb{E}[C_{\text{success}}](\text{Randomized Search}))$) olarak yorumlanmalıdır. Klasik sezgisellerin en zayıfı referans alınarak yapay kuantum üstünlüğü veya en güçlüsü ihmal edilerek yapay klasik üstünlük iddia edilemez.

---

## 6. Güvenlik, Yürütme Sınırı ve Kriptografik Özet Teyidi

- **0 Yeni Benchmark / Veri:** Bu açıklama belgesi kapsamında hiçbir kıyaslama çalıştırılmamış, yeni veri üretilmemiş ve kod değiştirilmemiştir.
- **Yürütme Sınırı:** Gate G-M3-4B yürütme yetkisi kesinlikle **`NOT_AUTHORIZED`** durumundadır.
- **Dondurulmuş Dosya Özetleri:**
  - `docs/m3/TRACK4_COMPARISON_PROTOCOL.md`: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`
  - `docs/m3/G_M3_4A_FREEZE_RECORD.md`: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8`
