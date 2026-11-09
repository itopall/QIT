# DEC-0034: A1-F-006 Güvenli Başlatıcı (Secure Launcher) Seçimi, Tehdit Modeli Karşılaştırması ve Fail-Closed Karar Kaydı

- **Kayıt Kimliği:** `DEC-0034` (ve `docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md`)
- **Tarih:** 2026-11-09
- **Durum:** **PROPOSED / OPEN/BLOCKED** (A1 Güvenlik İnceleme Aşaması; F-006 OPEN/BLOCKED; A2–A5 NOT_AUTHORIZED; 35 OS Testi NOT_RUN; `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`)
- **İlgili Görev ve Kayıtlar:** Issue #123, Issue #127, PR #128, Issue #129; NORM-01..NORM-12; DEC-0023, DEC-0025, DEC-0026.
- **Yazarlar / Katkıcılar:** Antigravity (Uygulama), ChatGPT (Mimari Koordinasyon ve İnceleme), İnsan Operatör (Nihai Otorite).

---

## 1. Bağlam ve Güvenlik Problemi (A1-F-006)

QIT Milestone M3 / WP7 kapsamında tespit edilen **`A1-F-006`** (Cgroup v2 Delegasyon Kaçışı ve Yetim Süreç / Fork-to-Exec Pre-Admission Yürütme Penceresi), mevcut `subprocess.Popen -> cgroup.procs` başlatma akışındaki temel bir tasarım açığıdır:

1. **Güvensiz Fork-to-Exec Penceresi:**
   Supervisor süreci standart `subprocess.Popen` çağırdığında, işletim sistemi düzeyinde yeni bir Python alt süreci çatallanır (`fork`/`execve`). Python çalışma zamanı başlatılır, standart kütüphaneler ve çözücü modülleri yüklenir. Süreç, supervisor tarafından `cgroup.procs` dosyasına yazılana kadar ana makine ortamında serbestçe çalışır.
2. **Kısıtsız Yürütme Tehlikesi:**
   Bu aralıkta süreç, hedef cgroup'un bellek (`memory.max`), takas (`memory.swap.max`) ve süreç (`pids.max`) sınırlarına tabi değildir. Kontrolsüz alt süreçler çatallayabilir (`fork bomb`), bellek tüketebilir veya dosya sistemi/ağ üzerinde izinsiz işlemler yapabilir.
3. **Mevcut Akışın Sınıflandırılması:**
   Mevcut akış kesin olarak **`VULNERABLE_NON_ATOMIC_POPEN`** olarak etiketlenmiştir; **F-006: OPEN / BLOCKED** durumundadır ve hiçbir koşulda güvenli veya atomik olarak sunulamaz.

---

## 2. Mimari Alternatiflerin Tehdit Modeli ve Uyumluluk Karşılaştırması

