# Task 27C-B — takvim editörü uygulaması

Durum: **IMPLEMENTATION REVIEW PENDING / READY_FOR_REVIEW**. E01–E20 çalışan uygulama kanıtları [ayrı rapordadır](task27cb_acceptance_evidence.md). Bu kayıt nihai kabul kararı değildir. Üç 27C-B tasarım belgesi ve Task 27C-A kabul kayıtları korunmuştur.

## Uygulanan bileşenler

- `production_editor.py` manuel girdiyi ve CSV/XLSX v2 snapshot kaynağını aynı canonical modele bağlar. Editör yalnız `machine_calendars`, `horizon` ve sabit `time_unit=minute` alanlarını değiştirir; iş/makine sırası, süre, uygunluk, release/due ve diğer alanlar kayıpsız kalır. Zamanlar JSON wire'da kanonik onluk string ve güvenli tamsayı olmalıdır. `available=[]` ve bitişik `[start,end)` aralıkları korunur.
- `SnapshotStore` oturumdaki tek slotta `EDITING → PREVIEWED → APPROVED` geçişlerini kilit altında yapar. Sunucu revizyonu, epoch ve sekme UUID'si vardır. 422 EDITING ID'sini/revizyonunu korur, aynı revizyonla düzeltilmiş gövdeyi kabul eder; ikinci eşzamanlı preview 409 alır. Draft/preview/approval TTL 1800/300/1800 saniyedir. Eski preview/approval/operation ID'ler kapatılır. Epoch kayıtları aktif sahipleri koruyan 64 oturum sınırına, eski operation bağı oturum başına 4096 sınırına tabidir.
- API `/editor/state`, `/start`, `/preview`, `/canonical` yollarını sağlar. JSON akışı 2 MiB'de, canonical snapshot ayrı 2 MiB'de durdurulur. Bozuk wire 400, stale/yanlış sekme 409, gövde/kapasite 413, konumlu alan/aralık hatası 422 verir. Önizleme doğrulaması threadpool'da çalışır; kilitli rezervasyon eşzamanlı isteği ayırır.
- Solve, compare ve What-If onay/epoch/sekme/digest'i hesaplama başında ve yanıt öncesinde sunucuda denetler. Packet yazımı son denetimle aynı kilittedir; export güncel packet ve operation ID'yi kilit altında okur. Eski legacy invalidate ile editör start yarışı atomik olarak kapatıldı. Geç compare örneği sunucuda 409, ağda beklemiş 200 ise UI revizyon süzgecinde atılır.
- Web editörü makine ve available/maintenance seçimi, aralık ekleme/düzenleme/silme, ufuk, 50 satır sayfalama, alan hatası/odak, klavye erişimi ve kaydedilmemiş değişiklik uyarısı sağlar. Aynı çerezli sekmeler `BroadcastChannel`, 2 saniye yoklama, focus/visibility ve her karar öncesi kontrolle korunur. Eski yanıt B'nin yeni onayını kapatmaz. Belirsiz start/preview/approve/invalidate sonucu, yenileme ve restart eski onaya dönmez. İptal, uçuşta tamamlanan preview sonrası güncel epoch'u yeniden okuyup atomik geçişi tekrar dener. İstemci digest sıralaması Python'un Unicode kod noktası sırasıyla eşleşir; BMP/ek düzlem makine kimliği Chrome'da sınandı.

## Doğrulama

- E01–E20: [kanıt raporunda](task27cb_acceptance_evidence.md) **20 PASS**; gerçek Chrome/localhost gerektirenler mock ile PASS sayılmadı. Task 27C-A v2 regresyonuyla son birleşik dar koşu **108 passed, 2 warnings**; yanlış import kaynak türü ve Unicode digest bu koşuda doğrulandı.
- Gerçek Chrome 148.0.7778.215, Linux x86-64, Intel i7-13650HX (20 mantıksal CPU), 23 GiB RAM, 1280×800; 128 makine/2048 aralık, 5 ısınma + 30 örnek: ilk render p95 **9,5 ms**, makine geçişi **1,9 ms**, sayfa geçişi **2,3 ms**, ekle/sil odağı **17,3 ms**, **448 DOM düğümü**. Hedefler sırasıyla 200/200/200/100 ms ve 1200 düğümdür. Bunlar pilot UI ölçümleridir, üretim kapasitesi garantisi değildir.
- Tam `python3 -m pytest -q` **676 passed, 1 skipped, 20 warnings**. Sonrasında yapılan import kaynak türü/ID eşleme ve Unicode sıralama sıkılaştırmaları birleşik dar pakette ve gerçek Chrome'da ayrıca geçti. İlk tam koşudaki eski XLSX ZIP şablon bayt karşılaştırması bir kez hata verdi; hedefli tekrar ve sonraki tam koşular geçti. Bu aralıklı eski test sonucu ayrıca raporlandı.
- `node --check` üç web betiği, Python sözdizimi ve `git diff --check` geçti. Kaynak limitleri test geçirmek amacıyla değiştirilmedi.

## Açık risk

Gerçek işletme verisi, cihaz çeşitliliği ve çok worker işletimi bu görevin kapsamı dışında kalır. Mevcut 27C-A tek worker/localhost ve import kaynak sınırları korunur. İnsan incelemesi, nihai tasarım veya uygulama kabulü için gereklidir.
