#!/bin/bash
# ==============================================================================
# QIT Solver — dakikalık sağlık denetimi ve alarm üretimi (K3 #364, tasarım 3)
# ==============================================================================
# qit-healthcheck.timer her dakika qit-healthcheck.service ile çalıştırır. İki örneği
# (qit-pilot@a, qit-pilot@b) ve makine düzeyi denetimleri kapsar:
#
#   Örnek başına                         Alarm
#   - /health (Unix soketi)              ardışık QIT_HC_HEALTH_FAILS hata  -> critical
#   - /ready                             503/not_ready -> critical; degraded -> warning;
#                                        QIT_HC_SATURATED_MINUTES dakika üst üste doygun -> warning
#   - systemd ActiveState=failed         critical (OnFailure= ile de iletilir)
#   - NRestarts artışı                   warning (her artışta bir kez)
#   - memory.events oom_kill artışı      critical (her artışta bir kez)
#   - memory.current / memory.max        >= QIT_HC_MEMORY_PCT -> warning
#   - /ready "llm" alanı                 degraded (sağlayıcı hata oranı yüksek) -> warning; LLM durumu
#                                        servis hazırlığını (status) etkilemez, "disabled" alarm değildir
#   Küme (iki örnek, HA)
#   - hiçbir örnek hizmet vermiyor       critical (ha.down)
#   - bazı örnekler hizmet vermiyor      QIT_HC_HA_PARTIAL_MINUTES dakika üst üste -> warning (ha.partial);
#                                        hizmet sürer, yedeklilik kaybı. Sıralı sürüm geçişindeki kısa
#                                        yeniden başlatma bu eşiğin altında kalır.
#   Makine
#   - nginx etkin mi                     critical
#   - WireGuard arayüzü (#409)            QIT_HC_WG_INTERFACE tanımlıysa: arayüz yok veya kapalı -> critical
#                                        (kullanıcılar sunucuya yalnız bu tünelden ulaşır). Boşsa denetlenmez
#                                        (localhost profili); pilot healthcheck.env.example'da wg0.
#   - nginx erişim günlüğü (son denetimden beri yeni satırlar):
#       5xx sayısı >= QIT_HC_5XX_MAX     warning
#       401 sayısı >= QIT_HC_401_MAX     warning (kaba kuvvet işareti; kılavuz §4.3)
#   - disk boş alanı < QIT_HC_DISK_MIN_FREE_PCT    warning (her yol için)
#   - TLS sertifikası QIT_HC_CERT_MIN_DAYS gün içinde bitiyor / okunamıyor  warning
#
# Süre bütçesi: toplam çalışma QIT_HC_DEADLINE saniyede (varsayılan 40; birim TimeoutStartSec=50)
# biter. Kalan süre azaldığında alarm kanalları (QIT_ALERT_COMMAND/WEBHOOK) atlanır, alarm yalnız journal'a
# yazılır ve çıkış kodu 1 olur; askıdaki bir kanal çalışmayı öldürüp durum dosyasının yazılmasını
# engelleyemez. Kanal zaman aşımı kalan süreyle sınırlanır (qit-alert.sh bunu toplam bütçe olarak uygular).
#
# Durum alarmı yalnız durum değiştiğinde iletilir (alarm -> bir kez; düzelince "düzeldi" bilgisi);
# her dakika yinelenmez. Sayaç alarmları (NRestarts, oom_kill) her artışta bir kez iletilir.
# Durum dosyası: $STATE_DIRECTORY/state (systemd StateDirectory=qit-healthcheck).
#
# Eşiklerin hepsi /etc/qit/healthcheck.env ile değiştirilebilir; varsayılanlar öneridir
# (#364 tasarımı ve PR #398 varsayımları) ve K4 provasında doğrulanmalıdır.
# Çıkış kodu 0: denetim tamamlandı (alarm üretilmiş olabilir). 1: durum yazılamadı veya alarm
# iletilemedi (birim `failed` olur; OnFailure= yine journal'a yazar).
#
# Test ve prova için kök önekleri: QIT_FS_ROOT (sahte kök), QIT_HC_* yolları. Program adları
# (systemctl, curl, openssl, df) PATH'ten bulunur.
# ==============================================================================
set -u
umask 077

