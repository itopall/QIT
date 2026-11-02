# Milestone M3 — Gate G-M3-4A İnsan Karar Paketi Taslağı (G_M3_4A_H42_HUMAN_DECISION_PACKET_01)
## Hipotez H4.2 Bilimsel Karar ve Tadil Paketi (Öneri / İnsan Onayı Bekliyor)

> [!IMPORTANT]
> **Yönetişim ve Onay Statüsü:**
> - **Genel Durum:** `DRAFT / PROPOSED / AWAITING_HUMAN_APPROVAL` (Taslak / Öneri / İnsan Operatör Onayı Bekliyor).
> - **Yetki Kapsamı:** Bu belge bir karar yetkisi vermez, normatif protokolü kendiliğinden tadil etmez ve benchmark yürütme yetkisi tanımaz. İnsan operatör henüz hiçbir metodolojik değişikliği **onaylamamıştır**.
> - **Rev 1.1 ile İlişki:** İşbu karar paketi `docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md` (Rev 1.1) belgesinin doğrudan yerine geçmemiştir; Rev 1.1 önerilerini ve GitHub Issue #37 / #38 bağımsız bilimsel denetim bulgularını tekil, çelişkisiz ve seçenekli bir karar dosyası halinde insan onayına sunmak üzere hazırlanmıştır. Hiçbir madde onaylanmış (`APPROVED`) sayılamaz.

---

### Belge Üst Verileri (Metadata)

- **Belge Kimliği:** `docs/m3/G_M3_4A_H42_HUMAN_DECISION_PACKET_01.md`
- **Belge Türü:** İnsan Onayına Hazır Bilimsel Karar ve Seçenekler Paketi (Decision Packet)
- **Görev Kimliği:** `TASK_QIT_M3_H42_DECISION_PACKET_01` (GitHub Issue #39)
- **Hedef Kilometre Taşı:** `Milestone M3 — Scaling, Physical Realism, and Competitive Boundaries`
- **Hedef Kapı:** `Gate G-M3-4A / BENCHMARK_PROTOCOL_FREEZE` (Post-Freeze Decision Matrix Harmonization)
- **Hazırlayan Ajan:** `antigravity`
- **Bağımlılıklar:**
  - GitHub Issue #37 (Salt Okunur Bilimsel Protokol Denetimi)
  - GitHub Issue #38 (D6/S8 Eşik Hatası ve Çift Başarısızlık–Baseline Metodolojisi Rework)
  - PR #31 Merge: `7f2b5d3` (`docs(m3): reconcile frozen Track 4 protocol and H4.2 guidance`)
  - PR #35 Merge: `a519fefb138fc8d06aec787895492ac027aa853b` (`docs(qit): synchronize canonical project state after M3 PR #31`)

---

### Kriptografik Değişmezlik ve Kaynak Uzlaştırma Teyidi

1. **Dondurulmuş Normatif Protokol Dosyaları:**
   - **Kanonik Protokol:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md)
     - SHA-256: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` (**UNMODIFIED / BIT-LEVEL FROZEN**)
   - **Tarihsel Dondurma Kaydı:** [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](G_M3_4A_FREEZE_RECORD.md)
     - SHA-256: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8` (**UNMODIFIED / BIT-LEVEL FROZEN**)
2. **Önceki Kılavuz Notu (Rev 1.1) Uzlaştırması:**
   - [`docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md`](G_M3_4A_H42_DECISION_CLARIFICATION_01.md)
   - **GitHub main Blob SHA:** `1deba964691d421c3398cd7d313e759efdc5a52a` (**CANLI DOĞRULANDI**)
   - **Uzlaştırma Beyanı:** Issue #38 raporundaki `UNVERIFIED_LOCAL_FILE` ifadesi, ana yerel çalışma dizininde (`/home/vest/QIT`) korunan çalışma ağacı kuralları gereği merge edilen commit'lerin checkout edilmemiş olmasından kaynaklı salt-yerel bir tespittir. İlgili belge GitHub `main` ağacında PR #31 / #35 kapsamında mevcuttur; içerik ve blob SHA'sı teyit edilmiştir.

---

## 1. Amaç, Kapsam ve Bilimsel Yönetişim Çerçevesi

Milestone M3 Gate G-M3-4A kapsamında 2026-10-15 tarihinde dondurulan Track 4 Rekabetçi Kıyaslama Protokolü, **Hipotez H4.2 (Enrichment-to-Practical Advantage Translation)** için temel ön-kayıt (pre-registration) kurallarını belirlemiştir. Ancak bu kuralların sınır durumları (edge cases), eksik telemetri davranışı, algoritmik başarısızlıkların maliyete yansıması, eşitlik ve tolerans tanımları ile klasik baseline karşılaştırma yöntemine dair kılavuz ihtiyaçları ortaya çıkmıştır.

