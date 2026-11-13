# QIT Solver MVP — Issue #162 UAT Uzlaştırma ve Issue #66 Karar Kapısı Paketi

- **İlgili Kayıtlar:** [Issue #162](https://github.com/itopall/QIT/issues/162) (UAT uzlaştırma), [Issue #66](https://github.com/itopall/QIT/issues/66) (pilot kapısı — **OPEN**; güncel karar `READY`, eski `CONDITIONAL` tarihseldir), [Issue #158](https://github.com/itopall/QIT/issues/158) (son UAT karar paketi), [Issue #160](https://github.com/itopall/QIT/issues/160) (UAT-04 Excel/CSV aktarım hatası)
- **İncelenen PR'lar:**
  - [PR #159](https://github.com/itopall/QIT/pull/159) (`task/158-p4-r4-operator-uat`, `74cbe6f`, base `main` `d611a28` — **`main`'e merge edildi: `691c026`**)
  - [PR #161](https://github.com/itopall/QIT/pull/161) (`task/160-excel-preview-transfer`, `d74e31d`, base `main` `d611a28` — **`main`'e merge edildi: `9f1d4e6`**)
- **Taban `origin/main` SHA:** `d611a281e3a12d1d3571d24a2e48917cf44dd937`
- **Genel Pilot Durumu (13 Kasım 2026):** **`READY` (yalnız kontrollü yerel pilot)** — [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822); Issue #66 `OPEN` kalır. *(Bu belgenin yazıldığı andaki durum `CONDITIONAL` idi; tarihsel kanıt.)*

> [!IMPORTANT]
> **Güncel durum (13 Kasım 2026):** Kontrollü yerel pilot **`READY`** (insan kabul kararı: [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)); **üretim hazırlığı onaylanmadı**; Issue #66 **OPEN**. UAT-17 için 12 Kasım geçmiş rollback kanıt istisnası açıkça verilmiş, UAT-07 `HUMAN_PASS / OPERATOR_REPORTED`'dir; son main (`111ad67`) doğrulaması 1435 passed / 1 skipped / 0 failed. Bu belgedeki `CONDITIONAL` ifadeleri **tarihsel kanıttır**; güncel durum için `PROJECT_STATE.md` «Güncel Pilot Kararı».


> [!IMPORTANT]
> **Güncelleme (12 Kasım 2026, main senkronizasyonu):** PR #161 (`9f1d4e6`) ve PR #159 (`691c026`) `main`'e merge edilmiştir; bu dal güncel `origin/main` `691c026` ile birleştirilmiştir. Aşağıdaki `d611a28` referansları otomatik kanıtın üretildiği tarihsel tabanı gösterir. Issue #66 **OPEN / `CONDITIONAL`** kalır.

> **Sürüm Farkı Notu:** Kullanıcının 12 Kasım 2026 UAT oturumunda UAT-04..11 için test ettiği düzeltme **PR #161 (`d74e31d`)** üzerindedir. `origin/main` (`d611a28`) henüz PR #159 ve PR #161'i **içermemektedir**. Ekran görüntüsü, CSV veya log dosyası GitHub'a yüklenmediyse ajan tarafından varmış gibi üretilmemiştir; sohbet kaydındaki insan gözlemleri ayrı olarak **`OPERATOR_REPORTED`** etiketiyle tutulmuştur.

---

## 1. PR #159 ve PR #161 Teknik İnceleme Özeti

### PR #159 (`74cbe6f` — `task/158-p4-r4-operator-uat`)
- **Değişen Dosyalar:** `docs/PILOT_FINAL_HUMAN_UAT_CHECKLIST_TR.md`, `docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`, `reports/p4_r4_uat_gap_closure_evidence.json`, `scripts/generate_p4_r4_uat_evidence.py`.
- **Doğrulama:** `python3 -m pytest -q tests/test_p4_r3_single_operator_uat.py tests/test_http_worker_reliability.py tests/test_p4_s4_operator_gantt_whatif.py -p no:cacheprovider` → **45 passed, 1 warning in 18.70s**.
- **Kanıt Üretimi Güvenilirliği:** `scripts/generate_p4_r4_uat_evidence.py` gerçek `scripts/start_local.py` Uvicorn sunucusunu geçici portlar üzerinde izole ortam değişkenleriyle başlatıp UAT-01, 02, 03, 05_API, 06_API, 09_API, 11_API, 12 (`MAX_ACTIVE=1` → 503), 13 (`TIMEOUT_SECONDS=2` → 504), 14 (`128 MiB` CP-SAT & `quantum_local` → `200 VALID`), 15 (gerçek soket kesmesi → `0` artık worker + sonraki `200`) ve 16 (`15` yanıtta `0` traceback/`/home/` sızıntısı) adımlarını çalıştırmaktadır. `UAT-14` alt sınır (`96 MiB`) `507` kontrolü, `ExecutionConfig` en az `128 MiB` zorunluluğu nedeniyle doğrudan `qit_solver.http_worker` alt-süreciyle doğrulanmıştır (`mapped_http: 507`).

### PR #161 (`d74e31d` — `task/160-excel-preview-transfer`)
- **Değişen Dosyalar:** `qit_solver/web/app.js`, `qit_solver/web/production_import.js`, `tests/test_production_import_web.py`.
- **Doğrulama:** `node --check qit_solver/web/app.js`, `node --check qit_solver/web/production_import.js` → temiz; `python3 -m pytest -q tests/test_production_import_web.py tests/test_production_import.py tests/test_guided_web.py tests/test_web.py tests/test_p4_s4_operator_gantt_whatif.py -p no:cacheprovider` → **38 passed, 1 warning in 18.78s**.
- **`drawGrid(preserveDom = true)` Etki Analizi:**
  - `approveProduction()` (`production_import.js`): `matrixValues` temizlenip yeni içe aktarma yazıldıktan sonra `drawGrid(false)` ve `invalidateDraft()` çağrılır; eski `#matrix` DOM girişleri geri yazılmaz.
  - `chooseWorkflow()` ve `#family` change (`app.js`): `matrixValues` ve `capacityValues` sıfırlandıktan sonra `drawGrid(false)` çağrılır; iş akışı veya problem ailesi değişiminde eski DOM sızıntısı önlenir.
  - `example()` (`app.js`): Çağrı öncesi `#capacities` ve `#matrix` DOM'unu zaten temizlediği için mevcut davranış korunur.
  - `#entities`, `#targets` (`input`) ve `#drop` (`change`) (`app.js`): Varsayılan `drawGrid(true)` ile `saveGrid()` çalışmaya devam eder; kullanıcının elle girdiği hücre değerleri satır/sütun eklerken korunur.
- **Entegrasyon ve Çakışma:** Her üç PR da `origin/main` (`d611a28`) tabanına karşı tekil olarak `mergeable_state: clean` durumundadır. Ancak PR #159 (`74cbe6f`) içine `tests/test_production_import_web.py` manuel matris Playwright testi eklendiği için, PR #159 ve PR #161'in her ikisi de `tests/test_production_import_web.py` dosyasının sonuna test eklemektedir; biri merge edildikten sonra diğeri için bu test dosyasında basit bir birleştirme gerekir. PR #163 diğer iki PR ile ayrık dosyalara dokunmaktadır.

---

## 2. Birleşik UAT Durum Matrisi (`OPERATOR_REPORTED` vs `AUTOMATED_PASS`)

| No | Otomatik Kanıt (`d611a28` / `d74e31d`) | İnsan UAT Durumu (12 Kasım 2026) | Kanıt / Gözlem Notu |
| :--- | :--- | :--- | :--- |
| **UAT-01** | `AUTOMATED_PASS` (`d611a28`) | `PASS` (`2a95a30` log) | `/home/vest/qit_p4_r3_uat_evidence/uat_01_start.log` mevcut |
| **UAT-02** | `AUTOMATED_PASS` (`d611a28`, `260 OPTIMAL`) | `UNVERIFIED` (API-only) | İnsan JSON'u yok; `d611a28` otomatik kanıtı mevcut |
| **UAT-03** | `AUTOMATED_PASS` (`d611a28`, B:`170`, C:`105`, D:`30.0`) | `UNVERIFIED` (API-only) | İnsan JSON'u yok; `d611a28` otomatik kanıtı mevcut |
| **UAT-04** | `AUTOMATED_PASS` (PR #161 `d74e31d` Playwright) | `OPERATOR_REPORTED` | PR #161 `d74e31d` üzerinde `qit-production-excel.xlsx` doğru aktarıldı (A:Lazer-1=9, B:CNC-1/2=6, C:CNC-1/2=4); PNG arşivlenmedi |
| **UAT-05** | `AUTOMATED_PASS` (Web + API F/G `400`) | `OPERATOR_REPORTED` (Web) | `wrong_header` Makine CSV + geçerli İşler CSV ile satır/sütun hatası ve "Hiçbir veri aktarılmadı" görüldü; PNG arşivlenmedi |
| **UAT-06** | `AUTOMATED_PASS` (Web + API `120x8` `FEASIBLE`) | `OPERATOR_REPORTED` (Web) | `VALID`, optimal makespan=9 (A:Lazer-1 0–9, B:CNC-1 0–6, C:CNC-2 0–4); PNG arşivlenmedi |
| **UAT-07** | `AUTOMATED_PASS` (Playwright) | `PARTIAL_OPERATOR_REPORTED` | Kullanıcı `Tab` ile gezinebildi; **görünür odak vurgusu (`.gantt-block:focus` `#005fcc`) henüz insan tarafından teyit edilmedi** |
| **UAT-08** | `AUTOMATED_PASS` (Playwright + pytest) | `OPERATOR_REPORTED` | CSV LibreOffice Calc'ta açıldı, atamalar/süreler doğru; CSV dosyası GitHub'da arşivlenmedi |
| **UAT-09** | `AUTOMATED_PASS` (Web + API) | `OPERATOR_REPORTED` (Web) + `PASS` (API `uat_09_a_cnc02.json`) | CNC-1 devre dışı What-If: `VALID`, optimal makespan=10 (B:CNC-2 0–6, C:CNC-2 6–10, A:Lazer-1 0–9) |
| **UAT-10** | `AUTOMATED_PASS` (Playwright) | `PARTIAL_OPERATOR_REPORTED` | Temel senaryoya dönüşte görsel plan 9 birime döndü; **iki CSV'nin birebir `cmp` karşılaştırması henüz yapılmadı** |
| **UAT-11** | `AUTOMATED_PASS` (Web + API E `422`) | `OPERATOR_REPORTED` (Web) + `PASS` (API `uat_11_e.json`) | Negatif işlem süresi `-5` Türkçe hata mesajıyla reddedildi |
| **UAT-12** | `AUTOMATED_PASS` (`d611a28`, `503` + kurtarma) | `PASS` (`2a95a30` `uat_12_server.log`) | Sunucu logu + `d611a28` otomatik kanıtı mevcut |
| **UAT-13** | `AUTOMATED_PASS` (`d611a28`, `504` + `0` worker) | `PASS` (`2a95a30` `uat_13_server.log`) | Sunucu logu + `d611a28` otomatik kanıtı mevcut |
| **UAT-14** | `AUTOMATED_PASS` (gerçek HTTP `128 MiB -> 200 VALID`; doğrudan `http_worker` alt süreci `96 MiB` + betik eşlemesi `mapped_http: 507`) | Tarihsel `2a95a30` (`uat_14_server.log`) | PR #156 ile yeni `128 MiB -> 200 VALID` davranışı gerçek HTTP sunucusunda doğrulandı; `96 MiB -> 507` gerçek HTTP yanıtı değil `http_worker` alt süreci ve betik eşlemesidir (`ExecutionConfig >= 128 MiB`) |
| **UAT-15** | `AUTOMATED_PASS` (`d611a28`, `0` worker + `200`) | `PASS_UNREDACTED` (`uat_15_server.log`) | **Redakte edilmiş log kopyası henüz kullanıcı tarafından doğrulanmadı** |
| **UAT-16** | `AUTOMATED_PASS` (`15` yanıt, `0` sızıntı) | `HUMAN_REQUIRED` | Redakte edilmiş paylaşım logu ve `ss` kontrolü kullanıcı tarafından henüz teyit edilmedi |
| **UAT-17** | `UNVERIFIED` (yalnız izole dry-run) | `OPERATOR_REPORTED` (kaldırma tamam) | Sunucu `Ctrl+C` ile durdu, port 8000 boş, `main` temiz, `uat-160-verification` worktree kaldırıldı; PR #159 (`74cbe6f`) rehberinde `--force` kaldırılarak `git status --short` + `--force` olmadan `git worktree remove` talimatına geçildi; **kalıcı `uat_17_rollback.log` kanıt dosyası eksik** |

---

## 3. Kalan Gerçek İnsan Kanıtları (Kısa Kontrol Listesi)

Yalnızca henüz teyit edilmemiş insan adımları:

1. **UAT-07 Görünür Odak Teyidi:** Gantt çubuklarında `Tab` ile gezinirken mavi odak çerçevesinin (`.gantt-block:focus`, `2px solid #005fcc`) ekranda açıkça göründüğünü teyit edin.
2. **UAT-10 CSV Birebir `cmp` Karşılaştırması:** Temel senaryo CSV'si ile "Temel Senaryoya Dön" sonrası indirilen CSV'yi karşılaştırın (dosyalar saklanmadıysa akışı tekrarlayın):
   ```bash
   cmp <temel_schedule.csv> <temel_donus_restored.csv> && echo "AYNI"
   ```
3. **UAT-15 / UAT-16 Redakte Log Doğrulaması:** Paylaşım öncesi `uat_15_server.log` kopyasında yerel ev/worktree yollarının maskelendiğini doğrulayın:
   ```bash
   sed "s|$HOME|<REDACTED_HOME>|g" /home/vest/qit_p4_r3_uat_evidence/uat_15_server.log > ~/qit_p4_r4_human_uat/uat_15_server_redacted.log
   grep -n "/home/" ~/qit_p4_r4_human_uat/uat_15_server_redacted.log || echo "REDAKSIYON TEMIZ"
   ```
4. **UAT-17 Kanıt Dosyası Notu:** `uat-160-verification` worktree kaldırma, port 8000 boşluğu ve `main` temizliği `OPERATOR_REPORTED` olarak kaydedilmiştir; denetim arşivi için `uat_17_rollback.log` isteniyorsa kısa bir doğrulama çıktısı kaydedin.

---

## 4. `READY` Kararı İçin Teknik ve İnsan Onay Kapıları

Pilot durumu ancak aşağıdaki **tüm** kapılar insan operatör tarafından onaylandığında `CONDITIONAL` → `READY` (yalnız kontrollü yerel pilot: `127.0.0.1`, tek Uvicorn worker, `512 MiB` `RLIMIT_AS`, 30s/120s zaman sınırı) yapılabilir:

### Teknik Kapılar
1. ~~**PR #159** (`task/158-p4-r4-operator-uat`) insan onayıyla `main`'e merge edilmelidir.~~ **Tamamlandı** (`691c026`).
2. ~~**PR #161** (`task/160-excel-preview-transfer`) insan onayıyla `main`'e merge edilmelidir.~~ **Tamamlandı** (`9f1d4e6`).
3. Bu uzlaştırma **Draft PR**'ı (Issue #162) insan onayıyla `main`'e merge edilmelidir (veya Issue #66 karar kaydına referanslanmalıdır).
4. Merge sonrası `origin/main` üzerinde hedefli regresyon testlerinin (`pytest` + `start_local.py` sağlık kontrolü) temiz geçtiği doğrulanmalıdır.

### İnsan Onay Kapıları
1. Yukarıdaki Bölüm 3'teki kalan 3+1 doğrulama (UAT-07 görünür odak, UAT-10 `cmp`, UAT-15/16 redaksiyon, UAT-17 log notu) insan operatörce tamamlanmalı veya açıkça istisna verilmelidir.
2. API-only adımlar (UAT-02, 03, 12, 13, 14) için `d611a28` otomatik kanıtının ve ekran görüntüsü/CSV arşivlenmemiş `OPERATOR_REPORTED` adımların (UAT-04, 05, 06, 08, 09, 11, 17) kullanıcı tarafından kabul edildiği açıkça beyan edilmelidir.
3. İnsan operatör [Issue #66](https://github.com/itopall/QIT/issues/66) altına yazılı onay yorumu bırakıp Issue #66'yı kapatmalıdır.
