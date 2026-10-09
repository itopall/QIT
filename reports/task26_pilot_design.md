# Task 26 — Gelecekteki gerçek veri gölge pilotu tasarımı

**Tasarım; yürütme izni veya veri toplama değildir.** Task 26'da yalnızca sentetik örnek incelendi. Gerçek veriyle kullanılmadan önce veri sahibi, güvenlik sorumlusu ve pilot yöneticisi kapsamı onaylamalı; QIT'nin desteklemediği iş kuralları için sonuçlar operasyonel plan olarak kullanılmamalıdır. Task 25'in sentetik kabulü gerçek veri başarısı yerine geçmez (`reports/task25_pilot_acceptance.md`).

## Kapsam ve minimum veri şeması

Önerilen gölge kapsam: tek tesis, tek planlama ufku, bağımsız ve tek operasyonlu emirler; planlayıcı mevcut sistemdeki üretim kararını vermeye devam eder. İlk örneklem bir vardiya/günlük kesitten, farklı yük ve makine uygunluğu durumlarını içerecek önceden dondurulmuş ardışık günlerden seçilir. Örneklem boyutu ve günler veri görülmeden protokole yazılır; başarısız günler çıkarılmaz. Vardiya ve bakım içeren kayıtlar ayrıca işaretlenir; mevcut QIT ile tam eşdeğerlik iddia edilmez.

Mevcut QIT sürümündeki kontrollü pilot yalnızca tamamlanması zorunlu iş emirlerini kapsar. Her örnek/gün için kapsam içi iş kümesi, anonim iş ID'lerinin tam listesi ve iş sayısı ile birlikte pilot başlamadan dondurulur. İsteğe bağlı iş emirleri bu pilotun kapsamı dışındadır; bunların seçilmesi veya dışarıda bırakılması ayrı ürün geliştirmesi gerektirebilir. Kapsam dışı emirler gerekçesiyle ayrıca sayılır; dondurulmuş kümeye sonradan eklenmez veya kümeden çıkarılmaz.

| Kayıt | Zorunlu alanlar | Amaç / denetim |
| --- | --- | --- |
| Pilot manifesti | anonim örnek ID, yerel tarih/UTC ofseti, ufuk başlangıcı/bitişi, dakika birimi, dondurulmuş iş ID listesi ve iş sayısı, girdi sürümü, SHA-256 | Referans ile QIT planını aynı iş kümesi ve aynı girdi sürümüne eşleştirme; ham kimlik içermez |
| Emir | dondurulmuş kümedeki anonim iş ID, hazır olma zamanı, teslim zamanı, öncelik sınıfı | Her emir tamamlanması zorunlu; `release_times` QIT'ye verilebilir, teslim/öncelik bağımsız denetlenir |
| Makine | anonim makine ID, uygun olduğu iş sınıfı | `machines`, `job_eligibility` üretimi |
| İş–makine | her uygun çift için pozitif işlem süresi (dakika) | `processing_times`; süre kaynağı ve sürümü kayıtlı |
| Takvim | makine ID, vardiya başlangıç/bitiş aralıkları, bakım/duruş aralıkları, zaman dilimi | Mevcut QIT'ye eşdeğer alan yok; dış bağımsız iş kuralı denetçisi kullanır |
| Referans plan | her dondurulmuş iş ID için makine ID, başlangıç/bitiş, plan sürümü ve dondurma zamanı, girdi sürümü; manuel müdahale nedeni | QIT planıyla aynı iş kimlikleri, aynı iş sayısı ve aynı girdi sürümü üzerinde kıyaslama |
| QIT planı | her dondurulmuş iş ID için makine ID, başlangıç/bitiş, plan sürümü, girdi sürümü | Referans planla aynı iş kimlikleri, aynı iş sayısı ve aynı girdi sürümü üzerinde kıyaslama |

Rota, setup, stok, bölünebilir iş veya paralel operatör gerektiren emirler ayrıca işaretlenir. Bunlar görünmez şekilde tek işe indirgenmez; bu pilot kapsamı dışında sayılır ve kapsam oranında raporlanır. Boş, çelişkili veya eksik süre/takvim kaydı uydurularak doldurulmaz; veri kalitesi hatası olarak tutulur.

## Veri koruma ve yürütme koşulları

- Kimlikler veri sahibi ortamında rastgele takma adlara çevrilir; eşleme anahtarı QIT çalışma alanından ayrı, yetkili kurumda kalır. Müşteri/çalışan adı, serbest metin, fiyat, sipariş numarası ve kişisel veri çözüm dosyasına konmaz.
- Pilot yalnızca izinli yerel Linux, tek worker ve localhost ortamında yürütülür. İnternet/LLM/ücretli API/QPU kullanılmaz. Dosya aktarımı, erişim listesi, şifreli saklama, saklama süresi, yedekleme ve silme kanıtı pilot başlamadan kurumca belirlenir. JSON çıktısı girdiyle aynı koruma düzeyindedir (`docs/user_guide_tr.md`).
- Manifestte kaynak dosya hashleri ve dönüşüm sürümü tutulur; ham veri raporlara veya repoya commit edilmez. Küçük hücrelerde kimliği açığa çıkarabilecek ayrıntılı sonuçlar yayımlanmaz.

## Referans, KPI ve bağımsız doğrulama

