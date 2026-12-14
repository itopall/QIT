#!/bin/bash
# Yerel K4 ön provası: sudo'suz yığın (nginx kullanıcı kipinde, TLS, Basic Auth, iki systemd --user örneği).
# Kanıt değildir; yalnız araç ve plan provası (K4 protokolü #409 notu).
set -euo pipefail
R=/home/vest/qit_k4_rehearsal
WT=/home/vest/QIT-worktrees/372-local-k4-rehearsal
HOSTNAME_K4=qit-k4.localhost
umask 077
/usr/bin/mkdir -p "$R"/etc "$R"/tls "$R"/nginx/logs "$R"/nginx/tmp "$R"/run/a "$R"/run/b "$R"/reports

# 1) Yerel CA + sunucu sertifikası
if [ ! -f "$R/tls/ca.crt" ]; then
  /usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=QIT K4 local rehearsal CA" \
    -keyout "$R/tls/ca.key" -out "$R/tls/ca.crt" 2>/dev/null
  /usr/bin/openssl req -newkey rsa:2048 -nodes -subj "/CN=$HOSTNAME_K4" \
    -keyout "$R/tls/server.key" -out "$R/tls/server.csr" 2>/dev/null
  printf 'subjectAltName=DNS:%s\nextendedKeyUsage=serverAuth\n' "$HOSTNAME_K4" > "$R/tls/ext.cnf"
  /usr/bin/openssl x509 -req -in "$R/tls/server.csr" -CA "$R/tls/ca.crt" -CAkey "$R/tls/ca.key" -CAcreateserial \
    -days 30 -extfile "$R/tls/ext.cnf" -out "$R/tls/server.crt" 2>/dev/null
fi

# 2) Sentetik kullanıcılar (u01..u12) ve 0600 kimlik dosyası
if [ ! -f "$R/etc/credentials.json" ]; then
  : > "$R/etc/htpasswd"
  echo "{" > "$R/etc/credentials.json"
  for i in $(/usr/bin/seq -w 1 30); do
    pw=$(/usr/bin/openssl rand -hex 16)
    /usr/bin/htpasswd -bB "$R/etc/htpasswd" "k4u$i" "$pw" 2>/dev/null
    sep=","; [ "$i" = "30" ] && sep=""
    printf '  "u%s": {"username": "k4u%s", "password": "%s"}%s\n' "$i" "$i" "$pw" "$sep" >> "$R/etc/credentials.json"
  done
  echo "}" >> "$R/etc/credentials.json"
  /usr/bin/chmod 0600 "$R/etc/credentials.json"
  /usr/bin/chmod 0644 "$R/etc/htpasswd"
fi
: > "$R/etc/suspended_users"

# 3) Ortam dosyası (deploy/pilot/pilot.env.example'dan; yalnız host/origin/dosya yolları yerel)
cat > "$R/etc/pilot.env" <<EOF
QIT_ALLOWED_HOSTS=$HOSTNAME_K4:8443
QIT_ALLOWED_ORIGINS=https://$HOSTNAME_K4:8443
QIT_HTTP_SOLVER_MAX_ACTIVE=2
QIT_HTTP_SOLVER_TIMEOUT_SECONDS=30.0
QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS=40.0
QIT_HTTP_SOLVER_MEMORY_MB=1024
PYTHONUNBUFFERED=1
OPENBLAS_NUM_THREADS=1
OMP_NUM_THREADS=1
MKL_NUM_THREADS=1
NUMEXPR_NUM_THREADS=1
QIT_SECURE_COOKIES=1
QIT_IDENTITY_MODE=proxy
QIT_LOG_HASH_KEY=
QIT_SUSPENDED_USERS_FILE=$R/etc/suspended_users
QIT_LLM_PROVIDER=
EOF

