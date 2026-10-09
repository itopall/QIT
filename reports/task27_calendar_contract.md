# Task 27A — Makine takvimi teknik sözleşmesi

Durum: **ACCEPTED / CLOSED (tasarım)**. ChatGPT incelemesindeki kabul bu sözleşme, etki matrisi ve kabul testi sözleşmesiyle sınırlıdır; takvim uygulaması henüz yapılmadı. Zaman birimi, takvim boyutu ve servis sonuç durumları Task 27B uygulama kapısında doğrulanacaktır. İncelenen HEAD: `ca64a496ba08077dfc95f4262ec2e51ba68b2b3e`.

## Veri ve zaman semantiği

Takvimli çizelgeleme girdisi için önerilen tek kanonik alan `machine_calendars`:

```json
{
  "problem_type": "parallel_machine_scheduling",
  "problem_id": "calendar-example",
  "jobs": ["J1"], "machines": ["M1"],
  "processing_times": {"J1": {"M1": 3}},
  "release_times": {"J1": 1},
  "horizon": 18, "time_unit": "minute",
  "machine_calendars": {
    "M1": {"available": [[0, 8], [10, 18]], "maintenance": [[4, 6]]}
  }
}
```

- Zaman, girdideki `time_unit` ile belirtilen tek birimde sıfırdan başlayan **tamsayı ofsetidir**; tarih, saat dilimi, DST veya tekrar eden vardiya kuralı yoktur. Çözücü birim dönüştürmez. `time_unit` boş olmayan, desteklenen birim etiketi olmalı; ilk sürüm için `minute`, `hour`, `day` önerilir. Kesin etiket kümesi uygulama kapısında sabitlenir. `due_dates` bu sürümde yalnız taşınır; amaç/kısıt değildir.
- Takvimli modda `horizon`, pencere uçları, işlem süreleri, verilmiş release/due değerleri, aday başlangıç/bitişleri ve raporlanan/hesaplanan makespan **0..2^53−1 aralığında güvenli tamsayı** olmalıdır. `horizon` ve süreler pozitif; zaman ofsetleri negatif olmayan değerdir. Python `bool`, NaN, sonsuzluk, kesirli değer, sayısal string ve sınır dışı değer reddedilir. Toplama sonucu sınırı aşarsa da reddedilir. Tarayıcı ondalık metni önce tam sayı sözdizimiyle, sonra `Number.isSafeInteger` ile denetler; güvenli sınır dışındaki sayı `Number(...)` veya JSON serileştirme sırasında sessizce yuvarlanamaz.
- Mevcut `scheduling.py:81-91,109-114` sonlu kesirli süre/release/bitiş kabul eder. Bu yüzden **takvimsiz girdiye tamsayı zorunluluğu getirilmeyecek**; mevcut `float` davranışı aynen kalacak. Takvim alanı bulunan ve kesirli zaman taşıyan girdi açık `INVALID_PROBLEM` alır; sessiz yuvarlama yapılmaz.
- Tüm aralıklar `[start,end)`; `0 <= start < end <= horizon`. İş de `[start_time,completion_time)` aralığıdır ve `0 <= start < end <= horizon` zorunludur. Başlangıç vardiya başlangıcına, bitiş vardiya bitişine eşit olabilir; bakım bitiminde başlangıç olabilir. Bitiş bakım başlangıcına eşit olabilir. Epsilon/`math.isclose` ile takvim sınırı kaydırılmaz.
- `machine_calendars` varsa makine anahtar kümesi `machines` ile **tam eşit** olmalı; her makinede `available` zorunlu, **boş olabilen**, artan sırada, çakışmayan aralık listesi olmalı. Birbirine bitişik aralıklar ayrı vardiyadır; iş iki aralığın sınırını geçemez. `maintenance` isteğe bağlı ve yoksa `[]`; verilirse artan, çakışmayan, geçerli aralıklar olmalı. Bakım tek bir çalışma aralığı içinde kalmalı; dışarı taşan veya birden çok vardiyayı geçen bakım reddedilir. Bakımın vardiyayı tamamen tüketmesi geçerli girdidir ve o makinede fiili boş takvim yaratır.
- Etkin pencereler, her `available` aralığından `maintenance` kesilerek elde edilen parçalardır. Bu türetilmiş veri girdinin yerine geçmez; kanonik `to_dict()` özgün aralıkları kayıpsız taşır. Bir işin **tamamı tek etkin pencere** içinde olmalı: `window.start <= job.start` ve `job.end <= window.end`. İş kesintisizdir; bakım veya vardiya sınırında durup devam etmez. Çakışmayan işler için mevcut tek makine kuralı korunur.
- Takvim alanı **yoksa** eski sınırsız `[0,∞)` semantiği geçerlidir; boş nesne, `null`, eksik makine, eksik `horizon`/`time_unit` veya boş `available` eski moda geçiş anlamına gelmez. Boş `available` geçerli takvimli girdidir. JSON ayrıştırıcı bilinmeyen takvim benzeri alanları açıkça reddetmeli; kanonik yol bugün bilinmeyen anahtarları düşürebiliyor (`scheduling.py:94-106`).
- Takvim ufku etkin pencerelerden **bağımsız**, girdide açık verilen pozitif sonlu `horizon` değeridir. Bütün etkin pencereler boşken de tanımlı kalır. Hiçbir makinede işe yetecek pencere olmaması girdi hatası değildir; kanıtlanmış çözümsüzlük ile seçilen yöntemin sonuç bulamaması ayrı raporlanır.

