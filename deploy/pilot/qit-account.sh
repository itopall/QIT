#!/bin/bash
# ==============================================================================
# QIT Solver — hesap askısı ve hesap yaşam döngüsü kaydı (K2, #366)
# ==============================================================================
# Kurulum yeri: /usr/local/sbin/qit-account (root:root 0755). Yalnız yerel dosya yazar; servis
# yeniden başlatmaz, ağa çıkmaz, htpasswd'e DOKUNMAZ. Askıda kullanıcının WireGuard eşini geçici kaldırır
# ve askı kalkınca AYNI genel anahtarla geri ekler (sahip kararı [KARAR-4], 7 Aralık 2026, #366).
#
# Komutlar:
#   suspend USER --by YÖNETİCİ [--ref REF] [--no-wg]
#           Kullanıcının [Peer] bloğunu wg0.conf'tan saklama dosyasına taşır, `wg syncconf` ile canlı
#           arayüze uygular; sonra askı listesine ekler (atomik) ve kayda "suspend" yazar.
#   resume  USER --by YÖNETİCİ [--ref REF] [--no-wg]
#           Saklanan [Peer] bloğunu wg0.conf'a geri ekler ve uygular; listeden çıkarır; kayda "resume".
#   record  EYLEM USER --by YÖNETİCİ [--ref REF] [--wg-addr ADRES] [--approved-by AD] [--notice SÜRÜM]
#           EYLEM: open | revoke | password_reset | review (elle yapılan işlemin kaydı).
#           open için --wg-addr, --approved-by ve --notice ZORUNLUDUR ([KARAR-1]).
#   list    Askıdaki kullanıcıları yazar.
# --no-wg: WireGuard'sız kurulum (yerel profil). WireGuard yapılandırması yoksa ve --no-wg verilmemişse
# askı/geri alma DURUR (eşin sessizce açık kalmaması için).
# WireGuard eşi wg0.conf'ta kılavuzdaki yorum satırıyla bulunur: "# kullanıcı: <USER> · ..." (tam bir blok).
#
# Kayıt biçimi (JSON Lines, satır başına bir olay; serbest metin YOK):
#   {"v":2,"at":"2026-12-07T10:00:00Z","action":"open","user":"alice","by":"admin1","ref":"#366",
#    "wg_addr":"10.80.0.10","approved_by":"owner","notice":"1.0"}
#   {"v":2,"at":"…","action":"suspend","user":"alice","by":"owner","wg_peer":"removed"}
# USER, YÖNETİCİ, ONAYLAYAN ^[a-z0-9._-]{1,64}$; REF ^[A-Za-z0-9#._:-]{1,40}$ (issue/talep kimliği; gerekçe
# metni değil); ADRES IPv4; SÜRÜM ^[A-Za-z0-9._-]{1,32}$. Değerler kalıpla doğrulandığından JSON kaçışı
# gerekmez. wg_peer: removed | restored | skipped (--no-wg). v1 satırları (ek alansız) geçerli kalır.
#
# Ortam (testler ve farklı yerleşim için):
#   QIT_SUSPENDED_USERS_FILE  varsayılan /etc/qit/suspended_users  (root:QIT_SERVICE_GROUP 0640)
#   QIT_ACCOUNT_LOG           varsayılan /var/lib/qit-admin/account_lifecycle.jsonl (0600)
#                             Sahip kararı [KARAR-1]: bu yer; kayıt hesap kapandıktan sonra 2 yıl saklanır.
#   QIT_SERVICE_GROUP         varsayılan qit (askı dosyasının grubu; yalnız root iken uygulanır)
#   QIT_WG_IFACE              varsayılan wg0
#   QIT_WG_CONF               varsayılan /etc/wireguard/$QIT_WG_IFACE.conf (0600 root)
#   QIT_WG_STASH_DIR          varsayılan /etc/wireguard/qit-suspended (0700 root; askıdaki [Peer] blokları)
# Çalışan örnekler listeyi bir sonraki /v1 isteğinde okur; yeniden başlatma gerekmez.
set -euo pipefail
umask 077