FS_ROOT=${QIT_FS_ROOT:-}
INSTANCES=${QIT_HC_INSTANCES:-"a b"}
SOCKET_DIR=${QIT_HC_SOCKET_DIR:-$FS_ROOT/run/qit}
CGROUP_ROOT=${QIT_HC_CGROUP_ROOT:-$FS_ROOT/sys/fs/cgroup}
STATE_DIR=${QIT_HC_STATE_DIR:-${STATE_DIRECTORY:-$FS_ROOT/var/lib/qit-healthcheck}}
ACCESS_LOG=${QIT_HC_ACCESS_LOG-$FS_ROOT/var/log/nginx/qit/qit_pilot_access.log}
CERT=${QIT_HC_CERT-$FS_ROOT/etc/ssl/certs/qit-pilot.crt}
DISK_PATHS=${QIT_HC_DISK_PATHS:-"$FS_ROOT/ $FS_ROOT/var/log $FS_ROOT/opt/qit"}
ALERT=${QIT_ALERT_SCRIPT:-/usr/local/lib/qit/qit-alert.sh}
CHECK_NGINX=${QIT_HC_CHECK_NGINX:-1}
HOST_HEADER=${QIT_HC_HOST:-localhost}
WG_INTERFACE=${QIT_HC_WG_INTERFACE:-}

HEALTH_FAILS=${QIT_HC_HEALTH_FAILS:-3}
HTTP_TIMEOUT=${QIT_HC_HTTP_TIMEOUT:-5}
SATURATED_MINUTES=${QIT_HC_SATURATED_MINUTES:-10}
MEMORY_PCT=${QIT_HC_MEMORY_PCT:-80}
DISK_MIN_FREE_PCT=${QIT_HC_DISK_MIN_FREE_PCT:-10}
CERT_MIN_DAYS=${QIT_HC_CERT_MIN_DAYS:-14}
MAX_5XX=${QIT_HC_5XX_MAX:-5}
MAX_401=${QIT_HC_401_MAX:-20}
HA_PARTIAL_MINUTES=${QIT_HC_HA_PARTIAL_MINUTES:-2}
DEADLINE=${QIT_HC_DEADLINE:-40}
ALERT_MIN_SECONDS=3

for var in HEALTH_FAILS HTTP_TIMEOUT SATURATED_MINUTES MEMORY_PCT DISK_MIN_FREE_PCT CERT_MIN_DAYS MAX_5XX MAX_401 HA_PARTIAL_MINUTES DEADLINE; do
    if [[ ! "${!var}" =~ ^[0-9]{1,9}$ ]]; then
        echo "<3>qit-healthcheck: $var tamsayı olmalı" >&2
        exit 2
    fi
done
if [[ -n "$WG_INTERFACE" && ! "$WG_INTERFACE" =~ ^[A-Za-z0-9_.-]{1,15}$ ]]; then
    echo "<3>qit-healthcheck: geçersiz WireGuard arayüz adı" >&2
    exit 2
fi
for i in $INSTANCES; do
    if [[ ! "$i" =~ ^[a-z0-9]{1,16}$ ]]; then
        echo "<3>qit-healthcheck: geçersiz örnek adı" >&2
        exit 2
    fi
done

STATE_FILE=$STATE_DIR/state
declare -A S=()
if [[ -r "$STATE_FILE" ]]; then
    while IFS='=' read -r k v; do
        [[ "$k" =~ ^[A-Za-z0-9_.@:/-]+$ ]] && S[$k]=$v
    done < "$STATE_FILE"
fi

failures=0
alarms=0
deferred=0
serving=0
total=0

notify() { # önem anahtar ileti
    alarms=$((alarms + 1))
    local remaining=$((DEADLINE - SECONDS)) channel_timeout=${QIT_ALERT_TIMEOUT:-15}
    [[ "$channel_timeout" =~ ^[0-9]{1,3}$ ]] || channel_timeout=15
    if (( remaining < ALERT_MIN_SECONDS )); then
        # Süre bitti: yalnız journal (kanal yok); çalışma durum dosyasını yazabilsin.
        deferred=$((deferred + 1))
        failures=$((failures + 1))
        QIT_ALERT_COMMAND= QIT_ALERT_WEBHOOK_URL= "$ALERT" "$1" "$2" "$3" || true
        return 0
    fi
    (( channel_timeout > remaining )) && channel_timeout=$remaining
    QIT_ALERT_TIMEOUT=$channel_timeout "$ALERT" "$1" "$2" "$3" || failures=$((failures + 1))
}

