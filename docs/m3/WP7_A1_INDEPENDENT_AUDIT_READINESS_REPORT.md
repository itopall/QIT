# [M3/WP7][A1] PR #126 / #128 / #130 Bağımsız Denetim ve Audit Hazırlık Raporu (WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT)

- **Belge Kimliği:** `WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT`
- **Tarih:** 2026-11-09
- **Yetki ve Rol:** Antigravity (Uygulama ve Statik Güvenlik Denetimi)
- **Kapsam:** QIT Milestone M3 / Workstream WP7 Aşama A1 sentetik katmanında bekleyen üç Taslak PR (#126, #128, #130) için bağımsız audit hazırlığı, bağımlılık topolojisi ve güvenlik kanıt matrisi.
- **İlişkili GitHub Issue:** [Issue #131](https://github.com/itopall/QIT/issues/131)
- **İlişkili Taslak PR'lar:**
  - [PR #126](https://github.com/itopall/QIT/pull/126) (`task/123-m3-wp7-f007-pids-budgeting` → `main`)
  - [PR #128](https://github.com/itopall/QIT/pull/128) (`task/123-m3-wp7-f006-secure-launch` → `main`)
  - [PR #130](https://github.com/itopall/QIT/pull/130) (`task/129-m3-wp7-f006-secure-launcher-interface` → `task/123-m3-wp7-f006-secure-launch`)
- **Durum:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`

---

## 1. Yönetici Özeti ve Katı Yetki Sınırları

Bu rapor, QIT M3/WP7 A1 araştırma hattında açık bulunan üç Taslak PR'ın kod, test ve dokümantasyon bütünlüğünü dış ve bağımsız denetçiler için şeffaf, doğrulanabilir ve eksiksiz bir teknik temele oturtmak amacıyla hazırlanmıştır.

### Katı Yasaklar ve Değişmez Durumlar
1. **Merge ve Yetki Yasağı:** Bu çalışma bir PR onaylama (`ACCEPT`) veya merge işlemi değildir. Hiçbir PR merge edilmemiş, hiçbir dal doğrudan `main`e gönderilmemiştir. Otomatik merge yasaktır; tüm PR'lar `Draft` (Taslak) durumundadır.
2. **Gerçek OS İşlemleri Yasağı:** Canlı root, UID geçişi, gerçek cgroup hiyerarşisi oluşturma, Linux montaj ad alanı (`mount namespace`), ACL veya gerçek ayrık C launcher (`clone3`) çağrısı yapılmamıştır.
3. **35 OS Testi Durumu:** 35 canlı OS testi strictly **`NOT_RUN`** durumundadır.
4. **Bulgu Durumları:**
   - **A1-F-006 (Pre-admission fork-to-exec yürütme penceresi):** strictly **`OPEN / BLOCKED`**
   - **A1-F-007 (Descendant fork-bomb ve pids bütçelemesi):** strictly **`REWORK`**
   - **NORM-06 / NORM-12 (İşletim sistemi güven sınırı & canlı otomatik kurtarma):** strictly **`BLOCKED`**
5. **Sentetik Mock vs. Gerçek Kanıt Ayrımı:** Mock veya sentetik testlerin `PASS` alması hiçbir koşulda çekirdek düzeyinde doğrulanmış işletim sistemi kanıtı (`PROVEN_OS_EVIDENCE`) olarak sunulamaz.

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

## 4. PR #130 Güvenlik Sınırları Adversarial Statik İnceleme Bulguları

PR #130 (`task/129-m3-wp7-f006-secure-launcher-interface`) kod tabanı üzerinde yürütülen karşıt (adversarial) statik incelemede aşağıdaki 6 kritik sınır denetlenmiştir:

### 4.1 `has_os_proof` ve Adaptör Boolean Sahteciliği (Boolean Spoofing)
- **Denetim:** Bir istemcinin `backend.has_os_proof = True` veya `is_synthetic_model = False` sahte nitelikleri taşıyan nesneler enjekte ederek canlı korumaya sızıp sızamayacağı incelendi.
- **Bulgu & Güvence:** `CgroupV2LifecycleGuard.run_guarded_worker` girişinde (satır 2020–2030), yalnızca backend nitelikleri değil, aynı zamanda supervisor'ın kanonik `self.f006_status == 'OPEN/BLOCKED'` kuralı da zorunlu kılınmıştır. Bu sayede sahte boolean sağlansa dahi süreç derhal `MockBackendEscalationError` ile durdurulur; hiçbir `slice_dir` oluşturulamaz ve `pidfd` açılamaz.

### 4.2 `allow_synthetic_mode` İzolasyon Sınırı
- **Denetim:** `allow_synthetic_mode=True` bayrağının canlı koruma ortamına sızdırılması riski.
- **Bulgu & Güvence:**
  1. `SecureLauncherLifecycleAdapter.execute_launch_handshake` içinde (satır 320–329) sentetik modun `/sys` veya `/proc` yollarını hedeflemesi kesin olarak engellenmiş, `SecureLauncherAdapterError` fırlatılmıştır.
  2. `CgroupV2LifecycleGuard.run_guarded_worker` girişinde (satır 2021) `getattr(adapter, 'allow_synthetic_mode', False)` kontrolü ile sentetik adaptörlerin canlı guard altında yürütülmesi engellenmiştir.

### 4.3 Sahte Cgroup Dizin Yolu (Fake Cgroup Path)
- **Denetim:** Adaptörün disk limit doğrulaması yaparken (`_verify_limits_on_disk`) hedef dizinin gerçekten `cgroup2fs` olup olmadığını denetleyip denetlemediği.
- **Bulgu:** `_verify_limits_on_disk` metodu hedef dizindeki dosyaları yalnızca metin olarak okumaktadır; dosya sistemi büyü sayısını (`fstatfs` / `0x63677270`) denetlemez. Ancak `CgroupV2LifecycleGuard.create_slice` aşamasında `enforce_cgroup2` devrede olduğu için entegre akışta korunur. Adaptörün tek başına kullanımında bu sınır bir risk olarak not edilmiş ve PR #130'a yorum olarak iletilmiştir.

### 4.4 Defter Makbuzu Bütünlüğü ve In-Memory Tüketim Sınırı (NORM-01 / NORM-10)
- **Denetim:** `durable_ledger_proof` parametresine sahte dict verilmesi veya aynı makbuzun mükerrer kullanılması.
- **Bulgu & Güvence:**
  1. Çağrıcı tarafından elle oluşturulan sözlükler (`Mapping`) `UNTRUSTED_SYNTHETIC_INPUT` olarak işaretlenir; `_durable_ledger_verified = False` kalır ve `authorize_start()` fail-closed reddeder.
  2. `_CONSUMED_RECEIPT_REGISTRY: set[str]` yapısı Python süreç içi tekil tüketimi sağlar (`test_negative_receipt_reuse_rejected`). Ancak süreç yeniden başlatıldığında sıfırlanacağı için, kalıcı engellemenin SQLite `consumed_cleanups` seviyesinde kalması gerektiği audit notu olarak belgelenmiştir.

### 4.5 PIDfd ve Starttime Doğrulaması (PID Reuse Koruması)
- **Denetim:** Sürecin ölmesi ve PID'in yeniden tahsis edilmesi durumunda sahte starttime kabulü.
- **Bulgu & Güvence:** Korumalı modda (`allow_synthetic_mode=False`), `_resolve_starttime` metodu `starttime_getter` parametresinin `None` dönmesi veya verilmemesi durumunda `handle.starttime` beyanına geri dönmeyi kesinlikle yasaklamış, `PIDReuseDetectedError` fırlatmıştır (`test_negative_missing_starttime_rejected_in_protected_mode`).

### 4.6 Mock-to-Live Yükseltme (Escalation) Engeli
- **Bulgu & Güvence:** PR #130 commit `75d9fd3` ile `run_guarded_worker` başındaki tecrit denetimi en üste taşınmıştır. Mock adaptör tespit edildiğinde disk üzerinde hiçbir iz bırakılmadan (`slice_dir` oluşturulmadan) fail-closed sonlanma garanti altına alınmıştır (`test_guard_rejects_mock_adapter_before_any_side_effects`).

---

## 5. İzinli Sentetik Test Koşuları ve Doğrulama Kanıtları

A1 aşamasında izin verilen sentetik test paketleri yerel çalışma ağacında çalıştırılmış ve tam başarı elde edilmiştir. Canlı OS, cgroup veya harici ağ testi çalıştırılmamıştır.

### 5.1 Test Koşum Sonuçları Özeti

| Test Paketi / Modülü | İlgili PR | Çalıştırılan Komut | Test Sayısı | Sonuç | Süre |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `experiments/m3/test_f007_pids_budgeting.py` | PR #126 | `python3 -m pytest -v experiments/m3/test_f007_pids_budgeting.py` | 27 | **27 PASS / 0 FAIL** | 0.08 s |
| `experiments/m3/test_f006_secure_launch.py` | PR #128 | `python3 -m pytest -v experiments/m3/test_f006_secure_launch.py` | 44 | **44 PASS / 0 FAIL** | 0.11 s |
| `experiments/m3/test_f006_secure_launcher_interface.py` | PR #130 | `python3 -m pytest -v experiments/m3/test_f006_secure_launcher_interface.py` | 34 | **34 PASS / 0 FAIL** | 0.15 s |
| **Toplam A1 Sentetik Testleri** | **#126 + #128 + #130** | `python3 -m pytest experiments/m3/test_f007_*.py experiments/m3/test_f006_*.py` | **105** | **105 PASS / 0 FAIL** | **0.15 s** |
| `experiments/m3/test_cgroup_lifecycle_guard.py` | Regresyon | `python3 -m pytest -q experiments/m3/test_cgroup_lifecycle_guard.py` | 74 | **74 PASS / 0 FAIL** | 1.82 s |
| `experiments/m3/test_benchmark_ledger.py` | Regresyon | `python3 -m pytest -q experiments/m3/test_benchmark_ledger.py` | 227 | **227 PASS / 0 FAIL** | 11.88 s |
| **Toplam Doğrulanan Paket** | **M3 Bütünlüğü** | *Bileşik regresyon paketi* | **406** | **406 PASS / 0 FAIL** | **13.85 s** |

*Hiçbir test atlanmamış (0 SKIP), hiçbir test başarısız olmamıştır (0 FAIL).*

---

## 6. Önerilen PR Birleşme Sırası ve Topoloji Tavsiyesi

> [!IMPORTANT]
> Bu bölüm bir PR onaylama (`ACCEPT`) veya birleştirme (`merge`) eylemi değildir. Bağımsız denetçi ve insan operatörün değerlendirmesine sunulan **teknik öneridir**.

Bölüm 2'de kanıtlanan kod bağımlılıkları ve git commit geçmişi doğrultusunda, insan operatör incelemesi sonrasında izlenmesi önerilen birleşme sırası şöyledir:

1. **Adım 1: PR #126 (`task/123-m3-wp7-f007-pids-budgeting` → `main`)**
   - **Gerekçe:** F-007 bütçeleme altyapısını ve `CgroupGuardConfig.expected_pids_max` alanlarını sisteme kazandırır. Bağımsızdır, doğrudan `main` üzerine temiz birleşir.
2. **Adım 2: PR #128 (`task/123-m3-wp7-f006-secure-launch` → `main`)**
   - **Gerekçe:** `task/123-m3-wp7-f006-secure-launch` dalı zaten PR #126'nın commit'lerini taban almıştır. PR #126 `main`e girdikten sonra PR #128 doğrudan `main` üzerine çakışmasız fast-forward/rebase olur ve F-006 el sıkışma durum makinesini ekler.
3. **Adım 3: PR #130 (`task/129-m3-wp7-f006-secure-launcher-interface` → `main`)**
   - **Gerekçe:** PR #130 şu an GitHub üzerinde PR #128 dalını hedeflemektedir. PR #128 `main`e birleştikten sonra PR #130'un hedef dalı `main` olarak güncellenir ve adaptör arayüzü ana hatta dahil edilir.

---

## 7. Bağımsız Denetçi İçin İnceleme Soruları, Açık Riskler ve Yetki Kapıları

Bağımsız denetçinin (Independent Auditor) ve insan operatörün A1 aşamasını kapatıp A2 aşamasına geçmeden önce yanıtlaması gereken temel teknik sorular ve riskler:

### 7.1 Bağımsız Denetçi İnceleme Soruları
1. **Ayrık C Launcher Binary Mimarisi:** Sentetik aşamada modellenen pre-exec sync barrier (`sync_pipe`) ve `CLONE_INTO_CGROUP` mekanizması, Python çalışma zamanının başlatılması öncesinde işletim sistemi düzeyinde bağımsız bir C/Rust binary'si olarak derlenip statik olarak bağlanabilir mi?
2. **Ayrık Kullanıcı Güven Sınırı (NORM-06):** Tek kullanıcılı geliştirme ortamında (`vest`), işçi süreçlerinin `qit_worker` kullanıcısı altında çalıştırılması için gerekli `sudo` / `polkit` yetki delegasyonu kurumsal güvenlik politikalarına uygun mudur?
3. **Pids Sayımı Çekirdek Davranışı:** Linux cgroup v2 pids controller'ının her iş parçacığını (`task_struct`) bir PID olarak sayması karşısında, OR-Tools CP-SAT ve OpenBLAS iş parçacığı patlamalarını engellemek için önerilen formül (`pids.max = worker_threads + runtime_overhead + safety_margin`) yeterli midir?

### 7.2 Açık Kalan Mimari Riskler
- **GAP-C5.2-01 (Kalıcı Kimlik Bağlama):** Üretim ortamında `authorization_id` üretecek bağımsız bir signing authority servisi henüz mevcut değildir (DEC-0025 draft durumundadır).
- **Ayrık UID Yokluğu:** İşçi süreçleri supervisor ile aynı UID (1000) altında çalıştığı sürece SQLite veritabanı dosyasının (`budget.sqlite3`) doğrudan manipülasyon riski teorik olarak devam eder.
- **Pre-admission Fork Açığı:** Standart `subprocess.Popen` akışında süreç cgroup'a eklenene kadar ana makinede serbestçe fork yapabilir (F-006 açık ve engellidir).

### 7.3 A2 Yetki Kapısı Önkoşulları
Aşama A2'ye (Ayrık C binary'si prototipi ve kısıtlı OS testleri) geçilebilmesi için:
1. İnsan operatörün ve ChatGPT koordinatörünün A1 paketini ve bu audit raporunu resmi olarak onaylaması (`ACCEPT`),
2. DEC-0025 karar taslağının nihai onay alması,
3. Ayrık sistem kullanıcısı (`qit_worker`) veya mount namespace sandbox mimarisinin karara bağlanması şarttır.

---

*Bu rapor, QIT Proje Pusulası ve Çoklu Ajan Çalışma İlkeleri (AGENTS.md) doğrultusunda hazırlanmıştır. Kod veya durum tahrifatı içermez.*
