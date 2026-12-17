# K2 — Hesap Açılış Bildirimi (TASLAK)

**Durum:** TASLAK — KVKK metni (§4, §6) ajan taslağıdır ve hukukçu onayı bekliyor; `[DOLDUR]` alanları hesap açılırken doldurulur. Sahip kararı 17 Aralık 2026 (`[KARAR-4]`, sohbet): veri sorumlusu proje sahibi (gerçek kişi), iletişim e-posta + telefon, kullanıcı onayı e-postayla yanıt; KVKK metnini ajan taslak yazar. Depo herkese açık olduğundan ad, e-posta ve telefon depoya yazılmaz. sahip kararı 7 Aralık 2026, #366 yorumu 7490429604 kararları işlendi (pilotta LLM kapalı, günlük saklama, yaşam döngüsü kaydı). Sahip kararı 15 Aralık 2026, [#366 yorumu 7730485718](https://github.com/itopall/QIT/issues/366#issuecomment-7730485718) (`[KARAR-5]`) §6'ya işlendi: talebe 30 gün içinde yazılı yanıt (hukuk teyidi bekliyor) ve günlük satırlarının erken silinmemesi. Yayımlanmış bildirim değildir; hukuki yeterlilik kurumun ilgili birimince değerlendirilir (SK-14 (2), `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §0).
**Kapsam:** #366 (K2), SK-14 (2) "hesap açılışında tek seferlik yazılı bildirim". Davranış beyanları `origin/main` `cb0892a` kodundan doğrulandı (bkz. `K2_ACCOUNT_LIFECYCLE.md` §0); sunucuda koşulmadı.

**Yer tutucu işaretleri:** `[KARAR-n: …]` = sahip kararı bekliyor, metin uydurulmadı. `[DOLDUR: …]` = işletmecinin hesap açarken dolduracağı değer.

**Kullanım:** Aşağıdaki "Bildirim metni" bölümü hesap açılırken parolayla **ayrı kanaldan** kullanıcıya verilir; kullanıcının okuduğu kayda (`K2_ACCOUNT_LIFECYCLE.md` §2 kayıt alanı "bildirim verildi") yazılır. Kayıt tarihini ve bildirim sürümünü içerir.

---

## Bildirim metni

**QIT Solver pilot hesabınız hakkında bildirim** — Sürüm: `[DOLDUR: sürüm/tarih]`

**1. Kim işletiyor.** Hizmeti veri sorumlusu sıfatıyla gerçek kişi `[DOLDUR: veri sorumlusunun adı soyadı]` işletir. İletişim: e-posta `[DOLDUR: e-posta]`, telefon `[DOLDUR: telefon]`.

**2. Hangi veri işlenir.**
- *Hesap bilgisi:* kullanıcı adınız. Parolanız yalnız bcrypt karması olarak saklanır; yönetici sizin adınıza üretir ve size bir kez iletir.
- *WireGuard erişimi:* sunucuya yalnız WireGuard tüneliyle bağlanırsınız. Size sabit bir tünel adresi ayrılır; sunucu, WireGuard genel anahtarınızı ve kullanıcı adınız ↔ tünel adresiniz eşlemesini yalnız yöneticinin okuyabildiği bir dosyada tutar. Özel anahtarınızı kendi cihazınızda üretirsiniz ve cihazınızdan çıkmaz; yöneticiye yalnız genel anahtarınızı gönderirsiniz ve yönetici onu sizinle telefonda teyit eder. Yönetici özel anahtarınızı hiçbir zaman istemez. Kurulum: `docs/wireguard_client_setup_tr.md`.
- *Kullanım verisi:* yüklediğiniz veya yazdığınız üretim/atama verisi, önizleme, çözüm ve senaryo sonuçları. Bu veri **yalnız sunucunun belleğinde** tutulur, diske yazılmaz ve son kayıt veya onay işleminizden en geç **30 dakika** (1800 sn) sonra silinir; servis yeniden başlarsa da kaybolur. Çözüm sonuçlarının kopyası yalnız sizin dışa aktardığınız dosyadır; o dosya sizdedir.
- *Erişim günlüğü (nginx):* her isteğin zamanı, adresi (tünel adresiniz), durum kodu ve **kullanıcı adınız açık yazılır**. Günlüğü yalnız sistem yöneticisi (`root` ve `adm` grubu) okuyabilir. Günlük **30 gün** saklanır, sonra silinir.
- *Uygulama olay günlüğü:* çözüm olaylarında kullanıcı adınız yazılmaz; yalnız kullanıcı adının kısa bir karması (16 hane) yazılır. Karma sunucuya özel gizli bir anahtarla üretilir (`QIT_LOG_HASH_KEY`); bu günlükler **30 gün** saklanır, sonra silinir. Günlükler yalnız sunucuda kalır; merkezi bir günlük sistemine gönderilmez.
- *Çerez:* tarayıcınıza yalnız bir oturum çerezi (`qit_production_v2`, yalnız site işlevi için, 30 dakika) konur; izleme veya reklam çerezi yoktur.

