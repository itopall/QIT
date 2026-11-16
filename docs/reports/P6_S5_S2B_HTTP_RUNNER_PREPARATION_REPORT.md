# [P6/S5/S2-b] Gerçek HTTP Deney Yürütücüsü ve Mock Regresyon Raporu

**Görev:** P6/S5/S2 — CP-SAT ve Adaptive LNS (Matched) için Gerçek HTTP Deney Yürütücüsü Kodu, Güvenlik Kontrolleri ve Mock Tabanlı Regresyon Test Paketi  
**Tarih:** 2026-11-17  
**Durum:** `PREPARED_NOT_EXECUTED` / `AWAITING_EXPLICIT_EXPERIMENT_APPROVAL` / `BLOCKED`  
**Referanslar:** GitHub Issue #199, Issue #197, Issue #195, PR #198, PR #196, Issue #66, Issue #166  

---

## 1. Yönetici Özeti ve Güvenlik Beyanı

Bu çalışma, GitHub Issue #199 kapsamında CP-SAT ve Adaptive LNS (Matched) 108 koşuluk karşılaştırması için **gerçek HTTP deney yürütücü kodunu**, **güvenlik kontrollerini** ve **mock tabanlı regresyon test paketini** sisteme kazandırır.

> [!IMPORTANT] Kesin Deney Yasağı ve İzin Kapısı
> Bu PR kapsamında **108 koşuluk gerçek deney, Uvicorn benchmark'ı veya gerçek çözücü KESİNLİKLE ÇALIŞTIRILMAMIŞTIR**.
> Durum: **`PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_EXPERIMENT_APPROVAL`**.
> Yalnızca deterministik, sentetik ve mock testler çalıştırılmıştır (52/52 S2 hedefli test, 79/79 P6/S5 test PASS).
> Gerçek deneyin başlatılması insan operatörün ayrı, açık ve doğrudan iznine bağlıdır.

### Temel Bilimsel ve Sistem Sınırları
- **Varsayılan Motor:** `CP-SAT` varsayılan motor (`cp_sat`) olmaya devam eder; `Adaptive LNS (Matched)` sezgisel bir çözücüdür ve küresel optimum iddiası taşımaz.
- **Anti-Elevation Katı Kuralı:** Adaptive LNS çözümleri bağımsız validatör tarafından onaylansa veya API'den dönse dahi asla `PROVEN_OPTIMAL` yapılamaz (`proof_status: NONE`). Sahte veya hatalı yükseltmeler `parse_solve_response` ve matris kapısı tarafından fail-closed `ANTI_ELEVATION_VIOLATION` olarak yakalanır.
- **Kuantum ve Üretim Sınırları:** QAOA pilot kapsamı dışındadır (`NO_GO`); genel üretim dağıtımı onaylanmamıştır (`NO_GO`). M3/WP7 A1 kapıları ve dondurulmuş M3 kayıtları değişmez.
- **Korunan Ağaç ve Artefaktlar:** Üretim API'sine, çözücü çekirdeğine, P6/S4 deneylerine, P6/S5/S1 altın artefaktlarına, H4.2 protokolüne ve `experiments/m3` dondurulmuş verilerine dokunulmamıştır. Eski deney dosyaları ve SHA-256 özetleri bit düzeyinde korunmuştur.

---

## 2. Gerçek HTTP Yürütücü Mimarisi ve İstemci Sözleşmesi

`scripts/run_p6_s5_cpsat_lns_108.py` dosyasındaki `NotImplementedError` kaldırılarak, üretim mimarisini koruyan güvenli gerçek HTTP yürütücü bileşenleri eklenmiştir:

