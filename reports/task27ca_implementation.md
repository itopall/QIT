# Task 27C-A — CSV/XLSX v2 uygulaması

Durum: **IMPLEMENTATION REVIEW PENDING**. Üretim kabulü verilmedi. Task 27C-B takvim editörü kapsam dışıdır. Başlangıç `main` HEAD: `c52d69e1268842909627b56debe91f2af3936c0e`. Önceden mevcut üç 27C-A tasarım belgesi korunmuştur.

## Uygulanan zincir

- `production_v2.py`: dört CSV dosyası veya dört sayfalı XLSX; ham OOXML hücre türü/token denetimi, atomik şema/hücre/çapraz başvuru/takvim doğrulaması ve Task 27A canonical modeli. `schema_version=2` girdide zorunlu, canonical nesnede bulunmaz; `minute`, `horizon`, `machine_calendars`, boş available, sıra ve aralık uçları korunur. V1 ayrıştırıcısı ve endpoint'i değiştirilmedi.
- `production_v2_execution.py` ve `production_v2_worker.py`: import tek ayrı Linux alt süreçte yapılır; CPU 5 s, sanal adres alanı 512 MiB, wall 10 s ve eşzamanlılık 1. Alt süreç sonlandırıldığında ana API ayakta kalır.
- `production_v2_snapshots.py`: canonical baytlar sunucuda değişmez tutulur; 256 bit rastgele önizleme/onay kimlikleri, SHA-256, HttpOnly SameSite=Strict oturum çerezi, 300/1800 s kesin TTL, tek kullanımlık onay, oturum başına tek aktif kayıt, 8 aktif/64 tombstone. İlk geçersizleştirme çağrısı önizlemeden önce oturumu kurar. Yeni preview başlangıçta eski nesneyi geçersiz kılar; kuşak sayacı geciken isteğin geri gelmesini engeller. Yeniden başlatma bellekteki depoyu siler ve eski kimlik 409 NOT_FOUND olur.
- `api.py`: `/preview`, `/approve`, `/invalidate`, `/decision/{solve,compare,scenario,export}`, v2 şablonları. Onay ve karar istemciden canonical problem almaz. Solve/compare/What-If aynı sunucu baseline'ını kullanır; JSON export sunucuda saklanan onaylı karar paketinden üretilir.
- Web: v2 dosya seçimi, kaynaklı hata, salt okunur takvim/ufuk önizlemesi, ID/özetle onay, onaylı karar ve indirme. Dosya/akış değişimi yerel sonucu ve sunucu handle'ını geçersiz kılar; gecikmiş JSON export yanıtı değişimden sonra indirilmez. V1 manuel giriş seçeneği korunur.

## Kaynak ve hata sözleşmesi

| Sınır | Uygulanan değer | Denetim | Aşım |
| --- | ---: | --- | --- |
| Tek CSV/XLSX | 2.000.000 B | API okuması ve parser girişi | 413 `IMPORT_FILE_LIMIT` / `IMPORT_ZIP_LIMIT` |
| Multipart toplamı | 5.000.000 B | API akışı | 413 `IMPORT_BODY_LIMIT` |
| CSV satırları | 128/128/2048/1 | tablo okuma | 413 `IMPORT_ROW_LIMIT`; metadata biçim hatası 422 |
| CSV kayıt | 32.768 B | fiziksel okuma | 413 `IMPORT_TEXT_LIMIT` |
| Toplam hücre | 8.976 | CSV/XLSX okuma | 413 `IMPORT_CELL_LIMIT` |
| Hücre/toplam metin | 4.096 / 2.000.000 B | hücre sayacı | 413 `IMPORT_TEXT_LIMIT` |
| ZIP açılımı/üye | 12.000.000 / 8.000.000 B | ZIP ön denetimi ve stream | 413 `IMPORT_ZIP_LIMIT` |
| ZIP üyesi/oranı | 128 / 200:1 | ZIP ön denetimi | 413 `IMPORT_ZIP_LIMIT` |
| CPU/wall/AS | 5 s / 10 s / 512 MiB | Linux alt süreç | 413 `IMPORT_RESOURCE_LIMIT` |
| Eşzamanlı import | 1 | API import kapısı | 429 `IMPORT_BUSY` |
| Aktif/tombstone/snapshot | 8 / 64 / 2 MiB | kilitli depo | 413 `SNAPSHOT_CAPACITY` |
| Preview/onay TTL | 300 / 1800 s | monotonic saat | 409 `PREVIEW_EXPIRED` / `APPROVAL_EXPIRED` |

