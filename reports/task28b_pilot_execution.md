# Task 28B — MVP uçtan uca pilot yürütme raporu

Durum: **PILOT_READY_FOR_REVIEW**. Bu kayıt nihai kabul kararı değildir. Ayrıntılı P01–P15 matrisi ve ham kanıt bağlantıları [kabul kanıtındadır](task28b_acceptance_evidence.md). Task 28A fixture, oracle ve eşikleri değiştirilmedi; üretim koduna dokunulmadı.

## Kapsam ve veri bütünlüğü

Başlangıç `main` HEAD `fba5cd722761195ff85daa0545bbc97c0b2f4764`; Task 28A'nın commit edilmemiş çalışma ağacı korundu. Linux `6.8.0-138-generic`, Python 3.10.12, Chrome 148.0.7778.215, i7-13650HX/20 mantıksal CPU ve 23 GiB RAM; `127.0.0.1:8018` üzerinde tek worker. Kullanılan veriler yalnız `fixtures/task28a/` içindeki sentetik dosyalardır. [Ortam](task28b_evidence/run_2026-10-13/environment.json) ve [29/29 SHA ön kontrolü](task28b_evidence/run_2026-10-13/preflight.json).

Base dört CSV ve eşdeğer XLSX aynı canonical SHA-256 `34c1d9ac19e2f7faef9d9ea3c8b039fe765479ff66c23ddcced68545997c6ce9` verdi. M1 bakım değişikliği sonrası yeni SHA `53155a3f74e1babe1afe4ffd5e83a77d24f9c6e02599110d2e164ab858f54d1d`; iş, makine, süre, uygunluk, release/due ve ufuk korunurken yalnız hedef takvim aralığı değişti. B'nin geçerli ama çözümsüz canonical SHA'sı `961bc4b86aa1649874e3d1245c127d24400dd32dacc5bf61a6e5e22115a6275a`.

## Exact, heuristic ve bağımsız oracle

| Durum | Exact | Heuristic | Bağımsız oracle |
| --- | --- | --- | --- |
| Base | 200/VALID, makespan **10**, optimum | 200/VALID, makespan **10**; optimum iddiası heuristic'e atfedilmedi | Bütün uygun makine/tamsayı başlangıçları tarandı; optimum **10**; her iki plan sert kurallardan geçti |
| A: M1 bakımı `[3,5)` | 200/VALID, makespan **10** | Bu varyant için ayrı heuristic kalite iddiası yok | optimum **10**, exact plan geçerli |
| B: M3'te J2 penceresi dar | 422 `NO_FEASIBLE_SCHEDULE` | 422 `HEURISTIC_NO_SCHEDULE`; kanıt sayılmadı | Çözüm yok |
| C: M3 kullanılamaz | What-If `PROVEN_INFEASIBLE`, `proof=structural` | Ayrı heuristic sonuç iddiası yok | J2'nin tek uygun makinesi M3; çıkarılınca uygunluk kümesi boş |

`due_dates` yalnız taşındı; optimizasyon kısıtı olarak yorumlanmadı. Gerçek tarih, zaman dilimi, tekrarlayan vardiya, setup, iş önceliği ve malzeme/operatör kuralları destekleniyor sayılmadı. [P04](task28b_evidence/run_2026-10-13/P04/decision.json), [P05](task28b_evidence/run_2026-10-13/P05/decision.json), [P08](task28b_evidence/run_2026-10-13/P08/decision.json), [P10](task28b_evidence/run_2026-10-13/P10/decision.json).

## Gerçek Chrome zinciri

V2 import/preview/onay → takvim düzenleme → yeni preview/onay → exact solve → JSON indirme gerçek Chrome'da yürütüldü. İlk preview'da yedi aralık ve model alanları görüldü, solve onaydan önce kapalıydı. Düzenleme sonrası eski sonuç/indirme kapandı; eski kimliklerle API kararları 409 döndü. M1 What-If yanıtı sunucudan 200 döndükten sonra ağda tutulup M3 yanıtı önce tarayıcıya verildi; DOM ve indirilen JSON yalnız son M3 `operation_id` değerini taşıdı. İndirilen JSON bağımsız parse edildi, canonical ve plan oracle ile doğrulandı. [Chrome HAR](task28b_evidence/run_2026-10-13/chrome-main.har), [P11 JSON](task28b_evidence/run_2026-10-13/P11/browser-scenario.json), [P12 JSON](task28b_evidence/run_2026-10-13/P12/browser-baseline.json).