Rev 1.1 taslağı (`G_M3_4A_H42_DECISION_CLARIFICATION_01.md`) bu boşlukları doldurmak üzere bir karar matrisi teklif etmiş; ardından yürütülen GitHub Issue #37 ve #38 denetimleri söz konusu matristeki mantıksal, aritmetiksel ve metodolojik riskleri ortaya koymuştur:
1. **D6 / S8 Aritmetik Çelişkisi:** $N_{\text{eval}} = 26$ durumunda $N_{\text{eval}} < 26$ şartının hatalı tetiklenmesi düzeltilmelidir.
2. **Çift Başarısızlık ve UNSAT:** Her iki yöntemin fizibilite üretememesi ($P_F = 0 \implies \mathbb{E}[C] = \infty$), gerçek bir maliyet eşitliği (`TIE_NEUTRAL`) olarak adlandırılamaz; ayrıca çözücü başarısızlığı ile matematiksel çözümsüzlük (`UNSAT`) özdeşleştirilemez.
3. **Sanal Oracle Baseline Riski:** Fikstür bazında sonradan en iyi sezgiseli seçen $\min(\text{Greedy}, \text{Randomized})$ sanal minimumu, ampirik olarak uygulanamayan bir "hindsight" seçimi ve cherry-picking riski taşır.
4. **Normatif Çekirdek ile Yeni Tekliflerin Ayrımı:** Dondurulmuş protokol metninde bulunan çekirdek kurallar ile H4.2'nin getirdiği öncelik hiyerarşisi ve operasyonel semantikler net biçimde ayrılmalıdır.

İşbu karar paketi, tüm bu bulguları bir araya getirerek insan operatörün önüne **açık seçenekler, önerilen gerekçeli varsayılanlar ve reddedilen alternatifler** koyar.

---

## 2. Normatif Çekirdek ve Önerilen Semantik Ayrım Matrisi

Dondurulmuş protokol metninde bulunan hükümler ile sonradan önerilen karar adımları arasındaki kesin ayrım aşağıda belgelenmiştir:

| Kural Kodu | Tanım ve Koşul | Normatif Protokol Çekirdeği (`FROZEN_NORMATIVE`) | H4.2 Önerilen Operasyonel Semantik (`PROPOSED_NEW`) | Yasal Statü | Protokol Dayanağı |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **D1** | **Klasik Hakimiyet:**<br>$N_{\text{classical}} \ge 26/32$ ($\ge 80\%$) $\implies$ `SUPPORTED` | $\mathbb{E}[C](\text{QAOA}) > \mathbb{E}[C](\text{Classical})$ across $\ge 80\%$ (at least 26/32) fixtures. | "Öncelik 3A" hiyerarşik adımı, D1 kodu ve tekil kontrol olarak işletilmesi öneridir. | **Kısmen Normatif**<br>(Metin: Frozen, Hiyerarşi: Proposed) | `TRACK4_COMPARISON_PROTOCOL.md`<br>§8.2 L316, §8.3.2 L334 |
| **D2** | **Kuantum Avantajı:**<br>$N_{\text{qaoa}} \ge 7/32$ ($> 20\%$) $\implies$ `NOT_SUPPORTED` | QAOA achieves lower expected cost than classical heuristics on $> 20\%$ of fixtures under complete telemetry. | "Öncelik 3B" adımı, D2 kodu ve bağımsız tetikleyici olarak sıralanması öneridir. | **Kısmen Normatif**<br>(Metin: Frozen, Hiyerarşi: Proposed) | `TRACK4_COMPARISON_PROTOCOL.md`<br>§8.3.2 L339 |
| **D3** | **Gri / Belirsiz Bölge:**<br>$N_{\text{classical}} < 26 \land N_{\text{qaoa}} \le 6$ $\implies$ `INCONCLUSIVE` | Dondurulmuş metinde iki eşik arasındaki boşluk açıkça tanımlanmamıştır. | Bilimsel fail-closed gereği sonucun `INCONCLUSIVE` ilan edilmesi önerilmektedir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Metodolojik türetim |
| **D4** | **Zorunlu Telemetri:**<br>Kuantum telemetrisi eksikse $\implies$ `INCONCLUSIVE` | Sampling, decoding veya execution süreleri eksik / `NOT_MEASURED` ise sonuç `INCONCLUSIVE` olur (§8.3.2 L342). | Kampanyayı anında durdurma, D1/D2/D3'ü baypas etme ve tüm veri türlerine yayma yorumu öneridir. | **Kısmen Normatif**<br>(Çekirdek: Frozen, Kapsam: Proposed) | `TRACK4_COMPARISON_PROTOCOL.md`<br>§8.3.2 L342 |
| **D5** | **Kısmi Fikstürlü Destek:**<br>$26 \le N_{\text{eval}} < 32$ iken `SUPPORTED` | Dondurulmuş protokolde kısmi fikstürle SUPPORTED iddiası yer almaz. | D4 ile çeliştiği için Rev 1.1'de askıya alınmıştır; **kesinlikle reddi önerilmektedir**. | **`PROPOSED_REJECTED`**<br>(Uygulanamaz / İptal) | Çelişkili öneri |
| **D6** | **Yetersiz Taban:**<br>$N_{\text{eval}} < 26$ $\implies$ Yönetişim engeli | Dondurulmuş metin mutlak "at least 26/32" şartını arar; yetersiz tabanda ne yapılacağı yazmaz. | Sonucun deneysel bir bulgu değil, yönetişim engeli (`REQUIRES_PROTOCOL_AMENDMENT`) sayılması öneridir. | **`PROPOSED_NEW`**<br>(Yönetişim kuralı) | Metodolojik türetim |
| **D7** | **Çift Başarısızlık:**<br>$P_F(\text{QAOA})=0 \land P_F(\text{Klasik})=0$ | Tablo 3 L222: $P_F=0 \implies \mathbb{E}[C]=\infty$. Fikstürün dışlanması normatif metinde yazmaz. | Fikstürün galibiyet sayaçlarına eklenmemesi (`TIE_NEUTRAL` ile karıştırılmaksızın) öneridir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Tablo 3 L222 türetimi |
| **D8 / D8b** | **Tekil Başarısızlık:**<br>Bir yöntem $P_F=0$ ise diğerine üstünlük | Başarısızlık durumunda maliyetin $\infty$ olduğu belirtilmiştir; doğrudan fikstür üstünlük kuralı yazmaz. | Sonlu maliyet üreten yönteme fikstür üstünlüğü (`COUNTED_AS_*_SUPERIOR`) yazılması öneridir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Tablo 3 L222 türetimi |
| **D9** | **Matematiksel Eşitlik:**<br>$\Delta = 0 \implies$ Sayaçlara eklenmeme | Dondurulmuş metinde kesin eşitlik durumu belirtilmemiştir. | Eşitliğin tarafsız nötr (`TIE_NEUTRAL`) sayılması ve hiçbir sayaca eklenmemesi öneridir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Metodolojik türetim |
| **D9b** | **Gürültü Toleransı:**<br>$0 < \|\Delta\| \le \delta$ | Dondurulmuş metinde hiçbir tolerans yer almaz; katı eşitsizlikler esastır. | Gerekçesiz toleransın reddi; ancak ön-kayıtlı bağımsız yöntem notuyla işletilebilmesi öneridir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Metodolojik türetim |

