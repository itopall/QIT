#!/bin/bash
# ==============================================================================
# QIT Solver — hesap askısı ve hesap yaşam döngüsü kaydı (K2, #366)
# ==============================================================================
# Kurulum yeri: /usr/local/sbin/qit-account (root:root 0755). Yalnız yerel dosya yazar; servis
# yeniden başlatmaz, ağa çıkmaz, htpasswd veya WireGuard yapılandırmasına DOKUNMAZ (onlar kılavuzdaki
# elle adımlardır; bu araç yalnız kaydını tutar).
#
# Komutlar:
#   suspend USER --by YÖNETİCİ [--ref REF]   Askı listesine ekler (atomik) ve kayda "suspend" yazar.
#   resume  USER --by YÖNETİCİ [--ref REF]   Askı listesinden çıkarır (atomik) ve kayda "resume" yazar.
#   record  EYLEM USER --by YÖNETİCİ [--ref REF]
#           EYLEM: open | revoke | password_reset | review (elle yapılan işlemin kaydı).
#   list                                      Askıdaki kullanıcıları yazar.
#
# Kayıt biçimi (JSON Lines, satır başına bir olay; serbest metin YOK):
#   {"v":1,"at":"2026-12-07T10:00:00Z","action":"suspend","user":"alice","by":"admin1","ref":"#366"}
# USER ve YÖNETİCİ ^[a-z0-9._-]{1,64}$, REF ^[A-Za-z0-9#._:-]{1,40}$ (issue/talep kimliği; gerekçe
# metni değil). Değerler kalıpla doğrulandığından JSON kaçışı gerekmez.
#
# Ortam (testler ve farklı yerleşim için):
#   QIT_SUSPENDED_USERS_FILE  varsayılan /etc/qit/suspended_users  (root:QIT_SERVICE_GROUP 0640)
#   QIT_ACCOUNT_LOG           varsayılan /var/lib/qit-admin/account_lifecycle.jsonl (0600)
#                             Kaydın yeri ve saklama süresi proje sahibi kararıdır ([KARAR-1]).
#   QIT_SERVICE_GROUP         varsayılan qit (askı dosyasının grubu; yalnız root iken uygulanır)
# Çalışan örnekler listeyi bir sonraki /v1 isteğinde okur; yeniden başlatma gerekmez.
set -euo pipefail
umask 077

SUSPENDED=${QIT_SUSPENDED_USERS_FILE:-/etc/qit/suspended_users}
LOG=${QIT_ACCOUNT_LOG:-/var/lib/qit-admin/account_lifecycle.jsonl}
SERVICE_GROUP=${QIT_SERVICE_GROUP:-qit}
NAME_RE='^[a-z0-9._-]{1,64}$'
REF_RE='^[A-Za-z0-9#._:-]{1,40}$'

die() { echo "qit-account: HATA: $*" >&2; exit 1; }
note() { echo "qit-account: $*"; }
usage() {
    sed -n '9,14p' "$0" >&2
    exit 2
}

valid_name() { [[ $1 =~ $NAME_RE ]]; }

