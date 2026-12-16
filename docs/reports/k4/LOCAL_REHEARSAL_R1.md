# K4 yerel ön prova R1 (14 Aralık 2026)

- **Durum:** `REHEARSAL — NOT EVIDENCE`. K4 protokolü #409 notu gereği bu koşu yalnız araç ve plan provasıdır; K4/K6 kanıtı değildir. Kanıt koşusu kiralık sunucuda, WireGuard üzerinden, mühürlü protokolle yapılır (#372, #409).
- **Neden:** Kiralık sunucu bütçe nedeniyle ertelendi (12 Aralık 2026). Sunucu kiralandığında koşunun ilk denemede çalışması ve kiralama süresinin kısa tutulması için araçlar ve planlar önceden gerçek bir HTTP yığınına karşı denendi.
- **Kod tabanı:** `origin/main` `93bec65` ve bu PR'daki iki araç düzeltmesi. Protokol `DRAFT — NOT SEALED`; eşik dosyası `docs/reports/k4/thresholds.draft.json`.
- **Yetki:** Gerçek koşu kapısını (`QIT_ALLOW_K4_LOAD`, `--authorize-run`, `--confirm-real-run`) proje sahibi bu oturumda yalnız bu makinedeki localhost koşuları için açtırdı.
- **Köken:** `AGENT_REPORTED`; koşu çıktıları depoda değil, `/home/vest/qit_k4_rehearsal/reports/` altında.

## Ortam ve üretimden sapmalar

| Bileşen | Ön prova | Üretim tasarımı | Etki |
|---|---|---|---|
| Ağ | `https://qit-k4.localhost:8443` (loopback) | WireGuard tüneli, `10.80.0.1:443` | S0 dış port olguları ve S3 ölçülemez |
| TLS | Yerel CA (30 gün), HTTP/2 | Kurum sertifikası | Yok |
| nginx | 1.18.0, kullanıcı kipinde, `nginx-qit-pilot.conf`'un aynısı (dinleme adresi, yollar ve `qit_k4` JSON günlüğü yerel) | root, systemd | Yok |
| Basic Auth | 30 sentetik kullanıcı (`k4u01`–`k4u30`), parolalar 0600 dosyada | Bireysel hesaplar | Yok |
| Örnekler | `qit-pilot@a/b`, `systemd --user`, Unix soketi; `MemoryHigh=3G`, `MemoryMax=3584M`, `TasksMax=96` | Sistem birimi, `qit` kullanıcısı | Sertleştirme seçenekleri (`ProtectSystem`, `NoNewPrivileges` vb.) yok; ayrı servis kullanıcısı yok |
| Ortam | `pilot.env.example` değerleri (`MAX_ACTIVE=2`, kuyruk 5/60 s, 1 GiB `RLIMIT_AS`, `QIT_IDENTITY_MODE=proxy`) | Aynı | Yok |
| Donanım | 20 çekirdek, 23 GiB RAM (koşuda yaklaşık 5 GiB boş), başka iş yükü var | 4 vCPU / 6 GiB, başka iş yok | Gecikme ve bellek değerleri sunucuya taşınamaz |

Kurulum: `docs/reports/k4/local_rehearsal/setup.sh`. Planlar: `make_plans.py`. S1 koşusu: `run_s1.sh`. Analiz dizini: `assemble.py`. Doğrudan senaryo değerlendirmesi: `eval_direct.py`. Betiklerdeki mutlak yollar bu makineye aittir.

## Sonuçlar

**`analyze_k4.py` (resmî yol):** `overall=INCONCLUSIVE`. S0 `INCONCLUSIVE`, çünkü `outside_wireguard_tcp_closed` olgusu yerelde ölçülemez. Analizci fail-closed davranır ve S0 `PASS` değilken S1–S10'u `NOT_RUN` sayar. Beklenen davranış budur.

**Doğrudan değerlendirme (`eval_direct.py`, S0 kapısı atlanarak; yalnız tanı):**

| Senaryo | Kontrol | Sonuç |
|---|---|---|
| S0 | `unauth_401`, `auth_200`, `bad_origin_400` | PASS |
| S0 | `nginx_t_ok`; `port_8000_external_closed` (yerelde `ss -ltn`, dış ölçüm değil) | PASS |
| S0 | `outside_wireguard_tcp_closed` | INCONCLUSIVE (yerelde ölçülemez) |
| S1 | `start_idle` / `end_orphans` (a, b) | PASS |
| S1 | k=1, k=2, k=7 (hepsi 200 `VALID`) | PASS |
| S1 | k=7 kuyruk: 5 istek `queued`, bekleme 60 s altında, tek örnek (`a`) | PASS |
| S1 | k=9: 7 × 200 `VALID`, 2 × 503 `solver_busy`, tek örnek, `queue_full` | PASS |
| S1 | Aynı kullanıcıdan eşzamanlı iki çözüm: 1 × 200, 1 × 409 `solve_in_progress` | PASS |
| S1 | `health_p95`: 10,3 ms (eşik 500 ms) | PASS |

