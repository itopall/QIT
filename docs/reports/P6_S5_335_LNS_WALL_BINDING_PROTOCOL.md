# P6/S5 #335 — Süre Bütçesi Bağlayıcı CP-SAT / Adaptive LNS (Matched) Deneyi: Ön Kayıt Taslağı

- **Issue:** #335 (önceki: #330; ön koşul #334, PR #337 ile `33edbe1`'de birleşti)
- **Tarih:** 2026-12-02
- **Taslak tabanı:** `origin/main` `78804ae` (PR #333 sonrası); dal 2026-12-02'de `33edbe1` (PR #337 sonrası) ile güncellendi.
- **Mühür:** `0b682265b01240a13179759b1faef7942433b08a` (PR #338 merge commit'i, 2026-12-03). Test edilen kod budur; ayrıntı §11.
- **Durum:** `SEALED / EXECUTED`. Koşu 2026-12-03'te K7 onayıyla mühür SHA'sında yapıldı; sonuç ve iddia denetimi `docs/reports/P6_S5_335_RESULT_AND_CLAIM_AUDIT.md` (§12). §0'daki K1–K6 kararları 2026-12-02'de onaylandı ve mühürle sabitlendi.
- **Koşucu:** `scripts/run_p6_s5_335_lns_wall_binding.py`. Testler: `tests/test_p6_s5_335_lns_wall_binding.py` (yalnız enjekte HTTP; gerçek çözücü çalışmaz).
- **Önceki deney:** P6/S5/S2 108 koşu, `docs/reports/P6_S5_S2_108_RUN_PROTOCOL.md` ve `docs/reports/P6_S5_S2_108_RESULT_AND_CLAIM_AUDIT.md`. O deneyin `NOT_SUPPORTED` sonucu, koşucusu ve raporları **değişmez**; bu belge onlara geriye dönük hiçbir şey eklemez.

---

## 0. Proje sahibinin kararı gereken noktalar

Taslak her madde için bir öneri içerir.

**Onay:** Proje sahibi 2026-12-02'de sohbette K1–K6 önerilerinin tamamını olduğu gibi kabul etti ("Önerileri onayla"). Bu kararlar koşudan sonra değiştirilemez. K7 (çalıştırma) bu onayın kapsamında değildir ve ayrı onay bekler.

| # | Karar | Seçilen | Değerlendirilen seçenekler | Durum |
|---|---|---|---|---|
| K1 | LNS adım bütçesi | **Üst sınır 1 000 000** (§3.3) | (a) 1 000 000 · (b) adapter varsayılanı 5000 · (c) başka bir değer | onaylandı |
| K2 | Örnek kümesi | **Yeni ve ayrık tohumlar 104, 105, 106** (§3.1) | (a) 104–106 · (b) 101–103 yeniden (önerilmez, §6) | onaylandı |
| K3 | Çözücü tohum ekseni | **42 ve 52 korunur; LNS için "tekrar" olarak okunur** (§3.5) | (a) koru · (b) LNS'i tek tohumla koş · (c) politika değiştir (#336 alanı) | onaylandı |
| K4 | Non-inferiority marjı | **%1 (108 ile aynı)** (§3.4) | (a) %1 · (b) başka bir marj | onaylandı |
| K5 | #336 (komşuluk havuzu yenileme) ile sıra | **Bu deney #336'nın davranış değişikliğinden önce koşar** (§6) | (a) önce bu deney · (b) #336 sonrası; iddia "havuz yenilemeli LNS" olur | onaylandı |
| K6 | Ek kol: aynı örneklerde LNS `budget=50` | **Eklenmez** (§3.9) | (a) ekleme · (b) betimleyici üçüncü kol olarak ekle (+54 koşu, koşucu değişir) | onaylandı |
| K7 | Çalıştırma | **Ayrı ve açık onay** (§8, adım 5) | — | bekliyor |

## 1. İddia

**Birincil iddia (performans karşılaştırması, açık döngü):** 27 yeni sentetik `constrained_resource_allocation` örneğinde (n = 20, 40, 60; profiller `balanced`, `tight_constrained`, `heterogeneous_bottleneck`), iki çözücüye de 5.0 s süre bütçesi verildiğinde ve LNS'in adım bütçesi süre bütçesinden önce bağlayıcı olmadığında, Adaptive LNS (Matched) doğrulanmış amaç maliyetinde CP-SAT'tan %1'den fazla kötü değildir.

**Çürütme:** Ortalama göreli maliyet farkının üst 95% sınırı 0.01'i aşarsa iddia `NOT_SUPPORTED` olur.

**İddia tipi:** sentetik örneklerde algoritma karşılaştırması; süre ölçümleri bu donanıma bağlı performanstır.

**108 koşudan farkı:** Aynı soru, iki değişiklikle: (1) LNS'in adım sınırı süreden önce dolmaz, yani "eşit 5 s" eşlemesi nominal değil gerçek olur (#330); (2) değerlendirme örnekleri yenidir.

## 2. Kanıt etiketi ve iddia tavanı

| Eksen | Değer |
|---|---|
| Veri kaynağı | `synthetic`: deterministik üretilmiş problemler. Çözücüler ve HTTP yığını gerçektir (`REAL_UVICORN_HTTP`). |
| Döngü | `open` |
| `sealed` | Hedef: evet. §8 adım 3 ile mühürlenir; koşu sonrası yeniden seçim yok. |

**İzin verilen en güçlü cümle:**

> "Bu makinede, 27 yeni sentetik CRA örneğinde (n ≤ 60), 5 s bütçeyle, LNS adım sınırı bağlayıcı değilken (koşuların [k]/54'ü süre bütçesinde durdu), yerel gerçek HTTP üzerinden, açık döngü ve ön kayıtlı koşullarda, Adaptive LNS (Matched) ile CP-SAT arasındaki göreli maliyet farkı [aralık] idi."

"LNS adım sınırı bağlayıcı değilken" ifadesi yalnız §3.7 manipülasyon kontrolü 54/54 geçerse yazılır.

**İzin verilmeyen iddialar:**
- "Adım bütçesini artırmak açığı kapattı / daralttı." Bu deney ile 108 koşu farklı örnekler kullanır; çapraz deney farkı eşleşmiş bir karşılaştırma değildir. En fazla betimleyici bir gözlem olarak yazılır (bkz. K6).
- Keşif amaçlı yerel `budget=5000` ölçümüne (toplam açık +%7.29 → +%3.54) dayanan her cümle. O ölçüm ön kayıtsızdır ve iddia değildir.
- Gerçek üretim verisi, n > 60, başka donanım için genelleme; istatistiksel üstünlük; kuantum avantajı; üretim hazırlığı (`production NO_GO` kalır).
- LNS için `PROVEN_OPTIMAL` (anti-elevation).

Kanıt sınıfı ajan tarafından raporlanır (`AGENT_REPORTED`); koşu CI'da tekrarlanmaz (`CI_UNVERIFIED`).

## 3. Ön kayıt

### 3.1 Matris

**3 ölçek × 3 profil × 3 örnek tohumu × 2 çözücü tohumu × 2 çözücü = 108 koşu** (koşucu `build_335_plan`).

| Eksen | Değerler |
|---|---|
| Ölçek | 20, 40, 60 |
| Profil | `balanced`, `tight_constrained`, `heterogeneous_bottleneck` |
| Örnek tohumu | **104, 105, 106** (108 koşudaki 101–103 ile ayrık) |
| Çözücü tohumu | 42, 52 |
| Çözücü | `cp_sat`, `adaptive_lns_matched` |

27 örneğin SHA-256 değerleri 2026-12-02'de `78804ae` üzerinde yalnız üreteçle (`make_cra_two_axis_problem`, çözücü çalışmadan) üretildi. Tam değerler koşucuda `FROZEN_INSTANCE_SHA256` sabitindedir; koşu anında biri farklıysa koşu başlamaz. İlk 16 hane:

| Örnek | n=20 | n=40 | n=60 |
|---|---|---|---|
| balanced/104 | `d3b94ec705d9c64b` | `48151097eba9532e` | `b732fe8035dc7422` |
| balanced/105 | `7fb9e4f509de0505` | `26d715fd3b6b1495` | `3989ebea2348353c` |
| balanced/106 | `c015b54c00086e33` | `b7cb1c3059299c91` | `93b0a18b9f8410bc` |
| tight/104 | `c741e64edbfd9274` | `5850f2667cded288` | `204fd706e4ac0f29` |
| tight/105 | `c586c9c18a4dc40a` | `98e3f87a2b7e6ff4` | `38f2cbfb51cfcccf` |
| tight/106 | `c6bf14e2ee67a1dc` | `dac804a40caf0180` | `da68d26cdcaf247a` |
| hetero/104 | `1fc14542b0c6ad48` | `f12307766ba70c3a` | `58cae208a4935d15` |
| hetero/105 | `20fd70e7687d6652` | `fdd456964c59c0b5` | `cd57edcc0f96196f` |
| hetero/106 | `143916b5500679d6` | `cc9a45eb00f1c501` | `a1956d6958057df7` |

Doğrulama: `python3 scripts/run_p6_s5_335_lns_wall_binding.py --dry-run` → "27 SHA ön kayıtla eşleşti".

### 3.2 Örnekleme birimi

**Problem örneği (27 birim).** İki çözücü tohumu örnek içinde iç içe tekrardır; bağımsız birim sayılmaz. Karşılaştırma eşleşmelidir: aynı örnek, aynı SHA, iki çözücü.

### 3.3 LNS yapılandırması ve adım bütçesi gerekçesi (K1)

LNS yükü: `{"budget": 1000000, "time_limit": 5.0, "mode": "adaptive_k4_k6", "policy": "high_cost_priority", "seed": <42|52>}`. CP-SAT yükü 108 koşucusuyla aynıdır (`time_limit` 5.0, `random_seed`).

Gerekçe:
- **50 olmaz.** 108 koşuda 54/54 LNS koşusu 50. adımda durdu; en uzun süre 0.165 s idi (#330). Süre bütçesi hiç bağlayıcı olmadı.
- **5000 (adapter varsayılanı) yetmez.** Keşif amaçlı yerel ölçümde (`budget=5000`, 101–103 örnekleri, ön kayıtsız) yalnız 24/54 koşu süre sınırında durdu; 30/54 koşu hâlâ adım sınırına ulaştı. Bu, issue #335'in "süre bütçesi bağlayıcı olsun" şartını karşılamaz. Bu bilgi yalnız tasarım kararı için kullanılır, iddia için kullanılmaz.
- **1 000 000 bir güvenlik tavanıdır, ayar değildir.** 5 s içinde bu sayıya ulaşmak adım başına ~5 µs gerektirir. Her adım bir CP-SAT alt problem çözümü içerir ve 108 koşuda adım başına ortalama süre milisaniye mertebesindeydi. Değer maliyete göre seçilmedi; amaç durdurmayı süre bütçesine bırakmaktır.
- **Bellek:** Döngü `range(1, budget + 1)` tembeldir; adım kayıtları yalnız gerçekten koşulan adımlar kadar büyür ve bu sayıyı süre bütçesi sınırlar. 512 MiB worker sınırı altında binlerce adımlık koşu gerçek HTTP'de hiç denenmedi: **`UNKNOWN`**. Bellek hatası koşuyu `FAIL` yapar ve §4 ölçek durdurma kuralı işler.
- **API:** `adaptive_lns.budget` için üst sınır yoktur (`qit_solver/api.py`, yalnız `>= 1` kontrolü).

### 3.4 Birincil metrik ve eşik (K4)

Her örnek *i* için, 108 koşuyla aynı tanım:

`gap_i = (mean_seed(cost_LNS,i) − mean_seed(cost_CPSAT,i)) / mean_seed(cost_CPSAT,i)`

- Maliyetler yalnız `validation_status == VALID` ise sayılır. Pozitif `gap_i`, LNS'in daha kötü olduğunu gösterir.
- **Eşik:** non-inferiority marjı %1. Ortalama `gap` için üst 95% sınır ≤ 0.01 ise `SUPPORTED`, değilse `NOT_SUPPORTED`. Marj 2026-12-02'de onaylandı (K4); koşudan sonra değişmez.
- Hesap, değiştirilmeden `scripts/analyze_p6_s5_s2_108_primary.py` ile yapılır: `python3 scripts/analyze_p6_s5_s2_108_primary.py reports/p6_s5_335/<run_id>/p6_s5_335_benchmark.json`.

### 3.5 Belirsizlik ve tohum ekseni (K3)

- **Yöntem:** örnek düzeyinde (27 birim) eşleşmiş bootstrap, 10 000 yeniden örnekleme, yüzdelik 95%, tohum `20261202`. Sıfırdan farklı `gap_i` sayısı ayrıca raporlanır.
- **En küçük saptanabilir etki:** belirtilmez; çalışma **düşük bütçeli bir pilottur** ve sonuç bu 27 örnek için betimleyici kıyas olarak sunulur.
- **Tohum ekseni:** `high_cost_priority` deterministiktir; 108 koşuda LNS tohum 42 ve 52'de her çiftte aynı sonucu verdi (#330). Algoritma açısından LNS tohum ekseni dejeneredir. Süre bütçesi bağlayıcı olunca LNS'in koştuğu adım sayısı makine zamanlamasına bağlı olur; iki tohum bu yüzden **zamanlama tekrarı** olarak okunur. CP-SAT için tohum gerçek bir rastgelelik eksenidir. İki tohum korunur; birincil analiz zaten tohum ortalaması alır. LNS'in iki tekrarı arasında maliyetin farklı olduğu örnek sayısı betimleyici olarak raporlanır.

### 3.6 İkincil metrik ailesi (betimleyici)

Hiçbiri tek başına iddia desteklemez:

1. LNS `stop_reason` dağılımı ve `steps_evaluated` (medyan, IQR, maks), ölçek × profil kırılımı;
2. `solver_wall_seconds` ve `real_uvicorn_latency_ms`: çözücü başına medyan ve IQR;
3. CP-SAT `PROVEN_OPTIMAL` oranı; LNS için `proof_status` her zaman `NONE` (anti-elevation);
4. `gap_i`'nin profil kırılımı. Bir profil için iddia kurulacaksa üç profil Holm ile düzeltilir; düzeltilmemiş sonuç yalnız betimleyicidir;
5. LNS tekrarları arasında farklı maliyetli örnek sayısı (§3.5);
6. Başarısız, `NOT_RUN` ve `BLOCKED` koşu sayıları;
7. Koşu başı ve sonu yük ortalaması (`metadata.host_load_average`).

RSS ölçülmez (`NOT_MEASURED`).

### 3.7 Durma nedeni kaydı ve manipülasyon kontrolü

- Her LNS koşusunda HTTP `evidence` içindeki `stop_reason`, `steps_evaluated`, `step_budget`, `wall_budget_seconds`, `step_budget_exhausted` ve `stopped_by_conservative_guard` kayda `lns_` önekiyle yazılır. CP-SAT kayıtlarında `lns_stop_reason = NOT_APPLICABLE`.
- **Bağımlılık (#334): karşılandı.** Alanlar PR #337 ile (`33edbe1`) `qit_solver/http_worker.py` `_evidence` içinde, yalnız iki LNS çözücüsü için `evidence` altına düz anahtarlar olarak eklendi (`ADAPTIVE_LNS_STOP_EVIDENCE_KEYS`). Koşucunun okuduğu altı anahtar bu kümeyle aynıdır. Bir odak testi, gerçek `/v1/solve` yanıtını (küçük `budget`, 108 koşudaki bir örnek; 104–106 kullanılmaz) koşucunun ayrıştırıcısından geçirerek uyumu doğrular.
- **Fail-closed:** Başarılı bir LNS yanıtında `stop_reason` yoksa koşu `LNS_STOP_REASON_MISSING`, tanınmayan bir değerse `LNS_STOP_REASON_INVALID` ile başarısız sayılır ve §4 ölçek durdurma kuralı işler. Kayıt atılmaz.
- **Manipülasyon kontrolü (`metadata.wall_binding`):** Geçerli her LNS koşusu `WALL_BUDGET` ya da `CONSERVATIVE_GUARD` ile durmalıdır. Bir koşu bile `STEP_BUDGET` ile durursa:
  - koşu geçerli kalır ve birincil analize girer;
  - `wall_binding_holds = false` olur; iddia cümlesindeki "adım sınırı bağlayıcı değilken" ifadesi yazılmaz, `STEP_BUDGET` koşu sayısı cümlede belirtilir;
  - durum sapma kaydına yazılır. Daha yüksek bir tavanla yeniden koşu bu deneyin parçası değildir.

### 3.8 Referans optimum kuralı

108 koşuyla aynı: CP-SAT sonucu ancak `PROVEN_OPTIMAL` ise optimum referansıdır. `FEASIBLE` dönerse o örnekte "LNS optimuma ulaştı" denmez. LNS hiçbir zaman `PROVEN_OPTIMAL` iddia etmez; ayrıştırıcı bunu `ANTI_ELEVATION_VIOLATION` olarak başarısız sayar.

### 3.9 Taban çizgisi eşleşmesi

| Boyut | Durum |
|---|---|
| Örnek | Eşleşmiş: aynı SHA |
| Süre bütçesi | **Eşleşmiş (hedef).** İki çözücü de `time_limit = 5.0` alır; LNS adım sınırı bağlayıcı değildir (§3.7 ile denetlenir). CP-SAT optimumu kanıtlayınca erken durabilir; bu bütçe eşitsizliği değil, kanıtla durmadır. |
| Donanım ve sınırlar | Eşleşmiş: aynı süreç, aynı sunucu, aynı 512 MiB worker sınırı |
| Yürütme sırası | Eşleşmiş: çözücü tohumuna göre dengelenmiş (42'de CP-SAT önce, 52'de LNS önce) |
| LNS adım bütçesinin etkisi | **Ölçülmez.** Aynı örneklerde `budget=50` kolu yoktur (K6). Etki tahmini istenirse betimleyici üçüncü kol eklenmeli ve koşucu buna göre değişmelidir. |

## 4. Durma ve dışlama kuralları

- **Ölçek durdurma:** Bir koşu `status_code != 200`, `validation_status != VALID`, zaman aşımı veya §3.7 fail-closed hatası verirse aynı ve daha büyük ölçekteki kalan bütün koşular `BLOCKED_BY_PREVIOUS_FAILURE` olur.
- **Yeniden koşu yok.** Başarısız koşu tekrarlanmaz, üzerine yazılmaz, raporlamadan çıkarılmaz.
- **Dışlama yok.** 108 kaydın hepsi tekil `reports/p6_s5_335/<run_id>/p6_s5_335_benchmark.json` paketine yazılır; paket durumdan bağımsız yazılır ve var olan dizinin üzerine yazılmaz. `gap_i` yalnız iki çözücünün iki tohumda da `VALID` olduğu örneklerde hesaplanır; dışarıda kalan örnekler sayı ve nedenle raporlanır.
- **Sunucu açılamazsa:** 108 koşunun hepsi `UVICORN_STARTUP_FAILED / NOT_RUN`. Deney tekrarı ayrı insan kararıdır.
- **Elle durdurma:** 5xx, çökme ya da bellek baskısı gözlenirse operatör durdurur; durum `FAIL` kaydedilir.
- **Yük:** Koşu sırasında makinede başka ağır iş çalıştırılmaz (LNS süre bütçesine kadar koştuğu için sonuç CPU yüküne duyarlıdır).

## 5. Bütçe

| Kalem | Tahmin | Dayanak |
|---|---|---|
| LNS koşusu | ~5 s + HTTP/worker yükü | süre bütçesi bağlayıcı |
| CP-SAT koşusu | çoğunlukla < 0.1 s; zor örnekte 5 s | 108 koşu |
| Beklenen toplam | **~5–7 dk** | 54 × ~5.2 s + 54 × ~0.15 s + açılış |
| Kesin üst sınır | **~27 dk** | 108 × (5 s + 10 s HTTP zaman aşımı) |
| Bellek | Tek seferde bir worker, ≤ 512 MiB sanal adres (§3.3 `UNKNOWN`) | #205 modeli |

## 6. Sızıntı ve karıştırıcı taraması

| Madde | Durum |
|---|---|
| Değerlendirme örneklerinin önceden görülmesi | **Temiz (yeni tohumlarla).** 101–103 örnekleri 108 koşuda ve keşif `budget=5000` ölçümünde görüldü; bu yüzden 104–106 kullanılır. 104–106 için hiçbir çözücü çalıştırılmadı (yalnız üreteçle SHA). |
| Değerlendirme kümesinde ayar | **Temiz, notla.** Adım tavanı 101–103 üzerindeki keşif bulgusundan sonra seçildi, ama maliyete göre değil, durdurmayı süre bütçesine bırakmak için (§3.3). LNS'in başka hiçbir parametresi 108 koşudan değiştirilmedi. |
| Doğru cevabın yönteme sızması | Temiz: LNS'e CP-SAT sonucu verilmez; doğrulama bağımsızdır. |
| Kollar arasında sıra etkisi | Temiz: dengelenmiş sıra (§3.9). |
| Farklı donanım / makine yükü | Tek makine, tek oturum. Yük ortalaması kaydedilir; koşu sırasındaki diğer yük **`UNKNOWN`**, operatör kuralıyla sınırlanır (§4). |
| Başarısız koşuların düşmesi | Temiz: paket her durumda yazılır (§4). |
| Koşu sonrası metrik / eşik değişikliği | Temiz, bu belge koşudan önce mühürlenirse. |
| Algoritmanın deney sırasında değişmesi (#336) | **Risk.** #336 komşuluk havuzunu güncel çözümden yeniden üretir; birleşirse LNS sonuçları değişir. Mühür, test edilen kodun SHA'sını sabitler. Öneri (K5): bütçe etkisini yalıtmak için bu deney #336'nın davranış değişikliğinden önceki kodla koşar; aksi hâlde iddia "havuz yenilemeli LNS" diye adlandırılır. Mühür sonrası durum için bkz. §11. |
| Durma nedeninin okunması (#334) | **Temiz.** PR #337 (`33edbe1`) birleşti; uyum odak testle doğrulandı (§3.7). |

## 7. Koşucu değişikliği

- Yeni dosya: `scripts/run_p6_s5_335_lns_wall_binding.py`. 108 koşucusu kütüphane olarak kullanılır (plan, HTTP istemcisi, yanıt ayrıştırıcı, sunucu başlatma, köken, dengelenmiş sıra); **108 koşucusu, analiz betiği ve raporları değişmez.** Bir test, 108 koşucusunun LNS'e hâlâ `budget: 50` gönderdiğini sabitler.
- Gerçek koşu kapıları: `--authorize-run`, `--confirm-real-run` ve `QIT_ALLOW_REAL_EXPERIMENT_335=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED` birlikte. Yalnız `--dry-run` serbesttir (çözücü çalıştırmaz).
- #334 uyum testi: gerçek `/v1/solve` yanıtı (TestClient, izole worker, `budget=3`, `cra_n20_tight_constrained_inst101`) koşucunun ayrıştırıcısından geçer ve `lns_stop_reason == STEP_BUDGET` olarak kaydedilir. Bu bir deney koşusu değildir ve değerlendirme örneklerine dokunmaz.
- Diğer odak testleri enjekte HTTP ile: LNS yükünde tavan, CP-SAT yükünün 108 ile aynılığı, SHA kapısı, dengelenmiş sıra, durma alanlarının kaydı, `STEP_BUDGET` ile manipülasyon kontrolünün düşmesi, `stop_reason` eksikken fail-closed ve ölçek durdurma, anti-elevation, paketin üzerine yazılmaması, birincil analizin pakete değiştirilmeden uygulanması.

## 8. Onay kapısı ve yürütme adımları

1. §0'daki K1–K6 kararları (proje sahibi): **tamam** (2026-12-02, "Önerileri onayla").
2. #334'ün birleşmesi: **tamam** (PR #337, `33edbe1`, 2026-12-02). `extract_lns_stop_evidence` değişiklik gerektirmedi; uyum testi eklendi.
3. Bu protokolün PR ile birleşmesi: ön kayıt mühürlenir, "Test edilen kod" SHA'sı yazılır. **Tamam** (PR #338, `0b68226`, 2026-12-03; §11).
4. Temiz worktree ön kontrolleri: `git status --porcelain` 0 satır, HEAD mühür SHA'sı, `--dry-run` 27 SHA eşleşmesi. **Tamam** (2026-12-03; §12).
5. **Ayrı ve açık çalıştırma onayı (K7).** **Tamam** (2026-12-03, `run_1796285199718_687855`; §12). Komut:
   `QIT_ALLOW_REAL_EXPERIMENT_335=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED python3 scripts/run_p6_s5_335_lns_wall_binding.py --authorize-run --confirm-real-run`
6. Kanıt paketi ve iddia denetimi (§9) için ayrı PR.

## 9. Koşu sonrası iddia denetimi (şablon)

- 108 kaydın sayımı: `COMPLETED`, `FAIL`, `TIMEOUT`, `BLOCKED`, `NOT_RUN`.
- Manipülasyon kontrolü: `stop_reason` dağılımı, `wall_binding_holds`.
- Birincil metrik: ortalama `gap`, 95% aralık, sıfırdan farklı `gap_i` sayısı, hüküm.
- İkincil ailenin tamamı, betimleyici olarak.
- Sapma kaydı: bu protokolden her fark, nedeniyle birlikte.
- Her iddia cümlesi için `SUPPORTED`, `SUPPORTED_AT_LOWER_LABEL`, `NOT_SUPPORTED` ya da `UNKNOWN`.

## 10. Beklenti notu (sonucu belirlemez)

Keşif ölçümü (101–103, `budget=5000`, ön kayıtsız) toplam açığın azaldığını ama sıfıra inmediğini gösterdi (+%3.54). Ayrıca `high_cost_priority` havuzu bir kez üretilip döngüyle tekrarlandığından (#336) süre artışı her örnekte yeni iyileşme getirmeyebilir. Olası sonuç, %1 marjın yine aşılmasıdır. Bu not yalnız bütçe ve beklenti içindir; eşiği veya metriği belirlemez.

## 11. Mühür kaydı (2026-12-03)

- **Mühür SHA'sı (test edilen kod):** `0b682265b01240a13179759b1faef7942433b08a`. PR #338'in merge commit'idir. Ağacı, PR #338'de incelenen ve CI `pytest-fast` ile doğrulanan head `1bdc93c` ile birebir aynıdır (`git diff 1bdc93c 0b68226` boş).
- **Mühürden sonra değişen kod:** PR #339 (#336, merge `6103699`) `qit_solver/adapter.py`, `qit_solver/api.py`, `qit_solver/decomposition.py` dosyalarına isteğe bağlı `pool_refresh` seçeneğini ve `high_cost_anchored_random` politikasını ekledi. İkisi de varsayılan olarak kapalıdır ve bu protokolün LNS yükü (§3.3) onları göndermez. Yine de K5 kararına bağlı kalmak için koşu mühür SHA'sındaki kodla yapılır.
- **§8 adım 4 nasıl karşılanır:** Koşu, mühür SHA'sında ayrılmış (detached) temiz bir worktree'de yapılır; `git rev-parse HEAD` çıktısı mühür SHA'sına eşit olmalıdır. Bu mühür kaydı o ağaçta bulunmaz; mühürlenen protokol metni §0–§10'dur.
- **Koşucudaki not:** `scripts/run_p6_s5_335_lns_wall_binding.py` belge dizesinde hâlâ "taslak, mühürlenmedi" yazar. Mühürlenen kodu değiştirmemek için bu dize düzeltilmedi; geçerli durum bu bölümdür.
- **Değişmeyenler:** K1–K6 kararları, matris, örnek SHA'ları, birincil metrik, eşik, durma ve dışlama kuralları. Bu bölüm yalnız mühür bilgisini kaydeder; ön kaydın hiçbir kuralını değiştirmez.
- **Durum (mühür anında):** `SEALED / NO_REAL_RUN`. Koşu sonrası durum için bkz. §12.

## 12. Koşu kaydı (2026-12-03)

- **K7 onayı:** Proje sahibi 2026-12-03'te sohbette "#335 deneyini çalıştır" dedi.
- **Koşu:** `run_1796285199718_687855`, 2026-12-03T08:01:37Z → 08:06:39Z, mühür SHA'sında ayrılmış temiz worktree, çıkış kodu 0.
- **Kanıt paketi:** `reports/p6_s5_335/run_1796285199718_687855/p6_s5_335_benchmark.json`.
- **Sonuç ve iddia denetimi:** `docs/reports/P6_S5_335_RESULT_AND_CLAIM_AUDIT.md`. Birincil hüküm `NOT_SUPPORTED`; manipülasyon kontrolü 54/54 geçti.
- **Değişmeyenler:** Bu bölüm yalnız koşuyu kaydeder; ön kaydın hiçbir kuralını değiştirmez.
