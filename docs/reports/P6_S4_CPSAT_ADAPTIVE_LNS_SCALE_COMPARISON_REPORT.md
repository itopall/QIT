# QIT P6/S4 — CP-SAT ve Adaptive LNS (Matched) Ölçek ve Zorluk Profili Karşılaştırma Raporu

- **Görev:** P6/S4 — CP-SAT ve Adaptive LNS (Matched) Yöntemlerinin n=20, 40, 60, 80 Ölçeklerinde ve İki Zorluk Profilinde (Dengeli ve Sıkı/Kısıtlı) Karşılaştırılması (P6/S4-b Metodoloji Düzeltmesi)
- **Tarih:** 2026-11-16 (P6/S4-b revizyonu: 2026-11-16)
- **Geliştirici Ajan:** Antigravity (Advanced Agentic Coding)
- **Taban Commit SHA:** `afeefc957c162dbacdb8427a0b599a66f44d7b25` (`origin/main` — PR #193 merge sonrası)
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) (Solver MVP pilot kapısı — **OPEN**), [Issue #166](https://github.com/itopall/QIT/issues/166) (P5 Kıyaslama ve Karar Planı — **OPEN**)
- **Referans Dokümanlar:**
  - [`AGENTS.md`](../../AGENTS.md) (Ajan çalışma protokolü ve korunan ağaç kuralları)
  - [`PROJECT_STATE.md`](../../PROJECT_STATE.md) (Kanonik gerçeklik durumu ve 13 Kasım 2026 pilot kabul kararı)
  - [`docs/reports/P6_S3_CPSAT_ADAPTIVE_LNS_COMPARISON_REPORT.md`](P6_S3_CPSAT_ADAPTIVE_LNS_COMPARISON_REPORT.md) (P6/S3 Karşılaştırma ve Bağımsız Doğrulama Raporu)
  - [`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../p5/S5A_SCIENTIFIC_DECISION_REPORT.md) (P5/S5-a Bilimsel Karar ve Yöntem Seçimi Raporu)

> [!IMPORTANT]
> **BİLİMSEL VE OPERASYONEL SINIR BEYANI:**
> 1. **Gerçek Uvicorn ile TestClient Ağ Ölçümü Ayrımı:** `fastapi.testclient.TestClient`, bellek-içi doğrudan ASGI simülasyonudur ve TCP soket katmanı içermez. TestClient ölçümleri gerçek ağ ölçümü olarak sunulamaz. Gerçek ağ HTTP gecikmesi ölçümleri, `127.0.0.1` üzerinde tek worker olarak çalışan bağımsız Uvicorn HTTP sunucusuna TCP loopback soketi üzerinden yapılan gerçek HTTP istekleri ile toplanmıştır (`real_uvicorn_latency_ms`).
> 2. **Metrik Kaynaklarının Açık Ayrımı ve İzolasyon Güvencesi (R-01, R-02):**
>    - **Gerçek HTTP Gecikmesi (`real_uvicorn_latency_ms`):** İstemci tarafı wall-clock süresi ile ölçülen 127.0.0.1 gerçek TCP bağlantı, istek aktarım, sunucu işleme ve yanıt okuma süresidir.
>    - **TestClient Süresi (`testclient_latency_ms`):** Doğrudan ASGI bellek-içi işleme süresidir; soket ek yükü içermez.
>    - **Çözücü Süresi (`solver_wall_seconds`):** İzole Linux alt-süreci içinde çözücü motorunun saf yürütme süresidir (`evidence.solver_wall_seconds`).
>    - **Bellek Metriği:** Linux alt-süreç `RLIMIT_AS 512 MiB` sanal adres tavanı ile sınırlandırılmıştır; HTTP yanıt şemasında dinamik RSS telemetrisi yer almadığından `NOT_MEASURED` olarak açıkça işaretlenmiştir.
>    - **Kanıt Bütünlüğü ve İzolasyon (R-01):** Gerçek HTTP isteğinin başarısız olması (HTTP != 200, timeout, crash) durumunda TestClient'ın başarılı gövde sonuçları (VALID, maliyet, proof, süre) birincil sonuca ASLA aktarılmaz veya ödünç alınmaz.
>    - **Sahte PASS Engeli (R-02):** Gerçek Uvicorn sunucusunun başlatılamadığı durumlarda negatif testlere sahte PASS üretilmez; testler açıkça `NOT_RUN / BLOCKED` olarak işaretlenir.
>    - **Sunucu Başarısızlığında Fail-Closed ve Artefakt Koruması (R-05):** Gerçek Uvicorn sunucusu hazır hale gelemediğinde `main()` derhal fail-closed durur (`exit code 1`) ve mevcut kanonik ağ kanıtı artefaktlarının üzerine yazılması kesin olarak engellenir. Verilerde gerçek ağ kanıtı yoksa (`network_evidence_status == NO_REAL_NETWORK_EVIDENCE`), `save_scale_reports` istisna fırlatır ve asla gerçek ağ ölçümü yapılmış gibi rapor üretmez.
> 3. **Tek Operatörlü Yerel Pilot Kapsamı:** Bu karşılaştırma, yalnızca tek operatörlü yerel ortamda (`127.0.0.1`), tek Uvicorn worker süreci, 512 MiB `RLIMIT_AS` sanal bellek tavanı, 30s varsayılan / 120s tavan zaman aşımı ve en fazla 2 eşzamanlı alt-süreç kısıtında çalışacak şekilde yürütülmüştür. Üretim dağıtımı (`production deployment`) onaylanmamıştır (`NO_GO`).
> 4. **Kuantum ve İstatistiksel Ayrım:** Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı kesinlikle yoktur. İstatistiksel üstünlük iddiasında bulunulmamıştır. CPU durum-vektörü QAOA (`lns_qaoa`), P5/S5-a bilimsel kararında belirlendiği üzere pilot kapsamı dışında bırakılmıştır (`NO_GO`).
> 5. **CP-SAT Varsayılan Motor:** CP-SAT birincil ve varsayılan çözücü motoru olmaya devam etmektedir (`DEFAULT_SOLVER_ID = "cp_sat"`). Adaptive LNS (Matched), yalnızca $n > 4$ kısıtlı kaynak atama problemi için hızlı bir alternatif sezgiseldir.
> 6. **Anti-Elevation Garantisi:** Adaptive LNS bir sezgisel arama yöntemidir (`VALIDATED_FEASIBLE_HEURISTIC`). Çözüm maliyeti CP-SAT optimumu ile aynı çıksa dahi sonuçlar asla `PROVEN_OPTIMAL` olarak işaretlenmez ve `proof_status="NONE"` döner.
> 7. **Korunan Ağaç ve Geçmiş Veriler:** H4.2 karar kılavuzu, `experiments/m3` ve dondurulmuş geçmiş deney verileri korunmuştur. Yeni 828 koşuluk deney veya ağır kıyaslama yapılmamıştır. [Issue #66](https://github.com/itopall/QIT/issues/66) ve [Issue #166](https://github.com/itopall/QIT/issues/166) açık (**OPEN**) bırakılmıştır.

---

## 1. Deney Tasarımı ve Metodoloji

P6/S4 kapsamında, CP-SAT ile Adaptive LNS (Matched) motorları, kısıtlı kaynak atama (`constrained_resource_allocation`) problemlerinde artan problem boyutları ($n=20, 40, 60, 80$) ve iki farklı zorluk profili altında karşılaştırılmıştır.

### 1.1 Zorluk Profillerinin Matematiksel Tanımı

1. **Dengeli Profil (`balanced`):**
   - **Kaynak Sayısı ($M$):** $n=20 \to 4$, $n=40 \to 8$, $n=60 \to 10$, $n=80 \to 12$.
   - **Kapasite Dağılımı:** Her kaynak için cömert kapasite tanımlanmıştır: $cap_r = \lceil (n / M) \times 1.4 \rceil + 1$. Toplam kapasite $\sum cap_r \ge 1.4 \times n$ olup işlerin kaynaklara atanmasında darboğaz bulunmaz.
   - **Görev Uygunluğu:** Tam serbestlik kuralı geçerlidir. Her iş $T_i$, sistemdeki tüm kaynaklara ($R_1 \dots R_M$) ve DROP seçeneğine atanabilir.
   - **Maliyet Fonksiyonu:** Düzenli ve öngörülebilir katsayı dağılımı: $cost(T_i, R_r) = ((i \cdot 7 + r \cdot 11) \pmod{43} + 5)$. DROP maliyeti $250.0$ olarak belirlenmiştir.

2. **Sıkı Kapasite & Kısıtlı Uygunluk Profili (`tight_constrained`):**
   - **Kaynak Sayısı ($M$):** $n=20 \to 4$, $n=40 \to 8$, $n=60 \to 10$, $n=80 \to 12$.
   - **Kapasite Darboğazı:** Toplam kapasite tam olarak görev sayısına eşittir: $\sum cap_r = n$. Herhangi bir atıl kapasite bulunmamaktadır (sıfır marj).
   - **Kısıtlı Görev Uygunluğu:** Her iş $T_i$, deterministik formülle ($[(i - 1) \pmod M, (i + 1) \pmod M]$) belirlenen **yalnızca 2 kaynağa** atanabilir. Kalan tüm kaynaklar için atama yasaklanmıştır (kısıtlı seçenek).
   - **Maliyet Fonksiyonu:** Kısıtlı katsayı dağılımı: $cost(T_i, R_r) = ((i \cdot 13 + r \cdot 17) \pmod{59} + 10)$. Atama kısıtının dışına kaçışı engellemek için DROP maliyeti $500.0$ (yüksek ceza) olarak ayarlanmıştır.

### 1.2 Deney Parametreleri ve Kontrol Kuralları
- **Problem Boyutları:** $n \in \{20, 40, 60, 80\}$.
- **Tohumlama Metodolojisi (Seed Methodology):**
  - Temel tohum `base_seed=42` olarak belirlenmiştir.
  - Tekrar #1 için `seed=52` ($42 + 10 \times 1$) ve Tekrar #2 için `seed=62` ($42 + 10 \times 2$) uygulanmıştır.
  - **Eşleşen Tekrarlarda Birebir Aynı Tohum:** Eşleşen her $(n, \text{profil}, \text{tekrar})$ konfigürasyonunda CP-SAT (`random_seed`) ve Adaptive LNS (`seed`) tam olarak aynı tohum değerini almıştır (Tekrar #1: her iki çözücü için `52`; Tekrar #2: her iki çözücü için `62`). Böylece çözücüler arasında mutlak adil ve deterministik eşleşme doğrulanmıştır.
- **Süre Sınırı:** Her iki yöntem için eşit süre bütçesi (`time_limit=5.0s`).
- **Tekrar Sayısı:** Aşırı yüklenmeyi önlemek amacıyla her konfigürasyon için azami 2 tekrar (`repeat 1` ve `repeat 2`).
- **Toplam Koşu Sayısı:** $4 \text{ boyut} \times 2 \text{ profil} \times 2 \text{ çözücü} \times 2 \text{ tekrar} = \mathbf{32} \text{ koşu}$.
- **Örnek Çeşitliliği ve Problem Yapılandırması (Instance Multiplicity — R-03):**
  - Deneydeki 32 birincil kayıt, 32 bağımsız rastgele üretilmiş problem örneği değildir.
  - Deney tasarımı, 4 ölçek ($n \in \{20, 40, 60, 80\}$) ve 2 zorluk profili (`balanced`, `tight_constrained`) olmak üzere **8 temel deterministik problem yapılandırması** içerir.
  - 32 kayıt; bu 8 temel yapılandırmanın 2 çözücü (CP-SAT ve Adaptive LNS) ve 2 deterministik tohum (Tekrar 1: seed=52, Tekrar 2: seed=62) ile $8 \times 2 \times 2 = 32$ kontrollü koşuda test edilmesini temsil eder.
- **Çift Yürütme ve Ölçüm Ayrımı (Execution Separation — R-03):**
  - 32 birincil gerçek Uvicorn HTTP TCP loopback koşusuna ek olarak, soket ek yükünü ayrıştırmak için 32 TestClient doğrudan ASGI bellek-içi simülasyonu çalıştırılmıştır (toplam 64 çözüm yürütmesi).
  - Bu iki yürütme hattı kesinlikle birbirinden ayrı tutulmuş; TestClient simülasyonu gerçek ağ kanıtı yerine konulmamıştır.
- **İstatistiksel Sınır ve Genelleme Yasağı (R-03):**
  - İki tekrarla yürütülen bu çalışma, duman testi ve kontrollü eşleşmiş karşılaştırma odaklıdır; genel bir ölçeklenme kanunu veya istatistiksel üstünlük iddiası kurulamaz ve kurulmamıştır.
- **Kademeli Yürütme (Progressive Execution):** Önce $n=20$ ile duman testi yapılmış; kaynak baskısı veya timeout yaşanmadığı doğrulanarak $n=40, 60, 80$ katmanlarına geçilmiştir.

---

## 2. Karşılaştırma Sonuçları ve Analiz

Tüm 32 deney koşusu, `127.0.0.1` üzerinde çalışan gerçek tek-worker Uvicorn sunucusuna yapılan HTTP POST istekleri ile tamamlanmıştır.

### 2.1 Sonuç Tablosu (32 Koşu)

| Problem ($n$) | Profil | Çözücü | Tekrar | Tohum (Seed) | Maliyet | Çözücü Süresi (s) | Gerçek HTTP RTT (ms) | TestClient (ms) | Fizibilite | Kanıt Durumu (Proof) | Bellek |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **n=20** | balanced | CP-SAT | #1 | 52 | 196.0 | 0.0877s | 210.1ms | 221.8ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=20** | balanced | CP-SAT | #2 | 62 | 196.0 | 0.0581s | 156.3ms | 195.7ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=20** | balanced | Adaptive LNS | #1 | 52 | 196.0 | 0.1742s | 286.7ms | 322.8ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=20** | balanced | Adaptive LNS | #2 | 62 | 196.0 | 0.1990s | 323.3ms | 247.0ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=20** | tight_constrained | CP-SAT | #1 | 52 | 535.0 | 0.0819s | 181.5ms | 150.3ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=20** | tight_constrained | CP-SAT | #2 | 62 | 535.0 | 0.0593s | 154.1ms | 174.9ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=20** | tight_constrained | Adaptive LNS | #1 | 52 | 535.0 | 0.1885s | 287.5ms | 451.6ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=20** | tight_constrained | Adaptive LNS | #2 | 62 | 535.0 | 0.2727s | 420.6ms | 358.6ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=40** | balanced | CP-SAT | #1 | 52 | 362.0 | 0.0820s | 193.8ms | 195.8ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=40** | balanced | CP-SAT | #2 | 62 | 362.0 | 0.1049s | 232.9ms | 181.8ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=40** | balanced | Adaptive LNS | #1 | 52 | 362.0 | 0.1512s | 254.8ms | 295.5ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=40** | balanced | Adaptive LNS | #2 | 62 | 362.0 | 0.1694s | 289.4ms | 259.4ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=40** | tight_constrained | CP-SAT | #1 | 52 | 963.0 | 0.1020s | 211.3ms | 248.4ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=40** | tight_constrained | CP-SAT | #2 | 62 | 963.0 | 0.1013s | 217.7ms | 182.7ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=40** | tight_constrained | Adaptive LNS | #1 | 52 | 963.0 | 0.1682s | 303.2ms | 325.2ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=40** | tight_constrained | Adaptive LNS | #2 | 62 | 963.0 | 0.1739s | 275.8ms | 296.3ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=60** | balanced | CP-SAT | #1 | 52 | 522.0 | 0.0920s | 197.8ms | 234.3ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=60** | balanced | CP-SAT | #2 | 62 | 522.0 | 0.0972s | 213.9ms | 215.2ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=60** | balanced | Adaptive LNS | #1 | 52 | 522.0 | 0.2102s | 328.0ms | 387.7ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=60** | balanced | Adaptive LNS | #2 | 62 | 522.0 | 0.2002s | 301.3ms | 376.9ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=60** | tight_constrained | CP-SAT | #1 | 52 | 1444.0 | 0.2698s | 396.6ms | 268.1ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=60** | tight_constrained | CP-SAT | #2 | 62 | 1444.0 | 0.2128s | 332.7ms | 274.0ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=60** | tight_constrained | Adaptive LNS | #1 | 52 | 1444.0 | 0.1746s | 291.4ms | 309.8ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=60** | tight_constrained | Adaptive LNS | #2 | 62 | 1444.0 | 0.1985s | 335.8ms | 292.7ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=80** | balanced | CP-SAT | #1 | 52 | 678.0 | 0.1168s | 239.6ms | 259.4ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=80** | balanced | CP-SAT | #2 | 62 | 678.0 | 0.1062s | 210.0ms | 220.1ms | **VALID** | `PROVEN_OPTIMAL` | `NOT_MEASURED` |
| **n=80** | balanced | Adaptive LNS | #1 | 52 | 678.0 | 0.2642s | 389.9ms | 342.3ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=80** | balanced | Adaptive LNS | #2 | 62 | 678.0 | 0.2143s | 319.6ms | 385.0ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=80** | tight_constrained | CP-SAT | #1 | 52 | 2223.0 | 5.0640s | 5178.2ms | 5219.8ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=80** | tight_constrained | CP-SAT | #2 | 62 | 2223.0 | 5.0910s | 5210.4ms | 5183.1ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=80** | tight_constrained | Adaptive LNS | #1 | 52 | 2605.0 | 0.1993s | 310.8ms | 371.1ms | **VALID** | `NONE` | `NOT_MEASURED` |
| **n=80** | tight_constrained | Adaptive LNS | #2 | 62 | 2605.0 | 0.2471s | 373.5ms | 378.4ms | **VALID** | `NONE` | `NOT_MEASURED` |

### 2.2 Bulguların Detaylı Analizi

1. **Çözüm Kalitesi, Yakınsama ve Eşleşen Problem Örnekleri:**
   - $n \in \{20, 40, 60\}$ ölçeklerinde her iki zorluk profilinde de hem CP-SAT hem de Adaptive LNS tam olarak aynı optimum maliyete ulaşmıştır ($n=20 \to 196.0 / 535.0$, $n=40 \to 362.0 / 963.0$, $n=60 \to 522.0 / 1444.0$).
   - $n=80$ dengeli profilde her iki yöntem de $678.0$ optimal değerini bulmuştur.
   - **$n=80$ Sıkı Profil Eşleşen Örnek Doğrulaması ($2223.0$ ve $2605.0$):** $n=80$ sıkı/kısıtlı profilde, kısıt yoğunluğu nedeniyle CP-SAT 5.0 saniyelik süre sınırına ulaşmış ve ağaç dal sınırlarını araştırarak $2223.0$ fizibil çözümünü raporlamıştır. Adaptive LNS ise yalnızca $0.199s$ çözücü süresinde $2605.0$ değerine ulaşmıştır. Her iki sonuç da birebir aynı deterministik problem örneği (`cra_n80_tight_constrained_s42`) üzerinden elde edilmiştir (aynı 80 iş, 12 kaynak, darboğaz toplam kapasite tam olarak 80, iş başına yalnızca 2 uygun kaynak ve 500.0 DROP cezası). *(Not: PR özetinde ve bildirimlerde metin biçimlendirme kaynaklı "223" ve "605" olarak anılan maliyetler, veri setindeki gerçek $2223.0$ ve $2605.0$ değerleridir; her iki sonucun da eşleşen problem örneğinden geldiği doğrulanmıştır).*

2. **Optimumluk Kanıtı ve Anti-Elevation Kuralı:**
   - CP-SAT, $n \in \{20, 40, 60\}$ ölçeklerinde ve $n=80$ dengeli profilde global optimumu matematiksel olarak kanıtlamış ve `proof_status="PROVEN_OPTIMAL"`, `evidence_class="VALIDATED_PROVEN_OPTIMAL"` statüsü almıştır.
   - $n=80$ sıkı profilde süre sınırı dolduğu için CP-SAT `proof_status="NONE"` statüsünde kalmıştır (anti-elevation güvencesi).
   - Adaptive LNS, tüm koşularda optimal maliyeti bulsa dahi bir sezgisel arama yöntemi olduğu için **asla PROVEN_OPTIMAL ilan edilmemiş**, daima `proof_status="NONE"` ve `evidence_class="VALIDATED_FEASIBLE_HEURISTIC"` olarak mühürlenmiştir.

3. **Çözücü Süre Sınırı ile Ağ Zaman Aşımı / Çökme Ayrımı:**
   - Hızlı çözümlerde ($< 0.3s$), gerçek Uvicorn loopback RTT süresi $154ms - 420ms$ bandında ölçülmüştür. Bu süre, izole alt-süreç başlatma, Python modül yükleme ve soket G/Ç ek yükünü yansıtmaktadır.
   - **Çözücü Süre Sınırı Tamamlama vs Ağ Zaman Aşımı / Çökme Ayrımı:** $n=80$ sıkı profilde CP-SAT için tanımlanan 5.0s dahili çözücü süresi sınırına (`cp_sat.time_limit = 5.0s`) ulaşılmıştır. Çözücü bu sürede arama uzayını tarayarak bulduğu en iyi geçerli fizibil çözümü ($2223.0$) HTTP 200 başarı kodu, `validation_status="VALID"`, `solver_status="FEASIBLE"`, `timed_out=False` ve `error_code=None` ile döndürmüştür. Gerçek Uvicorn TCP loopback gecikmesi $5178ms - 5210ms$ olarak ölçülmüştür. Bu durum; HTTP 504 Gateway Timeout, TCP soket kesintisi ya da alt-süreç çökmesi (MemoryError, OOM, segfault, HTTP 500/507) gibi ağ/çözücü çökmelerinden kesin olarak ayrılmıştır. Çözücü çökmemiş veya ağ seviyesinde zaman aşımına uğramamış; kendi algoritmik arama bütçesi sınırına güvenle riayet ederek geçerli bir fizibil çözüm üretmiştir.
   - TestClient bellek-içi simülasyonu, soket katmanını içermediği için bağımsız tutulmuş ve gerçek ağ kanıtı yerine konulmamıştır.

4. **Fizibilite ve Güvenilirlik:**
   - 32 koşunun tamamında kısıt ihlali yaşanmamış, bağımsız doğrulayıcı çözümleri onaylamıştır (`is_feasible=True`, `validation_status="VALID"`).
   - Hata oranı %0'dır (`error_count=0`, `timeout_crash=0`).

---

## 3. Fail-Closed Negatif Testler ve Kısıt Denetimi

Sistemin güvenlik ve mimari sınırları gerçek Uvicorn HTTP uç noktası üzerinden doğrulanmıştır:

| Test Senaryosu | İstek Yolu | Gönderilen Veri | Beklenen Durum | Gerçekleşen Kod | Durum |
|---|---|---|---|---|---|
| **PMS Çizelgeleme Kısıtı** | `/v1/solve` | `parallel_machine_scheduling` + `adaptive_lns_matched` | `422 Unprocessable Entity` | `422 (UNSUPPORTED_CAPABILITY)` | **PASS** |
| **CRA Küçük Boyut Kısıtı ($n=4$)** | `/v1/solve` | `n_tasks=4` + `adaptive_lns_matched` | `422 Unprocessable Entity` | `422 (UNSUPPORTED_CAPABILITY)` | **PASS** |

*(Not: Gerçek Uvicorn sunucusunun başlatılamadığı ortamlarda negatif testler asla sahte PASS üretmez; `NOT_RUN (BLOCKED)` olarak işaretlenir (R-02). Yukarıdaki PASS sonuçları, 127.0.0.1 tek worker canlı Uvicorn sunucusuna yapılan gerçek TCP soket HTTP çağrıları ile alınmıştır).*

---

## 4. Kaynak Sınırları ve İzolasyon Sözleşmesi

- **Bellek Tavanı:** Linux alt-süreç `RLIMIT_AS 512 MiB` sanal adres tavanı ile çalıştırılmıştır. HTTP yanıt şemasında dinamik RSS telemetrisi yer almadığından bellek metriği `NOT_MEASURED` olarak dürüstçe raporlanmıştır.
- **Süre Sınırları:** 30s varsayılan / 120s maksimum süre sınırı aşılmamıştır; tüm testler 5.0s bütçe ile kontrollü tamamlanmıştır.
- **Eşzamanlılık:** Azami 2 eşzamanlı alt-süreç kısıtı korunmuştur.
- **Çalıştırılmayan Deneyler:** Tüm 32 planlanan koşu başarıyla tamamlandığı için çalıştırılmayan koşu bulunmamaktadır (`unrun_count=0`).

---

## 5. Doğrulama Kanıtları ve Testler

- **Çalıştırma Betiği:** [`scripts/run_p6_s4_cpsat_lns_scale_comparison.py`](../../scripts/run_p6_s4_cpsat_lns_scale_comparison.py)
- **Genişletilmiş Test Paketi:** [`tests/test_p6_s4_cpsat_lns_scale_comparison.py`](../../tests/test_p6_s4_cpsat_lns_scale_comparison.py) (20/20 PASS)
  - Temel profil ve duman testleri: 6 test (Test 1-6)
  - Metodoloji ve eşleşen tohum doğrulamaları: 3 test (Test 7, 8, 9)
  - R-01 Gerçek HTTP hata enjeksiyonu ve izolasyon testleri: 2 test (Test 10, 11)
  - R-02 Sunucu yokluğunda sahte PASS engeli / NOT_RUN testi: 1 test (Test 12)
  - R-03 Örnek çeşitliliği ve çift yürütme ayrımı testi: 1 test (Test 13)
  - R-05 Uvicorn başlatılamama fail-closed ve artefakt koruma testleri: 3 test (Test 14, 15, 16)
- **Tüm P6 Regresyon Paketi:** `tests/test_p6_*.py`
- **Ham Kanıt Dosyaları:**
  - JSON: [`reports/p6_s4_cpsat_lns_scale_comparison.json`](../../reports/p6_s4_cpsat_lns_scale_comparison.json)
  - CSV: [`reports/p6_s4_cpsat_lns_scale_comparison.csv`](../../reports/p6_s4_cpsat_lns_scale_comparison.csv)
  - Markdown: [`reports/p6_s4_cpsat_lns_scale_comparison.md`](../../reports/p6_s4_cpsat_lns_scale_comparison.md)

---

## 6. Kalan Riskler ve Kapsam Sınırları

1. **Üretim Dağıtımı Kapsam Dışıdır:** QIT Solver MVP v0.1.0 yalnızca tek operatörlü kontrollü yerel pilot için `READY` statüsündedir; genel üretim ortamına dağıtım onaylanmamıştır (`NO_GO`).
2. **Problem Ailesi Kısıtı:** Adaptive LNS yalnızca $n > 4$ kısıtlı kaynak atama problemlerinde desteklenir; paralel makine çizelgeleme (PMS) için desteklenmez.
3. **Bellek Telemetrisi:** Alt-süreç başına anlık RSS telemetrisi HTTP yanıt şemasında yer almadığından `NOT_MEASURED` olarak işaretlenmiştir.
4. **Açık İş Takibi:** Issue #66 ve Issue #166 açık (**OPEN**) bırakılmıştır.
