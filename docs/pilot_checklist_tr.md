# QIT v0.1.0 — kontrollü yerel pilot kontrol listesi

Bu liste gerçek şirket verisi istemez. Pilot ancak veri sahibi ve operatörün kendi kontrollü ortamında yürütülür; bu hazırlık bir pilot başarısı değildir.

- [ ] Pilot sorumlusu, veri sahibi ve değerlendirme amacı belirlenir; yalnızca kullanma yetkisi bulunan veri seçilir.
- [ ] İlk deneme sentetik örneklerle ve [kılavuzdaki](user_guide_tr.md) temiz kurulum adımlarıyla yapılır; sürüm `0.1.0`, `/health` ve tek worker doğrulanır.
- [ ] Gerçek veri gerekiyorsa gereksiz kişi/şirket tanımlayıcıları kaldırılır veya takma adlarla değiştirilir. Dosya izinleri, yedekleme, saklama süresi ve silme sahibi belirlenir.
- [ ] Sunucu yalnızca `127.0.0.1` üzerinde başlatılır; dosyalar, JSON çıktıları ve ekran görüntüleri dış servise gönderilmez. İsteğe bağlı LLM özelliği için API anahtarı ayarlanmaz.
- [ ] **P2-A İş Gücü Atama Veri Hazırlığı:** Şablonlardan 4 tablolu yapı (`resources`, `tasks`, `costs`, opsiyonel `metadata`) hazırlanır veya tekil `.xlsx`, `.zip`, `.json` kullanılır. UTF-8 kodlama, en fazla 1 MB dosya boyutu ve CSV formül enjeksiyonu (`=`, `+`, `-`, `@`) koruması göz önünde bulundurulur.
- [ ] **İşletme Kuralı Kontrolleri:** `metadata` içinde `allow_drop=true` ise `drop_penalty` pozitif ceza kuralı kontrol edilir (aksi halde katı karşılama zorunludur). Kaynak kapasiteleri, iş gereksinimleri ve maliyet matrisi doğrulanır.
- [ ] **Üretim Çizelgeleme Veri Hazırlığı (Ayrık Problem Ailesi):** Çizelgeleme akışı için iki UTF-8 CSV (`machines`, `jobs`) veya iki sayfalı `.xlsx` hazırlanır; işlem süresi birimi ve makine uygunluğu kontrol edilir.
- [ ] **Model Doğrulama ve Digest Kontrolü:** Veri yüklendikten sonra **Verileri Doğrula** çalıştırılır; Pydantic şema denetimi, kayıt sayıları ve kanonik SHA-256 digest UI veya CLI üzerinde teyit edilir. Hatalı dosya onaylanamaz.
- [ ] **Çözüm ve Bağımsız Yeniden Denetim:** Sonuç ekranında `VALID` görülür. **Doğrulanmış JSON İndir** ile temel senaryoyu yerel dosyaya kaydedip aşağıdaki bağımsız validator yeniden denetiminde `VALID` ve `MATCH` alınır. Hata veya `MISMATCH` varsa sonuç kabul edilmez; veri ve çözüm yeniden incelenir. Operasyonel kullanım için **Çözüm Tablosu (CSV)** indirilir.
- [ ] **Sistem ve Güvenlik Limitleri:** Tek worker çalıştığı, aynı anda en fazla 2 optimizasyon yuvası bulunduğu, alt-süreç başına 512 MiB sanal adres tavanı (`RLIMIT_AS`) ve 30s/120s zaman aşımı uygulandığı bilinir. Kuantum avantajı iddiası kesinlikle yoktur; motor CP-SAT'tır.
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
