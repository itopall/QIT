# Aşama 1A gerçek Ubuntu salt okunur kanıt planı (#248)

**Durum:** `PLAN_ONLY / NO_REAL_READ / NO_REAL_RUN / MOCK_ONLY_HISTORY / REAL_OS_UNVERIFIED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / STAGE1A_NOT_PASSED / HARD_KILL_CLEANUP_UNVERIFIED / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO / SEPARATE_HUMAN_APPROVAL_REQUIRED`.

Bu belge, gelecekte ayrı ve açık insan onayıyla yapılabilecek **tek** pasif host incelemesinin kanıt sözleşmesidir. Komut dizisi, canlı erişim yetkisi veya Aşama 1A geçiş kararı değildir. `docs/stage1a_ubuntu_fake_probe.md` ve `docs/stage1a_readonly_observation.md` içindeki 13 kayıt in-memory fake'tir. `/synthetic/home/uid-...` ve `org.freedesktop.systemd1:user@...` yalnız sentetik subject dizeleridir. Önceki tek gerçek transient servis denemesinde stop `rc=0` ve liderin sonlanması raporlandı; erken GC/unload sonrasında `cgroup.events populated=0` doğrudan okunamadı. Sonuç `CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED` olarak kalır. GC zamanlamasının veya olası `NoSuchUnit` yarışının kök nedeni kanıtlanmış değildir; eldeki kayıtlar bunları açıklamak için yeterli değildir. Önceki gerçek-run izni tüketilmiştir.

## Kanıt kaydı ve 13 kaynak eşlemesi

Her gelecekteki kayıt hedef hostun kimliği (gizli yayımlanan salt karşılaştırılabilir kimlik), UID, operation ID, unit adı, kaynak arayüzü/yolu, ham sonuç veya hata sınıfı, monotonic başlangıç/bitiş zamanı, UTC kayıt zamanı, gözlemci kimliği ve redaction notu taşımalıdır. Aynı operation ID/UID/unit ve onayda belirlenen en çok 5 saniyelik tutarlı örnekleme penceresi gerekir. Önce ve sonra değişebilen alanlar için iki ayrı zaman damgası korunur; bir kaynağın eski değeri diğerinin yeni değeriyle birleştirilmez. Kanıt dosyası kaynağı ve bütünlüğü kaydedilmeden `trusted` denmez. Aşağıdaki kaynaklar **ölçülmedi**; tabloda yalnız talep edilecek veri ve hata kararı vardır.

