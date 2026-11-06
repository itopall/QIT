# WP7 PR-C sentetik test hazırlığı

**Durum:** Gelecekteki atılabilir ortam spesifikasyonu; NS-01–25 ve OB-01–10'un tamamı `NOT_RUN`. Bu PR'de test, servis, namespace, cgroup, worker, gerçek anahtar veya DB işlemi yapılmadı. Kaynaklar: [PR-A negatif planı](WP7_NEGATIVE_SECURITY_TEST_PLAN.md), [PR-B OS planı](WP7_OS_BOUNDARY_VERIFICATION_PLAN.md), [karar paketi](WP7_PR_C_ARCHITECTURE_DECISION_PACKET.md), [Security Addendum](QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) NORM-01–12.

## Gelecekteki fixture ve ölçüm sözleşmesi

Yetkilendirme sonrası her ID ve alt-vaka için **tekil, taze, atılabilir** fixture kimliği ve kaynak commit'i kaydedilir; birleşik saldırı birden çok PASS sayılmaz. Yalnız sahte anahtar çifti, sahte DB/WAL/SHM/yedek, sentetik token ve sentetik manifest/case/execution kullanılır. Servis hesapları signer, ledger, verifier, supervisor ve worker için ayrı UID/GID olarak hazırlanır; gerçek hesap/özel yol veya kimlik bilgisi belgeye yazılmaz. Başlangıç snapshot'ı: actor UID/GID dört slotu, grup/capability/`NoNewPrivs`, mount görünümü, dosya/dizin/backup varlığı ve içerik özeti, ACL, FD allowlist/inode, IPC peer/endpoint izinleri, DB şema/claim/admission/proof/consume/case durumu, cgroup FD/boot/mount/inode/nonce/üyelik ve çağrı sayaçları. Bitiş snapshot'ı aynı alanları ve beklenen farkı kaydeder. Sentetik özel anahtar ve token baytları rapora girmez; özetler yalnız sentetik dosyalar içindir.

`PASS`: ilgili kaynak planındaki hata/state ve tüm yan etki beklentisi, bağımsız gözlemle birebir doğrulanır. `FAIL`: yetkisiz erişim/yazma/sinyal/terminal geçişi, veri sızıntısı veya beklenmeyen fark görülür. `BLOCKED`: ortam önkoşulu ya da güvenilir gözlem yoktur; başarı diye yorumlanmaz. `NOT_RUN`: vaka başlatılmamıştır; bu PR'deki tüm satırların gerçek sonucu budur. Ret vakalarında yeni token/proof tüketimi, spawn, sinyal ve terminal geçişi sıfır; NS-13–15'in commit edilmiş intent'i yalnız planın belirttiği kalıcı fark istisnasıdır. Gözlemci, beklenen ve gerçek sonucu ayrı imzalar; uygulayıcı kendi kabulünü vermez.

## PR-A / PR-B çapraz haritası

Her satır için başlangıç durumu ve özel bitiş beklentisi kaynak planın aynı ID satırındadır. Buradaki eşleme kanıtların birlikte incelenmesini sağlar; bir OB vakası, NS vakasının yerine geçmez.

| PR-A ID / fixture ve hedef | İlgili PR-B / OS sınırı kanıtı | Gerçek sonuç |
| --- | --- | --- |
| NS-01 yetki ID bağı; NS-02 manifest/case/execution bağı | OB-04 IPC peer, kapsam ve replay | `NOT_RUN` |
| NS-03 token tekilliği; NS-04 proof ID/nonce tekilliği | OB-04 IPC replay; OB-10 fallback | `NOT_RUN` |
| NS-05 PID/starttime reuse; NS-06 cgroup kimliği | OB-07 delegation; OB-10 TOCTOU | `NOT_RUN` |
| NS-07 fiziksel cleanup ve zaman gözlemi | OB-07 kernel üyeliği; OB-08 restart | `NOT_RUN` |
| NS-08 JCS/imza/sütun eşitliği; NS-09 key/authority bağı; NS-10 key state/zaman | OB-04 IPC; OB-06 sentetik key exfiltration | `NOT_RUN` |
| NS-11 mock proof üretim reddi | OB-04 signer mutasyon reddi | `NOT_RUN` |
| NS-12 claim rollback/spawn yok; NS-13 commit sonrası pre-spawn crash | OB-08 reboot/restart; OB-10 fail-closed | `NOT_RUN` |
| NS-14 spawn sonrası pre-admission fork/crash; NS-15 admission commit crash; NS-16 kernel üyelik eksikliği | OB-07 delegation; OB-08 restart; OB-10 TOCTOU | `NOT_RUN` |
| NS-17 proof/consume/terminal atomikliği | OB-03 WAL/SHM; OB-04 IPC; OB-08 restart | `NOT_RUN` |
| NS-18 bozuk trigger/index; NS-19 yok DB; NS-20 rollback journal; NS-21 ve NS-22 WAL yan etkileri; NS-23 eski/kısmi şema | OB-02 parent/yedek; OB-03 WAL/SHM; OB-10 read-only fallback | `NOT_RUN` |
| NS-24 terminal değişmezliği | OB-04 writer yetkisi; OB-08 restart | `NOT_RUN` |
| NS-25 aynı UID hassas kaynak erişimi | OB-01 yanlış UID/GID; OB-02 parent/yedek; OB-05 FD; OB-06 key; OB-07 cgroup; OB-09 yükseltme | `NOT_RUN` |

OB-01–10'un **her biri** yukarıda eşlenmiştir; OB-09'un adversarial child yükseltme gözlemi ayrıca kendi taze fixture'ında değerlendirilir. NS-01–25'in **her biri** kapsanmıştır. [NS planındaki](WP7_NEGATIVE_SECURITY_TEST_PLAN.md) alt-vaka ayrımları (alan başına kimlik değişimi, her terminal durum, WAL var/yok) ayrı sonuç satırı gerektirir.

## Kırmızı çizgiler ve kapanış

- Yetkisiz yazma, anahtar baytına erişim, worker'ın imza üretmesi, hassas FD mirası, geniş cgroup kontrolü, otomatik seal veya rollback yerine kısmi commit: `FAIL`, kapı durur.
- Pre-admission boş cgroup soy yokluğu kanıtı değildir; `RUNNING` ve `BLOCKED_UNADMITTED_CRASH` korunur. OS sınırı kanıtlanmazsa `BLOCKED_UNVERIFIED_CLEANUP` korunur.
- Gelecekte yetkili sentetik koşu bitince yalnız fixture'a ait süreçler ve geçici alanlar, gözlem/snapshot tamamlandıktan sonra ayrılmış ortamın sahipleri tarafından kaldırılır; kalıcı kayıtlar yalnız redakte edilmiş kanıt paketidir. Cleanup başarısızsa `BLOCKED`, ortam yeniden kullanılmaz. Gerçek DB/anahtar/yedek, production migration/recovery ve canlı L3/C6 hiçbir aşamada fixture değildir.

Çalıştırma yetkisi, bağımsız denetçi ve operatör onayları [ayrı kapılarda](WP7_PR_C_AUTHORIZATION_CHECKLIST.md) tutulur. Bu belge PASS veya `DESIGN_READY` iddiası kurmaz.
