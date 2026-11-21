# Stage 1A: Ledger Güvenliği, Tarihsel Deneme Koruması ve Mock Doğrulama (#260)

**Nihai Karar:** `MOCK_ONLY / HISTORICAL_ATTEMPT_CONSUMED / GLOBAL_HOST_CLAIM_NOT_ENFORCED / CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / NO_REAL_RUN / NO_RETRY`

**İlişkili Kayıtlar:** Issue #219, PR #249 (merged), PR #251 (merged), PR #253 (merged), PR #255 (merged), PR #257 (merged), Issue #258, PR #259 (**OPEN / DRAFT — `main` dalında birleştirilmemiştir**), Issue #260.

---

## 1. Gerçek Ubuntu Gözlemlerinin Kaydı (`OPERATOR_REPORTED`)

Kullanıcı tarafından kendi Ubuntu terminalinden bildirilen son dizin hazırlığı durumu **`OPERATOR_REPORTED`** kanıt sınıfıyla kaydedilmiştir (bağımsız ajan veya CI ölçümü değildir):

- **UID:** `1000`
- **HOME doğrulaması:** `PASS` (gerçek kullanıcı adı, hostname ve mutlak HOME yolu yayımlanmaz; `<UID_HOME>` ile gösterilir)
- **`<UID_HOME>/.local/state`:** UID `1000`, kip `755`
- **`<UID_HOME>/.local/state/qit`:** UID `1000`, kip `700`
- **`<UID_HOME>/.local/state/qit/stage1a-once`:** UID `1000`, kip `700`
- **Dizin hazırlığı sonucu:** `DIRECTORY_SETUP=SUCCESS`
- **Marker (`.stage1a-ledger-v1`):** **Oluşturulmadı**
- **Claim (`stage1a-once.json`):** **Oluşturulmadı**

**Önemli ayrım:** Disk üzerinde boş dizinlerin hazırlanmış olması, ledger'ın başlatıldığı (`LEDGER_INITIALIZED`), marker/claim doğrulandığı veya gerçek host çapında tek-deneme koruması (`GLOBAL_HOST_CLAIM_ENFORCED`) sağlandığı anlamına gelmez.

---

## 2. Tarihsel Gerçek Servis Denemesinin Korunması (19 Kasım 2026)

19 Kasım 2026 tarihinde Issue #219 kapsamında yürütülen tek geçici `systemd --user` servis denemesi korunmaktadır:

- **Payload:** `/bin/sleep 20`
- **Profil:** `MemoryMax=64M`, `MemorySwapMax=0`, `TasksMax=4`, `LimitAS=512M`, `RuntimeMaxSec=30s`, `TimeoutStopSec=5s`, `KillMode=control-group`
- **Gözlem:** Limit dosyaları ve `stop` işlemi başarılı bildirilmiş; ancak transient cgroup leaf erken kaldırıldığı (GC/unload) için `cgroup.events populated=0` doğrulanamamıştır.
- **Değişmez sonuç:** `CLEANUP_INDETERMINATE_UNKNOWN / STAGE1A_NOT_PASSED / HISTORICAL_ATTEMPT_CONSUMED / NO_RETRY`.

Yeni oluşturulan ledger dizinleri bu tarihsel denemeyi geçersiz kılmaz. Geçmişte atomik host claim'i oluşturulduğuna dair kanıt bulunmadığından geriye dönük sahte bir `CLAIMED_NO_RETRY` dosyası **oluşturulmaz**.

---

## 3. Teknik İnceleme Bulguları ve Dar Kapsamlı Düzeltmeler

