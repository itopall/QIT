# WP7 A1 — Güvenlik Mimarisi Karar Kaydı Taslağı (DRAFT)

**Belge Kimliği:** `docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md`
**Statü:** `PENDING` Karar Taslağı — Onaylanmamış / İnceleme Aşamasında
**Otorite ve Kapsam:** Bu belge, QIT M3/WP7 güvenlik mimarisinin ilk resmi karar kapısı olan **A1 Karar Kapısı** için hazırlanmış karar taslağıdır.
**Önemli Uyarı:** Bu metin **insan operatörün ve bağımsız güvenlik denetçisinin açık onayına sunulmak üzere hazırlanmış bir taslaktır**; kesinlikle **onaylanmış bir karar gibi sunulamaz veya yorumlanamaz**. Bu belgenin varlığı veya depoya kabulü işletim sistemi değişikliği, test yürütme, yazılım uygulaması veya üretim izni teşkil etmez.
**Kanonik Referanslar:** [PR-A Tasarımı](WP7_DURABLE_BINDING_DESIGN_V1.md), [PR-A Negatif Planı](WP7_NEGATIVE_SECURITY_TEST_PLAN.md), [İzlenebilirlik Matrisi](WP7_SECURITY_TRACEABILITY_MATRIX.md), [PR-B OS Sınırı Karar Adayı](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md), [PR-B OS Doğrulama Planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md), [PR-B Karar Kapısı](WP7_PR_B_DECISION_GATE.md), [PR-C Karar Paketi](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md), [PR-C Sentetik Test Hazırlığı](WP7_PR_C_SYNTHETIC_TEST_READINESS.md), [PR-C Yetkilendirme Kontrol Listesi](WP7_PR_C_AUTHORIZATION_CHECKLIST.md), [A1 Mimari İncelemesi](WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md); [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12; [DEC-0023](../../sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md), [DEC-0024](../../sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md), [DEC-0026](../../sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md).
**Hassas Veri Koruması:** `DEC-0025` yerel hassas girdisi `UNVERIFIED_LOCAL_INPUT` statüsündedir; açılmamış, okunmamış, hashlenmemiş veya kopyalanmamıştır.
**Durum Kilidi:** M3 `BLOCKED`; `GAP-C5.2-01`, `NORM-06`, `GAP-01/B1` `OPEN`; `G-M3-4B-EXEC` `NOT_RUN`; PR-A `NS-01–25` ve PR-B `OB-01–10` `NOT_RUN`; üretim kurtarma (production recovery) `BLOCKED`; canlı L3/C6 ve kalıcı şema geçişi (migration) `NOT_AUTHORIZED`; A1–A5 `PENDING`. Bu belgenin depoya alınması hiçbir kapıyı kapatmaz.

---

## 1. Karar Bağlamı ve Problem Tanımı

QIT M3 araştırma hattında, paralel iş çizelgeleme iş yüklerini yürüten ve dışarıdan iletilen algoritmaları çalıştıran worker süreçleri güvenilmeyen aktörler olarak tanımlanmıştır. `Security Addendum` kapsamında tanımlanan NORM-01 ile NORM-12 standartları, özellikle de işletim sistemi düzeyinde yetki ayrımını şart koşan **NORM-06**, sistemin güvenliğinin salt uygulama içi soyutlamalara bırakılamayacağını hükme bağlamıştır.

A1 kararının amacı; yetkilendirme imzalayıcısı, defter yazıcısı, süreç denetçisi, bağımsız doğrulayıcı ve güvenilmeyen işçi bileşenleri arasındaki işletim sistemi düzeyindeki yetki ve izolasyon sınırını netleştirmektir.

---

## 2. Mimari Seçeneklerin Karşılaştırmalı Karar Matrisi

Güvenlik mimarisi için üç ana alternatif değerlendirilmiştir:
1. **Seçenek 1 (Aday A): Ayrı UID + Bağımsız Sistem Servisleri (Önerilen Karar Adayı)**
   Her aktörün bağımsız bir POSIX servis hesabı ve birincil grubu olarak çalışması; kısıtlı cgroup v2 alt ağaç delegasyonu ve yerel Unix soketleri üzerinden kontrollü iletişim.
2. **Seçenek 2 (Aday B): Aynı UID Altında Namespace ve Sandbox Ağırlıklı Ayrım**
   Aktörlerin tek bir kullanıcı kimliği altında çalışması; izolasyonun Linux mount/user/PID ad alanları (namespaces) ve seccomp/bpf filtreleri ile sağlanmaya çalışılması.
3. **Seçenek 3 (Aday C): Ayrı Daemon ve Uzak/Ayrı Ana Makine Otoritesi**
   İmzalayıcı ve defter bileşenlerinin worker'ın çalıştığı fiziksel makineden tamamen ayrı bir sunucuda veya yalıtılmış ağ daemon'ı olarak konuşlandırılması; iletişimin mTLS/ağ RPC ile yürütülmesi.

| Değerlendirme Boyutu | Seçenek 1: Ayrı UID + Servisler (Aday A) | Seçenek 2: Aynı UID + Namespace (Aday B) | Seçenek 3: Ayrı Host / Daemon (Aday C) |
| :--- | :--- | :--- | :--- |
| **Güvenlik ve İzolasyon Sınırı** | **Çok Katmanlı:** POSIX kimlik ayrımı + cgroup v2 + dosya izinleri + systemd servis sınırları. NORM-06 ile tasarımsal olarak uyumlu aday. | **Yetersiz Güvence:** Aynı UID altında dosya sahipliği, açık FD mirası ve parent-dir erişimi güvenilir biçimde sınırlandırılamaz; mevcut tehdit modelinde güvencesi yetersizdir. | **Fiziksel / Ağ Sınırı:** Ağ seviyesinde anahtar ayrımı sağlar; ancak yerel worker denetimi için yine yerel OS sınırına ihtiyaç duyar. |
| **Saldırı Yüzeyi** | Kısıtlı yerel Unix domain soketleri (`SO_PEERCRED`), dosya ACL'leri, hedefli `pidfd`. Ağ dinleme portu yoktur. | Geniş yerel saldırı yüzeyi; aynı UID'ye ait bellek erişimi (`/proc`), sinyal gönderme ve paylaşımlı geçici alanlar. | Ağ saldırı yüzeyi: TCP yığını, TLS yapılandırması, uzak RPC arayüzü, DNS ve hizmet engelleme (DoS) tehditleri. |
| **Operasyonel Karmaşıklık** | **Orta:** 5 sistem kullanıcısı ve systemd birimleri. Yerel dağıtım için yönetilebilir ve hafif. | **Düşük / Aldatıcı:** Kullanıcı yönetimi az görünür; ancak kullanıcı ad alanları (user namespaces) çekirdek riskleri barındırır. | **Çok Yüksek:** Ayrık sunucu yönetimi, ağ sertifikasyonu, yedekleme senkronizasyonu ve split-brain senaryoları. |
| **Arıza Modları ve Gözlem** | Deterministik çekirdek logları (auditd, journalctl, cgroup event); fail-closed kilitlenme noktaları açıkça ölçülebilir. | Karmaşık çekirdek ad alanı etkileşimleri; zafiyet tespitinde gözlemlenebilirlik ve kanıt toplama belirsiz. | Ağ gecikmesi, bağlantı kopması, asenkron zaman uyumsuzlukları ve dağıtık işlem kilitlenmeleri. |
| **NORM Standartlarına Uyum** | **TERCİH EDİLEN ADAY (DOĞRULANMAMIŞ):** NORM-01–12 hedefleriyle uyumlu aday; ancak NORM-06 halen OPEN ve OS testleri NOT_RUN durumundadır. | **YETERSİZ GÜVENCE (REJECTED):** Mevcut tehdit modeli ve güvence yetersizliği nedeniyle NORM-06 gereksinimlerini karşılamaz. | **KISMİ:** Anahtar güvenliğini destekleyebilir; ancak yerel süreç denetiminde (NORM-02–05) Seçenek 1 benzeri yerel OS sınırlarına bağımlıdır. |

---

## 3. Tercih Edilen Aday ve Gerekçesi

**Önerilen Karar Adayı:** **Seçenek 1 (Ayrı UID + Bağımsız Sistem Servisleri) — Tercih Edilen Doğrulanmamış Aday**

### Gerekçe:
1. **Deterministik POSIX Ayrımı:** `qit-auth`, `qit-ledger`, `qit-supervisor`, `qit-verifier` ve `qit-worker` kullanıcıları arasında işletim sistemi düzeyinde açık yetki sınırları çizer. Ortak yazma gruplarının bulunmaması, worker'ın defter dosyalarına veya özel anahtara doğrudan erişimini işletim sistemi düzeyinde sınırlandırmayı hedefler; ancak bu sınırların geçerliliği henüz ampirik OS testleriyle kanıtlanmamıştır (NORM-06 OPEN, OS testleri NOT_RUN).
2. **Fail-Closed İlkelerine Uyum:** Süreç yaşam döngüsü iki evreli intent/admission yapısına ve hedefli `pidfd` sinyallemesine dayanır. Toplu sinyal yasağı (`cgroup.kill` yasağı) tasarımsal olarak işletilebilir.
3. **QIT Mimarisi ile Ölçülü Uyumluluk:** Yerel ve hafif çalışan QIT Solver MVP ve M3 araştırma platformunun sanal bellek tavanı ve yerellik kısıtlarını aşırı ağ yükü getirmeden karşılar.

---

## 4. Uygulanabilir Minimum Güvenlik Sınırı (Baseline Specification)

Seçenek 1'in uygulanabilmesi için sağlanması gereken minimum normatif sınırlar şunlardır:

1. **Hesap ve İzin İzolasyonu:**
   - 5 bağımsız sistem kullanıcısı ve birincil grubu: `qit-auth:qit-auth`, `qit-ledger:qit-ledger`, `qit-supervisor:qit-supervisor`, `qit-verifier:qit-verifier`, `qit-worker:qit-worker`.
   - Hiçbir kullanıcının bir diğerinin birincil grubuna ikincil üye (supplementary member) yapılmaması.
   - Dosya sistemi izinleri:
     - Özel anahtar dosyası: `0400` (`qit-auth:qit-auth`).
     - Defter ana dizini ve yedekleri: `0700` (`qit-ledger:qit-ledger`).
     - Defter dosyaları (`.db`, `-wal`, `-shm`): `0600` (`qit-ledger:qit-ledger`).
     - Doğrulayıcı görünümü: Salt-okunur bind-mount, snapshot kopyası veya ayrık doğrulama RPC/sorgu arayüzü (`0400`). SQLite WAL/SHM için `immutable=1` canlı/değişen ledger'a genel bir çözüm değildir; yalnızca doğrulanmış değişmez snapshot kopyaları üzerinde değerlendirilebilir. `mode=ro` da tek başına yan etkisizlik kanıtı değildir. Verifier'a ayrı snapshot yaklaşımı ile doğrulama RPC yaklaşımının tutarlılık ve trust sınırları dikkate alınmalıdır.
     - Worker çalışma dizini: İzole geçici dizin (`0700`, `qit-worker:qit-worker`).
2. **Süreç ve Ayrıcalık Kısıtları:**
   - Tüm servislerde `NoNewPrivs=true`.
   - Çekirdek yeteneklerinin (capabilities) düşürülmesi (`CapabilityBoundingSet=` boş veya minimal).
   - `/proc` gizliliği: `hidepid=2` veya `protect_proc`.
3. **Tanıtıcı (FD) ve Süreç Çatallama Disiplini:**
   - Tanıtıcı kapatma (`close_range(3, ~0, 0)` vb.) körlemesine tüm spawn yollarına uygulanacak genel bir reçete değildir; yalnızca gerekli FD allowlist'i koruyan, doğru spawn aşamasında (fork-exec arası veya posix_spawn dosya aksiyonlarında) çalışan ve sentetik testlerle kanıtlanan kontrollü yöntem olarak uygulanır.
   - `CLOEXEC` bayrağı tek başına fork'ta FD sızıntısını önlemediğinden, spawn anında allowlist dışındaki tüm tanıtıcıların kapatıldığı sentetik testlerle doğrulanmalıdır.
   - IPC uç noktalarında salt `SO_PEERCRED` ile yetinilmeyip; tek kullanımlık nonce, yeniden oynatma (replay) engeli ve işlem yetkilendirme (authorization) kapsamı ayrı ayrı denetlenmelidir.
4. **Cgroup v2 Denetim ve Sinyalleme (Uygulama Öncesi Koşullar ve Kanıt Hedefleri):**
   - **Uygulama Öncesi Koşul:** `qit-supervisor` kullanıcısına yetkilendirilmiş izole delegasyon alt ağacı tahsisi; worker'a hiçbir cgroup denetim dosyasının gösterilmemesi; sinyallerin yalnızca doğrulanmış `pidfd` üzerinden gönderilmesi (`killpg` ve `cgroup.kill` kesin yasağı).
   - **Kanıt Hedefi:** Cgroup v2 üyelik gözlemi, alt süreç kaçışı yokluğu ve hedefli `pidfd_send_signal` disiplini sentetik negatif testlerde (OB-07, OB-10, NS-05–07) ampirik olarak kanıtlanmalıdır.
5. **Veritabanı ve İşlem Atomikliği (Uygulama Öncesi Koşullar ve Kanıt Hedefleri):**
   - **Uygulama Öncesi Koşul:** İki evreli başlatma (`BEGIN IMMEDIATE`): yetki talebi, durum geçişi (`PENDING → RUNNING`) ve başlatma niyeti (`MAY_HAVE_SPAWNED`) tek işlemde kilitlenir. `PRAGMA synchronous = FULL` veya `EXTRA` yapılandırması hedeflenir. Temizlik kanıtı üretimi, tekil tüketim (`proof_id`, `proof_nonce`) ve terminal durum geçişi tek işlemde commit edilir; `max_retries=0`.
   - **Kanıt Hedefi:** Çökme ve elektrik kesintisi simülasyonları altında SQLite WAL bütünlüğü, işlem atomikliği ve fail-closed kilitlenme davranışları sentetik testlerde ampirik olarak kanıtlanmalıdır.

---

## 5. Alternatiflerin Reddedilme Gerekçeleri

### 5.1 Seçenek 2 (Namespace Ağırlıklı Aynı UID) Neden Reddedildi?
- **Mevcut Tehdit Modeli ve Güvence Yetersizliği:** Güvenlik Addendumu NORM-06 maddesi, aktörlerin işletim sistemi kimliklerinin ayrılmasını şart koşar. Aynı UID altında çalışan aktörlerin dizin, dosya ve süreç seviyesinde birbirlerinin kaynaklarını tahrif etmesine karşı güvenilir çok katmanlı savunma ve yetki ayrımı güvencesi sağlanamaz.
- **FD ve Parent-Dir Kırılganlığı:** Tek kullanıcı altında çalışıldığında, üst dizin hakları veya açık tanıtıcılar mount namespace sınırlarını aşarak dosya silme veya değiştirme riski barındırır.
- **Konteyner ve Çekirdek Karmaşıklığı:** Rootless kullanıcı ad alanları (user namespaces) Linux çekirdeğinde ek bir saldırı yüzeyi oluşturur ve deterministik güvenlik güvencelerini zayıflatır.

### 5.2 Seçenek 3 (Ayrı Daemon / Host Otoritesi) Neden Tercih Edilmedi?
- **Aşırı Operasyonel Yük:** Yerel bir hesaplama çekirdeği için bağımsız sunucu altyapısı, ağ yönetimi, mTLS sertifika dağıtımı ve ağ arıza yönetimi orantısız bir operasyonel yük getirir.
- **Yerel Sınırı Çözmemesi:** Defter ve anahtar uzak bir sunucuya taşınsa dahi, worker'ın yerel makinedeki cgroup sınırları, FD sızıntıları ve sinyalleme disiplini için yine Seçenek 1'deki yerel işletim sistemi kontrollerine ihtiyaç vardır.
- **Dağıtık Kilit Riskleri:** Ağ kopmalarında veya gecikmelerde atomik `BEGIN IMMEDIATE` semantiğinin dağıtık mutabakat protokollerine (örneğin Raft/Paxos) evrilmesi gerekir; bu durum projenin mevcut fazının kapsamı dışındadır.

---

## 6. Açık Koşullar, Önkoşullar ve Aşamalı Kapı Bağımlılıkları

Bu karar kaydı taslağının onaylanması tek başına sistemin hayata geçirilmesi anlamına gelmez. Uygulanmamış OS sınırlarının gerçek negatif testleri A4 kodlamasından önce PASS sayılamaz. Bu bağımlılık döngüsü şu aşamalı kapılarla çözülür:

1. **A1 Kapısı (Mimari Güvenlik Kararı):** Harici bir güvenlik denetçisi ve insan operatör tarafından bu karar taslağının, tehdit modelinin ve risk analizinin açık ve izlenebilir olarak incelenmesi.
2. **A2 Kapısı (Atılabilir Sentetik Ortam ve Fixture Readiness):** Üretim veya ana geliştirme ortamına dokunulmaksızın, tamamen atılabilir (disposable) sentetik bir test hostunda sahte anahtarlar, geçici hesaplar, test harness'ı ve fixture hazırlığının tamamlanması.
3. **A3 Kapısı (Önkoşul ve Baseline Kontrol Koşuları):** Uygulanmamış OS sınırlarının gerçek testleri bu aşamada `NOT_RUN / BLOCKED` olarak sınıflanır; test enjeksiyon araçları, harness doğrulaması ve mevcut kontrol testleri çalıştırılır.
4. **A4 Kapısı (Yetkilendirilmiş Uygulama ve Bağımsız Yeniden Koşu):** A3 test hazırlığı ve güvenlik denetçisi onayından sonra yetkilendirilmiş sentetik implementasyon ve sertleştirme kodlanır. Ardından tüm `PR-A NS-01–25` ve `PR-B OB-01–10` negatif test bataryası bağımsız denetçiler eşliğinde A4 regresyon koşusu olarak fiilen yürütülür ve tam PASS kanıtı bu aşamada toplanır.
5. **A5 Kapısı (Üretim Kurtarma ve Kalıcı Geçiş):** Üretim ortamında kurtarma veya kalıcı şema geçişi yapılması tamamen bağımsız ve en son aşamadaki ayrı bir insan onayına tabidir.

Her kapı (A1–A5) için bağımsız insan onayı şartı kesin olarak korunur.

---

## 7. Rollback ve Fail-Closed Kuralları

Herhangi bir arıza, beklenmeyen durum veya güvenlik ihlali tespit edildiğinde sistem aşağıdaki fail-closed durumlarına kilitlenir:

1. **Eksik veya Hatalı Kabul (Admission Failure):**
   - Niyet commit edilmiş ancak süreç çatallanamamış veya kabul doğrulaması yapılamamışsa: Durum `RUNNING` olarak korunur, alt durum `BLOCKED_UNADMITTED_CRASH` olarak kilitlenir. Asla otomatik tamamlama yapılmaz.
2. **Eksik veya Doğrulanamayan Temizlik (Cleanup Failure):**
   - Süreç sonlandırılmış ancak cgroup'un boşaldığı (`populated=0`, boş `cgroup.procs`) veya silindiği fiziksel olarak kanıtlanamamışsa: Durum `RUNNING` olarak kalır, alt durum `BLOCKED_UNVERIFIED_CLEANUP` olarak mühürlenir. Otomatik `CRASH_ABORTED` işletilmez.
3. **Şema veya Veritabanı Uyuşmazlığı:**
   - Tetikleyicilerde, indekslerde veya tablolarda yetkisiz bir değişiklik tespit edilirse: Sistem `IncompatibleSchemaError` üreterek açılışı durdurur; asla otomatik onarım (auto-repair) veya izinsiz DDL çalıştırmaz.
4. **Anahtar veya İmza Uyuşmazlığı:**
   - Kapsam, süre, yetki kimliği veya kriptografik imza doğrulaması başarısız olursa: Talep derhal reddedilir (`EPERM`), hiçbir durum değişikliği yapılmaz, sayaçlar artırılmaz.

---

## 8. Onay ve Denetim Durumu

| Onay Makamı | Görev / İnceleme Alanı | Tarih | Karar / Durum |
| :--- | :--- | :--- | :--- |
| **İnsan Operatör** | Nihai mimari yetkilendirme ve politika onayı (açık ve izlenebilir onay) | — | ☐ `PENDING` (Onaylanmadı) |
| **Bağımsız Güvenlik Denetçisi** | Tehdit matrisi, işletim sistemi sınırları ve saldırı vektörleri incelemesi | — | ☐ `PENDING` (İncelenmedi) |
| **ChatGPT (Koordinatör Ajan)** | Mimari kapsam ve kanonik dokümantasyon incelemesi | — | ☐ `PENDING` (İncelenmedi) |

**Kapanış Beyanı:** Bu karar metni bir öneri ve inceleme taslağıdır. İnsan operatörün açık ve izlenebilir onayı olmadan hiçbir maddesi yürürlüğe girmiş sayılamaz (onay yöntemi ayrıca belirlenebilir).