SUSPENDED=${QIT_SUSPENDED_USERS_FILE:-/etc/qit/suspended_users}
LOG=${QIT_ACCOUNT_LOG:-/var/lib/qit-admin/account_lifecycle.jsonl}
SERVICE_GROUP=${QIT_SERVICE_GROUP:-qit}
WG_IFACE=${QIT_WG_IFACE:-wg0}
WG_CONF=${QIT_WG_CONF:-/etc/wireguard/$WG_IFACE.conf}
WG_STASH=${QIT_WG_STASH_DIR:-/etc/wireguard/qit-suspended}
NAME_RE='^[a-z0-9._-]{1,64}$'
REF_RE='^[A-Za-z0-9#._:-]{1,40}$'
NOTICE_RE='^[A-Za-z0-9._-]{1,32}$'
IPV4_RE='^((25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])$'

die() { echo "qit-account: HATA: $*" >&2; exit 1; }
note() { echo "qit-account: $*"; }
usage() {
    sed -n '9,21p' "$0" >&2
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
    # $1 eylem, $2 kullanıcı, $3 yönetici; isteğe bağlı alanlar ref, wg_addr, approved_by, notice, wg_peer
    # genel değişkenlerden (boşsa yazılmaz). lock_log sonrası çağrılır.
    local action=$1 user=$2 by=$3 at line key val
    at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    line="{\"v\":2,\"at\":\"$at\",\"action\":\"$action\",\"user\":\"$user\",\"by\":\"$by\""
    for key in ref wg_addr approved_by notice wg_peer; do
        val=${!key}
        if [[ -n $val ]]; then
            line+=",\"$key\":\"$val\""
        fi
    done
    line+="}"
    printf '%s\n' "$line" >&9
}