Yapısal multipart/JSON 400, veri şeması ve hücre hatası 422, snapshot durum uyuşmazlığı 409'dur. Import hata zarfı `{valid:false, canonical_problem:null, code, issues, counts}` biçimindedir. Karar API'si mevcut `{error:{code,message}}` zarfını sürdürür. Multipart tekrarı `multi_items()` ile sayılır. Kaynak konumu issue içinde `file`, `sheet`, `row`, `column`, `cell`, `field` alanlarıyla iletilir.

## Kesinlik ve kanıt sınırı

XLSX numeric zaman hücresi ham OOXML'de kanonik tamsayı token'ı ve en çok 15 basamak ise kabul edilir. Text zaman hücresi kanonik ondalık tamsayı ve en çok `2^53−1` ise kabul edilir. Formül, bool, kesirli, negatif, NaN/Inf ve belirsiz numeric değerler açıkça reddedilir. Excel'in daha önce yuvarladığı özgün kullanıcı niyeti geri çıkarılamaz; bu nedenle 16 basamaklı numeric değer kabul edilmez.

Küçük CSV/XLSX örneğinde canonical eşitlik ve SHA-256, 128/128/2048 satırlı 8.976 hücrelik CSV HTTP örneği, gerçek alt süreçte wall/bellek/CPU sınırlaması ve API sağlığı doğrulandı. Kabul kapsamı yeniden çalışmasında tek üretim kodu düzeltmesi yapıldı: çakışan veya sırasız takvim aralığının 422 issue mesajı önceki çelişen satırı da gösterir (`production_v2.py`, `_process`). Karşı örnek iki M1 available satırıdır: `[0,2)`, `[0,2)`; ikinci satırın hatasında önceki satır 2 belirtilir. Dar regresyon `test_a10_a16_half_open_and_invalid_intervals` ile geçti.

Adversarial kaynak sınırlarının tüm `B−1/B/B+1` kombinasyonları henüz çalıştırılmadı; bu tavanlar ölçülmüş sürdürülebilir kapasite iddiası değildir. Ayrıntılı vaka durumları [kabul kanıtında](task27ca_acceptance_evidence.md).

## Final kabul boşlukları için ek çalışma (2026-10-10)

- `production_import.js`: Dosya değişince yeni preview düğmesi önceki ağ yanıtını beklemeden açılır; eski isteğin `finally` bloğu yeni isteğin düğme durumunu değiştirmez. Onay yanıtı kaybolur veya ret gelirse preview, model, çözüm ve indirme temizlenir; yeni önizleme gerekir.
- `app.js`: V2 karar isteklerinden biri reddedilir ya da yanıt kaybolursa yalnız o isteğin bağlı olduğu güncel approval temizlenir. Böylece TTL sonrası eski JSON/çözüm erişilebilir kalmaz; gecikmiş eski istek yeni approval'ı silemez.
- `production_v2.py`: Ufku aşan calendar bitişinin kaynak issue sütunu `start` yerine `end` olur. Minimal karşı örnek `calendar.csv` satır 3 `M1,maintenance,4,11`, metadata ufuk 10; kök neden `_process` içindeki birleşik aralık koşulunun her durumda `start` raporlamasıydı.
- Yeni Chrome/localhost testi gecikmiş preview yanıtı, 300/1800 s kesin TTL, bağlantı kesintisi, sunucuda tamamlanan fakat yanıtı kaybolan onay, replay ve yeni preview ile toparlanmayı kapsar. Linux işçi testlerinde CPU/wall/AS aşımı sonrası PID'nin reaped olduğu ve import slotunun boşaldığı doğrulanır.
- A17/A18 tüm sayısal eşik kombinasyonları henüz kapanmadı. Nihai kabul kararı verilmedi; durum **IMPLEMENTATION REVIEW PENDING** kalır.

