# P5/S3-d — S3-c bağımsız sonuç denetimi (Issue #166, PR #176)

> Salt-okunur denetimdir. Kuantum avantajı veya üretim hazırlığı iddiası YOKTUR. Ham ölçümler (`reports/p5_s3c_checkpoint.jsonl`), manifest, üretim çözücüleri, H4.2 ve `experiments/m3` değiştirilmemiştir.
> Yöntem: `qit_solver/p5_s3d_audit.py` yalnız standart kütüphane ile (S3-c analiz kodundan bağımsız) yeniden hesaplar; `python3 scripts/run_p5_s3d_audit.py` → `reports/p5_s3d_audit.json`.

## Sınıflandırma

| # | Denetim | Sonuç |
|---|---|---|
| 1 | 720 benzersiz kayıt, matristeki 720 anahtarla küme eşitliği, kayıt özeti (`sha`) ve `k == run_key` | **PASS** |
| 2 | Dağılım: 715 VALID / 5 NO_FEASIBLE_SAMPLE (ERROR/SOLVER_ERROR), 210 OPTIMAL / 505 FEASIBLE | **PASS** (bağımsız yeniden hesap = rapor) |
| 3 | Manifest SHA `ae74d83f…` (kanonik yeniden hesap = sabit = başlık = JSON) ve matris SHA `e43d923b…` (yeniden genişletilmiş matris = başlık = JSON) | **PASS** |
| 4 | CSV (720 satır) ve JSON `results` alanları JSONL ile birebir (0 fark); `docs/p5/S3C_MAIN_EXPERIMENT.md` = `reports/p5_s3c_main.md` | **PASS** |
| 5 | Algoritma bazında başarı oranı, medyan/IQR/p95 süre, VmHWM/VmPeak (tablo değerleri yeniden hesapla aynı) | **PASS** |
| 6 | CP-SAT referanslı eşleştirilmiş fark ve işaret testi (tam iki yönlü; quantum_local p=0,0625, lns_qaoa/classical_heuristic p=1,0) yeniden doğrulandı | **PASS** |
| 7 | 512 MiB RLIMIT_AS: 720/720 kayıtta `rlimit_as_mb=512`, `exit_code=0`, en yüksek VmPeak 334,5 MiB (lns_qaoa) < 512; OOM/CRASH/timeout 0; en uzun koşu 3,65 s ≪ 30 s | **PASS** |
| 8 | Checkpoint/resume: dosya satır sırası belirleyici yürütme sırasıyla (order_seed) birebir aynı; yinelenen/yarım satır yok; 116 + 604 bölünmesiyle tutarlı | **PASS** (sınırlı, bkz. W3) |
| 9 | Eksik çözüm çifti: 6 örnekten biri (`ra_s2e_small_high_s8020`, quantum_local NO_FEASIBLE_SAMPLE) çiftten düşüyor; rapordaki "5 çift" bu yüzden | **WARN** (W1) |
| 10 | Çoklu karşılaştırma düzeltmesi yok; p değerleri keşifsel | **WARN** (W2) |
| 11 | SIGKILL, tek worker, thread=1 için bağımsız ham kanıt | **WARN** (W3) |
| 12 | Bağımsızlık: 24 örnek, 18'i birden çok kolda kullanılıyor | **WARN** (W4) |
| 13 | Dosya boyutları | **PASS** (W5 not) |
| 14 | Engelleyici bulgu | **BLOCKED yok** |

## Bulgular ve düzeltmeler

- **W1 — Hayatta kalma yanlılığı.** `quantum_local` eşleştirilmiş farkı yalnız başarılı 5/6 örneği içerir; başarısız örnek çiftten düşer, yani fark özeti kuantum yolu lehine iyimserdir. Duyarlılık: düşen çift "daha kötü" sayılırsa 6/6 kötü, işaret testi p = 0,03125 (ham). Yön değişmez (5/5 kötü); bu bir "kuantum, CP-SAT'tan kötü/başarısız" bulgusudur, avantaj değildir. Denetim JSON'unda `sign_p_dropped_as_worse` alanında verilir.
- **W2 — Çoklu karşılaştırma.** 7 karşılaştırma ailesi; Holm düzeltmeli en küçük p = 0,4375 (quantum_local), yani hiçbir fark düzeltmeden sonra anlamlı değildir. 6 örnek için tam testin ulaşabileceği en küçük iki yönlü p zaten 0,03125'tir (n=5 için 0,0625). Medyan/IQR/p95 ≤18 çiftten hesaplanır; güven aralığı dar çıkarım için yetersizdir. `lns_qaoa`/`classical_heuristic` için tek sıfırdışı fark vardır (n=1, p=1,0): bilgi taşımaz.
- **W3 — Kesinti kanıtı.** `p5_s3c_sessions.json` içindeki not elle yazılmıştır (betik yalnız `sessions` ve `elapsed_seconds` yazar); SIGKILL'in kendisi için günlük/PID kanıtı repoda yoktur. Bağımsız doğrulanabilen kısım: JSONL satır sırası, aynı manifest/matris SHA başlığı altında kesintisiz belirleyici sırayı izler, tekrar yoktur. Ayrıca `execution_order` alanı 720 kayıtta da 0'dır (anlamlı değil; sıra dosya konumundan çıkarılır). Raporlanan "toplam yürütme süresi" 387,8 s yalnız 2. oturumdur (1. oturum süresi dahil değil; kayıt başına `wall_seconds` toplamı 445,4 s). thread=1 ve tek worker, kayıtta alan olarak yoktur; betik ortamı/yapılandırmasından dolaylı kanıtlanır.
- **W4 — Bağımsızlık.** Bağımsız problem örneği 24'tür; 18 örnek hem `A_core` hem `A2_matched_lns` (ve B'deki küçük örnekler) içinde yeniden kullanılır, kollar arası sonuçlar bağımsız sayılmaz. Tekrarlar: 144/144 hücrede durum+amaç özdeş (deterministik) → 5 tekrar yalnız süre varyansı ölçer. Seed'ler katmanlar arası eşleşik değil (101:7, 42:8, 20261104:8, 8020:1).
- **W5 — Boyut.** JSONL 1,25 MB, JSON 1,5 MB, CSV 0,15 MB: GitHub sınırlarının çok altında, görüntüleme için uygun. Üç format aynı veriyi tekrarlar ama kanıt niteliğindedir, **silinmedi**. `reports/p5_s3c_checkpoint.jsonl.lock` boş ve `.gitignore` (`reports/*.lock`) ile izlenmiyor; gereksiz üretilmiş izlenen dosya yok.
- **Kapsam:** düzeltme yalnız analiz/rapor/test eklemesidir: `qit_solver/p5_s3d_audit.py`, `scripts/run_p5_s3d_audit.py`, `tests/test_p5_s3d_audit.py`, bu belge, `reports/p5_s3d_audit.json`. S3-c raporları ve ham ölçümler değişmedi.

## Sonuç
Genel karar: **PASS (uyarılarla)**. Bütünlük ve yeniden hesaplanabilirlik doğrulandı; W1–W4 yorum sınırlamalarıdır. Kuantum avantajı kanıtlanmamıştır; üretim hazırlığı iddia edilmez.