| Kriter | Seçenek 1: Minimal Harici Başlatıcı (`qit-launcher`) + Pre-Exec Borusu | Seçenek 2: `clone3(CLONE_INTO_CGROUP)` (Çekirdek Düzeyi Atomiklik) | Seçenek 3: Standart Python `preexec_fn` + Boru | Seçenek 4: Mevcut `Popen -> cgroup.procs` (Legacy) |
| :--- | :--- | :--- | :--- | :--- |
| **Çekirdek Gereksinimi** | Linux $\ge 3.0$ (standart POSIX `fork`, `pipe2`, `execve`). | Linux $\ge 5.7$, `SYS_clone3` syscall, cgroup v2 unified hierarchy, yaprak cgroup `dirfd`. | Linux / POSIX bağımsız. | Linux / POSIX bağımsız. |
| **Python Entegrasyonu** | Harici küçük C ikilisi (`/usr/libexec/qit/qit-launcher`); Python `subprocess.Popen` ile argüman bazlı çağrılır. | Python stdlib'de binding **YOKTUR**; `ctypes` veya C uzantısı gerektirir. | Python stdlib parametresi (`subprocess.Popen(..., preexec_fn=...)`). | Python stdlib varsayılanı. |
| **Pre-Admission Host Yürütme Gerçeği** | **KOŞULLU (Launcher hostta başlar; ÇÖZÜCÜ/PYTHON KODU YÜRÜTÜLMEZ):** Launcher C kodu hostta başlar; ancak admission öncesinde **sıfır Python/çözücü kodu** çalıştırır. FD'leri kapatır (`close_range`), `PDEATHSIG` kurar, `getppid` doğrular ve boruda bloke bekler. | **ATOMİK CGROUP YERLEŞİMİ (Tek makine talimatı dahi host cgroup'ta yürümez):** Süreç hedef cgroup içinde doğar. | **GÜVENSİZ:** Python çalışma zamanı ve nesneleri hostta aktiftir. | **TAMAMEN GÜVENSİZ:** Python yorumlayıcısı ve çözücü kodu hostta tamamen serbest yürütülür. |
| **FD Sızıntısı & İzolasyon** | `close_range(3, ~0, 0)` ile sync pipe harici tüm tanıtıcılar kapatılır (A1-F-008 önlenir). | `clone3` tek başına FD sızıntısını çözmez; `close_range` ek çağrısı gerektirir. | Child fork içinde tanıtıcılar miras alınır; multithread yarışları oluşur. | Miras tanıtıcılar denetimsizdir. |
| **Async-Signal-Safety & Thread Kilitleri** | **KOŞULLU (Yetkili OS testleri henüz yapılmamıştır):** Ayrık C binary'si tasarımı veya fork sonrası yalnızca async-signal-safe POSIX çağrıları hedeflenir; ancak A1 aşamasında canlı OS kanıtı yoktur (35 OS testi `NOT_RUN`). | **KOŞULLU / TEORİK MODEL (Canlı OS kanıtı yoktur):** Çekirdek içi tekil sistem çağrısı hedeflenir; A1'de sentetik modeldir (35 OS testi `NOT_RUN`). | **KESİNLİKLE GÜVENSİZ:** Glibc malloc mutex deadlock, Python GIL kilitlenmesi ve çökme riski taşır. | Uygulanamaz. |
| **Ebeveyn Çöküşü (Parent Death) Güvencesi** | Supervisor admission öncesi çökerse boru kapanır (`EOF`) veya `PDEATHSIG` tetiklenir; launcher anında `_exit(1)` yapar. | `prctl(PR_SET_PDEATHSIG, SIGKILL)` ve `getppid()` denetimi gerektirir. | Deadlock nedeniyle child askıda kalabilir. | Süreç init/systemd'ye devredilir (`orphan`), kaçak çalışır. |
| **A1 Aşamasındaki Kanıt Durumu** | Sentetik modeli doğrulanmış; gerçek C ikilisi ve testleri A2-A4 aşamasına ertelenmiştir. | **Sentetik model; gerçek OS çekirdek kanıtı YOKTUR** (35 OS testi `NOT_RUN`). | Uygulanamaz (Yasak). | Zafiyet kanıtlanmıştır. |
| **Normatif Karar** | **BİRİNCİL UYGULANABİLİR TERCİH (PRIMARY WORKABLE)** | **İLERİ HEDEF MİMARİ ADAYI (CANDIDATE ARCHITECTURE)** | **MUTLAK OLARAK YASAK (PROHIBITED)** | **GÜVENSİZ / START YASAK (VULNERABLE / BLOCKED)** |

---

## 3. Normatif Karar ve Fail-Closed Tercih/Fallback Politikası

### 3.1 Birincil Tercih: Minimal Harici Başlatıcı + Pre-Exec İki Evreli Bariyer
1. **Üretim Uygulanabilirliği:** Minimal C başlatıcı ikilisi (`qit-launcher`) ve senkronizasyon borusu (`sync_pipe`), Linux çekirdek sürümünden ($\ge 3.0$) bağımsız olarak her kurumsal Linux dağıtımında kararlı biçimde çalışır.
2. **Host Pre-Admission Kod Yürütme Ayrımı (Dürüstlük İlkesi):**
   - Launcher ikilisi hostta başladığı için mutlak "sıfır makine talimatı" iddiası kurulamaz ve bu gerçek gizlenemez.
   - Doğru ve doğrulanabilir güvenlik garantisi: **"Çözücü (solver) ve Python yorumlayıcı kodu, cgroup kabulü ve limit teyidi tamamlanana kadar KESİNLİKLE yürütülmez."**
   - Launcher yalnızca şu sınırlı adımları yürütür: `close_range(3, ~0, 0)` $\to$ `prctl(PR_SET_PDEATHSIG, SIGKILL)` $\to$ `getppid() == expected_supervisor_pid` $\to$ `prctl(PR_SET_NO_NEW_PRIVS, 1)` $\to$ `read(sync_fd, &token, 1)` (bloke bekleme).