Bozuk CSV/XLSX takvim satırları kaynaklı 422; editör hatası alan odağı ve aynı taslaktan düzeltme 200 verdi. P15'te ayrı Chrome oturumu başka onay kimliğini 409 reddetti; sunucunun tamamladığı 200 onay yanıtı tarayıcıya ulaşmayınca eski sonuç kapandı ve yeni zincir makespan 10 ile kuruldu. Gerçek preview TTL 301,3 saniyede `PREVIEW_EXPIRED`, gerçek onay TTL 1801,3 saniyede `APPROVAL_EXPIRED` verdi. Gerçek süreç restart'ından sonra eski onay aynı çerezle 409 `APPROVAL_NOT_FOUND` verdi; Chrome yenilemesinde çöz/indirme kapalıydı, yeni import/onay/exact çözüm 200/makespan 10 ve bağımsız oracle ihlalsizdi. [P15 kanıtı](task28b_evidence/run_2026-10-13/P15/decision.json).

## P14 performans ve hata/kurtarma

Protokolde dondurulmuş 5 ısınma + 30 ölçüm, nearest-rank p95 ve eşikler kullanıldı. Sekiz normal API grubunun p95'i **314,998–526,623 ms**, normal hata sayısı **0**. Chrome p95 ilk render **3,3 ms**, makine geçişi **1,8 ms**, sayfa **6 ms**, ekle/odak **10 ms**; 50 satırlık sayfada en çok **668** DOM düğümü. Hepsi kendi dondurulmuş eşikleri altında. Ayrı yükte **11×429** import, **18×503** solver; ayrı kısa timeout konfigürasyonunda **504** ve sonrasında sağlık/yeni çözüm **200**. [P14 ham ve özet](task28b_evidence/run_2026-10-13/P14/decision.json).

İlk ölçüm harness'i farklı çerez oturumları açarak sekiz aktif snapshot tavanına takıldı ve 413 üretti; bu kesilen deneme saklandı. Sonraki normal örnekleme aynı oturumda yapıldı, eşikler ve fixture değişmedi. 128 makine/2048 aralık UI ve heuristic ölçümü bir yerel cihaz içindir; gerçek işletme kapasitesi iddiası değildir.

## Regresyon ve durum

- Task 28A testleri: **7/7 PASS**; fixture hash denetimi **29/29 eşleşti**.
- İlgili Task 27C-A/27C-B + Task 28A paketi: **178 passed, 2 warnings**.
- Tam `python3 -m pytest -q`: **685 passed, 1 skipped, 20 warnings** (277,86 s); [log](task28b_evidence/run_2026-10-13/full_pytest.log).
- `git diff --check`: **PASS**.
- P01–P15: dondurulmuş protokol koşulları **PASS**; [vaka matrisi](task28b_acceptance_evidence.md). Bu nihai pilot kabulü değildir.

## Açık riskler

Tek worker sınırı, süreç içi sekiz snapshot tavanı ve restart sonrası kalıcılık yokluğu sürer. Birleşik süreç ağacı için cgroup bellek garantisi, çok worker koordinasyonu, başka cihazlarda süreler, gerçek işletme verisi eşlemesi ve kurumsal veri güvenliği bu sentetik pilotla kanıtlanmaz. Nihai kabul kararı incelemeye bırakıldı.

## Değişen dosyalar

Task 28B kapsamında bu rapor, [kabul kanıtı](task28b_acceptance_evidence.md), [106 dosyalık kanıt paketi ve SHA manifesti](task28b_evidence/run_2026-10-13/manifest.sha256) oluşturuldu. `sources/PROJECT_STATE.md` dosyasına yalnız `Task 28B: PILOT REVIEW PENDING` satırı eklendi. Task 28A'nın commit edilmemiş fixture, oracle, test, rapor ve durum satırı korundu. Üretim kodu, fixture/oracle referansları ve eşikler değiştirilmedi; commit, push, tag ve deploy yapılmadı.
