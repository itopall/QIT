# QIT — Task 30: Randomized Search Protocol Decision Addendum (v1)

**Belge Türü:** Metodolojik Karar Eki (Protocol Decision Addendum)
**Sürüm:** `v1.0.0-randomized-search-addendum`
**Tarih:** 2026-10-15
**Referans Protokol:** `experiments/task30a/protocol.md` (Sürüm `v1.0.0-canonical`)
**Protokol SHA-256:** `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4`
**Bağlantılı Karar Eki:** `experiments/task30a/shortfall_addendum_v1.md` (SHA-256 `18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f`)
**Temel Commit:** `0c11e32ccd12abba51354f1f277f43959fa348ec`
**Kapsam:** Task 30C Randomized Search Örnekleme Bütçesi, PRNG ve İstatistik Raporlama Sözleşmesi

---

## 1. Amaç ve Hukuki Statü

Bu karar eki, Task 30C klasik benchmark uygulamasını bloke eden Randomized Search metodolojik belirsizliklerini çözmek ve deney başlamadan önce örnekleme parametrelerini sürümlü olarak dondurmak amacıyla hazırlanmıştır.

1. **Orijinal Protokol Değişmezliği:** `experiments/task30a/protocol.md` metni ve SHA-256 özeti kesinlikle değiştirilmemiştir; bağlayıcılığını korur.
2. **Kısa Karar Eki Bütünlüğü:** `experiments/task30a/shortfall_addendum_v1.md` (SHA-256 `18939daf1b51816e6be97bd4af865ce57196052edf40b85203545a930f9ccf4f`) kararları aynen geçerlidir; Task 30B'de kabul edilen 10 fixture değiştirilemez.
3. **Bütçe Eşitliği İfadesinin Yeniden Yorumlanması:** Orijinal protokolün Bölüm 4.3 maddesinde yer alan *"K bütçesi QAOA bütçesine eşitlenir"* ifadesi metodolojik açıdan belirsizdir (ideal QAOA statevector simülasyonu analitik tek bir tam durum vektörü çıkarımı yaparken, sonlu klasik örnekleme ayrık çekilişlerden oluşur). Bu ek, belirsiz "eşit hesaplama maliyeti" iddiasını kesin olarak geri çeker; bunun yerine sabit ve bağımsız bir klasik örnekleme bütçesi tanımlar.

---

## 2. Randomized Search Örnekleme Sözleşmesi

Task 30C kapsamında çalıştırılacak Randomized Search algoritması aşağıdaki katı kurallara göre uygulanacaktır:

### 2.1. Örnekleme Parametreleri
- **Örneklem Bütçesi:** $K_{\text{samples}} = 4096$ çekiliş / tekrar / fixture.
- **Tekrar Sayısı:** $R = 10$ bağımsız tekrar / fixture.
- **Toplam Çekiliş:** Fixture başına $10 \times 4096 = 40.960$ bağımsız çekiliş; 10 fixture genelinde toplam $409.600$ çekiliş.

### 2.2. PRNG ve Deterministik Tohumlama
- **PRNG Motoru:** Python standart kütüphanesi `random.Random` (Python 3.10+, Mersenne Twister MT19937).
- **Harici Kütüphane Yasağı:** Çekiliş üretiminde NumPy PRNG (`np.random`) veya harici rassal paketler kullanılmayacaktır.
- **Deterministik Seed Formülü:**
  $$\text{Seed}(\text{slot}, \text{repeat}) = 20261015 + 10000 \times \text{slot} + \text{repeat}$$
  - $\text{slot} \in \{1, 4, 5, 6, 7, 8, 9, 10, 11, 12\}$: Orijinal fixture slot numarası (Task 30B'de üretilen fixture'ın ait olduğu slot; örn. `fixture_01` için slot 1, `fixture_04` için slot 4, `fixture_05` için slot 5, vb.).
  - $\text{repeat} \in \{0, 1, 2, 3, 4, 5, 6, 7, 8, 9\}$: Sıfırdan başlayan 10 bağımsız tekrar indeksi.
  - Her $(\text{slot}, \text{repeat})$ çifti için bağımsız bir `rng = random.Random(Seed(slot, repeat))` örneği oluşturulur ve çekilişler bu nesneden üretilir.

