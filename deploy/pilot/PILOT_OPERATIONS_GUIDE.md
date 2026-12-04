# QIT Solver — Pilot Operasyon ve Dağıtım Kılavuzu (PILOT-03)

Bu kılavuz, QIT Solver MVP'nin özel bir ağda (VPN/VLAN), 3 ila 5 yetkili kullanıcı ile yürütülecek kontrollü pilot testi için kurulum, işletim, güvenlik doğrulaması ve geri alma (rollback) adımlarını içerir.

> [!IMPORTANT]
> Bu dokümandaki komutlar pilot sunucusunda işletilecek prosedürleri açıklar. Bu komutlar geliştirme veya CI ortamında otomatik olarak çalıştırılmamalıdır. Host sisteminde servis başlatılmamalı veya sistem yapılandırması değiştirilmemelidir.

---

## 1. Ön Koşullar ve Sistem Gereksinimleri

### 1.1 Donanım ve Ağ Gereksinimleri
- **İşletim Sistemi:** Linux (Ubuntu 22.04 LTS, Debian 12 veya RHEL 9 önerilir; Linux `RLIMIT_AS` ve process namespace desteği zorunludur).
- **CPU:** En az 2 çekirdek (4 çekirdek önerilir).
- **RAM:** En az 4 GB (Uvicorn ana süreci + her biri azami 512 MiB RLIMIT_AS kullanan 2 eşzamanlı solver alt süreci için).
- **Disk Alanı:** En az 10 GB boş alan (sanal ortam ve journald logları için).
- **Ağ İzolasyonu:** Sunucu kesinlikle genel internete doğrudan maruz kalmamalıdır. Yalnızca pilot kullanıcılarının dahil olduğu dahili bir VLAN veya kurumsal VPN üzerinden erişilebilir olmalıdır.
- **Port Kısıtları:**
  - `80/TCP`: Nginx (HTTPS yönlendirmesi için).
  - `443/TCP`: Nginx (HTTPS + HTTP Basic Auth korumalı erişim).
  - `8000/TCP`: Uvicorn (yalnızca yerel `127.0.0.1` dinler; dış ağ erişimi güvenlik duvarı / iptables ile engellenir).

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

### 4.2 HTTP Basic Auth Kullanıcılarının Tanımlanması
3 ila 5 yetkili pilot kullanıcısı için `htpasswd` ile parola korumalı dosya oluşturulur. Parolalar bcrypt (`-B`) veya güvenli SHA algoritması ile hash'lenmelidir:

```bash
# İlk kullanıcı için dosyayı oluştur (-c) ve kullanıcıyı ekle
sudo htpasswd -c -B /etc/nginx/qit_pilot.htpasswd pilot_user1

# Kalan pilot kullanıcılarını ekle (dosyayı ezmeden)
sudo htpasswd -B /etc/nginx/qit_pilot.htpasswd pilot_user2
sudo htpasswd -B /etc/nginx/qit_pilot.htpasswd pilot_user3
sudo htpasswd -B /etc/nginx/qit_pilot.htpasswd pilot_user4
sudo htpasswd -B /etc/nginx/qit_pilot.htpasswd pilot_user5

# Dosya izinlerini kısıtla (yalnızca root ve www-data okuyabilmeli)
sudo chown root:www-data /etc/nginx/qit_pilot.htpasswd
sudo chmod 640 /etc/nginx/qit_pilot.htpasswd
```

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
```

### 5.2 systemd Servisinin Kurulumu
Servis şablonu sistem dizinine yerleştirilir:

```bash
sudo cp /opt/qit/deploy/pilot/qit-pilot.service /etc/systemd/system/qit-pilot.service
sudo chmod 644 /etc/systemd/system/qit-pilot.service

# systemd konfigürasyonunu yeniden yükle
sudo systemctl daemon-reload

# Servisi başlat ve açılışta çalışacak şekilde etkinleştir
sudo systemctl enable --now qit-pilot.service

