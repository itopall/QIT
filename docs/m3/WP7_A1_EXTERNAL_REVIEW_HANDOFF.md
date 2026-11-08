# WP7 A1 — Bağımsız Dış Güvenlik Denetçisi Devir Paketi (EXTERNAL REVIEW HANDOFF)

**Belge Kimliği:** `docs/m3/WP7_A1_EXTERNAL_REVIEW_HANDOFF.md`
**Statü:** `PENDING` Harici İnceleme Devir Paketi — Yalnızca Dokümantasyon
**Harici Güvenlik İncelemesi Durumu:** `NOT_PERFORMED` (Henüz yürütülmedi)
**İnsan Operatör Onay Durumu:** `PENDING` (Onay bekliyor)
**Otorite ve Kapsam:** Bu devir paketi, QIT M3/WP7 güvenlik mimarisinin ilk resmi karar kapısı olan **A1 Karar Kapısı**'nın bağımsız, harici bir güvenlik uzmanı/denetçisi ve insan operatör tarafından incelenmesi ve karara bağlanması için hazırlanmış resmi devir ve karar dokümanıdır.
**Önemli Uyarı ve Yasal/Teknik Kısıtlar:** Bu belgenin varlığı **bağımsız denetçi onayı veya insan onayı yerine geçmez**. A1 kapısını otomatik olarak kapatmaz; A2–A5 yetkisi vermez; sistemde yetki yükseltme, kod çalıştırma, canlı L3/C6, migration veya üretim kurtarma (production recovery) izni oluşturmaz.
**Kanonik Referanslar:** [Karşıt Güvenlik İncelemesi](WP7_A1_ADVERSARIAL_REVIEW.md), [Güvenlik Bulguları Kütüğü](WP7_A1_FINDINGS_REGISTER.md), [A1 Karar Taslağı](WP7_A1_DECISION_RECORD_DRAFT.md), [A1 Mimari İncelemesi](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md), [A1–A5 Kapanış Yol Haritası](WP7_A1_TO_A5_CLOSURE_ROADMAP.md), [PR-C Karar Paketi](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md), [PR-A Tasarımı](WP7_DURABLE_BINDING_DESIGN_V1.md), [PR-A Negatif Planı](WP7_NEGATIVE_SECURITY_TEST_PLAN.md), [PR-B OS Sınırı Karar Adayı](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md), [PR-B OS Doğrulama Planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md); [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12; [DEC-0023](../../sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md), [DEC-0024](../../sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md), [DEC-0026](../../sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md).
**Hassas Veri Koruması:** `DEC-0025` yerel hassas girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş veya kopyalanmamıştır. Denetçi paketine dahil edilmez.
**Durum Kilitleri:** M3 `BLOCKED`; `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` `OPEN`; `G-M3-4B-EXEC` `NOT_RUN`; PR-A `NS-01–25` ve PR-B `OB-01–10` `NOT_RUN`; üretim kurtarma (production recovery) `BLOCKED`; canlı L3/C6 ve kalıcı şema geçişi (migration) `NOT_AUTHORIZED`; A1–A5 `PENDING`.

---

## 1. Yönetici Özeti ve Denetim Kapsamı

### 1.1 Denetimin Amacı
QIT M3/WP7 mimarisinde güvenilmeyen kodları çalıştıran işçi süreçleri (`qit-worker`) ile yetkilendirme imzalayıcısı (`qit-auth`), işlem defteri (`qit-ledger`), süreç denetçisi (`qit-supervisor`) ve bağımsız sonuç doğrulayıcısı (`qit-verifier`) arasındaki işletim sistemi düzeyindeki yetki, kimlik ve kaynak izolasyonu sınırlarının bağımsız bir güvenlik uzmanı gözüyle incelenmesidir.

### 1.2 Denetim Nesneleri (Audit Artifacts)
Dış denetçiye sunulan resmi inceleme belgeleri şunlardır:
1. `docs/m3/WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md` (Mimari Değerlendirme Raporu)
2. `docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md` (Resmi Karar Taslağı)
3. `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md` (Karşıt / Kötü Niyetli Analiz Raporu)
4. `docs/m3/WP7_A1_FINDINGS_REGISTER.md` (Tespit Edilen 13 Güvenlik Açığı ve Kanıt Boşluğu)
5. `docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md` (Aşamalı Güvenlik Kapanış Planı)
6. `docs/m3/WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md` (C-01 — C-08 Karar Seti)
7. `docs/m3/WP7_NEGATIVE_SECURITY_TEST_PLAN.md` (NS-01 — NS-25 Negatif Test Şartnamesi)
8. `docs/m3/WP7_OS_BOUNDARY_VERIFICATION_PLAN.md` (OB-01 — OB-10 OS Sınır Doğrulama Şartnamesi)

### 1.3 Kapsam Dışı Sınırlar (Out-of-Scope)
Aşağıdaki tehditler denetim ve mimari koruma kapsamı dışındadır:
- Ana makinenin Linux çekirdeğinin (kernel 0-day) ele geçirilmesi.
- Ana makinede root/ayrıcalıklı sistem yöneticisi hesaplarının doğrudan kötüye kullanılması.
- Donanımsal kurcalama, bellek dondurma (cold-boot) veya fiziksel disk hırsızlığı.
- `DEC-0025` hassas girdisi (kesinlikle denetim kapsamı dışıdır).

---

## 2. Bağımsız Güvenlik Uzmanına Yöneltilen Hedef Soru Listesi

Harici uzmanın aşağıdaki kritik sorulara analitik ve kanıta dayalı yazılı görüş bildirmesi beklenmektedir:

### 2.1 İşletim Sistemi Kimlik ve Yetki Alanı (C-01, NORM-06)
1. **Soru 1 (Ebeveyn Dizin İzolasyonu):** 5 ayrı sistem kullanıcısı (`UID/GID`) tanımı, ana makinedeki ebeveyn dizinlerin (`/var/lib/qit`, `/tmp`) yanlış yapılandırılması (umask, default POSIX ACL) durumunda dosya değiştirme (`rename`/`unlink`) saldırılarına karşı yeterli midir? Bu riski önlemek için Linux ad alanları (`private mount namespace`) zorunlu tutulmalı mıdır?
2. **Soru 2 (Linux Capabilities):** `CapabilityBoundingSet=` boşaltıldığında dahi worker sürecinin kernel IPC veya soyut Unix soketleri üzerinden diğer servislere sızma ihtimali var mıdır?

### 2.2 Kriptografik İmzalayıcı ve Anahtar İzolasyonu (C-02, NORM-01)
3. **Soru 3 (İmza Orakılı Tehlikesi):** `qit-auth` servisinin Ed25519 imzalama soketi, yalnızca `SO_PEERCRED` ile çağıran UID'sini doğrulamaktadır. Yetkisi ele geçirilmiş bir denetçi sürecinin imzalayıcıyı bir "kör imza oraklı" (signing oracle) olarak istismar etmesini önlemek için uygulama düzeyinde ek yetkilendirme belirteçleri (HMAC/challenge-response) gerekli midir?
4. **Soru 4 (Bellek İçi Anahtar Koruması):** Donanımsal HSM/TPM modülünün bulunmadığı bir ortamda, özel anahtar baytlarının takas alanına (swap) veya çekirdek çökme dökümlerine (`coredump`) sızmasını önlemek için `mlock()` ve `MADV_DONTDUMP` direktifleri yeterli bir güvence midir?
5. **Soru 5 (Anahtar İptal Gecikmesi):** Bir anahtar iptal edildiğinde (REVOKED), defter ve doğrulayıcıların önbelleklerini anında geçersiz kılacak atomik bir mekanizma olmadan replay saldırıları nasıl tamamen engellenebilir?

### 2.3 Defter Yazıcısı ve Doğrulayıcı Ayrımı (C-03, NORM-09)
6. **Soru 6 (SQLite WAL ve -shm Kırılganlığı):** SQLite WAL modunda `mode=ro` açılış yapan doğrulayıcılar `-shm` dosyasında okuma kilitleri oluşturur. `-shm` dosyasının doğrulayıcı tarafından tahrif edilmesini veya doğrulayıcının yazıcıyı kilitlemesini (`SQLITE_BUSY`) önlemek için "Ayrık Snapshot" mı yoksa "İzole Sorgu RPC Servisi" mi tercih edilmelidir?
7. **Soru 7 (Snapshot Bütünlüğü):** Canlı SQLite defterinden snapshot alınırken devam eden bir işlemin yarım kalmaması için `wal_checkpoint(TRUNCATE)` işlemi tek başına yeterli midir?

### 2.4 Cgroup v2 ve Süreç Yaşam Döngüsü (C-04, NORM-02, NORM-03)
8. **Soru 8 (cgroup.kill Yasağının Yarattığı Riskler):** NORM-02 standardı `cgroup.kill` ve `killpg` kullanımını kesinlikle yasaklamaktadır. Kötü niyetli bir worker sürecinin alt süreç çatallaması (fork-bomb) durumunda, denetçinin her sürece tek tek `pidfd_send_signal` göndermesi DoS saldırılarına yol açar mı? Acil durumlar için kontrollü cgroup imha istisnası tanınmalı mıdır?
9. **Soru 9 (Yetim Süreç ve Reparenting):** Worker'ın alt süreçleri `PID 1` tarafından evlat edinildiğinde, cgroup dizini silinmeden önce `cgroup.events` içindeki `populated=0` denetimi tüm torun süreçlerin bittiğini garanti etmek için yeterli midir?
10. **Soru 10 (pidfd TOCTOU Güvenliği):** Çekirdek `pidfd_open` sistem çağrısı, PID yeniden kullanımına (PID recycling) karşı tam bağışıklık sağlar mı?

### 2.5 IPC ve Dosya Tanıtıcı Disiplini (C-05, NORM-06)
11. **Soru 11 (Çok İş Parçacıklı Fork Sızıntısı):** Çok iş parçacıklı bir süreçte `fork` ile `exec` arasındaki yarış durumunda ayrıcalıklı FD'lerin worker'a sızmasını engellemek için `close_range(3, ~0, 0)` aksiyonları Linux çekirdeğinin hangi sürümlerinden itibaren mutlak güvenilirdir?
12. **Soru 12 (SCM_RIGHTS Filtreleme):** Yerel Unix soketleri üzerinden süreçlerin tanıtıcı devretmesini engellemek için seccomp filtresi zorunlu kılınmalı mıdır?

### 2.6 İki Evreli Başlatma ve Çökme Yönetimi (C-06, C-07, NORM-04, NORM-07)
13. **Soru 13 (Pre-Admission Çökme Kilidi):** Başlatma niyeti (`MAY_HAVE_SPAWNED`) commit edildikten hemen sonra sistem çökerse, defterin `BLOCKED_UNADMITTED_CRASH` durumuna kilitlenip insan müdahalesi beklemesi operasyonel olarak sürdürülebilir midir?
14. **Soru 14 (Temizlik Kanıtı Asimetrisi):** Süreç işletim sisteminde öldürüldükten sonra temizlik kanıtı deftere yazılırken defter çökerse, ortaya çıkan durum tutarsızlığı nasıl çözülmelidir?

### 2.7 Yeniden Başlatma, Yedek ve Geri Yükleme (C-08, NORM-10)
15. **Soru 15 (Konteynerde boot_id Sabitliği):** Docker/LXC konteynerlerinde `boot_id` ana makineyle paylaşıldığı için konteyner restart'ında değişmez. Eski PID ve yetkilerin yeniden canlandırılmasını engellemek için geçici dosya sisteminde (`/run`) saklanan bir "instance nonce" yeterli midir?
16. **Soru 16 (Geri Yüklemede Rollback Engeli):** Eski bir defter yedeğinin geri yüklenmesiyle yetkilerin yeniden oynatılmasını önlemek için kriptografik monoton sayaç tasarımı zorunlu mudur?

---

## 3. Karar Matrisinin Kritik Kabulleri ve Dayanakları

| Karar | Seçilen Tasarım Adayı | Kritik Güvenlik Kabulü | Başarısızlık Eşiği (Failure Boundary) |
| :--- | :--- | :--- | :--- |
| **C-01** | Ayrı UID + Bağımsız Servisler | POSIX hesap ayrımı ve üst dizin izinleri worker'ın defter ve anahtara erişimini engeller. | Üst dizinde yazma izni olması, ortak supplementary grup bulunması. |
| **C-02** | İzole Ed25519 İmzalayıcı | Yalnızca `qit-auth` özel anahtarı okur; soket erişimi `SO_PEERCRED` ile korunur. | Soket erişimi olan sürecin imza oraklına dönüşmesi. |
| **C-03** | Tekil Yazıcı + Ayrık Doğrulayıcı | Doğrulayıcı canlı defteri salt-okunur açar veya snapshot okur; yan etki üretmez. | `-shm` paylaşımlı belleğin tahrif edilmesi, checkpoint kilitlenmesi. |
| **C-04** | Dar Cgroup v2 + pidfd | Denetçi açık cgroup dirfd'si ile çalışır; hedefli `pidfd` sinyali süreçleri tam temizler. | Alt süreç çatallanmasıyla cgroup'tan kaçış, `cgroup.kill` yasağıyla DoS. |
| **C-05** | FD Allowlist + close_range | Spawn anında standart I/O dışındaki tüm tanıtıcılar kapatılır; `CLOEXEC` uygulanır. | Fork-exec yarışında açık tanıtıcı sızıntısı, `SCM_RIGHTS` istismarı. |
| **C-06** | İki Evreli Intent/Admission | `BEGIN IMMEDIATE` ile intent commit edilmeden spawn yapılamaz; çökmede `BLOCKED_*` kalır. | Pre-admission çökme enjeksiyonu ile sistemin kalıcı iş göremezliğe girmesi. |
| **C-07** | Fiziksel Kanıt + Tekil Tüketim | Süreç ölümü çekirdekten teyit edilir; kanıt atomik commit ile tüketilir; `max_retries=0`. | Sahte temizlik kanıtı enjeksiyonu, mükerrer kanıt sunumu. |
| **C-08** | Fail-Closed Restart + İptal | Restart eski PID'leri geçersiz kılar; `boot_id` denetlenir; migration yasaktır. | Sabit `boot_id` nedeniyle PID reuse; yedekten durum geri sarma (rollback). |

---

## 4. Doğrulama ve Kanıt Kabul Kriterleri

Harici denetçinin ve insan operatörün A1 veya sonraki aşamalarda kanıtları kabul edebilmesi için aşağıdaki ampirik standartlar aranır:

1. **Kağıt Üstü Beyan Yetersizliği:** Salt dokümantasyon, mimari şema veya kod içi yorumlar güvenlik kanıtı sayılamaz.
2. **Çekirdek Düzeyinde Doğrulama:**
   - Süreç kimlikleri için `auditd` logları ve `/proc/$PID/status` dökümleri.
   - Cgroup v2 üyelikleri için `/sys/fs/cgroup/.../cgroup.procs` ve `cgroup.events` anlık görüntüleri.
   - Dosya tanıtıcıları için `/proc/$PID/fd/` envanter karşılaştırmaları.
3. **Defter Bütünlüğü Kanıtı:**
   - Her negatif test senaryosu öncesi ve sonrası SQLite ana dosyası, `-wal` ve `-shm` dosyalarının SHA-256 hash eşitliği.
   - Ret durumlarında yeni kayıt eklenmediğinin SQL seviyesinde kanıtlanması.
4. **Negatif Test Kapsamı:** `WP7_NEGATIVE_SECURITY_TEST_PLAN.md` içindeki 25 senaryo (`NS-01–25`) ve `WP7_OS_BOUNDARY_VERIFICATION_PLAN.md` içindeki 10 senaryonun (`OB-01–10`) atılabilir sentetik ortamda bağımsız gözlemciler eşliğinde fiilen koşturulup `PASS` kanıtının sunulması.

---

## 5. A1 İnsan Operatör ve Bağımsız Denetçi Karar Formu (DRAFT / PENDING)

*Bu form insan operatör ve bağımsız güvenlik denetçisi tarafından doldurulmak üzere hazırlanmış şablondur. Onay için belirli bir yöntem dayatılmaz; ıslak/dijital imza, kriptografik onay veya resmi kayıt yöntemlerinden biriyle açık ve izlenebilir bir onay kaydı oluşturulması esastır.*

```markdown
================================================================================
                    QIT M3/WP7 — A1 GÜVENLİK KARAR FORMU
================================================================================

1. DENETÇİ VE OPERATÖR BİLGİLERİ:
   - Bağımsız Güvenlik Denetçisi Adı / Kurumu: ___________________________
   - İnceleme Tarihi: ___________________________
   - İnsan Operatör Adı: ___________________________
   - Onay / Değerlendirme Tarihi: ___________________________
   - Git Commit SHA: ___________________________

2. A1 MİMARİ KARAR SEÇENEĞİ (Yalnızca birini işaretleyiniz):
   [ ] SEÇENEK A: ACCEPTED (Şartsız Kabul — Güvenlik açığı bulunmadı)
   [ ] SEÇENEK B: ACCEPTED (Şartlı Kabul — A2/A3 önkoşulları ve ek tedbirlerle)
   [ ] SEÇENEK C: REWORK (Yeniden Çalışma — Mimari eksiklikler giderilmeli)
   [ ] SEÇENEK D: BLOCKED (Durduruldu — Temel güvenlik çelişkileri mevcut)

3. GEREKÇE VE KRİTİK GÖRÜŞLER:
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________
   ____________________________________________________________________________

4. A2 AŞAMASINA GEÇİŞ İÇİN ZORUNLU KOŞULLAR (Varsa):
   1. _________________________________________________________________________
   2. _________________________________________________________________________
   3. _________________________________________________________________________

5. AÇIK VE İZLENEBİLİR ONAY KAYDI:
   Bağımsız Güvenlik Denetçisi Onayı: ___________________________  Tarih: _________
   İnsan Operatör Onayı:               ___________________________  Tarih: _________
================================================================================
```

---

## 6. A2 Aşamasına Geçiş Önkoşulları

A1 kapısından bir sonraki aşama olan **A2: Atılabilir Sentetik Test Ortamı Kurulumu**'na geçilebilmesi için aşağıdaki önkoşulların eksiksiz sağlanması zorunludur:

1. **A1 Açık ve İzlenebilir Onay Kaydı:** Karar kaydının insan operatör ve bağımsız güvenlik denetçisi tarafından belirli bir yöntem dayatılmaksızın açık, izlenebilir resmi bir onay kaydı (imzalı form, onay kaydı veya resmi kabul beyanı) ile tamamlanmış olması (`A1 ACCEPTED`).
2. **Kritik Bulguların Mimari Mitigasyonu ve Karara Bağlanması:**
   - Mimari tasarım odaklı CRITICAL bulgular (`A1-F-001` ebeveyn dizin izolasyonu ve `A1-F-006` cgroup delegasyonu/yetim süreç) için somut mimari mitigasyon planlarının hazırlanması ve bağımsız denetçi ile insan operatör tarafından kabul edilebilir şartlara bağlanması.
   - Ampirik test yokluğunu temsil eden `A1-F-013` bulgusu için iki ayrı değerlendirme ekseni gözetilir: A1 mimari tasarım kararı açısından bu durum "kanıt eksikliği / koşullu ertelenen doğrulama" (conditional deferred verification) olarak kabul edilir ve A1 kapısını mantıksal bir döngüyle kilitlemez. Ancak nihai M3 ve NORM-06 kapanışı açısından ampirik testler tamamlanana kadar BLOCKED kalmaya devam eder; negatif testler peşinen PASS sayılamaz. (Önem dereceleri ampirik zafiyet kanıtı değil, tasarım aşamasındaki potansiyel risk değerlendirmesidir).
3. **Müstakil Görev ve Ayrı İnsan Yetkilendirmesi:** A1 ACCEPTED kararı, A2 için yalnızca zorunlu bir önkoşul sağlar; doğrudan veya otomatik geçiş hakkı vermez. A2 çalışmaları ana ağaçtan bağımsız yeni bir GitHub Issue (`[M3/WP7] A2 — Atılabilir Sentetik Test Ortamı Kurulumu`), ayrı bir insan yetkilendirmesi ve izole bir worktree (`/home/vest/QIT-worktrees/m3-wp7-a2-synthetic-env`) olmadan kesinlikle başlatılamaz.
4. **Sıfır Otomatik Yetki:** A1'in kabul edilmesi A2 ortam kurulumunu otomatik olarak tetiklemediği gibi, A3 veya A4 kodlaması için de hiçbir yetki teşkil etmez; her kapı sıralı olarak ayrı açık insan onayına ve müstakil PR sürecine tabidir.

---

## 7. A1 Karar Seçeneklerinin Operasyonel Anlamları

- **A1 ACCEPTED:** C-01 — C-08 tasarım adayları bağımsız denetçi ve insan operatör tarafından incelenmiş, mimari mitigasyon şartları ve izlenebilir onay kaydı sağlanmıştır. A1 ACCEPTED, A2 için yalnız önkoşul sağlar; A2 ayrı Issue/PR ve ayrı insan yetkilendirmesi olmadan başlatılamaz. (M3 genel kilitleri ampirik testler tamamlanana kadar açılmaz; ampirik testler peşinen PASS ilan edilemez).
- **A1 REWORK:** Karşıt incelemede tespit edilen ebeveyn dizin, imza oraklı, SQLite WAL veya cgroup kaçışı riskleri mimari dokümanlarda yeniden tasarlanmalıdır; A2 başlatılamaz.
- **A1 BLOCKED:** M3/WP7 mimarisinin varsayımları ile işletim sistemi güvenliği arasında uzlaştırılamaz çelişkiler tespit edilmiştir; araştırma hattı durdurulur ve alternatif mimariler (örneğin Seçenek 3 veya tam sanallaştırma) değerlendirilir.
