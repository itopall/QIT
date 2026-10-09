# Task 26 — İş problemi ve ürün uyumu değerlendirmesi

Durum: **ACCEPTED / CLOSED** (Task 26 analizi). Bu analiz ürün kabulü veya gerçek veri pilot sonucu değildir. Başlangıçta `main`, `HEAD` ve `origin/main` aynı `45957a3092a16b8809365dbf7b9acbcb10fa0fd7` commitindeydi; çalışma ağacı temizdi. Task 24 ve 25 kabul durumları korunur. Ayrıntılı [yetenek matrisi](task26_capability_matrix.md), [pilot tasarımı](task26_pilot_design.md) ve [yol haritası](task26_roadmap.md) bu değerlendirmeyi tamamlar.

## Tamamen sentetik işletme senaryosu

Varsayımsal **Mavi Parça Atölyesi** bir gün içinde CNC-A, CNC-B ve Lazer-L makinelerine altı bağımsız üretim emri yerleştirir. Tek zaman birimi dakikadır ve `t=0` 08.00'dir. İşlem süreleri ve uygunluk aşağıdaki gibidir; `—` makine uygunsuzdur. Bunlar gerçek müşteri verisi veya gözlem değildir.

| Emir | CNC-A | CNC-B | Lazer-L | Hazır olma | Teslim hedefi | İşletme önceliği |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| E01 | 50 | 60 | — | 0 | 120 | normal |
| E02 | 45 | — | — | 0 | 110 | yüksek |
| E03 | — | — | 35 | 0 | 100 | normal |
| E04 | 40 | 55 | — | 30 | 160 | normal |
| E05 | — | — | 50 | 20 | 130 | yüksek |
| E06 | 30 | 40 | — | 0 | 180 | normal |

Vardiya 08.00–12.00 (0–240); CNC-A bakım duruşu 09.20–10.00 (80–120). Siparişler tek operasyonlu varsayılmıştır; gerçek rota veya stok varsayılmamıştır. Bu küçük örnek yalnızca model uyumunu açıklamak içindir, çözülmüş pilot sonucu değildir.

| Gereksinim | QIT karşılığı | Durum |
| --- | --- | --- |
| Üretim emirleri, makineler, süreler, uygunluk | Kanonik `jobs`, `machines`, `processing_times`, `job_eligibility` | SUPPORTED |
| Hazır olma zamanı | Kanonik `release_times`; basit form/CSV aktarmaz | PARTIAL |
| Teslim hedefi | `due_dates` saklanır; amaç ve validator uygulamaz | PARTIAL |
| CNC-A bakım aralığı ve vardiya sonu | Zaman penceresi alanı veya doğrulaması yok | UNSUPPORTED |
| E02/E05 önceliği | Sıralama ve amaçta ağırlık yok | UNSUPPORTED |
| Bir makinede eşzamanlı iki iş olmaması | Validator ve solver uygular | SUPPORTED |

Bu senaryonun **tam işletme planı** mevcut QIT ile güvenilir biçimde üretilemez. Bakımı `machine_unavailable` ile tüm gün kapatmak veya süreleri şişirmek iş kuralını değiştirir; böyle bir dönüştürme geçerli eşdeğer model sayılmaz. Teslim tarihinin saklanması da zamanında teslim garantisi değildir.

## Kritik ürün boşlukları

Kanıt düzeyi: **KOD** = doğrudan mevcut uygulamada gözlenen; **SENTETİK** = Task 25 veya bu örnekten sınırlı çıkarım; **HİPOTEZ** = gerçek veriyle henüz doğrulanmamış iş değeri/etki. Karmaşıklık göreli geliştirme tahminidir, süre veya bütçe taahhüdü değildir.

| Boşluk | İşletme önemi ve kullanıcı etkisi | Teknik engel | Çözüm yaklaşımı | Karmaşıklık / öncelik | Kanıt |
| --- | --- | --- | --- | --- | --- |
| Vardiya ve bakım penceresi | Bakımda üretim veya vardiya dışı bitiş operasyonel planı geçersiz kılar | Modelde makine takvimi yok; validator yalnızca işler arası çakışmayı denetler | Açık makine kullanılabilirlik aralıkları, takvim doğrulaması ve takvime duyarlı iki klasik solver; içe aktarma ile aynı kural | Yüksek / P0 | Engel: KOD (`scheduling.py:18-27,143-195`); etki: HİPOTEZ |
| Teslim tarihi ve öncelik | Acil sipariş gecikebilir; makespan tek başına hizmet düzeyini ölçmez | `due_dates` saklanır ama değerlendirilmez; ağırlık yok | Gecikme KPI'sı ve ayrı, açıkça seçilen hedef/kısıt politikası; validator karşılığı | Orta-yüksek / P1 | Engel: KOD (`scheduling.py:84-91,189-195,245-263`); fayda: HİPOTEZ |
| Çok adımlı rota ve hazırlık süresi | Gerçek emirler birden çok işlem ve kurulum gerektirebilir; yanlış kapasite hesabı doğar | İş başına tek süre, öncelik ilişkisi/setup yok | İşletme keşfi sonrası ayrı model kapsamı; MVP şemasına sessiz alan eklememe | Çok yüksek / P2 | Engel: KOD (`scheduling.py:18-27`); yaygınlık: HİPOTEZ |
| İçe aktarma ile kanonik model arası fark | Planlayıcı release/due bilgisini elle JSON'a aktarmak zorunda kalır; veri kaybı riski | Üretim şablonu üç iş alanıyla sınırlı | Yeni desteklenen alanları şablon, önizleme ve formda görünür kılma; bilinmeyen sütunu açık hata | Orta / P1 | Engel: KOD (`production_import.py:18,133-145`); etki: HİPOTEZ |
| Ölçek ve karşılaştırıcı kanıtı | Çözüm süresi ve kalite beklentisi belirlenemez | Kesin tarama üst sınırı; Task 25 yalnızca küçük sentetik örnek ve round-robin referans | Dondurulmuş gerçek veri örneklemiyle, güçlü mevcut işletme planı ve bağımsız denetçi eşliğinde gölge pilot | Orta / P0 kanıt kapısı | Sınır: KOD + SENTETİK (`task25_pilot_acceptance.md`); gerçek sonuç: HİPOTEZ |
| İş gücü saat/çalışma kuralları | İş sayısı kapasitesi süre yükünü ve mevzuatı temsil etmez | Kapasite tam sayı görev adedi; iş gücü modeli yalnızca maliyet/skill | İkincil kullanım için ayrı ihtiyaç keşfi ve saat bazlı doğrulayıcı tasarımı | Yüksek / P2 | Engel: KOD (`workforce.py:96-172`); değer: HİPOTEZ |

## Ürün uyumu kararı için öneri

QIT bugün **bağımsız, tek operasyonlu, takvimsiz paralel makine problemleri** için yerel karar desteği adayıdır. `VALID` yalnızca kodda tanımlı kısıtlara uygunluğu gösterir (`qit_solver/scheduling.py:143-195`). Gerçek üretim planlaması için takvim ve teslim gerekleri karşılanmadan o etiketi işletme açısından uygunluk olarak sunmamak gerekir. Öncelik: P0 takvim/kural doğrulaması ve kontrollü kanıt kapısı, sonra P1 teslim hedefleri ile veri yüzeyleri, ardından ihtiyaç kanıtına göre rota/setup veya iş gücü genişlemesi. Task 26 incelemesi bu analizi kabul ederek kapattı; ürün veya gerçek veri pilotu kabulü değildir.