## A17/A18 sınır kanıtı kapanışı (2026-10-10)

Yeni `tests/test_task27ca_boundaries.py` gerçek CSV/XLSX dosyaları, multipart HTTP ve gerçek Linux alt süreçleriyle yalnız A17/A18'in açık alt koşullarını ölçer. Üretim limitleri ve uygulama kodu değiştirilmedi. Tek CSV ve XLSX dosyası 2.000.000 B, ZIP açılımı 12.000.000 B, tek üye 8.000.000 B, üye sayısı 128, oran 200:1, satırlar, hücre metni/toplam metin ve 2 MiB canonical snapshot için alt/tam/üst eşik doğrulandı. Aktif kayıt 7/8/9, tombstone 63/64/65 ve tek işçi slotu gerçek HTTP ile ölçüldü. OS alt süreç sınırları çocukta okundu; alt ve üst iş yükleri, reaped PID, boş slot ve API sağlığı doğrulandı.

Yapısal etkileşimler bağımsız testlerle kaydedildi: metadata sıfır satır geçerli olamaz; tam geçerli şema en çok 8.976 hücre üretir, 8.977'nci hücrede satır/şema sınırı önce çalışır; 2 MB toplam metin sınırındaki geçerli dört CSV'nin kodlanmış üst sınırı multipart dahil 5 MB'dan küçüktür; 32.768 B CSV fiziksel kayıt tavanı geçerli tek satır hücre şeklinin üstündedir. Bu noktalarda gerçek HTTP koruyucusu ayrıca denendi. Ayrıntılı envanter, ölçülen baytlar ve hata kodları [kabul kanıtındadır](task27ca_acceptance_evidence.md).

A17/A18 için yeni kusur veya limit değişikliği yoktur. İncelemeye hazırlık **READY_FOR_REVIEW**; Task 27C-A proje durumu **IMPLEMENTATION REVIEW PENDING** ve nihai kabul kararı verilmedi.

## Bağımsız inceleme kusurlarının giderilmesi (2026-10-12)

Bağımsız inceleme A08/A24'te eşzamanlı What-If yanıtlarının ters sırada tamamlanmasıyla yanlış senaryo JSON'u indirilmesini, A20'de modelin makine başına 128 aralık sınırı reddinin kaynak satırını kaybetmesini gösterdi. Önceki kabul kayıtları tarihsel başlangıç kanıtıdır; bu bölüm düzeltmeyi kaydeder.

- V2 senaryo isteği artık UUIDv4 `operation_id` taşır. Snapshot deposu onay başına yalnız güncel kimliği kabul eder; yeni istek eski kimliği ve paketini geçersiz kılar. Senaryo export'u seçili kimliği zorunlu ister. Eski/tekrar kullanılan kimlik, farklı oturum, farklı onay ve süresi dolmuş onay 409 ile kapanır. UI son başlatılan kimliği izler; geciken eski isteğin hatası güncel sonucu temizlemez. Baseline canonical baytları değişmez.
- Parser her takvim aralığının gerçek kaynak satırını saklar. Canonical model makine başına 128 `available` veya `maintenance` sınırını reddettiğinde, tanı eşlemesi ilgili 129'uncu aralığın `end` hücresini ve `calendar` alanını raporlar. Sınır doğrulamasının otoritesi `scheduling.py` içinde kalır; parser yalnız model reddinin kaynak konumunu bulur. CSV `calendar.csv`, XLSX `workbook.xlsx:calendar` kaynağı kullanılır. Hatalı canonical snapshot yaratılmaz.

Yeni kanıt: gerçek Chrome/localhost üzerinde A başlatıldı, B başlatıldı, B önce tamamlandı, A 409 ile döndü; UI B'yi gösterdi ve indirilen JSON'un `operation_id`, senaryo içeriği ve baseline'ı bağımsız parse ile B'ye eşit bulundu. CSV/XLSX için 128/129 `available` ve 128/129 `maintenance` örnekleri, replay/oturum/baseline/TTL reddi, normal senaryo ve compare regresyonları testlere eklendi. Son doğrulama sayıları `task27ca_acceptance_evidence.md` ek bölümündedir. Nihai kabul verilmedi.
