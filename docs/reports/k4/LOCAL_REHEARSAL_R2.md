# K4 yerel ön prova R2: S2, S10 ve rollback (14 Aralık 2026)

- **Durum:** `REHEARSAL — NOT EVIDENCE`. K4 protokolündeki #409 notu gereği yalnız araç ve plan provasıdır; K4/K6 kanıtı değildir. R1'in devamıdır: [`LOCAL_REHEARSAL_R1.md`](LOCAL_REHEARSAL_R1.md).
- **Kod tabanı:** `origin/main` `8b8a5cf`; sürüm dizinleri bu SHA'dan `git archive` ile üretildi. Protokol `DRAFT — NOT SEALED`; eşik dosyası `docs/reports/k4/thresholds.draft.json`.
- **Yetki:** Gerçek koşu kapıları (`QIT_ALLOW_K4_LOAD`, `QIT_ALLOW_K4_ROLLBACK`, `--authorize-run`, `--confirm-real-run`) proje sahibinin izniyle yalnız bu makinedeki localhost koşuları için açıldı.
- **Köken:** `AGENT_REPORTED`; çıktılar depoda değil, `/home/vest/qit_k4_rehearsal/reports/r2/` altında.
- **Ortam:** R1 ile aynı (loopback, yerel CA, kullanıcı kipinde nginx, `systemd --user` örnekleri), iki farkla. Birim artık üretimdeki gibi `current` bağlantısının gösterdiği sürüm dizininden çalışıyor (`stage2_setup.sh`). Yerel ortama ayrıca `QIT_LOG_HASH_KEY` verildi (aşağıda 1. bulgu).

## Sonuçlar (doğrudan değerlendirme, `eval_r2.py`; S0 kapısı atlandı, yalnız tanı)

| Senaryo | Sonuç | Ayrıntı |
|---|---|---|
| S2 (kısaltılmış) | 19 PASS, 1 INCONCLUSIVE | 15 dk 40 s, 10 kullanıcı (her örnekte 5), 700 istek. 400 çözümün hepsi 200 `VALID`: `decision/solve` (çizelge ve atama), `/v1/solve` CP-SAT 8 s, `decision/compare`. `memory.peak/max` a 0,040, b 0,029 (eşik 0,75); ana RSS eğimi a 0,13, b 0,23 MiB/saat (eşik 50); `pids.peak/max` 0,083; `oom_kill` 0; `NRestarts` değişmedi; 503 oranı 0; kuyruk p95 0 s; çözüm p95 8,18 s (eşik 16 s); çözüm dışı p95 14 ms. **INCONCLUSIVE:** süre 940 s < 3600 s; bilerek kısaltıldı. |
| S10 | 7 PASS, 1 INCONCLUSIVE | t≈20 s'de `qit-pilot@a` ana süreci `kill -9` ile öldürüldü; systemd 5 s sonra yeniden başlattı (`NRestarts=1`). **RTO 8,75 s** (eşik 30 s), **kaybolan oturum 3** (eşik 7; arıza anında uçuşta olup 200 dönmeyen istemci isteği, istemci kaydından sayıldı; bu koşuda elle, güncel `run_s10.sh`'de betikle), diğer örnek 70/70 200 aldı, başta ve sonda yetim süreç 0. **INCONCLUSIVE:** alarm; yerelde `qit-alert@`/`qit-healthcheck` kurulu değil. |
| Rollback | PASS (`k4_rollback_probe.py summarize`) | N → N+1 → duman → bozuk N+1 → karar → N → duman. 57 yoklamanın 57'si 200 döndü; kesinti 0 s (eşik 30 s); karardan hazır olmaya 0,37 s (eşik 300 s); yoklama aralığında boşluk 0; 5 adım çifti tam. İki duman koşusunda da 2/2 çözüm 200 `VALID`. |

**S10'da RTO'nun kaynağı:** Arızadan sonra hem yük kullanıcıları hem kurtarma istekleri sağlam örneğe (`b`) aktı. `b`'nin iki çözüm yeri 8 s'lik CP-SAT çözümleriyle dolu olduğu için kısa çözümler kuyrukta yaklaşık 7,7 s bekledi. RTO arızanın fark edilmesinden değil, kalan örneğin kapasitesinden geliyor. Arıza anında uçuşta olan 3 POST isteği 502 aldı; nginx gönderilmiş POST'u yeniden denemez (`proxy_next_upstream error timeout`), bu beklenen davranıştır. Sunucuda RTO, kalan örneğin o anki kuyruğuna bağlı olacak.

