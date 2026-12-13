# QIT v0.1.0 — kontrollü yerel pilot kontrol listesi

Bu liste gerçek şirket verisi istemez. Pilot ancak veri sahibi ve operatörün kendi kontrollü ortamında yürütülür; bu hazırlık bir pilot başarısı değildir.

- [ ] Pilot sorumlusu, veri sahibi ve değerlendirme amacı belirlenir; yalnızca kullanma yetkisi bulunan veri seçilir.
- [ ] İlk deneme sentetik örneklerle ve [kılavuzdaki](user_guide_tr.md) temiz kurulum adımlarıyla yapılır; sürüm `0.1.0`, `/health` ve tek worker doğrulanır.
- [ ] Gerçek veri gerekiyorsa gereksiz kişi/şirket tanımlayıcıları kaldırılır veya takma adlarla değiştirilir. Dosya izinleri, yedekleme, saklama süresi ve silme sahibi belirlenir.
- [ ] Sunucu yalnızca `127.0.0.1` üzerinde başlatılır; dosyalar, JSON çıktıları ve ekran görüntüleri dış servise gönderilmez. İsteğe bağlı LLM özelliği için API anahtarı ayarlanmaz.
- [ ] **P2-A İş Gücü Atama Veri Hazırlığı:** Şablonlardan 4 tablolu yapı (`resources`, `tasks`, `costs`, opsiyonel `metadata`) hazırlanır veya tekil `.xlsx`, `.zip`, `.json` kullanılır. P2-A için dosya boyutu sınırı dosya başına en fazla 5 MB (`MAX_FILE_BYTES = 5_000_000`), açılmış XLSX/ZIP için en fazla 15 MB'dir. UTF-8 kodlama kullanılır.
- [ ] **P2-A İşletme Kuralı Kontrolleri (`allow_drop` ve `drop_penalty`):** `tasks` tablosunda `allow_drop=true` olan görevler için pozitif `drop_penalty` (ceza) zorunludur. `allow_drop=false` olan görevlerde ceza tanımlanamaz. `metadata` içinde `drop_enabled=false` ise hiçbir görev bırakılamaz. Kaynak kapasiteleri, iş gereksinimleri ve maliyet matrisi tutarlılığı kontrol edilir.
- [ ] **Üretim Çizelgeleme Veri Hazırlığı (Ayrık Problem Ailesi):** Çizelgeleme akışı için v1'de iki UTF-8 CSV (`machines.csv`, `jobs.csv`) veya iki sayfalı `.xlsx` (en fazla 1 MB dosya boyutu, 100 satır); takvimli v2'de dört CSV (`machines`, `jobs`, `calendar`, `metadata`) veya dört sayfalı `.xlsx` (en fazla 2 MB) hazırlanır. İşlem süresi birimi ve makine uygunluğu kontrol edilir.
- [ ] **Model Doğrulama ve Digest Kontrolü:** Veri yüklendikten sonra **Verileri Doğrula** çalıştırılır; fail-closed güvenlik denetimi, kayıt sayıları ve kanonik SHA-256 digest (`QIT_BIZ_V1:...`) UI veya CLI üzerinde teyit edilir. Hatalı dosya onaylanamaz.
- [ ] **P2-A What-If Senaryo ve Karşılaştırma Denetimi:** Temel senaryo çözüldükten sonra interaktif 4 tablolu düzenleyicide hücre bazında değişiklik yapılarak alternatif senaryo oluşturulabilir. Alternatif senaryonun ayrı SHA-256 digest'i ve bağımsız `VALID` doğrulaması teyit edilir. Yan yana karşılaştırma tablosunda toplam maliyet farkı (Δ), durum ve görev atama değişiklikleri (diff) gözden geçirilir. Hatalı hücre denemelerinde fail-closed hata konumu kontrol edilir ve temel senaryo sonucunun korunduğu doğrulanır.
- [ ] **P2-B/S3 Çizelgeleme Operasyonel CSV ve Gantt Tablosu Denetimi:** Üretim çizelgeleme çözüldükten sonra `#gantt-utilization-table` tablosunda iş sıraları, makineler, başlangıç/bitiş süreleri, makine kullanım oranları ve `SCHEDULED` rozetleri kontrol edilir. **Çizelge Tablosu (CSV) İndir** (`#export-csv`) ile indirilen CSV dosyasında `machine_id,job_id,start_time,completion_time,duration,time_unit,status` sütunlarının eksiksizliği, deterministik sıralama (`machine_id ASC, start_time ASC, completion_time ASC, job_id ASC`), Excel açılışı için UTF-8 BOM varlığı ve formül enjeksiyonu (`=`, `+`, `-`, `@`, `\t`, `\r`) koruması doğrulanır. Girdi değişimi, sıfırlama, hata (503/504) veya çözümsüz What-If senaryosunda bayat CSV indirilmediği teyit edilir.
- [ ] **Çözüm ve Bağımsız Yeniden Denetim:** Sonuç ekranında `VALID` görülür. **Doğrulanmış JSON İndir** ile temel senaryoyu yerel dosyaya kaydedip aşağıdaki bağımsız validator yeniden denetiminde `VALID` ve `MATCH` alınır. Hata veya `MISMATCH` varsa sonuç kabul edilmez; veri ve çözüm yeniden incelenir. Operasyonel kullanım için formül korumalı **Çözüm Tablosu (CSV)** indirilir.
- [ ] **Sistem ve Kapasite Limitleri:** Tek worker çalıştığı, tek Uvicorn süreci başına en fazla 2 aktif optimizasyon yuvası (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`) bulunduğu, yuvalar doluysa isteğin örnek başına en çok 5 bekleyenlik sıraya alındığı ve en çok 60 sn beklediği (sıra doluysa veya süre dolarsa HTTP 503 `solver_busy`; kimlik modu açıkken kullanıcı başına ikinci eşzamanlı çözüm 409 `solve_in_progress`), alt-süreç başına 1 GiB sanal adres tavanı (`RLIMIT_AS`, #448; önceden 512 MiB) ve 30s varsayılan / 40s üst sınır zaman aşımı uygulandığı bilinir. Kuantum avantajı iddiası kesinlikle yoktur; motor klasik CP-SAT'tır.
- [ ] **Saha Doğrulaması:** Öneri, saha sorumlusu tarafından mevcut vardiya, güvenlik, sözleşme, kalite ve operasyon kurallarıyla karşılaştırılır; otomatik uygulamaya geçirilmez.
- [ ] **Kayıt ve Arşiv:** Gözlenen sonuçlar, veri büyüklüğü, süre, SHA-256 digest, manuel kararlar ve sapmalar ayrı pilot raporuna kaydedilir. Pilot bitiminde yerel veri ve çıktı dosyaları saklama politikasına göre güvenle temizlenir.

## JSON ile bağımsız yeniden denetim

Kurulu izole Python ortamında, proje dizininden aşağıdaki komutu çalıştırın. `qit-validated-result.json` yerine indirdiğiniz dosyanın yolunu yazın. Bu denetim JSON içindeki problemi ve çözümü yeniden okuyup mevcut bağımsız validator ile kısıtları ve amaç değerini tekrar hesaplar; dosyada bir `MATCH` alanı bulunmasına dayanmaz. Çıktı yerel terminalde kalır.

```bash
python - qit-validated-result.json <<'PY'
import json
import sys
from pathlib import Path

from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, validate_scheduling_candidate
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

packet = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
problem = parse_problem_dict(packet["problem"])
result = packet["result"]
if packet["problem"]["problem_type"] == "constrained_resource_allocation":
    candidate = CandidateAssignment(result["assignment"], solver_reported_objective=result["objective_value"])
    report = validate_candidate_solution(problem, candidate)
elif packet["problem"]["problem_type"] == "parallel_machine_scheduling":
    candidate = SchedulingCandidate(
        [ScheduledJob(**job) for job in result["solution"]],
        result["selected_solver"],
        reported_makespan=result["objective_value"],
    )
    report = validate_scheduling_candidate(problem, candidate)
else:
    raise SystemExit("Desteklenmeyen problem ailesi")
print(report.validation_status, report.objective_integrity_status)
if (report.validation_status, report.objective_integrity_status) != ("VALID", "MATCH"):
    raise SystemExit(1)
PY
```
