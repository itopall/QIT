# K4 Mühür Hazırlığı Provası (#372)

**Tarih:** 2026-12-16
**Prova tabanı:** `origin/main` `1f09be6` (PR #487 merge commit'i)
**Durum:** PROVA — bu belge mühür veya protokol değişikliği **değildir**. `K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md`, `thresholds.draft.json` ve araçlar bu PR'da değiştirilmedi. Protokol `DRAFT — NOT SEALED` kalır. Öneriler koordinatör incelemesi ve sahip kararı bekler.
**Kanıt etiketi:** `AGENT_REPORTED` (yürütücü Claude oturumu; komutlar §6'da).

## 1. Amaç

Kiralık sunucu ertelendiği için (#409) mühür PR'ı (§9 adım 3) bugün açılsaydı neyin hazır olduğunu, neyin eskidiğini ve sunucudan bağımsız olarak neyin engel kaldığını ölçmek. K5 dondurma provasıyla (PR #485) aynı yöntem.

## 2. Özet

| Alan | Sonuç |
|---|---|
| Eşik dosyası | **Hazır.** Tek `null` değerler S11'e ait (`s11_llm_cap_reject_status`, `s11_llm_cap_reject_error_code`); S11 `out_of_scope_scenarios` içinde, `analyze_k4.py` onu `OUT_OF_SCOPE` sayar ve genel hükme katmaz. Bu iki `null` hükmü etkilemez |
| Araçlar | **Hazır.** R1/R2 bulguları giderildi (PR #461, #462, #468, #471); S10 arıza kanıtı (`fault_effect`) var |
| Protokol metni | **Eskimiş** (§3): §0 onay notu, §6 ve §9 adım 1–2 artık yanlış |
| S9 birincil ölçüm kanalı | **Engel, sunucudan bağımsız** (§4): yanıtta `child_vmhwm_kib` yok; sunucuda koşulsa da S9 `PASS` olamaz (veri yoksa `INCONCLUSIVE`, durum denetimi başarısızsa `FAIL`), genel hüküm `PASS` olamaz. *16 Aralık 2026 notu: engel PR #493 (`36cd941`) ile kalktı (§4 durum notu).* |
| Temsilî yükler (50 × 5, 50 × 10) | **Tasarım kararı bekliyor** (§5): üreteç yok, hangi örneklerin kullanılacağı ön kayıtta tanımlı değil. *16 Aralık 2026 notu: yapıldı (#491, `b615b2f`): `scripts/gen_k4_payloads.py`, tohumlar 1–5, yükler `fixtures/k4/payloads/`; protokol §10.* |
| Senaryo planları | **Kısmen sunucu gerekir** (§5): S1/S5/S7(b)/S10 planları gerçek kullanıcı adlarının hangi örneğe düştüğüne bağlı |

## 3. Protokol metninde eskimiş yerler

| Yer | Bugünkü metin | Gerçek durum (kaynak) |
|---|---|---|
| §0 "Onay kaydı kuralı notu" | "D6–D14 için ayrı onay yorumu hâlâ bekleniyor" | Sahip onayı #372 yorumu 7461024576 (6 Aralık 2026 16:46 UTC, "Sahip onayı — K4 kararları D6–D14"). Tablodaki "sahibin kendi kaydı bekleniyor" ifadeleri de bu yoruma bağlanmalı |
| §6 madde 1 | nginx K4 `log_format`'ı K3 "ekler" | `deploy/pilot/nginx-qit-k4-log.conf` var (K3 #364, PR #402; varsayılan kapalı, K4 koşusu için kurulur) |
| §6 madde 3 | K3 rollback prosedürü "paralel bir oturumda yazılıyor" | `deploy/pilot/qit-release.sh` sürüm dizinleri ve rollback, `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` §3 ve §9.2 (K3 PR #402, #426); yerel R2 provası elle aynı mekanizmayla `PASS` (PR #466) |
| §4 "#409 notu", Kanıt maddesi | nginx `$remote_addr` ↔ `source_address` "otomatik karşılaştırılmaz"; `qit_pilot` biçimi `$remote_addr`'i ayrı alan olarak ayrıştırmıyor, "bir sonraki iş" | `analyze_k4.py` `NGINX_LINE` `remote_addr` alanını ayrıştırıyor ve `s3_nginx_address_check` karşılaştırmayı yapıyor (S3 tablosundaki `nginx_remote_addr_matches_source`). **Yan bulgu:** `deploy/pilot/nginx-qit-k4-log.conf` başlık yorumundaki alan listesinde `remote_addr` yok, oysa `nginx-qit-pilot.conf`'taki `qit_k4` biçimi bu alanı taşıyor |
| §9 adım 1 | "K3 tasarım 3–6 … birleşmedi; test edilen SHA belirlenmedi. **Bekliyor.**" | K3 tasarım 3–6 PR #402 (`e63e2fa`, 5 Aralık) ve PR #426 (`7071c4c`, 7 Aralık) ile birleşti; K1 #361 14 Aralık'ta kapandı (`DEC-0035`). Açık kalan: test edilen SHA, sunucuda dağıtım anında belirlenir |
| §9 adım 2 | "§0 D6–D14 sahip kararları verildi. **Bekliyor.**" | Karşılandı (yukarıdaki yorum); sonraki süre kararları #372 yorumu 7730485146, PR #480 |
| §6 madde 2 | Çocuk VmHWM raporu "`origin/main`'de henüz yoktur" | **Hâlâ doğru** (§4). *16 Aralık 2026 notu: PR #493 (`36cd941`) ile eskidi; protokol §5–§6 düzeltildi.* |

Önceki durum özetlerindeki "doldurulmamış `null` eşikler" ifadesi de artık yalnız kapsam dışı S11 için geçerlidir.

## 4. S9 engeli: çocuk VmHWM kanalı

**Durum notu (16 Aralık 2026):** bu bölüm `1f09be6` tabanındaki durumu anlatır ve tarihsel olarak korunur. Engel PR #493 (`36cd941`, #489) ile kalktı: çocuk VmHWM `/v1/solve*` yanıtında `metadata.child_vmhwm_kib` ve `solve` olayında raporlanır, `decision/*` gövdesinde yoktur. S9 planı `/v1/solve*` ile yazılır. Değer `json.dumps` öncesi okunur: çözüm ve doğrulama tepesini kapsar, sonraki serileştirmeyi kapsamaz; bu yüzden çocuk sürecin ömür boyu tepesinin alt sınırıdır (protokol §4 S9 satırı).

- `analyze_k4.py` S9'da `s9_child_vmhwm_kib_max` (393 216 KiB = 384 MiB) eşiğini istemci kaydındaki `child_vmhwm_kib` ile karşılaştırır; değer yoksa kontrol `missing` → `INCONCLUSIVE`.
- `scripts/run_k4_load.py` bu alanı yanıttan okumaya hazır ("K1 yürütücü değişikliği çocuk VmHWM'yi yanıta eklediğinde okunur; şimdilik yok").
- `qit_solver/http_execution.py`, `http_worker.py` ve `observability.py` içinde VmHWM üreten kod yok (`git grep -i hwm` boş).
- `k4_server_sampler.py` çocuk VmHWM'yi 1 s aralıkla örnekler, ama kendi belgesinde bunu "alt sınır VmHWM; birincil kanal K1" olarak tanımlar; kısa ömürlü çocuklarda tepe kaçabilir.

- `getrusage(RUSAGE_CHILDREN).ru_maxrss` birincil kanal olamaz: uzun ömürlü Uvicorn sürecinde toplanan tüm çocukların en büyüğünü verir (istek başına değil) ve exec sonrası ebeveynin RSS'ini devralabildiği için yalnız üst sınırdır (`qit_solver/p5_benchmark.py` `_read_vmhwm_mb` belgesi, kapsam `CHILD_RU_MAXRSS_UPPER_BOUND_MAY_INCLUDE_PARENT`). En fazla, çocuk raporlayamadığında etiketli üst sınır yedeği olabilir.

**Sonuç:** Sunucu gelse bile S9 `PASS` olamaz (VmHWM verisi yoksa `INCONCLUSIVE`; durum denetimi başarısızsa `FAIL`) ve K4 genel hükmü `PASS` olamaz. Bu iş sunucu beklemez: çocuğun çıkışta kendi `/proc/self/status` VmHWM'sini (`qit_solver/p5_benchmark.py` `_read_vmhwm_mb` deseni) üst sürece bildirmesi ve yanıta/olay günlüğüne `child_vmhwm_kib` yazılması küçük bir K1 kod değişikliğidir. **Öneri:** ayrı bir issue ve PR (K1 #361 kapandığı için #372 altında veya yeni issue); yanıt sözleşmesine alan eklemek API değişikliği olduğundan koordinatör kapsam kararı gerekir.

## 5. Mühür girdileri: bugün hazır olan ve olmayan

### 5.1 Bugün dondurulabilir (prova SHA-256, `1f09be6`)

Değerler **prova değeridir**, mühür değildir; mühürde aynı yöntemle yeniden hesaplanır ve bu tabloyla karşılaştırılarak aradaki değişiklik görülür.

| Girdi | SHA-256 |
|---|---|
| `docs/reports/k4/thresholds.draft.json` | `f7b5abba58698036f735d41c0b432ca7d17d057a8821be16bde27381fcc28548` |
| `scripts/analyze_k4.py` | `dcf7031d2aa1f88a1768f667509708f84d9b3ebe7eb75002e76d09cd06fd9008` |
| `scripts/run_k4_load.py` | `5fb54014d9d992b18c0f1122d94aed372862fffbd3ca088a78afae80c17152d3` |
| `scripts/k4_server_sampler.py` | `4d0f8abc8f1ea337823a585a9b59dffd92f5d007d62903d90f48e2b2d460e367` |
| `scripts/k4_rollback_probe.py` | `9f18cc5498e7e957382b0187a848c9997b8316c9acaedd2766bf9ecf72fdcfe3` |
| `fixtures/pilot_uat/pilot_large_feasible_120x8.json` | `56c6b81d75a9fe7f763596d01fced3992e95d1c552173fe1a6a7b88e9c64156e` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S1_BALANCED_SEED_20261021.json` | `16c19f70a8564b99b8461a705d80cbd259782eca43ff162673d61bc03e59bd9b` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S1_BALANCED_SEED_20261022.json` | `4bb487b41933424f19888eb87a40e2a2144f21862fc942234e5480c134369e7b` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S1_BALANCED_SEED_20261023.json` | `f06fab50067eed5d1111b5d74064b8116b18b75ef01aeddcf7822bf4d446b9cd` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S2_SKILL_SCARCITY_SEED_20261021.json` | `51b2acc6c3262a2e9db7e82c6d201d119323dfffe148d6ec5182c83f527150fa` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S2_SKILL_SCARCITY_SEED_20261022.json` | `942153c910adf6c55b0bd3cfb6f7031021b2e9ba77a6cfd973310ee27594b568` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S2_SKILL_SCARCITY_SEED_20261023.json` | `749352497062e4d42e695044f062d9f0e4b119b5f388368fa28dacce023587f0` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S3_WORKLOAD_PRESSURE_SEED_20261021.json` | `79d197cf3738e88f66000e4d2b2fa8790e9413fe0374bb576803814de0195501` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S3_WORKLOAD_PRESSURE_SEED_20261022.json` | `07906dd0a36b1149eb3cdefc51a46baeacfd3d0a64b0ec8691d6aca78a5ef593` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S3_WORKLOAD_PRESSURE_SEED_20261023.json` | `b22ace6e3b24c1cc61af902437f1cc23562f57b8343dad871886cabe553b9863` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S4_MIXED_STRESS_SEED_20261021.json` | `7edcd4ac40fa0bfc0893524954aa1d5d2b5cfbb0dcede0b531b8b4f9b1949f73` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S4_MIXED_STRESS_SEED_20261022.json` | `b87548d28e1f82cbeca2ed35fe5f51b875e60e7330e36ff8411ddbe603e004a0` |
| `experiments/p1/task_opt_21a/instances/PILOT_LARGE_S4_MIXED_STRESS_SEED_20261023.json` | `a538fb839ed136d1ae11e70a39058104cfd0f19dd4da04ed0975adf0eaaf0b8b` |

§10 tablosundaki 12 PILOT_LARGE dosyası adla beklenen biçimde (`PILOT_LARGE_S{1..4}_*_SEED_2026102{1,2,3}.json`) depoda var; 120 × 8 fixture'ı da var.

### 5.2 Tasarım kararı bekleyen: temsilî yükler

§10 "Çizelgeleme temsilî yükleri (50 × 5)" ve "Atama temsilî yükleri (50 × 10)" için "üretilecek" der; depoda üreteç yok. Yerel prova betiği (`docs/reports/k4/local_rehearsal/make_plans.py`) `examples/parallel_machine_scheduling_sample.json` gibi küçük örnekler kullanır ve mutlak yollar taşır; mühür girdisi olamaz. Ön kayıtta kaç örnek, hangi tohumlar ve hangi üreteç kullanılacağı tanımlı değil. **Öneri:** mühürden önce ayrı bir PR'da tohumlu, depoya giren bir üreteç (`scripts/gen_k4_payloads.py`; tohum listesi ön kayıtta, çıktı SHA-256'ları mühürde) — #380'deki sentetik örnek üreteci (`scripts/gen_380_synthetic_instances.py`, iş sayısı 20/50/100, makine 3/6) çizelgeleme için başlangıç olabilir, ama 5 makineli boyutu üretmez; atama (50 × 10) için karşılığı yok. Bu sunucu beklemez.

### 5.3 Sunucu gerektiren

- **S1, S5, S7(b), S10 planları:** protokol (#408 hizalaması (a)) S1/S5'te `hash $remote_user consistent` ile aynı örneğe düşen ayrı kullanıcılar ister ve eşlemenin mühürden önce sunucudaki ön prova olay günlüğüyle doğrulanmasını şart koşar; S7(b) ve S10 da hedef örneğe ve diğer örneğe yapışık kullanıcıları bilmeyi gerektirir. Kullanıcı adları sunucuda `qit-account.sh` ile açılır; plan, eşleme bilinmeden dondurulamaz.
- **Test edilen SHA** (§8) ve sunucudaki `RELEASE` eşitliği; **S0** ön kontrolü (WireGuard dışından kapalı portlar dahil).
- **S3 kaynak adresleri:** K4 eşinin `AllowedIPs` bloğu sunucuda tanımlanır.

S6, S7(a), S8 ve S9 planları kullanıcı-örnek eşlemesine bağlı değildir. *16 Aralık 2026 notu: sahip kararıyla (#372 yorumu 7776114749) S7(a) hedef örneğe konan düşük `QIT_HTTP_SOLVER_MEMORY_MB` drop-in'i ile tetiklenir ve `solve_other` öbür örneğe düşen kullanıcıdan gelir; S7(a) bu yüzden eşlemeye bağlıdır ve S7(b) ile birlikte sunucu grubuna geçer. S6, S8 ve S9 bağımsız kalır.* S4'ün hüküm ölçütü (`s4_reject_statuses` = [409]) eşlemeden bağımsızdır, ama sahiplik yolunu (`*_OWNER_MISMATCH`) gerçekten sınamak için planda aynı örneğe düşen en az bir A/B çifti gerekir; ayrı örneklerde `cross_approval` `*_NOT_FOUND` alır ve sahiplik denetimi sınanmamış olur (sunucuda doğrulanır). Eşlemeden bağımsız planların taslakları temsilî yükler (5.2) belirlenince sunucusuz yazılabilir. S2 her örnek için ayrı hüküm verdiğinden 10 kullanıcının iki örneğe de düştüğü sunucuda doğrulanmalıdır.

## 6. Komutlar

`/home/vest/QIT-worktrees/372-k4-seal-readiness` worktree'sinde, `1f09be6` üzerinde:

| Komut | Sonuç |
|---|---|
| `grep -n null docs/reports/k4/thresholds.draft.json` | 2 değer, ikisi de `s11_*`; `out_of_scope_scenarios` = `{"S11": …}` |
| `git grep -n -i 'hwm' -- qit_solver/http_execution.py qit_solver/http_worker.py qit_solver/observability.py` | boş |
| `git grep -n child_vmhwm -- scripts/run_k4_load.py scripts/analyze_k4.py` | istemci okumaya, analiz değerlendirmeye hazır |
| `sha256sum <§5.1 dosyaları>` | §5.1 tablosu |
| `gh api repos/itopall/QIT/issues/comments/7461024576` | `itopall`, 2026-12-06T16:46:51Z, "Sahip onayı — K4 kararları D6–D14" |

## 7. Sıradaki adımlar (karar bekleyen)

1. **S9 kanalı (§4):** çocuk VmHWM'nin yanıta/olay günlüğüne eklenmesi için issue ve kod PR'ı. Sunucu beklemez; mühürden önce zorunlu. *16 Aralık 2026: yapıldı (#489, PR #493).*
2. **Temsilî yük üreteci (§5.2):** tohumlu üreteç ve tohum listesi için ayrı PR. Sunucu beklemez. *16 Aralık 2026: yapıldı (#491, `b615b2f`).*
3. **Protokol metni (§3):** eskimiş satırların düzeltilmesi; mühür PR'ına katlanabilir veya ayrı küçük PR olabilir (koordinatör kararı).
4. **Sunucu gelince:** kullanıcı-örnek eşlemesi, S1/S5/S7(b)/S10 planları ve S2 örnek kapsaması, test SHA'sı, S0, mühür PR'ı, ayrı çalıştırma onayı (D15).
