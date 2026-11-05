# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S4_OPERATOR_GANTT_WHATIF`
- **İlgili GitHub Issue:** [Issue #92](https://github.com/itopall/QIT/issues/92) (`[P4/S4] Operatör Gantt/What-If iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi`)
- **İlişkili Açık Kusur / Kapı Issue'ları:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25) (`[Hata] 128 MiB HTTP çözücü sınırında 504 timeout, kaynak hatası sözleşmesini bozuyor`) — BLOCKED / UNRESOLVED (Açık tutulmaktadır; 504 yalnızca deadline için döndürülür, bellek sınırında 500/507 fail-closed davranışı doğrulanmıştır).
  - [Issue #66](https://github.com/itopall/QIT/issues/66) (`[P2-B/GATE] Solver MVP pilot hazırlığı için salt okunur uçtan uca denetim`) — 11 kapı denetlendi; genel pilot hazırlık durumu: `CONDITIONAL`.
- **Aktif GitHub PR:** Açılacak Draft (Taslak) PR (Merge yapılmaz; ChatGPT ve insan mühendis incelemesi beklenir).
- **Temel Alınan Git Commit SHA:** `15b30fcb2b429e767d84dd3eeb54bc8c260712fc` (`origin/main` — PR #91 / P4/S3 merge noktası).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #91](https://github.com/itopall/QIT/pull/91) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları (#90)`) — `main`e squash merge edildi (`15b30fcb2b429e767d84dd3eeb54bc8c260712fc`).
- **Kapsam ve Sınırlar:**
  - Localhost `127.0.0.1`, tek Uvicorn worker, en fazla 2 solver subprocess (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`), varsayılan 30s (üst sınır 120s), kanıtlanmış varsayılan 512 MiB sanal bellek limitleri korunmuştur.
  - Gerçek müşteri/ERP verisi kullanılmamıştır. Dış ağ, ücretli API, QPU ve otomatik dispatch kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (saha UAT yapılmamış gibi sunulamaz). Pilot durumu: **`CONDITIONAL`**.

---

## 2. P4/S4 Uygulanan İşler ve Düzeltmeler Özeti

1. **Uçtan Uca Operatör Yolculuğu Haritalaması:**
   - Dosya yükleme -> şema/validasyon -> CP-SAT çözüm -> What-If düzenleme/karşılaştırma -> bağımsız doğrulanmış sonuç -> Gantt/CSV export -> hata ve geri alma adımları dosya:satır ve test kanıtlarıyla eşleştirildi ([`docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md`](docs/reports/P4_S4_OPERATOR_WORKFLOW_AND_PILOT_ACCEPTANCE.md)).
   - 7 anonim/sentetik fixture (`fixtures/manufacturing_scenarios/`) üzerinde vardiya, bakım, rota, asimetrik setup, teslim tarihleri ve negatif senaryolar (infeasible, döngü, eksik setup) doğrulandı.

2. **Gantt ve What-If Kullanılabilirlik Düzeltmeleri:**
   - **Makespan Sıfır Koruması:** `m.makespan` 0 veya boş olduğunda CSS yüzde hesaplamasında sıfıra bölme (`NaN%` / `Infinity%`) önlendi (`totalSpan = (m.makespan && m.makespan > 0) ? m.makespan : 1`).
   - **Klavye & ARIA Erişilebilirliği:** `.gantt-scroll` scroller'ına `role="region"`, `aria-label="Görsel Gantt Çizelgesi"`, `tabIndex=0`; `.gantt-block`, `.gantt-setup` ve `.gantt-maintenance` elemanlarına `role="img"`, `tabIndex=0` ve detaylı `aria-label` eklendi; focus stilleri tanımlandı.
   - **Boş Track Gösterimi:** Boş kalan makine track'i için erişilebilir `aria-label` ve görünür `.gantt-empty-track` rozeti eklendi.
   - **What-If Girdi Denetimleri:** İstemci tarafında `runScenario` içine bakım penceresi ($0 \le start < end$), pozitif süre ($> 0$), pozitif ağırlık ($> 0$) ve negatif olmayan teslim tarihi/setup denetimleri eklendi.
   - **İndirme Durumu Şeffaflığı:** `#work-status` üzerinde temel senaryo mu yoksa What-If senaryosu mu indirildiğini açıkça belirten geri bildirimler sağlandı.

3. **Kontrollü Pilot Kabul Paketi:**
   - **8 UAT Senaryo Kartı:** Tek başına operatörün sahada uygulayabileceği başlangıç koşulu, adımlar, beklenen sonuç, gerçek sonuç (`NOT_RUN`), ekran görüntüsü yeri, geri alma ve onay sahibi alanlarını içeren senaryo kartları hazırlandı ([`docs/OPERATOR_UAT_GUIDE.md`](docs/OPERATOR_UAT_GUIDE.md)).
   - **PILOT_READINESS Karar Matrisi:** G1–G10 PASS, G3b (wire-level ASGI disconnect) `NOT_RUN`, G11 (İnsan UAT) `NOT_RUN`, Issue #25 `UNRESOLVED`; genel hazırlık seviyesi `CONDITIONAL` olarak korundu.
   - **Operatör Runbook:** Kurulum, başlatma, güvenli kapatma, hata kodları, geri alma ve korunan `/home/vest/QIT` ana ağacında asla komut çalıştırmama kuralı belgelendi.

---

## 3. Doğrulanmış Test Kanıtları

- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1400 passed, 1 skipped, 2 warnings in 575.15s (9m 35s)**.
  - Toplam Test: 1401
  - PASS: 1400 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — canlı API anahtarı gerektirdiği için beklenen atlama)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **P4/S4 Yeni Test Paketi (`python3 -m pytest -q tests/test_p4_s4_operator_gantt_whatif.py`):** **7 passed in 6.42s (7/7 PASS)**.
- **Hedef Regresyon Paketi (P4/S4, P3/S5, P4/S1, CSV export, E2E):** **83 passed, 1 warning in 95.90s (83/83 PASS)**.
  - `tests/test_p4_s4_operator_gantt_whatif.py`: 7/7 PASS.
  - `tests/test_p3_s5_gantt_whatif.py`: 19/19 PASS.
  - `tests/test_p4_s1_manufacturing_scenarios.py`: 10/10 PASS.
  - `tests/test_scheduling_csv_export.py`: 15/15 PASS.
  - `tests/test_p2b_s3_scheduling_e2e.py`: 10/10 PASS.
  - `tests/test_p2b_s2_whatif_behavior_e2e.py`: 22/22 PASS.
- **Biçim ve Bütünlük:**
  - `node --check qit_solver/web/app.js`: **PASS (temiz)**.
  - `git diff --check origin/main`: **PASS (0 hata, temiz)**.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Tek İzole Worktree ve Dal:** Geliştirme `/home/vest/QIT-worktrees/task-p4-s4-operator-gantt-whatif` worktree'sinde `task/p4-s4-operator-gantt-whatif` dalında tamamlandı.
2. **Draft PR Oluştur:** Remote'a push yap ve GitHub Issue #92 ile bağlantılı tek bir Draft PR aç. **Main'e doğrudan push veya PR merge yapılmaz.**
3. **ChatGPT ve İnsan Operatör İncelemesi:** ChatGPT incelemesini ve insan mühendis UAT onayını bekle.