## Solver ve doğrulama sözleşmesi

`exact_reference`: Her iş sırası ve uygun makine ataması dallandırılır (`scheduling.py:217-242`). Her dalda iş, seçilen makinede `max(machine_available, release)` sonrasındaki **ilk sığdığı etkin pencereye** kesintisiz ve ufuk içinde yerleştirilir; yer bulunmayan dal elenir. Bir makinedeki sabit sıra için daha geç yerleştirme sonraki işleri erkene alamaz ve makespan'i düşüremez. Dolayısıyla en erken yerleşim baskındır; tüm sıra/atamalar tarandığında bulunan en küçük makespan model optimumudur. Bu baskınlık ve dal eleme uygulamada bağımsız oracle ile sınanmalı. Tam arama bitmeden `OPTIMAL`, `PROVEN_MODEL_OPTIMUM` veya kanıtlanmış çözümsüzlük verilmez. Hiç dal tamamlanmazsa ancak tam ve doğru aramadan sonra `NO_FEASIBLE_SCHEDULE` kullanılabilir.

`classical_heuristic`: Mevcut sıralama korunabilir; her uygun makinede bir sonraki sığan etkin pencere bulunur, bitişe göre seçim yapılır. Bir iş için seçilebilir pencere yoksa geçerli olmayan aday döndürmez. Sezgiselin başarısızlığı **genel çözümsüzlük kanıtı değildir**; `HEURISTIC_NO_SCHEDULE` olarak ayrılır. Takvimsiz girdinin çıktı/sıra davranışı regresyonla korunur.

`auto` ve `compare`: `estimate_exact_complexity = n! × ∏ eligible_count` (`scheduling.py:198-203`) sıra/atama yaprakları için üst sınır olarak kalabilir; pencere taraması maliyetini içermez. `10_000` auto ve `50_000` exact güvenlik sınırları korunur, ayrıca aralık erişimi için yürütme bütçesi gerekir. Sınır aşımı açık mevcut `EXACT_SAFETY_BOUND`/kaynak hatasıdır; exact iddiası veya sessiz heuristic fallback yapılamaz. `compare` yalnız geçerli adayları sıralar. Enjeksiyonla gelen adayın `solver_status=OPTIMAL` demesi kanıt değildir; `decision.py:80-87` metaveriyle optimum işareti verir, takvimli exact tamamlanma kanıtı olmadan bu işaret üretilmemeli.

Bağımsız validator (`scheduling.py:143-195`) iş/makine/tamlık/süre/release/çakışma/makespan denetimlerine ek olarak **özgün kanonik takvimden ayrı hesaplanmış** etkin aralıklarda tek pencere kapsamasını ve `end <= horizon` koşulunu denetler. Solverın pencere arama yardımcı işlevi veya `metadata` bilgisi doğrulama için kaynak olamaz. Takvimli modda başlangıç/bitiş, hesaplanan bitiş ve raporlanan/hesaplanan makespan güvenli tamsayıdır; raporlanan makespan `max(job.end)` ile tam eşit olmalı, `math.isclose` kullanılmamalıdır. Takvimsiz `math.isclose` davranışı korunur. `decision.analyze` ve yarışma tekrar doğrulamadan geçer. Takvim ihlalinde `validation_status=INVALID`, `is_feasible=false`, makine/iş/aralık belirten mesaj beklenir.

