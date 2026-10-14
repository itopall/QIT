# Task 28B — P01–P15 pilot kanıtı

Durum: **PILOT_READY_FOR_REVIEW**. Bu rapor nihai pilot kabul kararı değildir. Başlangıç dalı `main`, HEAD `fba5cd722761195ff85daa0545bbc97c0b2f4764`; Task 28A'nın commit edilmemiş dosyaları korundu. Tüm girdiler sentetik, servis `127.0.0.1:8018` üzerinde tek Uvicorn worker ve gerçek Chrome 148 ile çalıştırıldı. [Ortam ve ön kontrol](task28b_evidence/run_2026-10-13/environment.json), [fixture SHA denetimi](task28b_evidence/run_2026-10-13/preflight.json).

Her satırın tam ham yanıtı, süre/hata ve karar kaydı `reports/task28b_evidence/run_2026-10-13/Pxx/decision.json` altındadır. Aşağıdaki `PASS` yalnız dondurulmuş P vakasının ölçülen alt koşullarını belirtir; ürün veya gerçek veri pilotu için nihai kabul değildir.

| Vaka | Durum | HTTP/UI ve bağımsız gözlem | Başlıca kanıt |
| --- | --- | --- | --- |
| P01 | PASS | Base dört CSV ve XLSX preview 200; aynı tam canonical ve `34c1d9…ce9` SHA; canonical içinde `schema_version` yok. | [P01](task28b_evidence/run_2026-10-13/P01/decision.json) |
| P02 | PASS | Gerçek Chrome V2 preview'da dört iş, üç makine, dakika/ufuk ve yedi aralık görüldü; onaysız solve kapalı, JS hata yok. | [P02](task28b_evidence/run_2026-10-13/P02/decision.json), [ekran](task28b_evidence/run_2026-10-13/P02/preview.png) |
| P03 | PASS | Yanlış digest 409 `PREVIEW_DIGEST_MISMATCH`; doğru onay 200; tekrar 409 `PREVIEW_USED`. | [P03](task28b_evidence/run_2026-10-13/P03/decision.json) |
| P04 | PASS | Exact 200/VALID, makespan 10; bağımsız exhaustive optimum 10, plan ihlali yok. | [P04](task28b_evidence/run_2026-10-13/P04/decision.json), [oracle](task28b_evidence/run_2026-10-13/P04/oracle.json) |
| P05 | PASS | Base heuristic 200, makespan 10, oracle ihlali yok. B heuristic 422 `HEURISTIC_NO_SCHEDULE`; kanıtlı sonuçsuzluk diye sunulmadı. | [P05](task28b_evidence/run_2026-10-13/P05/decision.json) |
| P06 | PASS | API ve Chrome M1 bakımını `[3,4)`→`[3,5)` yaptı; yeni digest `53155a…4d1d`, başka canonical alan değişmedi; exact/oracle makespan 10. | [P06](task28b_evidence/run_2026-10-13/P06/decision.json), [ekran](task28b_evidence/run_2026-10-13/P06/editor-preview.png) |
| P07 | PASS | Eski preview/onay/solve/export 409; Chrome eski sonuç ve indirmeyi edit başlangıcında kapattı, yeni onayla solve 200. | [P07](task28b_evidence/run_2026-10-13/P07/decision.json) |
| P08 | PASS | B geçerli import/onay 200; exhaustive oracle çözüm bulmadı; exact 422 `NO_FEASIBLE_SCHEDULE`, heuristic 422 `HEURISTIC_NO_SCHEDULE`. | [P08](task28b_evidence/run_2026-10-13/P08/decision.json), [oracle](task28b_evidence/run_2026-10-13/P08/oracle.json) |
| P09 | PASS | Compare aynı base canonical ile 200; exact/heuristic 10 ve `VALID`; ayrı solve planları oracle'dan geçti. | [P09](task28b_evidence/run_2026-10-13/P09/decision.json) |
| P10 | PASS | M3 What-If 200; baseline digest değişmedi; J2'nin tek uygun makinesi kalktığı için `PROVEN_INFEASIBLE`, `proof=structural`. | [P10](task28b_evidence/run_2026-10-13/P10/decision.json) |
| P11 | PASS | Gerçek Chrome ve sunucuda M1 yanıtı tamamlanıp ağda tutulurken M3 tamamlandı; ekranda ve indirilen JSON'da yalnız M3 ve aynı `operation_id` kaldı. Yanıtlar mock değildi. | [P11](task28b_evidence/run_2026-10-13/P11/decision.json), [indirilen JSON](task28b_evidence/run_2026-10-13/P11/browser-scenario.json), [ekran](task28b_evidence/run_2026-10-13/P11/scenario.png) |
| P12 | PASS | API baseline/senaryo export ve Chrome indirilen JSON bağımsız parse edildi; canonical SHA, senaryo kimliği, `impact` ve base/A plan fizibilitesi eşleşti. | [P12](task28b_evidence/run_2026-10-13/P12/decision.json), [Chrome JSON](task28b_evidence/run_2026-10-13/P12/browser-baseline.json) |
| P13 | PASS | Geçersiz CSV ve XLSX `calendar` satır 4/alan konumuyla 422; editör 422 ve hatalı alana odak; aynı edit ID ile düzeltme 200. | [P13](task28b_evidence/run_2026-10-13/P13/decision.json), [XLSX hata](task28b_evidence/run_2026-10-13/P13/bad-xlsx.json), [ekran](task28b_evidence/run_2026-10-13/P13/editor-error.png) |
| P14 | PASS | Dondurulmuş ortamda her normal yol 5 ısınma + 30 ölçüm; sekiz API grubunda hata yok ve p95 eşikler altında. Chrome dört p95 ve 668 azami DOM düğümü eşikler altında. Ayrı yükte 429/503, kısa timeout sunucusunda 504; sağlık ve yeni çözüm 200. | [P14](task28b_evidence/run_2026-10-13/P14/decision.json), [ham örnekler](task28b_evidence/run_2026-10-13/P14/api-summary.json), [Chrome](task28b_evidence/run_2026-10-13/P14/chrome-ui-summary.json), [hatalar](task28b_evidence/run_2026-10-13/P14/busy.json) |
| P15 | PASS | Ayrı Chrome oturumu 409 owner mismatch; alınmayan gerçek 200 onay yanıtından sonra UI kapandı, eski ID 409, yeni zincir 200/makespan 10. Preview TTL 301,3 s/409 `PREVIEW_EXPIRED`; onay TTL 1801,3 s/409 `APPROVAL_EXPIRED`. Gerçek restart sonrası eski ID 409 `APPROVAL_NOT_FOUND`; Chrome yenilemesinde çöz/indirme kapalı; yeni zincir 200/makespan 10/oracle ihlalsiz. | [P15](task28b_evidence/run_2026-10-13/P15/decision.json), [TTL onay](task28b_evidence/run_2026-10-13/P15/approval-ttl-result.json), [restart](task28b_evidence/run_2026-10-13/P15/restart-result.json), [zaman çizelgesi](task28b_evidence/run_2026-10-13/P15/restart-timeline.json), [ekran](task28b_evidence/run_2026-10-13/P15/restart-refreshed.png) |

