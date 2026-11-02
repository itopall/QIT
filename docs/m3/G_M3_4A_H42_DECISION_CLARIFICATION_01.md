# Milestone M3 — Gate G-M3-4A Clarification & Boundary Guidance Note (Rev 1.1)
## Forward-Looking Decision Matrix, Priority Hierarchy & Edge-Case Clarification for Hypothesis H4.2

**Document Type:** Forward-Looking Interpretative Guidance and Decision Boundary Clarification
**Status:** `PROPOSED / AWAITING_HUMAN_APPROVAL` (Öneri / İnsan Operatör Onayı Bekliyor)
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`
**Gate:** `G-M3-4A / BENCHMARK_PROTOCOL_FREEZE` (Post-Freeze Clarification & Matrix Rework)
**Related GitHub Issues:** [#28](https://github.com/itopall/QIT/issues/28), [#29](https://github.com/itopall/QIT/issues/29), [#30](https://github.com/itopall/QIT/issues/30), [#31](https://github.com/itopall/QIT/pull/31), [#32](https://github.com/itopall/QIT/issues/32), [#33](https://github.com/itopall/QIT/issues/33)
**Task ID:** `TASK_M3_G4A_H42_MATRIX_REWORK_02`
**Author/Target Agent:** `antigravity`
**Cryptographic Immutability Confirmation:**
- **Canonical Frozen Protocol:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)
  - SHA-256: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` (**UNMODIFIED / BIT-LEVEL FROZEN**)
