#!/bin/bash
# Yerel ön prova rollback (kanıt değil): N -> N+1 -> duman -> bozuk N+1 -> N'ye dönüş -> duman.
# qit-release.sh yerine aynı mekanizma (current bağlantısı + örnekleri sırayla yeniden başlatma) elle uygulanır.
set -uo pipefail
OUT=/home/vest/qit_k4_rehearsal/reports/r2/rollback
REL=/home/vest/qit_k4_rehearsal/releases
N=$(/usr/bin/ls -d "$REL"/N-* | /usr/bin/head -1)
N1=$(/usr/bin/ls -d "$REL"/N1-* | /usr/bin/head -1)
BAD=$(/usr/bin/ls -d "$REL"/N1bad-* | /usr/bin/head -1)
/usr/bin/mkdir -p "$OUT"
cd /home/vest/qit_k4_rehearsal/releases || exit 1

mark() { /usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/releases/N-8b8a5cf881a8/scripts/k4_rollback_probe.py mark "$1" --name "$2" --out-dir "$OUT/probe"; }
wait_sock() { # örnek -> soket yanıt verene dek bekle (en çok 30 s); 0=hazır
  for _ in $(/usr/bin/seq 1 60); do
    /usr/bin/python3 -I -c "
import socket,sys
s=socket.socket(socket.AF_UNIX); s.settimeout(1)
try:
    s.connect('/home/vest/qit_k4_rehearsal/run/$1/qit.sock'); s.sendall(b'GET /ready HTTP/1.0\r\nHost: localhost\r\n\r\n')
    sys.exit(0 if b' 200 ' in s.recv(64) else 1)
except OSError: sys.exit(1)" && return 0
    /usr/bin/sleep 0.5
  done
  return 1
}
smoke() {
  QIT_ALLOW_K4_LOAD=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED /usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/releases/N-8b8a5cf881a8/scripts/run_k4_load.py\
    --plan /home/vest/qit_k4_rehearsal/plans/smoke.json --expected-plan-sha256 "$1" \
    --credentials-file /home/vest/qit_k4_rehearsal/etc/credentials.json --base-url https://qit-k4.localhost:8443 \
    --ca-file /home/vest/qit_k4_rehearsal/tls/ca.crt --out-dir "$OUT/$2" --run-id "r2-$2" --authorize-run --confirm-real-run >/dev/null
}
activate() { # sürüm dizini, adım adı: bağlantıyı çevir, a ve b'yi sırayla yeniden başlat (qit-release gibi; a başarısızsa b'ye dokunma)
  mark step_start "$2"
  /usr/bin/ln -sfn "$1" /home/vest/qit_k4_rehearsal/current
  for i in a b; do
    /usr/bin/systemctl --user reset-failed "qit-pilot@$i.service" 2>/dev/null
    /usr/bin/systemctl --user restart "qit-pilot@$i.service"
    if ! wait_sock "$i"; then echo "örnek $i hazır olmadı ($2)"; mark step_end "$2"; return 1; fi
  done
  mark step_end "$2"
}

QIT_ALLOW_K4_ROLLBACK=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED /usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/releases/N-8b8a5cf881a8/scripts/k4_rollback_probe.py probe \
  --ready-url https://qit-k4.localhost:8443/ready --out-dir "$OUT/probe" --interval-s 1 --duration-s 240 \
  --stop-file "$OUT/stop" --alias u01 --credentials-file /home/vest/qit_k4_rehearsal/etc/credentials.json \
  --ca-file /home/vest/qit_k4_rehearsal/tls/ca.crt --authorize-run --confirm-real-run &
PROBE=$!
/usr/bin/sleep 5
cat "$N/RELEASE"; echo "--- N+1'e geçiş"
activate "$N1" activate_n1 && cat /home/vest/qit_k4_rehearsal/current/RELEASE
mark step_start smoke_n1; smoke "$1" smoke_n1; mark step_end smoke_n1
/usr/bin/sleep 5
echo "--- bozuk N+1"
if activate "$BAD" activate_bad; then echo "BEKLENMEDİK: bozuk sürüm hazır oldu"; fi
mark decision rollback_decision
echo "--- N'ye dönüş"
activate "$N" rollback_to_n && cat /home/vest/qit_k4_rehearsal/current/RELEASE
mark step_start smoke_n; smoke "$1" smoke_n; mark step_end smoke_n
/usr/bin/sleep 10
: > "$OUT/stop"
wait "$PROBE"
/usr/bin/env -u PYTHONPATH /usr/bin/python3 -I /home/vest/qit_k4_rehearsal/releases/N-8b8a5cf881a8/scripts/k4_rollback_probe.py summarize --out-dir "$OUT/probe" \
  --thresholds "$N/docs/reports/k4/thresholds.draft.json" --interval-s 1
echo ROLLBACK_DONE
