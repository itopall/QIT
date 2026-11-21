# Stage 1A insan karar kaydı — engelli durumda arşivleme

**Seçilen karar:** `MAINTAIN_BLOCKED_AND_ARCHIVE`  
**Karar yönlendirmesi:** Kullanıcı, 22 Kasım 2026 tarihli sohbetinde engelli durumda arşivleme önerisinin uygulanmasını istedi.  
**Kayıt niteliği:** Operatör yönlendirmesinin yazılı kaydı; ıslak/elektronik imza, bağımsız denetim veya tarihsel Stage 1A kabul belgesi **değildir**.  
**İnsan imzası:** Bulunmuyor; imza üretilmedi.

## Karar seçenekleri

- [ ] `REJECT_STAGE1A_ACCEPTANCE`: tarihsel denemeyi ayrı bir ret kararıyla sonuçlandır.
- [x] `MAINTAIN_BLOCKED_AND_ARCHIVE`: mevcut `BLOCKED` durumunu koru; tarihsel gözlem ve eksikleri köken sınıflarıyla arşivle.
- [ ] `AUTHORIZE_SEPARATE_FUTURE_PROTOCOL_REVIEW`: gelecekteki ayrı bir protokol incelemesine izin ver; **bu karar verilmedi**.

## Gerekçe ve kapsam

İncelenen teknik kapanış: Issue #273, PR #274 (merge commit `2a19a994aba142d65f8bd0e73b8545dd97a42723`) ve `docs/stage1a_final_resolution.md`, `docs/stage1a_final_acceptance_matrix.md`, `docs/stage1a_remaining_risks.md`.

19 Kasım 2026 tarihli tek gerçek transient-service denemesinin hakkı tüketilmiştir. Gerçek marker/atomik claim, eşleşmiş `JobRemoved(done)`, GC öncesi aynı leaf `populated=0` ve eksiksiz birincil kanıt/hash zinciri kanıtlanmadı; kaydedilmemiş geçmiş olaylar geriye dönük üretilemez. Ajan/operatör raporları bağımsız birincil host kanıtı yerine geçmez.

**Kararın anlamı:** Mevcut dosyaların raporlanan köken sınıflarıyla arşivlenmesi ve geçmiş Aşama 1A'nın kabul edilmemiş halde tutulması. Bu arşivleme gerçek host'a erişim, yeni servis/solver/QPU denemesi, ledger/marker/claim oluşturma, cgroup mutasyonu, tekrar denemesi veya gelecekteki protokolün onayı değildir. `NO_RETRY` korunur.

**Açık risklerin durumu:** Çözülmüş veya kabul edilmiş sayılmaz. `GLOBAL_HOST_CLAIM_NOT_ENFORCED`, `CLEANUP_INDETERMINATE_UNKNOWN`, köken ve D-Bus kanıt boşlukları açık kalır. Daha sonra yeni bir protokol değerlendirmesi istenirse ayrı, açık insan kararı gerekir.

**Korunan nihai karar:** `STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / BLOCKED / NO_RETRY / NO_LIVE_GO`. `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO` değişmez.

**Teknik kayıt durumu:** Bu belge kararı arşivlemek için oluşturulmuştur; PR incelemesi ve merge ayrı GitHub değişiklik yönetimidir.
