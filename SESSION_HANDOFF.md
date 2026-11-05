# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S3_HTTP_WORKER_PILOT_GATES`
- **İlgili GitHub Issue:** [Issue #90](https://github.com/itopall/QIT/issues/90) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları`)
- **İlişkili Açık Kusur / Kapı Issue'ları:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25) (`[Hata] 128 MiB HTTP çözücü sınırında 504 timeout, kaynak hatası sözleşmesini bozuyor`) — BLOCKED / UNRESOLVED (Açık tutulmaktadır; 504 yalnızca deadline için döndürülür, bellek sınırında 500/507 fail-closed davranışı doğrulanmıştır).
  - [Issue #66](https://github.com/itopall/QIT/issues/66) (`[P2-B/GATE] Solver MVP pilot hazırlığı için salt okunur uçtan uca denetim`) — 11 kapı denetlendi; durum: `CONDITIONAL`.
- **Aktif GitHub PR:** [Pull Request #91](https://github.com/itopall/QIT/pull/91) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları (#90)`) — **Aktif Taslak (Draft) PR (ChatGPT REWORK 1 Düzeltmeleri Uygulandı; Merge Yapılmadı)**.
- **Temel Alınan Git Commit SHA:** `091a96c45c970ed583ad7be6a9013732d72e8da8` (`origin/main` — PR #89 / P4/S2 merge noktası).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #89](https://github.com/itopall/QIT/pull/89) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları (#88)`) — `main`e merge edildi (`091a96c45c970ed583ad7be6a9013732d72e8da8`).
- **Kapsam ve Sınırlar:**
  - Localhost `127.0.0.1`, tek Uvicorn worker, en fazla 2 solver subprocess (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`), varsayılan 30s (üst sınır 120s), kanıtlanmış varsayılan 512 MiB sanal bellek limitleri korunmuştur.
  - Gerçek müşteri/ERP verisi kullanılmamıştır. Dış ağ, ücretli API, QPU ve otomatik dispatch kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (saha UAT yapılmamış gibi sunulamaz). Pilot durumu: **`CONDITIONAL`**.

---

## 2. ChatGPT REWORK 1 ve REWORK 2 Doğrulaması ve Pilot Kapıları Özeti

1. **128 MiB Sanal Bellek Kök Neden Analizi ve Doğrudan Ölçümler:**
   - `/proc/self/status` VmSize ölçümü: Baseline Python 3.10 `23,180 kB` (~22.6 MiB), `import qit_solver.http_worker` sonrası `2,085,304 kB` (~2,036 MiB sanal adres haritalama rezervasyonu).
   - Tekrarlanabilir ölçüm harness'ı geliştirildi ([`scripts/measure_memory_limits.py`](scripts/measure_memory_limits.py)) ve 3 tekrarlı ölçüm kanıtı [`reports/p4_s3_memory_limits_evidence.json`](reports/p4_s3_memory_limits_evidence.json) ile [`reports/p4_s3_memory_limits_evidence.csv`](reports/p4_s3_memory_limits_evidence.csv) dosyalarına kaydedildi.
   - Ölçüm matrisi: 128 MiB (3/3 fail-closed 500/507), 140 MiB (3/3 507), 160 MiB (3/3 500 SIGABRT), 200 MiB (3/3 507), 256 MiB (3/3 507), 384 MiB (3/3 500 solver_execution_failed — doğrudan TestClient ile ölçüldü), 512 MiB (3/3 200 OK — kanıtlanmış çalışma noktası).
   - "Matematiksel imkânsızlık", "UNSATISFIABLE" ve "tam stabil" abartılı ifadeleri kaldırıldı; "sanal adres alanı yetersizliği nedeniyle fail-closed ret" olarak düzeltildi. Spinlock iddiası sistem eBPF/trace kanıtı olmadığı için `NOT_RUN / KANITLANAMAMIŞ HİPOTEZ` olarak etiketlendi.

2. **Issue #25 Status Sapması (500/507 vs 504):**
   - `test_128mib_ceiling_fails_closed_without_corrupt_solution` testinde 504 kabulü kaldırıldı (`assert response.status_code in (500, 507)`).
   - 504 yalnızca gerçek supervisor deadline aşımında (`test_deterministic_504_on_worker_timeout`) döndürülmektedir.
   - Issue #25 çözülmüş gibi sunulmadı; sıralama ve yük bağımlı sapma riski nedeniyle **BLOCKED / UNRESOLVED (AÇIK)** olarak tutuldu. 128 MiB sessizce yükseltilmedi, hata kodları keyfi yeniden adlandırılmadı.

3. **Pilot Kapıları Kanıt Kapsamı ve Güçlendirilmiş Testler:**
   - Her kapı kanıt kapsamına göre sınıflandırıldı:
     - G1 (Fail-Closed): `INTEGRATION_PASS`
     - G2 (Concurrency / Busy): `INTEGRATION_PASS` (Kapasite gate testi: `test_concurrency_gate_two_mock_workers_third_503_and_cleanup` — 2 eşzamanlı mock worker slotu tutarken 3. isteğin 503 alması ve 0 slot sızıntısıyla temizlik; gerçek çözücü bağımsız olarak `tests/test_task20_execution.py` ile kanıtlanmaktadır)
     - G3a (Supervisor Timeout & Task Cancellation): `INTEGRATION_PASS` (`test_executor_task_cancellation_and_process_group_cleanup` — iptal edilen isteğin oturum lideri ve torun süreç grubunu killpg ile öldürerek `stat in ('Z', 'gone')` durumuna düşürmesi ve slot iadesi)
     - G3b (Wire-level ASGI Client Disconnect): `NOT_RUN` (FastAPI TestClient üzerinde canlı soket kopması simülasyonu yapılmamıştır; kod referansı `api.py:596-622`)
     - G4 (Orphan Process Cleanup): `INTEGRATION_PASS` (`test_task20_execution.py` ve `test_executor_task_cancellation_and_process_group_cleanup`)
     - G5 (Stale Response / Isolation): `INTEGRATION_PASS` (`test_p2b_s2_whatif_behavior_e2e.py`)
     - G6 (Güvenli CSV Dışa Aktarımı): `UNIT_PASS` (`test_scheduling_csv_export.py`)
     - G7 (Girdi Doğrulama): `UNIT_PASS` (`test_p2a_ingestion.py` / `model.py`)
     - G8 (Gizli Bilgi Redaksiyonu): `INTEGRATION_PASS` (`test_error_response_sanitization_no_internal_traceback_leak` — sistem içi dosya yolları ve traceback redaksiyonu)
     - G9 (Sağlık Kontrolü): `INTEGRATION_PASS` (`test_health_check_endpoint`)
     - G10 (Observability & Recovery): `INTEGRATION_PASS` (`test_recovery_after_failure_releases_capacity_slot`)
     - G11 (İnsan Operatör UAT): `NOT_RUN`
     - Issue #25 (128 MiB HTTP Worker): `BLOCKED / UNRESOLVED`
     - Pilot Genel Durumu: **CONDITIONAL**.

4. **Pilot Operatör Runbook Doğruluğu:**
   - Korunan `/home/vest/QIT` çalışma ağacında asla `git checkout` yapılmaması kuralı kesinleştirildi; izole dağıtım worktree'si veya bağımsız artefakt üzerinde rollback prosedürü yazıldı.
   - "512–1024 MiB" geniş aralığı yerine yalnızca kanıtlanmış varsayılan olan **512 MiB** belirtildi.
   - Tüm `file:///home/vest/...` mutlak bağlantıları repo-göreli markdown bağlantılarına dönüştürüldü.

---

## 3. Doğrulanmış Test Kanıtları

- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1393 passed, 1 skipped, 2 warnings in 559.11s (9m 19s)**.
  - Toplam Test: 1394
  - PASS: 1393 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — harici canlı API anahtarı gerekmediği için beklenen atlama)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Hedef Güvenilirlik Test Paketi:**
  - `python3 -m pytest -q tests/test_http_worker_reliability.py`: **10 passed, 1 warning in 1.91s (10/10 PASS)**.
- **Task20 HTTP Subprocess Yürütme Testleri:**
  - `python3 -m pytest -q tests/test_task20_execution.py`: **13 passed, 1 warning in 7.08s (13/13 PASS)**.
- **Issue #25 Ardışık Sıralama Testi:**
  - `python3 -m pytest -q tests/test_task27cb_editor.py::test_editor_import_csv_xlsx_lossless_and_horizon tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error`: **2 passed in 4.36s (2/2 PASS)**.
- **P3 ve P4 Çizelgeleme Entegrasyon Paketi:**
  - `python3 -m pytest -q tests/test_p3_*.py tests/test_p4_*.py`: **122 passed, 1 warning in 19.86s (122/122 PASS)**.
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS (0 hata, temiz)**.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Tek İzole Worktree ve Branch:** Çalışma `/home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates` worktree'sinde `task/p4-s3-http-worker-pilot-gates` dalında hazırlandı.
2. **Draft PR Oluştur:** Remote'a push yap ve Issue #90 ile bağlantılı tek bir Draft PR aç. **Main'e doğrudan push veya PR merge yapılmaz.**
3. **Issue #25 ve Issue #66 Raporlama:** GitHub Issue #25 ve Issue #66 altına dosya:satır ve vaka matrisi kanıtlarıyla durum raporunu ekle.
4. **ChatGPT ve İnsan Operatör İncelemesi:** ChatGPT REWORK/ACCEPT incelemesini ve insan mühendis onayını bekle.
