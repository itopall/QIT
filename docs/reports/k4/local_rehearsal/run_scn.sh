#!/bin/bash
# Yerel ön prova senaryo koşucusu (kanıt değil). Kullanım: run_scn.sh <senaryo> <plan_sha> <örnekleme_s> <çıktı_adı> <kimlik_dosyası>
set -uo pipefail
SC=$1; PLAN_SHA=$2; DUR=$3; NAME=$4; CREDS=$5
OUT=/home/vest/qit_k4_rehearsal/reports/r2/$NAME
CGR="/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service"
/usr/bin/mkdir -p "$OUT/server"
SINCE=$(/usr/bin/date '+%Y-%m-%d %H:%M:%S')
cd /home/vest/qit_k4_rehearsal/current || exit 1
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/current/scripts/k4_server_sampler.py --user-manager --cgroup-root "$CGR" \
  --out "$OUT/server/cgroup.jsonl" --scenario "$SC" --snapshot start
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/current/scripts/k4_server_sampler.py --user-manager --cgroup-root "$CGR" \
  --out "$OUT/server/cgroup.jsonl" --scenario "$SC" --interval-s 2 --duration-s "$DUR" &
SAMPLER=$!
QIT_ALLOW_K4_LOAD=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED /usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/current/scripts/run_k4_load.py \
  --plan "/home/vest/qit_k4_rehearsal/plans/$SC.json" --expected-plan-sha256 "$PLAN_SHA" \
  --credentials-file "$CREDS" --base-url https://qit-k4.localhost:8443 \
  --ca-file /home/vest/qit_k4_rehearsal/tls/ca.crt --out-dir "$OUT/load" --run-id "r2-$NAME" --authorize-run --confirm-real-run
echo "load_exit=$?"
wait "$SAMPLER"
/usr/bin/sleep 2
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/current/scripts/k4_server_sampler.py --user-manager --cgroup-root "$CGR" \
  --out "$OUT/server/cgroup.jsonl" --scenario "$SC" --snapshot end
/usr/bin/journalctl --user -u qit-pilot@a.service -o cat --since "$SINCE" --no-pager | /usr/bin/grep '^{"event"' > "$OUT/server/app_events_a.jsonl"
/usr/bin/journalctl --user -u qit-pilot@b.service -o cat --since "$SINCE" --no-pager | /usr/bin/grep '^{"event"' > "$OUT/server/app_events_b.jsonl"
echo RUN_DONE