raise() { # anahtar önem ileti — yalnız ok -> alarm geçişinde iletir
    if [[ "${S[alarm.$1]:-0}" != 1 ]]; then
        S[alarm.$1]=1
        notify "$2" "$1" "$3"
    fi
}

clear_alarm() { # anahtar ileti — alarm -> ok geçişinde bilgi iletir
    if [[ "${S[alarm.$1]:-0}" == 1 ]]; then
        S[alarm.$1]=0
        notify info "$1" "düzeldi: $2"
    fi
}

is_uint() { [[ "${1:-}" =~ ^[0-9]+$ ]]; }

# --- Örnek başına denetimler ----------------------------------------------------
check_instance() {
    local i=$1 unit="qit-pilot@$1.service"
    local active="" nrestarts="" cgroup="" line
    total=$((total + 1))

    while IFS= read -r line; do
        case "$line" in
            ActiveState=*) active=${line#*=} ;;
            NRestarts=*) nrestarts=${line#*=} ;;
            ControlGroup=*) cgroup=${line#*=} ;;
        esac
    done < <(systemctl show -p ActiveState -p NRestarts -p ControlGroup "$unit" 2>/dev/null)

    if [[ "$active" == failed ]]; then
        raise "unit.$i" critical "$unit failed durumunda (çökme döngüsü sınırı aşıldı veya başlatılamadı)"
    elif [[ -n "$active" ]]; then
        clear_alarm "unit.$i" "$unit $active"
    fi

    if is_uint "$nrestarts"; then
        local prev=${S[nrestarts.$i]:-}
        if is_uint "$prev" && (( nrestarts > prev )); then
            notify warning "restart.$i" "$unit otomatik yeniden başlatıldı (NRestarts $prev -> $nrestarts)"
        fi
        S[nrestarts.$i]=$nrestarts
    fi

    # cgroup sayaçları: birim yeniden başlayınca yeni cgroup sıfırdan sayar; yalnız artış alarmdır.
    if [[ -n "$cgroup" && "$cgroup" != *..* ]]; then
        local dir="$CGROUP_ROOT$cgroup" oom="" current="" max=""
        if [[ -r "$dir/memory.events" ]]; then
            oom=$(awk '$1 == "oom_kill" {print $2}' "$dir/memory.events")
        fi
        if is_uint "$oom"; then
            local prev_oom=${S[oom_kill.$i]:-}
            if is_uint "$prev_oom" && (( oom > prev_oom )); then
                notify critical "oom.$i" "$unit cgroup OOM: oom_kill $prev_oom -> $oom (çözücü çocuğu öldürülmüş olabilir)"
            fi
            S[oom_kill.$i]=$oom
        fi
        [[ -r "$dir/memory.current" ]] && current=$(<"$dir/memory.current")
        [[ -r "$dir/memory.max" ]] && max=$(<"$dir/memory.max")
        if is_uint "$current" && is_uint "$max" && (( max > 0 )); then
            local pct=$(( current * 100 / max ))
            if (( pct >= MEMORY_PCT )); then
                raise "memory.$i" warning "$unit bellek kullanımı %$pct (memory.current/memory.max, eşik %$MEMORY_PCT)"
            else
                clear_alarm "memory.$i" "$unit bellek %$pct"
            fi
        fi
    fi

    local sock="$SOCKET_DIR/$i/qit.sock" code
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time "$HTTP_TIMEOUT" \
        --unix-socket "$sock" -H "Host: $HOST_HEADER" "http://localhost/health" 2>/dev/null) || true
    if [[ "$code" == 200 ]]; then
        S[health_fails.$i]=0
        clear_alarm "health.$i" "$unit /health 200"
    else
        local fails=$(( ${S[health_fails.$i]:-0} + 1 ))
        S[health_fails.$i]=$fails
        if (( fails >= HEALTH_FAILS )); then
            raise "health.$i" critical "$unit /health $fails ardışık denetimde yanıt vermedi (son kod ${code:-yok})"
        fi
        return 0
    fi

    local body ready_code status
    body=$(curl -s -w '\n%{http_code}' --max-time "$HTTP_TIMEOUT" \
        --unix-socket "$sock" -H "Host: $HOST_HEADER" "http://localhost/ready" 2>/dev/null) || true
    ready_code=${body##*$'\n'}
    status=$(printf '%s' "$body" | grep -o '"status": *"[a-z_]*"' | head -n1 | sed 's/.*"\([a-z_]*\)"$/\1/')
    if [[ "$ready_code" == 200 && "$status" != not_ready ]]; then
        serving=$((serving + 1))
    fi
    if [[ "$ready_code" != 200 || "$status" == not_ready ]]; then
        raise "ready.$i" critical "$unit /ready hazır değil (kod ${ready_code:-yok}, durum ${status:-bilinmiyor})"
    else
        clear_alarm "ready.$i" "$unit /ready $status"
    fi
    if [[ "$status" == degraded ]]; then
        raise "degraded.$i" warning "$unit /ready degraded (bellek veya disk eşiği; ayrıntı uygulama olay günlüğünde)"
    elif [[ "$ready_code" == 200 ]]; then
        clear_alarm "degraded.$i" "$unit /ready $status"
    fi
    # LLM (isteğe bağlı bağımlılık): yalnız uyarı; servis hazırlığına (status) karışmaz.
    local llm
    llm=$(printf '%s' "$body" | grep -o '"llm": *"[a-z]*"' | head -n1 | sed 's/.*"\([a-z]*\)"$/\1/')
    if [[ "$llm" == degraded ]]; then
        raise "llm.$i" warning "$unit LLM sağlayıcısı degraded (son dakikalarda yüksek hata oranı; ayrıntı: olay günlüğünde event=interpret). Çözümler etkilenmez"
    elif [[ "$ready_code" == 200 ]]; then
        clear_alarm "llm.$i" "$unit LLM durumu ${llm:-bilinmiyor}"
    fi
    if printf '%s' "$body" | grep -q '"saturated": *true'; then
        local sat=$(( ${S[saturated.$i]:-0} + 1 ))
        S[saturated.$i]=$sat
        if (( sat >= SATURATED_MINUTES )); then
            raise "saturated.$i" warning "$unit $sat dakikadır doygun (tüm çözücü yuvaları dolu)"
        fi
    else
        S[saturated.$i]=0
        clear_alarm "saturated.$i" "$unit doygun değil"
    fi
}

