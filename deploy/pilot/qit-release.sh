#!/bin/bash
# ==============================================================================
# QIT Solver — sürüm kurulumu, etkinleştirme ve geri dönüş (K3 #364, tasarım 5)
# ==============================================================================
# Kurulum yeri: /usr/local/sbin/qit-release (root:root 0755). Sürümden bağımsızdır; bozuk bir
# sürüm dizini rollback aracını bozmaz.
#
# Düzen:
#   /opt/qit/releases/<UTC>-<sha12>/   kod + kendi .venv'i + RELEASE + pip-freeze.txt
#   /opt/qit/current  -> releases/<etkin>      (qit-pilot@.service bunu başlatırken çözer)
#   /opt/qit/previous -> releases/<önceki>     (rollback hedefi)
#   /opt/qit/ACTIVATIONS                       etkinleştirme geçmişi (UTC, işlem, sürüm, önceki)
#   /etc/qit/history/<UTC>[-n]/                yapılandırma kopyaları + MANIFEST (SHA-256) + REASON
#
# Komutlar:
#   install --source DIR --sha SHA40 [--requirements DOSYA] [--wheelhouse DIR]
#       Varsayılan bağımlılık dosyası requirements.lock (tam sabitleme, karmalı; #364 soru 4).
#       Yerel bir kaynak dizinden (git clone/arşiv) yeni sürüm dizini kurar; ETKİNLEŞTİRMEZ.
#       Kaynak git deposuysa içerik `git archive <sha>` ile alınır (izlenmeyen dosya girmez).
#   activate SÜRÜM [--no-restart]
#       Yapılandırmayı kopyalar, current'ı çevirir, örnekleri SIRAYLA (a, sonra b) yeniden
#       başlatır; her örnekten sonra /ready 200 bekler. Bir örnek hazır olmazsa durur, diğer
#       örnek eski sürümde hizmet vermeye devam eder.
#   rollback [SÜRÜM]
#       previous'a (veya verilen sürüme) activate ile döner.
#   restart                 Sıralı yeniden başlatma + /ready bekleme (yapılandırma değişikliği sonrası).
#   snapshot-config [--reason METİN]
#   restore-config KAYIT    /etc/qit/history/KAYIT yapılandırmasını geri yükler (önce o anki
#                           yapılandırmanın kopyasını alır); nginx -t + reload, daemon-reload.
#   list | status
# Ortak seçenek: --dry-run  Hiçbir dosya yazılmaz, hiçbir servis komutu çalışmaz; yapılacaklar yazdırılır.
#
# Yalnız yerel dosya işlemleri ve yerel servis komutları (systemctl, nginx -t) kullanılır.
# Ağ erişimi yalnız `install` sırasında pip içindir; --wheelhouse ile tamamen çevrimdışı kurulur.
# Git'e yazma, push veya uzak işlem yoktur. Hiçbir sürüm dizini silinmez (en az 2 önceki sürüm
# saklanır; temizlik elle, kılavuz §9).
#
# Test ve prova: QIT_FS_ROOT sahte kök önekidir (ör. geçici dizin). Program adları (systemctl,
# curl, nginx, python3, git) PATH'ten bulunur.
# ==============================================================================
set -euo pipefail
umask 022

FS_ROOT=${QIT_FS_ROOT:-}
BASE=$FS_ROOT/opt/qit
RELEASES=$BASE/releases
CURRENT=$BASE/current
PREVIOUS=$BASE/previous
ACTIVATIONS=$BASE/ACTIVATIONS
HISTORY=$FS_ROOT/etc/qit/history
SOCKET_DIR=${QIT_SOCKET_DIR:-$FS_ROOT/run/qit}
INSTANCES=${QIT_INSTANCES:-"a b"}
READY_TIMEOUT=${QIT_READY_TIMEOUT:-90}
SERVICE_GROUP=${QIT_SERVICE_GROUP:-qit}
PYTHON=${QIT_PYTHON:-python3}

