# Task 27C-A — uygulama kabul kanıtı

Durum: **IMPLEMENTATION REVIEW PENDING**; inceleme hazırlığı **READY_FOR_REVIEW** (24 PASS, 0 NOT_TESTED). Bu kayıt nihai kabul kararı değildir. Tasarım kriterleri [A01–A24 matrisinde](task27ca_acceptance_matrix.md) değişmeden durur. `PASS` yalnız bütün zorunlu alt koşulları doğrulanan vaka için kullanıldı; kalan alt koşul `NOT_TESTED` statüsünü korur. Kanıt testleri: `tests/test_task27ca_boundaries.py`, `tests/test_task27ca_v2.py`, `tests/test_task27ca_web.py`, `tests/test_task27ca_final_browser.py` ve mevcut v1/Task 27B regresyonları.

| Vaka | Durum | Çalışan bağımsız kanıt / eksik alt koşul |
| --- | --- | --- |
| A01 | PASS | Dört CSV canonical ve SHA-256; 128 makine/128 iş/2048 aralık HTTP üst sınırı. |
| A02 | PASS | Dört sayfalı XLSX, CSV ile canonical eşitliği; ham OOXML numeric tür/token politikası ayrı sayı testinde. |
| A03 | PASS | `2^53−1` CSV ve XLSX text eşitliği; `parse_problem_dict→to_dict` roundtrip ve digest. |
| A04 | PASS | Gerçek Chrome önizlemesinde ufuk, minute, bakım, özet; çözüm onaydan önce kapalı; kaynaklı hata DOM'da. |
| A05 | PASS | Gerçek Chrome/localhost üzerinde ilk import yanıtı bekletildi, ikinci kullanıcı niyeti 200 ile tamamlandı, ilk istek sonra 409 `PREVIEW_STALE` oldu. DOM yalnız ikinci digest/ID ile kaldı; önceki preview ID onayı 409. |
| A06 | PASS | Dosya değişimi sonrası çözüm/onay kapanır; API invalidate sonrası eski onay 409. |
| A07 | PASS | Exact ve heuristic geçerli aday; küçük örnekte bağımsız tamsayı başlangıç oracle'ı ve validator; boş takvimde ayrı kanıt/heuristic hata ayrımı. |
| A08 | PASS | Aynı onay ID ile solve/compare/What-If; sunucu JSON export yeniden parse ve baseline eşitliği. |
| A09 | PASS | Sıfır calendar ve available'ı bütünüyle tüketen maintenance ayrı HTTP import/solve fixture'larıyla 200→422 exact `NO_FEASIBLE_SCHEDULE`, heuristic `HEURISTIC_NO_SCHEDULE`; bağımsız boş pencere hesabı. |
| A10 | PASS | `[0,2)`, `[2,5)`, bakım `[2,4)` import 200; bağımsız candidate validator başlangıç 1/2/4 için VALID/INVALID/VALID; dışarı taşan bakım 422. |
| A11 | PASS | Mevcut v1 import/test paketi geçti; v1 CSV şablon baytları ve XLSX sayfaları denetlendi, iki dosyalı eski API açık. |
| A12 | PASS | İki v2 CSV hem v2 hem eski yolda ret; dört CSV eski yolda ret; dört sayfalı XLSX eski yolda ret; karma workbook/CSV v2 yolda 400; canonical yok. |
| A13 | PASS | Eksik, fazla, karma, yanlış uzantı, metin alanı ve yinelenen `jobs` gerçek multipart isteklerinde 400; eski preview yeni hatalı istekle 409 oldu; kısmi snapshot yok. |
| A14 | PASS | Dört tablo boyunca eksik/fazla/yer değiştirmiş/yinelenen başlık varyantları; metadata 0/2 satır ve yanlış schema_version 422 `INVALID_IMPORT_SCHEMA`, kaynak issue ve canonical yok. |
| A15 | PASS | Normalize eşdeğer kimlik, bilinmeyen calendar makinesi/tür, uygunluk dışı makine ve süre anahtar uyumsuzluğu 422; dosya/sütun issue doğrulandı. |
| A16 | PASS | Yinelenen/sırasız/çakışan, negatif, eşit/ters uç ve bakımın available dışına çıkışı 422; çelişen önceki satır 2 mesajda; canonical yok. |
| A17 | PASS | Gerçek CSV/XLSX ve HTTP: dosya, makine/iş/takvim/metadata satırları, hücre metni/toplam metin, 2 MiB canonical snapshot, 7/8/9 aktif kayıt, 63/64/65 tombstone ve 1/2 işçi slotu doğrulandı. 5 MB geçerli dört CSV gövdesinin, 8.977. hücrenin ve metadata sıfır satırının yapısal engelleri ayrı testle kanıtlandı; ilgili koruyucular doğrudan ve HTTP üzerinden denendi. Ayrıntı aşağıdaki sınır envanterinde. |
| A18 | PASS | Gerçek XLSX ve HTTP: açılmış toplam 11.999.999/12.000.000/12.000.001 B, tek üye 7.999.999/8.000.000/8.000.001 B, 127/128/129 üye ve 200:1 oran çevresi kabul/kabul/413; duplicate/CRC/kesik ZIP 422. Linux alt süreçte CPU 5 s, wall 10 s ve AS 512 MiB değerleri çocukta okundu; alt iş yükleri 200, aşım 413, PID reaped, slot boş ve `/health` 200. Ayrıntı aşağıdaki sınır envanterinde. |
| A19 | PASS | CSV güvenli sınır, XLSX numeric 15/16 basamak, text `2^53−1`/`2^53`, önceden yuvarlanmış 16 basamak token, bool/formül/bozuk tür/kesirli/negatif/NaN/Inf/whitespace/leading zero; ham OOXML token ve CSV/XLSX canonical eşitliği. |
| A20 | PASS | Takvim `end=11`/`horizon=10` gerçek CSV kaynağı `calendar.csv:3:end` 422 `INVALID_IMPORT_CELL`; bağımsız bozuk canonical doğrudan 400 `INVALID_PROBLEM`, intake 422 `INTAKE_INVALID`; işçi arızası 500 `INTERNAL_ERROR`, API sağlıklı. |
| A21 | PASS | Gerçek Chrome/localhost ve kontrollü sunucu monotonic saatinde preview `T+299` onayı, `T+300` 409 `PREVIEW_EXPIRED`; approved `T+1799` solve, `T+1800` 409 `APPROVAL_EXPIRED`. DOM model/çözüm/indirmeyi temizledi. Önceki CSV/XLSX E2E ve ikinci oturum sahipliği kanıtı korundu. |
| A22 | PASS | Chrome/localhost onay isteği bağlantı reddi ve sunucu 200 onayından sonra yanıt kaybı ayrı denendi. Belirsiz onayda UI ID/model/çözüm/indirme temizlendi; tekrar onay 409, eski approval export 409; yeni preview→approve→solve geçti. Önceki restart ve dosya değişimi kanıtı korundu. |
| A23 | PASS | Gerçek Chrome'da v1 manuel forma aktarım→doğrulama→solve→JSON, v2 salt okunur onay→solve ve v1'e dönüş→solve→JSON; ilk/son v1 problem eşit, v2'ye geçişte eski indirme DOM'dan silindi. |
| A24 | PASS | Chrome baseline ve senaryo JSON indirmesi bağımsız parse edildi; `packet.problem`/`baseline.problem`, ufuk, minute, takvim ve outcome eşit; hedef değişince senaryo DOM temizlendi ve JSON tekrar baseline oldu. |

