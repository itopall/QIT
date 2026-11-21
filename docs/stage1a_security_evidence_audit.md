# Stage 1A güvenlik ve kanıt bütünlüğü iç incelemesi

## Yönetici özeti

Codex iç incelemesi, `origin/main` `b860e0a36fe80097f0f2a7c788c74b306050449b` üzerinde çevrimdışı, sentetik olarak yapıldı. Genel karar `BLOCKED / STAGE1A_NOT_PASSED / NO_RETRY` kalır. Gerçek host denemesi, servis, cgroup, solver, QPU ve ledger işlemi yapılmadı. Bu belge bağımsız dış denetim değildir.

## İncelenen kapsam, commit ve dosyalar

`qit_solver/p6_s5_stage1a_primary_evidence.py`, `p6_s5_stage1a_acceptance.py`, `p6_s5_stage1a_contract.py`, `scripts/report_p6_s5_stage1a_acceptance.py`, bunların hedefli testleri, `PROJECT_STATE.md`, `PROJECT_STATUS.md`, `docs/stage1a_ledger_hardening_and_mock_verification.md` ve [Issue #219](https://github.com/itopall/QIT/issues/219) incelendi. `SESSION_HANDOFF.md` Stage 1A için güncel değildir; güncel `PROJECT_STATE.md` önceliklidir. PR #259 açık/taslak, #265/#267/#269/#271 ana dala birleşmiştir.

## Yöntem ve tehdit modeli

Statik akış incelemesi, negatif sentetik girdiler ve hedefli `pytest` kullanıldı. Tehditler: eksik/çelişkili manifest, sahte SHA, yanlış kimlik, normalize edilmemiş cgroup yolu, yanlış zaman penceresi, kanıt kökeni yükseltmesi ve kaybolan cgroup leaf'in yanlış cleanup başarısına çevrilmesi. Çağıran tarafın verdiği manifest ve baytlar güvenilmezdir; SHA eşleşmesi host kökeni veya olayın gerçekten yaşandığını kanıtlamaz.

## Fonksiyon düzeyinde güvenlik kontrolleri

| Fonksiyon | Girdi ve kontrol | Eksik/hatalı veri ve yan etki |
|---|---|---|
| `verify_primary_evidence` | Manifest/artefakt eşlemesi; kimlik, cgroup biçimi, UTC zaman penceresi, tam artefakt kümesi, SHA-256 | Hataları `faults` ile `BLOCKED` yapar. `VERIFIED_OFFLINE` yalnız sağlanan baytların bütünlüğüdür; `historical_219()` nedeniyle Stage 1A PASS üretmez. Host I/O yok. |
| `_timestamp` | ISO 8601 saat dilimli metin | Geçersiz ve UTC dönüşümünde taşan değer `None` olur; zaman kontrolü engeller. |
| `evaluate` | Çağıranın verdiği `Evidence` kayıtları | Her koşul için `UNKNOWN`, `CONTRADICTED` veya `UNVERIFIED_PRIMARY_CLAIM`; genel karar sabit `BLOCKED`. Doğrulanmamış `PRIMARY` bile `PROVEN` olmaz. Host I/O yok. |
| `historical_219` | Sabit Issue #219 sınıflandırması | Bildirilmiş gözlemleri `AGENT_REPORTED_HOST_OUTPUT`, eksikleri `NOT_OBSERVED` tutar. |
| `build_report` / `main` | Sabit tarihsel sınıflandırma ve `--fail-if-blocked` | Deterministik JSON; engelli durumda isteğe bağlı çıkış kodu 3; host okuması yok. |
| `GlobalOperationLedger`, `validate_evidence_manifest`, `evaluate_mock_ledger_with_historical_barrier` | İzole kök/marker/claim, mock artefaktlar ve tarihsel kayıt | Mock kapısı gerçek host claim üretmez. Bu incelemede gerçek ledger işlevleri çağrılmadı; `tmp_path` testleri kullanıldı. |

`verify_primary_evidence` içindeki cgroup kontrolü genel, sentetik yol biçim sözleşmesidir (`/synthetic/leaf` geçerli); gerçek host yolu için `validate_strict_cgroup_control_group` UID'ye bağlı kullanıcı hiyerarşisi şartını ayrıca uygular. Çevrimdışı bütünlük sonucundan gerçek host yolu doğrulamasına geçiş yoktur. Yol uzunluğu kimlik regex'iyle 256 karakterle sınırlıdır; Unicode/kontrol karakteri, boş, çift ayraç, `.`/`..`, kök ve son ayraç reddedilir.

## Doğrulanan kontroller, kusurlar ve minimal düzeltmeler

Kanonik `OperationIdentity` ile ortak `operation_id` kuralı (ASCII harf/rakamla başlar, devamında en çok 127 ASCII harf/rakam/`_.-`) ve ayrı `invocation_id` kuralı (ASCII harf/rakamla başlar, devamında en çok 255 ASCII harf/rakam/`_.@:/-`) doğrulanır. Kayıt sayısı altı zorunlu artefakta bağlıdır; 12 kaydı aşan giriş erken reddedilir. Hash öncesinde tek artefakt 8 MiB, toplam bayt 32 MiB ile sınırlandırılır. Bu bütçe çağıranın girdiyi bellekte oluşturma maliyetini kapsamaz; çağıran tarafın da kaynak sınırı uygulaması gerekir. Altı zorunlu artefakt, fazladan/eksik adlar, boş/yanlış tipli baytlar, küçük harfli 64 haneli SHA, tam altı saniye dahil zaman penceresi, UTC offset karşılaştırması, kimlik eşleşmesi ve `NO_RETRY` korunması sentetik testlerle doğrulandı. Uç yıl/saat dilimi girdileri önceden `OverflowError` üretiyordu; `_timestamp` artık engelli rapor üretir. Manifest ve artefakt girdilerindeki tanımsız üst düzey alanlar artık reddedilir; sessizce göz ardı edilmez. Bkz. [teknik bulgular](stage1a_findings.md).

## Sentetik test sonuçları

REWORK sonrası zorunlu dört dosya: 94 geçti, 0 başarısız, 0 atlanan, 0.49 s. REWORK sonrası tüm `test_p6_s5_stage1a_*.py` testleri: 344 geçti, 0 başarısız, 0 atlanan, 1.18 s. Diğer testler bu dar Stage 1A görevinin kapsamı dışında çalıştırılmadı. Testler yalnız sentetik veri ve mock kaynakları kullanır; CI veya gerçek Ubuntu doğrulaması olarak yorumlanamaz. CLI şeması (`schema_version`, `report_type`, `verdict`, `stage1a`, `historical_attempt`, `retry`, `cleanup`, `global_host_claim`, `observation_scope`, `primary_artifacts_verified`, `checks`) korunmuştur.

## Tarihsel kanıt boşlukları ve kalan riskler

[Issue #219](https://github.com/itopall/QIT/issues/219) ve `PROJECT_STATE.md` tek tarihsel `/bin/sleep 20` denemesini bildirir. Unit/InvocationID/ControlGroup/limit profili/StopUnit/terminal durum/lider yokluğu yalnız ajan raporudur; bu incelemede ham host çıktıları bağımsız biçimde yeniden okunmadı. Ledger kökü için operatör yalnız dizin hazırlanmasını bildirdi; marker ve atomik claim oluşturulmadı. `JobRemoved(done)`, aynı leaf üzerinde `populated=0`, toplama penceresi, eksiksiz artefakt paketi ve SHA zinciri bağımsız kanıtla gösterilemedi. Erken leaf GC kayıp kanıttır, cleanup başarısı değildir. Önceki olayın kayıp leaf gözlemi veya sonradan üretilmemiş claim'i geri kazanılamaz.

## Stage 1A kabul engelleri ve bağımsız denetçi soruları

[Matris](stage1a_acceptance_matrix.md) ayrıntılı kararı içerir. Denetçi özellikle ham D-Bus olaylarının kaynağını ve zamanını, `StopUnit` ile `JobRemoved(done)` eşleşmesini, aynı leaf için GC öncesi `populated=0` kaydını, kimlik/UID bağını, artefakt üretim zincirini, ledger marker ve atomik claim yokluğunu ve bu kayıpların sonradan telafi edilemeyeceğini incelemelidir. Kod düzeyinde girdi ve rapor sağlamlaştırması yapılabilir; geçmiş gerçek OS gözlemi veya insan kabulü kodla üretilemez.

## Önerilen sonraki adım

Taslak PR'da bu düzeltmeleri ve kanıt boşluklarını bağımsız incelemeye sunmak. İnsan operatörün yeni açık kararı olmadan tarihsel deneme tekrarlanmaz. `NO_LIVE_GO`, `GLOBAL_HOST_CLAIM_NOT_ENFORCED`, `CLEANUP_INDETERMINATE_UNKNOWN`, `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO` korunur.