# Yedeklenen ve geri yüklenen yapılandırma (kökten göreli). htpasswd ve özel anahtarlar
# BİLEREK yoktur: eski htpasswd'yi geri yüklemek iptal edilmiş kullanıcıları geri getirirdi;
# anahtarlar kurum politikasına göre ayrı yedeklenir (kılavuz §12). Askı listesi
# (/etc/qit/suspended_users, #366) da aynı nedenle yoktur: eski liste askıdaki kullanıcıyı açardı.
CONFIG_PATHS=(
    etc/qit/pilot.env
    etc/qit/alert.env
    etc/qit/healthcheck.env
    etc/systemd/system/qit-pilot@.service
    etc/systemd/system/qit-pilot@.service.d
    etc/systemd/system/qit-alert@.service
    etc/systemd/system/qit-healthcheck.service
    etc/systemd/system/qit-healthcheck.timer
    etc/nginx/sites-available/qit-pilot.conf
    etc/nginx/snippets/qit-pilot-k4-log.conf
    etc/logrotate.d/qit-nginx
    etc/systemd/journald.conf.d/qit.conf
)

DRY_RUN=0
RELEASE_ID_RE='^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}$'
HISTORY_ID_RE='^[0-9]{8}T[0-9]{6}Z(-[0-9]{1,3})?$'

die() { echo "qit-release: HATA: $*" >&2; exit 1; }
note() { echo "qit-release: $*"; }
utc_stamp() { date -u +%Y%m%dT%H%M%SZ; }
utc_iso() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Yazan veya servis etkileyen her komut buradan geçer.
run() {
    if (( DRY_RUN )); then
        printf '[dry-run]'; printf ' %q' "$@"; printf '\n'
    else
        "$@"
    fi
}

require_root() {
    (( DRY_RUN )) && return 0
    [[ -n "$FS_ROOT" ]] && return 0
    [[ "$(id -u)" == 0 ]] || die "root olarak çalıştırılmalı (sudo qit-release ...); önce --dry-run ile bakabilirsiniz"
}

LOCK_DIR=""
take_lock() {
    (( DRY_RUN )) && return 0
    mkdir -p "$BASE"
    LOCK_DIR=$BASE/.qit-release.lock
    mkdir "$LOCK_DIR" 2>/dev/null || die "başka bir qit-release çalışıyor ($LOCK_DIR); değilse dizini elle kaldırın"
    trap 'rmdir "$LOCK_DIR" 2>/dev/null || true' EXIT
}

release_of_link() { # bağlantı -> sürüm kimliği (yoksa boş)
    local target
    target=$(readlink "$1" 2>/dev/null) || return 0
    printf '%s' "${target##*/}"
}

valid_release() {
    [[ "$1" =~ $RELEASE_ID_RE ]] || die "geçersiz sürüm kimliği: '$1' (beklenen <UTC>-<sha12>)"
    [[ -d "$RELEASES/$1" ]] || die "sürüm dizini yok: $RELEASES/$1"
    [[ -f "$RELEASES/$1/RELEASE" ]] || die "sürüm tamamlanmamış (RELEASE yok): $RELEASES/$1"
    [[ -x "$RELEASES/$1/.venv/bin/python" ]] || die "sürümün venv'i yok: $RELEASES/$1/.venv"
}

# --- yapılandırma kopyası --------------------------------------------------------
SNAP_ID=""
snapshot_config() { # gerekçe -> SNAP_ID (alt kabuk yok: hata betiği durdurur)
    local reason=$1 id n=0 rel dest
    id=$(utc_stamp)
    while [[ -e "$HISTORY/$id" ]]; do n=$((n + 1)); id=$(utc_stamp)-$n; done
    dest=$HISTORY/$id
    run install -d -m 0700 "$HISTORY"
    run install -d -m 0700 "$dest"
    for rel in "${CONFIG_PATHS[@]}"; do
        if [[ -e "$FS_ROOT/$rel" ]]; then
            run mkdir -p "$dest/$(dirname "$rel")"
            run cp -a "$FS_ROOT/$rel" "$dest/$rel"
        fi
    done
    if (( ! DRY_RUN )); then
        printf '%s\n' "$reason" > "$dest/REASON"
        (cd "$dest" && find . -type f ! -name MANIFEST ! -name REASON -print0 | sort -z |
            xargs -0 -r sha256sum) > "$dest/MANIFEST"
        chmod 0600 "$dest/REASON" "$dest/MANIFEST"
    fi
    SNAP_ID=$id
}