## P14 dondurulmuş eşik karşılaştırması

API p95 (ms): base CSV **399,992**, XLSX **398,731**; 128 makine/2048 aralık CSV **410,509**, XLSX **526,623** (her biri ≤10.000). Base exact **317,806**, heuristic **314,998**, compare **315,724** (her biri ≤5.000); ölçek heuristic **351,490** (≤10.000). Her grupta 5 ısınma + 30 ölçüm ve normal isteklerde **0 hata**. Çözüm örnekleri bağımsız `check_schedule` ile denetlendi; ölçek örneği için exhaustive optimum iddiası yok. [Ham örnek dosyaları](task28b_evidence/run_2026-10-13/P14/api-summary.json).

Gerçek Chrome p95: ilk render **3,3 ms**, makine geçişi **1,8 ms**, sayfa geçişi **6 ms** (eşik ≤200 ms), ekle/odak **10 ms** (≤100 ms). İlk render 35 ayrı editör açılışında, sayfa geçişi gerçek UI kontrolleriyle toplam aralık sayısı 2048 korunarak M1'de 51 satır oluşturulduktan sonra ölçüldü. İlk sayfada 50 satır ve editör altında **668** düğüm görüldü (eşik ≤1200). [DOM ek kanıtı](task28b_evidence/run_2026-10-13/P14/dom-supplement.json). Bu tek yerel donanım/Chrome oturumu üretim kapasitesi garantisi değildir.

Normal örneklerden ayrı yük denemesinde 12 eşzamanlı importun 11'i **429 `IMPORT_BUSY`**, 20 eşzamanlı solver isteğinin 18'i **503 `solver_busy`** verdi; kabul edilen istekler ve `/health` 200 kaldı. Ayrı gerçek tek-worker sunucuda `QIT_HTTP_SOLVER_TIMEOUT_SECONDS=0.01` ile exact istek **504 `solver_timeout`**, ardından sağlık 200; ana pilotun dondurulmuş 30 saniyelik normal ölçüm ayarı değiştirilmedi. Sonrasında ana sunucuda yeni preview/onay/exact solve 200/makespan 10. [Busy](task28b_evidence/run_2026-10-13/P14/busy.json), [timeout](task28b_evidence/run_2026-10-13/P14/timeout.json), [kurtarma](task28b_evidence/run_2026-10-13/P14/recovery.json).

İlk P14 harness denemesi, farklı çerez oturumlarıyla süreç içi sekiz snapshot sınırını doldurup 413 `SNAPSHOT_CAPACITY` üretti; ölçüm kesildi ve [başlangıç denemesi](task28b_evidence/run_2026-10-13/P14/attempt0/interruption.json) korundu. Temiz tekrarda aynı oturum kullanıldı; fixture/eşik değiştirilmedi. Chrome DOM ek ölçümündeki ilk yeni oturum da aynı tavana takıldı; mevcut sentetik oturum yeniden kullanılarak [ek deneme kaydı](task28b_evidence/run_2026-10-13/P14/attempt0/dom-interruption.json) korundu. Kayıp yanıt Chrome testindeki erken harness bekleme yarışı da [ayrı kaydedildi](task28b_evidence/run_2026-10-13/P15/attempt0.json); gerçek yanıt tamamlanmasını bekleyen tekrar başarılı oldu.

## Regresyon

- Task 28A fixture/oracle ön kontrolü: **7/7 PASS**; 29 fiziksel/canonical SHA denetiminin tamamı eşleşti.
- Task 28A + ilgili Task 27C-A/27C-B paketi: **178 passed, 2 warnings**. [Log](task28b_evidence/run_2026-10-13/targeted_pytest.log).
- Tam `python3 -m pytest -q`: **685 passed, 1 skipped, 20 warnings** (277,86 s). [Log](task28b_evidence/run_2026-10-13/full_pytest.log).
- `git diff --check`: **PASS**.

Ham HAR dosyalarında çerez ve onay kimlikleri redakte edildi. P14 basınç ve pilot dosyaları sentetik veridir. P01–P15 sonuçları dondurulmuş sentetik protokolün vaka kararlarıdır; nihai pilot kabulü verilmedi.
