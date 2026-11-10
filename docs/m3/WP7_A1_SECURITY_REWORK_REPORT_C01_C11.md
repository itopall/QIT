# WP7 A1 — Claude/ChatGPT Bulguları Güvenlik REWORK Raporu (C-01..C-11)

**Belge Kimliği:** `docs/m3/WP7_A1_SECURITY_REWORK_REPORT_C01_C11.md`  
**İlgili GitHub Issue:** [Issue #141](https://github.com/itopall/QIT/issues/141)  
**Kaynak Denetim:** Issue #140 Claude karşıt statik denetim raporu ve ChatGPT doğrulama yorumu  
**Uygulayıcı:** Google Antigravity (2026-11-10)  
**Çalışma Ağacı ve Dal:** `/home/vest/QIT-worktrees/task-141-m3-wp7-a1-security-rework` (`task/141-m3-wp7-a1-security-rework`)  
**Temel Stacked PR:** PR #130 (`task/129-m3-wp7-f006-secure-launcher-interface`, HEAD `767ef61`)  
**Kanonik Statü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` (Değişmez, Korunur)

---

## 1. Yetki Sınırları ve Korunan Kapılar

Bu çalışma, Kullanıcı tarafından Issue #141 kapsamında verilen teknik REWORK talimatına istinaden yapılmıştır:
- **Otomatik Onay Yok:** A1 gate onaylanmamıştır veya kapatılmamıştır (`PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`).
- **Dış Denetim Durumu:** `INDEPENDENT_AUDIT_NOT_PERFORMED` geçerliliğini korur (AI raporları gerçek bağımsız denetim sayılmaz).
- **Kapı Durumları:** A1-F-006 `OPEN/BLOCKED`, A1-F-007 `OPEN/REWORK`, 35 OS ampirik testi `NOT_RUN`, M3/NORM-06/recovery `BLOCKED`, A2–A5 `NOT_AUTHORIZED`.
- **Yasak İşlemler:** Canlı Linux/cgroupfs/root/systemd testleri, worker ikilisi, clone3 gerçek çekirdek çağrısı, SQLite şema migration ve in-band recovery uygulanmamıştır. Tüm testler izole mock/sentetik ortamda yürütülmüştür.

---

## 2. Bulgu Doğrulama ve Tasfiye Matrisi (C-01 .. C-11)

| # | Önem | Norm / Bulgu | Claude Statik Bulgusu | ChatGPT Doğrulaması | Antigravity Uygulama Durumu | Düzeltme / Blokaj Açıklaması |
|---|---|---|---|---|---|---|
| **C-01** | **HIGH** | NORM-02 | `kill_cgroup_processes` Popen olmayan handle için doğrulamasız `proc.kill()` ve sayısal PID ile `_signal_sender` çağırıyor | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | `kill_cgroup_processes` için Python bytecode/`co_names`/closure taramaları kaldırıldı; introspective denetim yerine tasarımsal kapalı ve mühürlü (sealed) tip sözleşmesi getirildi. `SyntheticSignalRecorder` subclassing engellendi (`__init_subclass__` fail-closed) ve `type is SyntheticSignalRecorder` kesin tip kontrolü ile doğrudan sınıf metodu üzerinden yürütülmesi sağlandı. Sentetik non-Popen dalında keyfi `proc.kill()` yürütülmesi tasarımsal olarak tamamen kapatıldı; `SyntheticProcessDoubleContract` sözleşmesi getirildi ve içindeki `self.kill()` çağrısı kaldırıldı. Guard, conforming sentetik çiftlerde doğrudan baz sınıf uygulamasını (`SyntheticProcessDoubleContract.terminate_synthetic(proc)`) çağırarak olası `kill()` veya `terminate_synthetic()` override'larını baypas eder; yalnızca bellek içi durum (`returncode`, `killed`) güncellenir. Kötü niyetli alt sınıf senaryoları gerçek OS sinyali üretilmeden 17 hedefli negatif/pozitif test ile doğrulandı. |
| **C-02** | **HIGH** | F-006, F-007, NORM-06 | `delegation_verifier` enjeksiyonu (`lambda p: True`) `is_protected_live_run`, pids bütçesi ve cgroup2 zorlamasını devre dışı bırakıyor | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | `is_protected_live_run = bool(require_secure_launch or enforce_cgroup2 or is_real_cgroup_fs)`. `is_real_cgroup_fs` ve `resolve_cgroup2_mount_root` hem `/sys/fs/cgroup` yolunu hem de kernel `/proc/self/mountinfo` tablosunu (`cgroup2` fstype) inceleyerek özel/bind cgroup2 mount noktalarında tam rölatif yolu (`expected_full_rel`) çözümler. Farklı ebeveyn altındaki yaprak isim çakışmaları (leaf collision) engellendi. Gerçek cgroupfs üzerinde seam injection fail-closed engellendi. |
| **C-03** | **HIGH** | F-007, NORM-02, NORM-07 | `kill_cgroup_processes` yalnız ana worker'a sinyal gönderiyor; torun/alt süreçler listelenip öldürülmüyor, tek bir fork yetim bırakıyor | **CONFIRMED** | **BLOCKED (NORMATİF ÖNERİ)** | `cgroup.freeze` veya yeni kernel davranışı çalıştırma yetkisi olmadığından kod değişikliği yapılmadı. Normatif çözüm önerisi Bölüm 3'te raporlandı; insan kararı bekler. |
| **C-04** | **HIGH** | NORM-11 | `token_signature` kamuya açık `case_id` ve `manifest_id`'den türetiliyor; defter imza/yetki doğrulaması yapmıyor | **CONFIRMED** | **BLOCKED (ÖNERİ RAPORU)** | SQLite ledger şema migration ve key management altyapısı bu görev kapsamında yasak olduğundan migration uygulanmadı; mimari çözüm ve blokaj Bölüm 4'te raporlandı. |
| **C-05** | MEDIUM | NORM-02, NORM-03 | `_is_proc_in_slice` yalnız yaprak adını eşleştiriyor (tam cgroup yolu değil) | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | `/sys/fs/cgroup` altında çalışan süreçler için `/proc/<pid>/cgroup` içindeki `0::` yolunun slice'ın tam göreli hiyerarşisi ile birebir eşleşmesi zorunlu kılındı. Farklı ebeveyn altındaki aynı isimli yapraklar reddedildi. |
| **C-06** | MEDIUM | NORM-03 | Sabitlenen `O_PATH` dirfd tüm I/O işlemlerinde kullanılmıyor; yol tabanlı I/O sürüyor | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | `CgroupIdentity` model şemasına `cgroup_dev: int | None = None` eklendi ve `acquire_kernel_cgroup_identity`'de `st.st_dev` ile dolduruldu (DB migration yok). Ön temizlik ve kabul adımlarında hem model kimliği hem de canlı sabitlenen dizin tanımlayıcısı (`_active_slice_fd` üzerinden `fstat` `st_dev`/`st_ino`) karşılaştırılarak ABA değişimi saptandı. Kullanıcı alanı kontrollerinin çekirdek düzeyinde atomik ilkel olmaksızın tam normatif ABA kapanışı iddia etmediği belgelendi. |
| **C-07** | MEDIUM | NORM-07 | Temizlik kanıtı eksik koşullarda pozitif alanlarla üretiliyor; `proc is None` iken reap=True deniyor | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | `cleanup_slice` dizin yokken gözlemlenmemiş alanları `None`/`False` olarak döndürecek şekilde düzeltildi. `verify_and_execute_cleanup`'ta `proc is None` durumunda `reap_observed=None` yapıldı. `cleanup_slice`'a `cgroup_identity` aktarımı sağlandı. |
| **C-08** | MEDIUM | NORM-01, F-006 | Adapter yolunda supervisor intent kalıcılaştırmasını adapter öz-beyanına dayandırıyor; pidfd retainment starttime doğrulamıyor | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | Test içi yapay hata fırlatma kaldırıldı. Retained pidfd starttime sapması doğrudan gerçek legacy worker (`run_guarded_worker`) üretim akışı üzerinden test edildi (`test_c08_legacy_worker_retained_pidfd_validates_starttime_divergence`); sapma anında `PidfdIdentityMismatchError` yükseltildiği ve açık kalan pidfd'nin derhal kapatıldığı doğrulandı. Güvenli launcher adapter kanıtı ise Gate A1-F-006 açık/bloke ve 35 OS ampirik testi `NOT_RUN` olduğu için ampirik güvence olarak sunulamaz; raporda açıkça `NOT_TESTED (Gate A1-F-006 Blocked / 35 OS tests NOT_RUN)` olarak tescillendi. |
| **C-09** | MEDIUM | NORM-02 Kapsamı | `os.killpg` repo içinde canlı: `experiments/m3/pilot_resource_guard.py:88` | **CONFIRMED** | **BLOCKED (İNSAN KARARI GEREKİR)** | Kullanıcı talimatı gereği eski modüllere dokunulmadı. NORM-02'nin repo çapındaki normatif etki alanı için insan operatör kararı talep edildi. |
| **C-10** | LOW | F-006 | Spawn yolunda `popen_kwargs` allowlist yok (`preexec_fn` geçebiliyor); `__dict__` override kancası var | **CONFIRMED** | **FIXED** (Minimal Kod & Test) | `_spawn_dormant_worker_internal` içinde tehlikeli parametreler (`preexec_fn`, `start_new_session`, `process_group`) `CgroupSecurityError` ile engellendi. Korumalı yürütmede `spawn_dormant_worker` override'ı yasaklandı. |
| **C-11** | LOW | Belge | PR #139 NORM-02 için `PASS_WITH_EVIDENCE` diyor; sentetik testler bu sonucu desteklemez | **CONFIRMED** | **FIXED (BELGE STANDARDI)** | Sentetik test sonuçları açıkça `AGENT_REPORTED` olarak sınıflandırıldı; ampirik OS testi olmaksızın kanıt iddia edilmeyeceği belgelendi. |

---

## 3. C-03 Blokaj ve Normatif Çözüm Önerisi (Descendant Cleanup)

- **Tespit Edilen Güvenlik Boşluğu:** Worker süreci `os.fork()` ile bir alt süreç (çocuk/torun) oluşturup kendisi çıktığında, mevcut `kill_cgroup_processes` yalnızca ana worker'ı hedef almaktadır. Alt süreç cgroup slice'ında çalışmaya devam eder. Supervisor `verify_cgroup_empty` aşamasında zaman aşımına uğrayıp `CleanupFailedError` fırlatır (fail-closed). Ancak yetim süreç host üzerinde kalır ve NORM-12 in-band recovery'yi yasakladığı için temizlenemez.
- **NORM-02 Kısıtı:** NORM-02, `cgroup.kill` ve `os.killpg` kullanımını kesinlikle yasaklar. Sadece `pidfd_send_signal` ile hedefli sonlandırmaya izin verir.
- **Önerilen Normatif Tasarım:**
  1. `cgroup.freeze = 1` yazılarak slice dondurulur (fork yarışı ve kaçış engellenir).
  2. `cgroup.procs` (ve `cgroup.threads`) okunarak tüm PID'ler belirlenir.
  3. Her PID için `pidfd_open` açılır, starttime ve `/proc/<pid>/cgroup` tam yol doğrulaması yapılır.
  4. Her birine `pidfd_send_signal(SIGKILL)` iletilir.
  5. `cgroup.freeze = 0` yapılarak sinyallerin çekirdek tarafından teslim edilmesi sağlanır.
  6. `cgroup.events` `populated 0` gözlemlenir.
- **Blokaj Gerekçesi:** `cgroup.freeze` kullanımı NORM-02 kural metninde henüz normatif olarak tanımlanmamıştır ve Linux cgroup v2 üzerinde freeze yetkisi/davranışı ampirik test gerektirir. Kullanıcının açık talimatı ("C-03 için cgroup.freeze veya yeni kernel davranışı uygulama yetkisi yok; önce normatif karar gerektiren çözümü ayrı öneri olarak raporla") doğrultusunda bu değişiklik uygulanmamış, insan operatör onayına sunulmuştur.

---

## 4. C-04 Blokaj ve Defter İmza Doğrulama Önerisi (Authority Token)

- **Tespit Edilen Güvenlik Boşluğu:** `guarded_case_runner.py` içinde imza dizesi `sig = f"sig_{case_id}_{manifest_id}".ljust(32, "0")` şeklinde açık kimliklerden oluşturulmaktadır. `benchmark_ledger.py` içindeki `claim_and_consume_case` metodu ise token'ın boş olmamasını ve tekilliğini denetlemekte, fakat gerçek bir HMAC, asimetrik imza veya yetkili ihraççı (issuer) doğrulaması yapmamaktadır.
- **Önerilen Tasarım:**
  1. Bağımsız bir Authority Keypair (Ed25519) veya paylaşımlı HMAC gizli anahtarı tanımlanması.
  2. Görev manifestosu hazırlanırken yetki belirtecinin imzalanması: `token = HMAC_SHA256(manifest_id || case_id, authority_key)`.
  3. `benchmark_ledger.db` tablosuna `authority_signature`, `issuer_id` sütunlarının eklenmesi ve doğrulama kütüphanesi entegrasyonu.
- **Blokaj Gerekçesi:** Bu çözüm SQLite şema migration'ı, anahtar yönetim altyapısı ve NORM-06 tek-UID güven sınırının yeniden tanımlanmasını gerektirir. Kullanıcının açık talimatı ("C-04 ledger şema migration, yeni auth/DB sistemi ve hassas yerel girdilere erişim yok; migration gerektiriyorsa blokaj/öneri yaz, uygulama") doğrultusunda veritabanı şemasına dokunulmamış ve blokaj olarak tescil edilmiştir.

---

## 5. Doğrulama ve Sentetik Test Kanıtı (`AGENT_REPORTED`)

Tüm düzeltmeler izole çalışma ağacında (`/home/vest/QIT-worktrees/task-141-m3-wp7-a1-security-rework`) yapılmış ve otomatik testlerle doğrulanmıştır:

- **Çalıştırılan Test Paketi:**
  ```bash
  PYTHONPATH=. python3 -m pytest \
    experiments/m3/test_cgroup_lifecycle_guard.py \
    experiments/m3/test_f006_secure_launcher_interface.py \
    experiments/m3/test_f006_secure_launch.py \
    experiments/m3/test_f007_pids_budgeting.py \
    experiments/m3/test_guarded_case_runner.py \
    experiments/m3/test_wp7_a1_security_rework_c01_c11.py
  ```
- **Sonuç:** **391 PASSED**, 0 FAILED (1.90 saniye).
- **Yeni Test Dosyası:** `experiments/m3/test_wp7_a1_security_rework_c01_c11.py` (33 hedefli test, 33/33 PASS).
- **Kanıt Sınıflandırması:** `AGENT_REPORTED` (Sentetik birim ve regresyon testleri; 35 OS ampirik testi `NOT_RUN`; A1 `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`, F-006 `OPEN/BLOCKED`, F-007 `OPEN/REWORK`).
