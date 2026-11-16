# Proje durumu

Bu dosyayı projede çalışan ajanlar günceller. Yalnızca gerçekten açık ve doğrulanmış maddeleri ekleyin. GitHub issue veya milestone olarak zaten takip edilen işleri burada tekrar etmeyin.

## Yapılacak

- [x] [P6/S3] CP-SAT ile Adaptive LNS (Matched) yöntemlerinin HTTP API üzerinden karşılaştırılması ve P6/S3-b bağımsız doğrulaması (docs/reports/P6_S3_CPSAT_ADAPTIVE_LNS_COMPARISON_REPORT.md, reports/p6_s3_cpsat_lns_comparison.json/.csv; TestClient ile gerçek 127.0.0.1 tek worker Uvicorn ölçümleri açıkça ayrıldı; TestClient bellek-içi mock olarak işaretlendi, gerçek ağ kanıtı sayılmadı; gerçek Uvicorn 24 koşu ile doğrulandı; HTTP gecikmesi, çözücü süresi ve RLIMIT_AS 512 MiB bellek telemetrisi NOT_MEASURED kaynakları ayrı belirtildi; 12/12 test PASS; Issue #66 ve #166 OPEN)
- [x] [P6/S2] Adaptive LNS (Matched) HTTP API ve Web UI entegrasyonu (docs/reports/P6_S2_ADAPTIVE_LNS_INTEGRATION_REPORT.md; yalnızca constrained_resource_allocation n>4 desteklenir; parallel_machine_scheduling ve n<=4 için fail-closed 422 UNSUPPORTED_CAPABILITY ve Web UI teknik/P2-A/JSON akışlarında devre dışı bırakma; CP-SAT varsayılan motor; QAOA pilot dışı NO_GO; anti-elevation güvencesi; 15 yeni deterministik test, 124 regresyon testi PASS; Issue #66 ve #166 OPEN)
- [x] [P6/S1] Kontrollü yerel pilot hazırlık denetimi ve P6/S1-b bağımsız doğrulaması (docs/reports/P6_S1_PILOT_READINESS_AUDIT_REPORT.md; kontrollü yerel pilot READY, üretim dağıtımı NO_GO; CP-SAT birincil GO — P5/S5-a gerçek ortalama 3.86s, Adaptive LNS alternatif PARTIAL, CPU QAOA pilot dışı PASS; 233 passed test; Issue #66 ve #166 OPEN)
- [ ] [M3/WP7] A1 Kapsamlı Nihai Güvenlik Mimarisi Karar Paketi ve Bulgular Değerlendirmesi (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`; A1 statüsü `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`; bağımsız dış denetçi ve insan operatör onayı bekleniyor; A2–A5 yetkisiz; M3/NORM-06 BLOCKED; 35 negatif/OS test NOT_RUN)
- [x] [P4/R3] Tek operatör kontrollü pilot UAT rehberi ve kabul kanıtları (Issue #97; **teslimat durumu:** rehber/kanıt PR'ı merge edildi; **GitHub Issue #97 durumu: OPEN** — teslimat tamamlandı olarak işaretlenmiştir, issue kapatılması ayrı insan işlemidir; insan UAT sonuçları ve kabul kararı Issue #66 yorumu 6849523822'de)
- [x] [P4/R1] Issue #25 128 MiB/504 kök nedeni, lazy qiskit düzeltmesi ve gerçek HTTP disconnect kanıtı (Issue #94; [Pull Request #95](https://github.com/itopall/QIT/pull/95) — MERGED via Commit `d32ea9520240f83f0d42c64c174acd7afc0c790a`)
- [x] [P4/S4] Operatör Gantt/What-If iş akışı, kullanılabilirlik ve kontrollü pilot kabul paketi (Issue #92; [Pull Request #93](https://github.com/itopall/QIT/pull/93) — MERGED via Commit `6919d5bc43b31099ae8c85a4d8ad414805781c76`)
- [x] [P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları (Issue #90; [Pull Request #91](https://github.com/itopall/QIT/pull/91) — MERGED via Commit `15b30fcb2b429e767d84dd3eeb54bc8c260712fc`)
- [x] [P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları (Issue #88; [Pull Request #89](https://github.com/itopall/QIT/pull/89) — MERGED via Commit `091a96c45c970ed583ad7be6a9013732d72e8da8`)
- [x] [P4/S1] Gerçekçi sentetik üretim senaryoları, deterministik kabul testleri ve operatör UAT hazırlığı (Issue #86; [Pull Request #87](https://github.com/itopall/QIT/pull/87) — MERGED via Commit `d02b0753a903f73bcb429aa98c898937a12c00bc`)
- [x] [P4/S0] P3 kapanış denetimi, kanonik senkronizasyon ve P4 yol haritası (Issue #84; [Pull Request #85](https://github.com/itopall/QIT/pull/85) — MERGED via Commit `9bafdd4cc00b89673563f97664d162e43df3812b`)
- [x] [P3/S5] Etkileşimli üretim Gantt çizelgesi ve What-If senaryo karşılaştırma paneli (Issue #82; [Pull Request #83](https://github.com/itopall/QIT/pull/83) — MERGED via Commit `9948a6594380afdccf7fdee0c69c8456d350e108`)
- [x] [P3/S4] Sıralamaya bağlı makine hazırlık ve ürün değişim süreleri (Issue #80; [Pull Request #81](https://github.com/itopall/QIT/pull/81) — MERGED via Commit `0de1ab93ef9163d7f51eab79b96fd5578695411c`)
- [x] [P3/S3] Çok operasyonlu üretim çizelgeleme — birleşik mimari analiz ve uygulama (Issue #78; [Pull Request #79](https://github.com/itopall/QIT/pull/79) — MERGED via Commit `a4a63e4630bce629f15dfae3f351d53d44cfb616`)
- [x] [DOCS/REF] QIT Kalıcı Teknik Referans Sistemi ve Çoklu Ajan Doğrulama Kılavuzu (Issue #76; [Pull Request #77](https://github.com/itopall/QIT/pull/77) — MERGED via Commit `b8ad4ab987f9f90c06e96c388ecec50db3f41d4c`)
- [x] [P3/S2] Üretim çizelgelemede teslim tarihi, gecikme cezası ve ağırlıklı amaç fonksiyonu (Issue #74; [Pull Request #75](https://github.com/itopall/QIT/pull/75) — MERGED via Commit `e8f26736d9274971baa5551c2eb1c0b50d5d6e64`)
- [x] [P3/S1] Paralel makine çizelgeleme için OR-Tools CP-SAT çözücü motoru (Issue #72; [Pull Request #73](https://github.com/itopall/QIT/pull/73) — MERGED via Commit `023bc52284e4febf7592316b9c25372cf76b32c7`)
- [ ] [M3/G-M3-4A] H4.2 Karar Kılavuzu ve Normatif Önerilerin İnsan Operatör Onayı (D4 telemetri kuralı, karar matrisi ve tolerans önerileri — PROPOSED / AWAITING_HUMAN_APPROVAL; Issue #32, #33)
- [x] [M3] PR #31 sonrası kanonik proje durumu ve handoff belgelerinin eşitlenmesi — MERGED via PR #35 (Commit `a519fefb138fc8d06aec787895492ac027aa853b`; Issue #34, Issue #36 kapatıldı)
- [x] [P2-B/S3] Çizelgeleme Yoluna P2-A Seviyesinde Operasyonel Dışa Aktarım (Paralel makine çizelgeleme çözümlerinin formül korumalı operasyonel CSV ve Gantt kullanım tablosu olarak indirilebilmesi) — MERGED via PR #27 (Commit `0e3f655453e75d33224401931c74fbc63f123d92`; Issue #26 kapatıldı)
- [ ] [P2-B/HANDOFF] Kanonik durum belgelerini PR #27 merge kaydıyla senkronize et (Issue #67)

## Eksik

- [x] [Kusur] 128 MiB HTTP çözücü sınırında 504 timeout kusuru (Issue #25 CLOSED — PR #95; artık OpenBLAS riski Issue #96'da OPEN olarak izleniyor)
- [x] [Pilot Hazırlığı] Kontrollü yerel pilot READY (insan kabul kararı: Issue #66 yorumu 6849523822, 13 Kasım 2026; Issue #66 OPEN; UAT-17 geçmiş rollback kanıt istisnası; UAT-07 HUMAN_PASS/OPERATOR_REPORTED; 1435 passed / 1 skipped / 0 failed) — yalnızca localhost/tek worker/512 MiB; **üretim hazırlığı onaylanmadı**

## Yol haritası

- [ ] P5 Hibrit Karşılaştırma Hattı: P5/S1–S4-g tamamlandı ve merge edildi (PR #177–#183); P5/S4-h düzeltilmiş ana deney (PR #184) yürütüldü; P5/S4-i bağımsız bilimsel denetimi (PR #185) tamamlandı; P5/S4-j muhafazakâr süre durdurma mekanizması geliştirildi (PR #186); P5/S4-k bağımsız süre koruması denetimi tamamlandı (PR #187); P5/S4-l süre koruması düzeltmeleri tamamlandı (PR #188); P5/S4-m bağımsız son denetimi tamamlandı (PR #189); P5/S5-a tek kanonik bilimsel karar ve yöntem seçimi raporu ve P5/S5-b son bilimsel düzeltmesi tamamlandı (`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`, `reports/p5_s5a_decision_report.json`; CP-SAT üretim için çözücü seçimi GO — genel üretim dağıtım onayı değildir, Adaptive LNS büyük ölçek/fallback için CONDITIONAL_GO, CPU statevector QAOA üretim/pilot için NO_GO / kontrollü yerel Ar-Ge için CONDITIONAL_GO; 16-qubit ilk adım aşımı riski nedeniyle WARN-01 PARTIALLY_RESOLVED; 6/6 test PASS; PR #190 incelemesinde, tabanı main olarak güncellendi; Issue #166 açık; Issue #66 açık).
- [ ] P4 Yol Haritası: Üretim Çizelgeleme Kapsamlı Doğrulama ve Pilot Olgunlaştırma (P4/S0–S4; Issue #84, Issue #86)
- [ ] Solver MVP Pilot Dağıtım Hazırlığı ve Saha Denetimi (P2-B — S1, S2, S3 tamamlandı ve merge edildi; kontrollü yerel pilot READY; üretim hazırlığı onaylanmadı / Issue #66 OPEN)
- [ ] M3 İleri Araştırma Hattı: Kurumsal Güvenlik Denetimi ve G-M3-4B Karar Kapısı (M3)