### 2.3. Örnekleme Uzayı ve Mekanizması
- **Örnekleme Uzayı:** Tüm geçerli one-hot atamalar uzayı ($\mathcal{S}_{\text{one-hot}}$). Her iş $j \in J$ için adil biçimde tam olarak bir aday $c \in \text{candidates}(j)$ seçilerek oluşturulan kombinasyonlar uzayıdır.
- **Uzay Boyutu:** $N_{\text{onehot}} = |\mathcal{S}_{\text{one-hot}}| = \prod_{j \in J} |\text{candidates}(j)|$.
- **Örnekleme Şekli:** Bağımsız, eşit olasılıklı ve yerine koyarak (independent uniform sampling with replacement). Her $j \in J$ için aday listesinden uniform seçim yapılır.
- **Aday Dizilimi:** `candidates(problem, T)` çıktısındaki adaylar deterministik alfabetik/kronolojik sırada tutulur; seçim `candidates[j][rng.randint(0, len(candidates[j]) - 1)]` veya `rng.choice(candidates[j])` ile yapılır.

### 2.4. Hakemlik ve Başarı Metrikleri
- **Bağımsız Oracle Hakemliği:** Her bir çekiliş ile oluşturulan adayın fizibilitesi, sistemin bağımsız oracle'ı olan `scripts/task28a_pilot_oracle.py:check_schedule(problem, solution)` ile doğrulanır.
- **Başarı Oranı:** Tekrar $r$ için başarı oranı:
  $$P_{\text{feas}, r} = \frac{N_{\text{success}, r}}{K_{\text{samples}}} = \frac{N_{\text{success}, r}}{4096}$$
  burada $N_{\text{success}, r}$, 4096 çekiliş içinde oracle tarafından `True` (geçerli çizelge) döndürülen çekiliş sayısıdır.
- **İlk Başarı İndeksi ve Süresi:**
  - İlk geçerli çizelgenin bulunduğu çekilişin indeksi (1-indexed, $1 \le \text{idx} \le 4096$) kaydedilir.
  - İlk başarıya kadar geçen süre (duvar saati ve CPU süresi) ayrı kaydedilir.
  - 4096 çekilişte hiç geçerli çözüm bulunamazsa: `first_success_index = null`, `first_success_time_ms = null`, `found = false` olarak açıkça kaydedilir.
- **Negatif Sonuç Dokunulmazlığı:** Sıfır başarı elde edilen tekrarlar veya fixture'lar asla filtrelenemez, silinemez veya yok sayılamaz.

---

## 3. İstatistiksel Raporlama Sözleşmesi

Task 30C sonuç raporunda her bir fixture için aşağıdaki metrikler eksiksiz ve açıkça raporlanacaktır:

1. **Exact Teorik Uniform Fizibilite Olasılığı:**
   $$P_{\text{uniform}} = \frac{N_{\text{feas}}}{N_{\text{onehot}}}$$
   ($N_{\text{feas}}$: bağımsız tam tarama oracle'ı ile kanıtlanmış toplam geçerli çizelge sayısı).
2. **10 Tekrarın Bireysel Gözlemleri:**
   - Her $r \in \{0, \dots, 9\}$ tekrarı için $P_{\text{feas}, r}$, $N_{\text{success}, r}$, ilk başarı indeksi ve geçen süre.
3. **Tekrarlar Arası Tanımlayıcı İstatistikler:**
   - Örneklem Ortalaması: $\bar{P}_{\text{feas}} = \frac{1}{10} \sum_{r=0}^{9} P_{\text{feas}, r}$
   - Örneklem Standart Sapması: $s = \sqrt{\frac{1}{9} \sum_{r=0}^{9} (P_{\text{feas}, r} - \bar{P}_{\text{feas}})^2}$
   - Aşırı Değerler: $\min_{r} P_{\text{feas}, r}$ ve $\max_{r} P_{\text{feas}, r}$
4. **İlk Başarı İndeksi Dağılımı:**
   - Tekrarlar arasındaki ilk başarı indekslerinin medyanı ve çeyrekler açıklığı (IQR).
5. **Başarısız Tekrar Sayısı:**
   - 4096 çekilişte sıfır fizibilite veren tekrar sayısı ($R_{\text{fail}} \in [0, 10]$).
6. **Gerçek Çalışma Süreleri:**
   - Her tekrar ve tüm 10 tekrar toplamı için duvar saati (wall-clock) süresi (milisaniye cinsinden).
7. **Önceden Kayıtlı İstatistiksel Aralık Yöntemleri:**
   İsteğe bağlı istatistiksel güven aralıkları kullanıldığında yalnızca aşağıdaki önceden tanımlanmış yöntemler geçerli olacaktır:
   - **Tekrar İçi Puan Güven Aralığı:** $P_{\text{feas}, r}$ için %95 Wilson Score aralığı ($z = 1.95996$):
     $$\text{CI}_{95\%} = \frac{\hat{p} + \frac{z^2}{2K} \pm z \sqrt{\frac{\hat{p}(1-\hat{p})}{K} + \frac{z^2}{4K^2}}}{1 + \frac{z^2}{K}}$$
   - **Tekrarlar Arası Ortalama Güven Aralığı:** $\bar{P}_{\text{feas}}$ için $t$-dağılımı temelli %95 güven aralığı ($R=10$, serbestlik derecesi $df = 9$, $t_{0.025, 9} = 2.262$):
     $$\bar{P}_{\text{feas}} \pm 2.262 \times \frac{s}{\sqrt{10}}$$
   - **Sıfır Başarı Durumunda Üst Sınır:** 4096 çekilişte 0 başarı durumunda "Üç Kuralı" (Rule of Three) veya Clopper-Pearson tek taraflı üst sınırı ($3 / 4096 \approx 0.000732$).

---

## 4. Bilimsel ve Metodolojik Sınırlamalar

Bu sözleşme altında yürütülecek deneylerin yorumlanmasında aşağıdaki bilimsel sınırlar kesindir:

1. **Sınırlı Kapsamlı Keşifsel Kıyaslama (EXPLORATORY / LIMITED-SCOPE):** Bu benchmark, önceden tescilli 12 fixture'lık confirmatory çalışma değildir. Katman 1'deki 2 adet shortfall nedeniyle temsiliyeti sınırlı keşifsel bir kıyaslamadır.
2. **Hesaplama Maliyeti Eşitsizliği (Computational Incommensurability):** $K = 4096$ klasik çekiliş, ideal QAOA statevector simülasyonuna eşit hesaplama maliyetine (FLOP, hafıza, kapı veya zaman) karşılık gelmez. QAOA statevector değerlendirmesi 1 tam deterministik cebirsel durum dönüşümüdür; 4096 klasik çekiliş ise sonlu bir Monte Carlo örneğidir. Eşit maliyet varsayımı yapılmamıştır ve iddia edilemez.
3. **Bütçe Eşitliği İfadesinin İptali:** Bu ek, orijinal protokoldeki muğlak bütçe eşitliği ifadesini resmen revize eder ve "eşit hesaplama maliyeti" iddiasını tamamen geri çekerek $K=4096$'yı bağımsız bir klasik heuristik parametresi olarak sabitler.
4. **QAOA Değerlendirme Yasağı:** Bu aşamada ve Task 30C kapsamında QAOA statevector veya shot simülasyonu çalıştırılması kesinlikle yasaktır.
5. **10 Fixture Dokunulmazlığı:** Task 30B'de dondurulan 10 fixture (`fixture_01`, `fixture_04`–`fixture_12`) sabit olup üzerinde hiçbir ekleme, çıkarma veya değişiklik yapılamaz.
6. **12 Fixture Doğrulayıcı Hedefi Tamamlanmamıştır:** Eksik kalan 2 fixture nedeniyle orijinal hedefin tamamlandığı öne sürülemez.
7. **Kuantum Hızlanması İddiası Yasağı:** Bu kıyaslamadan elde edilecek hiçbir sonuç, klasik algoritmalara karşı kuantum avantajı (quantum advantage) veya kuantum hızlanması (speedup) kanıtı olarak sunulamaz.

---

## 5. Yetkilendirme Kapıları

- **Task 30C-P1 (Randomized Search Protokol Eki):** **ACCEPTED / FROZEN**.
- **Task 30C (Klasik Çözücü Benchmark Uygulaması):** **AUTHORIZED**.
  - Dondurulan 10 fixture üzerinde CP-SAT, DFS, Greedy ve bu ekte dondurulan Randomized Search algoritmasının uygulanması yetkilendirilmiştir.
- **Task 30D (QAOA Statevector Transfer Deneyi):** **NOT AUTHORIZED**.
  - Task 30C tamamlanıp, bağımsız oracle denetiminden geçip raporu dondurulmadan Task 30D açılamaz.