### What-If sonuç durumu

Takvimli What-If paketinde `impact.outcome` zorunludur. Mevcut `impact.feasible` geriye dönük uyumluluk için kalır:

| `impact.outcome` | Anlam | `impact.feasible` |
| --- | --- | --- |
| `FEASIBLE` | Bağımsız doğrulanmış geçerli plan bulundu; `scenario` ve amaç farkı vardır. | `true` |
| `NO_SOLUTION_FOUND` | Seçilen yöntem plan bulamadı; genel çözümsüzlük kanıtı yoktur. | `false` |
| `PROVEN_INFEASIBLE` | Yalnız eksiksiz ve doğru arama veya eşdeğer matematiksel kanıt hiçbir plan olmadığını gösterdi. | `false` |

Heuristic başarısızlığı daima `NO_SOLUTION_FOUND` olur. Bir işin uygun makinesi kalmaması matematiksel kanıt olarak kaydedilirse `PROVEN_INFEASIBLE` olabilir. Timeout, kaynak sınırı ve altyapı hatası ayrı yürütme hatalarıdır; kanıt sonucuna çevrilmez. `feasible=false` tek başına çözümsüzlük iddiası taşımaz. Mevcut `decision.scenario` farklı başarısızlıkları `impact.feasible=false` ve tek mesaj altında birleştirir; mevcut UI de bunu kesin planlanamaz diye gösterir. **Mevcut What-If davranışı üçlü ayrımı sağlamaz.** Makine çıkarılınca yalnız o makinenin takvimi çıkarılır; `horizon`, `time_unit` ve kalan takvimler aynen korunur.

### Takvim boyutu

İlk giriş üst sınırı önerisi: makine başına en çok **128** `available`, en çok **128** `maintenance`, tüm makinelerde toplam en çok **2048** özgün aralık. Bu sınırlar özgün aralıkları doğrusal saklayan veri modeliyle makuldür; bakım çıkarma sıralı aralıklarla doğrusal yapılabilir. Ancak mevcut exact yaprak tahmini pencere taramasını saymaz; 50.000 yaprakla tekrarlı doğrusal tarama pahalı olabilir. Mevcut CSV/XLSX aktarımındaki 100 satır, 500 karakter/hücre ve 1 MB dosya sınırları da 2048 aralığı temsil etmeye yetmeyebilir. Dolayısıyla bu sayılar **ölçümle onaylanmış kapasite değildir**: aralık erişimi ön hesaplanmalı/indekslenmeli, ayrıca işlem bütçesi konmalı ve sürümlü ithalat sınırları uyarlanmalıdır. Bunlar yapılamazsa gerekçeli başlangıç alternatifi makine başına **32** çalışma, **32** bakım ve toplam **256** aralık ile ayrıca en çok **1.000.000** pencere erişimi bütçesidir; azami tarama yükünü ve ithalat satır gereğini düşürür. Bu alternatif de uygulama ölçümüyle doğrulanmalıdır. Sınır aşımı açık hatadır; sessiz kırpma yoktur.

## Geriye dönük uyumluluk ve hatalar

Kanonik JSON, CLI, `/v1/solve`, `/v1/decision/*` ve `/v1/model` takvimi, `horizon` ve `time_unit` alanlarını kayıpsız kabul edip `to_dict()` ve karar paketi `problem` içinde döndürmelidir. Intake `SCHED_FIELDS` ve kanonik oluşturucu (`intake.py:24-35,168-219`) alanları tanımalı; aksi halde non-strict `UNCONSUMED_FIELD` uyarısı altında silinir. Strict alan reddi desteğin yerine geçmez. Draft/yorumlayıcı takvim üretemiyorsa takvim talebini `DRAFT_READY`/çözüm olarak sunmamalı; açık unsupported gereksinim üretmeli. İş gücü ailesinde takvim alanları kabul edilmez.

### CSV/XLSX aktarım sözleşmesi

Önerilen kayıpsız **üretim aktarım şeması v2**: CSV için `machines.csv`, `jobs.csv`, `calendar.csv`, `metadata.csv`; XLSX için aynı adlı dört sayfa. Metadata, ufuk ve zaman biriminin tek taşıyıcısıdır.

