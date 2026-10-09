# Task 27B — Machine Calendar Core Implementation

Durum: **ACCEPTED / CLOSED (core implementation)**; ChatGPT değerlendirmesindeki kabul çekirdek uygulamayla sınırlıdır. Başlangıç HEAD `81864d8c67ea76a9ee34f72ca9a825eb339dd9ff` olarak doğrulandı. Hedefli rework, mevcut Task 27B diff’i üzerinde yapıldı; kabul edilmiş eski kayıtlar değiştirilmedi. `sources/AGENTS.md`, `sources/PROJECT_STATE.md` ve kabul edilmiş üç Task 27A raporu okundu. Commit, push, tag, deploy veya rebase yapılmadı.

## Uygulama

- `qit_solver/scheduling.py`: kanonik `machine_calendars`, `horizon`, `time_unit` alanları, özgün aralıkların kayıpsız JSON döngüsü, `minute` ve 0..2^53−1 güvenli tamsayı denetimi. `[start,end)` pencereler; bakım çıkarma; işin tek etkin pencereye sığması. Takvimsiz kesirli zaman yolu korunur. Exact tüm sıra/atama dallarını gezer ve her dalda ilk uygun pencereye yerleştirir. Heuristic deterministik pencere arar; yer bulamazsa kanıt iddiası içermez. Validator özgün available/maintenance aralıklarını solver pencere yardımcısını çağırmadan denetler, bakım çakışmasına öncelik vererek `MAINTENANCE_OVERLAP` ve `CALENDAR_WINDOW_VIOLATION` nedenlerini ayrı üretir, takvimli makespan için tam eşitlik uygular.
- `qit_solver/scheduling_service.py`: injected adayın sahte `OPTIMAL` metaverisini temizler; compare geçersiz adayı sıralamaz; takvimli `/v1/solve`, CLI ve compare sonucuna özgün canonical `problem` alanını ekler; exact kaynak/sınır hatasını heuristic başarıya gizlemez. Exact pencere erişimi 1.000.000 ile sınırlıdır; 10.000 auto / 50.000 exact yaprak sınırları korunur.
- `qit_solver/decision.py`: What-If `FEASIBLE`, `NO_SOLUTION_FOUND`, `PROVEN_INFEASIBLE` ayrımı ve eski `impact.feasible`; makine çıkarılınca yalnız onun takvimi çıkarılır. Takvimli optimum işareti için `search_complete=True` aranır.
- `qit_solver/model.py`, `qit_solver/intake.py`, `qit_solver/api.py`, `qit_solver/http_worker.py`: canonical/model/HTTP alan aktarımı, takvim/vardiya/bakım/makine uygunluğu niyeti taşıyan bilinmeyen anahtarların canonical ve non-strict intake içinde açık reddi ve ayrı `NO_FEASIBLE_SCHEDULE` / `HEURISTIC_NO_SCHEDULE` kodları.
- `qit_solver/business/import_files.py`, `qit_solver/business/production_import.py`: v2 işaretli CSV/XLSX girdisini `UNSUPPORTED_CALENDAR_INPUT` ile reddeder; v1 takvimsiz içe aktarma korunur.
- `qit_solver/draft.py`: vardiya/bakım/takvim serbest metin talebini unsupported requirement yapar.
- `qit_solver/web/app.js`, `qit_solver/web/scenario_contract.js`: heuristic sonuçsuzluğu kesin çözümsüzlük gibi göstermeme; What-If sonucunda takvim, ufuk ve birim aktarımını istemci tarafında denetleme. JSON indirme başarılı What-If sonrasında doğrulanmış senaryo paketini; normal çözümde baseline paketini kullanır. Yeni çözüm, başarısız/geçersiz deneme ve senaryo hedefi değişimi eski indirme durumunu temizler.
- `tests/test_task27b_calendar.py`: bağımsız brute-force oracle, C09/C10/C15/C17–C19, W03/W04, JSON/intake/API, sahte aday, import ve draft regresyonları. `tests/test_task27b_export_web.py`: gerçek Chrome indirmesinde baseline, başarılı/başarısız/geçersiz What-If ve yeni baseline geçişleri.

## Sınırlar ve ölçüm

128 available ve 128 maintenance / makine, toplam 2048 özgün aralık seçildi. Aşım açık `INVALID_PROBLEM` olur. Yerel ölçüm (tek iş, tek/16 makine, makine başına 128 available): 128 aralık parse 0.000149 s, solve 0.000039 s; 2048 aralık parse 0.001810 s, solve 0.000380 s. Bu bir kapasite garantisi değildir; dallanmanın tekrarlı pencere taramasını 1.000.000 erişim bütçesi sınırlar. Bütçe aşılırsa `EXACT_SAFETY_BOUND`; optimum/çözümsüzlük kanıtı üretilmez. HTTP ayrıca mevcut timeout ve bellek sınırlarını korur.

## Ertelenenler ve riskler

CSV/XLSX v2 içe/dışa aktarımı ve tam takvim editörü bu dilimde **DEFERRED**. V2 dosya içeriği mevcut import yolunda açık ret alır; UI'da takvim editörü açılmaz. CSV/XLSX sonuç dışa aktarımı mevcut üründe yoktur. UI takvimli çözümleri API'den aldığında JSON özgün aralıkları içerir, fakat görsel takvim bandı çizimi bu dilimde uygulanmadı. Takvimli UI uçtan uca düzenleme/onay akışı tamamlanmadan genel ürün erişimine açılmamalıdır. Çok dallı ve 2048 aralıklı adversarial performans yalnız güvenlik bütçesiyle sınırlanmıştır; operasyonel yük testi yapılmadı. Due date ve priority amaç/kısıt değildir. Kuantum avantajı iddiası yoktur.

Nihai doğrulama: 179 dar regresyon testi ve tam pytest paketinde 506 passed, 1 skipped. `git diff --check` temiz. Test ayrıntıları: `reports/task27b_acceptance_evidence.md`.
