# K2 — Hesap Yaşam Döngüsü (#366)

**Durum:** Belge taslağı; `origin/main` `cb0892a` kodu okunarak yazıldı (kod değişmedi). Sunucuda hiçbir şey koşulmadı. Sahip kararı bekleyen yerler `[KARAR: …]` ile işaretlidir ve uydurulmadı.
**İlgili:** `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` §4.2, §4.3, §7, §8.3 (işletim komutları orada kalır; bu belge yaşam döngüsünün bütününü ve kodla karşılığını verir). Kullanıcı bildirimi: `K2_ACCOUNT_OPENING_NOTICE_DRAFT.md`.

Durum etiketleri: **Uygulandı** (kodda/şablonda var, dosya:satır verilmiş) · **Belgeli, elle** (yönetici prosedürü; otomasyon yok) · **Yapılmadı** (kodda yok) · **Karar bekliyor**.

## 0. Doğrulama kaynakları

| Davranış | Kaynak |
| --- | --- |
| Kimlik başlığı, fail-closed, yalnız Unix soketi | `qit_solver/api.py:399-456` (`_identity_*`) |
| Oturum belirteci (HMAC), çerez özellikleri | `qit_solver/api.py:1007-1049`, `_cookie_secure` `:1058-1066` |
| Depo anahtarı `kullanıcı\0oturum`, kota, TTL | `qit_solver/business/production_v2_snapshots.py:23-48` |
| Süre dolumu ve kayıt silme | `production_v2_snapshots.py:120-151` (`_clean`, `invalidate`) |
| LLM izin listesi ve onay | `qit_solver/providers/policy.py`, `api.py:1424-1456` |
| Olay günlüğünde kullanıcı karması | `qit_solver/observability.py:70-113` |
| nginx kimlik başlığı, hız sınırı | `deploy/pilot/nginx-qit-pilot.conf:~168`; testler `tests/test_k2_identity_isolation.py`, `test_k2_v2_cookie_hardening.py`, `test_k2_llm_data_controls.py` |

## 1. Hesap modeli (özet)

