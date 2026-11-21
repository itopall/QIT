# Stage 1A teknik bulguları

İç inceleme tabanı: `b860e0a36fe80097f0f2a7c788c74b306050449b`. Önem, somut etkisine göredir. Gerçek host testi yapılmadı.

| ID | Önem | Bulgu ve somut etki | Durum |
|---|---|---|---|
| S1A-01 | MEDIUM | `_timestamp()` uç yıl ve offset dönüşümünde `OverflowError` ile doğrulayıcıyı düşürüyordu; güvenilmeyen manifest için engelli JSON yerine istisna oluşuyordu. İki sentetik karşı örnekle kanıtlandı. | `OverflowError` yakalanıp `BLOCKED` üretiliyor; regresyon eklendi. |
| S1A-02 | LOW | Tanımsız manifest/artefakt alanları sessizce kabul ediliyordu. İç içe sahte `host_verified` iddiası yanlış yorumlanabilirdi; doğrulayıcı bu alanı zaten PASS'e çevirmiyordu. | Tanımlı alan kümesi dışında girdi reddediliyor; negatif test eklendi. |
| S1A-03 | HIGH | Tarihsel olayda aynı cgroup leaf için `populated=0` doğrudan gözlemi yok; erken GC nedeniyle cleanup kesinliği geri kazanılamıyor. | Açık host kanıt engeli; `CLEANUP_INDETERMINATE_UNKNOWN / NO_RETRY`. |
| S1A-04 | HIGH | Gerçek marker ve atomik global host claim oluşturulmadı; hazırlanan dizinler tek deneme garantisi değildir. | Açık host yönetişim engeli; sahte claim oluşturulmaz. |
| S1A-05 | MEDIUM | `verify_primary_evidence` SHA eşleşmesi, girdinin host üzerinde üretildiğini veya olay zamanının doğru olduğunu doğrulamaz. | Bilinçli sözleşme sınırı; yalnız `VERIFIED_OFFLINE`, genel karar `BLOCKED`. |
| S1A-06 | MEDIUM | Issue #219 unit/limit/StopUnit/terminal/lider gözlemleri ajan raporu; `JobRemoved(done)`, artefakt tamlığı ve hash zinciri bağımsız doğrulanamadı. | Bağımsız denetim için açık kanıt boşluğu. |
| S1A-08 | MEDIUM | PR #272 incelemesinde çevrimdışı `operation_id` kuralının `OperationIdentity` sözleşmesinden geniş olduğu doğrulandı; `op/test`, `op@host` ve 129 karakterlik değerler yanlışlıkla `VERIFIED_OFFLINE` olabiliyordu. | Ortak saf validator kullanıldı; kabul/ret regresyonları eklendi. |
| S1A-09 | LOW | Sınırsız kayıt ve bayt girdisi gereksiz hash/CPU tüketimine yol açabiliyordu. | 12 kayıt erken ret; 8 MiB/artefakt ve 32 MiB toplam bayt hash öncesi ret. Çağıranın önceden ayırdığı bellek ayrıca sınırlandırılmalıdır. |
| S1A-07 | INFORMATIONAL | `SESSION_HANDOFF.md` Stage 1A'ya göre eski görev anlatır; `PROJECT_STATE.md` ve Issue #219 daha güncel durum kaydıdır. | Kanonik öncelik sırası uygulanır. |

## Girdi sınıfları ve nihai sorular

Eksik hash, büyük harfli/yanlış uzunluklu hash, yanlış bayt tipi, boş içerik, tekrar/fazla/eksik artefakt, kimlik çelişkisi, bozuk cgroup yolu, negatif veya 6 saniyeyi aşan zaman penceresi, UTC offset taşması ve bilinmeyen alanlar negatif testlerde `BLOCKED` olur. Başarılı sentetik örnek yalnız `VERIFIED_OFFLINE` verir. `UNKNOWN`, `NOT_OBSERVED`, `UNVERIFIED_PRIMARY_CLAIM`, `MOCK_ONLY`, `AGENT_REPORTED_HOST_OUTPUT`, `OPERATOR_REPORTED` ve `CONTRADICTED` hiçbir zaman `PROVEN` veya `LIVE_GO` olmaz.

Çevrimdışı doğrulayıcı tanımlı bayt bütünlüğü kapsamında güvenilirlik kazandı; host kökeni, kötü niyetli özel `Mapping` uygulamaları ve gerçek olay zamanları bu kapsamın dışındadır. Kod düzeyinde girdi şeması ve hata yakalama düzeltilebilir; tarihsel leaf gözlemi, gerçek claim ve insan kabulü kodla geri getirilemez. Bağımsız denetçi özellikle köken zincirini, D-Bus job eşleşmesini, GC yarışını ve tek deneme kararını incelemelidir. En küçük güvenli adım taslak PR incelemesi ve mevcut `BLOCKED / STAGE1A_NOT_PASSED / NO_RETRY` kararının korunmasıdır.