**Rollback'te sıfır kesintinin nedeni:** Örnekler `qit-release.sh` gibi sırayla yeniden başlatıldı ve `a` hazır olmazsa `b`'ye dokunulmadı. Bozuk sürümde yalnız `a` çöktü; `b` hizmete devam etti (yaklaşık 32 s boyunca `b` N+1'de, `a` çökme döngüsündeydi). Kesinti ölçümü bu yüzden tek örnek kaybını göstermez.

## Bulgular

1. **`QIT_LOG_HASH_KEY` boşken `/ready` 503 döner** (`checks.log_hash_key=false`). R1 ve ilk rollback denemesi `pilot.env.example`'daki boş değerle koşuldu. İlk rollback denemesinin (`rollback_attempt1_script_error`) iki nedeni vardı: betikte yol düzeltmesi sırasında `.py` ile alt komut arasındaki boşluk kaybolmuştu, bu yüzden yoklayıcı ve adım işaretleri hiç çalışmadı; hazır olma beklemesi de boş anahtar yüzünden her adımda zaman aşımına uğradı. İkisi düzeltilip deneme yeniden yapıldı. Bu, şablonun bilerek boş bırakılmış alanıdır; kılavuz (`PILOT_OPERATIONS_GUIDE.md`) anahtarın `openssl rand -hex 32` ile üretilmesini söyler. Hata kurulumdaydı; K3 hazırlık kapısı onu doğru yakaladı. S1, S2 ve S10 bundan etkilenmedi, çünkü `/ready` kullanılmadı ve nginx yönlendirmede ona bakmaz. Sunucu kurulum listesinde bu adım atlanmamalı.
2. **İlk S10 denemesinde arıza uygulanmadı.** Kullanılan `systemctl --user kill -s SIGKILL --kill-whom=main` bu makinedeki systemd 249'da etkisiz kaldı: koşudan sonra `MainPID` aynıydı ve `NRestarts=0` idi. systemd 249'un seçenek adı `--kill-who`'dur. Betik komutun dönüş kodunu denetlemediği için koşu arızasız bitti; kayıt `s10_attempt1_no_fault` altında. İkinci denemede doğrudan `kill -9 <MainPID>` kullanıldı. Güncel `run_s10.sh` kill başarısızsa koşucuyu durdurur ve koşu sonunda arızanın etkisini (`MainPID` değişimi, `NRestarts` artışı) denetler.
   - **Araç zayıflığı (koordinatör incelemesinde bulundu):** Arızasız ilk koşuda da `analyze_k4.py` S10 değerlendiricisi RTO'yu 5,18 s ile `PASS` verdi. Çünkü RTO, `fault_injected_epoch` olgusundan sonra başarılı biten ilk `recovery_solve` ile ölçülüyor; arızanın gerçekten olduğuna dair bir kanıt aranmıyor. Mühürden önce S10 değerlendiricisi arıza kanıtı istemeli; örneğin örnekleyici kayıtlarında öldürülen örneğin `nrestarts` artışı veya `main_pid` değişimi. Aksi hâlde etkisiz bir arıza komutu `PASS` üretir.
3. **Bozuk sürüm sırasında karışık sürüm penceresi:** `a` başarısız olunca `b` eski sürümde kalıyor. Bu doğru güvenlik davranışıdır, ama sunucuda rollback kararı verilene dek iki örnek farklı sürümlerdedir. Kanıt paketinde bu pencerenin süresi kaydedilmeli.

## Sapmalar ve kapsanmayanlar

- **`qit-release.sh` kullanılmadı.** Betik sistem `systemctl`'ini çağırır ve sürüm başına `pip install` ile venv kurar; ağ yoktu. Aynı mekanizma (`current` bağlantısı, örnekleri sırayla yeniden başlatma, hazır olma beklemesi) elle uygulandı (`run_rollback.sh`). `RELEASE`/`pip freeze` SHA eşitliği, nginx yapılandırma geri dönüşü, açık önizleme oturumları ve yedekten kurulum sınanmadı. N ve N+1 aynı koddur; yalnız sürüm kimliği farklıdır.
- **S2 iş yükü D6 kullanıcı modeli değildir:** düşünme süresi 12 s, `decision/scenario` ve içe aktarma yok, süre 15 dk. Yük hafif kaldı, kuyruk hiç dolmadı.
- **Yerelde koşulmayanlar:** S3–S9, S11 (kapsam dışı), ağ UAT'ı, S7(b) OOM provası. Alarm olguları yerelde ölçülemez.
- **Betikler** `docs/reports/k4/local_rehearsal/` altında: `stage2_setup.sh`, `run_scn.sh`, `run_s10.sh`, `run_rollback.sh`, `eval_r2.py`, `make_plans.py` (`s2`, `s10`, `smoke` kipleri). İçlerindeki mutlak yollar bu makineye aittir; betikler `/home/vest/qit_k4_rehearsal/bin/` altına kopyalanıp oradan koşulur (S10 koşusu sırasında `run_s10.sh` `run_scn.sh`'yi geçici bir yoldan çağırıyordu; koşulan dosyalar commit edilenlerle aynıydı, yol sonradan kalıcı yapıldı).

## Plan SHA-256 değerleri (yerel, mühür değil)

| Plan | SHA-256 |
|---|---|
| `plans/S2.json` (900 s) | `3fb8421411427f7bbe82d43424c9332cefc8f8dfe76d95627f2709a0d7fa5306` |
| `plans/S10.json` | `a3e47371d2b0d2ad03d8ff67ee22c87556ebc96c8df71d8e1944d175b8e301e6` |
| `plans/smoke.json` | `50b8cb635c575d257db7673b3e7bca93d173f9d01da0ddb4c6a3aa79da181b19` |
