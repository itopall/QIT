# [P6/S5/S1] İki Eksenli Problem Üreteci ve 8 Koşuluk Başlangıç Doğrulama Raporu

**Görev:** P6/S5/S1 — CP-SAT ve Adaptive LNS (Matched) İki Eksenli Problem Üreteci Geliştirme ve Başlangıç Doğrulaması (Smoke)  
**Tarih:** 2026-11-16  
**Durum:** `PASS_EVIDENCED` / `AWAITING_HUMAN_APPROVAL`  
**Referanslar:** GitHub Issue #195, PR #194, Issue #66, Issue #166  

---

## 1. Yönetici Özeti ve Bilimsel Sınırlar

Bu çalışma, P6/S4 deneylerindeki tekil tohumlama sınırını (problem parametrelerinin tohumdan bağımsız kalması) aşmak üzere tasarlanan **iki eksenli deterministik problem üreteci** (`qit_solver/p6_s5_generator.py`) uygulamasını ve **8 koşuluk başlangıç doğrulamasını** (smoke test) sunar.

### Bilimsel Sınırlar ve Güvenlik Beyanı
- **Varsayılan Çözücü:** `CP-SAT` varsayılan motor (`cp_sat`) olmaya devam eder; `Adaptive LNS (Matched)` sezgisel bir çözücüdür ve küresel optimum garantisi vermez.
- **Anti-Elevation Güvencesi:** Adaptive LNS çözümleri bağımsız validatör tarafından onaylansa dahi asla `PROVEN_OPTIMAL` yapılamaz (`proof_status: NONE`).
- **Kuantum ve Üretim Durumu:** QAOA pilot kapsamı dışındadır (`NO_GO`); kuantum veya istatistiksel üstünlük iddiası yoktur; genel üretim dağıtımı onaylanmamıştır (`NO_GO`).
- **Korunan Kayıtlar:** Üretim API'sine, çözücü çekirdeğine, P6/S4 deneylerine, H4.2 protokolüne ve `experiments/m3` dondurulmuş verilerine dokunulmamıştır.

---

## 2. İki Eksenli Tohumlama Mimarisi

```
                      [P6/S5 İki Eksenli Karşılaştırma]
                                     │
       ┌─────────────────────────────┴─────────────────────────────┐
       ▼                                                           ▼
[Eksen 1: Problem Instance Seed]                    [Eksen 2: Solver Random Seed]
• S_instance in {101, 102}                          • S_solver = 42
• Maliyet matrisi, kapasiteler ve kısıtlar          • CP-SAT random_seed / LNS seed
• Matched Instance: Her problem SHA-256 ile dondurulur • İki algoritma eşleşen tohumu alır
```

1. **Eksen 1 (Problem Örneği Tohumu - $S_{\text{instance}}$):**
   - $S_{\text{instance}} \in \{101, 102\}$ değerleri, problem matrislerini (maliyetler, kaynak uygunlukları) deterministik olarak varyasyona uğratır.
   - Aynı $S_{\text{instance}}$ değeri bit düzeyinde aynı problem sözlüğünü ve aynı kanonik SHA-256 özetini üretir (**Determinizm**).
   - Farklı $S_{\text{instance}}$ değerleri gerçekten farklı problem örnekleri oluşturur (**Çeşitlilik**).
2. **Eksen 2 (Çözücü Arama Tohumu - $S_{\text{solver}}$):**
   - $S_{\text{solver}} = 42$ değeri çözücülerin dahili arama sırasını yönetir.
   - Eşleşen örnek (Matched Instance) kuralı uyarınca her problem örneği tekil olarak üretilir; hem CP-SAT hem de Adaptive LNS birebir aynı girdiyi ve aynı çözücü tohumunu alır.

---

## 3. Üretilen Problem Örnekleri (Matched Instances)

| Problem ID | Zorluk Profili | $S_{\text{instance}}$ | Kanonik SHA-256 Özeti | Özellikler |
|---|---|---|---|---|
| `cra_n20_balanced_inst101` | balanced | 101 | `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` | 20 iş, 4 kaynak, toplam kapasite 32 (>1.4*n), tam uygunluk, DROP=250.0 |
| `cra_n20_balanced_inst102` | balanced | 102 | `14b17b6c42999e3f5b2a42f4ab20e2d351654e92c31712829cca2ed5ae3b3f02` | 20 iş, 4 kaynak, toplam kapasite 32, tam uygunluk, DROP=250.0 |
| `cra_n20_tight_constrained_inst101` | tight_constrained | 101 | `d8bdab565c6062a64e5d29edbbeb75f544bd2552f4cb38fc8eec0b9260980744` | 20 iş, 4 kaynak, toplam kapasite 20 (darboğaz), iş başına 2 uygun kaynak, DROP=500.0 |
| `cra_n20_tight_constrained_inst102` | tight_constrained | 102 | `698dd0018843dff1673e2baef85749b9c39fc5c761324b99ecfaaf8fad997fd9` | 20 iş, 4 kaynak, toplam kapasite 20, iş başına 2 uygun kaynak, DROP=500.0 |