**3. Dış yapay zekâ sağlayıcısı (LLM).** Bu pilotta LLM ile yorumlama **kapalıdır**. Verileriniz yalnız şablon CSV/XLSX dosyalarıyla veya formla girilir; açıklamanız, verileriniz, kullanıcı adınız veya oturum bilgileriniz **hiçbir dış yapay zekâ sağlayıcısına gönderilmez**. "Yorumla" düğmesi yalnız sunucudaki yerel yorumlayıcıyı kullanır. LLM ileride açılırsa önce bu bildirim güncellenir ve size yeniden verilir.

**4. Amaç, hukuki dayanak ve aktarım** *(ajan taslağı; hukukçu onayı olmadan bağlayıcı değildir)*. Bu bildirim 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) m.10 kapsamında aydınlatma amacıyla verilir.
- *Amaç:* pilot hesabınızı açmak ve yönetmek, size çizelgeleme hizmetini sunmak, hizmetin güvenliğini sağlamak (yetkisiz erişimi ve kötüye kullanımı tespit etmek, arızayı gidermek) ve kişisel veri taleplerinizi yanıtlamak.
- *Toplama yöntemi:* hesap açılışında sizden alınan bilgiler (kullanıcı adı, WireGuard genel anahtarı) ve hizmeti kullanırken sunucuda otomatik oluşan kayıtlar (§2).
- *Hukuki sebep:* hesap ve kullanım verisi için KVKK m.5/2-(c) (pilot kullanımına ilişkin sözleşmenin kurulması veya ifasıyla doğrudan ilgili olması); erişim ve olay günlükleri ile hesap yaşam döngüsü kaydı için KVKK m.5/2-(f) (temel hak ve özgürlüklerinize zarar vermemek kaydıyla veri sorumlusunun meşru menfaati: hizmet güvenliği ve denetim izi). Açık rıza istenmez; LLM kapalı olduğundan dış sağlayıcıya aktarım için de rıza gerekmez.
- *Aktarım:* verileriniz üçüncü kişilere aktarılmaz; yalnız kanunen yetkili kurumların talebi halinde ilgili mevzuat çerçevesinde paylaşılabilir. Sunucu kiralık bir makinedir; barındırma sağlayıcısı `[DOLDUR: barındırma sağlayıcısı ve sunucunun bulunduğu ülke]`. Sunucu yurt dışındaysa bu durum KVKK m.9 kapsamında yurt dışına aktarım sayılabilir; dayanağı hukukçu onayıyla buraya yazılmadan hesap açılmaz.

**5. Saklama özeti.**

| Veri | Süre |
| --- | --- |
| Oturum verisi (bellekte) | son kayıt/onaydan en çok 30 dk; yeniden başlatmada silinir |
| nginx erişim günlüğü (kullanıcı adı ve tünel adresi açık) | 30 gün |
| WireGuard eş kaydı (genel anahtar, tünel adresi) | hesap açıkken; kapatmada silinir (yedekte yedek saklama süresince) |
| Uygulama olay günlüğü (kullanıcı adı karması) | 30 gün |
| Hesap yaşam döngüsü kaydı (ad, açılış/askı/iptal tarihi, açan, onaylayan, tünel adresi, bildirim sürümü) | hesap kapandıktan sonra 2 yıl |
| Dışa aktardığınız dosyalar | sizde; sunucuda kopyası yok |

