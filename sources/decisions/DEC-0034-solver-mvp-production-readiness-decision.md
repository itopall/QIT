# DEC-0034 — Solver MVP Production Readiness Decision

> **DRAFT — İNSAN ONAYI BEKLİYOR.** Bu dosya bir karar **değildir**. Karar metni, kanıtlar, SHA'lar ve onay kaydı boştur (`[DOLDUR]`). `PRODUCTION_READINESS` değeri verilmemiştir; hiçbir üretim onayı, `ACCEPT` veya hazır beyanı içermez. Dört kanıtın (yük, ağ UAT'ı, rollback, dış denetim) hiçbiri henüz üretilmemiştir; durum için bkz. [`docs/reports/K6_EVIDENCE_TABLE.md`](../../docs/reports/K6_EVIDENCE_TABLE.md). Bu taslağın PR'ının merge'ü **onay sayılmaz** (K6 hazırlık belgesi §8 S2).

- **Status:** `DRAFT / PROPOSED / PENDING_HUMAN_APPROVAL`
- **PRODUCTION_READINESS:** `[DOLDUR]` (`READY` | `CONDITIONAL` | `NOT_READY`; kanıtlar tamamlanmadan `READY` yazılamaz — hazırlık belgesi §2)
- **Decision Date:** `[DOLDUR]` (sahibin nihai onay kaydının tarihi)
- **Scope:** `[DOLDUR]` (§5 geçerlilik sınırlarına atıfla)
- **Deployed Code SHA:** `[DOLDUR]` (40-hex; dört kanıtın üretildiği SHA)
- **Repository Base:** `ef80c08f44e1c547e53043afe4ef58f7aa3b1ced` (taslağın yazıldığı `origin/main`; nihai PR'da yeniden doğrulanacak)
- **Approvers:** `[DOLDUR]` (proje sahibi — kendi onay yorumunun bağlantısı; dış denetçi — rapor/imza bağlantısı)
- **Prerequisite:** K1–K6 kapıları (#361, #366, #364, #372, #367, #369) ve A1 insan karar kaydı + 13 bulgu `ADEQUATE` + genel `RECOMMEND_APPROVAL` kanıtı (dosya + SHA-256) `[DOLDUR]`. A1 düzeyinde tam kapanış tanımı: sahip kararı, K6 §8 S11 / K5 SK-5 (onay: #369 yorumu 7461025194, #367 yorumu 7461024894). 35 test A4'e aittir, koşul değildir.
- **Governing / Related:** #357, #361, #364, #366, #367, #369, #372; Issue #66 yorumu 6849523822; DEC-0031; DEC-0033; `docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`; [`K6_PRODUCTION_APPROVAL_PREPARATION.md`](../../docs/reports/K6_PRODUCTION_APPROVAL_PREPARATION.md); [`K6_EVIDENCE_TABLE.md`](../../docs/reports/K6_EVIDENCE_TABLE.md); `K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md`; `K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md`; `K5_PRODUCTION_THREAT_MODEL.md`
- **Valid Until / Re-review Date:** `[DOLDUR]` (S4: olay veya süre, hangisi önce; en geç 90 gün)
- **Next gate:** `[DOLDUR]`

---

## 1. Context

`[DOLDUR]` — Pilot `READY` (Issue #66 yorumu 6849523822) yalnız yerel pilot içindir ve üretimi onaylamaz. Üretim hazırlığı #357 altında K1–K6 kapılarıyla izlenir. Bu bölüm kanıtlar tamamlandıktan sonra yazılır.

## 2. Decision

`[DOLDUR]` — `PRODUCTION_READINESS` değeri ve tek cümlelik hüküm. Kural (S1): yalnız `READY` dağıtıma izin verir; `CONDITIONAL` = kanıtlar tam ama adlı bir koşul açık; `NOT_READY` = en az bir kanıt eksik veya `FAIL`. Dört kanıttan biri eksikse `READY` yazılamaz.

## 3. Evidence

`[DOLDUR]` — Her satır: kanıt | protokol + mühür SHA | kod SHA | ham çıktı yolu | SHA-256 | ortam | UTC tarih | yürüten | sonuç. Kanıtların hepsi **aynı dağıtım SHA'sında** olmalı; farklıysa fark ve etkisi denetlenmiş ve kayda geçmiş olmalı (hazırlık belgesi §2.1). Geçmiş pilot/UAT kanıtı bu kapının yerine geçmez.

| Kanıt | Protokol + mühür SHA | Kod SHA | Ham çıktı yolu | SHA-256 | Ortam | UTC tarih | Yürüten | Sonuç |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Yük testi (K4) | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` |
| Ağ UAT'ı (K4) | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` |
| Rollback provası (K4) | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` |
| Dış denetim K5a (üretim servisi) | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | — | `[DOLDUR]` | `[DOLDUR]` (denetçi) | `[DOLDUR]` |
| Dış denetim K5b (M3/WP7 A1) | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | `[DOLDUR]` | — | `[DOLDUR]` | `[DOLDUR]` (denetçi) | `[DOLDUR]` |

Manifestin SHA-256'sı: `[DOLDUR]`. K5a ve K5b raporlarının SHA-256'ları (SK-1): `[DOLDUR]`.

## 4. Code and Configuration Identity

`[DOLDUR]` — Dağıtım SHA'sı, yapılandırma dosyaları (`pilot.env`, systemd birimi, nginx yapılandırması, eşik dosyası) ve her birinin SHA-256'sı. **Bu dosyalardan biri değişirse karar düşer** (DEC-0024/DEC-0026 deseni); yama yolları §10'dadır (S5).

## 5. Validity Limits

`[DOLDUR]` — Her satır ölçülebilir olmalı; boş satırla `READY` yazılamaz. Kaynak şablon: hazırlık belgesi §4.

| Sınır | Değer |
| --- | --- |
| Adlı kullanıcı sayısı | ≤ `[DOLDUR]` (sahip hedefi: 10 pilot kullanıcı) |
| Eşzamanlı çözüm / worker | ≤ `[DOLDUR]` / `[DOLDUR]` |
| Eşzamanlı LLM isteği | ≤ `[DOLDUR]` |
| Çözüm başına bellek (`RLIMIT_AS`) | `[DOLDUR]` MiB |
| Çözüm süresi (varsayılan / üst sınır) | `[DOLDUR]` s / `[DOLDUR]` s |
| Erişim | Yalnız iç ağ / WireGuard: `[DOLDUR]` |
| Kimlik doğrulama | Bireysel Basic Auth + TLS (sürüm `[DOLDUR]`) |
| Veri saklama | Kapalı (doğrulama yöntemi: `[DOLDUR]`) |
| LLM dış çıkışı | Açık (sahip kararı, SK-14 koşullarıyla); hedef uç nokta `[DOLDUR]`, veri sınırı `[DOLDUR]`, zaman aşımı `[DOLDUR]` s, kapatma yolu `[DOLDUR]` |
| Yüksek erişilebilirlik | Süreç arızası, 2 örnek, RTO ≤ 30 s (S6; K4 D7 / K5 SK-3); ölçülen değer `[DOLDUR]` |
| Dağıtım SHA'sı | `[DOLDUR]` (farklı SHA = yeniden değerlendirme) |
| Geçerlilik sonu / yeniden denetim | `[DOLDUR]` (olay **veya** en geç 90 gün, hangisi önce; S4) |
| Kapsam dışı | `[DOLDUR]` (bkz. §7) |

## 6. Open Exceptions and OPERATOR_REPORTED Items

`[DOLDUR]` — Artefaktla desteklenmeyen operatör beyanları ve kabul edilen istisnalar. `OPERATOR_REPORTED` adımlar `PASS` sayılmaz.

## 7. What This Decision Does Not Approve

`[DOLDUR — kanıtlarla birlikte kesinleştirilecek]`. Taslak çerçeve (hazırlık belgesi §5, §2.6):

- Kuantum avantajı iddiası ve kuantum çözücüler.
- Dış internet erişimi; kalıcı veri saklama; sınır dışı kullanıcı sayısı.
- M3/WP7 çalışma zamanının güvenli olduğu veya A2–A5 aşamalarının yetkilendirildiği: A1 kapanışı yalnız A1 tasarım kapısının denetimden geçtiğini gösterir; 35 test A4'e aittir.

## 8. Audit Findings and Accepted Residual Risks

`[DOLDUR]` — K5a/K5b bulguları, her bulgunun kapanışı (kapatan PR veya kabul edilen artık risk), sahibin kabul ettiği artık riskler. Açık `NON_BLOCKING` bulgular `READY`'yi engellemez ama burada açık risk olarak yazılır (S1, SK-11). Not: ajan-yazılı onay yorumunu insanın yazdığından ayıran tek iz nottur; bu kabul edilen risk K5 denetimine bildirilir (S2).

## 9. Alternatives Considered

`[DOLDUR]` — ör. `CONDITIONAL` ile dağıtım, kapsam daraltma, erteleme.

## 10. Invalidation, Suspension and Withdrawal

`[DOLDUR — onaylanan hâli]`. Hazırlık belgesi §6 ve §8 S4, S5, S9 ile uyumlu çerçeve:

- **Otomatik `SUSPENDED` tetikleri:** çalışan kodun SHA'sı `Deployed Code SHA`'dan farklı; §5 sınırlarından biri aşıldı; kritik dış denetim bulgusu veya yeni güvenlik açığı; rollback başarısız; kullanıcılar arası veri sızıntısı veya saklanmaması gereken verinin saklandığı tespiti; `Valid Until / Re-review Date` geçti.
- **Yetki (S9):** proje sahibi her an askıya alır ve yeniden açar; işletmeci yalnız etkin güvenlik olayında hemen durdurur ve aynı gün bildirir; dış denetçi doğrudan askıya alamaz (canlıda yazılı yeni `CRITICAL` bulgu → statü `CONDITIONAL`, sahip 2 iş günü içinde karar kaydeder). Ajan yalnız tespit eder ve önerir.
- **Kod yaması (S5):** hafif yama / yeni karar şeritleri ve acil güvenlik yaması istisnası; hangi dosyaların ikinci şeride girdiği `[DOLDUR]` (dosya listesi).
- **Biçim:** DEC-0034 başlığına `SUSPENDED (<tarih>, <issue>)` satırı eklenir, gövde değişmez; kalıcı geri çekme veya yeniden onay yeni DEC ile (`WITHDRAWN`, `SUPERSEDED_BY_DEC-NNNN`).

## 11. Canonical Documents to Update

DEC-0034 `origin/main`'e girdikten sonra, **ayrı PR** ile (hazırlık belgesi §7): `PROJECT_STATE.md`, `PROJECT_STATUS.md`, `SESSION_HANDOFF.md`, `README.md`, `deploy/pilot/PILOT_OPERATIONS_GUIDE.md`. `sources/PROJECT_STATE.md` tarihseldir (S8); DEC-0034 kök `PROJECT_STATE.md`'ye bağlanır ve DEC-0033'ün `sources/PROJECT_STATE.md` atfı tarihseldir. Tarihsel belgeler (S5A raporu, DEC-0024, DEC-0026, DEC-0031, DEC-0033, Issue #66 kararı) değişmez.

## 12. Relationship to Prior Decisions

`[DOLDUR]` — Issue #66 pilot kararı, DEC-0024/DEC-0026 `PRODUCTION_NOT_AUTHORIZED`, DEC-0031 §5.2, DEC-0033, S5A `GO`. DEC-0025 numarası izlenmeyen yerel hassas girdiye aittir; boşluğu doldurulmaz.

## 13. Approval Record

`[DOLDUR]` — **Henüz onay yoktur.** Nihai onay (S2): DEC-0034 PR'ının proje sahibince merge'ü **ve** #369'a sahibin ayrı onay yorumu (sahibin kendi yazdığı ya da "Bu yorumu İlker bana yazdırdı" notu, tarih ve oturum rolüyle birinci tekil şahıs yazılmış koordinatör yorumu). Dış denetçi imzası (S3/SK-9): kurumsal antetli rapor veya doğrulanabilir PGP/SSH imzası + baş denetçinin tarihli imzası; tek başına GitHub yorumu yetmez. Üçüncü kişi diliyle aktarım onay değildir. Merge yalnız insan operatörün işidir.

- Proje sahibi onay yorumu: `[DOLDUR]`
- DEC-0034 PR merge kaydı: `[DOLDUR]`
- Dış denetçi imza bağlantısı: `[DOLDUR]`