> [!NOTE] SHA-256 Provenans ve Kaynak Doğrulaması (S1-01)
> Yukarıdaki SHA-256 özetleri, `qit_solver.p6_s5_generator.compute_problem_sha256` kanonik fonksiyonu tarafından deterministik olarak üretilen problem sözlüklerinin (`make_cra_two_axis_problem`) `json.dumps(cleaned, sort_keys=True, ensure_ascii=False)` UTF-8 serileştirmesiyle birebir eşleşir. İlk taslak dokümanda yer alan ayrık özetler (dokümantasyon taslak sapması), kanonik JSON/CSV/MD dosyalarındaki gerçek üretim kanıtlarıyla tam olarak senkronize edilmiş ve 4/4 doc-JSON-CSV-MD eşitliği otomatik regresyon testi (`tests/test_p6_s5_generator_smoke.py::test_four_way_sha256_provenance_and_integrity`) ile kilitlenmiştir.

---

## 4. 8 Koşuluk Başlangıç Karşılaştırma Matrisi (Gerçek Uvicorn 127.0.0.1)

Tüm koşular `127.0.0.1` üzerinde tek worker Uvicorn HTTP TCP loopback soketi üzerinden icra edilmiş; TestClient bellek-içi simülasyonu ikincil telemetre olarak ayrı ölçülmüştür (`RLIMIT_AS: 512 MiB`, `Süre Limiti: 5.0s`).

