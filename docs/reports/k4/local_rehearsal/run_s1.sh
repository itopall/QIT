#!/bin/bash
# Yerel ön prova S1 koşusu (kanıt değil).
set -uo pipefail
OUT=/home/vest/qit_k4_rehearsal/reports/r1/S1
CGR="/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service"
/usr/bin/mkdir -p "$OUT/server"
SINCE=$(/usr/bin/date '+%Y-%m-%d %H:%M:%S')
cd /home/vest/QIT-worktrees/372-local-k4-rehearsal || exit 1
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/QIT-worktrees/372-local-k4-rehearsal/scripts/k4_server_sampler.py --user-manager --cgroup-root "$CGR" \
  --out "$OUT/server/cgroup.jsonl" --scenario S1 --snapshot start
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/QIT-worktrees/372-local-k4-rehearsal/scripts/k4_server_sampler.py --user-manager --cgroup-root "$CGR" \
  --out "$OUT/server/cgroup.jsonl" --scenario S1 --interval-s 1 --duration-s 150 &
SAMPLER=$!
QIT_ALLOW_K4_LOAD=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED /usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/QIT-worktrees/372-local-k4-rehearsal/scripts/run_k4_load.py \
  --plan /home/vest/qit_k4_rehearsal/plans/S1.json --expected-plan-sha256 "$1" \
  --credentials-file /home/vest/qit_k4_rehearsal/etc/credentials_s1.json --base-url https://qit-k4.localhost:8443 \
  --ca-file /home/vest/qit_k4_rehearsal/tls/ca.crt --out-dir "$OUT/load" --run-id r1-S1 --authorize-run --confirm-real-run
echo "load_exit=$?"
wait "$SAMPLER"
/usr/bin/sleep 2
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/QIT-worktrees/372-local-k4-rehearsal/scripts/k4_server_sampler.py --user-manager --cgroup-root "$CGR" \
  --out "$OUT/server/cgroup.jsonl" --scenario S1 --snapshot end
/usr/bin/journalctl --user -u qit-pilot@a.service -o cat --since "$SINCE" --no-pager | /usr/bin/grep '^{"event"' > "$OUT/server/app_events_a.jsonl"
/usr/bin/journalctl --user -u qit-pilot@b.service -o cat --since "$SINCE" --no-pager | /usr/bin/grep '^{"event"' > "$OUT/server/app_events_b.jsonl"
echo RUN_DONE
