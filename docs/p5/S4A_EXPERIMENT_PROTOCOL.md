# P5/S4-a — Bağımsız örneklerde CP-SAT / adaptive_lns_matched / lns_qaoa deney protokolü (Issue #166)

> Bu belge bir **protokoldür**; tam deney çalıştırılmadı. Kuantum avantajı, üstünlüğü veya üretime hazırlık iddiası YOKTUR. **`lns_qaoa` (ve tüm QAOA/Quantum Local yolları) yerel simülatörde çalışır, QPU değildir**; ölçülen duvar süresi state-vector simülasyonunun CPU maliyetidir. H4.2, `experiments/m3`, S3-c ham kayıtları (720) ve manifesti değiştirilmez. Makine-okunur karşılığı: `reports/p5_s4a_design.json` (`design_sha256`), kod: `qit_solver/p5_s4a_protocol.py`.

## 1. S3-c/S3-d'den devralınan bulgular (tasarımı belirleyenler)
1. S3-c örnekleri CP-SAT için önemsizdi: 24 örneğin tamamında CP-SAT ≈0,16 s'de OPTIMAL; `adaptive_lns_matched` ≡ CP-SAT (fark 0). Ayırt edici güç yok → S4'te **zorluk yeniden tasarlandı** (§2).
2. 5 tekrar bağımsız örnek değildir (144/144 hücre özdeş) → S4'te istatistiksel birim **örnek (seed)**; tekrar yalnız süre gürültüsü içindir (W1–W4).
3. 24 örnek / çift <10 / çoklu karşılaştırma düzeltmesi yok (W2) → S4'te seed sayısı artırıldı, Holm/BH önceden tanımlı.
4. Başarısız çözüm çiftten düşünce kuantum lehine yanlılık (W1) → S4'te **ITT imputasyonu** birincil (§6).
5. Bütçe türleri (adım/saniye/shot) eşdeğer değildi → S4'te tüm yöntemlere **aynı duvar saati W** (§4).

## 2. Problem boyutu ve zorluk
Üretici: `scaling_generator.generate_scaling_instance` (kaynak atama, `total_cost`). Preflight'ta (512 MiB, 1 worker, CP-SAT 3 s) ölçülen CP-SAT davranışı: MED/HIGH bandı n=20…300'de ≤0,1 s OPTIMAL (zorluk yok); **yalnız LOW bandı n≥80'de zorlaşır** (n=100: 1–2 s OPTIMAL; n=120–150: 3 s'de FEASIBLE, boşluk %56–80). n=300 üretimi ≈12 s, n=600 >25 s → n≤120 seçildi (üretim ≤1,2 s).

| Katman | n | Bant | Rol | Preflight (seed_0, CP-SAT 3 s) |
|---|---|---|---|---|
| `ctl_n60_low` | 60 | LOW | kontrol/beraberlik doğrulaması | OPTIMAL, 0,47 s |
| `mid_n100_low` | 100 | LOW | orta zorluk | FEASIBLE, boşluk 69 |
| `hard_n120_low` | 120 | LOW | zor | FEASIBLE, boşluk 80 |

`quantum_local` (≤16 qubit, n≤4) bu protokol dışıdır; yalnız `lns_qaoa` (alt-problem ≤4 görev ≤16 qubit, 1024 shot) kuantum yoludur.

## 3. Örneklem
- Katman başına **40 bağımsız seed** → **120 örnek**; `seed_i = 20261200 + 7919·i` (el ile seçilmez, sonuçtan bağımsız). Üretici hata verirse S3-b kuralı (`seed + 7919·k`) ve yedek zinciri manifestte önceden yazılır; çözücü sonucuyla seçim yasak.
- Yöntemler 3 (CP-SAT, `adaptive_lns_matched`, `lns_qaoa`) × W bütçesi 2 (`tight`=3 s, `standard`=10 s) → **720 birincil koşu** (+ süre gürültüsü için ilk 6 seed × 3 katman × 3 yöntem × standard × 2 ek tekrar = 108 koşu).
- Birim = örnek; aynı örnekteki üç yöntem eşleşiktir. Seed'ler katmanlar arası eşleşik değildir.
- Güç (yaklaşık, normal kuramı, eşleşik, %80 güç): n=40 → asgari saptanabilir d ≈ **0,44** (düzeltmesiz) / **0,57** (Holm, m=9). d = ortalama Δ / Δ'nın SS'si. Bunun altındaki etkiler güvenle saptanamaz; sonuç "etki yok" diye okunamaz (eşdeğerlik ayrıca §7).

