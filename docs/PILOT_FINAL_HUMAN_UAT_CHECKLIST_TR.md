# QIT Solver MVP — Tek Oturumluk Son İnsan UAT Kontrol Listesi (Issue #158)

- **İlgili Kayıtlar:** [Issue #158](https://github.com/itopall/QIT/issues/158) (son UAT karar paketi), [Issue #66](https://github.com/itopall/QIT/issues/66) (pilot kapısı — **OPEN**; güncel karar `READY`, eski `CONDITIONAL` tarihseldir), [Issue #96](https://github.com/itopall/QIT/issues/96) (**CLOSED** — PR #156 `d611a28` ile CP-SAT ve `quantum_local` OpenBLAS kilitlenmesi giderildi)
- **Hedef Taban SHA:** `d611a281e3a12d1d3571d24a2e48917cf44dd937` (`origin/main`)
- **Otomatik Kanıt Paketi (`d611a28`):** [`reports/p4_r4_uat_gap_closure_evidence.json`](../reports/p4_r4_uat_gap_closure_evidence.json) *(yalnızca ajan otomasyonudur; insan gözlemi ve tarayıcı/Excel/rollback yerine geçmez)*
- **Mevcut Korunan İnsan Kanıtları (`2a95a30`):** `/home/vest/qit_p4_r3_uat_evidence` içindeki 7 dosya (`uat_01_start.log`, `uat_12_server.log`–`uat_15_server.log`, `p4_r3/uat_09_a_cnc02.json`, `p4_r3/uat_11_e.json`). **Bu dosyalar tekrar toplanmaz ve silinmez.**
- **Tahmini Süre:** **20–25 dakika** (tek oturum, tek operatör).

> [!IMPORTANT]
> **Güncel durum (13 Kasım 2026):** Kontrollü yerel pilot **`READY`** (insan kabul kararı: [Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)); **üretim hazırlığı onaylanmadı**; Issue #66 **OPEN**. UAT-17 için 12 Kasım geçmiş rollback kanıt istisnası açıkça verilmiş, UAT-07 `HUMAN_PASS / OPERATOR_REPORTED`'dir; son main (`111ad67`) doğrulaması 1435 passed / 1 skipped / 0 failed. Bu belgedeki `CONDITIONAL` ifadeleri **tarihsel kanıttır**; güncel durum için `PROJECT_STATE.md` «Güncel Pilot Kararı».


> [!NOTE]
> **TARİHSEL (13 Kasım 2026 öncesi; güncel değil):** Aşağıdaki talimat, insan kabul kararından önceki durumu yansıtır: «Bu belge ajan tarafından `READY` ilanı değildir. Pilot kapısı ([Issue #66](https://github.com/itopall/QIT/issues/66)) insan operatör bu listedeki gözlemleri doğrulayıp onay verene kadar **`CONDITIONAL`** olarak kalır.» Güncel karar yukarıdaki «Güncel durum» bloğundadır: kontrollü yerel pilot **`READY`** (Issue #66 kabul yorumu 6849523822); bu not kararı değiştirmez.

---

## 1. UAT-01..17 Güncel Birleşik Durum Matrisi

| No | Adım | Otomatik Durum (`d611a28`) | Mevcut İnsan Kanıtı (`2a95a30`) | Kalan İnsan Gereksinimi |
| :--- | :--- | :--- | :--- | :--- |
| **UAT-01** | Kurulum, `--version`, `/health`, tek `127.0.0.1` dinleme | `AUTOMATED_PASS` | `PASS` (`uat_01_start.log`; `--version`/`ss` kaydı eksikti) | **Tekrar gerekmez** (otomatik `d611a28` + insan logu mevcut; oturum başında port kontrolü yeterli) |
| **UAT-02** | Fixture A çözümü (API, `260 OPTIMAL`) | `AUTOMATED_PASS` | `UNVERIFIED` (yalnız Issue #97 beyanı, JSON yok) | **İsteğe bağlı istisna** (`d611a28` otomatik JSON kanıtı mevcut) |
| **UAT-03** | Fixture B (`170`), C (`105`), D (`min_weighted_tardiness` `30.0`) | `AUTOMATED_PASS` | `UNVERIFIED` (yalnız Issue #97 beyanı, JSON yok) | **İsteğe bağlı istisna** (`d611a28` otomatik JSON kanıtı mevcut) |
| **UAT-04** | Web: CSV şablon indir → yükle → önizle → forma aktar | `AUTOMATED_PASS` (Playwright) | `UNVERIFIED` (`uat_04_preview.png` yok) | **`HUMAN_REQUIRED`** — Tarayıcıda görsel önizleme + `uat_04_preview.png` |
| **UAT-05** | Şema/veri hataları (Web bozuk CSV + API F/G `400`) | `AUTOMATED_PASS` (Web + API) | `UNVERIFIED` (PNG/JSON yok) | **`HUMAN_REQUIRED`** (Web kısmı) — Bozuk CSV hatası + `uat_05_web_error.png` |
| **UAT-06** | CP-SAT çözümü ve `FEASIBLE ≠ PROVEN_OPTIMAL` ayrımı | `AUTOMATED_PASS` (Web + API `120x8` 1s `FEASIBLE`) | `UNVERIFIED` (PNG/JSON yok) | **`HUMAN_REQUIRED`** (Web kısmı) — Web `VALID` sonuç ekranı + `uat_06_web.png` |
| **UAT-07** | Gantt görsel düzeni, `Tab` klavye odağı ve kullanım tablosu | `AUTOMATED_PASS` (Playwright) | `UNVERIFIED` (`uat_07_gantt.png` yok) | **`HUMAN_REQUIRED`** — Görsel çakışmasızlık, `Tab` odağı, `NaN` yok + `uat_07_gantt.png` |
| **UAT-08** | CSV dışa aktarım (`UTF-8 BOM`, formül koruması, Excel/LibreOffice) | `AUTOMATED_PASS` (Playwright + pytest) | `UNVERIFIED` (`uat_08_schedule.csv` yok) | **`HUMAN_REQUIRED`** — `uat_08_schedule.csv` indirme + **Excel/LibreOffice'te elle açma** |
| **UAT-09** | What-If senaryosu (Web `CNC-2` + API `CNC_02` `260→630`) | `AUTOMATED_PASS` (Web + API) | API `PASS` (`uat_09_a_cnc02.json`); Web `UNVERIFIED` | **`HUMAN_REQUIRED`** (Web kısmı) — `CNC-2` devre dışı + `uat_09_web.png` |
| **UAT-10** | `-senaryo.csv`, "Temel Senaryoya Dön" ve bayt eşitliği | `AUTOMATED_PASS` (Playwright) | `UNVERIFIED` (PNG/CSV/`cmp` yok) | **`HUMAN_REQUIRED`** — `uat_10_restore.png`, `-senaryo.csv` ve `cmp` doğrulaması |
| **UAT-11** | Hatalı giriş reddi (Web What-If + API Fixture E `422`) | `AUTOMATED_PASS` (Web + API) | API `PASS` (`uat_11_e.json`); Web `UNVERIFIED` | **`HUMAN_REQUIRED`** (Web kısmı) — Web geçersiz girdi reddi + `uat_11_web_error.png` |
| **UAT-12** | `MAX_ACTIVE=1` eşzamanlı `503 solver_busy` ve slot iadesi | `AUTOMATED_PASS` (`d611a28`) | Sunucu logu `PASS` (`uat_12_server.log`) | **Tekrar gerekmez** (sunucu logu + `d611a28` canlı `503/200/200` kanıtı mevcut) |
| **UAT-13** | `TIMEOUT_SECONDS=2` → `504 solver_timeout` ve temizlik | `AUTOMATED_PASS` (`d611a28`) | Sunucu logu `PASS` (`uat_13_server.log`) | **Tekrar gerekmez** (sunucu logu + `d611a28` canlı `504` ve `0 worker` kanıtı mevcut) |
| **UAT-14** | **Yeni davranış (PR #156):** `128 MiB` → CP-SAT & `quantum_local` **`HTTP 200 VALID`** (gerçek HTTP sunucusu); düşük sınırda (`96 MiB` / bellek tükenmesi) **`507` eşlemesi** *(gerçek HTTP yanıtı değildir; `ExecutionConfig` en az `128 MiB` kabul ettiğinden `scripts/generate_p4_r4_uat_evidence.py` doğrudan `qit_solver.http_worker` alt sürecini `RLIMIT_AS=96 MiB` ile çalıştırıp `mapped_http: 507` olarak betik içinde eşler)* | `AUTOMATED_PASS` (`d611a28`: gerçek HTTP `128 MiB` → CP-SAT `260`, QL `21.0`; doğrudan `http_worker` `96 MiB` + betik `mapped_http: 507`) | Tarihsel `2a95a30` (`uat_14_server.log`: eski `128 MiB=507`) | **Tekrar gerekmez** (yeni davranış `d611a28`'de kanıtlandı; eski `128 MiB=507` beklentisi geçersizdir) |
| **UAT-15** | İstemci kesmesi (`disconnect`), `0` artık worker, sonraki `200` | `AUTOMATED_PASS` (`d611a28`) | Sunucu logu `PASS` (`uat_15_server.log` redaksiyonsuz) | **Yalnız redaksiyon** — Paylaşım öncesi `uat_15_server.log` kopyasında `<REDACTED>` kontrolü |
| **UAT-16** | Yalnız `127.0.0.1` dinleme ve yanıtlarda stack trace/yol yok | `AUTOMATED_PASS` (`15` yanıt, `0` sızıntı) | `UNVERIFIED` (`uat_15_server.log` yerel yol içerir) | **`HUMAN_REQUIRED`** — `ss` doğrulaması + redakte edilmiş paylaşım paketi |
| **UAT-17** | Gerçek kullanıcı çalışma alanı geri alma (rollback) ve port boşaltma | `UNVERIFIED` (yalnız izole dry-run) | `UNVERIFIED` (`uat_17_rollback.log` yok) | **`HUMAN_REQUIRED`** — Gerçek pilot kopyasını kaldırma + `uat_17_rollback.log` |

---

## 2. Riskli İşlemlerden Önce Yedek ve Ön Kontroller (~2 dk)

1. Mevcut `/home/vest/qit_p4_r3_uat_evidence` dizinine **dokunmayın**.
2. Yeni insan kanıtları için ayrı klasör açın ve ana ağaçtaki `git status` satır sayısını kaydedin:

```bash
mkdir -p ~/qit_p4_r4_human_uat
git -C /home/vest/QIT status --short | wc -l
ss -Htln "sport = :8000" | grep -q . && echo "PORT 8000 DOLU - DURUN" || echo "PORT 8000 BOS"
```

3. İzole pilot test kopyası oluşturun ve sunucuyu **tek kez** başlatın:

```bash
git -C /home/vest/QIT fetch origin
git -C /home/vest/QIT worktree add /home/vest/QIT-worktrees/pilot-final-uat origin/main
cd /home/vest/QIT-worktrees/pilot-final-uat
git rev-parse --short HEAD
python3 scripts/start_local.py
```

- **Beklenen:** Sunucu `QIT running at http://127.0.0.1:8000` yazar; SHA `d611a28` (veya güncel `origin/main`) görünür.

---

## 3. Tek Oturumluk İnsan Kontrol Listesi (~15–20 dk)

Tarayıcıda `http://127.0.0.1:8000/` adresini açın ve aşağıdaki adımları sırayla yürütün:

- [ ] **1. UAT-04 (CSV Şablonu → Önizleme):**
  - **Üretim işlerini makinelere planla** → **Excel / CSV yükle** → **Mevcut v1** seçin.
  - Makine ve iş CSV şablonlarını indirin, seçip **Dosyaları Önizle**'ye tıklayın.
  - **Beklenen:** 3 makine (`CNC-1`, `CNC-2`, `Lazer-1`) ve 3 iş (`Parça-A/B/C`) görünür; **Verileri İnceledim, Forma Aktar** etkinleşir.
  - **Kanıt:** `~/qit_p4_r4_human_uat/uat_04_preview.png`

- [ ] **2. UAT-05 Web (Bozuk CSV Başlığı):**
  - İndirilen işler CSV'sinin kopyasında `name` başlığını `nmae` yapıp önizleyin.
  - **Beklenen:** Satır/sütun belirten Türkçe hata mesajı görünür ve onay düğmesi **kapalı** kalır.
  - **Kanıt:** `~/qit_p4_r4_human_uat/uat_05_web_error.png`

- [ ] **3. UAT-06 Web & UAT-07 (Çözüm + Gantt + Klavye + Tablo):**
  - Geçerli şablonları forma aktarın (veya **Örnek Yükle**) → **Problemi Doğrula** → **Çöz**.
  - **Beklenen:** `VALID` sonuç; Gantt bloklarında çakışma yok; `Tab` tuşuyla bloklara odaklanılıp iş adı/süre okunuyor; `#gantt-utilization-table` içinde `NaN` veya `Infinity` yok.
  - **Kanıt:** `~/qit_p4_r4_human_uat/uat_06_web.png` ve `~/qit_p4_r4_human_uat/uat_07_gantt.png`

- [ ] **4. UAT-08 (CSV İndirme + Excel/LibreOffice Açma):**
  - **Çizelgeyi İndir (CSV)** ile dosyayı `~/qit_p4_r4_human_uat/uat_08_schedule.csv` olarak kaydedin.
  - Terminalde BOM ve ilk satırları doğrulayın:
    ```bash
    head -c 3 ~/qit_p4_r4_human_uat/uat_08_schedule.csv | od -An -tx1
    head -n 4 ~/qit_p4_r4_human_uat/uat_08_schedule.csv
    ```
  - **Beklenen:** İlk 3 bayt `ef bb bf`; başlık `machine_id,job_id,start_time,completion_time,duration,time_unit,status`.
  - Dosyayı **Excel veya LibreOffice Calc** ile elle açın; Türkçe karakterlerin bozulmadığını ve hiçbir hücrede formül çalışmadığını onaylayın.

- [ ] **5. UAT-09 Web & UAT-10 (What-If + `-senaryo.csv` + Temel Senaryoya Dönüş):**
  - What-If panelinde **CNC-2** → **Makineyi devre dışı bırak** → **Senaryoyu Çöz** (`uat_09_web.png`).
  - **Çizelgeyi İndir (CSV)** ile `~/qit_p4_r4_human_uat/uat_10_scenario.csv` kaydedin (indirilen ad `-senaryo.csv` ile bitmelidir).
  - **Temel Senaryoya Dön** tıklayın (`uat_10_restore.png`), CSV'yi yeniden `~/qit_p4_r4_human_uat/uat_10_restored.csv` olarak indirin ve karşılaştırın:
    ```bash
    cmp ~/qit_p4_r4_human_uat/uat_08_schedule.csv ~/qit_p4_r4_human_uat/uat_10_restored.csv && echo "AYNI"
    ```
  - **Beklenen:** `AYNI`.

- [ ] **6. UAT-11 Web (Geçersiz What-If Girdisi Reddi):**
  - What-If'te sırayla teslim tarihini **boş**, `   ` (boşluk), `-5` ve bakım penceresinde `başlangıç >= bitiş` deneyin.
  - **Beklenen:** Her biri istemcide Türkçe hata mesajıyla reddedilir; temel çözüm değişmez.
  - **Kanıt:** `~/qit_p4_r4_human_uat/uat_11_web_error.png`

---

## 4. Redaksiyon ve Gerçek Geri Alma / Rollback (UAT-16 & UAT-17, ~5 dk)

1. Paylaşılacak `uat_15_server.log` kopyasında yerel ev dizini/worktree yollarını `<REDACTED>` ile maskeleyin (orijinal `/home/vest/qit_p4_r3_uat_evidence/uat_15_server.log` dosyasına dokunmayın):

```bash
sed "s|$HOME|<REDACTED_HOME>|g" /home/vest/qit_p4_r3_uat_evidence/uat_15_server.log > ~/qit_p4_r4_human_uat/uat_15_server_redacted.log
grep -n "/home/" ~/qit_p4_r4_human_uat/uat_15_server_redacted.log || echo "REDAKSIYON TEMIZ"
```

2. Sunucuyu `Ctrl+C` ile durdurun, portu ve izole worktree temizliğini `git status --short` ile doğruladıktan sonra (`--force` kullanmadan) worktree'yi kaldırıp `uat_17_rollback.log` kaydedin (eğer `status --short` boş değilse önce commit edilmemiş/izlenmeyen dosyaları inceleyip yedekleyin veya temizleyin):

```bash
{
  echo "=== PORT ==="
  ss -ltnp | grep 8000 || echo "port bos"
  echo "=== WORKTREE TEMIZLIK DOGRULAMASI ==="
  git -C /home/vest/QIT-worktrees/pilot-final-uat status --short
  echo "=== WORKTREE REMOVE ==="
  git -C /home/vest/QIT worktree remove /home/vest/QIT-worktrees/pilot-final-uat
  echo "=== ANA AGAC STATUS SAYISI ==="
  git -C /home/vest/QIT status --short | wc -l
} | tee ~/qit_p4_r4_human_uat/uat_17_rollback.log
```

- **Beklenen:** `port bos`; `pilot-final-uat` kaldırılır; `/home/vest/QIT` `git status --short | wc -l` Adım 0'daki sayıyla bire bir aynıdır.

---

## 5. Kabul / İstisna Karar Noktaları ve `READY` Kapısı

| Karar | Koşul |
| :--- | :--- |
| **`READY` (kontrollü pilot)** | Bölüm 3 ve Bölüm 4 maddelerinin tamamı insan tarafından `PASS`, kanıt dosyaları mevcut; API-only adımlar (UAT-02, 03, 12, 13, 14) için `d611a28` otomatik kanıtı + mevcut sunucu logları insan operatörce kabul edilmiş/istisna verilmiş; Issue #66'ya insan onayı yazılmış |
| **`CONDITIONAL`** | Herhangi bir `HUMAN_REQUIRED` adımı yürütülmediyse veya yalnızca düşük etkili kozmetik bir bulgu varsa |
| **`BLOCKED`** | Çizelge doğrulama/CSV/What-If bozulursa, `FEASIBLE` sonuç `OPTIMAL` gösterilirse, `127.0.0.1` dışına dinleme olursa veya rollback ana ağacı etkilerse |

**Issue #66'yı `READY` olarak kapatmak için kalan tek insan onayı:**
1. Yukarıdaki Bölüm 3–4 kontrol listesini yürütmek ve kanıtları `~/qit_p4_r4_human_uat/` altında doğrulamak,
2. Sonucu (varsa UAT-02/03/12–14 için otomatik kanıt kabulüyle birlikte) **Issue #66'ya yorum** olarak yazmak ve Issue #66'yı kapatmak.