**6. Haklarınız.** Hangi veriniz işlendiğini sorabilirsiniz; hesabınızın kapatılmasını isteyebilirsiniz. Kapatma sonrası erişiminiz kesilir ve bellekteki verileriniz en geç 30 dakikada düşer; günlük satırları saklama süresi dolunca silinir. Talebinize en geç **30 gün** içinde **yazılı** olarak yanıt verilir *(bu süre hukuk biriminin teyidini bekliyor)*. Günlük satırlarınız talep üzerine erken ve tek tek silinmez: uygulama olay günlüğü (sistem günlüğü) tek bir kişinin satırlarını ayrıca silmeye izin vermez; erişim günlüğü de denetim bütünlüğü için bütün olarak saklanır ve elle değiştirilmez. Bu iki günlükteki satırlarınız 30 günlük saklama süresi dolunca kendiliğinden silinir. Yanıtta satırlarınızın en geç hangi tarihte silineceği size bildirilir. KVKK m.11 kapsamındaki haklarınız (verinizin işlenip işlenmediğini öğrenme, bilgi talep etme, amacını öğrenme, aktarıldığı kişileri bilme, düzeltme, silme, itiraz ve zararın giderilmesini isteme) için başvurunuzu §1'deki e-posta adresine yazılı olarak iletirsiniz; kimliğiniz hesap açılışında kullanılan kanaldan ve telefonla teyit edilir. Başvurunuz reddedilir, yanıt yetersiz bulunur veya süresinde yanıt verilmezse Kişisel Verileri Koruma Kurulu'na şikâyet hakkınız vardır (KVKK m.14). *(Ajan taslağı; hukukçu onayı bekliyor.)*

**7. Kurallar.** Hesabınız ve WireGuard tünel yapılandırmanız yalnız size aittir; paylaşmayın ve başka cihaza kopyalamayın. Özel anahtarınızı kimseye göndermeyin; cihaz kaybında hemen bildirin. Parolanızı yazılı iletişimde bırakmayın. Hesap iptal edilirse kullanıcı adı başkasına verilmez. Şüpheli durumu §1'deki e-posta adresine yazın; acil durumda (cihaz kaybı, anahtar sızıntısı şüphesi) ayrıca telefonla arayın.

**8. Kullanıcı onayı kaydı.** Bildirimi aldığınızı, bu bildirimin gönderildiği e-postaya bildirim sürümünü anarak "Bildirimi okudum." diye yanıt vererek teyit edersiniz. Yanıtınızın tarihi ve bildirim sürümü hesap yaşam döngüsü kaydına yazılır (`qit-account.sh --notice`); yanıt gelmeden hesabınız etkinleştirilmez.

---

## Açık kararlar (bu taslağın doldurulması için)

| Kod | Karar | Etki |
| --- | --- | --- |
| ~~KARAR-4~~ | Veri sorumlusu proje sahibi (gerçek kişi); iletişim e-posta + telefon; onay e-postayla yanıt; KVKK metni ajan taslağı (17 Aralık 2026, sohbet). Açık kalan: §4 ve §6 KVKK metninin hukukçu onayı, barındırma ülkesine göre m.9 dayanağı; LLM yeniden açılırsa sağlayıcı ve sözleşme | §1, §4, §6, §7, §8 |
| ~~KARAR-5~~ | Talebe 30 gün içinde yazılı yanıt (hukuk teyidi bekliyor); günlük satırları erken silinmez (15 Aralık 2026, #366 yorumu 7730485718) | §6 |
| ~~KARAR-2~~ | LLM kotası: pilotta LLM kapalı, gerekmez (7 Aralık 2026) | §3 |
| ~~KARAR-K3~~ | Karma anahtarlı (`QIT_LOG_HASH_KEY` zorunlu); journald 30 gün (7 Aralık 2026, #364) | §2, §5 |
| ~~KARAR~~ | Yaşam döngüsü kaydı 2 yıl (7 Aralık 2026, #366) | §5 |
| — | Web alt bilgisindeki "Veriler ve çözücü bu bilgisayarda çalışır." sunucu kurulumunda doğru değil; metin değişikliği ayrı iş | bildirimden bağımsız, arayüz |

Bildirimde **olmayan** ve yazılmaması gereken şeyler: "kurumsal iç yapay zekâ", "KVKK'ya uygundur" gibi doğrulanmamış beyanlar; sağlayıcı saklama süresi iddiası (sözleşme görülmeden); sahibin vermediği hak süreleri.
