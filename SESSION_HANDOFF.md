# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P3_S5_GANTT_WHATIF`
- **İlgili GitHub Issue:** [Issue #82](https://github.com/itopall/QIT/issues/82) (`[P3/S5] Etkileşimli üretim Gantt çizelgesi ve What-If senaryo karşılaştırma paneli`)
- **İlgili GitHub PR:** Taslak (Draft) PR (`task/p3-s5-gantt-whatif`) — **Açık ve Taslak (Draft) PR** (Merge edilmedi).
- **Temel Alınan Git Commit:** `0de1ab93ef9163d7f51eab79b96fd5578695411c` (`origin/main` HEAD SHA).
- **Geçmiş PR Durumu:**
  - [Pull Request #73](https://github.com/itopall/QIT/pull/73) (`task/TASK_P3_S1_CPSAT_SCHEDULING`): **MERGED** (`023bc52284e4febf7592316b9c25372cf76b32c7`).
  - [Pull Request #75](https://github.com/itopall/QIT/pull/75) (`task/TASK_P3_S2_DUE_DATES`): **MERGED** (`e8f26736d9274971baa5551c2eb1c0b50d5d6e64`).
  - [Pull Request #77](https://github.com/itopall/QIT/pull/77) (`docs/76-technical-references`): **MERGED** (`b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`).
  - [Pull Request #79](https://github.com/itopall/QIT/pull/79) (`task/p3-s3-multi-operation`): **MERGED** (`a4a63e4630bce629f15dfae3f351d53d44cfb616`).
  - [Pull Request #81](https://github.com/itopall/QIT/pull/81) (`task/p3-s4-setup-times`): **MERGED** (`0de1ab93ef9163d7f51eab79b96fd5578695411c`).
- **Kapsam ve Uygulama (Aşama A, Aşama B ve Aşama C):**
  - **Aşama A (Mimari Analiz):**
    - P3/S1–S4 veri yapıları (SchedulingProblem, Operation, setup_times, maintenance_windows, due_dates, priority_weights) ve API/UI mimarisi incelendi.
    - Karar motorunda (`qit_solver/decision.py`) senaryo mekanizmasının yalnızca tek operasyonlu ve kapasite tabanlı olduğu tespit edildi; çok operasyonlu rotalar, planlı bakım pencereleri, teslim tarihleri, öncelik ağırlıkları, işlem süreleri ve setup süreleri için genişletildi.
    - UI tarafında (`app.js`, `style.css`) Gantt bileşenine setup çubukları, bakım aralıkları, teslim gecikmesi vurguları, lejant ve zengin What-If senaryo karşılaştırma tabloları tasarlandı.
  - **Aşama B (Tasarım ve Uygulama):**
    - `qit_solver/decision.py`:
      - `analyze`: Çok operasyonlu problem (`has_multi_operations()`) durumunda `problem.operations[target_id].processing_times` desteği, `setup_time`, `setup_start`, `due_date`, `tardiness`, `priority` alanları `entries` içine eklendi; `metrics` içine `total_tardiness`, `weighted_tardiness`, `tardy_jobs_count`, `total_setup_time`, `setup_times_by_machine`, `op_setup_times` aktarıldı; makine `maintenance_windows` ve `available_windows` eklendi.
      - `scenario_problem`: Yeni senaryo operasyonları eklendi (`machine_unavailable` - multi-op uyumlu; `maintenance_window`; `due_date`; `priority_weight`; `duration` / `processing_time`; `setup_time`).
      - `scenario`: Baseline dokunulmazlığı (`copy.deepcopy`) korundu; karşılaştırma metrikleri (`makespan_before/after`, `total_tardiness_before/after`, `weighted_tardiness_before/after`, `total_setup_before/after`, `tardy_jobs_before/after`, `status_before/after`, `optimality_before/after`) üretildi; anti-elevation (`PROVEN_MODEL_OPTIMUM` vs `NOT_PROVEN`) korundu.
    - `qit_solver/api.py`: `/v1/decision/scenario` ve `_v2_decision` endpoint'lerinde `allowed_scenario_keys` genişletildi.
    - `qit_solver/web/scenario_contract.js`: Gelişmiş senaryo türleri (`maintenance_window`, `due_date`, `priority_weight`, `duration`, `setup_time`) için schema doğrulaması eklendi.
    - `qit_solver/web/style.css`: `.gantt-setup`, `.gantt-maintenance`, `.gantt-block.gantt-tardy`, `.gantt-legend`, `.whatif-comparison-table` stilleri eklendi.
    - `qit_solver/web/app.js`: Gantt arayüzü zenginleştirildi; What-If senaryo seçim kontrolleri ve karşılaştırma tablosu entegre edildi; `extractVerifiedSchedulingRows` çok operasyonlu ve tek operasyonlu modeller için çift yönlü fail-closed korumayla güçlendirildi.
  - **Aşama C (Doğrulama ve Test Kanıtları):**
    - `tests/test_p3_s5_gantt_whatif.py`: 12 hedefli uçtan uca test yazıldı ve başarıyla tamamlandı (12/12 PASS).
    - Hedef regresyon testi: 159/159 PASS (`tests/test_decision.py` browser Playwright testi dahil).
- **Ayrı Açık Kusur / Risk:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**).

---

## 2. Doğrulanmış Test Kanıtları (P3/S5)

- **Hedef Dal:** `task/p3-s5-gantt-whatif`
- **Hedef Test Paketi:** `tests/test_p3_s5_gantt_whatif.py` (12 hedefli test): **12 PASS**
- **Hedef Regresyon Testleri:** **176/176 PASS** (`tests/test_p3_s5_gantt_whatif.py`: 12/12, `tests/test_decision.py`: 9/9, `tests/test_web.py`: 7/7, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s3_multi_operation.py`: 19/19, `tests/test_p3_s4_setup_times.py`: 19/19, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15, `tests/test_p2b_s3_scheduling_e2e.py`: 10/10).
- **Browser E2E Doğrulaması:** `test_decision_browser_local_http` (Playwright Chromium) ve `test_p2b_s3_browser_data_integrity_and_fail_closed_validation` PASS.

---

## 3. Çalışma Alanı İzolasyonu ve Korunan Ağaç

- **Temel Alınan Git Commit:** `0de1ab93ef9163d7f51eab79b96fd5578695411c` (`origin/main` HEAD SHA).
- **Aktif Çalışma Dalı:** `task/p3-s5-gantt-whatif`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-p3-s5-gantt-whatif`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 4. Değişiklik Yapılan Kod ve Belgeler

1. `qit_solver/decision.py`: Çok operasyonlu analiz desteği, bakım pencereleri, setup süreleri, gecikme metrikleri, genişletilmiş What-If senaryo motoru, baseline immutability ve anti-elevation.
2. `qit_solver/api.py`: `/v1/decision/scenario` izinli senaryo parametreleri genişletmesi.
3. `qit_solver/web/scenario_contract.js`: Yeni senaryo şemaları (`maintenance_window`, `due_date`, `priority_weight`, `duration`, `setup_time`).
4. `qit_solver/web/style.css`: Gantt setup/bakım/tardy çubukları, lejant ve What-If karşılaştırma tablosu stilleri.
5. `qit_solver/web/app.js`: Gantt görselleştirmesi, What-If senaryo arayüzü, senaryo çalıştırma ve karşılaştırma paneli, fail-closed `extractVerifiedSchedulingRows`.
6. `tests/test_p3_s5_gantt_whatif.py`: 12 hedefli uçtan uca test.
7. `PROJECT_STATE.md`: P3/S5 uygulama ve test kanıtları.
8. `PROJECT_STATUS.md`: P3/S5 açık taslak PR maddesi.
9. `SESSION_HANDOFF.md`: Aktif oturum devir kaydı.

---

## 5. Sıradaki Somut Adımlar ve Karar Kapıları

1. **Commit & Push:** İzole worktree içindeki değişiklikler `task/p3-s5-gantt-whatif` dalına commit edilerek `origin`e push edilir.
2. **Draft PR Oluştur:** `gh pr create --draft` ile taslak PR açılır. Asla otomatik merge (`gh pr merge` / `--auto-merge`) çalıştırılmaz.
3. **Issue #82 Raporu:** GitHub Issue #82 altına Aşama A, Aşama B ve Aşama C sonuçlarını, test kanıtlarını ve PR linkini içeren Türkçe durum raporu iletilir.
4. **ChatGPT İncelemesi ve İnsan Operatör Onayı:** PR taslak olarak açık tutulur, ChatGPT kod incelemesine (`ACCEPT`, `REWORK`, `BLOCKED`) bırakılır ve insan operatör onayı beklenir.
