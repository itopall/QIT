# QIT Solver MVP — Üretim Çizelgeleme Operatör Kullanıcı Kabul Testi (UAT) Kılavuzu

Bu belge, QIT Solver MVP paralel makine çizelgeleme modülünün (`parallel_machine_scheduling`) pilot fabrika ortamında operatörler ve planlama mühendisleri tarafından adım adım doğrulanabilmesi için hazırlanmış **Kullanıcı Kabul Testi (UAT - User Acceptance Testing)** kılavuzudur.

> [!IMPORTANT]
> **Sentetik Veri ve UAT Durum Beyanı:**
> - Bu kılavuzdaki tüm test senaryoları deterministik ve **sentetik** (`SYNTHETIC_ANONYMIZED`) olarak hazırlanmıştır; hiçbir canlı fabrika veya müşteri verisi içermez.
> - Sistem herhangi bir ERP sistemine otomatik yazma yapmaz; otomatik iş emri dispatch yetkisi yoktur.
> - **İnsan Operatör UAT Durumu: `NOT_RUN`**. Bu kılavuz, insan operatörler ve fabrika planlamacıları tarafından sahada uygulanacak denetlenebilir ve eyleme dönüştürülebilir kontrol listesini tanımlar.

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

1. **Senaryo A (`mfg_scenario_a_shift_maintenance.json`):** Vardiya takvimi ve planlı önleyici bakım (2 vardiya, 240-300 dk bakım).
2. **Senaryo B (`mfg_scenario_b_multi_op_routing.json`):** Alternatif makineler ve 3 operasyonlu rota (Kaba Freze -> Isıl İşlem -> Taşlama).
3. **Senaryo C (`mfg_scenario_c_asymmetric_setup.json`):** Asimetrik hazırlık süreleri (Alüminyum, Çelik, Titanyum geçişleri) ve ilk setup.
4. **Senaryo D (`mfg_scenario_d_due_dates_priority.json`):** Müşteri teslim tarihleri ve VIP/Acil öncelik ağırlıkları (`min_weighted_tardiness`).
5. **Senaryo E (`mfg_scenario_e_infeasible_tight_horizon.json`):** Dar horizon ve bakım nedeniyle çözümsüzlük (Negatif / Infeasible).
6. **Senaryo F (`mfg_scenario_f_invalid_precedence_cycle.json`):** Döngüsel rota hatası (Negatif / Fail-closed).
7. **Senaryo G (`mfg_scenario_g_invalid_setup_transition.json`):** Eksik hazırlık geçiş matrisi (Negatif / Fail-closed).

---

## 3. Adım Adım Operatör UAT Uygulama Adımları

### Adım 1: Senaryoyu API / Web Üzerinden Yükleme ve Çözme
- **Yöntem A (Web Arayüzü):** Web arayüzünde "Üretim Planı Oluştur" veya "Gelişmiş Model" sekmesine geçin. JSON içeriğini yapıştırın veya form alanlarını doldurun. "Problemi Doğrula" ve ardından "Çöz" butonuna basın.
- **Yöntem B (API / CLI):**
  ```bash
  curl -X POST http://127.0.0.1:8000/v1/solve \
    -H "Content-Type: application/json" \
    -d "{\"problem\": $(cat fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json), \"solver\": \"cp_sat\"}"
  ```
- **Beklenen Sonuç:**
  - `validation_status`: `"VALID"`
  - `solver_status`: `"OPTIMAL"`
  - `proven_optimality_status`: `"PROVEN_MODEL_OPTIMUM"`

---

### Adım 2: Etkileşimli Gantt Çizelgesini İnceleme
Web arayüzünde oluşan Gantt çizelgesini görsel ve tablosal olarak denetleyin:
1. **Makine Çubukları:** Her makine satırında atanan işlerin başlangıç ve bitiş sürelerinin çakışmadığını doğrulayın (`.gantt-block`).
2. **Planlı Bakım Pencereleri:** Bakım aralıklarının (`.gantt-maintenance`) gri/çizgili desenle belirginleştiğini ve bu aralıklara hiçbir işin yerleşmediğini teyit edin.
3. **Hazırlık (Setup) Süreleri:** Aile geçişlerinde sarı/turuncu hazırlık bloklarının (`.gantt-setup`) doğru sürede araya girdiğini inceleyin.
4. **Geciken İş Vurgusu:** Teslim tarihini aşan siparişlerin kırmızı uyarı rozeti (`.gantt-tardy`) ile işaretlendiğini görün.
5. **Kullanım Tablosu (`#gantt-utilization-table`):** Tablonun erişilebilir biçimde makine bazında toplam çalışma süresini ve doluluk oranını (% util) doğru yansıttığını teyit edin.

---

