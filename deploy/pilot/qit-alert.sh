#!/bin/bash
# ==============================================================================
# QIT Solver — alarm iletici (K3 #364, tasarım 3)
# ==============================================================================
# Kullanım: qit-alert.sh <critical|warning|info> <anahtar> [ileti...]
#
# Çağıranlar:
#   - qit-alert@.service (OnFailure=): birim `failed` olduğunda, anahtar = birim adı.
#   - qit-healthcheck.sh: dakikalık denetimde durum değişikliği ve sayaç artışı.
#
# Alarm HER ZAMAN journald'ye yazılır (SyslogIdentifier=qit-alert; öncelik önekli satır).
# Alarm kanalı proje sahibinin kararıdır (#364 soru 1); karar verilene dek iki kanal da boştur
# ve alarm yalnız journal'da kalır. Kanallar /etc/qit/alert.env içinde tanımlanır:
#   QIT_ALERT_COMMAND      Mutlak yollu, çalıştırılabilir program. Argümanlar: <önem> <anahtar>;
#                          ileti metni stdin'den verilir (ör. kurum içi e-posta/sohbet aracı).
#                          Kabuk üzerinden yorumlanmaz (eval yok).
#   QIT_ALERT_WEBHOOK_URL  Yalnız https:// adresi. JSON gövde POST edilir:
#                          {"source","host","severity","key","message","time"}.
#   QIT_ALERT_TIMEOUT      Bir alarmın TÜM kanalları için toplam saniye (varsayılan 15); kanallar bu süreyi
#                          paylaşır (askıdaki kanal sağlık denetiminin süre sınırını aşamaz).
#
# İleti içeriği: birim adı, denetim adı ve sayısal değerler. İstek gövdesi, kullanıcı adı,
# IP adresi veya sır taşımaz.
# Çıkış kodu: 0 = journal'a yazıldı ve tanımlı tüm kanallar başarılı; 1 = bir kanal başarısız;
# 2 = kullanım hatası.
# ==============================================================================
set -u

severity=${1:-}
key=${2:-}
shift 2 2>/dev/null || true
message=${*:-}

case "$severity" in
    critical) prefix='<2>' ;;
    warning) prefix='<4>' ;;
    info) prefix='<6>' ;;
    *)
        echo "<3>qit-alert: geçersiz önem '${severity}' (critical|warning|info)" >&2
        exit 2
        ;;
esac
if [[ ! "$key" =~ ^[A-Za-z0-9_.@:/-]{1,128}$ ]]; then
    echo "<3>qit-alert: geçersiz anahtar" >&2
    exit 2
fi
# İleti tek satır, denetim karakterlerinden arındırılmış ve sınırlı uzunlukta.
message=$(printf '%s' "$message" | tr -d '\000-\037\177' | cut -c1-500)
host=$(uname -n)
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
timeout_s=${QIT_ALERT_TIMEOUT:-15}
{ [[ "$timeout_s" =~ ^[0-9]{1,3}$ ]] && (( timeout_s >= 1 )); } || timeout_s=15
deadline=$((SECONDS + timeout_s))

echo "${prefix}QIT ALARM [${severity}] ${host} ${key}: ${message}"

status=0

command=${QIT_ALERT_COMMAND:-}
if [[ -n "$command" ]]; then
    if [[ "$command" != /* || ! -x "$command" ]]; then
        echo "<3>qit-alert: QIT_ALERT_COMMAND mutlak yollu çalıştırılabilir bir dosya değil; kanal atlandı" >&2
        status=1
    elif ! printf '%s\n' "$message" | timeout "$timeout_s" "$command" "$severity" "$key"; then
        echo "<3>qit-alert: QIT_ALERT_COMMAND başarısız" >&2
        status=1
    fi
fi

webhook=${QIT_ALERT_WEBHOOK_URL:-}
if [[ -n "$webhook" ]]; then
    if [[ "$webhook" != https://* ]]; then
        echo "<3>qit-alert: QIT_ALERT_WEBHOOK_URL https:// ile başlamalı; kanal atlandı" >&2
        status=1
    elif (( deadline - SECONDS < 1 )); then
        echo "<3>qit-alert: zaman bütçesi (${timeout_s} sn) bitti; webhook atlandı" >&2
        status=1
    else
        json_escape() { local s=${1//\\/\\\\}; printf '%s' "${s//\"/\\\"}"; }
        payload=$(printf '{"source":"qit","host":"%s","severity":"%s","key":"%s","message":"%s","time":"%s"}' \
            "$(json_escape "$host")" "$severity" "$key" "$(json_escape "$message")" "$now")
        if ! printf '%s' "$payload" | curl -fsS --proto '=https' --max-time "$((deadline - SECONDS))" \
                -H 'Content-Type: application/json' --data-binary @- -o /dev/null "$webhook"; then
            echo "<3>qit-alert: webhook gönderimi başarısız" >&2
            status=1
        fi
    fi
fi

exit "$status"
