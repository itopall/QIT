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

## İlk çözüm: iş gücü atama

1. **İşleri çalışanlara dağıt** seçeneğini açın. **Gerçek İşletme Verileri** bölümünde **İşletme Örneği Yükle** ile örnek veriyi görün veya çalışanları ve işleri girin.
2. Her çalışan için ad, günlük **iş sayısı kapasitesi**, saatlik maliyet ve virgülle ayrılmış yetkinlikleri; her iş için ad, tahmini süreyi **saat** cinsinden ve gerekli yetkinliği yazın. Uygunluk yetkinliğin eşleşmesine bağlıdır. Uygun atamanın tahmini maliyeti saatlik maliyet × iş süresidir. Para birimi yalnızca gösterim etiketidir.
3. **Problemi Doğrula** ile oluşan modeli ve varsa hata mesajlarını inceleyin. Ardından **Çöz** düğmesini kullanın. Sonuçta iş atamaları, toplam tahmini maliyet, kaynak kullanımı ve doğrulama durumu görünür.

Bu model vardiya, fazla mesai, adalet, seyahat, kalite, iş hukuku veya güvenlik koşullarını kendiliğinden hesaba katmaz. Gerçek kararı vermeden önce bu koşulları ayrıca değerlendirin.

## Üretim çizelgeleme

1. **Üretim işlerini makinelere planla** seçeneğini açın; **Örnek Yükle** ile başlayabilir veya makineleri, üretim emirlerini ve her makinedeki pozitif işlem sürelerini girip düzenleyebilirsiniz.
2. **Problemi Doğrula**, sonra **Çöz** seçin. İşin atandığı makine, başlangıç/bitiş zamanı, makine kullanımı ve Gantt görünümünü inceleyin.
3. Amaç, son işin bitiş zamanını (**makespan**) en aza indirmektir. Zaman birimi formdaki gösterim seçimine göre yorumlanır; giriş sürelerini aynı birimde tutun.

## CSV ve XLSX ile veri yükleme

İlgili akışta **Excel / CSV yükle** bölümünü açın. Önce ekrandaki şablon bağlantılarını indirin; sütun sırası ve adları şablondaki gibi olmalıdır. İş gücü için iki UTF-8 CSV (`employees`, `tasks`) veya bu iki sayfayı içeren tek `.xlsx`; üretim için iki UTF-8 CSV (`machines`, `jobs`) veya bu iki sayfayı içeren tek `.xlsx` kullanın. Her dosya en fazla 1 MB'dir. Ondalık ayırıcı noktadır.

**Dosyaları Önizle** ile satır/sütun hata mesajlarını ve verileri inceleyin. Geçerli önizleme için **Verileri İnceledim, Forma Aktar** seçin. Bu işlem çözümü başlatmaz. Aktarılan hücreleri formda düzenleyebilir, sonra **Problemi Doğrula** ve **Çöz** kullanabilirsiniz. Hatalı dosya onaylanamaz.

## Yöntem, karşılaştırma ve What-If

**Çözüm yöntemi** bölümündeki **Otomatik**, güvenlik sınırları içinde yöntem seçer. **Kesin** küçük ve uygun arama uzayında tam çözüm arar; **Klasik Sezgisel** geçerli aday üretir fakat optimum garantisi vermez. Kesin çözüm sınır dışındaysa bunu bir optimum sonucu gibi yorumlamayın. Küçük kaynak atama modellerindeki yerel kuantum simülasyonu deneysel seçenektir; varsayılan karar yöntemi değildir.

Temel sonuçtan sonra **Çözücüleri Karşılaştır** ile mümkünse kesin ve sezgisel sonuçları karşılaştırın. **What-If Analizi** ile iş gücünde seçilen bir çalışanın kapasitesini, üretimde bir makinenin kullanılabilirliğini değiştirin. Değişen senaryoyu **Temel Senaryo** ile yan yana inceleyin. Çözümsüz senaryo, mevcut temel sonucu silmez.

## Doğrulama ve JSON dışa aktarma

Ekrandaki `VALID`, çözümün bağımsız validator tarafından yapısal ve kısıt uygunluğu açısından onaylandığını gösterir. Amaç değeri ayrıca yeniden hesaplanır. Dışa aktarılan canonical problem ve sonuç bağımsız validator ile yeniden denetlenebilir; bu denetimde amaç bütünlüğü `MATCH` olmalıdır. JSON dosyasının kendisinde her aile için ayrı bir `objective_integrity_status` alanı bulunması gerekmez. `VALID` işletme varsayımlarınızın doğruluğunu veya üretim ölçeğinde performansı kanıtlamaz.

**JSON İndir** düğmesi doğrulanmış temel problem, sonuç, çözücü kökeni ve analiz ölçülerini yerel dosyaya kaydeder. Bu dosyayı gerçek iş verisi gibi koruyun. Yüklediğiniz CSV/XLSX dosyaları ve JSON çıktısı için erişim ve saklama kararlarını pilot sorumlusu vermelidir.

## Hata ve yeniden deneme

Hata görülürse model/alan uyarılarını düzeltip tekrar doğrulayın. Bazı manuel form hataları ilgili hücrenin yanında değil durum bölümünde görünür. Uzun işlem zaman aşımına uğrarsa veya iki çözüm yuvası doluysa isteği daha sonra yeniden deneyin. Bağlantı kesilirse yerel sunucunun açık olduğunu `/health` ile kontrol edin; eski sonuç yeni doğrulama yerine geçmez.

Bilinen sınırlar için [sürüm notlarına](release_notes_v0.1.0.md), gerçek veriyle kontrollü deneme için [pilot kontrol listesine](pilot_checklist_tr.md) bakın.
