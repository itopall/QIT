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

Tarayıcıda `http://127.0.0.1:8000/` adresini açın. Başka bir terminalde `curl http://127.0.0.1:8000/health` yanıtının `status: ok` içerdiğini denetleyin. Kapatmak için sunucu terminalinde Ctrl+C kullanın. Port doluysa `--port` ile başka bir yerel port seçin. Desteklenen çalışma biçimi yalnızca localhost ve tek Uvicorn worker'dır. Kurulum için paket indirme gerekebilir; kullanım sırasında LLM API anahtarı, dış servis veya QPU gerekmez.

## İlk çözüm: iş gücü atama (P2-A Gerçek İşletme Verileri)

Kullanıcı arayüzünde üstteki hedef butonlarından **İşleri çalışanlara dağıt** seçeneğine tıklandığında veya klavyeden odaklanıp Enter/Space ile seçildiğinde, sayfa doğrudan modern **Gerçek İşletme Verileri (P2-A Tabular Model)** bölümüne odaklanır (`document.activeElement.id === 'business-allocation-section'`) ve bu bölümü ekranın görünür alanına kaydırır.

1. **Şablon Edinme veya Veri Yükleme:**
   - Sayfadaki **Excel Şablonu (.xlsx)**, **ZIP CSV Paketi (.zip)** veya **JSON Şablonu (.json)** bağlantılarıyla ya da API üzerinden örnek veri setini indirin.
   - Kendi işletme verinizi tekil bir Excel (`.xlsx`), ZIP arşivi (`.zip`), JSON (`.json`) dosyası veya dört ayrı UTF-8 CSV dosyası (`resources.csv`, `tasks.csv`, `costs.csv`, opsiyonel `metadata.csv`) olarak sürükleyip bırakın veya **Dosya Seç** ile yükleyin. Her dosya en fazla 5 MB olabilir.
   - Hızlı deneme için arayüzdeki **Örnek İşletme Verisi Doldur** düğmesini kullanabilirsiniz.

2. **Gerçek P2-A 4 Tablolu Veri Yapısı ve Alanlar:**
   - **`resources` (zorunlu):** Kaynak / çalışan tablosu.
     * `resource_id` (zorunlu): Kaynağın tekil kimliği (`resource`, `worker_id`, `employee_id`, `kaynak_id`, `calisan_id`, `çalışan_id`, `id`).
     * `capacity` (zorunlu): Kaynağın alabileceği azami iş/görev sayısı (`max_tasks`, `task_capacity`, `kapasite`).
     * `skills` (opsiyonel): Virgülle ayrılmış yetkinlik listesi (`available_skills`, `resource_skills`, `beceriler`, `yetkinlikler`).
     * `min_workload` (opsiyonel): Kaynağın alması gereken asgari iş yükü alt sınırı (`min_load`, `resource_min_workload`, `min_is_yuku`, `min_iş_yükü`).
     * `max_workload` (opsiyonel): Kaynağın alabileceği azami iş yükü üst sınırı (`max_load`, `resource_max_workload`, `max_is_yuku`, `max_iş_yükü`).
   - **`tasks` (zorunlu):** Görev / iş tablosu.
     * `task_id` (zorunlu): Görevin tekil kimliği (`task`, `job_id`, `gorev_id`, `görev_id`, `is_id`, `iş_id`, `id`).
     * `workload` (opsiyonel, varsayılan 1): Görevin iş yükü/ağırlığı (`task_workload`, `load`, `weight`, `is_yuku`, `iş_yükü`).
     * `required_skills` (opsiyonel): Virgülle ayrılmış zorunlu yetkinlikler (`task_skills`, `skills_required`, `gerekli_beceriler`, `gerekli_yetkinlikler`).
     * `allow_drop` (opsiyonel, varsayılan true): Görevin açıkta bırakılabilirliği (`droppable`, `can_drop`, `allow_unassigned`, `birakilabilir`, `bırakılabilir`).
     * `drop_penalty` (`allow_drop=true` ise zorunlu): Görev atanmadığında uygulanacak pozitif ceza maliyeti (`unassigned_penalty`, `penalty`, `birakma_cezasi`, `bırakma_cezası`). `allow_drop=false` olan görevde ceza tanımlanamaz; negatif değer verilemez.
     * `eligible_resources` (opsiyonel): Virgülle ayrılmış atanabilecek kaynak ID listesi (`allowed_resources`, `uygun_kaynaklar`).
   - **`costs` (zorunlu):** Görev-kaynak maliyet matrisi.
     * `task_id` (zorunlu): Görev ID (`task`, `job_id`, `gorev_id`, `is_id`).
     * `resource_id` (zorunlu): Kaynak ID (`resource`, `worker_id`, `employee_id`, `kaynak_id`, `calisan_id`).
     * `cost` (zorunlu): Atama maliyeti (`maliyet`, `weight`, `ucret`, `ücret`, `rate`).
   - **`metadata` (opsiyonel):** Problem parametreleri.
     * `schema_version`: Şema sürümü (örn. `QITBusinessIngestionV1`).
     * `problem_id`: Problem tanımlayıcısı (varsayılan: `p2a-business-allocation`).
     * `drop_enabled`: Genel görev bırakma izni (`true`/`false`, varsayılan `true`). `false` ise hiçbir görevde `allow_drop=true` veya `drop_penalty` bulunamaz.
     * `drop_option`: İsteğe bağlı bırakma seçeneği gösterim etiketi.

