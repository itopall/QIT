# K2 — Hesap Açılış Bildirimi (TASLAK)

**Durum:** TASLAK — sahip kararları bekliyor. Yayımlanmış bildirim değildir; hukuki yeterlilik kurumun ilgili birimince değerlendirilir (SK-14 (2), `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §0).
**Kapsam:** #366 (K2), SK-14 (2) "hesap açılışında tek seferlik yazılı bildirim". Davranış beyanları `origin/main` `cb0892a` kodundan doğrulandı (bkz. `K2_ACCOUNT_LIFECYCLE.md` §0); sunucuda koşulmadı.

**Yer tutucu işaretleri:** `[KARAR-n: …]` = sahip kararı bekliyor, metin uydurulmadı. `[DOLDUR: …]` = işletmecinin hesap açarken dolduracağı değer.

**Kullanım:** Aşağıdaki "Bildirim metni" bölümü hesap açılırken parolayla **ayrı kanaldan** kullanıcıya verilir; kullanıcının okuduğu kayda (`K2_ACCOUNT_LIFECYCLE.md` §2 kayıt alanı "bildirim verildi") yazılır. Kayıt tarihini ve bildirim sürümünü içerir.

---

## Bildirim metni

**QIT Solver pilot hesabınız hakkında bildirim** — Sürüm: `[DOLDUR: sürüm/tarih]`

**1. Kim işletiyor.** Hizmeti `[KARAR-4: veri sorumlusu kurum/birim adı ve iletişim]` işletir.

**2. Hangi veri işlenir.**
- *Hesap bilgisi:* kullanıcı adınız. Parolanız yalnız bcrypt karması olarak saklanır; yönetici sizin adınıza üretir ve size bir kez iletir.
- *WireGuard erişimi:* sunucuya yalnız WireGuard tüneliyle bağlanırsınız. Size sabit bir tünel adresi ayrılır; sunucu, WireGuard genel anahtarınızı ve kullanıcı adınız ↔ tünel adresiniz eşlemesini yalnız yöneticinin okuyabildiği bir dosyada tutar. Özel anahtarınızı kendi cihazınızda üretirsiniz ve cihazınızdan çıkmaz; yöneticiye yalnız genel anahtarınızı gönderirsiniz ve yönetici onu sizinle telefonda teyit eder. Yönetici özel anahtarınızı hiçbir zaman istemez. Kurulum: `docs/wireguard_client_setup_tr.md`.
- *Kullanım verisi:* yüklediğiniz veya yazdığınız üretim/atama verisi, önizleme, çözüm ve senaryo sonuçları. Bu veri **yalnız sunucunun belleğinde** tutulur, diske yazılmaz ve son kayıt veya onay işleminizden en geç **30 dakika** (1800 sn) sonra silinir; servis yeniden başlarsa da kaybolur. Çözüm sonuçlarının kopyası yalnız sizin dışa aktardığınız dosyadır; o dosya sizdedir.
- *Erişim günlüğü (nginx):* her isteğin zamanı, adresi (tünel adresiniz), durum kodu ve **kullanıcı adınız açık yazılır**. Günlüğü yalnız sistem yöneticisi (`root` ve `adm` grubu) okuyabilir. Günlük **30 gün** saklanır, sonra silinir.
- *Uygulama olay günlüğü:* çözüm olaylarında kullanıcı adınız yazılmaz; yalnız kullanıcı adının kısa bir karması (16 hane) yazılır. `[KARAR-K3: karmanın anahtarlı olup olmayacağı (QIT_LOG_HASH_KEY) ve journald saklama süresi — anahtarsızsa küçük kullanıcı kümesinde karma geri çözülebilir]`.
- *Çerez:* tarayıcınıza yalnız bir oturum çerezi (`qit_production_v2`, yalnız site işlevi için, 30 dakika) konur; izleme veya reklam çerezi yoktur.

**3. Dış yapay zekâ sağlayıcısına (LLM) ne gider, ne gitmez.**
- Varsayılan olarak LLM **kapalıdır**. Sunucuda `QIT_LLM_PROVIDER` izin listesi boşsa "LLM ile Yorumla" görünmez ve hiçbir şey dışarı çıkmaz. Yönetici API anahtarını tanımlasa bile izin listesi boş olduğu sürece sağlayıcı açılmaz.
- LLM açıksa ve **siz** "LLM ile Yorumla"ya basarsanız, **yazdığınız açıklama metni** dış (üçüncü taraf) sağlayıcıya gönderilir. Metne kişisel veya gizli bilgi yazmayın.
- Form/içe aktarılmış veri (`data`) **varsayılan olarak gitmez**. Yalnız "Form verilerini de sağlayıcıya göndermeyi onaylıyorum" kutusunu o istek için işaretlerseniz gider ve onay her istekten sonra kalkar. Giden alanlar tanınan problem alanlarıdır; `metadata` hiç gitmez. Yanıttaki `data_sent_to_provider` verinin gidip gitmediğini gösterir.
- Kullanıcı adınız, çereziniz ve oturum kimliğiniz sağlayıcıya **gönderilmez**.
- Yerel yorumlayıcı ("Yorumla") hiçbir şeyi dışarı göndermez.
- Sağlayıcı: `[KARAR-4: sağlayıcı adı]`; veri işleme sözleşmesi veya sağlayıcı koşullarının kurumca yazılı kabulü: `[KARAR-4: durum]`. Bu dayanak yoksa üretimde LLM kapalı başlar.
- Sağlayıcı tarafındaki saklama: istek `store=False` ile gönderilir; sağlayıcının kendi günlük/saklama koşulları için bkz. `[KARAR-4: sözleşme/koşul bağlantısı]`.
- Kullanıcı başına LLM kullanım sınırı ve aylık maliyet: `[KARAR-2: kota ve maliyet sınırı]`.

**4. Hukuki dayanak ve aktarım.** `[KARAR-4: KVKK m.5 dayanağı, aydınlatma ve (varsa) yurt dışı aktarım koşulu]`. Bu başlığın metni kurumun hukuk birimince yazılır.

**5. Saklama özeti.**

| Veri | Süre |
| --- | --- |
| Oturum verisi (bellekte) | son kayıt/onaydan en çok 30 dk; yeniden başlatmada silinir |
| nginx erişim günlüğü (kullanıcı adı ve tünel adresi açık) | 30 gün |
| WireGuard eş kaydı (genel anahtar, tünel adresi) | hesap açıkken; kapatmada silinir (yedekte yedek saklama süresince) |
| Uygulama olay günlüğü (kullanıcı adı karması) | `[KARAR-K3: journald saklama; öneri 30 gün, karar bekliyor]` |
| Hesap yaşam döngüsü kaydı (ad, açılış/iptal tarihi, açan, bildirim sürümü) | `[KARAR: kayıt saklama süresi]` |
| Dışa aktardığınız dosyalar | sizde; sunucuda kopyası yok |

**6. Haklarınız.** Hangi veriniz işlendiğini sorabilirsiniz; hesabınızın kapatılmasını isteyebilirsiniz. Kapatma sonrası erişiminiz kesilir ve bellekteki verileriniz en geç 30 dakikada düşer; günlük satırları saklama süresi dolunca silinir. `[KARAR-4: KVKK m.11 başvuru kanalı, yanıt süresi, günlük satırlarının erken silinip silinmeyeceği]`.

**7. Kurallar.** Hesabınız ve WireGuard tünel yapılandırmanız yalnız size aittir; paylaşmayın ve başka cihaza kopyalamayın. Özel anahtarınızı kimseye göndermeyin; cihaz kaybında hemen bildirin. Parolanızı yazılı iletişimde bırakmayın. Hesap iptal edilirse kullanıcı adı başkasına verilmez. Şüpheli durumu `[DOLDUR: iletişim]` adresine bildirin.

**8. Kullanıcı onayı kaydı.** Bildirimi aldığınızı `[DOLDUR: kayıt yöntemi]` ile teyit edersiniz.

---

## Açık kararlar (bu taslağın doldurulması için)

| Kod | Karar | Etki |
| --- | --- | --- |
| KARAR-4 | Veri sorumlusu, KVKK dayanağı/aydınlatma, sağlayıcı ve sözleşme (SK-14 (3)) | §1, §3, §4, §6 |
| KARAR-2 | Kullanıcı başına LLM hız/kota ve aylık maliyet | §3 |
| KARAR-K3 | `QIT_LOG_HASH_KEY` ve journald saklama (#364) | §2, §5 |
| KARAR | Hesap yaşam döngüsü kaydının saklama süresi ve onay kaydı yöntemi | §5, §8 |
| KARAR-1 | Web alt bilgisi ("Veriler ve çözücü bu bilgisayarda çalışır.") LLM açıkken yanıltıcı olabilir; metin değişikliği sahibin kararı | bildirimden bağımsız, arayüz |

Bildirimde **olmayan** ve yazılmaması gereken şeyler: "kurumsal iç yapay zekâ", "KVKK'ya uygundur" gibi doğrulanmamış beyanlar; sağlayıcı saklama süresi iddiası (sözleşme görülmeden); sahibin vermediği hak süreleri.
