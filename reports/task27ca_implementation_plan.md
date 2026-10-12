# Task 27C-A — CSV/XLSX v2 uygulama planı

Durum: **REVIEW PENDING (design only)**. Bu belge gelecek uygulamayı sıralar; v2 üretim kodu ve testleri bu görevde yazılmadı. [27A aktarım sözleşmesi](task27_calendar_contract.md), [27B çekirdek](task27b_implementation.md), [mimari ve sayısal bütçeler](task27ca_import_architecture.md) ile [A01–A24 matrisi](task27ca_acceptance_matrix.md) geçerlidir. Tam takvim editörü 27C-B kapsamındadır.

## Sıralı uygulama kapıları

| Adım | Kapsam | Kesin teslim koşulu | Kabul vakası |
| --- | --- | --- | --- |
| 1. V1 ayrımı ve v2 HTTP giriş kapısı | `api.py`, `production_import.py` | Eski iki CSV/iki XLSX sayfası ve üç şablon URL/baytı aynı kalır. V2 tam dört adlı dosya veya tam dört sayfa ve `schema_version=2` ile seçilir. `form.multi_items()`/`getlist()` ile yinelenen alan, karışık ve fazla alan sayılır. Akışta 5 MB toplam ve dosya başına 2 MB sınırı; 400/413/422 ayrımı mimari tabloya uyar. | A01–A03, A11–A14, A17 |
| 2. Ayrı ve sınırlı import işçisi | `api.py`, `import_files.py`, yeni yalıtılmış işçi modülü | Threadpool yerine bir import alt süreci; tek eşzamanlı slot, CPU 5 s, wall 10 s, `RLIMIT_AS` 512 MiB. CSV/ZIP sayaçları ayrıştırma sırasında durur; ZIP metadata ve gerçek açılan byte/CRC eşleşir. Belirsiz crash 500, kanıtlı kaynak sınırı 413. V1 işçisi/sınırları değişmez. | A17–A18 |
| 3. V2 hücre parser'ı | `production_import.py`, `import_files.py` | Tam sıralı başlıklar; ham OOXML hücre tipi/token denetimi `openpyxl` öncesi; numeric en fazla 15 basamak ve ham token ile eşit, text `0|[1-9][0-9]*` ve en fazla 2^53−1; formül/bool/nonfinite/kesir/negatif ret. CSV/JSON süre token'ları dönüşüm öncesi denetlenir. Kaynak haritası ve kararlı issue kodu vardır. | A02–A03, A14–A16, A19 |
| 4. Atomik canonical kurma | `production_import.py`, gerekirse `intake.py` | Tek `SchedulingProblem`: sıra, özgün aralıklar, release/due, açık horizon/minute korunur. `intake(strict=True)` son doğrulamadır. Bir hata durumunda canonical ve snapshot yok; 422 kaynaklı issue. Geçerli canonical JSON, CSV/XLSX eşdeğer veri için aynı SHA-256 verir. | A01–A03, A07–A10, A15–A16, A20 |
| 5. Sunucu snapshot deposu ve onay | Yeni `/v1/business/production/{preview,approve,invalidate}` ve depo | Tek worker bellek deposunda değişmez canonical bayt, 256 bit ID/oturum çerezi, SHA-256, 300 s preview TTL, 1800 s approved TTL, 8 aktif ve 64 tombstone kayıt. Oturum kilidiyle yeni preview eskiyi anında iptal eder; tek kullanımlık onay ve 409 durum kodları mimari tabloda tanımlıdır. Restart eski handle'ları güvenle kaybettirir. | A04–A05, A13, A21–A22 |
| 6. Korumalı karar zinciri ve UI | `production_import.js`, `app.js`, `index.html`, v2 karar sarmalayıcıları | Önizlemede özgün veriler görünür. UI dosya/mod/workflow değişiminde yerel revizyonu artırır, sunucu invalidate yanıtını bekler. Gecikmiş yanıt atılır; v2 manuel `collect()` yok. Onaylı `approval_id` ile solve/compare/What-If/export sunucudaki aynı canonical baseline'ı kullanır; istemci `problem` kabul edilmez. Genel `/v1/decision/*` ve v1 UI davranışı korunur. | A04–A08, A21–A24 |
| 7. Yeni şablon ve kabul kanıtı | Yeni sürüm açık şablon URL'leri, odaklı testler ve rapor | A01–A24 için fixture/digest, beklenen-gerçek HTTP ve uygulama kodu, canonical özeti, validator; küçük exact için bağımsız oracle kaydedilir. Her sayısal sınır `B−1/B/B+1`, ZIP/adversarial ve gerçek tarayıcı yarış testiyle doğrulanır. Bu ölçüm tamamlanmadan kapasite iddiası yok. | A01–A24 |

Adım 4 kabul edilmeden UI onayı açılmaz; adım 5–6 tamamlanmadan v2 dosya yolu genel kullanıcıya açılmaz. Her adım ayrı gözden geçirilebilir değişikliktir. Hata kodları HTTP statüsünden ayrıdır; ayrıntılı eşleme ve kaynak konumu [mimari belgede](task27ca_import_architecture.md) sabittir.

## Tasarımda kapanan kararlar ve sınır

- Numeric XLSX için 15 basamak tavanı, 16 basamaklı güvenli sayının bile **text** hücresinde verilmesi ve ham OOXML doğrulaması kesin karardır. Önceden yuvarlanmış bütün kullanıcı niyetlerini saptama garantisi verilmez. UI zaman metni `Number(raw)` öncesi sözdizimi ve `Number.isSafeInteger` ile denetlenir.
- V2 dosya/toplam, tablo/hücre, ZIP, işçi ve snapshot bütçeleri mimari tablosundaki ilk güvenlik tavanlarıdır. Kontrollü yapısal ölçüm yalnız örnek dosyanın bu tavanların altında kaldığını gösterir; adversarial/operasyonel kapasite doğrulanmadı.
- Kaynak/bozuk dosya/oturum hataları ayrı HTTP ve uygulama kodu alır. Genel canonical API'deki `INVALID_PROBLEM`, model intake'teki `INTAKE_INVALID` ve v1 import zarfı korunur.
- JSON yeniden yükleme testi karar paketinin tümünü problem olarak vermez; `packet.problem` alanını canonical parser'a verir. CSV/XLSX sonuç dışa aktarımı ve takvim editörü sunulmaz.
