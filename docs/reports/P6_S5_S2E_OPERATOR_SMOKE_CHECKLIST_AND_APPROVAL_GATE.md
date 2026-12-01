# [P6/S5/S2-e] İki Koşuluk Gerçek HTTP Smoke — Operatör Ön Kontrol Listesi ve Deney Onay Kapısı

**Issue:** #205 · **Taban:** `main` `12c1d7e49b2ba28fdc2279341bcd10de5830904f` (PR #204 merge commit)  
**Referanslar:** Issue #201, #203; PR #202, #204; `docs/reports/P6_S5_S2C_TWO_RUN_HTTP_SMOKE_PLAN.md`  
**Durum:** `AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL / NO_RUN`  
**Evidence Sınıfı:** `PLAN_AND_CHECKLIST_ONLY` (Gerçek ağ kanıtı yok)

> [!IMPORTANT]
> **BU BELGE BİR ÇALIŞTIRMA İZNİ DEĞİLDİR.**
> Bu görev kapsamında gerçek HTTP isteği, Uvicorn sunucusu, CP-SAT veya Adaptive LNS çözücüsü, `/health` kontrolü, readiness solve testi, 2 koşuluk smoke veya 108 koşuluk pilot deney **KESİNLİKLE ÇALIŞTIRILMAMIŞTIR** (`NO_REAL_HTTP`, `NO_REAL_SOLVER`, `NO_UVICORN_BENCHMARK`, `NO_READINESS_TEST`, `NO_2_RUN_SMOKE`, `NO_108_RUN_PILOT`, `NO_AUTO_MERGE`).
> Gerçek 2 koşuluk HTTP smoke deneyi için **insan operatörün ayrı, bağımsız ve açık deney onayı** şarttır.
> **108 koşuluk pilot deney, bu 2 koşuluk smoke deneyinden bağımsız olup ayrı bir kapsam, kaynak bütçesi ve insan onayı gerektirir.** İki koşuluk smoke PASS olsa dahi 108 koşu izni doğurmaz.

---

## 1. Amaç ve Kapsam

Bu belge; `itopall/QIT` deposunda PR #204 ile `main` dalına birleştirilen izole iki koşuluk HTTP smoke yürütücüsünün (`scripts/run_p6_s5_s2_two_run_smoke.py`) kontrollü yerel ortamda gerçek soket üzerinden yürütülmesi öncesinde:
1. İnsan operatörün adım adım doğrulaması gereken **operatör ön kontrol listesini (pre-check list)**,
2. **Golden Problem SHA-256**, **Git HEAD SHA**, **Güvenlik Kapılarını (G0–G8)**,
3. **Kanıt Kaydı ve Yalıtım Sözleşmesini (evidence logging contract)**,
4. **Hata durumunda anında durdurma (abort/halt) kriterlerini**,
5. Gerçek deney için **ayrı insan onay şablonu ve yürütme planını**
tanımlar.

---

## 2. Sabit, Değiştirilemez Deney Parametreleri & Golden SHA

İki koşuluk smoke deneyi, en küçük deterministik eşleşmiş çift (matched pair) üzerinde yürütülür. Parametreler ve veri baytları sabittir, çalışma anında değiştirilemez:

| Parametre | Değer | Açıklama / Kısıt |
| :--- | :--- | :--- |
| **Problem Ailesi** | `constrained_resource_allocation` (CRA) | Yalnızca kısıtlı kaynak atama modeli ($n > 4$). PMS ve $n \le 4$ desteklenmez. |
| **Problem ID** | `cra_n20_balanced_inst101` | Sabit sentetik problem kimliği |
| **İş Sayısı ($n$)** | `20` | Küçük, hızlı çözülebilir ölçek ($n=20$) |
| **Zorluk Profili** | `balanced` | Dengeli kapasite/talep dağılımı |
| **Instance Seed ($S_{\text{instance}}$)** | `101` | Problem üretim tohumu |
| **Solver Seed ($S_{\text{solver}}$)** | `42` | Çözücü rassallık tohumu (bağımsız eksen) |
| **Golden Problem SHA-256** | `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` | P6/S5/S1 referans hash'i; iki istek aynı SHA ve aynı JSON baytlarını taşımak zorundadır |
| **İstek Sayısı Limiti** | **Tam olarak 2** (`MAX_REQUESTS = 2`) | Koşu 1: CP-SAT, Koşu 2: Adaptive LNS (Matched). Yeniden deneme (retry) YOK |
| **Zaman Sınırı (Solver)** | `5.0` saniye / çözücü | `time_limit = 5.0` |
| **Soket Zaman Aşımı** | `15.0` saniye | Solver süresi (5.0s) + tolerans payı (10.0s) |
| **Ağ Arayüzü** | `127.0.0.1` | Yalnızca yerel loopback; dış ağ kesinlikle yasaktır |
| **Sanal Bellek Sınırı** | `512 MiB` (`536,870,912` bayt) | Linux alt-süreç `RLIMIT_AS` fail-closed sınırı |
| **Uvicorn Worker** | `1` (tek süreç) | Çoklu worker çalıştırılmaz |

