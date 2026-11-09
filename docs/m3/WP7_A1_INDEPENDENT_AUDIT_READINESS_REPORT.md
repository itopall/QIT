# [M3/WP7][A1] Ajan Denetim Hazırlığı Raporu: PR #126 / #128 / #130 Bağımlılık ve Güvenlik Kanıtı (WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT)

- **Belge Kimliği:** `WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT`
- **Tarih:** 2026-11-09
- **Hazırlayan ve Rol:** Antigravity (Yapay Zekâ Ajanı — Statik Kod Denetimi ve Audit Hazırlığı)
- **Kapsam:** QIT Milestone M3 / Workstream WP7 Aşama A1 sentetik katmanında bekleyen üç Taslak PR (#126, #128, #130) için bağımlılık topolojisi, kod düzeyinde sınır analizi, sentetik test kanıtları ve audit hazırlığı.
- **İlişkili GitHub Issue:** [Issue #131](https://github.com/itopall/QIT/issues/131)
- **İlişkili Taslak PR'lar:**
  - [PR #126](https://github.com/itopall/QIT/pull/126) (`task/123-m3-wp7-f007-pids-budgeting` → `main`)
  - [PR #128](https://github.com/itopall/QIT/pull/128) (`task/123-m3-wp7-f006-secure-launch` → `main`)
  - [PR #130](https://github.com/itopall/QIT/pull/130) (`task/129-m3-wp7-f006-secure-launcher-interface` → `task/123-m3-wp7-f006-secure-launch`)
- **Aşama ve Yetki Durumu:**
  - A1 Statüsü: strictly **`PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`**
  - Gerçek Bağımsız Dış Denetim: strictly **`NOT_PERFORMED`**
  - A2–A5 İleri Yetki Kapıları: strictly **`NOT_AUTHORIZED`**
  - A1-F-006: strictly **`OPEN / BLOCKED`**
  - A1-F-007: strictly **`REWORK`**
  - 35 Canlı OS Testi: strictly **`NOT_RUN`**
  - NORM-06 / NORM-12 (İşletim sistemi tecrit sınırı & canlı kurtarma): strictly **`BLOCKED`**
  - DEC-0025: strictly **`UNVERIFIED`**

---

## 1. Yönetici Özeti ve Katı Yetki Sınırları

> [!IMPORTANT]
> **Denetim Niteliği Beyanı:** Bu belge bağımsız bir dış denetim sertifikasyonu DEĞİLDİR. Bu belge, yapay zekâ ajanı (Antigravity) tarafından insan denetçiler ve bağımsız üçüncü taraf denetçiler için hazırlanmış bir **Audit Hazırlık (Audit-Readiness) Raporu**dur. Gerçek bağımsız dış denetim **`NOT_PERFORMED`** durumundadır.

Bu rapor, QIT M3/WP7 A1 araştırma hattında açık bulunan üç Taslak PR'ın kod, test ve mimari sınırlarını bağımsız dış denetime sunulmadan önce teknik ve analitik hassasiyetle ortaya koymak amacıyla hazırlanmıştır.

### Katı Yetki Kısıtları ve Değişmez Sınırlar
1. **Merge ve Yetki Yasağı:** Bu çalışma bir PR onaylama (`ACCEPT`) veya merge işlemi değildir. Hiçbir PR merge edilmemiş, hiçbir dal doğrudan `main`e gönderilmemiştir. Otomatik PR merge (`gh pr merge`, `--auto-merge`) kesinlikle yasaktır; tüm PR'lar `Draft` (Taslak) durumunda tutulmaktadır.
2. **Gerçek OS İşlemleri Yasağı:** Canlı root, UID geçişi, gerçek cgroup hiyerarşisi oluşturma, Linux montaj ad alanı (`mount namespace`), yetkili dosya sistemi montajı veya gerçek ayrık C launcher (`clone3`) çağrısı yapılmamıştır.
3. **35 OS Testi Durumu:** 35 canlı OS testi strictly **`NOT_RUN`** durumundadır.
4. **Bulgu Durumları:**
   - **A1-F-006 (Pre-admission host yürütme penceresi):** strictly **`OPEN / BLOCKED`**
   - **A1-F-007 (Descendant fork-bomb ve pids bütçelemesi):** strictly **`REWORK`**
   - **NORM-06 / NORM-12 (İşletim sistemi güven sınırı & canlı otomatik kurtarma):** strictly **`BLOCKED`**
5. **Sentetik Mock vs. Gerçek Kanıt Ayrımı:** Python düzeyinde in-memory mock ve sentetik testlerin `PASS` alması hiçbir koşulda Linux çekirdeği düzeyinde doğrulanmış işletim sistemi kanıtı (`PROVEN_OS_EVIDENCE`) olarak sunulamaz.
6. **İleri Aşama Kapıları:** A2 (Ayrık C binary'si ve kısıtlı OS testleri), A3, A4 ve A5 aşamaları strictly **`NOT_AUTHORIZED`** durumundadır. Bu rapor hiçbir yetki kapısını açmaz.

---

## 2. Commit, Dal ve Dosya Düzeyinde Bağımlılık Matrisi

### 2.1 Git Ağacı ve Dal Topolojisi

GitHub üzerindeki PR tanımları ile git commit geçmişi incelendiğinde aşağıdaki topoloji tespit edilmiştir:

```
origin/main (Commit 2a95a30)
  │
  ├── PR #126: task/123-m3-wp7-f007-pids-budgeting (Hedef: main)
  │     ├── 775ffff feat(m3-wp7): F-007 cgroup pids.max bütçelemesi ve pids.events telemetrisi (#123)
  │     ├── fe4398a fix(m3-wp7): F-007 pids sınırı fail-closed denetimi, vaka engelleme ve test fixture izolasyonu (#123)
  │     └── e8d435d fix(m3-wp7): PID koruması atlama engeli, canlı yürütme bütçe zorunluluğu ve cleanup ayrımı (#123)
  │           │
  │           └── PR #128: task/123-m3-wp7-f006-secure-launch (Hedef: main [Anomali: base main olmasına rağmen PR #126 commit'lerini içerir])
  │                 ├── f84fa7f feat(m3-wp7): F-006 güvenli başlatma protokolü ve fail-closed durum makinesi soyutlaması (#123)
  │                 ├── 40e475b fix(m3-wp7): F-006 fail-closed başlatma açıkları, kimlik ve starttime doğrulaması (#123)
  │                 └── 47422a8 fix(m3-wp7): NORM-01 kanıt sınırı, UNTRUSTED_SYNTHETIC_INPUT ve adapter arayüzü (#123)
  │                       │
  │                       └── PR #130: task/129-m3-wp7-f006-secure-launcher-interface (Hedef: task/123-m3-wp7-f006-secure-launch)
  │                             ├── db7566b feat(m3-wp7): güvenli launcher entegrasyon arayüzü ve sentetik kontrat testleri (#129)
  │                             ├── a50d93f fix(m3-wp7): fail-closed trust-boundary açıkları, synthetic fallback ve mock escalation engeli (#129)
  │                             └── 75d9fd3 fix(m3-wp7): Review 2 sentetik/OS tecrit sinirlari, pidfd izolasyonu ve fail-closed butce (#129)
```

### 2.2 Dosya Düzeyinde Değişiklik ve Çakışma Matrisi

| Dosya Yolu | PR #126 (F-007) | PR #128 (F-006) | PR #130 (Adapter) | Bağımlılık & Çakışma Analizi |
| :--- | :--- | :--- | :--- | :--- |
| `experiments/m3/cgroup_lifecycle_guard.py` | +270 satır (pids bütçeleme, pids.events telemetrisi, `expected_pids_max`) | +58 satır (#126 üzerine `SecureLaunchProtocol` tipleri, etiketler) | +380 / -119 satır (Adapter entegrasyonu, `require_secure_launch`, mock tecrit kapısı) | **Kritik Doğrusal Bağımlılık:** PR #130 doğrudan PR #126'nın `expected_pids_max` ve `enforce_pids_limit` alanlarını okur. Git diff düzeyinde çakışma yoktur çünkü her dal bir öncekinin üzerine inşa edilmiştir. |
| `experiments/m3/guarded_case_runner.py` | +36 satır (pids breach durumunun fail-closed reddi) | 0 satır (#126 ile aynı) | 0 satır (#128 ile aynı) | Temiz; PR #128 ve #130 bu dosyayı yeniden değiştirmemiştir. |
| `experiments/m3/secure_launch_protocol.py` | Değişmedi (mevcut değil) | +1330 satır (Yeni modül: 6 adımlı el sıkışma durum makinesi) | +31 satır (Adapter sözleşmesi ve mock tecrit yardımcıları) | Doğrusal genişleme; çakışma yok. |
| `experiments/m3/secure_launcher_adapter.py` | Değişmedi (mevcut değil) | Değişmedi (mevcut değil) | +572 satır (Yeni modül: `SecureLauncherLifecycleAdapter`) | PR #130'a özgü yeni dosya. |
| `experiments/m3/test_f007_pids_budgeting.py` | +604 satır (27 test) | 0 satır (#126 ile aynı) | 0 satır (#128 ile aynı) | PR #126 kaynaklı; PR #128 ve #130 dallarında korunmaktadır. |
| `experiments/m3/test_f006_secure_launch.py` | Değişmedi (mevcut değil) | +1237 satır (44 test) | 0 satır (#128 ile aynı) | PR #128 kaynaklı; PR #130 dalında korunmaktadır. |
| `experiments/m3/test_f006_secure_launcher_interface.py` | Değişmedi (mevcut değil) | Değişmedi (mevcut değil) | +1020 satır (34 test) | PR #130'a özgü test paketi. |
| `docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md` | Değişmedi | Değişmedi | +92 satır | PR #130 mimari seçim belgesi. |
| `sources/decisions/DEC-0034-f006-secure-launcher-selection.md` | Değişmedi | Değişmedi | +19 satır (köprü kaydı) | PR #130 kanonik karar referansı. |

### 2.3 PR #130'un PR #126 (F-007) `pids.max` Davranışına Bağımlılığı

İnceleme sonucunda, **PR #130'un yalnızca PR #128'e değil, zorunlu olarak PR #126'ya da semantik ve kod düzeyinde bağımlı olduğu kanıtlanmıştır**:

1. **Konfigürasyon Alanı Bağımlılığı:**
   PR #130'un `experiments/m3/cgroup_lifecycle_guard.py` dosyası içindeki `run_guarded_worker` metodu (satır 2097–2098), adaptöre gönderilen istek paketini (`SecureLaunchRequest`) oluştururken doğrudan PR #126 tarafından tanımlanan alanları kullanır:
   ```python
   pids_max=self.config.expected_pids_max,
   require_pids_limit=bool(self.config.enforce_pids_limit),
   ```
   Eğer PR #126 mevcut olmasaydı, `CgroupGuardConfig` sınıfında `expected_pids_max` ve `enforce_pids_limit` alanları tanımlı olmayacağı için kod `AttributeError` ile çökecekti.
2. **Disk Üzerinde Limit Doğrulama Bağımlılığı:**
   `SecureLauncherLifecycleAdapter.execute_launch_handshake` metodu Adım 3'te `_verify_limits_on_disk` çağrısı yaparak `slice_dir / 'pids.max'` dosyasını okur ve beklenen bütçeyle eşleştiğini doğrulamadan Adım 4'e (launcher isteği) geçmez.
3. **Fail-Closed Bütçe Zorunluluğu (Review 2 Düzeltmesi):**
   PR #130 commit `75d9fd3`, `expected_pids_max is None` olduğunda `_verify_limits_on_disk`'in `pids_ok=False` dönmesini zorunlu kılmıştır. Bütçesiz canlı yürütme kesin olarak engellenmektedir.

### 2.4 Topoloji Anomalisi ve Semantik Regresyon Değerlendirmesi

- **GitHub PR Hedef Dal Anomalisi:** GitHub arayüzünde PR #128'in hedefi `main` olarak görünmektedir. Ancak `task/123-m3-wp7-f006-secure-launch` dalı, `task/123-m3-wp7-f007-pids-budgeting` dalının en son commit'i (`e8d435d`) üzerinden çatallanmıştır. Dolayısıyla PR #128, PR #126'nın 3 commit'ini de taşımaktadır.
- **Olası Regresyon Riski:** PR #128, PR #126'dan önce veya bağımsız olarak `main`e merge edilirse, F-007 değişiklikleri PR #126 resmi olarak kapatılmadan `main`e girmiş olur. Bu durum GitHub issue izlenebilirliğini bozar.
- **Merge Conflict Durumu:** Üç dal doğrudan doğrusal ardışık zincir oluşturduğu için birbiri arasında semantik çelişki veya merge conflict bulunmamaktadır (`git merge-tree` temizdir).

---

## 3. Normatif Güvenlik Kanıt Matrisi (NORM-01 .. NORM-12, F-006, F-007)

Aşağıdaki matris, [`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) Bölüm 10 ve [`sources/decisions/DEC-0025-m3-wp7-durable-execution-identity-binding.md`](../../sources/decisions/DEC-0025-m3-wp7-durable-execution-identity-binding.md) belgelerinde tanımlanan normların PR #126, #128 ve #130 kapsamındaki dürüst durumunu belgeler:

| Norm / Güvenlik Şartı | Tanım | Gerçekleşme Durumu | Kod Referansı | Sentetik Test Referansı | OS Sınırı & Kanıt Eksikliği |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **NORM-01** | Dayanıklı pre-spawn intent taahhüdü (`spawn_intent_committed=TRUE`) | `IMPLEMENTED_SYNTHETIC` | `secure_launch_protocol.py:835-945`, `cgroup_lifecycle_guard.py:2079` | `test_f006_secure_launch.py::test_fail_closed_forged_truthy_mapping_cannot_authorize_start_fail_closed` | Mock makbuz ayrımı yapılmıştır; `UNTRUSTED_SYNTHETIC_INPUT` sınıflandırmasıyla yetkisiz dict ret edilir. Canlı SQLite WAL transactional denetimi A2'ye ertelenmiştir. |
| **NORM-02** | `cgroup.kill` ve `os.killpg` yasağı; yalnızca doğrulanmış `pidfd` ile sinyal | `IMPLEMENTED_SYNTHETIC` | `cgroup_lifecycle_guard.py:165, 2110-2115` | `test_cgroup_lifecycle_guard.py::test_kill_worker_uses_pidfd_when_available`, `test_f007_pids_budgeting.py` | Kod içinde `os.killpg` ve `cgroup.kill` kaldırılmıştır. Canlı `pidfd_send_signal` çekirdek kanıtı `NOT_RUN` (A2 gerektirir). |
| **NORM-03** | Pinned cgroup kimliği `(boot_id, mount_id, cgroup_ino, nonce)` | `IMPLEMENTED_SYNTHETIC` | `secure_launcher_adapter.py:456-487`, `secure_launch_protocol.py:947-1010` | `test_f006_secure_launcher_interface.py::test_fail_closed_identity_aba_inode_divergence` | Pinned tuple ve dirfd sabitleme mock üzerinde doğrulanmıştır; gerçek `open_tree` / `statx` OS kanıtı yoktur. |
| **NORM-04** | Pre-admission soy belirsizliği (`admitted_at_utc IS NULL` crash = `BLOCKED_UNADMITTED_CRASH`) | `IMPLEMENTED_SYNTHETIC` | `secure_launch_protocol.py:1070-1160`, `secure_launcher_adapter.py:404-422` | `test_f006_secure_launch.py::test_fail_closed_crash_before_admission_verification` | `admitted_at` öncesi her çökme terminal `BLOCKED` durumuna geçer. Boş cgroup'un yetim süreç olmadığını kanıtlamayacağı kabul edilmiştir. |
| **NORM-05** | Pre-admission crash kilidi; otomatik `CRASH_ABORTED` yasağı | `IMPLEMENTED_SYNTHETIC` | `secure_launch_protocol.py:1120-1140`, `benchmark_ledger.py:2113` | `test_benchmark_ledger.py::test_c2_t04_case_crashed_between_intent_and_admission_blocked` | Otomatik geçiş engellenmiştir. Canlı supervisor çökme simülasyonu sentetiktir. |
| **NORM-06** | OS güven sınırı önkoşulu (ayrık UID, mount namespace veya daemon) | **`BLOCKED`** | `DEC-0025:§1.4`, `WP7_A1_FINAL_DECISION_PACKAGE.md:§4` | *Test koşulamaz (`NOT_RUN`)* | Mevcut ortamda tüm bileşenler `vest (UID 1000)` olarak koşmaktadır. Ayrık sistem kullanıcısı (`qit_worker`) kurulmamıştır. |
| **NORM-07** | Doğrulanmamış temizlikte fail-closed kilit (`BLOCKED_UNVERIFIED_CLEANUP`) | `IMPLEMENTED_SYNTHETIC` | `cgroup_lifecycle_guard.py:2430-2470`, `benchmark_ledger.py:2400` | `test_benchmark_ledger.py::test_tb01_m1_unverified_cleanup_blocks_recovery` | Sentetik harness üzerinde doğrulanmıştır; canlı OS temizlik kanıtı üretilemez. |
| **NORM-08** | Monotonik durum bütünlüğü ve sıfır tekrar (`max_retries = 0`) | `IMPLEMENTED_SYNTHETIC` | `secure_launch_protocol.py:810-830`, `secure_launcher_adapter.py:303-317` | `test_f006_secure_launcher_interface.py::test_negative_repeated_handshake_rejected_adapter_reuse` | Terminal `BLOCKED` durumundaki adapter/protokol veya harcanmış makbuz tekrar kullanılamaz (`AdapterReuseError`). |
| **NORM-09** | Temizlik kanıtlarının dayanıklı ilişkisel persistence'ı | `IMPLEMENTED_SYNTHETIC` | `trusted_cleanup_proof.py:640-720`, `benchmark_ledger.py:380` | `test_benchmark_ledger.py::test_tb01_m2_valid_synthetic_cleanup_proof_persisted` | SQLite şeması ve doğrulayıcı test edilmiştir; in-band Python yürütülmektedir. |
| **NORM-10** | Temizlik kanıtının atomik tekil tüketimi (`consumed_cleanups`) | `IMPLEMENTED_SYNTHETIC` | `benchmark_ledger.py:2300-2350`, `secure_launcher_adapter.py:116-123` | `test_f006_secure_launcher_interface.py::test_negative_receipt_reuse_rejected` | Tekil tüketim sentetik olarak kanıtlanmıştır; çoklu süreç SQLite locking testi A2 kapsamındadır. |
| **NORM-11** | Yetkilendirme jetonunun korunumu (`consumed_authorizations`) | `IMPLEMENTED_SYNTHETIC` | `benchmark_ledger.py:192-205` | `test_benchmark_ledger.py::test_authorization_single_use` | Tasarım ve sentetik seviyede doğrulanmıştır. |
| **NORM-12** | Canlı tek kullanıcılı ana makinede otomatik kurtarma yasağı | **`BLOCKED`** | `benchmark_ledger.py:2403-2479` | `test_benchmark_ledger.py::test_production_recovery_prohibited` | Üretim kurtarma fonksiyonları fail-closed kilitlidir; `BlockedAutomatedRecoveryError` fırlatır. |
| **F-006** | Pre-admission host yürütme penceresi tecridi (Sync pipe / clone3) | `DESIGN_ONLY` / `OPEN/BLOCKED` | `experiments/m3/secure_launch_protocol.py`, `secure_launcher_adapter.py` | `test_f006_secure_launcher_interface.py` (34 test) | Ayrık C binary'si ve `CLONE_INTO_CGROUP` syscall'u denenmemiştir. 35 OS testi `NOT_RUN`'dır. Mevcut Popen akışı güvensizdir. |
| **F-007** | Descendant / fork-bomb pids bütçelemesi (`pids.max` & `pids.events`) | `IMPLEMENTED_SYNTHETIC` / `REWORK` | `cgroup_lifecycle_guard.py:60-110, 2005-2015`, `guarded_case_runner.py` | `test_f007_pids_budgeting.py` (27 test) | Sentetik ortamda `pids.max` yazımı ve `pids.events` sayaç takibi doğrulanmıştır; gerçek Linux çekirdek taşma deneyi yapılmamıştır. |

---

## 4. PR #130 Güvenlik Sınırları ve Kod Düzeyinde İnceleme Bulguları

PR #130 (`task/129-m3-wp7-f006-secure-launcher-interface`) kod tabanı üzerinde yürütülen teknik incelemede aşağıdaki 6 kritik sınırın mevcut kod satırları, test kanıtları ve açık riskleri denetlenmiştir:

### 4.1 Backend Boolean Sahteciliği (Boolean Spoofing) ve Guard Gating İfadesi
- **Kod İncelemesi ve Satır Referansı:** `experiments/m3/cgroup_lifecycle_guard.py` (satır 2013–2030) içinde yer alan gerçek guard gating ifadesi şöyledir:
  ```python
  # Satır 2013-2030 (cgroup_lifecycle_guard.py)
  if self._launcher_adapter is not None:
      backend = self._launcher_adapter.backend
      if backend.mode == LaunchMode.LEGACY_POPEN and not self._launcher_adapter.is_authorized_for_start:
          raise LegacyLaunchEscapeError(...)
      if (
          getattr(self._launcher_adapter, "allow_synthetic_mode", False)
          or getattr(backend, "is_synthetic_model", False)
          or not getattr(backend, "has_os_proof", False)
          or self.f006_status == FindingStatus.OPEN_BLOCKED.value
      ):
          raise MockBackendEscalationError(
              f"Mock/synthetic launcher adapter '{backend.mode.value}' cannot be executed "
              "in live CgroupV2LifecycleGuard: real OS process, pidfd, and cgroup side-effects "
              "are prohibited for synthetic mock models (A1-F-006: OPEN/BLOCKED; 35 OS tests NOT_RUN)"
          )
  ```
- **Test Kanıtı:** `experiments/m3/test_f006_secure_launcher_interface.py::test_guard_rejects_mock_adapter_before_any_side_effects` (satır 667–695). Bu test, mock adapter verildiğinde guard'ın `self.create_slice(slice_name)` (satır 2045) ve `os.open(slice_fd)` (satır 2050) satırlarına ulaşmadan önce `MockBackendEscalationError` fırlattığını ve disk üzerinde hiçbir dizin oluşturulmadığını (`assert not slice_path.exists()`) sentetik olarak kanıtlar.
- **Açık Risk Sınıflandırması (AÇIK RİSK):** Yalnızca backend'in kendisinin beyan ettiği `has_os_proof` veya `is_synthetic_model` boolean nitelikleri bir donanım veya çekirdek güvenlik sınırı teşkil etmez. Süreç içinde `self.f006_status == 'OPEN/BLOCKED'` kontrolü bir yazılımsal koruma bariyeridir; ancak konfigürasyon nesnesi manipüle edilirse ya da sahte bir backend nesnesi `has_os_proof=True` ve `is_synthetic_model=False` döndürürse, Python düzeyindeki bu koşullu dallanma atlanabilir. Bu durum "kesin garanti" olarak değil, **çekirdek/donanım düzeyinde kanıtlanmamış açık mimari risk** olarak sınıflandırılmıştır.

### 4.2 Sentetik Yol İzolasyonu (`/sys` ve `/proc`) ve Sandbox Yetersizliği
- **Kod İncelemesi ve Satır Referansı:** `experiments/m3/secure_launcher_adapter.py` (satır 320–329):
  ```python
  # Satır 320-329 (secure_launcher_adapter.py)
  if self._allow_synthetic_mode:
      raw_path_str = str(request.slice_dir)
      if raw_path_str.startswith("/sys") or raw_path_str.startswith("/proc"):
          self._protocol._fail_closed(
              SecureLaunchState.BLOCKED_PRE_ADMISSION_ERROR,
              f"Mock isolation violation: synthetic mode cannot target real host OS path '{raw_path_str}'",
          )
          raise SecureLauncherAdapterError(...)
  ```
- **Açık Risk Sınıflandırması (AÇIK RİSK):** Bu kontrol yalnızca ham dizge öneki (`str.startswith('/sys')`, `startswith('/proc')`) denetimidir.
  1. Sembolik bağlar (symlink, örn. `/tmp/symlink_to_cgroup`),
  2. Göreli yol aşımı (`..`, path traversal),
  3. Bind mount dizinleri,
  4. Alternatif cgroup montaj noktaları (`/cgroup2`, özel mount noktaları) bu kontrolü kolaylıkla atlatabilir.
  5. `os.path.realpath` eklenmiş olsa dahi, bu dosya sistemi montaj doğrulamasının (`statfs` / `cgroup2fs magic 0x63677270`) yerini tutamaz.
  **Sonuç:** Bu önek denetimi güvenilir bir sandbox DEĞİLDİR. Sentetik mock modunun güvenli sayılabilmesi için yegâne geçerli hedef **saf bellek içi (in-memory) mock nesneleri** veya **konak dosya sisteminden tamamen yalıtılmış açık test harness düzenekleridir**.

### 4.3 Bağımsız Adaptörde Sahte Limit Dosyaları Riski (ext4/tmpfs)
- **Kod İncelemesi ve Satır Referansı:** `experiments/m3/secure_launcher_adapter.py` içindeki `_verify_limits_on_disk` metodu (satır 500–521), `slice_dir` altındaki `memory.max`, `memory.swap.max` ve `pids.max` dosyalarını düz metin (`read_text()`) olarak okuyup beklenen tam sayı değerleriyle karşılaştırmaktadır.
- **Açık Risk Sınıflandırması (OPEN / NOT_PROVEN):**
  1. `SecureLauncherLifecycleAdapter` tek başına (standalone) kullanıldığında, `slice_dir`'in dosya sistemi türünü denetlemez. Sıradan bir `ext4` veya `tmpfs` dizini içine elle konulmuş metin dosyaları (`pids.max` içine `64` yazılması) adaptör tarafından geçerli limit kanıtı olarak kabul edilir.
  2. `CgroupV2LifecycleGuard.create_slice` aşamasında yer alan montaj kontrolleri yalnızca guard ile entegre kullanımda çağrılır; standalone kullanımda bu koruma tamamen devre dışıdır.
  3. Kaldı ki, entegre akıştaki `create_slice` denetimlerinin dahi A1 aşamasında gerçek bir Linux çekirdeği üzerinde doğrulanmış hiçbir canlı OS kanıtı (`PROVEN_OS_EVIDENCE`) bulunmamaktadır (35 OS testi `NOT_RUN`). Dolayısıyla bu risk **OPEN / NOT_PROVEN** olarak sınıflandırılmıştır.

### 4.4 In-Memory Makbuz Tüketimi vs. Dayanıklı SQLite Defter Kontratı
- **Kod İncelemesi ve Satır Referansı:** `experiments/m3/secure_launcher_adapter.py` (satır 116–123 ve 311–317) içinde yer alan makbuz tüketim mekanizması:
  ```python
  # Satır 116-123 & 311-317 (secure_launcher_adapter.py)
  _CONSUMED_RECEIPT_REGISTRY: set[str] = set()
  ...
  if receipt_id in _CONSUMED_RECEIPT_REGISTRY:
      raise AdapterReuseError(f"Receipt reuse prohibited: receipt '{receipt_id}' has already been consumed...")
  _CONSUMED_RECEIPT_REGISTRY.add(receipt_id)
  ```
- **Açık Risk Sınıflandırması (AÇIK RİSK):** Süreç içi `_CONSUMED_RECEIPT_REGISTRY` yapısı Python çalışma zamanının bellek alanındaki bir `set` kümesidir.
  1. Süreç çöktüğünde veya yeniden başlatıldığında sıfırlanır;
  2. Çoklu süreç veya dağıtık işçi ortamında süreçler arasında paylaşılmaz.
  3. Bu mekanizma NORM-08/NORM-10 anlamında **dayanıklı (durable) tekil kullanım kanıtı oluşturmaz**.
- **Üretim Kontratı Ayrımı:** Gerçek dayanıklı tekil kullanım koruması, `BenchmarkLedger` içindeki SQLite `consumed_cleanups` ve `consumed_authorizations` tablolarının `BEGIN IMMEDIATE` / `WAL` kısıtlarına dayalıdır. Bu ilişki **önerilen üretim kontratı (PROPOSED_PRODUCTION_CONTRACT)** statüsündedir; A1 aşamasında `SecureLauncherLifecycleAdapter` ile SQLite defteri arasında canlı, eş zamanlı bir entegrasyon testi **yapılmamıştır (`INTEGRATION_NOT_PERFORMED`)**.

### 4.5 PIDfd ve Starttime Doğrulaması (PID Reuse Koruması)
- **Kod İncelemesi ve Satır Referansı:** `experiments/m3/secure_launcher_adapter.py` (satır 522–541):
  Korumalı modda (`allow_synthetic_mode=False`), `_resolve_starttime` metodu `starttime_getter` parametresinin `None` dönmesi veya sağlanmaması durumunda `handle.starttime` beyanına geri dönmeyi kesinlikle yasaklar ve `PIDReuseDetectedError` fırlatır (`test_negative_missing_starttime_rejected_in_protected_mode`).
- **Sınır:** Mock ortamda sentetik testler başarılıdır; ancak canlı Linux çekirdeğinde `/proc/[pid]/stat` 22. alanının (starttime) jiffies/clock ticks ayrıştırması A2 aşamasına ertelenmiştir.

### 4.6 Mock-to-Live Yükseltme (Escalation) Bariyeri ve Gözlemlenen Sınır
- **Kod İncelemesi ve Sentetik Test Kanıtı:** PR #130 commit `75d9fd3` ile `run_guarded_worker` girişindeki tecrit denetimi (satır 2013–2030) `create_slice` (satır 2045) öncesine taşınmıştır. Bu davranış, `test_guard_rejects_mock_adapter_before_any_side_effects` testinde **yalnızca mevcut sentetik test senaryosunda kullanılan mock adaptör (`MockPreExecPipeLauncherBackend` ile `allow_synthetic_mode=True`) ve belirli guard konfigürasyonu (`self.f006_status == 'OPEN/BLOCKED'`) için** gözlemlenmiş bir fail-closed sonucudur (disk üzerinde `slice_dir` oluşturulmamış ve `pidfd` açılmamıştır).
- **Açık Sınır ve Tutarlılık (RISK-A1-01 ile Uyum):** Bu durum tüm sahte backend'ler veya işletim sistemi ortamları için mutlak bir tecrit garantisi DEĞİLDİR. §4.1 ve `RISK-A1-01` kapsamında açıklandığı üzere: Guard konfigürasyonu manipüle edilirse ya da sahte bir adaptör `allow_synthetic_mode=False` altında sahte boolean nitelikleri (`has_os_proof=True`, `is_synthetic_model=False`) üretirse, Python düzeyindeki yazılımsal koşullu kontrol çekirdek/donanım düzeyinde bir engel oluşturamaz. Çekirdek düzeyinde ayrık bir sistem kullanıcısı (`qit_worker`) veya mount namespace bulunmadığı sürece konak ortamından tam izolasyon sağlanamaz (NORM-06 strictly `BLOCKED`).

---

## 5. İzinli Sentetik Test Koşuları ve Doğrulama Kanıtları

A1 aşamasında izin verilen sentetik test paketleri yerel çalışma ağacında çalıştırılmış ve tam başarı elde edilmiştir. Canlı OS, cgroup, root veya harici ağ testi çalıştırılmamıştır.

### 5.1 Test Koşum Sonuçları ve Kapsam Ayrımı

> [!NOTE]
> **74 vs. 143 Guard Testi ve Raporlama Ayrımı:**
> PR #130 inceleme raporunda `test_cgroup_lifecycle_guard.py` için 143 test raporlanırken, audit hazırlık ilk taslağında 74 test yer almıştır:
> - **74 Testlik Sayım:** Belirli bir pytest test seçimi/komut parametresi kanıtı bulunmadığından, **geçmiş raporlamadaki sınırlı bir yerel alt küme koşusu** olarak etiketlenmiştir.
> - **143 Testlik Sayım:** `experiments/m3/test_cgroup_lifecycle_guard.py` modülü bütünüyle çalıştırıldığında pytest tarafından toplanan (collected) tam test sayısıdır (yerel doğrulamada 143 testin tamamı 1.06 saniyede PASS vermiştir).
> - **475 PASS Bildirimi:** Toplam 475 testlik (105 A1 sentetik + 143 guard regresyon + 227 defter) sonuç, **yalnızca geliştirici ajan (Codex/Antigravity) tarafından bildirilen yerel sentetik test koşusudur**; bağımsız veya harici bir denetçi tarafından çalıştırılmış bir doğrulama değildir.

| Test Paketi / Modülü | İlgili PR / Bileşen | Çalıştırılan Komut | Test Sayısı | Sonuç (Ajan Yerel Koşusu) | Süre |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `experiments/m3/test_f007_pids_budgeting.py` | PR #126 | `python3 -m pytest -v experiments/m3/test_f007_pids_budgeting.py` | 27 | **27 PASS / 0 FAIL** | 0.08 s |
| `experiments/m3/test_f006_secure_launch.py` | PR #128 | `python3 -m pytest -v experiments/m3/test_f006_secure_launch.py` | 44 | **44 PASS / 0 FAIL** | 0.11 s |
| `experiments/m3/test_f006_secure_launcher_interface.py` | PR #130 | `python3 -m pytest -v experiments/m3/test_f006_secure_launcher_interface.py` | 34 | **34 PASS / 0 FAIL** | 0.15 s |
| **Toplam A1 Sentetik Testleri** | **#126 + #128 + #130** | `python3 -m pytest experiments/m3/test_f007_*.py experiments/m3/test_f006_*.py` | **105** | **105 PASS / 0 FAIL** | **0.15 s** |
| `experiments/m3/test_cgroup_lifecycle_guard.py` (Tam Modül) | Regresyon / M3 Guard | `python3 -m pytest -q experiments/m3/test_cgroup_lifecycle_guard.py` | 143 | **143 PASS / 0 FAIL** | 1.06 s |
| `experiments/m3/test_benchmark_ledger.py` | Regresyon / Defter | `python3 -m pytest -q experiments/m3/test_benchmark_ledger.py` | 227 | **227 PASS / 0 FAIL** | 11.88 s |
| **Ajan Tarafından Bildirilen Yerel Paket (Tam Modül)** | **M3 Bütünlüğü** | *Ajan yerel regresyon paketi (105 + 143 + 227)* | **475** | **475 PASS / 0 FAIL** | **13.09 s** |
| *(Geçmiş Raporlamadaki Sınırlı Koşu)* | *Geçmiş Sınırlı Alt Küme* | *(105 + 74 + 227)* | *406* | *406 PASS / 0 FAIL* | *13.85 s* |

*Ajan yerel koşusunda hiçbir test atlanmamış (0 SKIP), hiçbir test başarısız olmamıştır (0 FAIL).*

### 5.2 Test Kanıtlarının Kapsam Sınırı

> [!WARNING]
> Yukarıdaki 475 (veya geçmiş sınırlı koşudaki 406) testin `PASS` sonucu, **yalnızca ajan tarafından yerel geliştirme ortamında çalıştırılan sentetik testler, mock fixture'lar ve in-process Python çalışma zamanı ile sınırlıdır**. Bu sonuçlar bağımsız olarak yürütülmüş bir dış denetim kanıtı, genel bir işletim sistemi (OS) güvenlik onayı veya çekirdek düzeyinde tecrit doğrulaması DEĞİLDİR. 35 canlı OS testi strictly **`NOT_RUN`** durumundadır.

---

## 6. Önerilen PR Birleşme Sırası ve Topoloji Tavsiyesi

> [!IMPORTANT]
> Bu bölüm bir PR onaylama (`ACCEPT`) veya birleştirme (`merge`) eylemi değildir. Bağımsız denetçi ve insan operatörün değerlendirmesine sunulan **teknik öneridir**.

Bölüm 2'de kanıtlanan kod bağımlılıkları ve git commit geçmişi doğrultusunda, bağımsız denetim ve insan operatör onayı sonrasında izlenmesi önerilen birleşme sırası şöyledir:

1. **Adım 1: PR #126 (`task/123-m3-wp7-f007-pids-budgeting` → `main`)**
   - **Gerekçe:** F-007 bütçeleme altyapısını ve `CgroupGuardConfig.expected_pids_max` alanlarını sisteme kazandırır. Bağımsızdır, doğrudan `main` üzerine temiz birleşir.
2. **Adım 2: PR #128 (`task/123-m3-wp7-f006-secure-launch` → `main`)**
   - **Gerekçe:** `task/123-m3-wp7-f006-secure-launch` dalı zaten PR #126'nın commit'lerini taban almıştır. PR #126 `main`e girdikten sonra PR #128 doğrudan `main` üzerine çakışmasız fast-forward/rebase olur ve F-006 el sıkışma durum makinesini ekler.
3. **Adım 3: PR #130 (`task/129-m3-wp7-f006-secure-launcher-interface` → `main`)**
   - **Gerekçe:** PR #130 şu an GitHub üzerinde PR #128 dalını hedeflemektedir. PR #128 `main`e birleştikten sonra PR #130'un hedef dalı `main` olarak güncellenir ve adaptör arayüzü ana hatta dahil edilir.

---

## 7. Mevcut Kodda Çözülmemiş Açık Riskler Tablosu (OPEN RISKS)

Aşağıdaki tablo, mevcut kod tabanında çözülmemiş, sentetik mock sınırlarının ötesine geçemeyen ve bağımsız denetçinin dikkatine sunulan açık mimari ve işletim sistemi risklerini listeler:

| Risk Kimliği | Alan / Norm | Tanım | Durum | Mevcut Kod / Mimari Sınır |
| :--- | :--- | :--- | :--- | :--- |
| **RISK-A1-01** | §4.1 / Boolean Spoofing | Backend-reported booleans (`has_os_proof`, `is_synthetic_model`) | **OPEN** | Yalnızca Python nesne niteliğine dayalıdır. Yazılımsal `f006_status` kontrolü donanım/çekirdek güven sınırı oluşturmaz. |
| **RISK-A1-02** | §4.2 / Path Sandbox | Sentetik mod yol denetimi (`/sys`, `/proc` prefix) | **OPEN** | Yalnızca `startswith` dizge kontrolüdür; symlink, `..`, bind mount ve alternatif cgroup yollarını kapsamaz. |
| **RISK-A1-03** | §4.3 / Fake Limit Files | Standalone adaptörün ext4/tmpfs limit dosyalarını kabulü | **OPEN / NOT_PROVEN** | `_verify_limits_on_disk` dosya sistemi büyü sayısını (`cgroup2fs 0x63677270`) denetlemez. Entegre akışta da canlı OS kanıtı yoktur. |
| **RISK-A1-04** | §4.4 / Receipt Persistence | `_CONSUMED_RECEIPT_REGISTRY` in-memory tekil tüketim | **OPEN** | Python süreç içi `set` kümesidir; çökme/restart ve çoklu süreçte dayanıklı değildir. SQLite entegrasyonu henüz icra edilmemiştir. |
| **RISK-A1-05** | NORM-06 / Host Security | Tek kullanıcılı çalışma ortamı (`vest`, UID 1000) | **BLOCKED** | Ayrık sistem kullanıcısı (`qit_worker`) veya mount namespace kurulmamıştır; SQLite ve cgroup manipülasyon riski mevcuttur. |
| **RISK-A1-06** | A1-F-006 / Pre-admission | Host yürütme penceresi (pre-admission fork-bomb) | **OPEN / BLOCKED** | Mevcut `subprocess.Popen` akışında süreç cgroup'a eklenene kadar konak makinede fork yapabilir. Ayrık C binary'si yoktur. |
| **RISK-A1-07** | A1-F-007 / Pids Accounting | Linux cgroup v2 pids controller iş parçacığı sayımı | **REWORK / UNVERIFIED** | Çekirdek her thread'i (`task_struct`) PID sayar. CP-SAT ve OpenBLAS thread patlamaları gerçek QPU/sunucu ortamında test edilmemiştir. |
| **RISK-A1-08** | NORM-10 / Durable Contract | SQLite defter makbuz tekil tüketimi canlı entegrasyonu | **PROPOSED_CONTRACT** | SQLite `consumed_cleanups` şeması mevcuttur fakat `SecureLauncherLifecycleAdapter` ile canlı çalışma zamanı entegrasyonu icra edilmemiştir. |
| **RISK-A1-09** | NORM-12 / Recovery | Canlı tek kullanıcılı ana makinede otomatik kurtarma | **BLOCKED** | Otomatik kurtarma fail-closed olarak kilitlidir; `BlockedAutomatedRecoveryError` fırlatır. İnsan operatör müdahalesi gerektirir. |
| **RISK-A1-10** | Dış Denetim | Gerçek bağımsız üçüncü taraf denetimi | **NOT_PERFORMED** | Harici profesyonel güvenlik/audit denetimi henüz icra edilmemiştir. Ajan raporu yalnızca hazırlık niteliğindedir. |
| **RISK-A1-11** | Canlı OS Testleri | 35 negatif ve canlı işletim sistemi testi | **NOT_RUN** | Canlı root, cgroup v2, namespace veya clone3 testi çalıştırılmamıştır. |
| **RISK-A1-12** | İleri Aşamalar | A2–A5 yetki kapıları | **NOT_AUTHORIZED** | A2 (ayrık C launcher prototipi ve kısıtlı OS testleri) ve sonraki aşamalara geçiş kesinlikle yetkisizdir. |

---

## 8. PR #130 Karşıt (Adversarial) İnceleme Bulguları ve PR #132 REWORK Girdileri ile Çapraz Bağlantılar

Bu rapordaki tespitler, PR #130 üzerinde gerçekleştirilen adversarial statik inceleme bulguları ([PR #130 Yorumu #6741993880](https://github.com/itopall/QIT/pull/130#issuecomment-6741993880)) ve PR #132 üzerindeki inceleme geri bildirimleri ([PR #132 REWORK Yorumu #6742089849](https://github.com/itopall/QIT/pull/132#issuecomment-6742089849), [PR #132 Review 2 Yorumu #6743094828](https://github.com/itopall/QIT/pull/132#issuecomment-6743094828)) ile doğrudan uyumludur:
1. **In-Memory Defter Makbuzu Tekil Tüketim Sınırı (NORM-08 / NORM-10):** §4.4 ve RISK-A1-04 ile eşleşmektedir (PR #130 Yorumu #6741993880 Madde 1).
2. **Yalnızca Dosya Okumasına Dayalı Limit Doğrulaması ve Dosya Sistemi Büyü Sayısı (F-007 / NORM-03):** §4.3 ve RISK-A1-03 ile eşleşmektedir (PR #130 Yorumu #6741993880 Madde 2).
3. **Canlı Koruma Girişinde Fail-Closed Mock Tecridi ve Sentetik/Canlı Kod Dallanması:** §4.1, §4.6 ve RISK-A1-01 ile eşleşmektedir (PR #130 Yorumu #6741993880 Madde 3).

---

## 9. Bağımsız Denetçi İçin İnceleme Soruları ve A2 Yetki Kapısı Önkoşulları

### 9.1 Bağımsız Denetçi İnceleme Soruları
1. **Ayrık C Launcher Binary Mimarisi:** Sentetik aşamada modellenen pre-exec sync barrier (`sync_pipe`) ve `CLONE_INTO_CGROUP` mekanizması, Python çalışma zamanının başlatılması öncesinde işletim sistemi düzeyinde bağımsız bir C/Rust binary'si olarak derlenip statik olarak bağlanabilir mi?
2. **Ayrık Kullanıcı Güven Sınırı (NORM-06):** Tek kullanıcılı geliştirme ortamında (`vest`), işçi süreçlerinin `qit_worker` kullanıcısı altında çalıştırılması için gerekli `sudo` / `polkit` yetki delegasyonu kurumsal güvenlik politikalarına uygun mudur?
3. **Pids Sayımı Çekirdek Davranışı:** Linux cgroup v2 pids controller'ının her iş parçacığını (`task_struct`) bir PID olarak sayması karşısında, OR-Tools CP-SAT ve OpenBLAS iş parçacığı patlamalarını engellemek için önerilen formül (`pids.max = worker_threads + runtime_overhead + safety_margin`) yeterli midir?

### 9.2 A2 Yetki Kapısı Önkoşulları (A2 Strictly NOT_AUTHORIZED)
Aşama A2'ye (Ayrık C binary'si prototipi ve kısıtlı OS testleri) geçilebilmesi için:
1. Gerçek bağımsız dış denetçinin (Third-Party Independent Auditor) bu hazırlık raporunu incelemesi ve resmi audit raporunu sunması,
2. İnsan operatörün ve ChatGPT koordinatörünün A1 paketini ve audit raporunu resmi olarak onaylaması (`ACCEPT`),
3. DEC-0025 karar taslağının nihai onay alması,
4. Ayrık sistem kullanıcısı (`qit_worker`) veya mount namespace sandbox mimarisinin karara bağlanması şarttır.
*Bu şartlar sağlanmadan A2 yetki kapısı açılamaz.*

---

*Bu rapor, QIT Proje Pusulası ve Çoklu Ajan Çalışma İlkeleri (AGENTS.md) doğrultusunda hazırlanmıştır. Kod veya durum tahrifatı içermez.*
