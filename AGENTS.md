# QIT Ajan Yönlendirme ve Çalışma Kuralı (AGENTS)

Bu depo Proje Pusulası panelinde izlenir ve çoklu yapay zekâ ajanları (ChatGPT, Codex, Antigravity) ile insan mühendisler tarafından ortaklaşa geliştirilir. Bu talimat, depoda çalışan tüm ajanlar ve geliştiriciler içindir. Kullanıcının açık talimatları, güvenlik kuralları ve bu belgede belirtilen hiyerarşi önceliklidir.

---

## 1. Model-Bağımsız Tek Kanonik Hafıza Okuma Sırası

Yeni bir göreve başlayan veya bağlamı devralan her ajan (ChatGPT, Codex, Antigravity) önceki sohbet geçmişine ihtiyaç duymaksızın depoyu şu sırayla okumalıdır:

1. **[`PROJECT_INSTRUCTIONS.md`](PROJECT_INSTRUCTIONS.md)**: Ajan rolleri, çalışma prensipleri, korunan ağaç kuralları ve güvenlik sınırları.
2. **[`PROJECT_STATE.md`](PROJECT_STATE.md)**: Projenin tek kanonik gerçeklik durumu, S1/S2/S3 merge SHA'ları, doğrulanmış test kanıtları, sistem kısıtlamaları ve sıradaki kilometre taşı kapısı.
3. **[`SESSION_HANDOFF.md`](SESSION_HANDOFF.md)**: Son oturumdan devredilen anlık durum, aktif GitHub issue/PR, bilinen son HEAD SHA ve bir sonraki somut eylem.
4. **[`PROJECT_STATUS.md`](PROJECT_STATUS.md)**: Proje Pusulası paneli için yalın açık iş/eksik listesi.
5. **[`README.md`](README.md)**: QIT Solver MVP v0.1.0 yerel kullanım, API, CLI ve Web arayüzü dokümantasyonu.
6. **[`sources/`](sources/)**: Tarihsel M1, M2 ve M3 kilometre taşı kararları (`decisions/DEC-*`), geçmiş handoff'lar (`handoffs/`) ve alt çalışma akışları (`workstreams/*/STATE.md`). (Yalnızca görev gerektirdiğinde incelenir; kök belgeler her zaman önceliklidir).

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

## 3. Çoklu Ajan Çalışma ve Güvenlik Protokolü (ChatGPT / Codex / Antigravity)

- **İletişim ve Dil:** Issue/PR başlıkları, commit mesajları ve durum raporları **Türkçe** hazırlanır. Kod sembolleri, dosya yolları ve durum sabitleri orijinal biçiminde korunur.
- **Tekil Sorumluluk:** Her görev adımında yalnızca tek bir hedef ajan (`codex` veya `antigravity`) yürütme yapar; diğer ajanlar salt okunur kalır.
- **Korunan Çalışma Ağacı:** `/home/vest/QIT` ana ağacında `git checkout`, `git switch`, `git clean`, `git stash` veya `git reset` çalıştırılması kesinlikle yasaktır. 26 hariç tutulan yerel dosya ve 1490 M3 araştırma dosyası korunur. Tüm kod/doküman değişiklikleri `/home/vest/QIT-worktrees/<task-slug>` altında izole bir worktree ve branch üzerinde yapılır.
- **Merge Yasakları:** Doğrudan `main`e push yapmak ve ajanlar tarafından otomatik PR merge (`gh pr merge`, `--auto-merge`) çalıştırmak kesinlikle yasaktır. Yalnızca insan operatör inceleme (`ACCEPT`) sonrası PR merge eder.
- **Bilimsel Ayrım:** Klasik kesin çözüm, sezgisel çözüm, kuantum simülasyonu ve QPU kanıtları kesin olarak ayrı tutulur. Doğrulanmamış hiçbir sonuç geçerli kabul edilmez.
