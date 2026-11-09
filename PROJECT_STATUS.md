# Proje durumu

Bu dosyayı projede çalışan ajanlar günceller. Yalnızca gerçekten açık ve doğrulanmış maddeleri ekleyin. GitHub issue veya milestone olarak zaten takip edilen işleri burada tekrar etmeyin.

## Yapılacak

- [ ] [M3/WP7][A1] 12 açık riskin sınıflandırılması ve sentetik kapanış planı (Issue #133; `docs/m3/WP7_A1_RISK_DISPOSITION_PLAN.md`; Taslak PR; 12 risk sınıflandırıldı, kod değiştirilmedi, testler `NOT_RUN`, A1 statüsü `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`, A2–A5 yetkisiz)
- [ ] [M3/WP7] PR #126 / #128 / #130 Bağımsız Denetim ve Audit Hazırlığı (Issue #131; `docs/m3/WP7_A1_INDEPENDENT_AUDIT_READINESS_REPORT.md`; Taslak PR; A1 PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL, dış denetim NOT_PERFORMED, F-006 OPEN/BLOCKED, F-007 REWORK, 35 OS NOT_RUN, A2–A5 NOT_AUTHORIZED, NORM-06/recovery BLOCKED, DEC-0025 UNVERIFIED; bağımsız denetçi ve insan operatör onayı bekleniyor)
- [ ] [M3/WP7] A1 Kapsamlı Nihai Güvenlik Mimarisi Karar Paketi ve Bulgular Değerlendirmesi (`docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md`; A1 statüsü `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL`; bağımsız dış denetçi ve insan operatör onayı bekleniyor; A2–A5 yetkisiz; M3/NORM-06 BLOCKED; 35 negatif/OS test NOT_RUN)
- [ ] [P4/R3] Tek operatör kontrollü pilot UAT rehberi ve kabul kanıtları (Issue #97; Taslak PR; insan UAT `NOT_RUN`; merge edilmedi; ChatGPT incelemesi ve insan UAT bekleniyor)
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
- [ ] [Pilot Hazırlığı] Solver MVP pilot hazırlığı koşullu (CONDITIONAL; Issue #66) — G1–G10 kapıları PASS, G3b INTEGRATION_PASS (mock worker süreç ağacı), G11 (İnsan Operatör UAT) NOT_RUN — tek operatör rehberi: `docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`; yalnızca localhost/tek worker/512 MiB limitlerinde kontrollü dağıtıma uygun; tam üretim/canlı dağıtıma hazır değil

## Yol haritası

- [ ] P4 Yol Haritası: Üretim Çizelgeleme Kapsamlı Doğrulama ve Pilot Olgunlaştırma (P4/S0–S4; Issue #84, Issue #86)
- [ ] Solver MVP Pilot Dağıtım Hazırlığı ve Saha Denetimi (P2-B — S1, S2, S3 tamamlandı ve merge edildi; pilot hazırlığı koşullu / Issue #66)
- [ ] M3 İleri Araştırma Hattı: Kurumsal Güvenlik Denetimi ve G-M3-4B Karar Kapısı (M3)