## 4. Eşleştirme ve kaynak denetimi
- **Duvar saati**: her yöntem aynı W alır (başlangıç sezgiseli dahil; örnek üretimi/doğrulama hariç). Birim saniye; adım/shot'a çevrilmez.
- **CP-SAT**: `time_limit=W`, `num_workers=1`, `random_seed=seed`. OPTIMAL ile erken biterse gerçek süre raporlanır.
- **LNS kolları** (`adaptive_lns_matched`, `lns_qaoa`): **aynı** `classical_heuristic` başlangıç çözümü, k=4, `high_cost_priority` politikası, seed. Üretim harness'ı duvar-süresi kapağı sunmadığından (üretim kodu değişmez): adım kapağı S_max ile **bir kez** koşulur ve maliyet W anındaki kayıt noktasından okunur (`cost_at_wall`: kümülatif adım süresi ≤ W olan son adımın incumbent'ı). S_max kuralı: `ceil(1,5·W / preflight medyan adım süresi)` (sonuca bakılmaz). Öncül özellik (budget=3 koşusu budget=6'nın önekidir) preflight'ta **doğrulandı**.
- **Adım hızı farkı**: `lns_qaoa` adımı ≈0,245 s, `adaptive_lns_matched` adımı ≈0,0006 s (×~400). Eşit duvar saatinde QAOA ≈12–40 komşuluk, matched LNS binlerce komşuluk değerlendirir; bu nedenle **aynı komşuluk dizisi** kontrolü ortak önek üzerinde yapılır: ilk komşuluk eşitliği, ortak önek uzunluğu, adım başına eşitlik oranı, `initial_assignment_sha256`, adım başına k, `neighborhood_trace_sha256` kaydedilir. Ek **ikincil adım-eşleşik analiz** (aynı S adım; yalnız alt-çözücü farkı) ayrı raporlanır.
- **Kaynaklar**: tek worker, thread=1 (`OPENBLAS/OMP_NUM_THREADS=1`), sıralı yürütme, aynı makine, `SEEDED_SHUFFLE` sırası, her koşu ayrı alt-süreç, `RLIMIT_AS`=512 MiB (uygulanamazsa çözücü başlatılmaz, fail-closed), süreç zaman aşımı `min(3·W, 120 s)`. Süre gürültüsü tabanı 108 ek koşudan raporlanır.
- **Sınırlama**: eşit duvar saati eşit *kaynak/adalet* değildir: QAOA simülasyonu CPU'da state-vector hesabıdır; QPU süresi değildir. CP-SAT'a LNS başlangıcı warm-start olarak verilmez (ayrı bir varyant olurdu).

## 5. Durdurma kuralları
- Koşu: süreç zaman aşımı kesin; zaman aşımı/OOM/hata **nihai sonuçtur, yeniden denenmez**.
- Deney: **sabit örneklem; ara bakış ve erken durdurma yok**; sonuca bakarak seed eklenmez/çıkarılmaz.
- Abort: `RLIMIT_UNAPPLIED` veya OOM oranı >%5 → dur, BLOCKED; kısmi sonuç yayınlanmaz. Checkpoint + manifest/matris SHA denetimi ile devam (S3-b altyapısı).

## 6. Başarı ve başarısız çözümler
- **Başarı**: status ∈ {OPTIMAL, FEASIBLE} ∧ bağımsız doğrulama VALID ∧ W içinde sonuç. FEASIBLE asla OPTIMAL sayılmaz.
- **Birincil (ITT)**: başarısız koşunun maliyeti = ortak başlangıç çözümü maliyeti (hiçbir yöntem bundan kötü sonuçla ödüllendirilmez).
- **Duyarlılık**: (a) tam-vaka (hayatta kalma yanlılığı uyarısıyla), (b) en kötü durum (örnekteki en yüksek maliyet).
- Başarısızlık gizlenmez; nedenleri (TIMEOUT/OOM/SOLVER_ERROR/VALIDATION) dağılımla raporlanır.

## 7. İstatistik planı (önceden tanımlı)
- **Birincil uç nokta**: göreli maliyet farkı Δ = (cost_yöntem − cost_ref)/cost_ref, örnek başına eşleşik. Karşıtlıklar: `lns_qaoa−cp_sat`, `adaptive_lns_matched−cp_sat`, **`lns_qaoa−adaptive_lns_matched`** (kuantum için birincil: yalnız alt-çözücü farkını izole eder).
- **Betimleyici**: başarı oranı (Wilson %95 GA), Δ ve süre için **medyan / IQR / p95**.
- **Çıkarım**: Wilcoxon işaretli sıra (n≤25 tam, aksi normal yaklaşım, bağ+süreklilik düzeltmeli; sıfırlar atılır, n_etkin raporlanır) + tam işaret testi (duyarlılık); medyan Δ için **yüzdelik bootstrap %95 GA** (10 000, seed 20261201, birim=örnek); eşleşik başarı için McNemar tam testi.
- **Çoklu karşılaştırma**: birincil aile = 3 karşıtlık × 3 katman = **9 test** (`standard` bütçe) → **Holm–Bonferroni** FWER 0,05. `tight` bütçe ve ikincil uç noktalar **Benjamini–Hochberg** FDR 0,05, keşifsel etiketli.
- **Eşdeğerlik**: "kötü değil" ancak Holm-düzeltmeli GA üst sınırı < +%1 ise; aksi INCONCLUSIVE.
- **Beraberlik kuralı**: hücrede Δ=0 oranı >%80 ise hücre bilgi taşımaz → INCONCLUSIVE (NOT_WORSE verilmez). Preflight'ta greedy+yerel arama başlangıcı 4'lü komşuluklarda zaten yerel-optimal göründüğünden (300 adımda iyileşme 0) LNS–LNS beraberliği **bekleniyor** (§8, risk 1).
- **Hükümler**: yalnız `NOT_WORSE` / `WORSE` / `INCONCLUSIVE`. "Kuantum avantajı/üstünlüğü/üretime hazır" hükmü **üretilemez** (kodda yok, testle korunur).

## 8. Riskler ve açık noktalar
1. **LNS iyileştirme alanı yok**: preflight'ta (n=120, 300 adım) matched LNS 0 iyileştirme yaptı; QAOA kolu da başlangıcı aştığı gözlenmedi (6 adım). Bu durumda iki LNS kolu başlangıç sezgisini döndürür ve CP-SAT'tan farkı yalnız CP-SAT'ın W içindeki zayıflığından gelir. Hafifletme: beraberlik kuralı (§7). S4-b'de, sonuç görülmeden önce, **daha zayıf ortak başlangıç** varyantı (ör. tek-geçiş greedy, ortak) pilotla doğrulanmalı; bu aşamada denenen zayıf-başlangıç probu verimsiz kaldı (süre aşımı), bu yüzden **doğrulanmadı** ve protokole katılmadı.
2. n=100 katmanı CP-SAT için sınırda (1–2 s); `tight` bütçede OPTIMAL kaçabilir, `standard`'da çoğu bitebilir (zorluk W'ye bağlı, bu istenen bir özellik).
3. QAOA adım süresi 0,43 s'ye kadar çıkıyor (maks); W=3 s'de yalnız birkaç QAOA adımı yapılabilir; `tight` bütçe QAOA için kısıtlayıcıdır (beklenen, raporlanacak).
4. `lns_qaoa` en yüksek bellek: VmPeak ≈331,5 MiB (RLIMIT_AS=512 MiB altında ≈180 MiB pay).
5. Süre ölçümleri tek makineye/yüke özgüdür; ek 108 koşu gürültü tabanını verir.
6. S4-b'de gereken yeni çalışma: ölçüm işçisine adım-başına iz (süre, incumbent, komşuluk), `cost_at_wall` okuması, yeni manifest + SHA, Holm/BH/bootstrap analiz hattı (hazır yardımcılar bu PR'da). Üretim çözücü kodu değişmez.

## 9. Uygulama aşaması (S4-b) için kapılar
Manifest/matris SHA sabitlenmeli; checkpoint kesinti testi; RLIMIT probu; ≤24 sa tahmin (§ fizibilite: üst sınır ≈1,95 sa); tam deney yalnız ayrı onaylı adımda.
