# #448 — CP-SAT `std::bad_alloc`: bellek tavanı × iş parçacığı ölçümü

**Durum:** teşhis ölçümü, ön kayıtlı deney değil. **Kanıt etiketi:** `synthetic` / `AGENT_REPORTED`; yerel makine, sunucu ölçümü değildir (K4).
**Kaynak issue:** #448 (R3 koşusu, PR #447). **Taban:** `origin/main` `c4adaa7`, OR-Tools 9.15.6755.
**Betik:** `scripts/measure_448_bad_alloc.py`. **Ham kayıt:** `reports/448_bad_alloc/sweep.jsonl` (480 satır, SHA-256 `6dc158f0b5abc3476eb88c13466ef33c1d2ab1a53d1bc4bde772ed660b0880c8`).

## 1. Yöntem

Örnekler R3'ün 30 geliştirme-verisi örneğidir: `n=100, m=6, hazırlık var`, `tf` ∈ {0,2; 0,4; 0,6}, tohum 21–30. Her ölçüm ayrı bir alt süreçtir ve yalnız bir CP-SAT kolu koşar (`min_tardy_jobs`, 10 s). Eksenler: `RLIMIT_AS` ∈ {sınırsız, 512, 768, 1024 MiB} × iş parçacığı ∈ {1, 2} × sıcak başlangıç ∈ {açık, kapalı} = 480 ölçüm, 6 paralel. Sınırsız ve başarılı koşularda alt süreç kendi `VmPeak` (sanal adres tepesi) ve `VmHWM` (RSS tepesi) değerini `/proc/self/status`'tan yazar.

R3'ten fark: R3 EDD, SPT ve sıcak CP-SAT'ı aynı alt süreçte koşturuyordu; bu betik her kolu ayrı süreçte koşturur. Bu yüzden R3'ün «sıcak 6/30» sayısı burada yeniden üretilmez (§3).

## 2. Sonuçlar

| `RLIMIT_AS` | iş parçacığı | sıcak | çöküş | `VmPeak` ortanca / en yüksek (MiB) | `VmHWM` en yüksek (MiB) |
|---|---|---|---|---|---|
| sınırsız | 1 | kapalı / açık | 0/30, 0/30 | 302 / 314, 306 / 317 | 251, 256 |
| sınırsız | 2 | kapalı / açık | 0/30, 0/30 | 609 / 669, 605 / 622 | 493, 402 |
| 512 | 1 | kapalı / açık | 0/30, 0/30 | 302 / 313, 305 / 317 | 250, 258 |
| 512 | 2 | kapalı / açık | **26/30**, 0/30 | 512 / 512, 493 / 510 | 396, 393 |
| 768 | 2 | kapalı / açık | 0/30, 0/30 | 608 / 675, 605 / 622 | 496, 403 |
| 1024 | 2 | kapalı / açık | 0/30, 0/30 | 604 / 735, 606 / 622 | 490, 403 |

- 1 iş parçacığı: her tavanda 0 çöküş; `VmPeak` ≈ 305 MiB.
- 2 iş parçacığı: `VmPeak` ≈ 605 MiB, yani **~300 MiB fazla**; 512 MiB'in üstündedir. Soğuk kolda 512 MiB altında 26/30 çöküş (stderr `std::bad_alloc`, çıkış kodu −6); çöküşler her `tf` hücresindedir (aşağıya bakın).
- 768 ve 1024 MiB: 0 çöküş. Ama 2 iş parçacıklı soğuk kolun gözlenen en yüksek `VmPeak` değeri **735 MiB**: 768 MiB tavanının yalnız ~4 % altında.
- RSS tepesi (`VmHWM` ≤ 496 MiB) tavanın altındadır; çöküş RSS'ten değil **sanal adres alanından** gelir (`RLIMIT_AS` sanal belleği sınırlar).
- `tf` başına 512 MiB, 2 iş parçacığı, soğuk kol çöküşleri (10 koşu / hücre; sıcak kolda hiç çöküş yok): tf 0,2 → 7/10; tf 0,4 → 9/10; tf 0,6 → 10/10.
- Eşik: sıcak kolun gözlenen en yüksek `VmPeak` değeri 510 MiB (512 MiB tavanın %0,4 altında); bu ölçümde çökmedi ama marj yoktur.
- Ek 64 `FAILED` kayıt çöküş değildir: `TIMEOUT_UNKNOWN` (10 s'de uygun çizelge yok); tamamı soğuk kolda (1 iş parçacığı 53, 2 iş parçacığı 11). #430'un bilinen sorunudur, #448 kapsamı dışıdır.

## 3. Yorum ve sınırlar

- **Nedensellik (ölçülen):** çöküşü belirleyen, ikinci iş parçacığının eklediği ~300 MiB sanal bellektir. `VmPeak` 1 iş parçacığında ~305, 2 iş parçacığında ~605 MiB.
- **Küçük arena denemesi:** 4 örnekte (`tf=0,4`, soğuk, 2 iş parçacığı, sınırsız) `MALLOC_ARENA_MAX=1` ortanca `VmPeak` 610 → 515 MiB, `VmHWM` 449 → 407 MiB. Yani glibc arena ayrılması sanal belleğin ~95 MiB'ini açıklar; geri kalan ~200 MiB iş parçacığı başına gerçek yığın (model kopyası) görünür. Bu deneme n=4'tür; yalnız yön gösterir, bir düzeltme önerisi değildir.
- **R3'ün sıcak 6/30 çöküşü yeniden üretilmedi.** R3, EDD+SPT+sıcak kolu tek alt süreçte koşturmuştu; burada sıcak kol ayrı süreçte 0/30 çöktü (en yüksek `VmPeak` 510 MiB, sınıra çok yakın). Fark, aynı süreçte birikmiş bellekten (EDD/SPT, problem nesneleri) geliyor olabilir; bu **ölçülmedi**.
- Ölçüm yerel makinede 6 paralel koşuyla yapıldı; çöküş eşiği zaman sınırına ve CPU çekişmesine bağlı olabilir (10 s'de ulaşılan arama durumu değişir). Üretim (ayrı süreç, `MemoryMax=2560M`, `RLIMIT_AS` 512 MiB) bu betikle ölçülmedi.
- İddia tavanı: yalnız sentetik n=100, m=6, hazırlık süreli örnekler.

## 4. Seçenekler (karar proje sahibinde, bu belge seçmez)

| Seçenek | Ölçülen etkisi | Bedeli |
|---|---|---|
| `RLIMIT_AS`'ı artırmak (768 MiB) | 0/30 çöküş, ama marj ~4 % | AGENTS §4.4'ün 512 MiB sanal bellek tavanı kararı değişir |
| `RLIMIT_AS` 1 GiB | 0/30 çöküş, marj ~30 % | aynı karar; K1 boyutlandırması (`MemoryMax`) yeniden hesaplanır |
| Büyük hazırlık süreli modellerde 1 iş parçacığı | 0/30 çöküş, `VmPeak` ~305 MiB | #436'nın 2 iş parçacığı kazanımı bu hücrelerde kaybolur (ölçülmedi) |
| `MALLOC_ARENA_MAX=1` (alt süreç ortamı) | ~95 MiB düşüş (n=4) | tek başına 512 MiB'i garanti etmez (≈515 MiB) |
| Modeli küçültmek | ölçülmedi | kod işi (#430 hattı) |

Bu seçeneklerden hiçbiri uygulanmadı.
