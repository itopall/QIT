# [P4/R4] Tek Operatör Pilot UAT Kanıt Denetimi, Issue #96 Risk Kabul Önerisi ve Issue #66 `CONDITIONAL` Kabul Raporu Taslağı

- **Görev / Issue:** [Issue #143](https://github.com/itopall/QIT/issues/143) (`[P4/R4] Pilot UAT kanıt matrisi ve kabul raporu`)
- **Bağımlılıklar:** [Issue #66](https://github.com/itopall/QIT/issues/66) (pilot kapısı, **OPEN**; güncel karar `READY`, eski `CONDITIONAL` tarihseldir), [Issue #96](https://github.com/itopall/QIT/issues/96) (OpenBLAS artık riski, **OPEN**), [Issue #97](https://github.com/itopall/QIT/issues/97) (P4/R3 tek operatör pilot UAT, **OPEN**)
- **İnsan UAT Test Edilen SHA:** `2a95a30a258ce0e41fbfe452baef554ce3b09c92` (`2a95a30`, izole `pilot-uat-run` worktree, `2026-11-10` / `2026-11-11`)
- **Güncellenen Kanıt Matrisi:** [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`](../PILOT_SINGLE_OPERATOR_UAT_TR.md) (§2 UAT-01…17)
- **Ayrı Tutulan Otomatik Kanıt:** [`reports/p4_r3_pilot_uat_smoke_evidence.json`](../../reports/p4_r3_pilot_uat_smoke_evidence.json) (`AUTOMATED_AGENT_SMOKE`, baz SHA `d32ea95`, `2026-11-05`, `human_uat_status: NOT_RUN`)
- **Yönetişim Sınırı:** Bu belge yalnızca dokümantasyondur; kod/test/sunucu çalıştırılmamıştır. Issue #66 ve Issue #96 kapatılmaz; otomatik `READY` ilanı yapılmaz.

> [!IMPORTANT]
> **Güncel durum (13 Kasım 2026):** Kontrollü yerel pilot **`READY`** (insan kabul kararı: [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)); **üretim hazırlığı onaylanmadı**; Issue #66 **OPEN**. UAT-17 için 12 Kasım geçmiş rollback kanıt istisnası açıkça verilmiş, UAT-07 `HUMAN_PASS / OPERATOR_REPORTED`'dir; son main (`111ad67`) doğrulaması 1435 passed / 1 skipped / 0 failed. Bu belgedeki `CONDITIONAL` ifadeleri **tarihsel kanıttır**; güncel durum için `PROJECT_STATE.md` «Güncel Pilot Kararı».


---

## 1. Yerel Kalıcı Kanıt Paketinin Salt Okunur Denetimi (7 Dosya)

İnsan UAT oturumunun yerel kalıcı yedeği (`/home/vest/qit_p4_r3_uat_evidence`) salt okunur incelenmiş ve **7 dosya** doğrulanmıştır:

| Dosya | Boyut / Satır | İlişkili Adım | Doğrulanan Kanıt İçeriği | Eksik / Redaksiyon Notu |
| :--- | :--- | :--- | :--- | :--- |
| `uat_01_start.log` | 3.438 B / 49 satır | UAT-01 (ve dolaylı UAT-02…06, 09, 11 HTTP kodları) | `QIT running at http://127.0.0.1:8000`, 2 sunucu başlatımı (`[312921]`, `[314695]`), `GET /health 200 OK`, `GET / 200 OK`, şablon `GET 200`, `import` `200`/`422`, `solve` `200`/`400`/`422`, `decision/solve 200`, `decision/scenario 200`. Yerel yol/kullanıcı adı içermez. | Terminal 2 `--version`, `ss -ltnp` ve `/health` JSON gövdesi kayıtları yok (`UNVERIFIED`); diğer adımlar için yanıt JSON gövdesi/ekran görüntüsü yerine geçmez. |
| `p4_r3/uat_09_a_cnc02.json` | 21.545 B / 886 satır | UAT-09 (API kısmı) | `mfg_scenario_a_shift_maintenance` + `machine_unavailable(CNC_02)`: `baseline` `VALID` / `PROVEN_MODEL_OPTIMUM` / `260`; `scenario` `VALID` / `PROVEN_MODEL_OPTIMUM` / `630`; `impact` `objective_before: 260`, `objective_after: 630`, `delta: 370`, `direction: "worsened"`. | Web arayüzü CNC-2 ekran görüntüsü (`uat_09_web.png`) yok (`UNVERIFIED`). |
| `p4_r3/uat_11_e.json` | 136 B / 7 satır | UAT-11 (API kısmı) | `{"error": {"code": "NO_FEASIBLE_SCHEDULE", "message": "Tam arama uygulanabilir çizelge bulamadı.", "details": {}}}`; çözüm gövdesi ve traceback yok. `uat_01_start.log:49` ile HTTP `422` teyitli. | Web hatalı girdi ekran görüntüleri ve ağ isteği olmadığına dair DevTools kanıtı (`uat_11_*.png`) yok (`UNVERIFIED`). |
| `uat_12_server.log` | 494 B / 9 satır | UAT-12 (sunucu kısmı) | `Started server process [321617]` (`127.0.0.1:8000`), `GET /health 200 OK`, ardından `POST /v1/solve 503 Service Unavailable`, `200 OK`, `200 OK`. | `uat_12_first/second/after.json` ve `qit_server_gate` çıktısı yok (`UNVERIFIED`). |
| `uat_13_server.log` | 368 B / 7 satır | UAT-13 (sunucu kısmı) | `Started server process [323521]` (`127.0.0.1:8000`), `GET /health 200 OK`, `POST /v1/solve 504 Gateway Timeout`. | `uat_13_timeout.json` ve `ps` (`worker yok`) çıktısı yok (`UNVERIFIED`). |
| `uat_14_server.log` | 373 B / 7 satır | UAT-14 (sunucu kısmı) | `Started server process [326519]` (`127.0.0.1:8000`), `GET /health 200 OK`, `POST /v1/solve 507 Insufficient Storage`. | `uat_14_507.json` ve `qit_server_gate` çıktısı yok (`UNVERIFIED`). |
| `uat_15_server.log` | 4.155 B / 53 satır | UAT-15 (sunucu kısmı) | `Started server process [328568]` (`127.0.0.1:8000`), `GET /health 200 OK`, ASGI `asyncio.exceptions.CancelledError` (`qit_solver/api.py:612`), ardından `POST /v1/solve 200 OK` ve `400 Bad Request`. | `uat_15_after.json`, `curl rc=28` ve `ps` (`worker yok`) çıktısı yok (`UNVERIFIED`). **Redaksiyon eksiği:** traceback satırları `9–50` redaksiyonsuz yerel dosya yolu (`<REDACTED>/QIT-worktrees/pilot-uat-run/...`) içerir; paylaşım öncesi `<REDACTED>` yapılmalıdır. |

---

## 2. Kanıt Özeti ve `UNVERIFIED` Eksikler Listesi

Issue #97'de operatör tarafından yürütülen testler üç grupta değerlendirilir:

1. **Tam kalıcı API kanıtı bulunan alt adımlar (`PASS`, ancak eşlik eden Web kanıtı `UNVERIFIED`):**
   - **UAT-09 (API):** `p4_r3/uat_09_a_cnc02.json` tam kanıt (`260 → 630`, `worsened`, `VALID`). Web `uat_09_web.png` yok (`UNVERIFIED`).
   - **UAT-11 (API):** `p4_r3/uat_11_e.json` + `uat_01_start.log:49` tam kanıt (`422 NO_FEASIBLE_SCHEDULE`). Web `uat_11_*.png` yok (`UNVERIFIED`).
2. **Sunucu logu bulunan, istemci/kapı/ekran çıktısı eksik adımlar:**
   - **UAT-01:** `uat_01_start.log` sunucu başlangıcı ve `/health 200` kanıtlı; `--version` (`0.1.0`) ve `ss -ltnp` çıktısı kalıcı dosyada yok (`UNVERIFIED`).
   - **UAT-12, UAT-13, UAT-14, UAT-15:** `uat_12_server.log`–`uat_15_server.log` sırasıyla `503`/`200`/`200`, `504`, `507` ve `CancelledError`+`200` sunucu tarafını doğrular; ancak istemci yanıt JSON dosyaları (`uat_12_*.json`, `uat_13_timeout.json`, `uat_14_507.json`, `uat_15_after.json`), `qit_server_gate` stdout ve `ps` (`worker yok`) kayıtları yoktur (`UNVERIFIED`). `uat_15_server.log` ayrıca redaksiyonsuz yerel yol içerir.
3. **Kalıcı dosyası bulunmayan, yalnız Issue #97 operatör beyanına (ve bazı adımlarda `uat_01_start.log` dolaylı HTTP koduna) dayanan adımlar (`UNVERIFIED`):**
   - **UAT-02 (`uat_02_a.json` yok)**, **UAT-03 (`uat_03_*.json` yok)**, **UAT-04 (`uat_04_preview.png` yok)**, **UAT-05 (`uat_05_*.png/json` yok)**, **UAT-06 (`uat_06_web.png`, `uat_06_feasible.json` yok)**, **UAT-07 (`uat_07_gantt.png` ve klavye/doluluk alt kanıtı yok)**, **UAT-08 (`uat_08_schedule.csv` yok)**, **UAT-10 (`uat_10_restore.png`, `-senaryo.csv`, `cmp` çıktısı yok)**, **UAT-16 (`uat_16_*.log` yok ve `uat_15_server.log` redaksiyonsuz)**, **UAT-17 (`uat_17_rollback.log` yok)**.

### Otomatik Kanıt Ayrımı
[`reports/p4_r3_pilot_uat_smoke_evidence.json`](../../reports/p4_r3_pilot_uat_smoke_evidence.json) dosyası `AUTOMATED_AGENT_SMOKE` türünde olup SHA `d32ea95` (`2026-11-05`) üzerinde ajan otomasyonunu kaydeder (`human_uat_status: NOT_RUN`). Bu dosyadaki UAT-01…06, 09, 11…16 `AUTOMATED_PASS` kayıtları insan matrisindeki `UNVERIFIED` boşluklarını kapatmaz ve matriste ayrı `AUTOMATED (ajan)` sütununda tutulur.

### Not: Pre-UAT Regresyon Testi Etkileşimi
`tests/test_p4_r3_single_operator_uat.py::test_guide_human_rows_are_not_run_and_carry_required_fields` testi P4/R3 hazırlık aşamasında yazıldığı için matriste `ACTUAL == ""` ve `İnsan durumu == "\`NOT_RUN\`"` beklentisi taşır. Issue #143 kapsamında yalnız dokümantasyon değişikliği yapıldığı için bu test dosyasına dokunulmamıştır; matris değişikliği `main`e birleştirilmeden önce ilgili testin P4/R4 sonrasına göre güncellenmesi ayrı bir görev/PR gerektirir.

---

## 3. Issue #96 Risk Kabul Önerisi (TASLAK — İnsan Onayı Bekler)

- **Durum:** `PROPOSED / AWAITING_HUMAN_APPROVAL` (**Issue #96 OPEN kalır; kapatılmaz.**)
- **Kanıtlanmış Teknik Gerçek (`PROVEN` — [P4/R1 Raporu](P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md)):**
  - Üçüncü taraf OpenBLAS `gotoblas_init → blas_memory_alloc` ELF constructor'ı düşük `RLIMIT_AS` altında 32 MiB tampon tahsisi `ENOMEM` aldığında çıkışsız yeniden deneme döngüsüne girer.
  - Lazy `qiskit` import düzeltmesi (PR #95) sonrasında mevcut Linux x86_64 / CPython 3.10.12 / `numpy 2.2.6` / `ortools 9.15.6755` ortamında bu eşik `80–104 MiB` aralığına çekilmiştir; yapılandırılabilir en düşük sınır olan `128 MiB` için `~24 MiB` pay vardır (`18/18` deterministik `507` ve `3×7` matriste `12× 507`, `9× 200`).
  - Varsayılan pilot bellek sınırı **`512 MiB`** olup tüm kontrollerde `200 VALID` üretmiştir.
- **Kanıtlanmamış Hipotez (`HYPOTHESIS`):**
  - Farklı `numpy`, OpenBLAS, `ortools`, `cpython` veya `glibc`/çekirdek sürümlerinde başlangıç sanal bellek ayak izi büyürse `80–104 MiB` eşiği tekrar `128 MiB`'e veya üzerine kayabilir.
- **Pilot İçin Önerilen Risk Kabul Koşulları:**
  1. **Varsayılan `512 MiB` Zorunluluğu:** Kontrollü tek-operatör pilotu yalnızca varsayılan `QIT_HTTP_SOLVER_MEMORY_MB=512` ile yürütülür; `128 MiB` operasyonel pilot ayarı olarak kullanılmaz (yalnız UAT-14 erken uyarı testi içindir).
  2. **Bağımlılık Sürüm Kaydı ve Yükseltme Kapısı:** Pilot kurulumunda `python`, `numpy` ve `ortools` sürümleri sabitlenir/kaydedilir; herhangi bir bağımlılık yükseltmesinde UAT-14 (`128 MiB → <5 s HTTP 507`, `504` yok) yeniden çalıştırılır.
  3. **Sürekli İzleme:** `tests/test_http_worker_reliability.py` (`test_http_worker_import_does_not_map_qiskit`, `test_128mib_ceiling_fails_closed_without_corrupt_solution`, `test_512mib_control_group_succeeds_with_valid_solution`) regresyon kapısı korunur ve **Issue #96 OPEN** kalır.

---

## 4. Issue #66 Kısa `CONDITIONAL` Kabul Raporu Taslağı

- **Durum:** `CONDITIONAL` (Koşullu — **Pilot `READY` DEĞİLDİR; Issue #66 OPEN kalır.**)
- **Kapsam:** Yalnızca yerel Linux (`127.0.0.1`), tek Uvicorn worker, en fazla 2 eşzamanlı çözücü alt-süreci (`503 solver_busy`), `512 MiB` `RLIMIT_AS`, `30 s` varsayılan (`120 s` üst sınır) zaman aşımı, sentetik/anonim veri. Gerçek müşteri/fabrika verisi, çok kullanıcı, dış ağ, ERP yazma, ücretli API, QPU ve kuantum avantajı iddiası **yoktur**.

| Kapı | Kapsam | Güncel Statü | Dayanak |
| :--- | :--- | :--- | :--- |
| G1–G2, G4–G5, G8–G10 | Fail-closed, `MAX_ACTIVE=2`/503, `killpg`, taze süreç, redaksiyon, `/health`, kurtarma | `PASS` (otomatik + P4/R1/S3/S4) | PR #91, #93, #95; Issue #97 sunucu logları kısmi teyit |
| G6–G7 | Formül korumalı CSV, şema/sayısal doğrulama | `PASS` (otomatik) | `tests/test_scheduling_csv_export.py`, `test_p4_s4_operator_gantt_whatif.py` |
| G3a | Timeout (504) ve süreç grubu temizliği | `PASS` (otomatik + `uat_13_server.log`) | PR #95; istemci JSON/`ps` kalıcı çıktısı `UNVERIFIED` |
| G3b | Disconnect / iptal ve temizlik | `INTEGRATION_PASS` (mock worker) + tek smoke | PR #95 (mock worker); `uat_15_server.log` `CancelledError`+`200` (gerçek CP-SAT disconnect regresyonu yok) |
| G11 | Tek operatör insan UAT (UAT-01…17) | **Kısmi / `UNVERIFIED`** | Issue #97 oturumu (`2a95a30`): API UAT-09 & UAT-11 ve sunucu logları (01, 12–15) mevcut; 10 adımda ve alt kontrollerde kalıcı kanıt eksik |

### `READY` Öncesi Açık Kalan Koşullar
1. `UNVERIFIED` bırakılan adımlar ve alt kontroller için redakte edilmiş kalıcı kanıtların (API JSON yanıtları, Web ekran görüntüleri, `uat_08_schedule.csv`, `uat_10` karşılaştırma/CSV, `uat_16` `ss`/`grep` çıktısı, `uat_17_rollback.log`) tamamlanması veya insan operatörce bilinçli kapsam dışı istisnası verilmesi.
2. `uat_15_server.log` içindeki yerel dosya yollarının paylaşım öncesi `<REDACTED>` ile maskelenmesi *(redakte kopya oluşturuldu; orijinal yedek dosya korundu)*.
3. Bölüm 3'teki **Issue #96 risk kabul önerisinin** insan operatör tarafından onaylanması (veya ek teknik önlem talep edilmesi).
4. ChatGPT incelemesi ve insan operatörün açık onayı olmadan Issue #66 kapatılamaz ve pilot `READY` ilan edilemez.

---

## 5. [P4/R4-FINAL] Toplu Teknik Doğrulama, Issue #96 Yeniden Ölçümü ve Gerçek CP-SAT Disconnect (Issue #150)

- **Güncel Taban SHA:** `3addcacf97dea96583ad84860b2ca6b1db6fd878` (`origin/main`, PR #146 merge sonrası)
- **Otomatik Doğrulama Kanıtı:** [`reports/p4_r4_pilot_uat_automated_evidence.json`](../../reports/p4_r4_pilot_uat_automated_evidence.json) (`AUTOMATED_AGENT_VERIFICATION`; **insan UAT yerine geçmez**)
- **Issue #96 Yeniden Ölçüm Kanıtı:** [`reports/p4_r4_issue96_risk_reevaluation.json`](../../reports/p4_r4_issue96_risk_reevaluation.json)

### 5.1 Orijinal 7 Dosya Koruması ve Redaksiyon
- `/home/vest/qit_p4_r3_uat_evidence` altındaki 7 orijinal dosya değiştirilmeden ve silinmeden korunmuştur (`uat_01_start.log`, `uat_12..15_server.log`, `p4_r3/uat_09_a_cnc02.json`, `p4_r3/uat_11_e.json`).
- `uat_15_server.log` için yerel yolları `<REDACTED_WORKTREE>` / `<REDACTED_HOME>` ile maskeleyen harici redakte kopya hazırlanmıştır; ham `.log` ve `.png` çıktıları Git'e eklenmemiştir.

### 5.2 Otomatik Tekrarlanan UAT-01…17 ve İnsan Gereksinimi Ayrımı
- **UAT-01…16 (`AUTOMATED_PASS`):** Gerçek `scripts/start_local.py` süreçleri, rehberdeki `qit_port_free`/`qit_server_gate` kapıları ve UAT-04…11 için gerçek headless Google Chrome Playwright oturumu çalıştırılarak doğrulanmıştır (`0` traceback / yerel yol sızıntısı; UAT-08/UAT-10 CSV bayt eşleşmesi).
- **İnsan Gerektiren Kontroller (`HUMAN_REQUIRED` / `UNVERIFIED`):**
  - İnsan operatörün görsel arayüz, klavye erişimi ve Excel/LibreOffice manuel açılış onayı (UAT-04, UAT-07, UAT-08),
  - Kalıcı insan UAT kanıt dosyaları eksik adımlar/alt kontroller (UAT-01 `--version`/`ss`, UAT-02…08, UAT-09 Web, UAT-10, UAT-11 Web, UAT-12…15 istemci JSON/kapı/`ps`, UAT-16 `ss`/`grep`, UAT-17 çalışma alanı geri alma).
- Geçmiş insan `PASS` kaydı üretilmemiştir; tüm insan sütunu boşlukları `UNVERIFIED` olarak korunur.

### 5.3 Issue #96 OpenBLAS `RLIMIT_AS` Yeniden Değerlendirmesi
- **Ölçülen Ortam (`3addcac`):** `Linux-6.8.0-138-generic-x86_64`, CPython `3.10.12`, `numpy 2.2.6`, `ortools 9.15.6755`, `scipy 1.15.3`, `libscipy_openblas64_-56d6093b.so`.
- **`http_worker` import ayak izi:** `VmSize 23,156 → 32,732 kB`, `VmRSS 9,400 → 18,640 kB` (`qiskit` yüklenmez).
- **`OPENBLAS_NUM_THREADS=1` (üretim worker ayarı):** `80–104 MiB` aralığı `HUNG_KILLED` (`State: R`, CPU %100 döngü); `108 MiB` `SIGSEGV`; `112–200 MiB` (`128 MiB` dahil) fail-closed `resource_limit` (`HTTP 507`, 3/3 deneme `0.24–0.30 s`); `256–512 MiB` `ok` (`HTTP 200 VALID`, 3/3 deneme `0.50–0.56 s`).
- **`OPENBLAS_NUM_THREADS=4` (iş parçacığı baskılaması olmadan `128 MiB`):** `HUNG_KILLED` (`State: R`, `VmSize 110,248 kB`, `cpu_s 1.99 s`). Bu ölçüm, `http_execution.py` içindeki `OPENBLAS_NUM_THREADS=1` ayarının kritikliğini teyit eder.
- **Farklı Bağımlılık Sürümleri:** `NOT_TESTED` (`HYPOTHESIS` — bu sabit ortamda alternatif `numpy`/OpenBLAS/`ortools`/CPython sürümleri denenememiştir).
- **Risk Kabul Durumu:** `AWAITING_HUMAN_APPROVAL` — Issue #96 **OPEN** kalır; insan adına risk kabulü yapılmaz.

### 5.4 Gerçek CP-SAT HTTP Disconnect Regresyonu (G3b)
- `tests/test_http_worker_reliability.py::test_live_uvicorn_tcp_disconnect_cancels_real_cpsat_worker_and_cleans_up` eklendi: gerçek `uvicorn.Server` + gerçek `qit_solver.http_worker` (`fixtures/pilot_uat/pilot_large_feasible_120x8.json`, `time_limit=15`) üzerinde çalışan CP-SAT çözümü sırasında istemci TCP soketi kapatılır; gerçek worker sürecinin sonlandığı, `capacity.active == 0` olduğu, `/health` ve sonraki gerçek `POST /v1/solve` (`260 PROVEN_OPTIMAL`) isteğinin başarıyla tamamlandığı otomatik testle kanıtlandı.

### 5.5 Kalan İnsan Eylemleri Kontrol Listesi
- [ ] Eksik insan UAT kalıcı kanıtlarını (`uat_02..08`, `uat_09_web.png`, `uat_10`, `uat_11_web`, `uat_12..15` JSON/kapı/`ps`, `uat_16`, `uat_17_rollback.log`) tamamlamak veya bilinçli kapsam dışı istisnası kaydetmek.
- [ ] Issue #96 risk kabul koşullarını (`512 MiB` zorunluluğu + bağımlılık sürüm sabitleme + yükseltmede UAT-14 kapısı) onaylamak veya ek önlem istemek.
- [ ] Taslak PR'ı inceleyip merge kararını vermek ve ardından Issue #66 hakkında ayrı insan `READY` / `CONDITIONAL` kararını vermek.

---

## 6. [P4/R4-CLOSEOUT] PR #151 Merge, OpenBLAS #96 Karar Notu ve UAT-17 İzole Deneme (Issue #152)

- **PR #151 Durumu:** Draft'tan çıkarıldı ve `main`'e merge edildi — Merge Commit SHA: `01c51e18b5881be0f27478459b67eaaf768b52d1` (PR HEAD `341c4ab6d8faa31ec3bd9147565df1f835e3e548`, beklenen 6 dosya kapsamı doğrulandı).
- **Gerçek CP-SAT TCP Disconnect Kararlılığı:** `test_live_uvicorn_tcp_disconnect_cancels_real_cpsat_worker_and_cleans_up` 5/5 ardışık koşuda (`1.24–1.26 s`) pass verdi (`0` flake, worker grubu `Z`/`gone`, `capacity.active == 0`).

### 6.1 OpenBLAS #96 Teknik Değerlendirme ve Karar Notu
- **`80–104 MiB` `RLIMIT_AS` Hang:** Üçüncü taraf `libscipy_openblas64_-56d6093b.so` ELF constructor'ı (`gotoblas_init → blas_memory_alloc`) `dlopen()` sırasında Python kontrolü geri almadan C içinde döngüye girmektedir. Üretim HTTP yolunda `ExecutionConfig.from_environment()` (`qit_solver/http_execution.py:27`) `memory_mb < 128` değerlerini alt-süreç başlatmadan fail-closed (`503`) reddeder; bu sınır yeni regresyon testiyle (`test_below_128mib_rlimit_rejected_before_subprocess_spawn`) kilitlenmiştir.
- **`128 MiB / 4 Thread` Hang:** Üretim HTTP yürütücüsü `qit_solver/http_execution.py:98` her worker alt-sürecinde `OPENBLAS_NUM_THREADS=1` (ve `OMP/MKL/NUMEXPR/RAYON=1`, `MALLOC_ARENA_MAX=2`) zorlar. Ek derinlik savunması olarak `qit_solver/http_worker.py` başlangıcında ebeveyn ortamından gelebilecek `OPENBLAS_NUM_THREADS=4` gibi değerler de dahil olmak üzere `os.environ[_env_key] = "1"` ile zorlanır (doğrudan `http_worker` çağrılarında dahi hang engellenir). Regresyon testleri (`test_parent_openblas_threads_4_is_overridden_at_128mib_cpsat` ve `test_direct_http_worker_overrides_parent_openblas_threads_4_at_128mib`) ebeveyn ortamında `OPENBLAS_NUM_THREADS=4` varken dahi `128 MiB` CP-SAT isteğinin `< 5 s` içinde fail-closed (`HTTP 507` / `resource_limit`) döndüğünü doğrular.
- **Karar Notu (İnsan Onayı Bekler — Issue #96 OPEN kalır):**
  1. **Önerilen Pilot Operasyonel Minimumu:** `512 MiB` (`QIT_HTTP_SOLVER_MEMORY_MB=512`); `128 MiB` yalnızca UAT-14 erken uyarı testi içindir.
  2. **Thread ve Sürüm Sabitleme:** Worker alt-süreçlerinde `OPENBLAS_NUM_THREADS=1` korunur; doğrulanmış bağımlılık sürümleri (`CPython 3.10.12`, `numpy 2.2.6`, `ortools 9.15.6755`, `scipy 1.15.3`, `libscipy_openblas64_-56d6093b.so`) sabitlenir (diğer sürümler `NOT_TESTED` / `HYPOTHESIS`).
  3. **Yükseltme Regresyon Kapısı:** Her bağımlılık yükseltmesinde `tests/test_http_worker_reliability.py` ve UAT-14 (`128 MiB → <5 s HTTP 507`, `504` yok) zorunlu kapı olarak koşulur.

### 6.2 UAT-17 İzole Rollback Dry-Run ve Kısa İnsan Yönergesi
- **İzole Otomatik Deneme (`AUTOMATED_PASS`):** Merged `01c51e1` üzerinde geçici `/tmp/qit_uat17_dryrun_*` worktree'sinde `scripts/start_local.py` başlatıldı, `/health` 200 ve tek `127.0.0.1` dinleyici doğrulandı, `SIGINT` ile kapatılıp portun boşaldığı (`ss` 0 satır) ve geçici worktree'nin kaldırıldığı doğrulandı; ana ağaç `/home/vest/QIT` (`git status --short | wc -l == 0`) ve `/home/vest/qit_p4_r3_uat_evidence` 7 orijinal dosyası (SHA-256 doğrulandı) dokunulmadan korundu.
- **İnsan UAT-17 Durumu:** `HUMAN_REQUIRED` / `UNVERIFIED` — Gerçek pilot kopyanızda (`pilot-uat-run`) sunucuyu `Ctrl+C` ile durdurup `ss -ltnp | grep 8000` ile portun boşaldığını doğrulayın, sentetik kanıtları dışarı yedekledikten sonra `git -C /home/vest/QIT-worktrees/pilot-uat-run status --short` ile temizliği doğrulayıp yalnız pilot worktree'nizi `--force` olmadan kaldırın (`git -C /home/vest/QIT worktree remove /home/vest/QIT-worktrees/pilot-uat-run`), indirme klasörünüzdeki test CSV'lerini temizleyin ve çıktıyı `uat_17_rollback.log` olarak kaydedin.
