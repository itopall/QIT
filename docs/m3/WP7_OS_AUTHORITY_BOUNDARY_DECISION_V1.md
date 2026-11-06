# WP7 OS yetki sınırı — karar adayı v1

**Statü:** Yalnız tasarım; uygulanmadı, onaylanmış mimari veya NORM-06 kabulü değildir. Issue #104 / PR-B, [PR-A tasarımı](WP7_DURABLE_BINDING_DESIGN_V1.md), [izlenebilirlik matrisi](WP7_SECURITY_TRACEABILITY_MATRIX.md), [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12 ve DEC-0023/24/26 ile sınırlıdır. DEC-0025 `UNVERIFIED_LOCAL_INPUT`.

## Sınır ve aktörler

Tehdit varsayımı: untrusted worker ve alt süreçleri kendi UID'sindeki kodu, dosyaları ve devraldığı FD'leri kullanabilir; sahte IPC/proof, path/PID reuse ve crash zamanlaması deneyebilir. Host root/kernel ele geçirilmesi, yanlış yapılandırılmış ayrıcalıklı servis yöneticisi ve fiziksel disk saldırısı bu adayın koruma iddiası dışındadır. Bağımsız otorite, ledger yazıcısı ve supervisor birbirinin yetkisini devralmamalıdır. Yetki denetimi yalnız uygulama içi role veya imzaya dayanamaz.

Aşağıdaki kimlikler **atanması önerilen, henüz kurulmamış** ayrı servis hesaplarıdır. `qit-auth`, `qit-ledger`, `qit-supervisor`, `qit-verifier`, `qit-worker` birbirinden ve insan oturumundan ayrı UID ve birincil GID taşır; ortak yazma GID'si yoktur. Her aktör için etkin/gerçek/kayıtlı UID/GID, supplementary groups, capabilities, `NoNewPrivs`, mount namespace kimliği ve açık FD listesi bağımsız ölçülmelidir. Read-only mount tek başına aynı UID ile açılmış yazma FD'sini veya parent-dir rename hakkını kaldırmaz.

**Matris sözlüğü:** `R` yalnız okuma, `W` yazma, `C` yalnız dar ve kimliği doğrulanmış IPC çağrısı, `—` erişim yok; tüm satırlar hedef politikadır, mevcut durum kanıtı değildir. `DB*` DB ana dosyası, WAL, SHM, parent dir ve tüm yedekleri ayrı ayrı kapsar; hiçbir alt bileşen örtük olarak muaf değildir.

| Aktör / hedef UID:GID | Mount namespace | Özel anahtar | DB / WAL / SHM | Parent dir / yedek | Otorite / ledger IPC | Cgroup control | İşlem sınırı |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Authorization signer / `qit-auth:qit-auth` | yalnız anahtar ve dar IPC mount'u | R; imza üretme | — | — | C: doğrulanmış imza isteği; ledger'a doğrudan yazma yok | — | Kapsam, süre, nonce, key state denetimi; worker'a endpoint verilmez |
| Ledger writer / `qit-ledger:qit-ledger` | yalnız ledger hacmi ve dar IPC | —; public key R | W: transaction ile | W: yalnız kontrollü ledger dizini ve yedek servisi; genel dizin yok | C: doğrulanmış claim/admission/consume; caller kimliği ve bağ kontrolü | — | DB yaratma/migration yalnız ayrı insan kapısıyla; proof imzalayamaz |
| Verifier / `qit-verifier:qit-verifier` | salt-okunur ledger görünümü | —; public key R | R, yan etkisiz `mode=ro` | R: yalnız gerekli dizin geçişi ve yetkili snapshot; yedek yazma yok | C: yalnız doğrulama sonucu; mutasyon RPC yok | R: kernel gözlemi ayrı yetkili kanaldan | Proof, şema, imza ve admission eşitliği; seal yetkisi yok |
| Supervisor / `qit-supervisor:qit-supervisor` | yalnız ilgili cgroup ve dar IPC | — | — | — | C: dar claim/admission/cleanup isteği; signer endpoint'i yok | W: yalnız atanmış alt ağaç; üst/aile kontrolü yok | Kernel kimliği, pidfd, cgroup FD ve üyelik gözlemi; yetki mintleyemez |
| Untrusted worker / `qit-worker:qit-worker` | anahtar, DB*, otorite IPC ve control mount'ları görünmez | — | — | — | —; sonuç kanalı yalnız veri, yetki komutu değil | —; kendi/üst cgroup değiştirme yok | FD mirası ve çevre sırları yok; alt süreçler aynı veya daha dar sınırda |

