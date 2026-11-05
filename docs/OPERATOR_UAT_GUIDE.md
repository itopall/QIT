# QIT Solver MVP — Üretim Çizelgeleme Operatör Kullanıcı Kabul Testi (UAT) Kılavuzu

Bu belge, QIT Solver MVP paralel makine çizelgeleme modülünün (`parallel_machine_scheduling`) pilot fabrika ortamında operatörler ve planlama mühendisleri tarafından adım adım doğrulanabilmesi için hazırlanmış **Kullanıcı Kabul Testi (UAT - User Acceptance Testing)** kılavuzudur.

> [!IMPORTANT]
> **Sentetik Veri ve UAT Durum Beyanı:**
> - Bu kılavuzdaki tüm test senaryoları deterministik ve **sentetik** (`SYNTHETIC_ANONYMIZED`, `seed: 42`) olarak hazırlanmıştır; hiçbir canlı fabrika veya müşteri verisi içermez.
> - Sistem herhangi bir ERP sistemine otomatik yazma yapmaz; otomatik iş emri dispatch yetkisi yoktur.
> - **Tek operatör pilotu için güncel ve komutları doğrulanmış rehber:** [`PILOT_SINGLE_OPERATOR_UAT_TR.md`](PILOT_SINGLE_OPERATOR_UAT_TR.md) (P4/R3, Issue #97). Bu belge P4/S4 arka plan kılavuzu olarak korunur.
> - **İnsan Operatör UAT Durumu: `NOT_RUN`**. Bu kılavuz, insan operatörler ve fabrika planlamacıları tarafından sahada uygulanacak denetlenebilir ve eyleme dönüştürülebilir kontrol listesini tanımlar. Tarayıcı veya saha ortamında henüz insan operatör testi yürütülmemiştir; uydurma kullanıcı gözlemi veya varsayımsal doğrulama beyanı yapılmaz.

---

## 1. Ön Koşullar ve Yerel Ortam Kurulumu

UAT testlerini gerçekleştirmek için yerel Linux çalışma ortamında aşağıdaki adımları izleyin:

### 1.1 Sunucuyu Başlatma
Terminalde aşağıdaki komutla yerel QIT API ve Web arayüzünü tek Uvicorn worker ile başlatın:

```bash
cd /path/to/QIT
uvicorn qit_solver.api:app --host 127.0.0.1 --port 8000
```

Tarayıcınızda açın:
`http://127.0.0.1:8000/`

---

## 2. Sentetik Senaryo Fixture'ları Envanteri

Senaryo dosyaları `fixtures/manufacturing_scenarios/` dizininde JSON formatında yer almaktadır:

1. **Senaryo A (`mfg_scenario_a_shift_maintenance.json`):** Vardiya takvimi ve planlı önleyici bakım (2 vardiya [0-480, 540-1020], CNC_01 [240, 300] ve CNC_02 [600, 660] bakım).
2. **Senaryo B (`mfg_scenario_b_multi_op_routing.json`):** Alternatif makineler ve 3 operasyonlu rota (Kaba Freze -> Isıl İşlem -> Taşlama).
3. **Senaryo C (`mfg_scenario_c_asymmetric_setup.json`):** Asimetrik hazırlık süreleri (Alüminyum, Çelik, Titanyum geçişleri) ve ilk setup.
4. **Senaryo D (`mfg_scenario_d_due_dates_priority.json`):** Müşteri teslim tarihleri ve VIP/Acil öncelik ağırlıkları (`min_weighted_tardiness`). İstek gövdesinde `"objective": "min_weighted_tardiness"` verilmelidir; verilmezse varsayılan amaç makespan'dır (sonuç 115, ağırlıklı gecikme 30.0 değil).
5. **Senaryo E (`mfg_scenario_e_infeasible_tight_horizon.json`):** Dar horizon ve bakım nedeniyle çözümsüzlük (Negatif / Infeasible).
6. **Senaryo F (`mfg_scenario_f_invalid_precedence_cycle.json`):** Döngüsel rota hatası (Negatif / Fail-closed).
7. **Senaryo G (`mfg_scenario_g_invalid_setup_transition.json`):** Eksik hazırlık geçiş matrisi (Negatif / Fail-closed).

---

## 3. Adım Adım Operatör UAT Uygulama Adımları

### Adım 1: Senaryoyu API / Web Üzerinden Yükleme ve Çözme
- **Yöntem A (Web Arayüzü):**
  1. Ana sayfada hedef seçim kartlarından `[Üretim işlerini makinelere planla]` (`data-workflow="production"`) veya `[Gelişmiş / Matematiksel Model]` (`data-workflow="advanced"`) kartına tıklayın.
  2. Alternatif olarak Bölüm 05 altındaki **"JSON ile Çöz ve Karşılaştır"** alanında (`#json-problem`) senaryo JSON içeriğini yapıştırın.
  3. Çözücü olarak `CP-SAT` seçip **"Çöz"** (`#json-solve` veya `#solve`) butonuna basın.
- **Yöntem B (API / CLI):**
  ```bash
  curl -X POST http://127.0.0.1:8000/v1/solve \
    -H "Content-Type: application/json" \
    -d "{\"problem\": $(cat fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json), \"solver\": \"cp_sat\"}"
  ```
- **Beklenen Sonuç ve API Yanıt Sözleşmesi:**
  - **Kök Seviye Alanlar:**
    - `validation_status`: `"VALID"` (bağımsız çözüm doğrulayıcısı onayı)
    - `selected_solver`: `"cp_sat"`
    - `objective_name`: `"makespan"`
    - `objective_value`: `260` (ve `recalculated_objective: 260`)
  - **Çözücü Üstveri (`metadata`) Alanları:**
    - `metadata.solver_status`: `"OPTIMAL"` (CP-SAT çözücü motoru dönüşü)
    - `metadata.proven_optimality_status`: `"PROVEN_OPTIMAL"` (sertifikalı çözüm kanıtı)
    - `metadata.is_optimal`: `true`
    - `metadata.best_objective_bound`: `260.0`
    - `metadata.optimality_gap`: `0.0`
  - *(Not: Karar destek uç noktalarında `/v1/decision/*` model optimumluğu `impact.optimality_after: "PROVEN_MODEL_OPTIMUM"` olarak raporlanırken, temel `/v1/solve` uç noktasında kanıt statüsü `metadata.proven_optimality_status: "PROVEN_OPTIMAL"` sözleşmesiyle döner).*

---

### Adım 2: Etkileşimli Gantt Çizelgesini İnceleme
Web arayüzünde oluşan `#result` alanındaki Gantt çizelgesini görsel ve tablosal olarak denetleyin:
1. **Makine Çubukları:** Her makine satırında atanan işlerin başlangıç ve bitiş sürelerinin çakışmadığını doğrulayın (`.gantt-block`).
2. **Planlı Bakım Pencereleri:** Bakım aralıklarının (`.gantt-maintenance`) gri/çizgili desenle belirginleştiğini ve bu aralıklara hiçbir işin yerleşmediğini teyit edin.
3. **Hazırlık (Setup) Süreleri:** Aile geçişlerinde sarı/turuncu hazırlık bloklarının (`.gantt-setup`) doğru sürede araya girdiğini inceleyin.
4. **Geciken İş Vurgusu:** Teslim tarihini aşan siparişlerin kırmızı uyarı rozeti (`.gantt-tardy`) ile işaretlendiğini görün.
5. **Kullanım Tablosu (`#gantt-utilization-table`):** Tablonun erişilebilir biçimde makine bazında toplam çalışma süresini ve doluluk oranını (% util) doğru yansıttığını teyit edin.

---

### Adım 3: What-If Senaryolarını Deneme ve Baseline Dokunulmazlığı
Etkileşimli What-If panelinde operatörün karşılaşabileceği senaryoları simüle edin:
1. **Makine Devre Dışı Bırakma (`machine_unavailable`):**
   - Senaryo A üzerinde CNC_02 tezgahını arıza simülasyonu ile devreden çıkarın (`{"type": "machine_unavailable", "machine": "CNC_02"}`).
   - **Matematiksel Davranış ve Amaç Değeri:**
     - CNC_02 devre dışı kaldığında 4 işin tamamı (JOB_BRACKET: 120 dk, JOB_SHAFT: 110 dk, JOB_HOUSING: 150 dk, JOB_FLANGE: 90 dk; toplam 470 dk) tek makine olan CNC_01'e atanır.
     - CNC_01 1. vardiyasında ([0, 480]) [240, 300] planlı bakımı bulunduğundan net çalışma kapasitesi 420 dakikadır.
     - Toplam 470 dk > 420 dk olduğundan, son iş (JOB_FLANGE) [480, 540] vardiya molası sonrasına (2. vardiya [540, 1020]) sarkar ve 630. dakikada biter.
     - Sonuç: Problem tek makinede **feasible** kalır, bağımsız doğrulayıcı çözümü onaylar (`status_after: "VALID"`); makespan baseline'daki 260 dk'dan 630 dk'ya yükselir (`delta: +370 dk`, `direction: "worsened"`).
2. **Plansız Bakım Ekleme (`maintenance_window`):** Belirli bir zaman aralığına acil bakım tanımlayın; işlerin bakım sonrasına ötelendiğini izleyin.
3. **Teslim Tarihini Öne Çekme (`due_date`):** Önemli bir siparişin teslim tarihini erkene çekin; çizelgeleyicinin bu işi öne alarak tardiness'ı optimize ettiğini gözlemleyin.
4. **Karşılaştırma Tablosu (`.whatif-comparison-table`):** Temel çözüm (Baseline: 260 dk) ile alternatif çözümün (Scenario: 630 dk) yan yana süre, gecikme ve maliyet farklarını gösterdiğini doğrulayın.
5. **Temel Model Dokunulmazlığı:** Alternatif senaryoyu sıfırladığınızda (`#restore-baseline`) temel çizelgenin değişmeden korunduğunu teyit edin.

---

### Adım 4: Başarısızlık ve Fail-Closed Davranışını Doğrulama
Negatif senaryoları yükleyerek sistemin güvenli savunma mekanizmalarını kontrol edin:
1. **Senaryo E (Infeasible):** Sığmayan bir iş emrinde sistemin çökmek yerine `NO_FEASIBLE_SCHEDULE` hatası verdiğini (HTTP 422) ve kullanıcıya net bilgi sunduğunu doğrulayın.
2. **Senaryo F (Döngüsel Bağımlılık):** Döngü içeren rotanın anında `ProblemValidationError: Precedence cycle detected` ile reddedildiğini (HTTP 400, `INVALID_PROBLEM`) görün.
3. **Senaryo G (Eksik Geçiş Matrisi):** Eksik setup tanımında solver'ın çalıştırılmadan girdi aşamasında durdurulduğunu doğrulayın.

---

## 4. İnsan Operatör UAT Kontrol Listesi ve Senaryo Kartları

> [!NOTE]
> **Tek Başına Operatör Protokolü:**
> Kullanıcı tek başına bir fabrika planlama mühendisi veya operatör olarak bu testleri yürütebilir. Ek insan, denetçi veya çoklu ekip katılımı gerekmez.

Aşağıdaki kontrol listesi insan operatör tarafından sahada test edilecek 8 senaryo kartını özetler (Detaylı kartlar ve kabul kriterleri için bkz. [`docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md`](reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md)):

| No | Kontrol Maddesi | Başlangıç Koşulu | Beklenen Sonuç | Operatör Durumu | Kanıt / Ekran Görüntüsü Yeri | Geri Alma (Rollback) | Onay Sahibi |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **UAT-01** | Senaryo A: 2 vardiya ve bakım takvimi | Yerel sunucu aktif; JSON/Üretim modu | Hiçbir iş bakıma çakışmaz; doğrulanmış optimal makespan 260 dk (CNC_01: 230 dk, CNC_02: 260 dk) | `NOT_RUN` | `reports/uat_evidence/uat_01_shift_maintenance.png` | Sayfa yenileme (`F5`) | İnsan Operatör |
| **UAT-02** | Senaryo B: Çok operasyonlu rota önceliği | Yerel sunucu aktif | 6 operasyonun tamamı planlanır; Kaba -> Isıl -> Taşlama sırası asla bozulmaz | `NOT_RUN` | `reports/uat_evidence/uat_02_multi_op_routing.png` | Sayfa yenileme (`F5`) | İnsan Operatör |
| **UAT-03** | Senaryo C: Asimetrik hazırlık süreleri | Yerel sunucu aktif | Aile değişimlerinde doğru setup süreleri eklenir; toplam setup süresi raporlanır | `NOT_RUN` | `reports/uat_evidence/uat_03_asymmetric_setup.png` | Sayfa yenileme (`F5`) | İnsan Operatör |
| **UAT-04** | Senaryo D: Ağırlıklı gecikme minimizasyonu | Yerel sunucu aktif | VIP işler önceliklidir; gecikme cezası minimize edilir | `NOT_RUN` | `reports/uat_evidence/uat_04_due_dates_priority.png` | Sayfa yenileme (`F5`) | İnsan Operatör |
| **UAT-05** | Senaryo E: Infeasible kısıt tepkisi | Yerel sunucu aktif | Fail-closed ret (HTTP 422); orijinal model bozulmaz | `NOT_RUN` | `reports/uat_evidence/uat_05_infeasible_fail_closed.png` | Sayfa yenileme (`F5`) | İnsan Operatör |
| **UAT-06** | Senaryo F: Döngüsel rota girdi validasyonu | Yerel sunucu aktif | HTTP 400 ve döngü düğüm tespiti raporlanır | `NOT_RUN` | `reports/uat_evidence/uat_06_precedence_cycle.png` | Sayfa yenileme (`F5`) | İnsan Operatör |
| **UAT-07** | What-If CNC_02 arıza simülasyonu | Senaryo A, API `/v1/decision/scenario` ile (web What-If paneli fixture JSON'u yükleyemez; webde örnek veride `CNC-2` kullanılır) | Kalan makinede feasible çözüm; vardiya molası ve bakım kısıtıyla makespan 630 dk (+370 dk fark) | `NOT_RUN` | `reports/uat_evidence/uat_07_whatif_cnc02_breakdown.png` | `#restore-baseline` butonu | İnsan Operatör |
| **UAT-08** | CSV Dışa Aktarım ve Formül Koruması | Çözüm tamamlanmış | UTF-8 BOM, tırnak koruması ve doğru süreler | `NOT_RUN` | `reports/uat_evidence/uat_08_csv_export_verification.png` | İndirilen dosyayı sil | İnsan Operatör |

---

## 5. Güvenli Geri Alma ve Korunan Çalışma Ağacı

> [!CAUTION]
> **Korunan Çalışma Ağacı Kuralı:**
> `/home/vest/QIT` ana çalışma ağacında asla `git checkout`, `git switch`, `git reset`, `git clean` veya `git stash` komutlarını çalıştırmayın. Dağıtım veya geri alma işlemleri yalnızca izole bir dağıtım worktree'sinde yürütülür.

1. **Web Arayüzünde Geri Alma:**
   - What-If senaryolarını test ederken temel modele dönmek için her zaman formun altındaki **"Temel Senaryoya Dön"** (`#restore-baseline`) butonunu kullanın.
2. **UAT Kanıtlarını Arşivleme:**
   - İnsan operatör testleri icra ettiğinde ekran görüntülerini `reports/uat_evidence/` dizinine kaydederek durumu `PASS` veya `FAIL` olarak güncelleyebilir.
3. **Pilot Durumu:**
   - [Issue #66](https://github.com/itopall/QIT/issues/66) pilot genel statüsü: **`CONDITIONAL`**. İnsan UAT (`NOT_RUN`) ve Issue #25 (`UNRESOLVED`) tamamlanana kadar otomatik `READY` kararı verilemez.
