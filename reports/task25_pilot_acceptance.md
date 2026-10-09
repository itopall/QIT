# Task 25 — Kontrollü sentetik pilot inceleme raporu

**Nihai karar: ACCEPTED / CLOSED.** Kabul yalnızca kontrollü sentetik pilot kapsamındadır; gerçek işletme verisiyle başarı, üretim ölçeği veya kuantum avantajı kanıtı değildir.

## 1. Başlangıç bütünlüğü

Başlangıçta çalışma ağacının temiz olduğu ve `HEAD`, `v0.1.0^{}` ile `origin/main` değerlerinin aynı `2892ec5493c12681f0c4db4a8ec8982f6424518b` commitine işaret ettiği [protokolde](task25_pilot_protocol.md) kayıtlıdır. Bu başlangıç `git status --porcelain` çıktısı ayrı bir ham kanıt olarak saklanmadı; temizlik ifadesi yalnızca eşzamanlı protokol kaydına dayanır ve sonradan bağımsız doğrulandığı iddia edilmez. Başlangıç belgeleri okundu. Algoritma, ürün API'si, M1/M2 araştırma kayıtları ve Task 24 kabulü değiştirilmedi.

## 2. Kullanılan veri setleri

[Manifest](task25_pilot_manifest.json) içindeki 20 benzersiz, sentetik JSON girdisi [inputs](../experiments/task25/inputs/) altında saklanır: 10 iş gücü/kaynak atama (W01–W10) ve 10 paralel makine çizelgeleme (S01–S10). Her ailede 3 küçük, 3 orta, 4 daha zor örnek vardır. Üretim seedleri, tam girdi SHA-256 değerleri, karmaşıklık tahminleri, referans planlar, sürüm ve ortam bilgisi manifesttedir. Kanonik parser ve yeniden ayrıştırma kontrolleri geçti. Veri gerçek müşteri veya kişisel bilgi içermez.

## 3. Yöntem bazında sonuçlar

| Aile | Yöntem | Başarılı | Atlanan | Hata/timeout | Seçilen yöntem | Medyan duvar süresi |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| Atama | Referans | 10/10 | 0 | 0 | Sabit round-robin | 0,3420 sn |
| Atama | Auto | 10/10 | 0 | 0 | 5 Exact, 5 Heuristic | 0,3489 sn |
| Atama | Exact | 6/10 | 4 | 0 | Exact | 0,3645 sn |
| Atama | Heuristic | 10/10 | 0 | 0 | Heuristic | 0,3524 sn |
| Çizelgeleme | Referans | 10/10 | 0 | 0 | Sabit round-robin | 0,3400 sn |
| Çizelgeleme | Auto | 10/10 | 0 | 0 | 5 Exact, 5 Heuristic | 0,3539 sn |
| Çizelgeleme | Exact | 6/10 | 4 | 0 | Exact | 0,3630 sn |
| Çizelgeleme | Heuristic | 10/10 | 0 | 0 | Heuristic | 0,3326 sn |

Exact atlamaları W07–W10 ve S07–S10 için tahmini arama karmaşıklığının 50.000 güvenlik sınırını aşmasından kaynaklanır. Bunlar başarı sayılmadı. Auto, mevcut 10.000 seçim eşiği nedeniyle W06 ve S06'da Heuristic seçti; bu örneklerde ayrıca güvenli Exact çalıştırıldı. Her sonuç, hata sınıfı, süre ve ham dosya adı [sonuç JSON'unda](task25_pilot_results.json) bulunur. Çalıştırılan 52 QIT denemesinin tamamı başarılıdır; 8 Exact atlaması, 0 timeout ve 0 hata vardır.

## 4. Bağımsız doğrulama

20 benzersiz girdi için birincil çalıştırmada 20 referans + 20 Auto + 12 güvenli Exact + 20 Heuristic = **72 çalıştırılan deneme** vardır; 8 Exact `SKIPPED` kaydı deneme sayısına dahil değildir. Aynı 72 deneme bir kez tekrarlandı: **72 birincil + 72 tekrar = 144 çalıştırma**. Her çalıştırmanın taze bağımsız validator denetimi `VALID / MATCH` verdi; tekrarlar aynı çözüm ve amaç değerini üretti. Çalıştırma başına stdout, stderr ve validator olmak üzere üç dosya saklandı: **144 × 3 = 432 ham kayıt**. [Denetim kaydı](task25_audit.log) 20 girdi SHA-256 eşleşmesini, 144 validator yeniden hesaplamasını ve 432 ham dosyayı doğrular. Bu dosyalar [raw](../experiments/task25/raw/) altındadır.

