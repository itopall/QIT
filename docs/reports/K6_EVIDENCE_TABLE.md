# K6 — Üretim Onayı Kanıt Tablosu (İskelet) (#369)

- **Durum:** `DRAFT / EVIDENCE_PENDING` — bu belge bir karar değildir; hiçbir kapıyı kapalı göstermez, üretim onayı vermez veya önermez.
- **Doğrulama tabanı:** `origin/main` `ef80c08f44e1c547e53043afe4ef58f7aa3b1ced` (PR #419 merge commit'i), 7 Aralık 2026.
- **K1 güncellemesi:** §1, 14 Aralık 2026'da `origin/main` `b9d01bf` (PR #454 merge commit'i) ile güncellendi; #361 CLOSED. Diğer bölümler 7 Aralık tabanındadır.
- **İzlenen iş:** #369 (K6), üst iş #357. Kapı issue'ları: #361 (K1), #366 (K2), #364 (K3), #372 (K4), #367 (K5).
- **Yazan:** yürütücü ajan (Claude). İnceleme koordinatörün, onay ve merge insan operatörün işidir.
- **Bağlı belgeler:** [`K6_PRODUCTION_APPROVAL_PREPARATION.md`](K6_PRODUCTION_APPROVAL_PREPARATION.md) (§2 kontrol listesi, §4 sınırlar), DEC-0034 iskeleti: `K6_PRODUCTION_APPROVAL_PREPARATION.md` §5 (DEC dosyası kanıtlar tamamlanınca ayrı dal ve taslak PR ile yazılır).

## 0. Nasıl okunur

Her satır, ilgili kapı issue'sunun **Kabul ölçütü** (K1–K5) veya K6 hazırlık belgesinin §2 kontrol listesinden (K6) bir maddesidir. Satırlar bu tablonun yazıldığı gün `gh issue view` ve `gh pr view` ile doğrulanmıştır. 7 Aralık'ta beş kapı issue'sunun (#361, #366, #364, #372, #367) hepsi **OPEN** idi; #361 14 Aralık 2026'da CLOSED oldu (bkz. §1).

**Durum sözlüğü (yalnız bunlar kullanılır):**

| Durum | Anlamı |
| --- | --- |
| `KANIT_BEKLİYOR` | Kanıt henüz üretilmedi (sunucu koşusu, imza, rapor, mühür vb.). |
| `KISMEN_KOD_BİRLEŞTİ` | İlgili kod/belge PR'ı `origin/main`'de (merge SHA doğrulandı); ölçütün kendisi (test eşlemesi, sunucu ölçümü, karar) henüz kanıtlanmadı. Kapanış sayılmaz. |
| `ONAY_KAYDI_MEVCUT` | Sahibin onay yorumu mevcut (S2 kuralı); bu bir karar kaydıdır, ölçütün kanıtı değildir. |
| `KARAR_BEKLİYOR` | Sahip veya denetçi kararı/kaydı gerekiyor. |
| `DOĞRULANAMADI` | Bu tablo yazılırken depodan veya GitHub'dan doğrulanamadı. |

`KAPANDI` durumu bilerek **yoktur**: bu iskelet hiçbir satırı kapalı gösteremez. Bir satır ancak kanıt (PR, commit, issue yorumu, SHA-256) bağlandıktan ve koordinatör incelemesinden sonra, ayrı bir PR ile güncellenir.

Kanıt yeri sütunundaki `[BAĞLANACAK]` değeri, kanıtın henüz var olmadığını gösterir; tahminle doldurulmaz.

## 1. K1 — Boyutlandırma (#361, CLOSED 14 Aralık 2026)

Issue'nun kapanışı proje sahibinin kararıdır (#361 kapanış yorumu, 14 Aralık 2026). Satırlar yine durum sözlüğüyle okunur; `KAPANDI` yoktur. Kanıt sınıfı `AGENT_REPORTED`: sunucuda hiçbir şey koşulmadı, yük, RTO ve bellek davranışı K4'te ölçülür.

