# WP7 güvenlik izlenebilirlik matrisi

**Kapsam:** Issue #102 tasarım incelemesi. `ALIGNED` belge tasarımının normu ele aldığı anlamına gelir; uygulama/kabul kanıtı değildir. DEC-0025: `UNVERIFIED_LOCAL_INPUT` (yasaklı yerel belgeye erişilmedi). Üretim `BLOCKED`.

| Norm | Güvenlik addendum maddesi | DEC-0023 / 24 / 26 sınırı | Tasarım karşılığı | Durum / açık karar |
| --- | --- | --- | --- | --- |
| NORM-01 | §3, §10 | 24 §7; 26 §6 | Tasarım §Kayıtlar: pre-spawn claim/intent atomik; kernel admission ayrı evre, `MAY_HAVE_SPAWNED` | ALIGNED; crash kanıtı yok |
| NORM-02 | §4, §10 | 23 §1; 24 §10 | Tasarım §Kayıtlar: doğrulanmış pidfd, toplu sinyal yasağı | ALIGNED; uygulama yok |
| NORM-03 | §8, §10 | 24 §7; 26 §5 | Tasarım §Kayıtlar: FD ve boot/mount/inode/nonce | PARTIAL; kernel mount doğrulama kararı açık |
| NORM-04 | §7.2, §10 | 23 §3.4; 24 §10 | Tasarım §Kayıtlar: boş cgroup soy kanıtı değil | ALIGNED; pre-admission belirsizliği açık |
| NORM-05 | §7.3, §10 | 23 §3.4; 24 §10 | Tasarım §Kayıtlar: `BLOCKED_UNADMITTED_CRASH` | ALIGNED; otomatik recovery yok |
| NORM-06 | §6, §10 | 23 §6; 24 §§2,10; 26 §6 | Tasarım §Tehdit modeli: aktör-yazma matrisi, OS ayrımı ve doğrulama kapısı | PARTIAL; sınır seçilmedi/doğrulanmadı, `OPEN` |
| NORM-07 | §6.3, §10 | 23 §§5–7; 24 §10 | Tasarım §Güven sınırı: `BLOCKED_UNVERIFIED_CLEANUP` | ALIGNED; production recovery `BLOCKED` |
| NORM-08 | §10 | 24 §8; 26 §6 | Tasarım §Kayıtlar: terminal değişmez, `max_retries=0` | ALIGNED; trigger uygulaması yok |
| NORM-09 | §9, §10 | 23 §4; 24 §§4–5 | Tasarım §Kayıtlar: proof ↔ satır ↔ admission bağı | PARTIAL; kalıcı migration izinsiz |
| NORM-10 | §9–10 | 23 §3.5; 24 §§4,7 | Tasarım §Kayıtlar: proof ID/nonce tekil ve atomik | ALIGNED; üretim testi yok |
| NORM-11 | §10 | 24 §7; 26 §6 | Tasarım §Kayıtlar: `consumed_authorizations` aynı claim işleminde | PARTIAL; mevcut şema yetki kimliğini bağlamıyor |
| NORM-12 | §6, §10 | 23 §§5–7; 24 §§10,13; 26 §6 | Tasarım §Güven sınırı: in-band recovery kapalı | ALIGNED; `BLOCKED` değişmez |

DEC-0023 yalnız mimari sözleşmeyi onaylar; bağımsız güvenlik denetimi açık. DEC-0024 yalnız sentetik/atılabilir DB kabulü ve sentetik kapanıştır; D1 istisnası NORM-06'yı kaldırmaz. DEC-0026 yalnız saf doğrulayıcıları kabul eder; kimlik bağı, gerçek containment ve üretim kabulü değildir. GAP-C5.2-01, GAP-01/B1 ve NORM-06 `OPEN`; G-M3-4B-EXEC `NOT_RUN`; canlı L3/C6, kalıcı migration ve production recovery `NOT_AUTHORIZED/BLOCKED`.

**Negatif kanıt planı:** `WP7_NEGATIVE_SECURITY_TEST_PLAN.md` NS-01–25 ayrı vaka olarak tanımlar; pre-spawn crash NS-12–15 ve read-only/WAL NS-19–22 ayrıdır. Tümü `NOT_RUN`; matris üretim kabulü değildir.

**Karar bekleyenler:** OS ayrımı ve otorite sahipliği; kernel admission/soy kanıtı; versioned DB migration; read-only/WAL ve trigger denetimi; anahtar iptal geçmişi; DEC-0025 uyumluluğu (`UNVERIFIED_LOCAL_INPUT`). Hiçbiri bu PR'da çözülmüş sayılmaz. `DESIGN_READY` iddiası kurulmaz.