| Problem ID | Profil | Çözücü | Tohum (Inst/Solv) | Maliyet | Çözücü Süresi (s) | Gerçek HTTP RTT (ms) | TestClient (ms) | Fizibilite | Kanıt Durumu (Proof) |
|---|---|---|---|---|---|---|---|---|---|
| `cra_n20_balanced_inst101` | balanced | CP-SAT | 101 / 42 | **201.0** | 0.0999 | 240.22 | 216.8 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_balanced_inst101` | balanced | Adaptive LNS | 101 / 42 | **201.0** | 0.1675 | 281.98 | 291.1 | `VALID` | `NONE` |
| `cra_n20_balanced_inst102` | balanced | CP-SAT | 102 / 42 | **223.0** | 0.0786 | 207.70 | 251.1 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_balanced_inst102` | balanced | Adaptive LNS | 102 / 42 | **223.0** | 0.2067 | 344.98 | 331.7 | `VALID` | `NONE` |
| `cra_n20_tight_constrained_inst101` | tight | CP-SAT | 101 / 42 | **647.0** | 0.1362 | 282.00 | 244.9 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_tight_constrained_inst101` | tight | Adaptive LNS | 101 / 42 | **648.0** | 0.2432 | 384.47 | 395.7 | `VALID` | `NONE` |
| `cra_n20_tight_constrained_inst102` | tight | CP-SAT | 102 / 42 | **621.0** | 0.1086 | 246.05 | 221.4 | `VALID` | `PROVEN_OPTIMAL` |
| `cra_n20_tight_constrained_inst102` | tight | Adaptive LNS | 102 / 42 | **621.0** | 0.2005 | 328.54 | 359.4 | `VALID` | `NONE` |

### Önemli Gözlemler:
1. **Farklı Örnek Çeşitliliği:** Tohum 101 dengeli maliyeti 201.0 iken Tohum 102 dengeli maliyeti 223.0 olmuştur. Benzer şekilde sıkı profilde Tohum 101 (647.0) ile Tohum 102 (621.0) belirgin biçimde ayrışmıştır.
2. **Gerçek Sezgisel Farkı (Heuristic Gap):** `cra_n20_tight_constrained_inst101` örneğinde CP-SAT küresel optimum olan **647.0** değerini bulup kanıtlarken (`PROVEN_OPTIMAL`), Adaptive LNS **648.0** değerinde kalmıştır (bağımsız validatör `VALID`, fizibilite korundu, rölatif fark: $\%0.15$). Bu sonuç, LNS'in gerçek bir sezgisel arama yaptığını ve sahte eşitlik bulunmadığını kanıtlar.
3. **Anti-Elevation:** 4 LNS koşusunun tamamı bağımsız validatör onayı almasına rağmen kesinlikle `NONE` seviyesinde kalmış, asla `PROVEN_OPTIMAL` seviyesine yükseltilmemiştir.

---

## 5. Fail-Closed Negatif Senaryo Doğrulaması

| Senaryo | Beklenen HTTP | Gerçek HTTP | Hata Kodu | Durum |
|---|---|---|---|---|
| PMS Çizelgeleme Problemi Adaptive LNS Ret | 422 | 422 | `UNSUPPORTED_CAPABILITY` | **PASS** |
| Küçük CRA ($n=3 \le 4$) Adaptive LNS Ret | 422 | 422 | `UNSUPPORTED_CAPABILITY` | **PASS** |

---

## 6. Otomatik Test Paketi ve Regresyon Kanıtı

- **Hedef Test Paketi (`tests/test_p6_s5_generator_smoke.py`):** **27 passed (27/27 PASS)**
  - Determinizm ve aynı tohumda özdeş SHA-256 (PASS)
  - Takma ad fonksiyonu determinizmi (PASS)
  - Farklı tohumlarda farklı problem ve SHA-256 (PASS)
  - Dengeli profil yapısı ve kapasite denetimi (PASS)
  - Sıkı profil yapısı ve tam darboğaz kapasite denetimi (PASS)
  - Bilinmeyen profilde ValueError (PASS)
  - Geçersiz num_tasks değerinde ValueError (PASS)
  - Geçersiz instance_seed değerinde ValueError (PASS)
  - API üzerinden PMS ret denetimi (PASS)
  - API üzerinden küçük CRA ret denetimi (PASS)
  - Eşleşen örneklerde ortak SHA-256 denetimi (PASS)
  - Adaptive LNS anti-elevation denetimi (PASS)
  - 8 koşuluk smoke deneyi ve raporlama denetimi (PASS)
  - **S1-01:** 4/4 Doc-JSON-CSV-MD SHA-256 provenans ve bütünlük doğrulaması (PASS)
  - **S1-02:** Uvicorn sunucusu başlatılamadığında main() fail-closed nonzero (1) ve artefakt koruması (PASS)
  - **S1-02:** Ağ kanıtı yokken force_non_network=False ile save_smoke_reports RuntimeError koruması (PASS)
  - **S1-03:** Kanonik smoke veri setinin kabul kapısını hatasız geçmesi (PASS)
  - **S1-03:** HTTP hata / validation ERROR durumunda kabul kapısının fail-closed reddi (PASS)
  - **S1-03:** Negatif test başarısızlığında kabul kapısının fail-closed reddi (PASS)
  - **S1-03:** LNS anti-elevation ihlalinde kabul kapısının fail-closed reddi (PASS)
  - **S1-03:** Kabul kapısı reddedildiğinde main() nonzero (1) çıkışı ve artefakt koruması (PASS)
  - **S1-04:** Kanonik reports dizinine force_non_network ile dahi non-network yazımının engellenmesi (PASS)
  - **S1-05:** Kabul kapısında 8 benzersiz (profil, tohum, çözücü) kombinasyonunun tam doğrulanması (PASS)
  - **S1-05:** Negatif testlerde actual_code != 422 durumunda kabul kapısının fail-closed reddi (PASS)
  - **S1-05:** Negatif testlerde error_code != UNSUPPORTED_CAPABILITY durumunda fail-closed reddi (PASS)
  - **S1-05:** Mükerrer senaryo (ör. 2x PMS) veya eksik senaryoda kabul kapısının fail-closed reddi (PASS)
  - **S1-05:** Negatif senaryo sayısı != 2 durumunda kabul kapısının fail-closed reddi (PASS)

---

## 7. Kalan Riskler ve Sonraki Aşama Kapısı

1. **Ölçek Kapsamı:** Bu adım ($S_1$) yalnızca $n=20$ ölçeğinde üreteç determinizmini ve temel işleyişi doğrulamıştır. $n \in \{40, 60, 80\}$ ölçekleri bir sonraki pilot aşamasına ($S_2$) aittir.
2. **İstatistiksel Genelleme Sınırı:** 8 koşu bir smoke doğrulamasıdır; algoritmik üstünlük kanıtı değildir.
3. **İnsan Onay Kapısı:** Bu PR merge edilmez; bir sonraki aşamaya otomatik olarak geçilmez. İnsan incelemesi ve onayı beklenir (`AWAITING_HUMAN_APPROVAL`).
