# K5 — QIT Solver Üretim Servisi Tehdit Modeli (denetçi hazırlık belgesi)

**Belge Kimliği:** `docs/reports/K5_PRODUCTION_THREAT_MODEL.md`
**Statü:** `DRAFT_FOR_EXTERNAL_AUDIT` — taslak; bağımsız denetim veya insan onayı yerine geçmez.
**Tarih:** 2026-12-04
**Bağlı kayıtlar:** #357 (üretim hazırlığı), #367 (K5 bağımsız dış denetim), #361 (K1), #366 (K2), #364 (K3), PR #365 (K1 `/v1/interpret`).
**Kanıt tabanı:** `origin/main` `f10af4d` (PR #363 merge). Her `yol:satır` atfı bu commit üzerinde `git show origin/main:<yol>` ile kontrol edildi.
**Hazırlayan:** Claude (yürütücü ajan). Bu belge bir yapay zekâ çıktısıdır; `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md:190` gereği denetçi raporu yerine geçmez. Denetçi her iddiayı kendisi doğrulamalıdır.

İşaretler: **[D]** = atıflı satırla doğrulandı; **[V]** = varsayım veya depoda kanıtı olmayan işletim bilgisi (denetçi doğrulamalı).

> [!IMPORTANT]
> Denetlenecek hedef bugünkü PILOT-03 yapılandırması değildir. K1 (#361, PR #365), K2 (#366) ve K3 (#364) değişiklikleri birleştikten sonra denetlenecek commit SHA'sı dondurulur ve bu belge o SHA'ya göre yeniden doğrulanır (bkz. [`K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md`](K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md) §6). Aşağıdaki "açık risk" satırlarının bir kısmı bu işlerle kapanacaktır.

---

## 1. Kapsam

- **Kapsamda:** QIT Solver MVP HTTP servisi (`qit_solver/api.py`), alt süreç yürütücüleri, üretim v2 anlık görüntü deposu, LLM yorumlayıcı ve OpenAI sağlayıcı bağdaştırıcısı, `deploy/pilot/` altındaki nginx, systemd ve ortam şablonları ile işletim kılavuzu.
- **Kapsam dışı (bu belgede):** M3/WP7 araştırma çalışma zamanı (`qit-worker`, `qit-auth`, `qit-ledger`, `qit-supervisor`, `qit-verifier`); o K5b/A1 denetiminin konusudur (`docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md:5`). [D] `qit_solver` paketi M3/WP7 koduna bağlı değildir (#367 gövdesindeki analiz; denetçi `grep -rn "qit_worker\|qit_ledger" qit_solver/` ile yeniden doğrulamalıdır).
- **Kapsam dışı (genel):** Çekirdek sıfır-gün açıkları, donanım yan kanalları, host `root` hesabının ele geçirilmesi, VPN altyapısının kendisi.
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
        │  (VPN veya iç VLAN)                                   [S1]
        ▼
 nginx :443  TLS 1.2/1.3 + HTTP Basic Auth + hız sınırı + gövde sınırı   [S2]
        │  proxy_pass http://127.0.0.1:8000 (loopback TCP)      [S3]
        ▼
 Uvicorn tek worker (User=qit, systemd sertleştirme) — FastAPI + _LocalBoundary
        │                     │
        │ stdin/stdout JSON   │ HTTPS (OpenAI Responses API)    [S5]
        ▼                     ▼
 Çözücü/import alt süreçleri   Dış LLM sağlayıcısı (üçüncü taraf)
 (RLIMIT_AS 512 MiB, ayrı süreç grubu)                         [S4]
```

| Sınır | Tanım | Kontrol | Kanıt |
|---|---|---|---|
| S1 | İnternet → iç ağ | Sunucu internete açılmaz; yalnız VPN/VLAN | [V] Yalnız işletim kılavuzunda talimat: `deploy/pilot/PILOT_OPERATIONS_GUIDE.md:17`; depoda ağ yapılandırması yok |
| S2 | İç ağ → nginx | HTTP→HTTPS yönlendirme, TLS, Basic Auth tüm rotalarda, IP başına hız sınırı | [D] `deploy/pilot/nginx-qit-pilot.conf:36-38`, `:56-62`, `:85-86`, `:17`, `:91` |
| S3 | nginx → Uvicorn | Uvicorn yalnız `127.0.0.1:8000`; nginx `X-Forwarded-*` başlıklarını kendi değerleriyle yeniden yazar | [D] `deploy/pilot/qit-pilot.service:26`; `deploy/pilot/nginx-qit-pilot.conf:21-22`, `:116-119`. [V] 8000 portunun dışarıdan kapalı olduğu yalnız kılavuz testiyle: `deploy/pilot/PILOT_OPERATIONS_GUIDE.md:242-245` |
| S4 | Uvicorn → alt süreç | Her çözüm ayrı süreçte, yeni oturum/süreç grubu, RLIMIT_AS, duvar saati zaman aşımı, eşzamanlılık tavanı | [D] `qit_solver/http_execution.py:103-107`, `:57-60`, `:122-125`, `:91-92` |
| S5 | Uvicorn → LLM sağlayıcısı | Yalnız açık `interpreter=llm` seçiminde; çıktı güvenilmeyen öneri olarak doğrulanır | [D] `qit_solver/api.py:1199-1207`; `qit_solver/llm_interpreter.py:1`, `:106-108` |

## 4. Saldırgan profilleri

| Kod | Profil | Yetenek | Varsayılan erişim |
|---|---|---|---|
| A1 | Kimlikli kötü niyetli kullanıcı | Geçerli Basic Auth parolası; tarayıcı veya betikle keyfi istek | S2'yi geçer |
| A2 | İç ağdaki kimliksiz aktör | VPN/VLAN'a erişim, parola yok | S1'i geçer, S2'de durur |
| A3 | Sunucudaki yerel süreç | Sunucuda `qit` dışı bir kullanıcı veya ele geçirilmiş başka servis | Loopback ağına erişir; S2'yi atlar |
| A4 | LLM istem enjeksiyonu | Problem metnine sağlayıcıyı yönlendiren talimat gömmek (A1 kendisi veya başka kullanıcıya yüklettiği dosya) | `/v1/interpret` üzerinden |

Not: "Ele geçirilmiş LLM sağlayıcısı" A4'ün özel durumudur (sağlayıcı çıktısı tümüyle saldırgan denetiminde); aynı kontrollerle ele alınır.

## 5. Tehditler, mevcut kontroller ve kalan risk

Önem sütunu ajan önerisidir; bağlayıcı önem denetçinindir.

### T-01 Kimliksiz erişim (A2)
- **Kontrol [D]:** Basic Auth tüm `server` bloğunda (`deploy/pilot/nginx-qit-pilot.conf:85-86`); yalnız HTTPS (`:36-38`, `:45-46`); HSTS (`:70`); Uvicorn yalnız loopback (`deploy/pilot/qit-pilot.service:26`; `qit_solver/cli.py:218`).
- **Kalan risk:** Basic Auth parolası her istekte gönderilir; oturum sonlandırma, MFA veya hesap kilitleme yok [D: yapılandırmada bulunmuyor]. TLS sertifikası kendinden imzalı olabilir (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md:106`); kullanıcıların sertifika uyarısını geçmeye alıştırılması MITM riskini artırır [V].

### T-02 Parola tahmini / kaba kuvvet (A2)
- **Kontrol [D]:** IP başına 5 istek/sn, patlama 10 (`deploy/pilot/nginx-qit-pilot.conf:17`, `:91`); bcrypt özetleri (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md:116`).
- **Kalan risk:** Hız sınırı IP başınadır; VPN NAT arkasında tüm kullanıcılar tek IP paylaşırsa hem kaba kuvvet sınırı zayıflar hem meşru kullanıcılar 429 alabilir [V]. fail2ban veya başarısız giriş alarmı yok (K3 #364 kapsamına aday).

### T-03 Kullanıcılar arası veri erişimi (A1) — **açık, K2 #366**
- **Kontrol [D]:** Üretim v2 kayıtlarının sahibi çerez değerinin SHA-256'sıdır (`qit_solver/business/production_v2_snapshots.py:40-42`); başka sahibin kimliğine erişim `*_OWNER_MISMATCH` döner (`:229-245`); kimlikler 256 bit rastgele (`:220`, `qit_solver/api.py:849`).
- **Kalan risk:** Uygulama Basic Auth kimliğini hiç görmez: nginx `$remote_user` iletmez (`deploy/pilot/nginx-qit-pilot.conf:110-122` yalnız `Host`, `Origin`, `X-*` ve `Connection` başlıklarını ayarlar). Sahiplik yalnız tarayıcı çerezine bağlıdır; çerez sızarsa veri sızar, kullanıcı ayrımı denetlenemez ve günlüklenemez. **#366 (K2)** ile ele alınıyor; K2 alt oturumu çerez sertleştirmesi üzerinde çalışıyor. Önem önerisi: HIGH.

### T-04 Siteler arası istek sahteciliği (A1 başka kullanıcıyı hedefler)
- **Kontrol [D]:** `/v1/*` için ASGI sınır denetimi (`qit_solver/api.py:376-397`): `Sec-Fetch-Site` cross-site/same-site reddi (`:346-349`), `Origin` izin listesi veya aynı köken (`:351-355`), `Origin` yoksa `Referer` (`:357-363`); çerez `HttpOnly`, `SameSite=Strict`, yol `/v1/business/production` (`:959-960`, `:1044-1045`, `:1085-1086`). nginx `X-Frame-Options DENY` (`deploy/pilot/nginx-qit-pilot.conf:68`).
- **Kalan risk:** `Origin` ve `Referer` olmayan tarayıcı dışı istemciler kabul edilir (`qit_solver/api.py:371-373`); bu bilinçli tasarımdır, A1 için ek yetki sağlamaz [D]. CSP başlığı yok [D: nginx şablonunda yok].

### T-05 Host başlığı zehirlenmesi ve sahte iletim başlıkları
- **Kontrol [D]:** Her `/v1/*` isteğinde `Host` izin listesi (`qit_solver/api.py:334-338`, `:176-184`); geçersiz yapılandırma kapalı başarısız olur (`:158-173`). `X-Forwarded-Proto` yalnız UNIX soketi veya açıkça güvenilen loopback vekilinden kabul edilir (`:231-257`, `:260-277`). nginx istemcinin `X-Forwarded-*` başlıklarını ezer (`deploy/pilot/nginx-qit-pilot.conf:116-119`).
- **Kalan risk — `Secure` çerez bayrağı:** Üretim şablonu `deploy/pilot/pilot.env.example` ne `QIT_SECURE_COOKIES` ne `QIT_TRUST_PROXY_HEADERS` tanımlar (localhost şablonu ise `deploy/pilot/pilot.localhost.env.example:22` ile güvenir). Bu durumda nginx→Uvicorn TCP bağlantısında etkin şema `http` olur ve `_cookie_secure` `False` döner (`qit_solver/api.py:858-867`, `:275`). HSTS tarayıcıyı HTTPS'te tutsa da çerez `Secure` bayrağı olmadan verilir. Önem önerisi: MEDIUM. K2 (#366) kapsamında kapatılması önerilir. [D: yapılandırma ve kod; çalışma zamanı davranışı canlı ortamda doğrulanmadı]

### T-06 Yerel süreçle kimlik doğrulamayı atlama (A3)
- **Kontrol [D]:** systemd sertleştirmesi `qit` servisini yerel süreçlerden kısmen yalıtır (`deploy/pilot/qit-pilot.service:57-70`).
- **Kalan risk:** Uvicorn `127.0.0.1:8000` TCP'de dinler (`deploy/pilot/qit-pilot.service:26`) ve loopback `Host` değerleri her zaman kabul edilir (`qit_solver/api.py:98`, `:178-179`). Sunucudaki herhangi bir yerel kullanıcı veya süreç nginx'i ve Basic Auth'u atlayarak tüm API'yi kimliksiz kullanabilir; `QIT_TRUST_PROXY_HEADERS=1` açılırsa `X-Forwarded-Proto` da sahtelenebilir (`:250-255`). Kod UNIX soketini destekler (`:244-248`; `qit_solver/cli.py:190`), ancak üretim şablonu TCP kullanır. Önem önerisi: HIGH (çok kiracılı sunucuda), LOW (tek amaçlı sunucuda) — sunucunun tek amaçlı olup olmadığı [V].

### T-07 Hizmet engelleme (A1, A2)
- **Kontrol [D]:**
  - Gövde sınırları: nginx `client_max_body_size` 2M/5M/6M/3M (`deploy/pilot/nginx-qit-pilot.conf:77`, `:152`, `:163`, `:172`); uygulama JSON sınırı 2 MiB, akış sırasında da sayılır (`qit_solver/api.py:99`, `:400-412`).
  - İstemci zaman aşımları (`deploy/pilot/nginx-qit-pilot.conf:79-80`) ve vekil zaman aşımı 130 s (`:127-129`).
  - Çözücü eşzamanlılık tavanı (varsayılan 2), dolunca `busy` (`qit_solver/http_execution.py:37-54`, `:91-92`); zaman aşımı en çok 120 s (`:22-28`, `:101`, `:122-125`); RLIMIT_AS (`:57-60`, `:107`); zaman aşımında tüm süreç grubu öldürülür (`:63-79`, `:151-163`).
  - İçe aktarma alt süreci: tek eşzamanlı, RLIMIT_CPU 5 s + RLIMIT_AS 512 MiB, 10 s zaman aşımı (`qit_solver/business/production_v2_execution.py:21-35`, `:25-27`, `:51-53`).
  - Birim düzeyi: `TasksMax=64`, `MemoryMax=2G` (`deploy/pilot/qit-pilot.service:51-52`).
- **Kalan risk:**
  1. `/v1/interpret` LLM çağrısı eşzamanlı (senkron) olarak olay döngüsünde çalışır (`qit_solver/api.py:1207`; sağlayıcı zaman aşımı 30 s `qit_solver/providers/openai_provider.py:9`, `:56-57`); tek worker'da tüm servisi 30 s'ye kadar dondurabilir. **PR #365 (K1)** ile ele alınıyor.
  2. Anlık görüntü deposu küresel 8 etkin kayıtla sınırlıdır (`qit_solver/business/production_v2_snapshots.py:217-218`); her yeni çerez yeni sahip üretir (`qit_solver/api.py:847-849`). Kimlikli bir kullanıcı 8 farklı çerezle 300 s boyunca (`qit_solver/business/production_v2_snapshots.py:222`) diğer kullanıcılara `SNAPSHOT_CAPACITY` döndürebilir. Önem önerisi: MEDIUM; K2 (#366) ve K1 (#361) boyutlandırmasıyla birlikte değerlendirilmeli.
  3. cgroup OOM durumunda kurbanın ana Uvicorn süreci olması tüm oturumları düşürür; yeniden başlatma `Restart=on-failure` (`deploy/pilot/qit-pilot.service:31-32`). **#364 (K3)** kapsamında.
  4. Kapasite sayaçları süreç içidir (`qit_solver/http_execution.py:37-54`); çok worker'a geçiş tavanı çoğaltır. **#361 (K1)** kapsamında; bkz. §7.

### T-08 LLM sağlayıcısına veri çıkışı (A1 kendi verisi için; işletmeci riski)
- **Kontrol [D]:** Varsayılan yorumlayıcı deterministiktir; LLM yalnız açık `interpreter=llm` + `provider` ile çağrılır (`qit_solver/api.py:1199-1207`). Sağlayıcı yalnız anahtar ve SDK varsa kaydolur (`qit_solver/llm_interpreter.py:40-52`). İstek tek seferlik, araçsız, `store=False`, yeniden deneme yok (`qit_solver/providers/openai_provider.py:56-57`, `:64-72`).
- **Kalan risk:** Kullanıcı metni ve yapılandırılmış verinin tamamı üçüncü tarafa gider (`qit_solver/providers/openai_provider.py:67`). Sahip kararıyla LLM üretimde açık kalacak (#357). Veri kapsamı, bildirim ve sözleşme kararı verildi (SK-14, `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §0): varsayılan yalnız metin, `data` yalnız açık onayla, sunucu izin listesi; sözleşme veya yazılı kabul K6 ön koşulu, yetişmezse LLM kapalı başlar. Uygulama #366 tasarım 8'e bağlıdır. Sağlayıcı kullanımının kim tarafından, ne kadar yapıldığına dair kullanıcı bazlı kayıt yok (T-03 ile bağlantılı).

### T-09 İstem enjeksiyonu (A4)
- **Kontrol [D]:** Sağlayıcı çıktısı güvenilmeyen öneridir (`qit_solver/llm_interpreter.py:1`). Katı şema: anahtar kümesi tam eşleşme, sonlu JSON (`:71-88`). Problem ailesi/amaç deterministik yorumlayıcıyla çelişirse ret (`:115-124`); yapılandırılmış veriyle çelişen alan ret (`:143-150`); metinde olmayan değer ret — her yaprak değer kaynak alıntısında ve alıntı özgün metinde geçmelidir (`:151-155`, `:95-103`). Talimat metni sağlayıcıya istek içindeki talimatlara uymamasını söyler (`qit_solver/providers/openai_provider.py:29-38`); `tools=[]` (`:70`). Yorum otomatik çözüm başlatmaz (`README.md:540`).
- **Kalan risk:** Enjeksiyon en çok saldırganın kendi taslağını, metinde geçen değerlerle bozabilir; başka kullanıcıya veya sunucuya yetki kazandırmaz [D: sağlayıcıya araç verilmiyor, çıktı yalnız taslağa yazılır]. Kaynak alıntıları yanıtla geri döner (`qit_solver/llm_interpreter.py:158-159`); web arayüzünde `innerHTML` kullanımı bulunmadı (`qit_solver/web/*.js` içinde `grep innerHTML` sıfır sonuç) [D]; diğer DOM yazım yolları denetçi tarafından incelenmeli [V].

### T-10 Sırların açığa çıkması (A1, A3)
- **Kontrol [D]:** Dosya izinleri: `htpasswd` `640 root:www-data` (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md:125-126`), TLS anahtarı `600` (`:100`), `pilot.env` `600` (`:139`); tam disk şifreleme önerisi (`:368`); servis `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp` (`deploy/pilot/qit-pilot.service:57-60`). Beklenmeyen hatalarda istemciye ayrıntı verilmez (`qit_solver/api.py:87-95`).
- **Kalan risk — alt süreçlere sır aktarımı:** Çözücü alt süreci tüm ortamı devralır (`qit_solver/http_execution.py:95`, `:99-100`); içe aktarma alt süreci de (`qit_solver/business/production_v2_execution.py:44`). `OPENAI_API_KEY` servis ortamındaysa ayrıştırıcı ve çözücü kodunu çalıştıran alt süreçlere de geçer. Bu, depodaki tasarım ilkesiyle çelişir: "ilgisiz gizli ortam değişkenleri (`OPENAI_API_KEY`, …) çocuk ortama aktarılmaz" (`docs/openblas_execution_adapter_design_NO_RUN.md:140`). Alt süreçler ağ erişimine sahiptir; `RestrictAddressFamilies` birim düzeyinde `AF_INET`'e izin verir (`deploy/pilot/qit-pilot.service:65`). Önem önerisi: MEDIUM. **İzleme: #381** (kod değişikliği bu belgenin kapsamı dışında).
- **Kalan risk — anahtarın yeri:** Karar verildi (SK-14): yalnız `/etc/qit/pilot.env` (`root`, `0600`, `EnvironmentFile`); hizmete özel anahtar + harcama sınırı; 90 günde bir ve şüphede hemen rotasyon, örnekler birer birer yeniden başlatılır. Prosedür K3 (#364) işletim belgesine yazılacak.

### T-11 Günlükler ve izlenebilirlik
- **Kontrol [D]:** nginx `combined` erişim günlüğü (`deploy/pilot/nginx-qit-pilot.conf:96`); uygulama hataları journald'ye (`deploy/pilot/qit-pilot.service:39-41`; `qit_solver/api.py:89-94` yalnız yöntem, yol ve istisna türü).
- **Kalan risk:** Basic Auth kullanıcı adı yalnız nginx günlüğündedir; uygulama olayları kullanıcıya bağlanamaz (T-03). Merkezi günlük, saklama süresi ve alarm yok — **#364 (K3)**.

### T-12 Tedarik zinciri
- **Kontrol [D]:** Bağımlılıklar aralıkla sınırlanmıştır (`requirements.txt:3-4`).
- **Kalan risk:** Özetle (hash) kilitlenmiş bağımlılık dosyası yok; kurulum anında farklı sürüm gelebilir [D: depoda kilit dosyası yok]. Önem önerisi: LOW–MEDIUM; denetçi değerlendirir.

## 6. Açık riskler ve ilgili kayıtlar (özet)

| Risk | Tehdit | Önem önerisi | Kayıt |
|---|---|---|---|
| LLM çağrısı olay döngüsünü kilitler | T-07.1 | HIGH | PR #365 (K1) |
| Çok worker / boyutlandırma, süreç içi sayaçlar | T-07.4, §7 | HIGH | #361 (K1) |
| Kullanıcı kimliği uygulamaya ulaşmıyor; sahiplik yalnız çereze bağlı | T-03 | HIGH | #366 (K2) |
| Üretim şablonunda `Secure` çerez bayrağı yok | T-05 | MEDIUM | #366 (K2) önerilir |
| Anlık görüntü deposu küresel 8 kayıtla tüketilebilir | T-07.2 | MEDIUM | #366 / #361 önerilir |
| OOM kurbanı ana süreç; alarm, merkezi günlük, rollback | T-07.3, T-11, T-02 | HIGH | #364 (K3) |
| Loopback TCP üzerinden yerel kimliksiz erişim | T-06 | HIGH/LOW (sunucuya bağlı) | #366 (Unix soketi işi; ayrı issue açılmadı, sahip kararı) |
| `OPENAI_API_KEY` alt süreçlere aktarılıyor | T-10 | MEDIUM | #381 |
| LLM'e veri çıkışı: sözleşme ve bildirim | T-08 | — | SAHİP KARARI BEKLİYOR |
| Hash kilitli bağımlılık yok | T-12 | LOW–MEDIUM | Kayıt yok |

## 7. Yüksek erişilebilirlik bileşenleri — K1 HA kararı verildi

**Sahip kararı (SK-13, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor):** HA düzeyi **süreç arızası**dır. Makine arızası kapsam dışıdır; #357'deki "çoklu makine ölçekleme" ve "kalıcı veri" kapsam dışı satırları korunur.

- Tek makinede **2 ayrı Uvicorn örneği**: ayrı systemd birimi, ayrı `127.0.0.1` portu. `uvicorn --workers` kullanılmaz; nginx işçiye yapışamaz.
- nginx yukarı akışı: **`hash $remote_user consistent`**; her kullanıcının istekleri aynı örneğe gider. Örnek düşerse nginx kullanıcıyı sağlam örneğe aktarır.
- Oturum imza anahtarı **süreç başına** kalır (`qit_solver/api.py:856`); paylaşılan sır yoktur. Aktarılan kullanıcının çerezi yeni örnekte geçersizdir ve yeni oturum açılır.
- Önizleme/onay deposu süreç içinde kalır (`qit_solver/business/production_v2_snapshots.py:22-30`); **çöken örnekteki oturumların kaybı kabul edilmiştir**. Paylaşılan depo yoktur.
- Eşzamanlılık örnek başınadır: `QIT_HTTP_SOLVER_MAX_ACTIVE=2`, toplam 4. Küresel koordinatör yoktur.
- RTO ≤ 30 s: bir örnek `kill -9` ile öldürüldükten sonra yeni bir çözüm isteği 30 s içinde başarılı olur (K4 S10).

Bu modelin eklediği veya değiştirdiği tehditler (denetçi için; §5 tablosuna taşınması denetim SHA'sı dondurulurken yapılır):

| Bileşen | Bugünkü durum | Eklenen / değişen tehdit |
|---|---|---|
| İki `127.0.0.1` portu | Tek port | T-06 (loopback TCP ile yerel kimliksiz erişim) yüzeyi iki porta çıkar. Unix soketi kararı (K2) iki örneği de kapsamalı. |
| `hash $remote_user` yönlendirmesi | Yok | Kullanıcı adı yönlendirmeyi belirler; tek kullanıcının yükü tek örnekte toplanır (yerel DoS: o örnekteki diğer kullanıcılar `503 solver_busy` alır). Kullanıcılar arası veri ayrımı değişmez: sahiplik çerez özetine bağlıdır (T-03). |
| Örnek aktarımı | Yok | Aktarılan kullanıcı yeni oturum alır; eski oturum kimlikleri yeni örnekte tanınmaz (sabitleme veya sızıntı yolu açılmaz; denetçi doğrular). |
| Örnek başına sayaçlar | Süreç başına | Toplam tavan 4 iken bir örnek dolu, diğeri boş olabilir; kapasite iddiası örnek başına kurulur. |
| Tek nginx, tek makine | Aynı | Makine ve nginx tek hata noktası olarak kalır; bu, sahip kararıyla kabul edilen kapsam sınırıdır, kapatılmış tehdit değildir. |
| Sırlar ve günlükler | Tek makine | Düğümler arası sır dağıtımı ve günlük toplama tehditleri doğmaz (tek makine). |

**Durum:** `K1 HA KARARI VERİLDİ`. Uygulama (iki birim, nginx yukarı akışı) henüz yapılmadı; denetlenecek SHA uygulama birleştikten sonra dondurulur.

## 8. Doğrulama notu

- Bu belgedeki tüm `yol:satır` atıfları `origin/main` `f10af4d` üzerinde `git show origin/main:<yol>` çıktısıyla satır satır karşılaştırıldı (yöntem ve sayı PR açıklamasındadır).
- [V] işaretli iddialar: VPN/VLAN izolasyonu, 8000 portunun güvenlik duvarıyla kapalı olması, NAT arkasında ortak IP, kendinden imzalı sertifika alışkanlığı, sunucunun tek amaçlı olup olmadığı, `OPENAI_API_KEY`'in üretimde nerede tutulacağı, günlüklerde problem verisi bulunup bulunmadığı, DOM yazım yollarının tamamı. Bunlar canlı ortamda veya kodun tamamında denetçi tarafından doğrulanmalıdır.
- Hiçbir canlı sistem, sızma testi veya çalışma zamanı ölçümü yapılmadı.