---

## 3. Temel Karar Alanları, Seçenek Analizi ve Öneriler

Aşağıdaki alt bölümlerde insan operatörün onayına sunulan 5 kritik metodolojik karar alanı, her alan için önerilen varsayılan (öneri), reddedilen alternatifler ve metodolojik riskler ayrıntılandırılmıştır.

```
                    ┌──────────────────────────────────────────────┐
                    │  H4.2 Bilimsel Karar Paketi Karar Alanları   │
                    └──────────────────────┬───────────────────────┘
                                           │
         ┌───────────────────┬─────────────┴───────┬───────────────────┐
         ▼                   ▼                     ▼                   ▼
   [Karar 1: D5]       [Karar 2: D7]         [Karar 3: BL]       [Karar 4: D6]
  Kısmi Ölçümle       Çift Başarısızlık       Klasik Baseline      Yetersiz Taban
    SUPPORTED           ve UNSAT Ayrımı       Referans Seçimi     Yönetişim Statüsü
 (Kesin Reddet)       (Sabit Payda 32)        (Dual Baseline)     (26/32 Değişmez)
```

---

### 3.1 Karar Alanı 1 — Kural D5 ve Kısmi Fikstürlerle Değerlendirme

- **Sorun:** Orijinal D5 önerisi, 32 fikstürden yalnızca 26–31 adedi geçerli olduğunda dahi klasik algoritma $\ge 26$ galibiyet alırsa hipotezin `SUPPORTED` ilan edilebilmesini öngörmüştü. Ancak bu kural, zorunlu telemetrisi eksik olan kampanyaları doğrudan `INCONCLUSIVE` yapan normatif D4 kuralıyla (§8.3.2 L342) taban tabana zıttır.
- **Seçenekler:**
  - **Seçenek 1-A (Önerilen Varsayılan — `REJECT_D5`):** D5 kuralı tamamen reddedilir ve iptal edilir. Zorunlu kuantum telemetrisi (sampling, decoding, execution) eksikse dondurulmuş D4 kuralı uygulanır ve tüm kampanya istisnasız **`INCONCLUSIVE`** kalır. Kısmi ölçümle hipotez desteği iddia edilemez.
  - **Seçenek 1-B (Dinamik Kısmi Ölçüm — `FORMAL_AMENDMENT_REQUIRED`):** D4 kuralının kapsamı daraltılarak yalnızca eksik fikstürün geçersiz sayılması ve kalan geçerli fikstürler üzerinden dinamik $\ge 80\%$ oranı aranması. (Dondurulmuş metni açıkça ihlal eder; resmi protokol tadili gerektirir).