### 3.1 `qit_solver/p6_s5_stage1a_contract.py`
1. **Kök `/` koruması (`GlobalOperationLedger.__init__` / `_open_dir`):** `Path("/")` verildiğinde `parts[1:]` boş kaldığı için `_open_dir` içinde oluşabilecek `UnboundLocalError` giderildi; `len(parts) < 2` reddedilir ve `/` fd'si döngü öncesi `fstat` ile denetlenir.
2. **FIFO / özel dosya bloklanma koruması (`GlobalOperationLedger._read_file`):** `os.open` çağrısına `os.O_NONBLOCK` eklendi. `.stage1a-ledger-v1` veya `stage1a-once.json` konumuna konulan bir FIFO artık okuma aşamasında sonsuza dek bloklanmadan anında `stat.S_ISREG` kontrolüyle `ContractBlocked` olarak reddedilir.
3. **Kısmi marker yazımı denetimi (`bootstrap_for_mock_test`):** `os.write` dönüş uzunluğu kontrol edilerek kısa yazımlar `ContractBlocked("partial marker write")` ile reddedilir.
4. **Boolean `version` tuzağı (`inspect` ve `validate_evidence_manifest`):** Python'da `True == 1` olduğu için `"version": true` (ve `claim["uid"] is True`) değerlerinin kabul edilmesini engelleyen kesin `type(...) is not int` denetimi eklendi.
5. **Kanıt bütünlüğü (`validate_evidence_manifest`):** Artefakt adlarında `"."`/`".."` ve 0 baytlık boş/kısmi artefakt içerikleri fail-closed reddedilir; `MOCK_ONLY` dışındaki kanıt sınıfları kabul edilmez.
6. **Tarihsel deneme güvenlik bariyeri (`evaluate_mock_ledger_with_historical_barrier`):** Saf mock-only doğrulama fonksiyonu eklendi (`MOCK_LEDGER_VALID`, `HISTORICAL_ATTEMPT_CONSUMED`, `GLOBAL_HOST_CLAIM_NOT_ENFORCED`, `STAGE1A_NOT_PASSED`, `NO_LIVE_GO`, `NO_RETRY`). Geçmiş deneme kaydı yok sayılsa (`None`) veya mock ledger sağlıklı olsa dahi asla `live_go=True` veya `retry_allowed=True` üretmez; gerçek host yoluna bağlı değildir.

### 3.2 `qit_solver/p6_s5_dual_channel_observer.py`
- **Gözlem penceresi üst sınır denetimi (`observe_controlled_stop`):** `post_cg_read.observed_mono` veya `JobRemoved` olayının `stop_resp.called_mono + window` (`stop_timeout_seconds + confirm_grace_seconds`, varsayılan `6.0s`) sınırını aşması durumunda yanlışlıkla `OUTCOME_CLEANUP_VERIFIED_MOCK` dönülmesi engellendi; fail-closed `OUTCOME_STOPPED_FAIL_CLOSED` (`REASON_CLEANUP_INDETERMINATE_UNKNOWN`) döner.

---

## 4. Mock-Only Test Kapsamı ve Korunan Sınırlar

- Yeni test paketi: `tests/test_p6_s5_stage1a_ledger_hardening_260.py` (yalnız izole `tmp_path` üzerinde; `subprocess`, `socket.connect`, `os.kill`, `os.killpg` yasaklı).
- Kapsanan senaryolar: sağlıklı mock hiyerarşi (`755/700/700`), `/` ve `..` reddi, eksik/bozuk/aşırı büyük/FIFO/dizin/symlink marker, kısmi marker/claim yazımı, eksik/bozuk/boolean-version/yanlış-UID/yanlış-operation_id/aşırı büyük/FIFO claim, grup yazılabilir ata (`0775`), yanlış sahiplik, üzerine yazma yasağı, eşzamanlı 2 mock claim yarışı, tarihsel deneme bariyeri, erken cgroup GC + eksik D-Bus + kayıp InvocationID + belirsiz JobRemoved + gözlem süresi aşımı, `EvidenceManifest` eksik/boş/traversal/boolean/REAL_HOST reddi.
- Korunan değişmezler: `RLIMIT_AS=512MiB`, `1152_BLOCKED`, `108_RUN_NO_GO`, kanonik problem SHA-256 `db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1`.

---

## 5. Kalan Engeller

1. Gerçek Ubuntu üzerinde marker ve atomik global host claim mekanizması uygulanmamıştır (`GLOBAL_HOST_CLAIM_NOT_ENFORCED`).
2. Gerçek Ubuntu üzerinde erken cgroup leaf GC altında iki kanallı temizlik doğrulaması (`populated=0` + D-Bus + `/proc`) kanıtlanmamıştır (`CLEANUP_INDETERMINATE_UNKNOWN`, `STAGE1A_NOT_PASSED`).
3. 19 Kasım 2026 gerçek deneme hakkı tüketilmiştir; ayrı insan onayı olmadan yeni gerçek servis denemesi veya tekrar (`NO_RETRY`) kesinlikle yasaktır.
4. PR #259 hâlâ açık/taslaktır ve `main` dalında birleştirilmemiştir.
