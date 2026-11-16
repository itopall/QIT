# [P6/S5/S2] 108 Koşuluk Karşılaştırma Altyapısı ve Deterministik Test Raporu

**Görev:** P6/S5/S2 — CP-SAT ve Adaptive LNS (Matched) 108 Koşuluk Karşılaştırma Kod Altyapısı ve Deterministik Regresyon Test Paketi  
**Tarih:** 2026-11-16  
**Durum:** `INFRASTRUCTURE_READY` / `EXPERIMENT_NOT_RUN` / `AWAITING_HUMAN_APPROVAL`  
**Referanslar:** GitHub Issue #197, Issue #195, PR #196, PR #194, Issue #66, Issue #166  

---

## 1. Yönetici Özeti ve Bilimsel Kısıtlar

Bu çalışma, GitHub Issue #197 kapsamında CP-SAT ve Adaptive LNS (Matched) algoritmalarının 108 koşuluk karşılaştırması için **yalnızca kod altyapısını** ve **deterministik regresyon testlerini** kurar.

> [!IMPORTANT] Kesin Deney Yasağına Uyum Beyanı
> Bu aşamada **108 koşuluk gerçek deney, gerçek HTTP benchmark'ı veya yeni performans ölçümü KESİNLİKLE ÇALIŞTIRILMAMIŞTIR**. Çözücü deneyleri `AWAITING_HUMAN_APPROVAL / BLOCKED` statüsünde tutulmaktadır. Testler gerçek çözücüleri tetiklemez; tamamen sentetik veriler ve deterministik mock mekanizmaları kullanır.

### Bilimsel Sınırlar ve Güvenlik Beyanı
- **Varsayılan Çözücü:** `CP-SAT` varsayılan motor (`cp_sat`) olmaya devam eder; `Adaptive LNS (Matched)` sezgisel bir çözücüdür ve küresel optimum iddiası taşımaz.
- **Anti-Elevation Güvencesi:** Adaptive LNS çözümleri bağımsız validatör tarafından onaylansa dahi asla `PROVEN_OPTIMAL` yapılamaz (`proof_status: NONE`). Altyapı ve testler bu kuralı katı olarak denetler.
- **Kuantum ve Üretim Durumu:** QAOA pilot kapsamı dışındadır (`NO_GO`); genel üretim dağıtımı onaylanmamıştır (`NO_GO`). M3/WP7 A1 kapıları ve dondurulmuş M3 kayıtları değişmez.
- **Korunan Kayıtlar:** Üretim API'sine, çözücü çekirdeğine, P6/S4 deneylerine, P6/S5/S1 altın artefaktlarına, H4.2 protokolüne ve `experiments/m3` dondurulmuş verilerine dokunulmamıştır.

---

## 2. İki Eksenli Deney Matrisi Mimarisi (108 Koşu)

Deney matrisi, problem parametreleri ile çözücü dahili rassallığını iki bağımsız eksende ayrıştırır:

```
                           [P6/S5/S2 108 Koşuluk Matris]
                                         │
        ┌────────────────────────────────┴────────────────────────────────┐
        ▼                                                                 ▼
[Eksen 1: Problem Örneği (S_instance)]                    [Eksen 2: Çözücü Arama Tohumu (S_solver)]
• 3 Ölçek: n = 20, 40, 60                                • 2 Tohum: S_solver in {42, 52}
• 3 Profil: balanced, tight_constrained,                 • 2 Çözücü: CP-SAT, Adaptive LNS (Matched)
  heterogeneous_bottleneck                               • Problem başına 2 x 2 = 4 koşu
• 3 Tohum: S_instance in {101, 102, 103}                 • Eşleşen problem (aynı SHA-256) çözülür
• Toplam: 3 x 3 x 3 = 27 Tekil Problem Örneği             • Toplam: 27 x 4 = 108 Planlanan Koşu
```

### Matris Boyutları
1. **Ölçekler ($n$):** `n=20`, `n=40`, `n=60` (3 seviye).
2. **Zorluk Profilleri:**
   - `balanced`: Bol kapasite (~%140 $n$), tam uygunluk (tüm kaynaklar + DROP), serbest arama alanı.
   - `tight_constrained`: Tam kapasite darboğazı ($\sum c = n$), iş başına 2 uygun kaynak + DROP, yüksek DROP maliyeti (500.0).
   - `heterogeneous_bottleneck` (**YENİ**): $R_1$ katı kapasite darboğazı ve düşük maliyetli talep odağı, diğer kaynaklar heterojen artan kapasite ve yüksek maliyet.