### Eşleşmiş Çift Koşu Sıralaması

1. **Koşu 1 (`cp_sat`):**
   - Çözücü: `cp_sat`
   - Amaç: Referans tam/kesin çözücü davranışı.
   - Beklenen/Kabul Edilebilir Sonuç: `OPTIMAL` (`proof_status: PROVEN_OPTIMAL`) VEYA `FEASIBLE` (`proof_status: NONE`). *Not: `FEASIBLE` sonucu bir hata değildir ancak asla optimum kanıtı sayılamaz.*
2. **Koşu 2 (`adaptive_lns_matched`):**
   - Çözücü: `adaptive_lns_matched` (`budget=50`, `mode="adaptive_k4_k6"`, `policy="high_cost_priority"`)
   - Koşul: Yalnızca Koşu 1 başarılı ise gönderilir.
   - Beklenen/Kabul Edilebilir Sonuç: `FEASIBLE` (`proof_status: NONE`) ve validator `VALID`.
   - **Anti-Elevation Kuralı:** LNS için `proof_status == "PROVEN_OPTIMAL"` dönerse derhal `ANTI_ELEVATION_VIOLATION` olarak işaretlenir ve koşu FAIL edilir.

---

## 3. Git HEAD ve Çalışma Ağacı Güvenliği