# --- Küme (HA): kaç örnek hizmet veriyor ---------------------------------------------
# Örnek alarmları (health.*, ready.*, unit.*) tek örneğin durumunu bildirir; bu özet "hizmet sürüyor mu"
# sorusunu yanıtlar: biri düşse diğeri hizmet verir (nginx pasif denetimle düşen örneği atlar).
check_ha() {
    (( total >= 1 )) || return 0
    if (( serving == 0 )); then
        raise ha.down critical "hiçbir örnek hizmet vermiyor (0/$total hazır): kesinti"
    else
        clear_alarm ha.down "$serving/$total örnek hazır"
    fi
    if (( serving > 0 && serving < total )); then
        local n=$(( ${S[ha_partial]:-0} + 1 ))
        S[ha_partial]=$n
        if (( n >= HA_PARTIAL_MINUTES )); then
            raise ha.partial warning "yedeklilik kayıp: $serving/$total örnek hazır, $n dakikadır (hizmet sürüyor; kalan örnek tüm yükü taşıyor)"
        fi
    else
        S[ha_partial]=0
        clear_alarm ha.partial "$serving/$total örnek hazır"
    fi
}

# --- nginx erişim günlüğü: son denetimden beri eklenen satırlar --------------------
check_access_log() {
    [[ -n "$ACCESS_LOG" ]] || return 0
    if [[ ! -r "$ACCESS_LOG" ]]; then
        raise access_log warning "nginx erişim günlüğü okunamıyor ($ACCESS_LOG)"
        return 0
    fi
    clear_alarm access_log "nginx erişim günlüğü okunuyor"
    local inode size offset counts n5xx n401
    read -r inode size < <(stat -c '%i %s' "$ACCESS_LOG")
    offset=${S[log.offset]:-0}
    if [[ -z "${S[log.inode]:-}" ]]; then
        # İlk çalışma (veya durum silindi): geçmiş satırlar "son denetimden beri" sayılmaz;
        # okumaya dosyanın sonundan başlanır.
        offset=$size
    elif [[ "${S[log.inode]}" != "$inode" ]] || ! is_uint "$offset" || (( offset > size )); then
        # Döndürme (yeni inode) veya kısalma: dosyanın başından okunur. Döndürülen dosyanın
        # son denetimden sonraki kuyruğu sayılmaz (en çok bir dakikalık satır).
        offset=0
    fi
    counts=$(tail -c +"$((offset + 1))" "$ACCESS_LOG" | head -c "$((size - offset))" | awk '
        match($0, /\] "[^"]*" [0-9][0-9][0-9] /) {
            s = substr($0, RSTART + RLENGTH - 4, 3)
            if (s ~ /^5/) n5++
            if (s == "401") n401++
        }
        END { printf "%d %d\n", n5, n401 }')
    read -r n5xx n401 <<< "$counts"
    S[log.inode]=$inode
    S[log.offset]=$size
    if (( n5xx >= MAX_5XX )); then
        raise http_5xx warning "son denetimden beri nginx'te $n5xx adet 5xx yanıtı (eşik $MAX_5XX)"
    else
        clear_alarm http_5xx "5xx sayısı $n5xx"
    fi
    if (( n401 >= MAX_401 )); then
        raise http_401 warning "son denetimden beri $n401 adet 401 yanıtı (eşik $MAX_401; kaba kuvvet denemesi olabilir)"
    else
        clear_alarm http_401 "401 sayısı $n401"
    fi
}

