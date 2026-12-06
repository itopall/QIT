# K5 — QIT Solver Üretim Servisi Tehdit Modeli (denetçi hazırlık belgesi)

**Belge Kimliği:** `docs/reports/K5_PRODUCTION_THREAT_MODEL.md`
**Statü:** `DRAFT_FOR_EXTERNAL_AUDIT` — taslak; bağımsız denetim veya insan onayı yerine geçmez.
**Tarih:** 2026-12-04 (ilk sürüm); 2026-12-05 (tazeleme, bkz. aşağıdaki kanıt tabanı)
**Bağlı kayıtlar:** #357 (üretim hazırlığı), #367 (K5 bağımsız dış denetim), #361 (K1), #366 (K2), #364 (K3), #381 (T-10, kapandı), PR #365 (K1 `/v1/interpret`).
**Kanıt tabanı:** İlk sürüm `origin/main` `f10af4d` (PR #363 merge). **5 Aralık 2026 tazelemesi `origin/main` `fc01062` üzerindedir:** durumu değişen satırlar (T-01, T-03, T-05, T-06, T-07, T-10, T-11, §3 şeması, §6, §7) bu SHA'ya göre yeniden okunup `yol:satır` atıfları yeniden sabitlendi. Bu satırlara dokunulmayan atıflar hâlâ `f10af4d`'ye göredir ve `fc01062`'de kaymış olabilir (özellikle `qit_solver/api.py`, `deploy/pilot/*`); denetim SHA'sı dondurulurken tümü yeniden doğrulanacaktır (§8).
**#409 eki (6 Aralık 2026):** WireGuard erişim katmanı (§1, §3 S1, T-02, T-13, §6, §8) `origin/main` `a9ce223` üzerine yazıldı; atıflar dosya adıyla verildi (satır numarası yok).
**Hazırlayan:** Claude (yürütücü ajan). Bu belge bir yapay zekâ çıktısıdır; `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md:190` gereği denetçi raporu yerine geçmez. Denetçi her iddiayı kendisi doğrulamalıdır.

İşaretler: **[D]** = atıflı satırla doğrulandı; **[V]** = varsayım veya depoda kanıtı olmayan işletim bilgisi (denetçi doğrulamalı).

> [!IMPORTANT]
> Denetlenecek hedef henüz dondurulmamıştır. K1 (#361), K2 (#366) ve K3 (#364) işleri tamamlandıktan sonra denetlenecek commit SHA'sı dondurulur ve bu belge o SHA'ya göre yeniden doğrulanır (bkz. [`K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md`](K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md) §6). `fc01062` itibarıyla `main`'e girenler: PR #365 (LLM çağrısı olay döngüsünden çıktı), #368 (OOM politikası), #373 ve #387 (oturum çerezi, bireysel kimlik, Unix soketi), #385 (alt süreç ortamı izin listesi). Hâlâ açık: HA'nın iki örnekle uygulanması (#361), K3 işletim asgarisi (#364), K2 tasarım 8 (LLM veri kontrolleri, #366). Aşağıdaki "açık risk" satırları bu duruma göre işaretlenmiştir.

---

## 1. Kapsam

- **Kapsamda:** QIT Solver MVP HTTP servisi (`qit_solver/api.py`), alt süreç yürütücüleri, üretim v2 anlık görüntü deposu, LLM yorumlayıcı ve OpenAI sağlayıcı bağdaştırıcısı, `deploy/pilot/` altındaki nginx, systemd ve ortam şablonları ile işletim kılavuzu.
- **Kapsam dışı (bu belgede):** M3/WP7 araştırma çalışma zamanı (`qit-worker`, `qit-auth`, `qit-ledger`, `qit-supervisor`, `qit-verifier`); o K5b/A1 denetiminin konusudur (`docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md:5`). [D] `qit_solver` paketi M3/WP7 koduna bağlı değildir (#367 gövdesindeki analiz; denetçi `grep -rn "qit_worker\|qit_ledger" qit_solver/` ile yeniden doğrulamalıdır).
- **Kapsam dışı (genel):** Çekirdek sıfır-gün açıkları, donanım yan kanalları, host `root` hesabının ele geçirilmesi, kiralık sağlayıcının hipervizör ve konsol altyapısı. Sunucunun kendi WireGuard katmanı (#409) kapsam içidir: T-13.
- **İş yükü:** Pilot 10 kullanıcı; iki problem tipi: üretim çizelgeleme ve kaynak atama (sahip kararı, 4 Aralık 2026; #357).

## 2. Varlıklar

| # | Varlık | Nerede | Gizlilik / bütünlük / erişilebilirlik | Kanıt |
|---|---|---|---|---|
| V1 | Kullanıcı problem verisi (iş, makine, süre, maliyet tabloları; yüklenen CSV/XLSX) | İstek gövdesi; süreç belleğindeki anlık görüntü deposu; alt süreç stdin'i | G: yüksek (müşteri üretim verisi), B: yüksek | [D] Depo süreç içi bellek: `qit_solver/business/production_v2_snapshots.py:1`, `:22-30`; alt sürece stdin ile gider: `qit_solver/http_execution.py:118-122` |
| V2 | Çözümler, onay paketleri, dışa aktarımlar | Süreç belleği; HTTP yanıtı | G: yüksek, B: yüksek (yanlış plan üretimi etkiler) | [D] `qit_solver/business/production_v2_snapshots.py:320`, `:335` |
| V3 | `htpasswd` dosyası (bcrypt özetleri) | `/etc/nginx/qit_pilot.htpasswd` | G: yüksek | [D] `deploy/pilot/nginx-qit-pilot.conf:86`; izinler `deploy/pilot/PILOT_OPERATIONS_GUIDE.md:125-126`; bcrypt `:116` |
| V4 | TLS özel anahtarı | `/etc/ssl/private/qit-pilot.key` | G: kritik | [D] `deploy/pilot/nginx-qit-pilot.conf:53-54`; `chmod 600` `deploy/pilot/PILOT_OPERATIONS_GUIDE.md:100` |
| V5 | LLM API anahtarı (`OPENAI_API_KEY`) | Servis ortamı | G: kritik (ücretli hesap, veri çıkışı) | [D] Okuma: `qit_solver/providers/openai_provider.py:49-56`; [V] Üretimde hangi dosyada tutulacağı tanımsız: `deploy/pilot/pilot.env.example` içinde bu değişken yok |
| V6 | Oturum çerezi `qit_production_v2` ve önizleme/onay/düzenleme kimlikleri | Tarayıcı; süreç belleği (SHA-256 özeti) | G+B: yüksek (veri sahipliği bu değere bağlı) | [D] Üretim `qit_solver/api.py:847-849`; sahip özeti `qit_solver/business/production_v2_snapshots.py:40-42`; kimlikler `secrets.token_urlsafe(32)` `:220` |
| V7 | Servis erişilebilirliği (çözüm hizmeti) | Tek Uvicorn worker | E: yüksek (sahip kararı: yüksek erişilebilirlik gerekli) | [D] Tek worker `qit_solver/cli.py:218`, `deploy/pilot/qit-pilot.service:24-26` |
| V8 | Günlükler (nginx erişim/hata, journald) | Sunucu diski | G: orta (IP, kullanıcı adı, yol) | [D] `deploy/pilot/nginx-qit-pilot.conf:96-97`; `deploy/pilot/qit-pilot.service:39-41`. [V] Günlüklerde problem verisi bulunup bulunmadığı denetlenmedi |

## 3. Güven sınırları ve veri akışı

```
 Kullanıcı tarayıcısı / API istemcisi
        │  (sunucunun WireGuard tüneli, UDP 51820; #409)         [S1]
        ▼
 nginx :443  TLS 1.2/1.3 + HTTP Basic Auth + hız sınırı + gövde sınırı   [S2]
        │  proxy_pass http://qit_backend (Unix soketi /run/qit/qit.sock,
        │  X-QIT-User = Basic Auth kullanıcı adı)               [S3]
        ▼
 Uvicorn tek worker (User=qit, systemd sertleştirme) — FastAPI + _LocalBoundary
 (QIT_IDENTITY_MODE=proxy: /v1/* yalnız Unix soketinden kabul edilir)
        │                     │
        │ stdin/stdout JSON   │ HTTPS (OpenAI Responses API)    [S5]
        ▼                     ▼
 Çözücü/import alt süreçleri   Dış LLM sağlayıcısı (üçüncü taraf)
 (RLIMIT_AS 512 MiB, ayrı süreç grubu)                         [S4]
```

| Sınır | Tanım | Kontrol | Kanıt |
|---|---|---|---|
| S1 | İnternet → WireGuard tüneli | Dışarıya yalnız UDP 51820 (SSH de yalnız tünelden); nginx yalnız tünel adresinde; 8000 kapalı; yönlendirme yok (#409, T-13) | [D: şablon] `deploy/pilot/nftables-qit-wireguard.conf`, `deploy/pilot/wireguard/wg0.conf.example`, `deploy/pilot/nginx-qit-pilot.conf` (`listen 10.80.0.1`), `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` §13. [V] Sunucuda uygulanmadı; K4 S0 olgusu `outside_wireguard_tcp_closed` ile kanıtlanır |
| S2 | İç ağ → nginx | HTTP→HTTPS yönlendirme, TLS, Basic Auth tüm rotalarda, IP başına hız sınırı | [D] `deploy/pilot/nginx-qit-pilot.conf:36-38`, `:56-62`, `:85-86`, `:17`, `:91` |
| S3 | nginx → Uvicorn | Uvicorn TCP portu dinlemez, yalnız Unix soketi `/run/qit/qit.sock` (`0660 qit:www-data`); nginx `X-Forwarded-*` başlıklarını kendi değerleriyle yeniden yazar ve `X-QIT-User`'ı `$remote_user` ile ezer; kimlik başlığına yalnız soket bağlantısında güvenilir | [D] `deploy/pilot/qit-pilot.service:37` (`--uds /run/qit/qit.sock --uds-perms 0660`), `:16`, `:45-46`; `deploy/pilot/nginx-qit-pilot.conf:25`, `:125-128`, `:133`; `qit_solver/api.py:402-410` (`_identity_connection_trusted`), `:413-435`. [V] Soketin gerçek izinleri ve `www-data` grubunun üyeleri yalnız kılavuz testiyle: `deploy/pilot/PILOT_OPERATIONS_GUIDE.md:288-289` |
| S4 | Uvicorn → alt süreç | Her çözüm ayrı süreçte, yeni oturum/süreç grubu, RLIMIT_AS, duvar saati zaman aşımı, eşzamanlılık tavanı | [D] `qit_solver/http_execution.py:103-107`, `:57-60`, `:122-125`, `:91-92` |
| S5 | Uvicorn → LLM sağlayıcısı | Yalnız açık `interpreter=llm` seçiminde; çıktı güvenilmeyen öneri olarak doğrulanır | [D] `qit_solver/api.py:1199-1207`; `qit_solver/llm_interpreter.py:1`, `:106-108` |

## 4. Saldırgan profilleri

| Kod | Profil | Yetenek | Varsayılan erişim |
|---|---|---|---|
| A1 | Kimlikli kötü niyetli kullanıcı | Geçerli Basic Auth parolası; tarayıcı veya betikle keyfi istek | S2'yi geçer |
| A2 | Tünel içindeki kimliksiz aktör | Geçerli WireGuard eşi (sızmış veya iptal edilmemiş anahtar, T-13), parola yok | S1'i geçer, S2'de durur |
| A3 | Sunucudaki yerel süreç | Sunucuda `qit` dışı bir kullanıcı veya ele geçirilmiş başka servis | Loopback ağına erişir; S2'yi atlar |
| A4 | LLM istem enjeksiyonu | Problem metnine sağlayıcıyı yönlendiren talimat gömmek (A1 kendisi veya başka kullanıcıya yüklettiği dosya) | `/v1/interpret` üzerinden |

Not: "Ele geçirilmiş LLM sağlayıcısı" A4'ün özel durumudur (sağlayıcı çıktısı tümüyle saldırgan denetiminde); aynı kontrollerle ele alınır.

## 5. Tehditler, mevcut kontroller ve kalan risk

Önem sütunu ajan önerisidir; bağlayıcı önem denetçinindir.

### T-01 Kimliksiz erişim (A2)
- **Kontrol [D]:** Basic Auth tüm `server` bloğunda (`deploy/pilot/nginx-qit-pilot.conf:85-86`); yalnız HTTPS (`:36-38`, `:45-46`); HSTS (`:70`); Uvicorn TCP dinlemez, yalnız Unix soketi (`deploy/pilot/qit-pilot.service:37`; `qit_solver/cli.py:131-158`). Basic Auth satırları `fc01062`'de `deploy/pilot/nginx-qit-pilot.conf:88-89` olarak kaymıştır.
- **Kalan risk:** Basic Auth parolası her istekte gönderilir; oturum sonlandırma, MFA veya hesap kilitleme yok [D: yapılandırmada bulunmuyor]. TLS sertifikası kendinden imzalı olabilir (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md:106`); kullanıcıların sertifika uyarısını geçmeye alıştırılması MITM riskini artırır [V].

### T-02 Parola tahmini / kaba kuvvet (A2)
- **Kontrol [D]:** IP başına 5 istek/sn, patlama 10 (`deploy/pilot/nginx-qit-pilot.conf:17`, `:91`); bcrypt özetleri (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md:116`).
- **Kalan risk:** Hız sınırı IP başınadır. #409 (WireGuard, SNAT yok) ile her kullanıcı kendi tünel adresinden gelir; ortak NAT IP'si riski bu mimaride yoktur ve sınır kullanıcı başınadır (K4 S3 bunu ayrı tünel adresleriyle sınar). Kaba kuvvet için önce tünele girmek gerekir (T-13). Eski VPN/SNAT riski için iki bölgeli örnek (`deploy/pilot/nginx-rate-limit-two-zones.example.conf`) örnek olarak kalır. fail2ban veya başarısız giriş alarmı yok (K3 #364 kapsamına aday).

### T-03 Kullanıcılar arası veri erişimi (A1) — **kısmen giderildi: PR #373, PR #387 (K2 #366 tasarım 1–7)**
- **Kontrol [D] (`fc01062`):** nginx Basic Auth kullanıcı adını `X-QIT-User` ile iletir; istemcinin aynı adlı başlığı ezilir (`deploy/pilot/nginx-qit-pilot.conf:133`). `QIT_IDENTITY_MODE=proxy` iken (pilot şablonunda açık: `deploy/pilot/pilot.env.example`, §5 "Bireysel Kimlik") `/v1/*` yalnız Unix soketinden ve geçerli tek kimlik başlığıyla kabul edilir; yoksa `401`/`400`, tanınmayan mod değeri kapalı başarısızlıkla `500` (`qit_solver/api.py:386-442`). Oturum çerezi sunucu imzalıdır (`<kimlik>.<HMAC-SHA256>`); istemcinin seçtiği kimlik kabul edilmez (`qit_solver/api.py:920-958`). Kimlik modunda depo anahtarı `kullanıcı + "\0" + belirteç` olduğundan başka kullanıcının çerezi farklı sahip üretir; başka sahibin kaydına erişim `*_OWNER_MISMATCH` döner (`qit_solver/business/production_v2_snapshots.py:298-313`). Kullanıcı başına en çok 2 etkin kayıt (`:27-28`, `:97-102`).
- **Kalan risk:** (1) Kullanıcı ayrımı nginx'in `$remote_user`'ına dayanır; paylaşılan hesap kullanımı yalnız belgeyle yasaklanmıştır, teknik denetimi yoktur [V]. (2) Kimlik başlığına güven, bağlantının Unix soketi olmasına bağlıdır (`qit_solver/api.py:402-410`: Uvicorn'un `scope["server"]` değeri `(yol, None)` biçimindeyse güvenilir). Sokete yazabilen herhangi bir yerel süreç (`qit` kullanıcısı veya `www-data` grubunun üyeleri; aynı nginx üzerinde çalışan başka uygulamalar dahil) istediği `X-QIT-User` değerini göndererek herhangi bir kullanıcıyı taklit edebilir. Bu, T-06'daki kalan risktir [V: gruba kimlerin üye olduğu depoda yok]. (3) Kimliksiz bırakılan `QIT_IDENTITY_MODE` (varsayılan `off`) kullanıcı ayrımını kapatır; üretim şablonunda `proxy`'dir, canlı `/etc/qit/pilot.env` içeriği denetçi tarafından doğrulanmalıdır [V]. (4) Uygulama olaylarının kullanıcıya bağlanması (günlük) K3 kapsamındadır, bkz. T-11. Önem önerisi: HIGH'tan MEDIUM'a inebilir; denetçi karar verir. **#366 açık** (tasarım 8 ve kabul ölçütü 9 kalıyor).

### T-04 Siteler arası istek sahteciliği (A1 başka kullanıcıyı hedefler)
- **Kontrol [D]:** `/v1/*` için ASGI sınır denetimi (`qit_solver/api.py:376-397`): `Sec-Fetch-Site` cross-site/same-site reddi (`:346-349`), `Origin` izin listesi veya aynı köken (`:351-355`), `Origin` yoksa `Referer` (`:357-363`); çerez `HttpOnly`, `SameSite=Strict`, yol `/v1/business/production` (`:959-960`, `:1044-1045`, `:1085-1086`). nginx `X-Frame-Options DENY` (`deploy/pilot/nginx-qit-pilot.conf:68`).
- **Kalan risk:** `Origin` ve `Referer` olmayan tarayıcı dışı istemciler kabul edilir (`qit_solver/api.py:371-373`); bu bilinçli tasarımdır, A1 için ek yetki sağlamaz [D]. CSP başlığı yok [D: nginx şablonunda yok].

### T-05 Host başlığı zehirlenmesi ve sahte iletim başlıkları
- **Kontrol [D]:** Her `/v1/*` isteğinde `Host` izin listesi (`qit_solver/api.py:334-338`, `:176-184`); geçersiz yapılandırma kapalı başarısız olur (`:158-173`). `X-Forwarded-Proto` yalnız UNIX soketi veya açıkça güvenilen loopback vekilinden kabul edilir (`:231-257`, `:260-277`). nginx istemcinin `X-Forwarded-*` başlıklarını ezer (`deploy/pilot/nginx-qit-pilot.conf:116-119`).
- **`Secure` çerez bayrağı — giderildi: PR #373 (`QIT_SECURE_COOKIES`), PR #387 (şablon):** `pilot.env.example` artık `QIT_SECURE_COOKIES=1` tanımlar; `_cookie_secure` bu değerde şemaya bakmadan `True` döner (`qit_solver/api.py:972-981`), çerez `Secure`, `HttpOnly`, `SameSite=Strict`, `max_age=SESSION_TTL_SECONDS` ile verilir (`:960-964`). İlk sürümdeki bulgu (üretim şablonunda bayrak yok) bu nedenle kalktı. **Kalan risk:** Operatör `/etc/qit/pilot.env`'e bu değişkeni almazsa eski davranış geri gelir [V: canlı dosya]. [D: yapılandırma ve kod; çalışma zamanı davranışı canlı ortamda doğrulanmadı]

### T-06 Yerel süreçle kimlik doğrulamayı atlama (A3)
- **Kontrol [D]:** systemd sertleştirmesi `qit` servisini yerel süreçlerden kısmen yalıtır (`deploy/pilot/qit-pilot.service:57-70`).
- **Durum — TCP yüzeyi kapatıldı: PR #387 (K2 #366 tasarım 1; sahip kararı, #366 yanıt 1):** Pilot birimi artık TCP portu açmaz; `ExecStart=… web --uds /run/qit/qit.sock --uds-perms 0660` (`deploy/pilot/qit-pilot.service:37`), nginx yukarı akışı yalnız `server unix:/run/qit/qit.sock` (`deploy/pilot/nginx-qit-pilot.conf:24-27`). Kimlik modunda TCP'den gelen `/v1/*` isteği `401 IDENTITY_UNTRUSTED_CONNECTION` alır (`qit_solver/api.py:402-410`, `:421-422`); `QIT_TRUST_PROXY_HEADERS` loopback güveni kimlik için geçerli değildir (`:407`). Bu, ilk sürümdeki "loopback TCP üzerinden kimliksiz erişim" bulgusunu kapatır; **T-06 için ayrı issue açılmamıştır** (sahip kararı) ve bu iş #366 altında izlenir.
- **Kalan risk:** (1) Soket `0660 qit:www-data`, dizin `/run/qit` `0750` (`deploy/pilot/qit-pilot.service:16`, `:45-46`); sokete bağlanabilen her süreç (`www-data` grubu üyeleri, aynı makinedeki başka nginx siteleri) nginx'i ve Basic Auth'u atlayıp kimlik başlığını kendisi yazabilir (T-03 kalan risk 2). (2) Birleşik `main`'de kimlik modu kapalıyken (`off`, kod varsayılanı) başlık yok sayılır ve oturum yalnız çereze bağlıdır (`qit_solver/api.py:394-399`); `qit web` TCP varsayılanı kimliksiz geliştirme yoludur. (3) Yerel `Host` kontrolü loopback değerleri hâlâ kabul eder (`qit_solver/api.py:106`, `:185-187`); soket modunda bu yüzey değildir, TCP modunda öyledir. Önem önerisi: HIGH'tan LOW'a inebilir (sunucunun tek amaçlı olup olmadığı ve `www-data` üyeliği [V]); denetçi karar verir. HA'da iki soket gerekir, bkz. §7.

### T-07 Hizmet engelleme (A1, A2)
- **Kontrol [D]:**
  - Gövde sınırları: nginx `client_max_body_size` 2M/5M/6M/3M (`deploy/pilot/nginx-qit-pilot.conf:77`, `:152`, `:163`, `:172`); uygulama JSON sınırı 2 MiB, akış sırasında da sayılır (`qit_solver/api.py:99`, `:400-412`).
  - İstemci zaman aşımları (`deploy/pilot/nginx-qit-pilot.conf:79-80`) ve vekil zaman aşımı 120 s (#408/#412: en uzun kuyruk beklemesi 75 s + çözücü sert tavanı 40 s).
  - Çözücü eşzamanlılık tavanı (varsayılan 2); #408 sonrası dolunca istek örnek başına en çok 5 bekleyenli, en çok 60 s'lik süreç içi kuyruğa girer, kuyruk dolunca veya bekleme dolunca `busy`; kimlik modunda kullanıcı başına tek çözüm (ikincisi 409 `solve_in_progress`). Satır numaraları #408 öncesi koda göredir: tavan ve `busy` (`qit_solver/http_execution.py:37-54`, `:91-92`); zaman aşımı en çok 120 s (`:22-28`, `:101`, `:122-125`); RLIMIT_AS (`:57-60`, `:107`); zaman aşımında tüm süreç grubu öldürülür (`:63-79`, `:151-163`).
  - İçe aktarma alt süreci: tek eşzamanlı, RLIMIT_CPU 5 s + RLIMIT_AS 512 MiB, 10 s zaman aşımı (`qit_solver/business/production_v2_execution.py:21-35`, `:25-27`, `:51-53`).
  - Birim düzeyi: `TasksMax=64`, `MemoryMax=2G` (`deploy/pilot/qit-pilot.service:72-73`); çökme döngüsü sınırı `StartLimitIntervalSec=300`, `StartLimitBurst=5` (`:8-9`).
  - Kullanıcı başına en çok 2 etkin kayıt (`SNAPSHOT_USER_CAPACITY`) ve LLM için ayrı eşzamanlılık tavanı (aşağıda).
- **Kalan risk:**
  1. **Giderildi: PR #365 (K1).** `/v1/interpret` LLM çağrısı artık olay döngüsünü kilitlemez: iş parçacığı havuzunda çalışır (`qit_solver/api.py:1355`), çözüm slotlarından bağımsız `llm_capacity` tavanı (varsayılan 2, `QIT_HTTP_LLM_MAX_ACTIVE`) dolunca `503 LLM_BUSY` + `Retry-After` döner (`:1309-1318`, `:1352-1354`); slot, çağıran görev iptal olsa bile iş parçacığı bitince bırakılır (`:1328-1334`). Kalan: sağlayıcı çağrısı iptal edilemez, 30 s'ye kadar bir iş parçacığı tutar (`qit_solver/providers/openai_provider.py:9`, `:56-57`); tavan 2 olduğundan iki kullanıcı LLM kapasitesini tüketebilir (yalnız `interpreter=llm`'i etkiler, çözümü değil). Önem önerisi: HIGH'tan LOW'a.
  2. **Kısmen giderildi: PR #387.** Örnek başına küresel 8 etkin kayıt kalır (`qit_solver/business/production_v2_snapshots.py:27`), ancak kimlik modunda kullanıcı başına tavan 2'dir (`:28`, `:97-102`); kimlik başlığı sunucu tarafında zorunlu olduğundan tek kullanıcı çerez çoğaltarak 8'i dolduramaz. Kalan: dört kullanıcı birlikte 8 kaydı 1800 s boyunca (`:23`) doldurabilir ve diğerleri `SNAPSHOT_CAPACITY` alır; 10 kullanıcılı pilotta bu yerel bir kapasite sınırıdır, saldırı için kimlikli hesap gerekir. HA'da kapasite örnek başınadır (§7). Önem önerisi: MEDIUM'dan LOW'a; denetçi karar verir.
  3. **Kısmen giderildi: PR #368 (K3 kapsamında).** `OOMPolicy=continue` ve `OOMScoreAdjust=-500` ana süreci korur, çözücü ve içe aktarma alt süreçleri kendilerini `oom_score_adj=1000` yapar (`deploy/pilot/qit-pilot.service:85-86`; `qit_solver/oom_priority.py`; `qit_solver/http_execution.py:64`; `qit_solver/business/production_v2_execution.py:31`), `Restart=on-failure` (`:52`) ve başlatma sınırı vardır. Çekirdek, kurban seçimini garanti etmez; ana sürecin yine de öldürülmesi tüm oturumları düşürür (OOM provası K4 S7(b) ile yapılacak) [V]. Alarm, merkezi günlük ve rollback hâlâ **#364 (K3)** kapsamındadır.
  4. Kapasite sayaçları süreç içidir (`qit_solver/http_execution.py:37-54`); çok worker'a geçiş tavanı çoğaltır. **#361 (K1)** kapsamında; bkz. §7.

### T-08 LLM sağlayıcısına veri çıkışı (A1 kendi verisi için; işletmeci riski)
- **Kontrol [D]:** Varsayılan yorumlayıcı deterministiktir; LLM yalnız açık `interpreter=llm` + `provider` ile çağrılır (`qit_solver/api.py:1199-1207`). Sağlayıcı yalnız anahtar ve SDK varsa kaydolur (`qit_solver/llm_interpreter.py:40-52`). İstek tek seferlik, araçsız, `store=False`, yeniden deneme yok (`qit_solver/providers/openai_provider.py:56-57`, `:64-72`).
- **Kalan risk:** Kullanıcı metni ve yapılandırılmış verinin tamamı üçüncü tarafa gider (`qit_solver/providers/openai_provider.py:67`). Sahip kararıyla LLM üretimde açık kalacak (#357). Veri kapsamı, bildirim ve sözleşme kararı verildi (SK-14, `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §0): varsayılan yalnız metin, `data` yalnız açık onayla, sunucu izin listesi; sözleşme veya yazılı kabul K6 ön koşulu, yetişmezse LLM kapalı başlar. Uygulama #366 tasarım 8'e bağlıdır. Sağlayıcı kullanımının kim tarafından, ne kadar yapıldığına dair kullanıcı bazlı kayıt yok (T-03 ile bağlantılı).

### T-09 İstem enjeksiyonu (A4)
- **Kontrol [D]:** Sağlayıcı çıktısı güvenilmeyen öneridir (`qit_solver/llm_interpreter.py:1`). Katı şema: anahtar kümesi tam eşleşme, sonlu JSON (`:71-88`). Problem ailesi/amaç deterministik yorumlayıcıyla çelişirse ret (`:115-124`); yapılandırılmış veriyle çelişen alan ret (`:143-150`); metinde olmayan değer ret — her yaprak değer kaynak alıntısında ve alıntı özgün metinde geçmelidir (`:151-155`, `:95-103`). Talimat metni sağlayıcıya istek içindeki talimatlara uymamasını söyler (`qit_solver/providers/openai_provider.py:29-38`); `tools=[]` (`:70`). Yorum otomatik çözüm başlatmaz (`README.md:540`).
- **Kalan risk:** Enjeksiyon en çok saldırganın kendi taslağını, metinde geçen değerlerle bozabilir; başka kullanıcıya veya sunucuya yetki kazandırmaz [D: sağlayıcıya araç verilmiyor, çıktı yalnız taslağa yazılır]. Kaynak alıntıları yanıtla geri döner (`qit_solver/llm_interpreter.py:158-159`); web arayüzünde `innerHTML` kullanımı bulunmadı (`qit_solver/web/*.js` içinde `grep innerHTML` sıfır sonuç) [D]; diğer DOM yazım yolları denetçi tarafından incelenmeli [V].

### T-10 Sırların açığa çıkması (A1, A3)
- **Kontrol [D]:** Dosya izinleri: `htpasswd` `640 root:www-data` (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md:125-126`), TLS anahtarı `600` (`:100`), `pilot.env` `600` (`:139`); tam disk şifreleme önerisi (`:368`); servis `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp` (`deploy/pilot/qit-pilot.service:57-60`). Beklenmeyen hatalarda istemciye ayrıntı verilmez (`qit_solver/api.py:95-103`).
- **Alt süreçlere sır aktarımı — giderildi: #381, PR #385 (`069fc3c`):** Çözücü ve içe aktarma alt süreçleri artık üst ortamı devralmaz; `qit_solver/subprocess_env.py` izin listeli bir ortam kurar: sabit ad listesi (`PATH`, `HOME`, `LANG`, iş parçacığı sayısı değişkenleri vb.), `LC_*` ve `QIT_*` önekleri; adında `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `PASSWD` veya `CREDENTIAL` geçen `QIT_*` adları da kopyalanmaz (`qit_solver/subprocess_env.py:13-22`, `:34-40`). Kullanım yerleri: `qit_solver/http_execution.py:99`, `qit_solver/business/production_v2_execution.py:48`. `OPENAI_API_KEY` izin listesinde olmadığından alt süreçlere geçmez; bu, `docs/openblas_execution_adapter_design_NO_RUN.md:140`'taki tasarım ilkesiyle uyumludur. Kanıt: `tests/test_subprocess_env_allowlist.py` (izin listesi birim testi, gerçek alt süreçte anahtarın görünmemesi, çözücü/içe aktarma/P2A ayrıştırıcı ortamı). **Denetçi için kontrol:** T-10 açık risk değil, izin listesinin doğru çalıştığını doğrulama konusudur. Bilinçli kalanlar: (1) `PYTHONPATH` ve `QIT_*` (gizli işaretçisiz) geçer; gizli bir değer işaretçisiz bir `QIT_*` adıyla verilirse alt sürece ulaşır [D: kod]. (2) `PYTHONUNBUFFERED` izin listesinde yoktur, alt süreçlere geçmez; sonucu bittiğinde yazdıkları için etkisi yoktur (koordinatör notu, #367). Alt süreçler ağ erişimini birim düzeyinde devralır; `RestrictAddressFamilies` `AF_INET`'e izin verir (`deploy/pilot/qit-pilot.service:100`), yani sır taşımasalar da ağ çıkışları kapalı değildir. Önem önerisi: MEDIUM'dan LOW'a (kalan: sırrı olmayan alt süreçlerin ağ erişimi).
- **Kalan risk — anahtarın yeri:** Karar verildi (SK-14): yalnız `/etc/qit/pilot.env` (`root`, `0600`, `EnvironmentFile`); hizmete özel anahtar + harcama sınırı; 90 günde bir ve şüphede hemen rotasyon, örnekler birer birer yeniden başlatılır. Prosedür K3 (#364) işletim belgesine yazılacak.

### T-11 Günlükler ve izlenebilirlik
- **Kontrol [D]:** nginx `combined` erişim günlüğü Basic Auth kullanıcı adını açık yazar; günlükler ayrı dizindedir (`/var/log/nginx/qit`, `0750 root:adm`) ve `deploy/pilot/logrotate-qit-nginx` ile 30 gün saklanır (`deploy/pilot/nginx-qit-pilot.conf:102-106`; `deploy/pilot/PILOT_OPERATIONS_GUIDE.md:256`, `:385`; PR #387, sahip kararı #366 yanıt 3). Uygulama hataları journald'ye (`deploy/pilot/qit-pilot.service:60-61`; `qit_solver/api.py:95-103` yalnız yöntem, yol ve istisna türü).
- **Kalan risk:** Uygulama olayları kullanıcıya hâlâ bağlanmaz: kimlik `scope["state"]`'e yazılır ama uygulama günlüğüne eklenmez [D: `qit_solver/api.py:413-435` günlük yazmaz; denetçi doğrulamalı]; kullanıcı eşlemesi nginx günlüğü ve zaman damgasıyla yapılır. Merkezi günlük, alarm ve kaba kuvvet için kısa sürede çok sayıda `401` kuralı yok — **#364 (K3)**. [V] Günlüklerde problem verisi bulunup bulunmadığı denetlenmedi.

### T-13 WireGuard erişim katmanı (A2, dış saldırgan; #409)
Sahip kararı (6 Aralık 2026, #357 yorumu, seçenek A): sunucu kiralanır, kullanıcılar **sunucunun kendi WireGuard tüneliyle** bağlanır. Bu katman artık "VPN altyapısının kendisi" değildir; kapsam içidir.
- **Kontrol [D: şablon, sunucuda koşulmadı]:** Dışarıya yalnız UDP 51820 (WireGuard) açık; yönetim SSH'ı (TCP 22) yalnız `wg0`'dan (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184); nginx 80/443 yalnız `wg0` arayüzünden ve tünel ağından, 8000 kapalı, `forward` drop (`deploy/pilot/nftables-qit-wireguard.conf`). nginx yalnız tünel adresini dinler, joker dinleme yok (`deploy/pilot/nginx-qit-pilot.conf` `listen 10.80.0.1:443`); wg0 yokken nginx başlamaz (`deploy/pilot/nginx-after-wireguard.conf`, `Requires=wg-quick@wg0.service`). Kullanıcı başına eş ve sabit `/32` (`deploy/pilot/wireguard/wg0.conf.example`); sunucu özel anahtarı `wg0.conf` dışında, yalnız şifreli yedekte. Arayüz yok/kapalı → critical alarm (`deploy/pilot/qit-healthcheck.sh` `check_wireguard`). Statik testler: `tests/test_409_wireguard_access.py`.
- **T-13.1 Kullanıcı özel anahtarının sızması:** sızan anahtarla tünele girilir, ama Basic Auth parolası ayrıca gerekir (iki etken: cihazdaki anahtar + parola). Dağıtım yolu (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184): anahtar kullanıcının cihazında üretilir, yalnız genel anahtar gönderilir ve telefonla teyit edilir; özel anahtar hiçbir kanaldan geçmez (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md` §13.3). Kalan risk: cihazın kendisi ele geçirilirse anahtar ve (tarayıcıda kayıtlıysa) parola birlikte gider [V].
- **T-13.2 İptal gecikmesi:** `wg set wg0 peer … remove` canlı arayüzden hemen kaldırır (§13.4); gecikme yöneticinin tepki süresidir. Kalan risk: kalıcı dosyadan silinmezse yeniden başlatmada eş geri gelir; yedekten geri yüklemede iptal edilen eşlerin geri gelmesi (kılavuz denetim adımı var) [V]. İptal sonrası bellekteki oturum en geç 1800 sn'de düşer (T-03).
- **T-13.3 Port taraması ve dışarıdan erişim:** WireGuard yetkisiz paketlere yanıt vermez (tarayıcıya kapalı görünür) [V: WireGuard tasarım özelliği, sunucuda gözlenmedi]. TCP 22 dahil hiçbir TCP portu dışarıya açık değildir; dışarıda yalnız UDP 51820 kalır. K4 S0 olgusu `outside_wireguard_tcp_closed` dışarıdan 22, 443 ve 8000'in kapalı olduğunu kanıt olarak ister (`scripts/analyze_k4.py` `eval_s0`).
- **T-13.4 Sağlayıcı ağı ve sağlayıcı erişimi:** kiralık sağlayıcı ağı tünel dışındaki trafiği görür; tünel içi şifrelidir. Sağlayıcının hipervizör/konsol erişimi (bellek, disk) bu modelin dışındadır ve sözleşmeyle yönetilir [V]. Sağlayıcının UDP'ye izin vermesi sahip tarafından sunucu seçilirken doğrulanır. SSH yalnız tünelden açık olduğu için kurtarma yolu yalnız sağlayıcı konsoludur; konsol kurulumdan önce doğrulanır (§13.2) ve hesabının güvenliği (MFA) işletmecinin sorumluluğudur [V]. Konsol hesabının ele geçirilmesi sunucunun ele geçirilmesidir.
- **T-13.5 Kullanıcılar arası tünel erişimi:** sunucu yönlendirme yapmaz (`ip_forward` kapalı, `forward` drop); eşler birbirine ulaşamaz [D: şablon]. Bir eşin `AllowedIPs` dışındaki kaynak adresiyle gelen paketi WireGuard düşürür (adres taklidi yok) [V: WireGuard tasarım özelliği].
- **T-13.6 Kilitlenme (yanlış güvenlik duvarı veya WireGuard arızası):** SSH yalnız tünelden açık olduğundan WireGuard arızası yönetim erişimini de keser. Kontrol: kurulumdan önce konsol doğrulaması, tünelden SSH denenmeden kural uygulanmaz, kural 5 dakikalık geri alma zamanlayıcısıyla ve yalnız kendi dosyasıyla yüklenir; `flush ruleset` içeren `/etc/nftables.conf` elle yüklenmez, kurulumdan önce ufw/docker denetlenir (§13.5). Kalan risk erişilebilirliktir (konsola bağımlılık), güvenlik açığı değildir.
- **Önem önerisi:** LOW (iki etkenli erişim, dışarıda yalnız UDP 51820; kalan: cihaz ele geçirilmesi, konsol hesabı ve iptal disiplini). Denetçi değerlendirir.

### T-12 Tedarik zinciri
- **Kontrol [D]:** Bağımlılıklar aralıkla sınırlanmıştır (`requirements.txt:3-4`).
- **Kalan risk:** Özetle (hash) kilitlenmiş bağımlılık dosyası yok; kurulum anında farklı sürüm gelebilir [D: depoda kilit dosyası yok]. Önem önerisi: LOW–MEDIUM; denetçi değerlendirir.

## 6. Açık riskler ve ilgili kayıtlar (özet)

| Risk | Tehdit | Önem önerisi | Kayıt |
|---|---|---|---|
| LLM çağrısı olay döngüsünü kilitler | T-07.1 | **Giderildi** (kalan: LOW, LLM tavanı 2) | PR #365 (K1) birleşti |
| Çok worker / boyutlandırma, süreç içi sayaçlar | T-07.4, §7 | HIGH | #361 (K1) açık; HA uygulaması bekliyor |
| Kullanıcı kimliği uygulamaya ulaşmıyor; sahiplik yalnız çereze bağlı | T-03 | **Kısmen giderildi** (kalan: sokete yazan yerel süreç kimlik taklidi) | PR #373, #387; #366 (K2) açık: tasarım 8, kabul ölçütü 9 |
| Üretim şablonunda `Secure` çerez bayrağı yok | T-05 | **Giderildi** (operatör `pilot.env`'e almalı) | PR #373, #387 |
| Anlık görüntü deposu küresel 8 kayıtla tüketilebilir | T-07.2 | **Kısmen giderildi** (kullanıcı başına 2; kalan LOW) | PR #387 |
| OOM kurbanı ana süreç; alarm, merkezi günlük, rollback | T-07.3, T-11, T-02 | **Kısmen giderildi** (OOM politikası); alarm, merkezi günlük, rollback açık | PR #368; #364 (K3) açık |
| Loopback TCP üzerinden yerel kimliksiz erişim | T-06 | **TCP yüzeyi kapandı**; kalan: sokete bağlanabilen yerel süreç (LOW–HIGH, sunucuya bağlı) | PR #387 (Unix soketi); ayrı issue yok (sahip kararı), #366 altında |
| `OPENAI_API_KEY` alt süreçlere aktarılıyor | T-10 | **Giderildi** | #381 kapandı, PR #385 (`069fc3c`) |
| LLM'e veri çıkışı: sözleşme ve bildirim | T-08 | — | SAHİP KARARI BEKLİYOR |
| Hash kilitli bağımlılık yok | T-12 | LOW–MEDIUM | Kayıt yok |
| WireGuard katmanı: cihaz/anahtar ele geçirilmesi, konsol hesabı, iptal disiplini | T-13 | LOW (şablon; sunucuda koşulmadı) | #409; dağıtım yolu ve SSH yalnız tünelden: sahip kararı 6 Aralık 2026, #409 yorumu 7461360184 |
| Ajanın sahip talimatıyla yazdığı onay yorumu, sahibin yazdığından yalnız nottan ayırt edilir (kabul edilen risk; yönetişim) | — | Sahip kabulü | #369 yorumu 7460372143; K6 §8 S2 |

## 7. Yüksek erişilebilirlik bileşenleri — K1 HA kararı verildi

**Sahip kararı (SK-13, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor):** HA düzeyi **süreç arızası**dır. Makine arızası kapsam dışıdır; #357'deki "çoklu makine ölçekleme" ve "kalıcı veri" kapsam dışı satırları korunur.

- Tek makinede **2 ayrı Uvicorn örneği**: ayrı systemd birimi, **ayrı Unix soketi** (ör. `/run/qit/qit-a.sock`, `/run/qit/qit-b.sock`, `0660 qit:www-data`). İlk karar metni "ayrı `127.0.0.1` portu" idi (PR #379); PR #387'den beri pilot profilinde (`QIT_IDENTITY_MODE=proxy`) `/v1/*` yalnız Unix soketinden kabul edildiği ve TCP `401 IDENTITY_UNTRUSTED_CONNECTION` aldığı için port tabanlı iki örnek çalışmaz (`qit_solver/api.py:402-410`, `:421-422`). Bu bir karar değişikliği değil, kararın uygulama biçimidir (koordinatör notu, #361). `uvicorn --workers` kullanılmaz; nginx işçiye yapışamaz.
- nginx yukarı akışı: **`hash $remote_user consistent`**; her kullanıcının istekleri aynı örneğe gider. Örnek düşerse nginx kullanıcıyı sağlam örneğe aktarır.
- Oturum imza anahtarı **süreç başına** kalır (`qit_solver/api.py:924`, `:920-923` açıklaması); paylaşılan sır yoktur. Aktarılan kullanıcının çerezi yeni örnekte geçersizdir ve yeni oturum açılır.
- Önizleme/onay deposu süreç içinde kalır (`qit_solver/business/production_v2_snapshots.py:22-30`); **çöken örnekteki oturumların kaybı kabul edilmiştir**. Paylaşılan depo yoktur.
- Eşzamanlılık örnek başınadır: `QIT_HTTP_SOLVER_MAX_ACTIVE=2`, toplam 4. Küresel koordinatör yoktur. #408: çözüm kuyruğu (5 bekleyen, 60 s) ve kullanıcı başına tek çözüm sayacı da örnek başına ve süreç içidir.
- RTO ≤ 30 s: bir örnek `kill -9` ile öldürüldükten sonra yeni bir çözüm isteği 30 s içinde başarılı olur (K4 S10).

Bu modelin eklediği veya değiştirdiği tehditler (denetçi için; §5 tablosuna taşınması denetim SHA'sı dondurulurken yapılır):

| Bileşen | Bugünkü durum | Eklenen / değişen tehdit |
|---|---|---|
| İki Unix soketi (uygulanacak biçim) | Tek soket `/run/qit/qit.sock` (`deploy/pilot/qit-pilot.service:37`, `deploy/pilot/nginx-qit-pilot.conf:25`) | T-06'nın TCP yüzeyi pilot profilinde zaten kapalıdır; HA ile ikinci bir soket eklenir ve her ikisi de kimlik başlığına güvenilen yüzeydir (T-03 kalan risk 2: sokete yazabilen yerel süreç kimlik taklidi yapabilir). Soket izinleri ve dizin sahipliği iki örnek için aynı olmalıdır. |
| Ortak `RuntimeDirectory=qit` | Tek birim (`deploy/pilot/qit-pilot.service:45`) | İki birim aynı `RuntimeDirectory` değerini paylaşırsa biri durduğunda systemd `/run/qit`'i siler ve diğerinin soketi de gider; bu RTO ve erişilebilirlik iddiasını bozar. Örnek başına ayrı dizin veya `RuntimeDirectoryPreserve=yes` gerekir (#361 koordinatör notu; #387 PR gövdesi, soru 3). Uygulama sonrası denetçi doğrular. |
| `hash $remote_user` yönlendirmesi | Yok | Kullanıcı adı yönlendirmeyi belirler. #408 sonrası tek kullanıcı aynı anda en çok bir çözüm tutabilir (çalışan veya kuyruktaki; ikincisi 409), bu yüzden tek kullanıcı bir örneğin slotlarını ve kuyruğunu dolduramaz; aynı örneğe düşen birçok kullanıcı yine kuyruğu doldurabilir (o örnekteki diğer kullanıcılar `503 solver_busy` alır). Sınır örnek başınadır: bir örnek düştüğünde nginx yönlendirme penceresinde kullanıcı diğer örnekte de çözüm başlatabilir (çöken örnekteki iş zaten kayıptır). Kullanıcılar arası veri ayrımı değişmez: sahiplik kullanıcı + imzalı çerez belirtecine bağlıdır (T-03); kimlik modunda kullanıcı başına 2 kayıt tavanı örnek başınadır. |
| Örnek aktarımı | Yok | Aktarılan kullanıcı yeni oturum alır; eski oturum kimlikleri yeni örnekte tanınmaz (sabitleme veya sızıntı yolu açılmaz; denetçi doğrular). |
| Örnek başına sayaçlar | Süreç başına | Toplam tavan 4 iken bir örnek dolu, diğeri boş olabilir; kapasite iddiası örnek başına kurulur. |
| Tek nginx, tek makine | Aynı | Makine ve nginx tek hata noktası olarak kalır; bu, sahip kararıyla kabul edilen kapsam sınırıdır, kapatılmış tehdit değildir. |
| Sırlar ve günlükler | Tek makine | Düğümler arası sır dağıtımı ve günlük toplama tehditleri doğmaz (tek makine). |

**Durum:** `K1 HA KARARI VERİLDİ`. Uygulama (iki birim, iki Unix soketi, nginx yukarı akışında iki `server unix:…` satırı ve `hash $remote_user consistent`) `fc01062` itibarıyla `main`'de **yoktur**; ayrı bir oturumda yapılmaktadır. Bu bölüm uygulanacak biçimi anlatır, uygulanmış durumu değil. Denetlenecek SHA uygulama birleştikten sonra dondurulur ve bu bölüm o SHA'ya göre yeniden doğrulanır.

## 8. Doğrulama notu

- İlk sürümdeki `yol:satır` atıfları `origin/main` `f10af4d` üzerinde `git show origin/main:<yol>` çıktısıyla karşılaştırıldı. 5 Aralık 2026 tazelemesinde değişen satırların (başlıkta sayılanlar) atıfları `fc01062` üzerinde kodla yeniden okunup sabitlendi; **kalan atıflar (ör. T-02, T-04, T-08, T-09, T-12, V1–V8 tablosu, `qit_solver/api.py` ve `deploy/pilot/*` içindeki dokunulmayanlar) yeniden sabitlenmedi** ve kaymış olabilir. Denetim SHA'sı dondurulurken hepsi yeniden doğrulanır; denetçi atıfı satır numarasıyla değil içerikle eşleştirmelidir.
- [V] işaretli iddialar: WireGuard ve nftables şablonlarının sunucuda uygulanmış olması (#409; 443 ve 8000'in WireGuard dışından kapalı olması K4 S0 olgusuyla kanıtlanır), WireGuard'ın tasarım özellikleri (yetkisiz pakete yanıt vermeme, `AllowedIPs` kaynak denetimi), kendinden imzalı sertifika alışkanlığı, sunucunun tek amaçlı olup olmadığı, `OPENAI_API_KEY`'in üretimde nerede tutulacağı, günlüklerde problem verisi bulunup bulunmadığı, DOM yazım yollarının tamamı. Bunlar canlı ortamda veya kodun tamamında denetçi tarafından doğrulanmalıdır.
- Hiçbir canlı sistem, sızma testi veya çalışma zamanı ölçümü yapılmadı.