3. **Problem Tohumları ($S_{\text{instance}}$):** `101`, `102`, `103` (3 bağımsız tohum).
4. **Çözücü Arama Tohumları ($S_{\text{solver}}$):** `42`, `52` (2 tohum).
5. **Çözücüler:** `CP-SAT` (`cp_sat`), `Adaptive LNS (Matched)` (`adaptive_lns_matched`) (2 çözücü).
6. **Toplam:** $3 \times 3 \times 3 \times 2 \times 2 = 108$ birincil koşu.

---

## 3. Yeni `heterogeneous_bottleneck` Zorluk Profili

Yeni profil, gerçekçi endüstriyel üretimdeki darboğaz makinelerini modeller:

1. **Katı Darboğaz Kaynağı ($R_1$):**
   - $R_1$ kapasitesi en düşüktür: $c_{R1} = \max(1, \lfloor (n / M) / 2 \rfloor)$.
   - $R_1$ maliyeti tüm kaynaklar arasında en düşüktür: $5.0 \le \text{cost}(t, R_1) \le 20.0$.
   - Tüm işler $R_1$'e uygundur; bu durum tüm işlerin $R_1$'e yönelmesine ve şiddetli kapasite çatışmasına yol açar.
2. **Heterojen İkincil Kaynaklar ($R_2 \dots R_M$):**
   - İkincil kaynakların kapasiteleri kesinlikle $R_1$'den büyüktür ve heterojen olarak artar ($c_{R1} < c_{R2} \le \dots \le c_{RM}$).
   - Her iş rastgele seçilen 1–2 ikincil kaynağa uygundur.
   - İkincil kaynak maliyetleri daha yüksektir ($30.0 \le \text{cost}(t, R_{\text{sec}}) \le 80.0$).
3. **DROP Cezası:**
   - DROP seçeneği her iş için açıktır, cezası 450.0'dir.
4. **Toplam Kapasite:**
   - Toplam kapasite $n + \max(1, \lfloor n / 10 \rfloor)$ seviyesindedir (~%105-%110 $n$).
5. **Model Doğrulaması:**
   - Üretilen tüm örnekler `validate_resource_allocation_problem` katı denetleyicisinden %100 geçer.

---

## 4. 27 Tekil Problem Örneğinin Kanonik SHA-256 Provenansı

Aşağıdaki 27 tekil problem örneği `qit_solver.p6_s5_generator.compute_problem_sha256` kanonik fonksiyonu tarafından üretilmiştir:

| Problem ID | Ölçek ($n$) | Profil | Tohum ($S_{\text{instance}}$) | Kanonik SHA-256 Özeti | Durum |
|---|---|---|---|---|---|
| `cra_n20_balanced_inst101` | 20 | balanced | 101 | `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` | Altın Değer (P6/S5/S1 ile özdeş) |
| `cra_n20_balanced_inst102` | 20 | balanced | 102 | `14b17b6c42999e3f5b2a42f4ab20e2d351654e92c31712829cca2ed5ae3b3f02` | Altın Değer (P6/S5/S1 ile özdeş) |
| `cra_n20_balanced_inst103` | 20 | balanced | 103 | `1cb4bf59270883dbd01be9ff9142ec36dfcfbb80c355f324838ce44bf00bf8a7` | Yeni |
| `cra_n20_tight_constrained_inst101` | 20 | tight | 101 | `d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744` | Altın Değer (P6/S5/S1 ile özdeş) |
| `cra_n20_tight_constrained_inst102` | 20 | tight | 102 | `698dd0018843dff1673e2baef85749b9c39fc5c761324b99ecfaaf8fad997fd9` | Altın Değer (P6/S5/S1 ile özdeş) |
| `cra_n20_tight_constrained_inst103` | 20 | tight | 103 | `d2479889a5fa29707fb90518fa1d59aa3cf6c7c4583cf9ea979bf3b118cebf62` | Yeni |
| `cra_n20_heterogeneous_bottleneck_inst101` | 20 | bottleneck | 101 | `3cbef5aa2d001ae4f3f00994f7961b17d057a6e1dc201d120fbba8d7c2f6d0f6` | Yeni |
| `cra_n20_heterogeneous_bottleneck_inst102` | 20 | bottleneck | 102 | `cf597fae69e46953ccb46be1a0709bf2639a067160395c4793f0b2f1e29d7df9` | Yeni |
| `cra_n20_heterogeneous_bottleneck_inst103` | 20 | bottleneck | 103 | `0370425c2826cf94a7375dd578659d57a3d90610f6e5227d8db191d4d3dbe24b` | Yeni |
| `cra_n40_balanced_inst101` | 40 | balanced | 101 | `1e7bc138fa853a8a30e84b711e64dd0801869e5d4811a2f913d96e95c1c4fce4` | Yeni |
| `cra_n40_balanced_inst102` | 40 | balanced | 102 | `ca72f33492a7c42b260e34fc420ce26d0e3ec8b2c40c75bf691d57bb7cf20a23` | Yeni |
| `cra_n40_balanced_inst103` | 40 | balanced | 103 | `51c92f5553a877ed5b0d0cba7df68dcfbfcfd4f552f4c730e6a8d672aa063079` | Yeni |
| `cra_n40_tight_constrained_inst101` | 40 | tight | 101 | `7a93d4daa253d87e07b8a74e760c6d9d4370eb06b7204fefd276b9759d567c9c` | Yeni |
| `cra_n40_tight_constrained_inst102` | 40 | tight | 102 | `44d6e60ebeae650036329432fcfb6ff27a7c0d16be94ee8873087fdbb1ccb2b4` | Yeni |
| `cra_n40_tight_constrained_inst103` | 40 | tight | 103 | `1994c8da8cb3030ca04fcfa2e2a229a435889ff2ef6b10e53a29910d6349942a` | Yeni |
| `cra_n40_heterogeneous_bottleneck_inst101` | 40 | bottleneck | 101 | `01ec8f71aa5a3bca422c5950e30d1d29323d6a4c28f09d8495a97573d489b023` | Yeni |
| `cra_n40_heterogeneous_bottleneck_inst102` | 40 | bottleneck | 102 | `e971d6aa57a268b813b194d210aee7ca66847c2eecbf3c1ee5cf013149ca7179` | Yeni |
| `cra_n40_heterogeneous_bottleneck_inst103` | 40 | bottleneck | 103 | `6451e5e8e81e3a6aee4f686976f6277977eb24bf71a39626388439df2c2c0ec2` | Yeni |
| `cra_n60_balanced_inst101` | 60 | balanced | 101 | `ec799de289135a00ebf64928e185ae143c75fe1a8a29b48c68c2dfa9e612cb7e` | Yeni |
| `cra_n60_balanced_inst102` | 60 | balanced | 102 | `d60ab31ae5d094eaec79710f6362507851ae7ba447192feaa60c7e00885e49c7` | Yeni |
| `cra_n60_balanced_inst103` | 60 | balanced | 103 | `4318bc7399fbf7ca5ba9a7a92da6f88dff7ec2d81577fe32b002c918ef1ff53e` | Yeni |
| `cra_n60_tight_constrained_inst101` | 60 | tight | 101 | `95ee19eb8f924b525d808e00c3da22337d1cf645fe1526487e6fa1e434856f64` | Yeni |
| `cra_n60_tight_constrained_inst102` | 60 | tight | 102 | `1ce8b4440d8c790fe7f20224d4554dc9b6920150ae256aa688e5904d9b626ce0` | Yeni |
| `cra_n60_tight_constrained_inst103` | 60 | tight | 103 | `621fd9f493747ff56d0298a0cbe43576402eaec0c5ffcf16264d85ea150c0c20` | Yeni |
| `cra_n60_heterogeneous_bottleneck_inst101` | 60 | bottleneck | 101 | `89db48348ee121eb75e4ef73b53f669e20eb5ec68d18cc25ca4bc028eb51f33f` | Yeni |
| `cra_n60_heterogeneous_bottleneck_inst102` | 60 | bottleneck | 102 | `18ce1c9e8dfbbfae85906dd24b896b0ca8c56e30093660fa868f0b6eec7b52fb` | Yeni |
| `cra_n60_heterogeneous_bottleneck_inst103` | 60 | bottleneck | 103 | `c0a349d4fef65c2b53c15ff9ea4fbba2120fb14299b8288fb9e0e5a9ee08316c` | Yeni |