| # | Kapanış ölçütü | Gereken kanıt | Kanıtın yeri | Durum |
| --- | --- | --- | --- | --- |
| K1-1 | Onaylı yük hedefi #357'de yazılı | Sahibin onay yorumu + #357 kapsam tablosunda güncel yük hedefi | Sahip onayı: #357 yorumu 7460338782 (K1 kararları 7460050031). #357 gövde tablosundaki "Yük hedefi" satırı 14 Aralık 2026'da güncellendi: 10 kullanıcı, en çok 4 eşzamanlı çözüm, örnek başına 5 bekleyen | `ONAY_KAYDI_MEVCUT` (yük hedefi yazılı; değerler tahmin, K4'te ölçülür) |
| K1-2a | Seçilen worker/eşzamanlılık/bellek yapılandırması DEC kaydında gerekçesiyle | K1 için `sources/decisions/DEC-*` kaydı | `sources/decisions/DEC-0035-k1-production-sizing.md`, `ACCEPTED / CANONICAL_DECISION_RECORDED`, PR #454 merge `b9d01bf` (sahibin açık izniyle merge; ayrı koordinatör incelemesi yapılmadı) | `ONAY_KAYDI_MEVCUT` |
| K1-2b | Task 20–22 testleri geçer; yeni tavanlar testli | CI/yerel koşu çıktısı + tavanları sınayan testler | Kod PR'ları: #365 (`37c3591`, LLM olay döngüsü + LLM tavanı), #396 (`7a5a344`, iki örnekli HA), #405 (`483e502`, `Retry-After`, `num_workers`/`time_limit` tavanı, `IMPORT_BUSY` ayrımı), #411 (`a9ce223`, çözüm kuyruğu ve kullanıcı başına tek çözüm), #414 (`c4930b5`, 40 sn tavan), #415 (`0732d1b`, WireGuard erişim), #451 (`89b4f94`, `RLIMIT_AS` 1 GiB), #453 (`741c9ec`, `num_workers` ≤ 2). Testler: `tests/test_k1_*.py`; #453 ve #454 head'lerinde `pytest-fast` SUCCESS; `systemd-analyze verify` yerelde çıkış 0 (#361 yorumu 7690193374). Birleşik `main`'de tam kapı koşusu bu tabloda **yeniden koşulmadı** | `KISMEN_KOD_BİRLEŞTİ` |
| K1-3 | K4 yük testi eşikleri K1'den türetilir | K4 protokolünde K1 kararlarından doldurulmuş eşikler, mühürlü | K4 protokolü `DRAFT — NOT SEALED`; bazı eşikler `null` (bkz. K4-1). `DEC-0035` §7: protokol mühürden önce `num_workers` 2, kuyruk 5 / 60 sn ve bellek bütçesini işler | `KANIT_BEKLİYOR` |
| K1-4 | (Açık kalemler, #361'in 6 Aralık yorumu) hız sınırının canlıya alınması/VPN SNAT, kullanıcı başına kota, `MAX_ROWS`, tavan değerleri ve reddet/kırp | Sahip kararı kaydı | 6 Aralık kararları: #357 yorumu 7460050031 (tavanlar ve reddetme, kuyruk, `MAX_ROWS = 100`, kullanıcı başına 1 çözüm), onay 7460338782; WireGuard ile SNAT yok, IP başına sınır değişmez (#357 yorumu 7460269285); `num_workers` ≤ 2 (#361 yorumu 7689804129). Hepsi `DEC-0035` §2'de | `ONAY_KAYDI_MEVCUT` |

## 2. K2 — Bireysel kimlik ve veri ayrımı (#366, OPEN)

Kabul ölçütü: aşağıdaki negatif testlerin CI'da geçmesi. `tests/test_k2_*.py` ve ilgili mevcut dosyalar var; **ölçüt–test eşlemesi bu iskelette yapılmadı** ve "CI'da geçer" kanıtı satır başına bağlanmadı.

| # | Kapanış ölçütü | Gereken kanıt | Kanıtın yeri | Durum |
| --- | --- | --- | --- | --- |
| K2-1 | Kimlik modu açıkken başlık yok/boş/geçersiz/çift → fail-closed | Adlandırılmış test + CI koşusu | Aday: PR #387 (`767252e`; "#366 tasarım 1–7"). Test adı eşlemesi `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-2 | TCP'den gelen `X-QIT-User` yok sayılır/reddedilir; Unix soketinden gelen kabul | Adlandırılmış test | Aday: PR #387, #396 (Unix soketi). Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-3 | A'nın çereziyle B: `approve`, `decision/*`, `export`, `editor/state`, `editor/canonical` uçlarından A'nın verisi gelmez | Uç başına test | Aday: PR #387. Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-4 | A'nın 8 oturumu B'yi engellemez; oturum çoğaltması B'nin epoch/generation kaydını silmez | Test | Aday: PR #387. Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-5 | Sunucunun vermediği/bozuk çerez reddedilir | Test | Aday: PR #373 (`3dc0894`, çerez sertleştirmesi), #387. Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-6 | Pilot profilinde gerçek Uvicorn sürecinde `Secure` bayrağı | Gerçek süreç testi | Aday: PR #373, #387. Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-7 | nginx şablonu: `X-QIT-User $remote_user` server düzeyinde, location'larda `proxy_set_header` yok | Şablon statik denetimi | Aday: PR #387; şablonlar `deploy/pilot/`. Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-8 | İptal edilen kullanıcı adının yeniden kullanımı senaryosu (veya yeniden başlatmada deponun boşaldığının kanıtı) | Senaryo testi veya sunucu kanıtı | Hesap yaşam döngüsü belgesi: PR #404 (`68bf299`) — belge, kanıt değil. #366 son yorumu: "çıkış ve askıya alma yok" | `KANIT_BEKLİYOR` |
| K2-9 | LLM: izin listesi dışı sağlayıcı 422; izin kapalıyken dış çağrı yok; sağlayıcı isteğinde kullanıcı adı/çerez/oturum kimliği yok; hatada anahtar/ham yanıt sızmaz | Test | PR #395 (`4de4ad3`, LLM veri çıkışı denetimleri), #397 (`89cbcb5`), #385 (`069fc3c`, alt süreç ortamı). Eşleme `[BAĞLANACAK]` | `KISMEN_KOD_BİRLEŞTİ` |
| K2-10 | (Açık kalemler, #366 son yorumu) hesap açılış bildirimi `[KARAR-n]` yerleri; `QIT_LOG_HASH_KEY` pilot env örneğinde yok | Sahip kararı + düzeltme | PR #404 bunları açık olarak işaretler; kapanış kaydı bulunamadı. Aday PR #422 (açık, merge edilmedi): `QIT_LOG_HASH_KEY` şablonu ve zorunluluğu | `KARAR_BEKLİYOR` |

## 3. K3 — İşletim asgarisi (#364, OPEN)

| # | Kapanış ölçütü | Gereken kanıt | Kanıtın yeri | Durum |
| --- | --- | --- | --- | --- |
| K3-1 | Birim testleri: `/ready` durumları, yanıt alan beyaz listesi, `ExecutionFailure.kind` başına tek olay satırı, `X-Request-ID`, birim dosyası statik denetimi (`StartLimit*`, `OnFailure=`, `OOMPolicy=`) | Test koşusu | PR'lar: #368 (`f4c1ea5`), #398 (`a4dbb04`), #402 (`e63e2fa`), #406 (`f5a632e`). Testler: `tests/test_k3_*.py`. Tam kapı koşusu bu tabloda **yeniden koşulmadı** | `KISMEN_KOD_BİRLEŞTİ` |
| K3-2 | Sunucu provaları: `kill -9` → yeniden başlatma ve `/ready` 200 ≤ 5 s; 6 ardışık çöküş → birim `failed` + `qit-alert@`; düşük `MemoryMax` ile cgroup OOM → `oom_kill` arttı, ana süreç ayakta, alarm; `kill -STOP` → 3 dk içinde alarm; kısa ömürlü sertifika alarmı; disk eşiği alarmı; merkezi hedefte günlük satırı; temiz makinede yedekten kuru | Sunucu koşusu çıktıları (K4 kanıt paketine bağlı) | `[BAĞLANACAK]` — sunucu henüz alınmadı, hiçbiri koşulmadı (#364 son yorumu: "Sunucuda hiçbir şey koşulmadı") | `KANIT_BEKLİYOR` |
| K3-3 | Rollback provası K4'te; ölçümler K4'te listeli | Bkz. K4-5 | Bkz. K4-5 | `KANIT_BEKLİYOR` |
| K3-4 | (Açık, #364 son yorumu) sahibin 7 sorusu, HA modeli kararı, eşikler öneri | Sahip kararı kaydı | Sahip K4 D7 / K5 SK-3 onayları HA düzeyini (2 örnek, RTO ≤ 30 s) kaydeder (#372 yorumu 7461024576, #367 yorumu 7461024894); 7 sorunun tamamının kapandığı bu turda **doğrulanamadı** | `DOĞRULANAMADI` |

## 4. K4 — Kanıt: yük, ağ UAT'ı, rollback (#372, OPEN)

Protokol `docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md`: `DRAFT — NOT SEALED`. Birleşmiş taslak/araç PR'ları: #374 (`abf5b7d`), #401 (`d07dd8b`). Bunlar mühür **değildir**; gerçek koşu yoktur.

| # | Kapanış ölçütü | Gereken kanıt | Kanıtın yeri | Durum |
| --- | --- | --- | --- | --- |
| K4-1 | Protokol koşudan önce birleşti (mühür) | Eşikleri ve dondurulmuş girdileri dolduran **ayrı** protokol PR'ı + merge SHA (mühür) | Mühür SHA: `[BAĞLANACAK]`. Mevcut taslak mühürsüz | `KANIT_BEKLİYOR` |
| K4-2 | Koşu test edilen SHA'da; `RELEASE` dosyası eşleşen sunucuda | `RELEASE` dosyası + dağıtım SHA'sı kaydı | `[BAĞLANACAK]` — sunucu yok | `KANIT_BEKLİYOR` |
| K4-3 | `verdicts.json` analizle türetildi; S0–S11 hepsi `PASS` | `scripts/analyze_k4.py` çıktısı, ham JSONL, SHA-256 manifest | `[BAĞLANACAK]` — gerçek koşu yok; araç testleri (`tests/test_k4_tooling.py`) koşu kanıtı değildir | `KANIT_BEKLİYOR` |
| K4-4 | Her UAT katılımcısının zorunlu adımları `PASS`; sonuç dosyası SHA'ları katılımcının kendi yorumuyla issue'da | ≥ 3 katılımcı (≥ 2 gerçek son kullanıcı), ≥ 2 bireysel hesap, K2 izolasyon senaryosu; katılımcı yorumları (D10) | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K4-5 | Rollback ölçümleri eşik içinde (gerçek sunucuda, kayıtlı tarihte; çalışan SHA beklenen önceki SHA) | `scripts/k4_rollback_probe.py` zaman çizelgesi + ham kayıt | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K4-6 | Manifest SHA'ları doğrulanabilir; sır ve kişisel veri yok | `sha256sum` manifesti; ham arşiv `/home/vest/qit_archives/` (D14) | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K4-7 | Sapmalar denetim belgesinde | `docs/reports/K4_RESULT_AND_CLAIM_AUDIT.md` | Dosya `origin/main`'de **yok** | `KANIT_BEKLİYOR` |
| K4-8 | Sahip kararları D6–D14 onayı | Sahibin onay yorumu | #372 yorumu 7461024576 (6 Aralık 2026, 16:46 UTC; S2 kuralına göre ajan-yazılı onay, notla işaretli) | `ONAY_KAYDI_MEVCUT` (yalnız karar kaydıdır, kanıt değildir) |
| K4-9 | Çalıştırma onayı (D15, ayrı ve açık) | Ayrı çalıştırma onayı bağlantısı | `[BAĞLANACAK]` — verilmedi | `KARAR_BEKLİYOR` |

## 5. K5 — Bağımsız dış denetim (#367, OPEN)

Hazırlık: PR #371 (`2394d64`), #375, #378, #394, #400 (`2a1ea1d`, paket yol listesi + SHA-256 manifest betiği); **dondurma yapılmadı**. Hazırlık belgeleri kanıt değildir.

| # | Kapanış ölçütü | Gereken kanıt | Kanıtın yeri | Durum |
| --- | --- | --- | --- | --- |
| K5-1 | İmzalı K5a raporu ve bağımsızlık beyanı; rapor dondurulmuş SHA'yı ve tehdit modelini kapsıyor | Rapor dosyası + SHA-256; imza (S3/SK-9: kurumsal antetli rapor veya doğrulanabilir PGP/SSH imzası + baş denetçinin tarihli imzası; tek başına GitHub yorumu yetmez) | `[BAĞLANACAK]`. Denetçi seçimi: `DOĞRULANAMADI` (bu turda kayıt bulunamadı) | `KANIT_BEKLİYOR` |
| K5-2 | Her `BLOCKER_FOR_K6` bulgu kapatılmış ve kanıtı bağlı | Bulgu listesi + kapatan PR'lar/kabul edilen artık risk | `[BAĞLANACAK]` — denetim başlamadı | `KANIT_BEKLİYOR` |
| K5-3 | Rapor SHA-256'sı K6 DEC kaydında | DEC-0034 §3 (iskelet: K6 hazırlık belgesi §5) | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K5-4 | A1 statüsü yalnız insan karar kaydıyla değişir (ör. `A1_ACCEPTED_A2_NOT_AUTHORIZED`) | A1 insan karar kaydı (bağlantı) | `[BAĞLANACAK]`. A1 paketi: `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`; A1 statüsü bu turda değişmedi | `KANIT_BEKLİYOR` |
| K5-5 | K5b: 13 bulgu (`A1-F-001`–`A1-F-013`) her biri bağımsız denetçi tarafından `ADEQUATE` + genel `RECOMMEND_APPROVAL` (K6 §2.6) | K5b imzalı raporu (dosya + SHA-256) | `[BAĞLANACAK]`. 35 test A4'e aittir, koşul değildir (K6 §2.6, SK-5) | `KANIT_BEKLİYOR` |
| K5-6 | K5a ve K5b raporlarının her ikisinin SHA-256'sı (SK-1) | İki rapor SHA-256'sı | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K5-7 | Sahip kararları SK-0…SK-15 onayı | Sahibin onay yorumu | #367 yorumu 7461024894 (6 Aralık 2026, 16:46 UTC) ve A1 kararı #367 yorumu 7414002987 (4 Aralık 2026) | `ONAY_KAYDI_MEVCUT` (karar kaydıdır, kanıt değildir) |

## 6. K6 — Ortak kurallar ve onay kayıtları (K6 hazırlık belgesi §2.1, §8)

| # | Ölçüt | Gereken kanıt | Kanıtın yeri | Durum |
| --- | --- | --- | --- | --- |
| K6-1 | Dört kanıt (yük, ağ UAT'ı, rollback, dış denetim) **aynı dağıtım SHA'sında** (farklıysa fark denetlenmiş) | Dağıtım SHA'sı (40-hex) ve her kanıttaki kod SHA'sının karşılaştırması | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K6-2 | Her ham dosya için SHA-256 manifesti; manifestin kendi SHA-256'sı DEC'e yazılır | `sha256sum` manifesti + SHA-256 | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K6-3 | Ortam kaydı (donanım, OS/çekirdek, Python/paket, nginx/TLS, yapılandırma SHA-256'ları; sırlar maskeli) | Ortam kaydı | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K6-4 | UTC başlangıç–bitiş, `run_id`, yürüten, koşu onayı bağlantısı; sapma kaydı; `OPERATOR_REPORTED` ayrımı | Koşu kaydı | `[BAĞLANACAK]` | `KANIT_BEKLİYOR` |
| K6-5 | Geçmiş kanıt istisnası yok (UAT-17 türü tarihsel kanıt kapının yerine geçmez) | — (olumsuz kural) | Kural: K6 hazırlık belgesi §2.1 | `KANIT_BEKLİYOR` (kanıt üretilmedi) |
| K6-6 | §4 geçerlilik sınırları tablosunda boş satır kalmadı | Doldurulmuş tablo | Sayılar K1/K4 çıktılarına bağlı; DEC-0034 iskeleti §5'te (K6 hazırlık belgesi §5) boş | `KANIT_BEKLİYOR` |
| K6-7 | K6 sahip kararları S1–S11 onayı | Sahibin onay yorumu | #369 yorumu 7461025194 (6 Aralık 2026, 16:46 UTC) ve onay kaydı kuralı değişikliği #369 yorumu 7460372143 | `ONAY_KAYDI_MEVCUT` (nihai onay değildir; yorumun kendi notu) |
| K6-8 | Dış denetçi imzası (S3/SK-9) | İmzalı rapor | Bkz. K5-1 | `KANIT_BEKLİYOR` |
| K6-9 | Nihai onay: DEC-0034 PR'ının sahibince merge'ü **ve** #369'a ayrı onay yorumu | Merge kaydı + onay yorumu | `[BAĞLANACAK]` — verilmedi; ajan bu satırı dolduramaz | `KARAR_BEKLİYOR` |

## 7. Özet

- Kapı issue'ları: #361 14 Aralık 2026'da CLOSED (sahip kararı; sunucu ölçümü K4'te); #366, #364, #372, #367 OPEN. Hiçbir kapı bu tabloyla kapanmış sayılmaz.
- Kodun büyük kısmı `origin/main`'de (yukarıdaki PR'lar); ancak ölçütlerin gerektirdiği **sunucu koşuları, mühür, UAT, rollback provası, dış denetim raporları ve K6 nihai onayı henüz yok.**
- `PRODUCTION_READINESS` değeri bu tablodan türetilemez; mevcut durumda dört kanıttan hiçbiri üretilmediği için K6 hazırlık belgesi §2 uyarınca `READY` yazılamaz.
- Bu tablonun güncellenmesi, kanıt üretildikçe ve koordinatör incelemesinden geçtikçe ayrı PR'larla yapılır.