- **Öneri ve Gerekçe:** **Seçenek 1-A önerilir.** Dondurulmuş protokolün temel ön-kayıt ilkesi kuantum kanallarının tam ampirik ölçümüdür. Kısmi veriden avantaj veya dezavantaj türetmek bilimsel geçerliliği zedeler.
- **Kapsam Sınırı Uyarısı:** D4'ün dondurulmuş normatif çekirdeği yalnızca *kuantum telemetrisini* (`quantum sampling, decoding, or execution times`) kapsar. Klasik sezgisel çalıştırma kayıtlarının eksikliği veya harici sistem kesintileri gibi durumlar dondurulmuş metinde doğrudan D4 altında sayılmamıştır; bu durumlar için genel bir fail-closed kuralı işletilmesi yeni bir operasyonel öneridir (`PROPOSED_EXTENDED`).

---

### 3.2 Karar Alanı 2 — Kural D7: Çift Başarısızlık (`DOUBLE_FAILURE`), Doğrulanmış `UNSAT` ve `TIE_NEUTRAL` Ayrımı

- **Sorun:** Rev 1.1 metninde her iki algoritmanın da çözüm üretemediği durumlar ($P_F=0$) matematiksel eşitlik olarak yorumlanmış ve zaman zaman "tie" kavramıyla bir tutulmuştur. Oysa $P_F=0 \implies \mathbb{E}[C]=\infty$ durumu gerçek bir maliyet eşitliği değildir; fizibilite çöküşüdür. Ayrıca her iki sezgisel yöntemin başarısız olması, problemin matematiksel olarak çözümsüz (`UNSAT`) olduğunu kanıtlamaz; sadece kullanılan sezgisellerin yetersiz kaldığını gösterir.
- **Kavramsal Ayrım:**
  1. **`TIE_NEUTRAL` (Gerçek Eşitlik):** Her iki algoritma da geçerli, sonlu çözümler bulmuştur ($P_F > 0$) ve hesaplanan beklenen maliyetleri matematiksel olarak birbirine kesin eşittir ($\mathbb{E}[C_{\text{QAOA}}] = \mathbb{E}[C_{\text{Classical}}] < \infty$).
  2. **`DOUBLE_FAILURE` (Çift Algoritmik Başarısızlık):** Verilen bütçe veya iterasyon sınırında ne QAOA ne de Klasik sezgisel geçerli bir çizelge üretememiştir ($P_F(\text{QAOA})=0 \land P_F(\text{Klasik})=0$). Fikstürün çözülebilir olup olmadığı belirsizdir.
  3. **`VERIFIED_UNSAT` (Doğrulanmış Çözümsüzlük):** Klasik kesin çözücü (CP-SAT/MIP) tarafından tam arama yapılarak matematiksel olarak hiçbir geçerli çözümün bulunmadığı kanıtlanmış fikstürdür.
- **Seçenekler:**
  - **Seçenek 2-A (Önerilen Varsayılan — Sabit Payda 32 / Sıfır Galibiyet):** 32 fikstürlük payda sabit tutulur. Çift başarısızlık (`DOUBLE_FAILURE`) veya doğrulanmış çözümsüzlük (`VERIFIED_UNSAT`) durumunda ne klasik ne de kuantum galibiyet sayacı artırılmaz ($N_{\text{classical}}$ ve $N_{\text{qaoa}}$ sabit kalır). Klasik algoritmanın $\ge 26/32$ şartını sağlaması için kalan fikstürlerde en az 26 net galibiyet elde etmesi gerekir. (Protokol tadili gerektirmez; dondurulmuş 26/32 şartına tam uyar).
  - **Seçenek 2-B (Dinamik Payda — `FORMAL_AMENDMENT_REQUIRED`):** Çift başarısızlık veya UNSAT fikstürleri değerlendirme dışı bırakılır ($N_{\text{eval}} = 32 - N_{\text{double\_fail}}$) ve Klasik üstünlük için $N_{\text{classical}} / N_{\text{eval}} \ge 0.80$ dinamik oranı aranır. (Dondurulmuş mutlak 26/32 tabanını değiştirdiği için resmi protokol tadili zorunludur).
  - **Seçenek 2-C (Ayrık Metrik Raporlama):** Kapsam (fizibilite üretme oranı $P_F > 0$) ve maliyet üstünlüğü iki bağımsız metrik olarak raporlanır.
- **Öneri ve Gerekçe:** **Seçenek 2-A önerilir.** Bu seçenek dondurulmuş protokolün mutlak 26/32 tabanını korur. Çift başarısızlıklar hiçbir koşulda gerçek eşitlik (`TIE_NEUTRAL`) olarak adlandırılamaz; bağımsız `DOUBLE_FAILURE` sınıfında raporlanır.

---

### 3.3 Karar Alanı 3 — Klasik Baseline Referansı (Greedy vs. Randomized Search vs. Portföy)

