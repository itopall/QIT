# QIT — Task 29G-F2-R2: Held-Out Fixture Validation and Pre-Execution Freeze Report

**GÖREV TÜRÜ:** FIXTURE CONSTRUCTION / ORACLE VALIDATION / PRE-EXECUTION FREEZE
**CANONICAL STATE:** QIT Platform Bootstrap (Milestone M1 & M2 CLOSED; Task 29A–29F CLOSED)
**TARİH:** 2026-10-14
**VERDICT:** **PASS (FROZEN PRE-EXECUTION)**

---

### A. Başlangıç Bütünlüğü

1. **Git ve Çalışma Ağacı Doğrulaması:**
   - Aktif dal: `main`
   - Başlangıç `HEAD`: `bcc43ecc3f909f982955e31f97f13134c260aa0b` (Beklenen HEAD ile birebir eşleşti).
   - `origin/main` durumu: `4b04ffa3dc87b541837a79d2bde4d7213fb3747d` (Tam 2 commit geride: `2d8a15f` ve `bcc43ec`).
   - Çalışma ağacı: Yalnız Task 29G-F2'den kalan 4 izinli dosya üzerinde sınırlı düzeltmeler yapılmıştır.
2. **Kanonik Durum ve Bilimsel İlkeler:**
   - [`sources/AGENTS.md:12-16`](file:///home/vest/QIT/sources/AGENTS.md#L12-L16) kuralları gereği kuantum avantajı/üstünlüğü varsayılmamış, kanıt sınıfları (`CLASSICAL_EXACT`, `IDEAL_STATEVECTOR`) kesin olarak ayrık tutulmuştur.
   - [`sources/PROJECT_STATE.md:9-15`](file:///home/vest/QIT/sources/PROJECT_STATE.md#L9-L15): Task 29A–29F arasındaki tüm görevler kapalı durumdadır.
   - Hiçbir MVP kodu, mevcut Task 28A fixture'ı veya kanonik durum dosyası değiştirilmemiştir.
   - Hiçbir QAOA devresi, simülasyonu, açı optimizasyonu veya shot çalıştırılmamıştır.

---

### B. Yapılan Değişiklikler

Task 29G-F1-R1 deterministik yeniden tasarım protokolü doğrultusunda yapılan sınırlı ve denetimli değişiklikler:

1. **`heldout_alpha`:**
   - Problem verileri (işler, makineler, süreler, release zamanları, teslim tarihleri, takvimler, horizon=12) %100 korunmuştur.
   - Deney makespan eşiği $T=8$ yerine analitik optimal makespan olan **$T=6$** olarak kilitlenmiştir.
   - Dosya yolu: `fixtures/task29h/heldout_alpha/canonical.json`
2. **`heldout_beta`:**
   - $J4$ release time değeri dejenere tek-aday kısıtını gidermek amacıyla $r_4=2$'den **$r_4=1$**'e alınmıştır.
   - Diğer tüm süreler, uygunluklar, takvimler ve horizon=10 korunmuştur.
   - Deney makespan eşiği $T=6$ yerine analitik optimal makespan olan **$T=5$** olarak kilitlenmiştir.
   - Dosya yolu: `fixtures/task29h/heldout_beta/canonical.json`
3. **Manifest ve Rapor:**
   - Güncellenen canonical JSON dosyaları için `fixtures/task29h/sha256.json` yeniden üretilmiş ve doğrulanmıştır.
   - `reports/task29g_f2_fixture_validation.md` nihai kanıtlarla güncellenmiştir.

---

### C. Gerçek Aday ve Qubit Sayıları

Kanonik aday üretim fonksiyonu ([`experiments/task29b/offline.py:19-33`](file:///home/vest/QIT/experiments/task29b/offline.py#L19-L33)) çalıştırılarak tam doğrulama yapılmıştır:

#### 1. `heldout_alpha` ($T=6$):
- **Mantıksal Qubit Sayısı ($n$):** **15** ($n \le 16$, **PASS**).
- **İş Başına Aday Dağılımı ($|V_j|$):**
  - `J1`: **7 aday** (`M1` üzerinde 3, `M3` üzerinde 4)
  - `J2`: **3 aday** (`M1` üzerinde 1, `M2` üzerinde 2)
  - `J3`: **2 aday** (`M3` üzerinde 2)
  - `J4`: **3 aday** (`M2` üzerinde 1, `M3` üzerinde 2)
  - Bütün işler $\ge 2$ aday şartını sağlar: `groups = [7, 3, 2, 3]` (**PASS**).
- **One-Hot Durum Sayısı:** $7 \times 3 \times 2 \times 3 = \mathbf{126}$ durum.
- **Mixer Halka Yapısı:**
  - `J1`: $[0..6]$ (7 qubit, 7 XY kenarı)
  - `J2`: $[7..9]$ (3 qubit, 3 XY kenarı)
  - `J3`: $[10..11]$ (2 qubit, 1 XY kenarı: $(10, 11)$)
  - `J4`: $[12..14]$ (3 qubit, 3 XY kenarı)
  - Toplam XY mixer kenarı: $7 + 3 + 1 + 3 = \mathbf{14}$ kenar. 2-adaylı $J3$ grubu için XY takas kenarı bozulmadan korunmuştur.

#### 2. `heldout_beta` ($T=5, r_4=1$):
- **Mantıksal Qubit Sayısı ($n$):** **15** ($n \le 16$, **PASS**).
- **İş Başına Aday Dağılımı ($|V_j|$):**
  - `J1`: **6 aday** (`M1` üzerinde 2, `M4` üzerinde 4)
  - `J2`: **3 aday** (`M2` üzerinde 2, `M3` üzerinde 1)
  - `J3`: **4 aday** (`M3` üzerinde 2, `M4` üzerinde 2)
  - `J4`: **2 aday** (`M2` üzerinde 2: $[1,3)$ ve $[2,4)$)
  - Bütün işler $\ge 2$ aday şartını sağlar: `groups = [6, 3, 4, 2]` (**PASS**).
- **One-Hot Durum Sayısı:** $6 \times 3 \times 4 \times 2 = \mathbf{144}$ durum.
- **Mixer Halka Yapısı:**
  - `J1`: $[0..5]$ (6 qubit, 6 XY kenarı)
  - `J2`: $[6..8]$ (3 qubit, 3 XY kenarı)
  - `J3`: $[9..12]$ (4 qubit, 4 XY kenarı)
  - `J4`: $[13..14]$ (2 qubit, 1 XY kenarı: $(13, 14)$)
  - Toplam XY mixer kenarı: $6 + 3 + 4 + 1 = \mathbf{14}$ kenar. 2-adaylı $J4$ grubu için XY takas kenarı bozulmadan korunmuştur.

---

### D. Exact Oracle ve Baseline

Bağımsız Task 28A/29B exact oracle denetçisi ([`scripts/task28a_pilot_oracle.py:14-68`](file:///home/vest/QIT/scripts/task28a_pilot_oracle.py#L14-L68), [`experiments/task29b/offline.py:77-105`](file:///home/vest/QIT/experiments/task29b/offline.py#L77-L105)) sonuçları:

#### 1. `heldout_alpha` ($T=6$):
- Ham oracle taranan kombinasyon: **945** ($\le 20.000$, **PASS**).
- Geçerli çizelge sayısı ($N_{\text{feas}}$): **1** ($\ge 1$, **PASS**).
- Yoğunluk sınıfı: **`SPARSE_UNIQUE_WITNESS`** (İğne-samanlık arama rejimi).
- **Uniform One-Hot Baseline ($P_{\text{uniform}}$):** $1 / 126 \approx \mathbf{0.007937}$ (%0.7937).
- Fizibilite tanığı:
  `[{'job_id': 'J1', 'machine_id': 'M3', 'start_time': 0, 'completion_time': 3}, {'job_id': 'J2', 'machine_id': 'M1', 'start_time': 1, 'completion_time': 4}, {'job_id': 'J3', 'machine_id': 'M3', 'start_time': 3, 'completion_time': 6}, {'job_id': 'J4', 'machine_id': 'M2', 'start_time': 3, 'completion_time': 6}]`
- Klasik kontroller: Greedy `False`, DFS Backtracking `True` (10 düğüm).

#### 2. `heldout_beta` ($T=5, r_4=1$):
- Ham oracle taranan kombinasyon: **1.200** ($\le 20.000$, **PASS**).
- Geçerli çizelge sayısı ($N_{\text{feas}}$): **10** ($\ge 1$, **PASS**).
- Yoğunluk sınıfı: **`MODERATE_FEASIBLE`** (Ilımlı çoklu-çözüm rejimi).
- **Uniform One-Hot Baseline ($P_{\text{uniform}}$):** $10 / 144 \approx \mathbf{0.069444}$ (%6.9444).
- Fizibilite tanığı:
  `[{'job_id': 'J1', 'machine_id': 'M1', 'start_time': 0, 'completion_time': 2}, {'job_id': 'J2', 'machine_id': 'M3', 'start_time': 2, 'completion_time': 5}, {'job_id': 'J3', 'machine_id': 'M4', 'start_time': 1, 'completion_time': 4}, {'job_id': 'J4', 'machine_id': 'M2', 'start_time': 1, 'completion_time': 3}]`
- Klasik kontroller: Greedy `True`, DFS Backtracking `True` (5 düğüm).

---

### E. QUBO–Ising ve Mixer Doğrulaması

Her iki fixture için $n=15$ olup, tüm $2^{15} = \mathbf{32.768}$ ikili durum uzayında tam kapsamlı (exhaustive) sayısal tarama yapılmıştır:

- **`heldout_alpha`:**
  - $\max |E_{\text{QUBO}}(x) - E_{\text{Ising}}(x)| = \mathbf{0.0}$ (32.768 durumun tamamında tam analitik eşdeğerlik).
  - Sıfır enerjili QUBO durumları sayısı: **1**.
  - Oracle geçerli durumları: **1**.
  - **Yanlış Pozitif (False Positive): 0**, **Yanlış Negatif (False Negative): 0**.
- **`heldout_beta`:**
  - $\max |E_{\text{QUBO}}(x) - E_{\text{Ising}}(x)| = \mathbf{0.0}$ (32.768 durumun tamamında tam analitik eşdeğerlik).
  - Sıfır enerjili QUBO durumları sayısı: **10**.
  - Oracle geçerli durumları: **10**.
  - **Yanlış Pozitif (False Positive): 0**, **Yanlış Negatif (False Negative): 0**.

---

### F. Hash ve Provenance Manifesti

`fixtures/task29h/sha256.json` manifest içeriği:

```json
{
  "heldout_alpha": {
    "canonical_sha256": "2aa3e35289aac66abe3240eb0414c1a1128744f4039758615e7980499a7dd419",
    "files": {
      "canonical.json": "77d75b4519afa1acae40f8a0bf00ab2a874dafcafdf64200ea289d4d25ae7680"
    }
  },
  "heldout_beta": {
    "canonical_sha256": "ad3a5d482c1cade7e97a8076a0372791a476ea03d95742011e6fed74b55d1d8d",
    "files": {
      "canonical.json": "b7a86f2a53efbfa87857b6326d2b68aa990edea4e0cf90672908aa5acd3b9c40"
    }
  }
}
```

*Hem fiziksel dosya SHA-256'ları hem de kanonik bayt SHA-256'ları tam olarak doğrulanmıştır.*

---

### G. Test ve Kaynak Sonuçları

- **Bellek Alt Sınırı (`complex128`, 16 bayt/genlik):**
  - Her iki fixture için $n=15 \implies 2^{15} = 32.768$ durum.
  - Tek statevector bellek alt sınırı: $32.768 \times 16 = \mathbf{524.288 \text{ bayt}} = \mathbf{512.0 \text{ KiB}}$ ($< 1.00 \text{ MiB}$ tavanı, **PASS**).
- **Klasik Doğrulama Ölçümü:**
  - `heldout_alpha` tam tarama süresi: **0.34 saniye**.
  - `heldout_beta` tam tarama süresi: **0.30 saniye**.
  - Toplam süre: **0.65 saniye**, Max RSS: **399.232 KiB**.
  - Bağımsız doğrulama exit code: **0**.

---

### H. Freeze Commit ve Git Durumu

Bütün zorunlu kabul kriterleri (şema, $n \le 16$, iş başına aday $\ge 2$, oracle $\le 20.000$, fizibilite $\ge 1$, $0 < P_{\text{uniform}} < 1$, QUBO-Ising özdeşliği, 0 FP / 0 FN) eksiksiz olarak sağlandığı için, deney öncesi dondurma işlemi yerel tek bir commit ile tamamlanacaktır:

- Commit mesajı: `research: freeze task29h heldout fixtures`
- Stage edilecek dosyalar:
  - `fixtures/task29h/heldout_alpha/canonical.json`
  - `fixtures/task29h/heldout_beta/canonical.json`
  - `fixtures/task29h/sha256.json`
  - `reports/task29g_f2_fixture_validation.md`

---

### I. FINAL VERDICT

**PASS**

Her iki fixture da Task 29H held-out deneyi için gereken bağımsızlık, fiziksel kaynak tavanı ($n=15 \le 16$, bellek $< 1 \text{ MiB}$) ve exact oracle doğruluğu koşullarını eksiksiz olarak sağlamış ve dondurulmaya hazır hale getirilmiştir.
