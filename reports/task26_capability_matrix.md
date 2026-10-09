# Task 26 — Mevcut yetenek matrisi

Durumlar: **SUPPORTED** = mevcut model/akışta çalışır; **PARTIAL** = veri veya dar senaryo karşılığı vardır fakat iş kuralı bütünüyle uygulanmaz; **UNSUPPORTED** = mevcut karar modelinde uygulanmaz. Kod kanıtı `45957a3092a16b8809365dbf7b9acbcb10fa0fd7` commitine göredir. Bir alanın parse edilmesi, kısıt veya amaç olarak uygulandığı anlamına gelmez.

| Yetenek | Durum | Kod kanıtı ve gerçek sınır |
| --- | --- | --- |
| Paralel makine girdisi: iş, makine, makineye göre pozitif işlem süresi | SUPPORTED | `qit_solver/scheduling.py:18-27,59-83`; her iş bir uygun makinede bir kez çalışır. |
| İşe göre makine uygunluğu | SUPPORTED | `qit_solver/scheduling.py:32-33,68-83,165-167`; uygun olmayan makine reddedilir. |
| İşin serbest bırakılma zamanı | SUPPORTED | `qit_solver/scheduling.py:35-36,84-91,173-174,206-214`; kanonik JSON/intake yolunda geçerlidir. CSV/XLSX ve basit üretim formunda alan yok (`qit_solver/business/production_import.py:18,133-139`; `qit_solver/web/app.js:18`). |
| Teslim tarihi | PARTIAL | `qit_solver/scheduling.py:26-27,84-91,94-106` saklar; solver ve validator `:143-263` yalnızca makespan/uygunluğu işler, gecikme veya deadline ihlalini ölçmez. İçe aktarma/form alanı da yok. |
| Makinede tek iş ve çakışmasız plan | SUPPORTED | `qit_solver/scheduling.py:143-195`; sürenin ve başlangıcın doğruluğu da denetlenir. |
| Makine vardiyası, bakım zaman penceresi, tatil | UNSUPPORTED | Kanonik çizelgeleme alanları `qit_solver/scheduling.py:18-27` içinde takvim yok; doğrulayıcı `:143-195` bu aralıkları denetlemez. `machine_unavailable` senaryosu makineyi tümüyle çıkarır (`qit_solver/decision.py:125-140`), zaman penceresi değildir. |
| Sipariş önceliği, son teslimi zorunlu tutma, ağırlıklı gecikme | UNSUPPORTED | Tek çizelgeleme amacı `makespan` (`qit_solver/intake.py:30-35`); sezgisel sıralama öncelik almaz (`qit_solver/scheduling.py:245-263`). |
| Çok operasyonlu iş, operasyon sırası, kurulum/değişim süresi | UNSUPPORTED | Kanonik bir iş tek süreli operasyondur (`qit_solver/scheduling.py:18-27,109-115,175-179`); öncelik ilişkisi veya setup matrisi yok. |
| En küçük son bitiş zamanı (makespan) | SUPPORTED | `qit_solver/scheduling.py:189-195,217-263`; kesin yöntem küçük arama alanında model optimumunu verir, sezgisel yöntem garanti vermez. |
| Otomatik, kesin, klasik sezgisel, karşılaştırma | SUPPORTED | `qit_solver/scheduling_service.py:56-84,115-149`; otomatik eşik 10.000, kesin güvenlik üst sınırı 50.000 tahmini dal (`qit_solver/scheduling.py:14-15,198-203`). |
| Çizelgelemede yerel kuantum solver | UNSUPPORTED | `qit_solver/scheduling_service.py:64-67,83-84`; `quantum_local` yalnızca küçük atama modellerinde deneysel (`qit_solver/constants.py:31-32`). |
| Bağımsız aday ve amaç doğrulaması | SUPPORTED | `qit_solver/scheduling.py:143-195`; yapı, tamlık, uygunluk, release, çakışma, süre ve makespan denetlenir. İşletme takvimi ve teslim tarihi doğrulanmaz. |
| Üretim CSV/XLSX içe aktarma | PARTIAL | `qit_solver/business/production_import.py:18,98-145`: `machines(name)` ve `jobs(name,processing_times,eligible_machines)` şablonu; release, due, vardiya, bakım, öncelik aktarılmaz. İki CSV veya tek XLSX; önizleme çözmez. |
| JSON girdi ve doğrulanmış sonuç dışa aktarma | SUPPORTED | Kanonik JSON `qit_solver/model.py:376-386`; CLI `qit_solver/cli.py:19,135-169`; tarayıcı yerel JSON indirme `qit_solver/web/app.js:62`. Çıktı işletme kuralı uygunluğunu kanıtlamaz. |
| Üretim What-If | PARTIAL | `qit_solver/decision.py:118-141`: bir makineyi tamamen kaldırma. Kısmi duruş, vardiya veya alternatif teslim hedefi yok. |
| İş gücü: yetkinlik, iş sayısı kapasitesi, saatlik maliyet × süre | SUPPORTED | `qit_solver/business/workforce.py:96-172`; beceri eşleşmesi normalize edilmiş tam eşleşme, kapasite iş sayısıdır; amaç toplam tahmini maliyet. |
| İş gücü: saat bazlı kapasite, vardiya, fazla mesai, adalet | UNSUPPORTED | `qit_solver/model.py:21-35,151-193` kapasite tam sayı iş adedidir; `qit_solver/business/workforce.py:163-173` bu kuralları üretmez. |
| Atamada DROP ve görev uygunluğu | SUPPORTED | Kanonik modelde `qit_solver/model.py:21-35,49-77,134-185`; işletme iş gücü formu tüm işleri zorunlu atar (`qit_solver/business/workforce.py:163-166`). |
| Yerel çalışma sınırları | PARTIAL | Linux/Python 3.10+, localhost/tek worker (`docs/user_guide_tr.md:3-14`); HTTP varsayılan 30 sn, en çok 120 sn, 512 MB alt süreç adres alanı, iki aktif çözüm (`qit_solver/http_execution.py:13-29,82-101`). Toplam süreç ağacı cgroup garantisi yok (`sources/PROJECT_STATE.md`). |

**Kanıt ayrımı:** Task 25'in 20 sentetik girdideki 144 `VALID / MATCH` yeniden denetimi (`reports/task25_pilot_acceptance.md`) yalnızca o girdiler ve mevcut matematiksel kısıtlar içindir. Gerçek işletme verisi, vardiya/bakım uygunluğu ve üretim ölçeği için ölçüm değildir.