- **Sorun:** Protokol önermesinde geçen *"over classical heuristics (Greedy or Randomized Search)"* ifadesi Rev 1.1'de $\min(\mathbb{E}[C](\text{Greedy}), \mathbb{E}[C](\text{Randomized Search}))$ sanal minimumu olarak yorumlanmıştır. Ancak bu yaklaşım, her fikstür için deney sonrasında en iyi sonucu vereni geriye dönük seçen bir "hindsight oracle" niteliğindedir. Gerçek operasyonda kullanıcı hangi sezgisel yöntemin daha iyi olacağını önceden bilemez; iki algoritmayı birden çalıştırmak ise iki kat hesaplama maliyeti doğurur. Bedava sanal minimum seçimi yapay bir avantaj üretir ve cherry-picking riski doğurur.
- **Seçenekler:**
  - **Seçenek 3-A (Önerilen Varsayılan — Dual-Baseline Ayrı Karşılaştırma):** QAOA, Greedy ile **ayrı**, Randomized Search ile **ayrı** kıyaslanır. Sanal oracle birincil benchmark baseline'ı yapılmaz (`REJECTED_AS_PRIMARY`).
  - **Seçenek 3-B (Ön-Kayıtlı Tekil Baseline):** Benchmark öncesinde Greedy veya Randomized Search yöntemlerinden biri resmi "birincil klasik sezgisel" olarak dondurulur; diğeri ikincil duyarlılık analizi olarak raporlanır.
  - **Seçenek 3-C (Adil Portföy Stratejisi — `FORMAL_AMENDMENT_REQUIRED`):** Gerçek bir portföy kurgulanır: İki algoritma sırayla çalıştırılır ve toplam maliyet $C_{\text{portfolio}} = C_{\text{Greedy}} + C_{\text{Randomized}}$ olarak hesaplanır. (Dondurulmuş protokole yeni maliyet modeli eklediği için tadil gerektirir).
- **Dual-Baseline Karar Sentezi (Açık Seçenekler):**
  QAOA iki farklı klasik sezgisel ile ayrı ayrı karşılaştırıldığında sonuçların tek bir H4.2 nihai hükmüne nasıl bağlanacağı konusunda insan operatörün seçimine sunulan modeller:
  - *Model 3-A.1 (Katı Konjonktif Şart — Önerilen):* H4.2'nin `SUPPORTED` olması için Klasik algoritma **hem Greedy'ye karşı hem de Randomized Search'e karşı** bağımsız olarak $\ge 26/32$ üstünlük sağlamalıdır. Biri sağlanır diğeri sağlanamazsa sonuç otomatik galibiyet ilan edilemez; `INCONCLUSIVE` kalır.
  - *Model 3-A.2 (Ayrık Alt-Hipotezler):* H4.2 ikiye bölünür: H4.2a (QAOA vs. Greedy) ve H4.2b (QAOA vs. Randomized Search) olarak iki ayrı hüküm üretilir.
- **Çoklu Karşılaştırma Riski:** İki ayrı test yapılması durumunda kümülatif tip-I hata oranının (family-wise error rate) artma riski mevcuttur. Model 3-A.1 katı konjonksiyon arayarak muhafazakâr kalır ve bu riski sınırlar.

---

### 3.4 Karar Alanı 4 — Kural D6: Yetersiz Örneklem Tabanı ve Yönetişim Statüsü

- **Mutlak Eşik Dokunulmazlığı:** Dondurulmuş protokolün "at least 26/32" mutlak şartı insan operatörün yazılı protokol tadili olmaksızın değiştirilemez.
- **Aritmetik Ayrım ($N_{\text{eval}} = 26$ vs. $N_{\text{eval}} = 25$):**
  - **$N_{\text{eval}} = 26$ Hali:** Telemetri tam iken 6 fikstürde çift başarısızlık yaşanmışsa geriye kalan 26 fikstürün tamamında Klasik üstün gelirse $N_{\text{classical}} = 26 \ge 26$ şartı matematiksel olarak **sağlanabilir**. Bu nedenle $N_{\text{eval}} = 26$ iken $N_{\text{eval}} < 26$ şartı tetiklenemez (Rev 1.1 S8 hatasının düzeltilmesi).
  - **$N_{\text{eval}} = 25$ Hali:** Geriye kalan fikstür sayısı 25 olduğunda, Klasik tüm fikstürleri kazansa dahi $N_{\text{classical}} \le 25 < 26$ olacağından mutlak şartın sağlanması matematiksel olarak imkânsız hale gelir.
- **Yönetişim Statüsü Ayrımı:**
  `REQUIRES_PROTOCOL_AMENDMENT` statüsü ampirik bir deney sonucu veya bilimsel bulgu **DEĞİLDİR**. Bu statü, örneklem tabanının yetersiz kalması nedeniyle yürütmenin otomatik bir hipotez kararı üretemeyeceğini ve sürecin insan operatörün resmi yönetişim kararına (protokol tadili veya deneyi iptal) sevk edildiğini ifade eden bir **yönetişim kilitlenmesidir (governance disposition)**.

