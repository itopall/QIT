# Task 28A — P01–P15 pilot kabul protokolü

Durum: **PREPARATION REVIEW PENDING**. Bu belge bir yürütme kaydı veya pilot kabul kararı değildir. P01–P15'in başlangıç durumu **NOT_RUN**. Task 28 değerlendirmesi bu oturumda verilmiş Türkçe rapordur; repository'de ayrı `task28` rapor dosyası bulunmadı. Kaynak sınırlar: `sources/PROJECT_STATE.md`, `README.md`, Task 27B/27C-A/27C-B kabul raporları.

## Sabit kapsam ve çalışma sözleşmesi

- Ortam: Linux, Python 3.10+, `127.0.0.1`, **tek Uvicorn worker**. Dış ağa, çok worker'a ve gerçek işletme verisine kapsam genişletilmez.
- Model: tek operasyonlu paralel makine işleri; pozitif tamsayı dakika süreleri, makine uygunluğu, release, yarı açık `[start,end)` available ve maintenance pencereleri, açık horizon. Kesintisiz işlem ve tek makinede çakışmasızlık zorunlu. Amaç yalnız makespan; `due_dates` saklanır, kısıt veya amaç değildir. Öncelik, setup, iş sırası bağımlılığı, malzeme, operatör, gerçek tarih/saat dilimi/DST ve tekrar eden vardiya kuralları destekleniyor sayılmaz.
- Fixture kökü `fixtures/task28a/`: `base`, `variant_a` (M1 bakım uzatması), `variant_b` (M3'te J2 için kesintisiz pencere kalmaz), `p14_scale` ve `variant_c_operation.json` (M3 `machine_unavailable`). Her klasörde dört CSV, dört sayfalı XLSX ve beklenen canonical JSON vardır. Referans SHA-256 değerleri `sha256.json` içindedir. XLSX ham ZIP özeti dosyayı tanımlar; CSV/XLSX mantıksal eşdeğerliği canonical JSON özetiyle kararlaştırılır.
- Sunucu import preview/approval/edit/decision yolları `POST /v1/business/production/{preview,approve,editor/start,editor/preview,editor/canonical,decision/solve,decision/compare,decision/scenario,decision/export}`. Editör için `editor/state` ve gerektiğinde `invalidate` kullanılır. Editör sekme UUID'si, epoch ve canonical SHA istemci/sunucu sözleşmesine göre taşınır. Gerçek UI yolu: Üretim Planı Oluştur → V2 Excel/CSV → Önizle/Onayla → Takvimi Düzenle → yeni Önizle/Onayla → Çöz/Karşılaştır/What-If/JSON İndir.
- Bağımsız denetçi `scripts/task28a_pilot_oracle.py` QIT solver, validator, pencere veya yerleştirme yardımcılarını import etmez. Küçük fixture'da bütün uygun makine ve tamsayı başlangıçları sayar. Heuristic `NO_SOLUTION_FOUND` fizibilite kanıtı değildir. Pilot sonuç paketinin `result.solution`/`objective_value` alanları ayrıca bu araçla denetlenir; sonuç paketinin iç validator kaydı tek başına bağımsız kanıt sayılmaz.

## Kayıt ve karar kuralı

Her yürütme için `experiments/task28-pilot/<run_id>/` altında salt eklemeli kanıt paketi oluşturulmalı: `environment.json` (HEAD, `git status`, OS/CPU/RAM/Python/Chrome, config ve saat), `manifest.sha256`, vaka alt dizininde istek/yanıt JSON veya HAR, ekran görüntüsü/video gereken UI vakalarında, indirilen JSON, oracle çıktısı ve `decision.json`. Çerezler, oturum sırları ve özel veriler kanıt paketinden çıkarılmalı; fixture'lar sentetiktir.

Her vakanın `decision.json` alanları: `id`, `fixture_sha256`, `observed_http`, `observed_ui`, `oracle`, `evidence_paths`, `status`, `reason`. **PASS** yalnız bütün beklenen alt koşullar ve bağımsız denetim karşılanınca; **FAIL** beklenen davranışa aykırı ölçülen sonuçta; **BLOCKED** çevre/araç/kayıt eksikliği nedeniyle hüküm verilemeyince verilir. Çalıştırılmamış vaka **NOT_RUN** kalır. Timeout, exact güvenlik sınırı veya heuristic başarısızlığı otomatik PASS ya da kanıtlı infeasible sayılmaz. Yeniden deneme özgün gözlemi silmez; her deneme ayrı saklanır. Nihai pilot kabulü bu matriste otomatik verilmez.

## Kabul matrisi

`E/Pxx/` aşağıdaki run dizininde vakanın kanıt klasörüdür. Tüm satırların mevcut durumu **NOT_RUN**.

| ID | Fixture ve işlem sırası | Beklenen HTTP/UI; bağımsız oracle kontrolü | Zorunlu kanıt / PASS–FAIL–BLOCKED kapısı |
| --- | --- | --- | --- |
| P01 | `base`: dört CSV ile preview; yeni oturumda XLSX ile preview. | İkisi 200/`valid:true`; tam canonical ve SHA `sha256.json` ile eşit; `schema_version` canonical içinde yok. | `E/P01/{csv,xlsx}-response.json`, `canonical-diff.json`, dosya hashleri. Fark/eksik alan **FAIL**, okunamayan ortam **BLOCKED**. |
| P02 | `base`: gerçek Chrome'da V2 dosyalarını seç, Önizle. | Makine/iş/release/due/ufuk/minute ve tüm 7 aralık görünür; çözüm onaydan önce kapalı. Oracle, DOM ve response'u beklenen canonical ile karşılaştırır. | `E/P02/{network.har,preview.png,dom.json}`. Eksik/gizli veri veya erken çözüm **FAIL**. |
| P03 | `base` preview ID + yanlış digest dene, doğru digest ile onayla, aynı ID'yi tekrar onayla. | Yanlış digest 409 `PREVIEW_DIGEST_MISMATCH`; doğru onay 200 ve digest eşit; replay 409 `PREVIEW_USED`. | `E/P03/{requests,responses,ids-redacted}.json`; digest bağımsız yeniden hesaplanır. Sıra/kimlik karışırsa **FAIL**. |
| P04 | `base` onayından exact solve. | 200, `VALID`, makespan **10** ve tam arama metadata'sı; oracle sonucu 10, plan kural ihlalsiz. | `E/P04/{solve.json,oracle.json}`. Exact optimum/plan ayrışırsa **FAIL**; timeout olursa bu vaka **FAIL**, timeout ayrıca P14'e kaydedilir. |
| P05 | Aynı onayla heuristic solve; `variant_b` ile ayrı preview/onay/heuristic. | Başarılı plan varsa oracle kural ihlalsiz; sonuç yoksa `HEURISTIC_NO_SCHEDULE` ve kanıtlı infeasible iddiası yok. `variant_b` oracle sonucu yoktur. | `E/P05/{base,variant-b}-response.json`, `oracle.json`. Heuristic başarısızlığını `PROVEN_INFEASIBLE` yapmak **FAIL**. |
| P06 | `base` onayla; editörde M1 bakım `[3,4)`→`[3,5)`; yeni preview/onay. | Editör start/preview/onay 200; yeni digest `variant_a` ile eşit. Diğer bütün canonical alanlar aynı; A oracle optimum 10. | `E/P06/{before,after,diff,oracle}.json`, UI görüntüsü. İzin dışı alan değişimi veya eski digest **FAIL**. |
| P07 | P06 yeni onayı sonrası eski preview, approval, solve ve export kimliklerini kullan; eski Chrome sonucunu gözle. | Eski işlemler 409; eski sonuç/indirme kapalı; yeni onay kullanılabilir. | `E/P07/{network.har,ui.png,stale-responses.json}`. Eski paket görünür veya indirilebilir ise **FAIL**. |
| P08 | `variant_b` CSV preview/onay; exact ve heuristic solve. | Import 200; exact 422 `NO_FEASIBLE_SCHEDULE`, heuristic 422 `HEURISTIC_NO_SCHEDULE`. Oracle tüm tamsayı başlangıçlarını tarayıp çözüm bulmaz. | `E/P08/{preview,exact,heuristic,oracle}.json`. Exact kanıtsız statü veya heuristic kanıt iddiası **FAIL**. |
| P09 | `base` onayıyla compare. | 200; her aday aynı canonical baseline'a bağlı; exact/heuristic adayları ayrı oracle kontrolünden geçer, exact varsa optimum 10. Atlanan exact nedeni kayıtlıdır. | `E/P09/{compare,oracle-each}.json`; gizli baseline farkı veya geçersiz kabul edilmiş aday **FAIL**. |
| P10 | `base` onayıyla `variant_c_operation.json` What-If. | 200 karar paketi; baseline korunur, M3 çıkarılır; J2 uygun makinesi kalmadığı için `impact.outcome=PROVEN_INFEASIBLE`, `proof=structural`. | `E/P10/{scenario,canonical-diff,eligibility-check}.json`. Değişen baseline veya yanlış kanıt statüsü **FAIL**. |
| P11 | Gerçek Chrome'da iki farklı makine What-If isteğini kontrollü ters tamamlat; son seçili işlemi indir. | Son seçili `operation_id` DOM ve export'ta aynı; eski yanıt/operation 409 veya UI'da atılır. | `E/P11/{network.har,ui.png,scenario.json,operation-ids.json}`. Eski senaryo indirilirse **FAIL**. |
| P12 | `base` solve ve P10 senaryo JSON'larını indir. | Bağımsız JSON parse; baseline canonical SHA aynı; solver sonucu oracle geçerli; senaryo `impact`/operation kimliği doğru. | `E/P12/{baseline,scenario,oracle,sha256}.json`. Güncel onayla uyuşmayan paket **FAIL**. |
| P13 | `base` takviminde çakışan/sırasız bakım satırı yükle veya editörde oluştur; sonra düzelt. | Hata 422, satır/alan konumu görünür; hatalı preview/onay yok; düzeltme aynı taslaktan 200. | `E/P13/{bad,corrected}-response.json`, `ui.png`, `network.har`. Sessiz kabul veya kurtarılamama **FAIL**. |
| P14 | Aşağıdaki **dondurulmuş** ortamda `base` ve `p14_scale` ile import/solve/Chrome ölç; sonra kontrollü busy/timeout koşulu ve sağlık kontrolü. | Sayısal eşikler aşağıda; busy 503 `solver_busy`, timeout 504 `solver_timeout`, sonrasında `/health` 200. Ölçülen her plan oracle ile doğrulanır; `p14_scale` için exhaustive optimum iddiası yok. | `E/P14/{environment,raw-samples,summary,failures,health,oracle}.json`, HAR. Eşik aşımı/yanlış hata/bozuk plan **FAIL**; ortam sapması veya fault injection yokluğu **BLOCKED**. |
| P15 | Ayrı çerezli Chrome oturumları, preview/onay TTL, kopan yanıt ve gerçek server restart; yeni zincir kur. | Başkasının kimliği 409 owner mismatch; TTL 409 expired; restart sonrası eski ID 409 not found; yeni import/onay/solve çalışır. | `E/P15/{network.har,timeline,restart-log,recovery.json}`. Eski kimlik dirilirse veya yeni zincir kurulamazsa **FAIL**. |

## P14 ölçüm dondurması — pilot öncesi

Hazırlık ortamı: Linux `6.8.0-138-generic` x86_64; Python `3.10.12`; Chrome `148.0.7778.215`; Intel Core i7-13650HX, 20 mantıksal CPU, 23 GiB RAM. Bu kimlikler **ölçüm sonucu değildir**. Pilot aynı makinede, `127.0.0.1`, tek Uvicorn worker, varsayılan HTTP solver timeout **30 s**, en çok iki etkin solver, import tek slot ile yürütülür. Farklı makine/sürüm kullanılırsa `environment.json` sapmayı kaydeder ve P14 **BLOCKED** kalır; eşikler sonuç görüldükten sonra değiştirilmez. Arka planda başka benchmark/yoğun iş çalıştırılmaz; CPU/RAM kullanımı her örnekte kaydedilir.

Ölçüm: Her normal yol için **5 ısınma + 30 ardışık örnek**, tek istemci, monotonic uçtan uca wall time; p95 = sıralı 30 örnekte 29. değer (nearest rank), ayrıca medyan, min/max ve hata sayısı. Import: `base` ve `p14_scale` CSV/XLSX; exact: yalnız `base`; heuristic: `base` ve `p14_scale`; compare: `base`; UI: `p14_scale` 128 makine/2048 aralık. UI ölçümleri Performance API ile ilk render, makine değişimi, 50 satır sayfa geçişi, aralık ekle/sil + odak; DOM düğümü editör kökü altında sayılır. Her solve örneğinin sonucu bağımsız denetlenir; hata süre örneklerinden çıkarılmaz.

| Ölçüm | Dondurulmuş eşik |
| --- | ---: |
| Import CSV/XLSX p95 (`base` ve `p14_scale`) | ≤ 10.000 ms; sıfır başarısız normal istek |
| `base` exact/heuristic/compare p95 | ≤ 5.000 ms; sıfır başarısız normal istek |
| `p14_scale` heuristic p95 | ≤ 10.000 ms; sıfır başarısız normal istek |
| Chrome ilk render / makine geçişi / sayfa geçişi p95 | ≤ 200 / 200 / 200 ms |
| Chrome ekle/sil + odak p95; DOM düğümü | ≤ 100 ms; ≤ 1200 düğüm |
| Busy/timeout kurtarma | beklenen 503/504, ardından `/health` 200 ve yeni geçerli çözüm |

Timeout deneyi normal 30 örneklik süre dağılımına karıştırılmaz. Kontrollü gecikme/fault injection yalnız test altyapısında yapılır; üretim kodu ve solver davranışı değiştirilmez. `p14_scale` güvenlik tavanı örneğidir, genel üretim kapasitesi veya optimum kalite kanıtı değildir. `RLIMIT_AS` her alt sürece uygulanır; birleşik süreç ağacı bellek garantisi yoktur.

## Açık riskler

Gerçek işletme verisi, başka cihaz/tarayıcı, çok worker, restart sonrası kalıcı snapshot, tarih/saat dilimi dönüşümü, due/öncelik optimizasyonu ve kurumsal güvenlik bu protokolün kabul kapsamı dışındadır. Tek yerel P14 ölçümü kapasite garantisi vermez. Her kapsam genişlemesi ayrı protokol ve insan incelemesi gerektirir.