- **Historical Freeze Record:** [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](G_M3_4A_FREEZE_RECORD.md)
  - SHA-256: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8` (**UNMODIFIED / BIT-LEVEL FROZEN**)

---

## 1. Amaç ve Bilimsel Gerekçe

Bu kılavuz notu, Milestone M3 Gate G-M3-4A kapsamında kriptografik olarak dondurulan Track 4 Rekabetçi Kıyaslama Protokolü'nde yer alan **Hipotez H4.2 (Enrichment-to-Practical Advantage Translation)** karar kurallarının sınır koşullarını (boundary conditions, edge cases), kural öncelik sırasını ve olası istatistiksel belirsizliklerini ileriye dönük (forward-looking) olarak aydınlatmak amacıyla hazırlanmıştır.

### Ön-Kayıt (Pre-Registration) İlkesi
Bilimsel araştırmalarda hipotez testi kuralları veri toplanmadan önce netleştirilmelidir. Veri toplandıktan veya benchmark yürütüldükten sonra karar sınırlarını belirlemek (post-hoc rationalization, p-hacking) sonuçların tarafsızlığını zedeler. Dondurulmuş protokol metninin (`TRACK4_COMPARISON_PROTOCOL.md`) SHA-256 özeti bit düzeyinde değişmezdir. Bu nedenle işbu belge:
1. Orijinal dondurulmuş metni, onay tarihini veya dondurma SHA özetlerini geriye dönük **kesinlikle değiştirmez**.
2. Karar kuralları arasındaki **öncelik sırasını (priority order)** netleştirir: Zorunlu telemetri kuralı (D4) kampanya düzeyinde en yüksek önceliğe sahiptir; kısmi geçerli fikstürlerle `SUPPORTED` iddiası üretmek yasaktır. D5 kuralı aktif değildir (`PROPOSED_NOT_ACTIVE / DEFERRED`) ve D4 yürürlükteyken uygulanamaz.
3. Gerekçesiz tolerans tanımlarını kaldırır; **tam matematiksel eşitlik** ile **ölçüm gürültüsü içinde ayırt edilemezlik** ayrımını metodolojik olarak ortaya koyar ve gürültü toleransını deney öncesi bağımsız yöntem notuna bağlar.
4. Çakışmasız karar matrisi için **sentetik karar tablosu senaryo denetimi** sunar.
5. Çözüm için önerilen tüm normatif yorumları **`PROPOSED / AWAITING_HUMAN_APPROVAL`** statüsünde tutar; geriye dönük yapay onay üretmez.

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

Mevcut dondurulmuş metin ve önceki incelemeler analiz edildiğinde aşağıdaki metodolojik boşluklar ve kural çelişkileri tespit edilmiştir:

### 3.1 Eşitlik Durumu ve Ölçüm Belirsizliği (Ties: Exact Equality vs. Measurement Noise)
- **Sorun:** Orijinal protokol metninde SUPPORTED için kesin büyüklük ($\mathbb{E}[C_{\text{QAOA}}] > \mathbb{E}[C_{\text{Classical}}]$), NOT SUPPORTED için ise QAOA'nın daha düşük maliyetli olması ($\mathbb{E}[C_{\text{QAOA}}] < \mathbb{E}[C_{\text{Classical}}]$) tanımlanmıştır.
- **Kavramsal Ayrım:**
  1. **Tam Matematiksel Eşitlik (Exact Mathematical Equality):** $\mathbb{E}[C_{\text{QAOA}}] = \mathbb{E}[C_{\text{Classical}}]$ (fark kesin olarak sıfırdır, $\Delta = 0$). Bu durum ne klasik ne de kuantum hanesine üstünlük olarak yazılamaz; paydada tutulur fakat hiçbir üstünlük sayacına eklenmez (`TIE_NEUTRAL`).
  2. **Ölçüm Gürültüsü İçinde Ayırt Edilemezlik (Measurement Indistinguishability / Noise Floor):** Donanım zamanlayıcı çözünürlüğü, işletim sistemi jitter'ı ve istatistiksel varyans nedeniyle iki algoritma arasındaki fark istatistiksel gürültü sınırının altında kalabilir ($|\Delta| \le \delta$).
- **Metodolojik Düzeltme:** Deney öncesi ampirik gürültü analizi yapılmadan keyfi bir tolerans eşiği (örneğin 1 ms veya %1) normatif kural olarak kabul edilemez. Bu tür toleranslar ancak deneyden önce hazırlanacak ve insan onayından geçecek ayrı bir yöntem notuna (`BENCHMARK_NOISE_CHARACTERIZATION_NOTE`) bağlanabilir. Onaylı yöntem notu olmadan katı matematiksel farklar esastır.

### 3.2 İki Eşik Arasındaki Gri Bölge (Indeterminate Region: %20 ile %80 Arası)
- **Sorun:** 32 fikstür üzerinden:
  - Klasik üstünlüğü: $\ge 26/32$ (%81.25, $\ge 80\%$) $\implies$ SUPPORTED.
  - QAOA üstünlüğü: $> 6.4/32$ ($\ge 7/32$, $> 20\%$) $\implies$ NOT SUPPORTED.
- **Boşluk:** Sonuçların bu iki eşiğin ortasında kalması mümkündür (ör. Klasik 25 fikstürde üstün, QAOA 6 fikstürde üstün, 1 fikstür eşit).
- **Kural:** Klasik $\ge 80\%$ şartını sağlayamadığı için SUPPORTED olamaz; QAOA $> 20\%$ şartını sağlayamadığı için NOT SUPPORTED olamaz. Bilimsel olarak fail-closed ilkesi gereği sonuç kesinlikle **`INCONCLUSIVE`** değerlendirilir; taraflardan biri lehine keyfi yorum yapılamaz.

### 3.3 Değerlendirilebilir Fikstür Sayısı ve D4–D5 Çelişkisinin Giderilmesi
- **Çelişki:** Karar matrisinde yer alan D4 kuralı "herhangi bir eksik telemetride tüm kampanya `INCONCLUSIVE` olur" derken, önerilen D5 kuralı "26–31 geçerli fikstürle `SUPPORTED` ilan edilebilir" demekteydi. Bu iki kural doğrudan çelişmektedir.
- **Yetkili Çözüm:** Dondurulmuş protokolün (§8.3.2) Zorunlu Telemetri Kuralı (D4) kampanya düzeyinde **en yüksek önceliğe** sahiptir. 32 fikstürün herhangi birinde telemetri eksikliği varsa, kampanya H4.2 değerlendirmesi doğrudan **`INCONCLUSIVE`** olur.
- Kısmi geçerli fikstürlerle ($N_{\text{eval}} < 32$) `SUPPORTED` iddiası üretmek **yasaktır ve ertelenmiştir (`DEFERRED`)**.
- D5 kuralı **`PROPOSED_NOT_ACTIVE`** statüsüne alınmıştır ve **D4 yürürlükteyken kesinlikle uygulanamaz**. 32 tam geçerli fixture olmadan D1 ve D2 kuralları işletilemez.

### 3.4 Tanımsız ve Sonsuz Maliyetler ($P_F = 0$, `null` / `UNDEFINED`)
- Protokol Tablo 3 satır 222 uyarınca, hiçbir geçerli çözüm bulunamazsa ($P_F = 0$) veya problem UNSAT ise $\mathbb{E}[C_{\text{success}}]$ değeri $\infty$ olarak ele alınır.
- **Kuantum Başarısızlık / Klasik Başarı ($P_F(\text{QAOA}) = 0 \land P_F(\text{Klasik}) > 0$):** Klasik sonlu maliyetle çözüm bulurken QAOA çözümsüz kalmıştır ($\mathbb{E}[C_{\text{QAOA}}] = \infty > \mathbb{E}[C_{\text{Klasik}}]$). Bu durum Klasik üstünlüğü olarak sayılır (`COUNTED_AS_CLASSICAL_SUPERIOR`).
- **Klasik Başarısızlık / Kuantum Başarı ($P_F(\text{Klasik}) = 0 \land P_F(\text{QAOA}) > 0$):** QAOA sonlu maliyetle çözüm bulurken Klasik çözümsüz kalmıştır. QAOA üstünlüğü olarak sayılır (`COUNTED_AS_QAOA_SUPERIOR`).
- **Çift Başarısızlık ($P_F(\text{QAOA}) = 0 \land P_F(\text{Klasik}) = 0$) veya UNSAT:** Hiçbir algoritma geçerli çözüm üretemediği için algoritma üstünlüğü kıyaslanamaz; fikstür değerlendirme dışı bırakılır (`EXCLUDED_FROM_EVALUATION`).

### 3.5 Klasik Sezgisel Baseline Referansı
- Önermede geçen *"over classical heuristics (Greedy or Randomized Search)"* ifadesi, fikstür bazında en rekabetçi klasik sezgisel baseline ($\min(\mathbb{E}[C_{\text{Greedy}}], \mathbb{E}[C_{\text{Randomized}}])$) olarak yorumlanmalıdır. Zayıf baseline seçilerek yapay kuantum üstünlüğü veya güçlü baseline göz ardı edilerek yapay klasik üstünlük iddia edilemez.

---

## 4. Karar Kuralı Öncelik Hiyerarşisi ve Çakışmasız Karar Matrisi

### 4.1 Kural Öncelik Sırası (Priority Hierarchy)

H4.2 hipotezinin değerlendirilmesinde kurallar kesin olarak aşağıdaki hiyerarşi sırasına göre işletilir:

```
[Seviye 1: Telemetri Bütünlüğü Denetimi]
  └── Öncelik 1: Kural D4 (Zorunlu Telemetri Kuralı - Kampanya Düzeyi)
        Eğer N_telemetry_missing > 0 ise ──► TÜM KAMPANYA: INCONCLUSIVE (Değerlendirme durur; D1, D2, D3, D5 işletilemez)