restore_config() {
    local id=$1 src rel pre nginx_changed=0 units_changed=0 journald_changed=0
    [[ "$id" =~ $HISTORY_ID_RE ]] || die "geçersiz kayıt kimliği: '$id'"
    src=$HISTORY/$id
    [[ -d "$src" ]] || die "kayıt yok: $src"
    if [[ -f "$src/MANIFEST" ]] && ! (cd "$src" && sha256sum --quiet -c MANIFEST >/dev/null 2>&1); then
        die "kayıt bütünlüğü bozuk (MANIFEST eşleşmiyor): $src"
    fi
    snapshot_config "restore-config $id öncesi"
    pre=$SNAP_ID
    note "geri yükleme öncesi yapılandırma kopyası: $HISTORY/$pre"
    for rel in "${CONFIG_PATHS[@]}"; do
        local now_exists=0 then_exists=0
        [[ -e "$FS_ROOT/$rel" ]] && now_exists=1
        [[ -e "$src/$rel" ]] && then_exists=1
        (( now_exists || then_exists )) || continue
        if (( then_exists )) && (( now_exists )) && diff -rq "$src/$rel" "$FS_ROOT/$rel" >/dev/null 2>&1; then
            continue
        fi
        if (( now_exists )); then
            run rm -rf -- "$FS_ROOT/$rel"
        fi
        if (( then_exists )); then
            run mkdir -p "$FS_ROOT/$(dirname "$rel")"
            run cp -a "$src/$rel" "$FS_ROOT/$rel"
            note "geri yüklendi: /$rel"
        else
            note "kayıtta yok, kaldırıldı (kopyası $HISTORY/$pre içinde): /$rel"
        fi
        case "$rel" in
            etc/nginx/*) nginx_changed=1 ;;
            etc/systemd/system/*) units_changed=1 ;;
            etc/systemd/journald.conf.d/*) journald_changed=1 ;;
        esac
    done
    if (( units_changed )); then
        run systemctl daemon-reload
    fi
    if (( nginx_changed )); then
        if (( DRY_RUN )); then
            run nginx -t
            run systemctl reload nginx.service
        elif nginx -t; then
            systemctl reload nginx.service
            note "nginx yeniden yüklendi (kesintisiz)"
        else
            die "nginx -t başarısız; nginx YENİDEN YÜKLENMEDİ (çalışan yapılandırma değişmedi). Geri almak için: qit-release restore-config $pre"
        fi
    fi
    (( journald_changed )) && note "journald ayarı değişti: sudo systemctl restart systemd-journald"
    note "pilot.env veya birim değiştiyse örnekleri sırayla yeniden başlatın: qit-release restart"
}

# --- sıralı yeniden başlatma -------------------------------------------------------
wait_ready() { # örnek -> 0 hazır / 1 zaman aşımı
    local i=$1 sock="$SOCKET_DIR/$1/qit.sock" deadline code
    deadline=$((SECONDS + READY_TIMEOUT))
    while (( SECONDS < deadline )); do
        code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 --unix-socket "$sock" \
            -H 'Host: localhost' http://localhost/ready 2>/dev/null) || true
        if [[ "$code" == 200 ]]; then
            return 0
        fi
        sleep 1
    done
    echo "qit-release: qit-pilot@$i /ready ${READY_TIMEOUT} sn içinde 200 dönmedi (son kod: ${code:-yok})" >&2
    return 1
}

rolling_restart() {
    local i started=$SECONDS
    for i in $INSTANCES; do
        [[ "$i" =~ ^[a-z0-9]{1,16}$ ]] || die "geçersiz örnek adı"
        note "qit-pilot@$i yeniden başlatılıyor"
        # Çökme döngüsü sınırı (StartLimitBurst=5 / 300 sn) elle başlatmayı da reddeder; bozuk sürümde
        # `failed` olan örnek rollback'te ancak sayaç sıfırlanınca başlar (systemd.unit(5), reset-failed).
        run systemctl reset-failed "qit-pilot@$i.service" 2>/dev/null || true
        if ! run systemctl restart "qit-pilot@$i.service"; then
            echo "qit-release: DURDU. systemctl restart qit-pilot@$i.service başarısız; sonraki örnek(ler) yeniden başlatılmadı." >&2
            echo "qit-release: Günlük: journalctl -u qit-pilot@$i.service -n 100" >&2
            return 3
        fi
        if (( DRY_RUN )); then
            printf '[dry-run] /ready bekle: %s (en çok %s sn)\n' "$SOCKET_DIR/$i/qit.sock" "$READY_TIMEOUT"
            continue
        fi
        if ! wait_ready "$i"; then
            echo "qit-release: DURDU. Sonraki örnek(ler) yeniden başlatılmadı ve önceki sürümde hizmet veriyor." >&2
            echo "qit-release: Geri dönüş: sudo qit-release rollback   (günlük: journalctl -u qit-pilot@$i.service -n 100)" >&2
            return 3
        fi
        note "qit-pilot@$i hazır (/ready 200, geçen $((SECONDS - started)) sn)"
    done
}

# --- komutlar ------------------------------------------------------------------------
cmd_install() {
    local src="" sha="" req="requirements.lock" wheelhouse="" verified=no
    while (( $# )); do
        case "$1" in
            --source) src=${2:-}; shift 2 ;;
            --sha) sha=${2:-}; shift 2 ;;
            --requirements) req=${2:-}; shift 2 ;;
            --wheelhouse) wheelhouse=${2:-}; shift 2 ;;
            *) die "install: bilinmeyen seçenek '$1'" ;;
        esac
    done
    [[ -n "$src" && -d "$src" ]] || die "install: --source mevcut bir dizin olmalı"
    [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || die "install: --sha 40 karakterlik küçük harf commit SHA'sı olmalı"
    [[ "$req" != /* && "$req" != *..* ]] || die "install: --requirements kaynak dizine göreli olmalı"
    [[ -f "$src/$req" ]] || die "install: bağımlılık dosyası yok: $src/$req"
    [[ -f "$src/qit_solver/__init__.py" ]] || die "install: kaynak bir QIT ağacı değil (qit_solver/ yok)"
    [[ -z "$wheelhouse" || -d "$wheelhouse" ]] || die "install: --wheelhouse mevcut bir dizin olmalı"

    if [[ -e "$src/.git" ]]; then
        local head dirty
        head=$(git -C "$src" rev-parse HEAD) || die "install: kaynakta git rev-parse başarısız"
        [[ "$head" == "$sha" ]] || die "install: kaynağın HEAD'i ($head) --sha ile eşleşmiyor"
        dirty=$(git -C "$src" status --porcelain --untracked-files=no) || die "install: git status başarısız"
        [[ -z "$dirty" ]] || die "install: kaynak ağaçta commit edilmemiş değişiklik var"
        verified=yes
    else
        note "UYARI: kaynakta .git yok; SHA doğrulanamadı (RELEASE: sha_verified=no)"
    fi

    local id dir
    id=$(utc_stamp)-${sha:0:12}
    dir=$RELEASES/$id
    [[ ! -e "$dir" ]] || die "install: sürüm dizini zaten var: $dir"
    require_root
    take_lock
    note "kuruluyor: $id ($dir)"

    if (( DRY_RUN )); then
        run install -d -m 0755 "$RELEASES"
        if [[ "$verified" == yes ]]; then
            printf '[dry-run] git archive %s (yalnız commit içeriği) -> %q\n' "$sha" "$dir"
        else
            printf '[dry-run] kaynak kopyası (.git, .venv, __pycache__ hariç): %q -> %q\n' "$src" "$dir"
        fi
        run "$PYTHON" -m venv "$dir/.venv"
        printf '[dry-run] pip install -r %q%s; compileall; qit_solver --version; pip freeze; RELEASE yaz\n' \
            "$req" "${wheelhouse:+ (çevrimdışı: --no-index --find-links $wheelhouse)}"
        note "dry-run: hiçbir dosya yazılmadı"
        return 0
    fi

    install -d -m 0755 "$RELEASES"
    mkdir "$dir"
    # Yarım kalan kurulum temizlenir: dizin bu çalıştırmada oluşturuldu ve RELEASE yazılmadı.
    INSTALL_DIR=$dir
    trap 'if [[ -n "${INSTALL_DIR:-}" && ! -f "$INSTALL_DIR/RELEASE" ]]; then rm -rf -- "$INSTALL_DIR"; fi; rmdir "$LOCK_DIR" 2>/dev/null || true' EXIT
    if [[ "$verified" == yes ]]; then
        # İçerik tam olarak commit'tir: izlenmeyen ve yok sayılan dosyalar sürüme girmez.
        git -C "$src" archive --format=tar "$sha" | tar -C "$dir" -xf -
    else
        tar -C "$src" --exclude=.git --exclude=.venv --exclude=__pycache__ -cf - . | tar -C "$dir" -xf -
    fi
    [[ -f "$dir/$req" && -f "$dir/qit_solver/__init__.py" ]] \
        || die "install: bağımlılık dosyası veya qit_solver commit içeriğinde yok ($req)"
    "$PYTHON" -m venv "$dir/.venv"
    local pip_args=(--no-input --disable-pip-version-check)
    [[ -n "$wheelhouse" ]] && pip_args+=(--no-index --find-links "$wheelhouse")
    "$dir/.venv/bin/python" -m pip install "${pip_args[@]}" -r "$dir/$req"
    "$dir/.venv/bin/python" -m compileall -q "$dir/qit_solver" >/dev/null
    (cd "$dir" && "$dir/.venv/bin/python" -m qit_solver --version)
    "$dir/.venv/bin/python" -m pip freeze --all > "$dir/pip-freeze.txt"

    local freeze_sha req_sha pyver
    freeze_sha=$(sha256sum "$dir/pip-freeze.txt" | cut -d' ' -f1)
    req_sha=$(sha256sum "$dir/$req" | cut -d' ' -f1)
    pyver=$("$dir/.venv/bin/python" -c 'import platform; print(platform.python_version())')
    {
        echo "release_id=$id"
        echo "git_sha=$sha"
        echo "sha_verified=$verified"
        echo "requirements_file=$req"
        echo "requirements_sha256=$req_sha"
        echo "pip_freeze_sha256=$freeze_sha"
        echo "python_version=$pyver"
        echo "installed_at=$(utc_iso)"
        echo "installed_by=$(id -un)"
    } > "$dir/RELEASE.tmp"
    mv "$dir/RELEASE.tmp" "$dir/RELEASE"
    if [[ "$(id -u)" == 0 ]]; then
        # Servis kendi kodunu değiştiremez: root sahibi, qit grubu okur, diğerleri erişemez.
        chown -R root:"$SERVICE_GROUP" "$dir"
        chmod -R u=rwX,g=rX,o= "$dir"
    fi
    note "kuruldu: $id"
    note "etkinleştirmek için: sudo qit-release activate $id"
}

cmd_activate() { # sürüm [--no-restart] ; gerekçe ACTION değişkeninde
    local id=${1:-} restart=1 old snap
    shift || true
    while (( $# )); do
        case "$1" in
            --no-restart) restart=0; shift ;;
            *) die "activate: bilinmeyen seçenek '$1'" ;;
        esac
    done
    [[ -n "$id" ]] || die "activate: sürüm kimliği gerekli (qit-release list)"
    valid_release "$id"
    require_root
    take_lock
    old=$(release_of_link "$CURRENT")
    if [[ "$old" == "$id" ]]; then
        note "$id zaten etkin; değişiklik yok"
        return 0
    fi
    local started=$SECONDS
    note "${ACTION}: ${old:-<yok>} -> $id"
    snapshot_config "$ACTION $id (önceki: ${old:-yok})"
    snap=$SNAP_ID
    note "yapılandırma kopyası: $HISTORY/$snap"
    # Bağlantı atomik çevrilir (yeni bağlantı + mv -T); yarıda kalmış .new artığı önce kaldırılır.
    run rm -f "$CURRENT.new" "$PREVIOUS.new"
    run ln -s "releases/$id" "$CURRENT.new"
    run mv -T "$CURRENT.new" "$CURRENT"
    if [[ -n "$old" ]]; then
        run ln -s "releases/$old" "$PREVIOUS.new"
        run mv -T "$PREVIOUS.new" "$PREVIOUS"
    fi
    if (( ! DRY_RUN )); then
        printf '%s %s %s %s\n' "$(utc_iso)" "$ACTION" "$id" "${old:--}" >> "$ACTIVATIONS"
    else
        printf '[dry-run] %s satırı ekle: %s %s %s\n' "$ACTIVATIONS" "$ACTION" "$id" "${old:--}"
    fi
    if (( restart )); then
        rolling_restart || return $?
        note "$ACTION tamam: $id etkin, tüm örnekler /ready 200 (toplam $((SECONDS - started)) sn)"
        note "duman çözümü ve RELEASE doğrulaması: kılavuz §9.2"
    else
        note "--no-restart: örnekler yeniden başlatılmadı; çalışan süreçler önceki sürümde kalır"
    fi
}

cmd_rollback() {
    local target=${1:-}
    if [[ -z "$target" ]]; then
        target=$(release_of_link "$PREVIOUS")
        [[ -n "$target" ]] || die "rollback: önceki sürüm kaydı yok ($PREVIOUS); hedefi açıkça verin (qit-release list)"
    fi
    ACTION=rollback cmd_activate "$target"
}

cmd_list() {
    local cur prev d id mark
    cur=$(release_of_link "$CURRENT")
    prev=$(release_of_link "$PREVIOUS")
    [[ -d "$RELEASES" ]] || { note "kurulu sürüm yok ($RELEASES)"; return 0; }
    for d in "$RELEASES"/*/; do
        [[ -d "$d" ]] || continue
        id=$(basename "$d")
        mark="  "
        [[ "$id" == "$prev" ]] && mark="p "
        [[ "$id" == "$cur" ]] && mark="* "
        if [[ -f "$d/RELEASE" ]]; then
            printf '%s%s  %s\n' "$mark" "$id" "$(grep -E '^(pip_freeze_sha256|installed_at)=' "$d/RELEASE" | tr '\n' ' ')"
        else
            printf '%s%s  (TAMAMLANMAMIŞ)\n' "$mark" "$id"
        fi
    done
    echo "(* etkin, p rollback hedefi)"
}