## 5. Performans ve referans karşılaştırması

Atamada 10 Auto ve 10 Heuristic çözümünün toplam maliyet farkı referansa göre −52 ile −5 arasındadır. Güvenli 6 Exact çözümünde fark aynı aralıktadır. Atama Heuristic bu 10 örnekte Auto ile aynı amaç değerini buldu; genelleme yapılamaz.

Çizelgelemede Auto ve Heuristic için makespan farkı referansa göre −13 ile −1 arasındadır. Altı Exact çözümünde fark −13 ile −3 arasındadır. Auto, üç örnekte (S02, S03, S05) Heuristic'ten 1 zaman birimi daha iyi makespan buldu; diğerlerinde eşit veya S06'da Heuristic ile aynıydı. S06 Exact, Auto/Heuristic'ten 1 birim daha iyi sonuç verdi. Bu farklar aynı JSON girdi ve amaç üzerinde hesaplandı.

Süreler tek yerel duvar süresi gözlemidir ve Python alt süreç başlatma/ithalatını içerir; yaklaşık 0,3–0,4 saniyelik medyanları solver içi hız üstünlüğü için kullanmak uygun değildir. Exact ve Heuristic'in farklı hesaplama yükleri vardır. Referans sabit, uygulanabilir bir plan olup güçlü klasik baz çizgi veya optimum değildir; referansa göre iyileşme ürün/algoritma üstünlüğü iddiası taşımaz.

## 6. Test ve regresyon kanıtları

Tekrar üretim komutu ve sınırlar [protokolde](task25_pilot_protocol.md) kayıtlıdır. Önceki tam çevrimdışı `python3 -m pytest -q` sonucu **442 passed, 1 skipped, 19 warnings**, çıkış 0; [test ham kaydı](task25_pytest.log) ve [çıkış kodu](task25_pytest.exit) saklandı. Önceki `git diff --check`, yeni dosya biçim/JSON ve pilot betiği sözdizimi denetimi [son inceleme kaydında](task25_final_checks.log) yer alır. Oradaki 460 dosyalık sayımın kapsamı ve sonraki 461 dosyalık listeyle farkı [tarihli ek denetim kaydında](task25_evidence_reconciliation_2026-10-09.log) açıklanır.

Kapanış sırasında deneyler ve testler yeniden yürütülmedi; saklanan sonuçlar, test kaydı ve kanıt dosyalarının bütünlüğü yeniden kontrol edildi. 460 dosyalık ilk denetimin özgün komutu ve tam yol listesi korunmadığından, 460/461 farkına ilişkin açıklama makul bir uzlaştırmadır; ilk denetimin kesin kapsamı bağımsız olarak kanıtlanmış sayılmaz.

## 7. Açık riskler

- Yalnızca sentetik ve küçük yerel örnekler ölçüldü; gerçek işletme kuralları, gerçek veri, üretim ölçeği ve operasyonel başarı kanıtlanmadı.
- Atama örnekleri tüm işlerin üç çalışana uygun olduğu basitleştirilmiş yetkinlik durumudur; dar uygunluk veya çözümsüzlük davranışı bu veri setinde ölçülmedi.
- Referans round-robin planı zayıf olabilir. Ona göre daha düşük maliyet veya makespan, güçlü bir karşılaştırıcıya üstünlük anlamına gelmez.
- Süre ölçümü alt süreç açılışını içerir; tek tekrar çiftinden istatistiksel hız iddiası kurulmaz.
- Ürünün mevcut manuel alan hata gösterimi ve süreç ağacı belleği sınırları Task 24'teki gibi açıktır. Kuantum avantajı veya üretim ölçeği iddiası yoktur.

## 8. Sonuç

**ACCEPTED / CLOSED.** Kontrollü sentetik pilot için 20 girdi tanımlı ve bütünlüğü doğrulanmış; çalıştırılan bütün çözümler bağımsız `VALID / MATCH` denetiminden geçmiş; 8 güvenlik atlaması açıkça raporlanmış; ham kanıtlar ve yeniden yürütme komutu saklanmıştır. Kabul bu sentetik pilotun sınırlarıyla sınırlıdır.