---

### 3.5 Karar Alanı 5 — Kural D9 ve D9b: Eşitlik ve Ölçüm Belirsizliği Toleransı

- **Tam Matematiksel Eşitlik (D9):** $\Delta = \mathbb{E}[C_{\text{QAOA}}] - \mathbb{E}[C_{\text{Classical}}] = 0$. Her iki tarafın sayacına da eklenmez; tarafsız nötr (`TIE_NEUTRAL`) olarak paydada tutulur. Keyfi tolerans işletilemez.
- **Ölçüm Belirsizliği Toleransı (D9b):**
  - Rev 1.1'de önerildiği üzere gerekçesiz toleranslar (ör. sabit `1.0 ms` veya `%1`) normatif kurallardan tamamen çıkarılmıştır.
  - İki algoritma arasındaki çok küçük farkların ölçüm gürültüsünden (noise floor) ayırt edilemezliği iddiası ampirik kanıt gerektirir.
- **Seçenekler:**
  - **Seçenek 5-A (Katı Matematiksel Eşitsizlik — Önerilen):** Hiçbir tolerans bandı uygulanmaz. Katı $\Delta > 0$ eşitsizliği aranır; en küçük pozitif fark üstünlük sayılır.
  - **Seçenek 5-B (Ön-Koşullu Yöntem Notu):** Gate G-M3-4B benchmark icrasından önce bağımsız bir `BENCHMARK_NOISE_CHARACTERIZATION_NOTE` hazırlanıp insan operatörce onaylanması şart koşulur. Bu not onaylanmadan gürültü bölgesi işletilemez.
- **Statü Ayrımı (`GATE_BLOCKED` vs. `INCONCLUSIVE`):**
  Yöntem notunun onaylanmamış olması deney icrasını engelleyen bir **`GATE_BLOCKED`** durumudur. Deney icra edildikten sonra farkın istatistiksel olarak belirsiz kalması ise bir **`INCONCLUSIVE`** sonucudur. İkisi birbirine karıştırılamaz.

---

## 4. Düzeltilmiş Karar Mantığı Akışı ve Sentetik Senaryo Denetimi

### 4.1 Mantıksal Karar Hiyerarşisi

Herhangi bir H4.2 değerlendirmesinde kurallar aşağıdaki sıra ve hiyerarşi ile değerlendirilmelidir (öncelik sırasının kendisi de insan onayına tabidir):

```
[Adım 1: Kuantum Telemetri Bütünlüğü - Kural D4]
  │
  ├── Zorunlu telemetrisi eksik fikstür var mı (N_telemetry_missing > 0)?
  │     ├── EVET ──► Kampanya Sonucu: INCONCLUSIVE (Değerlendirme durur)
  │     └── HAYIR ──► Adım 2'ye geç
  │
[Adım 2: Değerlendirilebilir Örneklem Yeterliliği - Kural D6]
  │
  ├── Çift başarısızlıklar düşüldükten sonra kalan N_eval < 26 mı?
  │     ├── EVET ──► Yönetişim Statüsü: REQUIRES_PROTOCOL_AMENDMENT (Kilitlenme)
  │     └── HAYIR ──► Adım 3'e geç (N_eval >= 26)
  │
[Adım 3: Fikstür Düzeyi Üstünlük Sayımı - D7, D8, D8b, D9, Dual Baseline]
  │
  ├── Her fikstür için Greedy ve Randomized Search'e karşı ayrı ayrı fark hesapla:
  │     ├── Çift başarısızlık (P_F=0) ──► DOUBLE_FAILURE (Sayaçlara eklenmez)
  │     ├── Tam eşitlik (Δ = 0) ──► TIE_NEUTRAL (Sayaçlara eklenmez)
  │     ├── Klasik başarılı, QAOA başarısız ──► Klasik galibiyeti (+1)
  │     ├── QAOA başarılı, Klasik başarısız ──► QAOA galibiyeti (+1)
  │     └── Her ikisi başarılı:
  │           ├── E[C](QAOA) > E[C](Klasik) ──► Klasik galibiyeti (+1)
  │           └── E[C](QAOA) < E[C](Klasik) ──► QAOA galibiyeti (+1)
  │
[Adım 4: Kampanya Düzeyi Hipotez Hükmü - D1, D2, D3]
  │
  ├── Klasik galibiyet her iki baseline'a karşı da >= 26 mı (N_classical >= 26)?
  │     ├── EVET ──► SUPPORTED (Hipotez Desteklendi)
  │     └── HAYIR:
  │           ├── Herhangi bir baseline'a karşı QAOA galibiyeti >= 7 mi (N_qaoa >= 7)?
  │           │     ├── EVET ──► NOT_SUPPORTED (Hipotez Reddedildi)
  │           │     └── HAYIR ──► INCONCLUSIVE (Gri Bölge Belirsizliği)
```

---

### 4.2 Mantıksal Çelişki ve Uç Durum Kontrolleri (Sanity Checks)

