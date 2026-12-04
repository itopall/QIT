# QIT Solver — Localhost Pilot Operasyon ve TLS Kılavuzu (PILOT-08C)

Bu kılavuz, QIT Solver'ın aynı Ubuntu bilgisayarında (`localhost`), tek operatör tarafından yerel web tarayıcısı üzerinden güvenli biçimde test edilmesi için operasyonel TLS, Nginx reverse proxy, Unix domain socket izolasyonu ve doğrulama prosedürlerini içerir.

> [!IMPORTANT]
> **Güvenlik ve İzolasyon Sözleşmesi:**
> - Bu kılavuzdaki adımlar kesinlikle harici ağa (LAN, Wi-Fi, Ethernet veya genel internet) açık bir servis başlatmaz.
> - Nginx yalnızca `127.0.0.1` ve `::1` loopback arayüzlerini dinler.
> - Backend Uvicorn süreci TCP 8000 üzerinden dinlemez; yetkisiz yerel kullanıcıların Nginx Basic Auth ve hız sınırlamalarını atlamasını engellemek için `/run/qit/qit.sock` Unix domain socket'i üzerinden izole edilir.
> - Sistem sertifika güven deposuna (trust store) müdahale edilmesi veya yeni paket/sertifika üretimi **ayrı kullanıcı/operatör onayı** gerektirir. Bu kılavuz salt okunur denetim aşamasında otomatik komut çalıştırmaz.

---

## 1. TLS Sertifikası Gereksinimleri ve SAN Mimarisi

Modern web tarayıcıları (Chrome/Chromium, Firefox) X.509 sertifikalarında `Common Name` (CN) alanını tamamen yok saymakta ve yalnızca `Subject Alternative Name` (SAN) uzantısını denetlemektedir.

### 1.1 Zorunlu SAN Alanları
1. **`DNS:localhost`:** Tarayıcıdan `https://localhost` çağrıldığında sertifikanın geçerli sayılması için **zorunludur**.
2. **`IP:127.0.0.1` (ve `IP:::1`):** Operatör veya yerel API test araçları doğrudan IP adresi (`https://127.0.0.1`) üzerinden çağrı yapacaksa SAN içinde IP formatında tanımlanmalıdır.

### 1.2 Sertifika Seçenekleri ve Güven Yönetimi
- **Seçenek A: Yerel Güvenilir CA (Önerilen Model — `mkcert` vb.):**
  - Yerel bir kök sertifika otoritesi oluşturulup işletim sistemi ve tarayıcı güven deposuna eklendiğinde tarayıcı `https://localhost` adresinde doğrudan yeşil kilit (tam güvenli HTTPS) gösterir.
  - Güvenlik uyarıları çıkmadığı için HTTP Basic Auth parola yöneticisi ve oturum çerezleri (`SameSite=Strict; Secure`) sorunsuz çalışır.
  - *Kısıt:* Yerel güven deposuna kök sertifika eklenmesi ayrı insan onayı gerektirir.
- **Seçenek B: Standart Self-Signed Sertifika (Geçici İstisna):**
  - `openssl req -x509 ...` ile üretilen sertifikalarda tarayıcı her yeni profilde `NET::ERR_CERT_AUTHORITY_INVALID` uyarısı verir.
  - Operatörün tarayıcıda "Gelişmiş -> localhost sitesine ilerle (güvenli değil)" istisnası tanımlaması gerekir.

### 1.3 Yerel CA Özel Anahtarının Korunması
Yerel kök CA (`rootCA-key.pem` veya yerel CA anahtarı), sistem genelinde tüm TLS doğrulamalarının güven temelidir. Bu anahtarın ele geçirilmesi, sistemdeki tüm HTTPS trafiğinin sahte sertifikalarla manipüle edilmesine yol açabilir:
1. **Dosya İzinleri:** Yerel CA özel anahtarı kesinlikle yalnızca sahibi tarafından okunabilir olmalıdır:
   ```bash
   chmod 0600 "$(mkcert -CAROOT)/rootCA-key.pem"
   ```
