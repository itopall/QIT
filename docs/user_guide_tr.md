# QIT Solver v0.1.0 — yerel kullanıcı kılavuzu

## Kurulum ve başlatma

Linux ve Python 3.10+ gereklidir. Proje dizininde temiz bir terminal açın:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/start_local.py --version
python scripts/start_local.py --port 8000
```

Tarayıcıda `http://127.0.0.1:8000/` adresini açın. Başka bir terminalde `curl http://127.0.0.1:8000/health` yanıtının `status: ok` içerdiğini denetleyin. Kapatmak için sunucu terminalinde Ctrl+C kullanın. Port doluysa `--port` ile başka bir yerel port seçin. Desteklenen çalışma biçimi yalnızca localhost ve tek Uvicorn worker'dır. Kurulum için paket indirme gerekebilir; kullanım sırasında OpenAI anahtarı, dış servis veya QPU gerekmez.

## İlk çözüm: iş gücü atama (P2-A Gerçek İşletme Verileri)

Kullanıcı arayüzünde üstteki hedef butonlarından **İşleri çalışanlara dağıt** seçeneğine tıklandığında, sayfa otomatik olarak modern **Gerçek İşletme Verileri (P2-A Tabular Model)** bölümüne yönlendirilir ve bu bölüme odaklanır.

1. **Şablon Edinme veya Veri Yükleme:**
   - Sayfadaki **Şablon İndir (XLSX)**, **Şablon İndir (ZIP)** veya **Şablon İndir (JSON)** düğmeleriyle örnek veri setini indirin.
   - Kendi işletme verinizi tekil bir Excel (`.xlsx`), ZIP arşivi (`.zip`), JSON (`.json`) dosyası veya dört ayrı CSV dosyası (`resources.csv`, `tasks.csv`, `costs.csv`, opsiyonel `metadata.csv`) olarak sürükleyip bırakın veya **Dosya Seç** ile yükleyin.
   - Doğrudan test etmek isterseniz **Örnek İşletme Verisi Doldur** düğmesini kullanabilirsiniz.

2. **4 Tablolu Veri Yapısı:**
   - **`resources` (zorunlu):** Çalışan/kaynak listesi (`resource_id`, `capacity`, opsiyonel `name`, `skills`, `max_hours`).
   - **`tasks` (zorunlu):** İş/görev listesi (`task_id`, `demand_units`, opsiyonel `name`, `required_skill`, `duration_hours`).
   - **`costs` (zorunlu):** Kaynak-iş maliyet ve uygunluk matrisi (`resource_id`, `task_id`, `cost`, opsiyonel `eligible`).
   - **`metadata` (opsiyonel):** Problem parametreleri (`allow_drop`, `drop_penalty`, `objective_goal`, `currency`). `allow_drop=true` ise atanmayan işler için `drop_penalty` pozitif bir maliyet cezası olarak işletilir.

3. **Verileri Doğrula (Pydantic & Güvenlik Denetimi):**
   - **Verileri Doğrula** düğmesine basın. Sistem dosyaları ayrıştırır, CSV formül enjeksiyonu (`=`, `+`, `-`, `@`) içeriklerini temizler, Pydantic şemasıyla tipleri denetler ve model için deterministik kanonik **SHA-256 digest** üretir.
   - Doğrulama kartında kayıt sayıları (`resources`, `tasks`, `costs`, `metadata`), dosya adı ve doğrulama durumu (`GEÇERLİ` / `HATA`) özetlenir.

4. **Problemi Çöz:**
   - Doğrulama başarılı olduğunda **Problemi Çöz** düğmesini kullanın.
   - Çözüm bağımsız bir alt-süreçte (`RLIMIT_AS` sanal bellek tavanı ve zaman aşımı koruması altında) Google OR-Tools CP-SAT motoruyla hesaplanır.
   - Ekranda toplam maliyet, atama sayısı, düşürülen iş sayısı, çözücü çalışma süresi ve `VALID` doğrulama durumu görüntülenir.

5. **Doğrulanmış Çıktıları İndirme:**
   - **Doğrulanmış JSON İndir:** Kanonik problem tanımını, tam atama çözümünü, özet metrikleri ve SHA-256 özetini içeren denetlenebilir JSON paketini yerel diskinize indirir.
   - **Çözüm Tablosu (CSV) İndir:** Operatörlerin ve yöneticilerin Excel veya ERP sistemlerine kolayca aktarabilmesi için `task_id`, `task_name`, `resource_id`, `resource_name`, `cost`, `status` sütunlarını içeren UTF-8 CSV dosyasını indirir.

### Hızlı Deneme: Manuel İş Gücü Editörü

Küçük ölçekli senaryoları veya elle hızlı denemeleri çalıştırmak için sayfada alternatif olarak **Hızlı İş Gücü Editörü (Manuel Form)** yer alır. Burada çalışanlar, günlük iş sayısı kapasitesi, saatlik maliyet ve yetkinlikler; işler için ise tahmini süre ve gerekli yetkinlik elle girilip çözülebilir. Bu form vardiya, fazla mesai, adalet, seyahat veya iş hukuku kurallarını kendiliğinden hesaba katmaz.

## Üretim çizelgeleme (Parallel Machine Scheduling)

İş gücü atamadan ayrı bir problem ailesi olan üretim çizelgelemede amaç, üretim işlerinin paralel makineler üzerindeki sıralamasını ve son işin bitiş zamanını (**makespan**) en aza indirmektir:

1. **Üretim işlerini makinelere planla** hedefini seçin. **Örnek Yükle** ile başlayabilir veya makineleri, üretim emirlerini ve işlem sürelerini manuel/dosya ile girebilirsiniz.
2. Dosya yüklemede iki UTF-8 CSV (`machines`, `jobs`) veya bu iki sayfayı içeren tek bir `.xlsx` dosyası kullanılır (her dosya en fazla 1 MB).
3. **Problemi Doğrula**, ardından **Çöz** düğmesini seçin. İşin atandığı makine, başlangıç/bitiş zamanı, makine kullanımı ve Gantt çizelgesini inceleyin.

## Komut satırı (CLI) ve API entegrasyonu

### CLI ile İşletme Verisi Çözme (P2-A)

Komut satırından tek bir dosya (`.xlsx`, `.zip`, `.json`) veya 4 CSV dosyasını içeren bir dizin üzerinden optimizasyon çalıştırmak için `solve-business` (alias: `business-solve`) komutunu kullanın:

```bash
# Tekil Excel dosyasını çözme
python3 -m qit_solver solve-business ornek_isletme.xlsx

# 4 CSV içeren dizini çözme ve sonucu JSON dosyasına yazma
python3 -m qit_solver solve-business ./veri_klasoru/ --output cozum.json

# Zaman aşımı süresini belirterek çözme (varsayılan: 30 sn)
python3 -m qit_solver solve-business ornek_isletme.zip --timeout 60
```

*(Not: Genel ham problem JSON dosyalarını çözmek için `python3 -m qit_solver solve <problem.json>` komutu kullanılır.)*

### HTTP API Uç Noktaları

Yerel HTTP sunucusu (`http://127.0.0.1:8000`) üzerinden P2-A rotaları doğrudan entegrasyon için kullanılabilir:

- `POST /v1/business/allocation/import`: Tekil veya çoklu dosya (`.xlsx`, `.zip`, `.json`, `.csv`) yükleyip içe aktarma, güvenlik temizliği ve Pydantic doğrulama sonucunu döner.
- `POST /v1/business/allocation/solve`: Gönderilen işletme verisini bağımsız alt-süreçte CP-SAT ile çözer ve doğrulanmış sonuç paketini döner.
- `GET /v1/business/allocation/template/{kind}`: Desteklenen şablon paketini (`xlsx`, `zip`, `json`, `csv`) indirir.
- `GET /health`: Sunucu çalışma ve canlılık durumunu döner.

## Yöntem, karşılaştırma ve What-If

**Çözüm yöntemi** bölümündeki **Otomatik**, güvenlik sınırları içinde yöntem seçer. **Kesin** küçük ve uygun arama uzayında tam çözüm arar; **Klasik Sezgisel** geçerli aday üretir fakat optimum garantisi vermez. Kesin çözüm sınır dışındaysa bunu bir optimum sonucu gibi yorumlamayın. Küçük kaynak atama modellerindeki yerel kuantum simülasyonu deneysel seçenektir; varsayılan karar yöntemi değildir.

Temel sonuçtan sonra **Çözücüleri Karşılaştır** ile mümkünse kesin ve sezgisel sonuçları karşılaştırın. **What-If Analizi** ile iş gücünde seçilen bir çalışanın kapasitesini, üretimde bir makinenin kullanılabilirliğini değiştirin. Değişen senaryoyu **Temel Senaryo** ile yan yana inceleyin. Çözümsüz senaryo, mevcut temel sonucu silmez.

## Doğrulama ve bağımsız denetim

Ekrandaki `VALID`, çözümün bağımsız validator tarafından yapısal ve kısıt uygunluğu açısından onaylandığını gösterir. Amaç değeri ayrıca yeniden hesaplanır. Dışa aktarılan canonical problem ve sonuç bağımsız validator ile yeniden denetlenebilir; bu denetimde amaç bütünlüğü `MATCH` olmalıdır. `VALID` işletme varsayımlarınızın doğruluğunu veya üretim ölçeğinde performansı kanıtlamaz.

İndirilen doğrulanmış JSON ve CSV çıktılarını gerçek iş verisi gibi koruyun. Yüklediğiniz dosyalar ve çıktılar için erişim, saklama ve silme kararlarını pilot sorumlusu vermelidir.

## Sistem ve güvenlik sınırları

- **Yerel ve Tek Worker:** Desteklenen çalışma biçimi yalnızca yerel makinede (`127.0.0.1`) tek Uvicorn worker'dır. Ortak veya çok worker'lı dağıtım desteklenmez.
- **Eşzamanlı Çözüm Sınırı:** Sunucu genelinde aynı anda en fazla 2 aktif optimizasyon yuvasına (`concurrency_limit=2`) izin verilir. Yuvalar doluysa yeni istekler bekletilir veya reddedilir.
- **Süreç İzolasyonu ve Bellek:** Her optimizasyon bağımsız bir alt-süreçte çalıştırılır. Linux `RLIMIT_AS` ile 512 MiB sanal adres tavanı ve varsayılan 30 saniye (en fazla 120 saniye) zaman aşımı uygulanır.
- **Kuantum Avantajı Durumu:** Sistemde kuantum üstünlüğü veya kuantum hızlanması iddiası **kesinlikle yoktur**. Birincil ve varsayılan endüstriyel çözücü motorumuz klasik Google OR-Tools CP-SAT'tır.

Bilinen sınırlar için [sürüm notlarına](release_notes_v0.1.0.md), gerçek veriyle kontrollü deneme için [pilot kontrol listesine](pilot_checklist_tr.md) bakın.
