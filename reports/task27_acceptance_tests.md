# Task 27A — Takvim kabul testi sözleşmesi

Durum: **ACCEPTED / CLOSED (tasarım)**. Bunlar Task 27B uygulama kapısının kabul vakalarıdır; takvim uygulaması henüz yapılmadı ve bu görevde test/deney çalıştırılmadı. Zaman birimi, takvim boyutu ve servis sonuç durumları Task 27B'de doğrulanacaktır. Aşağıdaki kısa gösterimde `A(M)=[...]` çalışılabilir, `B(M)=[...]` bakım aralıklarıdır; tüm aralıklar `[start,end)` ve tüm süreler tamsayıdır. Aksi belirtilmedikçe tek iş `J`, tek makine `M`, süre `2`, release `0`, `time_unit=minute` ve `horizon=10`. Daha geç biten pencere içeren vakada ufuk, en büyük bitişten büyük veya ona eşit açık girdi değeridir.

| ID | Girdi / aday | Beklenen sonuç ve denetim |
| --- | --- | --- |
| C01 | `A(M)=[[3,7]]`, aday `J@M [3,5)` | **VALID**; vardiya başlangıcı dahildir. Exact ve heuristic başlangıç `3` bulur. |
| C02 | `A(M)=[[3,7]]`, aday `[5,7)` | **VALID**; bitiş sınırı hariçtir. |
| C03 | `A(M)=[[3,7]]`, aday `[6,8)` | **INVALID / CALENDAR_WINDOW_VIOLATION**; vardiya dışına taşma. Süre ve makespan kendi içinde doğru olsa da reddedilir. |
| C04 | `A(M)=[[0,8]]`, `B(M)=[[3,5]]`, aday `[2,4)` | **INVALID / MAINTENANCE_OVERLAP**. Solver işi bölerek `[2,3)+[5,6)` biçiminde gösteremez. |
| C05 | Aynı takvim, aday `[5,7)` | **VALID**; bakım bitiminde başlayabilir. Aday `[1,3)` de geçerlidir. |
| C06 | `M1: A=[[0,2]], M2: A=[[4,9]]`, `J` süreleri `M1=3, M2=2` | `J` yalnız `M2 [4,6)` için mümkün; exact/heuristic ve validator aynı makineye karar verir. `M1 [0,3)` reddedilir. |
| C07 | `A(M)=[[0,3],[6,10]]`, release `J=4`, süre `3` | İlk yerleşim `[6,9)`; release ve takvim birlikte uygulanır. `[3,6)` hem vardiya hem release ihlalidir. |
| C08 | `M1: A=[[0,2]], M2: A=[[5,7]]`, her iki makinede süre `3` | Girdi yapısal olarak geçerli, fakat hiçbir iş yerleşemez. Tam exact arama **NO_FEASIBLE_SCHEDULE** verir; heuristic yalnız **HEURISTIC_NO_SCHEDULE** verebilir. `VALID` aday/optimum yok. |
| C09 | `available=[[4,4]]`, `[[5,3]]`, negatif uç, `true`, `1.5`, string veya `null` | Ayrı ayrı **INVALID_PROBLEM**; alan ve makine belirtilir. `available=[]` ise geçerlidir; exact arama sonuçsuzluğu kanıtlayabilir. |
| C10 | `available=[[0,5],[4,8]]`; sırasız aralıklar; `maintenance=[[2,4],[3,6]]`; bakımın available dışında kalması | Her biri **INVALID_PROBLEM**. `available=[[0,4],[4,8]]` ise geçerli iki ayrı vardiyadır; süre `5` olan iş sınırı geçerek sığmış sayılmaz. |
| C11 | Takvim alanı olmayan eski JSON, kesirli süre/release ve Task 6 çizelgeleme fixture'ları | Parse/to_dict, exact/heuristic/auto, validator, objective ve JSON çıktısı eski davranışla eşleşir. Boş `machine_calendars` eski mod sayılmaz. |
| C12 | `A(M)=[[0,8]]`, `B(M)=[[3,5]]`, aday `[2,4)`, doğru süre/makespan, `solver_id=exact_reference`, `solver_status=OPTIMAL`, exact metaverisi | Bağımsız validator **INVALID**; competition adayı kabul etmez; decision analizi `PROVEN_MODEL_OPTIMUM` vermez. Bu, solverın geçerli ilan ettiği aday için zorunlu karşı örnektir. |
| C13 | `A(M)=[[0,8]]`, `B(M)=[[0,2]]`, tek iş süre `3` | Eski `_schedule` `[0,3)` üretir ve geçersizdir; yeni exact/heuristic `[2,5)` bulur. Yalnız takvim validatorı ekleyen eksik çözümü yakalar. |
| C14 | Tek makine `A=[[0,2],[4,7]]`, `J1=2`, `J2=3` | Tam çözüm `J1 [0,2)`, `J2 [4,7)`, makespan `7`; ters sıra dalı sığmasa da exact onu atlayıp optimumu kanıtlar. |
| C15 | Aynı iki pencere bitişik `[[0,2],[2,5]]`, tek iş süre `3` | Bir pencereye sığarsa `[2,5)` geçerli; `[1,4)` iki vardiyayı geçtiği için geçersiz. Pencereler otomatik birleştirilmez. |
| C16 | `horizon=8`, `A(M)=[[0,8]]`, `B(M)=[[0,8]]`; ayrıca `A(M)=[]` | Her iki girdi geçerli ve ufuk `8` olarak kalır; tam exact arama `PROVEN_INFEASIBLE`/`NO_FEASIBLE_SCHEDULE`, heuristic `NO_SOLUTION_FOUND`/`HEURISTIC_NO_SCHEDULE` verir. |
| C17 | Takvim var, kesirli `processing_times` veya `release_times`; takvim yok, aynı sayılar | İlki açık `INVALID_PROBLEM`; ikincisi eski kabulü korur. Yuvarlama yapılmaz. |
| C18 | `horizon=4`, `A(M)=[[0,4]]`, `J` süre `2`, release `3`; aday `[3,5)` | Girdi geçerli ama iş ufka sığmaz. Aday **INVALID**; exact `PROVEN_INFEASIBLE`, heuristic `NO_SOLUTION_FOUND` verebilir. Ufuk çalışma penceresinden türetilmez. |
| C19 | Takvimli her zaman alanı ve aday/makespan için `-1`, `true`, `NaN`, `Infinity`, `1.5`, `9007199254740992`; pencere `[2,2]`; aday doğru bitiş `2` iken makespan `2.0000000001` | Girdi alanları **INVALID_PROBLEM**, aday/rapor **INVALID**; `end > start`, güvenli tamsayı ve makespan tam eşitlik uygulanır. `math.isclose` takvimli yolda sonucu geçerli yapmaz. Takvimsiz kesirli fixture değişmez. |
| C20 | UI metninde `9007199254740993` veya güvenli sınırı aşan CSV/XLSX hücresi; JSON sınır dışı sayı | Açık alan/hücre hatası; JS `Number` dönüşümüyle `9007199254740992` olarak sessiz yuvarlama ve çözüm yok. |
| C21 | Makine başına 128 çalışma veya 128 bakım; tüm makinelerde toplam 2048 aralık; her sınırın bir fazlası | Sınır değerleri kabul edilecek hedeflerdir; fazlası açık sınır hatasıdır. Uygulama daha düşük sınır seçerse ölçüm ve gerekçe belgelenip bu vaka ona göre revize edilir. |