# 4) systemd --user şablon birimi. Slice adı, örnekleyicinin şablon cgroup yolunu
#    (system.slice/system-qit\x2dpilot.slice/qit-pilot@<örnek>.service) user@ kökü altında üretir.
/usr/bin/mkdir -p /home/vest/.config/systemd/user
cat > /home/vest/.config/systemd/user/qit-pilot@.service <<EOF
[Unit]
Description=QIT K4 yerel ön prova örneği %i (kanıt değil)
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
Slice=system-qit\\x2dpilot.slice
WorkingDirectory=$WT
EnvironmentFile=$R/etc/pilot.env
UnsetEnvironment=PYTHONPATH
ExecStartPre=/usr/bin/rm -f $R/run/%i/qit.sock
ExecStart=/usr/bin/python3 -m qit_solver web --uds $R/run/%i/qit.sock --uds-perms 0660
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

# 5) nginx (kullanıcı kipi; deploy/pilot/nginx-qit-pilot.conf'tan, yollar ve dinleme adresi yerel)
cat > "$R/nginx/nginx.conf" <<EOF
worker_processes 2;
pid $R/nginx/nginx.pid;
error_log $R/nginx/logs/error.log warn;
events { worker_connections 256; }
http {
    client_body_temp_path $R/nginx/tmp/body;
    proxy_temp_path $R/nginx/tmp/proxy;
    fastcgi_temp_path $R/nginx/tmp/fastcgi;
    uwsgi_temp_path $R/nginx/tmp/uwsgi;
    scgi_temp_path $R/nginx/tmp/scgi;
    default_type application/octet-stream;
    sendfile on;

    limit_req_zone \$binary_remote_addr zone=qit_pilot_limit:10m rate=5r/s;
    limit_req_status 429;
    log_format qit_pilot '\$remote_addr - \$remote_user [\$time_local] "\$request" \$status \$body_bytes_sent '
                         '"\$http_referer" "\$http_user_agent" rt=\$request_time us=\$upstream_status rid=\$request_id';
    log_format qit_k4 escape=json '{"time":"\$time_iso8601","remote_addr":"\$remote_addr","remote_user":"\$remote_user","status":\$status,'
                                  '"request_time":\$request_time,"upstream_response_time":"\$upstream_response_time",'
                                  '"upstream_status":"\$upstream_status","request_uri":"\$request_uri",'
                                  '"request_id":"\$request_id"}';

    upstream qit_backend {
        hash \$remote_user consistent;
        server unix:$R/run/a/qit.sock max_fails=1 fail_timeout=10s;
        server unix:$R/run/b/qit.sock max_fails=1 fail_timeout=10s;
        keepalive 8;
    }

    server {
        listen 127.0.0.1:8443 ssl http2;
        listen [::1]:8443 ssl http2;
        server_name $HOSTNAME_K4;
        ssl_certificate $R/tls/server.crt;
        ssl_certificate_key $R/tls/server.key;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_session_cache shared:QIT_SSL:10m;
        ssl_session_tickets off;
        add_header X-Content-Type-Options nosniff always;
        add_header X-Frame-Options DENY always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
        client_max_body_size 2M;
        client_body_buffer_size 128k;
        client_body_timeout 15s;
        client_header_timeout 15s;
        auth_basic "QIT K4 yerel prova";
        auth_basic_user_file $R/etc/htpasswd;
        limit_req zone=qit_pilot_limit burst=10 nodelay;
        access_log $R/nginx/logs/access_k4.jsonl qit_k4;
        error_log $R/nginx/logs/qit_error.log warn;
        proxy_http_version 1.1;
        proxy_set_header Host \$http_host;
        proxy_set_header Origin \$http_origin;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header X-Forwarded-Host \$host;
        proxy_set_header X-QIT-User \$remote_user;
        proxy_set_header X-Request-ID \$request_id;
        proxy_set_header Connection "";
        proxy_connect_timeout 5s;
        proxy_send_timeout 120s;
        proxy_read_timeout 120s;
        proxy_next_upstream error timeout;
        proxy_next_upstream_tries 2;
        location / { proxy_pass http://qit_backend; }
        location = /v1/business/workforce/import { client_max_body_size 5M; proxy_pass http://qit_backend; }
        location = /v1/business/production/preview { client_max_body_size 6M; proxy_pass http://qit_backend; }
        location = /v1/business/production/import { client_max_body_size 3M; proxy_pass http://qit_backend; }
    }
}
EOF
/usr/sbin/nginx -t -p "$R/nginx" -c "$R/nginx/nginx.conf"
echo SETUP_OK
