# Stage 1A çevrimdışı kabul ve kanıt boşlukları (#264)

`qit_solver.p6_s5_stage1a_acceptance.historical_219()` salt veri raporudur. `BLOCKED / STAGE1A_NOT_PASSED / NO_RETRY`; tarihsel #219 denemesi `HISTORICAL_ATTEMPT_CONSUMED`. Bu modül gerçek hostu okumaz, marker/claim oluşturmaz ve gerçek kabul sertifikası vermez. `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`; frozen SHA `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` değişmez.

Koşullar bağımsızdır: kanonik ledger root, marker, atomik gerçek claim, tarihsel tüketim, unit/InvocationID/ControlGroup, limit profili, StopUnit, JobRemoved, terminal durum, lider yokluğu, **aynı leaf** `populated=0`, 6 saniyelik toplama sınırı, artefakt tamlığı ve hash. `PRIMARY_ARTIFACT`, `AGENT_REPORTED_HOST_OUTPUT`, `OPERATOR_REPORTED`, `MOCK_ONLY`, `NOT_OBSERVED` ayrılır. Bu modül artefakt kimliğini veya içeriğini doğrulamadığı için `PRIMARY_ARTIFACT` iddiasını yalnız `UNVERIFIED_PRIMARY_CLAIM` sınıfına koyar; `PROVEN` üretmez. `CONTRADICTED` yalnız `contrary_observed=True` ile açıkça bildirilen karşıt gözleme ayrılmıştır. `observed=False` ölçüm yokluğu anlamına gelir. Sentetik fixture ve raporlar kabul kanıtı değildir; saf fonksiyon gerçek PASS üretemez.

| Kanıt boşluğu | Mevcut kaynak | Etki | Mevcut kanıttan giderilebilir mi? | Sonraki kapı |
|---|---|---|---|---|
| Ledger root ve marker bütünlüğü, gerçek atomik claim | [#219 gerçek deneme raporu](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111); [#258](https://github.com/itopall/QIT/issues/258) yalnız dizin hazırlığı | Tek kullanımlık host sahipliği | `NOT_RECOVERABLE_FROM_EXISTING_EVIDENCE` | Yeni açık insan izni; otomatik tekrar yok |
| `JobRemoved(done)` ve aynı leaf `populated=0` | [#219 bağımsız inceleme](https://github.com/itopall/QIT/issues/219#issuecomment-7023945924) | Cleanup gözlem erişilebilirliği; gerçek cleanup doğruluğu ayrıca bilinmez | `NOT_RECOVERABLE_FROM_EXISTING_EVIDENCE` (leaf GC olmuş) | Ayrı izin ve gözlem tasarımı incelemesi |
| Zaman sınırı ve kimlikli eksiksiz artefakt hash manifesti | [#219 raporu](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111) | Kanıt bütünlüğü | `NOT_RECOVERABLE_FROM_EXISTING_EVIDENCE` | Ayrı izin; yeni host koşusu otomatik önerilmez |

Raporlanan unit, limit dosyaları, normal stop ve lider PID yokluğu yalnız `AGENT_REPORTED_HOST_OUTPUT` sınıfıdır. `populated=0` doğrudan görülmedi: `UNKNOWN / NOT_OBSERVED`; leaf kaybolması karşıt gözlem veya başarı değildir. Operatörün dizin hazırlığı bildirimi root/marker/claim enforcement kanıtı değildir. Mevcut `validate_evidence_manifest` yalnız `MOCK_ONLY` artefakt doğrular; gerçek host claim veya cleanup kanıtı yerine geçmez.

## Çevrimdışı durum komutu

`python3 scripts/report_p6_s5_stage1a_acceptance.py` stdout'a tek satır deterministik UTF-8 JSON yazar ve 0 ile çıkar. `--fail-if-blocked` eklendiğinde aynı raporu yazar, `BLOCKED` için 3 ile çıkar. Çıktı yalnız `historical_219()` sınıflandırması ve #219 kaynak referanslarına dayanır; `CI_NOT_RUN` ile tarihsel gözlem kapsamı ayrı gösterilir. Kaynak artefaktları okunup hash/kimlik açısından doğrulanmadığından bu rapor kabul sertifikası veya canlı PASS değildir. Eksik kanıtlar `UNKNOWN / NOT_OBSERVED`, ileri sürülen birincil kanıtlar `UNVERIFIED_PRIMARY_CLAIM` kalır. Komut gerçek host, ledger veya servis verisi okumaz ve otomatik kapıya bağlanmaz.
