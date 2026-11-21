# Stage 1A kalan riskler

| Önem | Risk ve sınıf | Sahip | Tetikleyici | Sonraki eylem |
|---|---|---|---|---|
| Kritik | Tarihsel atomik host claim/marker yok (C, NOT_RECOVERABLE); global tek-deneme güvencesi uygulanmadı | İnsan operatör | Kabul kararı | `GLOBAL_HOST_CLAIM_NOT_ENFORCED`, `NO_RETRY` koru |
| Kritik | Aynı leaf GC öncesi `populated=0` kaydı yok (C, NOT_RECOVERABLE) | İnsan operatör | Cleanup kararı | `CLEANUP_INDETERMINATE_UNKNOWN` koru |
| Yüksek | Eşleşmiş `JobRemoved(done)` ve tam zaman/kimlikli altı artefakt yok (C) | İnsan operatör | Kanıt değerlendirmesi | Sahte PASS üretme; karar kaydına işle |
| Orta | Unit/UID/InvocationID, limit ve PID gözlemleri yalnız ajan raporu (B) | İnceleyen | PR incelemesi | Kaynak yorumlarını köken sınırıyla değerlendir |
| Orta | Doğrulayıcı için pre-load byte sınırı yok; gerçek loader bulunmadı (A, gelecek entegrasyon) | Kod sahibi | Loader eklenmesi | Okuma öncesi boyut/kayıt sınırı ve regresyon şartı koy |
| Orta | SHA bütünlüğü içerik semantiğini veya host enforcement'ı doğrulamaz (A, sözleşme sınırı) | Kod sahibi | Birincil kanıt iddiası | Semantik parser ve köken zinciri ayrı incelemeye tabi olsun |

Genel kilit: `STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / BLOCKED / NO_RETRY / NO_LIVE_GO`; `RLIMIT_AS=512MiB / 1152_BLOCKED / 108_RUN_NO_GO`.
