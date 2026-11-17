# P6/S5/S2-h — 1152 MiB aday kaynak profili (TASARIM / NO_RUN)

**Kaynak:** Issue #209. **Baz:** PR #208 merge SHA `985aaad0af73a81c9ed92d6f09ebb62c1d5c2286`.

## Değişiklik sınırı
Bu PR, **yalnız** `qit_solver/smoke_resource_candidate.py` adlı bağımsız, saf değerlendirme modülü ve `tests/test_p6_s5_s2h_resource_candidate.py` adlı ağsız testleri sunar. Gerçek sunucu, `qit_solver/http_execution.py`, OR-Tools, solver, 108-run ve deney kanıt dosyaları değişmez. **Mevcut main smoke `RLIMIT_AS_BYTES = 512 * 1024 * 1024` korunur.**

**1152 MiB yalnız tasarım adayıdır.** Bu modül hiçbir `setrlimit`, `subprocess.Popen`, `os.environ` yazımı, cgroup yazımı, soket veya solve gerçekleştirmez. `assess_resource_candidate` yalnız kendisine *dışarıdan verilen* bilgiler üzerinde statik tutarlılık kontrolü yapar; bir kaynak bilgisinin gerçekten makineden ölçüldüğünü asla doğrulamaz. `is_execution_authorized` her zaman `False`.

## Mimari bağımlılık
- Uvicorn, smoke yürütücüsünde `RLIMIT_AS=512 MiB` ile başlar.
- `qit_solver/http_execution.py` içindeki `ExecutionConfig` HTTP worker için `QIT_HTTP_SOLVER_MEMORY_MB` (varsayılan 512) kullanır; worker ayrı POSIX oturumunda başlar.
- Gelecekte onaylanacak bir 1152 MiB değişikliği **iki katmanda aynı anda** tasarlanmalı. Bu modüldeki `proposed_worker_environment()` yalnız örnek sözlük döndürür, gerçek worker'a uygulanmaz.

## Tehditler ve kapılar
| Risk | Kabul için gerekli tasarım/kanıt | Onaysız durum |
|---|---|---|
| 512 MiB'de OR-Tools import hatası | 1152 MiB adayının **iki seviyede** senkronizasyonu | BLOCKED |
| Host OOM | Host RAM kapasitesi, cgroup memory+pids delegasyonu, ayrı onaylı fiziksel limit, süreç ağacı kapsamı | BLOCKED |
| CPU spin | Ayrı onaylı `RLIMIT_CPU` tasarımı + wall time watchdog; cgroup CPU kotasının *var olduğu varsayılmaz* | BLOCKED |
| Yetim worker | `start_new_session` ve `killpg` dahil kapanış; cgroup torun kapsama denetimi | BLOCKED |
| İstek kapsamı | 127.0.0.1, 0 GET /health, en fazla 2 POST /v1/solve, ilk hatada durdurma | BLOCKED |
| Bilimsel abartı | Import PASS yalnız modül yükleme kanıtıdır; gerçek çözümün RAM/CPU/optimum kanıtı değildir | BLOCKED |

### Kaynak profili henüz kabul edilmedi
- Sanal adres tavanı için **1152 MiB aday** (Uvicorn + HTTP worker); 512 MiB yürütme sınırı değişmedi.
- Issue #209'daki **384 MiB toplam fiziksel RAM** ve **10 saniye RLIMIT_CPU** değerleri **öneri** statüsündedir; host kapasitesi, delegasyon, çözüm aşaması RSS ve CPU davranışı ölçülmeden “güvenli” kabul edilemez.
- `RLIMIT_CPU` per-process **CPU zamanı** sınırıdır, grup toplam CPU kotası değildir. Duvar saati (wall time) ve tüm torunları kapsayan cgroup sınırları ayrıca gerekir.
- cgroup v2 CPU delegasyonunun varlığı kanıtlanmazsa `cpu.max` uygulanmış sayılmaz. Uygulanamayan fiziksel limitlerde sessiz devam etmek yasaktır.
- `memory.max`, `memory.swap.max`, `cpu.max` değerlerinin gerçek host üzerindeki izinleri **HOST_UNVERIFIED** durumunda. Salt GitHub statik incelemesi host izinlerini doğrulamaz.
- `RLIMIT_AS` sanal adres alanıdır, **RSS ölçümü değildir**.

## G0–G8 ile ilişki
Bu testler var olan G0–G8 kapılarının yerine geçmez. Koşu için ayrıca tekil insan onayı; temiz anlık HEAD; golden `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1` SHA eşleşmesi; gerçek kaynak limitleri; TCP-only readiness; 5s solver, 6s startup, 15s HTTP; ilk başarısızlıkta durdurma, retry yok; kanıt SHA ve dondurulmuş dosyaların korunması zorunludur.

**Dört ayrı karar:** (1) tasarım/mock PR'ının merge izni, (2) 1152 MiB gerçek çalışma sınırına kod değişikliği izni, (3) fiziksel bellek/CPU kotası ve uygulama yetkisi, (4) bir defalık yeni iki koşuluk gerçek smoke izni. Hiçbiri diğerinin yerine geçmez. Önceki başarısız 0-POST smoke girişiminin izni yeniden deneme yetkisi değildir.

## Test ve kanıt sınıflaması
`python3 -m pytest tests/test_p6_s5_s2h_resource_candidate.py -q` ile yalnız yeni saf fonksiyon testlerini çalıştırmak mümkündür. **Bu PR'ın yazılması testlerin çalıştırıldığı anlamına gelmez.** Bağımsız CI olmadığı sürece sonuç `CI_UNVERIFIED` olarak kaydedilir. Testler gerçek host ölçümü veya onay kanıtı değildir.

**Mutlak yasak:** Bu hazırlık PR'ında gerçek subprocess/import tanılaması, Uvicorn, HTTP, CP-SAT, Adaptive LNS, smoke retry, 108 pilot, QAOA ve production başlatılmaz; merge yapılmaz. H4.2, M3 ve frozen golden dosyalar değiştirilmez.
