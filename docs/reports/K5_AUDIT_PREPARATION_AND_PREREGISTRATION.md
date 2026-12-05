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
- **K5a:** **K1–K3 merge sonrası dondurulacak.** Dondurma anında aşağıdaki "K1–K3 merge sonrası" ve "K4 sonrası" satırlarının SHA-256'ları yeniden hesaplanır; aradaki her değişiklik paketi geçersiz kılar.

SHA-256 değerleri `origin/main` `f10af4d` ağacında `sha256sum` ile 2026-12-04'te hesaplandı. "Hazır" = bugünkü içerik denetçiye verilebilir; "K1–K3 merge sonrası" = içerik K1/K2/K3 değişiklikleriyle değişmesi beklenir, değer yalnız bilgi amaçlıdır.

| # | Yol | SHA-256 (`f10af4d`) | Durum | Denetim |
|---|---|---|---|---|
| P01 | `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` | `74f2186f22d923e0db155eeb1ce2e038270675c640f91b5f56742593f7a79139` | Hazır | K5b |
| P02 | `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` | `96e54808e2bd56a7f1427c161c1a6e0085f6b3dccbd6e7070e80be7a3c1c328c` | Hazır | K5b |
| P03 | `docs/m3/WP7_A1_FINDINGS_REGISTER.md` | `3f47920270aaf5836f0570a4529e3334c01a015c0e61116107c79cbe1b7cf3b1` | Hazır | K5b |
| P04 | `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md` | `89d954fd9da6cba958750ca210c79c016b55d97b9c23af40d43325cfaae40cfe` | Hazır | K5b |
| P05 | `docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md` | `8517233e1343f4347c560c9e2284ad54ebd45a67234a2f6f21719d2ef50ad148` | Hazır | K5b |
| P06 | `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md` | `671b34f22eaa6ad43e2d1043cc2d8394e892e62737bbb19b43b08599eeb0df7b` | Hazır | K5b |
| P07 | `docs/m3/WP7_A1_EXTERNAL_REVIEW_HANDOFF.md` | `451e2055ca9ffe7ce0180af1117e413fb8f80901e234e6afadd9751cb1983a11` | Hazır | K5b |
| P08 | `docs/m3/WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` | `e054992084358c2d8f7cb83bbac54c95affd0521143924c4cddce2b668557e81` | Hazır | K5b |
| P09 | `docs/m3/WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md` | `4802a8af5df28c5347ce1375b1db377a039de59fb5f93f1b9ffb7312f277e32b` | Hazır | K5b |
| P10 | `docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` | `bb7811fec0b1c7b09a68e8d77ff565c8f4b91ebf5caf37603831918a28db7c5a` | Hazır | K5b |
| P11 | `docs/m3/WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md` | `5632a1ad0ecfb3d07670ef0048b661b67906792675c8b4fd7f14ed64f50e9f63` | Hazır | K5b |
| P12 | `docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md` | `c806ba86383e424e4b171067b3e374e9142cd102639613609250e7f0595f1e62` | Hazır | K5b |
| P13 | `docs/m3/WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md` | `345e70e3b132daf7b79fa70f3b3629e7ff6b526aab1758027876f819c0088ca9` | Hazır | K5b |
| P14 | `docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md` | `a1541909d1e32b643179cb1b9551745aa984e428595cf15807570b128bf89c0e` | Hazır | K5b |
| P15 | `docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md` (NORM-01–12) | `e4228bd6a85336efff39642f5c3e3d71d654aafb7b62ef63a84754b63a5befe2` | Hazır | K5b |
| P16 | `sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md` | `ffce282694f2bb1e0b6ad68b024079009d87cb3e80790af5adeaf480b4be8ae1` | Hazır | K5b |
| P17 | `docs/reports/K5_PRODUCTION_THREAT_MODEL.md` | — (bu PR ile eklenir; merge sonrası hesaplanır) | K1–K3 merge sonrası yeniden doğrulanır | K5a |
| P18 | `deploy/pilot/nginx-qit-pilot.conf` | `f23d7cf202164401c75de17ea2e0aafaec4085a838dda873bc84c5c19097f59c` | K1–K3 merge sonrası | K5a |
| P19 | `deploy/pilot/qit-pilot.service` | `b9882c10bb8bdcb8c2bd77e14a6da39a2f76d96aa4b4729154c67585fe8fd43d` | K1–K3 merge sonrası | K5a |
| P20 | `deploy/pilot/pilot.env.example` | `2b9e63b4348f3abc0ca803b74219547a88d6e0ff7012b464c8369c68c421d553` | K1–K3 merge sonrası | K5a |
| P21 | `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` | `450355a04b3d5e4f28af21b5e982563b58208e90091eb37333ef06544eca292c` | K1–K3 merge sonrası | K5a |
| P22 | `qit_solver/api.py` | `462136818306ba977ed482b837994719a6b88e72271b8d7e8deed7c47e9d077c` | K1–K3 merge sonrası | K5a |
| P23 | `qit_solver/http_execution.py` | `a11f60884d0f5b69abf5360962f12580b2b0b5429718f729cddcb5eac99a8e42` | K1–K3 merge sonrası | K5a |
| P24 | `qit_solver/business/production_v2_snapshots.py` | `6d6f5134883ba7216135f5b9d8f4ee35a4f050be3969fa9b67c754ffa4e36c94` | K1–K3 merge sonrası | K5a |
| P25 | `qit_solver/business/production_v2_execution.py` | `cf3dc64de573ffedbd1d23b2f57145d5b5fca4cc053f2ae3c36347dcfaee4248` | K1–K3 merge sonrası | K5a |
| P26 | `qit_solver/llm_interpreter.py` | `3e40a6f2be097c345c46a53c6a673af4fa68da1aef2edfcef55de926cc7f88c7` | K1–K3 merge sonrası | K5a |
| P27 | `qit_solver/providers/openai_provider.py` | `12afbdc3013ef2ef1fb2ec23ecb70458e0dc9fb4e5ec0b401ae360b8436f084a` | K1–K3 merge sonrası | K5a |
| P28 | `qit_solver/cli.py` | `5e066ecf6494cfcfa71aa5d19cfb774fd85d3e942b4faf5a18fc041fbb85b361` | K1–K3 merge sonrası | K5a |
| P29 | `requirements.txt` | `5ea1ea4c206872cb568d258a67f8188db4ee34af2cdbc8112614932111a774ac` | K1–K3 merge sonrası | K5a |
| P30 | `docs/reports/P6_S1_PILOT_READINESS_AUDIT_REPORT.md` | `e19c992832e342729329a6a1b0de2381a7c4608c0a07fedee19541e0b75ed50b` | Hazır (tarihsel, yalnız localhost; ajan incelemesidir) | K5a bağlam |
| P31 | `docs/PILOT_UAT_RECONCILIATION_AND_GATE_162_TR.md` | `c18dba1932f491c05ef6a4a50af43dd9c01b069007f5556e575457130f324c00` | Hazır (tarihsel, yalnız localhost) | K5a bağlam |
| P32 | `docs/reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md` | `d676a6caf0461fb561e9661d9344771edf44643a8ababf6282e6d76fb540476c` | Hazır (tarihsel) | K5a bağlam |
| P33 | `docs/reports/P4_R4_ISSUE155_OPENBLAS_ROOT_CAUSE_REPORT.md` | `bfde68cf5193754d56b67edae31ab6a8976a2c7b6a8965a185db6015a1ceb5c3` | Hazır (tarihsel) | K5a bağlam |
| P34 | K1 HA/boyutlandırma karar kaydı | — | K1 kararı sonrası (#361) | K5a |
| P35 | K4 kanıt paketi (yük, UAT, rollback; ham çıktı + SHA-256) | — | K4 sonrası | K5a |
| P36 | Dondurulmuş denetim SHA'sı ve paket manifesti | — | K1–K3 merge sonrası | K5a |

Pakete girmeyenler: `DEC-0025` yerel hassas girdisi; şifreli `.gpg` yedekleri; gerçek `htpasswd`, TLS anahtarı, `pilot.env` veya API anahtarları (denetçiye yalnız izin ve konum kanıtı gösterilir; sır içeriği verilmez).

## 7. Açık sahip kararları

Tümü **SAHİP KARARI BEKLİYOR**. Ajan hiçbirini tahminle doldurmaz. (SK-5 … SK-15 verildi, §0; yalnız SK-10 ve SK-11'in aşağıdaki parçaları açık.)

| # | Karar | Kaynak |
|---|---|---|
| SK-10a | Denetçi kim (kurum / bireysel uzman) | #367 soru 2 |
| SK-11a | Denetim bütçesi | #367 soru 2 |

## 8. Doğrulama notu

- `yol:satır` atıfları `git show origin/main:<yol>` ile satır satır karşılaştırıldı; SHA-256 değerleri `f10af4d` ağacında `sha256sum` ile hesaplandı (yöntem ve sayılar PR açıklamasında).
- Bu belge hiçbir test, koşu veya canlı sistem incelemesine dayanmaz; kanıt yalnız depo içeriğidir.
