# Milestone M3 — Gate G-M3-4A İnsan Karar Paketi Taslağı (G_M3_4A_H42_HUMAN_DECISION_PACKET_01)
## Hipotez H4.2 Bilimsel Karar ve Tadil Paketi (Öneri / İnsan Onayı Bekliyor)

> [!IMPORTANT]
> **Yönetişim ve Onay Statüsü:**
> - **Genel Durum:** `DRAFT / PROPOSED / AWAITING_HUMAN_APPROVAL` (Taslak / Öneri / İnsan Operatör Onayı Bekliyor).
> - **Model Tercihi Statüsü:** Kullanıcı H4.2 için **Model C**'yi tercih etmiştir (`USER_PREFERRED`). Ancak bu tercih **`NOT_APPROVED / AWAITING_FORMAL_DECISION`** statüsündedir; normatif protokol değişikliği (`frozen protocol amendment`) veya benchmark icra yetkisi (`Gate G-M3-4B`) teşkil etmez.
> - **Yetki Kapsamı:** Bu belge bir karar yetkisi vermez, normatif protokolü kendiliğinden tadil etmez ve benchmark yürütme yetkisi tanımaz. İnsan operatör henüz hiçbir metodolojik değişikliği veya resmi tadili **onaylamamıştır**.
> - **Rev 1.1 ile İlişki:** İşbu karar paketi `docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md` (Rev 1.1) belgesinin doğrudan yerine geçmemiştir; Rev 1.1 önerilerini, GitHub Issue #37 / #38 bağımsız bilimsel denetim bulgularını, GitHub Issue #41 rework gereksinimlerini ve GitHub Issue #42 kullanıcı tercihi yönetişim çerçevesini tekil, çelişkisiz ve seçenekli bir karar dosyası halinde insan onayına sunmak üzere hazırlanmıştır. Hiçbir madde onaylanmış (`APPROVED`) sayılamaz.

---

### Belge Üst Verileri (Metadata)

