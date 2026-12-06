# K6 — Üretim Hazırlığı Onayı: Hazırlık Belgesi (#369)

- **Durum:** `PREPARATION_ONLY / DEC_NOT_WRITTEN` — bu belge bir karar değildir; üretim onayı vermez, önermez.
- **Tarih:** 4 Aralık 2026
- **Taban:** `origin/main` `f10af4d` (PR #363 merge commit'i)
- **İzlenen iş:** #369 (K6), üst iş #357
- **Yazan:** yürütücü ajan (Claude); onay, inceleme ve merge insan operatörün işidir.

Etiketler: **[D]** `git show origin/main:<yol>` veya `gh` ile doğrulandı · **[V]** doğrulanamadı / varsayım.

> **Neden DEC-0034 dosyası yok?** K6'nın girdileri (K4 kanıtları, K5a dış denetim raporu, K5b A1 tam kapanış kaydı) henüz yok. `sources/decisions/DEC-0034-*.md` şimdi oluşturulursa kanıtsız, erken bir kanonik kayıt olur. DEC iskeleti bu yüzden yalnız bu belgenin §5'inde durur; DEC dosyası kanıtlar tamamlandığında ayrı bir dal ve taslak PR ile yazılır.

---

## 1. Bağımlılıklar ve durum

K6 aşağıdaki kapıların **hepsi** kapanmadan karar aşamasına geçemez (#369 gövdesi: "Blocked by: K4, #367 (K5a ve K5b)").

| Kapı | Kayıt | 4 Aralık 2026 durumu | K6'ya verdiği girdi |
| --- | --- | --- | --- |
| K1 boyutlandırma | Issue #361 (açık); PR #365 merge edildi (`37c3591`) | LLM olay döngüsü düzeltmesi `main`'de; HA düzeyi kararı verildi (süreç arızası, 2 örnek; uygulama açık); DEC kaydı açık | Kullanıcı, eşzamanlılık, bellek/süre sayıları (§4) |
| K2 bireysel kimlik ve veri ayrımı | Issue #366 (açık); PR #373 merge edildi (`3dc0894`) | Çerez sertleştirmesi `main`'de; kimlik başlığı, Unix soketi, kullanıcı başına kota açık | Bireysel Basic Auth, kullanıcılar arası izolasyon |
| K3 işletim asgarisi | Issue #364 (açık); PR #368 merge edildi (`f4c1ea5`) | OOM ve yeniden başlatma sınırları `main`'de; `/ready`, alarm, günlük, rollback açık | Sağlık denetimi, alarm, rollback prosedürü |
| K4 yük, ağ UAT'ı, rollback provası | Issue #372 (açık); PR #374 merge edildi (`abf5b7d`) | Protokol taslağı ve araçlar `main`'de; protokol **mühürlenmedi** (`DRAFT — NOT SEALED`) | Üç kanıt paketi (§2) |
| K5a üretim dış denetimi | Issue #367 (açık); PR #371 merge edildi (`2394d64`) | Hazırlık belgeleri `main`'de: `docs/reports/K5_PRODUCTION_THREAT_MODEL.md`, `docs/reports/K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md`; denetçi seçimi açık | Denetim raporu (§2) |
| K5b M3/WP7 A1 tam kapanış | Issue #367 (açık); PR #371 merge edildi (`2394d64`) | Sahip kararı: **tam kapanış ön koşul**; tanım **A1 düzeyi** (4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor; §2.6, §8 S11) | A1 insan karar kaydı + kapanış kanıtı |

Notlar:

- [D] Durumlar 4 Aralık 2026'da `gh pr view --json state,mergeCommit` ile yeniden kontrol edildi. #361, #364, #366, #367, #372 issue'dur, PR değildir. Bu turun PR'ları (#365, #368, #370, #371, #373, #374) merge edildi; birleşik `origin/main` `0ad2c67` üzerinde CI hızlı paketi yerelde geçti (3281 geçti, 1 atlandı). Issue'lar bilerek açık: her kapının sahip kararı bekleyen kalemleri var.
- [D] K4 artık Issue #372 ile izleniyor. K4 kanıtları üretilmeden K6'nın kanıt satırları doldurulamaz.
- [D] Sahip kararları (#369 gövdesi ve başlatan oturumun aktarımı): A1 tam kapanış ön koşul; LLM üretimde açık; HA gerekli (düzey: süreç arızası, 2 örnek, RTO ≤ 30 s); pilot 10 kullanıcı. Onay kaydının biçimi §8 S2'de (6 Aralık 2026 değişikliği); bu kararlar için ayrı onay yorumu bekleniyor.

---

## 2. Kanıt başına "eksiksiz" kontrol listesi

Kurallar dört kanıt için de geçerlidir. Bir kutu boşsa o kanıt eksiktir; dört kanıttan biri eksikse `PRODUCTION_READINESS = READY` yazılamaz. Bu durumda DEC yalnız `PROPOSED / PENDING_…` veya `NOT_READY` ile yazılabilir.

### 2.1 Ortak kurallar (her kanıt için)

- [ ] Ön kayıtlı protokol PR ile `origin/main`'e birleşmiş; protokol mühür SHA'sı (40-hex) kayıtlı.
- [ ] **Dört kanıt aynı dağıtım SHA'sında** üretilmiş. Farklıysa fark (`git diff`) ve etkisi ayrıca denetlenmiş ve kayda geçmiş.
- [ ] Ham çıktı (log, JSON, ekran görüntüsü, rapor) değiştirilmeden saklanmış.
- [ ] Her ham dosya için SHA-256 manifest (`sha256sum` çıktısı) kayıtlı; manifestin kendi SHA-256'sı DEC'e yazılacak.
- [ ] Ortam kaydı: donanım (CPU, RAM), OS ve çekirdek, Python ve paket sürümleri, nginx/TLS sürümü, yapılandırma dosyalarının SHA-256'sı; sırlar maskeli.
- [ ] UTC başlangıç ve bitiş zamanı, `run_id`, yürüten kişi, koşu onayının bağlantısı.
- [ ] Sapma kaydı: protokolden her sapma yazılmış ve gerekçelendirilmiş.
- [ ] `OPERATOR_REPORTED` ayrımı: operatörün beyan ettiği ama artefaktla desteklenmeyen her adım ayrı işaretli; bu adımlar `PASS` sayılmaz.
- [ ] **Geçmiş kanıt istisnası yok:** önceki pilot veya UAT kanıtları (ör. UAT-17 türü tarihsel kanıt) bu kapının yerine geçmez.

### 2.2 Yük testi (K4)

- [ ] K1 hedefi (kullanıcı, eşzamanlılık, gecikme ve hata eşikleri) protokolde koşudan önce yazılı.
- [ ] Yük ağ üzerinden üretilmiş (yalnız `127.0.0.1` değil).
- [ ] `PASS` / `FAIL` hükümleri ham kayıtlardan hesaplanmış; elle girilen hüküm yok.
- [ ] Bellek ve süre sınırlarının (`RLIMIT_AS`, zaman aşımı) yük altında tuttuğu kayıtlı.

### 2.3 Ağ UAT'ı (K4)

- [ ] VPN istemcisinden yürütülmüş.
- [ ] En az 2 bireysel hesapla yürütülmüş.
- [ ] K2 izolasyon senaryosu (bir kullanıcının diğerinin verisini görememesi) dahil.
- [ ] Her zorunlu adımın artefaktı var.

### 2.4 Rollback provası (K4)

- [ ] Gerçek hedef sunucuda yürütülmüş.
- [ ] Bu kapı için, kayıtlı tarihte yürütülmüş; geçmiş prova kabul edilmez.
- [ ] Geri dönüş sonrası çalışan SHA'nın beklenen önceki SHA olduğu kayıtlı.

### 2.5 Dış denetim (K5a)

- [ ] Denetçinin kimliği ve bağımsızlık beyanı.
- [ ] Denetlenen SHA (dağıtım SHA'sı ile aynı veya farkı denetlenmiş).
- [ ] Bulgular ve her bulgunun kapanışı (kapatan PR veya kabul edilen artık risk).
- [ ] Denetim raporunun SHA-256'sı.

### 2.6 A1 ön koşulu (K5b)

- [ ] "Tam kapanış" tanımı için sahibin kendi yazılı kaydı (§8 S11 verildi; K5 `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §2, SK-5). Karar 4 Aralık 2026'da sohbette verildi; üçüncü kişi diliyle yazılmış aktarım onay sayılmaz, ayrı onay yorumu §8 S2 kuralına göre bekleniyor.
- [ ] 13 bulgunun (`A1-F-001` – `A1-F-013`) her biri bağımsız denetçi tarafından `ADEQUATE` (imzalı rapor; dosya + SHA-256).
- [ ] Genel tavsiye `RECOMMEND_APPROVAL` (`CONDITIONAL` ve `REWORK` tam kapanış sayılmaz).
- [ ] A1 için sahibin kendi insan karar kaydı (bağlantı).

> **35 test A4'e aittir.** A1'in 35 testi (`NS-01–25`, `OB-01–10`) tam kapanış koşulu değildir; `NOT_RUN` statüleri değişmez ve `PASS` sayılmaz. Nedeni: testler A1 aşamasında koşturulamaz (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:15`); tam `PASS` koşulu A4 aşamasına bırakılmıştır (`docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md:69`) ve aşamalar katı sıralıdır, her biri ayrı insan onayı ister (`docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md:17-18`). Üretim A2–A4'e bağlanmaz; K6 takvimi M3/WP7 çalışma zamanının uygulanmasına bağlı değildir. Aynı karar K5 SK-5'tir (`docs/reports/K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §2).
>
> **İddia tavanı:** A1 kapanışı M3/WP7 çalışma zamanının güvenli olduğunu veya A2–A5'i yetkilendirdiğini iddia etmez; yalnız A1 tasarım kapısının denetimden geçtiğini gösterir.

---

## 3. Statü ekseni — **VERİLDİ (§8 S1)**

Depoda üretim hazırlığı için bir statü ekseni yok. [D] Kullanılan sabitler: `PILOT_READINESS = READY` (`PROJECT_STATE.md:12`), `GO` (`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md:21`), `PRODUCTION_NOT_AUTHORIZED` (`sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md:3`, `sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md:3`), `REWORK_REQUIRED` (`sources/decisions/DEC-0019-m2-stage9-provenance-stop.md:3`). `NOT_READY` ve `CONDITIONAL_READY` kullanılmamış.

Öneri (pilot ekseni `PILOT_READINESS` ile paralel):

| Sabit | Anlamı |
| --- | --- |
| `PRODUCTION_READINESS = READY` | Dört kanıt eksiksiz; §4 sınırları içinde dağıtıma izin |
| `PRODUCTION_READINESS = CONDITIONAL` | Kanıtlar eksiksiz, adlı koşullar açık; dağıtıma izin verip vermediği **sahip kararı** (§8 S1) |
| `PRODUCTION_READINESS = NOT_READY` | En az bir kanıt eksik veya `FAIL` |

DEC statüsü bu eksenden ayrık kalır: ör. `ACCEPTED / CANONICAL_DECISION_RECORDED` + `PRODUCTION_READINESS = <değer>`.

Dağıtım sonrası yeni sabitler:

| Sabit | Anlamı |
| --- | --- |
| `SUSPENDED` | Hizmet durduruldu; karar askıda (§6) |
| `WITHDRAWN` | Onay kalıcı olarak geri çekildi (yeni DEC ile) |
| `SUPERSEDED_BY_DEC-NNNN` | Daha yeni bir DEC kararı devraldı |

---

## 4. Geçerlilik sınırları şablonu

Her satır ölçülebilir olmalı. Sayılar K1 (#361, PR #365) ve K4 kanıtlarından gelecek; şimdi boştur. Boş satırla `READY` yazılamaz.

| Sınır | Değer | Kaynak |
| --- | --- | --- |
| Adlı kullanıcı sayısı | ≤ ___ (sahip hedefi: 10 pilot kullanıcı) | sahip kararı + K4 yük kanıtı |
| Eşzamanlı çözüm / worker | ≤ ___ / ___ | K1 |
| Eşzamanlı LLM isteği | ≤ ___ | K1 (PR #365) |
| Çözüm başına bellek (`RLIMIT_AS`) | ___ MiB | K1 |
| Çözüm süresi (varsayılan / üst sınır) | ___ s / ___ s | K1 |
| Erişim | Yalnız iç ağ / VPN: ___ | K4 ağ UAT'ı |
| Kimlik doğrulama | Bireysel Basic Auth + TLS (sürüm ___) | K2, K4 |
| Veri saklama | Kapalı (doğrulama yöntemi: ___) | K2, K5a |
| LLM dış çıkışı | Açık (sahip kararı); hedef uç nokta ___; gönderilen veri: varsayılan yalnız metin, `data` yalnız kullanıcı onayıyla (SK-14); zaman aşımı ___ s; kapatma yolu: `QIT_LLM_PROVIDER` izin listesini boşaltmak; ön koşul: sözleşme veya kurumun yazılı kabulü (yoksa LLM kapalı başlar) | K1, K5a, SK-14 |
| Yüksek erişilebilirlik | Gerekli (sahip kararı); düzey: süreç arızası — tek makinede 2 örnek, `hash $remote_user` yapışkan yönlendirme, RTO ≤ 30 s, çöken örnekte oturum kaybı kabul; makine arızası kapsam dışı | sahip kararı (4 Aralık 2026, sohbet); K4 S10 |
| Dağıtım SHA'sı | `________________________________________` (40-hex); farklı SHA = yeniden değerlendirme | K4 |
| Geçerlilik sonu / yeniden denetim | ___ (tarih veya olay; §8 S4) | sahip kararı |
| Kapsam dışı | ___ (ör. kuantum çözücüler, dış internet erişimi, veri saklama) | DEC §7 |

---

## 5. DEC-0034 iskeleti (içerik boş)

Biçim, geç DEC kuşağını izler. [D] `sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md:1-11`: `# DEC-NNNN — Başlık`, kalın etiketli madde listesi başlık bloğu (`Status`, `Date`, `Scope`, `Repository HEAD` 40-hex, `Related Documents`), `---` ayırıcıları ve numaralı `## N. ...` bölümleri. Kanıt dosya + tam SHA-256 ile bağlanır (`DEC-0033...md:46-47`); "bu dosyalardan biri değişirse karar düşer" cümlesi DEC-0024:28 ve DEC-0026:23'te var. [D] DEC-0034 adı `origin/main`'de hiçbir yerde geçmiyor; DEC-0025 numarası izlenmeyen yerel hassas girdiye ait (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md:16`), boşluğu doldurulmaz.

> **Dil — VERİLDİ (§8 S7): alan adları İngilizce, içerik Türkçe.** DEC'lerin tamamı İngilizce; proje kuralı Türkçe. Bu iskelette alan adları ve bölüm başlıkları İngilizce (gelenek), açıklamalar Türkçedir. Son dil sahibin kararıyla belirlenir.

```markdown
# DEC-0034 — Solver MVP Production Readiness Decision

- **Status:** <!-- ör. PROPOSED / PENDING_HUMAN_APPROVAL → ACCEPTED / CANONICAL_DECISION_RECORDED -->
- **PRODUCTION_READINESS:** <!-- READY | CONDITIONAL | NOT_READY (§3) -->
- **Decision Date:** <!-- YYYY-MM-DD; sahibin onay kaydının tarihi -->
- **Scope:** <!-- neyi kapsar; §4 sınırlarına atıf -->
- **Deployed Code SHA:** <!-- 40-hex; dört kanıtın üretildiği SHA -->
- **Repository Base:** <!-- 40-hex; DEC PR'ının tabanı olan origin/main -->
- **Approvers:** <!-- proje sahibi (kendi kaydının bağlantısı) + dış denetçi (rapor/imza bağlantısı) -->
- **Prerequisite:** <!-- A1 insan karar kaydı + 13 bulgu ADEQUATE + RECOMMEND_APPROVAL kanıtı (dosya + SHA-256); 35 test A4'e aittir, koşul değildir; tanım: sahip kararı, 4 Aralık 2026, sohbet (sahibin kendi kaydı bekleniyor; §8 S11, K5 SK-5) -->
- **Governing / Related:** <!-- #357, #361, #364, #366, #372, #367, #369; Issue #66 yorumu 6849523822; DEC-0031; DEC-0033; docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md -->
- **Valid Until / Re-review Date:** <!-- tarih veya olay (§8 S4) -->
- **Next gate:** <!-- ör. ilk yeniden denetim veya kapsam genişletme kapısı -->

---

## 1. Context
<!-- Pilot READY'den üretim hazırlığına geçiş; #357 kapıları. -->

## 2. Decision
<!-- PRODUCTION_READINESS değeri ve tek cümlelik hüküm. -->

## 3. Evidence
<!-- Tablo: kanıt | protokol + mühür SHA | kod SHA | ham çıktı yolu | SHA-256 | ortam | UTC tarih | yürüten | sonuç. Dört satır: yük, ağ UAT'ı, rollback, dış denetim. -->

## 4. Code and Configuration Identity
<!-- Dağıtım SHA'sı, yapılandırma dosyaları ve SHA-256'ları; "biri değişirse karar düşer" cümlesi. -->

## 5. Validity Limits
<!-- Hazırlık belgesi §4 tablosu, sayılarla. -->

## 6. Open Exceptions and OPERATOR_REPORTED Items
<!-- Artefaktsız operatör beyanları ve kabul edilen istisnalar. -->

## 7. What This Decision Does Not Approve
<!-- Kapsam dışı: ör. kuantum avantajı iddiası, dış internet erişimi, veri saklama, sınır dışı kullanıcı sayısı; M3/WP7 çalışma zamanının güvenliği ve A2–A5 aşamalarının yetkilendirilmesi (A1 kapanışı yalnız A1 tasarım kapısını kapatır; 35 test A4'e aittir). -->

## 8. Audit Findings and Accepted Residual Risks
<!-- K5a bulguları, kapanışları ve sahibin kabul ettiği artık riskler. -->

## 9. Alternatives Considered
<!-- ör. CONDITIONAL ile dağıtım, kapsam daraltma, erteleme. -->

## 10. Invalidation, Suspension and Withdrawal
<!-- Hazırlık belgesi §6 önerisinin onaylanan hâli. -->

## 11. Canonical Documents to Update
<!-- Hazırlık belgesi §7 listesi; ayrı PR. -->

## 12. Relationship to Prior Decisions
<!-- Issue #66 pilot kararı, DEC-0024/0026 PRODUCTION_NOT_AUTHORIZED, DEC-0031 §5.2, DEC-0033, S5A GO. -->

## 13. Approval Record
<!-- Sahibin onay kaydının bağlantısı ve tarihi (sahibin kendi yorumu ya da §8 S2'deki koşulları taşıyan, ajanın sahip talimatıyla yazdığı birinci tekil şahıs onay yorumu); denetçi imzası; üçüncü kişi diliyle yazılmış aktarım geçerli değildir. -->
```

---

## 6. Askıya alma ve geri çekme — **VERİLDİ (§8 S4, S5, S9)**

[D] Depoda üretim onayını askıya alma veya geri çekme örneği yok. Yakın desenler: içerik değişince onayın kendiliğinden düşmesi (DEC-0024:28, DEC-0026:23), yeni DEC ile üstünlük (`sources/decisions/DEC-0001-m1-architecture-contracts.md:24`), durdurma kararı (DEC-0019:3).

**Otomatik tetikler** (biri gerçekleşirse karar `SUSPENDED` sayılır, sahip aksini yazana dek):

1. Çalışan kodun SHA'sı `Deployed Code SHA` veya S5 hafif yama şeridiyle kabul edilmiş son SHA ile aynı değil.
2. §4 sınırlarından biri aşıldı (kullanıcı sayısı, eşzamanlılık, erişim yüzeyi).
3. Yeni güvenlik açığı (etkin olay: işletmeci hemen durdurabilir, S9). Canlıda yazılı yeni `CRITICAL` denetim bulgusu kendiliğinden `SUSPENDED` yapmaz: statü `CONDITIONAL` olur ve sahip 2 iş günü içinde karar verir (S9).
4. Rollback başarısız oldu.
5. Kullanıcılar arası veri sızıntısı veya saklanmaması gereken verinin saklandığı tespiti.
6. `Valid Until / Re-review Date` geçti.

**Yetki ve akış:**

- Askıya alma ve geri çekme yetkisi **proje sahibindedir**; işletmeci yalnız etkin güvenlik olayında hemen durdurur ve aynı gün bildirir; dış denetçinin doğrudan yetkisi yoktur (§8 S9).
- Ajan yalnız tespit eder ve önerir: tetiği kanıtla birlikte bir issue'ya yazar; hizmeti kendisi durdurmaz, statüyü kendisi değiştirmez.
- İlk operasyonel adım hizmeti durdurmaktır (insan operatör). Yeniden açma kararı sahibindir.
- DEC-0034 başlığına `SUSPENDED (<tarih>, <issue>)` satırı eklenir; gövde değişmez.
- Kalıcı geri çekme (`WITHDRAWN`) veya yeniden onay yeni bir DEC ile yapılır (`SUPERSEDED_BY_DEC-NNNN`).

---

## 7. K6 sonrası güncellenecek kanonik belgeler (ayrı PR)

DEC-0034 `origin/main`'e girdikten sonra, ayrı bir PR ile:

| Belge | Güncellenecek yer [D] | Not |
| --- | --- | --- |
| `PROJECT_STATE.md` | :3 durum, :6 taban SHA (bayat: `111ad67`), :12 ve :17 "onaylanmadı" cümleleri; yeni "Üretim Hazırlığı Kararı (DEC-0034)" bölümü | Pilot kararı tarihsel olarak kalır |
| `PROJECT_STATUS.md` | :58 maddesi `[x]` + DEC bağlantısı | #357 kapı durumu yinelenmez |
| `SESSION_HANDOFF.md` | :10 taban (bayat: `67a68c2`), :18, :29, :41 | |
| `README.md` | Ağ dağıtımı ve geçerlilik sınırları bölümü | Bölüm henüz yok |
| `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` | :3 kapsam (3–5 kullanıcı), :13-15 donanım, :233-239 ön uçuş listesi; onaylı yapılandırma dosyaları | |
| `sources/PROJECT_STATE.md` | **Rolü belirsiz** (DEC-0033 onu "Canonical Project State" diye bağlıyor, `DEC-0033...md:11`; kök `PROJECT_STATE.md` ise AGENTS.md §1'de tek kanonik) | §8 S8 |

Tarihsel belgeler (`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`, DEC-0024, DEC-0026, DEC-0031, DEC-0033, Issue #66 kararı) değişmez.

---

## 8. Bekleyen sahip kararları

1. **S1 — Statü ekseni: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). `PRODUCTION_READINESS = READY | CONDITIONAL | NOT_READY`; yalnız `READY` dağıtıma izin verir. Açık `NON_BLOCKING` bulgular `READY`'yi engellemez (K6'da açık risk, SK-11). `CONDITIONAL` = kanıtlar tam ama bir koşul açık. Önceden kayıtlı kural gereği LLM kapalı başlama (SK-14) `READY` sayılır.
2. **S2 — Onayın yeri: VERİLDİ; kural 6 Aralık 2026'da DEĞİŞTİ.** Karar kaynağı: proje sahibi, #369 yorumu 7460372143 (6 Aralık 2026).
   - **Yeni kural:** Sohbette açıkça verilen talimatla koordinatör Claude oturumunun gönderdiği ve bunu açıkça belirten ("Bu yorumu İlker bana yazdırdı" notu, tarih ve oturum rolüyle) onay yorumu, proje sahibinin onayı sayılır. Onay yorumu birinci tekil şahısla yazılır ve neyi onayladığını (yorum veya belge bağlantısıyla) adlandırır. Sohbet kararları #357'ye (veya ilgili kapı issue'suna) bu biçimde veya sahibin kendi yorumuyla kalıcılaşır.
   - **Değişmeyenler:** Üçüncü kişi diliyle yazılan karar aktarımları ("Proje sahibi sohbette şunu dedi") hâlâ onay değildir; onay ayrı yorumla verilir. K6 nihai onayı: DEC-0034 PR'ının proje sahibince merge'ü **ve** #369'a onay yorumu; merge yalnız insan operatörün işidir. Dış denetçi imzası (S3) değişmez.
   - **Kabul edilen risk:** Ajanın yazdığı onay yorumunu sahibin yazdığından ayıran tek iz nottur (GitHub'da yazar aynı hesap görünebilir). Bu risk açık risk olarak K5 denetimine bildirilir (`K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §0 notu, `K5_PRODUCTION_THREAT_MODEL.md` §6).
   - **Geçiş:** #357 yorumu 7460338782 (K1 kararları ve WireGuard erişimi) bu kurala göre onaydır. 4 Aralık sohbet kararları (K4 D6–D14, K5 SK-0…SK-15, K6 S1–S11) ayrı bir onay yorumu bekler; bu belgedeki "sahibin kendi kaydı bekleniyor" ifadeleri bu anlamdadır.
   - **Eski kural (4 Aralık 2026; 6 Aralık 2026'da değişti, #369 yorumu 7460372143):** Sohbet kararları ancak sahibin #357'ye kendi hesabıyla yazdığı tek toplu onay yorumuyla kalıcılaşır; ajanın yazdığı yorumlar ("sahip talimatıyla" işaretli olanlar dahil) onay sayılmaz, aktarımdır.
3. **S3 — Dış denetçi imzası: SK-9 ile kapandı.** Kurumsal antetli rapor veya doğrulanabilir PGP/SSH imzası + baş denetçinin tarihli imzası; tek başına GitHub yorumu yetmez; rapor SHA-256'sı DEC'e yazılır (K5 §4 madde 3, 8).
4. **S4 — Geçerlilik süresi: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). Olay **ve** süre, hangisi önce gelirse: dağıtılan SHA, `pilot.env`, systemd birimi, nginx yapılandırması veya eşik dosyası değişirse onay düşer (yamalar S5); en geç **90 gün** sonra yeniden değerlendirme (açık riskler, denetim bulguları, olay günlüğü) ve onayın uzatılması veya yenilenmesi; tam K4 koşusu o değerlendirmede gerekirse kararlaştırılır.
5. **S5 — Kod yaması: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). İki şerit. *Hafif yama* (hata düzeltmesi, metin/arayüz, güvenlik sınırına dokunmayan küçük kod): PR + CI tam paket + dağıtım sonrası S0 duman testi ve rollback hazırlığı + sahibin DEC-0034 issue'suna kendi hesabıyla "yama kabul: SHA …" yorumu; DEC'e ek kayıt, onay sürer. *Yeni karar* (K2 kimlik/veri ayrımı, eşzamanlılık/bellek sınırları, HA yapısı, LLM veri akışı, systemd/nginx güvenlik ayarları): etkilenen K4 senaryoları yeniden koşulur, denetçiye bildirilir, yeni DEC veya DEC değişikliği. Hangi dosyaların ikinci şeride girdiği DEC'te dosya listesiyle sabitlenir. *Acil güvenlik yaması*: sahibin sohbetteki açık onayıyla önce dağıtılabilir; kayıt en geç 1 iş günü içinde uygun şeritte tamamlanır.
6. **S6 — HA düzeyi: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor. Süreç arızası: tek makinede 2 Uvicorn örneği (aktif-aktif), nginx `hash $remote_user consistent`, örnek başına `MAX_ACTIVE=2`, RTO ≤ 30 s, çöken örnekteki oturumların kaybı kabul. Makine arızası kapsam dışı (K4 D7, K5 tehdit modeli §7).
7. **S7 — DEC dili: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). Alan adları İngilizce (önceki DEC'lerle biçim tutarlılığı), içerik Türkçe (AGENTS.md §3).
8. **S8 — `sources/PROJECT_STATE.md`: VERİLDİ — tarihsel.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). Dosya kendini "Historical / Subsystem Project State" diye tanımlar; kanonik durum kökteki `PROJECT_STATE.md`'dir (AGENTS.md §1). DEC-0034 kök dosyaya bağlanır; DEC-0033'ün atfı değiştirilmez, DEC-0034'e "DEC-0033'ün `sources/PROJECT_STATE.md` atfı tarihseldir" notu düşülür.
9. **S9 — Askıya alma yetkisi: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). *Proje sahibi*: her an askıya alır ve yeniden açar (#369'a kendi yorumu). *İşletmeci*: yalnız etkin güvenlik olayında hemen durdurur, aynı gün sahibe bildirir; yeniden açma kararı sahibin. *Dış denetçi*: doğrudan askıya alamaz; canlıda yazılı yeni `CRITICAL` bulgu → statü `CONDITIONAL`, sahip 2 iş günü içinde askıya alma veya düzeltmeye kadar kontrollü sürdürme kararını gerekçeyle kaydeder.
10. **S10 — LLM dış çıkışı: VERİLDİ (SK-14).** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor. Veri kapsamı, bildirim, sözleşme ön koşulu ve anahtar prosedürü `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §0 SK-14'te. Hedef uç nokta ve zaman aşımı K1/uygulamada kesinleşir.

11. **S11 — "Tam kapanış" tanımı: VERİLDİ (A1 düzeyi).** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (üçüncü kişi diliyle aktarım onay sayılmaz; ayrı onay yorumu §8 S2 kuralına göre bekleniyor). Tanım: 13 bulgu `ADEQUATE` + genel `RECOMMEND_APPROVAL` + insan karar kaydı; 35 test A4'e aittir ve üretim A2–A4'e bağlanmaz (§2.6). K5 SK-5 ile aynı karardır.

**SK-6 — A1 ön koşulunun DEC-0034 gerekçesi: VERİLDİ.** Proje sahibi, 4 Aralık 2026, sohbette; sahibin kendi kaydı bekleniyor (S2). Gerekçe **kurumsal güvence**dir: projenin güvenlik olgunluğu, üretime geçmeden önce iki alanda da (K5a üretim servisi, K5b M3/WP7 A1) bağımsız dış denetimle gösterilmelidir. Teknik bağımlılık gerekçesi değildir: `qit_solver` M3/WP7 koduna bağlı değildir ve A1'in en iyi sonucu yalnız A2 sentetik ortamını yetkilendirir. İddia tavanı: A1 kapanışı M3/WP7 çalışma zamanının güvenli olduğunu veya A2–A5'i yetkilendirdiğini iddia etmez (SK-5).

Kapanmış soru: **A1** için tam kapanış gerekli (sahip kararı, 4 Aralık 2026); DEC-0034 `Prerequisite` alanı A1 insan karar kaydını ve tam kapanış kanıtını bağlar. Tam kapanışın tanımı S11'de verilmiştir (A1 düzeyi).

---

## 9. Atıf doğrulaması

Bu belgedeki dosya:satır atıfları `git show origin/main:<yol> | sed -n '<satır>p'` ile, GitHub atıfları `gh` ile kontrol edildi (taban `f10af4d`). Doğrulanamayan durum bilgileri metinde [V] ile işaretlidir (K2 ve K4 alt oturumlarının ilerlemesi yalnız oturum notlarında; depoda değil). K5 belgesine yapılan atıflar `origin/main` `0ad2c67` üzerinde doğrulandı.
