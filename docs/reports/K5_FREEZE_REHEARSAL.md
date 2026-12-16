# K5 Denetim Paketi Dondurma Provası (#367)

**Tarih:** 2026-12-16
**Prova tabanı:** `origin/main` `2df70dda2c4ca939d6368dee3f228736aeb28e30` (PR #484 merge commit'i)
**Durum:** PROVA — bu belge bir dondurma kaydı veya mühür **değildir**. Denetçiye paket verilmedi; `package_paths.json`, ön kayıt ve tehdit modeli bu PR'da değiştirilmedi. Aşağıdaki öneriler koordinatör incelemesi ve sahip kararı bekler.
**Kanıt etiketi:** `AGENT_REPORTED` (yürütücü Claude oturumu; komutlar §6'da, tekrar üretilebilir).

## 1. Amaç

Ön kayıt (`K5_AUDIT_PREPARATION_AND_PREREGISTRATION.md` §6) K5a paketini "K3 tasarım 3–6 merge sonrası" dondurmayı, K5b paketini ise denetçiyle sözleşme günü dondurmayı öngörür. Kiralık sunucu ertelendiği için (#409) bu prova, dondurma bugün yapılsaydı neyin hazır olduğunu, neyin eskidiğini ve pakete neyin eksik kaldığını ölçer. Amaç, sunucu ve denetçi geldiğinde asıl dondurmayı tek adıma indirmektir.

## 2. Özet

| Kapsam | Sonuç | Gerekçe |
|---|---|---|
| K5b (P01–P16, M3/WP7 A1) | **Dondurulabilir** | 16 dosyanın tümü `2df70dd`'de var; `f10af4d` → `2df70dd` arasında hiçbiri değişmedi (betik, çıkış 0) |
| K5a (P17–P54, üretim) | **Dondurulamaz** | (a) yol listesi `0bff82d`'den (6 Aralık) beri güncellenmedi, güvenlikle ilgili 24 dosya listede yok (§4); (b) tehdit modeli `fc01062` tabanında, eski birim adına 14 atıf taşıyor ve sonraki K2/K3/kuyruk değişikliklerini kapsamıyor (§5); (c) ön kayıttaki dondurma tetikleyicisi karşılandı ama durumlar güncellenmedi (§3) |

Betik çalıştı: 54 kaydın yolu olan 51'i `2df70dd`'de mevcut (`missing: []`); yolu olmayan 3 kayıt (P34–P36) tanımı gereği dosya değildir.

## 3. Durum etiketlerinin eskimesi

Ön kayıt §6, K5a'nın "K3 tasarım 3–6 merge sonrası" dondurulacağını söyler. Bu koşul PR #402 (`e63e2fa`, 5 Aralık) ve PR #426 (`7071c4c`, 7 Aralık) ile **karşılandı**; ancak listedeki 13 kayıt hâlâ "K3 sonrası" etiketini taşıyor; P18, P20, P21 ve P39'un notları K3'ün sürdüğünü söylüyor. P34 ("K1 kararı sonrası") da K1 #361'in 14 Aralık'ta `DEC-0035` ile kapanmasıyla karşılandı.

Açık kalan K3 işi kod değil, sunucuda koşudur (systemd altında birimler, `OnFailure=`, rollback provası; K4 ile birlikte). Bu koşu hata bulursa `deploy/pilot/**` yeniden değişebilir. Bu yüzden tetikleyici iki biçimde okunabilir ve hangisinin geçerli olduğu **koordinatör/sahip kararıdır**:

- **Seçenek A — tetikleyiciyi "K3/K4 sunucu provası sonrası" diye yeniden tanımlamak.** Dondurma sunucu gelene kadar bekler; tek dondurma yapılır.
- **Seçenek B — bugün dondurup sunucu provasından sonra `--compare-to` ile yeniden dondurmak.** Ön kayıt "aradaki her değişiklik paketi geçersiz kılar" dediği için ikinci dondurma zorunlu olur; kazancı, denetçinin kod incelemesine sunucudan önce başlayabilmesidir.

Ajan önerisi: **A**. Denetçi henüz belli değil (SK-10 "SAHİP KARARI BEKLİYOR"); B'nin kazancı ancak denetçi seçildiğinde doğar.

`0bff82d` → `2df70dd` arasında içeriği değişen 19 kayıt (betik `--compare-to`, çıkış 3): P17–P24, P29, P39, P41, P42, P46, P47, P49–P51, P53, P54. Bunlardan "Hazır" etiketli olanlar (P24, P29, P41, P42, P49–P51, P53, P54) etiketin anlamına aykırı değildir (etiket "açık K1–K3 işi hedeflemiyor" demektir), ancak dondurmada betik değerleri yeniden hesaplanacaktır.

## 4. Listede olmayan, güvenlikle ilgili dosyalar (öneri)

Yöntem: `0bff82d..2df70dd` arasında `deploy/`, `qit_solver/`, `scripts/`, `requirements*` ve `tests/` altında değişen veya eklenen dosyalar ile `deploy/` ağacının tamamı listeyle karşılaştırıldı; her biri amacına göre elle sınıflandırıldı. Sınıflandırma ajan yargısıdır; son söz koordinatörün ve denetçinin.

### 4.1 Eklenmesi önerilen (K5a)

| Dosya | Neden | Kaynak |
|---|---|---|
| `requirements.lock`, `requirements-production.in` | Üretim bağımlılıkları artık kilit dosyasından kurulur (`qit-release.sh` varsayılanı); listedeki P29 `requirements.txt` üretimin kaynağı değil. Tedarik zinciri yüzeyi | K3 #364 (PR #426) |
| `qit_solver/account_suspension.py` | Askıdaki kullanıcının `/v1` isteklerini fail-closed reddeder; yetkilendirme kontrolü | K2 #366 (PR #422) |
| `deploy/pilot/qit-account.sh` | Hesap açma/askıya alma, WireGuard eşi ekleme/kaldırma; yönetici yetkisiyle çalışır | K2 #366 (PR #422, #425) |
| `qit_solver/web/session.js` | Çıkış (logout) akışı | K2 #366 (PR #425) |
| `qit_solver/http_worker.py` | HTTP isteği başına bir süreçte çözücüyü koşan tek modül; kullanıcı girdisini ayrıştırır. `RLIMIT_AS` sınırını üst süreç (`http_execution.py`, P23) koyar | #96 (bağlam); #430 (PR #456), #372 (PR #471) |
| `deploy/pilot/qit-release.sh` | Sürüm dizinleri ve rollback; kilit dosyasından kurulum | K3 #364 (PR #402, #426) |
| `deploy/pilot/qit-healthcheck.sh`, `.service`, `.timer`, `healthcheck.env.example` | Sağlık denetimi ve `http_401` alarmı; tehdit modeli `qit-healthcheck.sh`'a zaten atıf yapıyor | K3 #364 (PR #402) |
| `deploy/pilot/qit-alert.sh`, `qit-alert@.service`, `qit-alert-mail.sh`, `alert.env.example` | Alarm kanalı; e-posta kimlik bilgisi yapılandırması | K3 #364 (PR #402, #426) |
| `deploy/pilot/journald-qit.conf`, `nginx-qit-k4-log.conf` | Günlük saklama (30 gün) ve günlük biçimi; kişisel veri saklama yüzeyi | K3 #364 (PR #402, #426) |
| `deploy/pilot/journal-upload-qit.conf.example`, `rsyslog-qit-forward.conf.example` | Merkezi günlük iletimi; açılırsa veri sunucu dışına çıkar | K3 #364 (PR #402) |
| `deploy/pilot/nginx-rate-limit-two-zones.example.conf` | İki bölgeli hız sınırı; tehdit modeli bu dosyaya zaten atıf yapıyor | K1 #361 (PR #405) |
| `tests/test_k2_logout_suspension.py` | Kanıt testi: çıkış ve askı | K2 #366 (PR #422) |
| `tests/test_467_live_queue_position.py` | Kanıt testi: başkasının veya bilinmeyen kuyruk jetonu aynı 404'ü alır (kullanıcılar arası ayrım) | #467 (PR #469) |
| `tests/test_k3_ops_alerting_logging_release.py`, `tests/test_k3_requirements_lock_and_mail.py` | Kanıt testleri: alarm, günlük, sürüm, kilit dosyası | K3 #364 (PR #402, #426) |

### 4.2 Eklenmemesi önerilen

- **Yalnız localhost dosyaları:** `qit-localhost.service`, `nginx-qit-localhost.conf`, `pilot.localhost.env.example`, `PILOT_LOCALHOST_OPERATIONS_GUIDE.md`. Üretim hedefinin parçası değiller (P30–P32 gibi tarihsel bağlam olarak eklenebilirler).
- **Çözücü algoritma ve araştırma dosyaları:** `scheduling.py`, `dispatching.py`, `_cp_sat_lite.py`, `decision.py`, `constants.py`, `evidence_classification.py` ve #380/#430/#448/#460 koşucu, analiz, ölçüm betikleri ile testleri. Güvenlik sınırı değiller; bellek ve süre sınırları `http_worker.py` ve alt süreç ortamında uygulanır. `decision.py`'nin HTTP yolundan çağrılan `compare`/`scenario` işlemleri yine de denetçinin kapsam sorusuna bırakılabilir.
- **K4 araçları:** `scripts/analyze_k4.py`, `run_k4_load.py`, `k4_server_sampler.py`. Kanıt üretirler ama hizmetin parçası değiller; K4 kanıt paketi P35 olarak ayrıca girer.

## 5. Tehdit modelinin (P17) dondurmadan önce tazelenmesi gereken yerleri

- Kanıt tabanı `fc01062` (5 Aralık). Sonraki güvenlikle ilgili değişiklikler modelde yok: hesap askısı ve çıkış (K2 #422, #425), kuyruk jetonu ucu `GET /v1/solver/queue/{token}` ve jeton sızıntısında başkasının sırasını görme riski (#469), kilit dosyasıyla kurulum (#426), e-posta alarm kanalı (#426), HTTP CP-SAT süre bütçesi (#471).
- `qit-pilot.service` 14 yerde geçiyor; dosya PR #396'dan beri `qit-pilot@.service`. Ön kayıttaki P17 notu bunu zaten söylüyor.
- `yol:satır` atıfları (ör. `nginx-qit-pilot.conf:133`) dondurulan SHA'da yeniden sabitlenmeli; `nginx-qit-pilot.conf` `0bff82d`'den beri değişti.

## 6. Komutlar ve sonuçlar

Tümü `/home/vest/QIT-worktrees/367-k5-freeze-rehearsal` worktree'sinde, `2df70dd` üzerinde:

| Komut | Çıkış | Sonuç |
|---|---|---|
| `python3 -I scripts/k5_package_manifest.py --sha 2df70dd --format markdown` | 0 | 54 kayıt, `missing` boş; tablo Ek A'da |
| `python3 -I scripts/k5_package_manifest.py --sha 2df70dd --compare-to 0bff82d --format json` | 3 | 19 yol değişti (§3) |
| `python3 -I scripts/k5_package_manifest.py --sha 2df70dd --scope K5b --compare-to f10af4d --format json` | 0 | K5b'de değişen ve eksik yok |

Ek A'daki değerler **prova değerleridir**; denetçiye verilmez. Asıl dondurmada aynı betik dondurulan SHA'da yeniden koşulur ve `--compare-to 2df70dd` ile bu provadan bu yana değişen dosyalar tek komutla görülür.

## 7. Sıradaki adımlar (karar bekleyen)

1. **Tetikleyici:** §3 Seçenek A mı B mi (koordinatör/sahip).
2. **Yol listesi:** §4.1 eklemeleri ve "K3 sonrası"/"K1 kararı sonrası" etiketlerinin güncellenmesi ayrı bir PR'da yapılır; koordinatör kapsamı onaylarsa `package_paths.json`, ön kayıt §6 tablosu ve `tests/test_k5_package_manifest.py` birlikte değişir.
3. **Tehdit modeli:** §5 tazelemesi dondurmadan hemen önce, dondurulan SHA'ya göre yapılır.
4. **K5b:** Denetçi seçildiği gün SK-12'ye göre dondurulabilir; bugünkü engel yalnız denetçinin kimliğidir.

## Ek A — Prova manifesti (`2df70dd`)

Denetim SHA'sı: `2df70dda2c4ca939d6368dee3f228736aeb28e30` — kapsam: hepsi

| # | Yol | SHA-256 (`2df70dd`) | Durum | Denetim |
|---|---|---|---|---|
| P01 | `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` | `74f2186f22d923e0db155eeb1ce2e038270675c640f91b5f56742593f7a79139` | Hazır | K5b |
| P02 | `docs/m3/WP7_A1_INDEPENDENT_AUDIT_HANDOFF_AND_DECISION_RECORD.md` | `96e54808e2bd56a7f1427c161c1a6e0085f6b3dccbd6e7070e80be7a3c1c328c` | Hazır | K5b |
| P03 | `docs/m3/WP7_A1_FINDINGS_REGISTER.md` | `3f47920270aaf5836f0570a4529e3334c01a015c0e61116107c79cbe1b7cf3b1` | Hazır | K5b |
| P04 | `docs/m3/WP7_A1_ADVERSARIAL_REVIEW.md` | `89d954fd9da6cba958750ca210c79c016b55d97b9c23af40d43325cfaae40cfe` | Hazır | K5b |
| P05 | `docs/m3/WP7_A1_DECISION_RECORD_DRAFT.md` | `8517233e1343f4347c560c9e2284ad54ebd45a67234a2f6f21719d2ef50ad148` | Hazır | K5b |
| P06 | `docs/m3/WP7_A1_EXTERNAL_AUDIT_DELTA_AND_DECISION_MATRIX.md` | `671b34f22eaa6ad43e2d1043cc2d8394e892e62737bbb19b43b08599eeb0df7b` | Hazır | K5b |
| P07 | `docs/m3/WP7_A1_EXTERNAL_REVIEW_HANDOFF.md` | `451e2055ca9ffe7ce0180af1117e413fb8f80901e234e6afadd9751cb1983a11` | Hazır | K5b |
| P08 | `docs/m3/WP7_A1_F001_FILESYSTEM_BOUNDARY_MITIGATION_PLAN.md` | `e054992084358c2d8f7cb83bbac54c95affd0521143924c4cddce2b668557e81` | Hazır | K5b |
| P09 | `docs/m3/WP7_A1_F005_SNAPSHOT_CONSISTENCY_IMPLEMENTATION_DESIGN.md` | `4802a8af5df28c5347ce1375b1db377a039de59fb5f93f1b9ffb7312f277e32b` | Hazır | K5b |
| P10 | `docs/m3/WP7_A1_F006_CGROUP_LIFECYCLE_MITIGATION_PLAN.md` | `bb7811fec0b1c7b09a68e8d77ff565c8f4b91ebf5caf37603831918a28db7c5a` | Hazır | K5b |
| P11 | `docs/m3/WP7_A1_F006_F007_PROCESS_LIFECYCLE_IMPLEMENTATION_DESIGN.md` | `5632a1ad0ecfb3d07670ef0048b661b67906792675c8b4fd7f14ed64f50e9f63` | Hazır | K5b |
| P12 | `docs/m3/WP7_A1_INTERNAL_TECHNICAL_PREAUDIT.md` | `c806ba86383e424e4b171067b3e374e9142cd102639613609250e7f0595f1e62` | Hazır | K5b |
| P13 | `docs/m3/WP7_A1_SECURITY_ARCHITECTURE_REVIEW.md` | `345e70e3b132daf7b79fa70f3b3629e7ff6b526aab1758027876f819c0088ca9` | Hazır | K5b |
| P14 | `docs/m3/WP7_A1_TO_A5_CLOSURE_ROADMAP.md` | `a1541909d1e32b643179cb1b9551745aa984e428595cf15807570b128bf89c0e` | Hazır | K5b |
| P15 | `docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md` | `e4228bd6a85336efff39642f5c3e3d71d654aafb7b62ef63a84754b63a5befe2` | Hazır | K5b |
| P16 | `sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md` | `ffce282694f2bb1e0b6ad68b024079009d87cb3e80790af5adeaf480b4be8ae1` | Hazır | K5b |
| P17 | `docs/reports/K5_PRODUCTION_THREAT_MODEL.md` | `23218343cd3b0c9d7b788593b01f5ff591ce0bfd9bb0b79bf307ee40ce921ac1` | K3 sonrası | K5a |
| P18 | `deploy/pilot/nginx-qit-pilot.conf` | `9e16557405c9dae79b6ee9a08a10e024c92cff01ef5bc8fc9b491d47e97c0578` | K3 sonrası | K5a |
| P19 | `deploy/pilot/qit-pilot@.service` | `45d39c151200d99739418a2673c414a216e13da4a92a230710a7a52659b93ae9` | K3 sonrası | K5a |
| P20 | `deploy/pilot/pilot.env.example` | `e69e188be36611d94bb0b888e3d2731439db84f75c6fca5bad0ba066bea9b2e2` | K3 sonrası | K5a |
| P21 | `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` | `b91d790b6101987e9c7bf85e548730c8120ee08aa24c2c27ff9e62a385a494f1` | K3 sonrası | K5a |
| P22 | `qit_solver/api.py` | `c52778a8cb0399162706c0db84f430a045ed5c485e642de6ae4045f245ec79f3` | K3 sonrası | K5a |
| P23 | `qit_solver/http_execution.py` | `9f62a27fb349037e85aad22a15dceb207e02c6e99edcdc4a84815fd7c7171d71` | K3 sonrası | K5a |
| P24 | `qit_solver/business/production_v2_snapshots.py` | `7fd4517fa14d582e2be28571044751b41471753321f55a2a5ba3d267a0425267` | Hazır | K5a |
| P25 | `qit_solver/business/production_v2_execution.py` | `fd7e5422a671ffe57c890fd0ed248981d7f7a43ec0544aff81be2aa4bbaae13b` | Hazır | K5a |
| P26 | `qit_solver/llm_interpreter.py` | `1623dba4645b73080eef20858626468470ad38bb5accba53bc6baa8ec65ef41f` | Hazır | K5a |
| P27 | `qit_solver/providers/openai_provider.py` | `12afbdc3013ef2ef1fb2ec23ecb70458e0dc9fb4e5ec0b401ae360b8436f084a` | Hazır | K5a |
| P28 | `qit_solver/cli.py` | `c725293d2c66aae0bd92d87a02e9839ec04f8ba6eccbb034c1d508239b5b4a25` | Hazır | K5a |
| P29 | `requirements.txt` | `16e9a073d48002fa8c065e740b2922b14250d58820eaaa2657824c945a70059e` | Hazır | K5a |
| P30 | `docs/reports/P6_S1_PILOT_READINESS_AUDIT_REPORT.md` | `e19c992832e342729329a6a1b0de2381a7c4608c0a07fedee19541e0b75ed50b` | Hazır | K5a |
| P31 | `docs/PILOT_UAT_RECONCILIATION_AND_GATE_162_TR.md` | `c18dba1932f491c05ef6a4a50af43dd9c01b069007f5556e575457130f324c00` | Hazır | K5a |
| P32 | `docs/reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md` | `d676a6caf0461fb561e9661d9344771edf44643a8ababf6282e6d76fb540476c` | Hazır | K5a |
| P33 | `docs/reports/P4_R4_ISSUE155_OPENBLAS_ROOT_CAUSE_REPORT.md` | `bfde68cf5193754d56b67edae31ab6a8976a2c7b6a8965a185db6015a1ceb5c3` | Hazır | K5a |
| P34 | K1 HA/boyutlandırma karar kaydı (#361); dosya değil | — | K1 kararı sonrası | K5a |
| P35 | K4 kanıt paketi (yük, UAT, rollback; ham çıktı + SHA-256); dosya değil | — | K4 sonrası | K5a |
| P36 | dondurulmuş denetim SHA'sı ve bu betiğin çıktısı (manifest); dosya değil | — | K3 sonrası | K5a |
| P37 | `qit_solver/providers/policy.py` | `4c321c9ccad707727f95d827712cbf9e0d5e68c69737a8b7c1757961e35affb4` | Hazır | K5a |
| P38 | `qit_solver/subprocess_env.py` | `43c2264a9cbad25fbd4e001feafd2cefd4084da24a6f4e66c3cd58b5fcfbd7dc` | Hazır | K5a |
| P39 | `qit_solver/observability.py` | `81d55aeb9bac332b484016fb5a8a5eebfe7f688754ac9960eaef89e09b6bb3f2` | K3 sonrası | K5a |
| P40 | `qit_solver/oom_priority.py` | `be41f6d1583d7268a73ac4abc381c2fc6960889b29a28f33ef96521a849d4965` | Hazır | K5a |
| P41 | `qit_solver/web/app.js` | `015818272c4a9b22b1c4658b6168b8f87293f1d0a1d861274ba6471878fb1466` | Hazır | K5a |
| P42 | `qit_solver/web/index.html` | `369c7ab3586d7401ff65d002965af056488777d22fd4810a934b32ab0bf32b08` | Hazır | K5a |
| P43 | `deploy/pilot/logrotate-qit-nginx` | `1053a7e64729fff2a20a072d9aacebb1d118210cba8386548c874a0c3d4e43a5` | K3 sonrası | K5a |
| P44 | `tests/test_subprocess_env_allowlist.py` | `f23ab57679b019bb995300cf500568571dd1b0776454208ce1243c68f98cb919` | Hazır | K5a |
| P45 | `tests/test_k2_llm_data_controls.py` | `765bef0eb946edf615ae82a8548b613af12f2f74a9b10f3e024c6a22883315a6` | Hazır | K5a |
| P46 | `tests/test_k1_two_instance_ha.py` | `e8fabb61f6470d9ff74defb66fedd88505a5924077fad9b4472b355284180fa5` | K3 sonrası | K5a |
| P47 | `tests/test_k3_ready_and_event_log.py` | `5527979eafd11cdc11b17f0324290b7c2c20819f48650e6344714a05301fdc58` | K3 sonrası | K5a |
| P48 | `tests/test_k3_unit_hardening.py` | `39002c95965fe1e3b0a324fd1949a10707d37cee79c96d64b2a9f9a042519fa0` | K3 sonrası | K5a |
| P49 | `deploy/pilot/wireguard/wg0.conf.example` | `a901a23d2b50a17a7431e6224d0b851943c672f6b37fb4a0c4f94bd5695fae77` | Hazır | K5a |
| P50 | `deploy/pilot/wireguard/qit-client.conf.example` | `1d50b0c22ed975a024f546f9d523a07255d228e7fe39ebe2c510d98fc7a1e823` | Hazır | K5a |
| P51 | `deploy/pilot/nftables-qit-wireguard.conf` | `2cb7f129281b38ff01b4d19489744c1395215b37787f0e405439a4f9c8fe9972` | Hazır | K5a |
| P52 | `deploy/pilot/nginx-after-wireguard.conf` | `74fd15ea6c51cca531efdf37a349ade3c50ee591c1dd02de7bc30756942d5502` | Hazır | K5a |
| P53 | `docs/wireguard_client_setup_tr.md` | `f7282b73a99fffbd0ecab134b7c3fe0be3d16dc892d9572a4cf76b5116e42b3d` | Hazır | K5a |
| P54 | `tests/test_409_wireguard_access.py` | `c0e78843c2a513330735d4c7d6c0d92b0ae630e2396aea0049714fbb5659b697` | Hazır | K5a |