Aşağıdaki sentetik tablolar, karar kurallarının mantıksal ve aritmetik tutarlılığını kanıtlamak üzere kurgulanmış yapay kontrollerdir (**kesinlikle gerçek deney verisi değildir**):

| Test No | Senaryo Tanımı | Fikstür Dağılımı ($N=32$) | İşletilen Kural | Beklenen Nihai Statü | Mantıksal Kanıt ve Çelişki Denetimi |
| :---: | :--- | :--- | :---: | :---: | :--- |
| **T1** | **32 Tam Ölçüm (Klasik Hakimiyet):** | 26 Klasik, 6 QAOA, 0 Eşitlik, 0 Eksik | **D1** | **`SUPPORTED`** | $26/32 = \%81.25 \ge \%80$. Dondurulmuş şart tam sağlanır. |
| **T2** | **32 Tam Ölçüm (Gri Bölge):** | 25 Klasik, 6 QAOA, 1 Eşitlik (`TIE_NEUTRAL`) | **D3** | **`INCONCLUSIVE`** | Klasik 25 (< 26), QAOA 6 (< 7). Taraflar eşiğe ulaşamaz; fail-closed belirsizlik. |
| **T3** | **32 Tam Ölçüm (Kuantum Avantajı):** | 25 Klasik, 7 QAOA, 0 Eşitlik | **D2** | **`NOT_SUPPORTED`** | QAOA $7/32 = \%21.875 > \%20$. Hipotez doğrudan reddedilir. |
| **T4** | **31 Tam Ölçüm + 1 Eksik Kuantum Telemetrisi:** | 26 Klasik, 5 QAOA, 1 Eksik Telemetri | **D4** | **`INCONCLUSIVE`** | **D4 en yüksek önceliklidir; D1 işletilemez.** Eksik kanaldan çıkarım yapılamaz. |
| **T5** | **26 Değerlendirilebilir Fikstür ($N_{\text{eval}} = 26$):** | 26 Klasik, 0 QAOA, 6 Çift Başarısızlık | **D1** | **`SUPPORTED`** | **D6 tetiklenmez!** $N_{\text{eval}} = 26$ olduğu için $N_{\text{eval}} < 26$ şartı geçersizdir. Klasik 26 galibiyetle mutlak tabanı tutturur. |
| **T6** | **26 Değerlendirilebilir Fikstür (Rev 1.1 S8 Düzeltmesi):** | 24 Klasik, 2 QAOA, 6 Çift Başarısızlık | **D3** | **`INCONCLUSIVE`** | **D6 yine tetiklenmez ($N_{\text{eval}}=26$).** Karar D6 değil, D3 gri bölgesidir (Klasik < 26, QAOA < 7). |
| **T7** | **25 Değerlendirilebilir Fikstür ($N_{\text{eval}} = 25$):** | 25 Klasik, 0 QAOA, 7 Çift Başarısızlık | **D6** | **`REQUIRES_PROTOCOL_AMENDMENT`** | $N_{\text{eval}} = 25 < 26$. Klasik kalan her şeyi kazansa bile 26'ya ulaşamaz; yönetişim kilitlenir. |
| **T8** | **Çift Klasik Baseline Çelişkisi:** | Greedy'ye karşı 26 Klasik galibiyeti;<br>Randomized'a karşı 7 QAOA galibiyeti | **Model 3-A.1** | **`INCONCLUSIVE`** | Çelişkili hükümde tekil galibiyet ilan edilemez; sonuç belirsiz kalır. |
| **T9** | **İmkânsız Eşzamanlılık:** | 26 Klasik ve 7 QAOA aynı anda | **Matematiksel İmkânsızlık** | **UYGULANAMAZ** | $26 + 7 = 33 > 32$. İki şart aynı 32 fikstürde birlikte gerçekleşemez. |

---

## 5. İnsan Operatör Onay Çizelgesi (Human Decision Table)

Aşağıdaki tablo, insan operatörün bağımsız incelemesine ve yazılı onayına sunulan karar paketinin özetidir.

> [!CAUTION]
> **Hiçbir karar maddesi otomatik onaylı (`APPROVED`) DEĞİLDİR.** İnsan operatör onay vermedikçe bu hükümler dondurulmuş protokol yerine geçemez.

