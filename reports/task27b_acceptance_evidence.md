# Task 27B — Hedefli rework kabul kanıtı

Durum: **ACCEPTED / CLOSED (core implementation)**; ChatGPT değerlendirmesindeki kabul çekirdek uygulamayla sınırlıdır. Başlangıç HEAD `81864d8c67ea76a9ee34f72ca9a825eb339dd9ff`. Mevcut Task 27B diff’i korundu; kabul edilmiş eski kayıtlar değiştirilmedi.

## Nihai doğrulama

| Kontrol | Nihai sonuç |
| --- | --- |
| `python3 -m pytest tests/test_task27b_calendar.py tests/test_task27b_export_web.py tests/test_scheduling.py tests/test_intake.py tests/test_decision.py tests/test_api.py tests/test_production_import.py tests/test_production_import_web.py -q` | **179 passed**, 13 warnings, 26.29 s |
| `python3 -m pytest -q` | **506 passed, 1 skipped**, 19 warnings, 95.67 s; hedefli rework’ten sonraki tam paket |
| Gerçek Chrome What-If JSON indirme | `test_i10_download_switches_to_verified_scenario_and_resets`: PASS; baseline, başarılı senaryo, ağ hatası, geçersiz işlem, yeni baseline |
| `git diff --check`; `node --check` | PASS |

`tests/test_task27b_calendar.py` içindeki bağımsız oracle, solverın `_windows` veya `_place` yordamlarını kullanmaz. Her uygun makine ve `[0,horizon)` içindeki tamsayı başlangıcını doğrudan sayar; çalışma/bakım kapsamını ve çakışmayı kendi koşullarıyla denetler. Exact optimum/çözümsüzlük C01, C04, C06–C08, C13–C16, C18 ve W03 küçük örneklerinde oracle ile eşleşti. W03’te çıkarılan M0 sonrasında oracle ve exact makespan `2`; heuristic `NO_SOLUTION_FOUND`, `PROVEN_INFEASIBLE` değil.

Aşağıda `T` = `tests/test_task27b_calendar.py`, `B` = `tests/test_task27b_export_web.py`. PASS yalnız ilgili testin ve kod yolunun doğruladığı dilim içindir. V2 dosya ayrıştırma ve tam takvim UI özellikleri PASS sayılmaz.

## C01–C21

| ID | Durum | Beklenen → gerçek / test |
| --- | --- | --- |
| C01 | PASS | `[3,5)` VALID; exact/heuristic ilk pencere: `T::test_independent_validator_boundaries`, `test_exact_matches_independent_oracle` |
| C02 | PASS | `[5,7)` VALID: `T::test_independent_validator_boundaries` |
| C03 | PASS | `[6,8)` INVALID, yalnız `CALENDAR_WINDOW_VIOLATION`: `T::test_independent_validator_boundaries` |
| C04 | PASS | `[2,4)` INVALID, yalnız `MAINTENANCE_OVERLAP`; bakım önceliği de sınandı: `T::test_independent_validator_boundaries` |
| C05 | PASS | `[5,7)` ve `[1,3)` VALID: `T::test_independent_validator_boundaries` |
| C06 | PASS | Yalnız M2 sığar; exact/oracle makespan `6`, heuristic geçerli: `T::test_exact_matches_independent_oracle` |
| C07 | PASS | Release `4` ile ilk yerleşim `[6,9)`: `T::test_exact_matches_independent_oracle` |
| C08 | PASS | Oracle sonuçsuz, exact `NO_FEASIBLE_SCHEDULE`, heuristic `HEURISTIC_NO_SCHEDULE`: `T::test_exact_matches_independent_oracle`, `test_http_error_codes_and_import_rejection` |
| C09 | PASS | Eşit/ters/negatif/bool/kesir/string/null pencere uçları açık ret; boş available geçerli: `T::test_c09_invalid_available_intervals` |
| C10 | PASS | Sırasız/çakışan çalışma veya bakım ve bakımın dışarı taşması açık ret: `T::test_c10_invalid_overlap_order_or_maintenance` |
| C11 | PASS | Takvimsiz kesirli süre ve mevcut fixture davranışı: `tests/test_scheduling.py`, tam regresyon |
| C12 | PASS | Sahte OPTIMAL bakım ihlali validator/compare ret; geçerli injected aday kanıt alamaz: `T::test_injected_false_exact_is_rejected_and_not_proof` |
| C13 | PASS | Bakım sonrası `[2,5)` exact/oracle eşleşir: `T::test_exact_matches_independent_oracle` |
| C14 | PASS | Ters dal elense de optimum makespan `7`: `T::test_exact_matches_independent_oracle` |
| C15 | PASS | Bitişik vardiyalar birleşmez; `[2,5)` VALID, `[1,4)` `CALENDAR_WINDOW_VIOLATION`: `T::test_c15_adjacent_shifts_do_not_merge` |
| C16 | PASS | Boş etkin pencere geçerli girdi, exact kanıtlı sonuçsuz: `T::test_exact_matches_independent_oracle` |
| C17 | PASS | Takvimli kesirli süre/release/due ret, takvimsiz kesirli girdi kabul: `T::test_c17_c19_calendar_rejects_fractional_or_unsafe_times`, eski fixture’lar |
| C18 | PASS | Ufuk dışı aday INVALID; exact/heuristic ayrı sonuçsuzluk: `T::test_c18_horizon_and_exact_makespan_integrity` |
| C19 | PASS | Girdi/aday zamanlarında `-1`, bool, NaN, Infinity, kesir, 2^53 sınır dışı ret; reported makespan tam eşitlik: `T::test_c19_all_calendar_time_fields_are_safe`, `test_c18_horizon_and_exact_makespan_integrity` |
| C20 | DEFERRED | Canonical JSON güvenli tamsayıyı reddeder (`T::test_bounds_and_safe_integer`); takvim UI ve CSV/XLSX v2 hücre yolu henüz yok, açık unsupported sınırı uygulanır |
| C21 | PASS | 128 available/maintenance ve toplam 2048 kabul, bir fazlası ret: `T::test_bounds_and_safe_integer`, `test_total_interval_limit` |

