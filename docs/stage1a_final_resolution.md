# Stage 1A nihai teknik çözümleme — Issue #273

## Kaynak ve yöntem

`origin/main` başlangıcı `6b3908f111d834e251e2323a5036068b641a995e` doğrulandı. `PROJECT_INSTRUCTIONS.md`, `PROJECT_STATE.md`, `SESSION_HANDOFF.md`, `PROJECT_STATUS.md`, README, Issue #219 yorumları, PR #259/#272, `docs/stage1a_security_evidence_audit.md`, `docs/stage1a_acceptance_matrix.md`, `docs/stage1a_findings.md`, ledger uzlaştırması ve arşivdeki Stage 1A belgeleri okundu. Repo `reports/` altında başka görevlerin kanıtları vardır; bu denemeye bağlı altı artefakt, marker/claim, D-Bus sinyal kaydı veya aynı leaf `populated=0` ham kaydı bulunmadı. Arşiv raporları hash/kimlik/zaman zinciri olmadan `PROVEN_FROM_PRESERVED_PRIMARY_BYTES` sınıfına yükseltilmedi. Yeni host gözlemi yapılmadı.

## Gerçek yazılım düzeltmesi

`verify_primary_evidence` artık üst düzey ve kayıt düzeyinde yalnız düz `dict` kabul eder; özel `Mapping` alt sınıfının yineleme/erişim yan etkileri fail-closed engellenir. Üç negatif sentetik regresyon eklendi. Önceki PR #272, kanonik operation ID, zaman taşması, alan kümesi ve hash öncesi 8 MiB/artefakt, 32 MiB toplam, 12 kayıt bütçesini zaten düzeltmişti; tekrar yazılmadı. Bu sınırlar **doğrulayıcıya girdikten sonra** uygulanır. `verify_primary_evidence` için dosya/JSON loader veya gerçek tüketici bulunmadığından belleğe alma öncesi bütçe iddia edilmez. Çağıran ileride eklenirse streaming/limitli okuma ayrı güvenlik sınırıdır.

Manifestin SHA-256 eşleşmesi yalnız çağıranın sunduğu bayt bütünlüğünü gösterir. İçerikteki `JobRemoved(done)`, terminal durum, `populated=0`, host/UID/provenance iddiası veya olay nedenselliği semantik olarak parse edilmez. `VERIFIED_OFFLINE`, `PROVEN`, `LIVE_GO` veya `STAGE1A_PASS` değildir.

## Doğrulama

`tests/test_p6_s5_stage1a_*.py`: 347 geçti, 0 başarısız, 0 atlanan, 0.86 s. Gözlemci, Linux adaptörü, rapor CLI ve ledger hardening odak paketi: 54 geçti, 0 başarısız, 0 atlanan, 0.51 s. `report_p6_s5_stage1a_acceptance.py --fail-if-blocked` kod 3 ve geçerli JSON verdi; `git diff --check` temiz. Bunlar yalnız offline/mock doğrulamadır; geniş solver/API testleri yasaklı solver/host yolunu tetikleme olasılığı ve bu değişikliğin dar kapsamı nedeniyle çalıştırılmadı.

## Tarihsel bulgular

Issue #219 tek gerçek `/bin/sleep 20` transient denemesini **AGENT_REPORTED** olarak anlatır: unit/InvocationID/ControlGroup, limit dosyaları, `stop rc=0`, terminal durum ve lider yokluğu. Raporun kendisi olay anındaki kimlikli ham bayt ve SHA zinciri değildir. Operatörün UID/dizin kipi/hazırlığı bildirimi **OPERATOR_REPORTED**; marker ve atomik global claim oluşturulmadı. `JobRemoved(done)` eşleşmiş sinyali, aynı leaf üzerinde GC öncesi `populated=0`, altı saniyelik tam kimlikli artefakt seti ve hashleri **NOT_OBSERVED / NOT_RECOVERABLE**. Leaf'in kaybolması boşaltma kanıtı değildir. Limit dosyası değerleri fiziksel OOM enforcement kanıtı değildir. `NO_RETRY` belge ve karar kilididir; gerçek host global claim uygulanmış sayılmaz.

## Kapanış ve güvenli rota

Yazılım tarafındaki bu PR düzeltmesi ve sentetik sözleşme testleri ayrı değerlendirilebilir; geçmiş Stage 1A kabulü **BLOCKED** kalır. [Nihai matris](stage1a_final_acceptance_matrix.md) A1-01..14 sınırlarını gösterir. İnsan operatörün tek sonraki işlemi [imzasız karar kaydındaki](stage1a_human_decision_record.md) üç seçenekten birini açıkça seçmesidir. Üçüncü seçenek kendi başına retry, servis veya yeni test izni vermez. Yeni canlı deneme otomatik önerilmez.

`STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / BLOCKED / NO_RETRY / NO_LIVE_GO`; `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`.