## Exact optimalite kapısı

1. Küçük takvimli örnekler için **solver kodundan bağımsız** brute force oracle: her uygun makine atamasını ve girdideki `[0,horizon)` içindeki bütün tamsayı başlangıçları dener; süre/release/tek etkin pencere/makine çakışmasını doğrudan denetler, en küçük makespan'i hesaplar. Büyük ufukta bu oracle kullanılmaz. Exact sonucu ve çözümsüzlük oracle ile birebir eşleşmeli. Özellikle C06–C08, C13–C18 ve aşağıdaki W03 sınanır.
2. Kanıt yükümlülüğü: Sabit makine ataması ve makine sırası için ilk sığan pencereye kaydırmak daha geç yerleşime göre hiçbir sonraki işi geç başlatmaz. Tam sıra/atama enumerasyonu her uygulanabilir çizelgenin makine sıralarını içerir. Dal yalnız artık hiçbir ileri pencerede iş sığmıyorsa elenir. Bu koşullar bozulursa `OPTIMAL` kullanılmaz.
3. Takvim pencere sayısı büyüdüğünde auto/exact/compare yaprak ve pencere tarama güvenlik sınırları sınanır; geçiş ve skip gerekçesi görünür. Zaman aşımı veya kaynak sınırı optimum/çözümsüzlük kanıtına dönüştürülmez.

## Giriş, çıkış ve hata kapısı

### What-If ayrım kapısı

| ID | Girdi ve yöntem | Beklenen sonuç |
| --- | --- | --- |
| W01 | Makine kaldırıldıktan sonra bağımsız doğrulanmış plan var. | `impact.outcome=FEASIBLE`, `impact.feasible=true`, `scenario` ve amaç farkı var. |
| W02 | Ufuk içinde hiçbir uygun pencere kalmıyor; tam exact arama bitiyor. | `impact.outcome=PROVEN_INFEASIBLE`, `impact.feasible=false`, `scenario=null`; kanıt türü ve değişen problem korunur. Aynı problemde yalnız heuristic başarısızsa `NO_SOLUTION_FOUND`. |
| W03 | `horizon=2`; M0 `A=[[1,2]]`, M1 ve M2 `A=[[0,2]]`; A süre `2`, uygun M1/M2, release `0`; B süre `1`, uygun M0/M1, release `1`. Baseline ve `machine_unavailable(M0)` senaryosu. | M0 çıkarılınca **geçerli çözüm** A→M2 `[0,2)`, B→M1 `[1,2)`, makespan `2`; exact/bağımsız oracle `FEASIBLE` bulur. Seçilen heuristic bu planı bulamazsa sonuç yalnız `NO_SOLUTION_FOUND` olur; **asla `PROVEN_INFEASIBLE` olmaz**. Senaryo probleminde M0 takvimi yok, M1/M2 takvimleri ve ufuk aynıdır. |
| W04 | Makine çıkarma sonunda bir işin uygun makine kümesi boş. | Bunun çözümsüzlüğü doğrudan matematiksel gerekçeyle kanıtlanırsa `PROVEN_INFEASIBLE`; sadece solver hatası ya da timeout ise kanıt statüsü verilmez. |