- **Kanonik Git HEAD SHA:** `12c1d7e49b2ba28fdc2279341bcd10de5830904f` (PR #204 merge commit'i).
- **Temiz Ağaç Şartı (G1 Kapısı):** Gerçek koşu öncesinde `git status --porcelain` çıktısı **tamamen boş** olmalıdır.
- **CLI Doğrulama Zorunluluğu:** `--expected-head-sha <40-hex-sha>` parametresi zorunludur. `scripts/run_p6_s5_s2_two_run_smoke.py`, `git rev-parse HEAD` çıktısı ile bu parametreyi birebir eşleştiremezse `SmokeGateError` üreterek süreci başlamadan durdurur.
- **Korunan Ağaç Kuralları:**
  - H4.2 karar belgeleri (`docs/m3/H42_*`), `experiments/m3/`, P6/S4 ve P6/S5/S1 golden raporları salt okunurdur; hiçbir koşulda değiştirilemez.
  - `/home/vest/QIT` üzerinde `git checkout`, `git switch`, `git reset`, `git clean` veya `git stash` kesinlikle çalıştırılamaz.

---

## 4. Güvenlik Kapıları (G0 – G8)

Yürütücü (`scripts/run_p6_s5_s2_two_run_smoke.py`), aşağıdaki 9 kapının tamamını denetler:

```mermaid
flowchart TD
    G0["G0: Üçlü Yetki Onayı (ENV + 2 CLI Bayrağı)"] --> G1["G1: Temiz Git Ağacı & 40-hex HEAD SHA Eşleşmesi"]
    G1 --> G2["G2: Loopback (127.0.0.1) Doğrulaması"]
    G2 --> G3["G3: Tek Worker & Worker RLIMIT_AS 512 MiB Tavanı"]
    G3 --> G4["G4: Zaman Aşımı ve Temiz Kapanış (terminate->wait->kill)"]
    G4 --> G5["G5: Problem Golden SHA-256 Eşleşmesi (db9d6844...)"]
    G5 --> RUN1["Koşu 1: CP-SAT Çözümü"]
    RUN1 --> G6{"G6 & G7: Koşu 1 Başarılı mı?"}
    G6 -- "HAYIR (Hata/Crash/Timeout)" --> HALT["G7: Koşu 2 BLOCKED_BY_PREVIOUS_FAILURE (Durdur, Pointer Yazma)"]
    G6 -- "EVET (PASS)" --> RUN2["Koşu 2: Adaptive LNS Çözümü"]
    RUN2 --> G8["G8: İstek Bütçesi Denetimi (Tam 2 İstek, Retry Yok)"]
    G8 --> SAVE["Kanıt Kaydı: manifest.json & current_smoke_manifest.json"]
```

1. **G0 (Açık İnsan Onayı Kapısı):**
   - Ortam Değişkeni: `QIT_ALLOW_REAL_SMOKE_P6_S5_S2D="I_HAVE_EXPLICIT_HUMAN_APPROVAL_FOR_2_RUN_SMOKE"`
   - CLI Bayrakları: `--authorize-smoke` VE `--confirm-smoke-run`
   - *Kural:* 108 pilot bayrakları (`QIT_ALLOW_REAL_EXPERIMENT_*`) bu kapıyı **açamaz**.
2. **G1 (Git HEAD & Ağaç Bütünlüğü):**
   - `git status --porcelain` boş olmalıdır.
   - `git rev-parse HEAD` == `--expected-head-sha` (deneyden hemen önce ölçülen 40 hex).
3. **G2 (Ağ İzolasyonu & Dinamik Port):**
   - Sunucu adresi kesinlikle `http://127.0.0.1:<dinamik-port>` olmalıdır; dış ağ yasaktır. Dinamik port `(host, 0)` ile tahsis edilir (sabit port 8000 şartı yoktur).
   - Sunucu hazırlığı (`readiness`), HTTP `/health` çağrısı yapılmadan salt TCP bağlanabilirlik testi (`socket.create_connection`) ile doğrulanır. İlk solve öncesi HTTP istek sayısı tam 0'dır.
4. **G3 (Kaynak Sınırları & Uvicorn İzolasyonu):**
   - Tek Uvicorn worker süreci; çözücü worker alt-sürecinde Linux `RLIMIT_AS = 512 MiB` fail-closed sanal bellek sınırı (`QIT_HTTP_SOLVER_MEMORY_MB=512`, `qit_solver/http_execution.py`).
   - **#205 güncellemesi (pilot modeli):** Uvicorn sürecinin kendisine `RLIMIT_AS` uygulanmaz. İlk gerçek smoke (`smoke-20261117T113929Z-fca49661`) Uvicorn'a 512 MiB uygulandığı için `SERVER_STARTUP_FAILED` ile durdu (OR-Tools import'u ~944 MiB sanal adres alanı ister, `AGENT_REPORTED`). P6/S1 (8/8) ve P6/S4 (32/32) gerçek HTTP koşuları ve kontrollü yerel pilot, Uvicorn sınırsız ve worker 512 MiB ile çalışmıştır. Worker değeri 512 MiB değilse sunucu `Popen` çağrılmadan reddedilir; miras alınan ortam değeri açıkça 512 ile ezilir. 1152 MiB adayı `BLOCKED` kalır.
   - **Kabul edilen risk:** Uvicorn sürecinin kendi sanal bellek tüketimine üst sınır yoktur; çözücü yükü worker'dadır.
5. **G4 (Zaman Aşımı ve Süreç Temizliği):**
   - Solver süresi: 5.0s, soket süresi: 15.0s, Uvicorn startup: 6.0s.
   - Sunucu kapanırken `terminate -> wait(3.0s) -> kill` garantisi uygulanır.
6. **G5 (Problem Bütünlüğü):**
   - Üretilen problem SHA-256 değeri `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` ile birebir eşleşmelidir. İki istek de aynı JSON baytlarını paylaşmalıdır.
7. **G6 (Hata Sınıflandırması & Durdurma):**
   - Bölüm 5'teki kriterlerden herhangi biri oluştuğunda fail-closed durdurma tetiklenir.
8. **G7 (Fail-Closed Zincir Kesme):**
   - Koşu 1 başarısız olursa Koşu 2 **asla gönderilmez** (`BLOCKED_BY_PREVIOUS_FAILURE`).
9. **G8 (Ölçek ve İstek Bütçesi Sınırı):**
   - Toplamda en fazla 2 istek gönderilebilir. Yeniden deneme (retry) yapılamaz. $n \ne 20$ veya PMS için istek gönderilemez. Sunucu hazırlığında HTTP `/health` çağrısı yapılmaz; ilk solve öncesi HTTP istek sayısı 0'dır; toplam HTTP istek bütçesi tam olarak 2'dir.

### 4.1 G0–G8 Güvenlik Kapıları İzlenebilirlik Tablosu

Operatörün koşu öncesinde ve sırasında her bir kapıyı denetlemesi için standart izlenebilirlik durumu (`PASS` / `BLOCKED` / `NOT_VERIFIED`):

| Kapı | Denetim Kapsamı | Doğrulama Yolu / Koşul | Başlangıç Durumu | Yürütme Öncesi Beklenen |
| :--- | :--- | :--- | :--- | :--- |
| **G0** | Açık İnsan Onayı & Ortam Değişkeni | `QIT_ALLOW_REAL_SMOKE_P6_S5_S2D` tam değer + `--authorize-smoke` + `--confirm-smoke-run` | `NOT_VERIFIED` | `PASS` (İnsan onayı girildiğinde) |
| **G1** | Temiz Git Ağacı & 40-hex HEAD SHA | `git status --porcelain` boş & anlık `git rev-parse HEAD` == `--expected-head-sha` | `NOT_VERIFIED` | `PASS` |
| **G2** | Yalnız 127.0.0.1 Dinamik Loopback | `start_isolated_smoke_uvicorn_server` dinamik port & TCP-only readiness | `NOT_VERIFIED` | `PASS` |
| **G3** | Tek Worker & Worker RLIMIT_AS 512 MiB | `validate_server_execution_guard` worker=512 MiB; `QIT_HTTP_SOLVER_MEMORY_MB=512` ile worker alt-süreçte `resource.setrlimit`; Uvicorn'a sınır uygulanmaz (#205) | `NOT_VERIFIED` | `PASS` |
| **G4** | Zaman Aşımı ve Temiz Kapanış | 5.0s solver, 15.0s soket, 6.0s startup; `terminate->wait->kill` garantisi | `NOT_VERIFIED` | `PASS` |
| **G5** | Problem Golden SHA-256 Eşleşmesi | `cra_n20_balanced_inst101` (`db9d6844...`); iki istekte aynı baytlar | `NOT_VERIFIED` | `PASS` |
| **G6** | Fail-Closed Hata Sınıflandırması | 422, 5xx, timeout, crash, memory pressure, nonfinite/negatif süre | `NOT_VERIFIED` | `PASS` |
| **G7** | Fail-Closed Zincir Kesme | Koşu 1 başarısız olursa Koşu 2 `BLOCKED_BY_PREVIOUS_FAILURE` | `NOT_VERIFIED` | `PASS` |
| **G8** | İstek Bütçesi ve Ölçek Sınırı | Tam olarak 2 POST /v1/solve; 0 GET /health; yetkisiz ek solve/health yok | `NOT_VERIFIED` | `PASS` |

*Not: Herhangi bir kapı ihlalinde durum `BLOCKED` olur; süreç hiçbir HTTP isteği göndermeden fail-closed olarak sonlanır.*

---

## 5. Hata Durumunda Durdurma (Abort / Stop) Kriterleri

Aşağıdaki durumlardan herhangi birinin gerçekleşmesi halinde yürütücü **derhal durur**, ek istek göndermez ve hata kaydını mühürler:

1. **HTTP Hataları:**
   - HTTP 422 (`UNSUPPORTED_CAPABILITY` veya şema hatası)
   - HTTP 500 (`Internal Server Error`), HTTP 502 (`Bad Gateway`), HTTP 503 (`Service Unavailable`)
   - HTTP 504 (`Gateway Timeout` / zaman aşımı)
   - HTTP 507 (`Insufficient Storage / Resource Limit` / RLIMIT_AS bellek tavanı aşımı)
2. **Soket ve Süreç Hataları:**
   - `SERVER_STARTUP_FAILED`: Uvicorn'un 6.0 saniye içinde portu dinlemeye başlayamaması.
   - `SERVER_CRASH_OR_CONNECTION_ERROR`: Alt-sürecin sessizce çökmesi, bağlantının kopması veya `ECONNREFUSED`.
   - `MEMORY_PRESSURE`: Çıkış kodu `137` (-9, SIGKILL), OOM Killer müdahalesi veya gövdede `MemoryError` ibaresi.
3. **Veri ve Şema Hataları:**
   - `MALFORMED_RESPONSE`: Uvicorn'dan dönen gövdenin geçersiz JSON olması veya beklenen şemaya uymaması.
   - `validation_status != "VALID"`: Bağımsız çözüm doğrulayıcısının çözümü geçersiz bulması.
   - Eksik, geçersiz veya sonlu olmayan maliyet (`cost` değerinin `NaN`, `Inf` veya `None` olması).
   - Eksik, sonlu olmayan (`NaN`, `Inf`) veya negatif ($< 0$) süreler: `solver_wall_seconds` ve `real_uvicorn_latency_ms` değerleri sonlu ve $\ge 0$ olmalıdır ($< 0$ veya nonfinite değerler FAIL sayılır; $\ge 0$ sonlu süreler kabul edilir).
4. **Bilimsel ve Mantıksal Tutarsızlık Hataları:**
   - `ANTI_ELEVATION_VIOLATION`: Adaptive LNS yanıtında `proof_status == "PROVEN_OPTIMAL"` dönmesi.
   - `INCONSISTENT_PROOF`: CP-SAT için `OPTIMAL` ile `NONE` dönmesi veya `FEASIBLE` ile `PROVEN_OPTIMAL` dönmesi.
   - `G5 Gate Error`: İstek problem baytlarının golden hash (`db9d6844...`) ile uyuşmaması.

---

## 6. Kanıt Kaydı ve Yalıtım Sözleşmesi

- **Rapor Dizin Yalıtımı:**
  - Bütün çıktılar `reports/smoke/p6_s5_s2d/` dizini altına yazılır.
  - 108 pilot rapor dizinine (`reports/p6_s5_s2_108/`), golden dizinlere veya kök `reports/` dizinine yazım **G0/G8 seviyesinde engellenmiştir**.
- **İmmutable Çalışma Paketi:**
  - Her koşu tekil bir `run_id` altında saklanır: `reports/smoke/p6_s5_s2d/runs/<run_id>/`
  - Paket içeriği:
    1. `p6_s5_s2d_two_run_smoke.json` (Yapılandırılmış JSON sonuç kaydı)
    2. `p6_s5_s2d_two_run_smoke.csv` (Tabular metrikler)
    3. `p6_s5_s2d_two_run_smoke.md` (Özet markdown raporu)
    4. `manifest.json` (3 dosyanın SHA-256 ve dosya boyutu özeti)
- **Atomik Pointer (`current_smoke_manifest.json`):**
  - Yalnızca her iki koşu da başarılı (`PASS`) olduğunda ve kanıt sınıfı `REAL_NETWORK_EVIDENCE` olduğunda güncellenir.
  - Güncelleme `os.replace` ile atomik olarak yapılır (yarım yazılmış dosya görünmez; crash-safe görünürlük).
  - Herhangi bir hata (`FAIL`) durumunda **pointer ASLA güncellenmez**.
- **Dayanıklılık Sınırı:**
  - Kodda `fsync` uygulanmadığı için güç kaybı (power-loss) dayanıklılığı **iddia edilmez**.
- **Ölçüm Ayrımı:**
  - `real_uvicorn_latency_ms` (HTTP loopback RTT) ile `solver_wall_seconds` (çözücü süresi) bağımsız tutulur; biri diğerinden türetilmez.
  - Bellek telemetrisi `NOT_MEASURED` olarak işaretlenir; `RLIMIT_AS 512 MiB` bir sınır olup anlık tüketim ölçümü değildir.

---

## 7. Operatör Ön Kontrol Listesi (Operator Pre-Check List)

Operatör, gerçek deneyi çalıştırmadan önce aşağıdaki kontrol adımlarını sırayla tamamlamalıdır:

```markdown
- [ ] ADIM 1: Git Ağaç Temizliği (G1)
      Komut: git status --porcelain
      Beklenen: Çıktı tamamen boş olmalı (0 satır). Değiştirilmiş veya izlenmeyen dosya bulunmamalıdır.

- [ ] ADIM 2: Gerçek Git HEAD SHA Ölçümü (G1)
      Komut: git rev-parse HEAD
      Beklenen: Deneyden hemen önce temiz ağaçta okunan 40 haneli güncel commit SHA.
      (Operatör onay formuna ve --expected-head-sha parametresine bu değer girilir; tahmin veya sabit değer kullanılmaz).

- [ ] ADIM 3: Loopback (127.0.0.1), Dinamik Port ve TCP Readiness Güvenliği (G2)
      Açıklama: Yürütücü start_isolated_smoke_uvicorn_server dinamik olarak boş bir loopback portu tahsis eder ((host, 0)).
      Sabit 8000 portu zorunluluğu YOKTUR; yürütücü host!='127.0.0.1' girişlerini fail-closed reddeder.
      Sunucu hazırlığı (readiness) HTTP /health çağrısı YAPILMADAN, yalnızca TCP bağlanabilirlik testi (socket.create_connection) ile doğrulanır.
      ÖNEMLİ KISITLAMA: TCP readiness yalnız soketin dinlediğini (port bağlanabilirliğini) gösterir;
      API /v1/solve uç noktasının mantıksal sağlığını veya çözücü yanıt verebilirliğini kanıtlamaz.
      API işlevsel sağlığı ilk gerçek solve isteğiyle sınanır; ilk solve başarısız olursa G7 uyarınca ikinci istek kesinlikle gönderilmez (fail-closed durdurma kuralı).
      Tahsis edilen dinamik portun loopback dışına çıkmadığı G2 kapısıyla fail-closed doğrulanır.
      İki POST (/v1/solve) bütçesine sessizce ek /health veya readiness solve isteği eklenemez.

- [ ] ADIM 4: Korunan Dizinlerin Bütünlüğü
      Beklenen: experiments/m3, docs/m3/H42_*, P6/S4 ve P6/S5/S1 golden dosyaları değiştirilmemiş olmalıdır.

- [ ] ADIM 5: Ağsız Mock Testlerinin Eksiksiz Doğrulanması
      Komut: python3 -m pytest tests/test_p6_s5_s2d_two_run_smoke.py tests/test_p6_s5_s2c_smoke_plan.py tests/test_p6_s5_s2e_operator_smoke_checklist.py -q
      Beklenen: Üç test dosyasındaki tüm testlerin eksiksiz PASS olması (güncel kaynakta 83 s2d + 7 s2c + 11 s2e = 101 test; 0 failed).
      Durum: Test kanıtları AGENT_REPORTED niteliğinde olup bağımsız CI doğrulaması henüz bağlanmadığı için CI_UNVERIFIED olarak izlenir.
      Tüm testler autouse mock izolasyonu altındadır, gerçek ağ/süreç açmaz.

- [ ] ADIM 6: CLI Dry-Run İncelemesi
      Komut: python3 scripts/run_p6_s5_s2_two_run_smoke.py --dry-run
      Beklenen: {"status": "PREPARED_NOT_EXECUTED...", "gates": "G0-G8", "executed": false} çıktısı.

- [ ] ADIM 7: Ek İstek Yasağı ve Readiness Bütçesi Kararı (G8)
      Kural: İki koşuluk smoke onayı yalnızca 2 POST /v1/solve isteğini kapsar.
      Sunucu hazırlığı HTTP /health çağrısı yapılmadan salt TCP bağlanabilirlik kontrolüyle sağlandığından,
      ilk solve öncesi HTTP istek sayısı tam 0'dır; toplam istek sayısı en fazla 2'dir.
      Ayrı izin ve bütçe olmadan ek /health veya readiness solve isteği gönderilemez.

- [ ] ADIM 8: 108 Koşuluk Pilot Ayrımı
      Teyit: Bu izin ve yürütücü yalnız 2 istek ile sınırlıdır. 108 koşuluk pilot matrisi bu yetkiyle başlatılamaz.
```

---

## 8. İki Koşuluk Gerçek HTTP Deneyi Uygulama ve Onay Planı

### 8.1 İnsan Deney Onay Şablonu

İnsan operatör, deneyi yetkilendirmek için GitHub Issue #205 altına veya terminal günlüğüne aşağıdaki formatta açık onay metnini girmelidir (HEAD SHA, deneyden hemen önce `git rev-parse HEAD` ile ölçülmelidir):

```text
================================================================================
QIT P6/S5/S2-e İKİ KOŞULUK GERÇEK HTTP SMOKE DENEY ONAYI
================================================================================
Operatör Adı / Kimliği: <OPERATOR_NAME>
Tarih / Zaman: <YYYY-MM-DD HH:MM:SS UTC>
Hedef Git HEAD SHA: <git rev-parse HEAD ile anlık ölçülen 40 hex SHA>
Problem ID / Golden SHA: cra_n20_balanced_inst101 / db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1
İzin Verilen İstek Bütçesi: Tam olarak 2 POST /v1/solve (1: cp_sat, 2: adaptive_lns_matched)
İzinsiz Ek İstek: YOK (Öncesinde veya aralarda ek solve / readiness solve isteği gönderilmez)
Kaynak Sınırları: 127.0.0.1, tek Uvicorn worker (dinamik loopback port), 512 MiB RLIMIT_AS, 5.0s/solver limit
Kapsam Dışı Beyanı: 108 koşuluk pilot, QAOA, üretim dağıtımı YETKİLENDİRİLMEMİŞTİR.
G0–G8 Kapı Durumu: TÜM KAPILAR PASS OLMADAN KOŞU BAŞLATILAMAZ
Onay Durumu: ACCEPTED_FOR_SINGLE_2_RUN_EXECUTION
================================================================================
```

### 8.2 Yürütme Adımları (Operatör Tarafından Elle Çalıştırılacak)

Onay metni kaydedildikten sonra operatör aşağıdaki komutları izole ortamda çalıştırır:

```bash
# 1. Ortam değişkenini tanımla
export QIT_ALLOW_REAL_SMOKE_P6_S5_S2D="I_HAVE_EXPLICIT_HUMAN_APPROVAL_FOR_2_RUN_SMOKE"

# 2. Deney anındaki güncel 40 haneli HEAD SHA'yı al
TARGET_HEAD_SHA=$(git rev-parse HEAD)

# 3. İki koşuluk gerçek HTTP smoke yürütücüsünü çalıştır
python3 scripts/run_p6_s5_s2_two_run_smoke.py \
  --authorize-smoke \
  --confirm-smoke-run \
  --expected-head-sha "${TARGET_HEAD_SHA}"

# 4. Koşu sonrasında ortam değişkenini temizle
unset QIT_ALLOW_REAL_SMOKE_P6_S5_S2D
```

### 8.3 Kanıt Paketi Doğrulama Komutu

Koşu tamamlandıktan sonra operatör, oluşturulan kanıt paketinin SHA ve boyut bütünlüğünü smoke okuyucusu ile doğrular:

```bash
python3 -c "
from scripts.run_p6_s5_s2_two_run_smoke import resolve_smoke_package
pkg = resolve_smoke_package()
print('DURUM:', pkg['pointer']['status'])
print('KANIT SINIFI:', pkg['pointer']['evidence_class'])
print('MANIFEST SHA:', pkg['pointer']['manifest_sha256'])
print('DOĞRULANAN DOSYALAR:', list(pkg['verified_files'].keys()))
"
```

---

## 9. Bilimsel Sınırlar ve Durum Beyanı

1. **Optimum İddiası Yoktur:** CP-SAT `FEASIBLE` dönerse bu bir optimum kanıtı değildir (`proof_status: NONE`). Adaptive LNS bir sezgiseldir; kanıt üretemez.
2. **QAOA ve Üretim Dağıtımı:** `NO_GO`.
3. **M3 Güvenlik Hattı:** M3/WP7 A1 `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`, M3 `BLOCKED`.
4. **İlişkili Kayıtlar:** Issue #66, #166, #195, #197, #199, #201, #203 bu aşamada kapatılmaz.
5. **Mevcut Durum:** `AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL / NO_RUN`. İnsan onayı beklenmektedir.
