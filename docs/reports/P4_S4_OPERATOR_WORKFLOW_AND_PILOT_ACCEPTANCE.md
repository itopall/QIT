# P4/S4: Operatör Gantt/What-If İş Akışı, Kullanılabilirlik ve Kontrollü Pilot Kabul Paketi Raporu

- **Görev Kimliği:** `TASK_P4_S4_OPERATOR_GANTT_WHATIF`
- **İlgili GitHub Issue:** [Issue #92](https://github.com/itopall/QIT/issues/92)
- **Tarih:** 2026-11-05
- **Yazar:** Antigravity (AI Çift Programcı / Doğrulayıcı)
- **Kapsam:** P4/S4 Operatör İş Akışı, Gantt/What-If Kullanılabilirliği, UAT Senaryo Kartları, Pilot Hazırlık Matrisi (`CONDITIONAL`) ve Operatör Runbook.

---

## 1. Yönetici Özeti ve Başlangıç Koşulları

P4/S3 kilometre taşı ([PR #91](https://github.com/itopall/QIT/pull/91)), HTTP worker güvenilirliği, 128 MiB bellek kök neden analizleri ve Issue #66 pilot kapılarıyla `main` dalına squash merge edilmiştir (`15b30fcb2b429e767d84dd3eeb54bc8c260712fc`). [P4 Yol Haritası #84](https://github.com/itopall/QIT/issues/84) uyarınca **P4/S4**, operatörün uçtan uca yolculuğunu, etkileşimli Gantt ve What-If kullanılabilirliğini denetlemeyi, insan mühendisin sahada uygulayabileceği somut bir pilot kabul paketi sunmayı hedefler.

> [!IMPORTANT]
> **Açık Durum ve Bilimsel Kural Beyanı:**
> - [Issue #25](https://github.com/itopall/QIT/issues/25) (128 MiB HTTP worker limitinde 504 timeout / kaynak hatası sözleşmesi) **BLOCKED / UNRESOLVED** olarak açık tutulmaktadır; gizlenmemiş veya kapatılmamıştır.
> - [Issue #66](https://github.com/itopall/QIT/issues/66) pilot genel durumu **`CONDITIONAL` (Koşullu Hazır)** olarak korunmaktadır; otomatik `READY` kararı verilmemiştir.
> - Gerçek ASGI client disconnect simülasyonu (G3b) ve İnsan Operatör UAT (G11) **`NOT_RUN`** olarak işaretlenmiştir. Yapay zekâ tarafından insan UAT'ı yapılmış gibi gösterilemez.
> - Kuantum avantajı / kuantum hızlanması iddiası kesinlikle **YOKTUR**. Gerçek fabrika/ERP verisi kullanılmamış, dış ağa servis açılmamış, otomatik iş emri dağıtımı yapılmamıştır.

---

## 2. Bölüm A — Operatör Yolculuğu ve Kullanılabilirlik Denetimi

### 2.1 Uçtan Uca Operatör Yolculuğu Haritası

Operatörün QIT Solver MVP ile çalışırken izlediği adımlar, ilgili kaynak dosyalar ve doğrulanmış test kanıtları aşağıda eşleştirilmiştir:

| Adım | İşlem | Arayüz / Bileşen | Kaynak Dosya:Satır | Test Kanıtı |
| :--- | :--- | :--- | :--- | :--- |
| **1. Veri Yükleme & Girdi Alma** | CSV/XLSX/JSON dosyası seçme veya JSON metin kutusuna yapıştırma | Web UI (`#import-editor`, `#json-problem`), CLI (`solve-business`, `solve`) | [`qit_solver/web/app.js`](qit_solver/web/app.js#L30-L90), [`qit_solver/business/import_parser.py`](qit_solver/business/import_parser.py#L45) | `tests/test_p2a_ingestion.py`, `tests/test_p4_s1_manufacturing_scenarios.py::test_manifest_and_fixtures_integrity` |
| **2. Şema & Kısıt Validasyonu** | Girdi tipleri, takvim aralıkları, işlem süreleri, bağımlılık döngüleri ve setup matrisi denetimi | Pydantic / Problem Doğrulayıcı | [`qit_solver/scheduling.py`](qit_solver/scheduling.py#L450-L770), [`qit_solver/model.py`](qit_solver/model.py#L120-L210) | `tests/test_scheduling.py`, `tests/test_p3_s3_multi_operation.py`, `tests/test_p3_s4_setup_times.py` |
| **3. CP-SAT Çözücü Yürütümü** | OR-Tools CP-SAT motoru ile optimum çizelge arama (makespan / tardiness) | Linux alt-süreç / CP-SAT Solver Adapter | [`qit_solver/scheduling.py`](qit_solver/scheduling.py#L1308-L1855), [`qit_solver/cp_sat.py`](qit_solver/cp_sat.py#L50-L120) | `tests/test_p3_s1_cpsat_scheduling.py`, `tests/test_p3_s2_due_dates_tardiness.py`, `tests/test_task20_execution.py` |
| **4. Bağımsız Çözüm Doğrulama** | Çözücüden bağımsız kanonik validatör denetimi (makine çakışması, rota, bakım, setup) | Independent Solution Validator | [`qit_solver/scheduling.py`](qit_solver/scheduling.py#L847-L1240) | `tests/test_scheduling.py`, `tests/test_p4_s2_scale_benchmarks.py` |
| **5. Etkileşimli Görsel Gantt** | Zaman ekseni, makine satırları, setup/bakım blokları, geciken işler ve kullanım tablosu | DOM Gantt Bileşeni & ARIA Region | [`qit_solver/web/app.js`](qit_solver/web/app.js#L137-L196), [`qit_solver/web/style.css`](qit_solver/web/style.css#L2-L55) | `tests/test_p4_s4_operator_gantt_whatif.py::test_browser_e2e_production_operator_journey` |
| **6. What-If Düzenleme & Karşılaştırma** | 6 farklı senaryo operasyonu ile alternatif çizelge türetme ve metrik delta analizi | What-If Paneli (`#scenario-output`) | [`qit_solver/web/app.js`](qit_solver/web/app.js#L486-L688), [`qit_solver/decision.py`](qit_solver/decision.py#L209-L380) | `tests/test_p3_s5_gantt_whatif.py`, `tests/test_p4_s4_operator_gantt_whatif.py` |
| **7. Operasyonel CSV Dışa Aktarımı** | RFC 4180 uyumlu, UTF-8 BOM'lu, formül enjeksiyon korumalı çizelge CSV indirme | `#export-csv` & `export_scheduling_csv` | [`qit_solver/web/app.js`](qit_solver/web/app.js#L934-L1036), [`qit_solver/scheduling.py`](qit_solver/scheduling.py#L1910-L1990) | `tests/test_scheduling_csv_export.py`, `tests/test_p2b_s3_scheduling_e2e.py` |
| **8. Sıfırlama ve Geri Alma (Rollback)** | Temel senaryoya dönme, bayat senaryo sonucunu temizleme ve temel çizelgeyi koruma | `#restore-baseline` & baseline immutability | [`qit_solver/web/app.js`](qit_solver/web/app.js#L443-L453) | `tests/test_p4_s4_operator_gantt_whatif.py::test_operator_journey_end_to_end_scenario_a` |

---

### 2.2 Sentetik Fixture'lar Değerlendirmesi

Tüm senaryolar deterministik sentetik verilerle (`SYNTHETIC_ANONYMIZED`) doğrulanmıştır:

| Fixture | Karakteristik | Operatör Gözlemi | Doğrulama Statüsü |
| :--- | :--- | :--- | :--- |
| **Senaryo A** (`shift_maintenance`) | 2 vardiya (0-480, 540-1020), 2 bakım penceresi (CNC_01 [240-300], CNC_02 [600-660]) | İşler bakımla çakışmaz; optimal makespan 260 dk. | `PASS_EVIDENCED` |
| **Senaryo B** (`multi_op_routing`) | 3 operasyonlu rota (Freze -> Isıl İşlem -> Taşlama), alternatif makineler | Öncelik bağımlılıkları tam korunur ($OP_1 \le OP_2 \le OP_3$). | `PASS_EVIDENCED` |
| **Senaryo C** (`asymmetric_setup`) | Asimetrik hazırlık geçişleri (Alüminyum, Çelik, Titanyum) ve ilk hazırlık | Ardışık işler arasına doğru setup süreleri eklenir. | `PASS_EVIDENCED` |
| **Senaryo D** (`due_dates_priority`) | Teslim tarihleri ve VIP/Acil öncelik ağırlıkları | Ağırlıklı gecikme amaç fonksiyonu minimize edilir. | `PASS_EVIDENCED` |
| **Senaryo E** (`infeasible_tight_horizon`) | Daraltılmış horizon ve bakım kısıtı altında sığmayan işler | Fail-closed ret (`NO_FEASIBLE_SCHEDULE`); çökme yok. | `PASS_EVIDENCED` |
| **Senaryo F** (`invalid_precedence_cycle`) | Döngüsel operasyon rotası ($A \to B \to A$) | Fail-closed ret (`ProblemValidationError: Precedence cycle`). | `PASS_EVIDENCED` |
| **Senaryo G** (`invalid_setup_transition`) | Eksik aile geçiş matrisi ($B \to A$ eksik) | Fail-closed ret (`ProblemValidationError: Missing setup time transition`). | `PASS_EVIDENCED` |

---

### 2.3 Tespit Edilen Kullanılabilirlik Kusurları ve Uygulanan En Küçük Güvenli Düzeltmeler

| No | Önem Derecesi | Kusur Tanımı ve Yeniden Üretim Adımları | Dosya:Satır | Uygulanan En Küçük Güvenli Düzeltme |
| :--- | :--- | :--- | :--- | :--- |
| **BUG-01** | **MEDIUM** | **Gantt makespan sıfır durumunda sıfıra bölme, taşma ve kullanım tablosu `%NaN` riski:** Boş çizelge veya `makespan=0` durumunda CSS yüzde hesaplaması `100 * x / m.makespan` sonucu `NaN%`/`Infinity%` veya `>100%` taşma üretmekte; `renderGanttUtilizationTable` içinde `utilization_percent` null/undefined iken `%NaN` yazmaktaydı. | [`qit_solver/web/app.js:138-216, 1002-1005`](qit_solver/web/app.js#L138-L216) | `maxObservedFinish` tabanlı `totalSpan` hesabı, `[0, 100]` aralığına sınırlı `calcPct` + `Math.min(100 - left, ...)` genişlik sınırı ve kullanım tablosunda null-safe `utilPctStr` (`—`) koruması eklendi. (Gerçek `app.js` üzerinde DOM/Playwright doğrulaması: `PASS`; insan gözüyle görsel zero-makespan doğrulaması: `NOT_RUN`). |
| **BUG-02** | **MEDIUM** | **Gantt klavye ve ekran okuyucu erişilebilirlik eksikliği:** `.gantt-scroll` scroller'ı ve `.gantt-block` elemanları klavyeden odaklanamıyor (`tabindex` yok), ARIA rolleri ve etiketleri bulunmuyordu. | [`qit_solver/web/app.js:158-221`](qit_solver/web/app.js#L158-L221), [`qit_solver/web/style.css:40`](qit_solver/web/style.css#L40) | Scroller'a `role="region"`, `aria-label="Görsel Gantt Çizelgesi"`, `tabIndex=0`; bloklara `role="img"`, `tabIndex=0` ve `aria-label` eklendi; focus stilleri tanımlandı ve gerçek uygulama üzerinden `focus()` doğrulandı. |
| **BUG-03** | **LOW** | **Gantt boş makine satırında belirsizlik:** Üzerine hiçbir iş ve bakım atanmamış makine track'i boş görünüyordu. | [`qit_solver/web/app.js:166-172`](qit_solver/web/app.js#L166-L172), [`qit_solver/web/style.css:42`](qit_solver/web/style.css#L42) | Boş track'e `aria-label="... (Boşta / Atama Yok)"` ve görünür `.gantt-empty-track` etiketi eklendi. |
| **BUG-04** | **HIGH** | **What-If istemci tarafı boş string (`Number('')===0`) ve sayısal girdi validasyonu eksikliği:** `Number('') === 0` nedeniyle boş bırakılan `due_date` ve `setup_time` alanları sessizce geçerli `0` olarak kabul ediliyor; geçersiz bakım/süre/ağırlık girdileri doğrudan sunucuya iletilebiliyordu. | [`qit_solver/web/app.js:307, 424-480, 537-652`](qit_solver/web/app.js#L537-L652) | `runScenario` içinde tüm parametreler (`due_date`, `setup_time`, `priority_weight`, `duration`, `maintenance_window` start/end, `capacity`) `String(raw).trim()` ile sayıya dönüştürülmeden önce boşluk kontrolünden geçirildi; sıfırın yasak olduğu alanlar (`priority_weight > 0`, `duration > 0`), negatif sayılar, `NaN`/`Infinity` ve ters bakım aralıkları istemcide fail-closed reddedildi; sunucu tarafı doğrulama korundu. |
| **BUG-05** | **MEDIUM** | **CSV / JSON indirme durum geri bildirimi şeffaflığı:** Operatör senaryo mu yoksa temel senaryoyu mu indirdiğini açık durum mesajında göremiyordu. | [`qit_solver/web/app.js:277, 1123`](qit_solver/web/app.js#L277) | İndirme anında `#work-status` içinde "Temel çizelge CSV olarak indirildi: ..." veya "Senaryo çizelgesi CSV olarak indirildi: ..." açık geri bildirimi sağlandı. |

---

## 3. Bölüm B — Kontrollü Pilot Kabul Paketi

### 3.1 Operatör UAT Senaryo Kartları

Bu senaryo kartları tek bir fabrika planlama operatörü veya mühendisi tarafından sahada uygulanabilecek biçimde tasarlanmıştır:

#### Senaryo Kartı UAT-01: Vardiya ve Bakım Takvimi Altında Üretim Çizelgeleme
- **Başlangıç Koşulu:** Sunucu `127.0.0.1:8000` adresinde çalışır durumda; tarayıcıda `http://127.0.0.1:8000/` açık.
- **Test Adımları:**
  1. `[Üretim işlerini makinelere planla]` veya `[Gelişmiş / Matematiksel Model]` seçeneğini açın.
  2. Bölüm 05 JSON alanına `fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json` içeriğini yapıştırın.
  3. Çözücü olarak `CP-SAT` seçip `Çöz` butonuna tıklayın.
- **Beklenen Sonuç:**
  - Validasyon rozeti: `VALID`.
  - Optimallik: `Bu model için optimal` (`PROVEN_MODEL_OPTIMUM`).
  - Makespan: 260 dk.
  - CNC_01 üzerindeki işler [240, 300] bakım aralığıyla, CNC_02 üzerindeki işler [600, 660] bakım aralığıyla çakışmaz.
- **Gerçek Sonuç:** `NOT_RUN` (Saha insan operatör UAT henüz icra edilmemiştir).
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_01_shift_maintenance.png` (saha testi sırasında kaydedilecek).
- **Geri Alma (Rollback):** Tarayıcı sayfasını yenileyin (`F5`) veya başka bir senaryo yükleyin.
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-02: Çok Operasyonlu İş Rotaları ve Öncelik Kısıtları
- **Başlangıç Koşulu:** Yerel sunucu aktif.
- **Test Adımları:**
  1. `fixtures/manufacturing_scenarios/mfg_scenario_b_multi_op_routing.json` yükleyin.
  2. `CP-SAT` çözücüyü seçip çözdürün.
- **Beklenen Sonuç:**
  - `VALID`, `PROVEN_MODEL_OPTIMUM`.
  - 6 operasyonun tamamı planlanır.
  - Her iş için `Kaba Talaş Kaldırma -> Isıl İşlem -> Hassas Taşlama` kronolojik sırası ($start_{sonraki} \ge finish_{onceki}$) korunur.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_02_multi_op_routing.png`.
- **Geri Alma (Rollback):** Sayfa yenileme (`F5`).
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-03: Asimetrik Hazırlık ve Ürün Değişim Süreleri
- **Başlangıç Koşulu:** Yerel sunucu aktif.
- **Test Adımları:**
  1. `fixtures/manufacturing_scenarios/mfg_scenario_c_asymmetric_setup.json` yükleyin.
  2. `CP-SAT` ile çözdürün.
- **Beklenen Sonuç:**
  - Gantt çizelgesinde sarı çizgili `.gantt-setup` blokları görünür.
  - Toplam hazırlık süresi metrik tablosunda listelenir.
  - Ardışık işler arasında ürün ailesi değişimine göre doğru hazırlık payı bırakılır.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_03_asymmetric_setup.png`.
- **Geri Alma (Rollback):** Sayfa yenileme (`F5`).
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-04: Müşteri Teslim Tarihleri ve Ağırlıklı Gecikme Minimizasyonu
- **Başlangıç Koşulu:** Yerel sunucu aktif.
- **Test Adımları:**
  1. `fixtures/manufacturing_scenarios/mfg_scenario_d_due_dates_priority.json` yükleyin.
  2. `CP-SAT` ile çözdürün.
- **Beklenen Sonuç:**
  - VIP ve acil siparişler önceliklendirilir.
  - Varsa geciken siparişler kırmızı `.gantt-tardy` çerçevesiyle vurgulanır.
  - Amaç metriği gecikme cezası minimizasyonu olarak raporlanır.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_04_due_dates_priority.png`.
- **Geri Alma (Rollback):** Sayfa yenileme (`F5`).
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-05: Çözümsüzlük (Infeasible) Durumunda Güvenli Savunma
- **Başlangıç Koşulu:** Yerel sunucu aktif.
- **Test Adımları:**
  1. `fixtures/manufacturing_scenarios/mfg_scenario_e_infeasible_tight_horizon.json` yükleyin.
  2. `Çöz` butonuna tıklayın.
- **Beklenen Sonuç:**
  - Sunucu çökmez, askıda kalmaz.
  - Operatöre anlaşılır Türkçe hata mesajı sunulur: "Bu koşullarda tüm üretim emirleri planlanamıyor" (HTTP 422).
  - Orijinal form verisi ve durum bozulmaz.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_05_infeasible_fail_closed.png`.
- **Geri Alma (Rollback):** Sayfa yenileme (`F5`).
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-06: Geçersiz Rota ve Döngü Tespiti
- **Başlangıç Koşulu:** Yerel sunucu aktif.
- **Test Adımları:**
  1. `fixtures/manufacturing_scenarios/mfg_scenario_f_invalid_precedence_cycle.json` yükleyin.
  2. `Çöz` butonuna tıklayın.
- **Beklenen Sonuç:**
  - Solver başlatılmadan girdi validasyonunda anında fail-closed durdurulur (HTTP 400).
  - "Precedence cycle detected" döngü düğüm tespiti hata mesajında yer alır.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_06_precedence_cycle.png`.
- **Geri Alma (Rollback):** Sayfa yenileme (`F5`).
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-07: What-If Makine Arıza Simülasyonu ve Baseline Dokunulmazlığı
- **Başlangıç Koşulu:** Senaryo A çözülmüş ve Gantt ekranda görünür durumda (Makespan: 260 dk).
- **Test Adımları:**
  1. Alt taraftaki What-If panelinde senaryo tipi olarak `Kullanılamayan makine` seçin.
  2. Hedef makine olarak `CNC_02` seçin.
  3. `Senaryoyu Çöz` butonuna tıklayın.
  4. Karşılaştırma tablosunu (`whatif-comparison-table`) inceleyin.
  5. `Temel Senaryoya Dön` (`#restore-baseline`) butonuna tıklayın.
- **Beklenen Sonuç:**
  - Alternatif senaryoda tüm işler tek makine olan CNC_01'e atanır.
  - Vardiya molası ve bakım nedeniyle son iş 2. vardiyaya sarkar; makespan 630 dk olur (+370 dk kötüleşme).
  - Karşılaştırma tablosunda fark kırmızı `+370 dk` etiketiyle listelenir.
  - `Temel Senaryoya Dön` tıklandığında temel senaryo (260 dk) eksiksiz geri yüklenir.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_07_whatif_cnc02_breakdown.png`.
- **Geri Alma (Rollback):** `#restore-baseline` butonu.
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

#### Senaryo Kartı UAT-08: Operasyonel CSV Dışa Aktarımı ve Formül Koruması
- **Başlangıç Koşulu:** Çözüm tamamlanmış ve `#export-csv` butonu görünür.
- **Test Adımları:**
  1. `Çizelgeyi İndir (CSV)` butonuna tıklayın.
  2. İndirilen `.csv` dosyasını LibreOffice Calc veya Excel ile açın.
  3. Sütunları denetleyin: `machine_id, job_id, start_time, completion_time, duration, time_unit, status`.
  4. Hücrelerde formül enjeksiyonu (`=`, `+`, `-`, `@`) bulunup bulunmadığını kontrol edin.
- **Beklenen Sonuç:**
  - Dosya UTF-8 BOM ile açılır; Türkçe karakterler (`ş, ğ, ç, ı, ö, ü`) bozulmaz.
  - Zararlı formül önekleri tek tırnak (`'`) ile korunmuştur; formül icra edilmez.
  - Süreler ve sıralama Gantt kullanım tablosu ile birebir tutarlıdır.
- **Gerçek Sonuç:** `NOT_RUN`.
- **Kanıt / Ekran Görüntüsü Yeri:** `reports/uat_evidence/uat_08_csv_export_verification.png`.
- **Geri Alma (Rollback):** İndirilen dosyayı silin.
- **Onay Sahibi:** İnsan Planlama Operatörü.

---

### 3.2 PILOT_READINESS Karar Matrisi

| No | Kapı / Kontrol Alanı | Kriter ve Sözleşme | Doğrulama Yöntemi | Kanıt Seviyesi | Pilot Durumu |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **G1** | **Fail-Closed Savunma** | Hatalı, eksik veya çelişkili girdiler çözücüye verilmeden reddedilir | Unit / Integration | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G2** | **Kapasite ve Eşzamanlılık** | En fazla 2 aktif alt-süreç; 3. istekte 503 `solver_busy` | Mock Concurrency / Integration | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G3a** | **Zaman Aşımı & Süreç İptali** | 30s varsayılan / 120s tavan; iptalde süreç grubu (`killpg`) temizlenir | Integration Test | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G3b** | **Wire-Level ASGI Client Disconnect** | İstemci soketi kapandığında sunucunun iptal tetiklemesi | FastAPI TestClient kısıtı | `NOT_RUN` | **AÇIK KAPI** |
| **G4** | **Yetim Süreç Temizliği** | Çöken veya zaman aşımına uğrayan süreçler zombi/yetim bırakmaz | Process Group Kill Test | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G5** | **Veri İzolasyonu & Stale Response** | Sıfırlanan veya değişen ekranda gecikmeli solver yanıtı reddedilir | Playwright E2E Fetch Gate | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G6** | **Güvenli CSV Dışa Aktarımı** | RFC 4180 çift tırnak koruması, UTF-8 BOM, formül ve tırnak savunması | Unit & E2E | `UNIT_PASS` | KOŞULLU GEÇERLİ |
| **G7** | **Girdi Validasyonu** | Pydantic fail-closed girdi doğrulama | Unit Test | `UNIT_PASS` | KOŞULLU GEÇERLİ |
| **G8** | **Hata Mesajı Gizliliği** | 500 hatalarında iç dosya yolları ve traceback istemciye sızdırılmaz | Sanitization Test | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G9** | **Sağlık Kontrolü (Healthcheck)** | `/health` uç noktası anlık worker durumu ve sürüm döner | Integration Test | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G10** | **Observability & Recovery** | Başarısızlık sonrası kapasite slotu iade edilir; ardışık istekler başarılıdır | Integration Test | `INTEGRATION_PASS` | KOŞULLU GEÇERLİ |
| **G11** | **İnsan Operatör UAT** | Fabrika operatörü tarafından sahada 8 UAT kartının yürütülmesi | Saha / İnsan Doğrulaması | **`NOT_RUN`** | **AÇIK KAPI** |
| **#25** | **128 MiB HTTP Worker 504/507** | 128 MiB sınırında sıralama ve yük bağımlı sapma riski | Doğrudan Ölçüm / Test | **`UNRESOLVED`** | **AÇIK KUSUR** |
| **GENEL** | **PILOT HAZIRLIK DURUMU** | Yerel tek worker ve 512 MiB limitlerinde kontrollü dağıtıma uygun | Çoklu Ajan ve İnsan Denetimi | **`CONDITIONAL`** | **KOŞULLU HAZIR** |

---

### 3.3 Gantt / What-If Operatör Runbook (Hızlı Kullanım Rehberi)

#### 1. Kurulum ve Başlatma
1. Terminalde izole çalışma dizinine gidin (korunan `/home/vest/QIT` çalışma ağacında asla geliştirme veya test komutları yürütmeyin):
   ```bash
   cd /home/vest/QIT-worktrees/task-p4-s4-operator-gantt-whatif
   ```
2. Python sanal ortamını ve bağımlılıkları doğrulayın:
   ```bash
   python3 -m pip install -e .
   ```
3. Yerel HTTP sunucusunu tek Uvicorn worker ile başlatın:
   ```bash
   uvicorn qit_solver.api:app --host 127.0.0.1 --port 8000
   ```
4. Tarayıcınızda açın: `http://127.0.0.1:8000/`

#### 2. Güvenli Kapatma
- Terminalde `Ctrl+C` tuş kombinasyonuna basın.
- Bekleyen alt-süreç kalmadığından emin olmak için:
  ```bash
  pkill -f "qit_solver.http_worker"
  ```

#### 3. Hata Mesajları ve Anlamları
- **`503 solver_busy`:** Sunucuda aynı anda 2 çözücü işlemi çalışmaktadır. Lütfen mevcut işlemin bitmesini bekleyin (en fazla 30–120 sn).
- **`504 solver_timeout`:** Problem verilen süre bütçesinde çözülemedi. Zaman aşımı üst sınırını artırın veya problem boyutunu sadeleştirin.
- **`422 NO_FEASIBLE_SCHEDULE`:** Tanımlanan kısıtlar (vardiya, bakım, teslim tarihi) altında tüm işlerin sığması matematiksel olarak imkânsızdır. Bakım aralıklarını esnetin veya ek makine tanımlayın.
- **`400 ProblemValidationError`:** Girdi verisinde kural hatası vardır (döngüsel rota, geçersiz setup geçişi, negatif süre vb.). Hata mesajında belirtilen alanı düzeltin.

#### 4. Güvenli Geri Alma (Rollback Prosedürü)
> [!CAUTION]
> **Korunan Ağaç Uyarısı:**
> `/home/vest/QIT` ana çalışma ağacında `git checkout`, `git switch`, `git reset`, `git clean` veya `git stash` komutlarını çalıştırmak **kesinlikle yasaktır**.

- **Web Arayüzünde:** What-If senaryosundan çıkmak için formun altındaki **"Temel Senaryoya Dön"** (`#restore-baseline`) butonuna basın.
- **Kod/Dağıtım Düzeyinde:** Yalnızca dağıtım worktree'sinde çalışın. Bir önceki kararlı commit'e dönmek için:
  ```bash
  cd /home/vest/QIT-worktrees/<deploy-worktree>
  git status
  ```

---

## 4. Bölüm C — Doğrulama ve Test Kanıtları

### 4.1 Test Komutları ve Sonuçları

1. **Yeni P4/S4 Operatör İş Akışı, Gerçek Uygulama Gantt/Zero-Makespan ve What-If Negatif E2E Testleri:**
   ```bash
   python3 -m pytest -v tests/test_p4_s4_operator_gantt_whatif.py
   # 8 passed, 1 warning in 14.24s (100% PASS)
   ```
2. **Hedef Çizelgeleme, Gantt, What-If ve E2E Regresyon Paketi:**
   ```bash
   python3 -m pytest -q tests/test_p4_s4_operator_gantt_whatif.py tests/test_p3_s5_gantt_whatif.py tests/test_p4_s1_manufacturing_scenarios.py tests/test_scheduling_csv_export.py tests/test_p2b_s3_scheduling_e2e.py tests/test_p2b_s2_whatif_behavior_e2e.py
   # 84 passed, 1 warning in 110.30s (100% PASS)
   ```
3. **Tam Test Paketi Regresyonu:**
   ```bash
   python3 -m pytest -q tests/
   # 1401 passed, 1 skipped, 2 warnings in 583.19s (0:09:43)
   ```
4. **Sözdizimi ve Biçim Kontrolleri:**
   ```bash
   node --check qit_solver/web/app.js  # PASS
   git diff --check origin/main        # PASS (0 hata)
   ```
5. **Görsel / Manuel İnsan Operatör Doğrulaması (Gantt Zero-Makespan & Saha UAT):**
   - Durum: **`NOT_RUN`**. Gerçek `app.js` DOM/ARIA/yüzde sınırları Playwright ile doğrulanmıştır (`PASS`); insan gözüyle görsel zero-makespan kontrolü ve 8 saha UAT kartı insan mühendis tarafından yürütülecektir.

---

## 5. İlgili Açık Riskler ve Kilometre Taşı Referansları

1. **[Issue #25](https://github.com/itopall/QIT/issues/25):** 128 MiB HTTP worker 504 timeout kusuru — **BLOCKED / UNRESOLVED**.
2. **[Issue #66](https://github.com/itopall/QIT/issues/66):** Salt-okunur uçtan uca pilot hazırlık denetimi — **CONDITIONAL**.
3. **[Issue #84](https://github.com/itopall/QIT/issues/84):** P4 Yol Haritası (P4/S0–S4).
4. **[PR #91](https://github.com/itopall/QIT/pull/91):** P4/S3 HTTP worker güvenilirliği ve pilot kapıları (squash merge edildi: `15b30fcb2b429e767d84dd3eeb54bc8c260712fc`).
5. **[Issue #92](https://github.com/itopall/QIT/issues/92):** P4/S4 Operatör iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi (Aktif görev).