## W01–W04 ve I01–I10

| ID | Durum | Beklenen → gerçek / test |
| --- | --- | --- |
| W01 | PASS | Geçerli değişen plan `FEASIBLE`, `feasible=true`: `T::test_w03_heuristic_failure_is_not_proof`, `test_i01_i02_compare_scenario_and_model_http_round_trip` |
| W02 | PASS | Tam exact sonuçsuzluğu `PROVEN_INFEASIBLE`, heuristic sonucu `NO_SOLUTION_FOUND`: `T::test_w02_and_draft_calendar_requirement` |
| W03 | PASS | M0 çıkarma, M1/M2/horizon korunumu, oracle/exact `2`, heuristic kanıtsız: `T::test_w03_heuristic_failure_is_not_proof` |
| W04 | PASS | Uygun makine kalmayınca `proof=structural`, `PROVEN_INFEASIBLE`: `T::test_w04_machine_removal_is_structural_proof` |
| I01 | PASS | JSON/CLI/solve/decision compare ve scenario HTTP takvimi korur: `T::test_intake_and_api_round_trip`, `test_cli_and_xlsx_v2_explicit_rejection`, `test_i01_i02_compare_scenario_and_model_http_round_trip` |
| I02 | PASS | `/v1/model` strict true/false aynı canonical; bozuk aralık `INVALID`, canonical API `INVALID_PROBLEM`: `T::test_i01_i02_compare_scenario_and_model_http_round_trip` |
| I03 | DEFERRED | CSV/XLSX v2 içe alma/önizleme/onay yok; açık `UNSUPPORTED_CALENDAR_INPUT`: `T::test_http_error_codes_and_import_rejection`, `test_cli_and_xlsx_v2_explicit_rejection` |
| I04 | DEFERRED | Tam takvim editörü ve görsel takvim bandı yok; bu dilimde düzenlenebilir UI akışı sunulmuyor |
| I05 | PASS | “M1 bakımı 3–5” draft unsupported, çözüm hazır değil: `T::test_w02_and_draft_calendar_requirement` |
| I06 | PASS | `maintenance`, `machine_shifts`, `machine_availability`, `machine_calendar` canonical/non-strict intake içinde açık ret; ilgisiz bilinmeyen alanın eski non-strict davranışı korunur: `T::test_i06_calendar_intent_never_dropped`, `test_calendar_cannot_be_silently_dropped_by_other_family` |
| I07 | PASS | Task 23–26 ve Task 6 takvimsiz regresyonları: tam pytest paketi ve `tests/test_scheduling.py` |
| I08 | PASS | V1 iki CSV/iki XLSX sayfası geçerli; v2 dosya/başlık/sayfa eski yolda açık ret: `T::test_i08_v1_preserved_and_v2_rejected_on_old_import_path`, `test_cli_and_xlsx_v2_explicit_rejection`; `tests/test_production_import.py` |
| I09 | DEFERRED | V2 satır/hücre düzeyi aktarım doğrulaması yok; canonical eşdeğeri bozuk aralıklar reddediliyor |
| I10 | PASS (JSON) | Gerçek Chrome indirmesi baseline ve doğrulanmış What-If paketini ayrı taşır; `impact.outcome`, `feasible`, değişen problem, sonuç ve kanıt kaybolmaz; başarısız/geçersiz deneme ve yeni baseline temizler: `B::test_i10_download_switches_to_verified_scenario_and_resets`. CSV/XLSX sonuç ihracı sunulmuyor, v2 kısmı DEFERRED |

Kalan FAIL: **yok**. Kalan NOT_TESTED: **yok** (bu dilimdeki kabul vakaları için). DEFERRED: **C20’nin UI/v2 kısmı; I03, I04, I09 ve I10’un CSV/XLSX v2 ihracı**. Açık risk: adversarial 2048 aralıklı çok dallı yük için operasyonel performans ölçümü yok; mevcut yaprak, 1.000.000 pencere erişimi, HTTP timeout ve bellek sınırları geçerli.
