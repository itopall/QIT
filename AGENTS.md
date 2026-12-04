# QIT Ajan Yönlendirme ve Çalışma Kuralı (AGENTS)

Bu depo Proje Pusulası panelinde izlenir ve çoklu yapay zekâ ajanları (**ChatGPT**, **Codex**, **Claude**, **Antigravity**) ile insan mühendisler tarafından ortaklaşa geliştirilir. Bu talimat, depoda çalışan tüm ajanlar ve geliştiriciler içindir. Kullanıcının açık talimatları, güvenlik kuralları ve bu belgede belirtilen hiyerarşi önceliklidir.

---

## 1. Model-Bağımsız Tek Kanonik Hafıza Okuma Sırası

Yeni bir göreve başlayan veya bağlamı devralan her ajan (ChatGPT, Codex, Claude, Antigravity) önceki sohbet geçmişine ihtiyaç duymaksızın depoyu şu sırayla okumalıdır:

1. **[`PROJECT_INSTRUCTIONS.md`](PROJECT_INSTRUCTIONS.md)**: Ajan rolleri, çalışma prensipleri, korunan ağaç kuralları ve güvenlik sınırları.
2. **[`PROJECT_STATE.md`](PROJECT_STATE.md)**: Projenin tek kanonik gerçeklik durumu, S1/S2/S3 merge SHA'ları, doğrulanmış test kanıtları, sistem kısıtlamaları ve sıradaki kilometre taşı kapısı.
3. **[`SESSION_HANDOFF.md`](SESSION_HANDOFF.md)**: Son oturumdan devredilen anlık durum, aktif GitHub issue/PR, bilinen son HEAD SHA ve bir sonraki somut eylem.
4. **[`PROJECT_STATUS.md`](PROJECT_STATUS.md)**: Proje Pusulası paneli için yalın açık iş/eksik listesi.
5. **[`README.md`](README.md)**: QIT Solver MVP v0.1.0 yerel kullanım, API, CLI ve Web arayüzü dokümantasyonu.
6. **[`sources/`](sources/)**: Tarihsel M1, M2 ve M3 kilometre taşı kararları (`decisions/DEC-*`), geçmiş handoff'lar (`handoffs/`) ve alt çalışma akışları (`workstreams/*/STATE.md`). (Yalnızca görev gerektirdiğinde incelenir; kök belgeler her zaman önceliklidir).
7. **[`docs/technical_references.md`](docs/technical_references.md)**: Kuantum algoritmaları, simülasyon, kuantum oyun kuramı veya hibrit optimizasyon Ar-Ge çalışmaları içeren görevlerde başvurulacak onaylanmış 6 harici referans rehberi. *(Klasik görevlerde referans incelemesi varsayılan olarak gerekli değildir; ancak ilgili teknik veya analitik bir ihtiyaç doğarsa seçici inceleme yasaklanmaz).*

---

## 2. Proje Pusulası ile Çalışma Kuralı

### Çalışmaya başlarken
- `README.md`, `PROJECT_STATE.md`, açık issue ve PR'lar ile kökteki `PROJECT_STATUS.md` dosyasını incele. Mevcut işi ve kararları anlamadan yeni iş veya durum kaydı oluşturma.
- Kullanıcının istediği işi uygula; kapsamı yalnızca paneli doldurmak için genişletme.

### İş ilerlerken
- Yapılacak somut işleri GitHub issue ile takip et. Doğrulanmış hata, eksik, engel veya risk için `bug`, `hata`, `eksik`, `blocked`, `engel` ya da `risk` etiketi kullan. Planlanan hedef için `roadmap`, `hedef` veya `milestone` etiketi ya da açık milestone kullan. Etiket yoksa ve yetki varsa oluştur; yoksa `PROJECT_STATUS.md` içinde doğru başlık altında belirt.
- İnceleme veya birleştirme gerektiren değişiklikleri PR'da tut. Commit ve PR açıklamalarında ne değiştiğini, nedenini ve doğrulama sonucunu açıkça yaz.
- Yapılan işi test et veya uygun başka yolla doğrula. Doğrulanmayan bir sonucu tamamlandı diye sunma.

### Çalışma sonunda durum yayını
- Değişiklik, keşfedilen eksik veya plan değişikliği varsa `PROJECT_STATUS.md` dosyasını güncelle. Yalnızca gerçekten açık maddeleri `## Yapılacak`, `## Eksik`, `## Yol haritası` başlıkları altında `- [ ] Kısa, somut madde` biçiminde yaz. Biten maddeleri kaldır veya `[x]` yap.
- Aynı iş zaten açık issue veya milestone olarak kayıtlıysa durum dosyasında yineleme. Issue/PR durumunu ilerleme ve sonuçla güncelle; biten issue'yu kapat. Kararları ve gerekçeyi ilgili kayıtta kısa ve anlaşılır tut.
- Yayınlanan durum yalnızca GitHub'a gönderildiğinde panelde görünür. GitHub'a gönderme yetkisi yoksa yerel değişiklikleri hazırla ve kullanıcıya panelin henüz güncellenmediğini açıkça söyle.
- Hassas bilgi, token, kimlik bilgisi veya kişisel veri yayınlama. Bilinmeyen durumu tahmin ederek doldurma.