> [!NOTE] P6/S5/S1 Altın Değer Korunumu
> P6/S5/S1 kapsamındaki 4 temel örneğin (`cra_n20_balanced_inst101/102` ve `cra_n20_tight_constrained_inst101/102`) kanonik özetleri, yeni profil eklemesinden sonra **bit düzeyinde özdeş** kalmıştır (`tests/test_p6_s5_s2_comparison_infra.py::test_p6_s5_s1_golden_hashes_strictly_preserved`).

---

## 5. Güvenlik Kapısı, Kanıt İzolasyonu ve Yetkilendirme Mekanizması

`scripts/run_p6_s5_cpsat_lns_108.py` yürütücüsü ve doğrulama kapısı aşağıdaki katı güvenlik kontrollerini içerir:

1. **Açık İnsan Onayı Kilidi:**
   - Script doğrudan veya `mock=False` ile çağrıldığında, `--authorize-run` parametresi verilmemişse `ExperimentAuthorizationError` fırlatır ve kod 2 ile sonlanır.
   - Ajanlar insan onayı olmadan deneyi başlatamaz.
2. **Kuru Çalışma Modu (`--dry-run`):**
   - Hiçbir çözücü çalıştırmadan 108 matris planını ve 27 örneğin SHA-256 özetlerini doğrular ve listeler.
3. **Sentetik Mock Modu ve Kanıt İzolasyonu (S2-01 Güvencesi):**
   - Mock sonuçları varsayılan olarak ayrı dizine (`reports/mock/`) ve belirgin adlar altında (`p6_s5_s2_108_benchmark_mock.{json,csv,md}`) kaydedilir.
   - Tüm JSON/CSV/MD kayıtları açıkça `SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE` sınıfına bağlanır.
   - `save_108_reports` fonksiyonu, hedef dizinde gerçek kanonik deney dosyaları (`p6_s5_s2_108_benchmark.{json,csv,md}`) mevcutsa mock verilerinin bu dosyaları ezmesini fail-closed `ValueError` ile engeller.
4. **108 Matris Bütünlük ve Yürütme Kapısı (S2-02 Güvencesi):**
   - `validate_108_matrix_integrity` kapısı iki kademeli denetim yürütür:
     * **İskelet Bütünlüğü (`structural_valid`):** 108 tekil (ölçek, profil, problem tohumu, çözücü tohumu, çözücü) kombinasyonunun eksiksizliği, hiçbir kombinasyonun çiftlenmemesi veya eksik kalmaması, her koşudaki `instance_sha256` ile metadata'daki SHA'nın ve kanonik problem özetinin tam eşitliği, Adaptive LNS anti-elevation kontrolü.
     * **Yürütme Başarısı (`execution_valid`):** Tüm 108 koşunun `status_code == 200`, `validation_status == "VALID"`, `is_feasible == True`, `timed_out == False` olması.
     * Hata enjeksiyonları (500, timeout) açıkça `FAIL/NOT_RUN` olarak sınıflandırılır ve başarılı kanıt muamelesi görmez; kapı `valid: False` ve `status: "FAIL"` üretir.

---

## 6. Otomatik Test Paketi ve Regresyon Kanıtları

Yapılan değişiklikler hedefli deterministik mutasyon testleri ve regresyon paketleriyle tam olarak doğrulanmıştır:

### A. Yeni P6/S5/S2 Altyapı ve İnceleme Test Paketi (`tests/test_p6_s5_s2_comparison_infra.py`):
**25 passed (25/25 PASS)**
- `test_108_matrix_dimensions_and_completeness`: 108 koşu, 3 ölçek, 3 profil, 3 tohum, 2 çözücü tohumu, 2 çözücü (PASS).
- `test_27_unique_problem_instances_generated`: 27 tekil problem_id ve 27 tekil SHA-256 (PASS).
- `test_heterogeneous_bottleneck_determinism`: Yeni profilde aynı tohumda deterministik SHA-256 (PASS).
- `test_heterogeneous_bottleneck_diversity`: Farklı tohumlarda farklı problem ve SHA-256 (PASS).
- `test_heterogeneous_bottleneck_structural_properties`: R1 katı darboğaz, heterojen kapasiteler, model doğrulaması (PASS).
- `test_p6_s5_s1_golden_hashes_strictly_preserved`: P6/S5/S1 4 altın özetinin korunumu (PASS).
- `test_two_axis_separation_problem_independent_of_solver_seed`: İki eksenin tam bağımsızlığı (PASS).
- `test_matched_instance_shared_sha_for_both_solvers`: Her iki çözücünün aynı örneği görmesi (PASS).
- `test_generator_unknown_profile_raises_value_error`: Bilinmeyen profilde ValueError (PASS).
- `test_generator_invalid_task_count_raises_value_error`: Geçersiz boyutta ValueError (PASS).
- `test_generator_invalid_seed_raises_value_error`: Geçersiz tohumda ValueError (PASS).
- `test_experiment_safety_guard_blocks_unauthorized_execution`: İnsan onayı olmadan çalıştırmanın engellenmesi (PASS).
- `test_cli_dry_run_flag_exits_cleanly`: `--dry-run` başarılı çıkış (PASS).
- `test_cli_blocks_execution_without_flags`: Bayraksız çalıştırmanın kod 2 ile engellenmesi (PASS).
- `test_mock_run_108_benchmark_all_records_valid`: 108 koşu mock yürütmesi, rapor kaydı ve kanıt sınıfı kontrolü (PASS).
- `test_anti_elevation_violation_caught_by_integrity_gate`: LNS PROVEN_OPTIMAL ihlalinin yakalanması (PASS).
- `test_mock_failure_injection_handling`: Sentetik timeout/500 hatanın FAIL/NOT_RUN sınıflandırılması ve kapı reddi (PASS).
- `test_integrity_gate_rejects_duplicate_combination_mutation`: Tekrarlanan solver/solver_seed mutasyonunun reddi [S2-02] (PASS).
- `test_integrity_gate_rejects_missing_combination_mutation`: Eksik/geçersiz kombinasyon mutasyonunun reddi [S2-02] (PASS).
- `test_integrity_gate_rejects_record_sha_mismatch_mutation`: Koşu SHA uyumsuzluk mutasyonunun reddi [S2-02] (PASS).
- `test_integrity_gate_rejects_metadata_sha_tampering_mutation`: Metadata SHA tahrifat mutasyonunun reddi [S2-02] (PASS).
- `test_save_108_reports_protects_canonical_real_evidence_files`: Gerçek kanıt dosyalarının mock ile ezilmesinin engellenmesi [S2-01] (PASS).
- `test_cli_mock_uses_mock_dir_and_mock_filenames`: CLI mock çalıştırmasının `*_mock.*` dosyaları üretmesi [S2-01] (PASS).
- `test_all_mock_records_have_synthetic_mock_evidence_class`: 108 mock kaydının tamamında kanıt sınıfı [S2-01] (PASS).
- `test_save_108_reports_real_run_names_preserved`: Gerçek deney kayıtlarının kanonik adlarla korunması (PASS).

### B. Birleşik P6 Regresyon Paketi:
- `tests/test_p6_s5_generator_smoke.py`: **27/27 PASS**
- `tests/test_p6_s5_s2_comparison_infra.py`: **25/25 PASS**
- **Tüm P6 Testleri (S1–S5):** **111 passed (111/111 PASS)**

---

## 7. Kalan Riskler ve Bir Sonraki Adım

1. **Deney İzni:** 108 koşuluk düşük bütçeli deneyin yürütülmesi için insanın **ayrı ve açık deney çalıştırma onayı** beklenmektedir.
2. **Uvicorn / Ağ Riski:** Gerçek deney onaylandığında, 108 koşuluk Uvicorn HTTP çalıştırması sırasında soket bağlantı hataları veya 504 zaman aşımları oluşabilir; altyapıdaki fail-closed hata yakalama mekanizması bunu izole eder.
3. **CI Durumu:** GitHub Actions entegrasyonu ve commit-status API erişimi (403 nedeniyle) bağımsız CI çalıştırmasını engelleyebilir; test sonuçları yerel deterministik test kanıtı (`AGENT_REPORTED`) olarak sunulmaktadır.
4. **Sonraki Adım:** İnsan operatör bu PR'ı inceler. İnsan operatör PR'ı merge ettikten ve deney onayı verdikten sonra 108 koşuluk deney kontrollü olarak başlatılabilir. **Ajan PR'ı merge etmez; deney başlatmaz.**
