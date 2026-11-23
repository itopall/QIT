# Issue #155 — OpenBLAS Dinamik Doğrulama Güvenli Yürütme Adaptörü Tasarımı ve Tehdit Modeli (`NO_RUN`)

> **DURUM: `DOC_ONLY / NO_RUN / DESIGN_DRAFT / LIVE_RUN_NOT_AUTHORIZED / AWAITING_SEPARATE_DESIGN_REVIEW`**
>
> Bu belge **yalnızca tasarım, tehdit modeli, alternatif karşılaştırması ve fail-closed kabul matrisi taslağıdır**. Bu görevde hiçbir gerçek yürütme adaptörü kodu yazılmamış; hiçbir test, alt-süreç, worker, çözücü, HTTP sunucusu, `RLIMIT_AS`, `LD_DEBUG`, host `/proc`, `prctl`, OS sinyali, watchdog, container, VM, cgroup/systemd/D-Bus veya Stage 1A işlemi **çalıştırılmamıştır**. Bu tasarım belgesinin kabul edilmesi dahi tek başına kodlama veya 8 koşuluk canlı deney yürütme izni **değildir**.

- **Taban Commit:** `main=31d5fb7497cd0e4c206cd3390bdf9eb418ca3707` (PR #280 `MERGED`)
- **Önceki Bağımsız Kabul Girdisi:** Issue #155, Yorum `#7102723051` (`STATIC_AUDIT_PASS / GO_FOR_SEPARATE_DESIGN_REVIEW / LIVE_RUN_NOT_AUTHORIZED`)
- **Görev Referansı:** Issue #155, Yorum `#7103438014` (`DOC_ONLY / NO_RUN`); PR #281, Yorum `#7103616377` (`DESIGN_REWORK_REQUIRED` — 2 dar `DOC_ONLY` düzeltme)
- **Korunan Kayıt Durumları:** Issue #155 **OPEN**, Issue #66 **OPEN**, Issue #96 **CLOSED**
- **Korunan Sistem Statüleri:**
  - `OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED`
  - `ADAPTER_CODING_NOT_AUTHORIZED`, `LIVE_RUN_NOT_AUTHORIZED`
  - Protokol: `docs/openblas_dynamic_validation_protocol_NO_RUN.md` — `NO_RUN / PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_HUMAN_APPROVAL` *(bu görevde değiştirilmemiştir)*
  - Stage 1A: `STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / BLOCKED / NO_RETRY / NO_LIVE_GO`
  - Üretim/Pilot Sınırları: `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`; kontrollü yerel pilot `127.0.0.1:8000` ve korunan `/home/vest/QIT` ağacı dokunulmazdır.

---

## 1. Mimari Kapsam, Mevcut Sözleşmeler ve Protokol Gözlemleri

### 1.1. Sabit Deney Sözleşmesi (Değiştirilemez Sınırlar)

Gelecekte (ayrı insan onayları sonrasında) tasarlanacak güvenli yürütme adaptörü, `docs/openblas_dynamic_validation_protocol_NO_RUN.md` ve `qit_solver/openblas_mock_validation.py` içinde dondurulmuş aşağıdaki sözleşmelere birebir uymak zorundadır:

- **8 Hücreli Matris (`DYN-01`..`DYN-08`), Tekrar = 1, `NO_RETRY`:**
  - Hedef 1 (`P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT`, watchdog sert sınırı **`10.0 s`**): `python -m qit_solver.http_worker` süreç başlangıcı + modül import yüzeyi + boş/geçersiz minimal stdin ile fail-closed JSON hata çıkışı.
  - Hedef 2 (`P2_CPSAT_MINIMAL`, watchdog sert sınırı **`15.0 s`**): `http_worker.py:107-119, 147-186` kanonik zarfı (`{"kind": "solve", "solver": "cp_sat", "problem": {...}, "cp_sat": {"time_limit": 2.0}}`) ve iç `{"status": "ok", "result": {"validation_status": "VALID", ...}}` çıktısı.
  - `RLIMIT_AS` değerleri (yalnız 2 değer, yalnızca hedef çocuk süreçte): **`128 MiB`** (`134217728` bayt) ve **`512 MiB`** (`536870912` bayt).
  - Ebeveyn `OPENBLAS_NUM_THREADS` değerleri (yalnız 2 değer): **`1`** ve **`4`** (`http_worker.py:13-20` iç thread-guard davranışını doğrulamak için).
  - Zorunlu bellek arena tutarlılığı: **`MALLOC_ARENA_MAX=2`** (`http_execution.py:100` ile birebir hizalı; kanıt kaydında tam sayı `int` `2`).
  - Oturum toplam duvar saati üst sınırı: **`120.0 s`**.
- **Stage 1A Tam Ayrımı:** `systemd-run`, `systemctl`, `busctl`, D-Bus, `/sys/fs/cgroup` yazma, `smoke_systemd_adapter`, `smoke_cgroup_adapter`, host claim/ledger veya `.stage1a-ledger-v1` marker mekanizmaları **kesinlikle yeniden kullanılmaz**.
- **Üretim Kodu Dokunulmazlığı:** `qit_solver/http_worker.py`, `qit_solver/http_execution.py`, çözücü motorları ve HTTP API rotaları bu adaptör nedeniyle değiştirilmez; adaptör HTTP sunucusu başlatmaz ve `127.0.0.1:8000` portuna bağlanmaz.

### 1.2. Mevcut Belgelerde Saptanan Protokol / Tasarım Gözlemleri (`NO_RUN` Protokolüne Dokunmadan)

`docs/openblas_dynamic_validation_protocol_NO_RUN.md` dosyası bu görevde **değiştirilmemiştir**; inceleme sırasında saptanan ve gelecekteki revizyon veya adaptör uygulamasında dikkate alınması gereken 3 nokta aşağıda işaretlenmiştir:

1. **Watchdog ölümünde torun sonlandırma garantisi (`protocol:52, 64`):** Protokol `PR_SET_PDEATHSIG` ve `PR_SET_CHILD_SUBREAPER` mekanizmalarını ve PGID kaçış sınırını doğru biçimde not etmektedir; ancak bare-host ortamında ana watchdog'un kendi ölümünde (`SIGKILL`/OOM) tüm torun süreçlerin sonlandırılacağının bu üç mekanizmayla **kanıtlanamayacağı** Bölüm 2.1 ve Bölüm 4'te açıkça **`UNMITIGATED`** olarak sınıflandırılmıştır.
2. **`pidfd_open()` / `waitid(WNOWAIT)` opsiyonelliği (`protocol:57`):** Protokol reap öncesi `/proc/<pid>/stat` okumasını veya `pidfd_open()`/`waitid(WNOWAIT)` kullanımını seçenek olarak yazmıştır. Hızlı çıkan `P1` ve `128 MiB` koşularında `proc_race_gone` yanlış alarmlarını ve doğrudan çocukta PID yeniden kullanımını kapatmak için bu tasarım **`pidfd_open()` + `waitid(P_PIDFD, ..., WEXITED|WNOWAIT)`** hattını zorunlu tasarım önkoşulu olarak tanımlar (desteklenmeyen çekirdekte fail-closed `DESIGN_NOT_READY / NO_LIVE_GO`).
3. **Hazırlık belgesi kapı adlandırması (`docs/openblas_preexecution_readiness_review.md:30`):** Önceki denetim terminolojisi olan `GO_FOR_SEPARATE_APPROVAL_REVIEW` ifadesi yer almaktadır; `#7102723051` ve `#7103438014` ile sonraki aşama daraltılarak önce **`GO_FOR_SEPARATE_DESIGN_REVIEW`** (yalnız tasarım/tehdit modeli incelemesi) olarak kademelendirilmiştir.
4. **Eksik izde yasaklı kütüphane görülmesi (`openblas_mock_validation.py:763-771`):** `evaluate_ld_debug_trace_bundle()` eksik/kesik izde yasaklı kütüphane (`libscipy_openblas*`) geçse dahi fail-closed olarak `NOT_OBSERVED` döner (sahte `OBSERVED_ZERO` engellenir ve `NOT_RESOLVED` korunur). Gelecekteki gerçek adaptör, `NOT_OBSERVED` şemasını (`matched_libraries=null`, `openblas_maps_match_count=null`) bozmadan operatör tanılama notu olarak kısmi izde kütüphane eşleşmesi görüldüğünü ayrı bir tanılama alanında veya `reason_codes` içinde kaybetmeden raporlamalıdır.

---

## 2. Tehdit Modeli ve Çözüm Alternatifleri Karşılaştırması

### 2.1. T1 — Watchdog Ölümü ve `PR_SET_PDEATHSIG` Torunlara Miras Kalmaması (**Bare Host'ta `UNMITIGATED`**)

- **Tehdit:** Dış watchdog süreci `SIGKILL`, host OOM killer veya beklenmedik çökme ile aniden ölürse, ayrılmış oturumda (`start_new_session=True`) çalışan hedef worker veya onun `fork()`/`clone()` ile doğurabileceği torun (grandchild) süreçler yetim kalarak çalışmaya devam edebilir, CPU/RAM tüketebilir veya geçici dosyaları kilitleyebilir.
- **Linux Çekirdek Gerçeği:**
  - `prctl(PR_SET_PDEATHSIG, SIGKILL)` yalnızca çağrıyı yapan doğrudan çocuk süreç (`worker`) için geçerlidir; **torun süreçlere `fork()`/`clone()` üzerinden miras kalmaz** ve `dumpable=0` / yetki değişiminde çekirdek tarafından sıfırlanır.
  - `prctl(PR_SET_CHILD_SUBREAPER, 1)` yalnızca aradaki ebeveyn (`worker`) öldüğünde yetim torunları watchdog'a yeniden bağlar; **watchdog'un kendisi ölürse** subreaper da ölmüş olacağından yetim torunlar doğrudan PID 1'e (`init`/`systemd`) devredilir ve yaşamaya devam eder.
- **Çözüm Seçenekleri Karşılaştırması (Süreç Sonlandırma vs. Kaynak Yalıtımı Ayrı Değerlendirilir):**

| Seçenek | Mekanizma | Süreç Sonlandırma / Watchdog Ölümünde Torun Garantisi | RAM / CPU / Disk Kaynak Yalıtımı Garantisi | Temel Varsayımlar / Sınırlar |
| :--- | :--- | :--- | :--- | :--- |
| **Seçenek A (Bare Host)** | `start_new_session=True` + `PR_SET_PDEATHSIG(SIGKILL)` + `getppid()` yarışı + `PR_SET_CHILD_SUBREAPER` + `os.killpg` | **`UNMITIGATED`** *(watchdog `SIGKILL`/OOM yerse torunlar PID 1'e kaçar; `setsid`/`setpgid` PGID kaçışı önlenemez)* | **`PILOT_RESOURCE_ISOLATION_UNPROVEN`** *(host çekirdeği, RAM/swap, CPU ve disk doğrudan paylaşılır)* | Stage 1A gerektirmez; ancak watchdog ölümü ve host kaynak baskısı kapatılamaz. |
| **Seçenek B (Disposable Rootless Container — PID+Mount+Net NS)** | Unprivileged userns + `CLONE_NEWPID` + salt-okunur kod bind-mount + `--network=none` | **Koşullu (yaşam döngüsü kanıtına bağlı):** Yalnızca namespace PID 1 ölürse çekirdek tüm torunları `SIGKILL` eder. Watchdog PID namespace dışındayken ölürse PID 1 otomatik ölmez; arada kopuk daemon/shim olmadan doğrudan ebeveyn→PID 1 `PR_SET_PDEATHSIG(SIGKILL)` + `getppid()` + `pidfd` bağlantısı kanıtlanmazsa **`CONTAINER_LIFECYCLE_UNPROVEN / DESIGN_NOT_READY`**. | **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`** *(salt `CLONE_NEWPID + --network=none + ro mount` RAM/CPU/disk sınırı **sağlamaz**; rootless container aynı host çekirdeği, RAM ve CPU'sunu paylaşır; Stage 1A cgroup/systemd yeniden kullanımı yasakken doğrulanabilir üst sınır yoktur)* | Host çekirdeği/RAM/CPU paylaşılır; PID namespace tek başına pilotu OOM'dan **korumaz**. Hiçbir container bu görevde çalıştırılmamıştır. |
| **Seçenek C (Aynı-Host Yerel Ephemeral VM — KVM/QEMU)** | Masaüstü pilotu ile aynı fiziksel host üzerinde geçici KVM/QEMU VM | **Güçlü (hypervisor/VM yaşam döngüsüne bağlı):** Ayrı misafir çekirdeği; misafir içi tüm süreçler ve `setsid`/`setpgid` kaçışları VM sınırında kalır. Ancak hypervisor/QEMU çökmesi, donması veya yetim kalması riski vardır (**%100 kesin temizlik iddia edilmez**). | **Kısmi / Koşullu (`PILOT_IMPACT_ZERO` DEĞİLDİR):** VM aynı fiziksel host RAM, CPU ve diskini paylaşır. Host disk baskısı/OOM ve CPU çekişmesi riski kalır; doğrulanmış VM RAM/CPU/disk kotası ve host rezervi olmadan **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`**. | KVM/QEMU erişimi, sabit RAM/disk kotası, host bellek rezervi ve deterministik QEMU sonlandırma doğrulaması önkoşuldur. |
| **Seçenek D (Ayrı Fiziksel / Uzak Linux Test Makinesi)** | Masaüstü pilotu (`127.0.0.1:8000`, `/home/vest/QIT`) ile fiziksel donanımı paylaşmayan ayrı Linux makinesi (veya ayrı donanımda uzak VM) | **Pilot açısından en güçlü ayrım:** Masaüstü pilot hostunda hiçbir deney süreci doğmaz. | **Pilot hostu ile paylaşımsız (en güçlü pilot ayrımı):** Masaüstü pilot hostunun RAM/CPU/disk kaynakları deney tarafından tüketilmez. *(Not: Uzak test makinesinin kendi iç temizliği yine fail-closed izlenir.)* | Masaüstü pilotu ile paylaşılan ağ/dosya sistemi olmaması ve Python/glibc/OR-Tools/SciPy-OpenBLAS sürüm eşliğinin doğrulanması önkoşuldur (doğrulanmazsa **`ENV_PARITY_UNPROVEN / DESIGN_NOT_READY`**). |

- **Seçenek B (Container) Yaşam Döngüsü ve Kaynak Yalıtımı Ayrımı (Zorunlu Tasarım Netleştirmesi):**
  1. **PID 1 Rolü:** Hedef `python -m qit_solver.http_worker` süreci doğrudan namespace PID 1 **yapılmaz** (Linux'ta PID 1 özel sinyal yoksayma semantiğine sahiptir ve `RLIMIT_AS` altında ölmesi/çökmesi gözetimi bozar). Namespace içinde **PID 1**, yalnızca minimal, tek-koşuluk, sinyal-iletici ve çocuk-toplayıcı bir gözetmen (`init-shim`) olur; hedef worker PID 1'in doğrudan çocuğu olarak başlatılır (`RLIMIT_AS` yalnızca worker'da kurulur).
  2. **Watchdog ↔ PID 1 Bağlantısı ve Watchdog Ölüm Senaryosu:**
     - Watchdog süreci PID namespace dışında çalışır. Watchdog `SIGKILL`/OOM ile ölürse, namespace içindeki PID 1 çekirdek tarafından **kendiliğinden öldürülmez**.
     - Watchdog ölümü anında PID 1'in çekirdek düzeyinde sonlanması için: (i) arada kopuk bir daemon (`dockerd`) veya bağımsız ara shim (`conmon`/`containerd-shim`) **bulunmamalı**, PID 1 doğrudan watchdog'un çocuğu olarak (`unshare`/`clone(CLONE_NEWPID | ...)`) başlatılmalıdır; (ii) PID 1 kendi içinde `exec` öncesi `prctl(PR_SET_PDEATHSIG, SIGKILL)` + `getppid() != watchdog_pid` yarış kontrolünü kurmalıdır (bu sayede watchdog ölünce çekirdek PID 1'e `SIGKILL` gönderir, PID 1'in ölümü de çekirdek tarafından namespace içindeki tüm torunların `SIGKILL` ile zorla sonlandırılmasını tetikler); (iii) watchdog, PID 1 üzerinde `pidfd_open()` tutar.
     - Bu doğrudan çekirdek ölüm zinciri (daemon/shim olmadan `watchdog → PDEATHSIG(SIGKILL) → namespace PID 1 → çekirdek tüm torunlara SIGKILL`) ve fail-closed yaşam döngüsü (başlatma hatası, `PDEATHSIG` doğrulanamaması, PID 1'in reap edilememesi → `UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN / NO_RETRY`) doğrulanmadıkça Seçenek B **`CONTAINER_LIFECYCLE_UNPROVEN / DESIGN_NOT_READY`** sayılır.
  3. **Kaynak Yalıtımı (RAM / CPU / Disk) Sınırı:**
     - Salt `CLONE_NEWPID + --network=none + ro mount` konfigürasyonu **yalnızca süreç/ağ/dosya-sistemi görünürlüğünü sınırlar; RAM, CPU veya disk I/O üst sınırı koymaz**.
     - Rootless container aynı host çekirdeğini, aynı host RAM/swap havuzunu ve aynı host CPU zamanlayıcısını kullanır. Bu nedenle bir container'ın **yalnız PID namespace'e dayanarak masaüstü pilotunu (`127.0.0.1:8000`) host OOM'undan veya CPU çekişmesinden koruduğu kesinlikle iddia edilemez**.
     - Stage 1A cgroup/systemd yeniden kullanımı yasak olduğundan (T4), container için Stage 1A'dan bağımsız ve doğrulanabilir CPU/RAM/disk üst sınırları tanımlanıp kanıtlanmadıkça Seçenek B'nin kaynak yalıtımı **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`** olarak kalır.
- **Tercih Gerekçesi:** Gerçek bir bare-host adaptöründe Seçenek A (`PR_SET_PDEATHSIG` + `getppid()` + `PR_SET_CHILD_SUBREAPER`) temel savunma katmanıdır ancak **yeterli değildir** (`UNMITIGATED`). Pilot güvenliği açısından **en güçlü ayrım Seçenek D (ayrı fiziksel / uzak Linux test makinesi)** olup ortam eşliği doğrulaması gerektirir. Tek makinede kalınacaksa, hem Seçenek B (rootless container) hem Seçenek C (aynı-host KVM/QEMU VM) kendi doğrulanmamış önkoşulları (container yaşam döngüsü + Stage 1A-dışı kaynak tavanı; VM RAM/CPU/disk kotası + host rezervi + hypervisor yaşam döngüsü) kanıtlanmadıkça **`DESIGN_NOT_READY`** kapısında tutulur (Bölüm 3 ve Bölüm 4). Hiçbir container veya VM bu görevde çalıştırılmamıştır (`NO_RUN`).

---

### 2.2. T2 — `pidfd` ve Reap Öncesi `/proc` Yarışları (PID Reuse & Hızlı Çıkış)

- **Tehdit:**
  1. **PID Yeniden Kullanımı (PID Reuse):** Hedef süreç erken çıkıp reap edildikten sonra çekirdek aynı PID'i masaüstü pilotuna veya başka bir sisteme ait ilgisiz bir sürece atayabilir; salt PID'e sinyal göndermek yanlış süreci öldürme riski taşır.
  2. **Hızlı Çıkış / Reap Yarışı (`proc_race_gone`):** `P1` veya `128 MiB` `RLIMIT_AS` altında süreç milisaniyeler içinde çıkabilir. Standart `proc.wait()`/`communicate()` süreç çıkışını reap ettiğinde `/proc/<pid>/stat` derhal silinir ve sahiplik doğrulanamaz.
  3. **Zombie `Vm*` Kaybı:** Süreç zombie (`Z`) durumuna düştüğünde `/proc/<pid>/status` içindeki `VmPeak`/`VmSize`/`VmRSS` satırları çekirdek tarafından kaldırılır.
- **Çözüm Seçenekleri Karşılaştırması:**
  - **Seçenek 1 (Salt `Popen` + `/proc` taraması):** `Popen` sonrası hızlı çıkışta yarışa açıktır; `communicate()` öncesi `stat` okunamazsa `UNKNOWN / OPERATOR_ALERT` sahte başarısızlıkları üretir.
  - **Seçenek 2 (Önerilen — `pidfd_open()` + `waitid(P_PIDFD, ..., WEXITED|WNOWAIT)` + `rfind(')')`):**
    - Watchdog, hedef süreci başlattığı anda (veya `CLONE_PIDFD` destekli çağrıyla) `pidfd` alır ve reap etmeden önce `/proc/<pid>/stat` okuyarak `pid`, `pgid` (alan 5) ve `starttime` (alan 22) değerlerini **son `)` karakterinden (`rfind(')')`)** ayrıştırarak dondurur (`proc_stat_read_before_reap=True`).
    - Zaman aşımında veya temizlikte sinyal göndermeden hemen önce `/proc/<pid>/stat` yeniden okunur: `pid == expected_pid`, `pgid == expected_pid` ve `starttime == spawn_starttime` üçlüsü birebir eşleşmelidir.
    - Doğrudan çocuk sinyali için `pidfd_send_signal` (PID reuse bağışık), süreç grubu için yalnızca doğrulanmış `pgid == pid && starttime` eşleşmesi altında `os.killpg(pgid, SIGTERM)` → `0.5 s` → `os.killpg(pgid, SIGKILL)` uygulanır.
    - Çıkış bekleme `waitid(P_PIDFD, fd, WEXITED | WNOWAIT)` ile yapılır; süreç reap edilmeden önce son `/proc/<pid>/stat` doğrulaması tamamlanır, ardından kesin `waitid(P_PIDFD, fd, WEXITED)` ile reap edilir.
    - Zombie anında `/proc/<pid>/status` `Vm*` alanları boş/yoksa `null` + `vm_metrics_status="NOT_OBSERVED"` yazılır (asla `0` yazılmaz).
- **Fail-Closed Kuralı:** `pidfd_open`/`waitid(WNOWAIT)` desteklenmiyorsa → **`DESIGN_NOT_READY / NO_LIVE_GO`**. Çalışma anında sahiplik doğrulanamazsa → **`NO_SIGNAL`** (0 sinyal) + **`UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`**.

---

### 2.3. T3 — `setsid()` / `setpgid()` ile PGID Kaçışı

- **Tehdit:** Hedef süreç veya bir kütüphane alt-süreci kendi içinde `setsid()` ya da `setpgid(0, 0)` çağırarak yeni bir süreç grubu açarsa, `os.killpg(target_pgid, ...)` sinyali ve `/proc/*/stat` `pgid == target_pgid` taraması bu süreci **göremez ve sonlandıramaz**.
- **Çözüm Seçenekleri Karşılaştırması:**
  - **Seçenek 1 (Bare Host PGID Tarama + `PR_SET_CHILD_SUBREAPER`):** `pgid == target_pgid` taramasına ek olarak subreaper ile yetim kalan torunları yakalamaya çalışır; ancak kendi PGID'ine kaçmış ve ara ebeveyni hâlâ canlı (veya watchdog ölmüş) süreçlerde kesin kapsam sağlamaz → bare hostta **`UNMITIGATED`**.
  - **Seçenek 2 (`seccomp-bpf` ile `setsid`/`setpgid` engelleme):** Teorik olarak PGID kaçışını durdurabilir; ancak Python/glibc/ortools içindeki beklenmedik çağrıları bozma ve yüksek bakım/denetim maliyeti riski taşır. Birincil yalıtım mekanizması olarak önerilmez.
  - **Seçenek 3 (Önerilen — PID Namespace / Aynı-Host VM / Ayrı Linux Makinesi):** Süreç ağacı tek PID namespace (doğrulanmış `watchdog → PID 1` ölüm bağlantısıyla) veya VM/ayrı makine içinde tutulduğundan `setsid()`/`setpgid()` çağrısı süreç sonlandırma sınırını aşamaz. *(Not: PID namespace yalnızca süreç sonlandırma ve PGID kaçışı sorununu adresler; RAM/CPU/disk kaynak yalıtımını tek başına sağlamaz — bkz. T1 ve T5.)*

---

### 2.4. T4 — Stage 1A `cgroup` / `systemd` / `D-Bus` Yeniden Kullanmama

- **Tehdit:** Stage 1A'da (`Issue #219`, `#260`) yaşanan erken cgroup leaf GC (`populated=0` belirsizliği), global host claim/ledger karmaşası ve `systemd --user` / D-Bus bağımlılıklarının Issue #155 doğrulamasına sızması.
- **Tasarım Kuralı:**
  - Yeni adaptör modülünde `systemd-run`, `systemctl`, `busctl`, `dbus`, `/sys/fs/cgroup`, `qit_solver.smoke_systemd_adapter`, `qit_solver.smoke_cgroup_adapter` veya `.stage1a-ledger-v1` / `stage1a-once.json` referansı **sıfır** olacaktır (statik AST + metin denetimi ile zorunlu kılınır).
  - Issue #155 kanıt paketinde `stage1a_reused == False` değişmez olarak korunur.

---

### 2.5. T5 — Yerel Pilot (`127.0.0.1:8000`, `/home/vest/QIT`) RAM / CPU / Disk Etkisi ve Kaçak Süreç

- **Tehdit:** Aynı hostta çalıştırılan bir test koşusu; (a) sınırsız stdout/stderr biriktirerek watchdog RAM'ini şişirebilir, (b) `/tmp` veya proje diskini `LD_DEBUG` günlükleriyle doldurabilir, (c) `/home/vest/QIT` çalışma ağacına yazabilir, (d) kaçak CPU/RAM tüketen torun süreç bırakarak `127.0.0.1:8000` yerel pilotunu yavaşlatabilir veya OOM tetikleyebilir.
- **Tasarım Önlemleri:**
  - **Disk ve Dizin Yalıtımı:** Her koşu yalnızca kendisine ait geçici `<run_dir>` (`mkdtemp`, `/home/vest/QIT` dışında, örn. izole geçici bağlama noktası) kullanır; kod ağacı mümkünse salt-okunur (`ro`) bağlanır. Koşu sonunda `<run_dir>` temizlenir; temizlik başarısız olursa fail-closed `OPERATOR_ALERT / NO_NEXT_RUN`.
  - **Bellek ve I/O Tavanları:** Watchdog süreci `stdout`/`stderr` akışlarını sınırsız bellekte biriktirmez; deterministik akış üst sınırı (örn. stdout/stderr başına `4 MiB` okuma tavanı + kümülatif `16 MiB` `LD_DEBUG` dosya boyutu tavanı) uygular. Tavan aşılırsa fail-closed `UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN` (veya `LD_DEBUG` için `NOT_OBSERVED`).
  - **Ağ Yalıtımı:** Protokol HTTP sunucusu başlatmaz ve `127.0.0.1:8000` portuna erişmez. Disposable container (`--network=none`) veya VM/ayrı makinede ağ görünürlüğü kısıtlanır; ancak `--network=none` ve `CLONE_NEWPID` tek başına **RAM, CPU veya disk I/O kaynak yalıtımı sağlamaz**.
  - **Artık Risk ve Ortam Bazlı Kaynak Ayrımı:**
    - **Bare Host:** Çekirdek/RAM/swap/CPU/disk doğrudan paylaşılır; host düzeyinde OOM veya CPU/disk çekişmesi riski kapatılamaz (`PILOT_RESOURCE_ISOLATION_UNPROVEN`).
    - **Rootless Container (`CLONE_NEWPID + --network=none + ro mount`):** Aynı host çekirdeğini, host RAM/swap ve CPU'sunu paylaşır. Stage 1A cgroup/systemd yeniden kullanımı yasakken doğrulanabilir CPU/RAM/disk üst sınırı sağlanamadığından, salt PID namespace'in pilotu OOM'dan koruduğu iddia edilemez (`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`).
    - **Aynı-Host Yerel VM (KVM/QEMU):** Ayrı misafir çekirdeği sağlasa da aynı fiziksel hostun RAM, CPU ve disk kaynaklarını paylaşır; host disk baskısı, host OOM riski, CPU çekişmesi ve hypervisor/QEMU yaşam döngüsü arızaları kalır. VM RAM/CPU/disk kotaları ve masaüstü pilotu için host kaynağı rezervi doğrulanmadan **`PILOT_IMPACT_ZERO` iddia edilemez** (`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`).
    - **Ayrı Fiziksel / Uzak Linux Test Makinesi:** Masaüstü pilot hostu (`127.0.0.1:8000`, `/home/vest/QIT`) ile fiziksel kaynak paylaşmadığından pilot kaynak yalıtımı açısından **en güçlü ayrım** seviyesidir; ancak ortam eşliği (`Python/glibc/OR-Tools/SciPy-OpenBLAS`) ve sıfır paylaşımlı dosya/ağ önkoşulları doğrulanmalıdır.

---

### 2.6. T6 — `RLIMIT_AS` (Child-Only), `MALLOC_ARENA_MAX=2` ve `OPENBLAS_NUM_THREADS=1/4`

- **Tehdit:** `RLIMIT_AS` yanlışlıkla watchdog sürecine uygulanırsa watchdog kendisi `ENOMEM` ile çöker (T1 tetiklenir); `MALLOC_ARENA_MAX=2` unutulursa `qit_solver/http_execution.py:100` üretim ortamından sapılır; `OPENBLAS_NUM_THREADS` ebeveynden açıkça `1`/`4` verilmezse `http_worker.py:13-20` savunması test edilmiş olmaz.
- **Tasarım ve Uygulama Seçenekleri:**
  - **Tek İş Parçacıklı Watchdog + Minimal Child Başlatma:** Watchdog süreci kesinlikle tek iş parçacıklı (single-threaded) çalışır (Python'da çok iş parçacıklı süreçte `fork()` kilitlenme riskini önlemek için).
  - Çocuk süreç başlatma sırasında (`execve` öncesinde yalnızca çocukta):
    1. `setsid()` / `start_new_session=True` (`PGID == child.pid`),
    2. `prctl(PR_SET_PDEATHSIG, SIGKILL)` + hemen ardından `getppid() != expected_ppid` yarış kontrolü (uyuşmazlıkta anında `_exit(125)`),
    3. `resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))` (`134217728` veya `536870912` bayt — **yalnızca çocukta**).
  - Alternatif: Küçük bir `exec` trambolin/sarmalayıcı betiği yerine `preexec_fn` (tek-thread garantisi altında) veya C/Python `exec` öncesi kancası kullanılır; kritik kural `RLIMIT_AS` ve `PR_SET_PDEATHSIG`'in hedef `python -m qit_solver.http_worker` imajı `execve()` edilmeden önce ve yalnızca çocuk süreçte kurulmasıdır.
  - Çocuk ortamı beyaz-liste yaklaşımıyla hazırlanır: `PYTHONPATH` (izole worktree), `MALLOC_ARENA_MAX="2"`, `OPENBLAS_NUM_THREADS="1"` veya `"4"`, `LD_DEBUG="libs"`, `LD_DEBUG_OUTPUT="<run_dir>/ld_debug.log"`; ilgisiz gizli ortam değişkenleri (`OPENAI_API_KEY`, `GH_TOKEN`, vb.) çocuk ortama **aktarılmaz**.

---

### 2.7. T7 — `LD_DEBUG_OUTPUT.<pid>` Bütünlük, `16 MiB` Sınır, Erken `ENOMEM` ve Gözlemlenemeyen Torun

- **Tehdit:**
  1. `LD_DEBUG_OUTPUT=<run_dir>/ld_debug.log` dosyası glibc tarafından her süreç için `.<pid>` sonekiyle yazılır; yalnızca worker dosyasını okumak çocuk süreçte yüklenen `libscipy_openblas64_` kütüphanesini gizleyebilir.
  2. Beklenmedik dosya adları (`ld_debug.log`, `ld_debug.log.abc`, `ld_debug.log.01`, `.tmp`) veya kesilmiş/aşırı büyük dosyalar eksik gözlemi `0` gibi gösterebilir.
  3. Erken `128 MiB` `RLIMIT_AS` altında `SIGKILL`/`SIGABRT` veya boşaltılamayan `ld-linux` tamponu eksik iz bırakır.
  4. `execve()` yapmadan yalnızca `fork()` yapan, ortam değişkenlerini temizleyen (`unset`/`clearenv`) veya erken ölen torun süreçler `.PID` dosyası **hiç oluşturmaz**.
- **Tasarım Kuralları (`protocol:84-97` ve `openblas_mock_validation.py:624-780` ile birebir hizalı):**
  - Koşu sonunda `<run_dir>` içindeki tüm `ld_debug.log*` dosyaları taranır.
  - Geçerli `<run_dir>/ld_debug.log.<pozitif_decimal_pid>` biçimine uymayan herhangi bir `ld_debug.log*` dosyası varsa → fail-closed **`openblas_trace_complete=False`, `openblas_maps_status="NOT_OBSERVED"`**.
  - Koşudaki tüm `.PID` dosyalarının kümülatif toplam baytı **`16 MiB` (`16777216` B)** sınırını aşarsa veya herhangi bir dosya boş/kesikse → **`NOT_OBSERVED`**.
  - Normal çıkış (`OK`): worker ve gözlenen **her** çocuk `.PID` dosyası `calling fini:` içermelidir.
  - Erken `128 MiB` `RESOURCE_LIMIT`: worker ve gözlenen **her** çocuk `.PID` dosyası bağımsız olarak ya kendi `calling fini:` kapanışını ya da kendi bağlayıcı aktivitesi (`calling init:` / `find library=` / `file=`) + açık `failed to map segment` / `cannot allocate memory` / `ENOMEM` kaydını içermelidir. Tek worker ENOMEM'i eksik çocuk izini asla aklayamaz.
  - **Gözlemlenemeyen Torun Sınırı:** `<run_dir>` içinde ek `.PID` dosyası bulunmaması `fork()`-only veya `clearenv` yapan torun doğmadığını tek başına **kanıtlamaz**. Bu sınır kanıt raporunda açıkça taşınır ve eksik/belirsiz her durumda `NOT_OBSERVED` (`openblas_maps_match_count=null`, `matched_libraries=null`) uygulanır.

---

### 2.8. T8 — Ham Çıktı Hash Bütünlüğü ve Simetrik Redaksiyon

- **Tehdit:** Ham `stdout`/`stderr` ile raporlanan özetlerin tutarsızlaşması veya `stderr_tail_redacted` içinde yerel kullanıcı adı (`/home/<user>`, `/root/...`, `user=`, `username=`) ya da API/GitHub/AWS anahtarlarının sızması.
- **Tasarım Kuralları:**
  - Ham `stdout` ve `stderr` yakalanır, SHA-256 özetleri (`stdout_sha256`, `stderr_sha256`) ham metin üzerinden hesaplanır.
  - `stderr_tail_redacted` önce `redact_sensitive_text()` ile maskelenir, ardından en fazla `1024` UTF-8 baytına kırpılır ve `has_unredacted_sensitive_data(tail) is False` simetrik denetiminden geçirilir (`openblas_mock_validation.py:154-181, 576-595, 1730-1736`).
  - Redaksiyon sonrası hâlâ hassas kalıp saptanırsa kanıt raporu yazılmaz/reddedilir (`STDERR_TAIL_UNREDACTED_SENSITIVE_DATA`, `REJECTED_FAIL_CLOSED`).

---

## 3. Fail-Closed Kabul Matrisi (Tasarım ve Yürütme Öncesi Kapı)

| Koşul / İhlal | Zorunlu Fail-Closed Davranış / Durum | İzinli Sonraki Adım |
| :--- | :--- | :--- |
| Çekirdekte `pidfd_open()` veya `waitid(P_PIDFD, ..., WEXITED\|WNOWAIT)` eksik/doğrulanmamış | **`DESIGN_NOT_READY / NO_LIVE_GO`** | Adaptör kodlanmaz / çalıştırılmaz; ortam güncellenir veya ayrı tasarım kararı alınır. |
| `PR_SET_PDEATHSIG` + `getppid()` kurulamıyor veya `RLIMIT_AS` child-only doğrulanamıyor | **`DESIGN_NOT_READY / NO_LIVE_GO`** (`pdeathsig_configured != true` → `UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`) | Yürütme yasak; tek-thread child-only kurulum doğrulanmadan geçilmez. |
| Watchdog ölümünde torun sonlandırma garantisi sağlanmıyor (bare host `PGID + PDEATHSIG + subreaper`) | **`UNMITIGATED`** → İnsan operatör daha güçlü yalıtım seçmedikçe veya artık riski yazılı olarak açıkça kabul etmedikçe **`DESIGN_NOT_READY / NO_LIVE_GO`** | Kapı 1'de açık insan kararı gerekir (Bölüm 4 & 5). |
| Container seçeneğinde PID 1 rolü, daemon/shim olmadan doğrudan `watchdog → PDEATHSIG(SIGKILL) → PID 1` ölüm bağlantısı veya fail-closed yaşam döngüsü tanımsız/kanıtlanmamış | **`CONTAINER_LIFECYCLE_UNPROVEN / DESIGN_NOT_READY / NO_LIVE_GO`** | Container seçeneği kodlanmaz/onaylanmaz; doğrudan PID 1 ölüm zinciri tasarlanıp doğrulanmadan geçilmez. |
| Container seçeneğinde Stage 1A cgroup/systemd yeniden kullanılmadan CPU/RAM/disk için doğrulanabilir üst sınır yok (salt `CLONE_NEWPID + --network=none + ro mount`) | **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY / NO_LIVE_GO`** | Salt PID namespace'in pilotu OOM'dan koruduğu iddia edilemez; Stage 1A-dışı kaynak sınırı kanıtlanmadan veya başka ortam seçilmeden geçilmez. |
| Aynı-host yerel VM (KVM/QEMU) seçeneğinde VM RAM/CPU/disk kotası, masaüstü pilotu için host kaynak rezervi veya hypervisor/QEMU yaşam döngüsü temizliği doğrulanmamış | **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY / NO_LIVE_GO`** *(asla `PILOT_IMPACT_ZERO` veya `%100 kesin temizlik` iddia edilmez)* | Kota, host rezervi ve VM sonlandırma önkoşulları doğrulanmadan veya ayrı test makinesi seçilmeden geçilmez. |
| Ayrı fiziksel / uzak Linux test makinesi seçeneğinde pilot hostu ile sıfır dosya/ağ paylaşımı veya ikili ortam eşliği (`Python/glibc/OR-Tools/SciPy-OpenBLAS`) doğrulanmamış | **`ENV_PARITY_UNPROVEN / DESIGN_NOT_READY / NO_LIVE_GO`** | Ortam eşliği ve pilot ayrımı önkoşulları doğrulanmadan yürütme onayı verilmez. |
| Stage 1A (`systemd-run`, D-Bus, cgroup v2 yazma, claim/ledger/marker) herhangi bir bileşene sızmış | **`DESIGN_NOT_READY / NO_LIVE_GO`** (`STAGE1A_REUSE_FORBIDDEN`) | Tasarım/kod reddedilir; Stage 1A tam ayrımı zorunludur. |
| Sinyal öncesi PID/PGID/`starttime` sahipliği belirsiz veya `/proc/<pid>/stat` okunamıyor | **`NO_SIGNAL`** (0 sinyal gönderilir) + **`UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`** + **`NO_RETRY`** | Oturum derhal durur; `pid`/`pgid`/`starttime` insan incelemesine kaydedilir. |
| Herhangi bir `ld_debug.log.<pid>` eksik, boş, kesik, toplam `> 16 MiB`, beklenmedik `ld_debug.log*` adı veya eksik çocuk ENOMEM/fini | **`openblas_trace_complete=false`**, **`openblas_maps_status="NOT_OBSERVED"`**, `match_count=null`, `matched_libraries=null` | Asla `0` sayılmaz; `OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED` kalır. |
| Reap sonrası canlı veya belirsiz residual süreç (`residual_children_count > 0` veya `null`) | **`UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN`** + **`NO_RETRY`** | Oturum derhal durur; yeni koşu başlatılmaz; insan operatör müdahalesi gerekir. |
| `HUNG_KILLED` (`10.0 s` P1 / `15.0 s` P2 aşımı), `OBSERVED_MATCH`, `UNKNOWN`, veya oturum toplamı `> 120.0 s` | **Derhal DUR (`NO_RETRY`)**; kalan hücreler `skipped_run_ids` olarak kaydedilir | `OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED`; Issue #155 açık kalır. |
| Matris dışı parametre (8 koşu dışı, `128/512 MiB` dışı örn. `1152 MiB`, `OPENBLAS_NUM_THREADS` `1/4` dışı, `MALLOC_ARENA_MAX != 2` veya `bool`, `P1`/`P2` zarf uyumsuzluğu) | **`REJECTED_FAIL_CLOSED`** | Koşu/kanıt geçersiz sayılır. |
| Maskelenmemiş hassas veri (`/home`, `/Users`, `C:\Users`, `/root/...`, `user=`, `username=`, token/key) veya SHA-256 uyuşmazlığı | **`REJECTED_FAIL_CLOSED`** (`STDERR_TAIL_UNREDACTED_SENSITIVE_DATA` / `*_SHA256_MISMATCH`) | Kanıt paketi reddedilir; yayınlanmaz. |
| `MOCK_ONLY` veya eksik kanıt üzerinden `RESOLVED` / sahte onay yükseltme girişimi | **`REJECTED_FAIL_CLOSED`** (`MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED`) | `OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED` korunur. |

---

## 4. Tartışmalı Güvenlik Noktasının Açık Değerlendirmesi (`UNMITIGATED` Risk ve İzolasyon Alternatifleri)

### 4.1. Bare Host'ta Kanıtlanamayan Garanti (`UNMITIGATED`)

**Açık Mühendislik Değerlendirmesi:**
Ana watchdog sürecinin kendisi `SIGKILL` veya host OOM killer tarafından aniden öldürüldüğünde, hedef worker'ın doğurmuş olabileceği **tüm torun süreçlerin** sonlandırılacağını Linux üzerinde **yalnızca `PGID + PR_SET_PDEATHSIG + PR_SET_CHILD_SUBREAPER`** kullanarak kanıtlamak **mümkün değildir**.

- `PR_SET_PDEATHSIG` torunlara miras kalmaz.
- `PR_SET_CHILD_SUBREAPER` watchdog ölünce işlevini yitirir; yetim torunlar PID 1'e devredilir.
- `setsid()` / `setpgid()` çağıran bir torun `PGID` kapsamından çıkar.
- `fork()`-only veya `clearenv` yapan bir torun `LD_DEBUG_OUTPUT.<pid>` izi dahi bırakmaz.

Bu nedenle bare-host üzerinde watchdog ölümünde torun temizliği ve PGID kaçışı **`UNMITIGATED`** olarak sınıflandırılmıştır. Bu belge, sağlanamayan bir garantiyi "sağlandı" gibi sunmaz.

### 4.2. Masaüstü Pilotu (`127.0.0.1:8000` / `/home/vest/QIT`) ile Güvence Seviyeleri ve Risk Karşılaştırması

Aşağıdaki tablo **süreç sonlandırma garantisi** ile **RAM/CPU/disk kaynak yalıtımı garantisini** birbirinden ayırır ve **aynı-host yerel VM** ile **ayrı fiziksel/uzak Linux test makinesini** farklı güvence seviyelerinde değerlendirir:

| Güvence Seviyesi / Yürütme Ortamı | Süreç Sonlandırma (Watchdog Ölümü & PGID Kaçışı) | RAM / CPU / Disk Kaynak Yalıtımı (OOM & Çekişme) | Masaüstü Pilotu (`127.0.0.1:8000` & `/home/vest/QIT`) Etki, Varsayım ve Önkoşullar | Stage 1A Bağımlılığı | Kapı Statüsü / Değerlendirme |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **Seviye 1 — Bare Host (Aynı Masaüstü Linux)** | **`UNMITIGATED`** *(watchdog ölümü ve `setsid`/`setpgid` PGID kaçışı kapatılamaz)* | **`PILOT_RESOURCE_ISOLATION_UNPROVEN`** *(paylaşılan çekirdek, RAM/swap, CPU ve disk)* | **Orta-Yüksek Etki:** Kaçak torun, disk taşması veya host OOM yerel pilotu doğrudan etkileyebilir. | Yok | **`NO_LIVE_GO`** *(artık risk açık yazılı istisna ile kabul edilmedikçe önerilmez)* |
| **Seviye 2 — Disposable Rootless Container (`CLONE_NEWPID` + `ro` mount + `--network=none`)** | **Koşullu (doğrudan PID 1 zinciri kanıtlanırsa güçlü; aksi hâlde `CONTAINER_LIFECYCLE_UNPROVEN`):** PID 1 ayrı minimal gözetmen olmalı, arada kopuk daemon/shim olmamalı ve `watchdog → PDEATHSIG(SIGKILL) → PID 1` bağlantısı kanıtlanmalıdır. | **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`:** Salt `CLONE_NEWPID + --network=none + ro mount` RAM/CPU/disk sınırı **sağlamaz**; rootless container aynı host çekirdeği/RAM/CPU kullanır ve Stage 1A cgroup/systemd yasakken doğrulanabilir üst sınır yoktur. | **Orta (Ağ/FS sınırlı, RAM/CPU/OOM paylaşımlı):** PID namespace tek başına pilotu host OOM'undan **korumaz**. Önkoşullar: hostta rootless userns desteği, doğrudan PID 1 ölüm zinciri ve Stage 1A-dışı doğrulanabilir kaynak üst sınırı. | Yok *(Stage 1A cgroup/systemd yasağı korunur)* | **`DESIGN_NOT_READY`** *(yaşam döngüsü ve Stage 1A-dışı RAM/CPU sınırı kanıtlanmadıkça onaylanamaz)* |
| **Seviye 3 — Aynı-Host Yerel Ephemeral VM (KVM/QEMU)** | **Güçlü (hypervisor/VM yaşam döngüsüne bağlı; `%100 kesin temizlik` iddia edilmez):** Ayrı misafir çekirdeği; misafir içi süreçler ve PGID kaçışları VM sınırında kalır, ancak hypervisor/QEMU arızası veya yetim VM riski vardır. | **Kısmi / Koşullu (`PILOT_IMPACT_ZERO` DEĞİLDİR):** VM aynı fiziksel host RAM, CPU ve diskini paylaşır; host disk baskısı, host OOM riski ve CPU çekişmesi kalır. | **Düşük-Orta (Host kaynak paylaşımı sürer):** Misafir içinden `/home/vest/QIT` ve `127.0.0.1:8000` erişimi kapatılabilir; ancak VM RAM/CPU/disk kotası, host bellek rezervi ve QEMU yaşam döngüsü temizliği doğrulanmadan **`PILOT_IMPACT_ZERO` denemez**. | Yok | **`PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY`** *(kota, host rezervi ve hypervisor sonlandırma doğrulanana kadar)* |
| **Seviye 4 — Ayrı Fiziksel / Uzak Linux Test Makinesi** *(veya ayrı fiziksel donanımda uzak VM)* | **Pilot hostu açısından tam ayrım:** Masaüstü pilot hostunda hiçbir deney süreci çalışmaz. *(Uzak test makinesinin kendi iç temizliği yine fail-closed izlenir.)* | **En Güçlü Pilot Ayrımı:** Masaüstü pilotu ile fiziksel çekirdek, RAM, CPU veya yerel disk paylaşılmaz. | **Pilot Hostuna En Düşük Etki (En Güçlü Pilot Ayrımı):** Varsayım/önkoşullar: masaüstü pilotu (`127.0.0.1:8000`) ve `/home/vest/QIT` ile sıfır ağ/dosya paylaşımı; uzak makinede `Python/glibc/OR-Tools/SciPy-OpenBLAS` sürüm eşliğinin doğrulanması. | Yok | **En Güçlü Pilot Ayrımı** *(ortam eşliği doğrulanmazsa **`ENV_PARITY_UNPROVEN / DESIGN_NOT_READY`**)* |

> **Not:** Bu alternatiflerden **hiçbiri bu görevde başlatılmamış, kurulmamış veya denenmemiştir** (`NO_HOST_ACTION / NO_LIVE_PROBE / NO_RUN`). Hiçbir container, VM, host komutu, test veya canlı deney çalıştırılmamıştır.

---

## 5. Kodlama ve Canlı Deney İçin Ayrı Açık İnsan Karar Kapıları

Bu tasarım belgesinin incelenmesi veya kabul edilmesi, hiçbir sonraki adımı otomatik olarak yetkilendirmez. Her aşama için **ayrı ve açık insan operatör kararı** zorunludur:

1. **Kapı 1 — Tasarım, İzolasyon Seviyesi ve Önkoşul Onayı (`DESIGN_REVIEW`):**
   - İnsan operatör bu tehdit modelini, bare-host **`UNMITIGATED`** bulgusunu, container **`CONTAINER_LIFECYCLE_UNPROVEN` / `PILOT_RESOURCE_ISOLATION_UNPROVEN`** ve aynı-host VM **`PILOT_RESOURCE_ISOLATION_UNPROVEN`** kapılarını inceler; hedef yalıtım seviyesini (en güçlü pilot ayrımı olarak Seviye 4: Ayrı Linux Test Makinesi; ya da kendi önkoşulları doğrulanmak şartıyla Seviye 3: Aynı-Host VM veya Seviye 2: Rootless Container; ya da Seviye 1 bare-host artık riskinin açık yazılı istisnası) seçer ve onaylar.
2. **Kapı 2 — Gerçek Yürütme Adaptörü Kodlama İzni (`ADAPTER_CODE_APPROVAL` — Yalnız Kod + Güvenli Test, `NO_LIVE_RUN`):**
   - Kapı 1 onaylanmadan adaptör kodu yazılmaz. Onay verildiğinde dahi çalışma `NO_LIVE_RUN` sınırında kalır ve mevcut üretim dosyalarına (`http_worker.py`, `http_execution.py`) dokunmaz.
3. **Kapı 3 — Bağımsız Adaptör Kod ve Statik Güvenlik Denetimi (`ADAPTER_STATIC_AUDIT`):**
   - Yazılan adaptörün Stage 1A ayrımı, `pidfd`/reap-öncesi `/proc`, `NO_SIGNAL`, `LD_DEBUG` `16 MiB` tavanı, seçilen yalıtım katmanının yaşam döngüsü/kaynak önkoşulları ve simetrik redaksiyon açısından bağımsız statik incelemeden geçmesi.
4. **Kapı 4 — 8 Koşuluk Canlı Dinamik Doğrulama Yürütme İzni (`EXPLICIT_LIVE_RUN_APPROVAL`):**
   - `LIVE_RUN_NOT_AUTHORIZED` kilidi yalnızca Kapı 1–3 tamamlandıktan sonra, `docs/openblas_dynamic_validation_protocol_NO_RUN.md` Bölüm 7'deki açık insan onayı ile tek seferlik (`NO_RETRY`, `120 s` tavan) oturum için kaldırılabilir.

---

## 6. Tasarım İncelemesi Özeti

- **Önerilen Kapı Statüsü:** **`DESIGN_REWORK_UPDATED / AWAITING_SEPARATE_DESIGN_REVIEW`** *(PR #281 `#7103616377` incelemesindeki iki dar tasarım açığı giderilmiştir: container PID 1 yaşam döngüsü ile RAM/CPU kaynak yalıtımı ayrıştırılmış, Stage 1A-dışı kaynak tavanı olmadan `PILOT_RESOURCE_ISOLATION_UNPROVEN / DESIGN_NOT_READY` kapısı eklenmiş; aynı-host VM için `PILOT_IMPACT_ZERO` ve `%100 kesin temizlik` iddiaları kaldırılarak ayrı fiziksel/uzak Linux makinesinden farklı güvence seviyesine ayrılmıştır.)*
- **Kodlama ve Canlı Yürütme Statüsü:** **`ADAPTER_CODING_NOT_AUTHORIZED`** ve **`LIVE_RUN_NOT_AUTHORIZED`** (`OPENBLAS_RUNTIME_RESOLUTION=NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED`, `NO_RUN`, Issue #155/#66 **OPEN**, Issue #96 **CLOSED**, Stage 1A **`BLOCKED / NO_RETRY / NO_LIVE_GO`**).