- **Belge Kimliği:** `docs/m3/G_M3_4A_H42_HUMAN_DECISION_PACKET_01.md`
- **Belge Türü:** İnsan Onayına Hazır Bilimsel Karar ve Seçenekler Paketi (Decision Packet)
- **Görev Kimliği:** `TASK_QIT_M3_H42_DECISION_PACKET_01` (Rework Görevi: `TASK_QIT_PR40_DUAL_BASELINE_REWORK_01`, GitHub Issue #41; Model C Tercihi Yönetişim Görevi: `TASK_QIT_M3_H42_MODELC_GOVERNANCE_01`, GitHub Issue #42)
- **İlgili PR:** Pull Request #40 (Draft / Taslak)
- **Hedef Kilometre Taşı:** `Milestone M3 — Scaling, Physical Realism, and Competitive Boundaries`
- **Hedef Kapı:** `Gate G-M3-4A / BENCHMARK_PROTOCOL_FREEZE` (Post-Freeze Decision Matrix Harmonization)
- **Hazırlayan Ajan:** `antigravity`
- **Bağımlılıklar:**
  - GitHub Issue #37 (Salt Okunur Bilimsel Protokol Denetimi)
  - GitHub Issue #38 (D6/S8 Eşik Hatası ve Çift Başarısızlık–Baseline Metodolojisi Rework)
  - GitHub Issue #39 (Karar Paketi Hazırlığı)
  - GitHub Issue #41 (Dual-Baseline Karar Çelişkisi ve D7/D6 Kapsam Düzeltmesi)
  - GitHub Issue #42 (Model C Kullanıcı Tercihini Onaysız Yönetişim Taslağına İşleme)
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

Milestone M3 Gate G-M3-4A kapsamında 2026-10-15 tarihinde dondurulan Track 4 Rekabetçi Kıyaslama Protokolü, **Hipotez H4.2 (Enrichment-to-Practical Advantage Translation)** için temel ön-kayıt (pre-registration) kurallarını belirlemiştir. Ancak bu kuralların sınır durumları (edge cases), eksik telemetri davranışı, algoritmik başarısızlıkların maliyete yansıması, eşitlik ve tolerans tanımları ile klasik baseline karşılaştırma yöntemine dair operasyonel kılavuz ihtiyaçları ortaya çıkmıştır.

Rev 1.1 taslağı (`G_M3_4A_H42_DECISION_CLARIFICATION_01.md`) bu boşlukları doldurmak üzere bir karar matrisi teklif etmiş; ardından yürütülen GitHub Issue #37, #38 ve #41 bağımsız bilimsel denetimleri söz konusu matristeki mantıksal, aritmetiksel ve metodolojik riskleri ortaya koymuştur:
1. **İki-Baseline Karar Sentezi ve Model C Kullanıcı Tercihi (Issue #41 & #42):** Protokolde geçen tekil "Classical" ifadesine karşın iki klasik sezgisel (Greedy ve Randomized Search) mevcuttur. PR #40 ilk taslağındaki mantıksal çelişkiler giderilmiş; kullanıcı tercihi doğrultusunda **Model C (Ayrık Alt-Hipotez Raporlaması: H4.2a ve H4.2b)** çalışma tercihi (`USER_PREFERRED / NOT_APPROVED / AWAITING_FORMAL_DECISION`) olarak işlenmiştir. Model A ve Model B alternatifleri değerlendirme seçenekleri olarak korunmuş; Model A'yı doğrudan varsayılan sunan veya iki alt sonucu otomatik tek hükme bağlayan kabuller kaldırılmıştır.
2. **D7 Çift Başarısızlık ve Baseline Bağımlılığı (Issue #41):** `DOUBLE_FAILURE` statüsü fikstürün mutlak bir özelliği olmayıp incelenen baseline çiftine bağımlıdır (QAOA ve Greedy başarısızken Randomized Search başarılı olabilir). Bu durum $N_{\text{eval}}$ ve D6 eşiğinin kapsamını (baseline-özgü vs. kampanya-geneli) doğrudan etkiler.
3. **`VERIFIED_UNSAT` Kanıt Kaynağı Sınırı (Issue #41):** Sezgisel çözücülerin başarısızlığı ($P_F = 0$) problemin çözümsüz (`UNSAT`) olduğunu kanıtlamaz. Task 31B'deki 32 fikstürün tamamı Task 31C'de CP-SAT ve DFS ile kanıtlanmış çözülebilir (`SAT`) örneklerdir. Bağımsız kesin çözücü sertifikası ($T_{\text{unsat}}$) olmaksızın hiçbir fikstüre `VERIFIED_UNSAT` statüsü atanamaz.
4. **D6 / $N_{\text{eval}} = 25$ ve Yönetişim Tercihi (Issue #41):** $N_{\text{eval}} = 25$ durumunda $N_{\text{classical}} \ge 26$ desteği imkânsızlaşır; ancak `REQUIRES_PROTOCOL_AMENDMENT` tek zorunlu mantıksal sonuç değildir. QAOA $\ge 7$ ise `NOT_SUPPORTED` veya `INCONCLUSIVE` sonuçlarının da değerlendirilebileceği, bu kilitlenmenin önerilen bir yönetişim politikası tercihi olduğu açıklığa kavuşturulmalıdır.
5. **Yönetişim Statüsü ve "Formal Amendment" Değerlendirmesi (Issue #41):** İki baseline'ın tekil karara sentezlenmesi, dinamik payda veya D7 sayım kurallarının "yorum kılavuzu" mu yoksa "resmi protokol tadili" mi sayılacağı hususunda kategorik "HAYIR" iddiası kaldırılarak bu takdir insan operatörün yönetişim yetkisine bırakılmalıdır.

---

## 2. Normatif Çekirdek ve Önerilen Semantik Ayrım Matrisi

Dondurulmuş protokol metninde bulunan çekirdek hükümler ile işbu pakette önerilen operasyonel karar adımları arasındaki kesin ayrım aşağıda belgelenmiştir:

| Kural Kodu | Tanım ve Koşul | Normatif Protokol Çekirdeği (`FROZEN_NORMATIVE`) | H4.2 Önerilen Operasyonel Semantik (`PROPOSED_NEW`) | Yasal / Yönetişim Statüsü | Protokol Dayanağı |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **D1** | **Klasik Hakimiyet:**<br>$N_{\text{classical}} \ge 26/32$ ($\ge 80\%$) $\implies$ `SUPPORTED` | $\mathbb{E}[C](\text{QAOA}) > \mathbb{E}[C](\text{Classical})$ across $\ge 80\%$ (at least 26/32) fixtures. | "Öncelik 3A" hiyerarşik adımı, D1 kodu öneridir. Kullanıcı tercihi Model C altında H4.2a ve H4.2b için bağımsız uygulanır; otomatik birleşik tek hüküm üretilmez. Model A/B alternatiflerinde konjonktif işletilir. | **Kısmen Normatif**<br>(Metin: Frozen, Hiyerarşi/Sentez: Proposed) | `TRACK4_COMPARISON_PROTOCOL.md`<br>§8.2 L316, §8.3.2 L334 |
| **D2** | **Kuantum Avantajı:**<br>$N_{\text{qaoa}} \ge 7/32$ ($> 20\%$) $\implies$ `NOT_SUPPORTED` | QAOA achieves lower expected cost than classical heuristics on $> 20\%$ of fixtures under complete telemetry. | "Öncelik 3B" adımı, D2 kodu öneridir. Kullanıcı tercihi Model C altında H4.2a ve H4.2b için bağımsız uygulanır ($N_{\text{qaoa}} \ge 7/32 \implies \text{NOT\_SUPPORTED}$). Model A/B alternatiflerinde disjonktif veya konjonktif uygulanma seçeneklidir. | **Kısmen Normatif**<br>(Metin: Frozen, Hiyerarşi/Sentez: Proposed) | `TRACK4_COMPARISON_PROTOCOL.md`<br>§8.3.2 L339 |
| **D3** | **Gri / Belirsiz Bölge:**<br>$N_{\text{classical}} < 26 \land N_{\text{qaoa}} \le 6$ $\implies$ `INCONCLUSIVE` | Dondurulmuş metinde iki eşik arasındaki boşluk açıkça tanımlanmamıştır. | Bilimsel fail-closed gereği sonucun `INCONCLUSIVE` ilan edilmesi önerilmektedir. Model C altında her iki alt-hipotezde bağımsız işletilir; çapraz baseline uyuşmazlıklarında otomatik birleşik tek hüküm üretilmez. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Metodolojik türetim |
| **D4** | **Zorunlu Telemetri:**<br>Kuantum telemetrisi eksikse $\implies$ `INCONCLUSIVE` | Sampling, decoding veya execution süreleri eksik / `NOT_MEASURED` ise sonuç `INCONCLUSIVE` olur (§8.3.2 L342). | Kampanyayı anında durdurma, D1/D2/D3'ü baypas etme ve tüm veri türlerine yayma yorumu öneridir. | **Kısmen Normatif**<br>(Çekirdek: Frozen, Kapsam: Proposed) | `TRACK4_COMPARISON_PROTOCOL.md`<br>§8.3.2 L342 |
| **D5** | **Kısmi Fikstürlü Destek:**<br>$26 \le N_{\text{eval}} < 32$ iken `SUPPORTED` | Dondurulmuş protokolde kısmi fikstürle SUPPORTED iddiası yer almaz. | D4 ile çeliştiği için Rev 1.1'de askıya alınmıştır; **kesinlikle reddi önerilmektedir**. | **`PROPOSED_REJECTED`**<br>(Uygulanamaz / İptal) | Çelişkili öneri |
| **D6** | **Yetersiz Taban:**<br>$N_{\text{eval}} < 26$ $\implies$ Yönetişim statüsü | Dondurulmuş metin mutlak "at least 26/32" şartını arar; yetersiz tabanda ne yapılacağı yazmaz. | Klasik destek imkânsızlaştığında sonucun deneysel bulgu yerine bir yönetişim kilitlenmesi (`REQUIRES_PROTOCOL_AMENDMENT`) sayılması önerilen bir yönetişim politikasıdır. | **`PROPOSED_NEW`**<br>(Yönetişim tercihi) | Metodolojik türetim |
| **D7** | **Çift Başarısızlık:**<br>$P_F(\text{QAOA})=0 \land P_F(\text{Klasik}_i)=0$ | Tablo 3 L222: $P_F=0 \implies \mathbb{E}[C]=\infty$. Fikstürün dışlanması normatif metinde yazmaz. | Fikstürün ilgili baseline çiftinde galibiyet sayaçlarına eklenmemesi (`TIE_NEUTRAL` ile karıştırılmaksızın) öneridir. Baseline'a göre farklılaşabilir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Tablo 3 L222 türetimi |
| **D8 / D8b** | **Tekil Başarısızlık:**<br>Bir yöntem $P_F=0$ ise diğerine üstünlük | Başarısızlık durumunda maliyetin $\infty$ olduğu belirtilmiştir; doğrudan fikstür üstünlük kuralı yazmaz. | Sonlu maliyet üreten yönteme fikstür üstünlüğü (`COUNTED_AS_*_SUPERIOR`) yazılması öneridir. İlgili baseline bazında işletilir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Tablo 3 L222 türetimi |
| **D9** | **Matematiksel Eşitlik:**<br>$\Delta = 0 \implies$ Sayaçlara eklenmeme | Dondurulmuş metinde kesin eşitlik durumu belirtilmemiştir. | Eşitliğin tarafsız nötr (`TIE_NEUTRAL`) sayılması ve hiçbir sayaca eklenmemesi öneridir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Metodolojik türetim |
| **D9b** | **Gürültü Toleransı:**<br>$0 < \|\Delta\| \le \delta$ | Dondurulmuş metinde hiçbir tolerans yer almaz; katı eşitsizlikler esastır. | Gerekçesiz toleransın reddi; ancak ön-kayıtlı bağımsız yöntem notuyla işletilebilmesi öneridir. | **`PROPOSED_NEW`**<br>(İnsan onayı bekliyor) | Metodolojik türetim |

---

## 3. Temel Karar Alanları, Seçenek Analizi ve Öneriler

Aşağıdaki alt bölümlerde insan operatörün onayına sunulan 5 kritik metodolojik karar alanı, her alan için önerilen varsayılan (öneri), reddedilen alternatifler, bilimsel gerekçeler ve açık seçenekler ayrıntılandırılmıştır.

```
                    ┌──────────────────────────────────────────────┐
                    │  H4.2 Bilimsel Karar Paketi Karar Alanları   │
                    └──────────────────────┬───────────────────────┘
                                           │
         ┌───────────────────┬─────────────┴───────┬───────────────────┐
         ▼                   ▼                     ▼                   ▼
   [Karar 1: D5]       [Karar 2: D7]         [Karar 3: BL]       [Karar 4: D6]
  Kısmi Ölçümle       Çift Başarısızlık       Klasik Baseline      Yetersiz Taban
    SUPPORTED         Baseline Kapsamı        Sentez Modelleri    Yönetişim Statüsü
 (Kesin Reddet)       (Çift Bağımlı)       (Model C: Tercih Edilen; (Öneri Tercihi)
                                            Model A/B: Alternatif)
```

---

### 3.1 Karar Alanı 1 — Kural D5 ve Kısmi Fikstürlerle Değerlendirme

- **Sorun:** Orijinal D5 önerisi, 32 fikstürden yalnızca 26–31 adedi geçerli olduğunda dahi klasik algoritma $\ge 26$ galibiyet alırsa hipotezin `SUPPORTED` ilan edilebilmesini öngörmüştü. Ancak bu kural, zorunlu telemetrisi eksik olan kampanyaları doğrudan `INCONCLUSIVE` yapan normatif D4 kuralıyla (§8.3.2 L342) taban tabana zıttır.
- **Seçenekler:**
  - **Seçenek 1-A (Önerilen Varsayılan — `REJECT_D5`):** D5 kuralı tamamen reddedilir ve iptal edilir. Zorunlu kuantum telemetrisi (sampling, decoding, execution) eksikse dondurulmuş D4 kuralı uygulanır ve tüm kampanya istisnasız **`INCONCLUSIVE`** kalır. Kısmi ölçümle hipotez desteği iddia edilemez.
  - **Seçenek 1-B (Dinamik Kısmi Ölçüm — İnsan Yönetişim Onayına Bağlı):** D4 kuralının kapsamı daraltılarak yalnızca eksik fikstürün geçersiz sayılması ve kalan geçerli fikstürler üzerinden dinamik $\ge 80\%$ oranı aranması. (Dondurulmuş metni tadil etme niteliğindedir; resmi tadil değerlendirmesi gerektirir).
- **Öneri ve Gerekçe:** **Seçenek 1-A önerilir.** Dondurulmuş protokolün temel ön-kayıt ilkesi kuantum kanallarının tam ampirik ölçümüdür. Kısmi veriden avantaj veya dezavantaj türetmek bilimsel geçerliliği zedeler.
- **Kapsam Sınırı Uyarısı:** D4'ün dondurulmuş normatif çekirdeği yalnızca *kuantum telemetrisini* (`quantum sampling, decoding, or execution times`) kapsar. Klasik sezgisel çalıştırma kayıtlarının eksikliği veya harici sistem kesintileri gibi durumlar dondurulmuş metinde doğrudan D4 altında sayılmamıştır; bu durumlar için genel bir fail-closed kuralı işletilmesi yeni bir operasyonel öneridir (`PROPOSED_EXTENDED`).

---

### 3.2 Karar Alanı 2 — Kural D7: Çift Başarısızlık (`DOUBLE_FAILURE`), Baseline Bağımlılığı, $N_{\text{eval}}$ Kapsamı ve `VERIFIED_UNSAT` Kanıt Kaynağı

- **Sorun ve Çift-Baseline Bağımlılığı (Issue #41 Bulgusu):** Rev 1.1 metninde her iki algoritmanın da çözüm üretemediği durumlar ($P_F=0$) matematiksel eşitlik olarak yorumlanmış ve "tie" kavramıyla bir tutulmuştur. Oysa $P_F=0 \implies \mathbb{E}[C]=\infty$ durumu bir maliyet eşitliği değil, fizibilite çöküşüdür. Dahası, iki klasik sezgisel (Greedy ve Randomized Search) bulunduğundan, `DOUBLE_FAILURE` statüsü **tekil bir fikstür sabiti değildir; baseline çiftine özgüdür**:
  - Bir fikstürde QAOA başarısız ($P_F = 0$) ve Greedy başarısız ($P_F = 0$) iken, Randomized Search geçerli bir çözüm bulmuş ($P_F > 0$) olabilir.
  - Bu durumda fikstür $(\text{QAOA}, \text{Greedy})$ çifti için bir `DOUBLE_FAILURE` iken, $(\text{QAOA}, \text{Randomized Search})$ çifti için D8b uyarınca **Klasik Galibiyeti (+1)** olarak kaydedilmelidir.
- **`VERIFIED_UNSAT` Kanıt Kaynağı ve Fixture Üretim Protokolü Sınırı:**
  - Sezgisel algoritmaların (QAOA, Greedy veya Randomized Search) bir fikstürde geçerli çözüm bulamaması, problemin matematiksel olarak çözümsüz (`UNSAT`) olduğunu **kanıtlamaz**; yalnızca kullanılan arama stratejisinin o bütçe içinde başarısız olduğunu gösterir.
  - Kanonik Track 4 protokolünde kullanılan 32 sentetik fikstür ([`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)), Task 31C kapsamında klasik kesin çözücüler (CP-SAT ve DFS) tarafından $0.015\text{ ms}$ ile $0.88\text{ ms}$ arasında çözülerek **fizibilitesi tam kanıtlanmış (SAT) örneklerdir** ($N_{\text{sat}} = 32$).
  - Dolayısıyla, dondurulmuş 32 fikstürlük kümede herhangi bir fikstür için `VERIFIED_UNSAT` statüsü iddia edilemez. Gelecekteki genişletilmiş kampanyalarda bir fikstürün `VERIFIED_UNSAT` sayılabilmesi için Tablo 3 L223 uyarınca klasik kesin çözücüden (CP-SAT/MIP) matematiksel çözümsüzlük refütasyon sertifikası ($T_{\text{unsat}}$) alınması zorunludur. Sezgisel başarısızlığı hiçbir koşulda UNSAT ile özdeşleştirilemez.
- **$N_{\text{eval}}$ ve D6 Eşiği Kapsamı Seçenekleri ve Risk Matrisi:**

| Seçenek | $N_{\text{eval}}$ Tanımı | D6 Eşiği Uygulaması | Bilimsel / Yöntemsel Risk | Yönetişim Değerlendirmesi |
| :--- | :--- | :--- | :--- | :--- |
| **Seçenek 2-A (Önerilen: Sabit Payda 32 / Çift Galibiyetsizlik)** | Payda her iki baseline için sabit $N=32$'dir. $N_{\text{eval}}$ dinamik olarak küçültülmez. | D6 mutlak 26 galibiyet tabanı olarak işler; çift başarısızlıklarda sayaç artmaz. | Çift başarısızlıklar klasik algoritmanın 26 hedefini zorlaştırır; muhafazakârdır. | **Yorum Kılavuzu:** Dondurulmuş 26/32 tabanını birebir korur. |
| **Seçenek 2-B (Baseline-Özgü $N_{\text{eval}}(\text{BL}_i)$)** | $N_{\text{eval}}(\text{Greedy}) = 32 - N_{\text{df}}(\text{G})$<br>$N_{\text{eval}}(\text{Rand}) = 32 - N_{\text{df}}(\text{R})$ | D6 her baseline için ayrı denetlenir ($N_{\text{eval}}(\text{BL}_i) < 26$). | İki baseline'ın paydaları ayrışır; karşılaştırma asimetrik hale gelebilir. | **Yönetişim Takdirine Bağlı:** Payda dinamikleştiği için tadil riski taşır. |
| **Seçenek 2-C (Kampanya-Geneli Kesişim)** | Sadece hem QAOA hem de **her iki klasik sezgisel** birden başarısız olursa fikstür düşülür. | Kampanya düzeyinde tek $N_{\text{eval}}$ hesaplanır. | Kısmi başarısızlıkları maskeleyebilir; sezgiseller arası ayrımı bulanıklaştırır. | **Yönetişim Takdirine Bağlı:** Yeni bir sentez kuralı tanımlar. |

- **Öneri:** **Seçenek 2-A önerilir.** Bu seçenek payda karmaşasını önler, dondurulmuş protokolün mutlak 26/32 şartını korur ve baseline'lar arasında asimetrik payda oluşmasını engeller. Çift başarısızlıklar bağımsız `DOUBLE_FAILURE` kategorisinde açıkça raporlanır.

---

### 3.3 Karar Alanı 3 — Klasik Baseline Referansı ve Karar Sentezi (Model C, Model A, Model B)

- **Sorun:** Dondurulmuş H4.2 önermesinde *"over classical heuristics (Greedy or Randomized Search)"* ifadesi yer almaktadır. Rev 1.1 bu ifadeyi sanal bir oracle $\min(\mathbb{E}[C](\text{Greedy}), \mathbb{E}[C](\text{Randomized Search}))$ olarak kurgulamıştır. Ancak geriye dönük sonradan en iyi sezgiseli seçmek ampirik olarak uygulanamaz bir "hindsight" optimizasyonudur ve cherry-picking riski taşır. Bu nedenle sanal oracle birincil baseline olamaz (`REJECTED_AS_PRIMARY`). QAOA, Greedy ile **ayrı**, Randomized Search ile **ayrı** kıyaslanmalıdır.
- **Kullanıcı Tercihi ve Yönetişim Statüsü (Issue #42):**
  - **Kullanıcı Tercihi:** Kullanıcı, iki klasik baseline karşılaştırması için **Model C**'yi tercih etmiştir (`USER_PREFERRED`).
  - **Yönetişim Ayrımı ve Onay Sınırı:** Kullanıcının tercih beyanı, dondurulmuş protokolün resmi bir tadili (`frozen protocol amendment`) veya normatif bir onay (`APPROVED`) niteliğinde **değildir**. Aynı şekilde Gate G-M3-4B benchmark icra yetkisi vermez. Model C'nin resmi statüsü:
    $$\mathbf{Model\ C} = \mathbf{USER\_PREFERRED\ /\ NOT\_APPROVED\ /\ AWAITING\_FORMAL\_DECISION}$$
  - **Alternatiflerin Korunması:** Model A ve Model B seçenekleri silinmemiş; insan operatörün değerlendirmesine açık bilimsel alternatifler olarak korunmuştur. Model A'yı doğrudan varsayılan kabul eden veya iki alt sonucu otomatik tek hükme bağlayan kabuller kaldırılmıştır.

---

#### Model C (Kullanıcı Tarafından Tercih Edilen Model — Ayrık Alt-Hipotez Raporlaması)
- **Model Statüsü:** `USER_PREFERRED / NOT_APPROVED / AWAITING_FORMAL_DECISION`
- **Hüküm Koşulları ve Bağımsız Sayaçlar:**
  H4.2 tekil bir birleşik hipotez olarak otomatik formülle sonlandırılmaz; iki bağımsız alt-hipoteze ayrılır:
  1. **H4.2a (QAOA vs. Greedy):**
     - Bağımsız 32 fikstürlük sayaç: $N_{\text{classical}}(\text{Greedy})$, $N_{\text{qaoa}}(\text{Greedy})$, $N_{\text{df}}(\text{Greedy})$, $N_{\text{tie}}(\text{Greedy})$ ($N=32$).
     - $N_{\text{classical}}(\text{Greedy}) \ge 26/32$ ($\ge \%80$) $\implies$ **`SUPPORTED`** (Greedy'ye karşı klasik hakimiyet kanıtlandı)
     - $N_{\text{qaoa}}(\text{Greedy}) \ge 7/32$ ($> \%20$) $\implies$ **`NOT_SUPPORTED`** (Greedy'ye karşı kuantum üstünlük eşiği aşıldı)
     - $N_{\text{classical}}(\text{Greedy}) < 26 \land N_{\text{qaoa}}(\text{Greedy}) \le 6 \implies$ **`INCONCLUSIVE`** (Gri bölge / fail-closed belirsizlik)
  2. **H4.2b (QAOA vs. Randomized Search):**
     - Bağımsız 32 fikstürlük sayaç: $N_{\text{classical}}(\text{Rand})$, $N_{\text{qaoa}}(\text{Rand})$, $N_{\text{df}}(\text{Rand})$, $N_{\text{tie}}(\text{Rand})$ ($N=32$).
     - $N_{\text{classical}}(\text{Rand}) \ge 26/32$ ($\ge \%80$) $\implies$ **`SUPPORTED`** (Randomized Search'e karşı klasik hakimiyet kanıtlandı)
     - $N_{\text{qaoa}}(\text{Rand}) \ge 7/32$ ($> \%20$) $\implies$ **`NOT_SUPPORTED`** (Randomized Search'e karşı kuantum üstünlük eşiği aşıldı)
     - $N_{\text{classical}}(\text{Rand}) < 26 \land N_{\text{qaoa}}(\text{Rand}) \le 6 \implies$ **`INCONCLUSIVE`** (Gri bölge / fail-closed belirsizlik)
- **Tekil / Birleşik H4.2 Hükmü Yasağı:**
  - İki alt-hipotez sonucu birbirinin aynı çıksa dahi (ör. her ikisi de `SUPPORTED` veya her ikisi de `NOT_SUPPORTED`) ya da farklı çıksa dahi (ör. H4.2a `SUPPORTED`, H4.2b `NOT_SUPPORTED`), yazılım, çözücü veya test harness tarafından **otomatik tek birleşik H4.2 hükmü üretilmez**.
  - İki alt-sonucun tek bir genel yargıya bağlanması tamamen insan operatörün yazılı bilimsel ve yönetişim kararına bırakılmıştır.
- **Çoklu Karşılaştırma Riski ve Açık İstatistiksel Karar Kapıları (Issue #42 Maddesi):**
  - **Metodolojik Uyarı:** Sonuçların H4.2a ve H4.2b olarak ayrık raporlanması, birden çok hipotez test edilmesinden kaynaklanan **çoklu hipotez / yanlış pozitif (FWER — Family-Wise Error Rate veya FDR — False Discovery Rate enflasyonu)** sorununu kendiliğinden ortadan kaldırmaz. Aynı ampirik veri üzerinde iki bağımsız karşılaştırma yapıldığında, rastlantısal gürültü sebebiyle en az birinde kuantum üstünlüğü veya klasik destek gözlenme olasılığı artar.
  - Dondurulmuş 26/32 ve 7/32 eşiklerini keyfi olarak değiştirmeksizin, bu riskin yönetimi için aşağıdaki seçenekli açık karar kapıları insan operatörün onayına sunulmaktadır:
    - **Kapı 3-C.1 (Ön-Kayıtlı Hipotez Ailesi):** H4.2a ve H4.2b'nin tek bir hipotez ailesi olarak önceden tescil edilmesi (`pre-registered hypothesis family`).
    - **Kapı 3-C.2 (Doğrulayıcı vs. Keşifsel Ayrımı):** Sezgisellerden birinin (ör. Greedy) birincil doğrulayıcı (`confirmatory`), diğerinin (ör. Randomized Search) ikincil keşifsel (`exploratory`) olarak statülendirilmesi; veya her ikisinin eşdeğer doğrulayıcı kabul edilmesi.
    - **Kapı 3-C.3 (FWER/FDR Düzeltmesi veya Hiyerarşik Test Prosedürü):** Aile düzeyinde tip-I hata kontrolü istendiğinde, Bonferroni/Holm düzeltmesi veya kapılı hiyerarşik test yapısının bağımsız bir yöntem notuyla belirlenmesi.
    - **Kapı 3-C.4 (Tekrarlar ve Belirsizlik Yöntem Notu):** 32 fikstürlük deterministik/stokastik dağılımda çoklu çalıştırma (seeds/runs), varyans ve ölçüm belirsizliği için bağımsız yöntem notu gereksinimi.
- **Yönetişim Ayrımı ve Resmi Tadil ("Formal Amendment") İncelemesi:**
  - Model C'nin H4.2'yi iki alt-hipoteze bölmesinin statüsü konusunda iki seçenekli gerekçe insan operatöre sunulmaktadır:
    - *Gerekçe C-Yorum (Operasyonel Yorum Kılavuzu):* Dondurulmuş protokol metninde "Greedy or Randomized Search" ifadesi yer almakta olup, bu iki baseline'ı tekilleştiren normatif bir formül dondurulmamıştır. Dolayısıyla her iki baseline'ı ayrık olarak dondurulmuş 26/32 ve 7/32 kurallarıyla değerlendirmek, metne en sadık ve varsayımsız yorum kılavuzudur.
    - *Gerekçe C-Tadil (Resmi Protokol Tadili):* Dondurulmuş metinde "Hypothesis H4.2" tekil bir başlık altındadır. H4.2'nin resmi olarak H4.2a ve H4.2b şeklinde iki alt-hipoteze bölünmesi yapısal bir değişikliktir. Bu nedenle bağımsız bir `G-M3-4A-AMEND-01` resmi protokol tadil teklifi hazırlanmalı ve insan operatörce imzalanmalıdır.
  - **Ajan Sınırı:** Ajan kendi kendine resmi tadil ilan edemez; takdir insan operatördedir. Gerektiğinde ayrı bir resmi tadil teklif belgesi hazırlanabilir.

---

#### Alternatif Model A (Konjonktif Destek / Disjonktif Kuantum Avantajı)
- **Model Statüsü:** `EVALUATED_ALTERNATIVE` (Alternatif Olarak Korunuyor)
- **Hüküm Koşulları:**
  - **`SUPPORTED`:** Klasik hakimiyet her iki baseline'a karşı da sağlanmalıdır:
    $$N_{\text{classical}}(\text{Greedy}) \ge 26 \quad \land \quad N_{\text{classical}}(\text{Randomized}) \ge 26$$
  - **`NOT_SUPPORTED`:** QAOA tanınan klasik sezgisellerden **herhangi birine** karşı $> \%20$ ($\ge 7/32$) üstünlük sağlarsa hipotez reddedilir:
    $$N_{\text{qaoa}}(\text{Greedy}) \ge 7 \quad \lor \quad N_{\text{qaoa}}(\text{Randomized}) \ge 7$$
  - **`INCONCLUSIVE`:** Yukarıdaki iki durumun da gerçekleşmediği gri bölge:
    $$\left(N_{\text{classical}}(\text{Greedy}) < 26 \lor N_{\text{classical}}(\text{Randomized}) < 26\right) \land \left(N_{\text{qaoa}}(\text{Greedy}) \le 6 \land N_{\text{qaoa}}(\text{Randomized}) \le 6\right)$$
- **Çapraz / Uyuşmaz Durum Davranışı:** Greedy'ye karşı 26 Klasik galibiyeti varken, Randomized Search'e karşı 7 QAOA galibiyeti elde edilirse, QAOA en az bir meşru sezgisel alternatifi aşmış olacağından birleşik sonuç **`NOT_SUPPORTED`** olur.
- **Bilimsel Gerekçe:** H4.2 hipotezi "QAOA'nın klasik sezgisellere pratik üstünlük sağlayamadığı" savıdır. Eğer QAOA, literatürde kabul gören bir klasik sezgisele (Randomized Search) karşı anlamlı bir eşikte ($> \%20$) üstünlük sağlarsa, genel "üstünlük sağlayamaz" iddiası deneysel olarak çürütülmüş sayılır.

---

#### Alternatif Model B (Katı Simetrik Konjonktif Şart)
- **Model Statüsü:** `EVALUATED_ALTERNATIVE` (Alternatif Olarak Korunuyor)
- **Hüküm Koşulları:**
  - **`SUPPORTED`:** Her iki baseline'da da Klasik galibiyet $\ge 26$:
    $$N_{\text{classical}}(\text{Greedy}) \ge 26 \quad \land \quad N_{\text{classical}}(\text{Randomized}) \ge 26$$
  - **`NOT_SUPPORTED`:** Her iki baseline'da da QAOA galibiyeti $\ge 7$:
    $$N_{\text{qaoa}}(\text{Greedy}) \ge 7 \quad \land \quad N_{\text{qaoa}}(\text{Randomized}) \ge 7$$
  - **`INCONCLUSIVE`:** Diğer tüm durumlar (çapraz uyuşmazlıklar, birinde kuantum üstünlüğü varken diğerinde klasik hakimiyet bulunması veya ara değerler).
- **Çapraz / Uyuşmaz Durum Davranışı:** Greedy'ye karşı 26 Klasik, Randomized'a karşı 7 QAOA çıkması durumunda iki sezgisel çatıştığı için sonuç **`INCONCLUSIVE`** kalır.
- **Bilimsel Gerekçe:** Hem destek hem ret hükmü için her iki sezgisel üzerinde tam mutabakat arar. Çelişkili sonuçları ampirik bir belirsizlik olarak ele alır. Geniş bir gri bölge yaratır.

---

### 3.4 Karar Alanı 4 — Kural D6: Yetersiz Örneklem Tabanı ve Yönetişim Statüsü

- **Mutlak Eşik Dokunulmazlığı:** Dondurulmuş protokolün "at least 26/32" mutlak şartı insan operatörün resmi protokol tadili olmaksızın gevşetilemez.
- **Aritmetik Ayrım ($N_{\text{eval}} = 26$ vs. $N_{\text{eval}} = 25$):**
  - **$N_{\text{eval}} = 26$ Hali:** Telemetri tam iken 6 fikstürde çift başarısızlık yaşanmışsa, geriye kalan 26 fikstürün tamamında Klasik üstün gelirse $N_{\text{classical}} = 26 \ge 26$ şartı matematiksel olarak **sağlanabilir**. Bu nedenle $N_{\text{eval}} = 26$ iken D6 tetiklenemez (Rev 1.1 S8 hatasının düzeltilmesi).
  - **$N_{\text{eval}} = 25$ Hali:** Geriye kalan fikstür sayısı 25 olduğunda, Klasik tüm fikstürleri kazansa dahi $N_{\text{classical}} \le 25 < 26$ olacağından `SUPPORTED` şartının sağlanması matematiksel olarak imkânsız hale gelir.
- **Yönetişim Tercihi Ayrımı (Issue #41 Düzeltmesi):**
  - $N_{\text{eval}} = 25$ durumunda sonucun otomatik olarak `REQUIRES_PROTOCOL_AMENDMENT` kilitlenmesine sevk edilmesi **tek zorunlu matematiksel seçenek değildir**.
  - **Alternatif Yönetişim Politikaları:**
    - *Politika 4-A (Önerilen Yönetişim Tercihi — Kilitlenme):* Destek tabanı çöktüğünde otomatik hüküm yürütmesi durdurulur ve dosya insan operatörün yönetişim kararına (`REQUIRES_PROTOCOL_AMENDMENT`) sevk edilir.
    - *Politika 4-B (Standart Kural İşletimi):* Kilitlenme uygulanmaz; dondurulmuş kurallar doğrudan işletilir: `SUPPORTED` zaten imkânsızdır; ancak QAOA $\ge 7$ galibiyet alırsa doğrudan `NOT_SUPPORTED` verilir; QAOA $\le 6$ ise gri bölge kuralı gereği doğal olarak `INCONCLUSIVE` üretilir.
    - *Politika 4-C (Dinamik Oran — Resmi Tadil):* $N_{\text{classical}} / N_{\text{eval}} \ge 0.80$ dinamik paydasına geçilir (resmi protokol tadili zorunludur).
  - **Netleştirme:** `REQUIRES_PROTOCOL_AMENDMENT` bir ampirik bilimsel bulgu olmayıp, otomatik süreci durduran önerilmiş bir **yönetişim politikası tercihidir (`PROPOSED_GOVERNANCE_POLICY`)**.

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

### 4.1 Tutarlı Karar Hiyerarşisi (Kullanıcı Tercihi Model C Temelinde)

Aşağıdaki karar ağacı, kullanıcı tercihi olan **Model C (Ayrık Alt-Hipotez Raporlaması: H4.2a ve H4.2b)** temelinde yapılandırılmıştır; koşullar kesin olarak **çakışmasız ve karşılıklı ayrık (mutually exclusive)** olarak tanımlanmıştır:

```
[Adım 1: Kuantum Telemetri Bütünlüğü - Kural D4]
  │
  ├── Zorunlu kuantum telemetrisi eksik fikstür var mı (N_telemetry_missing > 0)?
  │     ├── EVET ──► Kampanya Sonucu: INCONCLUSIVE (H4.2a ve H4.2b değerlendirmesi durur)
  │     └── HAYIR ──► Adım 2'ye geç
  │
[Adım 2: Değerlendirilebilir Taban ve Yönetişim Denetimi - Kural D6]
  │
  ├── Sabit payda 32 temelinde (veya Politika 4-A uyarınca N_eval < 26 durumunda):
  │     ├── [Politika 4-A seçilirse ve N_eval < 26] ──► REQUIRES_PROTOCOL_AMENDMENT (Yönetişim Kilitlenmesi)
  │     └── [Seçenek 2-A / Politika 4-B temelinde] ──► Adım 3'e geç (Değerlendirme N=32 üzerinden sürer)
  │
[Adım 3: Fikstür Düzeyi Karşılaştırma - Baseline Çiftlerine Özgü Bağımsız Sayım]
  │
  ├── QAOA vs. Greedy için bağımsız sayım:
  │     ├── P_F(QAOA)=0 ve P_F(Greedy)=0 ──► DOUBLE_FAILURE(Greedy) (Sayaçlara eklenmez)
  │     ├── Δ = 0 ──► TIE_NEUTRAL(Greedy) (Sayaçlara eklenmez)
  │     ├── Greedy geçerli çözüm, QAOA başarısız (P_F=0) ──► N_classical(Greedy) += 1
  │     ├── QAOA geçerli çözüm, Greedy başarısız (P_F=0) ──► N_qaoa(Greedy) += 1
  │     └── Her ikisi geçerli:
  │           ├── E[C](QAOA) > E[C](Greedy) ──► N_classical(Greedy) += 1
  │           └── E[C](QAOA) < E[C](Greedy) ──► N_qaoa(Greedy) += 1
  │
  ├── QAOA vs. Randomized Search için bağımsız sayım:
  │     ├── P_F(QAOA)=0 ve P_F(Rand)=0 ──► DOUBLE_FAILURE(Rand) (Sayaçlara eklenmez)
  │     ├── Δ = 0 ──► TIE_NEUTRAL(Rand) (Sayaçlara eklenmez)
  │     ├── Rand geçerli çözüm, QAOA başarısız (P_F=0) ──► N_classical(Rand) += 1
  │     ├── QAOA geçerli çözüm, Rand başarısız (P_F=0) ──► N_qaoa(Rand) += 1
  │     └── Her ikisi geçerli:
  │           ├── E[C](QAOA) > E[C](Rand) ──► N_classical(Rand) += 1
  │           └── E[C](QAOA) < E[C](Rand) ──► N_qaoa(Rand) += 1
  │
[Adım 4: Model C Ayrık Alt-Hipotez Değerlendirmesi - Otomatik Tekil Hüküm Yoktur]
  │
  ├── Hipotez H4.2a (QAOA vs. Greedy) Hükmü:
  │     ├── N_classical(Greedy) >= 26 ──► H4.2a: SUPPORTED (Greedy'ye karşı klasik hakimiyet)
  │     ├── N_qaoa(Greedy) >= 7 ──► H4.2a: NOT_SUPPORTED (Greedy'ye karşı kuantum üstünlük eşiği aşıldı)
  │     └── Aksi (N_classical < 26 ve N_qaoa <= 6) ──► H4.2a: INCONCLUSIVE (Gri bölge / belirsizlik)
  │
  ├── Hipotez H4.2b (QAOA vs. Randomized Search) Hükmü:
  │     ├── N_classical(Rand) >= 26 ──► H4.2b: SUPPORTED (Randomized'a karşı klasik hakimiyet)
  │     ├── N_qaoa(Rand) >= 7 ──► H4.2b: NOT_SUPPORTED (Randomized'a karşı kuantum üstünlük eşiği aşıldı)
  │     └── Aksi (N_classical < 26 ve N_qaoa <= 6) ──► H4.2b: INCONCLUSIVE (Gri bölge / belirsizlik)
  │
  └── BİRLEŞİK H4.2 HÜKMÜ:
        └──► OTOMATİK TEK BİRLEŞİK H4.2 HÜKMÜ ÜRETİLMEZ! İki alt-hüküm bağımsız sunulur; sentez insan operatör kararındadır.
```

> [!NOTE]
> **İnsan Operatör Alternatif Modelleri (Model A veya B) Onaylarsa Adım 4 Akış Değişimi:**
> - İnsan operatör **Model A**'yı seçerse: İki baseline birleştirilerek tekil hüküm üretilir; her ikisinde $N_{\text{classical}} \ge 26$ ise `SUPPORTED`, herhangi birinde $N_{\text{qaoa}} \ge 7$ ise `NOT_SUPPORTED`, aksi `INCONCLUSIVE` olur.
> - İnsan operatör **Model B**'yi seçerse: Katı simetrik kural işletilir; her ikisinde $N_{\text{classical}} \ge 26$ ise `SUPPORTED`, her ikisinde $N_{\text{qaoa}} \ge 7$ ise `NOT_SUPPORTED`, aksi `INCONCLUSIVE` olur.

---

### 4.2 Mantıksal Çelişki ve Uç Durum Kontrolleri (Sanity Checks)

Aşağıdaki sentetik tablolar, karar kurallarının mantıksal, aritmetiksel ve çapraz-baseline tutarlılığını kanıtlamak üzere kurgulanmış yapay kontrollerdir (**kesinlikle gerçek deney verisi değildir**):

| Test No | Senaryo Tanımı | Fikstür Dağılımı ($N=32$) | İşletilen Kural / Model | Beklenen Nihai Statü | Mantıksal Kanıt ve Çelişki Denetimi |
| :---: | :--- | :--- | :---: | :---: | :--- |
| **T1** | **32 Tam Ölçüm (Klasik Hakimiyet):** | Her iki baseline'da da: 26 Klasik, 6 QAOA, 0 Eşitlik | **Model C (Kullanıcı Tercihi)** | **Model C: H4.2a `SUPPORTED`, H4.2b `SUPPORTED`**<br>*(Alternatif Model A/B: `SUPPORTED`)* | $26/32 = \%81.25 \ge \%80$. Her iki alt-hipotezde dondurulmuş klasik destek tabanı bağımsız sağlanır. Otomatik birleşik tekil hüküm üretilmez. |
| **T2** | **32 Tam Ölçüm (Gri Bölge):** | Greedy: 25 Klasik, 6 QAOA, 1 Eşitlik;<br>Rand: 25 Klasik, 6 QAOA, 1 Eşitlik | **Model C (Gri Bölge D3)** | **Model C: H4.2a `INCONCLUSIVE`, H4.2b `INCONCLUSIVE`**<br>*(Alternatif Model A/B: `INCONCLUSIVE`)* | Her iki alt-hipotezde Klasik < 26 ve QAOA < 7. Taraflar eşiğe ulaşamaz; fail-closed belirsizlik. |
| **T3** | **32 Tam Ölçüm (Kuantum Avantajı):** | Her iki baseline'da da: 25 Klasik, 7 QAOA, 0 Eşitlik | **Model C (D2 Eşiği)** | **Model C: H4.2a `NOT_SUPPORTED`, H4.2b `NOT_SUPPORTED`**<br>*(Alternatif Model A/B: `NOT_SUPPORTED`)* | QAOA her iki baseline'a karşı $7/32 = \%21.875 > \%20$ ret eşiğini aşar. Alt-hipotezler bağımsız olarak reddedilir. |
| **T4** | **31 Tam Ölçüm + 1 Eksik Kuantum Telemetrisi:** | 26 Klasik, 5 QAOA, 1 Eksik Telemetri | **D4 (Mutlak Öncelik)** | **H4.2a `INCONCLUSIVE`, H4.2b `INCONCLUSIVE`**<br>*(Tüm modellerde kampanya durur)* | **D4 en yüksek önceliklidir; D1 işletilemez.** Eksik kanaldan ampirik çıkarım yapılamaz; her iki alt-hipotez de belirsiz kalır. |
| **T5** | **26 Değerlendirilebilir Fikstür ($N_{\text{eval}} = 26$):** | Her ikisinde: 26 Klasik, 0 QAOA, 6 Çift Başarısızlık | **D1 (Seçenek 2-A)** | **Model C: H4.2a `SUPPORTED`, H4.2b `SUPPORTED`**<br>*(Alternatif Model A/B: `SUPPORTED`)* | **D6 tetiklenmez!** $N_{\text{eval}} = 26$ olduğu için $N_{\text{eval}} < 26$ şartı geçersizdir. Klasik 26 galibiyetle mutlak tabanı bağımsız tutturur. |
| **T6** | **26 Değerlendirilebilir Fikstür (Rev 1.1 S8 Düzeltmesi):** | Her ikisinde: 24 Klasik, 2 QAOA, 6 Çift Başarısızlık | **D3 (Gri Bölge)** | **Model C: H4.2a `INCONCLUSIVE`, H4.2b `INCONCLUSIVE`**<br>*(Alternatif Model A/B: `INCONCLUSIVE`)* | **D6 yine tetiklenmez ($N_{\text{eval}}=26$).** Karar D6 değil, D3 gri bölgesidir (Klasik < 26, QAOA < 7). |
| **T7** | **25 Değerlendirilebilir Fikstür ($N_{\text{eval}} = 25$, Klasik 25):** | Her ikisinde: 25 Klasik, 0 QAOA, 7 Çift Başarısızlık | **D6 / Politika 4-A vs 4-B** | **Politika 4-A'da: H4.2a/b `REQUIRES_PROTOCOL_AMENDMENT`**<br>*(Politika 4-B'de: H4.2a/b `INCONCLUSIVE`)* | $N_{\text{classical}} \le 25 < 26$ olduğundan `SUPPORTED` imkânsızdır. Politika 4-A gereği yönetişim kilitlenir; Politika 4-B işletilirse doğal gri bölge (`INCONCLUSIVE`) olur. |
| **T8** | **Çift Klasik Baseline Çapraz Senaryosu (Issue #41 & #42):** | Greedy'ye karşı: 26 Klasik, 6 QAOA;<br>Randomized'a karşı: 20 Klasik, 7 QAOA, 5 Nötr | **Model Karşılaştırması** | **Model C (Tercih Edilen): H4.2a `SUPPORTED`, H4.2b `NOT_SUPPORTED` (Otomatik birleşik hüküm yok; insan kararı bekler)**<br>*(Alternatif Model A: `NOT_SUPPORTED`; Alternatif Model B: `INCONCLUSIVE`)* | **Çelişki tamamen giderilmiştir:**<br>- Model C altında: H4.2a `SUPPORTED` ve H4.2b `NOT_SUPPORTED` olarak bağımsız raporlanır; çelişki üretilmez.<br>- Model A altında: $N_{\text{qaoa}}(\text{Rand}) = 7 \ge 7$ olduğu için birleşik sonuç `NOT_SUPPORTED`'dır.<br>- Model B altında: İki sezgisel çatıştığı için sonuç `INCONCLUSIVE`'dir. |
| **T9** | **Tek Baseline İçi Toplam Kısıtı vs. Çapraz Sayaçlar:** | Tek baseline içinde 26 Klasik ve 7 QAOA aynı anda bulunması | **Tek Baseline İçi Aritmetik İmkânsızlık** | **TEK BASELINE İÇİNDE İMKÂNSIZ ($26+7=33>32$)**<br>*(Çapraz Baseline'da MÜMKÜN)* | **Kısıt Açıklaması:** $26 + 7 = 33 > 32$ toplam kısıtı YALNIZCA **aynı baseline'a karşı aynı 32 fikstür** ($N_{\text{classical}}(\text{BL}_i) + N_{\text{qaoa}}(\text{BL}_i) \le 32$) için geçerlidir.<br>**Karşı Örnek:** T8'de görüldüğü üzere Model C altında $N_{\text{classical}}(\text{Greedy})=26$ ve $N_{\text{qaoa}}(\text{Rand})=7$ sayaçları aynı 32 fikstürlük kampanyada eşzamanlı olarak gerçekleşebilir ve iki bağımsız alt hüküm üretir! |
| **T10** | **Baseline-Özgü Çift Başarısızlık Ayrışması:** | Fixture #1: QAOA $P_F=0$, Greedy $P_F=0$, Randomized $P_F>0$ ($C=150\text{ ms}$) | **D7 / D8b Baseline Çifti Ayrımı** | **H4.2a (Greedy) için: `DOUBLE_FAILURE`**<br>**H4.2b (Rand) için: `KLASİK GALİBİYETİ (+1)`** | Çift başarısızlık fikstür-genel bir özellik değildir; baseline çiftine özgüdür. Fikstür Randomized Search için geçerli klasik üstünlük üretir. |
| **T11** | **$N_{\text{eval}} = 25$ İken QAOA Galibiyet Eşiği:** | 7 Çift Başarısızlık ($N_{\text{eval}}=25$), 18 Klasik, 7 QAOA | **D2 vs. D6 Yönetişim Ayrımı** | **Politika 4-B'de: H4.2a/b `NOT_SUPPORTED`**<br>**Politika 4-A'da: `REQUIRES_PROTOCOL_AMENDMENT`** | QAOA 7 galibiyete ulaşmıştır ($7/32 > \%20$). Politika 4-B işletilirse kuantum avantajı doğrudan reddedilir; Politika 4-A işletilirse taban yetersizliğinden yönetişim kilitlenir. |

---

## 5. İnsan Operatör Onay Çizelgesi (Human Decision Table)

Aşağıdaki tablo, insan operatörün bağımsız incelemesine ve yazılı onayına sunulan karar paketinin özetidir.

> [!CAUTION]
> **Hiçbir karar maddesi otomatik onaylı (`APPROVED`) DEĞİLDİR.** Kullanıcının Model C tercih beyanı normatif onay, resmi protokol tadili veya Gate G-M3-4B benchmark icra yetkisi teşkil etmez. İnsan operatör yazılı onay vermedikçe bu hükümler dondurulmuş protokol yerine geçemez. "Formal Amendment Gerekli mi?" değerlendirmesi dahil tüm yasal ve metodolojik statüler insan operatörün yönetişim takdirine bağlıdır.

| Karar No | Karar Alanı ve Kural Kodu | Önerilen Varsayılan / Tercih Edilen Model | Alternatif Seçenekler | Bilimsel / Yönetişim Riski | Formal Amendment Gerekli mi? | Onay Durumu |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: |
| **DEC-H42-01** | **Kural Öncelik Hiyerarşisi**<br>(D4 $\to$ D6 $\to$ D1/D2/D3) | D4 kampanya düzeyinde mutlak önceliklidir; eksik kuantum telemetrisinde kampanya durur. | Öncelik sırasını reddet; düz koşullarla devam et. | Kısmi veriden yapay avantaj türetilmesi engellenir. | **İnsan yönetişim takdirine bağlı**<br>(Yorum kılavuzu olarak değerlendirilmesi önerilir) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-02** | **Kural D5'in Reddi**<br>(Kısmi Fikstür Yasağı) | D5 tamamen reddedilir ve iptal edilir; kısmi ölçümle SUPPORTED denilemez. | Kısmi ölçüme dinamik %80 ile izin ver. | D4 ile olan açık kural çelişkisi giderilir. | **İnsan yönetişim takdirine bağlı**<br>(Çelişkili taslak önerisinin iptalidir) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-03** | **Çift Başarısızlık ve UNSAT (D7)**<br>(Sabit Payda ve Baseline Ayrımı) | Sabit payda 32 korunur; çift başarısızlık galibiyet sayılmaz; baseline çiftine özgü kaydedilir; UNSAT ile özdeşleştirilmez. | Baseline-özgü dinamik payda; veya kampanya-geneli kesişim paydası uygula. | Mutlak 26/32 tabanı korunur; çözücü yetersizliği maskelenmez. | **İnsan yönetişim takdirine bağlı**<br>(Sabit payda: Yorum Kılavuzu; Dinamik payda: Resmi Tadil) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-04** | **Klasik Baseline Referansı**<br>(Dual Baseline) | QAOA, Greedy ve Randomized ile ayrı ayrı kıyaslanır; sanal $\min$ oracle birincil olamaz (`REJECTED_AS_PRIMARY`). | Ön-kayıtlı tekil baseline seç; veya adil portföy modeli kur. | Cherry-picking ve hindsight optimizasyon engellenir. | **İnsan yönetişim takdirine bağlı**<br>(Dual baseline: Yorum Kılavuzu; Portföy: Resmi Tadil) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-05** | **Dual Baseline Karar Sentezi ve Model Tercihi**<br>(Model C vs. Model A / B) | **Model C (`USER_PREFERRED`):** H4.2 iki bağımsız alt-hipoteze (H4.2a: QAOA vs Greedy; H4.2b: QAOA vs Randomized Search) ayrılır. Her biri için 26/32 klasik destek, 7/32 QAOA ret ve ara bölge `INCONCLUSIVE` eşikleri bağımsız işletilir. Otomatik tekil birleşik H4.2 hükmü üretilmez. | **Model A:** Destek için her ikisinde $\ge 26$; Ret için birinde $\ge 7$; aksi `INCONCLUSIVE`.<br>**Model B:** Destek için her ikisinde $\ge 26$; Ret için her ikisinde $\ge 7$; aksi `INCONCLUSIVE`. | Model C çoklu karşılaştırma riskini (FWER/FDR enflasyonu) otomatik çözmez; ön-kayıtlı aile, doğrulayıcı/keşifsel ayrımı veya yöntem notu açık karar kapılarını gerektirir. Model A asimetriktir; Model B geniş gri bölge yaratır. | **İnsan yönetişim takdirine bağlı**<br>(Model C'nin ayrık hipotez yapısı yorum kılavuzu veya resmi tadil sayılabilir; takdir operatördedir) | **`USER_PREFERRED / NOT_APPROVED / AWAITING_FORMAL_DECISION`** |
| **DEC-H42-06** | **D6 Tabanı ve $N_{\text{eval}} < 26$ Statüsü**<br>(Yönetişim Politikası Tercihi) | Mutlak 26/32 tabanı korunur; Politika 4-A uyarınca $N_{\text{eval}} < 26$ hali ampirik bulgu değil yönetişim kilitlenmesidir. | Politika 4-B (Doğal kural işletimi: QAOA $\ge 7$ ise ret, aksi gri bölge); veya Politika 4-C (Dinamik yüzde). | Destek eşiği çöktüğünde yönetişim kontrolü sağlanır; kilitlenmenin tercih olduğu belirtilir. | **İnsan yönetişim takdirine bağlı**<br>(Politika 4-A: Yönetişim kuralı; Dinamik oran: Resmi Tadil) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-07** | **Eşitlik ve Tolerans (D9 / D9b)**<br>(Katı Eşitsizlik İlkesi) | Katı eşitsizlik ($\Delta > 0$) aranır; gerekçesiz tolerans reddedilir. | Gate G-M3-4B öncesi gürültü analiz notunu zorunlu kıl. | Keyfi toleranslarla yapay üstünlük üretilmesi önlenir. | **İnsan yönetişim takdirine bağlı**<br>(Katı yorumlama önerilmektedir) | `AWAITING_HUMAN_APPROVAL` |
| **DEC-H42-08** | **Fail-Closed Gri Bölge (D3)**<br>(Belirsizlik Hükmü) | Eşikler arasında kalan sonuçlar tarafsızca `INCONCLUSIVE` ilan edilir. | İkincil kriterlerle bir tarafa üstünlük ata. | Bilimsel dürüstlük ve fail-closed prensibi korunur. | **İnsan yönetişim takdirine bağlı**<br>(Yorum Kılavuzu niteliğindedir) | `AWAITING_HUMAN_APPROVAL` |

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
