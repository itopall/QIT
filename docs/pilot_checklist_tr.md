# QIT v0.1.0 — kontrollü yerel pilot kontrol listesi

Bu liste gerçek şirket verisi istemez. Pilot ancak veri sahibi ve operatörün kendi kontrollü ortamında yürütülür; bu hazırlık bir pilot başarısı değildir.

- [ ] Pilot sorumlusu, veri sahibi ve değerlendirme amacı belirlenir; yalnızca kullanma yetkisi bulunan veri seçilir.
- [ ] İlk deneme sentetik örneklerle ve [kılavuzdaki](user_guide_tr.md) temiz kurulum adımlarıyla yapılır; sürüm `0.1.0`, `/health` ve tek worker doğrulanır.
- [ ] Gerçek veri gerekiyorsa gereksiz kişi/şirket tanımlayıcıları kaldırılır veya takma adlarla değiştirilir. Dosya izinleri, yedekleme, saklama süresi ve silme sahibi belirlenir.
- [ ] Sunucu yalnızca `127.0.0.1` üzerinde başlatılır; dosyalar, JSON çıktıları ve ekran görüntüleri dış servise gönderilmez. İsteğe bağlı LLM özelliği için API anahtarı ayarlanmaz.
- [ ] Şablonlardan CSV/XLSX hazırlanır; önizlemedeki kayıt sayısı, sütunlar, birimler, yetkinlikler ve uygun makineler veri sahibiyle karşılaştırılır. Hatalı dosya onaylanmaz.
- [ ] Forma aktarılan veri düzenlendikten sonra model yeniden doğrulanır. İş gücü için saatlik maliyet × saat, iş sayısı kapasitesi ve gerçek iş kuralları; üretim için işlem süresi birimi ve makine uygunluğu ayrıca kontrol edilir.
- [ ] Sonuç ekranında `VALID` görülür. **JSON İndir** ile temel senaryoyu yerel dosyaya kaydedip aşağıdaki bağımsız validator yeniden denetiminde `VALID` ve `MATCH` alınır. Hata veya `MISMATCH` varsa sonuç kabul edilmez; veri ve çözüm yeniden incelenir. Kesin ve sezgisel sonuçlar yalnızca uygun arama sınırında karşılaştırılır. What-If sonucu temel senaryodan ayrı kaydedilir.
- [ ] Öneri, saha sorumlusu tarafından mevcut vardiya, güvenlik, sözleşme, kalite ve operasyon kurallarıyla karşılaştırılır; otomatik uygulamaya geçirilmez.
- [ ] Zaman aşımı, kapasite reddi ve bağlantı kesintisi için yeniden deneme sorumlusu belirlenir. Toplam süreç ağacı bellek garantisi ve çok worker desteği olmadığı kabul edilir.
- [ ] Pilot çıktıları yerel erişim denetimiyle saklanır; görev sonunda veri ve JSON kopyaları belirlenen saklama politikasına göre temizlenir.
- [ ] Gözlenen sonuçlar, veri büyüklüğü, süre, manuel karar ve sapmalar ayrı pilot raporuna kaydedilir. Başarı kararı ancak gerçek pilot kanıtı incelendikten sonra verilir.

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