**Ağ erişimi (#409, sahip kararı 6 Aralık 2026):** üretimde kullanıcı sunucuya yalnız sunucunun WireGuard tüneliyle ulaşır; her kullanıcı bir WireGuard eşidir (kendi anahtar çifti, sabit `/32` tünel adresi). Hesap = WireGuard eşi + htpasswd satırı; ikisi aynı işlemle açılır ve kapatılır (Kılavuz Bölüm 13). Kimliği **nginx Basic Auth** (htpasswd dosyası) doğrular; uygulama parola görmez. nginx kullanıcı adını `X-QIT-User` ile iletir; `QIT_IDENTITY_MODE=proxy` iken uygulama başlığı yalnız Unix soketinden gelen, tek ve `^[a-z0-9._-]{1,64}$` kalıbına uyan isteklerde kabul eder, aksi halde 401/400 (**Uygulandı**, `api.py:428-446`). Uygulamada kullanıcı tablosu, rol veya hesap kaydı **yoktur**; hesap = htpasswd satırı.

## 2. Açılış

| Adım | Durum | Ayrıntı |
| --- | --- | --- |
| Parola üretimi | Belgeli, elle | Yönetici üretir, ≥ 12 karakter, `htpasswd -B -C 10` (sahip kararı; `-C 12` hız sınırını etkisiz kıldığı için bırakıldı; Kılavuz §4.2–4.3) |
| Kullanıcı adı kalıbı | **Uygulandı** | Kalıp dışı ad `400 IDENTITY_INVALID` |
| Parolanın iletimi | Belgeli, elle | Güvenli kanaldan bir kez; düz metin saklanmaz |
| WireGuard eşi ve tünel adresi (#409) | Belgeli, elle | Kılavuz §13.3: sıradaki boş adres (`.10–.199`, iptal edilen adres yeniden kullanılmaz), eş `wg0.conf`'a eklenir ve `wg syncconf` ile canlı uygulanır. Kullanıcı ad ↔ adres eşlemesi kişisel veridir (`wg0.conf` `0600 root:root`). Sunucuda koşulmadı |
| WireGuard anahtar dağıtımı | Belgeli, elle (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184) | Kullanıcı anahtar çiftini kendi cihazında üretir, yöneticiye yalnız genel anahtarı gönderir; yönetici eklemeden önce genel anahtarı telefonla (ilk/son 6 karakter) teyit eder. Özel anahtar hiçbir kanaldan geçmez, sunucuda/yedekte kopyası yoktur; yönetici anahtar üretmez, QR/e-posta ile dağıtmaz. Kullanıcı belgesi: `docs/wireguard_client_setup_tr.md` |
| Açılış bildirimi | Taslak | `K2_ACCOUNT_OPENING_NOTICE_DRAFT.md`; yayımlanması ve kullanıcıya verilmesi **Karar bekliyor** (yer tutucular) |
| Açılış kaydı | **Yapılmadı** | Kılavuz kayıt tutulmasını söyler (tarih, açan, kullanıcı) ama kayıt biçimi/yeri yok. Önerilen alanlar: kullanıcı adı, WireGuard tünel adresi ve genel anahtar parmak izi (#409), açılış tarihi, açan, onaylayan, bildirim sürümü ve verilme tarihi, iptal tarihi ve iptal eden. `[KARAR: kayıt yeri (yalnız yönetici erişimli; depoda değil) ve saklama süresi]` |
| Açma onayı ve periyodik gözden geçirme | **Yapılmadı** | Issue'nun "açma onayı kaydı, periyodik gözden geçirme" maddesi için sahip kararı yok: `[KARAR: kim onaylar, gözden geçirme sıklığı]` |

## 3. Yetki

- **Tek rol.** Uygulamada rol/yetki ayrımı yoktur; her doğrulanmış kullanıcı aynı uçları kullanır. Ayrıcalıklı işlem yoktur. **Uygulandı (kasıtlı):** SSO/OIDC ve rol modeli #366 kapsamı dışıdır.
- **Veri ayrımı (kullanıcılar arası): Uygulandı.** Depo anahtarı `kullanıcı\0oturum`; başka kullanıcının çerezi farklı sahip üretir (`production_v2_snapshots.py:36-48`, `api.py:1040-1043`). Başka kullanıcının kaydı silinmez; tablolar sorumlu başına 64 kayıtla sınırlıdır.
- **Kota: Uygulandı.** Kullanıcı başına en çok **2** aktif kayıt, örnek başına küresel **8** (sahip kararı, #366 yorumu 2).
- **Hesap paylaşımı yasağı:** Belgeli, **elle** (teknik engel yok; aynı hesap çok oturum açabilir, kota yine kullanıcıya uygulanır).
- **LLM yetkisi:** kullanıcı başına izin yoktur; açıklığı sunucu geneldir (`QIT_LLM_PROVIDER`), veri gönderimi istek başına onaya bağlıdır. Kullanıcı başına hız/kota ve aylık maliyet sınırı **Yapılmadı**: `[KARAR-2]`.

## 4. Parola ve oturum

| Konu | Durum | Davranış |
| --- | --- | --- |
| Parola saklama | **Uygulandı (nginx)** | bcrypt karması htpasswd'de (`root:www-data 0640`); uygulama saklamaz |
| Parola değiştirme | Belgeli, elle | Aynı kullanıcı için `htpasswd -B -C 10 dosya kullanıcı`; ayrı kullanıcı arayüzü **yok** |
| Kendi parolasını değiştirme | **Yapılmadı** | Kullanıcı arayüzü yok; yönetici yeni parola üretip iletir |
| Parola süre sonu / karmaşıklık denetimi | **Yapılmadı** | Yalnız yönetici politikası (≥ 12, rastgele); otomatik denetim yok |
| Kaba kuvvet | **Uygulandı (nginx)** | `limit_req` server düzeyinde, istemci IP'si başına 5 istek/sn, patlama 10; hatalı parola isteklerini de sınırlar, aşım `429`. fail2ban **kurulmaz** (VPN arkasında ortak IP kilitlenme riski; sahip kararı). Kısa sürede çok `401` alarmı **Uygulandı (K3, PR #402; `deploy/pilot/qit-healthcheck.sh` `http_401`, nginx erişim günlüğünde son denetimden beri 401 sayısı `QIT_HC_401_MAX` (varsayılan 20) eşiğine ulaşınca warning; eşik öneridir, sunucuda koşulmadı)** |
| Hesap kilitleme | **Yapılmadı** | Hesap bazlı kilit yok; yalnız IP başına hız sınırı |
| v2 oturum çerezi | **Uygulandı** | Ad `qit_production_v2`; değer sunucunun imzaladığı `belirteç.HMAC`; imzasız/bozuk çerez yok sayılır (oturum sabitleme kapalı). `HttpOnly`, `SameSite=Strict`, `Path=/v1/business/production`, `Max-Age=1800`; pilotta `QIT_SECURE_COOKIES=1` ile `Secure` |
| İmza anahtarı | **Uygulandı** | Süreç başına rastgele; servis yeniden başlayınca ve **iki örnek** arasında çerez geçerli değildir: örnek düşünce kullanıcı yeni oturum alır, açık verisi kaybolur (K1 HA) |
| Oturum süresi | **Uygulandı** | Sunucu kaydı: önizleme 300 sn, onay ve editör oturumu `SESSION_TTL_SECONDS = 1800` sn (`production_v2_snapshots.py:226,291,328`); süre kullanımla uzamaz, onayda yeniden başlar. Basic Auth tarayıcı oturumu uygulamanın dışındadır |
| Oturum kapatma (logout) | **Yapılmadı** | Çıkış ucu yok. Tarayıcıda hesap değişen kullanıcı, çerez B'ye geçmeyecek biçimde kimlikle bağlıdır (A'nın çerezi B'de farklı sahip); ancak Basic Auth kimlik bilgisini tarayıcı bellekten silme bu belgede **vaat edilmez**. `[KARAR: arayüze çıkış/oturumu temizle]` |
| Kendi verisini erken silme | **Uygulandı (kısmi)** | `POST /v1/business/production/invalidate` kullanıcının kendi aktif kaydını geçersiz kılar (başkasınınkini etkilemez); web arayüzü bu ucu `qit_solver/web/production_import.js` içinden çağırır; kullanıcıya görünen ayrı bir "verimi sil" düğmesi olup olmadığı doğrulanmadı |

## 5. Askıya alma

**Yapılmadı (ayrı durum yok).** Hesabın "askıda" durumu yoktur; yalnız htpasswd satırı vardır/yoktur.

- Geçici erişim kesme gerekirse: satır `htpasswd -D` ile silinir (§6) ve kullanıcı adı **yeniden kullanılmaz** kuralı gereği geri açma aynı adla yapılmaz; kişiye yeni ad açılır. Parolayı geçersiz kılıp adı koruyan "kilitli satır" (ör. `!` önekli karma) yöntemi test edilmedi, önerilmez.
- `[KARAR: geri dönüşlü askıya alma gerekli mi; gerekirse ad yeniden kullanma kuralıyla çelişmeyen yöntem]`.

## 6. Kapatma (iptal)

**Belgeli, elle (Kılavuz §7 ve §13.4; sahip kararı 4 Aralık 2026; WireGuard adımı #409).**

0. **Önce WireGuard eşi kaldırılır:** `sudo wg set wg0 peer '<genel anahtar>' remove`, sonra blok `wg0.conf`'tan silinir ve `wg syncconf` uygulanır. Tünel ilk pakette kapanır; kullanıcı sunucuya hiçbir yoldan ulaşamaz. Tünel adresi boş bırakılır, yeniden verilmez. Sunucuda koşulmadı.
1. `sudo htpasswd -D /etc/nginx/qit_pilot.htpasswd <kullanıcı>`
2. `sudo nginx -t && sudo nginx -s reload` (servis yeniden başlatılmaz).
3. Sonraki istek nginx'te `401`. Bellekteki kayıtlar kullanıcı+oturum anahtarlı olduğundan kimse erişemez ve en geç **1800 sn**'de düşer.
4. Kullanıcı adı yeniden kullanılmaz. Parola sızıntısı şüphesinde de aynı prosedür; kişiye yeni ad açılır.
5. İptal tarihi, iptal eden ve ad kayda yazılır (kayıt yeri için bkz. §2 **Karar bekliyor**).
6. Yedekten geri yüklemede htpasswd dosyasının iptal edilmiş adları ve `wg0.conf`'un iptal edilmiş eşleri geri getirmediği denetlenir (Kılavuz §12 / yedek tablosu).
7. Cihaz kaybı veya özel anahtar sızıntısı şüphesinde 0. adım hemen uygulanır; kişiye yeni adres ve yeni anahtarla yeni eş açılır.

**Test:** kabul ölçütü 8 `tests/test_k2_identity_isolation.py::test_8_revoked_username_reuse_and_ttl_expiry` ile var (bu belge işinde yeniden koşulmadı). Sahip nginx iptalinin (`htpasswd -D` + `reload`) gerçek sunucuda sınanması **yapılmadı**.

## 7. Veri silme ve dışa aktarma

| Veri | Silme | Dışa aktarma |
| --- | --- | --- |
| Oturum verisi (bellekte) | Otomatik: TTL 1800 sn; servis yeniden başlatma; kullanıcının `invalidate` çağrısı. **Diske yazılmaz.** Kullanıcı bazlı "tümünü sil" yöneticisi için ayrı ucu **yok** | Kullanıcı sonuçları `decision/export` ile kendisi dışa aktarır (dosya kullanıcıdadır). Kullanıcının tüm verisini toplu verme ucu **yok** (sunucuda başka kullanıcı verisi tutulmaz) |
| nginx erişim günlüğü (kullanıcı adı açık) | Otomatik: `logrotate`, 30 gün (`deploy/pilot/logrotate-qit-nginx`). Kullanıcı bazlı erken silme **Yapılmadı**; yönetici elle `grep -v` ile günlüğü kurcalamaz (denetim bütünlüğü); `[KARAR: KVKK silme/itiraz talebinde günlük satırı politikası]` | Kullanıcı bazlı dışa aktarma aracı **yok**; yönetici elle süzer `[KARAR: talep prosedürü]` |
| Uygulama olay günlüğü (kullanıcı karması) | journald saklama K3 kararı (#364); anahtar `QIT_LOG_HASH_KEY` pilot `pilot.env.example`'da **tanımlı değil**, yani karma anahtarsız SHA-256 (küçük kullanıcı kümesinde geri çözülebilir; `observability.py:70-81`) | Yok |
| WireGuard eş listesi (`wg0.conf`: kullanıcı adı ↔ tünel adresi, genel anahtar; #409) | Eş, iptalde silinir. Dosya yalnız root okur; şifreli yedekte, yedek saklama süresince kalır. Eşleme geçmişi yaşam döngüsü kaydındadır (aynı saklama kararı) | Yönetici elle |
| nginx günlüğünde istemci adresi | WireGuard'da `$remote_addr` kullanıcının tünel adresidir; kullanıcı adı zaten açık yazıldığından yeni tanımlayıcı eklenmez. 30 gün (yukarıdaki satır) | Aynı |
| Hesap yaşam döngüsü kaydı | `[KARAR: saklama süresi]` | `[KARAR]` |
| LLM sağlayıcısına gönderilmiş veri | **Sunucudan silinemez.** İstek `store=False` ile gider; sağlayıcı tarafındaki tutma/silme sözleşmeye bağlıdır `[KARAR-4]` | Yok |
| Yedekler | htpasswd ve `pilot.env` yedeği iptalleri geri getirmeyecek biçimde (Kılavuz §12); kullanıcı verisi yedeklenmez çünkü diske yazılmaz | Yok |

## 8. Periyodik işler (öneri; sahip onayı bekliyor)

| İş | Durum |
| --- | --- |
| htpasswd ile yaşam döngüsü kaydının uzlaştırılması (kayıtta olmayan hesap var mı, iptal edilen dosyada mı) | **Yapılmadı** · `[KARAR: sıklık]` |
| `OPENAI_API_KEY` rotasyonu (SK-14: 90 günde bir ve şüphede) | Karar verildi; prosedürün K3 işletim belgesine girişi #364'te |
| pilot ve localhost htpasswd ayrımı | Belgeli (Kılavuz §4.2 ve localhost kılavuzu); localhost profilinde kimlik modu kapalıdır, kullanıcı ayrımı yoktur |

## 9. Açık kararlar özeti

1. Hesap yaşam döngüsü kaydı: yeri, alanları, saklama süresi, açma onayı, gözden geçirme sıklığı.
2. Bildirim metninin doldurulması (veri sorumlusu, KVKK dayanağı, sağlayıcı/sözleşme, haklar başvuru kanalı) — `K2_ACCOUNT_OPENING_NOTICE_DRAFT.md`.
3. Kullanıcı başına LLM hız/kota ve aylık maliyet; dışa çıkış kısıtı; web alt bilgi metni; CLI onay bayrağı (sahibin #395 kararları).
4. Askıya alma ihtiyacı ve yöntemi; arayüzde çıkış / oturumu temizle.
5. Günlük satırı için erişim/silme talebi prosedürü; `QIT_LOG_HASH_KEY` (K3).
6. ~~WireGuard anahtar dağıtım yolu ve yönetim SSH'ı~~ — karar verildi (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184): cihazda üretim + yalnız genel anahtar + telefonla teyit; SSH yalnız WireGuard'dan, kurtarma yolu sağlayıcı konsolu.

## 10. Kod değişikliği önerileri (bu PR'da yapılmadı)

- `QIT_LOG_HASH_KEY` için `pilot.env.example` satırı ve kılavuz notu (K3 ile).
- Arayüzde "oturumu temizle" düğmesi (`invalidate` ucunu çağırır) ve alt bilgi metni (sahip kararı sonrası).
- LLM kullanımı için kullanıcı bazlı sayaç/kota (sahip kararı sonrası).
