# QIT — Kanonik Proje Durumu (PROJECT_STATE)

- **Durum:** QIT Solver MVP v0.1.0 (Yerel Pilot Sürüm Adayı — CONDITIONAL Pilot Hazırlığı; Issue #66) ve Hibrit Optimizasyon Platformu
- **Kanonik Tarih:** 2026-11-04
- **Otorite:** Tek kanonik çapraz-workstream gerçek durumu.
- **origin/main HEAD SHA:** `a4a63e4630bce629f15dfae3f351d53d44cfb616` (PR #79 merge commit'i sonrası güncel HEAD)

---

## 1. Solver MVP Ürün Durumu (P2-A ve P2-B Hazırlığı)

QIT Solver MVP, işletme verilerini (CSV, XLSX, JSON) kabul eden, doğrulayan, CP-SAT tabanlı çözücüyle optimize eden ve sonuçları web/CLI/API üzerinden sunan çalışan bir üretim çekirdeğidir.

### Tamamlanan ve Merge Edilen Kilometre Taşları (origin/main)
- **Milestone P1 (Beceriler, İş Yükü Kısıtları & Pilot Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0033`](sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md)). 36 pilot senaryosu, 0 kural ihlali, 125/125 test PASS.
- **TASK_OPT_22A-S1 (P2-A Core Ingestion):** **ACCEPTED / MERGED**.
  - **PR:** #9 (`task/TASK_OPT_22A-S1-p2a-core-ingestion`)
  - **Merge Commit SHA:** `a14ed566f10c66fe547144e782e3f605a6396f8c`
  - **İçerik:** CSV, XLSX ve JSON formatlarında tabular iş gücü veri alma, Pydantic doğrulama şemaları, `drop_penalty` katı kuralı ve fail-closed girdi filtreleme.
- **TASK_OPT_22A-S2 (MVP API & CLI Entegrasyonu):** **ACCEPTED / MERGED**.
  - **PR:** #13 (`task/TASK_OPT_22A-S2-mvp-api-cli`)
  - **Merge Commit SHA:** `fea7a2897e36f4e4142d6cf70d0d5f576ce97b45`
  - **İçerik:** P2-A işletme verisi için `python3 -m qit_solver solve-business` (ve alias `business-solve`) CLI komutu (`solve` genel problem JSON çözücüsüdür), HTTP API rotaları (`POST /v1/business/allocation/solve`, `import`, `template`), bağımsız Linux alt-süreç izolasyonu ve strict çözüm doğrulama.
- **TASK_OPT_22A-S3 (Business Web UI):** **ACCEPTED / MERGED**.
  - **PR:** #15 (`task/TASK_OPT_22A-S3-business-ui`)
  - **Merge Commit SHA:** `3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202`
  - **İçerik:** Yerel tarayıcı arayüzü (`http://127.0.0.1:8000/`), dosya seçimi ve form üzerinden yükleme, anlık veri doğrulama kartı, CSV formül enjeksiyonu (`=`, `+`, `-`, `@`) sanitizasyonu, kanonik SHA-256 digest gösterimi ve doğrulanmış çözüm indirme (JSON/CSV).
- **TASK_QIT_ISSUE18_HTTP_RESOURCE_STATUS (HTTP Subprocess Memory/Crash Handling):** **ACCEPTED / MERGED**.
  - **PR:** #19 (`fix/TASK_QIT_ISSUE18_HTTP_RESOURCE_STATUS`)
  - **Merge Commit SHA:** `5a28a598d22099d10d65a054f8d0bc4acd3c35fe`
  - **İçerik:** `RLIMIT_AS 128 MB` sanal adres tavanı altında alt-sürecin dinamik yükleme veya başlatma aşamasında sessizce çökmesi durumunda fail-closed 500 (`solver_execution_failed`), açık `MemoryError` durumunda ise 507 (`solver_resource_limit`) üretmesi semantiği korundu; deterministik mock testleri eklendi.
- **TASK_P2B_S1_PILOT_UI_GUIDE (Pilot UI Sadeleştirme & Türkçe Kılavuz):** **ACCEPTED / MERGED**.
  - **PR:** #22 (`task/TASK_P2B_S1_PILOT_UI_GUIDE`)
  - **Merge Commit SHA:** `7938da8b9876362af78f0b89d3e60adfb3e1c89f`
  - **İçerik:** Web UI üzerinde "İşleri çalışanlara dağıt" tıklandığında veya klavyeden seçildiğinde doğrudan modern P2-A Tabular Model paneline odaklanma (`document.activeElement.id === 'business-allocation-section'`) ve görünür alana kaydırma sağlandı. Eski form `#jump-to-p2a-btn` banner'ı ile korundu. `docs/user_guide_tr.md` ve `docs/pilot_checklist_tr.md` güncellendi.
- **TASK_P2B_S2_WHATIF_COMPARISON (İnteraktif Tabular Düzenleme & What-If Karşılaştırması):** **ACCEPTED / MERGED**.
  - **PR:** #24 (`task/TASK_P2B_S2_WHATIF_COMPARISON`)
  - **Merge Commit SHA:** `c640fec7e8b64f6b9f13da69894d06a80e761247`
  - **İçerik:** 4 tablolu (`resources`, `tasks`, `costs`, `metadata`) interaktif hücre düzenleme, `.p2a-cell-modified` rozeti, sıfırlama (`handleResetEdits`), alternatif senaryoyu bağımsız doğrulama (`handleWhatIfValidate`), CP-SAT ile çözme (`handleWhatIfSolve`), temel-alternatif metrik karşılaştırması (maliyet, durum, fark, atanan/düşürülen işler), görev atama diff tablosu, fail-closed hata konumu vurgulama (`.p2a-cell-error`) ve temel senaryo dokunulmazlığı.
- **TASK_P2B_S3_CSV_GANTT (Çizelgeleme Güvenli Operasyonel CSV & Gantt Kullanım Tablosu):** **ACCEPTED / MERGED**.
  - **Issue:** #26 (`[P2-B/S3] Çizelgeleme için güvenli operasyonel CSV ve Gantt kullanım tablosu` — CLOSED)
  - **PR:** #27 (`[P2-B/S3] Çizelgeleme için güvenli operasyonel CSV ve Gantt kullanım tablosu (#26)`)
  - **Merge Commit SHA:** `0e3f655453e75d33224401931c74fbc63f123d92` (`merged_at`: `2026-11-02T07:36:19Z`)
  - **Branch:** `task/TASK_P2B_S3_CSV_GANTT` (Head SHA: `5d9e4f9dee8c6fe5b76a0498c84f82c613663161`)
  - **İçerik:** Paralel makine çizelgeleme çözümlerinin operasyonel CSV olarak dışa aktarımı (`qit_solver.scheduling.export_scheduling_csv` ve `#export-csv`), RFC 4180 çift tırnak koruması, UTF-8 BOM (`\ufeff`), formül enjeksiyonu (`=`, `+`, `-`, `@`, `\t`, `\r`) ve tek tırnak (`'`) kayıpsız desanitizasyonu (`desanitize_csv_cell`), kanonik `SchedulingProblem` doğrulayıcısı (`validate_scheduling_candidate`), açık `trusted_verified_result=True` sınırı, `machine_id,start_time,completion_time,job_id` deterministik sıralaması, çakışma ve süre uyuşmazlığında fail-closed denetim, web arayüzünde tekil `extractVerifiedSchedulingRows` hattı üzerinden beslenen erişilebilir anlamsal Gantt kullanım tablosu (`#gantt-utilization-table`), durum rozetleri, makine kullanım oranı özetleri ve sıfırlama/hata/infeasible What-If durumlarında bayat verinin temizlenmesi.
- **TASK_P3_S1_CPSAT_SCHEDULING (Paralel Makine Çizelgeleme için OR-Tools CP-SAT Çözücü Motoru):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #72](https://github.com/itopall/QIT/issues/72) (`[P3/S1] Paralel makine çizelgeleme için OR-Tools CP-SAT çözücü motoru` — CLOSED)
  - **PR:** [Pull Request #73](https://github.com/itopall/QIT/pull/73) (`feat(p3-s1): paralel makine çizelgeleme için OR-Tools CP-SAT çözücü motoru (#72)`)
  - **Merge Commit SHA:** `023bc52284e4febf7592316b9c25372cf76b32c7`
  - **İçerik:** Paralel makine çizelgeleme ailesi (`parallel_machine_scheduling`) için OR-Tools CP-SAT çözücü desteği (`qit_solver.scheduling.solve_scheduling_cp_sat`). Klasik ve v2 takvimli (`available`, `maintenance`, `horizon`) kısıtların, makine uygunluğu (`job_eligibility`), release times ve makespan minimizasyonunun modellenmesi; `CPSATSolverAdapter` yetenek genişletmesi; `scheduling_service` ve API/CLI entegrasyonu; bağımsız `validate_scheduling_candidate` doğrulaması; OPTIMAL durumda `PROVEN_OPTIMAL` kanıt mintleme, FEASIBLE durumda küresel optimum iddiası kurmama (`NO_PROOF`), sentetik ölçekli tekrarlanabilir performans ölçümü.
- **TASK_P3_S2_DUE_DATES (Teslim Tarihi, Gecikme Cezası ve Ağırlıklı Amaç Fonksiyonu):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #74](https://github.com/itopall/QIT/issues/74) (`[P3/S2] Üretim çizelgelemede teslim tarihi, gecikme cezası ve ağırlıklı amaç fonksiyonu` — CLOSED)
  - **PR:** [Pull Request #75](https://github.com/itopall/QIT/pull/75) (`feat(p3-s2): due dates and weighted tardiness optimization (#75)` — MERGED)
  - **Merge Commit SHA:** `e8f26736d9274971baa5551c2eb1c0b50d5d6e64`
  - **Branch:** `task/TASK_P3_S2_DUE_DATES`
  - **İçerik:** Kanonik `parallel_machine_scheduling` veri modeline `priority_weights` (ve `weights`/`tardiness_weights` aliasları) eklendi; negatif değerler ve bilinmeyen işler için fail-closed doğrulama sağlandı. CP-SAT motoruna açık amaç seçimiyle `min_weighted_tardiness` ($\sum w_j \max(0, C_j - d_j)$) ve `min_total_tardiness` ($\sum \max(0, C_j - d_j)$) optimizasyonu kazandırıldı. Gecikme amaçları seçildiğinde eksik teslim tarihleri için fail-closed ret (`ProblemValidationError`) uygulandı. Erken bitiş cezası eklenmedi. Float süreler, teslim tarihleri ve öncelik ağırlıkları için kayıpsız tamsayı ölçekleme (`compute_exact_integer_scaling`) uygulandı; takvimli bakım/horizon kısıtları altında gecikme hesaplaması korundu. Bağımsız doğrulayıcı (`validate_scheduling_candidate`) seçilen amaca göre `recalculated_objective` hesaplayacak ve `job_tardiness`, `tardy_jobs_count`, `total_tardiness`, `weighted_tardiness` metriklerini denetleyecek şekilde genişletildi; objektif uyuşmazlığında sonuç reddedildi. Makespan kanıtının tardiness için yükseltilmesini engelleyen ve gerçek solver kanıtı ile bağımsız VALID doğrulaması gerektiren anti-elevation kuralları korundu. `/v1/capabilities`, `/v1/solve` ve CLI `--objective` entegrasyonu tamamlandı; API üzerinde üst seviye `objective` ile `cp_sat.objective` çelişkisinde fail-closed ret (`INVALID_REQUEST`) sağlandı. Küçük trade-off ve oracle testleri ile CP-SAT doğruluğu kanıtlandı.
- **DOCS/REF (QIT Kalıcı Teknik Referans Sistemi ve Çoklu Ajan Doğrulama Kılavuzu):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #76](https://github.com/itopall/QIT/issues/76) (`docs(ref): kuantum kalıcı teknik referans sistemi ve çoklu ajan seçim kılavuzu` — CLOSED)
  - **PR:** [Pull Request #77](https://github.com/itopall/QIT/pull/77) (`docs(ref): kuantum kalıcı teknik referans sistemi ve çoklu ajan seçim kılavuzu (#76)` — MERGED)
  - **Merge Commit SHA:** `b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`
  - **Branch:** `docs/76-technical-references`
  - **İçerik:** `docs/technical_references.md` kalıcı teknik referans sistemi oluşturuldu; klasik ve kuantum literatür referansları, çoklu ajan (ChatGPT, Codex, Antigravity) doğrulama protokolü ve seçim matrisi kanonik kural setine entegre edildi.
- **TASK_P3_S3_MULTI_OPERATION (Çok Operasyonlu İş Rotaları ve Öncelik Bağımlılıkları):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #78](https://github.com/itopall/QIT/issues/78) (`[P3/S3] Çok operasyonlu üretim çizelgeleme — birleşik mimari analiz ve uygulama` — CLOSED)
  - **PR:** [Pull Request #79](https://github.com/itopall/QIT/pull/79) (`[P3/S3] Çok operasyonlu üretim çizelgeleme — birleşik mimari analiz ve uygulama (#78)` — MERGED)
  - **Merge Commit SHA:** `a4a63e4630bce629f15dfae3f351d53d44cfb616`
  - **Branch:** `task/p3-s3-multi-operation`
  - **İçerik:** Çok operasyonlu iş rotaları ve operasyonlar arası öncelik bağımlılıkları (`end(A) <= start(B)`). Minimal ve geriye uyumlu `Operation` modeli, top-level `dependencies`/`precedences` ve job-level `routes` desteği eklendi; tek operasyonlu mevcut problemler hiçbir davranış değişikliği olmadan korundu. DFS tabanlı döngü denetleyicisi ile doğrudan ve dolaylı döngüler, öz-döngüler, bilinmeyen operasyon/iş/makine referansları, operasyonsuz işler ve negatif/sıfır süreler fail-closed olarak reddedildi. CP-SAT çözücüsünde operasyon düzeyinde NewOptionalIntervalVar ve AddNoOverlap kısıtları, operasyon takvim pencereleri, operasyon öncelikleri ve iş düzeyi tamamlama zamanı ($C_j = \max_{o \in O_j} end_o$) modellendi; makespan, toplam gecikme ve ağırlıklı gecikme amaç fonksiyonları uçtan uca korundu. Bağımsız `validate_scheduling_candidate` doğrulayıcısı operasyon kapsamı, öncelik ihlali, makine çakışması ve amaç bütünlüğünü bağımsız hesaplayacak şekilde genişletildi. OPTIMAL durumlarda `_mint_exact_execution_proof` korunurken FEASIBLE ve sahte aday durumlarında anti-elevation güvencesi sağlandı. Intake, `/v1/solve`, `/v1/solve-intake` API rotaları ve güvenli CSV dışa aktarımı (`export_scheduling_csv`) entegre edildi. ChatGPT REWORK kapsamında: intake tarihsel `operations` -> `jobs` eşanlamlısı geriye dönük uyumluluğu, modern `Operation` nesnesiyle ayrımı ve çelişkili/belirsiz alan kombinasyonlarının fail-closed reddi doğrulanarak test paketi 19 hedefli teste genişletildi.
- **TASK_P3_S4_SETUP_TIMES (Sıralamaya Bağlı Makine Hazırlık ve Ürün Değişim Süreleri):** **IN REVIEW / DRAFT PR**.
  - **Issue:** [Issue #80](https://github.com/itopall/QIT/issues/80) (`[P3/S4] Sıralamaya bağlı makine hazırlık ve ürün değişim süreleri (sequence-dependent setup/changeover times)`)
  - **PR:** Taslak PR (`task/p3-s4-setup-times` — AÇIK VE TASLAK / DRAFT)
  - **Branch:** `task/p3-s4-setup-times`
  - **İçerik:** Sıralamaya bağlı makine hazırlık/ürün değişim süreleri (sequence-dependent setup/changeover times) ve aile bazlı geçiş matrisleri. Kanonik `SchedulingProblem` ve `Operation` modellerine `setup_times`, `setup_families`, `initial_setup_times` (ve `changeover_times`, `setup_matrix`, `job_families`, `families`, `initial_setup` alias'ları) eklendi; negatif/NaN/Inf süreler, bilinmeyen makine/aileler, eksik geçişler, aile etiketi eksiklikleri ve çelişkili alias'lar fail-closed `ProblemValidationError` ile engellendi. CP-SAT motorunda her makine için opsiyonel dummy başlangıç düğümü ve self-loop'lar ile `AddCircuit` alt-tursuz ardışıklık kısıtları, opsiyonel geçiş süreleri (`op_start[j] >= op_end[i] + setup[i, j]`) ve ilk operasyon hazırlık süreleri (`op_start[j] >= init_setup[j]`) modellendi. Bağımsız `validate_scheduling_candidate` doğrulayıcısı makinedeki ardışık işler arasında `start_j - end_i >= setup`, ilk iş için `start_0 >= init_setup` ve bakım/takvim aralıklarıyla çakışmazlık (`[start - setup, start]` bakım pencereleriyle çakışamaz) kurallarını denetleyecek şekilde genişletildi; `total_setup_time`, `setup_times_by_machine` ve `op_setup_times` metrikleri eklendi. Yalnızca gerçek OPTIMAL durumlarda kanıt mintleme korundu, FEASIBLE ve sahte kanıtlarda anti-elevation güvencesi sağlandı. Intake, `/v1/solve` HTTP API rotaları, adapter routing ve `scheduling_service` entegrasyonu tamamlandı. Geriye dönük uyumluluk %100 korundu.
- **TASK_P3_S5_GANTT_WHATIF (Etkileşimli Üretim Gantt Çizelgesi ve What-If Senaryo Karşılaştırma Paneli):** **IN REVIEW / DRAFT PR (ChatGPT REWORK UYGULANDI)**.
  - **Issue:** [Issue #82](https://github.com/itopall/QIT/issues/82) (`[P3/S5] Etkileşimli üretim Gantt çizelgesi ve What-If senaryo karşılaştırma paneli`)
  - **PR:** Taslak PR [PR #83](https://github.com/itopall/QIT/pull/83) (`task/p3-s5-gantt-whatif` — AÇIK VE TASLAK / DRAFT)
  - **Branch:** `task/p3-s5-gantt-whatif`
  - **İçerik ve ChatGPT REWORK Düzeltmeleri:**
    - Üretim çizelgeleme için görsel ve etkileşimli Gantt bileşeni (`qit_solver/web/app.js`, `style.css`): makine satırları, zaman ekseni, iş/operasyon blokları, hazırlık/değişim (`setup_time`, `setup_start`) blokları, planlı bakım aralıkları (`maintenance_windows`), teslim tarihi ve gecikme uyarısı (`.gantt-tardy`), detaylı hover tooltip'leri ve renkli açıklama lejantı (`.gantt-legend`).
    - **Makespan Hesabı Düzeltmesi (`qit_solver/decision.py`):** `report.recalculated_objective`'in her zaman makespan olmadığı (`min_total_tardiness` ve `min_weighted_tardiness` amaçlarında gecikme değeri olduğu) ayrıştırıldı; gerçek makespan doğrulanmış operasyonların bitiş zamanlarından (`max(completion_time)`) hesaplandı. `objective_value`, `objective_name`, `makespan`, `total_tardiness` ve `weighted_tardiness` alanları birbirinden bağımsız ve açık tutuldu. Makine boş zamanı (`idle_time`) ve kullanım oranı (`utilization_percent`) gerçek makespan üzerinden doğru hesaplandı.
    - **Bakım Senaryosu Çalışma Pencereleri Koruması (`qit_solver/decision.py`, `scenario_contract.js`):** `scenario_problem()` içindeki yeni bakım penceresinin mevcut uygunluk aralıklarına sığmadığında çalışma saatlerini `[0, horizon]` olarak sıfırlama ve horizon'u genişletme davranışı kaldırıldı. Bakım aralığının mevcut uygunluk pencerelerinin dışına taşması, aralıkları aşması, mevcut bakımlarla çakışması veya horizon'u geçmesi durumları fail-closed olarak `ProblemValidationError` ile reddedildi; mevcut takvim (`available`), bakım ve horizon korunumu garanti altına alındı.
    - **Fail-Closed Sayısal Doğrulama (`qit_solver/decision.py`):** `due_date`, `priority_weight`, `duration`, `setup_time` ve `capacity` girdilerinde `is_finite_number` denetimiyle boolean (`True`/`False`), `NaN`, `Infinity`, negatif değerler ve geçersiz türler fail-closed olarak engellendi.
    - **What-If Karşılaştırma Paneli (`qit_solver/web/app.js`):** Farklı amaç fonksiyonlarında Gantt ve karşılaştırma tablolarında amaç değeri ile makespan ayrıştırıldı, eksen ve çubuk genişlikleri gerçek makespan'e bağlandı.
    - **Regresyon Testleri:** `tests/test_p3_s5_gantt_whatif.py` 12 testten 19 kapsamlı teste çıkarıldı (19/19 PASS). Hedef regresyon paketleri PASS.

### P2-B Pilot Hazırlık ve Uçtan Uca Denetim Durumu (Issue #20, #21, #23, #26, #66)
- **Issue #20 S0 Ön Denetimi:** `[P2-B/S0] Solver MVP pilot hazırlık denetimi ve kanıta dayalı kapsam kararı` kapsamında salt-okunur mimari ve risk denetimi tamamlandı; Faz B kapsamında 3 net uygulama dilimi belirlendi:
  1. *Dilim 1 (P2-B/S1):* Pilot Operasyon Bütünlüğü & Arayüz Sadeleştirme (İş gücü yönlendirme, Türkçe kılavuz/pilot checklist uyumu, kanonik handoff). [Merge edildi — Issue #21 / PR #22, Merge Commit `7938da8b9876362af78f0b89d3e60adfb3e1c89f`].
  2. *Dilim 2 (P2-B/S2):* İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru (UI üzerinde doğrudan hücre düzenleme, senaryo çözümü ve temel çözümle yan yana karşılaştırma). [Merge edildi — Issue #23 / PR #24, Merge Commit `c640fec7e8b64f6b9f13da69894d06a80e761247`].
  3. *Dilim 3 (P2-B/S3):* Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım (Paralel makine çizelgeleme çözümlerinin formül korumalı operasyonel CSV ve Gantt kullanım tablosu olarak indirilebilmesi). [Merge edildi — Issue #26 / PR #27, Merge Commit `0e3f655453e75d33224401931c74fbc63f123d92`].
- **Issue #66 Uçtan Uca Pilot Hazırlık Denetimi (2026-11-02):** Salt-okunur denetim sonucunda pilot hazırlık durumu **`CONDITIONAL` (Koşullu Hazır)** olarak tescil edilmiştir:
  - S1, S2 ve S3 geliştirme dilimlerinin tamamı `origin/main`e merge edilmiş ve kullanıcı yolculuğu adımlarının tümü `PASS_EVIDENCED` olarak doğrulanmıştır.
  - Pilot dağıtım hazırlığı koşulludur: Yalnızca yerel Linux ortamında (`127.0.0.1`), tek Uvicorn worker ile ve kanonik limitler (`RLIMIT_AS` 512 MiB sanal adres alanı, 30 saniye süre sınırı, 2 eşzamanlı alt-süreç) altında geçerlidir; küresel veya canlı üretime hazır değildir.
  - [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 timeout / kaynak hatası sözleşmesi) açık risk olarak izlenmektedir (pilot etkisi `LOW`).

---

## 2. Doğrulanmış Test Kanıtları (P3/S5, P3/S4, P3/S3, P3/S2, P3/S1 ve Tarihsel P2-B)

**P3/S5 güncel regresyon kanıtı (2026-11-04 — ChatGPT REWORK sonrası):** `task/p3-s5-gantt-whatif` dalı üzerinde `tests/test_p3_s5_gantt_whatif.py` ve ilgili regresyon paketleri:
- **P3/S5 Hedef Testleri (`tests/test_p3_s5_gantt_whatif.py`):** 19/19 PASS (çok operasyonlu rotalarla Gantt analizi, setup ve maintenance pencerelerinin analize yansıması, due date ve tardiness hesaplamaları, baseline dokunulmazlığı — problem ve analiz kopyası korunur, maintenance window ekleme ve takvim güncellemeleri, due date ve priority weight değişimi, duration işlem süresi değişimi, setup süresi değişimi, infeasible senaryoda baseline korunumu ve açık hata mesajı, FEASIBLE çözümde anti-elevation — PROVEN_MODEL_OPTIMUM vs NOT_PROVEN ayrımı, `/v1/decision/scenario` tüm senaryo tipleri API testi, fail-closed validation — geçersiz parametre reddi, min_total_tardiness ve min_weighted_tardiness için gerçek makespan hesabı ve amaç fonksiyonu ayrımı, bakım senaryosunda mevcut çalışma pencerelerinin ve horizon'un korunumu, bakım aralığının çalışma dışına taşması ve çakışması fail-closed reddi, geçersiz sayısal girdilerde [NaN, Inf, boolean, negatif, geçersiz tip] fail-closed ret, baseline dokunulmazlığı ve optimallik kanıtı, API düzeyinde tip ve taşma kontrolleri).
- **Hedef Regresyon Testleri:** **187/187 PASS** (`tests/test_p3_s5_gantt_whatif.py`: 19/19, `tests/test_decision.py`: 9/9 — browser local e2e dahil, `tests/test_web.py`: 7/7 — mobil responsive e2e dahil, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s3_multi_operation.py`: 19/19, `tests/test_p3_s4_setup_times.py`: 19/19, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15, `tests/test_p2b_s3_scheduling_e2e.py`: 10/10, `tests/test_p2b_s2_whatif_behavior_e2e.py`: 22/22).

**P3/S4 güncel tam regresyon kanıtı (2026-11-04):** `task/p3-s4-setup-times` dalı üzerinde `python3 -m pytest -q tests/` koşumu **1332 PASS / 1 SKIP / 0 FAIL** (525.99 s) verdi:
- **Toplam Test:** 1333
- **Başarılı (PASS):** 1332
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **0**
- **P3/S4 Hedef Testleri (`tests/test_p3_s4_setup_times.py`):** 19/19 PASS (asimetrik setup süreleri ve sıralama etkisi, aynı ailede sıfır setup, makineye bağlı setup süreleri, ilk operasyon başlangıç setup'ı, çok operasyonlu 2 iş ve öncelik-setup etkileşimi, setup süresinden kaçınmak için alternatif makine tercihi, takvim ve bakım çakışmazlığı, teslim tarihi ve ağırlıklı gecikme optimizasyonu, horizon aşımı infeasible ret, negatif/NaN/Inf fail-closed ret, bilinmeyen makine fail-closed ret, eksik geçiş matrisi fail-closed ret, eksik aile etiketi fail-closed ret, çelişkili alias girdi ret, bağımsız validatör ihlal tespiti, sahte optimallik proof anti-elevation, geriye uyumluluk ve oracle CP-SAT vs Exact karşılaştırması, intake ve `/v1/solve` HTTP API entegrasyonu).
- **Hedef Regresyon Testleri:** **132/132 PASS** (`tests/test_p3_s4_setup_times.py`: 19/19, `tests/test_p3_s3_multi_operation.py`: 19/19, `tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15).

**P3/S3 tarihsel tam regresyon kanıtı (2026-11-04):** `task/p3-s3-multi-operation` dalı üzerinde `python3 -m pytest -q tests/` koşumu **1313 PASS / 1 SKIP / 0 FAIL** (535.00 s) verdi:
- **Toplam Test:** 1314
- **Başarılı (PASS):** 1313
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **0**
- **P3/S3 Hedef Testleri (`tests/test_p3_s3_multi_operation.py`):** 19/19 PASS (3-4 aşamalı doğrusal rota, esnek makine uygunluğu, paylaşımlı makinelerde NoOverlap, işler arası öncelik bağımlılıkları, takvimli bakım/horizon kısıtları, due date ve ağırlıklı gecikme optimizasyonu, döngü tespiti ve bilinmeyen ID fail-closed retleri, bağımsız validator öncelik ihlali denetimi, OPTIMAL ve injected anti-elevation kanıt güvencesi, intake modelleme, güvenli CSV dışa aktarımı, `/v1/solve` ve `/v1/solve-intake` HTTP API rotaları, eski tek operasyonlu problemlerin tam geriye uyumluluk regresyonu; ChatGPT REWORK: tarihsel `operations` -> `jobs` string alias uyumluluğu, modern `Operation` nesnesi ayrımı, çelişkili/belirsiz alan kombinasyonlarının fail-closed reddi).
- **Hedef Regresyon Testleri:** **154/154 PASS** (`tests/test_p3_s3_multi_operation.py`: 19/19, `tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15, `tests/test_intake.py`: 41/41).

**P3/S2 tarihsel tam regresyon kanıtı (2026-11-03):** `task/TASK_P3_S2_DUE_DATES` dalı üzerinde `python3 -m pytest -q tests/` koşumu **1294 PASS / 1 SKIP / 0 FAIL** (534.53 s) verdi:
- **Toplam Test:** 1295
- **Başarılı (PASS):** 1294
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **0**
- **P3/S2 Hedef Testleri (`tests/test_p3_s2_due_dates_tardiness.py`):** 17/17 PASS (şema doğrulaması, negatif/bilinmeyen iş fail-closed ret, gecikme amaçlarında teslim tarihi eksikliği fail-closed ret, makespan ile gecikme optimumlarının farklı kararlar ürettiği trade-off kanıtı, öncelik ağırlıklarının iş sırasını tersine çevirmesi kanıtı, takvimli bakım/horizon kısıtları altında gecikme, kayıpsız float scaling, bağımsız doğrulayıcı gecikme hesaplaması ve bütünlük mismatch tespiti, makespan kanıtının tardiness'a yükseltilememesi anti-elevation, exhaustive exact_reference oracle çapraz doğrulama, `/v1/capabilities` ve `/v1/solve` uçtan uca API doğrulaması, CLI `--objective` entegrasyonu, 10-30 iş sentetik pilot karşılaştırması, API üst seviye/çözücü amaç çelişkisi fail-closed reddi ve amaç korunumu).
- **Hedef Regresyon Testleri:** **135/135 PASS** (`tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15, `tests/test_intake.py`: 41/41).

**P3/S1 tarihsel tam regresyon kanıtı (2026-11-03):** `task/TASK_P3_S1_CPSAT_SCHEDULING` dalı üzerinde `python3 -m pytest -q tests/` koşumu **1277 PASS / 1 SKIP / 0 FAIL** (607.38 s) verdi:
- **Toplam Test:** 1278
- **Başarılı (PASS):** 1277
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **0**
- **P3/S1 Hedef Testleri (`tests/test_p3_s1_cpsat_scheduling.py`):** 16/16 PASS (basit bilinen optimum, farklı makine süreleri ve uygunluğu, release time kısıtları, v2 takvimli available/maintenance pencereleri, horizon sınırları, infeasible schedule ret, timeout/unknown konfigürasyonu, bağımsız validatör sahte aday reddi, adapter routing, PROVEN_OPTIMAL kanıt doğrulaması, CLI ve HTTP API `/v1/solve` çözümü, kaynak atama ve exact/heuristic regresyonu; ChatGPT REWORK kapsamında: gerçek CP-SAT FEASIBLE durumu, gerçek UNKNOWN/timeout durumu, optimalite kanıtı anti-elevation ve tampering savunmaları).
- **P3/S1 Sentetik Performans Denemeleri (Linux x86_64, 14 physical/20 logical CPU, 24 GB RAM):**
  - *10 iş / 3 makine (Klasik):* 0.1745s, OPTIMAL, makespan 27.0, best_bound 27.0, gap 0.0, VALID.
  - *10 iş / 3 makine (Takvimli v2):* 0.0157s, OPTIMAL, makespan 34, best_bound 34.0, gap 0.0, VALID.
  - *20 iş / 3 makine (Klasik):* 0.1247s, OPTIMAL, makespan 49.0, best_bound 49.0, gap 0.0, VALID.
  - *20 iş / 5 makine (Takvimli v2):* 0.0774s, OPTIMAL, makespan 30, best_bound 30.0, gap 0.0, VALID.
  - *30 iş / 5 makine (Klasik):* 1.4805s, OPTIMAL, makespan 34.0, best_bound 34.0, gap 0.0, VALID.
  - *30 iş / 5 makine (Takvimli v2):* 1.9582s, OPTIMAL, makespan 35, best_bound 35.0, gap 0.0, VALID.
  - *50 iş / 5 makine (Klasik, time_limit=20s):* 20.0063s, FEASIBLE (optimalite kanıtlanamadı), makespan 59.0, best_bound 31.0, gap 28.0 (gap %47.46), VALID.
  - *50 iş / 10 makine (Takvimli v2, time_limit=20s):* 7.7100s, OPTIMAL, makespan 22, best_bound 22.0, gap 0.0, VALID.

**P2-B/S3 tarihsel tam regresyon kanıtı (2026-11-02):** `task/TASK_P2B_S3_CSV_GANTT` dalı üzerinde `python3 -m pytest -q tests/` koşumu **1261 PASS / 1 SKIP / 0 FAIL** (571.20 s) verdi:
- **Toplam Test:** 1262
- **Başarılı (PASS):** 1261
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **0**
- **P2-B/S3 Hedef Testleri:**
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS (RFC 4180 çift tırnak, UTF-8 BOM `\ufeff`, formül enjeksiyonu `=,+,-,@,\t,\r` ve tek tırnak sanitizasyonu, lossless desanitization round-trip, kanonik SchedulingProblem doğrulaması, eksik/mükerrer/bilinmeyen iş/makine ve süre uyuşmazlığında fail-closed ret, trusted_verified_result sınırı).
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS (Gerçek Playwright Chromium headless tarayıcıda Gantt tablosu `#gantt-utilization-table`, CSV indirme `#export-csv`, formül sanitizasyonu, sıfırlama/hata/503/504 ve infeasible What-If senaryolarında bayat veri temizliği, görsel `.gantt` çubuk grafiğinin korunması, eksik/mükerrer/çelişkili metriklerde fail-closed veri bütünlüğü).
  - **P2-B/S3 Paket Toplamı:** 25/25 PASS.
- **Ayrı Kusur Takibi (Issue #25):** Bu tam koşumda ve münferit çalıştırmada `tests/test_task20_execution.py` (13/13 PASS) başarılı olmuştur; ancak 128 MiB HTTP worker altındaki sıralama/yük bağımlı 504 zaman aşımı davranışı [Issue #25](https://github.com/itopall/QIT/issues/25) ile bağımsız olarak takip edilmeye devam etmektedir.

**Tarihsel P2-B/S1 kanıtı:** `main` ağacı (`5a28a598d22099d10d65a054f8d0bc4acd3c35fe`) temel alınarak izole worktree içinde tam regresyon testi çalıştırılmıştır (2026-10-29). Bu sonuç güncel PR #24 regresyon sonucu değildir:

- **Toplam Test:** 1210
- **Başarılı (PASS):** 1209
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **0**
- **P2-B/S1 Hedef Testleri:**
  - `tests/test_p2a_s3_browser_e2e.py::test_p2b_s1_workforce_goal_navigation_and_legacy_compatibility`: PASS (Odak, viewport görünürlüğü, banner butonu ve klavye gezinmesi deterministik olarak kanıtlandı).
  - `tests/test_guided_web.py`: 2/2 PASS (Geriye uyumluluk korundu).
- **P2-A Özel Test Paketi:**
  - `tests/test_p2a_ingestion.py`: PASS (tüm durumlar)
  - `tests/test_p2a_s2_workflow.py`: PASS (tüm durumlar)
  - `tests/test_p2a_s3_browser_e2e.py`: PASS (tüm durumlar)
  - `tests/test_p2a_s3_web_unit.py`: PASS (tüm durumlar)
  - **P2-A Paket Toplamı:** 131/131 PASS.

**PR #24 / P2-B/S2 güncel tam regresyon kanıtı (2026-10-30):** `996bd43c31e2e190b5755ef9886577d230557570` üzerinde `python3 -m pytest -q tests/` koşumu **1234 PASS / 1 SKIP / 1 FAIL** (530 s) verdi. Önceki 1213 PASS / 1 SKIP / 1 FAIL koşumunda başarısız olan `test_task27cb_editor.py::test_editor_import_csv_xlsx_lossless_and_horizon` bu koşumda PASS oldu; eski 413'ün kesin tetikleyicisi yeniden üretilemedi. Güncel FAIL `tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error`: 128 MiB HTTP worker için beklenen 500/507 yerine 504 timeout. Bu test temiz `origin/main` (`7938da8`) ve PR HEAD üzerinde aynı iki testlik sırada da başarısız oldu; PR değişikliğinden bağımsız mevcut kusur [Issue #25](https://github.com/itopall/QIT/issues/25) ile izleniyor. 0 FAIL iddiası yoktur; bellek sınırları ve test atlama durumu değiştirilmedi. Son hedef koşumu `python3 -m pytest -q tests/test_p2b_s2_whatif_behavior_e2e.py tests/test_p2a_s3_browser_e2e.py` **34 PASS / 0 FAIL** (98,06 s; kod commit'i `996bd43`).

---

## 3. Güncel Sistem ve Güvenlik Sınırları

1. **İşletim ve Dağıtım:** Yalnızca yerel Linux ortamında `127.0.0.1` üzerinden tek Uvicorn worker ile çalıştırılmalıdır. Çoklu worker senaryoları küresel kapasite denetleyicisi bulunmadığı için desteklenmez.
2. **Kapasite ve Kuyruk Sözleşmesi:** Tek Uvicorn worker süreci kapsamında en fazla 2 aktif optimizasyon alt-süreci (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`) çalışabilir. İstekler kuyruğa alınmaz veya bekletilmez; yuvalar doluysa anında HTTP 503 `solver_busy` döner.
3. **Kaynak İzolasyonu:** Her optimizasyon isteği bağımsız bir alt-süreçte (`RLIMIT_AS` 512 MiB sanal adres tavanı, 30s varsayılan süre, en fazla 120s) çalıştırılır.
4. **Kuantum Avantajı Durumu:** **Kuantum avantajı / kuantum hızlanması iddiası kesinlikle YOKTUR.** Çözücü motorumuz klasik CP-SAT'tır. Kuantum simülatörü küçük modellerde deneysel amaçlıdır.

---

## 4. Tarihsel Ar-Ge ve Kilometre Taşları Özeti (Kaynak Karar Bağlantıları)

*(Ayrıntılı teknik kararlar `sources/decisions/` altında, deneysel kanıtlar `experiments/` ve handoff belgeleri `sources/handoffs/` dizinindedir.)*

- **Milestone M1 (Gate-Level QAOA & IBM Fez QPU Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0011`](sources/decisions/DEC-0011-m1-real-qpu.md), [`DEC-0012`](sources/decisions/DEC-0012-m1-real-qpu-provenance-disposition.md), [`DEC-0013`](sources/decisions/DEC-0013-m1-milestone-closure.md)). `ibm_fez` üzerinde 12×256 shot ile doğrulanmış deneysel optimizasyon sinyali; kuantum avantajı iddiası yoktur.
- **Milestone M2 (Çoklu Örneklem Genelleme ve Ölçekleme):** **ACCEPTED / CLOSED** ([`DEC-0014`](sources/decisions/DEC-0014-m2-protocol-architecture-freeze.md), [`DEC-0021`](sources/decisions/DEC-0021-m2-milestone-closure.md)). Çoklu örneklemde fizibilite ve kıyaslama protokolü dondurulmuştur.
- **Milestone M3 (Ayrık Araştırma Kolu & İleri Doğrulama):**
  - **Gate G-M3-4A (Track 4 Protokol Git Uzlaştırması):** **MERGED / CONSOLIDATED** via PR [#31](https://github.com/itopall/QIT/pull/31) (`7f2b5d3527f17def6d27d27ed39873999bc394cd` -> `main`; Issue #28, #29, #30). 2026-10-15 tarihinde dondurulan normatif protokol [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](docs/m3/TRACK4_COMPARISON_PROTOCOL.md) (SHA-256 `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`) ve tarihsel dondurma kaydı [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](docs/m3/G_M3_4A_FREEZE_RECORD.md) (SHA-256 `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8`) 2026-11-02'de Git'e uzlaştırıldı; erratum kaydı [`docs/m3/G_M3_4A_ERRATUM_01.md`](docs/m3/G_M3_4A_ERRATUM_01.md) eklendi.
  - **H4.2 Karar Kılavuzu Durumu:** [`docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md`](docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md) belgesi **PROPOSED / AWAITING_HUMAN_APPROVAL** durumundadır (D4 telemetri kuralı, karar matrisi, baseline ve ölçüm gürültüsü gibi yeni normatif öneriler henüz insan operatör tarafından onaylanmamıştır; Issue #32, #33).
  - **Gate G-M3-4B / 896-Vaka Kampanyası:** **NOT_AUTHORIZED / NOT_RUN**. Kuantum avantajı / hızlanması iddiası kesinlikle **YOKTUR**. 0 Aer simülasyonu, 0 shot, 0 QPU çağrısı, 0 ücretli API kullanımı.
  - **WP7 Güvenlik & İzolasyon:** C5.2-B sentetik kapsamı kapatıldı ([`DEC-0024`](sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md)); saf doğrulayıcılar (M7A) kabul edildi ([`DEC-0026`](sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md)). Bağımsız kurumsal güvenlik denetimi ([`DEC-0023`](sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md)) ve üretim geçişi beklemededir.
- **Milestone L4 (Klasik CP-SAT Seçimi):** **ACCEPTED / CLOSED** ([`DEC-0032`](sources/decisions/DEC-0032-milestone-l4-closure-and-product-roadmap.md)). Hibrit ayrıştırma ve benchmarking sonucunda CP-SAT varsayılan üretim çözücüsü olarak seçildi.
- **Milestone P1 (Pilot Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0033`](sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md)).
- **Kalıcı Teknik Referans Sistemi:** **ACCEPTED / MERGED** ([Issue #76](https://github.com/itopall/QIT/issues/76), [Pull Request #77](https://github.com/itopall/QIT/pull/77), Merge Commit SHA: `b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`). [`docs/technical_references.md`](docs/technical_references.md) belgesi ile onaylanmış 6 harici kuantum ve hibrit optimizasyon referans deposu (`ShisheerKaushik24/Quantum_projects`, `indrag49/QGameTheory`, `qosf/awesome-quantum-software`, `quantumlib/Cirq`, `PennyLaneAI/pennylane`, `AlexKrasnok/quantum-computing-lectures`) görev odaklı seçici inceleme, lisans doğrulama ve kod/bağımlılık dokunulmazlığı ilkeleriyle belgelendi. `OSUrobotics/apple-harvest` kesinlikle kapsam dışı bırakıldı; üretim çizelgeleme önceliği ve sıfır kuantum avantajı iddiası ilkesi korundu.

---

## 5. Sıradaki Karar Kapıları (Next Gates)

1. **P2-B/S1 Onay Kapısı:** `P2B_S1_PILOT_UI_GUIDE_ACCEPTANCE_GATE` (Issue #21 / PR #22 kapsamında kabul edilip merge edildi — `7938da8b9876362af78f0b89d3e60adfb3e1c89f`).
2. **P2-B/S2 Onay Kapısı:** `P2B_S2_TABULAR_WHATIF_GATE` (Issue #23 / PR #24 kapsamında kabul edilip merge edildi — `c640fec7e8b64f6b9f13da69894d06a80e761247`).
3. **P2-B/S3 Onay Kapısı:** `P2B_S3_SCHEDULING_OPERATIONAL_EXPORT_GATE` (Issue #26 / PR #27 kapsamında kabul edilip merge edildi — `0e3f655453e75d33224401931c74fbc63f123d92`).
4. **P2-B Pilot Dağıtım Hazırlığı Kapısı:** `P2B_PILOT_READINESS_CONDITIONAL_GATE` (Issue #66 salt-okunur denetim sonucu CONDITIONAL; yerel tek worker / 512 MiB tavanı / Issue #25 açık risk kısıtlarıyla).
5. **P3/S3 Çok Operasyonlu Çizelgeleme Kapısı:** `P3_S3_MULTI_OPERATION_GATE` (Issue #78 / PR #79 kapsamında kabul edilip merge edildi — `a4a63e4630bce629f15dfae3f351d53d44cfb616`).
6. **P3/S4 Setup/Changeover Süreleri Kapısı:** `P3_S4_SETUP_TIMES_GATE` (Issue #80 kapsamında sıralamaya bağlı makine hazırlık/ürün değişim süreleri modelleme, CP-SAT AddCircuit, bağımsız validatör ve API/test doğrulaması; Taslak PR inceleme aşamasında).
7. **M3 G-M3-4A H4.2 Normatif Onay Kapısı:** `G_M3_4A_H42_CLARIFICATION_HUMAN_APPROVAL_GATE` (H4.2 karar matrisi, D4 zorunlu telemetri kuralı ve ölçüm gürültüsü önerilerinin insan operatör incelemesi ve onayı; Issue #32, #33).
8. **M3 Ayrık Araştırma ve Güvenlik Kapıları:** `C5_2_DURABLE_BINDING_DESIGN_GATE`, `DEC-0023_INDEPENDENT_SECURITY_AUDIT` ve henüz yetkilendirilmemiş olan `G_M3_4B_CAMPAIGN_AUTHORIZATION_GATE` (`NOT_AUTHORIZED / NOT_RUN`).
9. **Kalıcı Teknik Referans Sistemi Onay Kapısı:** `DOCS_REF_SYSTEM_APPROVAL_GATE` (Issue #76 / PR #77 kapsamında kabul edilip merge edildi — `b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`).
