# QIT Solver — Pilot Operasyon ve Dağıtım Kılavuzu (PILOT-03)

Bu kılavuz, QIT Solver MVP'nin özel bir ağda (VPN/VLAN), 3 ila 5 yetkili kullanıcı ile yürütülecek kontrollü pilot testi için kurulum, işletim, güvenlik doğrulaması ve geri alma (rollback) adımlarını içerir.

> [!IMPORTANT]
> Bu dokümandaki komutlar pilot sunucusunda işletilecek prosedürleri açıklar. Bu komutlar geliştirme veya CI ortamında otomatik olarak çalıştırılmamalıdır. Host sisteminde servis başlatılmamalı veya sistem yapılandırması değiştirilmemelidir.

---

## 1. Ön Koşullar ve Sistem Gereksinimleri

### 1.1 Donanım ve Ağ Gereksinimleri
- **İşletim Sistemi:** Linux (Ubuntu 22.04 LTS, Debian 12 veya RHEL 9 önerilir; Linux `RLIMIT_AS` ve process namespace desteği zorunludur).
- **CPU:** En az 4 vCPU (6–8 önerilir). İki Uvicorn örneğinde toplam 4 eşzamanlı çözüm vardır; aktif çözücü başına ~1 çekirdek (CP-SAT ve BLAS tek iş parçacığı).
- **RAM:** En az 6 GiB (8 GiB önerilir). Bütçe örnek başınadır: (2 çözücü + 2 içe aktarma alt süreci) × 512 MiB `RLIMIT_AS` + 512 MiB ana süreç payı = `MemoryMax=2560M`; iki örnek toplamı 5 GiB (bkz. Bölüm 5.2.2).
- **Disk Alanı:** En az 10 GB boş alan (sanal ortam ve journald logları için).
- **Ağ İzolasyonu:** Sunucu kesinlikle genel internete doğrudan maruz kalmamalıdır. Yalnızca pilot kullanıcılarının dahil olduğu dahili bir VLAN veya kurumsal VPN üzerinden erişilebilir olmalıdır.
- **Port Kısıtları:**
  - `80/TCP`: Nginx (HTTPS yönlendirmesi için).
  - `443/TCP`: Nginx (HTTPS + HTTP Basic Auth korumalı erişim).
  - Uvicorn TCP portu dinlemez; Nginx iki örnekle yalnız Unix soketleri üzerinden konuşur: `/run/qit/a/qit.sock` ve `/run/qit/b/qit.sock` (`0660 qit:www-data`, K2 #366, K1 #361). Kimlik başlığı (`X-QIT-User`) yalnız bu soketlerden gelen isteklerde geçerlidir.

### 1.2 Yazılım Bağımlılıkları
- Python 3.10+ (`python3-venv`, `python3-pip`).
- Nginx (1.18+).
- `apache2-utils` (`htpasswd` aracı için).
- systemd (servis yönetimi ve cgroup kaynak sınırları için).

---

## 2. Pilot Sunucu Hazırlığı

### 2.1 Yetkisiz Servis Kullanıcısı ve Grubu Oluşturma
Servisin root haklarıyla çalışmasını engellemek için sistemde oturum açma yetkisi olmayan (`nologin`) bir kullanıcı oluşturulur:

```bash
# qit sistem kullanıcısını ve grubunu oluştur
sudo useradd -r -s /usr/sbin/nologin -d /opt/qit -M qit
```

### 2.2 Dizin Hiyerarşisi ve İzinler
Gerekli çalışma ve yapılandırma dizinlerini oluşturun:

```bash
# Uygulama kök dizini
sudo mkdir -p /opt/qit
sudo chown qit:qit /opt/qit

# Güvenli ortam değişkenleri dizini
sudo mkdir -p /etc/qit
sudo chown root:qit /etc/qit
sudo chmod 750 /etc/qit
```

---

## 3. Bağımlılıkların Sabitlenmesi ve Tekrarlanabilir Kurulum

### 3.1 Kodun Dağıtımı
Kanonik Git deposundan beklenen commit SHA doğrulanarak kod `/opt/qit` dizinine çekilir:

```bash
cd /opt/qit
sudo -u qit git clone https://github.com/itopall/QIT.git .
# Onaylı baseline commit'e geçiş
sudo -u qit git checkout c63ea2c7281ef88768f8a1f27c5e0344c18827a5
```

### 3.2 İzole Sanal Ortam (venv) Kurulumu
Tüm bağımlılıklar izole edilmiş bir Python sanal ortamına yüklenir:

```bash
cd /opt/qit
sudo -u qit python3 -m venv .venv
sudo -u qit .venv/bin/pip install --upgrade pip setuptools wheel
sudo -u qit .venv/bin/pip install -r requirements.txt
```

### 3.3 Kurulum Bütünlüğü Doğrulaması
Sanal ortamdaki CLI ve bağımlılıkların sorunsuz çalıştığı denetlenir:

```bash
sudo -u qit /opt/qit/.venv/bin/python -m qit_solver --version
```

---

## 4. TLS Sertifikası ve Kimlik Doğrulama Yapılandırması

### 4.1 TLS Sertifikasının Hazırlanması
Kurumsal iç CA tarafından `pilot.example.internal` için üretilmiş sertifika ve özel anahtar ilgili güvenli dizinlere yerleştirilir:

```bash
# Sertifika dosyaları
sudo cp qit-pilot.crt /etc/ssl/certs/qit-pilot.crt
sudo cp qit-pilot.key /etc/ssl/private/qit-pilot.key

# İzinlerin sıkılaştırılması (anahtarı yalnızca root okuyabilmeli)
sudo chmod 644 /etc/ssl/certs/qit-pilot.crt
sudo chmod 600 /etc/ssl/private/qit-pilot.key
```

*(Not: Test amaçlı self-signed sertifika gerekiyorsa:)*
```bash
sudo openssl req -x509 -nodes -days 30 -newkey rsa:2048 \
  -keyout /etc/ssl/private/qit-pilot.key \
  -out /etc/ssl/certs/qit-pilot.crt \
  -subj "/CN=pilot.example.internal"
```

### 4.2 HTTP Basic Auth Kullanıcıları ve Parola Politikası (K2, #366)
Her pilot kullanıcısının kendi hesabı vardır; QIT oturum verisini bu kullanıcı adına göre ayırır (Nginx kullanıcı adını `X-QIT-User` başlığıyla iletir, uygulama `QIT_IDENTITY_MODE=proxy` ile zorunlu tutar).

**Politika (sahip kararı, 4 Aralık 2026):**
- **Parolayı yönetici üretir**; kullanıcı seçmez. En az **12 karakter**, rastgele üretilir (ör. `openssl rand -base64 18`).
- Parola **bcrypt maliyet 10** ile saklanır: `htpasswd -B -C 10` (sahip kararı, 4 Aralık 2026; `-C 12` istek başına gecikme yüzünden bırakıldı, bkz. §4.3). MD5/SHA (`-m`, `-s`) ve düz metin kullanılmaz.
- **Hesap paylaşımı yasaktır.** Her kişi yalnız kendi hesabını kullanır; ortak/rol hesabı açılmaz.
- Kullanıcı adı yalnız küçük harf, rakam, `.`, `_`, `-` içerir ve en çok 64 karakterdir (`^[a-z0-9._-]{1,64}$`). Bu kalıbın dışındaki adla gelen istekleri uygulama `400 IDENTITY_INVALID` ile reddeder.
- **Kullanıcı adları yeniden kullanılmaz** (bkz. Bölüm 7). Hesap açılışı tarih, açan ve kullanıcıyla hesap yaşam döngüsü kaydına yazılır.
- Parola kullanıcıya güvenli bir kanaldan bir kez iletilir; e-posta veya sohbet geçmişinde düz metin bırakılmaz.

```bash
# İlk kullanıcı için dosyayı oluştur (-c) ve kullanıcıyı ekle (parola istemde girilir)
sudo htpasswd -c -B -C 10 /etc/nginx/qit_pilot.htpasswd pilot_user1

# Kalan pilot kullanıcılarını ekle (dosyayı ezmeden; -c YALNIZ ilk kullanıcıda)
sudo htpasswd -B -C 10 /etc/nginx/qit_pilot.htpasswd pilot_user2
sudo htpasswd -B -C 10 /etc/nginx/qit_pilot.htpasswd pilot_user3

# Dosya izinlerini kısıtla (yalnızca root ve www-data okuyabilmeli)
sudo chown root:www-data /etc/nginx/qit_pilot.htpasswd
sudo chmod 640 /etc/nginx/qit_pilot.htpasswd
```

### 4.3 Kaba Kuvvet Koruması
- Nginx `limit_req` (pilot: 5 istek/sn, patlama 10; istemci IP'si başına) **server düzeyindedir** ve hatalı parolalı istekleri de sınırlar: `limit_req` preaccess aşamasında, `auth_basic` access aşamasında çalışır; sınırı aşan deneme `429` alır. Location bloklarına `limit_req` veya `auth_basic off` yazılmaz (şablon testi `tests/test_k2_identity_isolation.py` bunu korur).
- **bcrypt maliyetinin etkisi (yerel ölçüm, 4 Aralık 2026; nginx 1.18, tek worker):** Nginx Basic Auth doğrulamasını önbelleğe almaz; her istek (statik dosyalar dahil) parolayı yeniden doğrular ve doğrulama süresince worker başka isteğe dönmez. `-C 10` ile doğrulama istek başına ~55 ms sürdü (`-C 4` ile ~2 ms); 10 paralel geçerli istek 0,54 s'de bitti. 40 paralel hatalı denemede `-C 10` kullanıcısı 14 `401` + 26 `429`, `-C 4` kullanıcısı 11 `401` + 29 `429` aldı: hız sınırı 401'lere uygulanır ve `-C 10` ile devreye girer. (Karşılaştırma: `-C 12` ile istek başına ~210 ms, 10 paralel istek 2,1 s sürdü ve worker hızı ~4–5 istek/sn'de kaldığı için hiç `429` oluşmadı; bu yüzden maliyet 10'a indirildi.) Sayfa yükü ve K4 gecikme ölçümleri bu maliyeti içerir.
- **fail2ban kurulmaz:** pilot VPN arkasındadır; ortak çıkış IP'si yüzünden tek bir kişinin hatası tüm kullanıcıları kilitleyebilir.
- **Alarm (belge notu, K3 #364):** Kısa sürede çok sayıda `401` yanıtı, erişim günlüğünden izlenecek bir alarm kuralı olarak K3 alarm listesine eklenecektir; pencere ve eşik K3'te belirlenir. Bu PR alarmı kurmaz; kural K3 uygulamasında tanımlanır.

---

## 5. Nginx ve systemd Dosyalarının Güvenli Kurulumu

### 5.1 Ortam Değişkenleri Dosyası (`/etc/qit/pilot.env`)
Örnek şablon `/etc/qit/pilot.env` konumuna kopyalanır ve düzenlenir:

```bash
sudo cp /opt/qit/deploy/pilot/pilot.env.example /etc/qit/pilot.env
sudo chown qit:qit /etc/qit/pilot.env
sudo chmod 600 /etc/qit/pilot.env
```

Dosya içeriği pilot alan adı ile uyumlu hale getirilir:
```ini
QIT_ALLOWED_HOSTS=pilot.example.internal
QIT_ALLOWED_ORIGINS=https://pilot.example.internal
QIT_HTTP_SOLVER_MAX_ACTIVE=2
QIT_HTTP_SOLVER_TIMEOUT_SECONDS=30.0
QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS=120.0
QIT_HTTP_SOLVER_MEMORY_MB=512
PYTHONUNBUFFERED=1
QIT_SECURE_COOKIES=1
QIT_IDENTITY_MODE=proxy
```

`QIT_IDENTITY_MODE=proxy` açıkken `/v1/*` istekleri yalnız Unix soketinden ve geçerli tek bir `X-QIT-User` başlığıyla kabul edilir (fail-closed): TCP bağlantısı `401 IDENTITY_UNTRUSTED_CONNECTION`, başlık yok/boş `401 IDENTITY_REQUIRED`, geçersiz veya çift başlık `400 IDENTITY_INVALID`, tanınmayan mod değeri `500 IDENTITY_CONFIG_INVALID`. v2 oturum kaydının sahibi `sha256(kullanıcı + "\0" + oturum)` olur; kullanıcı başına en çok **2**, örnek başına toplam **8** aktif kayıt tutulur (aşımda `413 SNAPSHOT_USER_CAPACITY` / `SNAPSHOT_CAPACITY`). Oturum çerezi sunucu imzalıdır (HMAC), `max_age=1800`, `Secure`, `HttpOnly`, `SameSite=Strict`.

### 5.2 systemd Servisinin Kurulumu (iki örnek, K1 HA #361)
Pilot, süreç arızasına karşı tek makinede **iki Uvicorn örneği** çalıştırır (sahip kararı, 4 Aralık 2026, PR #379). İkisi de aynı şablon birimden (`qit-pilot@.service`) türer; örnek adları yalnız `a` ve `b`'dir çünkü Nginx yukarı akışı bu iki soketi listeler:

| Birim | Soket | journald tanımlayıcısı |
|---|---|---|
| `qit-pilot@a.service` | `/run/qit/a/qit.sock` | `qit-api-a` |
| `qit-pilot@b.service` | `/run/qit/b/qit.sock` | `qit-api-b` |

```bash
sudo cp /opt/qit/deploy/pilot/qit-pilot@.service /etc/systemd/system/qit-pilot@.service
sudo chmod 644 /etc/systemd/system/qit-pilot@.service

# systemd konfigürasyonunu yeniden yükle
sudo systemctl daemon-reload

# İki örneği başlat ve açılışta çalışacak şekilde etkinleştir
sudo systemctl enable --now qit-pilot@a.service qit-pilot@b.service

# Örneklerin durumunu denetle
sudo systemctl status 'qit-pilot@*.service'
```

**Tek birimli eski kurulumdan geçiş:** Sunucuda önceki `qit-pilot.service` (tek örnek, `/run/qit/qit.sock`) kuruluysa iki örneği başlatmadan önce kaldırılır. Eski birim `/run/qit`'i kendi çalışma dizini olarak kullandığı için durdurulmadan yeni örnekler başlatılmamalıdır:

```bash
sudo systemctl disable --now qit-pilot.service
sudo rm /etc/systemd/system/qit-pilot.service
sudo systemctl daemon-reload
```

Ardından yukarıdaki kurulum ve Bölüm 5.3.3'teki Nginx şablonu birlikte uygulanır (Nginx eski `/run/qit/qit.sock` yolunu artık kullanmaz). Geçiş sırasında açık oturumlar kaybolur.

#### 5.2.1 OOM Davranışı ve Yeniden Başlatma Sınırları
Birim şablonları (`qit-pilot@.service` ve `qit-localhost.service`) şu ayarları içerir; pilot şablonunda değerler her örneğe ayrı uygulanır:

| Ayar | Değer | Gerekçe |
|---|---|---|
| `OOMPolicy` | `continue` | systemd varsayılanı `stop`: cgroup OOM yalnızca bir çözücü alt sürecini öldürse bile tüm birim durur ve bellekteki v2 oturumları (`SnapshotStore`) kaybolur. `continue` ile tek çocuğun OOM'u oturumları düşürmez; o istek `crash` olarak döner. |
| `OOMScoreAdjust` | `-500` | Ana süreç OOM seçiminde en son sırada kalır. Birim `User=qit` ile çalışsa da değeri systemd (PID 1) yetki düşürmeden önce uygular; ek yetki gerekmez. |
| çözücü ve içe aktarma çocukları | `oom_score_adj=1000` | `qit_solver/oom_priority.py` ortak yardımcısı; `http_execution.py` (çözücü), `business/production_v2_execution.py` ve `business/p2a_ingestion.py` (içe aktarma) çocuklarında `/proc/self/oom_score_adj` yazar. Çocuklar ana sürecin `-500` değerini miras almaz; OOM'da önce onlar ölür. Yazma başarısız olursa (Linux dışı, `/proc` yok) sessiz geçilir; `RLIMIT_AS` fail-closed davranışı değişmez. |
| `StartLimitIntervalSec` / `StartLimitBurst` | `300` / `5` | `RestartSec=5s` ile systemd varsayılan sınırı (10 sn / 5) hiç aşılmaz ve çökme döngüsü sonsuz sürerdi. Artık 300 sn içinde 5 denemede durur, birim `failed` olur. |
| `LimitCORE` | `0` | Çökmede çekirdek dökümü yazılmaz. |

Çökme döngüsüyle `failed` olan örnek kendiliğinden kalkmaz; diğer örnek bu sürede tüm kullanıcılara hizmet verir. Nedeni giderdikten sonra yalnız o örnek kaldırılır (örnek: `a`):

```bash
sudo systemctl reset-failed qit-pilot@a.service
sudo systemctl start qit-pilot@a.service
```

Bu ayarlar `daemon-reload` ve servis yeniden başlatması sonrası geçerli olur. Gerçek cgroup OOM ve çökme döngüsü provası sunucuda yapılır (bkz. #364 / K4).

#### 5.2.2 İki Örnek: Çalışma Dizini, Kaynak Bütçesi ve Yönlendirme
- **Çalışma dizini örnek başınadır:** `RuntimeDirectory=qit/%i` her örneğe `/run/qit/a` veya `/run/qit/b` dizinini (`0750 qit:www-data`) açar. systemd bir örnek durunca yalnız onun dizinini siler; ortak üst dizin `/run/qit` (root, `0755`) kalır. Tek paylaşılan `RuntimeDirectory=qit` olsaydı ilk duran örnek iki soketi birden silerdi.
- **Kaynak bütçesi örnek başınadır** (#361 bellek notu): (`QIT_HTTP_SOLVER_MAX_ACTIVE` 2 + 2 içe aktarma alt süreci) × 512 MiB + 512 MiB ana süreç payı = `MemoryMax=2560M`; `MemoryHigh=2G`; `TasksMax=96` [V, K4'te `pids.peak` ile doğrulanır]. İki örnek toplamı: `MemoryMax` 5 GiB, `MemoryHigh` 4 GiB.
- **Eşzamanlılık örnek başınadır:** `QIT_HTTP_SOLVER_MAX_ACTIVE=2`, toplam 4. Küresel koordinatör yoktur; bir örnek doluyken diğeri boş olabilir ve dolu örnekteki kullanıcı `503 solver_busy` alır. `503` başka örneğe aktarılmaz (kullanıcı oturumunu kaybederdi).
- **Yapışkan yönlendirme:** Nginx `hash $remote_user consistent` her Basic Auth kullanıcısını aynı örneğe bağlar. v2 oturum deposu ve çerez imza anahtarı örnek başına olduğu için kullanıcının her isteği aynı örneğe gitmelidir.

#### 5.2.3 Bir Örneğin Düşmesi (RTO ≤ 30 sn)
Sahip kararı: süreç arızasında RTO ≤ 30 sn; çöken örnekteki açık oturumların kaybı kabul edilir. Makine ve Nginx arızası kapsam dışıdır (tek makine).

1. Örnek çöker (ör. `kill -9`, OOM ile ana sürecin ölmesi). O anda çöken örnekte süren istekler `502` ile biter; bunlar yeniden denenmez (çözüm iki kez çalıştırılmaz).
2. Çöken örneğin kullanıcısının bir sonraki isteği Nginx'te bağlantı hatası alır (`proxy_next_upstream error timeout`); Nginx isteği **aynı istek içinde** diğer örneğe iletir ve çöken örneği `fail_timeout=10s` boyunca devre dışı bırakır (`max_fails=1`). Bağlantı kurulamadığı için istek henüz iletilmemiştir; POST da güvenle aktarılır. Nginx tarafında kesinti ~0 sn'dir.
3. Aktarılan kullanıcının çerezi yeni örnekte geçersizdir: yeni oturum açılır, önceki önizleme/onay kayıtları kaybolur (kabul edilen kayıp).
4. systemd çöken örneği `RestartSec=5s` sonra yeniden başlatır. `fail_timeout` dolunca Nginx örneği tek istekle yeniden dener; örnek ayaktaysa o örneğe bağlı kullanıcılar **geri döner** ve diğer örnekte açtıkları oturumlar da kaybolur. Geri dönüş pasiftir; elle bir işlem gerekmez.
5. Örnek askıda kalırsa (süreç canlı ama yanıt yok) Nginx bunu ancak `proxy_read_timeout 130s` sonunda fark eder; bu durumda RTO hedefi karşılanmaz. Etkin sağlık denetimi (`/ready`) ve alarm K3 (#364) kapsamındadır.

Bir örneği bakım için elle durdurmak diğerini etkilemez; durdurulan örneğin kullanıcıları ilk isteklerinde diğer örneğe aktarılır:

```bash
sudo systemctl stop qit-pilot@a.service
sudo ls -l /run/qit/b/qit.sock   # diğer örneğin soketi yerinde kalmalı
sudo systemctl start qit-pilot@a.service
```

### 5.3 Nginx Yapılandırmasının Kurulumu

#### 5.3.1 Mevcut Sanal Hostların ve Varsayılan Sitenin Değerlendirilmesi
QIT pilot proxy yapılandırmasını etkinleştirmeden önce sunucuda mevcut Nginx siteleri ve olası port çakışmaları incelenmelidir:

```bash
# Etkin Nginx sitelerini listele
ls -la /etc/nginx/sites-enabled/

# Mevcut sanal hostları ve dinlenen portları listele
sudo nginx -T 2>/dev/null | grep -E "server_name|listen"
```

> [!IMPORTANT]
> **Varsayılan Site Yönetimi ve Operatör Onayı:**
> - Debian/Ubuntu sistemlerinde varsayılan olarak gelen `/etc/nginx/sites-enabled/default` sitesi, `80` portunu `default_server` olarak dinler.
> - Bu sunucu sadece QIT pilotuna tahsis edilmişse, varsayılan sitenin açık kalması IP adresiyle gelen düz HTTP isteklerinin QIT HTTPS yönlendirmesi yerine varsayılan karşılama sayfasına yönlenmesine neden olabilir.
> - Ancak sunucu üzerinde başka sanal hostlar veya paylaşılan servisler bulunuyorsa, varsayılan sitenin kapatılması bu hizmetleri olumsuz etkileyebilir. Operatör, mevcut servislerin durumunu değerlendirerek onay vermelidir.
> - **Otomatik veya koşulsuz `rm -f` kesinlikle kullanılmamalıdır.** Asıl konfigürasyon dosyası (`/etc/nginx/sites-available/default`) sistemde korunmalıdır.

Operatör onayıyla varsayılan sitenin devre dışı bırakılması gerekiyorsa yalnızca sembolik link kaldırılır:
```bash
# Yalnızca etkinleştirme linkini kaldır (asıl dosya sites-available altında korunur)
sudo rm /etc/nginx/sites-enabled/default
```

*(Geri alma / Rollback durumunda varsayılan siteyi yeniden etkinleştirmek için:)*
```bash
sudo ln -s /etc/nginx/sites-available/default /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

#### 5.3.2 Gövde Boyutu ve Dosya Yükleme Sınırları Mimarisi
Nginx şablonu, QIT FastAPI uygulamasının uç nokta bazlı sınırlarıyla tam uyumlu çok kademeli gövde sınırları uygular:
- **Çekirdek Solver İstekleri (`/v1/solve`, `/v1/model`, `/v1/decision/*`, vb.):**
  `client_max_body_size 2M;` varsayılan olarak sunucu seviyesinde geçerlidir ve `JSON_BODY_LIMIT = 2 MiB` (2,097,152 byte) ile birebir örtüşür.
- **İşgücü Import Uç Noktası (`/v1/business/workforce/import`):**
  Uygulamadaki sınır `4 * MAX_FILE_BYTES + 100_000 = 4,100,000` byte (~4.1 MB decimal) seviyesindedir. Nginx tarafında `client_max_body_size 5M;` (5,242,880 byte) tanımlanarak yükleme verisi ve multipart zarf başlıklarının erken kesilmesi engellenir; aşım durumlarında uygulamanın kendi yapılandırılmış 413 `IMPORT_TOO_LARGE` JSON yanıtı istemciye iletilir.
- **Üretim Önizleme Uç Noktası (`/v1/business/production/preview`):**
  Uygulamadaki sınır `BODY_LIMIT = 5_000_000` byte (5 MB decimal SI) seviyesindedir.
  > [!NOTE]
  > **Decimal MB ve Binary M (MiB) Ayrımı:**
  > Uygulama sınırı decimal 5 MB (`5_000_000` byte) iken, Nginx'in `M` birim eki binary megabayttır (1 MiB = 1,048,576 byte). `5M` Nginx sınırı 5,242,880 byte anlamına gelir. Multipart/form-data sınırları (boundary) ve parça başlıkları da eklendiğinde istek boyutu 5 MB'ı biraz aşabilir. Bu nedenle Nginx tarafında `client_max_body_size 6M;` (6,291,456 byte) tanımlanmıştır. Böylece Nginx isteği erken kesmez ve FastAPI'nin `IMPORT_BODY_LIMIT` (413) hata denetimi güvenle devreye girer.

#### 5.3.3 QIT Pilot Sitesinin Etkinleştirilmesi
Nginx proxy şablonu sistem yapılandırmasına dahil edilir. Şablon günlükleri ayrı bir dizine yazar; dizin önce oluşturulmalıdır (yoksa `nginx -t` başarısız olur). Günlük saklama ayrıntısı Bölüm 8.3'tedir.

```bash
# QIT Nginx günlük dizini: yalnız root ve adm grubu okuyabilir
sudo install -d -o root -g adm -m 0750 /var/log/nginx/qit
sudo install -o root -g root -m 0644 /opt/qit/deploy/pilot/logrotate-qit-nginx /etc/logrotate.d/qit-nginx

sudo cp /opt/qit/deploy/pilot/nginx-qit-pilot.conf /etc/nginx/sites-available/qit-pilot.conf
sudo ln -s /etc/nginx/sites-available/qit-pilot.conf /etc/nginx/sites-enabled/qit-pilot.conf

# Sözdizimi kontrolü (Hatasız geçmelidir)
sudo nginx -t

# Nginx'i yeniden yükle
sudo systemctl reload nginx
```

---

## 6. Sağlık Kontrolü ve Erişim Testleri

> [!IMPORTANT]
> **Canlı Pilot Öncesi Doğrulama ve Test Zorunluluğu (Pre-Flight Checklist):**
> Canlı pilot kullanıcıları sisteme dahil edilmeden önce aşağıdaki kontroller eksiksiz tamamlanmalıdır:
> 1. `sudo nginx -t` ile sözdizimi doğrulaması.
> 2. TLS sertifika geçerliliği ve modern şifreleme (TLS 1.2 / 1.3) denetimi.
> 3. HTTP Basic Auth korumasının tüm rotalarda etkin olduğunun doğrulanması (kimliksiz isteklerde 401).
> 4. Host ve Origin sınır denetimlerinin (allowlist) ve HTTP -> HTTPS yönlendirmesinin doğrulanması.
> 5. Geri alma (rollback) prosedürünün acil durum senaryosunda sorunsuz işlediğinin tatbikatı.

### 6.1 Uvicorn'un TCP Dinlemediğinin ve Soket İzinlerinin Doğrulanması
Uvicorn yalnız Unix soketinde dinler; sunucuda TCP 8000 açık olmamalıdır:
```bash
# Sunucuda: 8000 portu listede YER ALMAMALIDIR
sudo ss -tlnp | grep -E ":8000\b" || echo "TCP 8000 kapalı (beklenen)"

# Soketler yalnız qit:www-data'ya açık olmalı (iki örnek)
sudo ls -ld /run/qit /run/qit/a /run/qit/b
# Beklenen: drwxr-xr-x root root /run/qit; drwxr-x--- qit www-data /run/qit/a ve /run/qit/b
sudo ls -l /run/qit/a/qit.sock /run/qit/b/qit.sock
# Beklenen: srw-rw---- 1 qit www-data ... (her iki soket için)

# İstemci makineden: bağlantı reddedilmeli veya zaman aşımına uğramalı
curl -I http://pilot.example.internal:8000/
```

### 6.2 Yetkisiz İsteklerin Reddedilmesi (401 Unauthorized)
Kimlik bilgisi olmadan HTTPS isteği yapıldığında Nginx'in isteği engellediği doğrulanır:
```bash
curl -k -I https://pilot.example.internal/health
# Beklenen: HTTP/2 401 Unauthorized
```

### 6.3 Yetkili İsteklerin Başarılı Yanıt Vermesi (200 OK)
Tanımlı Basic Auth kullanıcı bilgileri ile sağlık uç noktası denetlenir:
```bash
curl -k -u pilot_user1:Parola123 -I https://pilot.example.internal/health
# Beklenen: HTTP/2 200 OK
```

### 6.4 Host/Origin Sınır Kontrolü Testi
QIT API'sinin Host ve Origin denetimleri doğrulanır:
```bash
# Yetkili kullanıcı ve doğru Host ile capabilities sorgusu
curl -k -u pilot_user1:Parola123 https://pilot.example.internal/v1/capabilities
# Beklenen: 200 OK (JSON capabilities nesnesi)

# Sahte/Yabancı Host başlığı ile istek yapıldığında (DNS Rebinding engeli)
curl -k -u pilot_user1:Parola123 -H "Host: evil.internal" https://pilot.example.internal/v1/capabilities
# Beklenen: 400 Bad Request ("Yerel host gerekli.")
```

### 6.5 HTTP -> HTTPS Yönlendirme ve Host Sabitleme Testi
Port 80 yönlendirmesinin, istemciden gelen sahte Host başlığından bağımsız olarak daima `$server_name` hedefine yönlendiği doğrulanır:
```bash
curl -I -H "Host: attacker.example" http://pilot.example.internal/
# Beklenen: HTTP/1.1 301 Moved Permanently
# Location: https://pilot.example.internal/ (Kesinlikle attacker.example hedefine yönlenmemelidir)
```

---

## 7. Kullanıcı Erişimlerinin İptali (K2, #366)

İptal prosedürü (sahip kararı, 4 Aralık 2026):

```bash
# 1. Kullanıcıyı htpasswd dosyasından sil
sudo htpasswd -D /etc/nginx/qit_pilot.htpasswd pilot_user3

# 2. Nginx yapılandırmasını kesintisiz yeniden yükle
sudo nginx -t && sudo nginx -s reload
```

- İptal edilen kullanıcının bir sonraki isteği Nginx'te `401 Unauthorized` ile reddedilir.
- **QIT servisi yeniden başlatılmaz.** Kullanıcının bellekteki oturum kayıtlarına artık kimse erişemez (sahip kullanıcı + oturumdur) ve en geç **1800 sn** (oturum TTL'i) içinde düşer. Yeniden başlatma diğer kullanıcıların açık oturumlarını da silerdi.
- **Kullanıcı adı yeniden kullanılmaz.** Aynı ad yeni bir kişiye verilmez; yeni kişiye yeni ad açılır. (Gerekçe: sahip kullanıcı adı + oturumdur; adın yeniden kullanılması eski sahibin hâlâ geçerli bir oturum çereziyle aynı tarayıcıda karışma riskini açık bırakır.)
- İptal; tarih, iptal eden ve kullanıcı adıyla hesap yaşam döngüsü kaydına yazılır.
- Parola sızıntısı şüphesinde aynı prosedür uygulanır ve kişiye yeni adla yeni hesap açılır.

---

## 8. Hata Loglarının Güvenli İncelenmesi

> [!WARNING]
> **Log Gizliliği ve İstisna Mesajları:**
> - QIT hata yakalama mekanizması (`unexpected_error_handler`) HTTP istek gövdesini (problem verisi, girdi JSON'u vb.) loglamaz. Ancak Python çalışma zamanı ve çağrı yığını (traceback) loglarında dosya sistem yolları, modül adları veya beklenmeyen kütüphane hatalarındaki istisna mesajları (exception details) görüntülenebilir.
> - Bu nedenle hem `journald` sistem loglarına (`qit-pilot@a.service`, `qit-pilot@b.service`) hem de Nginx loglarına (`/var/log/nginx/qit/qit_pilot_*.log`) okuma erişimi kesinlikle sınırlandırılmalı, yalnızca yetkili sistem operatörleri (`systemd-journal`, `adm` grupları) ile sınırlandırılmalıdır.
> - Servis `LimitCORE=0` ile çalışır: çökmede bellekteki kullanıcı verisi çekirdek dökümüyle diske yazılmaz.
> - Loglar harici merkezi log sunucusuna iletiliyorsa aktarım şifreli TLS syslog tüneli üzerinden sağlanmalı ve log saklama süreleri kurumsal politikalara göre sınırlandırılmalıdır.

### 8.1 QIT Uygulama Logları (journald)
QIT-PILOT-02 kapsamında eklenen sunucu tarafı hata logları hassas kullanıcı verilerini (problem gövdesi, çözüm içeriği) loglamaz. Yalnızca hata türü ve çağrı yığını journald'ye yazılır:

```bash
# Gerçek zamanlı log takibi (iki örnek birlikte; satırlarda qit-api-a / qit-api-b görünür)
sudo journalctl -u 'qit-pilot@*.service' -f

# Yalnızca hata (ERROR) düzeyindeki kayıtları listeleme
sudo journalctl -u 'qit-pilot@*.service' -p err --no-pager -n 50

# Tek örnek
sudo journalctl -u qit-pilot@a.service --no-pager -n 50
```

### 8.2 Nginx Erişim ve Hata Logları
Nginx katmanındaki rate limit veya auth hatalarını incelemek için:

```bash
# Yetkisiz erişim denemeleri ve 401/429 durumları
sudo tail -n 50 -f /var/log/nginx/qit/qit_pilot_access.log

# TLS ve bağlantı hataları
sudo tail -n 50 -f /var/log/nginx/qit/qit_pilot_error.log
```

### 8.3 Kullanıcı Adı, Erişim ve Saklama (K2, #366)
- Erişim günlüğü `combined` biçimindedir; Basic Auth **kullanıcı adı açık yazılır** (`$remote_user`). Bu bilinçli bir karardır (sahip kararı, 4 Aralık 2026): kim hangi isteği yaptı sorusunu yanıtlar. Kullanıcıya bildirim SK-14 ile birlikte ele alınacaktır.
- Günlükler `/var/log/nginx/qit/` altındadır; dizin `0750 root:adm` olduğundan **yalnız `root` ve `adm` grubu** okuyabilir. Dosyalar `0640 www-data:adm` ile yeniden oluşturulur.
- **Saklama 30 gündür:** `deploy/pilot/logrotate-qit-nginx` (`/etc/logrotate.d/qit-nginx`) günlükleri günlük döndürür, 30 kopya tutar ve 30 günden eskiyi siler. Günlükler ayrı dizinde olduğundan dağıtımın `/etc/logrotate.d/nginx` (`/var/log/nginx/*.log`, genelde 14 gün) kuralıyla çakışmaz.
- Şablonu doğrulamak için: `sudo logrotate -d /etc/logrotate.d/qit-nginx`.
- K4 ham günlükleri bu kurala değil, D14 kararına tabidir.

---

## 9. Servis Durdurma ve Geri Alma (Rollback)

Pilot tamamlandığında veya acil geri alma gerektiğinde aşağıdaki sıra takip edilir:

```bash
# 1. İki QIT örneğini durdur ve devre dışı bırak
sudo systemctl disable --now qit-pilot@a.service qit-pilot@b.service

# 2. systemd şablon birimini kaldır
sudo rm /etc/systemd/system/qit-pilot@.service
sudo systemctl daemon-reload

# 3. Nginx pilot sitesini kaldır
sudo rm /etc/nginx/sites-enabled/qit-pilot.conf
sudo rm /etc/nginx/sites-available/qit-pilot.conf

# 4. Gerekirse Bölüm 5.3.1'de devre dışı bırakılan varsayılan siteyi geri bağla
if [ -f /etc/nginx/sites-available/default ]; then
    sudo ln -s /etc/nginx/sites-available/default /etc/nginx/sites-enabled/default
fi

# 5. Nginx sözdizimini doğrula ve yeniden yükle
sudo nginx -t && sudo systemctl reload nginx

# 6. Servis durumunu teyit et
sudo systemctl is-active qit-pilot@a.service qit-pilot@b.service # Çıktı: inactive (iki satır)
```

---

## 10. Pilot Sonrası Veri ve Erişim Temizliği

> [!WARNING]
> **SSD Depolama ve Güvenli Silme Kısıtları:**
> - Modern katı hal sürücülerinde (SSD / NVMe), flaş çeviri katmanı (FTL), aşınma dengeleme (wear leveling) ve aşırı tahsis (over-provisioning) algoritmaları nedeniyle `shred` komutu verilerin fiziksel bloklardan silindiğini garanti edemez.
> - Anahtar (`qit-pilot.key`), parola dosyası (`qit_pilot.htpasswd`) ve ortam değişkenlerinin (`pilot.env`) sızmasını kesin olarak önlemek için pilot sunucusunun depolama biriminde **tam disk şifreleme (LUKS / dm-crypt)** kullanılmalıdır.
> - Pilot sonlandırıldığında ya da bir anahtar ifşası şüphesinde, yalnızca dosya silme işlemine güvenilmemeli; kurumsal iç CA üzerinden **TLS sertifika ve anahtar iptali (certificate revocation)** gerçekleştirilmeli ve yetkili pilot kullanıcılarının parolaları kurumsal kimlik yönetiminde geçersiz kılınmalıdır.

Rollback tamamlandıktan sonra sunucuda pilot verisi veya kimlik bilgisi kalmaması için:

```bash
# 1. Ortam değişkenleri ve htpasswd dosyasını güvenli sil (shred)
sudo shred -u -z /etc/qit/pilot.env
sudo shred -u -z /etc/nginx/qit_pilot.htpasswd

# 2. Pilot TLS sertifikalarını kaldır (gerekiyorsa)
sudo shred -u -z /etc/ssl/private/qit-pilot.key
sudo rm -f /etc/ssl/certs/qit-pilot.crt

# 3. Yapılandırma dizinini temizle
sudo rm -rf /etc/qit

# 4. Uygulama çalışma alanını temizle
sudo rm -rf /opt/qit

# 5. Servis kullanıcısını sil
sudo userdel -r qit 2>/dev/null || sudo userdel qit
```
Bu adımlarla sunucu başlangıç durumuna tamamen geri döndürülmüş olur.
