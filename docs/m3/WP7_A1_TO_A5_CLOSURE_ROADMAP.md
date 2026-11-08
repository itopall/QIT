# WP7 A1 — A5 Güvenlik Kapanış Yol Haritası (CLOSURE ROADMAP)

**Belge Kimliği:** `docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md`
**Statü:** `PENDING` Yol Haritası Taslağı — Normatif Süreç Planı
**Otorite ve Kapsam:** Bu belge, QIT M3/WP7 güvenlik hedeflerinin, işletim sistemi yetki sınırlarının ve Security Addendum (NORM-01–12) normlarının sistematik, kanıta dayalı ve aşamalı olarak kapatılmasını yöneten **A1–A5 Kapanış Yol Haritası**dır.
**Önemli Uyarı:** Bu yol haritası bir süreç ve bağımlılık planıdır; **A1'den A5'e kadar hiçbir kapıyı peşinen açmaz, otomatik onay türetmez** ve bağımsız denetçi ya da insan operatör yetkisi yerine geçmez. Her aşama ayrı bir GitHub Issue/PR ve bağımsız insan onayı gerektirir.
**Kanonik Referanslar:** [PR-A Tasarımı](WP7_DURABLE_BINDING_DESIGN_V1.md), [PR-A Negatif Planı](WP7_NEGATIVE_SECURITY_TEST_PLAN.md), [İzlenebilirlik Matrisi](WP7_SECURITY_TRACEABILITY_MATRIX.md), [PR-B OS Sınırı Karar Adayı](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md), [PR-B OS Doğrulama Planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md), [PR-B Karar Kapısı](WP7_PR_B_DECISION_GATE.md), [PR-C Karar Paketi](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md), [PR-C Sentetik Test Hazırlığı](WP7_PR_C_SYNTHETIC_TEST_READINESS.md), [PR-C Yetkilendirme Kontrol Listesi](WP7_PR_C_AUTHORIZATION_CHECKLIST.md), [A1 Mimari İncelemesi](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md), [A1 Karar Kaydı Taslağı](WP7_A1_DECISION_RECORD_DRAFT.md); [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12; [DEC-0023](../../sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md), [DEC-0024](../../sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md), [DEC-0026](../../sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md).
**Hassas Veri Koruması:** `DEC-0025` yerel hassas girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş veya kopyalanmamıştır.
**Durum Kilidi:** M3 `BLOCKED`; `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` `OPEN`; `G-M3-4B-EXEC` `NOT_RUN`; PR-A `NS-01–25` ve PR-B `OB-01–10` `NOT_RUN`; üretim kurtarma (production recovery) `BLOCKED`; canlı L3/C6 ve kalıcı şema geçişi (migration) `NOT_AUTHORIZED`; A1–A5 `PENDING`. Bu belgenin depoya alınması hiçbir kapıyı kapatmaz.

---

## 1. Genel İlkeler ve Katı Güvenlik Kuralları

M3/WP7 güvenlik mimarisinin kapanış süreci beş sıralı aşamadan (A1–A5) oluşur. Bu aşamalar aşağıdaki tavizsiz kurallara tabidir:

1. **Katı Sıralı Bağımlılık (Strict Sequential Gating):** Hiçbir aşama kendisinden önceki aşama resmen tamamlanıp doğrulanmadan başlatılamaz ($A1 \rightarrow A2 \rightarrow A3 \rightarrow A4 \rightarrow A5$). Aşama atlama veya paralel yetkilendirme kesinlikle yasaktır.
2. **Otomatik Yetki Türetme Yasağı (No Implicit / Auto-Authorization):** Bir aşamanın (örneğin A1 incelemesinin) tamamlanması veya ilgili PR'ın merge edilmesi, bir sonraki aşama (örneğin A2 ortam kurulumu veya A4 kodlama) için doğrudan veya dolaylı izin teşkil etmez.
3. **Tekil Görev ve PR İzolasyonu:** Her kapı bağımsız bir GitHub Issue ile takip edilir; değişiklikler izole bir worktree ve branch üzerinde hazırlanır; insan operatörün açık onayı (`ACCEPT`) olmadan hiçbir PR ana dala (`main`) merge edilemez. Ajanlar tarafından otomatik merge (`gh pr merge`, `--auto-merge`) çalıştırılması yasaktır.
4. **Hattı Durdur Kuralı (Stop-the-Line):** Herhangi bir aşamada beklenmeyen bir zafiyet, yan etki, sızıntı veya test başarısızlığı tespit edildiğinde tüm süreç derhal durdurulur (`FAIL` / `BLOCKED`); kök neden analizi yapılmadan ilerlenemez.
5. **Sentetik / Gerçek Ayrımı:** A1–A4 aşamalarında gerçek üretim veritabanı, gerçek yetkilendirme anahtarları, hassas `DEC-0025` girdisi veya QPU ortamı kesinlikle kullanılamaz. Tüm testler atılabilir (disposable) sentetik ortamlarda yürütülür.

---

## 2. Aşamalı Kapanış Planı (A1 — A5)

### 2.1 A1: Mimari Güvenlik Kararı ve Karar Kaydı (Architectural Decision & Security Review)

- **Tanım ve Kapsam:** PR-C Karar Paketi'nde tanımlanan C-01 ile C-08 arasındaki sekiz mimari kararın, alternatiflerin (ayrı UID + servisler / namespace / ayrı host-daemon) ve Security Addendum (NORM-01–12) uyumunun değerlendirilmesi.
- **Gerekli Önkoşullar:** PR-A (#103), PR-B (#105) ve hazırlık PR'ının (#107) main dalına merge edilmiş kanonik dokümantasyonu.
- **İş Takibi:** GitHub Issue #108 ve ilgili dokümantasyon PR'ı.
- **Yetkilendirme Eşiği:**
  1. ChatGPT tarafından mimari kapsam ve kanonik dokümantasyon incelemesi.
  2. Bağımsız güvenlik denetçisi tarafından OS yetki ve tehdit matrisi değerlendirmesi.
  3. İnsan operatörün `WP7_A1_DECISION_RECORD_DRAFT.md` belgesini resmi olarak onaylaması (`A1 ACCEPTED`).
- **Beklenen Kanıt Paketi:**
  - `docs/m3/WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md` (Analitik inceleme).
  - `docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md` (Karar kaydı).
  - `docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md` (Bu yol haritası).
  - Bağımsız denetçi yazılı görüşü ve insan operatör onay kaydı.
- **Başarısızlık ve Durdurma Kuralı:** İncelemede çözülemeyen bir mimari açık veya NORM ihlali bulunursa karar `REWORK` statüsüne alınır; mimari revize edilmeden A2'ye geçilemez.
- **Mevcut Durum:** ☐ `PENDING` (İnceleme aşamasında; onaylanmadı).

---

### 2.2 A2: Atılabilir Sentetik Ortam Kurulumu (Disposable Synthetic Environment Setup)

- **Tanım ve Kapsam:** Üretim ve ana geliştirme sisteminden tamamen yalıtılmış, test bitiminde yok edilebilir (ephemeral/disposable) bir sanal makine veya izole test ortamının hazırlanması.
- **Gerekli Önkoşullar:** A1 mimari kararının insan operatör ve bağımsız denetçi tarafından resmen kabul edilmiş (`ACCEPTED`) olması.
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A2 — Atılabilir Sentetik Test Ortamı Kurulumu ve Harness Hazırlığı`) ve izole worktree/dal.
- **Kapsam İçi Bileşenler:**
  - 5 ayrı sistem servis hesabının (`qit-auth`, `qit-ledger`, `qit-supervisor`, `qit-verifier`, `qit-worker`) geçici olarak oluşturulması.
  - Cgroup v2 delegasyon alt ağacının ve izinlerinin yapılandırılması.
  - Teste özel, sentetik Ed25519 anahtar çiftinin ve sentetik SQLite veritabanının üretilmesi.
  - Test gözetim harness'ının (başlangıç/bitiş anlık görüntü kaydedici, audit log toplayıcı, kernel sinyal sayacı) kurulması.
- **Beklenen Kanıt Paketi:**
  - Ortam kurulum betikleri ve yapılandırma manifestleri.
  - Hesap UID/GID ve grup matrisi dökümü.
  - Mount namespace ve cgroup v2 delegasyon doğrulama raporu.
  - Sentetik ortam doğrulama anlık görüntüsü (snapshot).
- **Başarısızlık ve Durdurma Kuralı:** Hesap ayrımı, cgroup v2 yetkisi veya yalıtılmış dizin izinleri sağlanamazsa ortam `BLOCKED` ilan edilir; eksiklikler giderilmeden test fazına geçilemez.
- **Mevcut Durum:** ☐ `PENDING` (Önkoşul A1 henüz tamamlanmadı; başlatılamaz).

---

### 2.3 A3: Sentetik Negatif Güvenlik Testleri (Synthetic Negative Verification Runs)

- **Tanım ve Kapsam:** `PR-A WP7_NEGATIVE_SECURITY_TEST_PLAN.md` (NS-01–25) ve `PR-B WP7_OS_BOUNDARY_VERIFICATION_PLAN.md` (OB-01–10) belgelerinde tanımlanan toplam 35 özgül negatif güvenlik testinin bağımsız gözetim altında fiilen koşturulması.
- **Gerekli Önkoşullar:** A2 atılabilir test ortamının eksiksiz kurulduğunun ve doğrulandığının belgelenmesi (`A2 ACCEPTED`).
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A3 — Sentetik NS-01–25 ve OB-01–10 Negatif Güvenlik Koşuları`) ve izole test dalı.
- **Aşama Ayrımı (Harness Hazırlığı ve Uygulama Bağımlılığı):**
  - **Faz A3.1 (Uygulama Öncesi Harness Doğrulaması):** Kodlama öncesinde, test enjeksiyon araçlarının, mock worker süreçlerinin ve arıza simülatörlerinin atılabilir ortamda test mantığını doğru işlettiğinin kanıtlanması.
  - **Faz A3.2 (Fiili Negatif Test Koşuları):** 35 test senaryosunun her biri için taze (fresh) fixture oluşturularak saldırıların enjekte edilmesi; fail-closed yanıtların ve sıfır yan etkinin ölçülmesi.
  - **Faz A3.3 (Uygulama Sonrası Regresyon Doğrulaması):** A4 aşamasında yazılan gerçek kodun, bu test bataryasından hiçbir gerileme (regression) olmadan geçtiğinin nihai teyidi.
- **Beklenen Kanıt Paketi:**
  - Her bir test vakası için bağımsız gözlemci tarafından imzalanmış başlangıç ve bitiş anlık görüntüleri (dosya hash'leri, dizin girdileri, WAL/SHM durumu).
  - Linux `auditd` logları, cgroup süreç dökümleri ve çekirdek sinyal sayaçları.
  - `reports/m3_wp7_negative_security_evidence.json` kanıt dosyası.
- **Başarısızlık ve Durdurma Kuralı:** Tek bir yetkisiz dosya yazımı, özel anahtar sızıntısı, miras kalan yazılabilir FD, geniş cgroup kontrolü, toplu sinyal veya eksik admission durumunda otomatik mühürleme tespit edilirse test **FAIL** olur; tüm süreç durdurulur ve A4 kapısı açılamaz.
- **Mevcut Durum:** ☐ `PENDING` (Testler `NOT_RUN`).

---

### 2.4 A4: Yetkilendirilmiş Uygulama ve Güçlendirme (Authorized Implementation & Hardening)

- **Tanım ve Kapsam:** A1 mimari kararı ve A3 ampirik test bulguları doğrultusunda, QIT M3/WP7 üretim çekirdeğinde gerekli kod değişikliklerinin yapılması; servis birimlerinin, defter yöneticisinin ve denetçi sürecinin kodlanması.
- **Gerekli Önkoşullar:** A1, A2 ve A3 aşamalarının eksiksiz tamamlanması; A3 test raporunun bağımsız güvenlik denetçisi ve insan operatör tarafından onaylanması (`A3 ACCEPTED`).
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A4 — Yetkilendirilmiş Güvenlik Mimarisi Uygulaması ve Sertleştirme`) ve PR.
- **Kapsam İçi Bileşenler:**
  - Defter iki evreli intent/admission mekanizmasının kodlanması (`qit_solver/ledger/`).
  - Hedefli `pidfd` ve cgroup v2 denetçi katmanının uygulanması (`qit_supervisor/`).
  - Tanıtıcı kapatma (`close_range`) ve IPC uç nokta kimlik doğrulamasının entegrasyonu.
  - Fail-closed durum yöneticisinin (`BLOCKED_UNADMITTED_CRASH`, `BLOCKED_UNVERIFIED_CLEANUP`) kodlanması.
  - Birim, entegrasyon ve A3.3 regresyon testlerinin başarıyla geçmesi.
- **Beklenen Kanıt Paketi:**
  - Temiz `git diff --check` çıktısı.
  - Statik kod analizi ve güvenlik tarama raporları.
  - Tam test paketi regresyon kanıtları (%100 geçiş).
- **Başarısızlık ve Durdurma Kuralı:** Herhangi bir test başarısızlığı, bellek sınırı aşımı veya NORM uyumsuzluğunda PR reddedilir; kod ana dala alınamaz.
- **Mevcut Durum:** ☐ `PENDING` (Uygulama yetkilendirilmedi; kod değişikliği yasaktır).

---

### 2.5 A5: Üretim Kurtarma ve Kalıcı Geçiş Kararı (Production Recovery & Migration Decision)

- **Tanım ve Kapsam:** Güvenlik mimarisinin nihai üretim ortamına konuşlandırılması; kalıcı veritabanı şema geçişinin (persistent migration) yetkilendirilmesi; askıda kalan üretim durumlarının kurtarılması ve `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` kapılarının resmen kapatılması.
- **Gerekli Önkoşullar:** A1, A2, A3 ve A4 aşamalarının tamamlanmış ve ana dala merge edilmiş olması; üretim yedekleme ve felaket kurtarma testlerinin tamamlanması; bağımsız güvenlik denetçisinin nihai kapanış onay raporu.
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A5 — Üretim Kurtarma, Kalıcı Şema Geçişi ve Güvenlik Kapanış Kararı`) ve insan operatör imza protokolü.
- **Özel Kısıtlar:**
  - NORM-07 ve NORM-12 gereğince, üretimde otomatik çökme mühürlemesi (automatic sealing) kesinlikle yasaktır; her kurtarma açık operatör onayıyla yürütülür.
  - `DEC-0025` hassas yerel girdisi bağımsız yetkili karar sahibi tarafından ayrı olarak doğrulanmalıdır.
- **Beklenen Kanıt Paketi:**
  - Üretim şema geçişi geri alma (rollback) test raporu.
  - Bağımsız dış güvenlik denetçisi nihai onay sertifikası.
  - İnsan operatörün ıslak veya doğrulanmış dijital kapanış imzası.
- **Başarısızlık ve Durdurma Kuralı:** En ufak bir operasyonel veya güvenlik belirsizliğinde üretim kurtarma `BLOCKED` kalır; kalıcı migration `NOT_AUTHORIZED` olarak muhafaza edilir.
- **Mevcut Durum:** ☐ `PENDING` (Kurtarma `BLOCKED`, migration `NOT_AUTHORIZED`).

---

## 3. Bağımlılık Zinciri ve Karar Akışı

```
+--------------------------------------------------------------------------+
| A1: Mimari Güvenlik Kararı (C-01 - C-08, Alternatifler, Karar Taslağı)   |
| [Status: PENDING] -> ChatGPT İncelemesi + Dış Denetçi + İnsan Onayı      |
+--------------------------------------------------------------------------+
                                    |
                                    v (A1 ACCEPTED)
+--------------------------------------------------------------------------+
| A2: Atılabilir Sentetik Ortam (5 UID/GID, Cgroup v2, Sahte DB/Anahtar)   |
| [Status: PENDING] -> Ayrı Issue/PR, Yalıtılmış Test Altyapısı            |
+--------------------------------------------------------------------------+
                                    |
                                    v (A2 ACCEPTED)
+--------------------------------------------------------------------------+
| A3: Negatif Güvenlik Testleri (NS-01-25 & OB-01-10 Fiili Koşuları)       |
| [Status: PENDING] -> 35 Vaka, 0 Yan Etki, Bağımsız Kanıt Snapshot        |
+--------------------------------------------------------------------------+
                                    |
                                    v (A3 ACCEPTED - Sıfır Zafiyet Kanıtı)
+--------------------------------------------------------------------------+
| A4: Yetkilendirilmiş Uygulama (Kodlama, Service Units, Fail-Closed Core) |
| [Status: PENDING] -> Ayrı Issue/PR, Regresyon Testleri                   |
+--------------------------------------------------------------------------+
                                    |
                                    v (A4 ACCEPTED - Kod Merge)
+--------------------------------------------------------------------------+
| A5: Üretim Kurtarma ve Kalıcı Geçiş (Production Recovery & Migration)    |
| [Status: PENDING] -> GAP-C5.2-01 / NORM-06 / GAP-01/B1 Nihai Kapanışı   |
+--------------------------------------------------------------------------+
```

---

## 4. Kırmızı Çizgiler ve Asla Yapılmayacaklar

1. **Doğrudan Koda Geçmeme:** A1, A2 ve A3 tamamlanmadan QIT deposundaki hiçbir üretim kodunda (`qit_solver/`) değişiklik yapılamaz.
2. **Korumalı Ağaca Dokunmama:** Ana geliştirme ağacı (`/home/vest/QIT`) üzerinde yapılandırma, ortam veya yetki değişikliği yapılamaz; her aşama izole worktree'de yürütülür.
3. **Hassas Verileri Açmama:** `DEC-0025` yerel dosyası, bütçe veritabanları veya gerçek kimlik doğrulama belirteçleri hiçbir koşulda okunamaz, hashlenemez, test ortamına taşınamaz.
4. **Yapay Zekânın Kendini Onaylamaması:** Ne Antigravity ne ChatGPT ne de Codex kendi hazırladığı mimari tasarımı onaylayamaz veya A1–A5 kapılarını kapatamaz. Karar yetkisi münhasıran insan operatöre ve bağımsız dış güvenlik denetçisine aittir.

---

## 5. Özet İzleme Tablosu

| Kapı | Konu | İlgili Belgeler | Gerekli Onay | Durum |
| :--- | :--- | :--- | :--- | :--- |
| **A1** | Mimari Güvenlik Kararı | `WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md`<br>`WP7_A1_DECISION_RECORD_DRAFT.md` | Dış Denetçi + İnsan Operatör | ☐ `PENDING` |
| **A2** | Atılabilir Sentetik Ortam | `WP7_PR_C_SYNTHETIC_TEST_READINESS.md`<br>A2 Kurulum Raporu | İnsan Operatör | ☐ `PENDING` |
| **A3** | NS-01–25 / OB-01–10 Koşuları | `WP7_NEGATIVE_SECURITY_TEST_PLAN.md`<br>`WP7_OS_BOUNDARY_VERIFICATION_PLAN.md` | Bağımsız Gözlemci + Dış Denetçi | ☐ `PENDING` (Testler `NOT_RUN`) |
| **A4** | Yetkilendirilmiş Uygulama | PR-C Kod Değişiklik Paketi | İnsan Operatör (PR İnceleme) | ☐ `PENDING` |
| **A5** | Üretim Kurtarma & Geçiş | Üretim Kapanış Paketi | Dış Denetçi + İnsan Operatör | ☐ `PENDING` (Kurtarma `BLOCKED`) |

**Kapanış Beyanı:** Bu yol haritası M3/WP7 güvenlik sürecinin kanonik ilerleme rehberidir. Aşamalara riayet edilmeden atılan her adım geçersiz ve hükümsüzdür.