check_disk() {
    local p used free key
    for p in $DISK_PATHS; do
        key="disk.$(printf '%s' "$p" | tr -c 'A-Za-z0-9_.-' '_')"
        used=$(df -P "$p" 2>/dev/null | awk 'NR == 2 {gsub("%", "", $5); print $5}')
        if ! is_uint "$used"; then
            raise "$key" warning "disk doluluğu okunamadı ($p)"
            continue
        fi
        free=$((100 - used))
        if (( free < DISK_MIN_FREE_PCT )); then
            raise "$key" warning "disk boş alanı %$free ($p, eşik %$DISK_MIN_FREE_PCT)"
        else
            clear_alarm "$key" "disk boş alanı %$free ($p)"
        fi
    done
}

check_cert() {
    [[ -n "$CERT" ]] || return 0
    if [[ ! -r "$CERT" ]]; then
        raise cert warning "TLS sertifikası okunamıyor ($CERT)"
    elif ! openssl x509 -checkend "$((CERT_MIN_DAYS * 86400))" -noout -in "$CERT" >/dev/null 2>&1; then
        raise cert warning "TLS sertifikası $CERT_MIN_DAYS gün içinde bitiyor veya geçersiz ($CERT)"
    else
        clear_alarm cert "TLS sertifikası $CERT_MIN_DAYS günden uzun geçerli"
    fi
}

check_nginx() {
    [[ "$CHECK_NGINX" == 1 ]] || return 0
    if systemctl is-active --quiet nginx.service; then
        clear_alarm nginx "nginx.service etkin"
    else
        raise nginx critical "nginx.service etkin değil"
    fi
}

# WireGuard arayüzü (#409): sysfs flags'te IFF_UP (0x1) biti. Arayüz yoksa veya kapalıysa kullanıcılar
# sunucuya ulaşamaz (nginx yalnız tünel adresini dinler) -> critical.
check_wireguard() {
    [[ -n "$WG_INTERFACE" ]] || return 0
    local flags_file="$FS_ROOT/sys/class/net/$WG_INTERFACE/flags" flags
    flags=$(cat "$flags_file" 2>/dev/null)
    if [[ ! "$flags" =~ ^0x[0-9a-fA-F]{1,8}$ ]]; then
        raise wireguard critical "WireGuard arayüzü $WG_INTERFACE yok veya okunamıyor"
    elif (( (flags & 0x1) == 0 )); then
        raise wireguard critical "WireGuard arayüzü $WG_INTERFACE kapalı (down)"
    else
        clear_alarm wireguard "WireGuard arayüzü $WG_INTERFACE etkin"
    fi
}

for i in $INSTANCES; do
    check_instance "$i"
done
check_ha
check_nginx
check_wireguard
check_access_log
check_disk
check_cert

# Durum dosyasını atomik yaz.
if ! mkdir -p "$STATE_DIR" || ! {
        for k in "${!S[@]}"; do printf '%s=%s\n' "$k" "${S[$k]}"; done | sort > "$STATE_FILE.tmp" &&
        mv -f "$STATE_FILE.tmp" "$STATE_FILE"
    }; then
    echo "<3>qit-healthcheck: durum dosyası yazılamadı ($STATE_FILE)" >&2
    failures=$((failures + 1))
fi

echo "<6>qit-healthcheck: tamamlandı (örnekler: $INSTANCES; hazır: $serving/$total; iletilen alarm/bilgi: $alarms; kanal teslimi atlanan: $deferred; hata: $failures; süre: ${SECONDS} sn)"
(( failures == 0 ))
