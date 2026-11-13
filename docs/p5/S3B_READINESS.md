# P5/S3-b — 720 koşuluk ana deney hazırlık raporu (Issue #166)

> Kuantum üstünlüğü/avantajı, üretime hazırlık veya ölçek iddiası YOKTUR. H4.2 hükmü üretilmez. 720 koşuluk ana deney **çalıştırılmadı**. Üretim çözücüleri, S2-d/S2-f/S3-a altyapısı, H4.2 ve `experiments/m3` değişmedi (yalnız yeni orkestrasyon modülü, betik ve test eklendi).

## Karar: **READY** (720/720 koşu üretilebilir ve desteklenir; ana deney çalıştırılmadı)

İlk sürümde karar BLOCKED idi: `ra_s2e_small_high_s101` üretilemiyordu (15 koşu). Bu düzeltmeyle yalnız o örneğin seed'i değiştirildi; tüm kapılar geçti: manifest SHA-256, matris tutarlılığı, 720/720 üretilebilirlik ve destek, RLIMIT_AS probu, bellek payı, checkpoint/devam testi, probe koşuları (altyapı hatası yok). READY kararı `decide()` ile otomatik verilir (herhangi bir kapı başarısızsa BLOCKED).

### Başarısızlığın nedeni
`calibrate_capacities`, n=4 HIGH için kapasite tabanını `round(4·0.20)=1` alır → (1,1,1). Seed 101'de uygunluk eşiği φ=60/192=**0.3125 > 0.30** (T04 yalnız 3 seçenek; 192 durum). Kalibrasyon yalnız kapasiteyi *azaltarak* ilerler ve `max(1, …)` alt sınırı olduğundan (1,1,1)'de takılır; 50 adım sonra `RuntimeError`. Üretici hata değil, n=4 için bant/kapasite tabanı sınırıdır; seed 42 (φ=73/256=0.285) ve 20261104'te eşik altında kaldığı için çalışır. Üretici koduna dokunulmadı.

