# QIT Solver — Pilot Operasyon ve Dağıtım Kılavuzu (PILOT-03)

Bu kılavuz, QIT Solver MVP'nin özel bir ağda (VPN/VLAN), 3 ila 5 yetkili kullanıcı ile yürütülecek kontrollü pilot testi için kurulum, işletim, güvenlik doğrulaması ve geri alma (rollback) adımlarını içerir.

> [!IMPORTANT]
> Bu dokümandaki komutlar pilot sunucusunda işletilecek prosedürleri açıklar. Bu komutlar geliştirme veya CI ortamında otomatik olarak çalıştırılmamalıdır. Host sisteminde servis başlatılmamalı veya sistem yapılandırması değiştirilmemelidir.

---

## 1. Ön Koşullar ve Sistem Gereksinimleri

### 1.1 Donanım ve Ağ Gereksinimleri
- **İşletim Sistemi:** **Ubuntu 24.04 LTS** (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 7). Linux `RLIMIT_AS` ve process namespace desteği zorunludur. Dağıtım dosyaları Debian/Ubuntu varsayılanlarına göre yazılmıştır.
- **CPU:** En az 4 vCPU (6–8 önerilir). İki Uvicorn örneğinde toplam 4 eşzamanlı çözüm vardır; aktif çözücü başına ~1 çekirdek (CP-SAT ve BLAS tek iş parçacığı).
- **RAM:** En az 8 GiB (10 GiB önerilir; #448 ile 6/8 GiB'den yükseltildi). Bütçe örnek başınadır: 2 çözücü × 1024 MiB + 2 içe aktarma alt süreci × 512 MiB `RLIMIT_AS` + 512 MiB ana süreç payı = `MemoryMax=3584M`; iki örnek toplamı 7 GiB (bkz. Bölüm 5.2.2).
- **Disk Alanı:** En az 10 GB boş alan (sanal ortam ve journald logları için).
- **Ağ İzolasyonu:** Sunucu kesinlikle genel internete doğrudan maruz kalmamalıdır. Üretimde (kiralık sunucu, sahip kararı 6 Aralık 2026, #409) kullanıcılar yalnız **sunucunun kendi WireGuard tüneliyle** erişir; dışarıya yalnız WireGuard UDP portu açıktır; yönetim SSH'ı da yalnız tünelden (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184; Bölüm 13). Kontrollü yerel pilotta dahili VLAN veya kurumsal VPN de olabilir.
- **Port Kısıtları:**
  - `51820/UDP`: WireGuard (dışarıya açık; Bölüm 13).
  - `22/TCP`: yönetim SSH (**dışarıya kapalı**; yalnız WireGuard tünel adresinde, Bölüm 13.5).
  - `80/TCP`: Nginx (HTTPS yönlendirmesi için; yalnız WireGuard tünel adresinde).
  - `443/TCP`: Nginx (HTTPS + HTTP Basic Auth korumalı erişim; yalnız WireGuard tünel adresinde).
  - Uvicorn TCP portu dinlemez; Nginx iki örnekle yalnız Unix soketleri üzerinden konuşur: `/run/qit/a/qit.sock` ve `/run/qit/b/qit.sock` (`0660 qit:www-data`, K2 #366, K1 #361). Kimlik başlığı (`X-QIT-User`) yalnız bu soketlerden gelen isteklerde geçerlidir.

### 1.2 Yazılım Bağımlılıkları
- Python 3.12 (Ubuntu 24.04 sistem Python'u; `python3-venv`, `python3-pip`). Üretim kilidi `requirements.lock` Python 3.12 / x86_64 Linux için üretilmiştir (Bölüm 3.2).
- Nginx (1.18+).
- `apache2-utils` (`htpasswd` aracı için).
- systemd (servis yönetimi ve cgroup kaynak sınırları için).
- `curl` (7.40+, `--unix-socket`) ve `openssl`: sağlık denetimi, sertifika bitiş denetimi ve sürüm geçişinde `/ready` beklemesi (Bölüm 9, 11).
- E-posta alarmı için sendmail arayüzü: `msmtp-mta` (Bölüm 11.3).
- İşletim sistemi Ubuntu 24.04 LTS'tir (#364 soru 7). Dağıtım dosyaları buna göre yazılmıştır (`www-data`, `adm`, `invoke-rc.d`, `/etc/nginx/sites-available`).

---

## 2. Pilot Sunucu Hazırlığı

### 2.1 Yetkisiz Servis Kullanıcısı ve Grubu Oluşturma
Servisin root haklarıyla çalışmasını engellemek için sistemde oturum açma yetkisi olmayan (`nologin`) bir kullanıcı oluşturulur:

```bash
# qit sistem kullanıcısını ve grubunu oluştur
sudo useradd -r -s /usr/sbin/nologin -d /opt/qit -M qit
```

### 2.2 Dizin Hiyerarşisi ve İzinler
Gerekli çalışma ve yapılandırma dizinlerini oluşturun (K3 #364 sürüm düzeni):

```bash
# Uygulama kök dizini: sürümler root sahipli, servis (qit) yalnız okur; servis kendi kodunu değiştiremez
sudo install -d -o root -g qit -m 0750 /opt/qit
sudo install -d -o root -g qit -m 0750 /opt/qit/releases

# Güvenli ortam değişkenleri dizini ve yapılandırma geçmişi (yalnız root)
sudo mkdir -p /etc/qit
sudo chown root:qit /etc/qit
sudo chmod 750 /etc/qit
sudo install -d -o root -g root -m 0700 /etc/qit/history

# Sürümden bağımsız işletim araçları (alarm, sağlık denetimi, sürüm/rollback)
sudo install -d -o root -g root -m 0755 /usr/local/lib/qit
```

---

## 3. Sürüm Dizinleri ve Tekrarlanabilir Kurulum (K3 #364, tasarım 5)

Her sürüm kendi dizininde ve kendi venv'iyle kurulur; çalışan sürüm bir sembolik bağlantıyla seçilir. Rollback bu bağlantıyı önceki sürüme çevirmektir (Bölüm 9).

| Yol | İçerik |
|---|---|
| `/opt/qit/releases/<UTC>-<sha12>/` | Kod, kendi `.venv`'i, `RELEASE` (commit SHA, `pip freeze` SHA-256, kurulum zamanı), `pip-freeze.txt` |
| `/opt/qit/current` | Etkin sürüme bağlantı. `qit-pilot@.service` bağlantıyı **başlatma anında** çözer; çevrilen bağlantı yalnız yeniden başlatılan örneği etkiler. |
| `/opt/qit/previous` | Bir önceki etkin sürüm (rollback hedefi) |
| `/opt/qit/ACTIVATIONS` | Etkinleştirme geçmişi: UTC zaman, işlem (`activate`/`rollback`), sürüm, önceki sürüm |
| `/etc/qit/history/<UTC>/` | Her etkinleştirme ve geri yüklemeden önce alınan yapılandırma kopyası + `MANIFEST` (SHA-256) + `REASON` |

Araç: `deploy/pilot/qit-release.sh` → `/usr/local/sbin/qit-release`. Yalnız yerel dosya işlemleri ve yerel servis komutları yapar; her komut `--dry-run` ile önce denenebilir (dosya yazılmaz, servis komutu çalışmaz). Hiçbir sürüm dizinini silmez; **en az 2 önceki sürüm saklanır** (eski sürümler elle, `current` ve `previous` dışındakiler silinir). Sürüm başına disk: depo ağacı (`.git` hariç, 5 Aralık 2026'da ~160 MB) + venv; üç sürüm için disk eşiği alarmı (Bölüm 11) ve Bölüm 1.1'deki boş alan buna göre izlenir.

### 3.1 Kaynağın Hazırlanması
Kanonik Git deposu geçici bir dizine alınır ve onaylı commit'e geçilir. Onaylı SHA proje sahibinin kararıdır; K4 için test edilen SHA, K1+K2+K3'ün birleştiği `origin/main` SHA'sıdır (K4 protokolü §8). Bu kılavuz sabit bir SHA yazmaz.

```bash
QIT_SHA=<onaylı 40 karakterlik commit SHA'sı>
sudo git clone https://github.com/itopall/QIT.git /var/tmp/qit-src-${QIT_SHA:0:12}
sudo git -C /var/tmp/qit-src-${QIT_SHA:0:12} checkout --detach "$QIT_SHA"

# Sürümden bağımsız araçları kur (her sürüm geçişinde yenilenebilir)
sudo install -o root -g root -m 0755 /var/tmp/qit-src-${QIT_SHA:0:12}/deploy/pilot/qit-release.sh /usr/local/sbin/qit-release
```

### 3.2 Sürümün Kurulması
`install`, kaynağın `HEAD`'inin `--sha` ile eşleştiğini ve ağacın temiz olduğunu denetler (`.git` yoksa `sha_verified=no` yazar), içeriği `git archive <sha>` ile yalnız commit'ten alır (izlenmeyen veya yok sayılan dosya sürüme girmez; `.git` yoksa ağaç `.git`, `.venv`, `__pycache__` hariç kopyalanır), sürümün kendi venv'ini kurar, `qit_solver --version` ile içe aktarmayı doğrular ve `RELEASE` dosyasını en son yazar. Yarım kalan kurulum kendi dizinini siler. Sürüm **etkinleştirilmez**.

```bash
sudo qit-release install --source /var/tmp/qit-src-${QIT_SHA:0:12} --sha "$QIT_SHA" --dry-run
sudo qit-release install --source /var/tmp/qit-src-${QIT_SHA:0:12} --sha "$QIT_SHA"
# Varsayılan bağımlılık dosyası requirements.lock'tur (tam sabitleme + karma denetimi).
# Çevrimdışı kurulum (önceden indirilmiş tekerlekler): --wheelhouse /var/tmp/qit-wheels
```

> [!NOTE]
> **Bağımlılık kilidi (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 4): tam sabitleme.** `qit-release install` varsayılan olarak `requirements.lock`'u kurar: her paket `==` ile sabit ve SHA-256 karmalıdır; pip karma kipinde kurar, karması uymayan paket kurulmaz. Kilit `requirements-production.in`'den Python 3.12 / x86_64 Linux için üretilir (yeniden üretme komutu dosyanın başındadır). Üretim venv'inde **`qiskit` ve `qiskit-aer` yoktur** (üretim klasik çizelgelemedir; HTTP çözüm yolu onları import etmez, `quantum_local` durum vektörünü saf Python hesaplar). **LLM SDK'sı `anthropic` de yoktur** (#523'ten önce `openai`): pilotta LLM kapalıdır (#366); paket yokken sağlayıcı kaydedilmez, `/v1/interpret` `INTERPRETER_UNAVAILABLE` döner ve `/ready` `llm: disabled` gösterir. LLM yeniden açılırsa paket kilide ayrı kararla eklenir. `requirements.txt` geliştirme, test ve araştırma ortamı içindir (qiskit dahil). Kurulan paketlerin tam listesi ayrıca `pip-freeze.txt` olarak saklanır; rollback venv'i yeniden kurmaz, önceki sürüme dönüş aynı paketlere döner.

### 3.3 Kurulum Bütünlüğü Doğrulaması

```bash
sudo qit-release list                      # * etkin, p rollback hedefi
sudo cat /opt/qit/releases/<sürüm>/RELEASE
sudo sha256sum /opt/qit/releases/<sürüm>/pip-freeze.txt   # RELEASE'teki pip_freeze_sha256 ile aynı olmalı
```

İlk kurulumda sürüm, birimler (Bölüm 5.2) kurulmadan önce örnekleri başlatmadan etkinleştirilir: `sudo qit-release activate <sürüm> --no-restart`.

**Eski düzenden geçiş** (`/opt/qit` doğrudan git klonu ve `/opt/qit/.venv`): yeni sürümü yukarıdaki gibi kurun, `--no-restart` ile etkinleştirin, yeni `qit-pilot@.service` birimini kurup `daemon-reload` yapın ve `sudo qit-release restart` ile örnekleri sırayla yeniden başlatın. Eski `/opt/qit/.git`, `/opt/qit/.venv` ve kod dosyaları yeni sürüm doğrulandıktan sonra elle kaldırılır (`releases`, `current`, `previous`, `ACTIVATIONS` kalır).

---

## 4. TLS Sertifikası ve Kimlik Doğrulama Yapılandırması

### 4.1 TLS Sertifikasının Hazırlanması
**Karar (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 5):** sertifikayı kendi küçük **QIT CA**'mız imzalar; sunucu sertifikasının süresi **1 yıldır**. Kök sertifika WireGuard yapılandırmasıyla birlikte kullanıcı cihazına **bir kez** kurulur (Bölüm 13.3). CA özel anahtarı ve sunucu özel anahtarı **yalnız şifreli yedeğe** (`QIT-secure-backups`) girer; düz yedek arşivine girmez (Bölüm 12). Sunucuda koşulmadı.

CA, sunucudan ayrı ve çevrimdışı bir yönetici makinesinde bir kez kurulur. Kök sertifika süresi aşağıda 10 yıldır: bu bir **öneridir, sahip kararı değildir**.

```bash
# --- Yönetici makinesinde, bir kez: QIT CA ---
umask 077; mkdir -p ~/qit-ca && cd ~/qit-ca
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -aes-256-cbc -out qit-ca.key
openssl req -x509 -new -key qit-ca.key -sha256 -days 3650 -subj "/CN=QIT Pilot CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" -out qit-ca.crt
openssl x509 -in qit-ca.crt -noout -fingerprint -sha256   # parmak izi kullanıcıya ayrı kanaldan teyit edilir

# --- Her yıl: sunucu anahtarı ve 1 yıllık sertifika (anahtar sunucuda üretilir, sunucudan çıkmaz) ---
# Sunucuda:
sudo openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out /etc/ssl/private/qit-pilot.key
sudo chmod 600 /etc/ssl/private/qit-pilot.key
sudo openssl req -new -key /etc/ssl/private/qit-pilot.key -subj "/CN=pilot.example.internal" -out /root/qit-pilot.csr
# CSR yönetici makinesine taşınır; orada imzalanır (SAN zorunlu; 365 gün):
printf 'subjectAltName=DNS:pilot.example.internal\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n' > qit-pilot.ext
openssl x509 -req -in qit-pilot.csr -CA qit-ca.crt -CAkey qit-ca.key -CAcreateserial \
  -days 365 -sha256 -extfile qit-pilot.ext -out qit-pilot.crt
# İmzalı sertifika sunucuya geri taşınır:
sudo install -o root -g root -m 0644 qit-pilot.crt /etc/ssl/certs/qit-pilot.crt
sudo openssl verify -CAfile qit-ca.crt /etc/ssl/certs/qit-pilot.crt
sudo nginx -t && sudo systemctl reload nginx
```

Bitişe 14 günden az kalınca sağlık denetimi uyarı alarmı üretir (`QIT_HC_CERT_MIN_DAYS=14`, Bölüm 11.2). Yenilemede aynı adımlar tekrarlanır; kök sertifika kullanıcı cihazında kaldığı için kullanıcı tarafında işlem gerekmez.

Kurum CA'sından veya başka kaynaktan alınan hazır bir sertifika/anahtar çifti varsa dosyalar aynı yerlere yerleştirilir:

```bash
# Sertifika dosyaları
sudo cp qit-pilot.crt /etc/ssl/certs/qit-pilot.crt
sudo cp qit-pilot.key /etc/ssl/private/qit-pilot.key

# İzinlerin sıkılaştırılması (anahtarı yalnızca root okuyabilmeli)
sudo chmod 644 /etc/ssl/certs/qit-pilot.crt
sudo chmod 600 /etc/ssl/private/qit-pilot.key
```

*(Not: Yalnız yerel deneme için kendinden imzalı sertifika; üretimde kullanılmaz:)*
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
- **Alarm (K3 #364):** Dakikalık sağlık denetimi, son denetimden beri erişim günlüğüne eklenen `401` satırlarını sayar; `QIT_HC_401_MAX` (öneri 20/dk) aşılınca uyarı üretir (Bölüm 11). Eşik öneridir, K4 provasında doğrulanır.

---

## 5. Nginx ve systemd Dosyalarının Güvenli Kurulumu

### 5.1 Ortam Değişkenleri Dosyası (`/etc/qit/pilot.env`)
Örnek şablon `/etc/qit/pilot.env` konumuna kopyalanır ve düzenlenir:

```bash
sudo cp /opt/qit/current/deploy/pilot/pilot.env.example /etc/qit/pilot.env
sudo chown qit:qit /etc/qit/pilot.env
sudo chmod 600 /etc/qit/pilot.env
```

Dosya içeriği pilot alan adı ile uyumlu hale getirilir:
```ini
QIT_ALLOWED_HOSTS=pilot.example.internal
QIT_ALLOWED_ORIGINS=https://pilot.example.internal
QIT_HTTP_SOLVER_MAX_ACTIVE=2
QIT_HTTP_SOLVER_QUEUE_MAX=5
QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS=60
QIT_HTTP_SOLVER_TIMEOUT_SECONDS=30.0
QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS=40.0
QIT_HTTP_SOLVER_MEMORY_MB=1024
PYTHONUNBUFFERED=1
QIT_SECURE_COOKIES=1
QIT_IDENTITY_MODE=proxy
QIT_LOG_HASH_KEY=<openssl rand -hex 32 çıktısı>
QIT_SUSPENDED_USERS_FILE=/etc/qit/suspended_users
```

Kullanıcı karması anahtarı, askı listesi ve yaşam döngüsü kaydı (K2, #366):

```bash
# Anahtar: yalnız canlı pilot.env'e yazılır, şablona ve depoya yazılmaz
openssl rand -hex 32
# Askı listesi (boş başlar; yalnız qit-account ile değiştirilir) ve yaşam döngüsü kaydı dizini
sudo install -o root -g qit -m 0640 /dev/null /etc/qit/suspended_users
sudo install -d -o root -g root -m 0700 /var/lib/qit-admin
sudo install -o root -g root -m 0755 /opt/qit/current/deploy/pilot/qit-account.sh /usr/local/sbin/qit-account
```

`QIT_IDENTITY_MODE=proxy` iken `QIT_LOG_HASH_KEY` en az 32 karakter değilse `/ready` `503 not_ready` (`checks.log_hash_key=false`) döner ve `qit-release activate` örneği etkinleştirmez; anahtarsız kullanıcı karması düz SHA-256'dır ve küçük kullanıcı kümesinde geri çözülebilir. Anahtar değişirse eski ve yeni günlük satırlarındaki karmalar eşleşmez. `QIT_SUSPENDED_USERS_FILE` tanımlı ama dosya yok, okunamıyor veya geçersiz satır içeriyorsa tüm `/v1` istekleri `500 SUSPENSION_CONFIG_INVALID` alır ve `/ready` `checks.suspension_list=false` ile 503 döner (fail-closed). Yaşam döngüsü kaydının yeri (`/var/lib/qit-admin/account_lifecycle.jsonl` öneridir) ve saklama süresi sahip kararıdır (`docs/reports/K2_ACCOUNT_LIFECYCLE.md` [KARAR-1]).

`QIT_IDENTITY_MODE=proxy` açıkken `/v1/*` istekleri yalnız Unix soketinden ve geçerli tek bir `X-QIT-User` başlığıyla kabul edilir (fail-closed): TCP bağlantısı `401 IDENTITY_UNTRUSTED_CONNECTION`, başlık yok/boş `401 IDENTITY_REQUIRED`, geçersiz veya çift başlık `400 IDENTITY_INVALID`, tanınmayan mod değeri `500 IDENTITY_CONFIG_INVALID`. v2 oturum kaydının sahibi `sha256(kullanıcı + "\0" + oturum)` olur; kullanıcı başına en çok **2**, örnek başına toplam **8** aktif kayıt tutulur (aşımda `413 SNAPSHOT_USER_CAPACITY` / `SNAPSHOT_CAPACITY`). Oturum çerezi sunucu imzalıdır (HMAC), `max_age=1800`, `Secure`, `HttpOnly`, `SameSite=Strict`.

### 5.2 systemd Servisinin Kurulumu (iki örnek, K1 HA #361)
Pilot, süreç arızasına karşı tek makinede **iki Uvicorn örneği** çalıştırır (sahip kararı, 4 Aralık 2026, PR #379). İkisi de aynı şablon birimden (`qit-pilot@.service`) türer; örnek adları yalnız `a` ve `b`'dir çünkü Nginx yukarı akışı bu iki soketi listeler:

| Birim | Soket | journald tanımlayıcısı |
|---|---|---|
| `qit-pilot@a.service` | `/run/qit/a/qit.sock` | `qit-api-a` |
| `qit-pilot@b.service` | `/run/qit/b/qit.sock` | `qit-api-b` |

```bash
sudo cp /opt/qit/current/deploy/pilot/qit-pilot@.service /etc/systemd/system/qit-pilot@.service
sudo chmod 644 /etc/systemd/system/qit-pilot@.service
# Birimin OnFailure= hedefi ve dakikalık sağlık denetimi (kurulum ayrıntısı Bölüm 11)
sudo install -o root -g root -m 0644 -t /etc/systemd/system \
     /opt/qit/current/deploy/pilot/qit-alert@.service \
     /opt/qit/current/deploy/pilot/qit-healthcheck.service \
     /opt/qit/current/deploy/pilot/qit-healthcheck.timer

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
| `OnFailure` | `qit-alert@%n.service` | Birim `failed` olunca alarm üretilir (Bölüm 11). Kendiliğinden düzelen tekil çökmeleri dakikalık denetim `NRestarts` artışından yakalar. |
| `ExecStart` | `/bin/sh -c '… readlink -e /opt/qit/current …'` | Sürüm bağlantısı başlatma anında çözülür; süreç ve çözücü çocukları çözülmüş sürüm dizininin kodu ve venv'iyle çalışır (Bölüm 3, 9). |
| `LimitCORE` | `0` | Çökmede çekirdek dökümü yazılmaz. |

Çökme döngüsüyle `failed` olan örnek kendiliğinden kalkmaz; diğer örnek bu sürede tüm kullanıcılara hizmet verir. Nedeni giderdikten sonra yalnız o örnek kaldırılır (örnek: `a`):

```bash
sudo systemctl reset-failed qit-pilot@a.service
sudo systemctl start qit-pilot@a.service
```

Bu ayarlar `daemon-reload` ve servis yeniden başlatması sonrası geçerli olur. Gerçek cgroup OOM ve çökme döngüsü provası sunucuda yapılır (bkz. #364 / K4).

#### 5.2.2 İki Örnek: Çalışma Dizini, Kaynak Bütçesi ve Yönlendirme
- **Çalışma dizini örnek başınadır:** `RuntimeDirectory=qit/%i` her örneğe `/run/qit/a` veya `/run/qit/b` dizinini (`0750 qit:www-data`) açar. systemd bir örnek durunca yalnız onun dizinini siler; ortak üst dizin `/run/qit` (root, `0755`) kalır. Tek paylaşılan `RuntimeDirectory=qit` olsaydı ilk duran örnek iki soketi birden silerdi.
- **Kaynak bütçesi örnek başınadır** (#361 bellek notu): (`QIT_HTTP_SOLVER_MAX_ACTIVE` 2 × 1024 MiB çözücü + 2 içe aktarma alt süreci × 512 MiB + 512 MiB ana süreç payı = `MemoryMax=3584M`; `MemoryHigh=3G`; `TasksMax=96` [V, K4'te `pids.peak` ile doğrulanır]. İki örnek toplamı: `MemoryMax` 7 GiB, `MemoryHigh` 6 GiB. #448 öncesi 512 MiB çözücü tavanıyla 2560M / 5 GiB idi; ölçülen çözücü RSS tepesi ≤ 496 MiB'dir, formül `RLIMIT_AS`'ı en kötü durum alır.
- **Eşzamanlılık örnek başınadır:** `QIT_HTTP_SOLVER_MAX_ACTIVE=2`, toplam 4. Küresel koordinatör yoktur; bir örnek doluyken diğeri boş olabilir. Dolu örnekte çözüm isteği bağlantı açıkken sırada bekler (#408: örnek başına en çok `QIT_HTTP_SOLVER_QUEUE_MAX=5` bekleyen, en çok `QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS=60` s; uygulama tavanı 75 s). Sıra doluysa veya bekleme dolarsa kullanıcı `503 solver_busy` alır (`details.reason`: `queue_full` / `queue_timeout`). `503` başka örneğe aktarılmaz (kullanıcı oturumunu kaybederdi). Kimlik modunda kullanıcı başına aynı anda bir çözüm çalışır veya bekler; ikincisi `409 solve_in_progress` alır. Kuyruk süreç içindedir: örnek çökerse sıradaki istekler kaybolur (oturum kaybı kabulüyle aynı). nginx `proxy_read_timeout 120s`, en uzun bekleme + çözücü sert tavanını (75 + 40 s, #412) kapsar; bekleme veya çözüm tavanı artırılırsa nginx de artırılmalıdır. Olay günlüğündeki `solve` satırı `queue_outcome` ve `queue_wait_ms` taşır; `/ready` gövdesindeki `queue_full: true` sıranın da dolu olduğunu gösterir.
- **Canlı sıra numarası (#467):** Web arayüzü her çözüm isteğine rastgele bir `X-QIT-Queue-Token` ekler ve istek sürerken `GET /v1/solver/queue/{jeton}` ile kuyruktaki yeri sorar (ilk yoklama 1 s sonra, sonra 1,5 s arayla); yalnız gerçekten sıradayken ekranın altında "Çözücü dolu: sıranız n" göstergesi (`aria-live="polite"`) açılır. Sıra **örnek başınadır**: nginx `hash $remote_user consistent` yoklamayı çözüm isteğiyle aynı örneğe yönlendirir; yönlendirme yöntemi değişirse yoklama diğer örneğe düşüp 404 alabilir (çözüm etkilenmez, gösterge açılmaz). Kimlik modunda kullanıcı yalnız kendi jetonunu görür; başkasının, bilinmeyen ve biten jeton aynı 404 `queue_token_not_found` yanıtını alır. Yanıt yalnız önündeki bekleyen sayısını verir; tahmini bekleme süresi gösterilmez. Kuyruk davranışı ve tavanlar (`DEC-0035`) değişmedi.
- **Yapışkan yönlendirme:** Nginx `hash $remote_user consistent` her Basic Auth kullanıcısını aynı örneğe bağlar. v2 oturum deposu ve çerez imza anahtarı örnek başına olduğu için kullanıcının her isteği aynı örneğe gitmelidir.

#### 5.2.3 Bir Örneğin Düşmesi (RTO ≤ 30 sn)
Sahip kararı: süreç arızasında RTO ≤ 30 sn; çöken örnekteki açık oturumların kaybı kabul edilir. Makine ve Nginx arızası kapsam dışıdır (tek makine).

1. Örnek çöker (ör. `kill -9`, OOM ile ana sürecin ölmesi). O anda çöken örnekte süren istekler `502` ile biter; bunlar yeniden denenmez (çözüm iki kez çalıştırılmaz).
2. Çöken örneğin kullanıcısının bir sonraki isteği Nginx'te bağlantı hatası alır (`proxy_next_upstream error timeout`); Nginx isteği **aynı istek içinde** diğer örneğe iletir ve çöken örneği `fail_timeout=10s` boyunca devre dışı bırakır (`max_fails=1`). Bağlantı kurulamadığı için istek henüz iletilmemiştir; POST da güvenle aktarılır. Nginx tarafında kesinti ~0 sn'dir.
3. Aktarılan kullanıcının çerezi yeni örnekte geçersizdir: yeni oturum açılır, önceki önizleme/onay kayıtları kaybolur (kabul edilen kayıp).
4. systemd çöken örneği `RestartSec=5s` sonra yeniden başlatır. `fail_timeout` dolunca Nginx örneği tek istekle yeniden dener; örnek ayaktaysa o örneğe bağlı kullanıcılar **geri döner** ve diğer örnekte açtıkları oturumlar da kaybolur. Geri dönüş pasiftir; elle bir işlem gerekmez.
5. Örnek askıda kalırsa (süreç canlı ama yanıt yok) Nginx bunu ancak `proxy_read_timeout 120s` sonunda fark eder; bu durumda RTO hedefi karşılanmaz. Dakikalık sağlık denetimi (Bölüm 11) askıdaki örneği `/health` 3 ardışık zaman aşımıyla (~3 dk) alarmlar; nginx yönlendirmesini değiştirmez (elle müdahale: o örneği yeniden başlatın).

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
sudo install -o root -g root -m 0644 /opt/qit/current/deploy/pilot/logrotate-qit-nginx /etc/logrotate.d/qit-nginx

sudo cp /opt/qit/current/deploy/pilot/nginx-qit-pilot.conf /etc/nginx/sites-available/qit-pilot.conf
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
> 5. Sürüm geri dönüşü (rollback, Bölüm 9.2) prosedürünün tatbikatı (K4 protokolü §13).
> 6. Sağlık denetimi zamanlayıcısının etkin olduğu ve deneme alarmının alarm kanalına ulaştığı (Bölüm 11).
> 7. WireGuard dışından TCP 22, 443 ve 8000'in kapalı, nginx'in yalnız tünel adresinde dinlediği (Bölüm 13.5–13.6).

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
- Açılış ([KARAR-1], Bölüm 13.3'teki adımlardan sonra) kayda tünel adresi, onaylayan ve bildirim sürümüyle yazılır: `sudo qit-account record open <ad> --by <yönetici> --wg-addr 10.80.0.<N> --approved-by <onaylayan> --notice <sürüm> [--ref <issue/talep>]`. Kayıt hesap kapandıktan sonra 2 yıl saklanır ve üç ayda bir gözden geçirilir (`record review`).
- İptal; tarih, iptal eden ve kullanıcı adıyla hesap yaşam döngüsü kaydına yazılır: `sudo qit-account record revoke pilot_user3 --by <yönetici> [--ref <issue/talep>]`.
- Parola sızıntısı şüphesinde aynı prosedür uygulanır ve kişiye yeni adla yeni hesap açılır.

### 7.1 Askıya Alma (geri dönüşlü, K2 #366)

Askı, adı ve htpasswd satırını korur; kullanıcı nginx'te kimliklenir ama uygulama tüm `/v1` isteklerini **çözücüye ve kuyruğa ulaşmadan** `403 ACCOUNT_SUSPENDED` ile reddeder. Servis yeniden başlatılmaz.

```bash
sudo qit-account suspend pilot_user3 --by <sahip> --ref '#366'   # askıya al (+ WireGuard eşi kaldırılır)
sudo qit-account list                                            # askıdakiler
sudo qit-account resume pilot_user3 --by <sahip>                 # askıyı kaldır (+ aynı eş geri eklenir)
```

**Politika ([KARAR-2], sahip kararı 7 Aralık 2026, #366 yorumu 7490429604):** askıyı **yalnız proje sahibi** koyar (`--by` sahibin yönetici adıdır). Gerekçeler: ihlal şüphesi, cihaz kaybı, sözleşme veya ödeme sorunu (gerekçe metni kayda yazılmaz; `--ref` ile issue/talep kimliği verilir). **Azami süre 30 gündür;** sonunda hesap ya yeniden açılır (`resume`) ya iptal edilir (Bölüm 7). Süre takibi elle yapılır: `grep '"action":"suspend"' /var/lib/qit-admin/account_lifecycle.jsonl`.

- Araç `/etc/qit/suspended_users` dosyasını atomik olarak (geçici dosya + `mv`) değiştirir ve olayı yaşam döngüsü kaydına yazar; dosyayı elle düzenlemeyin.
- Her örnek listeyi bir sonraki `/v1` isteğinde okur. Listeye giren kullanıcının o örnekteki bellek kayıtları o anda silinir; hiç istek almayan örnekte kayıtlar en geç 1800 sn'de düşer (kimse erişemez).
- Askı kaldırılınca kullanıcı boş bir oturumla başlar; eski kayıtlar geri gelmez.
- **WireGuard ([KARAR-4], sahip kararı 7 Aralık 2026, #366 yorumu 7490429604):** `suspend`, kullanıcının `[Peer]` bloğunu (`# kullanıcı: <ad>` yorumlu blok, Bölüm 13.3) `/etc/wireguard/wg0.conf`'tan `/etc/wireguard/qit-suspended/<ad>.peer` (0600) dosyasına taşır ve `wg syncconf` ile canlı arayüze uygular; tünel ilk pakette kapanır, diğer kullanıcılar etkilenmez. `resume` aynı bloğu (aynı genel anahtar ve tünel adresi) geri ekler ve uygular. Uygulama başarısız olursa araç `wg0.conf`'u eski hâline koyar ve askıyı uygulamaz. Blok bulunamazsa veya birden çoksa araç durur. WireGuard'sız kurulumda (yerel profil) `--no-wg` verilir; kayda `"wg_peer":"skipped"` yazılır. Sunucuda koşulmadı.
- Askı listesi `qit-release` yapılandırma geçmişine bilerek alınmaz: eski bir kopyayı geri yüklemek askıyı kaldırırdı.
- Olay günlüğünde reddedilen istek `account_rejected` olayıdır (yalnız `user_hash`).

### 7.2 Çıkış

`POST /v1/business/production/logout` bu tarayıcı oturumunun sunucu kaydını ve `qit_production_v2` çerezini siler; kullanıcının başka tarayıcıdaki oturumu etkilenmez. nginx Basic Auth kimliği tarayıcıda kalır: sonraki istek yeniden kimliklenir ve boş bir oturum alır. **Arayüzde sağ üstte "Çıkış" düğmesi vardır** ([KARAR-3], sahip kararı 7 Aralık 2026, #366 yorumu 7490429604); alt bilgi, tarayıcının giriş bilgisini bellekte tuttuğunu ve tam çıkış için tarayıcının kapatılması gerektiğini yazar.

### 7.3 Kişisel veri talebi ve karma anahtarı rotasyonu

Erişim/silme/itiraz talebi adımları ve `QIT_LOG_HASH_KEY` rotasyonu `docs/reports/K2_ACCOUNT_LIFECYCLE.md` §7.1 ve §7.2'dedir (öneri; sahip onayı `[KARAR-5]` bekliyor). Günlük satırı tek tek silinmez; saklama süresi (30 gün) dolunca düşer.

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
- Erişim günlüğü yapılandırması gözden geçirildi (K3 #364): `*.log` deseni isteğe bağlı K4 ölçüm günlüğünü (`qit_k4_access.log`, Bölüm 8.6) de kapsar; ek kural gerekmez.

### 8.4 journald Kalıcılık ve Saklama (K3 #364, tasarım 4)
`deploy/pilot/journald-qit.conf`, journald'yi kalıcı (`Storage=persistent`) yapar ve saklamayı açıkça sınırlar. Saklama **30 gündür** (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 2: journald ve nginx günlükleri 30 gün; kullanıcı adı uygulama günlüğünde karma `user_hash` olarak yer alır): `MaxRetentionSec=30day`. Disk tavanı `SystemMaxUse=1G` ve `SystemKeepFree=2G` öneridir. journald makine genelidir; ayar sunucudaki tüm birimleri etkiler.

```bash
sudo install -d -m 0755 /etc/systemd/journald.conf.d
sudo install -o root -g root -m 0644 /opt/qit/current/deploy/pilot/journald-qit.conf /etc/systemd/journald.conf.d/qit.conf
sudo systemctl restart systemd-journald
sudo journalctl --disk-usage
```

Uygulama olay günlüğü (PR #398) çözüm başına bir JSON satırı yazar; kullanıcı adı yerine karması (`user_hash`) bulunur. nginx satırındaki `rid=` ile olaydaki `request_id` aynı kimliktir:

```bash
sudo journalctl -u 'qit-pilot@*.service' --since '-1h' -o cat | grep '"event": *"solve"'
sudo journalctl -u 'qit-pilot@*.service' -o cat | grep '<rid değeri>'
```

### 8.5 Merkezi Günlük İletimi (kurulmaz)
**Karar (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 2): merkezi günlük yok.** Günlükler yalnız sunucuda kalır ve 30 gün saklanır (Bölüm 8.3, 8.4). Aşağıdaki iki örnek yalnız ileride ayrı bir kararla gerekirse diye depoda durur; `.example` uzantılıdır, kendiliğinden etkin olmaz ve **kurulmaz**:

| Dosya | Yol | Kapsam | Hedef kapalıyken |
|---|---|---|---|
| `rsyslog-qit-forward.conf.example` | `rsyslog` + `omfwd` TLS (`gtls`, `x509/name`), port 6514 | Yalnız `qit-*` tanımlayıcıları ve nginx QIT günlükleri (`imfile`) | Disk destekli kuyruk biriktirir, hedef dönünce yetişir |
| `journal-upload-qit.conf.example` | `systemd-journal-upload` HTTPS | Tüm journal (süzgeç yok); nginx dosya günlükleri iletilmez | Son imleci saklar, kaldığı yerden yetişir |

Etkinleştirme adımları dosyaların başlığındadır. nginx satırları Basic Auth kullanıcı adını ve istemci IP'sini açık taşır; hedefin saklama ve erişim politikası buna uygun olmalıdır.

### 8.6 K4 Ölçüm Günlüğü (isteğe bağlı, varsayılan kapalı)
K4 protokolü §6'nın istediği JSON biçimi (`qit_k4`: `time`, `remote_user`, `status`, `request_time`, `upstream_response_time`, `upstream_status`, `request_uri`, `request_id`; `escape=json`) nginx şablonunda tanımlıdır, ama günlük yalnız parça kurulunca yazılır. nginx'in kendi ürettiği `429`'da `upstream_status` boştur; K4 S3 bu ayrımı kullanır. Mevcut `qit_pilot` günlüğü değişmez.

```bash
sudo install -d -o root -g root -m 0755 /etc/nginx/snippets
sudo install -o root -g root -m 0644 /opt/qit/current/deploy/pilot/nginx-qit-k4-log.conf /etc/nginx/snippets/qit-pilot-k4-log.conf
sudo nginx -t && sudo systemctl reload nginx
# Kapatmak: sudo rm /etc/nginx/snippets/qit-pilot-k4-log.conf && sudo nginx -t && sudo systemctl reload nginx
```

---

## 9. Sürüm Geçişi, Geri Dönüş (Rollback) ve Kaldırma (K3 #364, tasarım 5)

Sürüm düzeni ve `qit-release` aracı Bölüm 3'tedir. Her komut önce `--dry-run` ile denenir. Ölçüm eşikleri (karar anından `/ready` 200'e ≤ 5 dk, 1 sn yoklamayla kesinti ≤ 30 sn, nginx geri yüklemesinde hata 0) K4 protokolü §13'tedir. **Sahip kararı (#364 yorumu 7490428753, 7 Aralık 2026):** en uzun kesinti ≤ 30 sn, karardan kalıcı `/ready` 200'e ≤ 5 dk; sürüm geçişinde açık oturum kaybı kabul edilir; bakım penceresi duyurusu yapılmaz; iki örnekte geçiş sırayla yapılır.

**Oturum etkisi:** örnekler sırayla yeniden başlatıldığı için hizmet kesilmez (biri yeniden başlarken diğeri yanıt verir), ama her iki örnekteki bellek içi oturumlar (açık önizleme/onaylar) kaybolur. Kullanıcı `409 APPROVAL_NOT_FOUND` veya yeni oturum görür ve dosyasını yeniden yükler. Bu yüzden sürüm geçişi duyurulu bir bakım aralığında yapılır.

### 9.1 Yeni Sürüme Geçiş (N → N+1)

```bash
sudo qit-release install --source /var/tmp/qit-src-<sha12> --sha <N+1 SHA>   # Bölüm 3.2
sudo qit-release activate <N+1 sürümü> --dry-run
sudo qit-release activate <N+1 sürümü>
```

`activate` sırasıyla: `/etc/qit/history/<UTC>/` altına yapılandırma kopyası alır; `current`'ı atomik olarak N+1'e, `previous`'ı N'ye çevirir; `qit-pilot@a`'yı yeniden başlatıp `/ready` 200 bekler (`QIT_READY_TIMEOUT`, varsayılan 90 sn); sonra aynısını `qit-pilot@b` için yapar. `a` hazır olmazsa **durur**: `b` yeniden başlatılmaz ve N sürümünde tüm kullanıcılara hizmet vermeye devam eder (birim, bağlantıyı yalnız başlarken çözer). Bu durumda Bölüm 9.2 uygulanır.

Geçişten sonra (ve her rollback'ten sonra) doğrulama:

```bash
sudo qit-release status                         # current, previous, RELEASE, iki örneğin /ready kodu
# Duman çözümü: her örneğe doğrudan Unix soketinden (kimlik başlığına yalnız soketten güvenilir)
P=/opt/qit/current/examples/resource_allocation_sample.json
printf '{"problem": %s, "solver": "exact_reference", "include_evidence": true}' "$(sudo cat "$P")" > /tmp/qit-smoke.json
for i in a b; do
  sudo curl -s --unix-socket /run/qit/$i/qit.sock -H 'Host: localhost' -H 'X-QIT-User: qit-smoke' \
       -H 'Content-Type: application/json' --data @/tmp/qit-smoke.json http://localhost/v1/solve \
    | grep -o '"validation_status": *"[A-Z_]*"'      # beklenen: "VALID" (iki satır)
done
rm -f /tmp/qit-smoke.json
```

### 9.2 Geri Dönüş (Rollback: N+1 → N)
Karar anı (bozuk sürüm, başarısız duman çözümü veya alarm) kayda geçer; ardından:

```bash
sudo qit-release rollback --dry-run       # hedef: /opt/qit/previous (veya: rollback <sürüm>)
sudo qit-release rollback
sudo qit-release status
```

`rollback`, `activate` ile aynı yolu izler: yapılandırma kopyası, `current` → N, `previous` → N+1 (yeniden `rollback` iki sürüm arasında gidip gelir), `a` sonra `b` sıralı yeniden başlatma ve `/ready` 200 beklemesi. Her yeniden başlatmadan önce `systemctl reset-failed` çalışır: bozuk N+1 sürümünde çökme döngüsü sınırına takılıp `failed` olan örnek, sayaç sıfırlanmadan elle de başlatılamazdı. venv yeniden kurulmaz; N'nin kendi dizinindeki venv kullanılır. Dönüş sonrası denetimler (K4 §13 PASS kalemleri):

```bash
sudo grep -E '^(git_sha|pip_freeze_sha256)=' /opt/qit/current/RELEASE        # N'nin değerleri
sudo sha256sum /opt/qit/current/pip-freeze.txt                               # pip_freeze_sha256 ile aynı
pgrep -af '/opt/qit/releases/<N+1 sürümü>/' || echo "N+1 süreci yok (beklenen)"
sudo journalctl -t qit-alert -t qit-healthcheck --since '-15min' --no-pager  # alarmlar tetiklenip "düzeldi" ile sustu mu
```

Ardından Bölüm 9.1'deki duman çözümü koşulur. Kaybolan oturum sayısı ve kullanıcılara gösterilen ileti prova kaydına yazılır.

### 9.3 Yapılandırma Geri Dönüşü (nginx, ortam, birimler)
Her `activate`/`rollback`/`restore-config` öncesinde `/etc/qit/history/<UTC>/` altına `pilot.env`, `alert.env`, `healthcheck.env`, birimler ve drop-in'leri, nginx sitesi ve K4 parçası, logrotate ve journald drop-in'i kopyalanır (`MANIFEST` SHA-256, `REASON` gerekçe). Elle kopya: `sudo qit-release snapshot-config --reason "nginx değişikliği öncesi"`.

```bash
sudo ls /etc/qit/history/ && sudo cat /etc/qit/history/<kayıt>/REASON
sudo qit-release restore-config <kayıt> --dry-run
sudo qit-release restore-config <kayıt>
```

`restore-config` önce o anki yapılandırmanın kopyasını alır (geri yükleme de geri alınabilir), `MANIFEST` bütünlüğünü denetler, kayıtta olmayan yönetilen dosyaları (ör. sonradan eklenen K4 parçası veya `MemoryMax` drop-in'i) kaldırır, birim değiştiyse `daemon-reload` yapar, nginx dosyası değiştiyse `nginx -t` başarılıysa kesintisiz `reload` yapar; `nginx -t` başarısızsa yeniden yüklemez ve çalışan nginx eski yapılandırmayla kalır. `pilot.env` veya birim değiştiyse örnekler `sudo qit-release restart` ile sırayla yeniden başlatılır.

**Bilerek kapsam dışı:** `/etc/nginx/qit_pilot.htpasswd` geri yüklenmez (eski dosya iptal edilmiş kullanıcıları geri getirirdi, Bölüm 7); TLS özel anahtarı kopyalanmaz (Bölüm 12).

### 9.4 Servisin Kaldırılması (pilot sonu)

Pilot tamamlandığında aşağıdaki sıra takip edilir:

```bash
# 1. Sağlık denetimini ve iki QIT örneğini durdur, devre dışı bırak
sudo systemctl disable --now qit-healthcheck.timer
sudo systemctl disable --now qit-pilot@a.service qit-pilot@b.service

# 2. systemd birimlerini kaldır
sudo rm /etc/systemd/system/qit-pilot@.service /etc/systemd/system/qit-alert@.service \
        /etc/systemd/system/qit-healthcheck.service /etc/systemd/system/qit-healthcheck.timer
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

# 7. İşletim araçlarını ve QIT journald/logrotate ayarlarını kaldır
sudo rm -f /usr/local/sbin/qit-release /usr/local/lib/qit/qit-alert.sh /usr/local/lib/qit/qit-healthcheck.sh \
  /usr/local/lib/qit/qit-alert-mail.sh
sudo rmdir /usr/local/lib/qit
sudo rm -f /etc/systemd/journald.conf.d/qit.conf /etc/nginx/snippets/qit-pilot-k4-log.conf
```

Sürüm dizinleri, yapılandırma geçmişi (`/etc/qit/history`) ve servis kullanıcısı Bölüm 10'da temizlenir.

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

---

## 11. Alarm ve Sağlık Denetimi (K3 #364, tasarım 3)

### 11.1 Bileşenler

| Dosya | Kurulum yeri | Görev |
|---|---|---|
| `qit-alert.sh` | `/usr/local/lib/qit/qit-alert.sh` | Alarmı her zaman journal'a yazar (`qit-alert`); tanımlıysa alarm kanalına iletir |
| `qit-alert@.service` | `/etc/systemd/system/` | `qit-pilot@a/b` veya sağlık denetimi `failed` olunca `OnFailure=` ile çalışır |
| `qit-healthcheck.sh` | `/usr/local/lib/qit/qit-healthcheck.sh` | Dakikalık denetim (aşağıdaki tablo) |
| `qit-healthcheck.service` / `.timer` | `/etc/systemd/system/` | Açılıştan 2 dk sonra, sonra her dakika; geçici kullanıcı (`DynamicUser`), ek gruplar `www-data` (soket) ve `adm` (nginx günlüğü) |
| `qit-alert-mail.sh` | `/usr/local/lib/qit/qit-alert-mail.sh` | E-posta kanalı (`QIT_ALERT_COMMAND`, Bölüm 11.3) |
| `alert.env.example` | `/etc/qit/alert.env` (0600 root) | Alarm kanalı (e-posta alıcısı, SMTP parolası) |
| `healthcheck.env.example` | `/etc/qit/healthcheck.env` (0644 root, isteğe bağlı) | Eşikler |

Betikler sürüm dizininde değil `/usr/local/lib/qit` altındadır: bozuk bir sürüm alarm ve rollback araçlarını bozmaz.

```bash
sudo install -o root -g root -m 0755 -t /usr/local/lib/qit \
     /opt/qit/current/deploy/pilot/qit-alert.sh /opt/qit/current/deploy/pilot/qit-healthcheck.sh \
     /opt/qit/current/deploy/pilot/qit-alert-mail.sh
sudo install -o root -g root -m 0600 /opt/qit/current/deploy/pilot/alert.env.example /etc/qit/alert.env
sudo install -o root -g root -m 0644 /opt/qit/current/deploy/pilot/healthcheck.env.example /etc/qit/healthcheck.env
# Birimler Bölüm 5.2'de kopyalandı
sudo systemctl daemon-reload
sudo systemctl enable --now qit-healthcheck.timer
systemctl list-timers qit-healthcheck.timer

# Deneme alarmı (gerçek bir birimi etkilemez; örnek adı yalnız iletide görünür)
sudo systemctl start qit-alert@deneme.service
sudo journalctl -t qit-alert -n 5 --no-pager
```

### 11.2 Denetimler ve Eşikler
Eşiklerin hepsi **öneridir** (#364 tasarımı, PR #398 varsayımları) ve K4 provasında doğrulanır; `/etc/qit/healthcheck.env` ile değiştirilir.

| Denetim | Kaynak | Alarm (önem) | Değişken (öneri) |
|---|---|---|---|
| Canlılık, iki örnek | `curl --unix-socket /run/qit/{a,b}/qit.sock /health` | Ardışık hata → critical (askıdaki örnek ~3 dk) | `QIT_HC_HEALTH_FAILS=3`, `QIT_HC_HTTP_TIMEOUT=5` |
| Hazırlık | `/ready` | 503/`not_ready` → critical; `degraded` → warning | — |
| Doygunluk | `/ready` `saturated: true` | Üst üste N dakika → warning | `QIT_HC_SATURATED_MINUTES=10` |
| LLM sağlayıcısı | `/ready` `llm: "degraded"` | warning (çözümleri etkilemez; `disabled` alarm değildir) | — |
| Küme: kesinti | İki örneğin `/health` ve `/ready` sonucu | Hiçbiri hizmet vermiyor → critical (`ha.down`, hemen) | — |
| Küme: yedeklilik | Aynı | Bir kısmı N dakika üst üste hizmet vermiyor → warning (`ha.partial`) | `QIT_HC_HA_PARTIAL_MINUTES=2` |
| Birim durumu | `systemctl show` `ActiveState` | `failed` → critical (ayrıca `OnFailure=`) | — |
| Kendiliğinden düzelen çökme | `NRestarts` | Her artışta warning | — |
| cgroup OOM | `memory.events` `oom_kill` | Her artışta critical | — |
| Bellek | `memory.current / memory.max` | Eşik ve üstü → warning | `QIT_HC_MEMORY_PCT=80` |
| nginx | `systemctl is-active nginx` | Etkin değil → critical | `QIT_HC_CHECK_NGINX=1` |
| WireGuard (#409) | `/sys/class/net/<arayüz>/flags` `IFF_UP` | Arayüz yok veya kapalı → critical (`wireguard`) | `QIT_HC_WG_INTERFACE=wg0` (boş: denetlenmez) |
| 5xx | Erişim günlüğü, son denetimden beri yeni satırlar | Eşik ve üstü → warning | `QIT_HC_5XX_MAX=5` |
| 401 (kaba kuvvet) | Aynı | Eşik ve üstü → warning | `QIT_HC_401_MAX=20` |
| Disk | `df -P` | Boş alan eşiğin altında → warning | `QIT_HC_DISK_MIN_FREE_PCT=10`, `QIT_HC_DISK_PATHS` |
| Sertifika | `openssl x509 -checkend` | Bitişe eşikten az kaldı veya okunamıyor → warning | `QIT_HC_CERT_MIN_DAYS=14`, `QIT_HC_CERT` |

Durum alarmları yalnız durum değişince iletilir (bir kez "alarm", düzelince bir kez "düzeldi"); her dakika yinelenmez. Sayaçlar (`NRestarts`, `oom_kill`) her artışta bir kez iletilir. Durum `/var/lib/qit-healthcheck/state` dosyasındadır; silinirse sayaçlar yeniden başlar ve açık alarmlar bir kez daha iletilebilir.

### 11.3 Alarm Kanalı: e-posta
**Karar (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 1):** alarm kanalı **e-postadır**; mesai dışında da gönderilir, anında müdahale beklentisi yoktur. Kanal `deploy/pilot/qit-alert-mail.sh`'tır (`QIT_ALERT_COMMAND`); e-postayı yerel `sendmail` arayüzüyle verir. Ubuntu 24.04'te bu arayüz `msmtp-mta` paketidir. Alarm birimleri geçici kullanıcıyla (`DynamicUser=yes`) çalıştığı için `/etc/msmtprc` **sır içermez** ve herkesçe okunur (0644); SMTP parolası yalnız `/etc/qit/alert.env` (0600 root; systemd onu root olarak okuyup ortam değişkeni verir) içindeki `QIT_SMTP_PASSWORD`'dadır ve `passwordeval` ile okunur. Hiçbiri depoya girmez. Sunucuda koşulmadı.

```bash
sudo apt install msmtp-mta
sudoedit /etc/msmtprc        # 0644 root; parola YAZILMAZ:
#   defaults
#   tls on
#   tls_trust_file /etc/ssl/certs/ca-certificates.crt
#   account qit
#   host <SMTP sunucusu>
#   port 587
#   auth on
#   user <SMTP kullanıcısı>
#   passwordeval "printenv QIT_SMTP_PASSWORD"
#   from qit-alert@<alan adı>
#   account default : qit
sudo install -o root -g root -m 0755 /opt/qit/current/deploy/pilot/qit-alert-mail.sh /usr/local/lib/qit/qit-alert-mail.sh
sudoedit /etc/qit/alert.env  # QIT_ALERT_MAIL_TO=<alıcı>, QIT_SMTP_PASSWORD=<parola>
# Deneme iletisi, alarm biriminin ortamıyla (journal'da "QIT ALARM [info] ... kanal.deneme" ve e-posta beklenir):
sudo systemd-run --wait --pipe -p DynamicUser=yes -p EnvironmentFile=/etc/qit/alert.env \
     /usr/local/lib/qit/qit-alert.sh info kanal.deneme "e-posta kanalı denemesi"
```

Alarm her durumda önce journal'a yazılır; e-posta gönderilemezse alarm journal'da kalır:

```bash
sudo journalctl -t qit-alert -t qit-healthcheck --since today --no-pager
sudo journalctl -t qit-alert -p warning --since today --no-pager   # yalnız alarmlar
```

Kanal sözleşmesi: `QIT_ALERT_COMMAND` (mutlak yollu program; argümanlar `<önem> <anahtar>`, ileti stdin'den; kabukla yorumlanmaz) veya `QIT_ALERT_WEBHOOK_URL` (yalnız `https://`; JSON gövde: `source`, `host`, `severity`, `key`, `message`, `time`). İletiler birim adı, denetim adı ve sayısal değer taşır; kullanıcı adı, IP, istek gövdesi veya sır taşımaz. Kanal başarısız olursa alarm journal'da kalır ve sağlık denetimi birimi `failed` olur.

**Süre bütçesi.** `QIT_ALERT_TIMEOUT` (15 sn) bir alarmın **tüm** kanalları için toplamdır (komut ve webhook bu süreyi paylaşır). Sağlık denetimi ayrıca toplam çalışmayı `QIT_HC_DEADLINE` (40 sn; birimin `TimeoutStartSec=50` değerinin altında) ile sınırlar: kalan süre 3 sn'nin altına inince sonraki alarmlar kanala gitmez, yalnız journal'a yazılır ve çıkış kodu 1 olur (`kanal teslimi atlanan: N` satırı). Böylece askıdaki bir kanal çalışmayı öldürüp durum dosyasının yazılmasını engelleyemez; atlanan alarmlar yalnız journal'da görünür ve kanala yeniden iletilmez. Bu süre e-posta kanalıyla K4 provasında yeniden ölçülmelidir.

### 11.4 `/ready`, iki örnek (HA) ve LLM
Her örnek kendi `/ready`'sini verir (süreç içi durum); nginx'e değil, örneğin Unix soketine sorulur: `curl --unix-socket /run/qit/a/qit.sock http://localhost/ready` (`b` için `/run/qit/b/qit.sock`). Gövde (kimliksiz alanlar): `status` (`ready`, `degraded`, `not_ready`), `saturated`, `checks` (`solver_config`, `solver_spawn`, `memory`, `disk`; kimlik modu `proxy` iken ayrıca `log_hash_key` ve, askı listesi tanımlıysa, `suspension_list`: boolean; biri `false` ise `not_ready`) ve `llm` (`disabled`, `ok`, `degraded`). `not_ready` HTTP 503'tür; diğerleri 200.

- **Yönlendirme.** nginx açık kaynak sürümünde etkin sağlık denetimi yoktur: `upstream` pasif çalışır (`max_fails=1 fail_timeout=10s`, `proxy_next_upstream error timeout`), yani yalnız bağlantı hatası ve zaman aşımında örneği atlar. `/ready`'nin `not_ready` (503) sonucu nginx yönlendirmesini **değiştirmez**; alarm ve elle müdahale içindir. Dış bir yük dengeleyici eklenirse `/ready` onun denetim hedefi olarak kullanılabilir (200 = trafik al; `degraded` hâlâ 200'dür, çıkarma ölçütü sahip kararıdır); bu **sahip kararı bekliyor** (HA modeli, #364 HA maddesi).
- **Küme alarmları.** Hizmet veren örnek = `/health` 200 ve `/ready` 200 ile `not_ready` değil (`degraded` ve `saturated` hizmet verir). Hiçbir örnek hizmet vermiyorsa `ha.down` (critical) hemen; bir kısmı vermiyorsa `QIT_HC_HA_PARTIAL_MINUTES` dakika sonra `ha.partial` (warning: hizmet sürer, kalan örnek tüm yükü taşır). Sıralı sürüm geçişinde (Bölüm 9.1) örnek başına yeniden başlatma bu eşiğin altında kalır; geçiş uzarsa uyarı beklenen davranıştır. Örnek alarmları (`health.*`, `ready.*`, `unit.*`) ayrıca sürer.
- **LLM (isteğe bağlı bağımlılık).** `llm` alanı `status` ve `checks`'i **etkilemez**: sağlayıcı kapalı, yapılandırılmamış veya hatalıyken çözümler (`/v1/solve*`) ve `/ready` sonucu aynı kalır. `disabled`: sunucuda kullanılabilir sağlayıcı yok (anahtar, `anthropic` paketi, `QIT_LLM_PROVIDER` izin listesi); LLM kullanılmıyorsa beklenen durumdur. `ok`: sağlayıcı var. `degraded`: son 5 dakikada en az 5 `/v1/interpret` LLM çağrısında hata oranı ≥ %50 (hata = `PROVIDER_FAILURE` veya `INVALID_PROVIDER_OUTPUT`; doğrulamanın reddettiği öneri ve kullanıcı girdisi hatası sayılmaz). `/ready` sağlayıcıya **çağrı yapmaz** (maliyet, kota ve veri çıkışı yok); durum yalnız gerçek çağrıların sonucundan türetilir, örnek başınadır ve yeniden başlatmada sıfırlanır. Ayrıntı olay günlüğündedir: `journalctl -u 'qit-pilot@*' | grep '"event":"interpret"'` (`provider`, `outcome`, `status`, `duration_ms`, `active`, `max_active`, `user_hash`; metin, veri ve hata iletisi yok). Kota hatası ile genel sağlayıcı hatası şu an ayrışmaz (ikisi de `provider_failure`); kota alarmı ayrımı sağlayıcı katmanında hata sınıfı gerektirir.

### 11.5 Sınırlar
- **Karar (sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 6): `/health` ve `/ready` yalnız sunucu içinden denetlenir; kimliksiz dış erişim yoktur.** Denetim zamanlayıcısı örneklerin Unix soketine sorar; dış izleme sistemi bağlanmaz. nginx'te iki uç nokta, diğer bütün yollar gibi Basic Auth ve WireGuard tüneli arkasındadır; kimliksiz istek 401 alır. (K4 S1'in `/health` p95 ölçümü kimlikli istemciyle tünelden yapılır.)
- Zamanlayıcının kendisi durursa alarm üretilmez; `systemctl list-timers qit-healthcheck.timer` operasyon kontrol listesine girer.
- Alarm nginx yönlendirmesini değiştirmez; askıdaki örnek elle yeniden başlatılır.
- Kabul provaları (#364 kabul ölçütü; K4'te veya ondan önce sunucuda): `kill -9` → yeniden başlatma; 6 ardışık çöküş → `failed` ve `qit-alert@`; düşük `MemoryMax` ile cgroup OOM → `oom_kill` alarmı; `kill -STOP` → 3 dk içinde alarm; kısa ömürlü sertifika; disk eşiği. Bu provalar **koşulmadı**.

---

## 12. Yedek Listesi (K3 #364, tasarım 6)

Pilotta kalıcı uygulama verisi yoktur: v2 oturumları ve onaylar bellektedir ve yeniden başlatmada kaybolur. Yedek, makineyi aynı yapılandırmayla yeniden kurmaya yetecek dosyaları kapsar.

| Dosya | Not |
|---|---|
| `/etc/qit/pilot.env` | Sır içerebilir (ör. LLM sağlayıcı anahtarı); yedek şifreli tutulur. Anahtar ayrı sır yönetimindeyse yedekte yer almaz, oradan alınır |
| `/etc/qit/alert.env`, `/etc/qit/healthcheck.env` | Webhook adresi sır sayılır |
| `/etc/systemd/system/qit-pilot@.service`, `qit-pilot@.service.d/`, `qit-alert@.service`, `qit-healthcheck.service`, `qit-healthcheck.timer` | Drop-in'ler dahil |
| `/etc/nginx/sites-available/qit-pilot.conf`, `/etc/nginx/snippets/qit-pilot-k4-log.conf` (varsa) | |
| `/etc/wireguard/wg0.conf`, `/etc/nftables.conf`, `/etc/nftables.d/qit-wireguard.conf`, `/etc/systemd/system/nginx.service.d/qit-wireguard.conf` | #409, Bölüm 13. `wg0.conf` kullanıcı adı ↔ tünel adresi eşlemesi (kişisel veri) ve kullanıcı genel anahtarlarını içerir; şifreli yedek. Geri yüklemede iptal edilen eşlerin dosyada olmadığı denetlenir |
| `/etc/wireguard/server.key` | Sunucu WireGuard özel anahtarı: **yalnız şifreli yedekte**, aşağıdaki düz arşive girmez |
| `/etc/nginx/qit_pilot.htpasswd` | bcrypt karmaları; şifreli yedek. Geri yüklemede iptal edilen kullanıcıların (Bölüm 7) dosyada olmadığı denetlenir |
| `/etc/ssl/certs/qit-pilot.crt` | Sertifika (QIT CA imzalı, 1 yıl; sahip kararı 7 Aralık 2026, #364 yorumu 7490428753, soru 5). Sunucu özel anahtarı `/etc/ssl/private/qit-pilot.key` ve QIT CA özel anahtarı (`qit-ca.key`, yönetici makinesinde) **yalnız şifreli yedeğe** (`QIT-secure-backups`) girer, düz arşive girmez |
| `/etc/logrotate.d/qit-nginx`, `/etc/systemd/journald.conf.d/qit.conf`, etkinse `/etc/rsyslog.d/60-qit-forward.conf` veya `/etc/systemd/journal-upload.conf.d/qit.conf` | |
| `/opt/qit/current/RELEASE`, `/opt/qit/current/pip-freeze.txt`, `/opt/qit/previous/RELEASE`, `/opt/qit/previous/pip-freeze.txt`, `/opt/qit/ACTIVATIONS` | Sürüm kimliği ve tam paket listesi; kilit (`requirements.lock`) sürüm dizinindedir ve SHA-256'sı `RELEASE` içindedir |
| `/etc/qit/history/` | Yapılandırma geçmişi |
| `/etc/qit/suspended_users` | Askı listesi (#366); `/etc/qit` arşiviyle gelir. Geri yüklemede güncel listeyle karşılaştırılır: eski liste askıdaki kullanıcıyı açabilir |
| `/var/lib/qit-admin/account_lifecycle.jsonl` | Hesap yaşam döngüsü kaydı (#366; kişisel veri: kullanıcı ve yönetici adları); şifreli yedek. Hesap kapandıktan sonra 2 yıl saklanır (`[KARAR-1]`, 7 Aralık 2026) |
| `/usr/local/sbin/qit-release`, `/usr/local/lib/qit/` | İşletim araçları (depodaki SHA'dan da yeniden kurulabilir) |

Yedeklenmeyenler: sürüm dizinleri ve venv'ler (SHA ve `pip-freeze.txt` ile yeniden kurulur: `pip-freeze.txt` kaynak dizine kopyalanıp `qit-release install --requirements pip-freeze.txt` ile aynı paketler kurulur), journald ve nginx günlükleri (saklama politikasına tabi; K4 ham günlükleri D14 kararına göre arşivlenir), `/run` altındaki soketler.

```bash
# Örnek: yedek arşivi (şifreleme kurum politikasına göre; ör. kurum yedek sistemi veya gpg)
sudo tar --ignore-failed-read -czf /root/qit-config-$(date -u +%Y%m%dT%H%M%SZ).tar.gz \
  /etc/qit /etc/systemd/system/qit-pilot@.service /etc/systemd/system/qit-pilot@.service.d \
  /etc/systemd/system/qit-alert@.service /etc/systemd/system/qit-healthcheck.service \
  /etc/systemd/system/qit-healthcheck.timer /etc/nginx/sites-available/qit-pilot.conf \
  /etc/nginx/snippets/qit-pilot-k4-log.conf /etc/nginx/qit_pilot.htpasswd /etc/ssl/certs/qit-pilot.crt \
  /etc/logrotate.d/qit-nginx /etc/systemd/journald.conf.d/qit.conf \
  /etc/wireguard/wg0.conf /etc/nftables.conf /etc/nftables.d/qit-wireguard.conf \
  /etc/systemd/system/nginx.service.d/qit-wireguard.conf \
  /opt/qit/current/RELEASE /opt/qit/current/pip-freeze.txt /opt/qit/ACTIVATIONS \
  /usr/local/sbin/qit-release /usr/local/sbin/qit-account /usr/local/lib/qit /var/lib/qit-admin
sudo chmod 600 /root/qit-config-*.tar.gz
```

Temiz makinede yedekten kurulum süresi K4'te isteğe bağlı olarak ölçülür (K4 protokolü §13); **koşulmadı**.

---

## 13. WireGuard ile Erişim (Kiralık Sunucu, #409)

**Karar (sahip, 6 Aralık 2026; #357 yorumu, seçenek A):** Üretim sunucusu kiralanır; kullanıcılar sunucuya **sunucunun kendisinde çalışan WireGuard** üzerinden bağlanır. Kurum VPN'i (B) ve doğrudan internet (C, #390) seçilmedi. SNAT yoktur: her kullanıcı kendi sabit tünel adresiyle gelir, nginx'in IP başına hız sınırı (5 r/sn, patlama 10) kullanıcı başına çalışır. İki bölgeli sınır (`nginx-rate-limit-two-zones.example.conf`) örnek olarak kalır.

> [!IMPORTANT]
> Bu bölümdeki komutlar **sunucuda koşulmadı**; şablonlar depoda yalnız statik testlerle (`tests/test_409_wireguard_access.py`) ve yerel `nginx -t` / `nft -c` sözdizimi denetimiyle doğrulandı. Tünel ağı `10.80.0.0/24`, sunucu tünel adresi `10.80.0.1` ve UDP `51820` **örnektir**; değiştirilirse wg0, nginx `listen`, nftables ve istemci dosyaları birlikte değişir.

### 13.1 Dosyalar

| Depo | Sunucu | İzin |
|---|---|---|
| `deploy/pilot/wireguard/wg0.conf.example` | `/etc/wireguard/wg0.conf` | `0600 root:root` |
| (üretilir, depoda yok) | `/etc/wireguard/server.key`, `/etc/wireguard/server.pub` | `0600` / `0644 root:root` |
| `deploy/pilot/nftables-qit-wireguard.conf` | `/etc/nftables.d/qit-wireguard.conf` (+ `/etc/nftables.conf` içinde `include`) | `0644 root:root` |
| `deploy/pilot/nginx-after-wireguard.conf` | `/etc/systemd/system/nginx.service.d/qit-wireguard.conf` | `0644 root:root` |
| `deploy/pilot/wireguard/qit-client.conf.example` | kullanıcının cihazı (kurulum: `docs/wireguard_client_setup_tr.md`) | — |

nginx şablonu (`nginx-qit-pilot.conf`) yalnız `10.80.0.1:80` ve `10.80.0.1:443` dinler; joker dinleme yoktur. wg0 yokken nginx başlayamaz; drop-in (`Requires=`/`After=wg-quick@wg0.service`) bunu açılış sırasına bağlar (fail-closed).

### 13.2 Sunucu Kurulumu

> [!IMPORTANT]
> **Kurulumdan ÖNCE:** sağlayıcının **web/seri konsoluna** giriş yapılır ve konsoldan root kabuğu alınabildiği denenir. Yönetim SSH'ı yalnız tünelden açık olacağı için (Bölüm 13.5) WireGuard veya güvenlik duvarı bozulursa **tek kurtarma yolu bu konsoldur**. Konsol çalışmıyorsa kuruluma başlanmaz. Konsol hesabında iki aşamalı doğrulama açık tutulur.

Ön koşul: kiralık sağlayıcının UDP 51820'ye izin verdiği doğrulanır.

```bash
sudo apt-get install wireguard-tools nftables
# Sunucu anahtar çifti (özel anahtar dosyada; wg0.conf'a yazılmaz)
sudo install -d -m 0700 /etc/wireguard
sudo sh -c 'umask 077; wg genkey > /etc/wireguard/server.key'
sudo sh -c 'wg pubkey < /etc/wireguard/server.key > /etc/wireguard/server.pub'
sudo install -m 0600 -o root -g root deploy/pilot/wireguard/wg0.conf.example /etc/wireguard/wg0.conf
sudo systemctl enable --now wg-quick@wg0
sudo wg show wg0            # listening port: 51820, peers: (henüz yok)
ip -brief address show wg0  # 10.80.0.1/24
```

`net.ipv4.ip_forward` **açılmaz** (sunucu yönlendirme yapmaz, kullanıcılar birbirine ulaşamaz).

### 13.3 Kullanıcı Anahtarı ve Tünel Adresi (açılış)

Her kullanıcı = bir WireGuard eşi + bir htpasswd satırı (Bölüm 4.2). İkisi aynı açılış işleminde yapılır ve hesap yaşam döngüsü kaydına birlikte yazılır (`docs/reports/K2_ACCOUNT_LIFECYCLE.md` §2).

**Anahtar dağıtım yolu (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184):** kullanıcı anahtar çiftini **kendi cihazında** üretir (resmî uygulama "Boş tünel ekle" ile kendisi üretir; Linux'ta `wg genkey`) ve yöneticiye **yalnız genel anahtarı** gönderir. Yönetici genel anahtarı eklemeden önce **telefonla** kullanıcıyla ilk ve son 6 karakterini karşılaştırır; uyuşmazsa eklemez. Özel anahtar hiçbir kanaldan geçmez; sunucuda veya yedekte kopyası olmaz. Yönetici kullanıcı adına anahtar üretmez, özel anahtar istemez ve QR/e-posta ile anahtar dağıtmaz.

```bash
# 1. Sıradaki boş adres seçilir (.10–.199; iptal edilen adres YENİDEN KULLANILMAZ)
# 2. Genel anahtar telefonla teyit edildikten sonra eş kalıcı dosyaya eklenir
#    (yorum satırı kullanıcı adı ↔ adres eşlemesidir; kişisel veri)
sudoedit /etc/wireguard/wg0.conf
#   [Peer]
#   # kullanıcı: <kullanici_adi> · açılış: <YYYY-AA-GG> · açan: <yonetici>
#   PublicKey = <kullanıcının ilettiği genel anahtar>
#   AllowedIPs = 10.80.0.<N>/32
# 3. Canlı arayüze kesintisiz uygula (diğer kullanıcıların tüneli düşmez)
sudo sh -c 'wg syncconf wg0 <(wg-quick strip wg0)'
sudo wg show wg0 allowed-ips
# Arayüz anahtarı korunmuş olmalı (wg0.conf'ta PrivateKey yok; syncconf yalnız eşleri eşitler). Sunucuda koşulmadı.
test "$(sudo wg show wg0 public-key)" = "$(cat /etc/wireguard/server.pub)" && echo 'sunucu anahtarı yerinde'
# 4. Kullanıcıya iletilenler: tünel adresi, sunucu genel anahtarı (/etc/wireguard/server.pub),
#    uç nokta <sunucu genel adresi>:51820, hosts satırı "10.80.0.1 pilot.example.internal",
#    QIT CA kök sertifikası (qit-ca.crt; cihaza BİR KEZ güvenilen kök olarak kurulur, SHA-256 parmak izi
#    telefonla teyit edilir; Bölüm 4.1) ve Basic Auth parolası (ayrı kanaldan, Bölüm 4.2)
```

### 13.4 İptal

İptal = WireGuard eşini kaldırma **ve** htpasswd'den silme (Bölüm 7). Önce eş kaldırılır: tünel kesilince kullanıcı sunucuya hiçbir yoldan ulaşamaz.

```bash
# 1. Eşi canlı arayüzden hemen kaldır (genel anahtar wg0.conf'taki blokta)
sudo wg set wg0 peer '<KULLANICI_GENEL_ANAHTARI>' remove
# 2. Bloğu kalıcı dosyadan sil (yeniden başlatmada geri gelmesin); adres boş bırakılır, yeniden verilmez
sudoedit /etc/wireguard/wg0.conf
sudo sh -c 'wg syncconf wg0 <(wg-quick strip wg0)'
sudo wg show wg0 peers | grep -c . # beklenen eş sayısı
# 3. htpasswd'den sil ve nginx'i yeniden yükle (Bölüm 7)
```

Etkisi: kaldırmadan sonraki ilk pakette tünel kapanır (iptal gecikmesi = komut süresi). Açık TCP bağlantıları da yanıt alamaz. Bellekteki oturumlar Bölüm 7'deki gibi en geç 1800 sn'de düşer. Cihaz kaybı veya anahtar sızıntısı şüphesinde aynı prosedür uygulanır; kişiye **yeni adres ve yeni anahtarla** yeni eş açılır.

### 13.5 Güvenlik Duvarı (nftables) ve Yönetim SSH'ının Tünele Taşınması

Dışarıya açık olan **yalnız UDP 51820** (WireGuard). Yönetim SSH'ı (TCP 22) yalnız `wg0` arayüzünden, tünel ağından ve sunucunun tünel adresine kabul edilir (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184). nginx 80/443 yalnız `wg0`'dan; 8000 ve diğer her port kapalı; `forward` zinciri drop.

> [!WARNING]
> **SSH kopma riski.** Kural yüklendiği anda sunucuya genel adresten **yeni** SSH bağlantısı kurulamaz (açık oturum `ct state established` ile sürer, ama koptuğunda geri gelmez). Bu yüzden adımlar aşağıdaki sırayla yapılır ve atlanmaz. Bir adım başarısızsa sonrakine geçilmez. Kurtarma: sağlayıcı konsolundan `nft delete table inet qit_filter` (Bölüm 13.2'de konsolun önceden doğrulandığı varsayılır).

> [!WARNING]
> **`/etc/nftables.conf` ile YÜKLEME YAPILMAZ.** Debian/Ubuntu'da bu dosya `flush ruleset` ile başlar: `nft -f /etc/nftables.conf` çalıştırılınca ufw, docker veya başka araçların kuralları dahil **tüm** kural kümesi silinir ve geri alma zamanlayıcısı (`nft delete table inet qit_filter`) onları geri getirmez. Elle yükleme ve geri alma yalnız QIT dosyasıyla yapılır (`nft -f /etc/nftables.d/qit-wireguard.conf`); bu dosya yalnız kendi tablosunu (`inet qit_filter`) silip yeniden kurar, başka tabloya dokunmaz. `/etc/nftables.conf` yalnız **açılışta** yükleme içindir (`nftables.service`); oradaki `flush ruleset` açılışta da tüm kuralları siler, bu yüzden açılış yüklemesi ancak 0. adımda başka güvenlik duvarı yöneticisinin olmadığı doğrulandıktan sonra etkinleştirilir (6. adım).

Uygulama sırası:

```bash
# 0. Kurulumdan ÖNCE mevcut güvenlik duvarını denetle (sunucuda; çıktılar kurulum kaydına yazılır)
sudo nft list ruleset                       # boş ya da yalnız dağıtımın varsayılan boş tabloları beklenir
sudo ufw status verbose 2>/dev/null || echo "ufw kurulu değil"
systemctl is-active docker containerd 2>/dev/null; command -v docker || echo "docker yok"
sudo iptables-save | head -20               # iptables-nft üzerinden yazılmış başka kurallar var mı
#    - ufw "Status: active" ise: QIT sunucusunda tek güvenlik duvarı yöneticisi qit_filter tablosudur. İki yönetici
#      birlikte çalışmaz (ufw'nin varsayılan drop'u tünel trafiğini de düşürür; açılışta flush ruleset ufw
#      kurallarını siler). ufw kapatılır ve açılışta başlaması engellenir; sağlayıcı konsolu açıkken yapılır:
sudo ufw disable && sudo systemctl disable ufw
#      ufw kapalıyken qit_filter yüklenene dek sunucunun genel adresinde yalnız sshd dinler (nginx yalnız tünel
#      adresinde; Bölüm 13.6); bu ara 1.–4. adımlar boyunca kısa tutulur.
#    - docker/containerd etkinse veya `nft list ruleset` başka araçların tablolarını gösteriyorsa DUR: QIT sunucusu
#      tek amaçlıdır; qit_filter'in forward drop'u konteyner ağını keser ve açılıştaki flush ruleset diğer
#      kuralları siler. Devam kararı sahibindir; bu kılavuz o durumu kapsamaz.
#    - Sağlayıcı konsolu çalışıyor (Bölüm 13.2, kurulumdan önce denendi). Konsol sekmesi açık tutulur.

# 1. Yönetici eşi açılır (adres .2–.9, Bölüm 13.3 ile aynı yol: anahtar yöneticinin kendi makinesinde üretilir)
#    ve yönetici makinesinde tünel kurulur.

# 2. Tünelden SSH denenir — HENÜZ genel SSH açıkken (yönetici makinesinden, yeni bir terminalde):
ssh <yonetici>@10.80.0.1 'echo tünelden SSH çalışıyor'
#    Başarısızsa DUR: güvenlik duvarı uygulanmaz; önce tünel ve sshd (ListenAddress kısıtı varsa) düzeltilir.

# 3. Kural dosyası ve sözdizimi (sunucuda; yalnız QIT dosyası)
sudo install -d -m 0755 /etc/nftables.d
sudo install -m 0644 deploy/pilot/nftables-qit-wireguard.conf /etc/nftables.d/qit-wireguard.conf
sudo nft -c -f /etc/nftables.d/qit-wireguard.conf

# 4. Önce GERİ ALMA ZAMANLAYICISI kurulur, sonra YALNIZ QIT dosyası yüklenir: 5 dk içinde iptal edilmezse
#    qit_filter tablosu kendiliğinden silinir ve genel SSH geri gelir. Başka tablolara dokunulmaz, bu yüzden
#    geri alma da yalnız bu tabloyu siler.
sudo systemd-run --on-active=300 --unit=qit-nft-rollback nft delete table inet qit_filter
sudo nft -f /etc/nftables.d/qit-wireguard.conf

# 5. Yönetici makinesinden, YENİ bir bağlantıyla doğrula (açık oturum kanıt sayılmaz):
ssh <yonetici>@10.80.0.1 true          # tünelden: başarılı olmalı
ssh -o ConnectTimeout=5 <yonetici>@<genel adres> true   # genel adresten: zaman aşımı beklenir

# 6. İkisi de beklenen gibiyse geri almayı iptal et, sonra açılış yüklemesini kur. /etc/nftables.conf içindeki
#    flush ruleset açılışta tüm kuralları siler; 0. adımda ufw kapatıldığı ve docker olmadığı için silinecek
#    başka kural yoktur. Dosya ELLE yüklenmez; yalnız sözdizimi denetlenir ve nftables.service açılışta okur.
sudo systemctl stop qit-nft-rollback.timer
grep -q 'qit-wireguard.conf' /etc/nftables.conf || echo 'include "/etc/nftables.d/qit-wireguard.conf"' | sudo tee -a /etc/nftables.conf
sudo nft -c -f /etc/nftables.conf
sudo systemctl enable nftables          # --now YOK: çalışan kural kümesine dokunmaz, açılışta yükler
sudo nft list table inet qit_filter
```

5. adım başarısızsa hiçbir şey yapılmaz: 5 dakika sonunda zamanlayıcı yalnız `qit_filter` tablosunu siler, genel SSH geri gelir; neden düzeltilip 3. adımdan başlanır. Zamanlayıcı da çalışmazsa sağlayıcı konsolu kullanılır (`nft delete table inet qit_filter`). Açılış yüklemesinin doğru çalıştığı bir sonraki planlı yeniden başlatmada `sudo nft list table inet qit_filter` ile ve konsol açıkken denetlenir.

### 13.6 nginx'in Yalnız Tünel Adresinde Dinlemesi

```bash
sudo install -d -m 0755 /etc/systemd/system/nginx.service.d
sudo install -m 0644 deploy/pilot/nginx-after-wireguard.conf /etc/systemd/system/nginx.service.d/qit-wireguard.conf
sudo systemctl daemon-reload
sudo nginx -t && sudo systemctl restart nginx
sudo ss -tlnp | grep nginx   # beklenen: yalnız 10.80.0.1:80 ve 10.80.0.1:443; 0.0.0.0 veya [::] YOK
```

Doğrulama (K4 S0 olgusu `outside_wireguard_tcp_closed`): WireGuard'ı **kapalı** bir dış makineden sunucunun genel adresine `nc -vz -w 5 <genel adres> 22`, `... 443` ve `... 8000` bağlantı kuramamalıdır; tünel açıkken `curl -I https://pilot.example.internal/` 401 döner.

### 13.7 Sağlık Denetimi ve Yedek

- `/etc/qit/healthcheck.env` içinde `QIT_HC_WG_INTERFACE=wg0`: arayüz yok veya kapalı → **critical** (`wireguard` anahtarı; Bölüm 11.2). Boşsa denetlenmez (localhost profili).
- El ile: `sudo wg show wg0 latest-handshakes` (her eşin son el sıkışması; 3 dakikadan eskiyse o kullanıcı şu an bağlı değildir, alarm değildir).
- Yedek (Bölüm 12): `/etc/wireguard/wg0.conf` (eş listesi, kişisel veri) ve `/etc/nftables.d/qit-wireguard.conf`, `/etc/nftables.conf`, nginx drop-in'i. **Sunucu özel anahtarı (`/etc/wireguard/server.key`) yalnız şifreli yedekte** tutulur; düz arşive girmez. Özel anahtar kaybolursa yeni çift üretilir ve tüm kullanıcılara yeni sunucu genel anahtarı iletilir (her istemcide `PublicKey` değişir).

### 13.8 Kişisel Veri

Kullanıcı adı ↔ tünel adresi eşlemesi `wg0.conf` yorum satırlarındadır ve kişisel veridir: dosya `0600 root:root`, depoya gerçek eş listesi girmez. nginx erişim günlüğündeki `$remote_addr` artık tünel adresidir; kullanıcı adı zaten açık yazıldığından yeni bir tanımlayıcı eklenmez, aynı 30 günlük saklama geçerlidir. İptal edilen kullanıcının eş bloğu silinir; eşlemenin geçmişi hesap yaşam döngüsü kaydında (adres alanı) K2 saklama kararıyla tutulur (`K2_ACCOUNT_LIFECYCLE.md` §7).

### 13.9 K4 Yük İstemcisinin Ayrı Kaynak Adresleri (#418)

K4 S3, her sanal kullanıcının ayrı tünel adresinden gelmesini ister (nginx IP başına hız sınırı kullanıcı başınadır; K4 protokolü §4, #409 notu). Yük makinesi **tek** WireGuard eşidir; ayrı adresler bu eşin bloğundan gelir ve `run_k4_load.py --source-addresses` her sanal kullanıcıyı bir adrese bağlar. Aşağıdaki adımlar **gerçek makinede koşulmadı**; kiralık sunucu alınınca K4 provasında doğrulanır.

```bash
# SUNUCU: yük istemcisi için koşu süresince tek eş; AllowedIPs bir /28 bloğudur (.200–.215, wg0.conf.example)
#   [Peer]
#   # K4 yük istemcisi · açılış: <YYYY-AA-GG> · koşudan sonra KALDIRILIR
#   PublicKey = <YUK_MAKINESI_GENEL_ANAHTARI>   # anahtar yük makinesinde üretilir (Bölüm 13.3 ilkesi)
#   AllowedIPs = 10.80.0.200/28
sudoedit /etc/wireguard/wg0.conf
sudo sh -c 'wg syncconf wg0 <(wg-quick strip wg0)'
sudo wg show wg0 allowed-ips   # beklenen: yük eşi 10.80.0.200/28

# YÜK MAKİNESİ: istemci dosyasında Address satırına blok içindeki adresler yazılır (wg-quick virgüllü liste kabul eder);
# AllowedIPs yine yalnız sunucunun tünel adresidir (10.80.0.1/32)
#   Address = 10.80.0.200/32, 10.80.0.201/32, ..., 10.80.0.209/32   # S3: 10 kullanıcı için en az 10 adres
sudo wg-quick up ./k4-load.conf
ip -4 addr show dev k4-load | grep -c 'inet 10.80.0.2'   # beklenen: kullanıcı sayısı kadar adres

# Kuru koşu: eşleme ve adres sayısı denetlenir, ağ açılmaz
python3 scripts/run_k4_load.py --plan <plan> --credentials-file <0600 dosya> \
  --source-addresses 10.80.0.200-10.80.0.215 --dry-run
# Gerçek koşuda (protokol §9 adım 5) aynı seçenek eklenir; her adresin makinede tanımlı olduğu kanıt dizini açılmadan denetlenir.
```

Koşudan sonra yük eşi sunucudan kaldırılır (Bölüm 13.4 ile aynı yol: `wg set wg0 peer '<YUK_MAKINESI_GENEL_ANAHTARI>' remove`, bloğu `wg0.conf`'tan sil, `syncconf`) ve yük makinesinde `sudo wg-quick down ./k4-load.conf` çalıştırılır; adresler arayüzle birlikte kalkar. Her istek kaydındaki `source_address` değeri nginx `$remote_addr` ile aynı olmalıdır; `analyze_k4.py` S3'te yalnız istemci kaydındaki kullanıcı ↔ adres eşlemesinin bire bir olduğunu denetler.
