# Task 30B — Canonical Shortfall Evidence Closure

**Status:** `SHORTFALL_CONFIRMED / EVIDENCE FROZEN`
**Evidence Class:** `CLASSICAL_EXACT`
**Date:** 2026-10-14
**Final Verdict:** `SHORTFALL_CONFIRMED`

---

## 1. Governing Protocol & Integrity

- **Protokol Dosyası:** `experiments/task30a/protocol.md` (Sürüm `v1.0.0-canonical`)
- **Protokol SHA-256:** `68d93c3b4bd80d0e28bc75c1d6dd9537b81df465edce936aa8b385e75258faa4` (Doğrulandı)
- **Kural:** Protokol kuralları gevşetilmemiş; seed taraması yapılmamış; deneme tavanı aşılmamıştır.

---

## 2. Fixture Üretim ve Katman Sonuçları

Dondurulan protokole göre 12 slot için maksimum 100 deneme ($a \in [0, 99]$) ile deterministik PRNG (`random.Random(seed)`) çalıştırılmıştır.

- **Toplam Slot:** 12
- **Kabul Edilen Fixture:** 10 / 12
- **Eksik Slotlar (Shortfall):** 2 (Slot 2 ve Slot 3)
- **Katman Dağılımı:**
  - **Katman 1 (Ultra-Seyrek, $N_{\text{feas}} = 1$):** **2 / 4** kabul edildi (`fixture_01`, `fixture_04`).
    - **Slot 2:** `SHORTFALL_REPORTED` (100 deneme tüketildi; 77 qubit tavanı ihlali, 16 katman dışı fizibilite, 7 tek adaylı kısıt yetersizliği).
    - **Slot 3:** `SHORTFALL_REPORTED` (100 deneme tüketildi; 62 qubit tavanı ihlali, 24 katman dışı fizibilite, 14 tek adaylı kısıt yetersizliği).
  - **Katman 2 (Seyrek, $2 \le N_{\text{feas}} \le 5$):** **4 / 4** kabul edildi (`fixture_05`, `fixture_06`, `fixture_07`, `fixture_08`).
  - **Katman 3 (Ilımlı, $6 \le N_{\text{feas}} \le 20$):** **4 / 4** kabul edildi (`fixture_09`, `fixture_10`, `fixture_11`, `fixture_12`).

---

## 3. Açık Beyan: 12 Fixture Şartı Karşılanmamıştır

Protokolün 8. maddesinde belirtilen 12 fixture kotası **karşılanamamış**, Katman 1'de 2 adet eksik kalmıştır ($10/12$). Kural sessizce esnetilmemiş; durum açıkça dondurulmuştur.

---

## 4. Audit Muhasebesi

`experiments/task30b/generator_audit.json` kütüğü:
- **Toplam Audit Kaydı:** **385 adet** (383 deneme kaydı + 2 shortfall kaydı).
- **Slot 2:** Tam 100 deneme (`a = 0 .. 99`) + 1 shortfall kaydı = 101 kayıt.
- **Slot 3:** Tam 100 deneme (`a = 0 .. 99`) + 1 shortfall kaydı = 101 kayıt.
- **Seed Formülü:** $\text{Seed}(s, a) = (20271015 + 10000(s-1) + 7919a) \pmod{2^{31}-1}$ tüm 383 denemede %100 doğrulanmıştır.
- **Sıralama:** Denemeler kesinlikle ardışık ($0, 1, \dots$), eksiksiz ve tekrarsızdır.

---

## 5. Doğrulanmış 10 Fixture SHA-256 Manifestosu

Tüm dosyalar `fixtures/task30b/sha256.json` ve `experiments/task30b/fixture_manifest.json` ile birebir eşleşmektedir:

| Fixture ID | Slot / Katman | Attempt / Seed | Dosya SHA-256 (`canonical.json`) | Kanonik SHA-256 | $N_{\text{feas}}$ / Qubit ($n$) | Oracle / QUBO Eşdeğerliği |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixture_01` | S01 / T1 | a89 / 20975806 | `c7e3c27c30638742b90de549c316bee83a960beadcf2a7afed013a6d1bef1c51` | `bdf93da9b35ed3c559f53341b81ad096de7c88e67357314575d78d48bab0869f` | $N_{\text{feas}}=1$, $n=15$ | 0 FP, 0 FN (PASS) |
| `fixture_04` | S04 / T1 | a46 / 20665289 | `cfdaff69aaf4cb1f2371b09a97c76044af2956f67fc8292db84bd197f7efe065` | `31d49442ae0fd7814c928849676bb7f59ceca633b563343e2608f7d49a66abfc` | $N_{\text{feas}}=1$, $n=13$ | 0 FP, 0 FN (PASS) |
| `fixture_05` | S05 / T2 | a00 / 20311015 | `5514a6db9dc673dd194f8dc56aafe5f5abf97d5857a74aa38a2901b7e30c4ea7` | `a22021bfc5cb716c61e34cecdd0ba5d75c31ccdad76a1c46c347f9248263ffb5` | $N_{\text{feas}}=4$, $n=15$ | 0 FP, 0 FN (PASS) |
| `fixture_06` | S06 / T2 | a11 / 20408124 | `6a85ebabf978ea47195f88b6645b598b382435dac096d6dfd92da29bdb64a7ad` | `67b487cdc3ff95fd4ec30617bb57ecaa8a19b35622dec7f1b45df53841e01c5c` | $N_{\text{feas}}=4$, $n=11$ | 0 FP, 0 FN (PASS) |
| `fixture_07` | S07 / T2 | a08 / 20394367 | `633ec5cdcf51e443811ac19107c90f242f492cb0e2019df91cb33052594e0d0c` | `f26d58c6d00ca29c7a30a9192f392e933a56849df75c2de8ae13ac9a1016e81c` | $N_{\text{feas}}=3$, $n=11$ | 0 FP, 0 FN (PASS) |
| `fixture_08` | S08 / T2 | a01 / 20348934 | `5cdf4d2828593bae748d30e38ba9c4d11459950464162a3b5790deb54cea5758` | `6af3c0aaad6d928eb9e7436373b216e458751af4b2c708bcc87422e441d98498` | $N_{\text{feas}}=2$, $n=14$ | 0 FP, 0 FN (PASS) |
| `fixture_09` | S09 / T3 | a14 / 20461881 | `ad9e009e4a2254bdbfdf0f1ef549cfdb4c48a5a23707f3f51766e009fab77987` | `c7fe45b153a963bfac23b4f160acd5c432d32a4aa5c7de17a6ecfa55143bf6a3` | $N_{\text{feas}}=14$, $n=18$ | 0 FP, 0 FN (PASS) |
| `fixture_10` | S10 / T3 | a00 / 20361015 | `1602677e84e4da4396a10d1e7cc6d239d9d6dd2220de12d3c9f09ab961aca4ae` | `06a4ee6258bad8623aceab6fa76ba1ef9fe35376619c9dc46922e2fe3a3652d4` | $N_{\text{feas}}=9$, $n=10$ | 0 FP, 0 FN (PASS) |
| `fixture_11` | S11 / T3 | a01 / 20378934 | `175cba12124fe1ff0fc369adf947e27515ecdc185049f2d2b7de43696b84edf2` | `e96e09594c96c61489c003710fa7fd54a3ae0ca4507581a5fd7e44bfd7e2ffed` | $N_{\text{feas}}=6$, $n=13$ | 0 FP, 0 FN (PASS) |
| `fixture_12` | S12 / T3 | a03 / 20404772 | `ba7df3d506cd9c7d169c1ab835192e792dc7981f70f70581e0d2813447c621f5` | `517de9026e4124accf2fdc2733d7c4c57c56f24cc798bcdb4e415e5f1cfaf8ce` | $N_{\text{feas}}=11$, $n=16$ | 0 FP, 0 FN (PASS) |

---

## 6. Deney Yetkilendirme Kısıtı

**ÖNEMLİ:** Bu kapanış belgesi yalnızca Task 30B'nin deterministik üretim kanıtlarını, audit logunu ve eksik kota (shortfall) sonucunu Git üzerinde dondurur.
- Task 30C (Klasik Çözücü Karşılaştırması) ve Task 30D (QAOA Statevector Transfer Deneyi) bu kapanışla **OTOMATİK OLARAK YETKİLENDİRİLMEZ**.
- Proje yönetimi / insan operatörü tarafından 10 fixture ile devam etme kararı veya protokol revizyonu onaylanmadan hiçbir deney icra edilemez.