Mevcut What-If'in `impact.feasible=false` ve genel mesajı W02/W03 ayrımını **sağlamaz**; kabul için yeni durumun API yanıtı, UI ve JSON çıktısında korunması gerekir.

| ID | Akış | Beklenen sonuç |
| --- | --- | --- |
| I01 | Kanonik JSON → parse → `to_dict` → parse; CLI; `/v1/solve`; `/v1/decision/solve`, `compare`, `scenario` | Takvim, açık `horizon` ve `time_unit` kayıpsız; sonuç ve karar paketinde bulunur. What-If makineyi kaldırınca yalnız o makinenin takvimi çıkar; kalanlar ve ufuk aynen kalır. |
| I02 | `/v1/model` strict=true/false, aynı takvimli girdi | İkisi de `READY` ve aynı canonical takvim; `UNCONSUMED_FIELD` yok. Bozuk aralıkta `INTAKE_INVALID`; doğrudan canonical API'de `INVALID_PROBLEM`. |
| I03 | V2 `machines`, `jobs`, `calendar`, `metadata` CSV dosyaları ve karşılık gelen dört XLSX sayfası; önizleme → onay → canonical → JSON indir | `schema_version=2`, `horizon`, `time_unit`, makine kimliği/tür/başlangıç/bitiş ve özgün aralıklar tüm adımlarda eşit. Destek uygulanmadıysa takvimli dosya/onay açık `UNSUPPORTED_CALENDAR_INPUT`; asla takvimsiz çözüm yok. |
| I04 | UI manuel/gelişmiş, model doğrulama, çözüm, karşılaştırma, What-If ve JSON indirme | Girdi takvimliyse tüm geçişlerde korunur; düzenlenemeyen UI yolu açık hata verir. Sonuç çizelgesi pencere/bakım sınırına aykırı iş göstermez. |
| I05 | Draft/serbest metinde “M1 bakımı 3–5” isteği | Takvim doğru modellenmedikçe `DRAFT_READY`/çözüm yok; desteklenmeyen gereksinim görünür. |
| I06 | Yanlış alan adı `machine_calendar`, eksik makine takvimi, takvim alanı `null`, fazla makine, diğer aileye takvim | Sessiz düşme yok; alanı belirten açık hata. Bilinmeyen alanı non-strict intake uyarıyla geçirip çözmek yasak. |
| I07 | Takvimsiz Task 23–26 kabul örnekleri ve Task 6 `tests/test_scheduling.py` sözleşmesi | Önceki kabul sonuçları ve `makespan` hedefi değişmez; due/priority hâlâ hedefsizdir. |
| I08 | V1 iki CSV veya iki sayfalı XLSX şablonu; V2 dosyasını eski şema yoluna verme | V1 takvimsiz davranış ve çıktı değişmez. V2 eski yolda ek tablo/sayfa/sütun ya da sürüm nedeniyle açık hata alır; takvim bilgisi sessiz düşmez. |
| I09 | V2'de eksik/iki metadata satırı, yanlış sürüm, eksik `calendar`, yinelenen pencere veya makine, bilinmeyen makine/tür, sırasız/çakışan pencere, çalışma dışı bakım, kesirli/güvensiz sayı | Atomik ret; mevcut `{valid:false, issues, counts}` biçimiyle dosya/sayfa, satır, sütun ve makine bağlamı. Canonical JSON'da eşdeğeri `INVALID_PROBLEM`; `/v1/model` içinde `INTAKE_INVALID`. |
| I10 | Takvimli sonuç/What-If JSON indirme; varsa CSV/XLSX sonuç dışa aktarımı | `impact.outcome`, ufuk, birim, özgün pencereler ve yöntem/kanıt bilgisi kayıpsız. CSV/XLSX ihracat sunulmuyorsa açık unsupported durumu; sessiz eksiltme yok. |

Kabul kanıtı her vaka için girdi özeti, beklenen/gerçek sonuç, hata kodu, validator raporu ve exact oracle karşılaştırmasını kaydetmelidir. Uygulama bitmeden bu belge geçiş kriteridir; bir testin burada tanımlanması onun geçtiği anlamına gelmez.