listed() {
    # Askı dosyasında USER satırı var mı (yorum ve boşluklar yok sayılır).
    [[ -f $SUSPENDED ]] || return 1
    while IFS= read -r line || [[ -n $line ]]; do
        line=${line//[[:space:]]/}
        [[ $line == "$1" ]] && return 0
    done <"$SUSPENDED"
    return 1
}

write_list() {
    # $1: add|remove, $2: USER. Geçici dosya aynı dizinde, sonra mv (atomik; inode değişir).
    local action=$1 user=$2 dir tmp line
    [[ -f $SUSPENDED ]] || die "askı listesi yok: $SUSPENDED (kılavuz: install -o root -g $SERVICE_GROUP -m 0640 /dev/null $SUSPENDED)"
    dir=$(dirname -- "$SUSPENDED")
    tmp=$(mktemp "$dir/.suspended_users.XXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    while IFS= read -r line || [[ -n $line ]]; do
        if [[ $action == remove && ${line//[[:space:]]/} == "$user" ]]; then
            continue
        fi
        printf '%s\n' "$line" >>"$tmp"
    done <"$SUSPENDED"
    if [[ $action == add ]]; then
        printf '%s\n' "$user" >>"$tmp"
    fi
    chmod 0640 "$tmp"
    if [[ $(id -u) -eq 0 ]]; then
        chown "root:$SERVICE_GROUP" "$tmp"
    fi
    mv -f -- "$tmp" "$SUSPENDED"
    trap - EXIT
}

lock_log() {
    # Kayıt dosyası aynı zamanda kilittir: askı listesi güncellemesi ve kayıt ekleme tek kilit altında.
    local dir
    dir=$(dirname -- "$LOG")
    [[ -d $dir ]] || die "kayıt dizini yok: $dir (kılavuz: install -d -o root -g root -m 0700 $dir)"
    exec 9>>"$LOG"
    flock 9
}

append_record() {
    # $1 eylem, $2 kullanıcı, $3 yönetici, $4 ref (boş olabilir). lock_log sonrası çağrılır.
    local action=$1 user=$2 by=$3 ref=$4 at line
    at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    line="{\"v\":1,\"at\":\"$at\",\"action\":\"$action\",\"user\":\"$user\",\"by\":\"$by\""
    if [[ -n $ref ]]; then
        line+=",\"ref\":\"$ref\""
    fi
    line+="}"
    printf '%s\n' "$line" >&9
}

[[ $# -ge 1 ]] || usage
command=$1
shift

case $command in
    list)
        [[ $# -eq 0 ]] || usage
        [[ -f $SUSPENDED ]] || die "askı listesi yok: $SUSPENDED"
        while IFS= read -r line || [[ -n $line ]]; do
            line=${line//[[:space:]]/}
            [[ -z $line || $line == \#* ]] && continue
            printf '%s\n' "$line"
        done <"$SUSPENDED"
        exit 0
        ;;
    suspend | resume)
        action=$command
        ;;
    record)
        [[ $# -ge 1 ]] || usage
        action=$1
        shift
        case $action in
            open | revoke | password_reset | review) ;;
            *) die "geçersiz eylem (open|revoke|password_reset|review; askı için suspend/resume komutu)" ;;
        esac
        ;;
    *) usage ;;
esac

[[ $# -ge 1 ]] || usage
user=$1
shift
by=""
ref=""
while [[ $# -gt 0 ]]; do
    case $1 in
        --by) [[ $# -ge 2 ]] || usage; by=$2; shift 2 ;;
        --ref) [[ $# -ge 2 ]] || usage; ref=$2; shift 2 ;;
        *) usage ;;
    esac
done

valid_name "$user" || die "geçersiz kullanıcı adı (^[a-z0-9._-]{1,64}$)"
[[ -n $by ]] || die "--by YÖNETİCİ zorunlu"
valid_name "$by" || die "geçersiz yönetici adı (^[a-z0-9._-]{1,64}$)"
if [[ -n $ref && ! $ref =~ $REF_RE ]]; then
    die "geçersiz --ref (^[A-Za-z0-9#._:-]{1,40}$; gerekçe metni yazılmaz)"
fi

lock_log
case $action in
    suspend)
        if listed "$user"; then
            note "zaten askıda; değişiklik ve kayıt yok"
            exit 0
        fi
        write_list add "$user"
        append_record suspend "$user" "$by" "$ref"
        note "askıya alındı; örnekler bir sonraki /v1 isteğinde 403 ACCOUNT_SUSPENDED döner"
        ;;
    resume)
        listed "$user" || die "kullanıcı askı listesinde değil"
        write_list remove "$user"
        append_record resume "$user" "$by" "$ref"
        note "askı kaldırıldı"
        ;;
    *)
        append_record "$action" "$user" "$by" "$ref"
        note "kayıt eklendi: $action"
        ;;
esac
