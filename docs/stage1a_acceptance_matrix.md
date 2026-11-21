# Stage 1A kabul kriterleri matrisi

Kaynak: `origin/main` `b860e0a36fe80097f0f2a7c788c74b306050449b`, Issue #219 ve `PROJECT_STATE.md`. `PASS` yalnız dar, sentetik alt kriter içindir; Stage 1A'nın genel kararı `BLOCKED / STAGE1A_NOT_PASSED / NO_RETRY`.

| Criterion ID | Implementation | Test Evidence | Evidence Class | Current Verdict | Blocking Reason | Required Action |
|---|---|---|---|---|---|---|
| A1-01 Ledger root ve marker | `GlobalOperationLedger` | İzole `tmp_path` testleri; operatör dizin bildirimi | MOCK_ONLY / OPERATOR_REPORTED | NOT_PROVEN | Gerçek marker yok | Bağımsız salt okunur köken incelemesi; geçmişe dönük oluşturma yok |
| A1-02 Atomik global claim | `GlobalOperationLedger` | Mock testleri | MOCK_ONLY | BLOCKED | Gerçek host claim yok; tarihsel hak tüketildi | İnsan karar kapısı; sahte claim oluşturma yok |
| A1-03 Tek tarihsel deneme / no retry | `historical_219`, `evaluate_mock_ledger_with_historical_barrier` | Issue #219, sabit durum testleri | AGENT_REPORTED_HOST_OUTPUT / policy | PASS | Alt kriter yalnız tekrar yasağını doğrular | `NO_RETRY` koru |
| A1-04 Unit kimliği | `OperationIdentity`, observer | Issue #219 bildirimi | AGENT_REPORTED_HOST_OUTPUT | NOT_PROVEN | Ham host kanıtı bağımsız doğrulanmadı | Kaynak ve kimliği bağımsız denetle |
| A1-05 InvocationID ve ControlGroup | `UnitOwnershipLock`, yol doğrulayıcı | Sentetik yol testleri; Issue #219 bildirimi | MOCK_ONLY / AGENT_REPORTED_HOST_OUTPUT | NOT_PROVEN | Gerçek aynı unit/leaf bağı yok | Ham kimlik kanıtı gerek |
| A1-06 Limit profili | `verify_unit_limits_against_profile` | Mock testleri; Issue #219 bildirimi | MOCK_ONLY / AGENT_REPORTED_HOST_OUTPUT | NOT_PROVEN | Gerçek kernel okuması bağımsız değil; enforcement kanıtı yok | Ayrı onaylı OS gözlemi gerek |
| A1-07 StopUnit job completion | `validate_completion` | Mock testleri | MOCK_ONLY | NOT_PROVEN | `JobRemoved(done)` ham kanıtı yok | D-Bus olay zinciri bağımsız incelensin |
| A1-08 Terminal state ve lider yokluğu | `validate_completion` | Issue #219 ajan bildirimi | AGENT_REPORTED_HOST_OUTPUT | NOT_PROVEN | Bağımsız snapshot yok | Ham durum/PID kaydı gerek |
| A1-09 Aynı leaf `populated=0` | observer / completion contract | Issue #219 erken GC kaydı | NOT_OBSERVED | BLOCKED | Leaf kaybı başarı kanıtı değil; geçmiş veri geri alınamaz | `CLEANUP_INDETERMINATE_UNKNOWN` koru |
| A1-10 ≤6 s toplama penceresi | `verify_primary_evidence` | Sentetik sınır ve offset testleri | MOCK_ONLY | NOT_PROVEN | Gerçek olay zamanları bağımsız değil | Kökenli timestamp paketi gerek |
| A1-11 Artefakt tamlığı ve SHA | `verify_primary_evidence` | Sentetik negatif/pozitif testler | VERIFIED_OFFLINE / MOCK_ONLY | PASS | Yalnız verilen baytların kontrolü; tarihsel paket yok | Gerçek host iddiası üretme |
| A1-12 Offline fail-closed karar | `evaluate`, `historical_219`, CLI | Hedefli pytest ve kod incelemesi | MOCK_ONLY | PASS | Genel host kabulü anlamına gelmez | Regresyonu koru |
| A1-13 Gerçek host güvenliği / LIVE_GO | Canlı sözleşme; ayrı insan kapısı | Yeterli birincil kanıt yok | NOT_OBSERVED | BLOCKED | Claim, cleanup ve kanıt zinciri eksik | İnsan ve bağımsız denetim kararı; otomatik geçiş yok |
| A1-14 QPU/solver/108 pilot | Stage 1A kapsamı dışı | Çalıştırılmadı | NOT_APPLICABLE | NOT_APPLICABLE | Bu kabul görevinin parçası değil | `1152_BLOCKED / 108_RUN_NO_GO` koru |
