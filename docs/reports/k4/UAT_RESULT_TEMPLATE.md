# K4 ağ UAT'ı — katılımcı sonuç şablonu (#372)

> Şablon. Doldurulmuş kopya `reports/k4_uat/<UTC>/uat_<takma_ad>_<UTC>.md` olarak kaydedilir; makinece okunur eşi aynı adla `.json` uzantılıdır ve `docs/reports/k4/uat_result.schema.json` şemasına uyar.
> **Yazılmaz:** parola, çerez, gerçek ad, e-posta, müşteri verisi. Ekran görüntüleri redakte edilir.

| Alan | Değer |
|---|---|
| Katılımcı takma adı | `<takma_ad>` |
| Rol | `end_user` / `operator` / `observer` |
| Tarih (UTC) | `YYYY-MM-DDThh:mm:ssZ` |
| İstemci OS / tarayıcı | |
| Erişim yolu | VPN |
| Test edilen SHA | `<40 hex>` (sunucudaki `RELEASE` ile aynı) |
| Protokol mühür SHA'sı | `<40 hex>` |
| Eşzamanlı oturumdaki diğer katılımcılar | |

## Adımlar

Sonuç: `PASS` / `FAIL` / `BLOCKED`. Zorunlu adımda kanıtsız beyan (`OPERATOR_REPORTED`) kabul edilmez; her `PASS` en az bir kanıt dosyası ve SHA-256'sı ister.

| No | Kontrol | Zorunlu | Sonuç | Gözlem | Kanıt dosyası | SHA-256 |
|---|---|---|---|---|---|---|
| N-UAT-01 | VPN'den erişim, TLS uyarısız; kimliksiz istek 401 | evet | | | | |
| N-UAT-02 | Kendi hesabıyla giriş; başkasının oturumunu/verisini görememe | evet | | | | |
| N-UAT-03 | Şablon indir → doldur → içe aktar → önizle | evet | | | | |
| N-UAT-04 | Hatalı dosyada anlaşılır Türkçe hata | evet | | | | |
| N-UAT-05 | Çöz; `VALID`, Gantt, `FEASIBLE`/`PROVEN_OPTIMAL` ayrımı görünür | evet | | | | |
| N-UAT-06 | What-If ve temel senaryoya dönüş | evet | | | | |
| N-UAT-07 | CSV dışa aktarım Excel/LibreOffice'te açılır | evet | | | | |
| N-UAT-08 | Doğrulanmış JSON + bağımsız validator `MATCH` | evet | | | | |
| N-UAT-09 | Eşzamanlı çözümde 503 mesajı anlaşılır; tekrar dene çalışır | evet | | | | |
| N-UAT-10 | Yeniden başlatma sonrası oturum kaybı mesajı anlaşılır | evet | | | | |
| N-UAT-11 | Hesap iptali sonrası 401 | evet | | | | |
| N-UAT-12 | Klavye ve odak erişilebilirliği | evet | | | | |

## Katılımcı yorumu

Katılımcı kendi GitHub hesabıyla #372'ye bu dosyanın ve `.json` eşinin SHA-256'sını yazan bir yorum bırakır ("imza" biçimi sahip kararına bağlıdır, protokol §0 D5).
