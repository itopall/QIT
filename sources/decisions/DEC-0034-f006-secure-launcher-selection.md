# DEC-0034: A1-F-006 Güvenli Başlatıcı (Secure Launcher) Seçimi, Tehdit Modeli Karşılaştırması ve Fail-Closed Karar Kaydı

- **Kayıt Kimliği:** `DEC-0034`
- **Tarih:** 2026-11-09
- **Durum:** **PROPOSED / OPEN/BLOCKED** (A1 Güvenlik İnceleme Aşaması; F-006 OPEN/BLOCKED; A2–A5 NOT_AUTHORIZED; 35 OS Testi NOT_RUN; `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`)
- **İlgili Dosyalar:** [`docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md`](../../docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md), [`experiments/m3/secure_launcher_adapter.py`](../../experiments/m3/secure_launcher_adapter.py), [`experiments/m3/secure_launch_protocol.py`](../../experiments/m3/secure_launch_protocol.py)

---

## Özet Karar

1. **Birincil Tercih (Primary Workable):** Minimal harici başlatıcı ikilisi (`qit-launcher`) + iki evreli pre-exec senkronizasyon borusu (`sync_pipe`). Host ortamında ön-kabul makine talimatı yürüttüğü gerçeği gizlenmez; ancak kabul öncesinde **sıfır Python ve çözücü kodu** yürütülür.
2. **İleri Hedef Adayı (Candidate Architecture):** `clone3(CLONE_INTO_CGROUP)` kernel atomik yerleşim modeli. A1 aşamasında 35 OS testi `NOT_RUN` olduğundan ve Python stdlib desteği bulunmadığından gerçek bir çekirdek kanıtı varmış gibi gösterilemez; bağımsız yetkili OS aşamasına (A2-A4) ertelenmiştir.
3. **Kesinlikle Yasak (Prohibited):** Standart Python `preexec_fn` + pipe mekanizması; multithread deadlock ve async-signal-safety ihlalleri nedeniyle yasaktır.
4. **Mevcut Akış (Vulnerable):** `subprocess.Popen -> cgroup.procs` akışı `VULNERABLE_NON_ATOMIC_POPEN` olarak etiketlidir; F-006 `OPEN/BLOCKED` kalır; korumalı akışta START alması kesinlikle engellenir.
5. **Fail-Closed Fallback Politikası:** Herhangi bir başlatma veya ön-kabul doğrulama hatasında sistem `BLOCKED_*` durumuna kilitlenir; legacy `Popen` yoluna sessiz kaçış (silent fallback) kesinlikle yasaktır.
6. **Kanonik Sıra (Adapter Contract):** Ledger commit (NORM-01) $\to$ Pinned cgroup identity (NORM-03) $\to$ Limit verification (NORM-03 / F-007) $\to$ Launcher request $\to$ Admission verification (NORM-04) $\to$ Barrier GO.

Ayrıntılı tehdit modeli ve teknik analiz için ana belge: [`docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md`](../../docs/m3/DEC_F006_SECURE_LAUNCHER_SELECTION.md).
