# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_M3_WP7_A1_REWORK_FOUR_FIXES`
- **İlgili GitHub Issue:** [Issue #137](https://github.com/itopall/QIT/issues/137) (`[M3/WP7][A1] Mevcut PR #126/#128/#130 için onaylı dört minimal REWORK — kapsam donduruldu`)
- **İlişkili Önceki Kayıtlar:** [Issue #135](https://github.com/itopall/QIT/issues/135) / Draft [PR #136](https://github.com/itopall/QIT/pull/136) (`docs/m3/WP7_A1_ORIGINAL_ACCEPTANCE_GAP_AUDIT.md`)
- **İlgili Pull Request Zinciri:**
  - [PR #126](https://github.com/itopall/QIT/pull/126) (`task/123-m3-wp7-f007-pids-budgeting` — F-007 cgroup pids.max bütçelemesi ve telemetrisi) — **DRAFT, MERGE EDİLMEDİ**
  - [PR #128](https://github.com/itopall/QIT/pull/128) (`task/123-m3-wp7-f006-secure-launch` — A1-F-006 güvenli başlatma protokolü ve fail-closed durum makinesi) — **DRAFT, MERGE EDİLMEDİ**
  - [PR #130](https://github.com/itopall/QIT/pull/130) (`task/129-m3-wp7-f006-secure-launcher-interface` — güvenli launcher entegrasyon arayüzü ve sentetik kontrat testleri) — **DRAFT, MERGE EDİLMEDİ**
- **Kapsam ve Sınırlar:** Yeni A1-S1..S5 veya yeni özellik **YOKTUR**. Gerçek cgroup/OS/kernel/root/sudo/systemd/UID/GID/mount/ACL/worker/launcher, clone3, SQLite migration, recovery kesinlikle **YOKTUR**. Yalnızca statik analiz, sentetik mock modeller ve unit regresyon testleri.

---

## 2. Onaylı Dört Minimal REWORK Düzeltmesi

1. **PR #128 Stacked Base (PASS):**
   - GitHub REST API aracılığıyla PR #128 hedef dalı (base) `main` yerine `task/123-m3-wp7-f007-pids-budgeting` (PR #126) yapıldı.
   - PR #130 base'i `task/123-m3-wp7-f006-secure-launch` (PR #128) olarak korundu.
   - Zincir: `main` → PR #126 → PR #128 → PR #130.
   - Hiçbir PR merge edilmedi, dal geçmişi zorla değiştirilmedi (`--force` kullanılmadı).

2. **PR #130 Korumalı Başlatma Fail-Closed (PASS):**
   - `experiments/m3/secure_launcher_adapter.py` içinde `SecureLaunchRequiredError` (miras: `LegacyLaunchEscapeError`) tanımlandı.
   - `experiments/m3/cgroup_lifecycle_guard.py` (`run_guarded_worker`) içinde korumalı canlı yürütme modunda (`require_secure_launch` veya `enforce_cgroup2=True` ve delegasyon verifier yokluğu) launcher adapter bulunmadığında sessiz legacy `Popen` fallback'i engellendi, `SecureLaunchRequiredError` fırlatıldı.
   - `experiments/m3/guarded_case_runner.py` (`execute_guarded_case`) içinde korumalı vaka yürütmelerinde adapter yokluğu fail-closed `GuardedCaseRunnerError` ile durduruldu.
   - `enforce_pids_limit=True` otomatik olarak korumalı moda eşittir varsayımı yapılmadı; sentetik birim testlerinin geriye dönük uyumluluğu korundu.
   - Mock backend'lerin canlı cgroup/OS yetkisi kazanması `MockBackendEscalationError` ile yasaklandı; F-006 `OPEN/BLOCKED`.

3. **NORM-02 Mutlak Yasak (PASS):**
   - `experiments/m3/cgroup_lifecycle_guard.py` içinde `ConfigValidationError` tanımlandı.
   - `CgroupGuardConfig.__post_init__` içinde `allow_cgroup_kill=True` seçeneği tüm konfigürasyonlarda (korumalı ve korumasız dahil) koşulsuz `ConfigValidationError` ile fail-closed reddedildi.
   - `kill_cgroup_processes` içinden `cgroup.kill` yazma yolu tamamen kaldırıldı; bypass/mutasyon teşebbüsünde koşulsuz `CgroupSecurityError` fırlatılır. `os.killpg` bulunmamaktadır; yalnız hedefli `pidfd` ve `starttime` doğrulama akışı muhafaza edildi.
   - Hem korumalı hem korumasız config ve mutasyonla bypass durumları için `cgroup.kill` dosyasının hiç yazılmadığını doğrulayan negatif sentetik testler `test_f006_secure_launcher_interface.py` içine eklendi.

4. **Kanonik Durum Belgeleri Senkronizasyonu (PASS):**
   - `PROJECT_STATUS.md`, `PROJECT_STATE.md`, `SESSION_HANDOFF.md` belgeleri Issue #135, Issue #137, PR #126/#128/#130 ve dondurulan A1 kilitleriyle senkronize edildi.

---

## 3. Sabit Kilitler ve İcra Kuralları

- **A1 Statüsü:** `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`
- **F-006:** `OPEN/BLOCKED`
- **F-007:** `OPEN/REWORK`
- **35 Gerçek OS Testi:** `NOT_RUN`
- **M3/NORM-06 / Kurtarma (Recovery):** `BLOCKED`
- **DEC-0025:** `UNVERIFIED_LOCAL_INPUT`
- **A2–A5:** `NOT_AUTHORIZED`
- **PR Statüleri:** PR #126, PR #128, PR #130 Draft kalır; hiçbir PR merge edilmez. Bağımsız dış güvenlik denetimi ve nihai insan operatör onayı beklenir.

---

## 4. Test ve Doğrulama Kanıtı

- **WP7 Çekirdek Test Paketi:**
  `python3 -m pytest experiments/m3/test_f007_pids_budgeting.py experiments/m3/test_f006_secure_launch.py experiments/m3/test_f006_secure_launcher_interface.py experiments/m3/test_cgroup_lifecycle_guard.py experiments/m3/test_guarded_case_runner.py`
  - Sonuç: **358 passed in 1.21s** (0 FAILED).
- **M3 Sentetik Test Paketi:**
  `python3 -m pytest experiments/m3/ --ignore=experiments/m3/test_l2_acceptance.py`
  - Sonuç: **1893 passed in 38.44s** (0 FAILED).
- **Gerçek OS İzolasyonu:**
  - 35 OS / root delegasyon testi dokunulmamış ve `NOT_RUN` bırakıldı (`test_l2_acceptance.py`).
