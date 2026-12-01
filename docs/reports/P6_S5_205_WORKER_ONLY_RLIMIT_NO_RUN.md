# P6/S5 — Smoke ve 108 yürütücülerinde RLIMIT_AS'in pilot modeline hizalanması (#205, NO_RUN)

**Durum:** `NO_RUN / CODE_AND_MOCK_TESTS_ONLY / 512_MIB_UNCHANGED / 1152_BLOCKED / 108_RUN_NO_GO`. Gerçek Uvicorn, HTTP, çözücü, cgroup veya systemd çalıştırılmadı. Stage 1A kararı (`BLOCKED / NO_RETRY`, `docs/stage1a_human_decision_record.md`) değişmez.

## Sorun

İlk gerçek iki koşuluk smoke (`smoke-20261117T113929Z-fca49661`, Issue #205) `SERVER_STARTUP_FAILED` ile durdu; 0 `POST /v1/solve`. Kök neden (`AGENT_REPORTED`, Issue #205/#209): yürütücü `RLIMIT_AS = 512 MiB` değerini `preexec_fn` ile **Uvicorn sürecinin kendisine** uyguluyordu; OR-Tools import'u ~944 MiB sanal adres alanı ister.

Sınır S2-b'de (`dc24300`) Issue #199'daki "Uvicorn: … `RLIMIT_AS 512 MiB` koşullarını yürütücü sözleşmesinde koru" maddesiyle eklendi. Kontrollü yerel pilotun 512 MiB koşulu ise çözücü worker sınırıdır (`qit_solver/http_execution.py`, `QIT_HTTP_SOLVER_MEMORY_MB`, varsayılan 512). S2-b raporunda ve S2-c G3 satırında sunucuyu ayrıca sınırlamanın gerekçesi yazılı değildir; #205/#209/#211 tartışmalarında worker-only model değerlendirilmemiştir.

## Kanıt

| Koşu | Uvicorn sınırı | Worker sınırı | Repodaki sonuç |
|---|---|---|---|
| P6/S5/S1 (`reports/p6_s5_s1_generator_smoke.csv`) | yok | 512 MiB (varsayılan) | 8/8 HTTP 200, VALID, gerçek gecikme dolu |
| P6/S4 (`reports/p6_s4_cpsat_lns_scale_comparison.csv`) | yok | 512 MiB (varsayılan) | 32/32 HTTP 200, VALID, gerçek gecikme dolu |
| P6/S5/S2 smoke (17 Kasım) | 512 MiB | 512 MiB | `SERVER_STARTUP_FAILED`, 0 istek |

S1/S4 raporları `AGENT_REPORTED`; o koşularda worker'ın 512 MiB ile başladığı kod varsayılanından çıkarılmıştır, operatör ortamı bağımsız doğrulanmadı.

## Değişiklik

- `scripts/run_p6_s5_s2_two_run_smoke.py` — `start_isolated_smoke_uvicorn_server`: Uvicorn'a `preexec_fn` RLIMIT_AS kaldırıldı; `rlimit_setter` parametresi kaldırıldı. `rlimit_as_bytes` artık worker sınırıdır; ortak kapı (`validate_server_execution_guard`) 512 MiB dışını `Popen` öncesinde reddeder; `QIT_HTTP_SOLVER_MEMORY_MB=512` miras alınan ortamdan bağımsız açıkça yazılır.
- `scripts/run_p6_s5_cpsat_lns_108.py` — `start_isolated_uvicorn_server`: aynı değişiklik. Önceden worker sınırı açıkça yazılmıyordu (ortamdan miras alınıyordu); artık ortak kapıdan geçer ve 512 yazılır. 512 dışı değer `RuntimeError("[FAIL-CLOSED S2B-03] …")`.
- `qit_solver/smoke_resource_guard.py` — `validate_server_execution_guard` mantığı değişmedi; docstring ve hata metni "Uvicorn RLIMIT_AS" yerine worker sınırını anlatır. 1152 MiB aday profili ve iki katman senkronizasyon modeli (S2-h/S2-i/S2-j) değişmedi.
- Belgeler: S2-e kontrol listesinde G3 tanımı, S2-c planında G3 satırı.

**Değişmeyenler:** worker 512 MiB tavanı, 1152 MiB `BLOCKED`, `check_rlimit_feasibility` (S2G-04 tanılaması), G0–G2 ve G4–G8, cgroup/systemd adaptörleri (inert), Stage 1A.

## Testler

Kaldırılan iki test (`test_rlimit_setter_failure_is_fail_closed_no_server`, `test_s2b_03_rlimit_fail_closed_on_exception`) artık var olmayan davranışı (Uvicorn preexec hatası) sınıyordu. Yerine:

- `test_g3_worker_only_rlimit_no_uvicorn_preexec`, `test_s2b_03_worker_only_rlimit_no_uvicorn_preexec`: `Popen`'a `preexec_fn` verilmez; ortamda `QIT_HTTP_SOLVER_MEMORY_MB=1152` olsa bile worker'a `512` gider; sunucu başlamazsa koşu `SERVER_STARTUP_FAILED`.
- `test_g3_non_512_worker_limit_blocked_before_popen` (4 varyant), `test_s2b_03_non_512_worker_limit_blocked_before_popen` (2 varyant): 512 MiB dışı veya uyuşmaz değerde `Popen` hiç çağrılmaz.

Sonuçlar (yerel, `PYTHONPATH=. python3 -m pytest … -p no:cacheprovider`; tüm testler mock, gerçek süreç/ağ yok):

- Odak paketi (`test_p6_s5_s2d_two_run_smoke.py`, `test_p6_s5_s2_http_runner.py`, `test_p6_s5_s2i_resource_guard.py`, `test_p6_s5_s2j_cgroup_isolation.py`, `test_p6_s5_s2e_operator_smoke_checklist.py`): önce 223 passed, sonra 229 passed.
- Tam paket (`tests`): 3128 passed, 1 skipped, 1 failed. Başarısız `tests/test_cp_sat_solver.py::test_solver_integration_and_defaults_preservation` değişmemiş `main` (`17607fd`) üzerinde de aynı şekilde başarısızdır (beklenen çözücü listesinde `adaptive_lns_matched` yok); bu değişiklikle ilgisizdir.
- Kanıt sınıfı: `AGENT_REPORTED / CI_UNVERIFIED` (repoda CI workflow yok).

## Riskler ve doğrulanmayanlar

- **Kabul edilen risk:** Uvicorn sürecinin sanal bellek tüketimine üst sınır yoktur. Pilot ve P6/S1–S4 aynı modelle çalışır; çözücü yükü worker'dadır.
- Sunucuya sınır konmasının bilinçli bir güvenlik niyeti taşıyıp taşımadığı kayıtlardan çıkarılamadı; ChatGPT incelemesi ve insan kapsam onayı gerekir.
- 944 MiB VmSize ölçümü `AGENT_REPORTED`; ham kayıt incelenmedi.
- 108 koşunun uzun süre/yük nedeniyle ek izolasyon gerektirip gerektirmediği bu değişikliğin kapsamı dışındadır.

## Sonraki adım

Gerçek iki koşuluk smoke **başlatılmadı**. S2-e kontrol listesindeki G0 kapısı uyarınca ayrı, açık insan onayı gerekir. 108 koşu ayrıca kapsam, kaynak bütçesi ve onay ister (`108_RUN_NO_GO`).
