# K5 — Bağımsız Dış Denetim Hazırlığı ve Ön Kaydı (K5a üretim + K5b M3/WP7 A1)

**Belge Kimliği:** `docs/reports/K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md`
**Statü:** `DRAFT_PREREGISTRATION` — öneri; bu belgenin merge edilmesi hiçbir kapıyı açmaz veya kapatmaz, denetçi atamaz, A1 statüsünü değiştirmez.
**Tarih:** 2026-12-04
**Bağlı kayıtlar:** #357 (üretim hazırlığı, K1–K7), #367 (K5), #361 (K1), #366 (K2), #364 (K3), PR #365.
**Kanıt tabanı:** `origin/main` `f10af4d`. Tüm `yol:satır` atıfları bu commit üzerinde `git show origin/main:<yol>` ile kontrol edildi.
**Hazırlayan:** Claude (yürütücü ajan). Yapay zekâ çıktısıdır; denetim yerine geçmez (`docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md:190`, `:244`).
**Eş belge:** [`K5_PRODUCTION_THREAT_MODEL.md`](K5_PRODUCTION_THREAT_MODEL.md).

İşaretler: **[D]** doğrulandı (atıflı); **[V]** varsayım; **`SAHİP KARARI BEKLİYOR`** insan operatörün (proje sahibi) vereceği karar — ajan doldurmaz, tahmin etmez.

---

## 0. Karar durumu özeti

