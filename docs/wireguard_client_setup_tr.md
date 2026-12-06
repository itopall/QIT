# QIT Solver — WireGuard ile Bağlanma (Kullanıcı Kurulumu)

**Kapsam:** #409. QIT Solver üretim sunucusuna yalnız sunucunun kendi WireGuard tüneliyle ulaşılır. Bu belge Windows, macOS ve Linux'ta **resmî WireGuard istemcisiyle** tek seferlik kurulumu anlatır. Sunucu tarafı: `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` Bölüm 13.

**Durum:** Kiralık sunucuda ve gerçek istemcilerde **denenmedi**. Anahtar dağıtım yolu kesindir (sahip kararı 6 Aralık 2026, #409 yorumu 7461360184): anahtar çiftini kendi cihazınızda üretirsiniz, yöneticiye yalnız genel anahtarı gönderirsiniz, genel anahtar telefonla teyit edilir; özel anahtar hiçbir kanaldan geçmez.

## Ne alacaksınız, ne vereceksiniz

Yöneticiden alacaklarınız:

| Bilgi | Örnek biçim |
| --- | --- |
| Tünel adresiniz | `10.80.0.<N>/32` |
| Sunucunun genel anahtarı | 44 karakterlik metin |
| Sunucu uç noktası | `<sunucu adresi>:51820` |
| hosts satırı | `10.80.0.1 pilot.example.internal` |
| QIT kullanıcı adınız ve parolanız | ayrı kanaldan (hesap açılış bildirimiyle) |

Yöneticiye vereceğiniz tek şey: **genel anahtarınız** (aşağıda üretilir). **Özel anahtarınızı hiç kimseye göndermeyin**; yönetici istemez, sizin adınıza anahtar üretmez ve QR veya e-postayla anahtar göndermez. Özel anahtar isteyen bir ileti alırsanız yanıt vermeyin ve yöneticiye telefonla bildirin. Genel anahtarı gönderdikten sonra yönetici sizi **telefonla** arar ve ilk ve son 6 karakterini sizinle karşılaştırır; tünel ancak bu teyitten sonra açılır.

## Windows

1. `https://www.wireguard.com/install/` adresinden Windows istemcisini kurun (yönetici hakkı gerekir; kurum BT politikası geçerlidir).
2. WireGuard'ı açın → **Tünel ekle** yanındaki ok → **Boş tünel ekle…**. Uygulama özel anahtarı kendisi üretir ve **Genel anahtar** satırında genel anahtarı gösterir. Ad: `qit`.
3. Genel anahtarı yöneticiye iletin. Düzenleyicide `[Interface]` altındaki `PrivateKey` satırına dokunmayın; altına şunları ekleyin:

   ```ini
   Address = 10.80.0.<N>/32

   [Peer]
   PublicKey = <SUNUCU_GENEL_ANAHTARI>
   Endpoint = <SUNUCU_ADRESI>:51820
   AllowedIPs = 10.80.0.1/32
   PersistentKeepalive = 25
   ```

4. Not Defteri'ni **yönetici olarak** açın, `C:\Windows\System32\drivers\etc\hosts` dosyasının sonuna `10.80.0.1 pilot.example.internal` satırını ekleyin.
5. Yönetici eşinizi eklediğini bildirince **Etkinleştir**'e basın.

## macOS

1. App Store'dan **WireGuard** uygulamasını kurun.
2. Menü çubuğundaki WireGuard simgesi → **Tünelleri Yönet** → **+** → **Boş tünel ekle…**. Genel anahtar pencerenin üstünde görünür; ad `qit`.
3. Windows 3. adımdaki satırları ekleyip kaydedin; genel anahtarı yöneticiye iletin.
4. Terminal: `sudo sh -c 'echo "10.80.0.1 pilot.example.internal" >> /etc/hosts'`
5. Yönetici onaylayınca tüneli **Etkinleştir**.

## Linux

```bash
sudo apt-get install wireguard-tools      # Fedora: sudo dnf install wireguard-tools
umask 077
wg genkey | tee qit.key | wg pubkey > qit.pub
cat qit.pub                               # yalnız BUNU yöneticiye iletin
```

`/etc/wireguard/qit.conf` dosyasını (0600) depodaki `deploy/pilot/wireguard/qit-client.conf.example` şablonundan oluşturun: `PrivateKey` = `qit.key` içeriği, diğer yer tutucular yöneticiden gelen değerler. Sonra `qit.key` dosyasını silin (`shred -u qit.key`).

```bash
echo "10.80.0.1 pilot.example.internal" | sudo tee -a /etc/hosts
sudo wg-quick up qit                      # kapatma: sudo wg-quick down qit
sudo wg show qit                          # "latest handshake" birkaç saniye önce olmalı
```

## Bağlantıyı denetleme

1. Tünel açıkken tarayıcıda `https://pilot.example.internal/` açın. Sertifika kendinden imzalıysa parmak izini yöneticinin verdiğiyle karşılaştırın; tutmuyorsa **devam etmeyin** ve yöneticiye bildirin.
2. Kullanıcı adı/parola penceresi gelir: QIT hesabınızla girin.
3. Tünel kapalıyken aynı adres açılmamalıdır. Açılıyorsa yöneticiye bildirin.

Yalnız QIT sunucusunun tünel adresi (`10.80.0.1`) tünelden geçer; diğer internet trafiğiniz etkilenmez.

## Sorun giderme

| Belirti | Olası neden |
| --- | --- |
| El sıkışması (handshake) hiç olmuyor | Yönetici eşinizi henüz eklemedi; genel anahtar yanlış kopyalandı; kurum ağı UDP 51820'yi engelliyor (başka ağdan deneyin) |
| El sıkışması var, site açılmıyor | hosts satırı eksik; `AllowedIPs` `10.80.0.1/32` değil |
| 401 | Kullanıcı adı/parola hatalı ya da hesap kapatıldı |
| 429 | Kısa sürede çok istek; birkaç saniye bekleyin |

## Cihaz kaybı veya anahtar sızıntısı

Cihazınız kaybolursa veya özel anahtarınızın başkasına geçtiğinden şüphelenirseniz **hemen** yöneticiye bildirin. Yönetici eşinizi kaldırır (tünel anında kapanır) ve size yeni adres ve yeni anahtarla yeni eş açar. Hesabın kapatılması ve kişisel veri için hesap açılış bildirimine bakın.
