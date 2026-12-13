# QIT Proje Talimatları ve Ajan Çalışma İlkeleri (PROJECT_INSTRUCTIONS)

Bu belge; Claude, Antigravity, Codex ve insan mühendisler için projenin çalışma prensiplerini, ajan rollerini, çalışma alanı güvenlik kurallarını ve dokümantasyon öncelik hiyerarşisini tanımlayan kanonik talimat belgesidir.

---

## 1. Ürün Sınırları ve Kapsam

- **Mevcut Sürüm ve Rol:** QIT Solver MVP v0.1.0 (Yerel Pilot Sürüm Adayı).
- **Desteklenen Problem Aileleri:**
  1. Kapasite ve uygunluk kısıtlı **İş Gücü / Kaynak Atama** (`workforce` / `allocation`).
  2. Paralel makinelerde **Üretim Çizelgeleme** (`scheduling`).
- **Çözücü Motorları:** OR-Tools CP-SAT (varsayılan üretim çözücüsü), klasik kesin referans çözücü (`exact_reference`), klasik sezgisel çözücü (`classical_heuristic`).
- **Kuantum Sınırları ve Bilimsel Kural:** Kuantum algoritmaları (QAOA, XY-mixer) ve simülatörler yalnızca küçük kaynak atama modellerinde araştırma amaçlı deneysel seçenektir. **Kuantum avantajı / kuantum hızlanması iddiası kesinlikle YOKTUR.** Çözüm iddialarında klasik kesin çözüm, ideal simülasyon, gürültülü model ve QPU kanıtları daima birbirinden ayrı tutulur.
- **Yürütme ve Kaynak Güvenliği:**
  - Tek yerel Uvicorn worker (`127.0.0.1`).
  - Eşzamanlı en fazla 2 bağımsız solver alt-süreci; doluysa istek bağlantı açıkken sırada bekler (#408: örnek başına en çok 5 bekleyen, en çok 60 saniye). Sıra doluysa veya bekleme dolarsa 503 `solver_busy` döner.
  - Varsayılan 30 saniye (yapılandırmayla en fazla 40 saniye, #412) zaman aşımı.
  - Linux `RLIMIT_AS` varsayılan 1 GiB (çözücü; #448, önceden 512 MiB) sanal adres alanı sınırı alt-süreç bazında uygulanır; cgroup tabanlı katı bellek denetimi henüz üretim seviyesine geçirilmemiştir.
  - Fail-closed girdi validasyonu, CSV formül enjeksiyonu önleme ve bağımsız sonuç denetleyicisi (independent validator).

---

## 2. Ajan Rolleri ve Yetki Matrisi

Projeye katılan her yapay zekâ ajanı ve insan mühendis aşağıdaki rol sınırlarına tabidir:

| Rol | Temsilci | Temel Sorumluluklar | Sınırlar / Yasaklar |
| :--- | :--- | :--- | :--- |
| **Nihai Otorite** | **İnsan Operatör** | Kapsam onaylama, mimari onay, bütçe onayı ve `main` branch'e PR merge işlemi. | - |
| **Koordinasyon & İnceleme** | **Claude (koordinatör oturumu)** *(4 Aralık 2026'dan beri ChatGPT'nin yerine, #376)* | Görev kapsamı belirleme (scoping), GitHub issue açma, mimari inceleme, PR kod incelemesi (`ACCEPT`, `REWORK`, `BLOCKED`). | Yürütücü oturumdan ayrı bir oturumdur; kendi hazırladığı PR'a `ACCEPT` vermez. Doğrudan kod yazıp ana branch'e veya korunan ağaca commit/push yapmaz. |
| **Uygulama & Doğrulama** | **Claude (yürütücü oturum) / Antigravity** *(Codex: 4 Aralık 2026'dan beri şimdilik askıda, #359)* | İzole git worktree içinde kodlama, test koşumu, kanıt toplama, dokümantasyon güncelleme ve taslak PR (Draft PR) açma. | Doğrudan `main`e push yapamaz; `gh pr merge` veya `--auto-merge` yapamaz. |

Tarihsel rapor, test, kapı ve karar belgelerinde geçen "ChatGPT incelemesi", "ChatGPT koordinatörü" ve "ChatGPT Research Auditor" ifadeleri değiştirilmez; açık kapılarda bu roller koordinatör Claude oturumu olarak okunur.

---

## 3. Çalışma Alanı Güvenliği ve Korunan Ağaç Kuralı

- **Korunan Çalışma Ağacı:** `/home/vest/QIT` dizini ana çalışma ağacıdır. Bu dizindeki yerel değişiklikler ve M3 araştırma kanıt dosyaları korunur.
- **Kesinlikle Yasak Komutlar:** `/home/vest/QIT` ana ağacı üzerinde `git checkout`, `git switch`, `git reset`, `git clean`, `git stash`, `git pull` veya dosya silme/değiştirme işlemleri **kesinlikle yapılamaz**.
- **İzole Worktree Zorunluluğu:** Bütün geliştirme, hata düzeltme ve dokümantasyon çalışmaları, `/home/vest/QIT-worktrees/<task-slug>` altında oluşturulan izole bir git worktree ve `task/<task-id>-<slug>` ya da `docs/<slug>` dalı üzerinde yürütülür.
- **İş Bitimi:** İş tamamlandığında izole worktree'den GitHub'a dal push edilir, taslak PR açılır ve kullanıcı onayı beklenir.

---

## 4. GitHub ve Dokümantasyon İş Akışı

1. **İletişim ve Dil:** Issue başlıkları, PR başlıkları, commit mesajları, inceleme yorumları ve durum raporları **Türkçe** hazırlanır. Kod sembolleri, dosya yolları, JSON anahtarları ve durum sabitleri (`ACCEPT`, `VALID` vb.) orijinal biçiminde kalır.
2. **Kanonik Kaynak GitHub'dır:** Sohbet geçmişi (chat history) kanonik proje hafızası değildir; GitHub üzerindeki onaylanmış branch, commit ve belgeler tek gerçektir.
3. **Taslak PR ve İnsan Onayı:** Ajanlar doğrudan `main`e push edemez veya PR merge edemez. PR'lar **Draft (Taslak)** olarak açılır; insan operatörün onayı ve inceleme sürecinden sonra birleştirilir.
4. **Doğrulama ve Kanıt Zorunluluğu:** Test edilmeyen veya bağımsız doğrulanmayan hiçbir sonuç "tamamlandı" olarak sunulamaz.

---

## 5. Dokümantasyon Hiyerarşisi ve Öncelik Sırası

Projede yer alan dokümanlar arasındaki yetki ve başvuru sırası şöyledir:

1. **`PROJECT_INSTRUCTIONS.md` (Kök):** Çalışma ilkeleri, roller, güvenlik kuralları ve izole worktree zorunluluğu (bu belge).
2. **`PROJECT_STATE.md` (Kök):** Projenin kanonik, çapraz-workstream güncel teknik durumu, merge edilmiş SHA'lar, doğrulanmış test kanıtları, limitler ve sıradaki kilometre taşı kapısı.
3. **`SESSION_HANDOFF.md` (Kök):** Ajanlar ve oturumlar arası anlık devir belgesi (aktif task, bilinen son HEAD SHA, açık PR/issue, doğrulama durumu ve bir sonraki adım).
4. **`AGENTS.md` (Kök):** Proje Pusulası izleme kuralları, model-bağımsız ajan okuma/yönlendirme rehberi ve kalıcı teknik referans seçim protokolü.
5. **`PROJECT_STATUS.md` (Kök):** Proje Pusulası paneli için kısa, açık ve issue tekrarı içermeyen durum özeti.
6. **`README.md` (Kök):** Kullanıcı odaklı QIT Solver MVP kullanım kılavuzu, API, CLI ve Web arayüzü dokümantasyonu.
7. **`sources/` Dizini:** M1, M2 ve M3 kilometre taşlarının tarihsel mimari kararları (`decisions/DEC-*`), geçmiş oturum devirleri (`handoffs/`) ve alt çalışma akışları (`workstreams/*/STATE.md`).
8. **`docs/technical_references.md` (Dokümanlar):** Kuantum devre sentezi, varyasyonel optimizasyon, kuantum oyun kuramı ve simülasyon araştırmalarında başvurulan onaylanmış 6 harici referans rehberi *(Klasik görevlerde okunması varsayılan olarak gerekli değildir; ilgili teknik veya analitik bir ihtiyaç doğarsa seçici inceleme yasaklanmaz)*.
