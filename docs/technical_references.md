# QIT Kalıcı Teknik Referans Sistemi (Technical References)

Bu belge; yapay zekâ ajanları (**ChatGPT**, **Codex**, **Claude**, **Antigravity**) ve insan mühendisler için kuantum hesaplama, kuantum oyun kuramı ve hibrit optimizasyon alanlarında başvurulacak onaylanmış 6 harici teknik referans deposunun görev odaklı, güvenli, lisans uyumlu ve tutarlı kullanım kurallarını tanımlar.

---

## 1. Temel İlkeler ve Katı Sınırlar

1. **Seçici İnceleme (Selective Reference Loading):** Ajanlar her görevde bu referansların tamamını incelemekle yükümlü **değildir**. Bir görev yalnızca klasik üretim çizelgeleme veya web arayüzü ile ilgiliyse harici referans incelemesi varsayılan olarak gerekli değildir; bağlam ve bellek temiz tutulur. Ancak ilgili teknik veya analitik bir ihtiyaç doğarsa (örneğin matematiksel model karşılaştırması, karmaşıklık analizi veya hibrit araştırma bağlamı) referanslara başvurulması yasaklanmaz, görev odaklı ve seçici olarak incelenebilir. Yalnızca görev tanımında kuantum devre tasarımı, varyasyonel optimizasyon, kuantum simülasyonu veya oyun kuramı analizi gerektiğinde ilgili tekil referans seçilir.
2. **Kapsam Dışı Sınırı:** `OSUrobotics/apple-harvest` veya ilgisiz harici depolar bu sisteme kesinlikle **dahil edilmez**.
3. **Üretim Çizelgeleme Önceliğinin Dokunulmazlığı:** QIT Solver MVP v0.1.0'ın birincil operasyonel önceliği **klasik üretim çizelgeleme** (paralel makine, OR-Tools CP-SAT, teslim tarihi/gecikme minimizasyonu, kapasite ataması) hattıdır. Kuantum referansları deneysel Ar-Ge niteliğindedir ve operasyonel çizelgeleme önceliğini değiştiremez veya gölgeleyemez.
4. **Bilimsel Ayrım ve Sıfır İddia Kuralı:**
   - **Klasik Kesin Çözüm:** Matematiksel olarak kanıtlanmış global optimum (OR-Tools CP-SAT, exact enumeration).
   - **Klasik Sezgisel Çözüm:** Polinom zamanlı yaklaşımlar (Greedy, Local Search).
   - **Kuantum Simülasyonu:** Klasik donanım üzerinde çalışan durum vektörü (statevector) veya gürültü simülasyonları; kesinlikle kuantum avantajı veya kuantum hızlanması iddiası taşımaz.
   - **Gerçek QPU Kanıtı:** Fiziksel kuantum işlemcisi (ör. IBM Fez QPU) üzerinde yürütülmüş, shot bazlı telemetrisi doğrulanmış fiziksel deneyler.
   - Bu dört katman birbirinden kesin olarak ayrı tutulur; simülasyon sonuçları asla QPU kanıtı gibi sunulamaz.
5. **Bağımlılık ve Kod Dokunulmazlığı:** Referans depolarındaki kodlar doğrudan QIT üretim çekirdeğine kopyalanamaz veya doğrudan zorunlu bağımlılık (`requirements.txt`) olarak eklenemez. QIT'in 512 MiB sanal adres tavanı (`RLIMIT_AS`) ve hafif yerel çalışma mimarisi korunur.

---

## 2. Onaylanmış 6 Teknik Referans Deposunun Değerlendirmesi