cmd_status() {
    local cur i code
    cur=$(release_of_link "$CURRENT")
    echo "current:  ${cur:-<yok>}"
    echo "previous: $(release_of_link "$PREVIOUS")"
    [[ -n "$cur" && -f "$RELEASES/$cur/RELEASE" ]] && sed 's/^/  /' "$RELEASES/$cur/RELEASE"
    for i in $INSTANCES; do
        code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 --unix-socket "$SOCKET_DIR/$i/qit.sock" \
            -H 'Host: localhost' http://localhost/ready 2>/dev/null) || true
        echo "qit-pilot@$i /ready: ${code:-yanıt yok}"
    done
}

# --- giriş -----------------------------------------------------------------------------
args=()
for a in "$@"; do
    if [[ "$a" == --dry-run ]]; then DRY_RUN=1; else args+=("$a"); fi
done
set -- "${args[@]+"${args[@]}"}"
command=${1:-}
shift || true
[[ "$READY_TIMEOUT" =~ ^[0-9]{1,4}$ ]] || die "QIT_READY_TIMEOUT tamsayı olmalı"
(( DRY_RUN )) && note "DRY-RUN: dosya yazılmaz, servis komutu çalışmaz"

case "$command" in
    install) cmd_install "$@" ;;
    activate) ACTION=activate cmd_activate "$@" ;;
    rollback) cmd_rollback "$@" ;;
    restart) require_root; take_lock; rolling_restart ;;
    snapshot-config)
        reason="elle"
        if [[ "${1:-}" == --reason ]]; then reason=${2:-elle}; fi
        require_root
        snapshot_config "$reason"
        note "yapılandırma kopyası: $HISTORY/$SNAP_ID"
        ;;
    restore-config) [[ -n "${1:-}" ]] || die "restore-config: kayıt kimliği gerekli"; require_root; take_lock; restore_config "$1" ;;
    list) cmd_list ;;
    status) cmd_status ;;
    ""|-h|--help|help) sed -n '2,40p' "$0" | sed 's/^# \{0,1\}//' ;;
    *) die "bilinmeyen komut '$command' (qit-release help)" ;;
esac