### A. İstek Yükü Oluşturucu (`build_solve_payload`)
- İstemci sözleşmesini doğrudan `qit_solver.api` mevcut `/v1/solve` uç noktasından türetir.
- **CP-SAT:** `{"problem": ..., "solver": "cp_sat", "include_evidence": True, "cp_sat": {"time_limit": ..., "random_seed": ...}}`
- **Adaptive LNS (Matched):** `{"problem": ..., "solver": "adaptive_lns_matched", "include_evidence": True, "adaptive_lns": {"budget": 50, "time_limit": ..., "mode": "adaptive_k4_k6", "policy": "high_cost_priority", "seed": ...}}`
- İki tohum ekseni birbirinden bağımsızdır: `instance_seed` problemin yapısını (SHA-256), `solver_seed` çözücünün arama rassallığını kontrol eder.
- Desteklenmeyen veya geçersiz çözücüler fail-closed `ValueError` ile anında engellenir.

### B. İzole Uvicorn Alt-Süreç Sunucusu (`start_isolated_uvicorn_server`)
- `localhost 127.0.0.1`, tek worker, izole subprocess.
- Dinamik boş port tahsisi (`socket.bind((host, 0))`).
- `RLIMIT_AS 512 MiB` sanal bellek tavanı alt-süreç `preexec_fn` seviyesinde uygulanır.
- `/health` uç noktası üzerinden port readiness yoklaması (timeout ve erken çökme denetimi).
- Temiz kapatma (`terminate() -> wait() -> kill()`).

### C. HTTP İstemcisi ve Ağ Gecikmesi Ölçümü (`http_post_solve_request`)
- `urllib.request` üzerinden `127.0.0.1` TCP loopback soketi üzerinden istemci RTT süresini ölçer (`real_uvicorn_latency_ms`).
- Hata yakalama:
  * `socket.timeout` / `TimeoutError`: HTTP 504 `SOLVER_TIMEOUT`.
  * `ConnectionRefusedError` / `URLError`: HTTP 500 `CONNECTION_ERROR`.
  * Bozuk JSON: HTTP 502 `MALFORMED_RESPONSE`.
  * `HTTPError`: Hata gövdesi ayrıştırılarak dönülür (ör. 422 `UNSUPPORTED_CAPABILITY`).

### D. Yanıt Ayrıştırıcı ve Anti-Elevation (`parse_solve_response`)
- Başarılı HTTP 200 durumunda `objective_value`, `solver_wall_seconds`, `solver_status` ve `proof_status` çıkarılır.
- LNS için `PROVEN_OPTIMAL` gelirse anında `ANTI_ELEVATION_VIOLATION` atanır, `is_feasible = False` yapılır.
- Ağ RTT gecikmesi (`real_uvicorn_latency_ms`) ile alt-süreç çözücü süresi (`solver_wall_seconds`) birbirinden bağımsız kaydedilir.
- HTTP şemasında RSS bellek alanı yer almadığı için `memory_usage` açıkça `NOT_MEASURED` olarak işaretlenir.

---

## 3. Hata Durumunda Güvenli Durdurma ve Ölçek Bloklama (Scale Blocking)

Gerçek deney sırasında oluşabilecek arızaları izole etmek ve kanonik artefaktları korumak amacıyla fail-closed kademeli bloklama uygulanmıştır:

1. **Ölçek Bazında Durdurma (`stop_on_scale_failure`):**
   - Belirli bir ölçekte ($n=20$) bağlantı hatası, 5xx, 504 zaman aşımı, doğrulama hatası veya anti-elevation ihlali yaşandığında:
   - Başarısız olan koşu `FAIL/NOT_RUN` olarak kaydedilir.
   - O ölçeğin kalan koşuları ve daha büyük ölçeklerdeki ($n=40, n=60$) tüm koşular sunucuya gönderilmeden `BLOCKED_BY_PREVIOUS_FAILURE` koduyla otomatik bloklanır.
2. **Uvicorn Başlatılamama Durumu:**
   - Sunucu hazır hale gelemezse tüm 108 koşu `UVICORN_STARTUP_FAILED` ile `NOT_RUN` olarak işaretlenir.
