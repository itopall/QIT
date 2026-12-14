#!/bin/bash
# Yerel ön prova R2 hazırlığı: sürüm dizinleri (N, N+1, bozuk N+1) ve current bağlantısından çalışan birim.
# Kanıt değildir. qit-release.sh kullanılmaz (sistem systemctl ve pip ağı gerekir); mekanizma elle taklit edilir.
set -euo pipefail
umask 022
REL=/home/vest/qit_k4_rehearsal/releases
/usr/bin/mkdir -p "$REL"
SHA=$(/usr/bin/git -C /home/vest/QIT rev-parse --short=12 origin/main)
N="$REL/N-$SHA"
N1="$REL/N1-$SHA"
BAD="$REL/N1bad-$SHA"
if [ ! -d "$N" ]; then
  /usr/bin/mkdir -p "$N"
  /usr/bin/git -C /home/vest/QIT archive origin/main | /usr/bin/tar -x -C "$N"
  printf 'release=N sha=%s\n' "$SHA" > "$N/RELEASE"
  /usr/bin/cp -a "$N" "$N1"
  printf 'release=N+1 sha=%s (yerel prova: aynı kod, yeni sürüm kimliği)\n' "$SHA" > "$N1/RELEASE"
  /usr/bin/cp -a "$N" "$BAD"
  printf 'release=N+1-bad sha=%s (kasıtlı bozuk)\n' "$SHA" > "$BAD/RELEASE"
  # Kasıtlı bozuk sürüm: web komutu açılışta çıkar (systemd yeniden başlatır, StartLimitBurst sonunda failed).
  /usr/bin/python3 -I -c "
import pathlib
p = pathlib.Path('$BAD/qit_solver/__main__.py')
p.write_text('raise SystemExit(\"K4 yerel prova: kasitli bozuk surum\")\n' + p.read_text())
"
fi
/usr/bin/ln -sfn "$N" /home/vest/qit_k4_rehearsal/current

cat > /home/vest/.config/systemd/user/qit-pilot@.service <<'EOF'
[Unit]
Description=QIT K4 yerel ön prova örneği %i (kanıt değil)
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
Slice=system-qit\x2dpilot.slice
WorkingDirectory=/home/vest/qit_k4_rehearsal
EnvironmentFile=/home/vest/qit_k4_rehearsal/etc/pilot.env
UnsetEnvironment=PYTHONPATH
ExecStartPre=/usr/bin/rm -f /home/vest/qit_k4_rehearsal/run/%i/qit.sock
ExecStart=/bin/sh -c 'release=$$(readlink -e /home/vest/qit_k4_rehearsal/current) && cd "$$release" && exec /usr/bin/python3 -m qit_solver web --uds /home/vest/qit_k4_rehearsal/run/%i/qit.sock --uds-perms 0660'
UMask=0027
Restart=on-failure
RestartSec=5s
KillMode=mixed
TimeoutStopSec=15s
SyslogIdentifier=qit-api-%i
LimitNOFILE=65536
TasksMax=96
MemoryHigh=3G
MemoryMax=3584M
OOMPolicy=continue
LimitCORE=0
EOF
/usr/bin/systemctl --user daemon-reload
echo "N=$N"
echo STAGE2_OK