| # | Konu | Durum | Kaynak |
|---|---|---|---|
| SK-0 | A1 üretime ön koşul, **tam kapanış** gerekir | Sahip kararı verildi (4 Aralık 2026, sohbette) — #357'ye sahibin kendisi henüz yazmadı | #367 gövdesi "Bağlam" |
| SK-1 | K5a ve K5b'nin ikisi de K6'yı engeller | Sahip kararı verildi (aynı kaynak) | #367 gövdesi "Yapılacak" |
| SK-2 | LLM sağlayıcısı (`/v1/interpret`) üretimde açık kalır | Sahip kararı verildi | #357 |
| SK-3 | Yüksek erişilebilirlik gerekli | Verildi; düzey de verildi (SK-13, 4 Aralık 2026, sohbette): süreç arızası; tek makinede 2 ayrı Uvicorn örneği (ayrı systemd birimi, ayrı Unix soketi; ilk karar metninde `127.0.0.1` portu yazıyordu, PR #387 sonrası uygulama biçimi iki Unix soketidir); nginx yapışkan yönlendirme `hash $remote_user consistent`; oturum imza anahtarı süreç başına; örnek başına `QIT_HTTP_SOLVER_MAX_ACTIVE=2` (toplam 4); RTO ≤ 30 s; çöken örnekteki oturumların kaybı kabul — sahibin kendi kaydı bekleniyor; tehdit modeli §7 | #357, #361 |
| SK-4 | Pilot 10 kullanıcı; iki problem tipi (üretim çizelgeleme, kaynak atama) | Verildi | #357 |
| SK-5 | "Tam kapanış" tanımı | **Verildi (4 Aralık 2026, sohbette): A1 düzeyi** — sahibin kendi kaydı bekleniyor; tanım §2 | Proje sahibi, sohbet (ajan aktarımı) |
| SK-6 | A1 ön koşulunun DEC-0034 gerekçesi | **Verildi (4 Aralık 2026, sohbette) — sahibin kendi kaydı bekleniyor**: Gerekçe **kurumsal güvence**dir: projenin güvenlik olgunluğu, üretime geçmeden önce iki alanda da (K5a üretim servisi, K5b M3/WP7 A1) bağımsız dış denetimle gösterilmelidir. Teknik bağımlılık gerekçesi değildir: `qit_solver` M3/WP7 koduna bağlı değildir ve A1'in en iyi sonucu yalnız A2 sentetik ortamını yetkilendirir. İddia tavanı: A1 kapanışı M3/WP7 çalışma zamanının güvenli olduğunu veya A2–A5'i yetkilendirdiğini iddia etmez (SK-5). | Proje sahibi, sohbet (ajan aktarımı) |
| SK-7 | A1 reddi veya uzun `REWORK` durumunda üretim kapısı | **Verildi (4 Aralık 2026, sohbette)** — kural §3; sahibin kendi kaydı bekleniyor | Proje sahibi, sohbet (ajan aktarımı) |
| SK-8 | K5a uygulamalı test | **Verildi (4 Aralık 2026, sohbette) — sahibin kendi kaydı bekleniyor**: tasarım/yapılandırma/kod incelemesi + canlı öncesi test sunucusunda (D9) VPN üzerinden kimlikli sınırlı uygulamalı test (kullanıcılar arası erişim, kimlik başlığı taklidi, çerez kurcalama, hız/kota aşımı, LLM istem enjeksiyonuyla veri sızdırma); tam sızma testi yok; yetki §4 madde 9 | Proje sahibi, sohbet (ajan aktarımı) |
| SK-9 | K5a bağımsızlık ölçütü | **Verildi (4 Aralık 2026, sohbette) — sahibin kendi kaydı bekleniyor**: §4 olduğu gibi + madde 9 (test yetkisi) | Proje sahibi, sohbet (ajan aktarımı) |
| SK-10 | Aynı denetçi K5a ve K5b | **Verildi (4 Aralık 2026, sohbette) — sahibin kendi kaydı bekleniyor**: izinli, zorunlu değil; aynı denetçi ise iki ayrı rapor, ayrı hüküm ve SHA-256. Denetçinin kimliği: **SAHİP KARARI BEKLİYOR** (§7) | Proje sahibi, sohbet (ajan aktarımı) |
| SK-11 | `BLOCKER_FOR_K6` nihai sınıfı | **Verildi (4 Aralık 2026, sohbette) — sahibin kendi kaydı bekleniyor**: kural §5. Bütçe: **SAHİP KARARI BEKLİYOR** (§7) | Proje sahibi, sohbet (ajan aktarımı) |
| SK-12 | K5b dondurma ve teslim | **Verildi (4 Aralık 2026, sohbette) — sahibin kendi kaydı bekleniyor**: kural §6 | Proje sahibi, sohbet (ajan aktarımı) |
| SK-13 | HA düzeyi | Verildi; bkz. SK-3 | — |
| SK-14 | LLM veri çıkışı, bildirim, sözleşme, anahtar | **Verildi** — Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor. (1) Veri: varsayılan yalnız kullanıcının metni; yapılandırılmış `data` yalnız kullanıcının her seferinde açık onayıyla; sağlayıcı yalnız sunucu izin listesiyle (`QIT_LLM_PROVIDER`) açılır, anahtar varlığı yetmez; istekte kullanıcı adı, çerez, oturum kimliği yok. (2) Bildirim: hesap açılışında tek seferlik yazılı bildirim (LLM çıkışı, günlükte kullanıcı adı 30 gün, erişim yalnız yönetici) + arayüzde LLM düğmesi yanında sürekli uyarı ve `data` için onay kutusu; hukuki yeterlilik kurumun ilgili birimince değerlendirilir. (3) Sözleşme: canlıya geçmeden önce imzalı veri işleme sözleşmesi veya sağlayıcının standart koşullarının kurumca yazılı kabulü K6 ön koşuludur; yetişmezse üretim LLM kapalı (izin listesi boş) başlar, onayla açılır. (4) Anahtar: yalnız `/etc/qit/pilot.env` (`root`, `0600`, `EnvironmentFile`), iki örnek aynı dosya; depo, günlük ve hata gövdesine girmez, alt süreçlere aktarımı #381; hizmete özel ayrı anahtar + sağlayıcıda harcama sınırı; 90 günde bir ve şüphe/personel ayrılışında hemen rotasyon; rotasyonda örnekler birer birer yeniden başlatılır, eski anahtar iptal edilir, kayıt K3 işletim günlüğüne. | Proje sahibi, sohbet (ajan aktarımı); tehdit modeli T-08, T-10 |
| SK-15 | T-06 / T-10 kaydı | Verildi: T-06 #366'ya bağlandı (TCP yüzeyi PR #387 ile kapandı), T-10 #381 (kapandı, PR #385) | Proje sahibi, sohbet (ajan aktarımı) |

> **Onay kaydı kuralı değişti (6 Aralık 2026).** Proje sahibi, #369 yorumu 7460372143 ile K6 §8 S2'yi değiştirdi: sohbette açık talimatla koordinatör Claude oturumunun gönderdiği ve bunu belirten ("Bu yorumu İlker bana yazdırdı") birinci tekil şahıs onay yorumu sahibin onayı sayılır; üçüncü kişi diliyle aktarım hâlâ onay değildir (`K6_PRODUCTION_APPROVAL_PREPARATION.md` §8 S2). Bu tablodaki "sahibin kendi kaydı bekleniyor" ve "ajan aktarımı" ifadeleri 4 Aralık durumunu gösterir ve bilerek değiştirilmedi. Yeni kurala göre onaylı olan tek kapsam #357 yorumu 7460338782'dir (K1 kararları ve WireGuard erişimi); SK-0…SK-15 için ayrı onay yorumu hâlâ bekleniyor. **Kabul edilen risk (K5 denetimine bildirilir):** ajanın yazdığı onay yorumunu sahibin yazdığından ayıran tek iz nottur; denetçi bu izin yeterliliğini değerlendirir (`K5_PRODUCTION_THREAT_MODEL.md` §6).

## 1. Kapsam: K5a ve K5b

### 1.1 K5a — Üretim servisi dış güvenlik denetimi

- **Hedef:** QIT Solver MVP HTTP servisi ve dağıtım yapılandırması, **K1–K3 değişiklikleri birleştikten sonra dondurulacak SHA**'da (§6).
- **Girdi:** Tehdit modeli ([`K5_PRODUCTION_THREAT_MODEL.md`](K5_PRODUCTION_THREAT_MODEL.md)), `deploy/pilot/*`, `qit_solver/` kaynak kodu, K4 kanıtları (yük, UAT, rollback).
- **Asgari sorular (denetçi gerekçeli yanıtlar):**
  1. Tehdit modelindeki güven sınırları (S1–S5) ve saldırgan profilleri (A1–A4) eksiksiz mi; eksik varlık veya sınır var mı?
  2. T-01 … T-12 için mevcut kontroller yeterli mi; "kalan risk" satırları doğru sınıflanmış mı?
  3. Kullanıcılar arası veri ayrımı (K2 #366 sonrası) kimlikli kötü niyetli kullanıcıya karşı yeterli mi?
  4. LLM veri çıkışı ve istem enjeksiyonu kontrolleri (T-08, T-09) yeterli mi?
  5. Seçilen HA modeli (K1 kararı sonrası) yeni hangi tehditleri ekliyor (tehdit modeli §7)?
  6. Yöntem: tasarım ve yapılandırma incelemesi + kaynak kod incelemesi; **sınırlı uygulamalı test** (SK-8: canlı öncesi test sunucusunda, VPN üzerinden kimlikli; tam sızma testi yok; yetki §4 madde 9).
- **Kapsam dışı:** M3/WP7 araştırma çalışma zamanı (K5b'ye aittir); çekirdek sıfır-gün, donanım yan kanalı; VPN altyapısının kendisi [V: VPN sahibi kurumsa ayrı denetlenebilir].

### 1.2 K5b — M3/WP7 A1 güvenlik mimarisi denetimi

- **Hedef:** A1 karar paketi (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`, statü `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`, `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:4`) ve ekleri; 13 bulgu `A1-F-001` – `A1-F-013` (3 CRITICAL, 9 HIGH, 1 MEDIUM; `docs/m3/WP7_A1_FINDINGS_REGISTER.md:33-45`) [D].
- **Mevcut şablon:** Bulgu başına `ADEQUATE` / `INADEQUATE` / `CONDITIONAL` (`docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md:160-178`); genel `RECOMMEND_APPROVAL` / `RECOMMEND_REWORK` / `RECOMMEND_REJECTION` (`:184-187`); bağımsızlık beyanı (`:130-158`); rapor kabul ölçütleri (`:180-190`) [D].
- **Başlangıç:** K5b, K1–K3'ü beklemez; hemen başlayabilir (#367 gövdesi, Risk 1). A1 paketi bugün dondurulabilir (§6).
- **Kapsam dışı:** H4.2 normatif önerileri QAOA–klasik hipotezine aittir (`docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md:40-41`); pakete girmez. M3 kurtarma yasakları (DEC-0023, NORM-02/06, A5) pilot rollback'iyle (K3) karıştırılmaz. `DEC-0025` yerel hassas girdisi açılmaz ve pakete girmez (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:16`).

### 1.3 K6 ile ilişki

**Sahip kararı (SK-1):** K5a **ve** K5b, K6'yı (üretim onayı ve DEC kaydı) engeller. K6 kaydı her iki raporun SHA-256'sını taşır (#367 kabul ölçütü).

## 2. A1 "tam kapanış" tanımı — sahip kararı (A1 düzeyi)

**Statü:** Tanım proje sahibinin 4 Aralık 2026 tarihli kararıdır (SK-5). **Kaynak:** proje sahibi, sohbet; sahibin kendi yazılı kaydı bekleniyor. Ajan aktarımı onay yerine geçmez; kalıcı kayıt için sahibin kendi yorumu veya karar kaydı gerekir (K6 kuralı, `K6_PRODUCTION_APPROVAL_PREPARATION.md` §8 S2).

A1, ancak aşağıdaki **üç koşulun tamamı** sağlandığında üretim kapısı (K6) için "tam kapanmış" sayılır:

| # | Koşul | Kanıt |
|---|---|---|
| C1 | 13 bulgunun (`A1-F-001` – `A1-F-013`) **her biri** bağımsız denetçi tarafından `ADEQUATE` olarak değerlendirilmiştir. | İmzalı denetçi raporu, §3.4 formu doldurulmuş |
| C2 | Denetçinin genel tavsiyesi `RECOMMEND_APPROVAL`'dır. | İmzalı rapor |
| C3 | İnsan operatör A1 karar kaydını doldurmuştur (`docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` §4) ve A1 statüsü yalnız bu kayıtla değişmiştir. | Karar kaydı + commit SHA |

**35 test (`NS-01–25`, `OB-01–10`) tam kapanış koşulu DEĞİLDİR.** Testler A4 kapsamında kalır; mevcut `NOT_RUN` statüleri değişmez ve hiçbir koşulda `PASS` sayılmaz. Üretim kapısı A2–A4 aşamalarına bağlanmaz.

**Tam kapanış sayılmayanlar:** herhangi bir bulguda `CONDITIONAL` veya `INADEQUATE`; genel `CONDITIONAL`, `RECOMMEND_REWORK` veya `RECOMMEND_REJECTION`; insan karar kaydının yokluğu; yapay zekâ incelemesi.

**İddia tavanı:** A1 kapanışı M3/WP7 çalışma zamanının güvenli olduğunu veya A2–A5 aşamalarını yetkilendirdiğini **İDDİA ETMEZ**. Yalnız A1 tasarım kapısının bağımsız denetimden geçtiğini ve insan karar kaydının yapıldığını gösterir. A1'in en iyi sonucu da yalnız A2 sentetik ortamını yetkilendirir (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:388-391`); bu yetki ayrı insan onayı ister.

> [!NOTE]
> **Çelişki notu — çözüldü (SK-5, A1 düzeyi).** Önceki öneride 35 testin koşulmuş ve `PASS` olması koşuldu (eski C2). Bu, A1 aşama tanımıyla çelişiyordu: depodaki M3/WP7 planına göre 35 test "A1 aşamasında koşturulamaz" (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:15`); tam `PASS` koşulu A4 aşamasına bırakılmıştır (`docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md:69`) ve aşamalar katı sıralıdır, her biri ayrı insan onayı ister (`:17-18`; `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:13`). Testleri koşul yapmak, üretimi **A2 → A3 → A4 aşamalarının tamamlanmasına**, yani M3/WP7 çalışma zamanının uygulanmasına bağlardı [D: belge zinciri; süre tahmini yapılmadı]. Sahip, önerilen seçenekler arasından A1 düzeyindeki okumayı seçti (eski seçenek (ii)); testler koşu koşulu olmaktan çıktı, A4'e ait kaldı.

**A1 statüsünün kaydı:** A1 statüsü yalnız insan karar kaydıyla değişir (ör. `A1_ACCEPTED_A2_NOT_AUTHORIZED`; #367 kabul ölçütü). Gerekçe DEC-0034'e yazılır: kurumsal güvence (SK-6, §0).

## 3. A1 reddi veya uzun `REWORK` durumunda üretim kapısı

**Statü: VERİLDİ (SK-7).** Proje sahibi, 4 Aralık 2026, sohbette; ajan önerisi üzerine satır satır kabul edildi. Sahibin kendi yazılı kaydı bekleniyor (ajan aktarımı onay sayılmaz; `K6_PRODUCTION_APPROVAL_PREPARATION.md` §8 S2). Bu ön kayıt A1 sonucu görülmeden önce yazılmıştır; sonuç görüldükten sonra kural değiştirilmez, değişiklik yalnız yeni ve gerekçeli bir sahip kararıyla (DEC) yapılır.

**İlke:** A1 tam kapanışı üretime ön koşuldur (SK-0). Bu yüzden hiçbir satır otomatik bir "A1'siz üretime geçiş" yolu açmaz; A1 kapanmadan üretim kapısı açılmaz. Bekleme süresince K1–K4 işleri paralel sürebilir.

| Durum | Üretim kapısına etkisi | Süre sınırı / yeniden değerlendirme | Karar veren |
|---|---|---|---|
| `RECOMMEND_REJECTION` | Kapı kapalı kalır. Bulgular düzeltilir, A1 yeni denetim turuna girer. | Sonuç tarihinden **30 gün** sonra sahip karar verir: düzelt ve yeniden denetle, ya da yeni DEC ile kapsam değişikliği. | Proje sahibi |
| `RECOMMEND_REWORK`, süre ≤ **4 hafta** | Kapı bekler. Yalnız `REWORK` alan bulgular yeniden denetlenir. | 4 haftanın sonunda yeniden denetim sonucu değerlendirilir. | Proje sahibi |
| `RECOMMEND_REWORK`, süre > **4 hafta** | Kapı bekler; otomatik geçiş yok. | 4. haftada sahip karar verir: beklemeye devam, ya da yeni DEC ile kapsam değişikliği. Beklemeye devam edilirse her 4 haftada bir yeniden karar. | Proje sahibi |
| Bulgu düzeyinde `CONDITIONAL` (genel `APPROVAL` ile) veya genel `CONDITIONAL` | Tam kapanış sayılmaz (§2). Koşullar karşılanır, yalnız o bulgular yeniden denetlenir. | **2 hafta** | Proje sahibi |

Süre gerekçesi [V]: depoda üretim hedef tarihi yok; 4 hafta, 30 gün ve 2 hafta, 10 kullanıcılık pilot için ajanın önerdiği ve sahibin kabul ettiği değerlerdir. Hedef tarih belirlenirse süreler yeni sahip kararıyla gözden geçirilir.

Bilgi notu [D]: #367 analizine göre A1 üretim servisinin değil M3/WP7 çalışma zamanının tasarım kapısıdır ve `qit_solver` o koda bağlı değildir; bu not kararı yönlendirmez, yalnız kayda geçer.

## 4. K5a bağımsızlık ve rapor kabul ölçütü — öneri

**Statü:** A1 ölçütünden (`docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md:130-158`, `:180-190`) uyarlanmış ajan önerisi; **onaylandı** (SK-9, 4 Aralık 2026, sohbette; madde 9 eklendi; sahibin kendi kaydı bekleniyor).

1. **Rol ayrımı:** Denetçi QIT kodunun, dağıtım yapılandırmasının veya bu tehdit modelinin tasarımında, geliştirilmesinde veya yazımında rol almamıştır.
2. **Çıkar çatışması beyanı:** A1 §3.3 şablonu, "M3/WP7 A1 Güvenlik Mimarisi Karar Paketi" yerine "QIT Solver üretim servisi (K5a)" ifadesiyle doldurulur; incelenen commit SHA'sı §6'da dondurulan SHA ile aynıdır.
3. **Kimlik ve imza:** Kurumsal antetli rapor veya doğrulanabilir PGP/SSH imzası; yetkili baş denetçinin tarihli imzası.
4. **Kapsam tamlığı:** Tehdit modelindeki T-01 … T-12 ve §7 (HA) satırlarının her biri değerlendirilir; §1.1'deki asgari sorular gerekçeyle yanıtlanır. Tehdit modelinin dışında bulunan bulgular ayrıca listelenir.
5. **Net hüküm:** Genel tavsiye `RECOMMEND_APPROVAL` / `RECOMMEND_REWORK` / `RECOMMEND_REJECTION` değerlerinden biri; her bulgu §5 biçiminde.
6. **Yapay zekâ yasağı:** Hiçbir yapay zekâ çıktısı veya ajan incelemesi (Claude, Codex, Antigravity, ChatGPT dahil) denetçi raporu yerine sayılmaz. Depodaki önceki "bağımsız" incelemeler ajan veya betik çapraz kontrolüdür ve dış denetim değildir (#367 gövdesi).
7. **Aynı denetçi K5a ve K5b'yi yapabilir mi:** İzinli, zorunlu değil (SK-10). Aynı denetçi ise iki ayrı rapor verir; her birinin kendi hükmü ve SHA-256'sı olur (SK-1).
8. **Rapor bütünlüğü:** Teslim edilen rapor dosyasının SHA-256'sı alınır ve K6 DEC kaydına yazılır.
9. **Test yetkisi (SK-8, SK-9):** Uygulamalı test, proje sahibinin imzaladığı yazılı yetki belgesiyle yapılır: tarih aralığı, hedef, kapsam. Yetki dışı test raporda sayılmaz.

## 5. Bulgu biçimi (K5a ve K5b ortak)

Her bulgu aşağıdaki alanlarla raporlanır. K5b'de A1 şablonundaki `ADEQUATE`/`INADEQUATE`/`CONDITIONAL` değerlendirmesi korunur; aşağıdaki alanlar ona eklenir.

| Alan | Değerler | Açıklama |
|---|---|---|
| Kimlik | `K5A-F-NNN` / `A1-F-NNN` (K5b mevcut kimlikleri korur) | Benzersiz |
| Önem | `CRITICAL` / `HIGH` / `MEDIUM` / `LOW` | Denetçi belirler |
| Engelleyicilik | `BLOCKER_FOR_K6` / `NON_BLOCKING` | Denetçi önerir; nihai sınıfı proje sahibi belirler (SK-11). Düşürme (`BLOCKER_FOR_K6` → `NON_BLOCKING`) yalnız sahibin kendi hesabıyla bulgunun issue'suna yazdığı gerekçeyle ve K6'da açık risk olarak; `CRITICAL` bulgu düşürülemez, yalnız düzeltme + denetçinin yeniden doğrulamasıyla kapanır. Yükseltme gerekçe istemez |
| Tehdit atfı | T-NN veya "model dışı" | Tehdit modeli §5 |
| Kanıt | `yol:satır` + dondurulmuş SHA | Denetçinin gözlemi |
| Sahip | Kişi veya rol | Kapatmadan sorumlu |
| Kayıt | GitHub issue numarası | Her `BLOCKER_FOR_K6` bulgu için **ayrı issue** zorunlu |
| Kapanış kanıtı | PR + merge SHA + test/koşu kanıtı + denetçinin yeniden doğrulaması veya sahibin imzalı risk kabulü | Engelleyici bulgu yalnız kanıtla kapanır |

Kural: `BLOCKER_FOR_K6` bir bulgu açıkken K6 onayı verilemez (#367 kabul ölçütü). `NON_BLOCKING` bulgular K6 kaydında açık risk olarak listelenir.

## 6. Denetim paketi

**Denetlenecek SHA:**
- **K5b:** A1 paketi değişmediği sürece bugünkü değerlerle verilebilir; verildiği commit SHA'sı denetçi beyanına yazılır. Dondurma kuralı (SK-12): paket, denetçiyle sözleşme imzalandığı gün verilir (K1–K3 beklenmez); o anki `origin/main` SHA'sı dondurulur, paket dosyalarının SHA-256 manifesti o SHA'da yeniden hesaplanıp denetçi beyanına ve #367'ye yazılır. Denetim sürerken A1 paketinde değişiklik olursa denetçiye yazılı bildirim + `git diff` + yeni dondurma kaydı; bildirilmeyen değişiklik raporu geçersiz kılar. Paketi ve manifesti ajan hazırlar, teslimi proje sahibi yapar.
- **K5a:** **K3/K4 sunucu provası (#364 kalan koşu, #372) sonrası dondurulacak.** Dondurma anında "K3/K4 sunucu provası sonrası" ve "K4 sonrası" satırları tamamlanır ve tüm SHA-256 değerleri betikle yeniden hesaplanır; aradaki her değişiklik paketi geçersiz kılar.
  - **Sapma notu (16 Aralık 2026, #367):** Bu ön kaydın ilk metni K5a dondurmasını "K3 tasarım 3–6 merge sonrası" diye tanımlıyordu. O koşul PR #402 (`e63e2fa`, 5 Aralık 2026) ve PR #426 (`7071c4c`, 7 Aralık 2026) ile karşılandı; ancak K3'ün açık işi artık kod değil, sunucuda koşudur (systemd altında birimler, `OnFailure=`, rollback provası; K4 #372 ile birlikte) ve bu koşu hata bulursa `deploy/pilot/**` yeniden değişebilir. Kiralık sunucu bütçe nedeniyle ertelendi (#409). Bu yüzden tetikleyici yukarıdaki biçimde yeniden tanımlandı (dondurma provası PR #485 §3, seçenek A; koordinatör görüşü PR #485 incelemesi). **Çıkış koşulu:** denetçi sunucu provasından **önce** seçilirse karar seçenek B'ye döner: K5a o gün dondurulur ve sunucu provasından sonra `--compare-to <ilk dondurma SHA'sı>` ile yeniden dondurulur; aradaki değişiklikler denetçiye yazılı bildirim + `git diff` ile verilir. Bu sapma sahip kararı değil, koordinatör görüşüdür; sahibin bu değişikliği getiren PR'ı merge etmesi onayıdır.

**Yol listesi tek kaynaktan okunur:** [`docs/reports/k5/package_paths.json`](k5/package_paths.json). Aşağıdaki tablo o listenin özetidir; liste değişirse tablo yeniden üretilir. Bu tabloya SHA-256 değeri **yazılmaz**: değerler dondurma anında, dondurulan commit'ten (çalışma ağacından değil) şu betikle hesaplanır ve denetçi beyanına ile #367'ye yazılır:

```bash
/usr/bin/python3 -I scripts/k5_package_manifest.py --sha <DONDURULAN_SHA> --format markdown
```

Betik listedeki bir yolu o commit'te bulamazsa hata verir (çıkış kodu 1). `--format json` makine okunur çıktı, `--scope K5a|K5b` kapsam süzgeci, `--compare-to <SHA>` iki commit arasındaki SHA-256 farkını işaretler (çıkış kodu 3). Testler: `tests/test_k5_package_manifest.py`.

**Durum anlamları:** "Hazır" = içerik bugünkü `origin/main`'de denetçiye verilebilir ve açık K1–K3 işi o dosyayı hedeflemiyor; "K3/K4 sunucu provası sonrası" = K3/K4 sunucu provası (#364 kalan koşu, #372) hata bulursa dondurmadan önce değişebilir: `deploy/pilot/**` ağacının tamamı, sunucuda ilk kez kurulan kilit dosyası, bunlara bağlı kanıt testleri, HTTP yolu (`qit_solver/api.py`, `http_execution.py`, `observability.py`) ve #367'nin kendi atıf yenilemesi (P17); "K4 sonrası" = K4 kanıt paketi bekleniyor. Satır durumları ilk kez 5 Aralık 2026'da `origin/main` `b976a2e` ağacında yazıldı; 16 Aralık 2026'da `2df70dd` ağacında yukarıdaki sapma notuna göre güncellendi ("K3 sonrası" → "K3/K4 sunucu provası sonrası"; "K1 kararı sonrası" kaldırıldı, P34 `DEC-0035` ile "Hazır").

**f10af4d sonrası liste farkları:** P19 `qit-pilot.service` → `qit-pilot@.service` (PR #396, şablon birim); yeni satırlar P37–P48 (`providers/policy.py` #395, `subprocess_env.py` #385, `observability.py` #398, `oom_priority.py` #368, `web/app.js` ve `web/index.html` #395, `logrotate-qit-nginx`, kanıt testleri). P01–P16 (K5b) `f10af4d` ile `b976a2e` arasında bayt düzeyinde değişmedi (betikle doğrulandı, PR gövdesi). `K5_PRODUCTION_THREAT_MODEL.md` içindeki `qit-pilot.service` atıfları hâlâ eski addadır; dondurmadan önce yeniden sabitlenir (P17). **#409 (6 Aralık 2026):** P49–P54 WireGuard erişim katmanı (şablonlar, kullanıcı kurulum belgesi, statik test); tehdit modelinde T-13. **16 Aralık 2026 (#367, dondurma provası PR #485 §4.1):** P55–P78 eklendi (24 dosya: `requirements.lock` ve `requirements-production.in`, hesap askısı ve çıkış, `http_worker.py`, `qit-release.sh`, sağlık denetimi, alarm ve e-posta kanalı, günlük saklama ve iletim, iki bölgeli hız sınırı, kanıt testleri). 17'si `0bff82d`'den önce eklenmişti; eksiklik yalnız eskime değildi. Bunu önlemek için `deploy/pilot/**` ağacındaki her dosya ya listede ya da `package_paths.json` içindeki `dislananlar` listesinde gerekçesiyle durur; `tests/test_k5_package_manifest.py` bunu ve bu tablonun listeyle aynı olduğunu denetler. Bu güncelleme dondurma **değildir**; tehdit modeli (P17) bu değişiklikte tazelenmedi.

| # | Yol | SHA-256 | Durum | Denetim | Not |
|---|---|---|---|---|---|
| P01 | `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P02 | `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P03 | `docs/m3/WP7_A1_FINDINGS_REGISTER.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P04 | `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P05 | `docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P06 | `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P07 | `docs/m3/WP7_A1_EXTERNAL_REVIEW_HANDOFF.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P08 | `docs/m3/WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P09 | `docs/m3/WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P10 | `docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P11 | `docs/m3/WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P12 | `docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P13 | `docs/m3/WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P14 | `docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P15 | `docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md` | dondurma anında betikle hesaplanır | Hazır | K5b | NORM-01–12 |
| P16 | `sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md` | dondurma anında betikle hesaplanır | Hazır | K5b |  |
| P17 | `docs/reports/K5_PRODUCTION_THREAT_MODEL.md` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | tazeleme dondurmadan hemen önce, dondurulan SHA'ya göre (PR #485 §5; koordinatör N4: satır 82 oturum sonlandırma, satır 149 kilit dosyası); yol:satır atıfları yeniden sabitlenir; qit-pilot.service atıfları qit-pilot@.service olmalı; #523: üçüncü taraf LLM alıcısı OpenAI değil Anthropic (kapsam, V5 OPENAI_API_KEY → ANTHROPIC_API_KEY, veri akışı "OpenAI Responses API" → Anthropic Messages API, openai_provider.py atıfları anthropic_provider.py'ye) |
| P18 | `deploy/pilot/nginx-qit-pilot.conf` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | K1 #361 → PR #396; K3 #364 → PR #398, #402; #409 → PR #415; sunucu provası değiştirebilir |
| P19 | `deploy/pilot/qit-pilot@.service` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | eski adı qit-pilot.service; K1 #361 → PR #396 ile şablon birime dönüştü; K3 #364 → PR #402 |
| P20 | `deploy/pilot/pilot.env.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | K1 #361 → PR #396, #397, #405; K2 #366 → PR #422; sunucu provası değiştirebilir |
| P21 | `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | K3 #364 → PR #402, #426 ve sonraki PR'lar değiştirdi; sunucu provası değiştirebilir |
| P22 | `qit_solver/api.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | K2 #366 → PR #395, #422; K3 #364 → PR #398, #406; #467 → PR #469 |
| P23 | `qit_solver/http_execution.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | K3 #364 → PR #398; #372 → PR #471 (HTTP CP-SAT süre bütçesi); #467 → PR #469 |
| P24 | `qit_solver/business/production_v2_snapshots.py` | dondurma anında betikle hesaplanır | Hazır | K5a | f10af4d sonrası değişti (K2 #387); açık K1–K3 işi bu dosyayı hedeflemiyor, dondurmada betik doğrular |
| P25 | `qit_solver/business/production_v2_execution.py` | dondurma anında betikle hesaplanır | Hazır | K5a | f10af4d sonrası değişti (#385 alt süreç ortamı); açık K1–K3 işi hedeflemiyor |
| P26 | `qit_solver/llm_interpreter.py` | dondurma anında betikle hesaplanır | Hazır | K5a | K2 #395 değiştirdi (veri onayı, sağlayıcı izin listesi) |
| P27 | `qit_solver/providers/anthropic_provider.py` | dondurma anında betikle hesaplanır | Hazır | K5a | #523: OpenAI sağlayıcısının yerini aldı |
| P28 | `qit_solver/cli.py` | dondurma anında betikle hesaplanır | Hazır | K5a |  |
| P29 | `requirements.txt` | dondurma anında betikle hesaplanır | Hazır | K5a | f10af4d sonrası: opentelemetry-api sabitlemesi (#383, #384) |
| P30 | `docs/reports/P6_S1_PILOT_READINESS_AUDIT_REPORT.md` | dondurma anında betikle hesaplanır | Hazır | K5a | tarihsel, yalnız localhost; ajan incelemesidir; bağlam |
| P31 | `docs/PILOT_UAT_RECONCILIATION_AND_GATE_162_TR.md` | dondurma anında betikle hesaplanır | Hazır | K5a | tarihsel, yalnız localhost; bağlam |
| P32 | `docs/reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md` | dondurma anında betikle hesaplanır | Hazır | K5a | tarihsel; bağlam |
| P33 | `docs/reports/P4_R4_ISSUE155_OPENBLAS_ROOT_CAUSE_REPORT.md` | dondurma anında betikle hesaplanır | Hazır | K5a | tarihsel; bağlam |
| P34 | K1 HA/boyutlandırma karar kaydı (#361); dosya değil; sources/decisions/DEC-0035-k1-production-sizing.md ile kapandı (14 Aralık 2026) | dondurma anında betikle hesaplanır | Hazır | K5a |  |
| P35 | K4 kanıt paketi (yük, UAT, rollback; ham çıktı + SHA-256); dosya değil | dondurma anında betikle hesaplanır | K4 sonrası | K5a |  |
| P36 | dondurulmuş denetim SHA'sı ve bu betiğin çıktısı (manifest); dosya değil | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a |  |
| P37 | `qit_solver/providers/policy.py` | dondurma anında betikle hesaplanır | Hazır | K5a | yeni (K2 #395): LLM sağlayıcı izin listesi |
| P38 | `qit_solver/subprocess_env.py` | dondurma anında betikle hesaplanır | Hazır | K5a | yeni (#385): alt süreç ortamı izin listesi, T-10 |
| P39 | `qit_solver/observability.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #398, #406): çözüm olay günlüğü, X-Request-ID, /ready |
| P40 | `qit_solver/oom_priority.py` | dondurma anında betikle hesaplanır | Hazır | K5a | yeni (#368): alt süreç OOM önceliği; güvenlik kapısı değil, iyileştirme |
| P41 | `qit_solver/web/app.js` | dondurma anında betikle hesaplanır | Hazır | K5a | K2 #395: LLM uyarısı ve veri onay kutusu |
| P42 | `qit_solver/web/index.html` | dondurma anında betikle hesaplanır | Hazır | K5a | K2 #395: LLM uyarısı ve veri onay kutusu |
| P43 | `deploy/pilot/logrotate-qit-nginx` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni; nginx günlük döndürme (K3 #364) |
| P44 | `tests/test_subprocess_env_allowlist.py` | dondurma anında betikle hesaplanır | Hazır | K5a | kanıt testi: T-10 kanıtı |
| P45 | `tests/test_k2_llm_data_controls.py` | dondurma anında betikle hesaplanır | Hazır | K5a | kanıt testi: K2 veri çıkışı denetimleri |
| P46 | `tests/test_k1_two_instance_ha.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | kanıt testi: K1 iki örnekli HA (K1 #361 → PR #396) |
| P47 | `tests/test_k3_ready_and_event_log.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | kanıt testi: K3 /ready ve olay günlüğü (K3 #364 → PR #398) |
| P48 | `tests/test_k3_unit_hardening.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | kanıt testi: systemd birim sertleştirme |
| P49 | `deploy/pilot/wireguard/wg0.conf.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (#409 → PR #415): sunucu WireGuard arayüzü şablonu (T-13); kiralık sunucuda ilk kez kurulur |
| P50 | `deploy/pilot/wireguard/qit-client.conf.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (#409 → PR #415): kullanıcı istemci şablonu (bölünmüş tünel) |
| P51 | `deploy/pilot/nftables-qit-wireguard.conf` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (#409 → PR #415): güvenlik duvarı; dışarıya yalnız UDP 51820 ve TCP 22 (S1, T-13) |
| P52 | `deploy/pilot/nginx-after-wireguard.conf` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (#409 → PR #415): nginx wg0'dan sonra başlar (fail-closed) |
| P53 | `docs/wireguard_client_setup_tr.md` | dondurma anında betikle hesaplanır | Hazır | K5a | yeni #409: kullanıcı kurulum belgesi |
| P54 | `tests/test_409_wireguard_access.py` | dondurma anında betikle hesaplanır | Hazır | K5a | kanıt testi: #409 statik şablon denetimleri |
| P55 | `requirements.lock` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #426): üretim bağımlılık kilidi; qit-release.sh varsayılan kurulum kaynağı, tedarik zinciri yüzeyi |
| P56 | `requirements-production.in` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #426): kilit dosyasının girdisi |
| P57 | `qit_solver/account_suspension.py` | dondurma anında betikle hesaplanır | Hazır | K5a | yeni (K2 #366 → PR #422): askıdaki kullanıcının /v1 isteklerini fail-closed reddeder |
| P58 | `deploy/pilot/qit-account.sh` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K2 #366 → PR #422, #425): hesap açma/askıya alma, WireGuard eşi ekleme/kaldırma; yönetici yetkisiyle çalışır |
| P59 | `qit_solver/web/session.js` | dondurma anında betikle hesaplanır | Hazır | K5a | yeni (K2 #366 → PR #425): çıkış (logout) akışı |
| P60 | `qit_solver/http_worker.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | #96 (bağlam); #430 → PR #456, #372 → PR #471: HTTP isteği başına çözücü alt süreci, kullanıcı girdisini ayrıştırır; RLIMIT_AS sınırını P23 koyar; HTTP yolu (P23 ile aynı gerekçe): K4 yük koşusu (#372) sunucuda hata bulursa değişebilir |
| P61 | `deploy/pilot/qit-release.sh` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402, #426): sürüm dizinleri, rollback, kilit dosyasından kurulum |
| P62 | `deploy/pilot/qit-healthcheck.sh` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402, #406; #409 → PR #415): sağlık denetimi ve http_401 alarmı |
| P63 | `deploy/pilot/qit-healthcheck.service` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402) |
| P64 | `deploy/pilot/qit-healthcheck.timer` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402) |
| P65 | `deploy/pilot/healthcheck.env.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402, #406; #409 → PR #415) |
| P66 | `deploy/pilot/qit-alert.sh` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402, #406): alarm kanalı |
| P67 | `deploy/pilot/qit-alert@.service` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402) |
| P68 | `deploy/pilot/qit-alert-mail.sh` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #426): e-posta alarm kanalı |
| P69 | `deploy/pilot/alert.env.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402, #426): e-posta kimlik bilgisi yapılandırması (sır içermez) |
| P70 | `deploy/pilot/journald-qit.conf` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402, #426): günlük saklama (30 gün); kişisel veri saklama yüzeyi |
| P71 | `deploy/pilot/nginx-qit-k4-log.conf` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402): nginx qit_k4 günlük biçimi |
| P72 | `deploy/pilot/journal-upload-qit.conf.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402): merkezi günlük iletimi (varsayılan kapalı); açılırsa veri sunucu dışına çıkar |
| P73 | `deploy/pilot/rsyslog-qit-forward.conf.example` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K3 #364 → PR #402): merkezi günlük iletimi (varsayılan kapalı) |
| P74 | `deploy/pilot/nginx-rate-limit-two-zones.example.conf` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | yeni (K1 #361 → PR #405): iki bölgeli hız sınırı; tehdit modeli atıf yapıyor |
| P75 | `tests/test_k2_logout_suspension.py` | dondurma anında betikle hesaplanır | Hazır | K5a | kanıt testi: çıkış ve askı (K2 #366 → PR #422, #425) |
| P76 | `tests/test_467_live_queue_position.py` | dondurma anında betikle hesaplanır | Hazır | K5a | kanıt testi: başkasının veya bilinmeyen kuyruk jetonu aynı 404'ü alır (#467 → PR #469) |
| P77 | `tests/test_k3_ops_alerting_logging_release.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | kanıt testi: alarm, günlük, sürüm (K3 #364 → PR #402, #426) |
| P78 | `tests/test_k3_requirements_lock_and_mail.py` | dondurma anında betikle hesaplanır | K3/K4 sunucu provası sonrası | K5a | kanıt testi: kilit dosyası ve e-posta alarmı (K3 #364 → PR #426) |

Pakete girmeyenler: `deploy/pilot/**` altındaki yalnız localhost dosyaları (`package_paths.json` → `dislananlar`, gerekçeleriyle); `DEC-0025` yerel hassas girdisi; şifreli `.gpg` yedekleri; gerçek `htpasswd`, TLS anahtarı, `pilot.env`, API anahtarları, gerçek `/etc/wireguard/wg0.conf` (kullanıcı ↔ tünel adresi eşlemesi) veya WireGuard özel anahtarları (denetçiye yalnız izin ve konum kanıtı gösterilir; sır içeriği verilmez).

## 7. Açık sahip kararları

Tümü **SAHİP KARARI BEKLİYOR**. Ajan hiçbirini tahminle doldurmaz. (SK-5 … SK-15 verildi, §0; yalnız SK-10 ve SK-11'in aşağıdaki parçaları açık.)

| # | Karar | Kaynak |
|---|---|---|
| SK-10a | Denetçi kim (kurum / bireysel uzman) | #367 soru 2 |
| SK-11a | Denetim bütçesi | #367 soru 2 |

## 8. Doğrulama notu

- `yol:satır` atıfları `git show origin/main:<yol>` ile satır satır karşılaştırıldı; SHA-256 değerleri `f10af4d` ağacında `sha256sum` ile hesaplandı (yöntem ve sayılar PR açıklamasında).
- Bu belge hiçbir test, koşu veya canlı sistem incelemesine dayanmaz; kanıt yalnız depo içeriğidir.