**`request_id` eşleşmesi:** 94 istemci kaydının 93'ünde `X-Request-ID` var; tek eksik, nginx'in kendi ürettiği 401 yanıtı. Bu 93 kaydın 93'ü nginx günlüğünde bulundu. 21 çözümün 21'i uygulama olay günlüğüyle eşleşti ve durum uyuşmazlığı yok.

**Kullanıcı → örnek eşlemesi** (`hash $remote_user consistent`, 30 kullanıcıyla keşif koşusu): 15 kullanıcı `a`'ya, 15 kullanıcı `b`'ye düştü. S1'in en üst kademesi tek örnekte 9 kullanıcı ister (`MAX_ACTIVE+QUEUE_MAX+2`). Bu sayıya 12 kullanıcıyla güvenle ulaşılamaz; 30 kullanıcı yeterli oldu.

**Bellek (gösterge, sunucuya taşınamaz):** S1 sırasında örnek `a`'nın `memory.peak` değeri 98 MiB oldu. En çok 2 çözücü alt süreci aynı anda çalıştı ve alt süreç başına en yüksek VmHWM 75 MiB ölçüldü. Yük 120 iş × 8 makine, hazırlık süresi yok, CP-SAT 8 s. #448'deki `n=100, m=6, hazırlık var` hücresini temsil etmez; #430'da açık kalan iki eşzamanlı çözümün toplam belleği sunucuda ölçülmelidir.

## Bulgular ve bu PR'daki düzeltmeler

1. **Yük istemcisi `/v1/decision/*` durumunu okumuyordu** (`scripts/run_k4_load.py`). `_summarize_body` `validation_status` alanını yalnız üst düzeyde arıyordu. `/v1/decision/solve` ise sonucu `result` altında döndürür. Bu yüzden D6 iş yükündeki her `decision/solve` kaydı `result_status=null` olurdu ve `result_status` okuyan S1, S5, S7, S10 (`ok_valid`) ve S9 (`s9_accept_result_statuses`) kontrolleri bu kayıtlarda `FAIL` verirdi. Düzeltme: üst düzeyde durum yoksa iç içe `result` okunur; üst düzey öncelikli kalır. Test: `test_summarize_body_reads_nested_decision_result_status`.
2. **Örnekleyici yalnız sistem yöneticisini okuyordu** (`scripts/k4_server_sampler.py`). Yerel ön provada birimler `systemd --user` altında çalışır; `systemctl show` bu durumda yanlış `MainPID` döner. Yeni `--user-manager` seçeneği `systemctl --user show` kullanır. Varsayılan davranış değişmedi ve sunucu koşusunda bu seçenek verilmez. Test: `test_sampler_user_manager_flag_reads_user_units`.

## Plan ve mühür için notlar (mühürden önce)

- **`decision/solve` + `solver: cp_sat`:** 120×8 fixture'ında CP-SAT varsayılan 30 s süre sınırının tamamını kullandı (yerelde 30,2 s). Bu süre `QIT_HTTP_SOLVER_TIMEOUT_SECONDS=30` ile çakışır ve `504` riski taşır. Ön provada S1 için süresi ayarlanabilen `/v1/solve` (`cp_sat.time_limit=8`) kullanıldı. Mühürlü planlarda çözüm yükleri ve süre sınırları buna göre seçilmelidir.
- **Aynı kullanıcı sınırı (S1):** Aynı Basic Auth adına bağlı iki ayrı takma ad kullanıldı (`same1`, `same2`). Bu durumda her takma adın çerezi ayrı olur; plan biçimi bunu destekliyor.
- **S1 kademeleri:** Örnek başına `MAX_ACTIVE` sınırını sınamak için, keşif koşusuyla aynı örneğe düştüğü doğrulanan kullanıcılar seçilmelidir. Protokol notu (a) [V] adımı bu yöntemle yapıldı.
- **Git koruyucusu:** Değişken adresli `curl -X POST` duman denemesini engelledi. Kontroller bunun yerine yük aracının S0 planıyla yapıldı.

## Kapsanmayanlar

S2 (1 saatlik sürekli yük), S3–S10, ağ UAT'ı, rollback ve OOM provası koşulmadı. S9 için alt süreç VmHWM yanıt alanı (`child_vmhwm_kib`) hâlâ yok (14 Aralık 2026 durumu; 16 Aralık'ta PR #493 ile `/v1/solve*` yanıtına eklendi). Dış ağ ve WireGuard olguları yerelde ölçülemez.
