# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P3_S4_SETUP_TIMES`
- **İlgili GitHub Issue:** [Issue #80](https://github.com/itopall/QIT/issues/80) (`[P3/S4] Sıralamaya bağlı makine hazırlık ve ürün değişim süreleri (sequence-dependent setup/changeover times)`)
- **İlgili GitHub PR:** Taslak (Draft) PR (`task/p3-s4-setup-times`) — **Açık ve Taslak (Draft) PR** (Merge edilmedi).
- **Temel Alınan Git Commit:** `a4a63e4630bce629f15dfae3f351d53d44cfb616` (`origin/main` HEAD SHA — PR #79 merge commit'i).
- **Geçmiş PR Durumu:**
  - [Pull Request #73](https://github.com/itopall/QIT/pull/73) (`task/TASK_P3_S1_CPSAT_SCHEDULING`): **MERGED** (`023bc52284e4febf7592316b9c25372cf76b32c7`).
  - [Pull Request #75](https://github.com/itopall/QIT/pull/75) (`task/TASK_P3_S2_DUE_DATES`): **MERGED** (`e8f26736d9274971baa5551c2eb1c0b50d5d6e64`).
  - [Pull Request #77](https://github.com/itopall/QIT/pull/77) (`docs/76-technical-references`): **MERGED** (`b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`).
  - [Pull Request #79](https://github.com/itopall/QIT/pull/79) (`task/p3-s3-multi-operation`): **MERGED** (`a4a63e4630bce629f15dfae3f351d53d44cfb616`).
- **Kapsam ve Uygulama (Aşama A, Aşama B ve Aşama C):**
  - **Aşama A (Salt Okunur Mimari Analiz):** P3/S1, P3/S2 ve P3/S3 mimarisi incelendi. CP-SAT modelinde operasyonların `AddNoOverlap` ile çakışmasız planlandığı, ancak bir makinede operasyonlar arasındaki fiziksel hazırlık/değişim sürelerinin (setup/changeover) ve ilk operasyon başlangıç hazırlığının hesaba katılmadığı tespit edildi. Makine üzerinde ardışık iş sıralamasını ve alt-tursuz döngüleri kesin modellemek için CP-SAT `AddCircuit` mimarisi seçildi.
  - **Aşama B (Tasarım ve Uygulama):**
    - `qit_solver/scheduling.py`:
      - `Operation`: `setup_family: Optional[str] = None` alanı ve serialization desteği.
      - `SchedulingProblem`: `setup_times: Optional[Dict[str, Dict[str, Dict[str, float]]]]`, `setup_families: Optional[Dict[str, str]]`, `initial_setup_times: Optional[Dict[str, Dict[str, float]]]` alanları ve `has_setup_times()`, `is_machine_dependent_setup()`, `is_machine_dependent_initial_setup()`, `get_family()`, `get_initial_setup()`, `get_setup_time()` sorgulayıcı metotları.
      - **Fail-Closed Doğrulama:** Negatif/NaN/Inf setup süreleri, bilinmeyen makine/aile referansları, eksik geçiş matrisi (asimetrik çiftler), aile etiketi eksiklikleri ve çelişkili alias kontrolleri `ProblemValidationError` ile güçlendirildi.
      - **Alias Desteği:** `changeover_times`, `setup_matrix`, `job_families`, `families`, `initial_setup` alias'ları ve çelişki denetimleri eklendi.
      - **CP-SAT AddCircuit Modellemesi:** Her makinede atanabilecek aday operasyonlar ve bir adet dummy başlangıç düğümü (0) tanımlandı. Alt-tur oluşumunu engelleyen `AddCircuit` kısıtı, opsiyonel yay değişkenleri (`lit_next[u, v]`), geçiş süreleri (`op_start[j] >= op_end[i] + setup[i, j]`) ve ilk iş başlangıç setup kısıtları (`op_start[j] >= init_setup[j]`) modellendi.
      - **Bağımsız Doğrulayıcı:** `validate_scheduling_candidate`, ardışık işler arasında `start_j - end_i >= setup`, ilk iş için `start_0 >= init_setup` ve bakım/takvim aralıklarıyla çakışmazlık (`[start - setup, start]` aralığının bakım pencerelerinden ari olması ve makine müsaitlik penceresinde bulunması) kurallarını bağımsız olarak denetleyecek şekilde genişletildi. Çözüm nesnesine `setup_time` ve candidate metriklerine `total_setup_time`, `setup_times_by_machine`, `op_setup_times` eklendi.
      - **Kanıt Bütünlüğü ve Anti-Elevation:** Yalnızca gerçek OPTIMAL çözümlerde `execution_proof` üretilir; FEASIBLE veya sahte kanıt enjeksiyonlarında `NO_PROOF` güvencesi korunur.
    - `qit_solver/intake.py`: `SCHED_FIELDS` haritasına setup alanları ve alias'ları eklendi.
    - `qit_solver/adapter.py`: `ExactReferenceAdapter` ve `ClassicalHeuristicAdapter` yetenek ve yönlendirme denetimleri güncellendi.
    - `qit_solver/scheduling_service.py`: `scheduling_competition` servisinde `problem.has_setup_times()` durumunda `cp_sat` veya `exact_reference` motoruna otomatik yönlendirme sağlandı.
    - `qit_solver/http_execution.py`: Alt-süreç worker izolasyonuna `worktree_root` ve `PYTHONPATH` çalışma dizini koruması sağlandı.
  - **Aşama C (Doğrulama ve Test Kanıtları):**
    - `tests/test_p3_s4_setup_times.py`: 19 hedefli uçtan uca test yazıldı ve başarıyla tamamlandı (19/19 PASS in 1.47s).
    - Tam regresyon testi: 1332 PASS / 1 SKIP / 0 FAIL (525.99s).
- **Ayrı Açık Kusur / Risk:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25): 128 MiB HTTP worker 504 timeout / 500-507 beklentisi uyuşmazlığı (**AÇIK / OPEN**).

---

## 2. Doğrulanmış Test Kanıtları (P3/S4)

- **Hedef Dal:** `task/p3-s4-setup-times`
- **Hedef Test Paketi:** `tests/test_p3_s4_setup_times.py` (19 hedefli test): **19 PASS in 1.47s**
- **Tam Regresyon:** `python3 -m pytest -q tests/`
  - **Sonuç:** **1332 PASS / 1 SKIP / 0 FAIL** (525.99 s)
  - Atlanan tek test: `tests/test_openai_live.py` (harici canlı API anahtarı).
- **Hedef Regresyon Testleri:** **132/132 PASS** (`tests/test_p3_s4_setup_times.py`: 19/19, `tests/test_p3_s3_multi_operation.py`: 19/19, `tests/test_p3_s2_due_dates_tardiness.py`: 17/17, `tests/test_p3_s1_cpsat_scheduling.py`: 16/16, `tests/test_scheduling.py`: 46/46, `tests/test_scheduling_csv_export.py`: 15/15).

---

## 3. Çalışma Alanı İzolasyonu ve Korunan Ağaç

- **Temel Alınan Git Commit:** `a4a63e4630bce629f15dfae3f351d53d44cfb616` (`origin/main` HEAD SHA).
- **Aktif Çalışma Dalı:** `task/p3-s4-setup-times`
- **İzole Worktree:** `/home/vest/QIT-worktrees/task-p3-s4-setup-times`
- **Korunan Çalışma Ağacı:**
  - Ana çalışma ağacı (`/home/vest/QIT`) üzerinde hiçbir `checkout`, `switch`, `clean`, `stash`, `reset` veya dosya değişikliği yapılmamıştır.
  - Ana ağaçtaki **26 git status satırı** (23 untracked, 3 modified) ve 1490 M3 araştırma kanıt dosyası dokunulmadan korunmaktadır.

---

## 4. Değişiklik Yapılan Kod ve Belgeler

1. `qit_solver/scheduling.py`: `Operation.setup_family`, `SchedulingProblem` setup alanları ve metotları, fail-closed validasyon, alias ayrıştırma, CP-SAT `AddCircuit` ve setup aralıkları, `validate_scheduling_candidate` setup kontrolleri.
2. `qit_solver/intake.py`: `SCHED_FIELDS` setup alan ve alias eşlemeleri.
3. `qit_solver/adapter.py`: Adapter setup desteği ve routing kontrolleri.
4. `qit_solver/scheduling_service.py`: `scheduling_competition` setup yönlendirmesi.
5. `qit_solver/http_execution.py`: Alt-süreç worker `PYTHONPATH` ve çalışma dizini güvencesi.
6. `tests/test_p3_s4_setup_times.py`: 19 uçtan uca hedefli doğrulama testi.
7. `PROJECT_STATE.md`: P3/S4 uygulama ve test kanıtları (1332 PASS / 1 SKIP / 0 FAIL).
8. `PROJECT_STATUS.md`: P3/S4 açık taslak PR maddesi.
9. `SESSION_HANDOFF.md`: Aktif oturum devir kaydı.

---

## 5. Sıradaki Somut Adımlar ve Karar Kapıları

1. **Commit & Push:** İzole worktree içindeki değişiklikler `task/p3-s4-setup-times` dalına commit edilerek `origin`e push edilir.
2. **Draft PR Oluştur:** `gh pr create --draft` ile taslak PR açılır. Asla otomatik merge (`gh pr merge` / `--auto-merge`) çalıştırılmaz.
3. **Issue #80 Raporu:** GitHub Issue #80 altına Aşama A, Aşama B ve Aşama C sonuçlarını, test kanıtlarını ve PR linkini içeren Türkçe durum raporu iletilir.
4. **ChatGPT İncelemesi ve İnsan Operatör Onayı:** PR taslak olarak açık tutulur, ChatGPT kod incelemesine (`ACCEPT`, `REWORK`, `BLOCKED`) bırakılır ve insan operatör onayı beklenir.
