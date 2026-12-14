#!/bin/bash
# Yerel ön prova S10: yük altında qit-pilot@a ana sürecine SIGKILL (kanıt değil). Kullanım: run_s10.sh <plan_sha>
set -uo pipefail
OUT=/home/vest/qit_k4_rehearsal/reports/r2/s10
/usr/bin/mkdir -p "$OUT/operator"
/bin/bash /tmp/claude-1000/s/877039978153/scratchpad/run_scn.sh S10 "$1" 80 s10 /home/vest/qit_k4_rehearsal/etc/credentials_s10.json &
RUNNER=$!
/usr/bin/sleep 20
PID=$(/usr/bin/systemctl --user show -p MainPID --value qit-pilot@a.service)
EPOCH=$(/usr/bin/date +%s.%N)
/usr/bin/kill -9 "$PID" || { echo "kill başarısız"; exit 1; }
printf '{"scenario":"S10","kind":"fault_injected_epoch","value":%s,"note":"kill -9 qit-pilot@a MainPID %s"}\n' "$EPOCH" "$PID" > "$OUT/operator/events.jsonl"
echo "fault_at=$EPOCH pid=$PID"
wait "$RUNNER"
/usr/bin/systemctl --user show -p NRestarts,ActiveState,MainPID qit-pilot@a.service