`DB*` erişiminde SQLite yan dosyaları ve parent dizin rename/unlink/create, symlink/hardlink ve yedek üzerinden geri yazma da denetlenir. Verifier'ın okuması WAL/SHM oluşturamaz veya journal mode değiştiremez; bu sağlanmazsa açılış hata verir. IPC peer credentials tek başına yeterli değildir: endpoint izinleri, mesaj şeması, manifest/case/execution/authorization bağı, replay engeli ve ayrı yetki kontrolü gerekir. Açık FD'ler `CLOEXEC` ve spawn allowlist ile sınırlandırılır; sızan yazılabilir FD tüm dosya modlarını boşa çıkarır. Cgroup controller delegasyonu yalnız supervisor alt ağacıyla sınırlanır; worker'a control FD/mount verilmez.

## Yetki yaşam döngüsü ve fail-closed sıra

1. İnsan yetkisi ayrı signer politikasınca kapsam, süre, tekil token/nonce ve anahtar durumu üzerinden değerlendirilir; worker imza isteği yapamaz. Özel anahtar yalnız signer alanındadır; public key doğrulayıcılara dağıtılır. Anahtar rotasyonu ve iptalinin geçmiş proof'a etkisi açık karardır.
2. Ledger writer, imzayı ve kapsamı doğruladıktan sonra `BEGIN IMMEDIATE` içinde tekil claim, `PENDING → RUNNING` ve pre-spawn `MAY_HAVE_SPAWNED` intent'ini birlikte commit eder. Commit yoksa spawn yok. Aynı tokenın ikinci kullanımı reddedilir (NORM-01/11).
3. Supervisor spawn sonrası pidfd ve starttime ile worker kimliğini; açık cgroup FD'si ve kernel gözlemiyle boot/mount/inode/nonce ile üyeliğini doğrular. Post-spawn admission ayrı atomik kayıttır. Spawn ile admission arasındaki soy belirsizliğinde `BLOCKED_UNADMITTED_CRASH`, case `RUNNING`; boş cgroup soy yokluğu kanıtı değildir (NORM-03–05).
4. Temizlik ve tek kullanımlık proof tüketimi yalnız bağımsız doğrulama ile atomik yapılabilir. PID'ye değil doğrulanmış pidfd'ye hedefli sinyal; `cgroup.kill`, `killpg` ve negatif PID yok. Sınır veya kanıt eksikse `BLOCKED_UNVERIFIED_CLEANUP`; otomatik `CRASH_ABORTED` yok (NORM-02/06–12).
5. İptal yeni claim'i derhal reddeder; devam eden intent/admission otomatik silinmez, terminal durum geriye alınmaz. Açık execution'ların iptal sonrası durdurulması ve eski imzaların doğrulanması insan kararına bağlıdır. Restart eski pidfd numarasını yeniden kullanmaz; eksik kanıt fail-closed kalır.

## Alternatif karar matrisi

| Seçenek | Güvenlik sınırı | Operasyon bedeli / artık risk | Karar |
| --- | --- | --- | --- |
| Ayrı UID + ayrı servisler, dar IPC ve kontrollü cgroup delegasyonu | POSIX kimliği + dizin/FD/IPC ayrımı ölçülebilir; signer, writer, supervisor ayrı | Servis hesapları, ACL, yedek ve restart politikası gerekir; yanlış FD veya ortak GID sınırı deler | **Önerilen karar adayı**, onay değil |
| Aynı hostta namespace/sandbox ağırlıklı ayrım | Mount görünürlüğünü ve syscall yüzeyini daraltabilir | Aynı UID, devralınmış FD, writable parent veya yanlış user namespace eşlemesi kalır; kurulum/denetim karmaşık | Tek başına NORM-06 yeterli sayılmaz; ayrı UID'ye ek katman adayı |
| Ayrı daemon/ayrı host otoritesi | Anahtarı worker hostundan ayırabilir | Kimlik doğrulamalı uzak IPC, ağ/anahtar işletimi, hata ve split-brain yönetimi artar; ledger/supervisor yerel sınırı ayrıca gerekir | Yüksek maliyetli aday; ayrı güvenlik incelemesi gerekir |

Karara bağlanmamış noktalar: gerçek UID/GID ve grup politikası; mount/IPC/FD uygulama modeli; yedek sahibi ve geri yükleme yetkisi; cgroup delegation ve kernel kimlik doğrulama yöntemi; pre-admission fork penceresi; iptal/rotasyon semantiği; restart ve manuel inceleme; SQLite read-only/WAL, trigger bütünlüğü ve migration. Bunlar [doğrulama planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md) ve [karar kapısı](WP7_PR_B_DECISION_GATE.md) olmadan kabul edilmez.