2. **Erişim Sınırı:** Kök CA özel anahtarı asla paylaşımlı veya genel okunabilir dizinlere (`/tmp`, `/var/tmp`, web dizinleri) kopyalanmamalıdır.
3. **Temizleme ve Kaldırma:** Pilot süreci tamamlandığında yerel kök CA'nın sistem güven deposundan ve tarayıcı veritabanlarından kaldırılması zorunludur:
   ```bash
   mkcert -uninstall
   ```

### 1.4 Sunucu Özel Anahtar İzinleri
- Sertifika dosyası: `/etc/ssl/certs/qit-pilot.crt` (`chmod 644`, `chown root:root`)
- Sunucu özel anahtar dosyası: `/etc/ssl/private/qit-pilot.key` (`chmod 600`, `chown root:root`)
- Nginx master süreci `root` yetkisiyle başlarken anahtarı okur ve ardından yetkilerini `www-data` kullanıcısına düşürür. Anahtar kesinlikle `www-data` veya diğer kullanıcılar tarafından doğrudan okunabilir olmamalıdır.

---

## 2. Backend İzolasyonu ve Unix Domain Socket Mimarisi

Localhost pilotunda Nginx reverse proxy'sinin HTTP Basic Auth katmanını atlayarak backend'e doğrudan erişilmesini önlemek amacıyla, TCP 8000 portu tamamen kapatılmış ve iletişim Unix Domain Socket üzerinden yapılandırılmıştır.

### 2.1 İzin Modeli ve Çok Katmanlı Güvenlik Sınırı
1. **Dizin İzolasyonu (`RuntimeDirectory=qit`):**
   - systemd servis biriminde `RuntimeDirectory=qit` ve `RuntimeDirectoryMode=0750` tanımlanır.
   - `/run/qit` dizini `qit:www-data` sahipliğinde oluşturulur.
   - Diğer kullanıcılar (`others`) için izin `0` (`---`) olduğundan, sistemdeki yetkisiz yerel kullanıcılar `/run/qit` dizinine giremez (`cd`), listeleyemez veya soket dosyasını açamaz.
2. **Soket İzinleri (`0660`):**
   - Soket dosyası `/run/qit/qit.sock` izinleri `0660` (`rw-rw----`) ile sınırlandırılır.
   - Uvicorn'un varsayılan `0666` (dünyaya yazılabilir) davranışı CLI seviyesinde engellenmiştir; dünya yazma izni içeren (`perms & 0o002 != 0`) geniş izinler fail-closed prensibiyle anında reddedilir.
   - Yalnızca `qit` kullanıcısı (backend) ve `www-data` grubu (Nginx) soket üzerinden okuma/yazma yapabilir.

### 2.2 systemd Localhost Servis Yapılandırması (`qit-localhost.service`)

Localhost pilotu için hazırlanan servis şablonu depoda `deploy/pilot/qit-localhost.service` dosyasında yer almaktadır. Servisin sisteme kurulumu operatör tarafından şu komutlarla gerçekleştirilir:

```bash
# Servis dosyasını systemd dizinine kopyala
sudo cp deploy/pilot/qit-localhost.service /etc/systemd/system/qit-localhost.service

# Ortam değişkenleri dosyasını konumlandır (yalnızca qit kullanıcısı okuyabilmeli)
sudo install -o qit -g qit -m 0600 deploy/pilot/pilot.localhost.env.example /etc/qit/pilot.env

# systemd birimlerini tara ve servisi başlat
sudo systemctl daemon-reload
sudo systemctl enable --now qit-localhost.service
```

Servis dosyasının içeriği:

```ini
[Unit]
Description=QIT Solver Backend (Localhost Pilot Unix Socket)
Documentation=https://github.com/itopall/QIT
After=network.target

[Service]
Type=simple
User=qit
Group=www-data
WorkingDirectory=/opt/qit
EnvironmentFile=/etc/qit/pilot.env

# Unix domain socket ile başlatma (TCP 8000 kesinlikle dinlenmez)
ExecStart=/opt/qit/.venv/bin/python -m qit_solver web --uds /run/qit/qit.sock --uds-perms 0660

# Dizin seviyesinde erişim kontrolü ve umask koruması
RuntimeDirectory=qit
RuntimeDirectoryMode=0750
UMask=0027

Restart=on-failure
RestartSec=5s
KillMode=mixed
TimeoutStopSec=15s

StandardOutput=journal
StandardError=journal
SyslogIdentifier=qit-api

# Kaynak tavanları
LimitNOFILE=65536
TasksMax=64
MemoryMax=2G

# Systemd güvenlik sertleştirmesi
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictNamespaces=yes
LockPersonality=yes
RestrictRealtime=yes
ProtectHostname=yes
ProtectClock=yes
MemoryDenyWriteExecute=no

[Install]
WantedBy=multi-user.target
```

### 2.3 Pilot Süresince Güvenli Uyku (Sleep) Engelleme
Sistem genelinde `sleep.target` veya `suspend.target` maskelenmesi, işletim sisteminin güç yönetimi politikasını kalıcı olarak bozabileceğinden zorunlu tutulmamalıdır. Bunun yerine pilot yürütmesi süresince geçici ve süreçle sınırlı uyku engelleme yaklaşımı uygulanmalıdır:

```bash
# Geçici inhibitör ile başlatma (süreç bittiğinde sistem uyku politikasını otomatik geri yükler):
systemd-inhibit --what=sleep:idle --who="QIT Localhost Pilot" \
  --why="Pilot yürütmesi sırasında solver optimizasyonunun kesintiye uğramasını engelleme" \
  --mode=block /opt/qit/.venv/bin/python -m qit_solver web --uds /run/qit/qit.sock --uds-perms 0660
```

---

## 3. Nginx Localhost Profilinin Kurulumu ve Doğrulama Kapıları

Localhost profili, kurumsal VPN şablonundan (`nginx-qit-pilot.conf`) bağımsız olarak `nginx-qit-localhost.conf` adıyla yapılandırılır.

### 3.1 Zorunlu Nginx Sürüm ve Ön Kontrol Kapısı
Nginx konfigürasyonu etkinleştirilmeden önce aşağıdaki iki kapı başarıyla geçilmelidir:
1. **Nginx Sürümü:** Ubuntu 20.04/22.04 LTS üzerinde `nginx -v` çıktısı en az `1.18.0` olmalıdır.
2. **`nginx -t` Sözdizimi Denetimi:** Kesinlikle hatasız geçmelidir. Bu komut başarısız olursa servis yeniden yüklenemez:
   ```bash
   sudo nginx -t
   ```

### 3.2 Konfigürasyon Dosyasının Yerleştirilmesi ve Etkinleştirilmesi
```bash
# QIT Nginx günlük dizini (yalnız root/adm okur) ve 30 günlük saklama kuralı (K2, #366)
sudo install -d -o root -g adm -m 0750 /var/log/nginx/qit
sudo install -o root -g root -m 0644 deploy/pilot/logrotate-qit-nginx /etc/logrotate.d/qit-nginx

# Şablonu sites-available altına kopyala
sudo cp deploy/pilot/nginx-qit-localhost.conf /etc/nginx/sites-available/qit-localhost.conf

# Etkinleştirme bağı oluştur
sudo ln -s /etc/nginx/sites-available/qit-localhost.conf /etc/nginx/sites-enabled/qit-localhost.conf

# Varsayılan siteyi kaldır (port 80 çakışmasını engellemek için)
sudo rm -f /etc/nginx/sites-enabled/default

# Sözdizimini doğrula (zorunlu kapı)
sudo nginx -t

# Nginx yapılandırmasını kesintisiz yeniden yükle
sudo systemctl reload nginx
```

---

## 4. Çalışma Zamanı Doğrulama Testleri (Pre-Flight)

Pilot kullanıma açılmadan önce aşağıdaki testler yerel uçbirimde sırasıyla işletilmelidir:

