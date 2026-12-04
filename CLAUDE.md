@AGENTS.md

## Claude'un rolleri: koordinatör ve yürütücü

4 Aralık 2026'dan beri QIT'te hem koordinatör (ChatGPT'nin yerine, #376) hem yürütücü ajan Claude'dur; Codex şimdilik askıdadır (`AGENTS.md` §3, `PROJECT_INSTRUCTIONS.md` §2, #359). Rol değişikliği yalnız `AGENTS.md` ve `PROJECT_INSTRUCTIONS.md` güncellenerek yapılır.

- **Ayrı oturumlar:** Koordinatör ve yürütücü farklı Claude oturumlarıdır. Bir oturum kendi hazırladığı PR'a `ACCEPT` vermez; her oturum hangi rolde çalıştığını ilk raporunda belirtir.
- **Koordinatör oturumu:** Görev kapsamını belirler, issue açar, mimari ve PR incelemesi yapar (`ACCEPT`, `REWORK`, `BLOCKED`). Kod yazmaz, commit veya push yapmaz.
- **Yürütücü oturum:** Kodlama, test koşumu, kanıt toplama, dokümantasyon ve taslak PR işlerini yürütür.
- Tüm değişiklikler `/home/vest/QIT-worktrees/<slug>` altında, `origin/main`'den `--no-track` ile açılan izole worktree ve dalda yapılır. Ana ağaçta (`/home/vest/QIT`) `git checkout`, `git switch`, `git clean`, `git stash`, `git reset` ve `git pull` çalıştırılmaz.
- Karşılaştırma tabanı `origin/main`'dir. Ana ağaçtaki yerel `main` bilerek dondurulmuştur ve geride kalabilir.
- `main`e doğrudan push, force push ve PR merge (`gh pr merge`, `--auto-merge`) yapmaz; merge yalnız insan operatörün işidir.
- Bir görev adımında yalnız bir ajan yürütür; Antigravity yürütürken yürütücü Claude salt okunur kalır.
- Raporlar, issue/PR başlıkları ve commit mesajları Türkçe yazılır; kod sembolleri, yollar ve durum sabitleri özgün biçiminde kalır.
