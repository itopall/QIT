# WP7 PR-B karar kapısı

**Karar durumu:** Öneri / insan ve bağımsız güvenlik incelemesi bekliyor. Issue #104 yalnız belge teslimidir. [OS sınırı karar adayı](WP7_OS_AUTHORITY_BOUNDARY_DECISION_V1.md) ve [negatif doğrulama planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md) uygulama yetkisi vermez. PR-A #103 de yalnız dokümantasyondur.

## Açık kararlar ve varsayımlar

| Konu | Karar için gerekli kanıt veya seçim | Şimdiki durum |
| --- | --- | --- |
| Ayrı UID + servis adayı | Gerçek UID/GID/grup, mount, IPC, FD, key, ledger/yedek ve cgroup yetki dağılımının bağımsız tehdit incelemesi | `PROPOSED`, onaylanmadı |
| Pre-admission soy | Spawn/fork penceresinin kernel kaynaklı güvenli admission yolu; boş cgroupun soy kanıtı sayılmaması | `OPEN` |
| Kalıcı ledger | İki evreli claim/admission, immutable terminal, tekil token/proof, read-only WAL/SHM, trigger ve sürümlü migration tasarımı | `OPEN`; migration `NOT_AUTHORIZED` |
| İptal/anahtar | Geçmiş proof doğrulaması, rota/iptal politikası, IPC kaybı ve restart davranışı | `OPEN` |
| Cgroup ve pidfd | Boot/mount/inode/nonce, üyelik gözlemi, FD lifetime ve delegation yöntemi | `OPEN` |
| DEC-0025 | Yerel hassas girdi bu çalışmada incelenmedi; başka yetkili karar sahibinin karşılaştırması gerekir | `UNVERIFIED_LOCAL_INPUT` |

## Bağımsız inceleme ve PR-C önkoşulları

ChatGPT mimari/kapsam incelemesi, ayrı güvenlik denetçisi tarafından OS yetki ve saldırı sınırı incelemesi, insan operatörün açık mimari kararı gerekir. DEC-0023 yalnız mimari sözleşme, DEC-0024 yalnız sentetik kapsam kabulü, DEC-0026 yalnız saf doğrulayıcı kabulüdür; hiçbiri OS ayrımı veya üretim kabulü değildir. PR-C/uygulama ancak yeni, açık yetkilendirmede hedef host/hesap/IPC/anahtar/DB/cgroup modeli ve test kapsamı tanımlandıktan sonra başlayabilir. Atılabilir ortam negatif doğrulaması ayrıca onaylanmalı; bağımsız gözlem ve fail-closed kanıtları olmadan NORM-06 kapanmaz. Production recovery için ayrıca kalıcı migration, GAP-C5.2-01, GAP-01/B1 ve NORM-07/12 kapıları gerekir. Bu belge bunları onaylamaz.

## Kanıt envanteri ve durum kilidi

| Kanıt / kapı | Durum |
| --- | --- |
| PR-B belge içeriği ve `git diff --check` | Belge denetimi; OS güvenlik kanıtı değil |
| OB-01–10 atılabilir ortam OS negatif vakaları | `NOT_RUN` |
| PR-A NS-01–25 uygulama negatif vakaları | `NOT_RUN` |
| Gerçek ayrı UID/mount/IPC/FD/key/DB/WAL/SHM/yedek/cgroup erişim denetimi | `NOT_RUN` |
| Restart, crash, key iptal/rotasyon, TOCTOU bağımsız kanıtı | `NOT_RUN` |
| Bağımsız güvenlik incelemesi ve insan mimari kararı | `PENDING` |
| DEC-0025 uyumu | `UNVERIFIED_LOCAL_INPUT` |
| M3 / GAP-C5.2-01 / NORM-06 / GAP-01/B1 | `BLOCKED` / `OPEN` / `OPEN` / `OPEN` |
| G-M3-4B-EXEC / production recovery | `NOT_RUN` / `BLOCKED` |
| Live L3/C6 / persistent migration | `NOT_AUTHORIZED` / `NOT_AUTHORIZED` |

Kanonik belge sürüm uyarısı: bu çalışma için doğrulanan `origin/main` SHA `628cd708f9b2fb20d058b490c9dd1288f284e1d6` (PR #103). Kök `PROJECT_STATE.md` hâlâ `15b30fcb2b429e767d84dd3eeb54bc8c260712fc`, `SESSION_HANDOFF.md` ise `d32ea9520240f83f0d42c64c174acd7afc0c790a` değerini main referansı olarak taşır. Bu görevde kanonik dosyalar değiştirilmedi; ayrı senkronizasyon kararı gerekir.