3. **Güvenlik, Şema ve Doğrulama Rolleri:**
   - **İçe Alım Güvenlik Reddi:** `qit_solver.business.p2a_ingestion` modülü dosyaları ayrıştırırken dosya boyutu (en fazla 5 MB), açılmış Excel/ZIP boyutu (en fazla 15 MB), zip sıkıştırma oranı (en fazla 200), hücre uzunluğu (en fazla 500 karakter) ve tablo boyut sınırlarını (500 görev, 100 kaynak, 50.000 maliyet satırı) katı biçimde denetler; geçersiz veri fail-closed olarak doğrudan reddedilir.
   - **Kanonik Model ve SHA-256 Digest:** Doğrulanan veriler kanonik `ResourceAllocationProblem` modeline dönüştürülür ve girdi için tekil kanonik **SHA-256 digest** (`QIT_BIZ_V1:...`) üretilir. Doğrulama kartında kayıt sayıları ve durum gösterilir.
   - **Çıktı Formül Sanitizasyonu:** Web arayüzü üzerinden indirilen operasyonel CSV tablolarında `=`, `+`, `-`, `@` ile başlayan potansiyel formül enjeksiyonu hücreleri tek tırnak (`'`) ile güvenli hale getirilir.

4. **Problemi Çöz:**
   - Doğrulama başarılı olduğunda **Problemi Çöz** düğmesini kullanın.
   - Çözüm bağımsız bir alt-süreçte (`RLIMIT_AS` sanal adres tavanı ve zaman aşımı koruması altında) Google OR-Tools CP-SAT motoruyla hesaplanır.
   - Ekranda toplam maliyet, atama sayısı, düşürülen iş sayısı, çözücü çalışma süresi ve `VALID` doğrulama durumu görüntülenir.

5. **Doğrulanmış Çıktıları İndirme:**
   - **Doğrulanmış JSON İndir:** Kanonik problem tanımını, tam atama çözümünü, özet metrikleri ve SHA-256 özetini içeren denetlenebilir JSON paketini yerel diskinize indirir.
   - **Çözüm Tablosu (CSV) İndir:** Operatörlerin ve yöneticilerin Excel veya ERP sistemlerine aktarabilmesi için `task_id`, `task_name`, `resource_id`, `resource_name`, `cost`, `status` sütunlarını içeren formül-korumalı UTF-8 CSV dosyasını indirir.