3. **Negatif Kısıt Sözleşmesi:**
   - PMS ve $n \le 4$ için gerçek HTTP isteği yapılmaz; `verify_mock_negative_capabilities_contract` ile sentetik mock üzerinden 422 `UNSUPPORTED_CAPABILITY` sözleşmesi doğrulanır.

---

## 4. Raporlama Güvenliği, Staging ve Atomik Terfi (Atomic Promotion)

`save_108_reports` fonksiyonu katı kurallarla güçlendirilmiştir:

- **Sentetik vs Gerçek Kanıt Ayrımı:**
  * Mock verileri daima `reports/mock/*_mock.{json,csv,md}` adlarıyla kaydedilir; gerçek dosyaların bulunduğu dizine yazmaya çalışırsa `ValueError` fırlatır.
  * Mock kanıtları asla gerçek ağ kanıtı olarak yükseltilemez (`SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE`).
- **Staging ve Atomik Terfi (S2-05 Güvencesi):**
  * Gerçek kanonik yazım (`validate_integrity=True`) yalnızca tüm 108 koşunun başarıyla tamamlanması ve kapıdan (`validate_108_matrix_integrity`) %100 geçmesi durumunda mümkündür.
  * Dosyalar önce geçici bir staging alanına (`.staging_p6_s5_s2`) yazılır, ardından hedef dizine atomik olarak taşınır (`shutil.move`).
  * Başarısız veya doğrulanmamış koşular kanonik dosyalara (`p6_s5_s2_108_benchmark.*`) kesinlikle yazılamaz.

---

## 5. Otomatik Test Kanıtları

Yapılan tüm geliştirmeler hedefli mock ve deterministik regresyon testleriyle doğrulanmıştır:

### A. Yeni HTTP Yürütücü Test Paketi (`tests/test_p6_s5_s2_http_runner.py`):
**27 passed (27/27 PASS)**
1. `test_build_solve_payload_cpsat`: CP-SAT istek yükü doğrulaması (PASS).
2. `test_build_solve_payload_adaptive_lns`: Adaptive LNS istek yükü doğrulaması (PASS).
3. `test_build_solve_payload_unsupported_solver_raises`: Desteklenmeyen çözücüde ValueError (PASS).
4. `test_seed_axes_independence_in_payload`: Problem SHA vs solver seed ayrımı (PASS).
5. `test_parse_solve_response_200_cpsat_optimal`: CP-SAT 200 OK OPTIMAL/PROVEN_OPTIMAL ayrıştırması (PASS).
6. `test_parse_solve_response_200_adaptive_lns_feasible`: LNS 200 OK FEASIBLE/NONE ayrıştırması (PASS).
7. `test_parse_solve_response_anti_elevation_violation_caught`: LNS PROVEN_OPTIMAL ihlalinin tespiti (PASS).
8. `test_parse_solve_response_504_timeout`: 504 zaman aşımı ayrıştırması (PASS).
9. `test_parse_solve_response_blocked_record`: Bloklanan koşuların NOT_RUN sınıflandırması (PASS).
10. `test_http_post_solve_request_handles_socket_timeout`: Socket timeout 504 yönetimi (PASS).
11. `test_http_post_solve_request_handles_connection_error`: Bağlantı hatası 500 yönetimi (PASS).
12. `test_http_post_solve_request_handles_malformed_json_response`: Bozuk JSON 502 yönetimi (PASS).
13. `test_http_post_solve_request_handles_http_error`: HTTPError 422 sözleşmesi (PASS).
14. `test_start_isolated_uvicorn_server_lifecycle_mocked`: Uvicorn başlatma ve kapatma mock denetimi (PASS).
15. `test_start_isolated_uvicorn_server_startup_timeout_mocked`: Başlatma zaman aşımı denetimi (PASS).
16. `test_start_isolated_uvicorn_server_early_crash_mocked`: Erken çökme denetimi (PASS).
17. `test_run_108_benchmark_real_path_with_mocked_http_client`: 108 koşunun mock HTTP istemcisiyle uçtan uca yürütülmesi (PASS).
18. `test_run_108_benchmark_scale_blocking_cascade_fail_closed`: Ölçek bloklama ve kademeli durdurma (PASS).
19. `test_run_108_benchmark_uvicorn_startup_failure_marks_all_not_run`: Sunucu başlatılamama durumunda FAIL/NOT_RUN (PASS).
20. `test_verify_mock_negative_capabilities_contract_pms_and_small_cra`: PMS ve n<=4 negatif sözleşmesi (PASS).
21. `test_save_108_reports_staging_and_atomic_promotion`: Staging ve atomik terfi güvencesi (PASS).
22. `test_save_108_reports_rejects_saving_invalid_real_benchmark`: Geçersiz gerçek sonuçların kanonik dosyalara yazılmasının engellenmesi (PASS).
23. `test_cli_requires_confirm_real_run_alongside_authorize_run`: CLI `--confirm-real-run` gereksinimi (PASS).
24. `test_cli_blocks_real_run_without_operator_env_var`: Ortam değişkeni olmadan çalıştırma engeli (PASS).
25. `test_cli_verify_negative_mock_flag`: `--verify-negative-mock` bayrağı (PASS).
26. `test_p6_s5_s1_golden_hashes_remain_intact`: P6/S5/S1 4 altın özetinin korunumu (PASS).
27. `test_previous_golden_evidence_files_not_modified`: Önceki rapor dosyalarının dokunulmazlığı (PASS).

