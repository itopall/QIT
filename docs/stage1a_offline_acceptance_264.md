# Stage 1A çevrimdışı kabul ve kanıt boşlukları (#264)

`qit_solver.p6_s5_stage1a_acceptance.historical_219()` salt veri raporudur. `BLOCKED / STAGE1A_NOT_PASSED / NO_RETRY`; tarihsel #219 denemesi `HISTORICAL_ATTEMPT_CONSUMED`. Bu modül gerçek hostu okumaz, marker/claim oluşturmaz ve gerçek kabul sertifikası vermez. `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`; frozen SHA `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` değişmez.

Koşullar bağımsızdır: kanonik ledger root, marker, atomik gerçek claim, tarihsel tüketim, unit/InvocationID/ControlGroup, limit profili, StopUnit, JobRemoved, terminal durum, lider yokluğu, **aynı leaf** `populated=0`, 6 saniyelik toplama sınırı, artefakt tamlığı ve hash. `PRIMARY_ARTIFACT`, `AGENT_REPORTED_HOST_OUTPUT`, `OPERATOR_REPORTED`, `MOCK_ONLY`, `NOT_OBSERVED` ayrılır. Rapor veya mock tek başına `PROVEN` değildir. Bütün alanlar `PROVEN` dense dahi saf fonksiyon gerçek PASS üretemez; birincil artefaktın bağımsız kimlik doğrulaması ve canlı kabul ayrı kapıdır.

| Kanıt boşluğu | Mevcut kaynak | Etki | Mevcut kanıttan giderilebilir mi? | Sonraki kapı |
|---|---|---|---|---|
| Ledger root ve marker bütünlüğü, gerçek atomik claim | [#219 gerçek deneme raporu](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111); [#258](https://github.com/itopall/QIT/issues/258) yalnız dizin hazırlığı | Tek kullanımlık host sahipliği | `NOT_RECOVERABLE_FROM_EXISTING_EVIDENCE` | Yeni açık insan izni; otomatik tekrar yok |
| `JobRemoved(done)` ve aynı leaf `populated=0` | [#219 bağımsız inceleme](https://github.com/itopall/QIT/issues/219#issuecomment-7023945924) | Cleanup gözlem erişilebilirliği; gerçek cleanup doğruluğu ayrıca bilinmez | `NOT_RECOVERABLE_FROM_EXISTING_EVIDENCE` (leaf GC olmuş) | Ayrı izin ve gözlem tasarımı incelemesi |
| Zaman sınırı ve kimlikli eksiksiz artefakt hash manifesti | [#219 raporu](https://github.com/itopall/QIT/issues/219#issuecomment-7023573111) | Kanıt bütünlüğü | `NOT_RECOVERABLE_FROM_EXISTING_EVIDENCE` | Ayrı izin; yeni host koşusu otomatik önerilmez |

Raporlanan unit, limit dosyaları, normal stop ve lider PID yokluğu yalnız `AGENT_REPORTED_HOST_OUTPUT` sınıfıdır. `populated=0` doğrudan görülmedi; leaf kaybolması başarı değildir. Operatörün dizin hazırlığı bildirimi root/marker/claim enforcement kanıtı değildir. Mevcut `validate_evidence_manifest` yalnız `MOCK_ONLY` artefakt doğrular; gerçek host claim veya cleanup kanıtı yerine geçmez.