| Karar No | Karar Alanı ve Kural Kodu | Önerilen Varsayılan (Proposed Default) | Alternatif Seçenekler | Bilimsel / Yönetişim Riski | Formal Amendment Gerekli mi? | Onay Durumu |
| :---: | :--- | :--- | :--- | :--- | :---: | :---: |
| **DEC-H42-01** | **Kural Öncelik Hiyerarşisi**<br>(D4 $\to$ D6 $\to$ D1/D2/D3) | D4 kampanya düzeyinde mutlak önceliklidir; eksik kuantum telemetrisinde kampanya durur. | Öncelik sırasını reddet; düz koşullarla devam et. | Kısmi veriden yapay avantaj türetilmesi engellenir. | **HAYIR**<br>(Yorum Kılavuzu) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-02** | **Kural D5'in Reddi**<br>(Kısmi Fikstür Yasağı) | D5 tamamen reddedilir ve iptal edilir; kısmi ölçümle SUPPORTED denilemez. | Kısmi ölçüme dinamik %80 ile izin ver. | D4 ile olan açık kural çelişkisi giderilir. | **HAYIR**<br>(Çelişkili teklif iptali) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-03** | **Çift Başarısızlık ve UNSAT (D7)**<br>(Sabit Payda ve Sınıf Ayrımı) | Sabit payda 32 korunur; çift başarısızlık galibiyet sayılmaz; UNSAT ile özdeşleştirilmez. | Çift başarısızlığı paydadan düşüp dinamik %80 uygula. | Mutlak 26/32 tabanı korunur; çözücü yetersizliği maskelenmez. | **HAYIR** (Öneri için)<br>*(Dinamik payda için EVET)* | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-04** | **Klasik Baseline Referansı**<br>(Dual Baseline) | QAOA, Greedy ve Randomized ile ayrı ayrı kıyaslanır; sanal $\min$ oracle birincil olamaz. | Ön-kayıtlı tekil baseline seç; veya adil portföy modeli kur. | Cherry-picking ve hindsight optimizasyon engellenir. | **HAYIR** (Öneri için)<br>*(Portföy için EVET)* | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-05** | **Dual Baseline Karar Sentezi**<br>(Konjonktif Hüküm) | Model 3-A.1: Klasik hakimiyet için her iki baseline'a karşı da $\ge 26/32$ aranır. | İki ayrı alt-hipoteze böl (H4.2a ve H4.2b). | Çoklu karşılaştırma kaynaklı tip-I hata riski sınırlanır. | **HAYIR**<br>(Yorum Kılavuzu) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-06** | **D6 Tabanı ve Yönetişim Statüsü**<br>($N_{\text{eval}} < 26$) | Mutlak 26/32 tabanı korunur; $N_{\text{eval}} < 26$ hali bilimsel bulgu değil kilitlenmedir. | Dinamik yüzdeye geç. | Araştırma tüzüğünün dondurulmuş tabanı korunur. | **HAYIR** (Öneri için)<br>*(Taban değişirse EVET)* | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-07** | **Eşitlik ve Tolerans (D9 / D9b)**<br>(Katı Eşitsizlik İlkesi) | Katı eşitsizlik ($\Delta > 0$) aranır; gerekçesiz tolerans reddedilir. | Gate G-M3-4B öncesi gürültü analiz notunu zorunlu kıl. | Keyfi toleranslarla yapay üstünlük üretilmesi önlenir. | **HAYIR**<br>(Katı yorum) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-08** | **Fail-Closed Gri Bölge (D3)**<br>(Belirsizlik Hükmü) | Eşikler arasında kalan sonuçlar tarafsızca `INCONCLUSIVE` ilan edilir. | İkincil kriterlerle bir tarafa üstünlük ata. | Bilimsel dürüstlük ve fail-closed prensibi korunur. | **HAYIR**<br>(Yorum Kılavuzu) | `AWAITING_HUMAN_APPROVAL` |

---

## 6. Güvenlik, Çalışma Ağacı İzolasyonu ve Kriptografik Özet Teyidi

1. **Yürütme Sınırı ve Kuantum Avantajı Beyanı:**
   - Bu karar paketi kapsamında **0 yeni kıyaslama / deney** çalıştırılmış, **0 yeni veri** üretilmiş, hiçbir çözücü veya test harness kodu çalıştırılmamıştır (**`NOT_RUN`**).
   - Gate G-M3-4B kapsamındaki 896-vakalık kıyaslama kampanyası kesinlikle **`NOT_AUTHORIZED`** durumundadır.
   - Proje genelinde ve M3 kapsamında kanıtlanmış bir **kuantum avantajı / kuantum hızlanması kesinlikle YOKTUR (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**.
2. **Çalışma Ağacı İzolasyonu:**
   - Ana çalışma kopyasına (`/home/vest/QIT`) dokunulmamış; 26 git status satırı korunmuştur.
   - Tüm çalışma izole worktree (`/home/vest/QIT-worktrees/task-qit-m3-h42-decision-packet-01`) ve `task/TASK_QIT_M3_H42_DECISION_PACKET_01` dalında yürütülmüştür.
3. **Kriptografik Özetler:**
   - `docs/m3/TRACK4_COMPARISON_PROTOCOL.md`: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d` (**DEĞİŞTİRİLMEDİ**)
   - `docs/m3/G_M3_4A_FREEZE_RECORD.md`: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8` (**DEĞİŞTİRİLMEDİ**)
   - `docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md`: GitHub blob `1deba964691d421c3398cd7d313e759efdc5a52a` (**DEĞİŞTİRİLMEDİ**)
