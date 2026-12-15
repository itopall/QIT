# K4 açık madde: CP-SAT varsayılan süre sınırı ile çözücü zaman aşımı çakışması (14 Aralık 2026)

- **Durum:** Teşhis ve kod düzeltmesi. Köken `AGENT_REPORTED`; ölçümler bu geliştirme makinesinde yapıldı, sunucuda değil. K4 kanıtı değildir; protokol `DRAFT — NOT SEALED` kalır, mühür yok.
- **Kaynak:** `LOCAL_REHEARSAL_R1.md` "Mühürden önce açık" maddesi (#372, PR #461/#462/#464).

## Teşhis

| Katman | Değer | Yer |
|---|---|---|
| CP-SAT kütüphane varsayılanı (`time_limit` verilmezse) | 30 s | `qit_solver/constants.py` `DEFAULT_CP_SAT_TIME_LIMIT` |
| İstekteki `time_limit` tavanı | `QIT_HTTP_SOLVER_TIMEOUT_SECONDS` (30 s); `DEC-0035` ≤ 30 s | `qit_solver/api.py` `_max_request_time_limit` |
| Alt süreç yürütme süresi (başlatma + çözüm + doğrulama + JSON) | 30 s | `QIT_HTTP_SOLVER_TIMEOUT_SECONDS`, `http_execution.execute` |
| Yürütme süresinin sert tavanı | 40 s | `MAX_TIMEOUT_LIMIT_SECONDS` (#412, PR #414) |
| Kuyruk bekleme tavanı | ≤ 75 s (varsayılan 60) | `QUEUE_WAIT_LIMIT_SECONDS` (#408) |
| nginx `proxy_read_timeout` | 120 s (75 + 40 = 115 s'den büyük) | `deploy/pilot/nginx-qit-pilot.conf` |
| K4 eşikleri | `solver_timeout_s` 30, `solve_time_limit_s` 20 | `thresholds.draft.json` (sahip kararı 7 Aralık) |

`/v1/decision/solve`, `/v1/decision/scenario` ve `/v1/decision/compare` (üretim arayüzündeki karşılıkları dahil) istemciden CP-SAT ayarı almaz; alt süreç CP-SAT'ı 30 s varsayılanla çalıştırıyordu. Bu süre yürütme süresine eşit olduğundan alt süreç başlatma, model kurma ve bağımsız doğrulama eklenince üst süreç 30 s'de `ExecutionFailure("timeout")` ile çocuğun süreç grubunu öldürüyordu. CP-SAT'ın süre sonunda bulduğu `FEASIBLE` çözüm stdout'a yazılmadan kayboluyor, istemci **504 `solver_timeout`** alıyordu. `decision/scenario` iki ardışık çözüm yaptığı için (temel + değiştirilmiş problem) 60 s'lik CP-SAT süresine ihtiyaç duyuyor, aynı şekilde 30 s'de ölüyordu. `decision/compare` zamanlama problemlerinde, hazırlık süresi ya da çok operasyon varsa CP-SAT koşar (`scheduling_service.py` compare planı). 120×8 fixture'ında hazırlık süresi olmadığı için R1 ve ilk ölçüm bunu göstermedi; koordinatör incelemesi (#471, B1) hazırlık süreli bir problemle buldu. Kuyruk ve nginx katmanları çakışmaya katılmıyor: 30 + 75 < 120.

Yerel ek yük (120×8, `solve` + açık `time_limit`): 5 s'de 0,22 s, 25 s'de 0,25 s (CP-SAT süre sınırını ~0,1 s aşıyor).

## Düzeltme

İstemci CP-SAT `time_limit` vermediğinde HTTP alt süreci süre sınırını yürütme süresinden türetir (`http_execution.default_cp_sat_time_limit`):

- `kullanılabilir = max(timeout − 5 s, timeout / 2)`, ardışık çözüm sayısına bölünür ve 30 s'yi aşmaz.
- Varsayılan 30 s yürütmede: `decision/solve`, `decision/compare` ve `/v1/solve` 25 s, `decision/scenario` çözüm başına 12,5 s.
- `decision/compare` tek çözüm sayılır: zamanlama compare planı en çok bir CP-SAT koşusu yapar. Hazırlık süreli problemde önce `exact_reference` koşar; o da 50 000 durumluk güvenlik sınırıyla bağlıdır (yerelde 46 080 durumda 0,83 s, 5 s payın içinde). Tahsis problemlerinde compare CP-SAT koşmaz.
- İstemcinin açık `time_limit`'i olduğu gibi kalır (tavanı API denetler). Adaptive LNS'ye dokunulmadı: CP-SAT ayarına geri düştüğü için mühürlü duvar bütçesi (#335) değişirdi.
- Üst süreç kendi yürütme süresini isteğe `timeout_seconds` olarak ekler; bu alanı taşımayan doğrudan worker çağrıları eski davranışı korur.

5 s pay sahip kararı değil, uygulama payıdır. `DEC-0035` tavanları, K4 eşikleri ve 40 s sert tavan değişmedi.

## Yeniden üretim (önce/sonra, `flock` altında, yerel)

| Yol (120×8, `solver: cp_sat`) | `origin/main` `8b8a5cf` | Bu dal |
|---|---|---|
| `execute("decision_solve")` | `ExecutionFailure("timeout")`, 30,04 s | başarılı, 25,27 s, `time_limit` 25 |
| `execute("decision_scenario")` (`machine_unavailable`) | `ExecutionFailure("timeout")`, 30,04 s | başarılı, 25,29 s, çözüm başına 12,5 |
| HTTP `POST /v1/decision/solve` (`TestClient`) | **504** `solver_timeout`, 30,05 s | **200**, 25,30 s |
| `execute("decision_compare")`, hazırlık süreli 40×8 (120×8'in ilk 40 işi + 3 aile) | `ExecutionFailure("timeout")`, 30,02 s | başarılı, 25,24 s, kazanan `cp_sat` |
| `decision/solve` + `auto` (kontrol) | 200, 0,08 s, `classical_heuristic` | 200, 0,14 s, değişmedi |

## Sahip kararı (15 Aralık 2026)

Sahip aşağıdaki beş noktaya [#372 yorumu 7730485146](https://github.com/itopall/QIT/issues/372#issuecomment-7730485146) ile karar verdi. Madde 1 ve 3 #372'nin `feat/372-pilot-http-time-limit-cap` dalında depoya işlendi:

1. **`/v1/solve` açık `cp_sat.time_limit`:** pilot ortamında `QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS=25` (`deploy/pilot/pilot.env.example`). İstek tavanı yürütme süresinin (30 s) altına iner. `QIT_HTTP_SOLVER_TIMEOUT_SECONDS` artırılmaz.
2. **Adaptive LNS:** değiştirilmez (#335 mühürlü duvar bütçesi). `decision/solve` + `adaptive_lns` davranışı K4 koşusunda ölçülür.
3. **S2 ölçütü:** "çözüm p95 ≤ 0,8 × süre sınırı" (`solve_time_limit_s` 20 → 16 s) korunur. Mühürlü planlar açık `time_limit` ile `/v1/solve` kullanır (`K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md` §1).
4. **Senaryo 12,5 s / tek çözüm 25 s farkı:** pilot için kabul edildi; kullanıcı kılavuzunda belgelendi (`docs/user_guide_tr.md`, güvenlik ve sınırlar).
5. **5 s pay:** korunur. Sunucuda iki eşzamanlı çözümde K4 koşusunda ölçülür, gerekirse değiştirilir.

Protokol `DRAFT — NOT SEALED` kalır; mühür ve koşu (D15) ayrı onay ister.

## Sahip kararı gereken noktalar (14 Aralık önerisi; kararı yukarıda)

1. **`/v1/solve` açık `cp_sat.time_limit=30`:** İstek tavanı varsayılan olarak yürütme süresine (30 s) eşit. Bu düzeltme açık süreyi değiştirmez, bu yüzden 30 s isteyen istemci tanım gereği 504 alır. Seçenekler: pilot ortamında `QIT_HTTP_SOLVER_MAX_TIME_LIMIT_SECONDS=25` (istek tavanını yürütme süresinin altına çeker, `DEC-0035` ≤ 30 ile uyumlu) ya da `QIT_HTTP_SOLVER_TIMEOUT_SECONDS`'ı 40 s tavanı içinde artırmak (K4 `solver_timeout_s` 30 ile çelişir).
2. **Adaptive LNS:** Varsayılan duvar bütçesi de 30 s. `decision/solve` + `solver: adaptive_lns` aynı çakışmayı taşıyabilir; bu dalda ölçülmedi ve #335 mührü nedeniyle değiştirilmedi.
3. **K4 planları:** S2 ölçütü "çözüm p95 ≤ 0,8 × süre sınırı" (`solve_time_limit_s` 20 → 16 s). 120×8 `decision/solve` + `cp_sat` artık 25 s'de döner, yani bu ölçütü geçemez. Mühürlü planlar ya açık `time_limit` ile `/v1/solve` kullanmalı ya da daha küçük yük seçmelidir.
4. **Senaryo ile tek çözüm arasındaki fark (#471, B2):** Senaryonun temel çözümü 12,5 s ile koşar, `decision/solve` 25 s ile. CP-SAT'ın optimumu kanıtlayamadığı problemde senaryo temelinin amaç değeri, kullanıcının `decision/solve`'da gördüğünden kötü olabilir. Senaryonun kendi içindeki karşılaştırma tutarlıdır, çünkü iki çözüm de 12,5 s alır. Kabul edilmezse seçenekler: senaryo süresini artırmak (yürütme süresi kararı) ya da temel sonucu istemciden yeniden kullanmak (tasarım değişikliği).
5. **5 s pay:** Sunucuda iki eşzamanlı çözümde model kurma ve doğrulama süresi K4 koşusunda ölçülmeli; gerekirse pay değiştirilir.