## Kaynak çalışma kanıtı

- 128/128/2048 geçerli CSV önizlemesi HTTP 200 verdi; toplam 8.976 hücre için sayaç `8.976` kabul ve `8.977` ret verdi. Bir fazla calendar satırı 413 `IMPORT_ROW_LIMIT`.
- Tek dosya `2.000.001` B 413; `2.000.000` B ve altı dosya limitini aşmadı (içerik başka doğrulamaya takılır). Dört `1.300.000` B parça toplam multipart sınırında 413 `IMPORT_BODY_LIMIT`. Hücre `4.097` B ve toplam metin aşımı 413.
- ZIP: 129 üye, 8 MB tek üye üstü, 12 MB toplam açılım üstü, 200:1 üstü, yinelenen ad ve CRC bozulması ilgili `IMPORT_ZIP_LIMIT`/422 `INVALID_XLSX_ARCHIVE` döndürdü. Traversal, symlink ve encrypted flag 422 döndürdü.
- Gerçek Linux alt süreçte uyku wall timeout'a, 600 MiB tahsis AS limitine ve sonsuz döngü CPU limitine takılıp 413 `IMPORT_RESOURCE_LIMIT` verdi; her denemeden sonra `/health` 200 kaldı. Eşzamanlı ikinci import 429 `IMPORT_BUSY`.
- 2026-10-09 tasarım ölçümü (üretim parser'ı değil): 128/128/2048 XLSX 45.955 B sıkıştırılmış, 741.865 B açılmış, 12 ZIP üyesi, openpyxl okuma yaklaşık 0,0784 s, üretim dahil tepe RSS yaklaşık 48.084 KiB. Bu değerler kaynak tavanlarının tam adversarial kapasitesini doğrulamaz.

## Yeniden çalışma kanıtı ve açık alt koşullar

### Önceki turun 16 açık vakanın alt koşul dökümü (tarihsel başlangıç kaydı)

| Vaka | Ayrı alt koşullar ve sonuç |
| --- | --- |
| A05 | İki HTTP preview ters bitişi **PASS**; eski ID/digest 409 **PASS**; güncel tek onay/replay/sahiplik **PASS**; dosya değişimi sonrası solve 409 **PASS**; geç HTTP yanıtının Chrome DOM reddi **NOT_TESTED**. |
| A09 | Sıfır calendar **PASS**; maintenance tüm available'ı tüketir **PASS**; exact kanıtlı sonuçsuz/heuristic kanıtsız ayrımı **PASS**. |
| A10 | Bitişik yarı açık available pencereleri **PASS**; sınırdaki aday validator **PASS**; bakım kesişimi ret **PASS**; available dışı bakım 422 **PASS**. |
| A12 | İki dosyalı v2 başlığının eski/yeni yolda ret **PASS**; dört CSV eski yolda ret **PASS**; dört sayfalı XLSX eski yolda ret **PASS**; karma mod canonical yok **PASS**. |
| A13 | Eksik/fazla/karma alan **PASS**; ham gövdede yinelenen jobs **PASS**; yanlış uzantı/metin alanı **PASS**; hata sonrası kısmi snapshot yok **PASS**. |
| A14 | Her dört tabloda eksik/fazla/yer değiştirmiş/yinelenen başlık **PASS**; metadata 0/2 satır ve yanlış sürüm **PASS**; kaynak issue/canonical yok **PASS**. |
| A15 | Normalize eşdeğer ad **PASS**; bilinmeyen takvim makinesi/türü **PASS**; süre anahtarı ve uygunluk uyuşmazlığı **PASS**; kaynak issue **PASS**. |
| A16 | Yinelenen/sırasız/çakışan aralık **PASS**; negatif/eşit/ters uç **PASS**; bakım vardiya dışında **PASS**; önceki çelişen satır mesajı **PASS**. |
| A17 | Hücre/metin sayaç B−1/B/B+1 **PASS**; 2 MiB snapshot B−1/B/B+1 **PASS**; dosya/body/satır/snapshot sayısı/tombstone için bütün B−1/B/B+1 HTTP fixture'ları **NOT_TESTED**; geçerli tam eşik fixture'ı bazı şema kombinasyonlarında kurulamadı. |
| A18 | ZIP aşım/bozuk arşiv türleri **PASS**; gerçek CPU/wall/AS aşımı ve API sağlığı **PASS**; tek import/429 **PASS**; ZIP ve OS limitlerinin bütün B−1/B/B+1 fixture'ları **NOT_TESTED**. |
| A19 | Numeric/text hücre ayrımı, 15/16 basamak, güvenli tamsayı sınırı, önceden yuvarlanmış token **PASS**; formül/bool/bozuk tür/kesirli/negatif/NaN/Inf/whitespace/leading zero **PASS**; CSV/XLSX canonical eşitliği **PASS**. |
| A20 | İstemci problem alanı 400 **PASS**; yapay iç kayıt import 422, doğrudan canonical 400, model 422 üçlü ayrımı **NOT_TESTED**. |
| A21 | CSV/XLSX Chrome uçtan uca, compare/What-If/JSON ve ikinci oturum sahibi **PASS**; depo saatinde preview/approval TTL **PASS**; gerçek Chrome TTL sınırı **NOT_TESTED**. |
| A22 | Hatalı→iyi dosya, iyi→hatalı dosya, eşzamanlı eski preview ret, gerçek server restart **PASS**; ağ kesintisi sonrası belirsiz approval ve gecikmiş yanıtın Chrome DOM reddi **NOT_TESTED**. |
| A23 | V1 manuel forma onay/çöz/JSON→v2 salt okunur onay/çöz→v1 tekrar çöz/JSON **PASS**; v1 problem eşitliği ve eski download temizliği **PASS**. |
| A24 | Baseline/senaryo JSON indirme, bağımsız parse, problem/takvim/ufuk/minute/outcome **PASS**; hedef değişiminde eski senaryo indirmesinin temizlenmesi **PASS**. |

- Gerçek Chrome/Linux localhost sunucusunda CSV v2 ve XLSX v2 akışlarının her biri solve, compare, What-If ve indirilen JSON'un bağımsız parse edilmesini geçti. Ayrı Chrome context'i approval sahipliğinde 409 `APPROVAL_OWNER_MISMATCH` verdi. Aynı localhost süreci durdurulup yeniden açıldı; eski approval 409 `APPROVAL_NOT_FOUND` verdi. V1→v2→v1 ardışık akışında v1 problem paketleri eşitti.
- Snapshot zaman sınırları `SnapshotStore(clock=...)` ile tam 300/1800 saniyede 409 olarak doğrulandı. Bu bir gerçek tarayıcı zaman geçişi değildir. Gerçek HTTP server restart testi depo yeniden yaratma mock'una dayanmaz.
- Gerçek Linux alt süreçte CPU, wall ve AS aşımı sonrası API `/health` 200 kaldı; tek import slotu 429 verdi. Limitlerin tam altında ve tam eşikte işletim sistemi kaynak tüketimi fixture'ı kurulmadı. ZIP boyut/üye/oran üst aşımı ve güvenlik bozuklukları test edildi; bütün ZIP B−1/B/B+1 noktaları eksik. 8 MiB tek ZIP üyesini hem 2 MB sıkıştırılmış dosya ve 200:1 oran altında geçerli XLSX olarak kurmak, ayrıca hücre/metin/satır tavanlarıyla çakışır; bu nedenle geçerli fixture kanıtı olmadan PASS verilmedi.
- Önceki tur sonunda A17/A18 sayısal sınır kapsamı **NOT_TESTED** idi. `FAIL` veya ortam kaynaklı `BLOCKED` vaka kaydedilmedi. Yukarıdaki tarihsel alt koşul tablosu önceki turun eksiklerini gösterir; güncel durum ilk A01–A24 tablosundadır.

Önceki turun doğrulaması (2026-10-10): Task 27C-A dar paketi **80 passed, 2 warnings**; tam `python3 -m pytest -q` **586 passed, 1 skipped, 20 warnings**. Bu değerler yeni çalışma öncesi başlangıç kanıtıdır.

## Son doğrulama (2026-10-10)

- A05/A21/A22: `/usr/bin/google-chrome` ile gerçek `127.0.0.1` Uvicorn API'si üzerinde `tests/test_task27ca_final_browser.py` **PASS**. Testte yalnız sunucu monotonic saati enjekte edildi; ağ, çerez, JS ve HTTP gerçekti. A05'te ilk isteğin import tamamlanması geciktirildi: ikinci istek 200, geciken ilk istek 409; Chrome DOM son digest/ID'de kaldı. A22'de onay isteği yolda kesildi, ardından ayrı denemede sunucu 200 onayladı fakat tarayıcı yanıtı alamadı; eski approval export ve tekrar onay 409, yeni zincir başarılı oldu.
- A17: 8.976 hücre, 4.096 B hücre metni, 2.000.000 B toplam metin ve 2 MiB snapshot için mevcut sayaç/eşik testleri; aktif snapshot 7/8/9 ve 64 tombstone tavanı; 128/128/2048 geçerli CSV HTTP 200. Dosya/multipart ve bütün satırların geçerli tam eşik fixture'ları ile geçerli 2 MiB canonical fixture'ı **eksik**. Burada yapısal imkânsızlık istisnası kanıtlanmadı.
- A18: 127/128/129 üyeli gerçek XLSX sırasıyla 200/200/413 `IMPORT_ZIP_LIMIT`. Tek üye/açılım/oran aşım retleri ve bozuk ZIP güvenlik retleri geçti. Gerçek Linux alt süreç CPU 5 s, wall 10 s, AS 512 MiB aşımında 413 `IMPORT_RESOURCE_LIMIT`; her işçinin PID'si reaped, slot boş, ana API `/health` 200. Tek üye/açılım/oranın bütün `B−1/B/B+1` geçerli XLSX örnekleri ile CPU/wall/AS alt ve tam eşik örnekleri **eksik**. İmkânsızlık istisnası kanıtlanmadı.
- A20: Dört bağımsız HTTP sonuç sınıfı: `calendar.csv:3:end` 422 `INVALID_IMPORT_CELL`; canonical 400 `INVALID_PROBLEM`; intake 422 `INTAKE_INVALID`; işçi arızası 500 `INTERNAL_ERROR`. İlk hata konumu için `production_v2.py` düzeltmesi eklendi.
- Dar paket: `python3 -m pytest -q tests/test_task27ca_v2.py tests/test_task27ca_web.py tests/test_task27ca_final_browser.py` → **83 passed, 2 warnings**. Tam `python3 -m pytest -q` → **589 passed, 1 skipped, 20 warnings** (150,58 s). `node --check` iki web betiği ve `git diff --check` **PASS**.

Bu bölüm önceki turun **22 PASS, 2 NOT_TESTED, 0 FAIL** sonucunu kaydeder. Güncel A17/A18 sonuçları yukarıdaki matriste ve aşağıdaki envanterdedir.

## A17/A18 sınır kanıtı envanteri — son tur

Bu bölüm yalnız önceki turda eksik kalan kanıtı tamamlar. `B−1/B/B+1` tablolarındaki sonuçlar sırasıyla verilmiştir. `200/200/413` gerçek HTTP yanıtıdır; aksi belirtilmedikçe 413 uygulama kodu tabloda yazılıdır. Her HTTP örneğinden sonra `/health` **200** kaldı. Yeni testler `tests/test_task27ca_boundaries.py` içindedir.

### A17 — import ve snapshot

| Sınır | B ve kontrol noktası | Önceki kanıt / eksik nokta | Son yöntem ve gözlem |
| --- | --- | --- | --- |
| CSV tek dosya | 2.000.000 B; `api.py:421–423`, `production_v2.py:385–387` | B+1 ret; geçerli B−1/B yoktu | Gerçek dört CSV; `calendar.csv` **1.999.999/2.000.000/2.000.001 B → 200/200/413 `IMPORT_FILE_LIMIT`**. Hücre metni toplamı 1.991.798 B, calendar 2048 satır; başka bütçe gölgelemedi. |
| XLSX sıkıştırılmış dosya | 2.000.000 B; aynı API, `production_v2.py:375–376` | B+1 ret; geçerli B−1/B yoktu | Gerçek dört sayfalı XLSX ve saklanan ek ZIP üyesi: **1.999.999/2.000.000/2.000.001 B → 200/200/413 `IMPORT_ZIP_LIMIT`**; açılım <12 MB, üye <8 MB, oran 1:1. |
| Multipart gövde | 5.000.000 B; `api.py:402–407` | Büyük gövdede B+1 ret; tam eşik yoktu | Gerçek multipart gövde **4.999.999/5.000.000/5.000.001 B → 413 `IMPORT_TEXT_LIMIT` / 413 `IMPORT_TEXT_LIMIT` / 413 `IMPORT_BODY_LIMIT`**. İlk ikisi body koruyucusunu geçti, içerik kayıt sınırına takıldı. Geçerli dört CSV için hücre metni 2 MB, CSV quote/ayraç/CRLF dahil üst sınır **4.031.558 B**; ölçülen multipart ek yükü **582 B**. Toplam <5 MB; geçerli B−1/B yapısal olarak üretilemez. Tek XLSX de 2 MB dosya sınırına takılır. Bağımsız üst sınır testi ve doğrudan HTTP koruyucu testi var. |
| Makine satırı | 128; `production_v2.py:110,266` | 128 geçerli, 129 ret; 127 eksikti | Gerçek CSV **127/128/129 → 200/200/413 `IMPORT_ROW_LIMIT`**; dosyalar <2 MB. |
| İş satırı | 128; aynı kontrol | 128 geçerli, 129 ret; 127 eksikti | Gerçek CSV **127/128/129 → 200/200/413 `IMPORT_ROW_LIMIT`**. |
| Takvim satırı | 2048; aynı kontrol | 2048 geçerli, 2049 ret; 2047 eksikti | Gerçek CSV **2047/2048/2049 → 200/200/413 `IMPORT_ROW_LIMIT`**; izin verilen makine başına aralık sayısı aşılmadı. |
| Metadata satırı | 1; `production_v2.py:110,268` | 0/2 şema reddi, 1 geçerli | Gerçek CSV **0/1/2 → 422 `INVALID_IMPORT_SCHEMA` / 200 / 422 `INVALID_IMPORT_SCHEMA`**. B−1 olan sıfır satır sözleşmenin zorunlu tek veri satırını karşılayamaz; şema koruyucusu doğrulandı. |
| Toplam hücre | 8.976; `production_v2.py:73–77` | Sayaç B−1/B/B+1, 8.976 gerçek dosya | Gerçek CSV **8.975/8.976/8.977 → 200/200/413 `IMPORT_ROW_LIMIT`**. Sütun genişlikleriyle bütün izinli satırların toplamı **8.976**; 8.977'nci hücre şema/satır sınırı olmadan eklenemez. Bağımsız şekil eşitliği ve doğrudan `Budget` B+1 testi var. |
| Hücre metni | 4.096 B; `production_v2.py:79–82` | Sayaç deneyi, geçerli gerçek eşik eksikti | Gerçek `jobs.csv` adı **4.095/4.096/4.097 B → 200/200/413 `IMPORT_TEXT_LIMIT`**; başka bütçe gölgelemedi. |
| Toplam metin | 2.000.000 B; aynı kontrol | Sayaç deneyi, gerçek eşik eksikti | Dört gerçek CSV'de hücre baytları **1.999.999/2.000.000/2.000.001 → 200/200/413 `IMPORT_TEXT_LIMIT`**. Her hücre ≤4.096 B, her dosya <2 MB; adlardaki boşluklar modelde kırpıldığı için canonical snapshot küçük kaldı. |
| CSV fiziksel kayıt | 32.768 B; `production_v2.py:100–101` | B+1 koruyucu vardı; geçerli B yoktu | En geniş `jobs` kaydında üç metin hücresi ×4.096 B ve iki ≤16 basamaklı zaman hücresi, tüm baytlar quote olarak iki katlansa bile **24.656 B <32.768 B**. Geçerli tam eşik yapısal olarak yoktur. Ham **32.767/32.768/32.769 B** satırla koruyucu doğrudan denendi; sonuncuda `CSV kayıt` 413 `IMPORT_TEXT_LIMIT`, ilk ikisinde hücre koruyucusu önce çalıştı. |
| Canonical snapshot boyutu | 2.097.152 B; `production_v2_snapshots.py:65–70` | Sentetik nesne sayacı B−1/B/B+1 | Gerçek 128 işli CSV canonical baytları **2.097.151/2.097.152/2.097.153 → 200/200/413 `SNAPSHOT_CAPACITY`**. Kaynak dosyalar <2 MB; parser tüm üç örneği geçerli model yaptı. |
| Aktif snapshot | 8; `production_v2_snapshots.py:77–78` | 8/9 doğrudan depo | Ayrı HTTP oturumları **7/8 aktif → 200**, dokuzuncu **413 `SNAPSHOT_CAPACITY`**; biri iptal edilince tekrar 200. |
| Tombstone | 64; `production_v2_snapshots.py:40–41` | ≤64 üst sınır | Tek HTTP oturumunda art arda preview: **63/64/65 üretilmiş tombstone → 63/64/64 saklandı**; 65'incide en eski ID `409 PREVIEW_NOT_FOUND`. Canonical tombstone'da tutulmadı. |
| Eşzamanlı import | 1; `production_v2_execution.py:31–35` | Doğrudan 429 testi | Gerçek HTTP ve alt süreçte birinci slot doluyken ikinci **429 `IMPORT_BUSY`**; ikinci istek ilk kuşağı geçersiz kıldı, ilk tamamlanınca **409 `PREVIEW_STALE`**. Slot boşalınca üçüncü **200**. |

### A18 — gerçek XLSX/ZIP ve Linux alt süreç

| Sınır | B ve kontrol noktası | Önceki kanıt / eksik nokta | Son yöntem ve gözlem |
| --- | --- | --- | --- |
| Açılmış toplam ZIP | 12.000.000 B; `production_v2.py:145–146,158–159` | Yalnız aşım ret | Gerçek XLSX + iki üye: **11.999.999/12.000.000/12.000.001 B → 200/200/413 `IMPORT_ZIP_LIMIT`**. ZIP dosyası 134.573 B; üyeler 8.000.000 ve yaklaşık 3.978.959 B, her oran <200:1. |
| Tek ZIP üyesi | 8.000.000 B; `production_v2.py:142,158` | Yalnız aşım ret | Gerçek XLSX + üye **7.999.999/8.000.000/8.000.001 B → 200/200/413 `IMPORT_ZIP_LIMIT`**. ZIP 85.172 B; üyede 78.535 B sıkıştırılmış veri, oran ≈101,9:1; toplam açılım ≈8,02 MB. |
| ZIP üye sayısı | 128; `production_v2.py:128–129` | Doğrudan parser 127/128/129 | Gerçek XLSX ve HTTP **127/128/129 üye → 200/200/413 `IMPORT_ZIP_LIMIT`**; dosyalar 19.070/19.179/19.288 B. |
| Sıkıştırma oranı | 200:1; `production_v2.py:142–143` | Yalnız >200 ret | Gerçek XLSX ek üyesinde sıkıştırılmış **419 B**, açılmış **83.799/83.800/83.801 B**. Fark `file_size−200×compressed_size = −1/0/+1`; HTTP **200/200/413 `IMPORT_ZIP_LIMIT`**. ZIP 7.056 B; öteki ZIP bütçeleri altında. |
| Yinelenen girdi | Tekil normalize ad; `production_v2.py:130–140` | Doğrudan parser ret | Gerçek XLSX'e `XL/workbook.xml` eklenerek casefold çakışması: HTTP **422 `INVALID_XLSX_ARCHIVE`**, sağlık 200. Önceki traversal/symlink/encrypted denetimleri korunur. |
| Bozuk ZIP | Sağlam yapı ve CRC; `production_v2.py:149–166,244` | Doğrudan CRC ret | Gerçek XLSX'e CRC'si değiştirilmiş üye ve ayrı kesik ZIP: ikisi HTTP **422 `INVALID_XLSX_ARCHIVE`**, sağlık 200. |
| CPU | Yumuşak 5 s/sert 6 s; `production_v2_execution.py:26` | Sonsuz döngü 413 | Gerçek alt süreç kendi `getrlimit` değerini **(5,6)** okudu; **4 s CPU iş yükü 200**, sonsuz döngü **413 `IMPORT_RESOURCE_LIMIT`**. Fiziksel tam 5,000 s iş yükünün kabulü Linux sinyal/tick granülerliğine bağlıdır; kabul iddiası sabit `(5,6)` konfigürasyonu ve iki yandaki davranış içindir. PID reaped, slot boş. |
| Wall | 10 s; `production_v2_execution.py:51–53` | 30 s uyku 413 | Gerçek alt süreç **9 s uyku 200**, **11 s uyku 413 `IMPORT_RESOURCE_LIMIT`**; `asyncio.wait_for(...,10)` gerçek kontrol noktasıdır. Tam 10,000 s iş yükü olay döngüsü zamanlamasına bağlıdır; sınır değeri doğrudan kodda 10 s, iki yandaki davranış gerçek HTTP ile doğrulandı. PID reaped, slot boş. |
| Bellek/adres alanı | 512 MiB; `production_v2_execution.py:27` | 600 MiB tahsis 413 | Gerçek alt süreç kendi `RLIMIT_AS` değerini **(536.870.912,536.870.912) B** okudu; **400 MiB tahsis 200**, **600 MiB tahsis 413 `IMPORT_RESOURCE_LIMIT`**. Limit, tahsis nesnesi değil tüm sanal adres alanıdır; Python ve kütüphane haritaları da sayılır. PID reaped, slot boş. |

OS kaynak sınırları için fiziksel iş yükünü tam nominal saniye veya tam 512 MiB Python nesnesiyle eşlemek mümkün değildir: süreç başlangıcı CPU/AS tüketir, timer ve sinyal teslimi zamanlama granülerliğine bağlıdır. Bu nedenle tam B, çocuk süreçte uygulanan `getrlimit` ve `wait_for` kontrol değeri olarak; alt/üst iş yükleri gerçek süreç ve HTTP ile kanıtlandı. Bu açıklama ZIP ya da import verisi için bir istisna yerine kullanılmadı. A17/A18 kapsamında yeni üretim kodu kusuru bulunmadı ve limit değiştirilmedi.

Son doğrulama: A17/A18 yeni sınır paketi **60 passed, 1 warning**; Task 27C-A dar regresyonu **143 passed, 2 warnings**; nihai kod üzerinde tam `python3 -m pytest -q --tb=short` **649 passed, 1 skipped, 20 warnings** (231,63 s). `git diff --check` **PASS**; HEAD başlangıçtaki `c52d69e1268842909627b56debe91f2af3936c0e` olarak kaldı. Son A01–A24 durumu **24 PASS, 0 NOT_TESTED, 0 FAIL**; bu yalnız incelemeye hazırlık beyanıdır, nihai kabul kararı değildir.

## Bağımsız inceleme sonrası A08/A20/A24 düzeltme kanıtı (2026-10-12)

Önceki 24 PASS beyanına karşı bağımsız inceleme iki kusur buldu: ters tamamlanan What-If isteklerinden sonra ekrandaki B yerine A senaryosunun JSON'a yazılması (A08/A24) ve modelin makine başına 129 aralık reddinde satır/sütun kaybı (A20). Bu bölüm eski kayıtları değiştirmez; yeni kodun ayrı doğrulamasıdır.

| Kapı | Yeni karşı örnek ve beklenen sonuç | Kanıt |
| --- | --- | --- |
| A08/A24 yarış | Chrome ve gerçek localhost API'de A=M1, ardından B=M2 başlatıldı. B önce 200, A sonra 409 `SCENARIO_OPERATION_STALE`; DOM'da B kaldı. İndirilen JSON bağımsız parse edildi: `operation_id`, `scenario` ve canonical baseline B yanıtıyla eşit. | `tests/test_task27ca_final_browser.py::test_a08_a24_chrome_exports_visible_scenario_after_reverse_completion` |
| A08/A24 sözleşme | Normal tek senaryo ve compare 200. Senaryo export'u kimlik olmadan 400; eski/tekrar kullanılan kimlik, farklı oturum, farklı baseline ve TTL sonrası export 409. Baseline canonical eşit. | `tests/test_task27ca_v2.py::test_a08_a24_scenario_operation_is_bound_to_export`, `test_a08_a24_scenario_operation_expires_with_baseline`, mevcut normal Chrome testi |
| A20 iç model sınırı | Gerçek CSV ve XLSX'te her iki tür için 128 aralık preview 200; 129 aralık 422 `INVALID_IMPORT_CELL`. Issue `source`, gerçek 129'uncu satır, `column=end`, `field=calendar` ve 128 sınırını içeriyor; canonical `null`, önceki preview 409 `PREVIEW_STALE`. Doğrudan canonical 400, intake 422 ve işçi 500 ayrımı mevcut testle korunuyor. | `tests/test_task27ca_v2.py::test_a20_model_interval_limit_has_real_source`, `test_a20_file_canonical_model_and_worker_errors_are_distinct` |

Senaryo kimlikleri onay başına en çok 64 benzersiz işlem için saklanır; aşım 413 `SCENARIO_CAPACITY` döndürür. Snapshot ve onay yaşam süresi dolunca bu kayıtlar silinir. OS kaynak sınırları ve çok worker kapsamı önceki kayıttaki sınırlarını korur. Nihai kabul verilmedi; proje durumu **IMPLEMENTATION REVIEW PENDING**.

Son kod üzerinde doğrulama: A08/A20/A24 odaklı karşı örnekler **PASS**; gerçek Chrome/localhost ters tamamlanma ve JSON export **PASS**; dört Task 27C-A test dosyası **150 passed, 2 warnings**; tam `python3 -m pytest -q -p no:cacheprovider --tb=short` **656 passed, 1 skipped, 20 warnings** (239,34 s). `node --check` iki web betiği ve `git diff --check` **PASS**. HEAD `c52d69e1268842909627b56debe91f2af3936c0e` kaldı. A08/A20/A24 düzeltmeleri **READY_FOR_REVIEW** olarak sunulur; nihai kabul kararı verilmedi.
