# Task 27C-B — takvim editörü uygulama planı

Durum: **DESIGN REVIEW PENDING**. Bu plan üretim kodu değişikliği veya test sonucu değildir. Mimari kararlar [editör mimarisinde](task27cb_editor_architecture.md), somut kapılar [E01–E20 matrisinde](task27cb_acceptance_matrix.md) yer alır. Başlangıç HEAD `2111e4d05c7b4466713f44debbaf820cac2fbb73`.

| Sıra | Uygulama dilimi | Tamamlama koşulu | Kabul kapıları |
| --- | --- | --- | --- |
| 1 | Snapshot durum geçişi | Tek aktif slotta `EDITING`, monoton `session_epoch`, tab ID ve tek preview rezervasyonu eklenir. Start/preview/approve/invalidate kilit geçişleri, eski ID/packet/operation stale, 1800/300/1800 TTL, 8 slot/64 tombstone ve restart davranışı mimarideki tabloya uyar. 422 revizyonu tüketmez; aynı revizyonla düzeltilmiş gövde alınır, düşük revizyon ve eşzamanlı preview 409 olur. | E04–E05, E10–E11, E15, E17–E18 |
| 2 | Editör doğrulama API'si | `/editor/start`, `/editor/preview`, `/editor/canonical`, `/editor/state` kesin JSON wire şemasını kullanır. JSON gövdesi akış sırasında 2 MiB, canonical baytları ayrıca 2 MiB ile sınırlanır. Metin tamsayıları, tam makine kümesi ve canonical parser son kapıdır. 422'de EDITING durur, PREVIEWED oluşmaz; issue gerçek makine/tür/satır/alanı gösterir. | E01–E11, E15, E17 |
| 3 | UI taslak ve formlar | Makine listesi, ayrı available/maintenance tabloları, ekle/düzenle/sil, ufuk ve salt okunur minute. İçe aktarılan takvim satırları ve diğer canonical alanlar kayıpsız doldurulur. Yalnız görünen satırlar çizilir. | E01–E10, E16, E20 |
| 4 | Kullanıcı onayı ve karar zinciri | Kirli taslakta sonuç/indirme hemen kapanır. Solve, compare ve What-If hesaplamadan önce ve sonra aynı onay/epoch/tab/digest'i denetler; packet yazımı son denetimle aynı kilittedir. Compare için bugünkü eksik son kontrol eklenir. Export kilitte güncel packet/operation okur. UI bütün yanıtları result revision + onay + epoch + digest + operation + DOM ile süzer. | E14–E18 |
| 5 | İki sekme, ağ ve erişilebilirlik | BroadcastChannel, en çok 2 sn state yoklaması, odak/visibility ve her karar öncesi kontrol; bilinmeyen/stale durumda kontroller kapalıdır. Start/preview/approve/invalidate yanıt kaybı ile yenileme/restart kurtarma tablosu uygulanır. Alan hatası/özet odağı/klavye/kirli taslak uyarısı ve 50 satır sayfalama ölçülür. | E15, E17–E20 |
| 6 | Regresyon ve kapanış kanıtı | E01–E20 için fixture, beklenen/gerçek HTTP ve kod, canonical SHA-256, indirilen JSON tekrar parse, gerçek Chrome yarışları ve V1→v2→editör→V1 turu kaydedilir. Tam pytest, `git diff --check` ve ilgili JS syntax kontrolü geçer. | E01–E20 ve A01–A24 yakın regresyonu |

## Bağımlılık ve iş sırası

