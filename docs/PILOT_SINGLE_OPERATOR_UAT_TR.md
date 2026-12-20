# QIT Solver MVP — Tek Operatör Kontrollü Pilot UAT Rehberi (P4/R3–R4)

- **İlgili:** [Issue #97](https://github.com/itopall/QIT/issues/97) (rehber ve insan UAT oturumu), [Issue #143](https://github.com/itopall/QIT/issues/143) (P4/R4 kanıt matrisi ve kabul raporu), [Issue #150](https://github.com/itopall/QIT/issues/150) (P4/R4-FINAL toplu teknik doğrulama ve kapanış adayı), [Issue #158](https://github.com/itopall/QIT/issues/158) (son tek oturumluk insan kontrol listesi), [Issue #66](https://github.com/itopall/QIT/issues/66) (pilot kapısı, `CONDITIONAL`), [Issue #96](https://github.com/itopall/QIT/issues/96) (OpenBLAS artık riski — PR #156 `d611a28` ile **CLOSED**)
- **Tek oturumluk kısaltılmış son insan UAT kontrol listesi:** [`docs/PILOT_FINAL_HUMAN_UAT_CHECKLIST_TR.md`](PILOT_FINAL_HUMAN_UAT_CHECKLIST_TR.md) · **Güncel `d611a28` otomatik kanıtı:** [`reports/p4_r4_uat_gap_closure_evidence.json`](../reports/p4_r4_uat_gap_closure_evidence.json)
- **Rehberin hazırlandığı taban:** `origin/main` = `d32ea9520240f83f0d42c64c174acd7afc0c790a` (PR #95 merge) · **İnsan UAT test edilen SHA:** `2a95a30` (`2026-11-10` / `2026-11-11`) · **P4/R4-FINAL otomatik doğrulama SHA:** `3addcac` (`2026-11-11`)
- **Ajan otomatik kanıtları:** [`reports/p4_r3_pilot_uat_smoke_evidence.json`](../reports/p4_r3_pilot_uat_smoke_evidence.json) (P4/R3) ve [`reports/p4_r4_pilot_uat_automated_evidence.json`](../reports/p4_r4_pilot_uat_automated_evidence.json) (P4/R4-FINAL) *(insan UAT'den ayrıdır)*
- **P4/R4 kanıt denetimi ve kabul raporu taslağı:** [`docs/reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md`](reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md)

> [!IMPORTANT]
> **Güncel durum (13 Kasım 2026):** Kontrollü yerel pilot **`READY`** (insan kabul kararı: [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)); **üretim hazırlığı onaylanmadı**; Issue #66 **OPEN**. UAT-17 için 12 Kasım geçmiş rollback kanıt istisnası açıkça verilmiş, UAT-07 `HUMAN_PASS / OPERATOR_REPORTED`'dir; son main (`111ad67`) doğrulaması 1435 passed / 1 skipped / 0 failed. Bu belgedeki `CONDITIONAL` ifadeleri **tarihsel kanıttır**; güncel durum için `PROJECT_STATE.md` «Güncel Pilot Kararı».


> [!IMPORTANT]
> **Tarihsel durum beyanı (P4/R4 güncellemesi — Issue #143):** Issue #97'de tek operatör insan UAT oturumu SHA `2a95a30` üzerinde yürütülmüş ve sonuçları §2 matrisine aktarılmıştır. Yerel kalıcı kanıt yedek dizini salt okunur denetlenmiş ve **7 dosya** doğrulanmıştır (`uat_01_start.log`, `p4_r3/uat_09_a_cnc02.json`, `p4_r3/uat_11_e.json`, `uat_12_server.log`–`uat_15_server.log`). Kalıcı kanıt dosyası bulunmayan adımlar ve alt kontroller `UNVERIFIED` bırakılmıştır. `reports/p4_r3_pilot_uat_smoke_evidence.json` sonuçları ayrı `AUTOMATED (ajan)` sütununda tutulur ve **insan UAT yerine geçmez**. Karar **`CONDITIONAL`** olarak kalır; Issue #66 ve Issue #96 açıktır ve `READY` ilanı yapılmaz.

Durum sabitleri: `PASS` · `FAIL` · `BLOCKED` (ön koşul sağlanamadı) · `NOT_RUN` (henüz yürütülmedi) · `AUTOMATED_PASS` (yalnızca ajan otomasyonu) · `UNVERIFIED` (kanıt yok).

---

## 0. Bu Rehberde Neler Yok (Yasak / Kapsam Dışı)

- Gerçek üretim, müşteri veya kişisel veri; ERP bağlantısı veya ERP'ye otomatik yazma.
- Dış ağa açma (`0.0.0.0`, port yönlendirme, reverse proxy), çok kullanıcı, birden fazla Uvicorn worker.
- Ücretli API, LLM API anahtarı, QPU. Kuantum avantajı iddiası **yoktur**; motor klasik OR-Tools CP-SAT'tır.
- "Üretime hazır" (production `READY`) beyanı.

Toplam süre: yaklaşık **60–75 dakika**. Ek kişi gerekmez.

---

## 1. Hazırlık (≈10 dk)

### 1.1 İzole kopya ve kurulum

Projeyi kendi bilgisayarınızda **ayrı bir dizinde** açın. `/home/vest/QIT` ana ağacında `git checkout/switch/reset/clean/stash` çalıştırmayın.

```bash
git -C /home/vest/QIT fetch origin
git -C /home/vest/QIT worktree add /home/vest/QIT-worktrees/pilot-uat-run origin/main
```

```bash
cd /home/vest/QIT-worktrees/pilot-uat-run
```

```bash
python3 -m venv .venv && . .venv/bin/activate && python -m pip install -r requirements.txt
```

Kayıt için git SHA ve tarih (her adımın `Git SHA` / `Tarih` alanına bunu yazın):

```bash
git rev-parse HEAD; date -Iseconds
```

Kanıt klasörü (yalnızca **sentetik/redakte** dosyalar):

```bash
mkdir -p reports/uat_evidence/p4_r3
```

### 1.2 Yardımcı komutlar (bir kez yapıştırın)

Her yeni terminalde, proje dizininde ve `.venv` etkinken yapıştırın. `qit_body` fixture dosyasından istek gövdesi üretir; `qit_post` yanıtı dosyaya yazar ve yalnızca özet alanları basar.

```bash
qit_body() { python3 -c 'import json,sys; b={"problem": json.load(open(sys.argv[1])), "solver": "cp_sat"}; b.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}); print(json.dumps(b))' "$@"; }
qit_post() { curl -s -o "$2" -w 'HTTP %{http_code}  %{time_total}s\n' -X POST "http://127.0.0.1:${PORT:-8000}$1" -H 'Content-Type: application/json' --data-binary @-; python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); m=d.get("metadata") or {}; i=d.get("impact") or {}; e=d.get("error") or {}; print({k: v for k, v in {"validation_status": d.get("validation_status"), "objective_name": d.get("objective_name"), "objective_value": d.get("objective_value"), "solver_status": m.get("solver_status"), "proven_optimality_status": m.get("proven_optimality_status"), "optimality_gap": m.get("optimality_gap"), "impact_before": i.get("objective_before"), "impact_after": i.get("objective_after"), "impact_direction": i.get("direction"), "error_code": e.get("code"), "error_message": e.get("message")}.items() if v is not None})' "$2"; }
```

Kullanım örneği: `qit_body fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve reports/uat_evidence/p4_r3/uat_02_a.json`

**Sunucu geçişi yardımcıları (UAT-12…15 için zorunlu).** UAT-12, 13, 14 ve UAT-14 sonrası varsayılana dönüş, sunucuyu farklı bir yapılandırmayla yeniden başlatır. Eski sunucu açık kalırsa yeni sunucu `127.0.0.1:8000`'e bağlanamaz (`QIT başlatılamadı: … adresi kullanılamıyor`) ve Terminal 2'nin isteği **eski yapılandırmaya** gider (ör. UAT-14'te 507 yerine yanıltıcı 504). Bunu önlemek için:

- `qit_port_free` — port boşsa `port 8000 bos` yazar; doluysa `PORT 8000 DOLU — DURUN` yazar ve hata döner.
- `qit_server_gate <sunucu-logu> [BEKLENEN_DEGISKEN=deger ...]` — (1) logda `QIT running at http://127.0.0.1:8000` satırı olduğunu ve `QIT başlatılamadı` (port bind hatası) olmadığını, (2) portu dinleyen **tek** süreç olduğunu, (3) o sürecin `QIT_HTTP_SOLVER_*` ortam değişkenlerinin **tam olarak** beklenenle aynı olduğunu (hiç değişken verilmezse: hiçbiri tanımlı olmamalı = varsayılan), (4) `/health` → `"status":"ok"` olduğunu doğrular. Hepsi sağlanırsa `SUNUCU KAPISI OK` yazar; aksi halde `SUNUCU KAPISI FAIL — DURUN` yazar ve hata döner.

```bash
qit_port_free() {
  local p="${PORT:-8000}"
  if ss -Htln "sport = :$p" | grep -q .; then
    echo "PORT $p DOLU — DURUN: Terminal 1'de eski sunucuyu Ctrl+C ile kapatin, sonra tekrar deneyin." >&2; return 1
  fi
  echo "port $p bos"
}
qit_server_gate() {
  local log="$1" p="${PORT:-8000}" want got pid i; shift
  want=$(printf '%s\n' "$@" | grep . | sort)
  for i in $(seq 1 40); do curl -s -m 2 "http://127.0.0.1:$p/health" 2>/dev/null | grep -q '"status":"ok"' && break; sleep 0.5; done
  if [ ! -f "$log" ] || ! grep -q "QIT running at http://127.0.0.1:$p" "$log" || grep -q 'QIT başlatılamadı' "$log"; then
    echo "SUNUCU KAPISI FAIL — DURUN: $log yeni sunucunun $p portunda basladigini gostermiyor (port bind hatasi?). Istek GONDERMEYIN." >&2; return 1
  fi
  pid=$(ss -Htlnp "sport = :$p" | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u)
  if [ -z "$pid" ] || [ "$(printf '%s\n' "$pid" | wc -l)" -ne 1 ] || [ ! -r "/proc/$pid/environ" ]; then
    echo "SUNUCU KAPISI FAIL — DURUN: $p portunu dinleyen tek ve okunabilir surec yok [${pid:-yok}]. Istek GONDERMEYIN." >&2; return 1
  fi
  got=$(tr '\0' '\n' < "/proc/$pid/environ" | grep '^QIT_HTTP_SOLVER_' | sort)
  if [ "$got" != "$want" ]; then
    echo "SUNUCU KAPISI FAIL — DURUN: dinleyen sunucu (pid $pid) yapilandirmasi [${got:-varsayilan}], beklenen [${want:-varsayilan}]. Istek GONDERMEYIN." >&2; return 1
  fi
  if ! curl -s -m 3 "http://127.0.0.1:$p/health" | grep -q '"status":"ok"'; then
    echo "SUNUCU KAPISI FAIL — DURUN: /health ok degil." >&2; return 1
  fi
  echo "SUNUCU KAPISI OK: pid=$pid port=$p yapilandirma=[${want:-varsayilan}]"
}
```

Kural: UAT-12…15'teki **her istek bloğu** `qit_server_gate … && { … }` biçimindedir; kapı `FAIL` derse blok hiç istek göndermez. Bu durumda adımı `BLOCKED` işaretleyin, Terminal 1'deki hatayı log ile kaydedin ve geçişi baştan (Ctrl+C → `qit_port_free` → başlat → kapı) tekrarlayın. Kapıyı **atlamayın** ve komutu kapısız elle yazmayın.

### 1.3 Fixture envanteri (hepsi sentetik)

| Dosya | Amaç | Beklenen |
| :--- | :--- | :--- |
| `fixtures/manufacturing_scenarios/mfg_scenario_a_shift_maintenance.json` | Vardiya + bakım | `OPTIMAL`, makespan 260 |
| `fixtures/manufacturing_scenarios/mfg_scenario_b_multi_op_routing.json` | Çok operasyonlu rota | `OPTIMAL`, makespan 170 |
| `fixtures/manufacturing_scenarios/mfg_scenario_c_asymmetric_setup.json` | Asimetrik setup | `OPTIMAL`, makespan 105 |
| `fixtures/manufacturing_scenarios/mfg_scenario_d_due_dates_priority.json` | Ağırlıklı gecikme | `objective=min_weighted_tardiness` ile `OPTIMAL`, 30.0 |
| `fixtures/manufacturing_scenarios/mfg_scenario_e_infeasible_tight_horizon.json` | Çözümsüz | HTTP 422 `NO_FEASIBLE_SCHEDULE` |
| `fixtures/manufacturing_scenarios/mfg_scenario_f_invalid_precedence_cycle.json` | Döngüsel rota | HTTP 400 `INVALID_PROBLEM` (döngü düğümleri mesajda) |
| `fixtures/manufacturing_scenarios/mfg_scenario_g_invalid_setup_transition.json` | Eksik setup geçişi | HTTP 400 `INVALID_PROBLEM` |
| `fixtures/pilot_uat/pilot_large_feasible_120x8.json` | 120 iş × 8 makine (seed 97) | 1 s limitle `FEASIBLE` (optimal kanıtı yok); 503/504 adımlarında uzun çözüm |

> [!NOTE]
> Web arayüzünün **Gantt / What-If / CSV** paneli yalnızca *"Üretim işlerini makinelere planla"* akışında (örnek veya CSV/XLSX yükleme) çalışır. Yukarıdaki JSON fixture'ları (vardiya, rota, setup içerenler) bu panele yüklenemez; onları **API** ile (`qit_post`) çalıştırırsınız. Bu bir kısıttır, hata değildir.

---

## 2. Doldurulabilir UAT Kabul Matrisi

Her satırı yürüttükten sonra `ACTUAL`, `İnsan durumu`, `Kanıt`, `Tarih`, `Git SHA` alanlarını doldurun. `AUTOMATED (ajan)` sütunu yalnızca ajan otomasyonunun sonucudur; insan sütununu **değiştirmez**.

| No | Adım | EXPECTED (özet) | ACTUAL | İnsan durumu | AUTOMATED (ajan) | Kanıt (ekran görüntüsü / redakte log / CSV) | Tarih | Git SHA |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| UAT-01 | Kurulum ve başlatma | `/health` → `{"status":"ok"}`; sürüm `0.1.0`; tek süreç `127.0.0.1:8000` | Sunucu `127.0.0.1:8000` başlatıldı, `GET /health` HTTP `200`; Issue #97'de sürüm (`0.1.0`) ve tek süreç kontrolü olumlu bildirildi, Terminal 2 `--version`/`ss` çıktısı dosyaya kaydedilmedi | `PASS` (sunucu/health); `--version`/`ss` `UNVERIFIED` | `AUTOMATED_PASS` (health) | Mevcut: `uat_01_start.log`; Eksik: `--version`/`ss` çıktısı (`UNVERIFIED`) | 2026-11-10 / 2026-11-11 | `2a95a30` |
| UAT-02 | Fixture A çözümü (API) | HTTP 200, `VALID`, makespan 260, `OPTIMAL`/`PROVEN_OPTIMAL` | Issue #97'de `OPTIMAL` / makespan `260` bildirildi; `uat_01_start.log:25` `POST /v1/solve 200 OK` gösterir ancak `uat_02_a.json` kalıcı dosyası yok | `UNVERIFIED` | `AUTOMATED_PASS` | Eksik: `uat_02_a.json` yok (dolaylı: `uat_01_start.log:25` + Issue #97) | 2026-11-10 | `2a95a30` |
| UAT-03 | Fixture B, C, D (API) | B 170, C 105, D (`min_weighted_tardiness`) 30.0; hepsi `VALID`/`OPTIMAL` | Issue #97'de B `170`, C `105`, D (`min_weighted_tardiness`) `30` bildirildi; `uat_01_start.log:26-28` 3× `200 OK` gösterir ancak `uat_03_*.json` dosyaları yok | `UNVERIFIED` | `AUTOMATED_PASS` | Eksik: `uat_03_*.json` yok (dolaylı: `uat_01_start.log:26-28` + Issue #97) | 2026-11-10 | `2a95a30` |
| UAT-04 | Web: CSV şablonu indir → yükle → önizle → onayla | Önizlemede 3 makine/3 iş; "Verileri İnceledim" etkin | Issue #97'de web CSV içe aktarma/önizleme olumlu bildirildi; `uat_01_start.log:38-41` şablon `200` ve `import 200` gösterir ancak `uat_04_preview.png` yok | `UNVERIFIED` | `AUTOMATED_PASS` (API + canlı Playwright UI) | Eksik: `uat_04_preview.png` yok (dolaylı: `uat_01_start.log:38-41` + Issue #97) | 2026-11-10 | `2a95a30` |
| UAT-05 | Şema/veri hata mesajları | Bozuk başlıkta dosya+satır içeren Türkçe mesaj, onay kapalı; F/G → 400 açıklayıcı mesaj | Issue #97'de bozuk CSV ve F/G `HTTP 400` olumlu bildirildi; `uat_01_start.log:40,42-44` `import 422` ve 2× `solve 400` gösterir ancak `uat_05_*.png/json` yok | `UNVERIFIED` | `AUTOMATED_PASS` (API + canlı Playwright UI) | Eksik: `uat_05_*.png/json` yok (dolaylı: `uat_01_start.log:40,42-44` + Issue #97) | 2026-11-10 | `2a95a30` |
| UAT-06 | CP-SAT çözümü ve FEASIBLE/OPTIMAL ayrımı | Web: `VALID`; API büyük fixture 1 s → `FEASIBLE`, `PROVEN_OPTIMAL` **değil** | Issue #97'de web `OPTIMAL`/makespan `9` ve büyük fixture `1 s` limitte `FEASIBLE` bildirildi; `uat_01_start.log:46-47` `200` gösterir ancak `uat_06_*.png/json` yok | `UNVERIFIED` | `AUTOMATED_PASS` (API + canlı Playwright UI) | Eksik: `uat_06_web.png`, `uat_06_feasible.json` yok (dolaylı: `uat_01_start.log:46-47` + Issue #97) | 2026-11-10 | `2a95a30` |
| UAT-07 | Gantt ve kullanım tablosu | Çakışma yok; bloklar odaklanabilir; tablo makine başına doluluk gösterir | Issue #97'de Gantt görünümü ve klavye erişimi olumlu bildirildi; erişilebilirlik/tablo alt kontrolleri için kalıcı ekran görüntüsü yok | `UNVERIFIED` | `AUTOMATED_PASS` (canlı Playwright; görsel onay insan gerektirir) | Eksik: `uat_07_gantt.png` yok (yalnız Issue #97 beyanı) | 2026-11-10 / 2026-11-11 | `2a95a30` |
| UAT-08 | CSV dışa aktarım | UTF-8 BOM; `machine_id,job_id,start_time,completion_time,duration,time_unit,status`; formül enjeksiyonu yok | Issue #97'de CSV indirildi, beklenen sütunlar, UTF-8 BOM ve zaman tutarlılığı olumlu bildirildi; kalıcı `uat_08_schedule.csv` yok | `UNVERIFIED` | `AUTOMATED_PASS` (canlı Playwright; Excel/LibreOffice elle açma insan gerektirir) | Eksik: `uat_08_schedule.csv` yok (yalnız Issue #97 beyanı) | 2026-11-10 / 2026-11-11 | `2a95a30` |
| UAT-09 | What-If senaryosu | Web: CNC-2 devre dışı → senaryo etkisi; API A/CNC_02 → 260→630, `worsened` | API `p4_r3/uat_09_a_cnc02.json`: HTTP 200, `VALID`, `260→630`, `delta 370`, `worsened`; Issue #97'de web CNC-2 (`9→16`) bildirildi ancak `uat_09_web.png` yok | API `PASS`; Web `UNVERIFIED` | `AUTOMATED_PASS` (API + canlı Playwright UI) | Mevcut: `p4_r3/uat_09_a_cnc02.json`, `uat_01_start.log:48`; Eksik: `uat_09_web.png` (`UNVERIFIED`) | 2026-11-10 | `2a95a30` |
| UAT-10 | Karşılaştırma ve temel senaryoya dönüş | Karşılaştırma tablosu; `-senaryo.csv` adı; "Temel Senaryoya Dön" sonrası temel çözüm aynı | Issue #97'de `-senaryo.csv` adı, karşılaştırma ve temel senaryoya dönüş olumlu bildirildi; kalıcı PNG, CSV ve `cmp` çıktısı yok | `UNVERIFIED` | `AUTOMATED_PASS` (canlı Playwright; bayt-eşleşen temel CSV) | Eksik: `uat_10_restore.png`, CSV ve `cmp` çıktısı yok (yalnız Issue #97 beyanı) | 2026-11-10 | `2a95a30` |
| UAT-11 | Hatalı giriş | What-If'te boş/negatif/`start>=end` istek göndermeden reddedilir; E → 422 | API `p4_r3/uat_11_e.json`: `NO_FEASIBLE_SCHEDULE`, `Tam arama uygulanabilir çizelge bulamadı.` + `uat_01_start.log:49` (`422`); Issue #97'de 4 geçersiz web girdisi reddi bildirildi | API `PASS`; Web `UNVERIFIED` | `AUTOMATED_PASS` (API + canlı Playwright UI) | Mevcut: `p4_r3/uat_11_e.json`, `uat_01_start.log:49`; Eksik: `uat_11_*.png` (`UNVERIFIED`) | 2026-11-10 | `2a95a30` |
| UAT-12 | 503 kapasite | İkinci eşzamanlı istek HTTP 503 `solver_busy`; ilk istek 200; sonra yeni istek 200 | `uat_12_server.log`: `503` ardından `200`, `200`; Issue #97'de `MAX_ACTIVE=1`, `solver_busy` (`0,00 s`), `200 FEASIBLE` (`10,46 s`) ve `200 OPTIMAL` (`0,37 s`) bildirildi | Sunucu logu `PASS`; istemci JSON/kapı `UNVERIFIED` | `AUTOMATED_PASS` | Mevcut: `uat_12_server.log`; Eksik: `uat_12_first/second/after.json`, `qit_server_gate` (`UNVERIFIED`) | 2026-11-10 | `2a95a30` |
| UAT-13 | 504 timeout | ≈2 s'de HTTP 504 `solver_timeout`, `details.status=TIMEOUT`; çözüm gövdesi yok | `uat_13_server.log`: `504 Gateway Timeout`; Issue #97'de `TIMEOUT_SECONDS=2`, `504 solver_timeout` (`2,01 s`), `details.status=TIMEOUT`, `worker yok` bildirildi | Sunucu logu `PASS`; istemci JSON/`ps` `UNVERIFIED` | `AUTOMATED_PASS` | Mevcut: `uat_13_server.log`; Eksik: `uat_13_timeout.json`, `ps` çıktısı (`UNVERIFIED`) | 2026-11-10 | `2a95a30` |
| UAT-14 | 128 MiB düşük bellek ve 507 kaynak limiti | 128 MiB'de < 5 s içinde CP-SAT `HTTP 200 VALID` (OpenBLAS hang/504 yok; gerçek bellek aşımında deterministik `HTTP 507 solver_resource_limit`, bozuk çözüm yok) | `uat_14_server.log`: `507 Insufficient Storage`; Issue #97'de (OpenBLAS öncesi SHA `2a95a30`) `MEMORY_MB=128`, `507 solver_resource_limit` (`0,14 s`), `RESOURCE_LIMIT` bildirildi | Sunucu logu `PASS`; istemci JSON/kapı `UNVERIFIED` | `AUTOMATED_PASS` (gerçek HTTP `128 MiB -> 200 VALID` + doğrudan `qit_solver.http_worker` alt süreci `96 MiB` ile betik eşlemesi `mapped_http: 507`; gerçek HTTP yanıtı değil) | Mevcut: `uat_14_server.log`; Eksik: `uat_14_507.json`, `qit_server_gate` (`UNVERIFIED`) | 2026-11-10 | `2a95a30` |
| UAT-15 | İptal (istemci kesmesi) ve temizlik | Kesmeden sonra `qit_solver.http_worker` süreci kalmaz; sonraki istek 200 | `uat_15_server.log`: `CancelledError` ardından `200 OK`; Issue #97'de `curl rc=28`, `worker yok`, `200 OPTIMAL` (`260`) bildirildi; log yerel yol içeriyor (redaksiyonsuz) | Sunucu logu `PASS` (redaksiyon eksik); istemci JSON/`ps` `UNVERIFIED` | `AUTOMATED_PASS` (curl kesmesi) | Mevcut: `uat_15_server.log` (redaksiyonsuz); Eksik: `uat_15_after.json`, `curl`/`ps` çıktısı (`UNVERIFIED`) | 2026-11-10 | `2a95a30` |
| UAT-16 | Yerel erişim ve veri redaksiyonu | Dinleme yalnız `127.0.0.1`; hata yanıtında stack trace/yol yok | Issue #97'de yalnız `127.0.0.1:8000` ve `HTTP 400` yanıtta `Traceback`/yol olmadığı bildirildi; `uat_16_*.log` yok ve `uat_15_server.log` yerel yol içeriyor | `UNVERIFIED` | `AUTOMATED_PASS` (loopback `ss` + 16 JSON taraması + redakte kopya) | Eksik: `uat_16_*.log` (`ss`/`grep` çıktısı) yok; `uat_15_server.log` `<REDACTED>` bekliyor | 2026-11-10 | `2a95a30` |
| UAT-17 | Geri alma (rollback) | Sunucu durur, port boşalır, pilot kopya ve indirilen dosyalar kaldırılır; ana ağaç değişmez | Issue #97'de port boş, `pilot-uat-run` worktree kaldırıldı, ana ağaç `cfec2ec` boş `git status` ve 7 dosya yedeği bildirildi; `uat_17_rollback.log` yok | `UNVERIFIED` | `UNVERIFIED` (yalnız test portu temizliği; insan rollback gerekir) | Eksik: `uat_17_rollback.log` yok (yalnız Issue #97 kapanış değerlendirmesi) | 2026-11-11 | `2a95a30` |

---

## 3. Adım Adım Talimatlar

Sunucuyu **Terminal 1**'de açık bırakın; komutları **Terminal 2**'de çalıştırın (`.venv` etkin + §1.2 yardımcıları yapıştırılmış). `E=reports/uat_evidence/p4_r3` kısaltmasını kullanın:

```bash
E=reports/uat_evidence/p4_r3; F=fixtures/manufacturing_scenarios
```

### UAT-01 — Kurulum ve başlatma
Terminal 1:
```bash
python scripts/start_local.py 2>&1 | tee reports/uat_evidence/p4_r3/uat_01_start.log
```
Terminal 2:
```bash
curl -s http://127.0.0.1:8000/health; echo; python -m qit_solver --version; ss -ltnp | grep 8000
```
- **EXPECTED:** `{"status":"ok","service":"qit-solver"}`; `QIT Solver 0.1.0`; tek dinleme satırı `127.0.0.1:8000` (`0.0.0.0` **olmamalı**). Tarayıcıda `http://127.0.0.1:8000/` açılır.

### UAT-02 — Fixture A (vardiya + bakım)
```bash
qit_body $F/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve $E/uat_02_a.json
```
- **EXPECTED:** `HTTP 200`; `validation_status: VALID`, `objective_name: makespan`, `objective_value: 260`, `solver_status: OPTIMAL`, `proven_optimality_status: PROVEN_OPTIMAL`.

### UAT-03 — Fixture B, C, D
```bash
qit_body $F/mfg_scenario_b_multi_op_routing.json | qit_post /v1/solve $E/uat_03_b.json
qit_body $F/mfg_scenario_c_asymmetric_setup.json | qit_post /v1/solve $E/uat_03_c.json
qit_body $F/mfg_scenario_d_due_dates_priority.json '{"objective":"min_weighted_tardiness"}' | qit_post /v1/solve $E/uat_03_d.json
```
- **EXPECTED:** B → 170, C → 105, D → `objective_name: min_weighted_tardiness`, 30.0; hepsi `VALID` + `OPTIMAL`.
- **Dikkat:** D için `objective` verilmezse varsayılan amaç **makespan**'dır (sonuç 115); bu beklenen davranıştır, ağırlıklı gecikme testi değildir.

### UAT-04 — Web'de dosya yükleme
1. Tarayıcıda **Üretim işlerini makinelere planla** kartı → **Excel / CSV yükle** → Dosya biçimi **Mevcut v1**.
2. **Makine CSV şablonunu indir** ve **Üretim işleri CSV şablonunu indir** bağlantılarıyla iki sentetik dosyayı indirin.
3. Bu iki dosyayı *Makine CSV* ve *Üretim işleri CSV* alanlarına seçin → **Dosyaları Önizle**.
- **EXPECTED:** Önizlemede 3 makine (`CNC-1`, `CNC-2`, `Lazer-1`) ve 3 iş (`Parça-A/B/C`); **Verileri İnceledim, Forma Aktar** etkinleşir. Tıklayınca form dolar. Ekran görüntüsü: `uat_04_preview.png`.

### UAT-05 — Şema/veri hata mesajları
1. İndirdiğiniz `jobs` CSV'sinin bir kopyasında ilk satırdaki `name` başlığını `nmae` yapın; UAT-04'teki gibi önizleyin.
   - **EXPECTED:** `jobs.csv, satır 1: Başlıklar tam ve sırayla şu alanlar olmalıdır: name, processing_times, eligible_machines.` benzeri mesaj; onay düğmesi **kapalı**.
2. API negatifleri:
```bash
qit_body $F/mfg_scenario_f_invalid_precedence_cycle.json | qit_post /v1/solve $E/uat_05_f.json
qit_body $F/mfg_scenario_g_invalid_setup_transition.json | qit_post /v1/solve $E/uat_05_g.json
```
   - **EXPECTED:** ikisi de `HTTP 400`, `INVALID_PROBLEM`; F mesajı `Precedence cycle detected: OP_1 -> OP_2 -> OP_3 -> OP_1`, G mesajı eksik `FAMILY_B → FAMILY_A` geçişini adlandırır. Çözüm gövdesi yok.

### UAT-06 — CP-SAT çözümü ve FEASIBLE/OPTIMAL ayrımı
1. Web: UAT-04 formuyla (veya **Örnek Yükle**) **Problemi Doğrula** → **Çöz**. **EXPECTED:** sonuçta `VALID`; Gantt ve **Çizelgeyi İndir (CSV)** görünür. Ekran görüntüsü `uat_06_web.png`.
2. API, büyük fixture, 1 s limit:
```bash
qit_body fixtures/pilot_uat/pilot_large_feasible_120x8.json '{"cp_sat":{"time_limit":1}}' | qit_post /v1/solve $E/uat_06_feasible.json
```
   - **EXPECTED:** `HTTP 200`, `VALID`, `solver_status: FEASIBLE`, `proven_optimality_status: FEASIBLE` (≠ `PROVEN_OPTIMAL`), `optimality_gap > 0`. Sonuç geçerli bir çizelgedir ama **optimal olduğu kanıtlanmamıştır**; arayüz/rapor bunu "optimal" diye sunmamalıdır. (Çok hızlı bir makinede nadiren `OPTIMAL` dönebilir; o durumda ACTUAL'a yazın, `FAIL` saymayın.)

### UAT-07 — Gantt ve kullanım tablosu
UAT-06/1 sonucu üzerinde:
- **EXPECTED:** Her makine satırında bloklar çakışmaz; `Tab` ile bloklara odaklanılır ve iş adı/süre okunur; kullanım tablosu (`#gantt-utilization-table`) her makine için çalışma süresi ve doluluk % gösterir; `NaN`/`Infinity` görünmez. Ekran görüntüsü `uat_07_gantt.png`.

### UAT-08 — CSV dışa aktarım
**Çizelgeyi İndir (CSV)** → dosyayı `$E/uat_08_schedule.csv` olarak kaydedin:
```bash
head -c 3 $E/uat_08_schedule.csv | od -An -tx1; head -3 $E/uat_08_schedule.csv
```
- **EXPECTED:** ilk baytlar `ef bb bf` (BOM); başlık `machine_id,job_id,start_time,completion_time,duration,time_unit,status`; satırlar `machine_id`, `start_time` sırasında. Excel/LibreOffice'te açınca hiçbir hücre formül olarak çalışmaz.

### UAT-09 — What-If senaryosu
1. Web (UAT-06/1 çözülmüş haldeyken): What-If panelinde hedef **CNC-2**, **Makineyi devre dışı bırak** → **Senaryoyu Çöz**. **EXPECTED:** "Senaryo Etkisi" bölümü ve karşılaştırma tablosu; temel çözüm silinmez. Ekran görüntüsü `uat_09_web.png`.
2. API, fixture A'da CNC_02 arızası:
```bash
qit_body $F/mfg_scenario_a_shift_maintenance.json '{"operation":{"type":"machine_unavailable","machine":"CNC_02"}}' | qit_post /v1/decision/scenario $E/uat_09_a_cnc02.json
```
   - **EXPECTED:** `HTTP 200`, `impact_before: 260`, `impact_after: 630`, `impact_direction: worsened`.

### UAT-10 — Karşılaştırma ve temel senaryoya dönüş
1. Senaryo açıkken **Çizelgeyi İndir (CSV)** → dosya adı `-senaryo.csv` ile biter.
2. **Temel Senaryoya Dön** (`#restore-baseline`) → durum satırında "Temel senaryo gösteriliyor"; yeniden indirilen CSV adı `-senaryo` **içermez** ve içeriği UAT-08 dosyasıyla aynıdır:
```bash
cmp $E/uat_08_schedule.csv <yeniden-indirilen-temel.csv> && echo AYNI
```
- **EXPECTED:** `AYNI`. Ekran görüntüsü `uat_10_restore.png`.

### UAT-11 — Hatalı giriş
1. Web What-If'te sırayla: teslim tarihi alanını **boş** bırakın; `   ` (boşluk); `-5`; bakım penceresinde başlangıç ≥ bitiş. **EXPECTED:** her biri alan yanında Türkçe hata ile reddedilir, temel çözüm değişmez.
2. API çözümsüz model:
```bash
qit_body $F/mfg_scenario_e_infeasible_tight_horizon.json | qit_post /v1/solve $E/uat_11_e.json
```
   - **EXPECTED:** `HTTP 422`, `NO_FEASIBLE_SCHEDULE`, `Tam arama uygulanabilir çizelge bulamadı.`; çözüm gövdesi yok.

### UAT-12 — 503 kapasite (geçici `MAX_ACTIVE=1`)
**Sunucu geçişi (varsayılan → `MAX_ACTIVE=1`).** Bu adımda limit **gevşetilmiyor**, daraltılıyor.
1. Terminal 1'de çalışan sunucuyu `Ctrl+C` ile durdurun ve kabuk istemine dönmesini bekleyin.
2. Terminal 2'de portun boşaldığını doğrulayın; `PORT 8000 DOLU — DURUN` görürseniz 1. adımı tekrarlayın, **devam etmeyin**:
```bash
qit_port_free
```
3. Terminal 1'de yeni yapılandırmayla başlatın:
```bash
QIT_HTTP_SOLVER_MAX_ACTIVE=1 python scripts/start_local.py 2>&1 | tee reports/uat_evidence/p4_r3/uat_12_server.log
```
4. Terminal 2 (kapı geçmezse hiçbir istek gönderilmez):
```bash
qit_server_gate $E/uat_12_server.log QIT_HTTP_SOLVER_MAX_ACTIVE=1 && {
qit_body fixtures/pilot_uat/pilot_large_feasible_120x8.json '{"cp_sat":{"time_limit":10}}' > /tmp/qit_large10.json
(qit_post /v1/solve $E/uat_12_first.json < /tmp/qit_large10.json &) ; sleep 1; qit_body $F/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve $E/uat_12_second.json
}
```
~10 s bekleyin, sonra:
```bash
qit_server_gate $E/uat_12_server.log QIT_HTTP_SOLVER_MAX_ACTIVE=1 && {
qit_body $F/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve $E/uat_12_after.json
}
```
- **EXPECTED:** kapı `SUNUCU KAPISI OK … [QIT_HTTP_SOLVER_MAX_ACTIVE=1]`; ikinci istek hemen `HTTP 503`, `solver_busy`, `Çözücü kapasitesi dolu. Lütfen tekrar deneyin.`; ilk istek ~10 s'de `HTTP 200`; son istek `HTTP 200` (kapasite iade edildi). Kuyruk yoktur.

### UAT-13 — 504 timeout (geçici 2 s)
**Sunucu geçişi (`MAX_ACTIVE=1` → `TIMEOUT_SECONDS=2`).**
1. Terminal 1'de UAT-12 sunucusunu `Ctrl+C` ile durdurun.
2. Terminal 2: `PORT 8000 DOLU — DURUN` görürseniz **devam etmeyin**, 1. adımı tekrarlayın.
```bash
qit_port_free
```
3. Terminal 1:
```bash
QIT_HTTP_SOLVER_TIMEOUT_SECONDS=2 python scripts/start_local.py 2>&1 | tee reports/uat_evidence/p4_r3/uat_13_server.log
```
4. Terminal 2:
```bash
qit_server_gate $E/uat_13_server.log QIT_HTTP_SOLVER_TIMEOUT_SECONDS=2 && {
qit_post /v1/solve $E/uat_13_timeout.json < /tmp/qit_large10.json
}
```
- **EXPECTED:** kapı `SUNUCU KAPISI OK … [QIT_HTTP_SOLVER_TIMEOUT_SECONDS=2]`; ≈2 s'de `HTTP 504`, `solver_timeout`, `Çözüm için ayrılan süre doldu. Yeniden deneyin.`; çözüm gövdesi yok. Ardından `ps -eo pid,args | grep '[h]ttp_worker' || echo "worker yok"` → `worker yok`.

### UAT-14 — 128 MiB düşük bellek sınırı ve 507 kaynak limiti (izin verilen en düşük 128 MiB)
**Sunucu geçişi (`TIMEOUT_SECONDS=2` → `MEMORY_MB=128`).** UAT-13 sunucusu açık kalırsa yeni sunucu başlayamaz ve istek 2 s timeout sunucusuna gider; sonuç **yanıltıcı 504** olur. Bu yüzden:
1. Terminal 1'de UAT-13 sunucusunu `Ctrl+C` ile durdurun.
2. Terminal 2: `PORT 8000 DOLU — DURUN` görürseniz **devam etmeyin**, 1. adımı tekrarlayın.
```bash
qit_port_free
```
3. Terminal 1:
```bash
QIT_HTTP_SOLVER_MEMORY_MB=128 python scripts/start_local.py 2>&1 | tee reports/uat_evidence/p4_r3/uat_14_server.log
```
Terminal 1'de `QIT başlatılamadı: 127.0.0.1:8000 adresi kullanılamıyor` görürseniz adım `BLOCKED`'dır: 1. adıma dönün.
4. Terminal 2:
```bash
qit_server_gate $E/uat_14_server.log QIT_HTTP_SOLVER_MEMORY_MB=128 && {
qit_body $F/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve $E/uat_14_507.json
}
```
- **EXPECTED:** kapı `SUNUCU KAPISI OK … [QIT_HTTP_SOLVER_MEMORY_MB=128]`; Issue #155/#157 sonrası NumPy/OpenBLAS'sız CP-SAT ve `quantum_local` mimarisinde (`VmSize ≈ 99 MiB` / `33 MiB`) 128 MiB alt sınırında istek 5 s'den kısa sürede `HTTP 200`, `validation_status: VALID`, `objective_value: 260`, `solver_status: OPTIMAL` döner; gerçek bellek aşımında ise (veya OpenBLAS öncesi eski SHA'larda) deterministik `HTTP 507`, `solver_resource_limit`, `Çözüm bellek sınırını aştı.` (`details.status=RESOURCE_LIMIT`, bozuk çözüm gövdesi yok) döner; 504 veya askıda kalma **olmamalı**. Kapı `OK` verdikten sonra sonuç 504 veya askıda kalma ise `FAIL` yazın ve [Issue #96](https://github.com/itopall/QIT/issues/96)'ya sürüm bilgisiyle bildirin. Kapı `FAIL` ise sonuç `FAIL` değil `BLOCKED`'dır (istek gönderilmedi). 128 MiB'in altına inmeyin (yapılandırma reddeder; bu nedenle `scripts/generate_p4_r4_uat_evidence.py` içindeki `96 MiB -> 507` otomatik kanıtı gerçek HTTP yanıtı değildir, doğrudan `qit_solver.http_worker` alt süreci `RLIMIT_AS=96 MiB` ile çalıştırılıp `mapped_http: 507` betik içinde eşlenmiştir).

### UAT-15 — İptal (istemci kesmesi) ve temizlik
**Sunucu geçişi (`MEMORY_MB=128` → varsayılan).** UAT-14 testinden sonra:
1. Terminal 1'de 128 MiB sunucusunu `Ctrl+C` ile durdurun.
2. Terminal 2: `PORT 8000 DOLU — DURUN` görürseniz **devam etmeyin**, 1. adımı tekrarlayın.
```bash
qit_port_free
```
3. Terminal 1'de **varsayılan** ayarlarla (hiçbir `QIT_HTTP_SOLVER_*` değişkeni olmadan) başlatın:
```bash
python scripts/start_local.py 2>&1 | tee reports/uat_evidence/p4_r3/uat_15_server.log
```
4. Terminal 2 (kapı argümansız: varsayılan yapılandırma beklenir):
```bash
qit_server_gate $E/uat_15_server.log && {
curl -s --max-time 2 -X POST "http://127.0.0.1:${PORT:-8000}/v1/solve" -H 'Content-Type: application/json' --data-binary @/tmp/qit_large10.json; echo "curl rc=$?"
sleep 1; ps -eo pid,args | grep '[h]ttp_worker' || echo "worker yok"
qit_body $F/mfg_scenario_a_shift_maintenance.json | qit_post /v1/solve $E/uat_15_after.json
}
```
- **EXPECTED:** kapı `SUNUCU KAPISI OK … [varsayilan]`; `curl rc=28` (istemci 2 s'de kesti); `worker yok`; son istek `HTTP 200`.
- Web karşılığı: büyük bir çözüm sürerken sekmeyi kapatın, yeniden açın; arayüz normal çalışır.
- **Bilinen gözlem:** kesme anında sunucu logunda `ERROR: Exception in ASGI application … CancelledError` traceback'i görünür. Bu, iptalin sunucu tarafında işlendiğini gösterir; istemciye veri gitmez. Log dosyasını paylaşmadan önce yine de redakte edin.

### UAT-16 — Yerel erişim ve veri redaksiyonu
```bash
ss -ltnp | grep 8000
grep -l -E 'Traceback|File "/' $E/*.json || echo "yanıtlarda stack trace yok"
```
- **EXPECTED:** yalnız `127.0.0.1:8000`; `yanıtlarda stack trace yok`. Paylaşılacak log/CSV'lerde kullanıcı adı, ev dizini yolu ve makine adı gibi bilgileri `<REDACTED>` ile değiştirin.

### UAT-17 — Geri alma (rollback)
Önce kanıt klasörünü pilot kopyanın dışına alın (kopya silinince klasör de silinir):
```bash
cp -r reports/uat_evidence/p4_r3 ~/qit_p4_r3_uat_evidence
```
```bash
pkill -f 'scripts/start_local.py' ; sleep 1; ss -ltnp | grep 8000 || echo "port bos"
deactivate; cd /home/vest
git -C /home/vest/QIT-worktrees/pilot-uat-run status --short
# Çıktı boşsa (--force olmadan) kaldırın; boş değilse önce dosyaları inceleyip yedekleyin:
git -C /home/vest/QIT worktree remove /home/vest/QIT-worktrees/pilot-uat-run
git -C /home/vest/QIT status --short | wc -l
```
- **EXPECTED:** `port bos`; pilot kopyası silinir; ana ağaç satır sayısı UAT öncesiyle aynı. Tarayıcının indirme klasörüne düşen sentetik CSV'ler kanıt olarak saklanmayacaksa silinir.

---

## 4. Otomatik Kanıt ile Gerçek Kullanım Kanıtının Ayrımı

Aşağıdaki kanıtlar **test kapsamıdır**; insan operatörün gerçek kullanımını kanıtlamaz.

| Alan | Mevcut otomatik kanıt | Tür | Bu rehberdeki karşılık |
| :--- | :--- | :--- | :--- |
| Entegrasyon/HTTP fixture A–G | `tests/test_p4_s1_manufacturing_scenarios.py`, `tests/test_p4_s4_operator_gantt_whatif.py`; bu görevde gerçek uvicorn smoke ([kanıt](../reports/p4_r3_pilot_uat_smoke_evidence.json)) | `AUTOMATED_PASS` | UAT-02/03/05/11 |
| Gantt/What-If tarayıcı akışı | `tests/test_p4_s4_operator_gantt_whatif.py::test_browser_e2e_production_operator_journey` (headless Chrome) | `AUTOMATED_PASS` (önceki PR #93) | UAT-06/07/09/10 |
| CSV dışa aktarım ve formül koruması | `tests/test_scheduling_csv_export.py`, `tests/test_p2b_s3_scheduling_e2e.py` | `AUTOMATED_PASS` (önceki PR #27/#93) | UAT-08 |
| 503/504/507 sözleşmesi | `tests/test_http_worker_reliability.py`; bu görevde gerçek uvicorn smoke | `AUTOMATED_PASS` | UAT-12/13/14 |
| Sunucu geçişi fail-safe (UAT-12→13→14→15) | `tests/test_p4_r3_single_operator_uat.py` (rehber sırası + gerçek `start_local.py` port bind hatasında kapı isteği engeller); bu görevde gerçek uvicorn smoke | `AUTOMATED_PASS` | UAT-12/13/14/15 |
| G3b disconnect | gerçek uvicorn + loopback TCP kapatma, mock worker süreç ağacı ([P4/R1](reports/P4_R1_ISSUE25_ROOT_CAUSE_AND_DISCONNECT_CLOSURE.md)) **ve** gerçek CP-SAT `http_worker` (`tests/test_http_worker_reliability.py::test_live_uvicorn_tcp_disconnect_cancels_real_cpsat_worker_and_cleans_up`) | `AUTOMATED_PASS` | UAT-15 |
| Gerçek CP-SAT hesaplaması sürerken bağlantı kopması | P4/R4-FINAL otomatik regresyon testi eklendi + canlı `curl --max-time 2` doğrulaması ([kanıt](../reports/p4_r4_pilot_uat_automated_evidence.json)) | `AUTOMATED_PASS` | UAT-15 |
| Performans | [`reports/p4_s2_scale_benchmark.md`](../reports/p4_s2_scale_benchmark.md) | Benchmark | — |
| İnsan operatör UAT (G11) | [Issue #97](https://github.com/itopall/QIT/issues/97) oturumu (SHA `2a95a30`, 7 yerel kalıcı dosya) + [P4/R4 raporu](reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md) | **Kısmi / `UNVERIFIED` eksikler var** (kalıcı JSON/PNG/CSV/log eksikleri) | UAT-01…17 |

---

## 5. Pilot Kabul Kararı (READY / CONDITIONAL / BLOCKED)

Karar yalnızca **kontrollü yerel tek-operatör pilotu** içindir; üretim kararı değildir.

| Karar | Koşul |
| :--- | :--- |
| `READY` (kontrollü pilot) | UAT-01…17'nin tamamı insan tarafından `PASS`; kanıt dosyaları var; Issue #96 riski kabul edilmiş/izleniyor; ChatGPT incelemesi ve insanın açık onayı |
| `CONDITIONAL` | Herhangi bir satır `NOT_RUN` veya `UNVERIFIED`, veya yalnız düşük etkili kozmetik `FAIL` (ör. metin/hizalama) var ve geçici çözümü yazılı |
| `BLOCKED` | UAT-02, 03, 06, 11, 12, 13, 14, 15 veya 16'dan biri `FAIL`; veya yanlış/bozuk çözüm `VALID` gösterildi; veya `FEASIBLE` sonuç optimal olarak sunuldu; veya sunucu `127.0.0.1` dışına açıldı |

**Güncel karar (13 Kasım 2026): `READY` (yalnız kontrollü yerel pilot)** — [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822); UAT-17 geçmiş rollback kanıt istisnası ve UAT-07 `HUMAN_PASS` kayıtlıdır; üretim hazırlığı onaylanmadı.

**Önceki karar (tarihsel kanıt): `CONDITIONAL`** — gerekçe: Issue #97 insan UAT oturumu yürütülmüş olsa da kalıcı kanıt yedek paketinde UAT-02…08, UAT-10, UAT-16, UAT-17 ile UAT-01/09/11–15 alt kanıtları eksiktir (`UNVERIFIED`), `uat_15_server.log` orijinalinde redaksiyonsuz yol bulunur ve Issue #96 OPEN durumdadır. Ajan otomasyonu (`reports/p4_r3_pilot_uat_smoke_evidence.json` ve `reports/p4_r4_pilot_uat_automated_evidence.json`) insan kanıtı yerine geçmez. Detaylı kanıt denetimi, Issue #96 risk kabul önerisi ve Issue #66 kabul raporu taslağı için bkz. [`docs/reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md`](reports/P4_R4_PILOT_UAT_EVIDENCE_AND_CONDITIONAL_REPORT.md).

### Pilot sınırları (değiştirilmez)

| Sınır | Değer |
| :--- | :--- |
| Erişim | yalnız `127.0.0.1` (yerel) |
| Uvicorn | tek süreç, tek worker |
| Eşzamanlı çözücü alt süreci | en fazla 2 (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`), kuyruk yok → 503 |
| Bellek | alt süreç başına 512 MiB `RLIMIT_AS` (izinli alt sınır 128 MiB) |
| Süre | varsayılan 30 s, üst sınır 120 s |
| Hata kodları | 400 `INVALID_PROBLEM`, 422 `NO_FEASIBLE_SCHEDULE`/`solver_validation_failed`, 503 `solver_busy`, 504 `solver_timeout`, 507 `solver_resource_limit`; yanıtlarda stack trace yok |

### Açık artık risk — Issue #96 (PR #156 / Issue #155–#157 kök çözümü)
OpenBLAS'ın düşük `RLIMIT_AS` altında (`gotoblas_init -> blas_memory_alloc`) ENOMEM döngüsü üçüncü taraf C yapıcı kusurudur. Issue #155/#157 kapsamında hem CP-SAT (`qit_solver/_cp_sat_lite.py`, `VmSize ≈ 99 MiB`) hem de `quantum_local` (`qit_solver/quantum_execution.py` saf-Python durum-vektörü QAOA, `VmSize ≈ 33 MiB`) çalışma yollarından `numpy`/`scipy`/`pandas`/`OpenBLAS` import'u tamamen kaldırılmıştır. Bu ortamda `80, 96, 104, 128, 256, 512 MiB` × `T=1, 4` matrisinin tamamında askıda kalma (`HUNG_KILLED`) sayısı `0` olarak doğrulanmıştır; `104–512 MiB`'de CP-SAT ve `80–512 MiB`'de `quantum_local` `HTTP 200 VALID` dönerken, gerçek bellek aşımında (`80–96 MiB` CP-SAT veya bellek tükenmesi) deterministik `HTTP 507 solver_resource_limit` döner. Farklı OR-Tools/CPython sürümleri `NOT_TESTED` olarak işaretlenmiştir; pilotta varsayılan 512 MiB kullanın.

---

## 6. UAT Sonrası Ne Yapılır

1. Matrisi doldurun; kanıtları redakte edin.
2. Doldurulmuş matrisi ve kanıt listesini [Issue #66](https://github.com/itopall/QIT/issues/66)'ya yorum olarak ekleyin (gerçek veri yok).
3. `FAIL` satırları için ayrı issue açın (adım no, EXPECTED, ACTUAL, git SHA).
4. Pilot kararı yalnızca ChatGPT incelemesi + insan onayıyla güncellenir; ajan `READY` yazmaz.