Referans, aynı veri kesiti için QIT çalıştırılmadan önce dondurulmuş **mevcut planlayıcı planı**dır. Referans plan ve QIT planı manifestteki aynı dondurulmuş iş ID'lerini, aynı iş sayısını ve aynı girdi sürümünü kullanmak zorundadır; her planın girdi sürümü ve hash bağı manifestte kaydedilir. Planın hedefi ve kısıtları yazılır; sonradan gerçek gerçekleşen sonuçla karıştırılmaz. Mümkünse aynı veriyle mevcut sistemin yeniden planlama çıktısı da ikinci güçlü karşılaştırıcı olur. Round-robin yalnızca tanısal zayıf kontrol olabilir. Her iki plan aynı bağımsız denetçiden geçer; işletme kurallarını ihlal eden referans gizlenmez.

Önceden tanımlı KPI'lar: (1) QIT model geçerliliği ve amaç bütünlüğü `VALID / MATCH`, (2) bağımsız işletme uygunluğu: takvim, bakım, release, uygunluk ve çakışma ihlali adedi/dakikası, (3) makespan, (4) zamanında tamamlanan emir oranı ve toplam/ağırlıklı gecikme dakikası, (5) makine kullanım oranı ve boşta süre, (6) planlama duvar süresi, timeout/busy/skip oranı, (7) uygulanabilir veri kapsamı ve dışlanan emir oranı, (8) manuel düzeltme sayısı/süresi. Makespan ve teslim KPI'ları her iki planda yalnızca aynı dondurulmuş iş kümesi üzerinde, aynı başlangıç ve zaman birimiyle hesaplanır; farklı iş kümelerinin KPI'ları karşılaştırılmaz. Diğer KPI'lar da örnek ve toplulaştırılmış düzeyde raporlanır. Gecikme/öncelik KPI'ları mevcut solver hedefi değildir.

Bağımsız denetçi QIT modelinden ayrı yazılmış aralık/iş kuralı hesabı kullanır: önce her iki plandaki iş ID'lerini, sayılarını ve girdi sürümlerini dondurulmuş manifestle karşılaştırır; bütün kapsam içi işlerin her planda tam bir kez planlandığını, eksik, fazla veya yinelenen iş olmadığını doğrular. Ardından işlem süresi ve makine uygunluğu; release; makine içi çakışma; vardiya ve bakım kesişimi; teslim ve öncelik ölçümünü denetler. Eksik, fazla, yinelenen veya farklı iş içeren ya da girdi sürümü uyuşmayan planlar karşılaştırma dışı bırakılır; ilgili örnek/gün pilot başarısız ve karşılaştırılamaz olarak kaydedilir. Kanonik QIT validator çıktısı ayrıca kaydedilir (`qit_solver/scheduling.py:143-195`); ikisi aynı kanıt sayılmaz. Tüm planlar ve denetçi çıktıları anonim hashli manifestte ilişkilendirilir; rastgele seçilen kayıtlar planlayıcı tarafından elle çapraz denetlenir.

## Önceden dondurulacak karar eşikleri

Pilot başlamadan örneklem, karşılaştırıcı, eşikler ve istisna kuralları imzalı protokole yazılır. Değerlendirme için önerilen **ölçülebilir başarı kapısı**: dondurulmuş, kapsam içi günlerin en az %95'inde eksiksiz karşılaştırma; her QIT planında `VALID / MATCH`; bağımsız denetçide **sıfır** sert iş kuralı ihlali; HTTP çözüm isteklerinin en az %95'inde 30 saniye içinde geçerli yanıt; karşılaştırılabilir günlerde medyan makespanın referansı aşmaması; zamanında teslim oranının referansın altına düşmemesi. Güvenlik sınırı atlamaları, timeoutlar, dışlamalar ve manuel düzeltmeler %100 raporlanır. Bu eşikler pilot hipotezidir, mevcut QIT performansına ilişkin gözlem değildir; veri sahibi daha uygun eşikleri ancak veri görülmeden protokolde gerekçeli olarak dondurabilir. Kapsam dışı günler paydadan sessizce çıkarılmaz; tüm günler için kapsam oranı ayrıca verilir. Başarı ancak aynı iş kurallarıyla bağımsız doğrulanmış referansa karşı pilot yürütüldükten sonra kararlaştırılır. Takvim ve öncelik eksikleri sürerken mevcut sürüm bu tam işletme başarı kapısını geçti diye nitelendirilemez.

**Başarısızlık:** herhangi bir planın bağımsız sert kuralı ihlal etmesi, dondurulmuş iş kümesi veya girdi sürümü uyuşmazlığı nedeniyle karşılaştırılamaması, `VALID / MATCH` uyuşmazlığı, protokolde tanımlanan veri kapsamı veya KPI eşiğinin kaçırılması, karşılaştırılabilir referans bulunmaması. Desteklenmeyen takvim/öncelik nedeniyle oluşan ihlal ürün boşluğu olarak raporlanır; veri dışlanarak başarıya çevrilmez. **Derhal durdurma:** veri sızıntısı/izinsiz aktarım, yanlış kimlik eşlemesi, denetçi ile kanonik veri tutarsızlığı, QIT çıktısının onaysız canlı üretime aktarılması, tekrarlayan doğrulama hatası veya kaynak sınırının yerel hizmeti bozması. Durdurmada sonuçlar karar için kullanılmaz, olay ve kapsam kaydedilir.