### Adım 3: What-If Senaryolarını Deneme ve Baseline Dokunulmazlığı
Etkileşimli What-If panelinde operatörün karşılaşabileceği senaryoları simüle edin:
1. **Makine Devre Dışı Bırakma (`machine_unavailable`):** Bir CNC tezgahını arıza nedeniyle devreden çıkarın. Kalan makinelerin işleri üstlendiğini ve makespan artışını görün.
2. **Plansız Bakım Ekleme (`maintenance_window`):** Belirli bir zaman aralığına acil bakım tanımlayın; işlerin bakım sonrasına ötelendiğini izleyin.
3. **Teslim Tarihini Öne Çekme (`due_date`):** Önemli bir siparişin teslim tarihini erkene çekin; çizelgeleyicinin bu işi öne alarak tardiness'ı optimize ettiğini gözlemleyin.
4. **Karşılaştırma Tablosu:** Temel çözüm (Baseline) ile alternatif çözümün yan yana maliyet, süre ve gecikme farklarını gösterdiğini doğrulayın.
5. **Temel Model Dokunulmazlığı:** Alternatif senaryoyu sıfırladığınızda temel çizelgenin değişmeden korunduğunu teyit edin.

---

### Adım 4: Başarısızlık ve Fail-Closed Davranışını Doğrulama
Negatif senaryoları yükleyerek sistemin güvenli savunma mekanizmalarını kontrol edin:
1. **Senaryo E (Infeasible):** Sığmayan bir iş emrinde sistemin çökmek yerine `NO_FEASIBLE_SCHEDULE` hatası verdiğini ve kullanıcıya net bilgi sunduğunu doğrulayın.
2. **Senaryo F (Döngüsel Bağımlılık):** Döngü içeren rotanın anında `ProblemValidationError: Precedence cycle detected` ile reddedildiğini (HTTP 400) görün.
3. **Senaryo G (Eksik Geçiş Matrisi):** Eksik setup tanımında solver'ın çalıştırılmadan girdi aşamasında durdurulduğunu doğrulayın.

---

## 4. İnsan Operatör UAT Kontrol Listesi (Checklist)

Aşağıdaki kontrol listesi insan operatör tarafından sahada test edilecek maddeleri içerir:

| No | Kontrol Maddesi | Test Tipi | Beklenen Sonuç | Operatör Durumu |
| :--- | :--- | :--- | :--- | :--- |
| **UAT-01** | Senaryo A: 2 vardiya ve bakım takvimi | Görsel / Tablo | Hiçbir iş bakıma çakışmaz; makespan 260 dk | `NOT_RUN` |
| **UAT-02** | Senaryo B: Çok operasyonlu rota önceliği | Mantıksal | Kaba -> Isıl -> Taşlama sırası asla bozulmaz | `NOT_RUN` |
| **UAT-03** | Senaryo C: Asimetrik hazırlık süreleri | Tablosal | Aile değişimlerinde doğru setup süreleri eklenir | `NOT_RUN` |
| **UAT-04** | Senaryo D: Ağırlıklı gecikme minimizasyonu | Sayısal | VIP işler önceliklidir; gecikme cezası minimize edilir | `NOT_RUN` |
| **UAT-05** | Senaryo E: Infeasible kısıt tepkisi | Hata İzolasyonu | Fail-closed ret; orijinal model bozulmaz | `NOT_RUN` |
| **UAT-06** | Senaryo F: Döngüsel rota girdi validasyonu | Güvenlik | HTTP 400 ve döngü düğüm tespiti raporlanır | `NOT_RUN` |
| **UAT-07** | What-If karşılaştırma tablosu | Kullanıcı Deneyimi | Temel ve alternatif farkları açıkça kıyaslanır | `NOT_RUN` |
| **UAT-08** | CSV Dışa Aktarım ve Formül Koruması | Veri Bütünlüğü | UTF-8 BOM, tırnak koruması ve doğru süreler | `NOT_RUN` |

---

## 5. Kaydedilecek Kanıtlar ve Raporlama Şablonu

İnsan operatör testi tamamladığında aşağıdaki kanıtları arşivlemelidir:
1. **Gantt Ekran Görüntüleri:** Her senaryonun tarayıcıdaki Gantt ve kullanım tablosu ekran görüntüsü.
2. **API Yanıt Kayıtları (`.json`):** `/v1/solve` ve `/v1/decision/scenario` uçlarından dönen JSON yükleri.
3. **CSV Dışa Aktarım Dosyaları (`.csv`):** İndirilen çizelge CSV dosyalarının açılıp kontrol edilmesi.
4. **Sunucu Logları:** Uvicorn terminal çıktısındaki işlem süreleri ve HTTP yanıt kodları (200, 400, 500 vb.).
