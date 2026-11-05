# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_R3_SINGLE_OPERATOR_PILOT_UAT`
- **İlgili GitHub Issue:** [Issue #97](https://github.com/itopall/QIT/issues/97) (`[P4/R3] Tek operatör kontrollü pilot UAT — gerçek kullanım kanıtı ve Issue #66 kabul kapısı`)
- **Aktif GitHub PR:** P4/R3 Taslak (Draft) PR — `task/p4-r3-single-operator-pilot-uat` dalı; **MERGE EDİLMEDİ**; ChatGPT incelemesi ve insan UAT bekler.
- **Temel Alınan Git Commit SHA:** `d32ea9520240f83f0d42c64c174acd7afc0c790a` (`origin/main` — PR #95 / P4/R1 merge). Zincir: `6919d5b` (PR #93, P4/S4) → `d32ea95` (PR #95, P4/R1).
- **İlişkili kayıtlar:**
  - [Issue #66](https://github.com/itopall/QIT/issues/66) — pilot kapısı **OPEN**, durum **`CONDITIONAL`** (G11 insan UAT `NOT_RUN`).
  - [Issue #96](https://github.com/itopall/QIT/issues/96) — OpenBLAS düşük `RLIMIT_AS` artık riski **OPEN**.
  - [Issue #25](https://github.com/itopall/QIT/issues/25) — **CLOSED** (PR #95).
- **Kapsam ve Sınırlar:** `127.0.0.1`, tek Uvicorn worker, en fazla 2 solver alt süreci, 512 MiB `RLIMIT_AS` (alt sınır 128 MiB), 30 s / 120 s. Gerçek veri, ERP, dış ağ, ücretli API, QPU yok. Kuantum avantajı iddiası **YOKTUR**.

---

## 2. P4/R3 Teslimleri

1. **Tek operatör UAT rehberi ve doldurulabilir kabul matrisi:** [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`](docs/PILOT_SINGLE_OPERATOR_UAT_TR.md) — UAT-01…17 (kurulum, fixture çözümü, dosya yükleme, hata mesajları, FEASIBLE/OPTIMAL, Gantt, CSV, What-If, karşılaştırma, hatalı giriş, 503, 504, 507, iptal, yerel erişim/redaksiyon, rollback). Her satırda `EXPECTED`, `ACTUAL`, insan durumu (`NOT_RUN`), ajan sütunu (`AUTOMATED_PASS`/`UNVERIFIED`), kanıt, tarih, git SHA. `READY / CONDITIONAL / BLOCKED` karar kuralları; güncel karar **`CONDITIONAL`**.
2. **Ajan smoke kanıtı:** [`reports/p4_r3_pilot_uat_smoke_evidence.json`](reports/p4_r3_pilot_uat_smoke_evidence.json) — gerçek uvicorn (`scripts/start_local.py`) üzerinde rehber yardımcı komutları birebir çalıştırıldı: A 260 / B 170 / C 105 / D 30.0 `OPTIMAL`; E 422; F, G 400; büyük fixture 1 s → `FEASIBLE` (≠ `PROVEN_OPTIMAL`); What-If A/CNC_02 260→630; 503 (`MAX_ACTIVE=1`), 504 (2 s), 507 (128 MiB); istemci kesmesinde worker temizliği.
3. **Yeni sentetik fixture:** `fixtures/pilot_uat/pilot_large_feasible_120x8.json` (seed 97).
4. **Doküman düzeltmeleri:** `docs/OPERATOR_UAT_GUIDE.md` — Senaryo D için `objective` parametresi zorunluluğu (verilmezse makespan 115); UAT-07 What-If'in fixture A için API ile yapılabildiği (web paneli fixture JSON'u yüklemez).
5. **Regresyon testi:** `tests/test_p4_r3_single_operator_uat.py` (5 test).

**Bilinen gözlem (kod değişikliği yapılmadı):** İstemci kesmesinde sunucu logunda `CancelledError` traceback'i görünüyor; istemciye veri gitmiyor. Rehberde operatöre not edildi.

**NOT_RUN:** İnsan UAT UAT-01…17; gerçek CP-SAT hesaplaması sırasında disconnect için otomatik regresyon testi (G3b mock worker kullanır); farklı bağımlılık sürümlerinde 128 MiB davranışı (Issue #96).

---

## 3. Sıradaki Somut Adım ve Bekleyen Onaylar

1. İnsan operatör `docs/PILOT_SINGLE_OPERATOR_UAT_TR.md` rehberini kendi bilgisayarında yürütür ve matrisi doldurur; sonucu Issue #66'ya yorum olarak ekler.
2. ChatGPT Draft PR'ı inceler. Merge yalnızca insan operatörün açık onayıyla; ajan merge etmez, Issue #66'yı kapatmaz, pilotu `READY` ilan etmez.