Proje Pusulası bu deponun `README.md` ve `PROJECT_STATUS.md` dosyalarını, açık issue/PR'ları, milestone'ları ve son commit'leri otomatik okur. Panelde elle kayıt girilmesi beklenmez.

---

## 3. Çoklu Ajan Çalışma ve Güvenlik Protokolü (ChatGPT / Codex / Claude / Antigravity)

- **İletişim ve Dil:** Issue/PR başlıkları, commit mesajları ve durum raporları **Türkçe** hazırlanır. Kod sembolleri, dosya yolları ve durum sabitleri orijinal biçiminde korunur.
- **Tekil Sorumluluk:** Her görev adımında yalnızca tek bir hedef ajan (`claude` veya `antigravity`) yürütme yapar; diğer ajanlar salt okunur kalır. **Codex** 4 Aralık 2026'dan beri şimdilik askıdadır (#359). Mimari kapsam belirleme, koordinasyon ve PR incelemesi **ChatGPT** tarafından yürütülür.
- **Korunan Çalışma Ağacı:** `/home/vest/QIT` ana ağacında `git checkout`, `git switch`, `git clean`, `git stash` veya `git reset` çalıştırılması kesinlikle yasaktır. 26 git status satırı ve 1490 M3 araştırma kanıt dosyası korunur. Tüm kod/doküman değişiklikleri `/home/vest/QIT-worktrees/<task-slug>` altında izole bir worktree ve branch üzerinde yapılır.
- **Merge Yasakları:** Doğrudan `main`e push yapmak ve ajanlar tarafından otomatik PR merge (`gh pr merge`, `--auto-merge`) çalıştırmak kesinlikle yasaktır. Yalnızca insan operatör inceleme (`ACCEPT`) sonrası PR merge eder.
- **Bilimsel Ayrım:** Klasik kesin çözüm, sezgisel çözüm, kuantum simülasyonu ve QPU kanıtları kesin olarak ayrı tutulur. Doğrulanmamış hiçbir sonuç geçerli kabul edilmez.

---

## 4. Kalıcı Teknik Referans Seçimi ve Kaynak Doğrulama Protokolü

Ajanlar, kuantum hesaplama ve Ar-Ge çalışmalarında onaylanmış harici referans depolarını [`docs/technical_references.md`](docs/technical_references.md) belgesinde tanımlanan kurallara göre kullanır:

1. **Görev Odaklı Seçici Yükleme (Selective Loading):** Ajanlar her görevde 6 referans deposunun tamamını incelemekle yükümlü **değildir**.
   - Klasik üretim çizelgeleme (paralel makine, OR-Tools CP-SAT, gecikme/makespan, Gantt, CSV/XLSX) veya web arayüzü görevlerinde harici referans incelemesi varsayılan olarak gerekli değildir; bağlam ve bellek temiz tutulur. Bununla birlikte ilgili teknik veya analitik bir ihtiyaç doğarsa (karşılaştırmalı modelleme, karmaşıklık analizi veya matematiksel doğrulama gibi) referanslara başvurulması yasaklanmaz; görev odaklı ve seçici olarak incelenebilir.
   - Görev tanımında kuantum devre sentezi, varyasyonel parametre optimizasyonu, simülasyon veya oyun kuramı analizi talep edildiğinde ilgili tekil referans seçilerek incelenir.
2. **Onaylanmış 6 Referans:**
   - `ShisheerKaushik24/Quantum_projects` (Eğitimsel algoritma ve devre prototipleri)
   - `indrag49/QGameTheory` (Kuantum oyun kuramı modelleri — *Dil uyuşmazlığı nedeniyle R kodu kurulamaz; yalnızca matematiksel formülasyon incelenir*)
   - `qosf/awesome-quantum-software` (Açık kaynak kuantum ekosistem araç kataloğu)
   - `quantumlib/Cirq` (NISQ devre tasarımı ve kapı optimizasyonu)
   - `PennyLaneAI/pennylane` (Diferansiyellenebilir varyasyonel kuantum optimizasyonu - QAOA/VQE)
   - `AlexKrasnok/quantum-computing-lectures` (Analitik ve teorik ders içerikleri, Qiskit devre temelleri)
