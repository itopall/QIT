# QIT — Kanonik Proje Durumu (PROJECT_STATE)

- **Durum:** QIT Solver MVP v0.1.0 (Kontrollü Yerel Pilot — **READY**, yalnız kontrollü yerel pilot kapsamı; **üretim hazırlığı onaylanmadı**, kapıları [Issue #357](https://github.com/itopall/QIT/issues/357)'de açık; Issue #66 CLOSED 2 Aralık 2026) ve Hibrit Optimizasyon Platformu
- **Kanonik Tarih:** 2026-12-06
- **Otorite:** Tek kanonik çapraz-workstream gerçek durumu.
- **origin/main HEAD SHA (bu senkronizasyonun tabanı):** `0732d1b` (PR #415 merge commit'i, 6 Aralık 2026 17:53 UTC). Önceki senkronizasyon tabanı `a9ce223` (PR #411; belge güncellemesi PR #413 `646b01e`), ondan öncekisi `f5a632e` (PR #406; belge güncellemesi PR #407 `44ceaae`), ondan öncekisi `e63e2fa` (PR #402; belge güncellemesi PR #403 `cb0892a`), ondan öncekisi `a4dbb04` (PR #398; belge güncellemesi PR #399 `b976a2e`), ondan öncekisi `434b55c` (PR #386), ondan öncekisi `111ad67` (PR #164) idi; `111ad67` → `0732d1b` arası §1 «P5, P6 ve CI Hatları» ile «Üretim Hazırlığı ve İş Değeri Hatları» alt bölümlerinde özetlenir. Bölümlerdeki önceki SHA'lar ve test sayıları tarihsel kanıttır.

### Güncel Pilot Kararı (13 Kasım 2026 — kanonik)

Kanonik karar: [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822) (insan kabul kararı).

- **PILOT_READINESS = `READY` — yalnızca kontrollü yerel pilot.** Üretim hazırlığı, çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası **onaylanmamıştır**. Bu karar otomatik testlerin tek başına verdiği bir karar değildir.
- **UAT-17 kanıt istisnası:** Proje sahibi, 12 Kasım tarihli geçmiş rollback işleminin kayıt dosyasının eksikliği için açık kanıt istisnası vermiştir. `~/qit_p4_r4_human_uat/uat_17_rollback.log` mevcuttur (8000 portu kapalı, Git çalışma ağacı temiz, 51 worktree korunuyor) ancak **geçmiş rollback kanıtı değildir**; geçmiş işlem geriye dönük kanıtlanmış sayılmaz.
- **UAT-07:** Gantt bloklarında mavi klavye odak çerçevesi doğrudan görüldü — `HUMAN_PASS / OPERATOR_REPORTED`.
- **Test kanıtı (`111ad67`, [Issue #162 raporu](https://github.com/itopall/QIT/issues/162#issuecomment-6828383799)):** **1435 passed / 1 skipped / 0 failed**, 7/7 JS kontrolü, 12/12 otomatik UAT. Kalan teknik kontroller: [otomasyon raporu](https://github.com/itopall/QIT/issues/162#issuecomment-6849285856); son uzlaştırma: [kabul denetimi](https://github.com/itopall/QIT/issues/162#issuecomment-6849431070).
- **Bilinen sınırlar / kabul edilen artık riskler:**
  - Yalnız yerel Linux, `127.0.0.1`, tek worker; varsayılan `512 MiB` `RLIMIT_AS` / 30 s (40 s üst sınır, PR #414; önceden 120 s); en fazla 2 aktif çözüm alt-süreci. Dış ağ, çoklu worker ve üretim dağıtımı onaylanmamıştır.
  - UAT-10 birebir CSV kanıtı ajan oturumuna aittir; kullanıcının ayrı baseline/restored dosya çifti arşivlenmemiştir.
  - UAT-14 düşük bellek `96 MiB → 507` kanıtı gerçek HTTP yanıtı değil worker eşlemesi düzeyindedir; 128 MiB (Issue #25) kapsamı genişletilmemiştir.
  - Bazı insan oturumlarına ait PNG/log artefaktları yoktur; ilgili sonuçlar `OPERATOR_REPORTED` kabul edilmiştir, bağımsız kanıt gibi sunulmaz.
  - Canlı API/QPU, üretim güvenliği, yük/ölçek ve kuantum hızlanması iddiası yoktur.
- **Issue #66** 13 Kasım kararından sonra izlenebilirlik için açık bırakılmıştı; 2 Aralık 2026'da proje sahibi onayıyla `COMPLETED` olarak kapatıldı. Aşağıdaki `CONDITIONAL` ifadeleri **tarihsel kanıttır** ve bu karar tarafından geçersiz kılınmıştır.
- H4.2 protokolü, kaynak limitleri, kod ve testler bu karar kapsamında değiştirilmemiştir.

### Aşama 1A İzolasyon ve Ledger Durumu (21 Kasım 2026 — `MOCK_ONLY / STAGE1A_NOT_PASSED`)

- **Nihai Aşama 1A durumu:** `MOCK_ONLY / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_REAL_RUN / NO_RETRY` (Issue #219, #260; bkz. [`docs/stage1a_ledger_hardening_and_mock_verification.md`](docs/stage1a_ledger_hardening_and_mock_verification.md)).
- **Operatör bildirimi (`OPERATOR_REPORTED`, bağımsız ajan/CI ölçümü değil):** UID `1000`, `<UID_HOME>/.local/state` (`755`), `qit` (`700`), `stage1a-once` (`700`), `DIRECTORY_SETUP=SUCCESS`; `.stage1a-ledger-v1` marker ve `stage1a-once.json` claim **oluşturulmadı**.
- **Tarihsel gerçek deneme (19 Kasım 2026, Issue #219):** `/bin/sleep 20` tek geçici `systemd --user` servisi denemesinde erken cgroup leaf GC nedeniyle `populated=0` doğrulanamadı (`CLEANUP_INDETERMINATE_UNKNOWN / HISTORICAL_ATTEMPT_CONSUMED / NO_RETRY`); geriye dönük sahte claim üretilmez.
- **GitHub PR #259:** MERGED (1 Aralık 2026, merge commit `392e358`); yalnız `NO_MUTATION` karar belgesi `docs/stage1a_ledger_root_preparation_decision.md` birleştirildi.
- **Korunan sınırlar:** `RLIMIT_AS=512MiB`, `1152_BLOCKED`, kanonik problem SHA-256 `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`. `108_RUN_NO_GO` kilidi 2 Aralık 2026'da proje sahibinin açık onayıyla kaldırıldı; 108 koşu ön kayıtlı protokolle yürütüldü (PR #304–#306, Issue #197 CLOSED; `docs/reports/P6_S5_S2_108_RESULT_AND_CLAIM_AUDIT.md`). Yeni bir 108 benzeri koşu yine ayrı protokol ve onay ister.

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
- **TASK_P3_S4_SETUP_TIMES (Sıralamaya Bağlı Makine Hazırlık ve Ürün Değişim Süreleri):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #80](https://github.com/itopall/QIT/issues/80) (`[P3/S4] Sıralamaya bağlı makine hazırlık ve ürün değişim süreleri (sequence-dependent setup/changeover times)` — CLOSED)
  - **PR:** [Pull Request #81](https://github.com/itopall/QIT/pull/81) (`task/p3-s4-setup-times` — MERGED)
  - **Merge Commit SHA:** `0de1ab93ef9163d7f51eab79b96fd5578695411c`
  - **Branch:** `task/p3-s4-setup-times`
  - **İçerik:** Sıralamaya bağlı makine hazırlık/ürün değişim süreleri (sequence-dependent setup/changeover times) ve aile bazlı geçiş matrisleri. Kanonik `SchedulingProblem` ve `Operation` modellerine `setup_times`, `setup_families`, `initial_setup_times` (ve `changeover_times`, `setup_matrix`, `job_families`, `families`, `initial_setup` alias'ları) eklendi; negatif/NaN/Inf süreler, bilinmeyen makine/aileler, eksik geçişler, aile etiketi eksiklikleri ve çelişkili alias'lar fail-closed `ProblemValidationError` ile engellendi. CP-SAT motorunda her makine için opsiyonel dummy başlangıç düğümü ve self-loop'lar ile `AddCircuit` alt-tursuz ardışıklık kısıtları, opsiyonel geçiş süreleri (`op_start[j] >= op_end[i] + setup[i, j]`) ve ilk operasyon hazırlık süreleri (`op_start[j] >= init_setup[j]`) modellendi. Bağımsız `validate_scheduling_candidate` doğrulayıcısı makinedeki ardışık işler arasında `start_j - end_i >= setup`, ilk iş için `start_0 >= init_setup` ve bakım/takvim aralıklarıyla çakışmazlık (`[start - setup, start]` bakım pencereleriyle çakışamaz) kurallarını denetleyecek şekilde genişletildi; `total_setup_time`, `setup_times_by_machine` ve `op_setup_times` metrikleri eklendi. Yalnızca gerçek OPTIMAL durumlarda kanıt mintleme korundu, FEASIBLE ve sahte kanıtlarda anti-elevation güvencesi sağlandı. Intake, `/v1/solve` HTTP API rotaları, adapter routing ve `scheduling_service` entegrasyonu tamamlandı. Geriye dönük uyumluluk %100 korundu.
- **TASK_P3_S5_GANTT_WHATIF (Etkileşimli Üretim Gantt Çizelgesi ve What-If Senaryo Karşılaştırma Paneli):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #82](https://github.com/itopall/QIT/issues/82) (`[P3/S5] Etkileşimli üretim Gantt çizelgesi ve What-If senaryo karşılaştırma paneli` — CLOSED)
  - **PR:** [Pull Request #83](https://github.com/itopall/QIT/pull/83) (`[P3/S5] Etkileşimli üretim Gantt çizelgesi ve What-If senaryo karşılaştırma paneli (#82)` — MERGED)
  - **Merge Commit SHA:** `9948a6594380afdccf7fdee0c69c8456d350e108` (`merged_at`: `2026-11-04T16:47:46Z`)
  - **Branch:** `task/p3-s5-gantt-whatif`
  - **İçerik:**
    - Üretim çizelgeleme için görsel ve etkileşimli Gantt bileşeni (`qit_solver/web/app.js`, `style.css`): makine satırları, zaman ekseni, iş/operasyon blokları, hazırlık/değişim (`setup_time`, `setup_start`) blokları, planlı bakım aralıkları (`maintenance_windows`), teslim tarihi ve gecikme uyarısı (`.gantt-tardy`), detaylı hover tooltip'leri ve renkli açıklama lejantı (`.gantt-legend`).
    - **Makespan Hesabı Ayrımı (`qit_solver/decision.py`):** `report.recalculated_objective`'in her zaman makespan olmadığı (`min_total_tardiness` ve `min_weighted_tardiness` amaçlarında gecikme değeri olduğu) ayrıştırıldı; gerçek makespan doğrulanmış operasyonların bitiş zamanlarından (`max(completion_time)`) hesaplandı. `objective_value`, `objective_name`, `makespan`, `total_tardiness` ve `weighted_tardiness` alanları birbirinden bağımsız ve açık tutuldu. Makine boş zamanı (`idle_time`) ve kullanım oranı (`utilization_percent`) gerçek makespan üzerinden doğru hesaplandı.
    - **Bakım Senaryosu Çalışma Pencereleri Koruması (`qit_solver/decision.py`, `scenario_contract.js`):** `scenario_problem()` içindeki yeni bakım penceresinin mevcut uygunluk aralıklarına sığmadığında çalışma saatlerini `[0, horizon]` olarak sıfırlama ve horizon'u genişletme davranışı kaldırıldı. Bakım aralığının mevcut uygunluk pencerelerinin dışına taşması, aralıkları aşması, mevcut bakımlarla çakışması veya horizon'u geçmesi durumları fail-closed olarak `ProblemValidationError` ile reddedildi; mevcut takvim (`available`), bakım ve horizon korunumu garanti altına alındı.
    - **Fail-Closed Sayısal Doğrulama (`qit_solver/decision.py`):** `due_date`, `priority_weight`, `duration`, `setup_time` ve `capacity` girdilerinde `is_finite_number` denetimiyle boolean (`True`/`False`), `NaN`, `Infinity`, negatif değerler ve geçersiz türler fail-closed olarak engellendi.
    - **What-If Karşılaştırma Paneli (`qit_solver/web/app.js`):** 6 senaryo tipi (`machine_unavailable`, `maintenance_window`, `due_date`, `priority_weight`, `duration`, `setup_time`), baseline immutability (`copy.deepcopy`), metrik fark tablosu, alternatif senaryo Gantt çizelgesi.
    - **Regresyon Testleri:** `tests/test_p3_s5_gantt_whatif.py` 19 kapsamlı test (19/19 PASS). Hedef regresyon paketleri PASS.
- **TASK_P4S0_SYNC (P3 Kapanış Denetimi, Kanonik Durum Senkronizasyonu ve P4 Yol Haritası):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #84](https://github.com/itopall/QIT/issues/84) (`[P4/S0] P3 kapanış denetimi, kanonik senkronizasyon ve P4 yol haritası` — CLOSED)
  - **PR:** [Pull Request #85](https://github.com/itopall/QIT/pull/85) (`[P4/S0] P3 kapanış denetimi, kanonik durum senkronizasyonu ve P4 yol haritası (#84)`)
  - **Merge Commit SHA:** `9bafdd4cc00b89673563f97664d162e43df3812b` (`merged_at`: `2026-11-04T17:29:43Z`)
  - **İçerik:** P3/S1–S5 kapanış doğrulaması, tam test suite regresyonu (1357 PASS, 1 SKIP, 0 FAIL), root durum/handoff/README belgelerinin eşitlenmesi.
- **TASK_P4_S1_SCENARIOS_UAT (Gerçekçi Sentetik Üretim Senaryoları, Deterministik Kabul Testleri ve Operatör UAT Hazırlığı):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #86](https://github.com/itopall/QIT/issues/86) (`[P4/S1] Gerçekçi sentetik üretim senaryoları, deterministik kabul testleri ve operatör UAT hazırlığı` — CLOSED)
  - **PR:** [Pull Request #87](https://github.com/itopall/QIT/pull/87) (`[P4/S1] Gerçekçi sentetik üretim senaryoları, deterministik kabul testleri ve operatör UAT hazırlığı (#86) (#87)` — MERGED)
  - **Merge Commit SHA:** `d02b0753a903f73bcb429aa98c898937a12c00bc`
  - **Branch:** `task/p4-s1-scenarios-uat`
  - **İçerik:**
    - Deterministik sentetik üretim fixture seti (`fixtures/manufacturing_scenarios/`): 7 temsilî ve negatif senaryo (A: 2 vardiya/bakım, B: 3 operasyonlu rota/alternatif makineler, C: asimetrik setup/ilk setup, D: teslim tarihleri/ağırlıklı gecikme, E: infeasible dar horizon, F: döngüsel rota tespiti, G: eksik setup geçişi). Tüm senaryolar `SYNTHETIC_ANONYMIZED` etiketlidir; gerçek fabrika/müşteri verisi kullanılmamıştır.
    - Python yükleyici ve değişmezler kabul matrisi (`qit_solver/manufacturing_scenarios.py`).
    - Operatör Kullanıcı Kabul Testi Kılavuzu ([`docs/OPERATOR_UAT_GUIDE.md`](docs/OPERATOR_UAT_GUIDE.md)): 8 maddelik uygulanabilir UAT kontrol listesi (insan operatör durumu: `NOT_RUN`).
    - Otomatik kabul testleri paketi (`tests/test_p4_s1_manufacturing_scenarios.py`): 10/10 PASS.
    - Hedef regresyon paketleri: 106/106 PASS (P3/S1–S5 + P4/S1), 74/74 PASS (çekirdek çizelgeleme ve karar), toplam 180 PASS.
- **TASK_P4_S2_SCALE_BENCHMARKS (Ölçek, Performans, Bağımsız Oracle ve CP-SAT Çözüm Kalitesi Kıyaslamaları):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #88](https://github.com/itopall/QIT/issues/88) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları` — CLOSED)
  - **PR:** [Pull Request #89](https://github.com/itopall/QIT/pull/89) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları (#88) (#89)` — MERGED)
  - **Merge Commit SHA:** `091a96c45c970ed583ad7be6a9013732d72e8da8`
  - **Branch:** `task/88-cpsat-scale-benchmarks`
  - **İçerik ve REWORK Düzeltmeleri:**
    - Deterministik sentetik ölçek kıyaslama harness'ı (`qit_solver/scale_benchmark.py`, `scripts/run_p4_s2_scale_benchmarks.py`): 5 ölçek katmanı (`small`, `medium`, `large`, `infeasible`, `invalid`), 3 ayrı seed (42, 101, 20261104) ve 2 bütçe profili (`tight`=0.5s, `standard`=5.0s).
    - Bellek telemetrisi düzeltmesi: Tek süreçte çalışan harness'ın bellek tüketimi süreç kümülatif tepe değeri (`PROCESS_CUMULATIVE_HIGH_WATER_MARK`) olarak etiketlendi; süreç içi koşu bazlı izole bellek tahsisatı `NOT_AVAILABLE` yapıldı. 512 MiB `RLIMIT_AS` sanal bellek tavanının HTTP worker alt süreçlerine özgü olduğu (`tests/test_task20_execution.py`) raporda ve ortam verilerinde netleştirildi.
    - Bağımsız kesin referans exhaustive oracle (`solve_scheduling_exact`): küçük ölçekli desteklenen tüm senaryolarda 15/15 %100 tam eşleşme (`MATCH`). Çok operasyonlu rotalar ve arama uzayı sınırını aşan durumlar için `NOT_SUPPORTED` tespiti; sahte eşdeğerlik iddiası yok. Algoritma bağımsızlığı, ortak girdi/validatör hata yüzeyleri ve $O(J! \cdot M^J)$ arama alanı kısıtı belgelendi.
    - `FEASIBLE ≠ OPTIMAL` katı kuralı ve minimizasyon gap formülü: $\Delta = Z - B$, $\Delta_{\%} = \frac{Z - B}{Z} \times 100\%$. Bound olmayan veya imkânsız durumlarda `NOT_AVAILABLE`. FEASIBLE durumundaki çözümler bağımsız validatör onayı alsa dahi asla `PROVEN_MODEL_OPTIMUM` seviyesine yükseltilemez (anti-elevation güvencesi; kontrollü, mocklu ve canlı testlerle doğrulandı).
    - Negatif `VALIDATION_ERROR` durumları için raporda "100% VALID" yerine açıkça `INPUT_REJECTED (FAIL-CLOSED)` etiketlendi.
    - Ham kanıt dökümleri: `reports/p4_s2_scale_benchmark.json`, `reports/p4_s2_scale_benchmark.csv` ve detaylı `reports/p4_s2_scale_benchmark.md`.
    - Otomatik test paketi: `tests/test_p4_s2_scale_benchmarks.py` (16/16 PASS). Hedef regresyon: 122/122 PASS, Tam suite: 1383 PASS.
- **TASK_P4_S3_HTTP_WORKER_PILOT_GATES (HTTP Worker Güvenilirliği, 128 MiB Hata Kök Nedeni ve Kontrollü Pilot Kapıları):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #90](https://github.com/itopall/QIT/issues/90) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları` — CLOSED)
  - **PR:** [Pull Request #91](https://github.com/itopall/QIT/pull/91) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları (#90) (#91)` — MERGED via Commit `15b30fcb2b429e767d84dd3eeb54bc8c260712fc`)
  - **İlişkili Kusur / Kapı Issue'ları:** [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 timeout - BLOCKED/UNRESOLVED; sonradan CLOSED: 5 Kasım 2026, PR #95), [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL kapısı).
  - **Branch:** `task/p4-s3-http-worker-pilot-gates`
  - **İçerik:**
    - Uçtan uca HTTP çözücü yürütme hattı ve hata eşleme mimarisi dosya:satır tablosu ([`docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md`](docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md)).
    - 128 MiB `RLIMIT_AS` sanal bellek kök neden analizi ve tekrarlanabilir doğrudan ölçümleri ([`scripts/measure_memory_limits.py`](scripts/measure_memory_limits.py), ham kanıt: [`reports/p4_s3_memory_limits_evidence.json`](reports/p4_s3_memory_limits_evidence.json), [`reports/p4_s3_memory_limits_evidence.csv`](reports/p4_s3_memory_limits_evidence.csv)): Baseline Python 3.10 VmSize 23,180 kB iken import sonrası VmSize 2,085,304 kB (~2,036 MiB) ölçüldü; 128 MiB sanal adres alanının yetersizliği nedeniyle sürecin 0.1s içinde fail-closed (500/507) sonlandığı 3 tekrarlı ölçümle kanıtlandı; 384 MiB seviyesinde HTTP TestClient ile 500 solver_execution_failed doğrudan doğrulandı; spinlock iddiası kanıtlanmamış hipotez olarak işaretlendi.
    - Issue #25 açık ve BLOCKED/UNRESOLVED olarak tutuldu; 504 kodunun yalnızca supervisor deadline aşımında döndüğü kanıtlandı ve testte 504 normalizasyonu kaldırıldı. (Sonradan CLOSED: 5 Kasım 2026, PR #95.)
    - Issue #66 pilot dağıtım kapıları kanıt kapsamına göre sınıflandırıldı: G1, G2 (kapasite), G3a, G4, G5, G8–G10 `INTEGRATION_PASS`; G6–G7 `UNIT_PASS`; G3b (wire-level disconnect), G11 (İnsan Operatör UAT) `NOT_RUN`; genel pilot hazırlık sonucu `CONDITIONAL` olarak donduruldu.
    - Pilot operatör runbook: Başlatma, kapatma, kanıtlanmış varsayılan 512 MiB bellek tavanı, redaksiyon, hata kurtarma ve korunan repoya dokunmayan izole deploy rollback protokolü.
    - Deterministik güvenilirlik ve pilot kapı testleri paketi (`tests/test_http_worker_reliability.py`): 10/10 PASS. Target Task20 (13/13 PASS), P3/P4 regresyonları (122/122 PASS).
- **TASK_P4_S4_OPERATOR_GANTT_WHATIF (Operatör Gantt/What-If İş Akışı, Kullanılabilirlik ve Kontrollü Pilot Kabul Paketi):** **ACCEPTED / MERGED**.
  - **Issue:** [Issue #92](https://github.com/itopall/QIT/issues/92) (`[P4/S4] Operatör Gantt/What-If iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi` — CLOSED 5 Kasım 2026)
  - **PR:** [Pull Request #93](https://github.com/itopall/QIT/pull/93) (`[P4/S4] Operatör Gantt/What-If iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi (#92)`) — MERGED via Commit `6919d5bc43b31099ae8c85a4d8ad414805781c76` (5 Kasım 2026)
  - **İlişkili Kusur / Kapı Issue'ları:** [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker - BLOCKED/UNRESOLVED; sonradan CLOSED: 5 Kasım 2026, PR #95), [Issue #66](https://github.com/itopall/QIT/issues/66) (Pilot CONDITIONAL kapısı).
  - **Branch:** `task/p4-s4-operator-gantt-whatif`
  - **İçerik ve REWORK Düzeltmeleri:**
    - Uçtan uca operatör yolculuğu haritası (dosya yükleme -> validasyon -> CP-SAT -> What-If -> bağımsız doğrulama -> Gantt/CSV -> geri alma; dosya:satır ve test eşleştirmesi; [`docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md`](docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md)).
    - 7 sentetik üretim senaryosu fixture değerlendirmesi (vardiya, bakım, rota önceliği, asimetrik setup, teslim tarihleri, infeasible ve geçersiz girdiler fail-closed savunması).
    - Gantt ve What-If kullanılabilirlik düzeltmeleri (ChatGPT REWORK dahil): `m.makespan` 0 veya boş olduğunda `maxObservedFinish` tabanlı `totalSpan` hesabı ve `[0, 100]` aralığına sınırlı `calcPct` + `Math.min(100 - left, ...)` genişlik sınırı (`barWidth <= 100%`, `NaN%`/`Infinity%` ve taşma önleme), kullanım tablosunda `utilization_percent` null/undefined iken `%NaN` yerine `—` koruması (`utilPctStr`), klavye ve ekran okuyucu için ARIA nitelikleri (`role="region"`, `role="img"`, `tabindex="0"`, focus stilleri), boş makine track'i için görünür/erişilebilir durum etiketi (`.gantt-empty-track`).
    - What-If istemci tarafı katı girdi doğrulama (`runScenario`): `Number('') === 0` nedeniyle boş/whitespace bırakılan `due_date` ve `setup_time` girdilerinin sessizce `0` kabul edilmesi engellendi; tüm parametreler (`due_date`, `setup_time`, `priority_weight`, `duration`, `maintenance_window` start/end, `capacity`) `String(raw).trim()` ile sayıya dönüştürülmeden önce boşluk kontrolünden geçirildi; sıfırın yasak olduğu alanlar (`priority_weight > 0`, `duration > 0`), negatif sayılar, `NaN`/`Infinity` ve ters bakım aralıkları istemcide fail-closed reddedildi (`len(scenario_requests) == 0`); sunucu tarafı doğrulama (`HTTP 400/422`) korundu.
    - Tek başına çalışan operatör için 8 detaylı UAT senaryo kartı (`docs/OPERATOR_UAT_GUIDE.md`, insan durumu: `NOT_RUN`).
    - PILOT_READINESS karar matrisi (G1–G10 PASS, G3b/G11 NOT_RUN, Issue #25 UNRESOLVED (sonradan CLOSED: 5 Kasım 2026, PR #95), genel statü `CONDITIONAL`).
    - Gantt/What-If operatör runbook'u ve korunan çalışma ağacı dokunulmazlığı.
    - Deterministik ve gerçek sayfa Playwright kabul testleri (`tests/test_p4_s4_operator_gantt_whatif.py`): 8/8 PASS (14.24s). Hedef regresyon: 84/84 PASS (110.30s). Tam paket: 1401 PASS, 1 SKIP, 0 FAIL (583.19s).

### P5, P6 ve CI Hatları (14 Kasım – 4 Aralık 2026; `111ad67` sonrası özet)

Satır satır PR listesi `PROJECT_STATUS.md`'dedir; burada yalnız karar ve kanıt kökleri yer alır.

- **P5 hibrit karşılaştırma hattı ([Issue #166](https://github.com/itopall/QIT/issues/166) CLOSED 2 Aralık 2026):** 828 koşuluk düzeltilmiş ana deney PR #184 (`9f3f67d`), bağımsız bilimsel denetim PR #185 (`579b0e3`), karar raporu [`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md) (`9594bdc`). Kararlar: OR-Tools CP-SAT `GO` (çözücü seçimi; üretim dağıtım onayı değildir); Adaptive LNS (Matched) büyük ölçek/fallback için `CONDITIONAL_GO`; `lns_qaoa` (yerel CPU durum-vektörü simülatörü, QPU değil) pilot ve üretim için `NO_GO`, yalnız kontrollü yerel Ar-Ge için `CONDITIONAL_GO`.
- **P6/S1–S4 (16 Kasım 2026):** kontrollü yerel pilot hazırlık denetimi, Adaptive LNS (Matched) HTTP API ve Web UI entegrasyonu (yalnız `constrained_resource_allocation` n>4), HTTP üzerinden CP-SAT / Adaptive LNS karşılaştırması ve ölçek karşılaştırması; raporlar `docs/reports/P6_S1_*` – `P6_S4_*`.
- **P6/S5 108 koşuluk gerçek HTTP deneyi ([Issue #197](https://github.com/itopall/QIT/issues/197) CLOSED):** ön kayıtlı protokol PR #304 (`9eac095`), yürütücü düzeltmeleri PR #305 (`16f47fc`), kanıt ve iddia denetimi PR #306 (`cf67380`, [`docs/reports/P6_S5_S2_108_RESULT_AND_CLAIM_AUDIT.md`](docs/reports/P6_S5_S2_108_RESULT_AND_CLAIM_AUDIT.md)). %1 non-inferiority iddiası **NOT_SUPPORTED**.
- **#335 süre bütçesi bağlayıcı deney ([Issue #335](https://github.com/itopall/QIT/issues/335) CLOSED):** teşhis PR #333 (`78804ae`, LNS `budget=50` adım sınırı), ön kayıt ve mühür PR #338 (`0b68226`), kanıt ve iddia denetimi PR #341 (`371db15`, [`docs/reports/P6_S5_335_RESULT_AND_CLAIM_AUDIT.md`](docs/reports/P6_S5_335_RESULT_AND_CLAIM_AUDIT.md)). %1 non-inferiority yine **NOT_SUPPORTED**. 108 koşu ve #335 sonuçlarının insan incelemesi `EXECUTED_AWAITING_HUMAN_REVIEW`.
- **CI:** PR #296 (`e68978e`, 1 Aralık 2026) `.github/workflows/ci.yml`'yi ekledi: taslak olmayan PR olaylarında `pytest-fast`, elle (`workflow_dispatch`) ve haftalık `pytest-full`; `main`'e push CI tetiklemez. Runner'daki 76 atlama #347'de sınıflandırıldı ve PR #353 (`7c3de50`, `jeepney`) ile PR #355 (`8a79575`, Playwright) ile giderildi.

### Üretim Hazırlığı ve İş Değeri Hatları (4–5 Aralık 2026)

- **Üretim hazırlığı ([Issue #357](https://github.com/itopall/QIT/issues/357), açık):** Kapılar K1 boyutlandırma (#361), K2 kimlik ve veri ayrımı (#366), K3 işletim asgarisi (#364), K4 kanıt (#372), K5 bağımsız dış denetim, A1 dahil (#367), K6 insan onayı ve `DEC-0034` (#369); hepsi açık. K5 kapsamındaki #381 (alt süreçlere sır aktarımı) PR #385 ile CLOSED (4 Aralık). Merge edilen kapı PR'ları (hiçbiri kapı issue'sunu kapatmadı): PR #365 (`37c3591`, K1), PR #373 (`3dc0894`, K2 v2 oturum çerezi), PR #368 (`f4c1ea5`, K3 `OOMPolicy=continue` ve başlatma sınırı), PR #374 (`abf5b7d`, K4 kanıt protokolü taslağı ve araçları), PR #371 (`2394d64`, K5 tehdit modeli ve denetim ön kaydı), PR #370 (`0ad2c67`, K6 onay hazırlığı), PR #375 (`092b3a9`, A1 tam kapanışının A1 düzeyinde tanımı). **Üretim hazırlığı onaylanmadı.**
  - **4 Aralık akşamı:** PR #379 (`fab9c88`) K1/K4/K5/K6 sahip kararları, PR #378 (`9bc538e`, #379'un dalına birleşti) K5 SK-7 üretim kapısı kuralı; PR #385 (`069fc3c`, #381) alt süreçlere izin listeli ortam (`qit_solver/subprocess_env.py`), `OPENAI_API_KEY` aktarılmaz; PR #387 (`f783d42`, K2 tasarım 1–7) bireysel kimlik ve kullanıcılar arası veri ayrımı (`QIT_IDENTITY_MODE=proxy` iken `/v1/*` yalnız Unix soketinden kabul edilir).
  - **5 Aralık (proje sahibi merge etti; merge commit'leri):** PR #391 (`1ed5cf6`, #390) yol haritası bağlantısı; PR #393 (`9b3ac73`) S4-g ön kontrol testi kararsızlığı giderildi, #389 CLOSED; PR #392 (`fc01062`) devir kaydı; PR #394 (`1ff7cd1`, K5) tehdit modeli ve denetim ön kaydı `fc01062` tabanına göre tazelendi; PR #395 (`4de4ad3`, K2 tasarım 8) `QIT_LLM_PROVIDER` izin listesi ve `llm_data_consent`; PR #396 (`7a5a344`, K1) iki Uvicorn örneği ve iki Unix soketi (`deploy/pilot/qit-pilot@.service`, nginx `hash $remote_user consistent`, örnek başına `QIT_HTTP_SOLVER_MAX_ACTIVE=2`, `MemoryMax=2560M`); PR #397 (`89cbcb5`, K2) `QIT_LLM_PROVIDER` şablonu ve belgeleri; PR #398 (`a4dbb04`, K3 tasarım 1–2) `GET /ready`, çözüm olay günlüğü, `X-Request-ID`, nginx `qit_pilot` günlük biçimi.
  - **5 Aralık, `a4dbb04` sonrası (proje sahibi merge etti; merge commit'leri; kapı issue'ları açık):** PR #399 (`b976a2e`) önceki durum ve devir güncellemesi; PR #400 (`2a1ea1d`, K5) denetim paketi yol listesi `docs/reports/k5/package_paths.json` ve `scripts/k5_package_manifest.py`, **dondurma yapılmadı**; PR #401 (`d07dd8b`, K4) protokol taslağı K1–K3'e hizalandı ve `scripts/k4_rollback_probe.py` eklendi, protokol `DRAFT — NOT SEALED` kaldı; PR #402 (`e63e2fa`, K3 tasarım 3–6) alarm (`qit-alert@`, `qit-healthcheck` zamanlayıcısı), journald saklama, merkezi günlük örnekleri (varsayılan kapalı), nginx `qit_k4` günlük biçimi, `qit-release.sh` sürüm dizinleri ve rollback, kılavuz yedek bölümü.
  - **6 Aralık, `e63e2fa` sonrası (proje sahibi merge etti; merge commit'leri; kapı issue'ları açık):** PR #403 (`cb0892a`) önceki durum ve devir güncellemesi; PR #404 (`68bf299`, K2) hesap açılış bildirimi taslağı ve hesap yaşam döngüsü belgesi (`docs/reports/K2_ACCOUNT_OPENING_NOTICE_DRAFT.md`, `docs/reports/K2_ACCOUNT_LIFECYCLE.md`; kod değişmedi); PR #405 (`483e502`, K1) 503 `solver_busy` ve 429 `IMPORT_BUSY` için `Retry-After`, `num_workers`/`time_limit` sunucu tavanı (aşımda 400, kırpma yok), canlı şablona bağlı olmayan iki bölgeli nginx hız sınırı örneği; PR #406 (`f5a632e`, K3) `/ready` ayrı `llm` alanı, `interpret` olayı, `ha.down`/`ha.partial` alarmları ve alarm süre bütçesi (`QIT_HC_DEADLINE` 40 sn).
  - **6 Aralık, `f5a632e` sonrası (proje sahibi merge etti; merge commit'leri, UTC saatleri `gh pr view` `mergedAt`; kapı issue'ları açık):** PR #407 (`44ceaae`, 13:52) önceki durum ve devir güncellemesi; PR #410 (`e70a152`, 16:30, K6 #369) K6 §8 S2 onay kaydı kuralı değişikliği belgelere işlendi (yalnız belge): koordinatör Claude oturumunun proje sahibinin talimatıyla yazdığı ve bunu belirten birinci tekil şahıs onay yorumu sahibin onayı sayılır (sahip kararı, #369 yorumu 7460372143); üçüncü kişi dilindeki aktarım hâlâ onay değildir; S3 dış denetçi imzası ve `DEC-0034` insan merge'ü değişmedi; kural `K6_PRODUCTION_APPROVAL_PREPARATION.md` §8 S2'de, ilgili notlar K5 ön kayıt ve tehdit modeli ile K4 protokol §0'dadır; PR #411 (`a9ce223`, 16:31, K1 #361, iş: [Issue #408](https://github.com/itopall/QIT/issues/408) **CLOSED** 16:39) çözüm kuyruğu ve kullanıcı başına tek eşzamanlı çözüm: kapasite doluyken istek reddedilmez, örnek başına FIFO kuyruğa alınır (`SolverAdmission`; `QIT_HTTP_SOLVER_QUEUE_MAX` varsayılan 5, `0..50`, `0` kuyruğu kapatır; `QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS` varsayılan 60, `0 < x ≤ 75`); kuyruk dolu veya süre doldu: 503 `solver_busy` (`details.reason` `queue_full`/`queue_timeout`); `QIT_IDENTITY_MODE=proxy` iken aynı kullanıcının çalışan veya sıradaki çözümü varken ikinci çözüm isteği 409 `solve_in_progress` (`Retry-After` yok; `IMPORT_BUSY` ve `LLM_BUSY` kuyruğa girmez); `solve` olayına `queue_outcome`, `queue_wait_ms`, `queued_ahead`, `queue_max`, `/ready` gövdesine `queue_full`; nginx `proxy_read_timeout`/`proxy_send_timeout` 130 sn'den 200 sn'ye (75 + 120 = 195 sn en kötü durum; PR #414 ile sonradan 120 sn, aşağıya bakın); K4 `thresholds.draft.json`, `analyze_k4.py` ve protokol S1/S2/S5 yeni davranışa hizalandı (protokol `DRAFT — NOT SEALED` kaldı); canlı sıra numarası yok (ayrı iş).
  - **6 Aralık, `a9ce223` sonrası (proje sahibi merge etti; merge commit'leri, UTC saatleri `gh pr view` `mergedAt`; kapı issue'ları açık):** PR #417 (`757178f`, 17:48, #416 CLOSED) `origin/main`'de düşen P2-B S3 503 arayüz testi PR #411'in yeni mesajına uyarlandı; PR #414 (`c4930b5`, 17:48, #412 CLOSED, K1 #361) çözüm süresi sert tavanı 120 sn'den 40 sn'ye indi (`MAX_TIMEOUT_LIMIT_SECONDS = 40.0`, `QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS` varsayılanı 40; üstü `configuration` hatası; sahip kararı #412), nginx `proxy_read_timeout`/`proxy_send_timeout` 200 sn'den 120 sn'ye (75 + 40 = 115 sn en kötü durum), `run_k4_load.py` `DEFAULT_TIMEOUT_S` 125 sn; gerçek çözüm süre sınırı (`QIT_HTTP_SOLVER_TIMEOUT_SECONDS` 30 sn) ve istemcinin `time_limit` ≤ 30 sn tavanı değişmedi; PR #413 (`646b01e`, 17:49) önceki durum ve devir güncellemesi; PR #415 (`0732d1b`, 17:53, K1–K3 [Issue #409](https://github.com/itopall/QIT/issues/409), **issue açık**) kiralık sunucuda WireGuard ile erişimin **depo tarafı**: `deploy/pilot/wireguard/` şablonları, `nftables-qit-wireguard.conf` (`qit_filter`: dışarıya yalnız UDP 51820, SSH ve nginx yalnız `wg0`/tünel ağından, 8000 kapalı), nginx yalnız tünel adresinde (`10.80.0.1`) ve `wg-quick@wg0`'a bağlı, `qit-healthcheck.sh` `check_wireguard` (varsayılan boş; localhost profili etkilenmez), `docs/wireguard_client_setup_tr.md`, kılavuz §13 (§13.5 adım 0: elle yüklemeden önce mevcut güvenlik duvarı denetimi), K2 yaşam döngüsü ve bildirim taslağı, K4 protokolü ve `analyze_k4.py` (S0 `outside_wireguard_tcp_closed`, S3 ayrı tünel adreslerine göre yeniden yazıldı; protokol `DRAFT — NOT SEALED`), K5 tehdit modeli T-13 ve paket yol listesi P49–P54; sahip kararları #409 yorumu 7461360184 (anahtar çifti kullanıcı cihazında üretilir, yalnız genel anahtar iletilir; yönetim SSH'ı yalnız WireGuard'dan; kurtarma yolu sağlayıcı konsolu). Tünel ağı `10.80.0.0/24`, `10.80.0.1`, UDP 51820 örnektir. PR gövdesine göre ilgili 14 dosya 430 passed, `unshare -rn nft -c -f` geçti (yerel). **Sunucuda hiçbir şey koşulmadı.**
  - **Açık (6 Aralık, `0732d1b` sonrası):** #409 sunucu adımları (yorum 7462264285, sahip/operatör): sağlayıcıda UDP 51820 ve konsol doğrulaması, mevcut güvenlik duvarı denetimi, kılavuz §13.2–13.7 uygulaması, WireGuard kapalı dış makineden kapalı portların kanıtı; issue bu adımlar kanıtlanınca kapanır. [Issue #418](https://github.com/itopall/QIT/issues/418) (K4 yük aracı: sanal kullanıcı başına ayrı kaynak adres) açık, K4 mührü öncesi. `s2_queue_wait_p95_s` eşiği sahip kararı bekliyor (#361, #372). 120 sn duvar saati tavanı kararı #412 ile kapandı. `gh pr list --state open` boş döndü.
  - **4 Aralık sohbet kararlarının onay yorumları (6 Aralık 16:46 UTC; kapı issue'ları açık):** #372 yorumu 7461024576 (K4 D6–D14), #367 yorumu 7461024894 (K5 SK-0…SK-15), #369 yorumu 7461025194 (K6 S1–S11; S2 için 6 Aralık değişikliği geçerli). Üçüncü kişi diliyle yazılmış önceki aktarımların yerini alır.
  - **Kapı durumu (6 Aralık 2026; kanıt sınıfı `AGENT_REPORTED`, sunucuda hiçbir şey koşulmadı):** K1: HA kararı kodda ve birimde uygulandı; PR #405 ile `Retry-After`, `num_workers`/`time_limit` tavanı ve `IMPORT_BUSY` ayrımı, PR #411 ile çözüm kuyruğu ve kullanıcı başına tek eşzamanlı çözüm kodda; iki bölgeli hız sınırı yalnız canlı şablona bağlı olmayan örnektir. Sahip kararları (#361, 6 Aralık; #357 yorumlarında kayıtlı): tavanlar (`num_workers` ≤ 4, `time_limit` ≤ 30 sn, `Retry-After` 5/2 sn, aşımda 400), kapasite doluyken kuyruk, `MAX_ROWS = 100` kalır, kullanıcı başına en çok 1 çözüm, sunucu kiralanacak, WireGuard ile erişim (VPN SNAT maddesi bu kararla kapanır; depo tarafı PR #415 ile birleşti, #409 sunucu adımları açık), duvar saati sert tavanı 40 sn (#412, PR #414). Açık: hız sınırının canlıya alınması (SNAT yok, IP başına sınır olduğu gibi), `s2_queue_wait_p95_s` eşiği, canlı sıra numarası, boyut kararı ve `DEC-*` kaydı; sunucu ölçümü K4. K2: tasarım 1–8 kodda; PR #404 ile hesap açılış bildirimi taslağı (`[KARAR-n]`/`[DOLDUR]` yer tutucuları) ve hesap yaşam döngüsü belgesi geldi; sahibin kararları (kota/maliyet, dışa çıkış, sözleşme/KVKK dayanağı, web alt bilgi metni, CLI onay bayrağı) açık; belgenin işaretlediği boşluklar: `QIT_LOG_HASH_KEY` pilot env örneğinde yok, çıkış ve askıya alma yok. K3: tasarım 1–2 kodda (PR #398); tasarım 3–6 (alarm, günlük, sürüm/rollback, yedek) dağıtım dosyaları, betikler ve kılavuz olarak PR #402 ile birleşti, sunucuda koşulmadı; sahibin 7 sorusu (alarm kanalı, merkezi günlük ve saklama, rollback hedefi, `requirements.lock`, sertifika, kimliksiz `/health`·`/ready`, sunucu işletim sistemi); `/ready` HA ve LLM maddeleri PR #406 ile birleşti ve PR #402'nin alarm kanalı süre riski kod tarafında giderildi (atlanan alarmlar yalnız journal'da, kanal seçilince K4'te yeniden ölçülmeli); HA modeli (nginx pasif denetimi `/ready` 503'e göre yönlendirmez) sahip kararı; eşikler öneridir. K4: protokol `DRAFT — NOT SEALED` (PR #401 K1–K3'e hizaladı), mühür, yük koşusu, UAT ve rollback provası yok; test sunucusu (üretim makinesi, iki örnek), doldurulmamış `null` eşikler, plan/yük dosyaları, mühür, ayrı çalıştırma onayı (D15) ve ≥ 3 kişilik UAT'ı bekler. K5: denetim paketi yol listesi ve SHA-256 manifest betiği hazır (PR #400), dondurma yapılmadı; PR #405, #406, #411, #414 ve #415 sonrası değişen dosyalar dondurmadan önce yeniden hesaplanır (PR #415 yol listesine P49–P54 ekledi, tehdit modeline T-13); denetçi seçimi (SK-10a), bütçe (SK-11a), bağımsızlık beyanı ve K5a/K5b denetimleri dış kaynak ve sahip işi; denetim SHA'sı K1 karar kaydı (#361) ve K4 kanıt paketi gelince, tehdit modeli atıfları yeniden sabitlendikten sonra dondurulur. K6: onay kaydı kuralı değişti (PR #410; yukarıya bakın), kanıt tablosu ve `DEC-0034` taslağı başlamadı. Ayrıntı ve kalan iş kapı issue'larındadır.
- **İş değeri ölçümü ([Issue #380](https://github.com/itopall/QIT/issues/380), açık):** #357'ye paralel ve bağımsız iş; sonuçları K1 ve K4 için girdidir, ön koşul değildir. Birincil ölçüt zamanında teslim oranı; şirketin fiili planı yoksa karşılaştırma tabanı EDD/SPT. **Engel:** pilot şirket yok; gerçek veriyle koşu ve ön kayıt mührü onu bekler. Veriden bağımsız iki teslim merge edildi:
  - PR #382 (`3b85d60`): CP-SAT'a `min_tardy_jobs` amacı (eş adlar `tardy_jobs`, `min_late_jobs`); eşitlikte toplam gecikme (sözlük sırası). CP-SAT'ta `PROVEN_OPTIMAL` yalnız geciken iş sayısını kapsar; kapsam `proven_optimality_scope` alanında yazılır.
  - PR #386 (`434b55c`): [`qit_solver/dispatching.py`](qit_solver/dispatching.py), paralel makine çizelgeleme için EDD/SPT kural tabanı. Optimumluk iddiası yoktur (`proof_status` `NONE`); çok operasyonlu rota `UNSUPPORTED_MULTI_OPERATION` ile fail-closed reddedilir.
- **Bağımlılık:** PR #384 (`aaa5dd2`, #383 CLOSED) `requirements.txt`'e `opentelemetry-api<1.46` sınırı koydu; 1.46.0, fastapi 0.162.5 ile `TestClient`'ta `TypeError` veriyordu.
- **Ajan rolleri:** PR #360 (`3c276ec`, #359) Claude yürütücü, Codex şimdilik askıda; PR #377 (`6407821`, #376) koordinatör rolü Claude'a geçti (ayrı oturum). Kurallar `AGENTS.md` §3 ve `PROJECT_INSTRUCTIONS.md` §2'dedir.

### P2-B Pilot Hazırlık ve Uçtan Uca Denetim Durumu (Issue #20, #21, #23, #26, #66)
- **Issue #20 S0 Ön Denetimi:** `[P2-B/S0] Solver MVP pilot hazırlık denetimi ve kanıta dayalı kapsam kararı` kapsamında salt-okunur mimari ve risk denetimi tamamlandı; Faz B kapsamında 3 net uygulama dilimi belirlendi:
  1. *Dilim 1 (P2-B/S1):* Pilot Operasyon Bütünlüğü & Arayüz Sadeleştirme (İş gücü yönlendirme, Türkçe kılavuz/pilot checklist uyumu, kanonik handoff). [Merge edildi — Issue #21 / PR #22, Merge Commit `7938da8b9876362af78f0b89d3e60adfb3e1c89f`].
  2. *Dilim 2 (P2-B/S2):* İnteraktif Tabular Düzenleme ve P2-A What-If Senaryo Motoru (UI üzerinde doğrudan hücre düzenleme, senaryo çözümü ve temel çözümle yan yana karşılaştırma). [Merge edildi — Issue #23 / PR #24, Merge Commit `c640fec7e8b64f6b9f13da69894d06a80e761247`].
  3. *Dilim 3 (P2-B/S3):* Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım (Paralel makine çizelgeleme çözümlerinin formül korumalı operasyonel CSV ve Gantt kullanım tablosu olarak indirilebilmesi). [Merge edildi — Issue #26 / PR #27, Merge Commit `0e3f655453e75d33224401931c74fbc63f123d92`].
- **Issue #66 Uçtan Uca Pilot Hazırlık Denetimi (2026-11-02) — tarihsel kayıt; güncel karar için bkz. «Güncel Pilot Kararı (13 Kasım 2026)»:** Salt-okunur denetim sonucunda pilot hazırlık durumu o tarihte **`CONDITIONAL` (Koşullu Hazır)** olarak tescil edilmiştir:
  - S1, S2 ve S3 geliştirme dilimlerinin tamamı `origin/main`e merge edilmiş ve kullanıcı yolculuğu adımlarının tümü `PASS_EVIDENCED` olarak doğrulanmıştır.
  - Pilot dağıtım hazırlığı koşulludur: Yalnızca yerel Linux ortamında (`127.0.0.1`), tek Uvicorn worker ile ve kanonik limitler (`RLIMIT_AS` 512 MiB sanal adres alanı, 30 saniye süre sınırı, 2 eşzamanlı alt-süreç) altında geçerlidir; küresel veya canlı üretime hazır değildir.
  - [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker 504 timeout / kaynak hatası sözleşmesi) açık risk olarak izlenmektedir (pilot etkisi `LOW`; sonradan CLOSED: 5 Kasım 2026, PR #95).

---

## 2. Doğrulanmış Test Kanıtları (P4/S4 Operatör Kabul, P4/S3 HTTP Güvenilirlik & Pilot Kapıları, P4/S2 Benchmark, P4/S1, P3/S1–S5 ve Tarihsel P2-B)

**Güncel CI ve test kanıtı (6 Aralık 2026):** `main`'e push CI tetiklemez; CI yalnız PR head'lerinde koşar. PR head'lerinde `pytest-fast` SUCCESS: #393 `14781a7`, #394 `46307c6`, #395 `02c7157`, #396 `4b16ffa`, #397 `e900bfb`, #398 `abb4228`, #400 `81c4fa3`, #401 `7774e4c`, #402 `d909fd5`, #404 `6e15cb7`, #405 `78e4cf9`, #406 `88d2296`, #410 `17f3c54`, #411 `cc04fe6`, #413 `4d58f91`, #414 `d18e095`, #415 `9767f9e`, #417 `f8b1904` (#404–#406, #410, #411, #413–#415 ve #417'de `pytest-full` SKIPPED; `gh pr view` `statusCheckRollup`; test sayıları kaydedilmedi). `main` üzerindeki son `pytest-full` run 47299972265 (`70e7bc3`, `workflow_dispatch`) SUCCESS; 5 ve 6 Aralık'ta `pytest-full` koşulmadı. **Birleşik `main` yerel doğrulaması (`AGENT_REPORTED / CI_UNVERIFIED`; ana oturum; `-m "not wallclock"`, tarayıcı e2e ve `http_success_paths` hariç):** `7a5a344` → 3433 passed, 1 skipped (canlı OpenAI testi), 0 failed; `a4dbb04` → 3480 passed, 1 skipped, 0 failed; `e63e2fa` (#400, #401, #402 sonrası) → 3619 passed, 1 skipped, 0 failed (yürütücü oturum yeniden koşmadı, ana oturumdan aktarıldı); `f5a632e` (#404–#406 sonrası; koordinatör oturumu; `env -u PYTHONPATH /usr/bin/python3 -m pytest -q -x -rs -p no:cacheprovider`, üç tarayıcı e2e dosyası `--ignore`, `-m "not wallclock" -k "not http_success_paths"`) → 3661 passed, 1 skipped (canlı OpenAI testi), 3 deselected, çıkış kodu 0, 427 sn (yürütücü oturum yeniden koşmadı, koordinatör oturumundan aktarıldı); `a9ce223` (#410 ve #411 sonrası; koordinatör oturumu, geçici worktree; aynı komut ve aynı `--ignore`/`-k` kapsamı; #408 ilerleme yorumunda kayıtlı) → 3687 passed, 1 skipped (canlı OpenAI testi), 3 deselected, çıkış kodu 0, 421 sn (bu belgeyi yazan yürütücü oturum yeniden koşmadı). `0732d1b` (#413–#415 ve #417 sonrası; koordinatör oturumu, geçici worktree; `-m "not wallclock" -k "not http_success_paths"`, iki tarayıcı e2e dosyası hariç; #409 ilerleme yorumunda kayıtlı) → 3721 passed, 1 skipped (canlı OpenAI testi), 3 deselected, çıkış kodu 0, 452 sn (bu belgeyi yazan yürütücü oturum yeniden koşmadı). Koşulmayanlar: tarayıcı e2e (arayüz JS değişikliği yalnız `node --check`), `wallclock`, gerçek nginx ile zaman aşımı (200 sn, sonra 120 sn), sunucuda her şey (WireGuard, nftables, systemd dahil). Önceki taban: `434b55c` ağacı PR #386 head'i `a81abf6` ile birebir aynıdır; o head'de run 47409067166 `pytest-fast` SUCCESS (3309 passed, 38 skipped, 2 deselected). Aşağıdaki P4 ve öncesi yerel test sayıları tarihsel kanıttır.

**P4/S4 Tam Regresyon ve Operatör Kabul Kanıtı (2026-11-05 — HEAD `task/p4-s4-operator-gantt-whatif` üzerinde, REWORK sonrası):**
- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1401 passed, 1 skipped, 2 warnings in 583.19s (9m 43s)**
  - Toplam Test: 1402
  - PASS: 1401 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — harici canlı API anahtarı gerekmediği için beklenen atlama)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Yeni P4/S4 Operatör İş Akışı, Gerçek Uygulama Gantt/Zero-Makespan ve What-If Negatif E2E Testleri (`tests/test_p4_s4_operator_gantt_whatif.py`):** **8/8 PASS** in 14.24s
- **Hedef Regresyon Test Paketi (P4/S4, P3/S5, P4/S1, CSV export, E2E):** **84/84 PASS** in 110.30s
- **Biçim ve Bütünlük:** `node --check qit_solver/web/app.js`: PASS; `git diff --check origin/main`: PASS (0 hata).
- **Görsel / Manuel İnsan Operatör Doğrulaması (Gantt Zero-Makespan & Saha UAT):** `NOT_RUN` (Saha UAT insan mühendis tarafından yürütülecektir).

**P4/S3 Tam Regresyon ve Güvenilirlik Kanıtı (2026-11-05 — HEAD `task/p4-s3-http-worker-pilot-gates` üzerinde, REWORK 3 sonrası):**
- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1393 passed, 1 skipped, 2 warnings in 559.11s (9m 19s)**
  - Toplam Test: 1394
  - PASS: 1393 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Yeni P4/S3 Güvenilirlik Testleri (`tests/test_http_worker_reliability.py`):** **10/10 PASS** in 1.91s
  - 128 MiB fail-closed koruması ve geçersiz/sahte çözüm üretilmeme garantisi (500/507 fail-closed) (PASS)
  - Deterministik açık MemoryError durumunda 507 solver_resource_limit ve RESOURCE_LIMIT eşleme (PASS)
  - Deterministik açıklanamayan abort/çökme durumunda fail-closed 500 solver_execution_failed ve SOLVER_ERROR eşleme (PASS)
  - Deterministik supervisor deadline aşımında 504 solver_timeout ve TIMEOUT eşleme (PASS)
  - Eşzamanlı 2 aktif worker kapasite limiti: 3. istekte derhal 503 solver_busy (PASS)
  - G2 Gate: 2 eşzamanlı mock worker slotu tutarken 3. isteğin 503 solver_busy alması ve slot tahliyesi (`test_concurrency_gate_two_mock_workers_third_503_and_cleanup`) (PASS)
  - G3a/G4 Gate: İstek iptali durumunda lider ve çocuk süreçlerin killpg ile sonlandırılması (`stat in ('Z', 'gone')`) ve kapasite iadesi (`test_executor_task_cancellation_and_process_group_cleanup`) (PASS)
  - G8 Gate: Alt-süreç hatasında iç traceback ve sistem yollarının redaksiyonu (PASS)
  - Teardown ve hata sonrası kapasite slotunun derhal iadesi ve temiz kurtarma (PASS)
  - GET /health engellemesiz 200 ok sağlık kontrolü (PASS)
- **Hedef Alt-Süreç ve Regresyon Testleri:**
  - `tests/test_task20_execution.py`: 13/13 PASS in 8.28s
  - `tests/test_task27cb_editor.py::test_editor_import_csv_xlsx_lossless_and_horizon` + `tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error` (Issue #25 ardışık sıra testi): 2/2 PASS in 7.92s
  - `tests/test_p3_*.py tests/test_p4_*.py` (P3/S1–S5 ve P4/S1–S2 entegrasyonu): 122/122 PASS in 29.21s
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS (0 hata, temiz)**.

**P4/S2 Bağımsız Doğrulama ve Benchmark Kanıtı (2026-11-04 — HEAD `task/88-cpsat-scale-benchmarks` üzerinde, REWORK 2 sonrası):**
- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1383 passed, 1 skipped, 2 warnings in 563.35s (9m 23s)**
  - PASS: 1383 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Yeni P4/S2 Benchmark Testleri (`python3 -m pytest -v tests/test_p4_s2_scale_benchmarks.py`):** **16 passed in 0.68s (16/16 PASS)**
  - Deterministik problem jeneratörü testi (PASS)
  - Küçük örneklerde bağımsız kesin referans exhaustive oracle ile CP-SAT eşleşmesi (makespan ve weighted tardiness: 15/15 MATCH, %100 doğruluk) (PASS)
  - Çok operasyonlu rotalarda Oracle için açık NOT_SUPPORTED bildirimi ve sahte eşdeğerlik kurulmaması (PASS)
  - Güvenlik sınırını aşan durumlarda Oracle için açık NOT_SUPPORTED bildirimi (PASS)
  - İmkânsızlık (infeasible) durumunda CP-SAT ve Oracle tam uyumu (PASS)
  - Minimizasyon gap ve bound sözleşmesi; eksik bound durumunda NOT_AVAILABLE kuralı (PASS)
  - FEASIBLE çözümlerde anti-elevation güvencesi (kontrollü aday, monkeypatch harness ve status-agnostic canlı sözleşme denetimi ile flakiness'a kapalı; asla PROVEN_MODEL_OPTIMUM yapılamaz) (3/3 PASS)
  - Hatalı/döngüsel verilerde fail-closed anında ret (PASS)
  - Çoklu tohum (42, 101, 20261104) ve 5 ölçek katmanı kapsamı (PASS)
  - JSON/CSV dışa aktarım ve şema bütünlüğü (PASS)
  - Markdown raporu negatif katman INPUT_REJECTED (FAIL-CLOSED) etiketlemesi (PASS)
  - Oracle bağımsızlığı, ortak hata yüzeyleri ve ölçek sınırları dokümantasyon testi (PASS)
  - Bellek telemetrisi kümülatif kapsamı ve RLIMIT_AS ayrımı testi (PASS)
- **P3/S1–S5 ve P4 Çizelgeleme Entegrasyon Paketi (`python3 -m pytest -q tests/test_p3_s*.py tests/test_p4_s1_manufacturing_scenarios.py tests/test_p4_s2_scale_benchmarks.py`):** **122 passed, 1 warning in 20.70s (122/122 PASS)**
- **Çekirdek Çizelgeleme ve Karar Regresyonu (`python3 -m pytest -q tests/test_scheduling.py tests/test_scheduling_csv_export.py tests/test_decision.py tests/test_scenario_contract.py`):** **74 passed, 1 warning in 14.73s (74/74 PASS)**
- **Gerçekleştirilen Ölçek Kıyaslama Koşusu (`python3 scripts/run_p4_s2_scale_benchmarks.py`):**
  - Toplam 96 ölçümlü koşu (25.267 saniye)
  - Dağılım: 68 OPTIMAL, 10 FEASIBLE, 6 INFEASIBLE, 12 VALIDATION_ERROR
  - Oracle Eşleşme Oranı: 15/15 (%100.0 MATCH)
  - Kümülatif Süreç Tepe RSS: 712.5 MiB (`ru_maxrss` tek süreçli çalıştırma high-water mark; koşu başına izole RSS `NOT_AVAILABLE`)
  - Ham kanıtlar: `reports/p4_s2_scale_benchmark.json`, `reports/p4_s2_scale_benchmark.csv`, `reports/p4_s2_scale_benchmark.md`
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS (0 hata, temiz)**.

**P4/S1 Bağımsız Doğrulama Kanıtı (2026-11-04 — HEAD `9bafdd4cc00b89673563f97664d162e43df3812b` üzerinde):**
- **Tam Test Paketi (`python3 -m pytest -q tests/`):** **1367 passed, 1 skipped, 2 warnings in 558.81s (9m 18s)**
  - PASS: 1367 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Yeni P4/S1 Kabul Testleri (`python3 -m pytest -v tests/test_p4_s1_manufacturing_scenarios.py`):** **10 passed in 2.51s (10/10 PASS)**
- **P3/S1–S5 ve P4/S1 Çizelgeleme Entegrasyon Paketi (`python3 -m pytest -q tests/test_p3_s*.py tests/test_p4_s1_manufacturing_scenarios.py`):** **106 passed in 25.07s (106/106 PASS)**
- **Çekirdek Çizelgeleme ve Karar Regresyonu (`python3 -m pytest -q tests/test_scheduling.py tests/test_scheduling_csv_export.py tests/test_decision.py tests/test_scenario_contract.py`):** **74 passed in 19.09s (74/74 PASS)**
- **Hedef Doğrulama Toplamı:** **180/180 PASS / 0 FAIL / 0 SKIP**
- **Biçim ve Bütünlük:** `git diff --check origin/main`: PASS.

**P4/S0 Bağımsız Doğrulama Kanıtı (2026-11-04 — HEAD `9948a6594380afdccf7fdee0c69c8456d350e108` üzerinde):**
- **Merge Sonrası Tam Test Paketi (`python3 -m pytest -q tests/`):** **1357 passed, 1 skipped, 2 warnings in 826.90s (13m 46s)**
  - PASS: 1357 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — `LIVE_NOT_RUN: requires OPENAI_API_KEY and QIT_RUN_OPENAI_LIVE=1`)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Hedef Regresyon Test Paketi (P3/S1–S5):** **176/176 PASS** (71.22 s)
  - `tests/test_p3_s5_gantt_whatif.py`: 19/19 PASS (çok operasyonlu rotalarla Gantt analizi, setup ve maintenance pencereleri, due date ve tardiness hesaplamaları, baseline dokunulmazlığı, bakım pencereleri korumu, 6 tip What-If senaryosu, fail-closed sayısal ve takvim sınırları, anti-elevation güvencesi).
  - `tests/test_p3_s4_setup_times.py`: 19/19 PASS (asimetrik setup süreleri, aile bazlı geçişler, AddCircuit alt-tursuz model, ilk iş hazırlık süresi, bakım çakışmazlığı, anti-elevation).
  - `tests/test_p3_s3_multi_operation.py`: 19/19 PASS (3-4 aşamalı iş rotaları, DFS döngü tespiti, operasyon öncelikleri, NewOptionalIntervalVar/AddNoOverlap, geriye dönük tek operasyon uyumluluğu).
  - `tests/test_p3_s2_due_dates_tardiness.py`: 17/17 PASS (due date, priority weights, min_total_tardiness, min_weighted_tardiness, integer scaling, bağımsız validator gecikme ve objektif denetimi).
  - `tests/test_p3_s1_cpsat_scheduling.py`: 16/16 PASS (CP-SAT paralel makine çözücü, available/maintenance takvim pencereleri, horizon, PROVEN_OPTIMAL kanıtı, FEASIBLE ve UNKNOWN durumlarında anti-elevation).
  - `tests/test_scheduling.py`: 46/46 PASS (çekirdek çizelgeleme kısıtları, girdi doğrulama, adverseryal aday retleri).
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS (RFC 4180 çift tırnak, UTF-8 BOM, formül ve apostrof korumalı çift yönlü desanitizasyon, SchedulingProblem doğrulayıcısı).
  - `tests/test_decision.py`: 9/9 PASS (karar motoru analizi, What-If senaryoları, dekompozisyon, Playwright tarayıcı testi).
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS (Playwright Chromium headless; formül korumalı operasyonel CSV indirme, Gantt tablosu, bayat veri temizliği).
- **Playwright E2E Doğrulaması (`tests/test_p2b_s2_whatif_behavior_e2e.py`):** **22/22 PASS** (146.86 s; interaktif hücre düzenleme, What-If çözümü ve baseline korunumunun gerçek tarayıcıda kanıtı).
- **Güvenlik ve Alt-Süreç İzolasyonu (`tests/test_task20_execution.py`):** **13/13 PASS** (6.04 s; 512 MiB sanal bellek tavanı, 30s/120s süre sınırı, 2 aktif süreç tavanı, fail-closed hata haritalama).
- **Biçim ve Bütünlük:** `node --check qit_solver/web/app.js` (PASS), `node --check qit_solver/web/scenario_contract.js` (PASS), `git diff --check` (PASS).
- **Ayrı Kusur Takibi (Issue #25 ve Issue #66):** 128 MiB HTTP worker altındaki sıralama/yük bağımlı 504 zaman aşımı davranışı [Issue #25](https://github.com/itopall/QIT/issues/25) ile; Solver MVP pilot hazırlığının CONDITIONAL (koşullu) durumu [Issue #66](https://github.com/itopall/QIT/issues/66) ile bağımsız olarak açık tutulmaktadır; kapanmış sayılmazlar. (Sonradan: Issue #25 CLOSED 5 Kasım 2026, PR #95; Issue #66 CLOSED 2 Aralık 2026.)

**P3/S5 güncel regresyon kanıtı (2026-11-04 — PR #83 merge öncesi):** `task/p3-s5-gantt-whatif` dalı üzerinde `tests/test_p3_s5_gantt_whatif.py` ve ilgili regresyon paketleri:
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
- **Ayrı Kusur Takibi (Issue #25):** Bu tam koşumda ve münferit çalıştırmada `tests/test_task20_execution.py` (13/13 PASS) başarılı olmuştur; ancak 128 MiB HTTP worker altındaki sıralama/yük bağımlı 504 zaman aşımı davranışı [Issue #25](https://github.com/itopall/QIT/issues/25) ile bağımsız olarak takip edilmeye devam etmektedir. (Sonradan CLOSED: 5 Kasım 2026, PR #95.)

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

1. **İşletim ve Dağıtım:** Yalnızca yerel Linux ortamında `127.0.0.1` üzerinden tek Uvicorn worker ile çalıştırılmalıdır. Çoklu worker senaryoları küresel kapasite denetleyicisi bulunmadığı için desteklenmez. Üretim hazırlığı için tasarlanan `deploy/pilot` profili (onaylı değil, kanıtlanmadı) PR #396 (`7a5a344`) ile `qit-pilot@.service` şablonundan iki ayrı Uvicorn örneği ve iki Unix soketi (`/run/qit/{a,b}/qit.sock`) olarak çalışır; her örnek tek worker'dır, sayaçlar ve oturum depoları örnek başınadır, `QIT_HTTP_SOLVER_MAX_ACTIVE=2` örnek başınadır. Sunucuda kurulmadı ve ölçülmedi (K4). PR #402 (`e63e2fa`) ile aynı profile alarm (`OnFailure=qit-alert@%n.service`, `qit-healthcheck` zamanlayıcısı), sürüm dizinleri (`/opt/qit/releases/…`, `current`/`previous`) ve `qit-release` ile rollback eklendi; bunlar da sunucuda denenmedi. PR #405 (`483e502`) iki bölgeli hız sınırı örneğini (`deploy/pilot/nginx-rate-limit-two-zones.example.conf`) ekledi; canlı şablona bağlı değildir. PR #406 (`f5a632e`) sağlık denetimine `ha.down`/`ha.partial` küme alarmlarını ve alarm süre bütçesini ekledi; sunucuda denenmedi.
2. **Kapasite ve Kuyruk Sözleşmesi:** Tek Uvicorn worker süreci kapsamında en fazla 2 aktif optimizasyon alt-süreci (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`) çalışabilir. İstekler kuyruğa alınmaz veya bekletilmez; yuvalar doluysa anında HTTP 503 `solver_busy` döner; yanıt `Retry-After` taşır (varsayılan 5 sn, `QIT_HTTP_SOLVER_RETRY_AFTER_SECONDS`; PR #405).
3. **Kaynak İzolasyonu:** Her optimizasyon isteği bağımsız bir alt-süreçte (`RLIMIT_AS` 512 MiB sanal adres tavanı, 30s varsayılan süre, en fazla 120s) çalıştırılır. İstekteki `num_workers` (varsayılan tavan 4, `QIT_HTTP_SOLVER_MAX_NUM_WORKERS`) ve `time_limit` (tavan: yürütme süre sınırı) tavanı aşarsa 400 `INVALID_REQUEST` ile reddedilir, sessizce kırpılmaz (PR #405; değerler öneridir, sahip kararı bekler).
4. **LLM Yorumlama Eşzamanlılığı:** `/v1/interpret` LLM çağrıları olay döngüsünü bloklamaz ve çözüm yuvalarından bağımsız ayrı bir tavanla sınırlanır (`QIT_HTTP_LLM_MAX_ACTIVE`, varsayılan 2; tavan doluysa 503 `LLM_BUSY` ve `Retry-After`; PR #365).
5. **Kuantum Avantajı Durumu:** **Kuantum avantajı / kuantum hızlanması iddiası kesinlikle YOKTUR.** Çözücü motorumuz klasik CP-SAT'tır. Kuantum simülatörü küçük modellerde deneysel amaçlıdır.

---

## 4. Tarihsel Ar-Ge ve Kilometre Taşları Özeti (Kaynak Karar Bağlantıları)

*(Ayrıntılı teknik kararlar `sources/decisions/` altında, deneysel kanıtlar `experiments/` ve handoff belgeleri `sources/handoffs/` dizinindedir.)*

- **Milestone M1 (Gate-Level QAOA & IBM Fez QPU Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0011`](sources/decisions/DEC-0011-m1-real-qpu.md), [`DEC-0012`](sources/decisions/DEC-0012-m1-real-qpu-provenance-disposition.md), [`DEC-0013`](sources/decisions/DEC-0013-m1-milestone-closure.md)). `ibm_fez` üzerinde 12×256 shot ile doğrulanmış deneysel optimizasyon sinyali; kuantum avantajı iddiası yoktur.
- **Milestone M2 (Çoklu Örneklem Genelleme ve Ölçekleme):** **ACCEPTED / CLOSED** ([`DEC-0014`](sources/decisions/DEC-0014-m2-protocol-architecture-freeze.md), [`DEC-0021`](sources/decisions/DEC-0021-m2-milestone-closure.md)). Çoklu örneklemde fizibilite ve kıyaslama protokolü dondurulmuştur.
- **Milestone M3 (Ayrık Araştırma Kolu & İleri Doğrulama):**
  - **Gate G-M3-4A (Track 4 Protokol Git Uzlaştırması):** **MERGED / CONSOLIDATED** via PR [#31](https://github.com/itopall/QIT/pull/31) (`7f2b5d3527f17def6d27d27ed39873999bc394cd` -> `main`; Issue #28, #29, #30). 2026-10-15 tarihinde dondurulan normatif protokol [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](docs/m3/TRACK4_COMPARISON_PROTOCOL.md) (SHA-256 `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`) ve tarihsel dondurma kaydı [`docs/m3/G_M3_4A_FREEZE_RECORD.md`](docs/m3/G_M3_4A_FREEZE_RECORD.md) (SHA-256 `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8`) 2026-11-02'de Git'e uzlaştırıldı; erratum kaydı [`docs/m3/G_M3_4A_ERRATUM_01.md`](docs/m3/G_M3_4A_ERRATUM_01.md) eklendi.
  - **H4.2 Karar Kılavuzu Durumu:** [`docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md`](docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md) belgesi **PROPOSED / AWAITING_HUMAN_APPROVAL** durumundadır (D4 telemetri kuralı, karar matrisi, baseline ve ölçüm gürültüsü gibi yeni normatif öneriler henüz insan operatör tarafından onaylanmamıştır; Issue #32, #33 ve H4.2 karar zinciri 2 Aralık 2026'da karar verilmeden `NOT_PLANNED` kapatıldı; onay kapısı açık kalır).
  - **Gate G-M3-4B / 896-Vaka Kampanyası:** **NOT_AUTHORIZED / NOT_RUN**. Kuantum avantajı / hızlanması iddiası kesinlikle **YOKTUR**. 0 Aer simülasyonu, 0 shot, 0 QPU çağrısı, 0 ücretli API kullanımı.
  - **WP7 Güvenlik & İzolasyon:** C5.2-B sentetik kapsamı kapatıldı ([`DEC-0024`](sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md)); saf doğrulayıcılar (M7A) kabul edildi ([`DEC-0026`](sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md)). Bağımsız kurumsal güvenlik denetimi ([`DEC-0023`](sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md)) ve üretim geçişi beklemededir.
- **Milestone L4 (Klasik CP-SAT Seçimi):** **ACCEPTED / CLOSED** ([`DEC-0032`](sources/decisions/DEC-0032-milestone-l4-closure-and-product-roadmap.md)). Hibrit ayrıştırma ve benchmarking sonucunda CP-SAT varsayılan üretim çözücüsü olarak seçildi.
- **Milestone P1 (Pilot Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0033`](sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md)).
- **Kalıcı Teknik Referans Sistemi:** **ACCEPTED / MERGED** ([Issue #76](https://github.com/itopall/QIT/issues/76), [Pull Request #77](https://github.com/itopall/QIT/pull/77), Merge Commit SHA: `b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`). [`docs/technical_references.md`](docs/technical_references.md) belgesi ile onaylanmış 6 harici kuantum ve hibrit optimizasyon referans deposu (`ShisheerKaushik24/Quantum_projects`, `indrag49/QGameTheory`, `qosf/awesome-quantum-software`, `quantumlib/Cirq`, `PennyLaneAI/pennylane`, `AlexKrasnok/quantum-computing-lectures`) görev odaklı seçici inceleme, lisans doğrulama ve kod/bağımlılık dokunulmazlığı ilkeleriyle belgelendi. `OSUrobotics/apple-harvest` kesinlikle kapsam dışı bırakıldı; üretim çizelgeleme önceliği ve sıfır kuantum avantajı iddiası ilkesi korundu.

---

## 5. Sıradaki Karar Kapıları ve P4 Yol Haritası (Next Gates)

**Güncel kapılar (6 Aralık 2026):** Üretim hazırlığı #357 (K1–K6 açık, ayrıntı §1 «Üretim Hazırlığı ve İş Değeri Hatları»; K6'da "hazır" ancak yük testi, ağ üzerinden insan UAT'ı, rollback provası ve denetim raporu eksiksizse denir ve `DEC-0034` yazılır) ve ona paralel iş değeri ölçümü #380 (pilot şirket engeli). Kalan iş bu issue'larda izlenir. Ayrıca: internete açık hizmet (P2-C) [Issue #390](https://github.com/itopall/QIT/issues/390) açık; #357'nin K6 onayı ön koşuldur, kapsam kararı taslaktır ve proje sahibinin 6 kararını bekler. Depo 5 Aralık 2026'da proje sahibinin onayıyla PRIVATE'tan PUBLIC'e alındı (özel depoda Actions faturalandırma hatası CI'ı başlatmıyordu); `gh repo view` ile `licenseInfo` boş, depoda lisans dosyası yok, lisans seçimi proje sahibi kararı bekler. Aşağıdaki P3/P4 maddeleri tarihsel kayıttır; P4/S0–S4 tamamlandı.

1. **P3 Kapanış ve Tamamlanma:** P3/S1–S5 kilometre taşları (CP-SAT çözücü, teslim tarihleri/ağırlıklı gecikme, çok operasyonlu rotalar, sıralamaya bağlı hazırlık süreleri, etkileşimli Gantt ve What-If paneli) PR #73, #75, #77, #79, #81 ve #83 ile tamamlanmış ve `origin/main`e merge edilmiştir.
2. **P4/S0 Onay Kapısı:** **CLOSED / MERGED** ([Issue #84](https://github.com/itopall/QIT/issues/84) / [Pull Request #85](https://github.com/itopall/QIT/pull/85) via Commit `9bafdd4cc00b89673563f97664d162e43df3812b`).
3. **P4/S1 Onay Kapısı:** **CLOSED / MERGED** ([Issue #86](https://github.com/itopall/QIT/issues/86) / [Pull Request #87](https://github.com/itopall/QIT/pull/87) via Commit `d02b0753a903f73bcb429aa98c898937a12c00bc`).
4. **P4/S2 Onay Kapısı:** **CLOSED / MERGED** ([Issue #88](https://github.com/itopall/QIT/issues/88) / [Pull Request #89](https://github.com/itopall/QIT/pull/89) via Commit `091a96c45c970ed583ad7be6a9013732d72e8da8`; Issue #88 2 Aralık 2026'da kapatıldı).
5. **P4 Sonraki Aşamalar (tamamlandı):**
   - **P4/S1 — Gerçekçi Üretim Verisi ve Kabul Senaryoları:** Tamamlandı (PR #87).
   - **P4/S2 — Ölçek, Performans ve Çözüm Kalitesi:** Tamamlandı (PR #89, Issue #88). Küçük problemlerde kesin referans oracle ile çapraz doğrulama (15/15 MATCH); büyük ölçekli problemlerde CP-SAT çalışma süresi, bellek profili, optimallik aralığı (optimality gap) ve tekrarlanabilir kıyaslama; FEASIBLE ≠ OPTIMAL ayrımının korunması.
   - **P4/S3 — Pilot Güvenilirliği ve Kaynak İzolasyonu:** Tamamlandı (PR #91, Issue #90). Issue #25 kök neden analizi, timeout/500/507 hata sözleşmesi, yük altında 503 davranışı, fail-closed mekanizmaları, CSV formül enjeksiyonu ve XSS savunması; Issue #66 pilot kapısı için kanıt. cgroup veya dağıtım mimarisi değişimi ayrı onaya tabidir.
   - **P4/S4 — Operatör İş Akışı ve Kontrollü Pilot:** Tamamlandı (PR #93, Issue #92). Gerçek operatör kullanım senaryoları, interaktif Gantt ve What-If ergonomisi, güvenli dışa aktarım, yerel kurulum/kaldırma/geri alma prosedürleri ve pilot kabul matrisi. Otomatik dispatch, çok kullanıcılı bulut barındırma, ERP yazma ve QPU kampanyası kapsam dışıdır.
4. **M3 Ayrık Araştırma Hattı Kapıları:** `G_M3_4A_H42_CLARIFICATION_HUMAN_APPROVAL_GATE` (beklemede; izleyen Issue #32, #33 2 Aralık 2026'da karar verilmeden `NOT_PLANNED` kapatıldı), `C5_2_DURABLE_BINDING_DESIGN_GATE`, `DEC-0023_INDEPENDENT_SECURITY_AUDIT` ve henüz yetkilendirilmemiş olan `G_M3_4B_CAMPAIGN_AUTHORIZATION_GATE` (`NOT_AUTHORIZED / NOT_RUN`; Kuantum avantajı iddiası kesinlikle YOKTUR).
5. **Açık Kusurlar ve Pilot Kısıtları:**
   - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout kusuru (**CLOSED** — [PR #95](https://github.com/itopall/QIT/pull/95), Commit `d32ea9520240f83f0d42c64c174acd7afc0c790a`; kök neden PROVEN, 128 MiB → 507; G3b INTEGRATION_PASS (gerçek TCP, mock worker süreç ağacı); kanıt: [`docs/reports/P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md`](docs/reports/P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md)).
   - [Issue #96](https://github.com/itopall/QIT/issues/96): OpenBLAS düşük `RLIMIT_AS` ENOMEM döngüsü artık riski (**CLOSED** — PR #156; bu ortamda uçurum 80–104 MiB; sürüm etkisi HYPOTHESIS). Kalan takip [Issue #155](https://github.com/itopall/QIT/issues/155)'te yapıldı; #155 1 Aralık 2026'da tanı sondası sonrası kapsam daraltılarak kapatıldı (`OPERATOR_REPORTED`, `RESOLVED` iddia edilmez).
   - [Issue #97](https://github.com/itopall/QIT/issues/97) (P4/R3, tarihsel — o tarihte insan UAT `NOT_RUN`; sonraki insan UAT ve kabul kararı için bkz. «Güncel Pilot Kararı»): Tek operatör pilot UAT rehberi [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`](docs/PILOT_SINGLE_OPERATOR_UAT_TR.md) ve ajan smoke kanıtı [`reports/p4_r3_pilot_uat_smoke_evidence.json`](reports/p4_r3_pilot_uat_smoke_evidence.json) Draft PR'da; insan UAT (G11) **NOT_RUN**.
   - [Issue #66](https://github.com/itopall/QIT/issues/66): Kontrollü yerel pilot **READY** ([Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822); **Issue CLOSED 2 Aralık 2026**; yalnızca yerel Linux, tek Uvicorn worker, 512 MiB RLIMIT_AS, 2 alt-süreç, 30s/120s limitlerinde; **üretim hazırlığı onaylanmadı**). Eski `CONDITIONAL` kayıtları tarihsel kanıttır.
