# Task 28D — Pilot kanıtı onarımı

Durum: **READY_FOR_INDEPENDENT_REVIEW**. Bu çalışma nihai pilot kabul kararı değildir. Dal `main`, başlangıç HEAD `fba5cd722761195ff85daa0545bbc97c0b2f4764`. Task 28A/B dosyaları ve `reports/task28b_evidence/run_2026-10-13/` paketi değiştirilmedi. Yeni yürütmeler `task28d_evidence/rework_2026-10-14_0350/` altındadır; eski vaka yürütmeleri gibi gösterilmez.

## P11 kök neden

Eski `chrome-main.har` içindeki son M3 senaryo/export `operation_id` değeri `10cb958f956490d45135af9b5475747a6a4a24fe9e0e61628696b89c820b8806`; eski indirilen dosyada değer `6e9185e9-79ef-414c-8958-a46643603e43` UUID'sidir. **UUID'nin SHA-256 değeri HAR değerine tam eşittir.** `operation_id` dışındaki indirilen JSON ve HAR export JSON alanları birebir aynıdır. HAR kimliği redakte edilmiştir; 28C'deki görünür ayrışma bir sunucu veya UI yarış kusuru değildir. M1'in eski redakte ID'si `67c4aa7f927f4fbc6fd6975e5c19f8c1194bde1dee46241b6ba4b24d06a51123`; özgün M1 UUID'si eldeki pakette yoktur. M1 ilk isteği M3'ten önce başlatıldı, geciktirilmiş M1 yanıtı M3'ten sonra tamamlandı. Sunucu 200 yanıtları gerçek HAR girdilerindedir. [Kök neden ve giriş/süre eşlemesi](task28d_evidence/rework_2026-10-14_0350/P11/root_cause.json).

## Hedef vaka sonuçları

| Vaka | Onarım kaydı | Sonuç |
| --- | --- | --- |
| P01 | Ayrı çerez oturumlarından gerçek CSV ve XLSX preview 200; tam canonical eşit, iki digest yeniden hesaplanınca base fixture referansı. | Kanıt tamamlandı. |
| P07 | Eski onayla ilk exact solve 200; aynı onaydan takvim editörü başlatılınca eski solve 409 `APPROVAL_STALE`; M1 bakım `[3,5)` yeni onayı ve solve 200/10, oracle ihlalsiz. | Kanıt tamamlandı. İlk harness 400 ve snapshot tavanı 413 denemeleri saklandı. |
| P09 | Compare ve exact/heuristic solve aynı oturum/onay ID'siyle çağrıldı; üç yanıtın problemi base canonical. İki aday plan bağımsız oracle ile geçerli, objective 10; compare satırlarıyla tutarlı. | Kanıt tamamlandı. |
| P12 | Gerçek Chrome'da base V2 CSV preview/onay/solve ve JSON indirme. İndirilen dosya HTTP export gövdesine ve UI solve paketine JSON düzeyinde eşit; canonical base, plan oracle ihlalsiz. | Kanıt tamamlandı. |
| P14 | Önceki performans eşikleri değiştirilmedi. İlk yeni dört karar grubunun tam paketleri korundu; compare/scale kısmının dış benchmark ile çakışması açıkça kaydedildi ve bu süreler kabul kanıtı yapılmadı. Dış yük bittikten sonra [temiz attempt2](task28d_evidence/rework_2026-10-14_0350/P14/attempt2/independent_audit.json) ayrı kaydedildi: dört grupta 5+30 ölçüm, 140 tam HTTP paketi, compare adaylarıyla 175 bağımsız geçerli plan, her örnekte CPU/RAM. p95 base exact **346,452**, heuristic **338,331**, compare **338,692** ms (her biri ≤5000); ölçek heuristic **353,103** ms (≤10000). Hata yok. Eski run'ın import/Chrome/busy/timeout ölçümleri kendi SHA manifestinde korunuyor. | Karar örneği ve eşik kanıtı tamamlandı. |
| P15 | Ayrı tek worker Uvicorn sürecinin başlama/kapanma logları, farklı PID'leri ve aynı çerezli HTTP zinciri saklandı. Eski onay restart sonrası 409 `APPROVAL_NOT_FOUND`; taze preview/onay/solve 200/10 ve oracle ihlalsiz. Eski run'ın gerçek TTL kanıtları korunuyor. | Kanıt tamamlandı. |

Yeni rework klasöründeki betikler kanıt toplama harness'idir; üretim kodu, fixture, oracle referansı veya eşik değişikliği değildir. Dış simülasyon yükü hiçbir şekilde durdurulmadı veya müdahale edilmedi.

## Regresyon ve kapsam

Task 28A oracle testleri **7/7 PASS**. İlgili Task 27C-A/27C-B + Task 28A regresyonları **178 PASS / 2 warning**. Yeni test logları rework dizinindedir. Eski SHA manifesti başlangıçta ve bitişte **106/106** eşleşti. Yeni [kaynak dizini](task28d_evidence/rework_2026-10-14_0350/provenance.json) ve [50 dosyalık SHA manifesti](task28d_evidence/rework_2026-10-14_0350/manifest.sha256) yeni dosyaları ayrı tanımlar; **50/50 SHA** eşleşti. `git diff --check` PASS. Başlangıç ve bitiş çalışma ağacında üretim kodu değişikliği yoktur; yalnız yeni Task 28D raporu ve kanıt dizini eklendi.

## Açık kusur ve inceleme sınırı

Bu onarımda doğrulanmış bir üretim kodu kusuru bulunmadı. P11'deki farklı görünen kimlik, HAR redaksiyonudur; eski paket sessizce düzeltilmedi. P14'ün dış yükle çakışan ilk yeni süre örnekleri korunuyor fakat performans kabulünde kullanılmıyor. Bağımsız inceleyici P11 SHA dönüşümünü, P12 gerçek indirme eşitliğini ve P14 temiz attempt2 örneklerini yeni manifestten yeniden denetlemelidir.

Çok worker, gerçek işletme verisi, restart sonrası kalıcı snapshot ve kurumsal güvenlik kapsam dışıdır. Tek makine performans ölçümü üretim kapasitesi iddiası değildir.