### B. Birleşik Test Paketleri:
- `tests/test_p6_s5_s2_comparison_infra.py`: **25/25 PASS**
- `tests/test_p6_s5_generator_smoke.py`: **27/27 PASS**
- **Toplam Test Sonucu:** **79 passed, 0 failed, 1 warning (starlette deprecation) in 6.24s**

---

## 6. Yeniden Üretim ve Doğrulama Komutları

Aşağıdaki komutlar hiçbir çözücü çalıştırmadan altyapıyı doğrular:

```bash
# 1. Kuru çalışma (Dry-Run): Matris ve 27 örneğin SHA özetleri
python3 scripts/run_p6_s5_cpsat_lns_108.py --dry-run

# 2. Negatif yetenek kısıtları sözleşmesi (Mocked)
python3 scripts/run_p6_s5_cpsat_lns_108.py --verify-negative-mock

# 3. Sentetik Mock Simülasyonu (108 Koşu)
python3 scripts/run_p6_s5_cpsat_lns_108.py --mock --output-dir reports/mock

# 4. Deterministik ve Mock Test Paketleri
python3 -m pytest tests/test_p6_s5_s2_http_runner.py tests/test_p6_s5_s2_comparison_infra.py
```

---

## 7. Kalan Riskler ve Sonraki Adım

1. **Deney İzni:** 108 koşuluk düşük bütçeli deneyin yürütülmesi için insanın **ayrı ve açık deney çalıştırma onayı** beklenmektedir. Kod hazırdır, ancak kapalıdır (`PREPARED_NOT_EXECUTED`).
2. **RSS Telemetrisi Sınırı:** Linux `RLIMIT_AS 512 MiB` sınırı alt-süreçte uygulanmakla birlikte, API şeması bellek telemetrisi içermediği için RSS alanı `NOT_MEASURED` olarak kalmaya devam edecektir.
3. **CI Durumu:** GitHub Actions entegrasyonu doğrulanamamıştır (`CI_UNVERIFIED`); test sonuçları yerel deterministik test kanıtı (`AGENT_REPORTED`) olarak sunulmaktadır.
4. **Sonraki Adım:** İnsan operatör bu PR'ı inceler. İnsan operatör PR'ı merge ettikten ve açık deney onayı verdikten sonra 108 koşuluk deney ayrı bir operasyonla başlatılabilir. **Ajan PR'ı merge etmez; gerçek deney başlatmaz.**
