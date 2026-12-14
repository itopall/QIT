# DEC-0035 — K1 Üretim Boyutlandırması: Yük Hedefi, Örnek ve Eşzamanlılık Sınırları

- **Status:** `ACCEPTED / CANONICAL_DECISION_RECORDED` (proje sahibi 14 Aralık 2026'da sohbette kabul etti ve bu kaydın merge'üne izin verdi; kayıt bu PR'ın merge SHA'sıyla geçerlidir. Ayrı koordinatör incelemesi yapılmadı; sahibin açık izniyle merge edildi)
- **Date:** 2026-12-14
- **Scope:** #357 K1 kapısı (#361): üretim hizmetinin yük hedefi, örnek (worker) sayısı, örnek başına eşzamanlılık, istek tavanları, kuyruk, kullanıcı başına sınırlar, hız sınırı, alt süreç belleği ve systemd kaynak bütçesi. Sunucuda ölçüm bu kaydın kapsamında değildir; K4'te (#372) yapılır.
- **Repository Base:** `741c9ec4987036a26dbed242911130ab6208dc12` (`origin/main`, PR #453 merge'ü dahil).
- **Related Documents:**
  - Kapı issue'ları: #357 (şemsiye), #361 (K1), #372 (K4), #409 (WireGuard), #448 (bellek tavanı)
  - Sahip kararları: #357 yorumu 7460050031 (6 Aralık 2026 K1 kararları) ve sahibin onayı #357 yorumu 7460338782; #357 yorumu 7460269285 (WireGuard erişimi); #361 yorumu 7689804129 (14 Aralık 2026, `num_workers` 4 → 2); K5 SK-4 (#367 yorumu, 10 kullanıcı); #448 seçenek B (`RLIMIT_AS` 1 GiB)
  - Ölçüm: [`docs/reports/448_BAD_ALLOC_MEASUREMENT.md`](../../docs/reports/448_BAD_ALLOC_MEASUREMENT.md)
  - Dağıtım: [`deploy/pilot/qit-pilot@.service`](../../deploy/pilot/qit-pilot@.service), [`deploy/pilot/nginx-qit-pilot.conf`](../../deploy/pilot/nginx-qit-pilot.conf), [`deploy/pilot/pilot.env.example`](../../deploy/pilot/pilot.env.example), [`deploy/pilot/PILOT_OPERATIONS_GUIDE.md`](../../deploy/pilot/PILOT_OPERATIONS_GUIDE.md)
  - Kanıt tablosu: [`docs/reports/K6_EVIDENCE_TABLE.md`](../../docs/reports/K6_EVIDENCE_TABLE.md) satır K1-1, K1-2a, K1-4
  - Kanonik durum: [`PROJECT_STATE.md`](../../PROJECT_STATE.md)

---

## 1. Context

#357 yük hedefini yer tutucu olarak bıraktı (~10 kullanıcı, 4 eşzamanlı çözüm). Kontrollü yerel pilot (`PILOT-03`) 3–5 kullanıcı, tek worker, 2 eşzamanlı çözüm için yazılmıştı. K1, üretim hedefini ve bunu taşıyacak yapılandırmayı tek kayıtta gerekçesiyle sabitlemeyi ister (#361 kabul ölçütü 2).

Kararlar 4–14 Aralık 2026 arasında sohbette verildi ve issue yorumlarına yazıldı; uygulamaları ayrı PR'larla `main`'e girdi. Bu kayıt yeni bir karar getirmez: dağınık kararları ve uygulama yerlerini birleştirir.

---

## 2. Decision

### 2.1 Yük hedefi

| Ölçü | Değer | Kaynak |
|---|---|---|
| Adlı kullanıcı | 10 | SK-4; #361 soru 1 yanıtı |
| Eşzamanlı çalışan çözüm | En çok 4 (2 örnek × 2) | §2.2'den türetilir |
| Bekleyen çözüm | Örnek başına en çok 5 | 6 Aralık karar 2 |
| Kullanıcı davranış modeli | K4 D6 (döngü başına 1 çözüm, düşünme 60–180 s, tepe yükte 10 kullanıcı aynı anda) | #372 sahip onayı |

Değerler tahmindir; gerçek ihtiyaç bilinmiyor. Pilot şirket verisi (#380) gelince yeniden değerlendirilir.

### 2.2 Örnek ve eşzamanlılık (HA)

- Süreç arızası düzeyinde yüksek erişilebilirlik: tek makinede 2 Uvicorn örneği, iki Unix soketi, nginx `hash $remote_user consistent`. Makine arızası kapsam dışı. RTO ≤ 30 sn. Çöken örnekteki oturumların kaybı kabul. (4 Aralık HA kararı; PR #396, `7a5a344`)
- Örnek başına `QIT_HTTP_SOLVER_MAX_ACTIVE=2`; örnek başına tek worker.
- Sayaçlar örnek başınadır; küresel koordinatör yoktur. Bir örnek doluyken diğeri boş olabilir.

### 2.3 Kapasite doluyken

- Kuyruk: örnek başına en çok 5 bekleyen (`QIT_HTTP_SOLVER_QUEUE_MAX`), en uzun bekleme 60 sn (`QIT_HTTP_SOLVER_QUEUE_WAIT_SECONDS`; uygulama tavanı 75 sn). Sonra 503 `solver_busy`, `details.reason` `queue_full` / `queue_timeout`. (6 Aralık karar 2; #408, PR #411, `a9ce223`)
- `Retry-After`: 5 sn (`solver_busy`), 2 sn (`IMPORT_BUSY`). (6 Aralık karar 1; PR #405, `483e502`)
- Kuyruk süreç içindedir; örnek çökerse sıradaki istekler kaybolur (oturum kaybı kabulüyle aynı).

### 2.4 İstek tavanları

| Tavan | Değer | Aşımda | Kaynak |
|---|---|---|---|
| `cp_sat.num_workers` | 2 (`QIT_HTTP_SOLVER_MAX_NUM_WORKERS`) | 400 `INVALID_REQUEST`, kırpma yok | 14 Aralık kararı; PR #453 (`741c9ec`). Önce 4 (PR #405) |
| `time_limit` | 30 sn (yürütme süresi) | 400 `INVALID_REQUEST`, kırpma yok | 6 Aralık karar 1; PR #405 |
| Duvar saati sert tavanı | 40 sn | süreç sonlandırılır | #412, PR #414 (`c4930b5`) |

Gerekçe (`num_workers`): ölçülen en yüksek değer 2 iş parçacığıdır (`VmPeak` ≈ 605 MiB, en yüksek 735 MiB; #448 ölçümü). 4 iş parçacığı 1 GiB `RLIMIT_AS` altında ölçülmedi ve `std::bad_alloc` çöküşünü döndürebilir. Ölçümden sonra artırılabilir; artırma bu kaydı değiştiren yeni bir karar ister.

### 2.5 Kullanıcı başına sınırlar

- Aynı anda en çok 1 çözüm (çalışan veya bekleyen); ikincisi 409 `solve_in_progress`. (6 Aralık karar 4; #408)
- En çok 2 aktif kayıt (`MAX_ACTIVE_PER_USER`, `qit_solver/business/production_v2_snapshots.py`); örnek başına toplam 8 (`MAX_ACTIVE_RECORDS`). (K2, #366)
- Ayrı bir çözüm kotası yoktur; yukarıdaki iki sınır ve yapışkan yönlendirme yapısal kota işlevi görür.

### 2.6 Hız sınırı ve erişim

- Erişim yalnız sunucudaki WireGuard üzerinden; istemciler kendi tünel adresleriyle gelir, SNAT yoktur. (6 Aralık WireGuard kararı; PR #415, `0732d1b`)
- nginx IP başına 5 r/s, burst 10 olduğu gibi kalır. İki bölgeli sınır yalnız örnek dosyadadır, canlı şablona alınmaz. #361'deki "VPN SNAT için hız sınırı" maddesi bu kararla kapanır.

### 2.7 İçe aktarma boyutu

- `MAX_ROWS = 100` kalır (her iki problem tipi). Pilot şirket verisi gelince (#380) yeniden bakılır. (6 Aralık karar 3)
- Boyut çalışma varsayımı (#361 soru 2): üretim çizelgeleme tipik 50 iş × 5 makine, üst sınır 100 × 10; kaynak atama tipik 50 görev × 10 kaynak, üst sınır 100 × 20.

### 2.8 Bellek ve systemd bütçesi

- Çözücü alt süreci `RLIMIT_AS` 1024 MiB (#448 seçenek B; PR #451, `89b4f94`); içe aktarma alt süreçleri 512 MiB.
- Örnek başına en kötü durum formülü (`RLIMIT_AS` ≥ RSS varsayımı): 2 × 1024 + 2 × 512 + 512 = 3584 MiB → `MemoryMax=3584M`, `MemoryHigh=3G`, `TasksMax=96`.
- İki örnek toplamı `MemoryMax` 7 GiB; sunucu ≥ 4 vCPU (öneri 6–8), ≥ 8 GiB RAM (öneri 10 GiB).
- OOM önceliği: çözücü çocuklarında `oom_score_adj=1000`, birimde `OOMPolicy=continue` ve başlatma sınırı (PR #368, `f4c1ea5`).

---

## 3. Evidence

| Kanıt | Yer | SHA-256 |
|---|---|---|
| Bellek tavanı × iş parçacığı ölçümü (480 ölçüm) | `docs/reports/448_BAD_ALLOC_MEASUREMENT.md` | `fb03219ebe761bb5e10b16adb891d315a5a96b5b71de442ae80b5b37be3adb3b` |
| Ölçüm ham kaydı | `reports/448_bad_alloc/sweep.jsonl` | `6dc158f0b5abc3476eb88c13466ef33c1d2ab1a53d1bc4bde772ed660b0880c8` |

SHA-256 değerleri `a1d8720` ağacından hesaplandı; iki dosya PR #453'te değişmedi, `741c9ec`'de aynıdır. Bu iki dosyadan biri değişirse §2.4 ve §2.8'in ölçüm gerekçesi düşer ve yeniden değerlendirilir.

Uygulama PR'ları (merge SHA): #365 `37c3591` (LLM çağrısı olay döngüsü dışında, LLM tavanı), #368 `f4c1ea5`, #396 `7a5a344`, #405 `483e502`, #411 `a9ce223`, #414 `c4930b5`, #415 `0732d1b`, #451 `89b4f94`, #453 `741c9ec`.

Kanıt sınıfı `AGENT_REPORTED`: sunucuda hiçbir şey koşulmadı. Yük, RTO ve bellek davranışı K4'te (#372) ölçülür.

---

## 4. Alternatives Considered

1. **Tek worker + `MAX_ACTIVE=4`:** kapasiteyi karşılar ama HA sağlamaz; tek süreç düşerse hizmet ve tüm oturumlar gider. Sahip HA istediği için reddedildi.
2. **İki makine (aktif-pasif / aktif-aktif):** makine arızasını kapsar, ama "çoklu makine kapsam dışı" ve "kalıcı veri kapsam dışı" kararlarını değiştirir ve paylaşılan oturum deposu ister. Reddedildi.
3. **Kapasite doluyken anında ret (kuyruksuz):** daha basit, ama tepe yükte kullanıcı deneyimini bozar. Sahip kuyruğu seçti.
4. **Tavanı aşan isteği kırpmak:** isteği sessizce değiştirir ve gerçeği gizler. Reddedildi; 400 döner.
5. **`num_workers` tavanını 4'te tutmak:** 4 iş parçacığı 1 GiB altında ölçülmedi; #448 çöküşünü döndürme riski. Ölçüme kadar 2.
6. **`MemoryMax`'ı ölçülen RSS'e göre belirlemek:** ölçülen RSS tepesi ≤ 496 MiB olduğundan daha küçük bir sunucu yeterli olabilir. Karara bağlanmadı; §6'da açık.

---

## 5. Scope Boundaries

Kapsamda: yük hedefi, örnek ve eşzamanlılık, istek tavanları, kuyruk, kullanıcı başına sınırlar, hız sınırı, içe aktarma boyutu, bellek bütçesi.

Kapsam dışı: sunucuda ölçüm ve prova (K4, #372), WireGuard kurulumu (#409), kimlik ve veri ayrımının ayrıntısı (K2, #366), işletim (K3, #364), üretim onayı (K6, `DEC-0034`, #369), internete açık hizmet (#390), kuantum.

---

## 6. Consequences and Residual Risks

- **Ölçülmemiş varsayımlar:** yük hedefi ve kullanıcı modeli tahmindir; 2 örnek × 2 çözüm kapasitesinin bu modeli taşıdığı K4 S1/S2'de gösterilmelidir.
- **Bellek:** formül en kötü durumu varsayar; ölçülen RSS daha düşüktür. 2 iş parçacıklı soğuk kolun en yüksek `VmPeak` değeri (735 MiB) 1024 MiB tavanın altındadır ama gerçek veri boyutunda (500 görev / 100 kaynak) HTTP yolunda ölçüm yoktur.
- **Sunucu:** RAM gereksinimi #451 ile 6 → 8 GiB'a çıktı; kiralama bütçe nedeniyle ertelendi (12 Aralık 2026). RSS'e dayalı daha küçük `MemoryMax` ayrı sahip kararı ister.
- **Oturum kaybı:** örnek çökmesinde ve sürüm geçişinde açık oturumlar ve kuyruktaki istekler kaybolur (kabul).
- **`systemd-analyze verify`:** #451 sonrası birim dosyaları 14 Aralık 2026'da `a1d8720` üzerinde yerelde (systemd 249) doğrulandı: çıkış 0, QIT birimlerinde uyarı yok (#361 yorumu 7690193374). Bu yalnız sözdizimi denetimidir; hedef sunucu Ubuntu 24.04'te `User=qit`, `ExecStart` yolları ve `MemoryMax`/`OOMPolicy` davranışı K4'te doğrulanır.

---

## 7. Relationship and Next Gate

- #357 kapsam tablosundaki "yer tutucu" yük hedefi §2.1'e göre güncellenir.
- K6 kanıt tablosunda K1-1, K1-2a ve K1-4 satırları bu kaydın merge SHA'sıyla ayrı PR'da güncellenir.
- K4 protokolü (#372) eşiklerini bu kayıttan türetir; protokol mühürlenmeden önce `num_workers` 2, kuyruk 5 / 60 sn ve bellek bütçesi protokole işlenir.
- Bu kayıttaki bir değerin değişmesi (ör. `num_workers` tavanını artırmak, `MemoryMax`'ı düşürmek) yeni bir DEC veya bu kaydı açıkça değiştiren bir karar ister.