[Seviye 2: Örneklem Tabanı ve Protokol Tadili Denetimi]
  └── Öncelik 2: Kural D6 (Yetersiz Örneklem Tabanı)
        Eğer telemetri tam fakat çift başarısızlık/UNSAT nedeniyle N_eval < 26 ise ──► REQUIRES_PROTOCOL_AMENDMENT / INCONCLUSIVE

[Seviye 3: Tam Ölçüm Hipotez Değerlendirmesi (Yalnızca N_eval = 32 ve N_telemetry_missing = 0)]
  ├── Öncelik 3A: Kural D1 (Net Klasik Hakimiyet)
  │     Eğer N_classical >= 26 (>= 80%) ise ──► SUPPORTED
  ├── Öncelik 3B: Kural D2 (Net Kuantum Avantajı)
  │     Eğer N_qaoa >= 7 (> 20%) ise ──► NOT_SUPPORTED
  └── Öncelik 3C: Kural D3 (Gri / Belirsiz Bölge)
        Eğer N_classical < 26 ve N_qaoa <= 6 ise ──► INCONCLUSIVE (Fail-closed belirsizlik)

[Fikstür Düzeyi Kurallar (Seviye C - Sayaç Belirleme)]
  ├── Kural D7 (Çift Başarısızlık / UNSAT): Her iki algoritma başarısız ──► EXCLUDED_FROM_EVALUATION
  ├── Kural D8 (Kuantum Başarısızlık): QAOA başarısız, Klasik başarılı ──► COUNTED_AS_CLASSICAL_SUPERIOR
  ├── Kural D8b (Klasik Başarısızlık): Klasik başarısız, QAOA başarılı ──► COUNTED_AS_QAOA_SUPERIOR
  └── Kural D9 (Eşitlik / Gürültü Ayrımı): Exact tie (Δ = 0) ──► TIE_NEUTRAL (Sayaçlara eklenmez)