### Yeni seed seçimi (sabit sıra, çözücü sonucundan bağımsız)
- Kural: aday_k = 101 + 7919·k (k=1,2,…; 7919 asal, adaylar yığılmaz). Ölçütler (sırayla): üretici hatasız; gerçek bant HIGH; ≤16 mantıksal değişken (qubit); `quantum_local` ön kontrolü SUPPORTED; diğer seed'lerle çakışmaz; mevcut `small_high` örneklerinden içerik olarak farklı.
- İzin tamamı manifestte (`design.seed_replacements[].selection.trace`). **Seçilen: 8020** (k=1, ilk adayda kabul): φ=0.285, kapasite (1,1,1), 16 değişken/16 qubit, içerik 42/20261104'ten farklı.
- Seçimde çözücü başarısı/maliyeti **kullanılmadı** (sonuca göre seçim yanlılık yaratırdı).
- Değişenler: yalnız `small_high` seed-yuvası 101 → 8020; `instance_id` `ra_s2e_small_high_s101` → `ra_s2e_small_high_s8020`; manifest hücrelerine `seed_slot` alanı eklendi (mantıksal yuva 101). Bu örnekteki eşleşen **üç çözücünün tümü** (cp_sat, classical_heuristic, quantum_local × 5 tekrar = 15 koşu) birlikte güncellendi; diğer 23 örnek, kimlikleri ve 705 koşu aynı. Toplam 720, kol dağılımı 360/270/90, çözücü ve tekrar dengesi aynı. Eşleştirme anahtarı `kol|örnek|çözücü|r<tekrar>`; yeni kimlik tüm kollarda tek içerik.
- Manifest SHA-256: `f4d0b9d1e83c…` → **`ae74d83f34ea…`**. S2-e'nin tarihsel `p5_s2e_prevalidation.*` raporları eski SHA'yı gösterir (o ön doğrulama `small_high_s101`'i koşmadı); yeniden üretilmedi.

### Seed çeşitliliği ve istatistiksel bağımsızlık (sınırlamalar)
- Seed başına örnek sayısı: 42 → 8 örnek, 20261104 → 8, 101 → 7, 8020 → 1. Yuva dengesi (240/240/240) korunur; gerçek seed dağılımı 240/240/225/15.
- **n=4 HIGH örneklerinin yapısı neredeyse sabittir** (tam uygunluk, kapasite 1/1/1, φ=0.285); seed yalnız maliyet matrisini değiştirir. Üç `small_high` örneği (42, 20261104, 8020) bu yüzden kısmen yapısal olarak benzer: bağımsız yapısal replikasyon değil, maliyet gerçekleşmesi replikasyonudur.
- Katman başına yalnız 2–3 örnek var; her örneğin 5 tekrarı **bağımsız örnek değildir** (deterministik çözücülerde tekrarlar özdeş; yalnız süre değişir). İstatistiksel birim örnektir (S2-e: tekrar medyanı); eşleştirilmiş çift sayısı çoğu katmanda <10 → "küçük örneklem" uyarısı geçerli, güven aralıkları dar çıkarım için yetersizdir.
- Seed paylaşımı: aynı seed farklı katmanlarda eşleşik değildir; yalnız aynı `instance_id` içi eşleştirme geçerlidir. `small_high` için 101 yuvası artık 8020 olduğundan `small_low` s101 ile aynı seed'i paylaşmaz (karşılaştırma katman içi olduğundan etkisi yok).
- **Duyarlılık (bilgi amaçlı, seçimde kullanılmadı):** `quantum_local` `small_high` örneklerinde seed 42/20261104/23858/39696/47615 için FEASIBLE, **8020 için `NO_FEASIBLE_SAMPLE`** (onarımsız tek atış 1024 shot'ta uygun örnek yok; deterministik → 5 tekrarın tamamı). Bu meşru çözücü sonucudur: başarı oranına başarısız girer, eşleştirilmiş maliyet farkında o örnek çifti düşer (small_high quantum çifti 2/3). Altyapı hatası sayılmadı; preflight'ta `expected_solver_outcomes` olarak kayıtlıdır. Sonuç yorumlanırken bu örnek ayrıca belirtilmelidir.

## 1. Matris doğrulaması (720 planlı)

- Manifest SHA-256 `ae74d83f34ea…` yeniden hesaplananla ve `build_manifest()` çıktısıyla eşit; sapma ValueError verir.
- 3 kol (A_core 360, A2_matched_lns 270, B_quantum_small 90) = **720** (hepsi yürütülebilir); C_walltime `PROPOSED_NOT_RUN` olduğu için hariç. 24 örnek, 3 seed yuvası × 240 koşu, 5 tekrar, tek problem ailesi (`constrained_resource_allocation`), tek amaç (`total_cost`).
- Denetlenenler: `instance_id == ra_s2e_<katman>_s<seed>`, (n, band) katmanla uyumu, seed manifestte, tekrar 1..5, yinelenen anahtar yok, her kolda her (örnek, tekrar) için kolun **tüm** çözücüleri ve CP-SAT referansı var, çözücü başına **tek** bütçe türü (saniye / adım / adım+shot / shot), örnek kimliği kollar arasında aynı içerik.
- Eşleştirme anahtarı: `run_key = kol|örnek|çözücü|r<tekrar>`. Kol anahtara girer: cp_sat her kolda ayrı koşudur; S2-d `run_id` kolsuz olduğundan kollar arası çakışırdı.
- Bütçe türleri eşdeğer sayılmaz (manifest `budget_equivalence: YOK`; denetimle zorunlu).

## 2. Çözücü destek/uygunluk sınırları

| Çözücü | Sınır | Matristeki durum |
|---|---|---|
| cp_sat | RA; saniye 2.0, 1 worker | 720/720 koşuda SUPPORTED |
| classical_heuristic | yalnız RA; 5×500 adım | SUPPORTED |
| adaptive_lns | n > k=4; 20 adım | n≥10 katmanlarında SUPPORTED; n=4'te `NOT_APPLICABLE` (matriste yok) |
| adaptive_lns_matched | n > 4; 8 adım | aynı |
| lns_qaoa | alt-problem ≤4 görev ≤16 qubit; 1024 shot ≤ MAX_SHOTS; 8 adım | tüm n=10/14/20 hücrelerinde SUPPORTED; gözlenen en çok 16 qubit |
| quantum_local | n ≤ 4 (≤16 qubit); 1024 shot | yalnız n=4 hücrelerinde SUPPORTED; n=10'da `NOT_SUPPORTED` |

Negatif problar (hepsi reddedildi): `quantum_local@n10`, `adaptive_lns@n4`, `adaptive_lns_matched@n4`, `lns_qaoa@n4`, `lns_qaoa` shot > MAX_SHOTS.

**Bulgu (bilgi, engel değil):** `p5_support.check_extended_support`, `quantum_local` için shot üst sınırını denetlemiyor (yalnız `lns_qaoa` yolunda). Matris sabit 1024 shot kullandığından etkisi yok; orkestratör `audit_support` içinde `QUANTUM_SHOTS ≤ MAX_SHOTS` denetler. Ayrı bir küçük düzeltme önerilir (üretim/destek kodu bu PR'da değişmedi).

## 3. Kaynak tahmini (ölçümlere dayalı)

Girdi: S3-a pilotu (80 gerçek koşu: n=4 ve n=10 core_med) + bu PR'daki ağır-katman probu (xl_med n=20, large_high n=14, core_high n=10 ve yeni 8020 örneği; 19 gerçek koşu, aynı alt-süreç/RLIMIT_AS yolu). Tek worker, thread=1.

| Kaynak | Tipik | İhtiyatlı | Yapısal en kötü |
|---|---|---|---|
| Toplam wall (720 koşu) | ≈7.5 dk (446 s) | ≈12.6 dk (756 s) | 6 sa (tüm koşular 30 s timeout) |
| CPU | ≈450 çekirdek-sn (1 çekirdek; CPU ≈ wall) | — | — |
| Bellek (VmPeak, RLIMIT_AS ölçütü) | maks gözlenen **331.5 MiB** (lns_qaoa) | 512 MiB sınırı → **≈180 MiB pay** | aşım → fail-closed hata kaydı |
| Disk | checkpoint ≈1 MiB; çıktılar dahil ≈4 MiB | — | — |

Çözücü başına ölçülen koşu başı wall (medyan / maks): cp_sat 0.16/0.18 s, classical_heuristic 0.11/0.13 s, adaptive_lns_matched 0.17/0.17 s, adaptive_lns 0.18/0.20 s (yalnız 3 probe), quantum_local 0.25/0.27 s, **lns_qaoa 2.17/2.34 s** (toplamın ≈%85'i; 180 koşu). Ağır katmanlar (n=14/20) süreyi gözlenebilir biçimde artırmadı. Önceki S2-e kaba tahmini (≈1 sa) ölçüme göre belirgin biçimde ihtiyatlıydı.

**Belirsizlik (açık):**
- `adaptive_lns` (S2-d varsayılanı, 20 adım) pilota girmedi; yalnız 3 probe koşusuna dayanır (ihtiyatlı senaryoda ×2).
- core_low/large_med için doğrudan ölçüm yok (core_high / large_high proxy); `adaptive_lns_matched@core_low/core_high` ekstrapolasyondur.
- Probe tek seed (42), tek tekrar; pilot 2 seed × 4 tekrar. Tek makine (20 CPU, Linux 6.8, Python 3.10). Yük altında/başka donanımda süre değişir.
- CP-SAT zor örneklerde 2 s sınırına dayanabilir (koşu başı üst sınır ≈2.5 s); ölçülen tüm CP-SAT koşuları 0.2 s altında OPTIMAL oldu, bu seed'ler dışına genellenmez.
- Gerçekçi aralık: **8–30 dk**; 6 sa yalnız yapısal tavandır. 5 tekrar için 720 koşuda lns_qaoa süre dağılımı p95'i ölçülmemiş küçük örneklemden gelir.
- Paralel koşu wall-time ölçümünü bozacağından önerilmez; tek worker korunur.

## 4. Kesinti-güvenli yürütme (yeni: `qit_solver/p5_s3b_readiness.py`)

Mevcut altyapıda checkpoint/devam **yoktu** (S2-d/S3-a tüm sonuçları bellekte tutup sonda yazıyordu; kesinti = tüm kayıp). Eklenen tasarım:

- **Günlük (JSONL)**: ilk satır başlık (`manifest_sha256`, `matrix_sha256`, dışlamalar, sınırlar) — `tmp + fsync + os.replace` ile atomik. Her koşu bir satır `{k, sha, r}`; satır `flush + fsync` sonrası işlenmiş sayılır, satır SHA-256 içerir.
- **Doğrulama (açılışta)**: manifest SHA, matris SHA ve dışlama kümesi uyuşmazsa `CheckpointError` (başka deneyin checkpoint'i yeniden kullanılamaz). Ortadaki bozuk satır/SHA uyuşmazlığı fail-closed; yalnız **yırtık son satır** (kesinti) kırpılır ve o koşu yeniden yapılır.
- **Tekilleştirme**: aynı `run_key` ikinci kez eklenirse yok sayılır (ilk kayıt kazanır) ve sayılır.
- **Tekrar çalıştırma güvenliği**: `run_resumable` tamamlananları atlar; sıra, manifest `order_seed` ile deterministik karıştırmadır (anahtara göre sıralanıp karıştırılır), bu yüzden devam aynı sırayı sürdürür. Üçüncü çağrı 0 koşu yürütür.
- **Tek yazar**: `flock` ile ikinci süreç reddedilir (tek worker kuralı).
- **Fail-closed**: `RLIMIT_UNAPPLIED` kaydı checkpoint'e yazılmaz, yürütme durur. Zaman aşımı/OOM/çözücü hataları nihai sonuç olarak kaydedilir (otomatik yeniden denenmez).
- Her koşu `run_one` ile S2-d işçisini alt-süreçte çağırır: RLIMIT_AS 512 MiB (uygulanamazsa çözücü başlatılmaz), `OPENBLAS/OMP_NUM_THREADS=1`, süreç timeout'u 30 s varsayılan, 120 s üst sınır (`clamp_timeout`).

Doğrulama: birim testleri (kesinti → devam → tekrar, yinelenen kayıt, manifest/matris uyuşmazlığı, yırtık kuyruk onarımı, ortada bozulma, kilit, RLIMIT fail-closed, karar mantığı). Preflight'ta gerçek matristen 19 koşuluk alt küme 6 koşu + kesinti simülasyonu → devam → yeniden çalıştırma ile geçti (≈9 s; tavan 2 dk).

## 5. Riskler

1. `quantum_local` seed 8020'de deterministik `NO_FEASIBLE_SAMPLE` verir (yukarıda); small_high kuantum çifti sayısı azalır.
2. `adaptive_lns` ve n≥14 katmanları için örneklem küçük; süre tahmini bu nedenle ±2× belirsiz.
3. VmPeak payı ≈180 MiB; lns_qaoa en yüksek (331 MiB). Daha büyük/gürültülü ortamda aşım fail-closed hata üretir, deneyi bozmaz ama ilgili hücre eksik kalır.
4. Çalıştırıcı bu PR'da ana deneye bağlanmadı (betik yalnız denetim + probe yapar); ana koşu için ayrı onaylı adım (S3-c) gerekir.
5. `quantum_local` shot üst sınır denetimi destek katmanında yok (bilgi).
6. FEASIBLE sonuçlar OPTIMAL sayılmaz; kuantum yolları yerel simülatördür, QPU değildir; bütçe türleri eşdeğer değildir.

## Çalıştırma

```bash
python3 scripts/run_p5_s3b_readiness.py   # denetim + ≤2 dk preflight → reports/p5_s3b_readiness.json
python3 -m pytest tests/test_p5_s3b_readiness.py -q
```