| No | Depo | Birincil Dil / Ekosistem | Doğrulanmış Lisans | Lisans Durumu | QIT Odak Alanı |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **1** | [`ShisheerKaushik24/Quantum_projects`](https://github.com/ShisheerKaushik24/Quantum_projects) | Python / Jupyter Notebook | MIT License | Doğrulandı (SPDX: `MIT`) | Algoritma ve devre prototipleri |
| **2** | [`indrag49/QGameTheory`](https://github.com/indrag49/QGameTheory) | R / CRAN Paketi | MIT License | Doğrulandı (SPDX: `MIT`) | Kuantum oyun kuramı modelleri |
| **3** | [`qosf/awesome-quantum-software`](https://github.com/qosf/awesome-quantum-software) | Markdown / Küratörlü Liste | CC0 1.0 Universal | Doğrulandı (SPDX: `CC0-1.0`) | Ekosistem araç kataloğu |
| **4** | [`quantumlib/Cirq`](https://github.com/quantumlib/Cirq) | Python (Google Quantum AI) | Apache License 2.0 | Doğrulandı (SPDX: `Apache-2.0`) | NISQ devre simülasyonu |
| **5** | [`PennyLaneAI/pennylane`](https://github.com/PennyLaneAI/pennylane) | Python (Xanadu) | Apache License 2.0 | Doğrulandı (SPDX: `Apache-2.0`) | Diferansiyellenebilir optimizasyon (QAOA/VQE) |
| **6** | [`AlexKrasnok/quantum-computing-lectures`](https://github.com/AlexKrasnok/quantum-computing-lectures) | Python / Jupyter Notebook | Çift Lisans (Dual License) | Doğrulandı (Metin: `CC BY 4.0`, Kod: `BSD-3-Clause`)\* | Teorik ve matematiksel temel |

*\*Not: GitHub API `license: other / NOASSERTION` raporlamaktadır; deponun kök `README.md` ve `LICENSE` belgeleri incelenerek metin içerikleri için CC BY 4.0, Python kod hücreleri ve betikler için BSD-3-Clause çift lisansı kesin olarak doğrulanmıştır.*

---

### Detaylı Referans İncelemeleri

### 1. `ShisheerKaushik24/Quantum_projects`
- **Depo Bağlantısı:** [https://github.com/ShisheerKaushik24/Quantum_projects](https://github.com/ShisheerKaushik24/Quantum_projects)
- **Amaç:** Kuantum algoritmaları, kuantum programlama, simülasyon ve donanım örneklerini kapsayan eğitim ve bireysel proje koleksiyonu.
- **QIT Açısından Uygulanabilirlik:** Küçük ölçekli eğitimsel devre örneklerinin ve temel kuantum algoritmalarının prototiplenmesinde kavramsal referans olarak incelenebilir.
- **Lisans:** MIT License (Açık kaynak uyumlu, ticari ve akademik yeniden kullanıma izin verir).
- **Bağımlılık ve Sistem Riskleri:**
  - Repo paket yapısında değil, bağımsız Jupyter Notebook'lar halindedir. Bakım döngüsü düzensizdir.
  - **Risk:** QIT üretim koduna doğrudan bağımlılık yapılması kod kırılganlığı yaratır.
  - **Kural:** Salt okunur ve kavramsal referans olarak kullanılmalı; kod tabanına doğrudan kütüphane veya alt modül olarak bağlanmamalıdır.

### 2. `indrag49/QGameTheory`
- **Depo Bağlantısı:** [https://github.com/indrag49/QGameTheory](https://github.com/indrag49/QGameTheory) (CRAN: `QGameTheory`)
- **Amaç:** Kuantum oyun kuramı modellerini (Penny Flip, Prisoner's Dilemma, Hawk-Dove, Battle of the Sexes, Newcomb's Paradox vb.) simüle eden genel amaçlı R araç kutusu.
- **QIT Açısından Uygulanabilirlik:** Çok etmenli karar mekanizmaları, kuantum stratejileri ve oyun kuramı tabanlı kaynak çekişmesi senaryolarının matematiksel modellerini incelemek için teorik kaynaktır.
- **Lisans:** MIT License (SPDX: `MIT`).
- **Bağımlılık ve Sistem Riskleri:**
  - **Kritik Dil Uyuşmazlığı:** Kütüphane tamamen **R programlama dili** ve CRAN altyapısı için geliştirilmiştir. QIT ise saf Python/FastAPI/OR-Tools mimarisindedir.
  - **Risk:** Sisteme R çalışma zamanı (R runtime / rpy2) eklenmesi dağıtım karmaşıklığını ve bellek ayak izini kabul edilemez şekilde artırır.
  - **Kural:** QIT içerisine asla paket bağımlılığı olarak kurulamaz. Yalnızca oyun kuramı matrislerinin ve kuantum strateji denklemlerinin incelenmesinde algoritmik referans olarak kullanılır; ihtiyaç duyulan modeller Python standardında sıfırdan ve bağımsız yazılmalıdır.

### 3. `qosf/awesome-quantum-software`
- **Depo Bağlantısı:** [https://github.com/qosf/awesome-quantum-software](https://github.com/qosf/awesome-quantum-software) (Quantum Open Source Foundation - QOSF)
- **Amaç:** Açık kaynaklı kuantum yazılım projeleri, kütüphaneler, simülatörler, derleyiciler ve eğitim kaynaklarının topluluk tarafından derlenmiş güncel kataloğu.
- **QIT Açısından Uygulanabilirlik:** QIT'in ihtiyaç duyabileceği yeni simülasyon araçlarının, optimizasyon kütüphanelerinin veya dosya formatlarının (QASM vb.) ekosistemdeki yerini ve alternatiflerini değerlendirmek için kılavuz katalogdur.
- **Lisans:** Creative Commons Zero v1.0 Universal (CC0-1.0 - Kamu malı adanmışlığı).
- **Bağımlılık ve Sistem Riskleri:**
  - Kod içermeyen küratörlü bir dokümantasyon deposudur; doğrudan yazılımsal bağımlılık riski **yoktur**.
  - **Kural:** Katalogda listelenen üçüncü taraf kütüphaneler incelenirken o kütüphanelerin münferit lisansları (GPL, AGPL, tescilli) ve bakım durumları bağımsız olarak teyit edilmelidir.

### 4. `quantumlib/Cirq`
- **Depo Bağlantısı:** [https://github.com/quantumlib/Cirq](https://github.com/quantumlib/Cirq) (Google Quantum AI)
- **Amaç:** Gürültülü Orta Ölçekli Kuantum (NISQ) algoritmaları, devre tasarımı, kapı düzeyinde manipülasyon ve kuantum işlemci simülasyonu için Python kütüphanesi.
- **QIT Açısından Uygulanabilirlik:** Donanım topolojisine duyarlı devre tasarımı, XY-mixer kapı dizilimleri ve gürültülü ara yüz simülasyonları geliştirilirken devre mimarisi standardı olarak başvurulabilir.
- **Lisans:** Apache License 2.0 (Permissive, patent hakkı tanıyan kurumsal açık kaynak lisansı).
- **Bağımlılık ve Sistem Riskleri:**
  - **Ağır Bağımlılık Ağacı:** Cirq; `cirq-core`, `cirq-google` gibi çok sayıda alt pakete, C uzantılarına ve ağır matematiksel kütüphanelere dayanır.
  - **Bellek ve Kaynak Riski:** QIT HTTP çözücü alt-süreçleri varsayılan 512 MiB sanal adres (`RLIMIT_AS`) sınırına tabidir. Cirq modüllerinin tam yüklenmesi bellek tavanını zorlayabilir.
  - **Kural:** Üretim çizelgeleme ve genel `qit_solver` bağımlılıklarına eklenemez. Yalnızca deneysel Ar-Ge aşamasında, isteğe bağlı (`extras_require` veya izole sanal ortamda) devre prototipleme amacıyla referans alınır.

### 5. `PennyLaneAI/pennylane`
- **Depo Bağlantısı:** [https://github.com/PennyLaneAI/pennylane](https://github.com/PennyLaneAI/pennylane) (Xanadu)
- **Amaç:** Kuantum hesaplama, kuantum makine öğrenimi (QML) ve kuantum kimyası için geliştirilmiş açık kaynaklı hibrit kuantum-klasik diferansiyellenebilir programlama platformu.
- **QIT Açısından Uygulanabilirlik:** Varyasyonel Kuantum Algoritmaları (QAOA, VQE), gradyan tabanlı hibrit parametre optimizasyonu ve simülatörler arası cihaz eklentileri (Qiskit, Cirq, autograd backend'leri) mimarisi için lider referanstır.
- **Lisans:** Apache License 2.0.
- **Bağımlılık ve Sistem Riskleri:**
  - **Aşırı Geniş Bağımlılık Zinciri:** PyTorch, TensorFlow, JAX, Autograd, SciPy gibi derin öğrenme ve tensor kütüphaneleriyle entegrasyona sahiptir.
  - **Risk:** QIT'in hafif, bağımsız ve yerel solver mimarisiyle doğrudan birleştirilemez; sanal adres alanı sınırını anında tüketir.
  - **Kural:** QIT Solver üretim gereksinimlerine kesinlikle eklenemez. Hibrit varyasyonel optimizasyon ve gradyan hesaplama araştırmalarında algoritma tasarım şablonu olarak incelenmelidir.

### 6. `AlexKrasnok/quantum-computing-lectures`
- **Depo Bağlantısı:** [https://github.com/AlexKrasnok/quantum-computing-lectures](https://github.com/AlexKrasnok/quantum-computing-lectures)
- **Amaç:** Kuantum bilişimin temelleri, matematiksel altyapısı, devre teorisi, kuantum gürültüsü, donanım yol haritaları ve yapay zekâ destekli analitik iş akışlarını içeren açık üniversite ders içeriği.
- **QIT Açısından Uygulanabilirlik:** Kuantum durum gösterimleri, Hamiltonyen operatör eşlemeleri, gürültü modelleri ve analitik türetimlerin matematiksel doğrulanmasında birinci basamak kanonik ders referansıdır.
- **Lisans Durumu:** Çift Lisanslama (Dual License):
  - Ders metinleri, açıklamalar ve orijinal eğitim medyası: **Creative Commons Attribution 4.0 International (CC BY 4.0)**.
  - Python kod hücreleri ve betikler: **BSD 3-Clause License**.
  - *(GitHub API otomatik tarayıcısı tek bir standart SPDX lisans dosyası yerine çift lisans metni bulunduğu için `license: other / NOASSERTION` döndürmektedir. Depo kök belgelerinden durum kesinleştirilmiştir).*
- **Bağımlılık ve Sistem Riskleri:**
  - Repo bir eğitim kursudur; Python bağımlılıkları güncel Qiskit (2.x), Qiskit Aer, QuTiP ve SciPy sürümlerini içerir.
  - **Kural:** Doğrudan paket bağımlılığı oluşturmaz. Notebook içeriklerindeki analitik türetimler ve Qiskit devre örnekleri teorik doğrulama amacıyla referans alınmalı; kodlar körü körüne kopyalanmamalı, QIT kod standartlarına ve bağımsız test protokollerine göre uyarlanmalıdır.

---

## 3. Görev Odaklı Referans Seçim Matrisi

Ajanlar aşağıdaki matrisi kullanarak üstlendikleri görev tipine göre **yalnızca gerekli referansı** seçmelidir:

| Görev Tipi | İlgili Referans(lar) | Dikkate Alınmayacak Referanslar | Gerekçe / Eylem |
| :--- | :--- | :--- | :--- |
| **Klasik Üretim Çizelgeleme** (Paralel makine, gecikme/makespan, Gantt, CSV/XLSX, OR-Tools) | *Varsayılan olarak yok* | 1, 2, 3, 4, 5, 6 | Varsayılan olarak referans incelemesi gerekmez; bağlam temiz tutulur. İlgili teknik ihtiyaç halinde seçici inceleme yasaklanmaz. |
| **İş Gücü / Kaynak Atama** (P2-A Tabular Model, What-If senaryosu, CP-SAT) | *Varsayılan olarak yok* | 1, 2, 3, 4, 5, 6 | Klasik optimizasyon kapsamındadır; varsayılan olarak referans gerekmez. İlgili teknik ihtiyaçta seçici inceleme mümkündür. |
| **Kuantum Oyun Kuramı & Çoklu Ajan Çekişmesi** | `indrag49/QGameTheory` | 1, 3, 4, 5, 6 | R kodu kurulmaz; matematiksel model Python'a aktarılır. |
| **Hibrit Varyasyonel Optimizasyon (QAOA Parametre Ayarı)** | `PennyLaneAI/pennylane`, `AlexKrasnok/quantum-computing-lectures` | 2, 3 | Diferansiyel optimizasyon ve teorik türetim referansı alınır. |
| **NISQ Devre Tasarımı & Kapı Dizilimi** | `quantumlib/Cirq`, `ShisheerKaushik24/Quantum_projects` | 2, 5 | Devre ve kapı sentezi kılavuzları incelenir. |
| **Kuantum Ekosistem Araştırması & Yeni Araç Taraması** | `qosf/awesome-quantum-software` | 1, 2, 4, 5, 6 | Güncel açık kaynak araç kataloğu taranır. |
| **Teorik/Analitik Doğrulama & Gürültü Analizi** | `AlexKrasnok/quantum-computing-lectures` | 1, 2, 3 | Ders notları ve matematiksel ispatlar referans alınır. |

---

## 4. Çoklu Ajan Çalışma Protokolü (ChatGPT, Codex, Claude, Antigravity)

1. **Ajan Rolü ve İnceleme:**
   - **ChatGPT:** Mimari planlama, kapsam belirleme, koordinasyon ve inceleme rolünü yürütür; yalnızca ihtiyaç duyulan referansı görev tanımına ekler, gereksiz referans yüklemesi yapmaz.
   - **Codex / Antigravity:** Uygulama sırasında seçilen referansın lisans sınırlarına ve dil kısıtlarına uyar; asla QIT ortamına kontrolsüz harici paket eklemez.
   - **Claude:** Zorunlu bir koordinatör değildir; gerektiğinde dokümantasyon, analitik formülasyon, teorik karşılaştırma ve kavramsal tutarlılık incelemelerine katkı sağlayabilir.
2. **Kayıt ve Doğrulama Kanıtı:**
   - Harici bir referanstan esinlenilen veya teorik olarak uyarlanan herhangi bir algoritma/model için ilgili dosya başlığında veya test dosyasında açıkça kaynak gösterilir.
   - Lisansı veya kaynak güvenilirliği doğrulanamayan hiçbir harici kod QIT deposuna dahil edilemez.