### 4.1 Soket İzolasyonu ve TCP 8000 Yokluğu Doğrulaması
```bash
ss -tulpn | grep -E "(:80|:443|:8000)"
# Beklenen:
# 127.0.0.1:80 ve [::1]:80
# 127.0.0.1:443 ve [::1]:443
# Port 8000 KESİNLİKLE LİSTEDE YER ALMAMALIDIR (Connection refused olmalıdır).
```

### 4.2 Unix Domain Socket Dosyası İzin Doğrulaması
```bash
ls -ld /run/qit /run/qit/qit.sock
# Beklenen:
# drwxr-x--- 2 qit www-data ... /run/qit
# srw-rw---- 1 qit www-data ... /run/qit/qit.sock
```

### 4.3 Harici Ağdan Erişim Engeli Testi
Hostun fiziksel Wi-Fi/Ethernet IP adresi üzerinden yapılan istek anında reddedilmelidir:
```bash
curl -I --connect-timeout 2 https://192.168.0.18:443/
# Beklenen: Connection refused veya Timeout (Kesinlikle yanıt dönmemeli)
```

### 4.4 HTTP -> HTTPS Yönlendirme Testi
```bash
curl -I http://localhost/
# Beklenen:
# HTTP/1.1 301 Moved Permanently
# Location: https://localhost/
```

### 4.5 HTTP Basic Auth 401 Doğrulaması
```bash
curl -k -I https://localhost/health
# Beklenen:
# HTTP/2 401 Unauthorized
```

### 4.6 HTTPS Proxy Arkasında Secure Cookie ve SameSite Doğrulaması
```bash
curl -k -u pilot_user:parola -X POST -H "Origin: https://localhost" \
  -H "Content-Type: application/json" -d '{"session_epoch":1}' \
  https://localhost/v1/business/production/invalidate -i | grep -i "set-cookie"
# Beklenen:
# Set-Cookie: qit_production_v2=...; Path=/v1/business/production; Max-Age=3600; HttpOnly; SameSite=strict; Secure
```

### 4.7 Sec-Fetch-Site Reddi (Cross-Site ve Same-Site)
```bash
# Sec-Fetch-Site: cross-site testi
curl -k -u pilot_user:parola -X POST -H "Sec-Fetch-Site: cross-site" \
  -H "Content-Type: application/json" -d '{"problem":{}}' https://localhost/v1/solve
# Beklenen: HTTP 400 Bad Request ("Origin uyuşmuyor.")

# Sec-Fetch-Site: same-site testi
curl -k -u pilot_user:parola -X POST -H "Sec-Fetch-Site: same-site" \
  -H "Content-Type: application/json" -d '{"problem":{}}' https://localhost/v1/solve
# Beklenen: HTTP 400 Bad Request ("Origin uyuşmuyor.")
```

### 4.8 Şema Düşürme (HTTP Origin) Engeli
```bash
curl -k -u pilot_user:parola -X POST -H "Origin: http://localhost" \
  -H "Content-Type: application/json" -d '{"problem":{}}' https://localhost/v1/solve
# Beklenen: HTTP 400 Bad Request ("Origin uyuşmuyor.")
```

---

## 5. Geri Alma (Rollback) Prosedürü

Localhost pilotu sonlandırılmak istendiğinde sunucuyu temiz başlangıç durumuna getirmek için:

```bash
# 1. Nginx localhost sitesini kaldır
sudo rm -f /etc/nginx/sites-enabled/qit-localhost.conf
sudo rm -f /etc/nginx/sites-available/qit-localhost.conf

# 2. Gerekirse varsayılan siteyi geri etkinleştir
if [ -f /etc/nginx/sites-available/default ]; then
    sudo ln -s /etc/nginx/sites-available/default /etc/nginx/sites-enabled/default
fi

# 3. Nginx sözdizimini doğrula ve reload et
sudo nginx -t && sudo systemctl reload nginx

# 4. systemd localhost servisini durdur ve kaldır
sudo systemctl stop qit-localhost.service
sudo systemctl disable qit-localhost.service
sudo rm -f /etc/systemd/system/qit-localhost.service
sudo systemctl daemon-reload
```
