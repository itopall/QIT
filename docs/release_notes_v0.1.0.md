# QIT Solver v0.1.0 — yerel pilot sürüm adayı

Durum: **İnceleme bekliyor.** Task 23'te kabul edilen ürünün sürüm kimliği ve kullanım belgeleri hazırlanmıştır. Bu belge yayın, dağıtım veya gerçek verili pilot başarısı ilan etmez. API yolu ve sözleşme sürümü `/v1`; ürün sürümü `0.1.0`'dır.

## Kapsam

- Linux ve Python 3.10+ üzerinde localhost, tek Uvicorn worker ile yerel çalışma.
- Kapasite/yetkinlik kısıtlı iş gücü atama ve paralel makine üretim çizelgeleme.
- Otomatik, güvenlik sınırına bağlı kesin ve klasik sezgisel yöntemler; küçük kaynak atama için isteğe bağlı deneysel yerel kuantum simülasyonu.
- İki ailede CSV/XLSX önizleme, açık onay, form düzenleme, bağımsız doğrulama, yöntem karşılaştırması, What-If ve JSON dışa aktarma.
- Yerel istek başına süre sınırı ve worker başına iki aktif solver yuvası varsayılanı.

## Bilinen sınırlamalar

- Manuel form hataları her zaman ilgili alanın yanında gösterilmez.
- `RLIMIT_AS` her solver sürecinin sanal adres alanına uygulanır; toplam süreç ağacı veya gerçek bellek kullanımı için cgroup v2 garantisi yoktur.
- Çok worker desteklenen yerel kullanım kapsamı dışındadır; kapasite sınırı worker başınadır.
- Kesin çözüm güvenlik sınırları nedeniyle her büyüklükte çalışmaz. Sezgisel çözüm optimum garantisi vermez.
- Gerçek kullanıcı verisiyle pilot, uzun süreli işletim, ölçek veya performans başarısı henüz kanıtlanmadı.
- Kuantum avantajı veya QPU tabanlı üretim çözümü iddia edilmez. Canlı OpenAI/ücretli API varsayılan akışın parçası değildir.

## Kanıt ve kullanım

Önceki uçtan uca kabul: [Task 23](../reports/task23_acceptance.md). Bu sürüm adayının doğrulama kayıtları: [Task 24 kabul kanıtı](../reports/task24_acceptance.md). Kurulum ve kullanım: [Türkçe kılavuz](user_guide_tr.md). Gerçek veri öncesi: [pilot kontrol listesi](pilot_checklist_tr.md).
