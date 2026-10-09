# Task 25 — Kontrollü sentetik pilot protokolü

## Başlangıç ve kapsam

Başlangıçta `main`, `HEAD`, `v0.1.0^{}` ve `origin/main` aynı `2892ec5493c12681f0c4db4a8ec8982f6424518b` commitidir; `git status --porcelain` boştur. Araştırma M1/M2 kanıtları ve Task 24 kabulü kapsam dışıdır.

`experiments/task25/pilot.py` sabit seedlerle 10 kaynak atama ve 10 paralel makine çizelgeleme girdisi üretir. Küçük/orta/zor boyutlar ürünün yerel güvenli sınırlarını örnekler; üretim ölçeği temsil etmez. Atamada tüm işler üç kaynağa uygundur, her kaynağın iş adedi kapasitesi vardır ve DROP kapalıdır. Maliyetler sentetik saat × saatlik ücret artı sentetik küçük farktır. Çizelgelemede iki veya üç makine, pozitif süre, uygunluk ve serbest bırakma zamanı kullanılır. Yalnızca mevcut kanonik veri alanları kullanılır.

## Ölçüm ve adil karşılaştırma

- Her girdi UTF-8 JSON dosyasıdır; dosya SHA-256 değeri manifestte saklanır. Kanonik parser ve `to_dict()` dönüşüyle veri bütünlüğü kontrol edilir.
- Referans plan atamada görev sırasına göre sabit round-robin kaynak ataması, çizelgelemede sabit round-robin list planıdır. Aynı girdi, aynı amaç ve aynı kısıtlar altında QIT validator ile doğrulanır. Bu plan optimum iddiası taşımaz.
- Her girdi için `reference`, `auto`, `exact_reference`, `classical_heuristic` ayrı alt süreçlerde ve aynı ortamda çalışır. Sıra sabittir. Alt süreç başlatma maliyetini içeren `perf_counter_ns` duvar süresi kaydedilir; süreler tek koşu gözlemidir, hız üstünlüğü kanıtı değildir.
- Auto varsayılan 10.000 exact seçim eşiğini kullanır. Exact yalnızca tahmini karmaşıklık ≤50.000 ise çalıştırılır. Daha büyük örnekler `SKIPPED` ve gerekçesiyle kaydedilir; güvenlik sınırı aşılmaz. Her alt süreç 15 saniye sınırıyla sonlandırılır. Timeout, hata, atlama başarı sayılmaz.
- Kaynak atama heuristic seedleri ürünün sabit `[20261001, 20261002, 20261003, 20261004, 20261005]` listesidir. Exact, Auto ve çizelgeleme heuristic deterministiktir; rastgele seed kullanmaz. Veri üretim seedleri her girdi için manifesttedir.
- Başarılı çıktılar alt süreç içinde ve ebeveyn süreçte yeniden bağımsız validator çağrısıyla `VALID / MATCH` doğrulanır. Ebeveyn raporu ham `*.validator.json` dosyasında saklanır. Başarılar aynı yapılandırmayla ikinci kez çalıştırılıp çözüm ve amaç eşitliği karşılaştırılır. Süre eşitliği beklenmez.
- `delta_from_reference = QIT amacı − referans amacı`; iki ailede de daha küçük değer daha iyidir. Kaynak atamada toplam maliyet, çizelgelemede makespan kullanılır. Exact tamamlanırsa optimumluk yalnızca o girdiye ilişkin exhaustive solver sonucudur.

## Tekrar yürütme ve kanıt

Proje kökünden `python3 experiments/task25/pilot.py` komutu girdileri, manifesti, sonuçları ve `experiments/task25/raw/` altındaki her denemenin stdout/stderr ve validator raporlarını yeniden üretir. Manifest ortam ve sürümü içerir. `OPENAI_API_KEY`, `QIT_RUN_OPENAI_LIVE` ve `PYTHONPATH` alt süreçlerden kaldırılır. Dış servis, QPU ve ücretli API kullanılmaz. JSON sonuç dosyası her girdi sonunda güncellenir; kesinti halinde tamamlanmış girdiler korunur.