| Tablo | Alanlar | Kural |
| --- | --- | --- |
| `machines` | `name` | Makine kimliği tekildir. |
| `jobs` | `name`, `processing_times`, `eligible_machines`, `release_time`, `due_date` | V2 başlığı sabittir; son iki hücre boşsa alan verilmemiş sayılır. Eski JSON süre eşlemesi ve uygun makine listesi korunur; takvimli zamanlar güvenli tamsayıdır. |
| `calendar` | `machine_id`, `window_type`, `start`, `end` | Her satır özgün pencere; tür yalnız `available` veya `maintenance`. Makine içinde tür başına satır sırası aralık sırasıdır. |
| `metadata` | `schema_version`, `horizon`, `time_unit` | Tam bir veri satırı; `schema_version=2`, pozitif güvenli tamsayı ufuk, desteklenen birim etiketi. |

`machines` kaydı bulunup `calendar` satırı olmayan makinenin `available=[]` olur. Yinelenen kimlik/aralık/metadata, bilinmeyen makine veya tür, eksik/fazla tablo/sayfa/sütun, sırasız ya da çelişkili aralık ve çalışma dışına taşan bakım tüm dosyayı atomik olarak reddeder; `issues` dosya/sayfa, satır, sütun ve makine bağlamı taşır. CSV zamanları kanonik ondalık tamsayı metni olmalı; XLSX hücreleri tam güvenli tamsayı olmalı, formül, bilimsel gösterim veya yuvarlanmış büyük sayı kabul edilmemelidir. Yinelenen JSON süre anahtarı ve takvimli kesir de reddedilir.

Eski iki dosyalı `machines`+`jobs` CSV ve iki sayfalı XLSX şablonu **v1 takvimsiz** biçim olarak aynı davranışla kabul edilir. V2 içeriği v1 yoluna verilirse ek dosya/sayfa/sütun veya sürüm işareti açık `UNSUPPORTED_CALENDAR_INPUT`/`INVALID_IMPORT` üretir; sessizce iki tabloya indirgenmez. V2 aktarım sunulmuyorsa takvimli dosya açıkça desteklenmez. CSV/XLSX sonuç dışa aktarımı sunulursa aynı v2 dört tablo ve özgün pencereler kayıpsız üretilir; sunulmuyorsa açıkça desteklenmediği gösterilir.

Sürümleme önerisi: `/v1` yolları ve mevcut JSON/error zarfı korunur. Kanonik JSON'da `machine_calendars` takvimli sözleşmeyi seçer; aktarımda `schema_version=2` zorunlu ayrıştırıcıdır. What-If'e eklenen `impact.outcome`, `impact.feasible` alanını kaldırmaz. Bozuk canonical girdi `INVALID_PROBLEM` (400), model intake `INTAKE_INVALID` (422), bozuk dosya mevcut `{valid:false, issues, counts}` biçimi (422), desteklenmeyen takvimli yol `UNSUPPORTED_CALENDAR_INPUT` (422), geçersiz aday `SOLUTION_VALIDATION_FAILED` (422) olur. Kanıtlanmış çözümsüzlük için önerilen `NO_FEASIBLE_SCHEDULE`, sezgisel sonuçsuzluk için `HEURISTIC_NO_SCHEDULE` kodlarının mevcut `SOLVER_EXECUTION_FAILED` eşlemesinden ayrılması uygulama kararıdır. Her hata alan/iş/makine bağlamı vermeli. Bilinmeyen takvim benzeri üst seviye alanlar reddedilir; eski takvimsiz bilinmeyen alan davranışının genel sıkılaştırılması ayrı uyumluluk kararıdır.

## Açık kararlar

1. Desteklenen `time_unit` etiketlerinin kesin kümesi ve UI zaman birimi seçimiyle eşlemesi.
2. 128/128/2048 sınırlarının uygulamada maliyet ölçümü; aralık erişimi, yürütme bütçesi, v2 dosya/satır sınırları ve gerekirse daha düşük toplam sınır.
3. Sonuçsuzluk kodlarının servis hata eşlemesi ve What-If kanıt türünün ek alanı; üç sonuç anlamı değişmez.
4. Eski canonical JSON'da bilinmeyen üst seviye alan davranışının genel sıkılaştırılmasının sürümleme etkisi.

İlgili geçiş alanları ve test kapısı: `task27_impact_matrix.md`, `task27_acceptance_tests.md`.
