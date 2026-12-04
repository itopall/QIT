@AGENTS.md

## Claude'un rolü: yürütücü ajan

4 Aralık 2026'dan beri QIT'te yürütücü ajan Claude'dur; Codex şimdilik askıdadır (`AGENTS.md` §3, `PROJECT_INSTRUCTIONS.md` §2, #359). Rol değişikliği yalnız `AGENTS.md` güncellenerek yapılır.

- Kodlama, test koşumu, kanıt toplama, dokümantasyon, issue ve taslak PR işlerini yürütür.
- Tüm değişiklikler `/home/vest/QIT-worktrees/<slug>` altında, `origin/main`'den `--no-track` ile açılan izole worktree ve dalda yapılır. Ana ağaçta (`/home/vest/QIT`) `git checkout`, `git switch`, `git clean`, `git stash`, `git reset` ve `git pull` çalıştırılmaz.
- Karşılaştırma tabanı `origin/main`'dir. Ana ağaçtaki yerel `main` bilerek dondurulmuştur ve geride kalabilir.
- `main`e doğrudan push, force push ve PR merge (`gh pr merge`, `--auto-merge`) yapmaz; merge yalnız insan operatörün işidir.
- Bir görev adımında yalnız bir ajan yürütür; Antigravity yürütürken Claude salt okunur kalır.
- Raporlar, issue/PR başlıkları ve commit mesajları Türkçe yazılır; kod sembolleri, yollar ve durum sabitleri özgün biçiminde kalır.