3. **Kabul ve Başlatma:**
   Supervisor, launcher PID'sini `cgroup.procs` dosyasına yazar, cgroup kimlik demetini ve `/proc/<pid>/stat` starttime değerini doğrular, deftere `T_admitted` commit eder ve ardından boruya 1 baytlık `G` token'ı yazarak bariyeri kaldırır. Launcher token'ı alınca `execve` ile `/usr/bin/python3` başlatır.

### 3.2 İleri Hedef Mimari Adayı: `clone3(CLONE_INTO_CGROUP)`
1. **Atomiklik Güvencesi:** `clone3`, süreci yaprak cgroup içinde doğurarak tek bir makine talimatının dahi hostta yürütülmesini engeller.
2. **A1 Sınırı ve Kanıt Yasağı:** Standart Python'da `clone3` desteği yoktur; ctypes/C sarmalayıcısı ve Linux $\ge 5.7$ çekirdeği gerektirir. A1 aşamasında 35 OS testi `NOT_RUN` ve yetkisiz (`NOT_AUTHORIZED`) olduğundan, **kodda veya dokümantasyonda gerçek bir çekirdek atomiklik kanıtı varmış gibi gösterilemez.**
3. **Koşullu Kabul:** `clone3`, gelecekte bağımsız yetkili işletim sistemi testleri (A2-A4) başarıyla tamamlandığında birincil başlatıcı olarak etkinleştirilecek mimari hedeftir.

### 3.3 Fail-Closed Fallback Politikası
1. **Sessiz Kaçış Yasağı (No Silent Fallback):**
   Güvenli başlatıcı arayüzü başarısız olduğunda, yapılandırılamadığında veya ön-kabul denetimlerinden herhangi biri (çökme, EOF, zaman aşımı, FD sızıntısı, PID reuse, yanlış cgroup, kimlik ABA) ihlal edildiğinde, sistem **KESİNLİKLE legacy `Popen -> cgroup.procs` akışına sessizce geri dönemez**.
2. **Doğrudan Kilitlenme:**
   Tüm hata ve uyuşmazlık durumlarında süreç derhal `_fail_closed` çağrısıyla sonlandırılır, durum makinesi ilgili `BLOCKED_*` terminal durumuna kilitlenir ve NORM-08 sıfır tekrar kuralı (`max_retries = 0`) işletilir.
3. **Korumalı Akışta START Engeli:**
   Korumalı çalıştırma modunda (`require_secure_launch=True` veya `allow_synthetic_mode=False`), legacy `Popen` mekanizmasının `START_AUTHORIZED` aşamasına geçmesi veya çözücüye `START` sinyali göndermesi fail-closed olarak mutlak surette engellenir.

---

## 4. Altı Adımlı Kanonik Yaşam Döngüsü ve Adapter Sözleşmesi

Güvenli başlatıcı entegrasyonu, `SecureLauncherAdapterContract` üzerinden aşağıdaki kesin sıralamaya bağlıdır:

```
[Adım 1: Ledger Intent Commit (NORM-01)]
    ↓ (DurableLedgerCommitReceipt veya fail-closed ret; unverified mapping = UNTRUSTED_SYNTHETIC_INPUT)
[Adım 2: Pinned Cgroup DirFD & Identity (NORM-03)]
    ↓ ((boot_id, mount_id, cgroup_ino, nonce) dörtlüsü sabitlenir)
[Adım 3: Limit Verification on Disk (NORM-03 / F-007)]
    ↓ (memory.max, memory.swap.max ve pids.max disk üzerinde doğrulanır; süreç henüz doğmamıştır)
[Adım 4: Launcher Request (Sync Barrier Held)]
    ↓ (Launcher çatallandırılır, FD'ler kapatılır, sync pipe üzerinde bloke bekler)
[Adım 5: Admission Verification (NORM-04)]
    ↓ (pidfd, starttime, cgroup.procs geri okuma ve kimlik ABA denetimi yapılır)
[Adım 6: Barrier GO / START Authorized]
    ↓ (Token yazılır, bariyer serbest bırakılır, execve çağrılır, START iletilir)
[Çözücü Yürütme Başlangıcı]
```

---

## 5. Güvenilirlik ve Denetim Sabitleri
- `A1_F006_STATUS`: `OPEN/BLOCKED`
- `A1_F007_STATUS`: `REWORK`
- `AUDIT_PHASE_STATUS`: `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`
- `EMPIRICAL_TESTS_STATUS`: `35_OS_TESTS_NOT_RUN`
- `RECOVERY_STATUS`: `BLOCKED_NORM_12`
