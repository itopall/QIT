# K2 — Hesap Yaşam Döngüsü (#366)

**Durum:** Belge taslağı; `origin/main` `cb0892a` kodu okunarak yazıldı. 7 Aralık 2026 güncellemesi (dal `feat/366-logout-suspension-and-hash-key`): çıkış, askı, kullanıcı karması anahtarı zorunluluğu ve yaşam döngüsü kaydı biçimi uygulandı; testleri `tests/test_k2_logout_suspension.py`. Sunucuda hiçbir şey koşulmadı. Sahip kararı bekleyen yerler `[KARAR: …]` ile işaretlidir ve uydurulmadı. **7 Aralık 2026 sahip kararları** (sahip kararı 7 Aralık 2026, #366 yorumu 7490429604) `[KARAR-1]`–`[KARAR-4]`'ü ve pilotta LLM'in kapalı olmasını belirledi; bu belgeye ve koda işlendi (dal `feat/366-k2-logout-button-and-account-record`). Sunucuda koşulmadı.
**13 Aralık 2026:** §7.1 (kişisel veri talebi) ve §7.2 (karma anahtarı rotasyonu) öneri olarak eklendi; kod değişmedi, sunucuda koşulmadı.
**15 Aralık 2026:** `[KARAR-5]` verildi (sahip kararı 15 Aralık 2026, [#366 yorumu 7730485718](https://github.com/itopall/QIT/issues/366#issuecomment-7730485718)): §7.1 ve §7.2 önerileri onaylandı; kimlik teyidi, yanıt süresi/kanalı, erken silme ve sızıntıda eski anahtar kararları aşağıya işlendi. Veri sorumlusu, KVKK dayanağı ve başvuru kanalı bildirim taslağında yer tutucu (`[KARAR-4: …]`) olarak açık; bu kararın dışındadır ve sahip tarafından ayrıca doldurulacaktır. (Bildirim taslağının `[KARAR-4]` etiketi, bu belgedeki `[KARAR-4]` (WireGuard askısı) ile aynı şey değildir.) Kod değişmedi, sunucuda koşulmadı.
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
| Olay günlüğünde kullanıcı karması | `qit_solver/observability.py` (`user_hash`, `log_hash_key_configured`) |
| Çıkış ucu, askı denetimi, /ready kimlik denetimleri | `qit_solver/api.py` (`production_v2_logout`, `_suspension_problem`, `_identity_config_checks`) |
| Askı listesi okuma (önbellek, fail-closed) | `qit_solver/account_suspension.py` |
| Oturum/kullanıcı bazlı kayıt silme | `production_v2_snapshots.py` (`purge_session`, `purge_user`) |
| Askı ve yaşam döngüsü kaydı aracı | `deploy/pilot/qit-account.sh` (Kılavuz §7.1) |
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
| Açılış bildirimi | Taslak | `K2_ACCOUNT_OPENING_NOTICE_DRAFT.md`; yayımlanması ve kullanıcıya verilmesi KVKK metninin **hukukçu onayını** bekliyor; iletişim verisi saklama süresi karara bağlandı (hesap kapandıktan sonra 2 yıl, sahip kararı 18 Aralık 2026, [#366 yorumu 7832572994](https://github.com/itopall/QIT/issues/366#issuecomment-7832572994)) |
| Açılış kaydı | **Uygulandı** ([KARAR-1], sahip kararı 7 Aralık 2026, #366 yorumu 7490429604) | Biçim §2.1. Yönetici `qit-account record open <kullanıcı> --by <yönetici> --wg-addr <tünel adresi> --approved-by <onaylayan> --notice <bildirim sürümü> [--ref <issue/talep>]` ile yazar; üç ek alan `open` için zorunludur. Araç htpasswd ve WireGuard açılış adımlarını yapmaz (Kılavuz §4.2, §13.3) |
| Açma onayı ve periyodik gözden geçirme | **Uygulandı (kayıt) · Belgeli, elle (gözden geçirme)** | Onaylayan `approved_by` alanına yazılır. Kayıt **üç ayda bir** gözden geçirilir ([KARAR-1]); gözden geçirme `qit-account record review <kullanıcı> --by <yönetici>` ile kayda geçer. Otomatik hatırlatma yok |

### 2.1 Yaşam döngüsü kaydı biçimi (**Uygulandı**, `deploy/pilot/qit-account.sh`)

JSON Lines; satır başına bir olay; serbest metin yok. Sürüm 2 (7 Aralık 2026, [KARAR-1] ek alanları); eski `v:1` satırları geçerli kalır:

```json
{"v":2,"at":"2026-12-07T10:00:00Z","action":"open","user":"alice","by":"admin1","ref":"#366","wg_addr":"10.80.0.10","approved_by":"owner","notice":"1.0"}
{"v":2,"at":"2026-12-08T09:00:00Z","action":"suspend","user":"alice","by":"owner","wg_peer":"removed"}
```

| Alan | Kural |
| --- | --- |
| `v` | Biçim sürümü (1) |
| `at` | UTC, saniye çözünürlüğü (araç yazar) |
| `action` | `open`, `suspend`, `resume`, `revoke`, `password_reset`, `review` |
| `user`, `by` | `^[a-z0-9._-]{1,64}$` (kullanıcı ve işlemi yapan yönetici) |
| `ref` | İsteğe bağlı, `^[A-Za-z0-9#._:-]{1,40}$`: issue/talep kimliği. **Gerekçe metni yazılmaz** (kişisel veri sızıntısı riski) |
| `wg_addr` | IPv4 WireGuard tünel adresi; `open` için zorunlu |
| `approved_by` | Açılışı onaylayan, `^[a-z0-9._-]{1,64}$`; `open` için zorunlu |
| `notice` | Kullanıcıya verilen bildirimin sürümü, `^[A-Za-z0-9._-]{1,32}$`; `open` için zorunlu |
| `wg_peer` | `suspend`/`resume`: `removed`, `restored` veya `skipped` (`--no-wg`) |

Ekleme `flock` ile kilitlenir; dosya `0600`. `suspend`/`resume` askı listesini aynı kilit altında değiştirir. Yer ([KARAR-1], sahip kararı 7 Aralık 2026, #366 yorumu 7490429604): `/var/lib/qit-admin/account_lifecycle.jsonl` (root `0700` dizin, dosya `0600`; depoda değil; araç `QIT_ACCOUNT_LOG` ile değiştirilebilir). Kayıt **hesap kapandıktan sonra 2 yıl** saklanır ve **üç ayda bir** gözden geçirilir. Süresi dolan satırların silinmesi elle yapılır (otomatik silme aracı yok). Kayıt kişisel veridir; uygulama olay günlüğüne girmez.

## 3. Yetki

- **Tek rol.** Uygulamada rol/yetki ayrımı yoktur; her doğrulanmış kullanıcı aynı uçları kullanır. Ayrıcalıklı işlem yoktur. **Uygulandı (kasıtlı):** SSO/OIDC ve rol modeli #366 kapsamı dışıdır.
- **Veri ayrımı (kullanıcılar arası): Uygulandı.** Depo anahtarı `kullanıcı\0oturum`; başka kullanıcının çerezi farklı sahip üretir (`production_v2_snapshots.py:36-48`, `api.py:1040-1043`). Başka kullanıcının kaydı silinmez; tablolar sorumlu başına 64 kayıtla sınırlıdır.
- **Kota: Uygulandı.** Kullanıcı başına en çok **2** aktif kayıt, örnek başına küresel **8** (sahip kararı, #366 yorumu 2).
- **Hesap paylaşımı yasağı:** Belgeli, **elle** (teknik engel yok; aynı hesap çok oturum açabilir, kota yine kullanıcıya uygulanır).
- **LLM yetkisi:** kullanıcı başına izin yoktur; açıklığı sunucu geneldir (`QIT_LLM_PROVIDER`), veri gönderimi istek başına onaya bağlıdır. **Pilotta LLM kapalıdır** (sahip kararı 7 Aralık 2026, #366 yorumu 7490429604; `QIT_LLM_PROVIDER` boş): veri yalnız şablon CSV/XLSX ile girilir, sağlayıcıya veri çıkışı yoktur. Bu yüzden kullanıcı başına LLM kotası ve aylık maliyet sınırı şimdilik gerekmez. LLM'in yeniden açılması (yerel model dahil) ayrı karar ve iştir.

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
| Oturum kapatma (logout) | **Uygulandı (API ve arayüz)** | `POST /v1/business/production/logout`: bu tarayıcı oturumunun sunucu kaydını siler (`purge_session`) ve çerezi siler (`Max-Age=0`, aynı `Path`, `HttpOnly`, `SameSite=Strict`); başka oturum ve kullanıcı etkilenmez; çerezsiz çağrı da 200 (idempotent); olay `account_logout` yalnız `user_hash` taşır. Basic Auth kimlik bilgisini tarayıcı bellekten silme **vaat edilmez**: sonraki istek yeniden kimliklenir ve boş oturum alır. Arayüz ([KARAR-3], sahip kararı 7 Aralık 2026, #366 yorumu 7490429604): sağ üstte "Çıkış" düğmesi bu ucu çağırır (`qit_solver/web/session.js`); alt bilgi, tarayıcının Basic Auth bilgisini bellekte tuttuğunu ve tam çıkış için tarayıcının kapatılması gerektiğini yazar |
| Kendi verisini erken silme | **Uygulandı (kısmi)** | `POST /v1/business/production/invalidate` kullanıcının kendi aktif kaydını geçersiz kılar (başkasınınkini etkilemez); web arayüzü bu ucu `qit_solver/web/production_import.js` içinden çağırır; kullanıcıya görünen ayrı bir "verimi sil" düğmesi olup olmadığı doğrulanmadı |

## 5. Askıya alma

**Uygulandı (mekanizma ve politika; sahip kararı 7 Aralık 2026, #366 yorumu 7490429604).** Geri dönüşlü askı, ad ve htpasswd satırı korunarak yapılır; ad yeniden kullanma kuralıyla çelişmez.

- **Liste:** `QIT_SUSPENDED_USERS_FILE` (pilot `/etc/qit/suspended_users`, `root:qit 0640`); satır başına bir ad, `#` yorum. Yalnız `qit-account suspend|resume` ile değiştirilir (atomik `mv` + kayıt, §2.1). Kılavuz §7.1.
- **Etki:** kimlik modu `proxy` iken listedeki kullanıcının **tüm** `/v1` istekleri ara katmanda, çözücüye/kuyruğa/içe aktarmaya/yorumlayıcıya ulaşmadan `403 ACCOUNT_SUSPENDED` alır (testte solve, solve-intake, model, interpret, solve-draft, decision, business solve/import, production import/preview/invalidate/logout/editor/decision, workforce import, capabilities, şablon). `/`, `/health`, `/ready` etkilenmez. Olay `account_rejected` yalnız `user_hash` taşır; yanıt ve günlükte kullanıcı adı yok.
- **Veri:** liste değişince listeye giren kullanıcının o örnekteki bellek kayıtları silinir (`purge_user`); okuma bir sonraki `/v1` isteğinde olur, istek almayan örnekte kayıtlar en geç 1800 sn'de düşer. Askı kaldırılınca eski kayıt geri gelmez.
- **Fail-closed:** değişken tanımlı ama dosya yok/okunamıyor/dizin/64 KiB üstü/geçersiz satır → tüm `/v1` `500 SUSPENSION_CONFIG_INVALID`, `/ready` `checks.suspension_list=false` (503). Değişken tanımsız → özellik kapalı (localhost profili).
- **WireGuard ([KARAR-4]): Uygulandı (araç).** `qit-account suspend` kullanıcının WireGuard eşini `wg0.conf`'tan saklama dosyasına taşır ve `wg syncconf` ile uygular; tünel kapanır, kullanıcı nginx'e ulaşamaz. `resume` aynı genel anahtarı ve tünel adresini geri ekler (Kılavuz §7.1). htpasswd satırı korunur. Süren bir çözüm askı anında kesilmez; yeni istek reddedilir.
- **Politika ([KARAR-2]):** askıyı yalnız proje sahibi koyar. Gerekçeler: ihlal şüphesi, cihaz kaybı, sözleşme veya ödeme sorunu (gerekçe kayda yazılmaz, `--ref` kimliği yazılır). Azami süre 30 gün; sonunda hesap ya yeniden açılır ya iptal edilir. Süre takibi elle.

## 6. Kapatma (iptal)

**Belgeli, elle (Kılavuz §7 ve §13.4; sahip kararı 4 Aralık 2026; WireGuard adımı #409).**

0. **Önce WireGuard eşi kaldırılır:** `sudo wg set wg0 peer '<genel anahtar>' remove`, sonra blok `wg0.conf`'tan silinir ve `wg syncconf` uygulanır. Tünel ilk pakette kapanır; kullanıcı sunucuya hiçbir yoldan ulaşamaz. Tünel adresi boş bırakılır, yeniden verilmez. Sunucuda koşulmadı.
1. `sudo htpasswd -D /etc/nginx/qit_pilot.htpasswd <kullanıcı>`
2. `sudo nginx -t && sudo nginx -s reload` (servis yeniden başlatılmaz).
3. Sonraki istek nginx'te `401`. Bellekteki kayıtlar kullanıcı+oturum anahtarlı olduğundan kimse erişemez ve en geç **1800 sn**'de düşer.
4. Kullanıcı adı yeniden kullanılmaz. Parola sızıntısı şüphesinde de aynı prosedür; kişiye yeni ad açılır.
5. İptal tarihi, iptal eden ve ad kayda yazılır: `qit-account record revoke <kullanıcı> --by <yönetici>` (biçim §2.1; yer ve saklama §2.1). Kullanıcı askıdaysa listede kalabilir; ad yeniden kullanılmadığından zararsızdır.
6. Yedekten geri yüklemede htpasswd dosyasının iptal edilmiş adları ve `wg0.conf`'un iptal edilmiş eşleri geri getirmediği denetlenir (Kılavuz §12 / yedek tablosu).
7. Cihaz kaybı veya özel anahtar sızıntısı şüphesinde 0. adım hemen uygulanır; kişiye yeni adres ve yeni anahtarla yeni eş açılır.

**Test:** kabul ölçütü 8 `tests/test_k2_identity_isolation.py::test_8_revoked_username_reuse_and_ttl_expiry` ile var (bu belge işinde yeniden koşulmadı). Sahip nginx iptalinin (`htpasswd -D` + `reload`) gerçek sunucuda sınanması **yapılmadı**.

## 7. Veri silme ve dışa aktarma

| Veri | Silme | Dışa aktarma |
| --- | --- | --- |
| Oturum verisi (bellekte) | Otomatik: TTL 1800 sn; servis yeniden başlatma; kullanıcının `invalidate` çağrısı. **Diske yazılmaz.** Kullanıcı bazlı "tümünü sil" yöneticisi için ayrı ucu **yok** | Kullanıcı sonuçları `decision/export` ile kendisi dışa aktarır (dosya kullanıcıdadır). Kullanıcının tüm verisini toplu verme ucu **yok** (sunucuda başka kullanıcı verisi tutulmaz) |
| nginx erişim günlüğü (kullanıcı adı açık) | Otomatik: `logrotate`, 30 gün (`deploy/pilot/logrotate-qit-nginx`). Kullanıcı bazlı erken silme **Yapılmadı**; yönetici elle `grep -v` ile günlüğü kurcalamaz (denetim bütünlüğü); erken silme yapılmaz, saklama süresi beklenir (§7.1, `[KARAR-5]` 15 Aralık 2026) | Kullanıcı bazlı dışa aktarma aracı **yok**; yönetici §7.1 adımlarıyla süzer (`[KARAR-5]` onaylı, elle) |
| Uygulama olay günlüğü (kullanıcı karması) | journald saklama K3 kararı (#364). Karma `QIT_LOG_HASH_KEY` ile HMAC-SHA256: **Uygulandı** — şablonlarda satır var (değer boş, `openssl rand -hex 32`); kimlik modu `proxy` iken anahtar < 32 karakterse `/ready` 503 (`checks.log_hash_key=false`) ve `qit-release activate` durur. `/v1` davranışı geriye uyumlu: anahtarsız örnekte karma hâlâ düz SHA-256 üretir (yalnız hazırlık reddi). Anahtar değişimi eski karmalarla eşleşmeyi bozar; rotasyon prosedürü §7.2 (`[KARAR-5]` onaylı, 15 Aralık 2026) | Yok |
| WireGuard eş listesi (`wg0.conf`: kullanıcı adı ↔ tünel adresi, genel anahtar; #409) | Eş, iptalde silinir. Dosya yalnız root okur; şifreli yedekte, yedek saklama süresince kalır. Eşleme geçmişi yaşam döngüsü kaydındadır (aynı saklama kararı) | Yönetici elle |
| nginx günlüğünde istemci adresi | WireGuard'da `$remote_addr` kullanıcının tünel adresidir; kullanıcı adı zaten açık yazıldığından yeni tanımlayıcı eklenmez. 30 gün (yukarıdaki satır) | Aynı |
| Hesap yaşam döngüsü kaydı (§2.1) | Hesap kapandıktan sonra 2 yıl ([KARAR-1]); silme elle | Yönetici elle süzer (`grep '"user":"<ad>"'`) |
| Askı listesi | `resume` ile satır silinir; dosya yalnız root/qit okur | Yönetici elle |
| LLM sağlayıcısına gönderilmiş veri | **Pilotta yok** (LLM kapalı, 7 Aralık 2026). LLM açılırsa: sunucudan silinemez; istek `store=False` ile gider, sağlayıcı tarafındaki tutma/silme sözleşmeye bağlıdır | Yok |
| Yedekler | htpasswd ve `pilot.env` yedeği iptalleri geri getirmeyecek biçimde (Kılavuz §12); kullanıcı verisi yedeklenmez çünkü diske yazılmaz | Yok |

### 7.1 Kişisel veri talebi: erişim, silme, itiraz (**Belgeli, elle**; `[KARAR-5]` onaylı, 15 Aralık 2026)

Prosedür sahip kararı 15 Aralık 2026, [#366 yorumu 7730485718](https://github.com/itopall/QIT/issues/366#issuecomment-7730485718) ile onaylandı. Hukuki dayanak ve başvuru kanalı bildirim taslağında (`K2_ACCOUNT_OPENING_NOTICE_DRAFT.md` §4, §6) ajan taslağı olarak yazıldı (sahip kararı 17 Aralık 2026, [#366 yorumu 7808793642](https://github.com/itopall/QIT/issues/366#issuecomment-7808793642): KVKK metnini ajan taslak yazar; iletişim ve başvuru kanalı e-posta + telefon). Bildirim §6 başvuruyu e-postaya (ve yasal diğer yazılı yollara) bağlar, telefonu yalnız kimlik teyidinde kullanır: Tebliğ'in saydığı başvuru yolları arasında telefon yoktur (gerekçe bildirimin açık kararlar tablosunda). Hukukçu onayı olmadan bağlayıcı değildir. Yanıt süresi (30 gün) hukuk biriminin teyidine bağlıdır (adım 4). Aşağıdaki komutlar kullanıcı verisinin sunucuda nerede durduğunu gösterir; hiçbiri sunucuda koşulmadı.

| Veri | Yer | Kullanıcıyı gösteren alan | Kendiliğinden silinme |
| --- | --- | --- | --- |
| Oturum verisi | örnek belleği | yok (anahtar `kullanıcı\0oturum`) | 1800 sn, hesap kapanınca kimse erişemez |
| nginx erişim günlüğü | `/var/log/nginx/qit/qit_pilot_access.log*` | kullanıcı adı ve tünel adresi açık | 30 gün (`logrotate`) |
| Uygulama olay günlüğü | journald, `qit-pilot@*` | `user_hash` (HMAC, 16 hane) | 30 gün (`MaxRetentionSec`) |
| Yaşam döngüsü kaydı | `/var/lib/qit-admin/account_lifecycle.jsonl` | kullanıcı adı, tünel adresi | hesap kapandıktan 2 yıl sonra, elle |
| WireGuard eşi | `/etc/wireguard/wg0.conf` | kullanıcı adı yorumu, tünel adresi, genel anahtar | iptalde eş silinir; yedekte yedeğin saklama süresince kalır |

**Adımlar (yalnız root yönetici):**

1. **Talebi al ve kimliği teyit et.** Kimlik, hesap açılışında kullanılan kanaldan **ve** telefonla teyit edilir (WireGuard genel anahtarı teyidindeki gibi; `[KARAR-5]`, 15 Aralık 2026). Teyit olmadan erişim çıktısı verilmez. Talep `--ref` kimliğiyle izlenir; talep metni ve gerekçe yaşam döngüsü kaydına **yazılmaz**.
2. **Erişim (hangi veri işleniyor).** Çıktıyı yönetici toplar, başka kullanıcıya ait satır içermediğini denetler ve kullanıcıya güvenli kanaldan verir:

   ```bash
   U=<kullanıcı>
   # nginx: dönmüş ve sıkıştırılmış dosyalar dahil
   sudo zgrep -hF -e " $U " /var/log/nginx/qit/qit_pilot_access.log*
   # Uygulama olay günlüğü: karmayı sunucudaki anahtarla hesapla (openssl ile uygulama aynı değeri üretir)
   KEY=$(sudo sed -n 's/^QIT_LOG_HASH_KEY=//p' /etc/qit/pilot.env)
   H=$(printf %s "$U" | openssl dgst -sha256 -hmac "$KEY" | awk '{print substr($NF,1,16)}')
   sudo journalctl -u 'qit-pilot@*.service' -o cat | grep -F "$H"
   unset KEY
   # Yaşam döngüsü kaydı
   sudo grep -F "\"user\":\"$U\"" /var/lib/qit-admin/account_lifecycle.jsonl
   # WireGuard: yalnız kullanıcının kendi bloğu (Bölüm 13.3 yorum biçimi)
   sudo grep -A4 -F "# kullanıcı: $U" /etc/wireguard/wg0.conf
   ```

   Anahtar komut satırına girdiği için (`ps` görünürlüğü) yalnız tek yöneticili, kullanıcı oturumu olmayan sunucuda kullanılır. Karma, `QIT_LOG_HASH_KEY` o günkü değerindeyken yazılmış satırlarla eşleşir (§7.2).
3. **Silme / itiraz.**
   - Sunucuda kalıcı kullanıcı verisi yoktur; oturum verisi için ayrıca işlem gerekmez. Hesabın kapatılması §6'dadır.
   - Günlük satırları tek tek silinmez: journald tek satır silemez (yalnız `--vacuum-*` ile hepsini keser), nginx günlüğüne elle müdahale denetim bütünlüğünü bozar (§7 tablo). Satırlar saklama süresi dolunca düşer; bildirim taslağı §6 da bunu söyler.
   - **Erken silme yapılmaz** (`[KARAR-5]`, 15 Aralık 2026): satırların 30 günlük saklama süresi dolması beklenir. Teknik olarak tek erken silme yolu **toplu** kesmedir (`journalctl --vacuum-time=…`, nginx günlüğünü döndürüp silme); tüm kullanıcıların satırlarını da götürdüğü için kullanılmaz. Kullanıcıya satırların en geç ne zaman düşeceği yanıtta bildirilir.
   - Yaşam döngüsü kaydı 2 yıl saklanır ([KARAR-1]); bu süreden önce silme kararı sahip ve hukuk birimindedir.
4. **Yanıt.** Talebe **en geç 30 gün içinde yazılı kanaldan** yanıt verilir (`[KARAR-5]`, 15 Aralık 2026). **Hukuk birimi teyit etmeli:** 30 günlük süre hukuk biriminin teyidine bağlıdır; teyit gelene kadar bu süre kesin kabul edilmez. Başvuru kanalı bildirim §6'dadır: kullanıcının hesap açılışında bildirdiği e-posta adresinden veri sorumlusunun e-postasına yazılı başvuru; KVKK m.13 ve Tebliğ'deki diğer yazılı yollar (ıslak imzalı yazı, KEP) saklıdır; telefon yalnız kimlik teyidinde kullanılır (sahip kararı 17 Aralık 2026, [#366 yorumu 7808793642](https://github.com/itopall/QIT/issues/366#issuecomment-7808793642)). Sonuç ve tarih, kullanıcı adı olmadan `--ref` kimliğiyle sahibe bildirilir.

### 7.2 `QIT_LOG_HASH_KEY` rotasyonu (**Belgeli, elle**; `[KARAR-5]` onaylı, 15 Aralık 2026)

- **Ne zaman:** anahtarın sızıntısı veya şüphesi, anahtarı bilen yöneticinin ayrılması. **Periyodik rotasyon önerilmez:** karmalar eski ve yeni satırlar arasında eşleşmez, kazanç yok.
- **Etki:** anahtar değişince aynı kullanıcı yeni karmayla görünür; 30 günlük günlükte iki karma bulunur. Sızıntıda eski karmalar o 30 gün için sözlükle çözülebilir kalır; anahtar bilinmeden çözülemez.
- **Adımlar:**
  1. Eski anahtarı geçmişe al: `sudo qit-release snapshot-config --reason "QIT_LOG_HASH_KEY rotasyonu"` (`/etc/qit/history`, root `0700`; eski anahtar bu kopyada kalır).
  2. Yeni anahtar: `openssl rand -hex 32`; yalnız canlı `/etc/qit/pilot.env`'e yazılır (şablona ve depoya yazılmaz, Bölüm 5.1).
  3. Örnekleri **sırayla** yeniden başlat ve her birinin `/ready` 200 verdiğini bekle (`checks.log_hash_key=true`):

     ```bash
     sudo systemctl restart qit-pilot@a.service
     sudo curl -s --unix-socket /run/qit/a/qit.sock http://localhost/ready
     sudo systemctl restart qit-pilot@b.service
     sudo curl -s --unix-socket /run/qit/b/qit.sock http://localhost/ready
     ```

     Yeniden başlatma o örnekteki açık oturumları siler; sahip bunu sürüm geçişinde kabul etti (7 Aralık 2026, #364 yorumu 7490428753, soru 3).
  4. Tarihi ve nedeni sahip kaydına yaz. Kullanıcı bilgisi yazılmaz.
- **Eski anahtarın saklanması (sızıntı dışı rotasyon):** eski karmaları çözebilmek için eski anahtar son eski satırın saklama süresi (30 gün) dolana kadar tutulur, sonra `/etc/qit/history` kopyası ve şifreli yedekteki kopyası silinir. `qit-release` geçmişi kendiliğinden budamaz (`qit-release.sh` içinde budama yok); silme elle yapılır.
- **Sızıntıda eski anahtar saklanmaz, hemen yok edilir** (`[KARAR-5]`, 15 Aralık 2026): rotasyon tamamlanınca (adım 3) eski anahtar `/etc/qit/history` kopyasından ve şifreli yedekteki kopyasından elle silinir; 30 gün beklenmez. Eski karmalarla eşleşme kaybı kabul edilir: sızıntıdan önceki satırlar için §7.1 erişim adımı karmayla sonuç vermez.

## 8. Periyodik işler (öneri; sahip onayı bekliyor)

| İş | Durum |
| --- | --- |
| htpasswd ile yaşam döngüsü kaydının uzlaştırılması (kayıtta olmayan hesap var mı, iptal edilen dosyada mı, askı listesi kayıtla tutarlı mı) | **Yapılmadı** (kayıt biçimi artık var; otomatik uzlaştırma aracı yok) · `[KARAR: sıklık]` |
| LLM API anahtarı rotasyonu (SK-14: 90 günde bir ve şüphede; #523'ten beri `ANTHROPIC_API_KEY`, önce `OPENAI_API_KEY`) | Karar verildi; prosedürün K3 işletim belgesine girişi #364'te |
| pilot ve localhost htpasswd ayrımı | Belgeli (Kılavuz §4.2 ve localhost kılavuzu); localhost profilinde kimlik modu kapalıdır, kullanıcı ayrımı yoktur |

## 9. Açık kararlar özeti

1. ~~**[KARAR-1]** Hesap yaşam döngüsü kaydı~~ — karar verildi ve uygulandı (sahip kararı 7 Aralık 2026, #366 yorumu 7490429604): yer `/var/lib/qit-admin/account_lifecycle.jsonl`, ek alanlar `wg_addr`/`approved_by`/`notice`, 2 yıl saklama, üç ayda bir gözden geçirme.
2. Bildirim metninin doldurulması (veri sorumlusu, KVKK dayanağı, sağlayıcı/sözleşme, haklar başvuru kanalı) — `K2_ACCOUNT_OPENING_NOTICE_DRAFT.md`. `[KARAR-5]`'in iki kararının (talebe en geç 30 gün içinde yazılı yanıt, hukuk teyidine bağlı; günlük satırlarının erken silinmemesi) bildirim §6'ya taşınması: **yapıldı (PR #484)**. Veri sorumlusu, iletişim kanalı, kullanıcı onayı yöntemi ve KVKK taslak metni (§1, §4, §6–§8) **işlendi** (sahip kararı 17 Aralık 2026, [#366 yorumu 7808793642](https://github.com/itopall/QIT/issues/366#issuecomment-7808793642)). İletişim verisi (e-posta, telefon, onay yanıtı) saklama süresi: hesap kapandıktan sonra 2 yıl (sahip kararı 18 Aralık 2026, [#366 yorumu 7832572994](https://github.com/itopall/QIT/issues/366#issuecomment-7832572994); bildirim §5). E-posta hizmeti: Google (Gmail), veri Türkiye dışında işlenir (sahip kararı 19 Aralık 2026, [#366 yorumu 7865709623](https://github.com/itopall/QIT/issues/366#issuecomment-7865709623); bildirim §4). Açık kalan: KVKK metninin hukukçu onayı ve m.9 dayanağı (e-posta hizmeti yurt dışında; sunucu için barındırma ülkesine göre); ad, e-posta, telefon ve barındırma sağlayıcısı depo herkese açık olduğu için hesap açılırken `[DOLDUR]` ile yazılır.
3. ~~Kullanıcı başına LLM hız/kota ve aylık maliyet~~ — pilotta LLM kapalı, şimdilik gerekmez (7 Aralık 2026). Web alt bilgisindeki "Veriler ve çözücü bu bilgisayarda çalışır." cümlesi sunucu kurulumunda doğru değildi; kurulumdan bağımsız "Veriler ve çözücü, bu sayfayı sunan QIT kurulumunda çalışır." ile değiştirildi (18 Aralık 2026, #366).
4. ~~**[KARAR-2]**–**[KARAR-4]**~~ — karar verildi ve uygulandı (7 Aralık 2026): askıyı yalnız sahip koyar, en çok 30 gün; arayüzde Çıkış düğmesi; askıda WireGuard eşi kaldırılır.
5. ~~**[KARAR-5]** Günlük satırı için erişim/silme talebi prosedürü (§7.1) ve `QIT_LOG_HASH_KEY` rotasyonu (§7.2)~~ — karar verildi (sahip kararı 15 Aralık 2026, [#366 yorumu 7730485718](https://github.com/itopall/QIT/issues/366#issuecomment-7730485718)): kimlik teyidi hesap kanalından ve telefonla; yanıt en geç 30 gün içinde yazılı (hukuk birimi teyit etmeli); erken silme yok; sızıntıda eski anahtar hemen yok edilir. Prosedürler belgeli ve elle; kod değişikliği yok. Bildirim taslağının kalan açıkları (hukukçu onayı, m.9 dayanağı, iletişim verisinin saklama süresi) madde 2'de izlenir.
6. ~~WireGuard anahtar dağıtım yolu ve yönetim SSH'ı~~ — karar verildi (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184): cihazda üretim + yalnız genel anahtar + telefonla teyit; SSH yalnız WireGuard'dan, kurtarma yolu sağlayıcı konsolu.

## 10. Kod değişikliği önerileri

- ~~`QIT_LOG_HASH_KEY` için `pilot.env.example` satırı ve kılavuz notu~~ — uygulandı (7 Aralık 2026; /ready zorunluluğu dahil).
- ~~Arayüzde "çıkış" düğmesi ve alt bilgi metni~~ — uygulandı (7 Aralık 2026, [KARAR-3]).
- LLM kullanımı için kullanıcı bazlı sayaç/kota: LLM yeniden açılırsa ayrı kararla.
