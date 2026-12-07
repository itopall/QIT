#!/bin/bash
# ==============================================================================
# QIT Solver — e-posta alarm kanalı (K3 #364)
# ==============================================================================
# Sahip kararı 7 Aralık 2026 (#364 yorumu 7490428753, soru 1): alarm kanalı e-posta; mesai dışında
# da gönderilir, anında müdahale beklentisi yoktur.
#
# qit-alert.sh bu programı QIT_ALERT_COMMAND olarak çağırır:
#   qit-alert-mail.sh <critical|warning|info> <anahtar>    (ileti metni stdin'den)
# Kurulum: /usr/local/lib/qit/qit-alert-mail.sh (0755 root:root); /etc/qit/alert.env:
#   QIT_ALERT_COMMAND=/usr/local/lib/qit/qit-alert-mail.sh
#   QIT_ALERT_MAIL_TO=alici@ornek.invalid        (zorunlu; virgülle en çok 5 adres)
#   QIT_ALERT_MAIL_FROM=qit-alert@<sunucu>        (isteğe bağlı)
#   QIT_ALERT_SENDMAIL=/usr/sbin/sendmail         (isteğe bağlı; mutlak yol)
# sendmail arayüzü bir MTA veya iletici sağlar (Ubuntu 24.04: `msmtp-mta`; /etc/msmtprc sır içermez,
# parola alert.env'deki QIT_SMTP_PASSWORD'dan `passwordeval` ile okunur; kılavuz Bölüm 11.3).
# İleti gövdesi birim adı, denetim adı ve sayısal değer taşır; kullanıcı adı, IP veya sır taşımaz
# (qit-alert.sh sözleşmesi). Başlık enjeksiyonuna karşı adresler ve konu tek satıra sınırlanır.
# Çıkış: 0 = sendmail kabul etti; 1 = gönderilemedi; 2 = kullanım/yapılandırma hatası.
# ==============================================================================
set -u

severity=${1:-}
key=${2:-}
case "$severity" in
    critical|warning|info) ;;
    *) echo "qit-alert-mail: önem critical|warning|info olmalı" >&2; exit 2 ;;
esac
if [[ ! "$key" =~ ^[A-Za-z0-9_.@:/-]{1,128}$ ]]; then
    echo "qit-alert-mail: geçersiz anahtar" >&2
    exit 2
fi

to=${QIT_ALERT_MAIL_TO:-}
from=${QIT_ALERT_MAIL_FROM:-}
sendmail=${QIT_ALERT_SENDMAIL:-/usr/sbin/sendmail}
addr='[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+'
addr_re="^${addr}\$"
# Dizenin TAMAMI denetlenir (satır sonu veya denetim karakteri başlığa sızamaz): 1–5 adres, virgülle.
to_re="^${addr}(,${addr}){0,4}\$"

if [[ -z "$to" ]]; then
    echo "qit-alert-mail: QIT_ALERT_MAIL_TO boş" >&2
    exit 2
fi
if [[ "$to" == *[[:cntrl:]]* || ! "$to" =~ $to_re ]]; then
    echo "qit-alert-mail: geçersiz alıcı listesi (1–5 adres, virgülle)" >&2
    exit 2
fi
IFS=',' read -r -a recipients <<< "$to"
if [[ -n "$from" ]] && [[ "$from" == *[[:cntrl:]]* || ! "$from" =~ $addr_re ]]; then
    echo "qit-alert-mail: geçersiz gönderen adresi" >&2
    exit 2
fi
if [[ "$sendmail" != /* || ! -x "$sendmail" ]]; then
    echo "qit-alert-mail: sendmail mutlak yollu çalıştırılabilir değil: $sendmail" >&2
    exit 2
fi

host=$(hostname 2>/dev/null | tr -cd 'A-Za-z0-9._-')
body=$(head -c 4096 | tr -d '\r')
subject="QIT ALARM [${severity}] ${host:-sunucu} ${key}"

{
    printf 'To: %s\n' "$to"
    [[ -n "$from" ]] && printf 'From: %s\n' "$from"
    printf 'Subject: %s\n' "$subject"
    printf 'Content-Type: text/plain; charset=UTF-8\n'
    printf 'Content-Transfer-Encoding: 8bit\n'
    printf 'Auto-Submitted: auto-generated\n'
    printf '\n%s\n' "$body"
} | "$sendmail" -oi -- "${recipients[@]}" || {
    echo "qit-alert-mail: sendmail başarısız" >&2
    exit 1
}
exit 0