| Fake kayıt | Gelecekteki gerçek salt okunur veri ve güvenilir kaynak | Kimlik/izin ve hata sınırı |
| --- | --- | --- |
| `identity` | Hedef oturumun etkin UID'si; seçilmiş operation ID ve unit adının onay kaydıyla karşılaştırması. | UID 0, farklı UID/operation/unit veya kimliği doğrulanamayan oturum: `ABORT`. |
| `manager` | Aynı UID'nin systemd `user@<uid>.service` yöneticisinin gerçek çalışma durumu ve manager kimliği; user manager sorgusu. | Manager yok, erişilemiyor veya farklı UID: `ABORT`; yalnız `running` yeterli değil. |
| `bus` | `/run/user/<uid>/bus` soketinin türü/sahipliği ve aynı kullanıcı bus'ına erişim; gerçek bağlantı ancak onayda ayrıca belirtilirse. | Socket varlığı bus owner kanıtı değil. UID/owner uyuşmazlığı, permission, EOF, timeout: `ABORT`. |
| `cgroup` | cgroup v2 mount kimliği; kök `cgroup.controllers` ve ayrı olarak hedef `user@<uid>.service` alt ağacındaki `cgroup.controllers`/`cgroup.subtree_control`; canonical path ve symlink denetimi. | `memory` ve `pids` hem kökte görünmeli hem hedef delegasyonda kanıtlanmalı. Root görünürlüğü delegasyon yerine geçmez; eksik/kaçan yol: `ABORT`. |
| `ledger` | `pwd` üzerinden UID'nin gerçek canonical home'u; yalnız buradan türeyen `~/.local/state/qit/stage1a-once`; root/marker ve yol bileşenlerinin sahiplik, mod, symlink ve bütünlüğü ile claim durumunun ayrı salt okunur incelemesi. | Sentetik HOME kullanılmaz. Root/marker eksikliği veya güvenilmezliği `ABORT`; sağlıklı root altında henüz oluşturulmamış `UNCLAIMED` claim yalnız prelaunch gözlemidir. İlk deneme geçmişi kanıtlanamıyorsa `NOT_READY_FOR_LIVE`; kayıp/bozuk, önceden `CLAIMED` veya stale claim `ABORT`. Hiçbiri global claim uygulamaz. |
| `target` | Hedef unit için user manager `LoadState` ve tam `Id`; aynı manager'dan taze sorgu. | `not-found` ve ad eşleşmesi gerekir; `loaded`, `error`, `NoSuchUnit` yarışı veya belirsiz yanıt: `ABORT`. |
| `inventory` | `qit-stage1a-` ad alanında eksiksiz user-unit envanteri, sorgu penceresi ve tamamlanma işareti. | Çakışan unit, kısmi liste, sayfalama/GC yarışı veya güvenilemeyen boş liste: `ABORT`. |
| `profile` | Depodaki değişmez `Stage1AResourceProfile` alanlarının onay taslağıyla statik birebir karşılaştırması; canlı unit limitleri ölçülmüş sayılmaz. | Yanlış alan/değer veya farklı commit: `ABORT`. Olumlu karşılaştırma `CONTRACT_ONLY_NOT_MEASURED`. |
| `observers` | D-Bus gözlem, cgroup.events açık FD, metrik/leader-proc okuma ve StopUnit gözlem sözleşmelerinin statik API/erişim hazırlığı. Salt okunur aşamada StopUnit **çağrılmaz**. | API/erişim hazırlığı `READ_ONLY` ile sınırlıdır; canlı servis ve transient leaf olmadan iki kanalın uçtan uca readiness'ı kanıtlanamaz. Kimlik/pencere çelişkisi veya statik hazırlık eksikliği `ABORT`. |
| `systemd_binding` | Gerçek user manager'ın bus nesnesi/owner'ı ile `user@<uid>.service` ilişkisinin aynı sorgu bağlamında doğrulanması. | Sentetik `user@...` dizesi tek başına kanıt değil; owner değişimi/yeniden başlama: `ABORT`. |
| `dbus_binding` | Aynı UID user bus'ındaki `org.freedesktop.systemd1` için gerçek benzersiz owner ve manager nesnesi; bağlantı onayı varsa salt okunur D-Bus sorgusu. | Fake subject gerçek unique owner değildir; owner kaybı/değişimi veya bus UID uyuşmazlığı: `ABORT`. |
| `cgroup_binding` | Manager kimliğine karşılık gelen canonical kullanıcı cgroup alt ağacı; dosya kimliği, mount ve symlink denetimi. Hedef transient leaf bu aşamada **yoktur**. | Sentetik yol gerçek path kanıtı değil; farklı subtree veya path kaybı: `ABORT`. |
| `ledger_binding` | Aynı UID'nin `pwd` canonical home'undan türeyen sabit ledger root/marker ile varsa claim kimliğinin kaynağıyla eşleştirilmesi. | `/synthetic/...` reddedilir; root/marker kimlik değişimi, kayıp/bozuk veya önceden kullanılmış claim `ABORT`. Henüz oluşturulmamış claim tek deneme hakkını kanıtlamaz. |

## Karar ve hata matrisi

| Kanıt sınıfı | Koşul | Karar |
| --- | --- | --- |
| Fake kayıtlar olumlu | Yalnız mock sözleşmesi; gerçek OS verisi yok | `CONTRACT_ONLY_NOT_MEASURED / REAL_OS_UNVERIFIED / NO_SLOT_RELEASE` |
| Gerçek salt okunur kayıtlar tutarlı | 13 kaynak ve kimlik/zaman/provenance çapraz denetimi tamam | Yalnız `READ_ONLY_OBSERVED`; `STAGE1A_NOT_PASSED / NO_SLOT_RELEASE`; transient servis izni **yok** |
| Manager/bus/UID/owner, cgroup delegasyonu, unit envanteri, profile veya gözlemci uyuşmazlığı | Eksik, stale, çelişkili veya güvenilemeyen veri | `ABORT / NO_SLOT_RELEASE / HUMAN_REVIEW_REQUIRED` |
| Ledger root/marker eksik, symlink, yanlış owner/mode veya bozuk | Ledger sağlık ve sahiplik güveni kurulamadı | `ABORT / NO_SLOT_RELEASE / HUMAN_REVIEW_REQUIRED`; otomatik bootstrap/claim yok |
| Sağlıklı root/marker altında henüz oluşturulmamış claim (`UNCLAIMED`) | Prelaunch gözlemi; ilk deneme geçmişi salt okumayla kesin kanıtlanamıyor | `PREFLIGHT_PARTIAL_READONLY / NOT_READY_FOR_LIVE / NO_SLOT_RELEASE`; gerçek tekrar deneme veya claim oluşturma izni yok |
| Beklenen claim kayıp, bozuk, önceden `CLAIMED` veya stale | Claim bütünlüğü ya da tek deneme sınırı güvenilir değil | `ABORT / NO_SLOT_RELEASE / HUMAN_REVIEW_REQUIRED`; otomatik tekrar yok |
| Permission, EOF, timeout, `ENOENT`, `NoSuchUnit`, GC yarışı, timestamp/provenance uyuşmazlığı | Gözlem penceresi veya kaynak bütünlüğü kayıp | `ABORT / NO_SLOT_RELEASE / HUMAN_REVIEW_REQUIRED`; yeniden deneme yok |

