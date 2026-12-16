# K4 — Üretim Hazırlığı Kanıtı: Yük Testi, Ağ Üzerinden İnsan UAT'ı ve Rollback Provası — Ön Kayıt Taslağı

- **Issue:** #372 (üst iş #357; engelleyenler #361 K1, #366 K2, #364 K3)
- **Tarih:** 2026-12-04
- **Taslak tabanı:** `origin/main` `f10af4d` (PR #363 sonrası). **Hizalama (5 Aralık 2026):** taslak ve araçlar `origin/main` `b976a2e` ile hizalandı (K1 iki örnekli HA #396, K2 LLM veri onayı #395, K3 `/ready` ve olay günlüğü #398). Sahip kararları (§0) değişmedi; yalnız uygulama biçimi hizalandı (aşağıda D7 notu, §2.1, §4, §5, §6, §13). Bu hizalama mühür değildir. **#408 hizalaması (6 Aralık 2026):** sahip kararıyla (#357 yorumu) kapasite doluyken istek kuyruğa alınır ve kullanıcı başına aynı anda en çok 1 çözüm çalışır; S1, S2, S5 kuralları, eşikler ve araçlar buna göre güncellendi (aşağıda #408 notu). Bu da mühür değildir. **#409 hizalaması (6 Aralık 2026):** sahip kararıyla (#357 yorumu, seçenek A) üretim sunucusu kiralanır ve kullanıcılar sunucuya **sunucunun kendi WireGuard tüneliyle** bağlanır; SNAT yoktur, her kullanıcı kendi tünel adresiyle gelir. S0'a "WireGuard dışından TCP 22, 443 ve 8000 kapalı" olgusu eklendi (yönetim SSH'ı da yalnız tünelden; sahip kararı 6 Aralık 2026, #409 yorumu 7461360184), S3 ayrı tünel adreslerine göre yeniden yazıldı, "VPN" ifadeleri WireGuard'a çevrildi. Bu da mühür değildir. **#372 süre sınırı hizalaması (15 Aralık 2026):** sahip kararıyla ([#372 yorumu 7730485146](https://github.com/itopall/QIT/issues/372#issuecomment-7730485146)) pilotta istekteki `time_limit` tavanı `QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS=25`'tir; S2 ölçütü korunur ve planlardaki çözüm eylemleri açık `cp_sat.time_limit` ile `/v1/solve` kullanır. Adaptive LNS davranışı ve 5 s uygulama payı K4 koşusunda ölçülür (§1 "Süre sınırı", `docs/reports/k4/SOLVER_TIME_LIMIT_TIMEOUT_OVERLAP.md`). Bu da mühür değildir. **Eskimiş metin düzeltmesi (16 Aralık 2026):** mühür hazırlığı provası (`docs/reports/k4/SEAL_READINESS_REHEARSAL.md` §3, PR #488 koordinatör yorumları) protokolde artık yanlış olan satırları listeledi; §0 onay notu, §4 #409 notu Kanıt maddesi, §6 madde 1 ve 3, §9 adım 1–2 (adım 1'de K2 #366 açık kalır) bugünkü duruma getirildi, §10'a mühürde eklenecek betikler notu düştü. Eski ifadeler her yerde tarih ve kaynakla anılır. Sahip kararları, eşikler ve araçlar değişmedi. Bu da mühür değildir.
- **Durum:** `DRAFT — NOT SEALED`. Bu belge mühürlü değildir. Bu taslağı getiren PR'ın merge'ü **mühür sayılmaz**. Mühür, K1–K3 PR'ları birleştikten sonra eşikleri ve dondurulmuş girdileri dolduran **ayrı bir protokol PR'ının** merge SHA'sıdır (§11).
- **Araçlar:** `scripts/run_k4_load.py` (yük istemcisi), `scripts/k4_server_sampler.py` (sunucu salt okur örnekleyici; örnek başına), `scripts/analyze_k4.py` (hüküm), `scripts/k4_rollback_probe.py` (rollback provası yoklayıcısı ve zaman çizelgesi, §13). Şablonlar: `docs/reports/k4/` (`thresholds.draft.json`, `plan.example.json`, `uat_result.schema.json`, `UAT_RESULT_TEMPLATE.md`). Testler: `tests/test_k4_tooling.py`, `tests/test_k4_alignment.py` (yalnız enjekte HTTP, sahte cgroup/proc ağacı ve sahte saat; gerçek ağ, sunucu, nginx ve çözücü yok).
- **Desen:** `docs/reports/P6_S5_335_LNS_WALL_BINDING_PROTOCOL.md` (ön kayıt + mühür, çalıştırma kapısı), `collect_run_provenance` (`scripts/run_p6_s5_cpsat_lns_108.py:853-908`), hükümlerin kayıtlardan türetilmesi (#328).

---

## 0. Proje sahibi kararları

| # | Karar | Durum | Değer / öneri |
|---|---|---|---|
| D1 | Pilot kullanıcı sayısı | verildi | **10 kullanıcı** |
| D2 | İş yükü problem tipleri | verildi | **İkisi:** üretim çizelgeleme (iş × makine) ve kaynak atama (görev × kaynak, CRA) |
| D3 | Problem boyutu varsayımı | verildi | Tipik **50 iş × 5 makine** (çizelgeleme), **50 görev × 10 kaynak** (atama); üst sınır 100 satır (`MAX_ROWS`, `business/import_files.py:34`); stres **120 × 8** (`fixtures/pilot_uat/pilot_large_feasible_120x8.json`) ve **500 × 100 CRA** (`experiments/p1/task_opt_21a/instances/PILOT_LARGE_*`, 12 örnek) |
| D4 | Yüksek erişilebilirlik | verildi (gerekli) | Düzey verildi (D7) |
| D5 | LLM yorumlama | **değişti (7 Aralık 2026, #366 yorumu 7490429604)** | Pilotta **kapalı** (`QIT_LLM_PROVIDER` boş). **S11 kapsam dışıdır** (`out_of_scope_scenarios`, analiz `OUT_OF_SCOPE`, genel hükme girmez). İş yükü planlarına `/v1/interpret` eylemi yazılmaz; §2'deki LLM %20 oranı bu kararla düşer. 4 Aralık değeri: açık (S11 koşulur) |
| D6 | Kullanıcı davranış modeli: kişi başına saatte çözüm, düşünme süresi, tepe saatte eşzamanlı "Çöz" oranı, iki tip arasındaki oran, LLM kullanım oranı | **verildi (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | §2 önerisi olduğu gibi kabul: döngü başına 1 çözüm, düşünme süresi 60–180 s, tip oranı 50/50, LLM %20, tepe yükünde 10 kullanıcının hepsi aynı anda aktif. Değerler ajan tahminidir [V]; gerçek kullanım verisi yoktur, iddia bu modelle sınırlıdır |
| D7 | HA düzeyi ve hedef RTO, kabul edilen oturum kaybı | **verildi (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | süreç arızası; tek makinede 2 ayrı Uvicorn örneği (ayrı systemd birimi `qit-pilot@a.service` ve `qit-pilot@b.service`, ayrı Unix soketi `/run/qit/a/qit.sock` ve `/run/qit/b/qit.sock`); nginx yapışkan yönlendirme `hash $remote_user consistent`; oturum imza anahtarı süreç başına; örnek başına `QIT_HTTP_SOLVER_MAX_ACTIVE=2` (toplam 4); RTO ≤ 30 s; çöken örnekteki oturumların kaybı kabul. Makine arızası kapsam dışı. **Uygulama biçimi notu (PR #396):** karardaki "ayrı `127.0.0.1` portu" uygulamada iki Unix soketidir, çünkü PR #387 sonrası pilot profilinde `/v1/*` yalnız Unix soketinden kabul edilir; kararın içeriği (iki örnek, yapışkan yönlendirme, `MAX_ACTIVE=2`, RTO) değişmedi. `s10_rto_s` = 30. RTO ölçütü: örnek `kill -9` ile öldürüldükten sonra yeni bir çözüm isteğinin 30 s içinde başarılı olması. `s10_expected_lost_sessions_max` boş: değer, S10'da öldürülen örnekte açık olan oturum sayısına bağlıdır ve iş yükü planıyla birlikte mühürde belirlenir |
| D8 | Gerçek veriyle yük/UAT izni | **verildi: hayır (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | Yük testi ve UAT yalnız sentetik/anonim veriyle; gerçek veri iddiası kurulmaz (§3). Üretim çizelgeleme tarafında 500 × 100 örnek olmadığı için o tipte iddia 120 × 8 ile sınırlıdır (§2) |
| D9 | Test sunucusu: üretim makinesinin kendisi mi, eş makine mi | **verildi: üretim makinesinin kendisi, canlıya geçmeden önce (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | K4 sonrası test hesapları silinir, test günlükleri arşivlenip makineden temizlenir; temizlik kontrol listesiyle kayda geçer. Canlı sonrası yeniden test ayrı karar ister. §8 ortam eşitliği yine kaydedilir |
| D10 | UAT katılımcıları ve "imza" biçimi (GitHub yorumu yeter mi) | **verildi (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | ≥ 3 kişi (≥ 2 gerçek son kullanıcı). İmza: (a) GitHub erişimi olan katılımcı kendi hesabıyla #372 yorumu; (b) erişimi olmayan katılımcı adı ve tarihiyle doldurduğu sonuç dosyasını proje sahibine teslim eder, sahip dosyanın SHA-256'sıyla #372'ye kendi yorumunu yazar, ham dosya arşive girer. Ajan hiçbir katılımcı adına imza atmaz. Katılımcı adları sonra belirlenir |
| D11 | Örnek başına `MAX_ACTIVE` 2 ile 3 iki ayrı koşuyla karşılaştırılsın mı | **verildi: hayır (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | Tek koşu, örnek başına 2 (toplam 4). S2'de `503 solver_busy` oranı `s2_503_ratio_max`'ı aşarsa hüküm `REWORK` olur; 3 yalnız yeni sahip kararı, yeni eşik dosyası ve yeni `run_id` ile denenir. Bu kural sonuç görülmeden önce yazılmıştır |
| D12 | S7(b) bilinçli cgroup OOM provası test sunucusunda kabul mü | **verildi: evet (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | `s7b_required` = `true`. Prova canlıya geçmeden önce yapılır; ardından `MemoryMax` drop-in kaldırılır ve birimin `MemoryMax=2G` değerine döndüğü (`systemctl show -p MemoryMax`) kayda geçer |
| D13 | `INCONCLUSIVE` durumunda aynı mühürle yeniden koşuya önceden izin | **verildi: koşullu evet (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | Koşullar §7'de |
| D14 | Ham günlüklerin yeri (depoda redakte mi, yalnız arşivde mi) | **verildi (4 Aralık 2026, sohbette; sahip kaydı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576), 6 Aralık 2026)** | Depoda redakte özet + her ham dosyanın SHA-256 manifesti; ham hâli `/home/vest/qit_archives/` altında `.tar.zst` + `ARCHIVE_INDEX.md` satırı. Arşivin şifreli kopyası `QIT-secure-backups` altına proje sahibince alınır (tek kopya riski; D9 gereği ham günlükler sunucudan silinir) |
| D15 | Çalıştırma | **ayrı ve açık onay** | Mühürden sonra, §9 kapısıyla |

Bu kararlar mühürden önce kesinleşir; mühürden sonra değiştirilemez.

**Onay kaydı kuralı notu (6 Aralık 2026):** Bu tablodaki D6–D14 hücreleri 4 Aralık'ta "sahibin kendi kaydı bekleniyor" diyordu (16 Aralık 2026'da yoruma bağlandı, aşağıda). K6 §8 S2 kuralı #369 yorumu 7460372143 ile değişti: sohbette açık talimatla koordinatör Claude oturumunun gönderdiği ve bunu belirten birinci tekil şahıs onay yorumu sahibin onayı sayılır; üçüncü kişi diliyle aktarım sayılmaz (`K6_PRODUCTION_APPROVAL_PREPARATION.md` §8 S2). D6–D14 için sahip onayı [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576) ile verildi (6 Aralık 2026 16:46 UTC, "Sahip onayı — K4 kararları D6–D14"); yorum `a9ce223` metnine atıf yapar ve D6–D14 satırları o metinle bugünkü metin arasında aynıdır (PR #488 koordinatör incelemesi). #357 yorumu 7460338782 yalnız K1 kararları ve WireGuard erişimini kapsar. **Düzeltme (16 Aralık 2026):** bu notun önceki hâli "D6–D14 için ayrı onay yorumu hâlâ bekleniyor" diyordu; bu, 6 Aralık yorumundan sonra eskidi (`SEAL_READINESS_REHEARSAL.md` §3).

## 1. İddia

**İddia tipi:** işletim kapasitesi (mühendislik kapısı). İstatistiksel çıkarım veya algoritma karşılaştırması değildir.

**Birincil iddia:** "Test edilen SHA'da, mühürlenen yapılandırma ve dondurulmuş iş yüküyle, bu sunucuda, sunucunun WireGuard tüneli üzerinden, S0–S11 senaryolarının ön kayıtlı eşiklerinin hepsi karşılandı; ağ UAT'ının tüm zorunlu adımları her katılımcıda `PASS` oldu; rollback provası eşik içinde kaldı."

**Çürütme:** tek bir senaryo `FAIL` → K4 `REWORK` (ilgili K1/K2/K3 kalemine geri). Herhangi bir senaryo `INCONCLUSIVE` veya `NOT_RUN` → K4 `PASS` olamaz.

## 2. İş yükü modeli

- **Problem tipleri (D2):** `production_scheduling` (iş × makine) ve `constrained_resource_allocation` (görev × kaynak). Her senaryo kaydında `problem_type` alanı bulunur; S9 hükmü tip başına ayrıdır.
- **Boyut (D3):** temsilî yük 50 × 5 (çizelgeleme) ve 50 × 10 (atama); içe aktarma üst sınırı 100 satır. Stres kolu: 120 × 8 çizelgeleme ve 500 × 100 CRA (12 örnek). Üretim çizelgeleme tarafında 500 × 100 örnek **yoktur**; gerçek boyutlu üretim örnek seti D8 kararına bağlı olarak hazırlanır, hazırlanmazsa iddia 120 × 8 ile sınırlı kalır.
- **Kullanıcı döngüsü (D6 verildi; tepe yükünde 10 kullanıcının hepsi aynı anda aktif):** sayfa yükü (`/`, statik) → içe aktarma (şablon CSV/XLSX, döngülerin %20'si) → v2 önizleme/onay → çözüm (`decision/solve` %50, `compare` %10, `scenario` %10) → dışa aktarma; düşünme süresi kullanıcı başına plan dosyasında sabit. LLM `/v1/interpret` döngülerin %20'si. K2 (#395) gereği her `/v1/interpret` eylemi `llm_data_consent` değerini **plana açıkça yazar** (yük dosyası dondurulmuş kalır; istemci bayrağı gönderim anında gövdeye ekler ve kayda geçirir). D8 gereği sağlayıcıya yalnız sentetik `data` gidebilir; `llm_data_consent: true` kolu yalnız sentetik `data` içeren yükle ve ayrı `phase` etiketiyle (`llm_consent`) koşulur. Sunucuda `QIT_LLM_PROVIDER` izin listesi kullanılan sağlayıcıyı içermelidir (boşsa LLM kapalıdır ve S11 `INTERPRETER_UNAVAILABLE` verir; env dosyasının SHA-256'sı koşu kökeninde kaydedilir).
- **Süre sınırı:** yük isteklerinde `cp_sat.time_limit` `QIT_HTTP_SOLVER_TIMEOUT_SECONDS`'ın altında sabitlenir (20 s, TIMEOUT 30 s; K1 kararı, `solve_time_limit_s`).
  - **#372 kararı (15 Aralık 2026, [yorum 7730485146](https://github.com/itopall/QIT/issues/372#issuecomment-7730485146)):** Pilot env'de `QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS=25`. 25 s'yi aşan `time_limit` 400 `INVALID_REQUEST` alır; planlardaki 20 s değeri bu tavanın altındadır.
  - Mühürlü planlarda çözüm eylemleri **açık `cp_sat.time_limit` (20 s) ile `/v1/solve`** kullanır. Bu, D6 kullanıcı döngüsündeki `decision/solve` %50 payını da kapsar: mühürlü planda bu pay `decision/solve` yerine açık `time_limit` ile `/v1/solve` eylemi olarak yazılır (D6 satırındaki uç adı mühür PR'ında buna göre hizalanır). `decision/*` uçları istemciden CP-SAT ayarı almaz; süreyi yürütme süresinden türetir (`decision/solve` 25 s, `decision/scenario` çözüm başına 12,5 s). Bu yüzden S2'nin 0,8 × 20 = 16 s çözüm p95 ölçütünü geçemezler. S2 ölçütü korunur, değiştirilmez.
  - Senaryo (12,5 s) ile tek çözüm (25 s) arasındaki fark pilot için kabul edildi ve kullanıcı kılavuzunda belgelendi.
  - **K4 koşusunda ölçülecek (eşik değil, kayıt):** (a) `decision/solve` + `solver: adaptive_lns` davranışı (LNS değiştirilmedi, #335 mühürlü duvar bütçesi); (b) iki eşzamanlı çözümde alt süreç başlatma + model kurma + doğrulama süresinin 5 s uygulama payına sığıp sığmadığı. Pay yetmezse sahip kararıyla değiştirilir.
  - **Mühürde açıktı (16 Aralık 2026'da karara bağlandı):** `decision/solve` payı yukarıdaki kuralla `/v1/solve`'a geçer; açık kalan yalnız kullanıcı döngüsündeki `compare` ve `scenario` eylemlerinin (süre sınırı alamazlar) karışık yükte kalıp kalmayacağı ve S2 çözüm p95 ölçütüne hangi etiketle gireceği. İlk sahip kararı bunu belirtmiyordu; mühür PR'ında karara bağlanması öngörülmüştü. **Karar (16 Aralık 2026, [#372 yorumu 7776114749](https://github.com/itopall/QIT/issues/372#issuecomment-7776114749)):** `compare` ve `scenario` eylemleri S2 karışık yükünden çıkarılır ve D6 sapması olarak kaydedilir; mühürlü planlarda D6 döngüsünün çözüm adımı yalnız `/v1/solve` (`solve*` etiketi) eylemidir. Gerekçe: `analyze_k4.py` S2'de `solve*` dışındaki her etiketi çözüm dışı sayıp p95 < 500 ms uygular; saniyeler süren bu eylemler karışık yükte kalsaydı S2 ölçüt dışı nedenle `FAIL` olurdu. Mühürlü analiz betiği değişmez.
- **Plan biçimi:** `qit.k4.plan.v1` (`docs/reports/k4/plan.example.json`): kullanıcı takma adı, `start_at_s`, `repeat_until_s`, `think_time_s`, eylem listesi (`label`, `method`, `path`, `payload`, `phase`, `concurrency`, `problem_type`, `auth`, `origin_override`, `cookie_from`, `abort_after_s`). Her yük dosyasının SHA-256'sı planda dondurulur.

### 2.1 Kayıt etiketleri (analiz sözleşmesi)

`analyze_k4.py` hükmü yalnız bu etiketlerden türetir; plan dosyaları bunlara uyar.

| Senaryo | Etiketler / alanlar | Operatör olguları (`operator/events.jsonl`) |
|---|---|---|
| S0 | `unauth` (401), `auth` (200), `bad_origin` (400) | `nginx_t_ok`, `port_8000_external_closed`, `outside_wireguard_tcp_closed` (#409) |
| S1 | `solve*` + `concurrency`, `health`; her çözüm kaydında `request_id` | uygulama olay günlüğü (`server/app_events_<örnek>.jsonl`) |
| S2 | `solve*` (çözüm), diğer etiketler (çözüm dışı) | — |
| S3 | tüm kayıtlar (`user` sayısı); nginx `status`/`upstream_status` | `source_address_per_user` (#418; istemci kaydındaki kullanıcı ↔ kaynak adres bire bir); `nginx_remote_addr_matches_source` (`request_id` ile eşleşen nginx satırındaki `remote_addr` = istemcinin `source_address`'i; otomatik); `s3_distinct_tunnel_addresses` (#409; nginx `$remote_addr`'den sayılır, operatör olgusu, betimleyici) |
| S4 | `cross_cookie`, `cross_approval` | — |
| S5 | `import`, `solve*` | — |
| S6 | `timeout_solve`, `after` | — |
| S7 | `rlimit`, `solve*`; S7(b): `survivor`, örnekleyici `phase=s7b` | — |
| S8 | `abort` (`abort_after_s`), `after` | — |
| S9 | `solve*` + `problem_type` + `child_vmhwm_kib` | — |
| S10 | `recovery_solve` (`t_start_epoch`, `latency_ms`; arızadan sonra gönderilen yeni çözüm), `health` (bilgi), `other_instance` | `fault_injected_epoch`, `fault_instance` (öldürülen örnek, ör. `a`; arıza etkisi o örneğin `server/cgroup.jsonl` kayıtlarında arıza sonrası `nrestarts` artışı veya `main_pid` değişimiyle doğrulanır, kanıt yoksa `fault_effect` ve `rto` `INCONCLUSIVE`), `lost_sessions`, `alarm_fired` |
| S11 | `phase=llm_load` `health`; `phase=provider_outage` `interpret`, `solve*`; `phase=llm_cap` `interpret`; her `interpret` kaydında `llm_data_consent` (bool) | — |
| Hepsi | örnekleyici `--snapshot start` / `--snapshot end` (her örnek için ayrı satır, `instance` alanı) | `manual_stop` |

**Kimlik eşleşmesi (`request_id`).** K3 (#398) `X-Request-ID`'yi nginx `$request_id` olarak üretir (istemcinin gönderdiği başlık ezilir), uygulama olay günlüğüne yazar ve yanıtta yankılar. Yük istemcisi yanıt başlığını her kayda `request_id` olarak yazar (geçersiz/çoklu/yok → `null`; nginx'in kendi ürettiği 429/504 yanıtı başlık taşımaz). Analiz, nginx satırı (`rid=`), uygulama `solve` olayı ve istemci kaydını bu kimlikle eşleştirir ve `derived/verdicts.json` altına betimleyici bir `correlation` bloğu yazar (eşleşen kayıt sayısı, örnek başına dağılım, durum uyuşmazlığı). Hüküm üreten kullanımları: S1 (tek örnek, `outcome=busy`; aşağıda) ve S3 (nginx satırının senaryoya atfı).
## 3. Kanıt etiketi, iddia tavanı ve yasak cümleler

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic` / anonim (D8: gerçek veri yok). Sunucu, nginx, TLS, WireGuard ve HTTP yığını gerçektir. |
| Döngü | `open` (eşikler koşudan önce sabit) |
| `sealed` | Hedef: evet (§11). Bu taslak: **hayır**. |

**İzin verilen en güçlü cümle:**

> "SHA `<test edilen>`, yapılandırma `<eşik dosyası SHA>` ve dondurulmuş iş yükü `<plan SHA'ları>` ile, `<sunucu>` üzerinde, WireGuard tüneli üzerinden, `<kullanıcı modeli>` altında S0–S11 ön kayıtlı eşiklerinin hepsi karşılandı."

**Yasak cümleler:**
- "Üretime hazır" / "production GO" (K6'nın kararıdır; K4 yalnız kanıt sağlar).
- "N kullanıcıyı kaldırır" (yalnız ölçülen modelde ve ölçülen süre için geçerlidir).
- "Gerçek veri boyutunda" (D8 gerçek veriye izin vermediyse veya üretim tarafı 500 × 100 ölçülmediyse).
- "Yüksek erişilebilir" (D7 RTO'su tanımlanıp S10 `PASS` olmadıkça).
- `INCONCLUSIVE` bir senaryo için "geçti", "büyük olasılıkla geçer" veya benzeri.
- Kuantum, QPU veya sezgisel çözüm kalitesi hakkında herhangi bir cümle (K4 kapsamı dışıdır).

Kanıt sınıfı ajan/operatör tarafından raporlanır; koşu CI'da tekrarlanmaz (`CI_UNVERIFIED`).

## 4. Senaryolar ve PASS kuralları

Ortak kurallar: her senaryo boşta ve `oom_kill` = 0 iken başlar (`--snapshot start`; sağlanmazsa `INCONCLUSIVE`); bitişte (`--snapshot end`) yetim ve çocuk süreç 0 (aksi `FAIL`); iki örnekli dağıtımda başlangıç/bitiş koşulları ve cgroup denetimleri **her örnek için ayrı** değerlendirilir (örnek başına kayıt yoksa `INCONCLUSIVE`; `instances` eşiği); eksik ölçüm veya boş eşik `INCONCLUSIVE`, asla `PASS` değil; yeniden koşu yok (D13 hariç); başarısız senaryo raporda kalır; beklenen senaryolar dışında 5xx veya çökme gözlenirse operatör durdurur ve `manual_stop` kaydeder → `FAIL`.

| # | Senaryo | PASS kuralı | K1/K2/sahip eşiği |
|---|---|---|---|
| S0 | Ön kontrol: `nginx -t`, kimliksiz 401, kimlikli 200, Host/Origin 400, 8000 dışa kapalı; **WireGuard dışından TCP 22, 443 ve 8000 kapalı** (#409: WireGuard'ı kapalı bir dış makineden sunucunun genel adresine bu portlarda bağlantı kurulamaz; dışarıda yalnız UDP 51820 açık; olgu `outside_wireguard_tcp_closed`) | Hepsi beklenen; aksi hâlde S1–S11 `NOT_RUN` | — |
| S1 | Kademeli eşzamanlılık (#408 kuyruğuyla): 1, 2, `MAX_ACTIVE`, `MAX_ACTIVE+QUEUE_MAX`, `MAX_ACTIVE+QUEUE_MAX+2` ağır çözüm (tek örneğe, her istek **ayrı kullanıcıdan**); ayrıca aynı kullanıcıdan eşzamanlı 2 çözüm (`solve_same_user`) | k ≤ `MAX_ACTIVE+QUEUE_MAX`: hepsi 200 `VALID`; k > `MAX_ACTIVE` kademesinde uygulama olayına göre tam k−`MAX_ACTIVE` istek `queue_outcome=queued`, her bekleme ≤ `queue_wait_s` ve hepsi tek örnekte; en üst kademe: tam `MAX_ACTIVE+QUEUE_MAX` × 200 ve 2 × 503 `solver_busy`, hepsi **tek örnekte**, 503'ler `outcome=busy` ve `queue_outcome=queue_full` (`configuration` değil), olaydaki `max_active` eşikle aynı; `solve_same_user`: biri 200 `VALID`, diğeri `s1_user_limit_status` + `s1_user_limit_error_code` (409 `solve_in_progress`); `/health` p95 < 500 ms; yetim 0. Ağır çözümün süre sınırı ≤ `queue_wait_s` / ⌈`QUEUE_MAX`/`MAX_ACTIVE`⌉ olmalıdır (2 slot, 5 bekleyen, 60 s → ≤ 20 s; plan 15 s), aksi hâlde kuyruktakiler `queue_timeout` alır | `max_active`, `queue_max`, `queue_wait_s`, `s1_user_limit_*` (K1, #408) |
| S2 | Kararlılık ≥ 60 dk, hedef kullanıcı modeli, karışık iş yükü (iki tip) | **Her örnek için:** `memory.peak` < %75 `memory.max`; `oom_kill` = 0; ana RSS eğimi < 50 MiB/saat; `pids.peak` < %70 `pids.max`; çözüm içinde 503 (kuyruk dolu veya kuyruk zaman aşımı) ≤ %5; çözümde 200/503 dışı durum yok (kullanıcı döngüsü ardışık olduğundan 409 `solve_in_progress` `FAIL`); kuyruk bekleme p95 (uygulama olayı `queue_wait_ms`) ≤ `s2_queue_wait_p95_s`; çözüm dışı p95 < 500 ms; çözüm p95 (istemci gecikmesi, kuyruk beklemesi dahil) ≤ 0,8 × süre sınırı; `NRestarts` değişmez; yetim 0 | `solve_time_limit_s` (K1), `s2_queue_wait_p95_s` (#408), D6 |
| S3 | 10 kullanıcı, **her biri ayrı WireGuard tünel adresinden** (#409; SNAT yok), gerçek sayfa yükü dahil. IP başına hız sınırının (5 r/sn, patlama 10) eşzamanlı meşru kullanıcıları birbirine bağlamadığını gösterir | nginx kaynaklı 429 (`upstream_status` boş/`-`) = 0; 10 kullanıcı kaydı; her kullanıcı tam bir kaynak adresten, her adres tam bir kullanıcıdan gelir (`source_address_per_user`, #418: bire bir değilse veya adres kayıtlı değilse `INCONCLUSIVE`); `request_id`'li her kayıtta nginx'in gördüğü `$remote_addr` istemcinin `source_address`'ine eşittir (`nginx_remote_addr_matches_source`: eşleşen satırda adres farklıysa `FAIL`; kaynak adres, nginx satırı veya `remote_addr` alanı yoksa `INCONCLUSIVE`; K4 JSON biçimi `remote_addr` alanını taşır); operatör olgusu `s3_distinct_tunnel_addresses` (nginx `$remote_addr`) ≥ 10 betimleyicidir (aşağıda #409 notu) | nginx K4 log biçimi (§6) |
| S4 | K2 izolasyonu: A'nın çerezi B'nin kimliğiyle; A'nın `approval_id`'si B'den | K2'de tanımlı ret kodu %100; veri sızıntısı 0. `cross_cookie` istekleri sahiplik denetleyen yollara gider (`approve`, `decision/*`, `editor/canonical`); `editor/state` B'ye kendi boş durumunu 200 ile döndürür ve ret ölçütü değildir | `s4_reject_statuses` (K2) |
| S5 | `MAX_ACTIVE` çözüm (aynı örneğe giden **ayrı kullanıcılardan**, #408) sürerken 2 içe aktarma | İçe aktarmalar 200 veya `IMPORT_BUSY` (içe aktarma kuyruğa girmez); çözümler 200 `VALID`; çocuk süreç tepe ≤ `MAX_ACTIVE+2` (her örnekte; kuyruktaki istek çocuk süreç başlatmaz) | `max_active` (K1) |
| S6 | Zaman aşımı ucu | 504 ≤ TIMEOUT + 2 s; bitişte çocuk yok; sonraki istek 200. **Tetikleyici (16 Aralık 2026 sahip kararı, [#372 yorumu 7776114749](https://github.com/itopall/QIT/issues/372#issuecomment-7776114749)):** yalnız S6 penceresinde iki örneğe birden env drop-in'i ile `QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS` yükseltilir (ör. 40; `QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS` = 40 sınırı içinde), `QIT_HTTP_SOLVER_TIMEOUT_SECONDS` = 30 üretim değeri olarak kalır; `timeout_solve` 120 × 8 örneğini `cp_sat.time_limit` = 35 ile gönderir ve çocuk 30. saniyede öldürülür (§9 adım 5a) | `solver_timeout_s` (K1) |
| S7 | Bellek ucu: (a) `RLIMIT_AS` aşımı; (b) düşük `MemoryMax` drop-in ile cgroup OOM. **S7(a) tetikleyicisi (16 Aralık 2026 sahip kararı, [#372 yorumu 7776114749](https://github.com/itopall/QIT/issues/372#issuecomment-7776114749)):** hedef örneğe düşük `QIT_HTTP_SOLVER_MEMORY_MB` drop-in'i (değer ön provada çocuğun `VmPeak` değeri ölçülerek, 50 × 5 çözümünün kesin 507 aldığı en yüksek değer, ≥ 128; ölçümüyle mühüre yazılır); `rlimit` hedef örneğe, `solve_other` öbür örneğe düşen bir kullanıcıdan, ikisi aynı anda başlar (§9 adım 5a). Sentetik büyük yük kullanılmaz | (a) 507, diğer çözüm 200 `VALID`; (b) düşük `MemoryMax` drop-in'i hedef örneğe konur: en az bir örnekte `oom_kill` artar; hiçbir örnekte ana PID ve `NRestarts` değişmez; diğer oturum 200 | `s7b_required` (D12); K1/K3 `OOMPolicy=continue` + OOM önceliği |
| S8 | Çözüm sürerken istemci bağlantıyı keser | `ABORTED_BY_CLIENT` kaydı; bitişte çocuk yok; sonraki 200 | — |
| S9 | Gerçek boyut belleği, iki problem tipi, sıralı | Her çocuk VmHWM < 384 MiB; hepsi 200 `VALID` (veya ön kayıtlı `FEASIBLE`); tip başına ayrı hüküm. **Uç noktası (16 Aralık 2026, #493 koordinatör N1):** S9 eylemleri `/v1/solve` (veya `/v1/solve-intake`, `/v1/solve-draft`) ile ve `solve*` etiketiyle yazılır; `child_vmhwm_kib` yalnız bu yanıtların `metadata` alanındadır, `decision/*` gövdesinde yoktur ve orada S9 `INCONCLUSIVE` kalır. **Alt sınır (#493 N4):** değer çocuğun yanıtı `json.dumps` ile serileştirmeden önce okuduğu VmHWM'dir. Çözüm ve doğrulama tepesini kapsar, okumadan sonraki serileştirme ve yazma artışını kapsamaz; bu yüzden çocuk sürecin ömür boyu tepesinin alt sınırıdır ve S9 `PASS` bu alt sınıra göredir | `metadata.child_vmhwm_kib` (#489, PR #493; §5) |
| S10 | HA geçişi: yük altında iki örnekten biri `kill -9` (makine arızası kapsam dışı, D7) | Arızadan sonra gönderilen **yeni bir çözüm isteğinin** 200 `VALID` ile bitişi ≤ RTO (D7 ölçütü; `/health` ölçüt değildir); kaybolan oturum ≤ kabul; alarm üretildi; diğer örnek 200 | `s10_rto_s`, `s10_expected_lost_sessions_max` (D7) |
| S11 | LLM: çözüm yükü altında `/v1/interpret`; sağlayıcı kesintisi; LLM tavanı; veri onayı (K2) | `/health` p95 < 500 ms; kesintide 502 `PROVIDER_FAILURE` ve çözümler 200 `VALID`; tavan aşılınca belirlenen ret kodu; her `interpret` isteği `llm_data_consent`'i açıkça bildirir ve onaysız (`false`/bildirimsiz) istekte 200 yanıtın `data_sent_to_provider` değeri `true` değildir (`true` ise `FAIL`; alan yoksa `INCONCLUSIVE`) | `s11_llm_cap_reject_status` (K1). **Pilotta kapsam dışı** (D5, 7 Aralık 2026) |

**Hüküm (`analyze_k4.py`):** senaryo başına `PASS` / `FAIL` / `INCONCLUSIVE` / `NOT_RUN` / `OUT_OF_SCOPE` (eşik dosyasındaki `out_of_scope_scenarios`; değerlendirilmez). Genel: kapsamdaki senaryoların hepsi `PASS` → `PASS`; herhangi bir `FAIL` → `REWORK`; aksi hâlde `INCONCLUSIVE`. Hükümler yalnız ham kayıtlardan, değiştirilmemiş analiz betiğiyle türetilir; elle hüküm yazılmaz.

> [!NOTE]
> **D7 uyum maddeleri (5 Aralık 2026 hizalamasında araca işlendi; plan tarafı mühürde kalır).**
> (1) RTO artık D7 ölçütüyle ölçülür: `analyze_k4.py` S10'da arızadan sonra gönderilen `recovery_solve` isteğinin 200 `VALID` bitiş anını (başlangıç + gecikme) arıza anıyla karşılaştırır; `health` kaydı yalnız bilgidir. Plan, arıza anından sonra hedef kullanıcının (öldürülen örneğe yapışık) çözüm isteklerini sürdürmelidir.
> (2) `max_active` sınırı örnek başınadır (nginx `hash $remote_user consistent`, kullanıcı adına yapışkan). S1 ve S5 planı bu yüzden tek örneğe giden istekler üretmelidir: kimlik dosyasında **aynı Basic Auth kullanıcı adına** eşlenen birden çok plan takma adı (ör. `u01`…`u04`); böylece nginx hepsini aynı örneğe yönlendirir. Aynı kullanıcı adıyla eşzamanlı oturumların K2 izolasyonuyla çakışmadığı mühürden önce doğrulanır [V]. Kanıt, istemcinin tahmini değil uygulama olay günlüğüdür (`request_id` ile örnek eşleşmesi; analiz denetimi `k_top:single_instance_busy_outcome`); günlük yoksa S1 `INCONCLUSIVE`.

> [!IMPORTANT]
> **#408 hizalaması (6 Aralık 2026; sahip kararı #357 yorumu, uygulama issue #408).** Kapasite doluyken çözüm isteği reddedilmez; örnek başına en çok `QUEUE_MAX` (5) istek bağlantı açıkken en çok `queue_wait_s` (60 s) sırada bekler. Kuyruk doluysa veya bekleme dolarsa 503 `solver_busy` + `Retry-After` döner (`error.details.reason`: `queue_full` / `queue_timeout`). Kimlik modu açıkken kullanıcı başına aynı anda en çok 1 çözüm (çalışan + kuyruktaki) çalışır; ikinci istek 409 `solve_in_progress` alır ve kuyruğa girmez.
> (a) D7 notu (2)'deki **aynı Basic Auth kullanıcı adına eşlenen takma adlar** yöntemi S1 ve S5 için artık kullanılamaz: aynı kullanıcının eşzamanlı ikinci çözümü 409 alır. S1/S5 planı, `hash $remote_user consistent` ile **aynı örneğe düşen ayrı sentetik kullanıcılar** kullanır (S1 en üst kademe için en az `MAX_ACTIVE+QUEUE_MAX+2` = 9 kullanıcı). Kullanıcıların aynı örneğe düştüğü mühürden önce ön prova olay günlüğüyle doğrulanır [V]; analiz bunu yine `request_id` eşleşmesiyle denetler.
> (b) `solve` olayı `queue_outcome` (`immediate`, `queued`, `queue_full`, `queue_timeout`, `user_limit`, `cancelled_in_queue`), `queue_wait_ms`, `queued_ahead`, `queue_max` alanlarını taşır; iki 503 türü de `outcome=busy` kalır.
> (c) Yük istemcisinin çözüm zaman aşımı en uzun bekleme + çözüm tavanını kapsamalıdır: `run_k4_load.py --timeout-s` varsayılanı 125 s; nginx `proxy_read_timeout 120s` (75 s bekleme + 40 s çözüm tavanı = 115 s, #412) değerinden büyüktür, böylece askıdaki örnekte istemci kendi kesmeden nginx'in 504'ünü kaydeder.
> (d) S10: öldürülen örnekte kuyrukta bekleyen istekler kaybolur (D7 oturum kaybı kabulüyle tutarlı; nginx POST'u diğer örnekte yeniden denemez).

> **#409 notu (S3 ve tünel adresleri; 6 Aralık 2026).** Eski S3 ("tek NAT IP'den 10 kullanıcı") kurum VPN'i ve SNAT varsayımına dayanıyordu; WireGuard mimarisinde gerçek durumu yansıtmaz. Yeni mimaride her kullanıcı kendi `/32` tünel adresiyle gelir ve nginx `$binary_remote_addr` sınırı kullanıcı başınadır. **Yük istemcisinin tünel adreslerini temsili:** yük istemcisi makinesi için koşu süresince tek bir K4 eşi açılır; sunucudaki bu eşin `AllowedIPs` değeri bir adres bloğudur (`10.80.0.200/28`, `wg0.conf.example` aralığı `.200–.215`) ve istemcinin WireGuard arayüzüne bu bloktaki adresler atanır. Her sanal kullanıcı kendi kaynak adresine bağlanmış (`bind`) bağlantılarla istek gönderir; nginx böylece 10 farklı `$remote_addr` görür. Sunucu WireGuard'ı eşin `AllowedIPs` bloğundaki her kaynak adresini kabul eder, başka bloktan gelen paketi düşürür. Koşudan sonra K4 eşi kaldırılır (Kılavuz §13.4).
>
> - **Araç desteği ([#418](https://github.com/itopall/QIT/issues/418), 7 Aralık 2026):** `scripts/run_k4_load.py --source-addresses <liste|aralık|dosya>` (ör. `10.80.0.200-10.80.0.215`) plandaki n. kullanıcıyı n. adrese bağlar; o kullanıcının tüm bağlantıları `http.client` `source_address` ile o adresten çıkar ve her kayda `source_address` yazılır (`run_meta.json`'a eşleme de). Adres sayısı kullanıcı sayısından azsa, adres tekrar ediyorsa veya geçersizse koşu başlamaz; gerçek koşuda her adresin yük makinesinde tanımlı olduğu kanıt dizini açılmadan `bind` ile denetlenir (paket göndermez). Seçenek verilmezse davranış değişmez (`source_address` = `null`) ve S3 ayrı adresleri kanıtlayamaz: `source_address_per_user` `INCONCLUSIVE` olur. Araç testleri enjekte taşımayla çalışır; WireGuard arayüzü ve nginx ile **gerçek koşu yapılmadı**.
> - **Yük makinesi adresleri:** K4 eşinin `AllowedIPs` bloğundaki adresler yük makinesinin WireGuard arayüzüne koşudan önce eklenir, koşudan sonra kaldırılır (Kılavuz Bölüm 13.9).
> - **Kanıt:** operatör, S3 penceresindeki nginx `qit_pilot` satırlarının ilk alanından (`$remote_addr`) ayrık adres sayısını `operator/events.jsonl`'a `s3_distinct_tunnel_addresses` olarak yazar. `analyze_k4.py` bu olguyu değerlendirmez (betimleyicidir, hüküm vermez); S3 hükmü istemci kaydındaki `source_address_per_user` denetimine dayanır (#418). nginx `$remote_addr` ↔ istemcinin `source_address`'i eşleşmesi otomatik karşılaştırılır: `analyze_k4.py` `NGINX_LINE` `qit_pilot` satırının ilk alanını `remote_addr` olarak ayrıştırır (K4 JSON biçimi `qit_k4` de bu alanı taşır) ve `s3_nginx_address_check` denetimi `request_id` ile eşleşen satırda karşılaştırmayı yapar (`nginx_remote_addr_matches_source`, S3 satırı ve §2.1). **Düzeltme (16 Aralık 2026):** bu maddenin önceki hâli eşleşmenin "otomatik karşılaştırılmaz" olduğunu ve `qit_pilot` biçiminin `$remote_addr`'i ayrıştırmadığını, işin açık kaldığını söylüyordu; analiz betiğindeki denetimle eskidi (`SEAL_READINESS_REHEARSAL.md` §3, PR #488 bulgu N2).
> - **Ön prova:** sahibin makinesindeki ön provada WireGuard olmayabilir; o koşu yalnız araç ve plan provasıdır. K6 kanıtı olan koşu **kiralık sunucuda WireGuard üzerinden** yapılır.
> - Eski VPN/SNAT riski için örnek iki bölgeli sınır (`deploy/pilot/nginx-rate-limit-two-zones.example.conf`) örnek olarak kalır, canlı şablona alınmaz; #361'deki "VPN SNAT için hız sınırı" maddesi bu kararla kapanır.

### 4.1 Eşikler

Eşikler `docs/reports/k4/thresholds.draft.json` dosyasındadır. Boş (`null`) eşiği analiz `INCONCLUSIVE` sayar. Sahibin 7 Aralık 2026 kararları (#372 yorumu 7490430336; #364 ve #366 yorumları) boşları doldurdu; S11 kapsam dışıdır. Dosya hâlâ `DRAFT — NOT SEALED`'dır:

| Eşik | Taslak değeri | Kaynak |
|---|---|---|
| `instances` | `["a", "b"]` | D7 (#361, PR #396): şablon birim örnekleri; örnek başına denetimler bu listeyle yapılır |
| `max_active` | 2 (örnek başına) | D7 (#361); D11: tek koşu |
| `queue_max` / `queue_wait_s` | 5 / 60 (örnek başına) | #408 (sahip kararı, #357 yorumu); uygulama varsayılanları `QIT_HTTP_SOLVER_QUEUE_MAX`, `QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS` |
| `s1_user_limit_status` / `s1_user_limit_error_code` | 409 / `solve_in_progress` | #408 |
| `s2_queue_wait_p95_s` | 30 | #408; sahip kararı 7 Aralık 2026 (#372) |
| `solver_timeout_s` | 30 | Sahip kararı 7 Aralık 2026 (#372) |
| `solve_time_limit_s` | 20 | Sahip kararı 7 Aralık 2026 (#372) |
| `s4_reject_statuses` | `[409]` | K2 kodundan okundu: `SnapshotError` varsayılan durumu 409 (`qit_solver/business/production_v2_snapshots.py`); başkasının kaydı `PREVIEW_OWNER_MISMATCH` / `APPROVAL_OWNER_MISMATCH`, öbür örnekte bulunmayan kayıt `*_NOT_FOUND`, ikisi de 409 |
| `s7b_required` | `true` | D12 |
| `s10_rto_s` | 30 | D7 |
| `s10_expected_lost_sessions_max` | 7 | Sahip kararı 7 Aralık 2026 (#372): çöken örnekte 2 aktif çözüm + en çok 5 kuyruk isteği |
| `out_of_scope_scenarios` | `{"S11": …}` | Pilotta LLM kapalı (#366 sahip kararı, 7 Aralık 2026) |
| `s11_llm_cap_reject_status` | _boş_ (S11 kapsam dışı) | K1 LLM tavanı (#365). Kodda gözlenen ret: 503 `LLM_BUSY` + `Retry-After`; değer sahip/K1 kararıyla mühürde yazılır |
| `s11_llm_cap_reject_error_code` | _boş_ (isteğe bağlı) | Doluysa tavan reddinde `error.code` de eşleşmelidir (ör. `LLM_BUSY`); boşsa yalnız durum kodu |
| `rollback_recovery_s_max` / `rollback_outage_s_max` | 300 / 30 | §13: karardan kalıcı `/ready` 200'e süre ve en uzun kesinti; sahip kararı 7 Aralık 2026 (#364, #372) |
| `health_p95_ms`, `non_solve_p95_ms` | 500 | #372 |
| `memory_peak_ratio_max` / `pids_peak_ratio_max` | 0,75 / 0,70 | #372 |
| `main_rss_slope_mib_per_h_max` | 50 | #372 |
| `s2_min_duration_s` / `s2_503_ratio_max` / `solve_p95_factor` | 3600 / 0,05 / 0,8 | #372 |
| `s9_child_vmhwm_kib_max` | 393216 (384 MiB) | #372 |

Mühürde dosyanın kendisi dondurulur; `analyze_k4.py` çıktısı eşik dosyasının SHA-256'sını (`thresholds_sha256`) kaydeder.

## 5. Ölçüm toplama

| Ölçüm | Nerede | Araç |
|---|---|---|
| `memory.current/peak/max`, `memory.events` (`oom_kill`), `pids.current/peak/max`, `cgroup.procs` — **her örnek ayrı** | `/sys/fs/cgroup/system.slice/system-qit\x2dpilot.slice/qit-pilot@<a\|b>.service/` | `k4_server_sampler.py` (varsayılan: `a` ve `b`; 1 s; senaryo başı/sonu anlık görüntü; satırda `instance`, `unit`) |
| Ana süreç RSS, `NRestarts`, `MainPID`, `InvocationID` (örnek başına) | `/proc/<MainPID>/status`, `systemctl show qit-pilot@<örnek>.service` | aynı |
| Çocuk süreçler, yetimler, alt sınır VmHWM | örneğin `cgroup.procs` üyeleri içinde `/proc/<pid>/cmdline` (`qit_solver.http_worker`), `PPid` (öbür örneğin çocuğu yetim sayılmaz) | aynı (alt sınır) |
| Uygulama olay günlüğü (`solve` olayı: `request_id`, `route`, `outcome`, `status`, `duration_ms`, `active`, `max_active`, `user_hash`; `ready_state`) | `journalctl -u qit-pilot@<örnek> -o cat` → `server/app_events_<örnek>.jsonl` (JSON olmayan satırlar analizde atlanır ve sayılır) | operatör (salt okur dışa aktarım; redakte edilmemiş ham günlük arşive gider, D14) |
| Çocuk VmHWM (birincil) | çocuk süreç → `/v1/solve*` yanıtının `metadata.child_vmhwm_kib` alanı (KiB) ve `solve` olayının `child_vmhwm_kib` alanı (yoksa `null`) | **Hazır (16 Aralık 2026 düzeltmesi).** Çocuk çıkışta kendi `/proc/self/status` VmHWM değerini okur (`qit_solver/http_worker.py`, PR #493, `36cd941`, #489); `run_k4_load.py` alanı yanıttan okur. `decision/*` gövdesinde yoktur (§4 S9). Değer `json.dumps` öncesi okunur: çözüm ve doğrulama tepesini kapsar, sonraki serileştirmeyi kapsamaz; çocuk sürecin ömür boyu tepesinin alt sınırıdır (§4 S9). Önceki metin "Henüz yok" diyor ve bu işi K1 yürütücü değişikliğine bırakıyordu. |
| İstek gecikmesi, kod dağılımı, `error.code`, sonuç durumu | istemci | `run_k4_load.py` → `client/requests.jsonl` |
| nginx 429 kaynağı, sunucu gecikmesi, `request_id` | nginx | K3 `qit_pilot` günlük biçimi (`rt=`, `us=`, `rid=`; `origin/main`'de) → `nginx/access.log`; ya da K4 `escape=json` biçimi (§6) → `nginx/access_k4.jsonl` (ikisi birden verilirse analiz durur) |
| Köken | iki taraf | `collect_run_provenance` deseni + sunucuda `pip freeze` SHA-256, env/unit/nginx dosya SHA-256'ları, çekirdek, htpasswd kullanıcı **sayısı** |

`memory.peak` her senaryo başında sıfırlanamazsa (çekirdek sürümü), senaryo başında iki örnek de yeniden başlatılır ve bu, koşu kaydına yazılır. `/ready` yanıtı kimliksiz alan beyaz listesiyle sınırlıdır (K3); sürüm/yol/PID bu yoldan toplanmaz, koşu kökeni §5 son satırındaki kayıtlardan gelir.

## 6. Henüz hazır olmayan öğeler (bu PR'ın kapsamı dışı)

**Durum notu (16 Aralık 2026):** madde 1 ve 3 artık hazırdır (K3 #364, PR #402 ve #426); başlık tarihsel olarak korunur. Madde 2 de PR #493 (`36cd941`) ile hazırdır; bu bölümde hazır olmayan öğe kalmadı.


- **nginx K4 `log_format`** (`escape=json`): **hazır (16 Aralık 2026 düzeltmesi).** Biçim `qit_k4` `deploy/pilot/nginx-qit-pilot.conf` içinde tanımlıdır; günlüğü açan parça `deploy/pilot/nginx-qit-k4-log.conf` varsayılan kapalıdır ve yalnız K4 koşusu için kurulur (K3 #364, PR #402, `e63e2fa`, 5 Aralık 2026). Önceki metin "K3 oturumu (#364 tasarım 3–6, `deploy/**`) ekler" diyordu. Bu protokol biçimi **tanımlamaz**, yalnız ona atıf yapar. Mevcut `origin/main` `qit_pilot` biçimi (`rt=$request_time us=$upstream_status rid=$request_id`) 429 kaynağını ve istek kimliğini zaten taşır; analiz bu metin biçimini (`nginx/access.log`) doğrudan okur, S3 için K4 JSON biçimi beklenmez. JSON biçimi kullanılırsa `nginx/access_k4.jsonl` olarak aynı alanlarla (`remote_addr`, `status`, `upstream_status`, `request_id`, isteğe bağlı `time_epoch`, `scenario`) okunur; iki dosya birlikte varsa analiz reddeder (tek kaynak).
- **Çocuk VmHWM raporu:** **hazır (16 Aralık 2026 düzeltmesi).** `/v1/solve*` yanıtında `metadata.child_vmhwm_kib` ve `solve` olayında (PR #493, `36cd941`, #489 CLOSED); S9 bu uçlarla yazılır (§4). Önceki metin "K1 yürütücü değişikliği (§5); gelene dek S9 `INCONCLUSIVE`. `origin/main`'de henüz yoktur" diyordu.
- **K3 rollback prosedürü** (#364 tasarım 5): **hazır (16 Aralık 2026 düzeltmesi).** Sürüm dizinleri ve rollback `deploy/pilot/qit-release.sh` ile, prosedür `deploy/pilot/PILOT_OPERATIONS_GUIDE.md` §3 ve §9.2'de (K3 PR #402, `e63e2fa`, 5 Aralık 2026; PR #426, `7071c4c`, 7 Aralık 2026); yerel R2 provası aynı mekanizmayla elle `PASS` (PR #466). Önceki metin "paralel bir oturumda yazılıyor" diyordu. Yoklayıcı (`scripts/k4_rollback_probe.py`) hazırdır ve prosedürün adım adlarını bilmez; adlar `mark` komutuna parametre olarak verilir (§13).

## 7. Durma ve dışlama kuralları

- S0 `PASS` değilse S1–S11 koşulmaz (`NOT_RUN`).
- Beklenmeyen 5xx, çökme, servis yeniden başlaması veya ana süreç kaybı: operatör senaryoyu durdurur, `manual_stop` kaydeder → `FAIL`; sonraki senaryolara ancak sistem boşta ve `oom_kill` = 0 iken geçilir.
- Yeniden koşu (D13) yalnız şu koşulların hepsiyle yapılır:
  1. Yalnız `INCONCLUSIVE` senaryo yeniden koşulur; `FAIL` asla yeniden koşulmaz (`FAIL` → `REWORK`).
  2. Neden yalnız ölçüm aracı veya erişimdir (örnekleyici, ağ/WireGuard, eksik operatör olgusu); sistem davranışından doğan belirsizlik sayılmaz.
  3. Neden, yeniden koşudan **önce** #372'ye yazılır.
  4. Aynı mühür: eşik dosyası, iş yükü planları ve test edilen SHA değişmez.
  5. Yeni `run_id`; önceki koşu `reports/k4/failed_runs/<run_id>/` altında silinmeden kalır.
  6. Senaryo başına en çok 2 yeniden koşu; sonra da `INCONCLUSIVE` ise K4 `INCONCLUSIVE` kalır ve karar proje sahibinindir.
- Hiçbir kayıt veya senaryo dışlanmaz; aykırı değer temizliği yapılmaz.
- Koşu sırasında sunucuda başka ağır iş çalışmaz; yük istemcisi sunucuda değil, WireGuard tüneline bağlı ayrı makinededir.
- Kanıt dizini (`--out-dir`) var ise koşu başlamaz; `derived/` çıktısı ezilmez.

## 8. Ortam

Test sunucusu, canlıya geçmeden önce üretim makinesinin kendisidir (D9); kayda geçecek ortam: OS/çekirdek (cgroup v2, `memory.peak` destekli), vCPU/RAM (K1 asgarisi: 4 vCPU / 6 GiB), systemd unit ve güvenlik seçenekleri, nginx, TLS, Basic Auth, WireGuard (sürüm, `wg show wg0` eş sayısı, nftables kural kümesi `nft list table inet qit_filter`; SNAT yok), env değerleri; başka iş yükü yok. **Test edilen SHA** = K1+K2+K3'ün birleştiği `origin/main` SHA'sı; sunucudaki `RELEASE` dosyası bununla eşleşir. Protokol mühür SHA'sı ayrı kaydedilir.

## 9. Çalıştırma kapısı ve yürütme adımları

1. K1 (#361, PR #396), K2 LLM veri onayı (PR #395) ve K3 tasarım 1–2 (PR #398) `main`'de. K3 tasarım 3–6 (alarm, günlük, sürüm/rollback, yedek) PR #402 (`e63e2fa`, 5 Aralık 2026) ve PR #426 (`7071c4c`, 7 Aralık 2026) ile birleşti; K1 #361 14 Aralık 2026'da kapandı (`DEC-0035`). **K1 ve K3 kısmı karşılandı (16 Aralık 2026 düzeltmesi;** önceki metin "K3 tasarım 3–6 … ve K2'nin kalan kalemleri birleşmedi; test edilen SHA belirlenmedi. Bekliyor" diyordu). Açık kalan: K2 #366 16 Aralık 2026'da hâlâ açıktır (kalan kalemleri o issue'da izlenir); test edilen SHA sunucuda dağıtım anında belirlenir ve §8'e göre kaydedilir. **Kısmen bekliyor.**
2. §0 D6–D14 sahip kararları verildi: [#372 yorumu 7461024576](https://github.com/itopall/QIT/issues/372#issuecomment-7461024576) (6 Aralık 2026); sonraki süre sınırı kararları [#372 yorumu 7730485146](https://github.com/itopall/QIT/issues/372#issuecomment-7730485146), PR #480. **Karşılandı (16 Aralık 2026 düzeltmesi;** önceki metin "Bekliyor" diyordu).
3. Mühür PR'ı: eşik dosyası doldurulur, planlar ve yük dosyaları üretilip SHA-256'ları yazılır (§10), protokol `SEALED` olur; merge SHA'sı §11'e yazılır. **Bekliyor.**
4. Test sunucusu hazır; S0 geçti. **Bekliyor.**
5. **Ayrı ve açık çalıştırma onayı (D15).** Komut biçimi (her senaryo planı için):
   ```
   QIT_ALLOW_K4_LOAD=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED python3 scripts/run_k4_load.py \
     --plan <dondurulmuş plan> --expected-plan-sha256 <mühürdeki SHA> \
     --base-url https://<sunucu> --credentials-file <0600 dosya> \
     --out-dir reports/k4/<run_id>/<senaryo> --authorize-run --confirm-real-run
   ```
   Kapılar: iki bayrak + ortam değişkeni + plan SHA eşleşmesi + `https://`. Bunlardan biri eksikse koşu reddedilir ve ağ açılmaz. Varsayılan kip `--dry-run`dır (ağ açmaz). Kimlik bilgileri yalnız `QIT_K4_CREDENTIALS` ortam değişkeni veya 0600/0400, çalıştırana ait dosyadan okunur; kullanıcı adı, parola, çerez değeri ve `Authorization` başlığı hiçbir kayda yazılmaz (kayıtta yalnız takma ad ve çerez **adı**).
5a. **S6 ve S7(a) env drop-in'leri (16 Aralık 2026 sahip kararı, [#372 yorumu 7776114749](https://github.com/itopall/QIT/issues/372#issuecomment-7776114749)):** S7(b)'nin `MemoryMax` emsali gibi uygulanır. S6: drop-in (`QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS`, ör. 40) iki örneğe birden konur; S7(a): drop-in (`QIT_HTTP_SOLVER_MEMORY_MB`, ön provada seçilen değer) yalnız hedef örneğe konur. Her ikisinde sıra: drop-in → yeniden başlatma → `--snapshot start` → plan → `--snapshot end` → drop-in kaldırılır → yeniden başlatma. Drop-in'li env dosyasının SHA-256'sı koşu kökenine yazılır; komutlar ve geri alma Kılavuz Bölüm 13'e ve sapma kaydına girer. Geri alma doğrulanır: drop-in kaldırılıp yeniden başlatıldıktan sonra etkin env'nin (`systemctl show -p Environment,EnvironmentFiles` çıktısı ve env dosyası) SHA-256'sı koşu kökenine yazılır ve drop-in öncesi taban SHA ile eşit olmalıdır; eşit değilse sonraki senaryolar başlamaz. Drop-in'ler yalnız ilgili senaryo penceresinde durur; başka senaryo drop-in'li örneğe karşı koşulmaz.
6. Sunucuda örnekleyici (varsayılan iki örnek, `a` ve `b`; her biri ayrı birim ve cgroup): `python3 scripts/k4_server_sampler.py --out reports/k4/<run_id>/server/cgroup.jsonl --scenario <S> --snapshot start|end` ve süreli örnekleme (`--interval-s 1 --duration-s <senaryo süresi>`). Yalnız okur. Senaryo sonunda her örneğin uygulama olay günlüğü `journalctl -u qit-pilot@<örnek> -o cat > reports/k4/<run_id>/server/app_events_<örnek>.jsonl` ile dışa aktarılır.
7. Analiz: `python3 scripts/analyze_k4.py --run-dir reports/k4/<run_id> --thresholds <mühürdeki eşik dosyası>`.
8. Ağ UAT'ı (§12), rollback provası (§13), sonuç ve iddia denetimi `docs/reports/K4_RESULT_AND_CLAIM_AUDIT.md` ayrı PR'larla.

## 10. Dondurulmuş girdiler

SHA-256 değerleri **mühürde hesaplanacak**; bu taslakta hiçbiri dondurulmamıştır.

| Girdi | Yol | SHA-256 |
|---|---|---|
| Eşik dosyası | `docs/reports/k4/thresholds.<mühür>.json` | mühürde hesaplanacak |
| Senaryo planları S0–S11 | `docs/reports/k4/plans/S*.json` | mühürde hesaplanacak |
| Çizelgeleme temsilî yükleri (50 × 5): `K4_SCHED_50x5_SEED_{1..5}.json` (5) | `fixtures/k4/payloads/` | mühürde hesaplanacak |
| Atama temsilî yükleri (50 × 10): `K4_ALLOC_50x10_SEED_{1..5}.json` (5) | `fixtures/k4/payloads/` | mühürde hesaplanacak |
| Temsilî yük üreteci | `scripts/gen_k4_payloads.py` | mühürde hesaplanacak |
| Plan gövdesi üreticisi | `docs/reports/k4/plans/build_bodies.py` | mühürde hesaplanacak |
| Stres: `pilot_large_feasible_120x8.json` | `fixtures/pilot_uat/` | mühürde hesaplanacak |
| Stres: `PILOT_LARGE_S{1..4}_*_SEED_2026102{1,2,3}.json` (12) | `experiments/p1/task_opt_21a/instances/` | mühürde hesaplanacak |
| Analiz betiği | `scripts/analyze_k4.py` | mühürde hesaplanacak |
| Yük istemcisi | `scripts/run_k4_load.py` | mühürde eklenecek ve hesaplanacak |
| Sunucu örnekleyicisi | `scripts/k4_server_sampler.py` | mühürde eklenecek ve hesaplanacak |
| Rollback yoklayıcısı | `scripts/k4_rollback_probe.py` | mühürde eklenecek ve hesaplanacak |
| Servis yapılandırması (env, unit, nginx) | sunucu | koşu kökeninde kaydedilir |

**Temsilî yük üreteci (taslak; #372, SEAL_READINESS_REHEARSAL §5.2).** `scripts/gen_k4_payloads.py` (`qit-k4-payload-v1`, yalnız standart kütüphane) her tip için **5 örnek**, ön kayıtlı tohumlar **1, 2, 3, 4, 5** üretir; örnek tohumu `sha256("qit-k4-payload-v1|<tip>|seed=<k>")` ilk 16 onaltılık hanesidir. Çizelgeleme: 50 iş × 5 makine, uygunluk olasılığı 0,8, teslim tarihleri sıkılık 0,4 / aralık 0,4 (#380 çekiliş düzeninden uyarlandı), kurulum süresi yok (içe aktarma şablonu taşımaz). Atama (CRA): 50 görev × 10 kaynak, kaynak başına kapasite 8, iş yükü 2–28, `DROP` maliyeti 500 (TASK_OPT_21A `s1_balanced` düzeninden uyarlandı); her örnek için yapıcı tanık atama bağımsız doğrulayıcıda `VALID`. Çıktılar sıralı anahtarlı ASCII JSON'dur; `python3 scripts/gen_k4_payloads.py --check fixtures/k4/payloads` depodaki dosyaları bayt bayt yeniden üretip SHA-256'larını yazar. Dosyalar problem tanımıdır; senaryo planları bunları istek gövdesine (`solver`, `cp_sat.time_limit`) mühürde sarar. **Daraltma (16 Aralık 2026, #491 koordinatör N2):** `cp_sat.time_limit` yalnız `/v1/solve*` planlarında kullanılır; `/v1/decision/solve` `cp_sat` alanını 400 ile reddeder, `/v1/decision/compare` yalnız `problem` alır. **Python sürümü (#491 N4):** mühür kaydı, yükleri `--check` ile bayt bayt yeniden üreten yorumlayıcının sürümünü (`python3 --version`) ve komutun çıkış kodunu yazar; belirlenimcilik testi tek yorumlayıcı içinde koştuğundan sürümler arası sapmayı yalnız depodaki dosyalar ve `--check` yakalar. Testler: `tests/test_k4_payloads.py` (aynı tohum → aynı bayt, şema doğrulama, `MAX_ROWS` = 100 ve 2 MiB gövde sınırı, yerel `auto` çözümü `VALID`). `docs/reports/k4/local_rehearsal/make_plans.py` mühür girdisi değildir.

**Plan gövdeleri (16 Aralık 2026 sahip kararı, [#372 yorumu 7776114749](https://github.com/itopall/QIT/issues/372#issuecomment-7776114749)):** `/v1/solve` gövdeleri depoya girmez; `docs/reports/k4/plans/build_bodies.py` bunları fixture'lardan deterministik sarar ve plan dosyalarındaki SHA-256'ları `--check` ile doğrular (`tests/test_k4_plan_bodies.py`). Mühür kaydı `build_bodies.py --check` çıkış kodunu ve `python3 --version` çıktısını yazar (#503 N1).

**Not (16 Aralık 2026):** yük istemcisi, örnekleyici ve rollback yoklayıcısı satırları mühür PR'ında dondurulmuş girdi olarak eklenecek (PR #488 koordinatör görüşü, §7 karar 3; prova SHA'ları `SEAL_READINESS_REHEARSAL.md` §5.1'dedir ve mühür değildir).

## 11. Mühür kaydı

Mühürlenmedi. Mühür: K1–K3 birleştikten sonra açılacak ayrı protokol PR'ının merge SHA'sı ve incelenen head ile ağaç eşitliği (`git diff <head> <merge>` boş). Bu taslak PR'ının merge'ü mühür değildir.

## 12. Ağ üzerinden insan UAT'ı

- Katılımcılar (D10): en az 3 kişi, en az 2'si gerçek son kullanıcı; her biri kendi hesabı ve kendi makinesinden, kendi WireGuard eşiyle; bir oturumda en az 2 kişi eşzamanlı.
- Senaryolar N-UAT-01..12 ve sonuç biçimi: `docs/reports/k4/UAT_RESULT_TEMPLATE.md` ve `docs/reports/k4/uat_result.schema.json`. Sonuç katılımcı başına `reports/k4_uat/<UTC>/uat_<takma_ad>_<UTC>.json` (+ `.md`): rol, tarih, istemci OS/tarayıcı, test edilen SHA, mühür SHA'sı, adım başına `PASS`/`FAIL`/`BLOCKED` + kanıt dosyası SHA-256.
- Zorunlu adımda `OPERATOR_REPORTED` (kanıtsız beyan) kabul edilmez; şema bu durumu içermez.
- Hüküm: her katılımcının tüm zorunlu adımları `PASS`; tek `FAIL` → issue + `REWORK`.

## 13. Rollback provası

K3 prosedürü (#364) birleştikten sonra, o tarihte gerçek sunucuda yürütülür; geçmiş kanıt istisnası kabul edilmez.

**Yoklayıcı ve zaman çizelgesi (`scripts/k4_rollback_probe.py`).** Üç alt komut, hepsi `--dry-run` destekler: `probe` (1 s `/ready` yoklaması → `poll.jsonl`; gerçek koşu `--authorize-run --confirm-real-run`, `QIT_ALLOW_K4_ROLLBACK=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED`, `https://` ve kimlik bilgisi kapılarına bağlıdır, D15), `mark` (karar anı ve adım başı/sonu zaman damgaları → `marks.jsonl`; adım adları serbesttir, betik K3 prosedürünün adlarını bilmez) ve `summarize` (`timeline.json`: karar anı, adım süreleri, kesinti pencereleri, karardan kalıcı `/ready` 200'e süre, eşik hükümleri). Kesinti süresi üst sınırla (son 200 yoklaması → sonraki 200 yoklaması) ölçülür; yoklayıcının sustuğu aralıklar `INCONCLUSIVE` yapar; boş eşik (`rollback_*_s_max`) veya eksik karar anı `INCONCLUSIVE`'dir, asla `PASS` değildir. `RELEASE`/`pip freeze` SHA'ları, nginx reload hata sayısı, duman çözümü ve alarm olguları araç tarafından ölçülmez; `commands.log` ve operatör olgusu olarak kaydedilir.

Adımlar: N çalışırken ≥ 2 kullanıcı açık önizleme/onayla → N+1'e geçiş → duman → kasıtlı bozuk N+1 → N'ye dönüş; ayrıca nginx yapılandırma geri dönüşü; isteğe bağlı yedekten temiz kurulum.

PASS: karar anından `/ready` 200'e ≤ 5 dk; kesinti (1 s yoklama) ≤ 30 s; nginx reload sırasında hata 0; dönüş sonrası `RELEASE` SHA ve `pip freeze` SHA-256 N'ninkiyle eşit; duman çözümü 200 `VALID` ve beklenen amaç değeri; kaybolan oturum sayısı kayıtlı ve kullanıcı mesajı anlaşılır; eski sürüm süreci ve yetim çocuk 0; alarmlar tetiklenip sustu. Tek eşik aşımı → `FAIL`.

## 14. Kanıt paketi düzeni

```
reports/k4/<run_id>/
  manifest.json            # her dosyanın SHA-256'sı, protokol mühür SHA, test edilen SHA
  provenance_client.json   provenance_server.json
  config/                  # env (sırsız), unit, nginx dosya SHA'ları; systemctl show
  client/requests.jsonl    client/run_meta.json
  server/cgroup.jsonl      server/journal_excerpt.txt (redakte)
  server/app_events_a.jsonl  server/app_events_b.jsonl   # K3 olay günlüğü, örnek başına
  operator/events.jsonl    # operatör olguları (§2.1)
  nginx/access.log         # K3 qit_pilot biçimi (ya da nginx/access_k4.jsonl); redakte
  derived/summary.json     derived/verdicts.json   # analyze_k4.py çıktısı
reports/k4/failed_runs/<run_id>/   # aynı yapı
reports/k4_uat/<UTC>/              # uat_<takma_ad>_<UTC>.json/.md, redakte ekran görüntüleri, manifest.json
reports/k4_rollback/<UTC>/         # timeline.json, commands.log, poll.jsonl, marks.jsonl, manifest.json
docs/reports/K4_RESULT_AND_CLAIM_AUDIT.md
```

Ham günlükler (D14) `/home/vest/qit_archives/` altında `.tar.zst` + `ARCHIVE_INDEX.md` satırı; şifreli kopyası `QIT-secure-backups` altında (proje sahibi alır); depoda redakte özet + SHA. Sır, parola, çerez veya kişisel veri pakete girmez.