# Servisin durumunu denetle
sudo systemctl status qit-pilot.service
```

#### 5.2.1 OOM Davranışı ve Yeniden Başlatma Sınırları
Birim şablonu (`qit-pilot.service` ve `qit-localhost.service`) şu ayarları içerir:

| Ayar | Değer | Gerekçe |
|---|---|---|
| `OOMPolicy` | `continue` | systemd varsayılanı `stop`: cgroup OOM yalnızca bir çözücü alt sürecini öldürse bile tüm birim durur ve bellekteki v2 oturumları (`SnapshotStore`) kaybolur. `continue` ile tek çocuğun OOM'u oturumları düşürmez; o istek `crash` olarak döner. |
| `OOMScoreAdjust` | `-500` | Ana süreç OOM seçiminde en son sırada kalır. Birim `User=qit` ile çalışsa da değeri systemd (PID 1) yetki düşürmeden önce uygular; ek yetki gerekmez. |
| çözücü ve içe aktarma çocukları | `oom_score_adj=1000` | `qit_solver/oom_priority.py` ortak yardımcısı; `http_execution.py` (çözücü), `business/production_v2_execution.py` ve `business/p2a_ingestion.py` (içe aktarma) çocuklarında `/proc/self/oom_score_adj` yazar. Çocuklar ana sürecin `-500` değerini miras almaz; OOM'da önce onlar ölür. Yazma başarısız olursa (Linux dışı, `/proc` yok) sessiz geçilir; `RLIMIT_AS` fail-closed davranışı değişmez. |
| `StartLimitIntervalSec` / `StartLimitBurst` | `300` / `5` | `RestartSec=5s` ile systemd varsayılan sınırı (10 sn / 5) hiç aşılmaz ve çökme döngüsü sonsuz sürerdi. Artık 300 sn içinde 5 denemede durur, birim `failed` olur. |
| `LimitCORE` | `0` | Çökmede çekirdek dökümü yazılmaz. |

Çökme döngüsüyle `failed` olan birim kendiliğinden kalkmaz. Nedeni giderdikten sonra:

```bash
sudo systemctl reset-failed qit-pilot.service
sudo systemctl start qit-pilot.service
```

Bu ayarlar `daemon-reload` ve servis yeniden başlatması sonrası geçerli olur. Gerçek cgroup OOM ve çökme döngüsü provası sunucuda yapılır (bkz. #364 / K4).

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
Nginx proxy şablonu sistem yapılandırmasına dahil edilir:

```bash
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

### 6.1 Uvicorn Portunun Dışa Kapalı Olduğunun Doğrulanması
Sunucu dışındaki bir pilot istemcisinden doğrudan 8000 portuna erişilemediği test edilir:
```bash
# İstemci makineden: Bağlantı zaman aşımına uğramalı veya reddedilmelidir
curl -I http://pilot.example.internal:8000/
# Beklenen: Connection refused veya Timeout (Kesinlikle 200 dönmemeli)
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

## 7. Kullanıcı Erişimlerinin İptali

Pilot süresince bir kullanıcının erişim yetkisi kaldırılmak istendiğinde:

```bash
# Kullanıcıyı htpasswd dosyasından sil
sudo htpasswd -D /etc/nginx/qit_pilot.htpasswd pilot_user3

# Nginx yapılandırmasını anında uygula (kesinti olmadan)
sudo systemctl reload nginx
```
İptal edilen kullanıcının bir sonraki isteği derhal `401 Unauthorized` ile reddedilir.

---

## 8. Hata Loglarının Güvenli İncelenmesi

> [!WARNING]
> **Log Gizliliği ve İstisna Mesajları:**
> - QIT hata yakalama mekanizması (`unexpected_error_handler`) HTTP istek gövdesini (problem verisi, girdi JSON'u vb.) loglamaz. Ancak Python çalışma zamanı ve çağrı yığını (traceback) loglarında dosya sistem yolları, modül adları veya beklenmeyen kütüphane hatalarındaki istisna mesajları (exception details) görüntülenebilir.
> - Bu nedenle hem `journald` sistem loglarına (`qit-pilot.service`) hem de Nginx loglarına (`/var/log/nginx/qit_pilot_*.log`) okuma erişimi kesinlikle sınırlandırılmalı, yalnızca yetkili sistem operatörleri (`systemd-journal`, `adm` grupları) ile sınırlandırılmalıdır.
> - Loglar harici merkezi log sunucusuna iletiliyorsa aktarım şifreli TLS syslog tüneli üzerinden sağlanmalı ve log saklama süreleri kurumsal politikalara göre sınırlandırılmalıdır.

### 8.1 QIT Uygulama Logları (journald)
QIT-PILOT-02 kapsamında eklenen sunucu tarafı hata logları hassas kullanıcı verilerini (problem gövdesi, çözüm içeriği) loglamaz. Yalnızca hata türü ve çağrı yığını journald'ye yazılır:

```bash
# Gerçek zamanlı log takibi
sudo journalctl -u qit-pilot.service -f

# Yalnızca hata (ERROR) düzeyindeki kayıtları listeleme
sudo journalctl -u qit-pilot.service -p err --no-pager -n 50
```

### 8.2 Nginx Erişim ve Hata Logları
Nginx katmanındaki rate limit veya auth hatalarını incelemek için:

```bash
# Yetkisiz erişim denemeleri ve 401/429 durumları
sudo tail -n 50 -f /var/log/nginx/qit_pilot_access.log

# TLS ve bağlantı hataları
sudo tail -n 50 -f /var/log/nginx/qit_pilot_error.log
```

---

## 9. Servis Durdurma ve Geri Alma (Rollback)

Pilot tamamlandığında veya acil geri alma gerektiğinde aşağıdaki sıra takip edilir:

```bash
# 1. QIT servisini durdur ve devre dışı bırak
sudo systemctl stop qit-pilot.service
sudo systemctl disable qit-pilot.service

# 2. systemd servis dosyasını kaldır
sudo rm /etc/systemd/system/qit-pilot.service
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
sudo systemctl is-active qit-pilot.service # Çıktı: inactive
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