wg_split() {
    # wg0.conf'u kullanıcının [Peer] bloğu ($2) ve geri kalanı ($3) olarak ayırır; eşleşen blok sayısını yazar.
    # Blok: "[Peer]" satırından bir sonraki "[" bölümüne kadar; içinde "# kullanıcı: <USER>" satırı olan.
    awk -v u="$1" -v blk="$2" -v rest="$3" '
        function flush() {
            if (inpeer) { if (hit) { n++; printf "%s", buf > blk } else { printf "%s", buf > rest } }
            buf = ""; inpeer = 0; hit = 0
        }
        /^[[:space:]]*\[/ { flush(); if ($0 ~ /^[[:space:]]*\[Peer\][[:space:]]*$/) inpeer = 1 }
        {
            if (inpeer) {
                buf = buf $0 "\n"
                if ($1 == "#" && $2 == "kullanıcı:" && $3 == u) hit = 1
            } else { print > rest }
        }
        END { flush(); printf "" > blk; printf "" > rest; print n + 0 }
    ' "$WG_CONF"
}

wg_apply() {
    # Kalıcı dosyayı canlı arayüze kesintisiz uygular (diğer eşlerin tüneli düşmez).
    wg syncconf "$WG_IFACE" <(wg-quick strip "$WG_CONF")
}

wg_replace_conf() {
    # $1: yeni içerik dosyası. Aynı dizinde geçici kopya, 0600, sonra mv (atomik).
    local tmp
    tmp=$(mktemp "$(dirname -- "$WG_CONF")/.qit-wg.XXXXXX")
    cat -- "$1" >"$tmp"
    chmod 0600 "$tmp"
    mv -f -- "$tmp" "$WG_CONF"
}

wg_suspend() {
    # Eşi kaldırır; başarısız uygulamada eski dosyayı geri koyar. Çıktı: removed.
    local work blk rest backup n
    work=$(mktemp -d)
    blk=$work/peer rest=$work/rest backup=$work/orig
    n=$(wg_split "$user" "$blk" "$rest")
    if [[ $n != 1 ]]; then
        rm -rf -- "$work"
        die "$WG_CONF içinde '# kullanıcı: $user' yorumlu tam bir [Peer] bloğu olmalı (bulunan: $n)"
    fi
    grep -q '^[[:space:]]*PublicKey[[:space:]]*=' "$blk" || { rm -rf -- "$work"; die "eş bloğunda PublicKey yok"; }
    [[ -d $WG_STASH ]] || install -d -m 0700 -- "$WG_STASH"
    [[ ! -e $WG_STASH/$user.peer ]] || { rm -rf -- "$work"; die "saklanan eş zaten var: $WG_STASH/$user.peer"; }
    cp -p -- "$WG_CONF" "$backup"
    install -m 0600 -- "$blk" "$WG_STASH/$user.peer"
    wg_replace_conf "$rest"
    if ! wg_apply; then
        wg_replace_conf "$backup"
        rm -f -- "$WG_STASH/$user.peer"
        rm -rf -- "$work"
        die "wg syncconf başarısız; wg0.conf geri kondu, askı uygulanmadı"
    fi
    rm -rf -- "$work"
}

wg_resume() {
    local work backup
    [[ -f $WG_STASH/$user.peer ]] || die "saklanan eş yok: $WG_STASH/$user.peer (askı --no-wg ile mi alındı?)"
    work=$(mktemp -d)
    backup=$work/orig
    cp -p -- "$WG_CONF" "$backup"
    { cat -- "$WG_CONF"; [[ -z $(tail -c1 -- "$WG_CONF") ]] || printf '\n'; cat -- "$WG_STASH/$user.peer"; } >"$work/new"
    wg_replace_conf "$work/new"
    if ! wg_apply; then
        wg_replace_conf "$backup"
        rm -rf -- "$work"
        die "wg syncconf başarısız; wg0.conf geri kondu, askı sürüyor"
    fi
    rm -f -- "$WG_STASH/$user.peer"
    rm -rf -- "$work"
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
wg_addr=""
approved_by=""
notice=""
wg_peer=""
no_wg=no
while [[ $# -gt 0 ]]; do
    case $1 in
        --by) [[ $# -ge 2 ]] || usage; by=$2; shift 2 ;;
        --ref) [[ $# -ge 2 ]] || usage; ref=$2; shift 2 ;;
        --wg-addr) [[ $# -ge 2 && $command == record ]] || usage; wg_addr=$2; shift 2 ;;
        --approved-by) [[ $# -ge 2 && $command == record ]] || usage; approved_by=$2; shift 2 ;;
        --notice) [[ $# -ge 2 && $command == record ]] || usage; notice=$2; shift 2 ;;
        --no-wg) [[ $command != record ]] || usage; no_wg=yes; shift ;;
        *) usage ;;
    esac
done

valid_name "$user" || die "geçersiz kullanıcı adı (^[a-z0-9._-]{1,64}$)"
[[ -n $by ]] || die "--by YÖNETİCİ zorunlu"
valid_name "$by" || die "geçersiz yönetici adı (^[a-z0-9._-]{1,64}$)"
if [[ -n $ref && ! $ref =~ $REF_RE ]]; then
    die "geçersiz --ref (^[A-Za-z0-9#._:-]{1,40}$; gerekçe metni yazılmaz)"
fi
if [[ -n $wg_addr && ! $wg_addr =~ $IPV4_RE ]]; then
    die "geçersiz --wg-addr (IPv4 tünel adresi, ör. 10.80.0.10)"
fi
if [[ -n $approved_by ]] && ! valid_name "$approved_by"; then
    die "geçersiz --approved-by (^[a-z0-9._-]{1,64}$)"
fi
if [[ -n $notice && ! $notice =~ $NOTICE_RE ]]; then
    die "geçersiz --notice (bildirim sürümü, ^[A-Za-z0-9._-]{1,32}$)"
fi
if [[ $action == open && ( -z $wg_addr || -z $approved_by || -z $notice ) ]]; then
    die "open için --wg-addr, --approved-by ve --notice zorunlu ([KARAR-1])"
fi
if [[ ($action == suspend || $action == resume) && $no_wg == no && ! -f $WG_CONF ]]; then
    die "WireGuard yapılandırması yok: $WG_CONF (WireGuard'sız kurulumda --no-wg verin)"
fi

lock_log
case $action in
    suspend)
        if listed "$user"; then
            note "zaten askıda; değişiklik ve kayıt yok"
            exit 0
        fi
        if [[ $no_wg == yes ]]; then
            wg_peer=skipped
        else
            wg_suspend
            wg_peer=removed
        fi
        write_list add "$user"
        append_record suspend "$user" "$by"
        note "askıya alındı (WireGuard eşi: $wg_peer); örnekler bir sonraki /v1 isteğinde 403 ACCOUNT_SUSPENDED döner"
        ;;
    resume)
        listed "$user" || die "kullanıcı askı listesinde değil"
        if [[ $no_wg == yes ]]; then
            wg_peer=skipped
        else
            wg_resume
            wg_peer=restored
        fi
        write_list remove "$user"
        append_record resume "$user" "$by"
        note "askı kaldırıldı (WireGuard eşi: $wg_peer)"
        ;;
    *)
        append_record "$action" "$user" "$by"
        note "kayıt eklendi: $action"
        ;;
esac