1. Sunucu `EDITING` geçişi ve atomik stale semantiği tamamlanmadan UI edit düğmesi açılmaz. Mevcut `SnapshotStore` kayıtları tek slot ve immutable `data` kuralını sürdürür; edit taslağı onaylı `data` üzerinde yerinde mutasyon yapmaz.
2. Önce kaynak eşitliği ve sayı doğrulaması, sonra tarayıcı formu bağlanır. İstemci doğrulaması sunucu sonucunun yerini alamaz. Hata konumu kayboluyorsa model mesajını bir satıra tahminle eşlemek yerine genel hata gösterilir ve kabul kapısı açık kalır.
3. `editor/preview` beklerken girişler ve ikinci doğrulama kapatılır. Sunucu kilitte `in_flight` rezervasyonuyla paralel isteği 409 reddeder. 422 rezervasyonu bırakır, edit ID ve revizyonu korur; aynı revizyon düzeltilmiş içerikle yeniden denenir. Düşük revizyon 409'dur. Kaynak/workflow değişiminde yerel revizyon yükselir, UI kapanır ve invalidate gönderilir.
4. Başarılı preview'den sonra düzenleme yeni `editor/start` gerektirir. Ağ yanıtı kaybında eski onaya dönülmez; mimarideki dört işlemli kurtarma tablosu uygulanır. Refresh/restart sonrası process-local kimlik geri yüklenmez.
5. Sonuç veya JSON gösterilmeden önce response `problem`i, güncel onay SHA-256'sı, epoch/tab kimliği ve UI revizyonu eşleşir. What-If için seçili UUIDv4 operation ve 27A `impact.outcome` doğrulanır. Aynı oturumun başka sekmesi slotu devralırsa eski UI ve sunucu karar yolu kapanır.

## Test yöntemi ve kanıt

- **Model/API:** `parse_problem_dict→to_dict→parse_problem_dict` roundtrip; bozuk JSON/şema 400, alan/model 422, eski epoch/kimlik/sekme 409, gövde/snapshot/slot 413. Tam 2 MiB ve +1 bayt, yanlış `Content-Length`, JSON sayı/string ayrımı, 128/129 ve 2048/2049 denenir. 422'de EDITING ID/epoch/revizyon korunur, PREVIEWED sayısı artmaz; aynı revizyon düzeltilerek yeniden gönderilir. Kontrollü monotonic saatte TTL tam eşiği denenir.
- **Yarış ve ağ:** Aynı çerezli iki sekme ile ayrı oturum ayrı denenir. İki preview yarışı, dört karar türünde A hesabı sürerken B edit/invalidate, özellikle geç compare, eski operation export'u, başarılı/başarısız olup yanıtı kaybolan dört geçiş, yenileme ve restart ham HTTP ile gözlenir. Her eski karar 409 veya UI'da atılmış olmalıdır.
- **Tarayıcı:** Gerçek localhost/Chrome veya aynı düzey otomasyon; gerçek dosya seçimi, Tab/Shift+Tab/Enter/Space, erişilebilir ad/ilişki ve odak; A yanıtı geciktirilip B önce biter. BroadcastChannel yokluğunda 2 sn yoklama, odak ve karar öncesi state kontrolü denenir. İndirilen canonical ve karar JSON'u bağımsız parse edilir.
- **Regresyon:** 27C-A A05/A08/A20/A21–A24, 27B C01–C21/W03/I01–I10 ve v1 iki dosyalı import/manuel kesirli süre akışı. Değişen sözleşmenin başka kabul kaydını tarihsel olarak düzeltme gerekçesi yapılmaz.
- **Performans:** Mimari hedefleri: ilk render ve makine/sayfa geçişi ayrı p95 ≤ 200 ms; ekle/sil odağı p95 ≤ 100 ms; editör ek DOM düğümü ≤ 1200. Linux x86-64 ≥4 mantıksal çekirdek/8 GiB, kararlı Chrome, 1280×800, 5 ısınma + 30 kayıt; gerçek donanım/sürüm, `performance.mark/measure`, DOM sayısı ve p95 raporlanır. 1800 sn draft TTL tam eşikte sınanır. Eşikler pilot UI hedefidir; üretim kapasitesi iddiası değildir.

## Kapsam dışı

Takvim semantiği, solver, validator ve What-If kanıt anlamı değişmez. CSV/XLSX sonuç ihracı, tekrar eden vardiya, saat dilimi, tam Gantt planlayıcı ve çok worker paylaşılmış snapshot bu görevde uygulanmaz. Task 27C-A'nın kabul edilmiş v2 import yolu ve v1 davranışı korunur.