6. **İnteraktif Tablo Düzenleme ve What-If Senaryo Karşılaştırması (P2-B/S2):**
   - **Hücre Bazında Düzenleme:** İçe aktarılan veya örnek olarak yüklenen veriler doğrulandıktan sonra sayfa altında **İnteraktif Veri Düzenleyici** görünür. `resources`, `tasks`, `costs` ve `metadata` sekmeleri arasında geçiş yaparak hücre değerlerini doğrudan klavyeden düzenleyebilirsiniz.
   - **Değişiklik Takibi ve Sıfırlama:** Değiştirilen hücreler sarı renkle (`p2a-cell-modified`) vurgulanır ve başlıkta kaç hücrenin değiştirildiği rozetle (`#p2a-modified-badge`) bildirilir. İstendiğinde **Değişiklikleri Sıfırla** düğmesiyle tek tıkla orijinal temel senaryo değerlerine dönülebilir.
   - **Alternatif Senaryoyu Doğrula & Çöz:** Düzenlenen veriler için **Alternatif Senaryoyu Doğrula** düğmesine basılır; sunucu tarafı bağımsız alt-süreçte (`RLIMIT_AS` korumalı) kanonik doğrulamayı yineler. Doğrulama geçerli olduğunda **Alternatifi Çöz ve Karşılaştır** aktifleşir.
   - **Yan Yana Sonuç Karşılaştırması:** Temel ve Alternatif senaryolar için doğrulanmış ölçüler (Toplam Maliyet, Değişim %, Çözücü Durumu, Atanan/Düşürülen Görevler, Kanonik SHA-256 Digest'ler) yan yana gösterilir. Ayrıca **Görev Atama Karşılaştırma Tablosu (Assignment Diff)** üzerinden hangi görevin hangi çalışana geçtiği veya düşürüldüğü renkli durum rozetleriyle incelenebilir.
   - **Güvenli Durum ve Temel Senaryo Dokunulmazlığı:** Alternatif senaryoda hatalı bir değer (örn. eksi kapasite, bilinmeyen kaynak kimliği) girildiğinde sunucu hatanın tam konumunu bildirir ve ilgili hücre kırmızı renkle (`p2a-cell-error`) işaretlenir. Bu sırada çözülmüş olan **Temel Senaryo sonucu kesinlikle silinmez veya bozulmaz**.

### Hızlı Deneme: Manuel İş Gücü Editörü

Küçük ölçekli senaryoları veya elle hızlı denemeleri çalıştırmak için sayfada alternatif olarak **Hızlı İş Gücü Editörü (Manuel Form)** yer alır. İçerisindeki yönlendirme banner'ı (`#jump-to-p2a-btn`) tıklandığında veya klavyeden Enter ile seçildiğinde doğrudan modern P2-A paneline odaklanılır. Bu form vardiya, fazla mesai, adalet, seyahat veya iş hukuku kurallarını kendiliğinden hesaba katmaz.

## Üretim çizelgeleme (Parallel Machine Scheduling)

İş gücü atamadan ayrı bir problem ailesi olan üretim çizelgelemede amaç, üretim işlerinin paralel makineler üzerindeki sıralamasını ve son işin bitiş zamanını (**makespan**) en aza indirmektir:

1. **Üretim işlerini makinelere planla** hedefini seçin. **Örnek Yükle** ile başlayabilir veya makineleri, üretim emirlerini ve işlem sürelerini manuel/dosya ile girebilirsiniz.
2. Dosya yüklemede iki UTF-8 CSV (`machines.csv`, `jobs.csv`) veya bu iki sayfayı içeren tek bir `.xlsx` dosyası kullanılır (her dosya en fazla 1 MB, en fazla 100 veri satırı). Takvimli v2 akışında ise dört CSV (`machines`, `jobs`, `calendar`, `metadata`) veya dört sayfalı `.xlsx` (en fazla 2 MB) desteklenir.
3. **Problemi Doğrula**, ardından **Çöz** düğmesini seçin. İşin atandığı makine, başlangıç/bitiş zamanı, makine kullanımı ve görsel Gantt çizelgesini (`.gantt`) inceleyin.
4. **Erişilebilir Gantt Kullanım Tablosu (`#gantt-utilization-table`):** Görsel Gantt çubuklarının hemen altında, ekran okuyucu ve erişilebilirlik standartlarına uygun anlamsal tablo yer alır. Tabloda her iş için sıra no (`#`), makine kimliği, iş kimliği, başlangıç zamanı, bitiş zamanı, işlem süresi (zaman birimiyle), makine kullanım oranı (%) ve durum rozeti (`SCHEDULED`) listelenir.
5. **Güvenli Operasyonel CSV Dışa Aktarımı (`#export-csv`):**
   - Karar kontrolleri altında yer alan **Çizelge Tablosu (CSV) İndir** düğmesiyle operasyonel çizelgeleme tablosu indirilebilir.
   - **Kanonik Sütun Başlıkları:** `machine_id,job_id,start_time,completion_time,duration,time_unit,status`.
   - **Sıralama Garantisi:** Deterministik olarak `machine_id ASC, start_time ASC, completion_time ASC, job_id ASC` sırasında dışa aktarılır.
   - **Excel ve Formül Güvenliği:** Türkçe ve uluslararası Excel sürümlerinde sorunsuz açılması için UTF-8 BOM (`\ufeff`) eklenir; RFC 4180 çift tırnak kuralları uygulanır; `=`, `+`, `-`, `@`, `\t`, `\r` ile başlayan hücreler tek tırnak (`'`) ile korunarak CSV formül enjeksiyonu engellenir. Dosya adı `qit_scheduling_{problem_id}_{timestamp}.csv` biçiminde sanitize edilir.
   - **Durum Bütünlüğü ve Fail-Closed:** Çözüm henüz üretilmemişse veya geçersizse CSV indirme düğmesi devre dışı kalır. Girdi değiştirildiğinde, form sıfırlandığında, HTTP 503/504 veya ağ hatası alındığında ya da çözümsüz bir What-If senaryosu çalıştırıldığında eski/bayat CSV indirmesi engellenir. Aynı makinede zaman çakışması tespit edilirse dışa aktarım fail-closed olarak reddedilir.

## Komut satırı (CLI) ve API entegrasyonu

### CLI ile İşletme Verisi Çözme (P2-A)

Komut satırından tek bir dosya (`.xlsx`, `.zip`, `.json`) veya 4 CSV dosyasını içeren bir dizin üzerinden optimizasyon çalıştırmak için `solve-business` (alias: `business-solve`) komutunu kullanın:

```bash
# Tekil Excel dosyasını çözme (JSON çıktısı standart çıktıya yazılır)
python3 -m qit_solver solve-business ornek_isletme.xlsx

# 4 CSV içeren dizini çözme ve sonucu kabuk yönlendirmesiyle JSON dosyasına kaydetme
python3 -m qit_solver solve-business ./veri_klasoru/ > cozum.json

# Ayrık CSV dosyalarını belirterek ve CP-SAT zaman sınırını (saniye) vererek çözme
python3 -m qit_solver solve-business --resources resources.csv --tasks tasks.csv --costs costs.csv --cp-sat-time-limit 30.0
```

*(Not: Genel ham problem JSON dosyalarını çözmek için `python3 -m qit_solver solve <problem.json>` komutu kullanılır.)*

### HTTP API Uç Noktaları

Yerel HTTP sunucusu (`http://127.0.0.1:8000`) üzerinden P2-A rotaları doğrudan entegrasyon için kullanılabilir:

- `POST /v1/business/allocation/import`: Tekil dosya (`.xlsx`, `.zip`, `.json`) veya çoklu CSV dosyalarını yükleyip fail-closed güvenlik denetimi, Pydantic/şema ayrıştırması ve SHA-256 digest sonucunu döner.
- `POST /v1/business/allocation/solve`: Gönderilen işletme verisini bağımsız alt-süreçte CP-SAT ile çözer ve doğrulanmış sonuç paketini döner.
- `GET /v1/business/allocation/template/{kind}`: Desteklenen şablon paketini indirir. `kind` parametresi tekil CSV tabloları için `resources`, `tasks`, `costs`, `metadata`; arşiv ve paketler için `excel` (veya `xlsx`), `zip`, `json` olabilir (genel tekil bir `csv` türü bulunmaz).
- `GET /health`: Sunucu çalışma ve canlılık durumunu döner.

## Yöntem, karşılaştırma ve What-If

**Çözüm yöntemi** bölümündeki **Otomatik**, güvenlik sınırları içinde yöntem seçer. **Kesin** küçük ve uygun arama uzayında tam çözüm arar; **Klasik Sezgisel** geçerli aday üretir fakat optimum garantisi vermez. Kesin çözüm sınır dışındaysa bunu bir optimum sonucu gibi yorumlamayın. Küçük kaynak atama modellerindeki yerel kuantum simülasyonu deneysel seçenektir; varsayılan karar yöntemi değildir.

Temel sonuçtan sonra **Çözücüleri Karşılaştır** ile mümkünse kesin ve sezgisel sonuçları karşılaştırın. **What-If Analizi** ile iş gücünde seçilen bir çalışanın kapasitesini, üretimde bir makinenin kullanılabilirliğini değiştirin. Değişen senaryoyu **Temel Senaryo** ile yan yana inceleyin. Çözümsüz senaryo, mevcut temel sonucu silmez.

## Doğrulama ve bağımsız denetim

Ekrandaki `VALID`, çözümün bağımsız validator tarafından yapısal ve kısıt uygunluğu açısından onaylandığını gösterir. Amaç değeri ayrıca yeniden hesaplanır. Dışa aktarılan canonical problem ve sonuç bağımsız validator ile yeniden denetlenebilir; bu denetimde amaç bütünlüğü `MATCH` olmalıdır. `VALID` işletme varsayımlarınızın doğruluğunu veya üretim ölçeğinde performansı kanıtlamaz.

İndirilen doğrulanmış JSON ve CSV çıktılarını gerçek iş verisi gibi koruyun. Yüklediğiniz dosyalar ve çıktılar için erişim, saklama ve silme kararlarını pilot sorumlusu vermelidir.

## Sistem ve güvenlik sınırları

- **Yerel ve Tek Worker:** Desteklenen çalışma biçimi yalnızca yerel makinede (`127.0.0.1`) tek Uvicorn worker'dır. Ortak veya çok worker'lı dağıtım küresel koordinatör bulunmadığı için desteklenmez. İstisna, işletim rehberine (`deploy/pilot/PILOT_OPERATIONS_GUIDE.md`) göre kurulan kontrollü pilottur: süreç arızasına karşı her biri tek worker'lı iki ayrı örnek çalışır ve her kullanıcı bir örneğe bağlanır. Bir örnek düşerse o örnekteki kullanıcılar diğerine aktarılır ve açık oturumları kaybolur; dosyayı yeniden yüklemeniz gerekebilir (K1, #361).
- **Eşzamanlı Çözüm Sınırı ve Çözüm Sırası:** Tek Uvicorn worker süreci kapsamında aynı anda en fazla 2 aktif optimizasyon alt-süreci (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`) çalışabilir; kontrollü pilotta bu sınır örnek başınadır (iki örnekte toplam 4). Yuvalar doluysa çözüm isteğiniz reddedilmez, sıraya alınır: ekran "Çözücü doluysa sıranız gelene kadar (en çok 1 dk) beklenir" der ve istek kendiliğinden sürer. Örnek başına en çok 5 istek sırada bekler. Sıra doluysa veya 60 saniye içinde sıra gelmezse **HTTP 503 `solver_busy`** döner; biraz sonra yeniden deneyin. Bekleme sırasında sayfayı kapatırsanız isteğiniz sıradan düşer.
- **Kullanıcı Başına Tek Çözüm:** Kontrollü pilotta (kimlik modu açık) aynı anda yalnız bir çözümünüz çalışabilir veya sırada bekleyebilir. Önceki çözümünüz bitmeden yeni çözüm başlatırsanız **HTTP 409 `solve_in_progress`** ve "Önceki çözümünüz henüz bitmedi" mesajı görürsünüz; önceki çözüm bitince yeniden deneyin. Örnek yeniden başlarsa sıradaki istekler kaybolur; çözümü yeniden başlatın.
- **LLM Yorumlama ve Veri Çıkışı (varsayılan kapalı):** Sunucudaki `QIT_LLM_PROVIDER` izin listesi boşsa LLM kapalıdır; API anahtarı tek başına sağlayıcıyı açmaz. Açıksa ve "LLM ile Yorumla" kullanırsanız **açıklama metniniz dış (üçüncü taraf) bir yapay zekâ sağlayıcısına gönderilir**; metne kişisel veya gizli bilgi yazmayın. Form verisi varsayılan olarak gönderilmez: yalnız "Form verilerini de sağlayıcıya göndermeyi onaylıyorum" kutusunu işaretlerseniz (API'de `llm_data_consent: true`) ve yalnız o istek için, tanınan problem alanları gider (`metadata` hiç gitmez). Onay her istekten sonra kalkar; yanıttaki `data_sent_to_provider` verinin gidip gitmediğini gösterir. Kullanıcı adınız ve oturumunuz sağlayıcıya iletilmez. Yerel yorumlayıcı ("Yorumla") hiçbir şey göndermez.
- **Süreç İzolasyonu ve Bellek:** Her optimizasyon bağımsız bir alt-süreçte çalıştırılır. Linux `RLIMIT_AS` ile 1 GiB sanal adres tavanı (#448; önceden 512 MiB) ve varsayılan 30 saniye (yapılandırmayla en fazla 40 saniye, #412) zaman aşımı uygulanır.
- **Çözücü süre sınırları (pilot, #372):** Arayüzdeki çözüm, karşılaştırma ve What-If işlemleri CP-SAT süresini zaman aşımından türetir. Varsayılan 30 saniyelik zaman aşımında tek çözüm ve karşılaştırma en çok 25 saniye, What-If senaryosu ise iki ardışık çözüm yaptığı için çözüm başına en çok 12,5 saniye kullanır. Bu yüzden optimumun kanıtlanamadığı büyük problemlerde senaryonun temel sonucu, tek çözümde görülen sonuçtan kötü olabilir. Senaryonun kendi içindeki temel/alternatif karşılaştırması tutarlıdır, çünkü iki çözüm de aynı süreyi kullanır. Bu fark pilot için kabul edilmiştir (sahip kararı, 15 Aralık 2026). `/v1/solve` API'sinde açık `cp_sat.time_limit` verilebilir; pilot ortamında tavan 25 saniyedir (`QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS=25`), aşan istek 400 `INVALID_REQUEST` alır.
- **Kuantum Avantajı Durumu:** Sistemde kuantum üstünlüğü veya kuantum hızlanması iddiası **kesinlikle yoktur**. Birincil ve varsayılan endüstriyel çözücü motorumuz klasik Google OR-Tools CP-SAT'tır.

Bilinen sınırlar için [sürüm notlarına](release_notes_v0.1.0.md), gerçek veriyle kontrollü deneme için [pilot kontrol listesine](pilot_checklist_tr.md) bakın.