Fake `healthy=true / claim_state=UNCLAIMED` örneği gerçek hostta kesin tek deneme geçmişi veya kullanılabilir global host claim kanıtı değildir. Gerçek host-global claim uygulanmış değildir. Hiçbir ledger satırı `LIVE_READY`, gerçek tekrar deneme veya transient servis izni üretmez.

Salt okunur inceleme yalnız statik API/erişim hazırlığını gösterebilir. Canlı servis ve transient leaf olmadan canlı `JobRemoved(done)`, `StopUnit`, `cgroup.events populated=0`, leader absence ve iki kanalın aynı koşudaki uçtan uca doğrulaması gözlenemez. Bu nedenle 13/13 olumlu kontrol bile otomatik gerçek `STAGE1A_PASS` değildir. Bu kanıtlar ancak **ayrı onaylı gelecekteki transient koşuda** toplanabilir. `NoSuchUnit`, kayıp leaf, PID sonlanması ve başarılı StopUnit yanıtı `populated=0` yerine geçmez. Hata sonrası operatör kanıtları korur, yeni çağrı yapmaz, insan incelemesine yükseltir.

## Ayrı insan onayı şablonu — yalnız gelecekteki salt okunur safha

Bu şablon doldurulup açıkça onaylanmadıkça **hiçbir host komutu veya D-Bus bağlantısı yürütülmez**. Onay bu belgeyi yayımlamakla verilmiş sayılmaz.

| Alan | İnsan tarafından doldurulacak kapsam |
| --- | --- |
| Hedef | Host kimliği: `___`; hedef kullanıcı/UID: `___`; onaylayan ve zaman: `___`; tek operation ID: `___` |
| Okuma sınırı | İzin verilen **tam komut + argüman listesi**: `___`; izin verilen **tam yollar** (user bus socket, yalnız gerekli `/proc`, `/sys/fs/cgroup`, `pwd` canonical home/ledger): `___`; user-bus bağlantısı ve salt okunur D-Bus metodları ayrıca `evet/hayır`, liste: `___` |
| Süre ve deneme | Azami toplam süre: `___`; örnekleme penceresi en çok 5 s; tek deneme, retries=0; timeout sonrası dur |
| Çıktı | Beklenen dosyalar: onay kaydı, kaynak başına redacted ham kanıt/hata, zaman ve provenance manifesti, 13 satırlık karar matrisi, nihai fail-closed karar; yazılacak izole kanıt dizini: `___` |
| Gizlilik | UID/kullanıcı adı, HOME, bus/socket yolu, PID ve journal içeriği için redaction: `___`; ham kanıta erişecek kişiler/saklama süresi: `___` |
| İptal/hata | Operatör iptal yetkilisi: `___`; ilk hata/çelişki/timeout/izin reddinde dur, çıktıyı sakla, `ABORT / NO_SLOT_RELEASE / HUMAN_REVIEW_REQUIRED` bildir; otomatik tekrar yok |
| Onay sınırı | Kalıcı sistem mutasyonu yok; ledger/claim yazımı, service/unit başlatma-durdurma, cgroup FD write, signal, `sudo`, OS ayarı, solver/HTTP/TCP ve global claim yasak. Bu onay daha sonraki transient servis koşusunu **kapsamaz**. |

Salt okunur inceleme için onay verildikten sonra dahi uygulayıcı, yalnız onayda tek tek sayılan komutları ve yolları kullanır; geniş kapsamlı keşif yapmaz. Gerçek transient servis için ayrı açık insan onayı gerekir. Değişmeyen aday deney profili yalnız ileriki karar içindir: `/bin/sleep 20`, `Type=exec`, `MemoryMax=64M`, `MemorySwapMax=0`, `TasksMax=4`, `LimitAS=512M`, `RuntimeMaxSec=30s`, `TimeoutStopSec=5s`, `KillMode=control-group`, retries=0. `http_execution.py`, `ExecutionConfig`, `RLIMIT_AS=512MiB`, frozen problem SHA `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`, `1152_BLOCKED` ve `108_RUN_NO_GO` korunur.
