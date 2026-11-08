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

### 2.3 A3: Negatif Güvenlik Önkoşul ve Baseline Kontrol Koşuları (Negative Verification Baseline & Fixture Runs)

- **Tanım ve Kapsam:** `PR-A WP7_NEGATIVE_SECURITY_TEST_PLAN.md` (NS-01–25) ve `PR-B WP7_OS_BOUNDARY_VERIFICATION_PLAN.md` (OB-01–10) belgelerinde tanımlanan toplam 35 özgül negatif güvenlik test senaryosunun test mantığının, harness doğrulamalarının ve baseline kontrollerinin atılabilir ortamda yürütülmesi.
- **A3/A4 Döngü Çözümü:** Henüz uygulanmamış OS sınırlarının ve korumalarının gerçek negatif testleri A4 uygulamasından önce PASS sayılamaz; aksi takdirde henüz var olmayan bir sınırın koruduğu iddia edilmiş olur. Bu nedenle A3 aşamasında uygulanmamış sınırlar için testler `NOT_RUN / BLOCKED` olarak sınıflanır; harness hazırlığı, test araçları ve mevcut kontrol zafiyetleri belgelenir. Tam PASS koşulu A4 aşamasındaki bağımsız yeniden koşu ve regresyon testlerine bırakılır.
- **Gerekli Önkoşullar:** A2 atılabilir test ortamının, harness ve fixture altyapısının kurulduğunun belgelenmesi (`A2 ACCEPTED`).
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A3 — Sentetik NS-01–25 ve OB-01–10 Negatif Güvenlik Önkoşul ve Baseline Koşuları`) ve izole test dalı.
- **Aşama Ayrımı (Harness Hazırlığı, Baseline ve Regresyon Bağımlılığı):**
  - **Faz A3.1 (Harness ve Fixture Hazırlığı - Fixture Readiness):** Test enjeksiyon araçlarının, mock süreçlerin ve arıza simülatörlerinin atılabilir ortamda fixture yönetimini doğru işlettiğinin kanıtlanması.
  - **Faz A3.2 (Önkoşul ve Baseline Kontrol Koşuları):** Uygulanmamış işletim sistemi kontrollerinin baseline tespiti; açık kapıların ve henüz kodlanmamış sınırların `NOT_RUN / BLOCKED` olarak sınıflandırılması.
  - **Faz A3.3 (A4 Sonrası Bağımsız Yeniden Koşu / Regresyon):** A4 sentetik implementasyonu tamamlandıktan sonra 35 negatif test senaryosunun tamamının bağımsız gözlemciler eşliğinde fiilen koşulması ve %100 PASS kanıtının bu aşamada üretilmesi.
- **Beklenen Kanıt Paketi:**
  - Test harness doğrulaması ve fixture hazırlık raporu (`reports/m3_wp7_fixture_readiness.json`).
  - Uygulanmamış sınırlar için baseline durum matrisi (`NOT_RUN / BLOCKED` gerekçeleriyle).
  - Linux `auditd` logları ve test enjektörü doğrulama çıktıları.
- **Başarısızlık ve Durdurma Kuralı:** Test harness'ının kendisinde arıza, sahte PASS üretme riski veya atılabilir ortam sınırlarının ihlali durumunda süreç durdurulur (`FAIL` / `BLOCKED`); harness doğrulanmadan A4'e geçilemez.
- **Mevcut Durum:** ☐ `PENDING` (Önkoşul testleri `NOT_RUN / BLOCKED`).

---

### 2.4 A4: Yetkilendirilmiş Sentetik Uygulama, Güçlendirme ve Yeniden Koşu (Authorized Implementation, Hardening & Re-run)

- **Tanım ve Kapsam:** A1 mimari kararı ve A3 baseline/harness bulguları doğrultusunda, QIT M3/WP7 çekirdeğinde gerekli sentetik yetki ve izolasyon kodlamasının yapılması; servis birimlerinin, defter yöneticisinin ve denetçi sürecinin uygulanması; ardından A3 negatif test bataryasının regresyon koşusu olarak bağımsız gözetim altında yeniden koşturulması.
- **Gerekli Önkoşullar:** A1, A2 ve A3 aşamalarının tamamlanması; A3 harness/baseline raporunun bağımsız denetçi ve insan operatör tarafından onaylanması (`A3 ACCEPTED`).
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A4 — Yetkilendirilmiş Güvenlik Mimarisi Uygulaması, Sertleştirme ve A3 Negatif Test Regresyonu`) ve PR.
- **Kapsam İçi Bileşenler:**
  - Defter iki evreli intent/admission mekanizmasının kodlanması (`qit_solver/ledger/`); `BEGIN IMMEDIATE` ve `PRAGMA synchronous = FULL` (veya EXTRA) tasarımı ve çökme kanıtları.
  - Doğrulayıcı için güvenli salt-okunur snapshot veya bağımsız doğrulama RPC sınırlarının uygulanması (canlı defter üzerinde `immutable=1` genel çözüm değildir; `mode=ro` tek başına yan etkisizlik kanıtı değildir).
  - Hedefli `pidfd` ve cgroup v2 denetçi katmanının uygulanması (`qit_supervisor/`); cgroup üyelik gözlemi ve toplu sinyal yasağı kanıtları.
  - Tanıtıcı kapatma (FD allowlist korumalı `close_range` ve spawn disiplini; fork'ta `CLOEXEC` tek başına yeterli sayılmaz) ve IPC uç noktalarında `SO_PEERCRED` ile birlikte tek kullanımlık nonce, replay koruması ve yetkilendirme kapsam (authorization scope) denetiminin entegrasyonu.
  - Fail-closed durum yöneticisinin (`BLOCKED_UNADMITTED_CRASH`, `BLOCKED_UNVERIFIED_CLEANUP`) kodlanması.
  - **A3 Negatif Testlerinin Bağımsız Yeniden Koşusu:** NS-01–25 ve OB-01–10 testlerinin tamamının A4 kodu üzerinde fiilen koşturularak sıfır yan etki ve %100 PASS kanıtının toplanması.
- **Beklenen Kanıt Paketi:**
  - Temiz `git diff --check` çıktısı ve servis manifestleri.
  - A3 negatif güvenlik testlerinin bağımsız gözlemciler tarafından imzalanmış nihai PASS kanıt raporu (`reports/m3_wp7_negative_security_evidence.json`).
  - Başlangıç ve bitiş anlık görüntüleri (dosya hash'leri, cgroup süreç dökümleri, auditd logları).
- **Başarısızlık ve Durdurma Kuralı:** Tek bir yetkisiz dosya yazımı, özel anahtar sızıntısı, miras kalan yazılabilir FD, geniş cgroup kontrolü, toplu sinyal veya eksik admission durumunda otomatik mühürleme tespit edilirse test **FAIL** olur; PR merge edilemez ve A5 açılamaz.
- **Mevcut Durum:** ☐ `PENDING` (Uygulama yetkilendirilmedi; kod değişikliği yasaktır).

---

### 2.5 A5: Üretim Kurtarma ve Kalıcı Geçiş Kararı (Production Recovery & Migration Decision)

- **Tanım ve Kapsam:** Güvenlik mimarisinin nihai üretim ortamına konuşlandırılması; kalıcı veritabanı şema geçişinin (persistent migration) yetkilendirilmesi; askıda kalan üretim durumlarının kurtarılması ve `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` kapılarının resmen kapatılması.
- **Gerekli Önkoşullar:** A1, A2, A3 ve A4 aşamalarının tamamlanmış ve ana dala merge edilmiş olması; A4 negatif test kanıtlarının bağımsız güvenlik denetçisi tarafından onaylanması; üretim yedekleme ve felaket kurtarma testlerinin tamamlanması.
- **İş Takibi:** Ayrı bir GitHub Issue (`[M3/WP7] A5 — Üretim Kurtarma, Kalıcı Şema Geçişi ve Güvenlik Kapanış Kararı`) ve insan operatör onay süreci.
- **Özel Kısıtlar:**
  - NORM-07 ve NORM-12 gereğince, üretimde otomatik çökme mühürlemesi (automatic sealing) kesinlikle yasaktır; her kurtarma açık operatör onayıyla yürütülür.
  - `DEC-0025` hassas yerel girdisi bağımsız yetkili karar sahibi tarafından ayrı olarak doğrulanmalıdır.
- **Beklenen Kanıt Paketi:**
  - Üretim şema geçişi geri alma (rollback) test raporu.
  - Bağımsız dış güvenlik denetçisi nihai onay sertifikası.
  - İnsan operatörün açık ve izlenebilir kapanış onayı (onay yöntemi ayrıca belirlenebilir).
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
| A2: Atılabilir Sentetik Ortam (5 UID/GID, Cgroup v2, Harness Readiness)  |
| [Status: PENDING] -> Ayrı Issue/PR, Yalıtılmış Test Altyapısı            |
+--------------------------------------------------------------------------+
                                    |
                                    v (A2 ACCEPTED)
+--------------------------------------------------------------------------+
| A3: Önkoşul ve Baseline Koşuları (Uygulanmamış Sınırlar NOT_RUN/BLOCKED)  |
| [Status: PENDING] -> Harness Doğrulaması + Baseline Fixture Raporu       |
+--------------------------------------------------------------------------+
                                    |
                                    v (A3 ACCEPTED - Harness/Baseline Hazır)
+--------------------------------------------------------------------------+
| A4: Yetkilendirilmiş Uygulama + A3 Yeniden Koşusu (Fiili PASS Kanıtı)    |
| [Status: PENDING] -> Kodlama + 35 Negatif Test Regresyonu (0 Yan Etki)   |
+--------------------------------------------------------------------------+
                                    |
                                    v (A4 ACCEPTED - Kod Merge & Bağımsız PASS)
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
| **A3** | Baseline ve Harness Kontrolleri | `WP7_NEGATIVE_SECURITY_TEST_PLAN.md`<br>`WP7_OS_BOUNDARY_VERIFICATION_PLAN.md` | Bağımsız Gözlemci + Dış Denetçi | ☐ `PENDING` (Uygulanmamış testler `NOT_RUN / BLOCKED`) |
| **A4** | Yetkilendirilmiş Uygulama & Yeniden Koşu | PR-C Kod Değişiklik Paketi + A3 Kanıt Raporu | İnsan Operatör (PR İnceleme) | ☐ `PENDING` |
| **A5** | Üretim Kurtarma & Geçiş | Üretim Kapanış Paketi | Dış Denetçi + İnsan Operatör | ☐ `PENDING` (Kurtarma `BLOCKED`) |

**Kapanış Beyanı:** Bu yol haritası M3/WP7 güvenlik sürecinin kanonik ilerleme rehberidir. Aşamalara riayet edilmeden atılan her adım geçersiz ve hükümsüzdür.