```

> [!IMPORTANT]
> **D5 Kuralının Durumu:** D5 kuralı (`PROPOSED_NOT_ACTIVE / DEFERRED`) aktif bir karar kuralı değildir. D4 yürürlükteyken kesinlikle uygulanamaz. Dondurulmuş protokolde kısmi geçerli fikstürlerle ($N_{\text{eval}} < 32$) hipotezi `SUPPORTED` ilan etmek açıkça yasaktır.

---

### 4.2 Çakışmasız Karar Matrisi Tablosu

| Öncelik | Durum Kimliği | Kapsam / Seviye | Değerlendirilebilir Fikstür ($N_{\text{eval}}$) | Klasik / QAOA Sayaç Şartı | Hipotez H4.2 Nihai Kararı | Durum / Yürürlük | Gerekçe ve Mantık Kuralı |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **D4: Eksik Telemetri** | Kampanya Düzeyi | Herhangi ($N_{\text{telemetry\_missing}} > 0$) | N/A (Eksik telemetri var) | **`INCONCLUSIVE`** | **YÜRÜRLÜKTE (Normatif)** | Zorunlu Telemetri Kuralı (§8.3.2): Eksik kanallardan çıkarım yapılamaz; tüm alt kuralları ezer. |
| **2** | **D6: Yetersiz Örneklem Tabanı** | Kampanya Düzeyi | $N_{\text{eval}} < 26$ ($N_{\text{telemetry\_missing}} = 0$) | Çift başarısızlık/UNSAT nedeniyle payda düştü | **`REQUIRES_PROTOCOL_AMENDMENT`** | **YÜRÜRLÜKTE (Normatif)** | Mutlak 26/32 tabanının sağlanması matematiksel olarak imkânsızdır; insan operatör onayıyla protokol tadili gerekir. |
| **3A** | **D1: Net Klasik Hakimiyet** | Kampanya Düzeyi | $N_{\text{eval}} = 32$ ($N_{\text{telemetry\_missing}} = 0$) | $N_{\text{classical}} \ge 26$ ($\ge 81.25\%$) | **`SUPPORTED`** | **YÜRÜRLÜKTE (Normatif)** | Orijinal dondurulmuş şart tam sağlanır ($\ge 80\%$, en az 26/32). |
| **3B** | **D2: Net Kuantum Avantajı** | Kampanya Düzeyi | $N_{\text{eval}} = 32$ ($N_{\text{telemetry\_missing}} = 0$) | $N_{\text{qaoa}} \ge 7$ ($> 20\%$) | **`NOT_SUPPORTED`** | **YÜRÜRLÜKTE (Normatif)** | QAOA fikstürlerin $> 20\%$'sinde daha düşük beklenen maliyet üretmiştir. |
| **3C** | **D3: Gri / Belirsiz Bölge** | Kampanya Düzeyi | $N_{\text{eval}} = 32$ ($N_{\text{telemetry\_missing}} = 0$) | $N_{\text{classical}} < 26 \land N_{\text{qaoa}} \le 6$ | **`INCONCLUSIVE`** | `PROPOSED / AWAITING_APPROVAL` | Ne Klasik %80 eşiğine ulaşabilmiş ne de QAOA %20 eşiğini aşabilmiştir. Fail-closed belirsizlik kuralı. |
| - | **D5: Kısmi Fikstürlü Destek** | Kampanya Düzeyi | $26 \le N_{\text{eval}} < 32$ | $N_{\text{classical}} \ge 26$ | **`DEFERRED / UYGULANAMAZ`** | **`PROPOSED_NOT_ACTIVE`** | **D4 yürürlükteyken uygulanamaz.** Eksik telemetri varken kısmi fikstürle SUPPORTED iddiası yasaktır. |
| C1 | **D7: Çift Başarısızlık / UNSAT** | Fikstür Düzeyi | Fikstür bazında | $P_F(\text{QAOA})=0 \land P_F(\text{Klasik})=0$ | **`EXCLUDED_FROM_EVALUATION`** | `PROPOSED / AWAITING_APPROVAL` | Her iki algoritma başarısız veya problem UNSAT; maliyet $\infty$. Fikstür değerlendirme dışı tutulur. |
| C2 | **D8: Kuantum Başarısızlık** | Fikstür Düzeyi | Fikstür bazında | $P_F(\text{QAOA})=0 \land P_F(\text{Klasik})>0$ | **`COUNTED_AS_CLASSICAL_SUPERIOR`** | `PROPOSED / AWAITING_APPROVAL` | Klasik sonlu maliyetle çözüm bulurken QAOA $\infty$ maliyettedir; Klasik lehine sayılır. |
| C3 | **D8b: Klasik Başarısızlık** | Fikstür Düzeyi | Fikstür bazında | $P_F(\text{Klasik})=0 \land P_F(\text{QAOA})>0$ | **`COUNTED_AS_QAOA_SUPERIOR`** | `PROPOSED / AWAITING_APPROVAL` | QAOA sonlu maliyetle çözüm bulurken Klasik $\infty$ maliyettedir; QAOA lehine sayılır. |
| C4 | **D9: Matematiksel Eşitlik** | Fikstür Düzeyi | Fikstür bazında | $\mathbb{E}[C_{\text{QAOA}}] = \mathbb{E}[C_{\text{Klasik}}]$ ($\Delta = 0$) | **`TIE_NEUTRAL`** | `PROPOSED / AWAITING_APPROVAL` | Tam matematiksel eşitlik; ne klasik ne kuantum lehine sayılmaz, paydada tutulur. |
| C5 | **D9b: Ölçüm Belirsizliği** | Fikstür Düzeyi | Fikstür bazında | $0 < \|\Delta\| \le \delta$ | **`AWAITING_METHODOLOGY_NOTE`** | `NOT_ACTIVE / UNAPPROVED` | Gerekçesiz tolerans kabul edilemez; deney öncesi onaylı gürültü analiz notu gerektirir. |

---

## 5. Karar Tablosu Sentetik Senaryo Denetimi (Synthetic Decision Table Walkthrough)

Aşağıdaki tablo, karar kurallarının ve öncelik sırasının mantıksal tutarlılığını doğrulamak için hazırlanmış **sentetik mantık denetim senaryolarıdır**. Bu senaryolar deneysel sonuç veya benchmark verisi **kesinlikle değildir**; yalnızca kuralların etkileşimini ve fail-closed davranışını test eden yapay mantık kontrolleridir.

| Senaryo No | Sentetik Fikstür Dağılımı ve Koşullar | İşletilen Öncelikli Kural | Beklenen Nihai H4.2 Kararı | Karar Gerekçesi ve Kural Etkileşimi |
| :---: | :--- | :---: | :---: | :--- |
| **S1** | **32 Tam Ölçüm:** 26 Klasik üstünlük, 6 Kuantum üstünlük, 0 Eşitlik, 0 Eksik ($N_{\text{eval}} = 32$, $N_{\text{missing}} = 0$) | **D1** (Öncelik 3A) | **`SUPPORTED`** | $N_{\text{classical}} = 26 \ge 26$ (%81.25 $\ge$ %80) dondurulmuş koşulu tam sağlanmıştır. QAOA $\le 6$'da kalmıştır. |
| **S2** | **32 Tam Ölçüm:** 25 Klasik üstünlük, 6 Kuantum üstünlük, 1 Eşitlik, 0 Eksik ($N_{\text{eval}} = 32$, $N_{\text{missing}} = 0$) | **D3** (Öncelik 3C) | **`INCONCLUSIVE`** | Klasik 25/32 (%78.125) ile %80 eşiğine ulaşamamıştır; QAOA 6/32 (%18.75) ile %20 eşiğini aşamamıştır. Gri bölgede fail-closed belirsizlik esastır. |
| **S3** | **32 Tam Ölçüm:** 25 Klasik üstünlük, 7 Kuantum üstünlük, 0 Eşitlik, 0 Eksik ($N_{\text{eval}} = 32$, $N_{\text{missing}} = 0$) | **D2** (Öncelik 3B) | **`NOT_SUPPORTED`** | QAOA 7/32 (%21.875) ile $> 20\%$ eşiğini aşmıştır. Dondurulmuş ön-kayıt şartı uyarınca hipotez reddedilir. |
| **S4** | **31 Tam Ölçüm + 1 Eksik Telemetri:** 26 Klasik üstünlük, 5 Kuantum üstünlük, 1 Eksik Telemetri ($N_{\text{missing}} = 1$) | **D4** (Öncelik 1) | **`INCONCLUSIVE`** | **D4 en yüksek önceliklidir; D1 ve D5'i ezer.** 26 klasik fikstür bulunsa dahi eksik zorunlu telemetri varlığında kampanya `SUPPORTED` ilan edilemez. |
| **S5** | **26 Tam Ölçüm + 6 Eksik Telemetri:** 26 Klasik üstünlük, 0 Kuantum üstünlük, 6 Eksik Telemetri ($N_{\text{missing}} = 6$) | **D4** (Öncelik 1) | **`INCONCLUSIVE`** | D5 kuralı `PROPOSED_NOT_ACTIVE` statüsündedir ve D4 yürürlükteyken uygulanamaz. Eksik telemetri tüm kampanyayı `INCONCLUSIVE` yapar. |
| **S6** | **32 Tam Ölçüm + Kesin Eşitlik:** 20 Klasik üstünlük, 5 Kuantum üstünlük, 7 Kesin Matematiksel Eşitlik ($\Delta = 0$) | **D9** (Fikstür) $\to$ **D3** (Öncelik 3C) | **`INCONCLUSIVE`** | Kesin eşitlikler hiçbir tarafa üstünlük yazmaz ($N_{\text{classical}} = 20$, $N_{\text{qaoa}} = 5$). Sonuç D3 gri bölgesinde kalır ve `INCONCLUSIVE` olur. |
| **S7** | **32 Tam Ölçüm + Ölçüm Belirsizliği:** 25 Klasik üstünlük, 6 Kuantum üstünlük, 1 Belirsiz Fark ($0 < \|\Delta\| \le \delta$, onaysız tolerans) | **D9b** $\to$ **D3** (Öncelik 3C) | **`INCONCLUSIVE`** | Onaylanmış bir gürültü karakterizasyon notu (`BENCHMARK_NOISE_CHARACTERIZATION_NOTE`) olmadan keyfi tolerans işletilemez; kural onaylanana kadar fail-closed `INCONCLUSIVE` kalır. |

---

## 6. İnsan Operatör Onayına Sunulan Normatif Noktalar (Normative Amendment Proposals)

> [!IMPORTANT]
> Aşağıdaki maddeler, gelecekte Gate G-M3-4B benchmark icrası öncesinde **insan operatörün bağımsız incelemesine ve yazılı onayına (`HUMAN_APPROVED`)** sunulan resmi önerilerdir. İnsan onayı verilmeden bu kurallar dondurulmuş protokol yerine geçemez.

1. **[PROPOSAL-H42-01] Fail-Closed Belirsizlik İlkesi:**
   Sonuçların %20 ile %80 eşikleri arasında kalması durumunda (Kural D3, Senaryo S2), hiçbir taraf lehine keyfi yorum yapılamaz; sonuç resmi olarak **`INCONCLUSIVE`** olarak raporlanır.
2. **[PROPOSAL-H42-02] Eşitlik ve Ölçüm Gürültüsü Ayrımı:**
   Gerekçesiz `1.0 ms veya %1` gibi keyfi toleranslar normatif kurallardan tamamen çıkarılmıştır. Tam matematiksel eşitlikler ($\Delta = 0$) tarafsız nötr kabul edilir (`TIE_NEUTRAL`). Ölçüm gürültüsü içinde ayırt edilemezlik iddiası ise ancak deney öncesi hazırlanacak bağımsız bir gürültü karakterizasyonu yöntem notunun (`BENCHMARK_NOISE_CHARACTERIZATION_NOTE`) insan operatör tarafından onaylanması şartıyla gündeme gelebilir.
3. **[PROPOSAL-H42-03] Kısmi Fikstür Yasağı ve D4 Önceliği:**
   Zorunlu Telemetri Kuralı (D4) kampanya düzeyinde mutlak önceliklidir. 32 fikstürün herhangi birinde telemetri eksikliği varsa H4.2 değerlendirmesi `INCONCLUSIVE` kalır. Kısmi geçerli fikstürlerle ($N_{\text{eval}} < 32$) `SUPPORTED` iddiası üretilmesi yasaktır; D5 kuralı aktif değildir (`PROPOSED_NOT_ACTIVE / DEFERRED`).
4. **[PROPOSAL-H42-04] En Rekabetçi Klasik Baseline Referansı:**
   Önermede geçen "Greedy or Randomized Search" ifadesi, fikstür bazında en düşük beklenen maliyeti veren klasik sezgisel ($\min(\mathbb{E}[C_{\text{success}}](\text{Greedy}), \mathbb{E}[C_{\text{success}}](\text{Randomized Search}))$) olarak yorumlanmalıdır.

---

## 7. Güvenlik, Yürütme Sınırı ve Kriptografik Özet Teyidi

- **0 Yeni Benchmark / Veri:** Bu revizyon kapsamında hiçbir kıyaslama veya deney çalıştırılmamış, yeni veri üretilmemiş ve hiçbir kod dosyası değiştirilmemiştir (**`NOT_RUN`**).
- **Yürütme Sınırı:** Gate G-M3-4B yürütme yetkisi kesinlikle **`NOT_AUTHORIZED`** durumundadır.
- **Dondurulmuş Dosya Özetleri (SHA-256):**
  - `docs/m3/TRACK4_COMPARISON_PROTOCOL.md`: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` (**TAM UYUM / DEĞİŞMEDİ**)
  - `docs/m3/G_M3_4A_FREEZE_RECORD.md`: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8` (**TAM UYUM / DEĞİŞMEDİ**)
