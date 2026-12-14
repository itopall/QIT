#!/bin/bash
# Yerel ön prova S10: yük altında qit-pilot@a ana sürecine SIGKILL (kanıt değil). Kullanım: run_s10.sh <plan_sha>
# Bu dizindeki betikler /home/vest/qit_k4_rehearsal/bin/ altına kopyalanıp oradan koşulur.
set -uo pipefail
OUT=/home/vest/qit_k4_rehearsal/reports/r2/s10
/usr/bin/mkdir -p "$OUT/operator"
NR0=$(/usr/bin/systemctl --user show -p NRestarts --value qit-pilot@a.service)
/bin/bash /home/vest/qit_k4_rehearsal/bin/run_scn.sh S10 "$1" 80 s10 /home/vest/qit_k4_rehearsal/etc/credentials_s10.json &
RUNNER=$!
/usr/bin/sleep 20
PID=$(/usr/bin/systemctl --user show -p MainPID --value qit-pilot@a.service)
EPOCH=$(/usr/bin/date +%s.%N)
if ! /usr/bin/kill -9 "$PID"; then
  echo "kill başarısız; koşu durduruluyor"
  /usr/bin/kill "$RUNNER"; wait "$RUNNER"; exit 1
fi
printf '{"scenario":"S10","kind":"fault_injected_epoch","value":%s,"note":"kill -9 qit-pilot@a MainPID %s"}\n' "$EPOCH" "$PID" > "$OUT/operator/events.jsonl"
echo "fault_at=$EPOCH pid=$PID"
wait "$RUNNER"
# Arızanın etkisi denetlenir: MainPID değişmeli ve NRestarts artmalı (ilk denemede komut etkisiz kalmıştı).
PID1=$(/usr/bin/systemctl --user show -p MainPID --value qit-pilot@a.service)
NR1=$(/usr/bin/systemctl --user show -p NRestarts --value qit-pilot@a.service)
if [ "$PID1" = "$PID" ] || [ "$NR1" -le "$NR0" ]; then
  echo "ARIZA UYGULANMADI: MainPID $PID -> $PID1, NRestarts $NR0 -> $NR1"; exit 1
fi
echo "arıza etkisi: MainPID $PID -> $PID1, NRestarts $NR0 -> $NR1"
# Kaybolan oturum: arıza anında uçuşta olup 200 dönmeyen istemci istekleri (istemci kaydından sayılır).
/usr/bin/python3 -I -c "
import json
D = '/home/vest/qit_k4_rehearsal/reports/r2/s10/'
f = json.loads(open(D + 'operator/events.jsonl').readline())['value']
recs = [json.loads(l) for l in open(D + 'load/client/requests.jsonl')]
lost = [r for r in recs if r['t_start_epoch'] < f < r['t_start_epoch'] + r['latency_ms'] / 1000 and r['http_status'] != 200]
open(D + 'operator/events.jsonl', 'a').write(json.dumps({'scenario': 'S10', 'kind': 'lost_sessions', 'value': len(lost),
    'note': 'arıza anında uçuşta olup 200 dönmeyen istemci isteği'}) + '\n')
print('kaybolan oturum', len(lost))
"
