# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev:** P6/S2 / P6/S2-b — Adaptive LNS (Matched) motorunun HTTP API (`/v1/solve`, `/v1/business/allocation/solve`, `/v1/capabilities`) ve Web UI entegrasyonu son düzeltmesi.
- **Taban:** `origin/main` `820296402d4d441d1ab263b16f3d7934e2e512a0` (PR #191 merge — P6/S1 denetimi sonrası).
- **Dal (Branch):** `task/p6-s2-adaptive-lns-integration` (İzole worktree: `/home/vest/QIT-worktrees/task-p6-s2-adaptive-lns-integration`).
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) — **OPEN** (Solver MVP pilot kapısı), [Issue #166](https://github.com/itopall/QIT/issues/166) — **OPEN** (P5 Hibrit Karşılaştırma ve Yöntem Seçimi).
- **Kapsam ve Kısıtlar:**
  - Yalnızca `constrained_resource_allocation` problem ailesi ($n > 4$).
  - `parallel_machine_scheduling` ve $n \le 4$ CRA problemleri için fail-closed HTTP 422 `UNSUPPORTED_CAPABILITY` (API `/v1/solve` ve `/v1/business/allocation/solve` üzerinde tutarlı güvence).
  - Web UI üzerinde teknik arayüz (`app.js`), P2-A (`business_allocation.js`) ve JSON arayüzü (`json_solve.js`) akışlarında $n \le 4$ durumunda Adaptive LNS açıkça gösterilir ve devre dışı bırakılır (`disabled=true`).
  - CP-SAT birincil/varsayılan motor olmaya devam eder; QAOA pilot dışı tutulmuştur (`NO_GO`).
  - Anti-elevation garantisi: LNS çıktıları `FEASIBLE` ve `VALIDATED_FEASIBLE_HEURISTIC` olarak işaretlenir; asla `PROVEN_OPTIMAL` üretilemez, execution proof verilmez.
  - 512 MiB `RLIMIT_AS`, 30/120s süre, en fazla 2 eşzamanlı alt-süreç ve bağımsız doğrulama sınırları korunmuştur.
  - H4.2 karar kılavuzu, `experiments/m3` ve geçmiş ham deney verilerine dokunulmamıştır. Yeni 828 koşuluk deney çalıştırılmamıştır.
- **Test Kanıtı:** Yeni deterministik testler (`tests/test_p6_s2_adaptive_lns.py`) PASS; ilgili regresyon testleri PASS; 3/3 JS dosyası sözdizimsel olarak doğrulandı.

## 2. Güncel Pilot Durumu

- **Kontrollü yerel pilot: `READY`.** **Üretim hazırlığı onaylanmadı**; çok kullanıcılı/uzak dağıtım ve kuantum avantajı iddiası yoktur.
- **UAT-17:** 12 Kasım tarihli geçmiş rollback kayıt dosyasının eksikliği için proje sahibi **açık kanıt istisnası** verdi. `uat_17_rollback.log` geçmiş rollback kanıtı değildir.
- **UAT-07:** İnsan `PASS` (`HUMAN_PASS / OPERATOR_REPORTED`) — Gantt mavi klavye odak çerçevesi görüldü.
- **Bilinen sınırlar:** yalnız `127.0.0.1`, tek worker, 512 MiB / 30 s (120 s üst sınır), en fazla 2 alt-süreç; UAT-10 CSV kanıtı ajan oturumuna ait; UAT-14 `96 MiB → 507` worker eşlemesi düzeyinde (128 MiB / Issue #25 kapsamı genişletilmedi); bazı insan oturum artefaktları yok (`OPERATOR_REPORTED`). Ayrıntı: `PROJECT_STATE.md` «Güncel Pilot Kararı».
- Eski `CONDITIONAL` kayıtları (Issue #66 2 Kasım denetimi, P4/R3, P4/R4, #158, #162 belgeleri) **tarihsel kanıttır**.

## 3. Sıradaki Somut Adım

1. İnsan operatör P6/S2 PR'ını inceler ve merge eder (ajan doğrudan main'e push yapmaz, merge etmez).
2. Issue #66 ve Issue #166 açık (**OPEN**) kalmaya devam eder; kapatılması ayrı insan işlemidir.
3. Üretim hazırlığı veya uzak ağ dağıtımı için ayrı onay ve ayrı issue gerekir.