3. **Kesin Kapsam Dışı Sınırı:** `OSUrobotics/apple-harvest` ve ilgisiz harici depolar bu sisteme kesinlikle **dahil edilmez**.
4. **Lisans ve Bağımlılık Koruma Kuralı:**
   - Lisans durumu doğrulanmamış hiçbir harici kaynak kullanılamaz.
   - Referans depolarındaki kodlar doğrudan QIT üretim çekirdeğine kopyalanamaz veya `requirements.txt` içine doğrudan zorunlu bağımlılık olarak eklenemez.
   - QIT'in Linux alt-süreç `RLIMIT_AS` 512 MiB sanal bellek tavanı ve hafif yerel mimarisi katı şekilde korunur.
5. **Üretim Çizelgeleme Önceliği:** QIT Solver MVP'nin birincil operasyonel odağı klasik paralel makine çizelgelemedir. Kuantum Ar-Ge referansları bu operasyonel önceliği hiçbir şekilde değiştiremez veya gölgeleyemez.

---

## 5. Ajan Skill ve İş Takibi Yönlendirmesi

Bu dosya Codex, Claude Code ve Antigravity için ortak ajan giriş noktasıdır. Yetki ve belge önceliği `PROJECT_INSTRUCTIONS.md` bölüm 2–5'te, teknik gerçeklik `PROJECT_STATE.md` içinde kalır. Skill yönergeleri verilen görev kapsamını, tek yürütücü kuralını, bilimsel doğrulama sınırlarını veya insanın kabul ve merge yetkisini değiştirmez; bağımsız görev seçme yetkisi vermez.

- **Skill çağrısı:** Aynı Matt Pocock Skill'i hem `mattpocock-skills:<ad>` hem yerel `<ad>` olarak görürsen görev için yalnız birini kullan. Plugin sürümü erişilebilirse onu, değilse yerel eşdeğeri seç; iki kopyayı art arda çağırma. Skill veya plugin kurulumunu bu yönlendirmeden çıkarma.
- **GitHub Issues veya Wayfinder:** `docs/agents/issue-tracker.md` dosyasını oku.
- **Triage etiketi:** `docs/agents/triage-labels.md` eşlemesini kullan.
- **Alan terimi veya mühendislik kararı:** `docs/agents/domain.md` dosyasındaki kanonik kaynaklara başvur.

### QIT görev→skill eşlemesi

Görev aşağıdaki satırlardan birine uyuyorsa o skill'i yükle; adlar `~/.agents/skills` altındadır ve üç ajan için ortaktır. Rutin, iyi bilinen düzenlemeler skill gerektirmez.

| QIT işi | Skill |
| --- | --- |
| Ön kayıtlı deney, protokol mührü, koşu ve iddia denetimi (P6 deney zinciri) | `academic-experiment-design` + `project-evidence-management` |
| `PROJECT_STATE.md`, `SESSION_HANDOFF.md`, `PROJECT_STATUS.md` güncellemesi; merge veya kanıt kökeni doğrulaması | `project-evidence-management` |
| Çözücü davranışı (erken durma, kalite farkı), test veya CI hatası teşhisi | `diagnosing-bugs` |
| Branch, commit, push, taslak PR, CI | `github-workflow` (PR gövdesi için `pr`) |
| Web arayüzü | `impeccable` |
| Kuantum Ar-Ge | Skill yok; §4 ve `docs/technical_references.md` |

**Mühürlü kod kuralı:** Yeni deney, mühürlü koşucunun bütünlük kapısına uymuyorsa (örnek: #335'te `validate_108_matrix_integrity` 101–103 tohumlarına sabit) mühürlü kod olduğu gibi kalır. Denetim deneyin yeni testine taşınır ve iddia denetimi raporunun sapma kaydına yazılır.

---

## 6. Yerel Kanıt ve Yedek Arşivleri

Repoda bulunmayan tarihsel QIT yedekleri, UAT kanıt dizinleri veya gelecekteki `.tar.zst` kanıt arşivleri gerektiğinde önce `/home/vest/qit_archives/ARCHIVE_INDEX.md` kataloğunu oku.

- Katalog `/home/vest/QIT-secure-backups` altındaki mevcut yedekleri, `/home/vest/qit_p4_*` UAT kanıt dizinlerini ve gelecekteki `/home/vest/qit_archives/` arşiv standardını kapsar.
- Arşivleri açmadan listele/oku (`tar -tzf`, `tar --zstd -tf`, `tar --zstd -xOf`); çıkarma gerekiyorsa yalnızca geçici `/tmp` dizinine çıkar ve işlem sonunda geçici dizini temizle. Şifreli `.gpg` yedeği yalnız insan operatör yetkisiyle çözülür.
