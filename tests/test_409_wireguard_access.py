"""#409 (P2-B/K1-K3): kiralık sunucuda WireGuard ile erişim şablonlarının statik denetimleri.

Sunucuda hiçbir şey koşulmaz. Denetlenenler: dışarıya açık port listesi (yalnız UDP WireGuard; SSH yalnız wg0),
nginx'in yalnız WireGuard tünel adresini dinlemesi, şablonlar arası adres/port tutarlılığı, şablonlarda gerçek
anahtar bulunmaması, nginx'in wg0'dan sonra başlaması ve belgelerin güncelliği. nftables sözdizimi, kullanıcı
ad alanında (unshare -rn) `nft -c` ile denetlenir; araç yoksa atlanır.
"""
from __future__ import annotations

import ipaddress
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "deploy/pilot"
WG_SERVER = PILOT / "wireguard/wg0.conf.example"
WG_CLIENT = PILOT / "wireguard/qit-client.conf.example"
NFT = PILOT / "nftables-qit-wireguard.conf"
NGINX = PILOT / "nginx-qit-pilot.conf"
NGINX_DROPIN = PILOT / "nginx-after-wireguard.conf"
GUIDE = PILOT / "PILOT_OPERATIONS_GUIDE.md"
USER_DOC = ROOT / "docs/wireguard_client_setup_tr.md"
REPORTS = ROOT / "docs/reports"

# WireGuard anahtarı: 32 bayt base64 = 43 karakter + "=".
KEY_RE = re.compile(r"\b[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=")


def _ini_values(path: Path, key: str) -> list[str]:
    """Yorum olmayan `Key = değer` satırlarının değerleri."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(rf"^\s*{key}\s*=\s*(.+?)\s*$", line)
        if m:
            out.append(m.group(1))
    return out


def _server_interface() -> ipaddress.IPv4Interface:
    (addr,) = _ini_values(WG_SERVER, "Address")
    return ipaddress.IPv4Interface(addr)


def _nft_defines() -> dict[str, str]:
    return dict(re.findall(r"^define (\w+) = (\S+)$", NFT.read_text(encoding="utf-8"), re.M))


def _nft_input_rules() -> list[str]:
    text = NFT.read_text(encoding="utf-8")
    m = re.search(r"chain input \{(.*?)\n    \}", text, re.S)
    assert m, "input zinciri yok"
    body = m.group(1)
    return [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]


# ------------------------------------------------------------------------------
# Sunucu ve istemci WireGuard şablonları
# ------------------------------------------------------------------------------

def test_server_interface_single_udp_port_and_key_outside_config():
    assert _ini_values(WG_SERVER, "ListenPort") == ["51820"]
    iface = _server_interface()
    assert iface.network.is_private and iface.network.prefixlen == 24
    assert _ini_values(WG_SERVER, "PrivateKey") == []  # özel anahtar dosyada değil
    assert _ini_values(WG_SERVER, "PostUp") == ["wg set %i private-key /etc/wireguard/server.key"]
    assert _ini_values(WG_SERVER, "SaveConfig") == ["false"]
    # Sunucu yönlendirme yapmaz: ip_forward / MASQUERADE / SNAT yok.
    text = WG_SERVER.read_text(encoding="utf-8")
    for line in text.splitlines():
        if not line.lstrip().startswith("#"):
            assert not re.search(r"ip_forward|MASQUERADE|SNAT|iptables", line), line


def test_server_peer_examples_are_commented_single_host_addresses_in_tunnel():
    net = _server_interface().network
    peers = re.findall(r"^#\s*AllowedIPs\s*=\s*(\S+)$", WG_SERVER.read_text(encoding="utf-8"), re.M)
    assert peers, "örnek eş bloğu yok"
    for allowed in peers:
        n = ipaddress.IPv4Network(allowed)
        assert n.prefixlen == 32 and n.subnet_of(net)
    # Gerçek eş bloğu (yorum dışı [Peer]) depoda olmaz.
    assert not re.search(r"^\[Peer\]", WG_SERVER.read_text(encoding="utf-8"), re.M)


def test_client_is_split_tunnel_to_server_tunnel_address_only():
    server_ip = _server_interface().ip
    assert _ini_values(WG_CLIENT, "AllowedIPs") == [f"{server_ip}/32"]
    (addr,) = _ini_values(WG_CLIENT, "Address")
    client = ipaddress.IPv4Interface(addr)
    assert client.network.prefixlen == 32 and client.ip in _server_interface().network and client.ip != server_ip
    (endpoint,) = _ini_values(WG_CLIENT, "Endpoint")
    assert endpoint.endswith(":51820") and endpoint.startswith("<")
    assert _ini_values(WG_CLIENT, "PersistentKeepalive") == ["25"]
    assert _ini_values(WG_CLIENT, "DNS") == []


@pytest.mark.parametrize("path", [WG_SERVER, WG_CLIENT, NFT, NGINX_DROPIN, GUIDE, USER_DOC])
def test_templates_and_docs_contain_no_real_wireguard_keys(path):
    text = path.read_text(encoding="utf-8")
    assert not KEY_RE.search(text), f"{path.name}: gerçek görünümlü WireGuard anahtarı"
    for key in ("PrivateKey", "PublicKey"):
        for value in _ini_values(path, key) if path.suffix != ".md" else []:
            assert value.startswith("<") and value.endswith(">"), f"{path.name}: {key} yer tutucu değil"


# ------------------------------------------------------------------------------
# Güvenlik duvarı (nftables)
# ------------------------------------------------------------------------------

def test_nft_defines_match_wireguard_template():
    d = _nft_defines()
    iface = _server_interface()
    assert d["QIT_WG_IF"] == '"wg0"'
    assert d["QIT_WG_PORT"] == _ini_values(WG_SERVER, "ListenPort")[0]
    assert d["QIT_WG_NET"] == str(iface.network)
    assert d["QIT_WG_ADDR"] == str(iface.ip)


def test_nft_input_and_forward_policies_drop():
    text = NFT.read_text(encoding="utf-8")
    assert re.search(r"chain input \{\s*type filter hook input priority filter; policy drop;", text)
    assert re.search(r"chain forward \{\s*type filter hook forward priority filter; policy drop;\s*\}", text)
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    assert "flush ruleset" not in code  # başka tabloları silmez (başlıktaki uyarı yorumu hariç)
    assert re.search(r"^table inet qit_filter\ndelete table inet qit_filter$", code, re.M)


def test_nft_only_wireguard_udp_is_open_outside_tunnel():
    """Arayüz kısıtı olmadan kabul edilen port tam olarak udp 51820 (sahip kararı: SSH yalnız wg0)."""
    public = set()
    for rule in _nft_input_rules():
        if not rule.endswith("accept") and "accept comment" not in rule:
            continue
        if "iifname $QIT_WG_IF" in rule or rule.startswith('iifname "lo"') or rule.startswith("ct state"):
            continue
        m = re.search(r"\b(tcp|udp) dport (\S+)", rule)
        if m:
            public.add((m.group(1), m.group(2)))
        else:
            assert re.search(r"icmp", rule), f"portsuz genel kabul: {rule}"
    assert public == {("udp", "$QIT_WG_PORT")}


def test_nft_nginx_ports_only_from_wireguard_interface_and_8000_never_open():
    rules = _nft_input_rules()
    web = [r for r in rules if re.search(r"dport \{ 80, 443 \}|dport (80|443)\b", r)]
    assert web and all(r.startswith("iifname $QIT_WG_IF ip saddr $QIT_WG_NET ip daddr $QIT_WG_ADDR") for r in web)
    assert not any(re.search(r"\b8000\b", r) for r in rules)
    # Yönetim SSH'ı yalnız wg0'dan, tünel ağından ve sunucu tünel adresine (sahip kararı, #409).
    ssh = [r for r in rules if re.search(r"\bdport 22\b", r)]
    assert ssh and all(r.startswith("iifname $QIT_WG_IF ip saddr $QIT_WG_NET ip daddr $QIT_WG_ADDR") for r in ssh)
    assert "SSH_PUBLIC" not in NFT.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("nft") is None or shutil.which("unshare") is None, reason="nft/unshare yok")
def test_nft_template_passes_syntax_check_in_user_namespace():
    probe = subprocess.run(["unshare", "-rn", "true"], capture_output=True, timeout=30)
    if probe.returncode != 0:
        pytest.skip("kullanıcı ad alanı açılamıyor")
    nft = shutil.which("nft") or "nft"
    result = subprocess.run(["unshare", "-rn", nft, "-c", "-f", str(NFT)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


# ------------------------------------------------------------------------------
# nginx: yalnız tünel adresi ve wg0'dan sonra başlama
# ------------------------------------------------------------------------------

def test_nginx_listens_only_on_wireguard_tunnel_address():
    server_ip = str(_server_interface().ip)
    listens = re.findall(r"^\s*listen\s+([^;]+);", NGINX.read_text(encoding="utf-8"), re.M)
    assert sorted(listens) == sorted([f"{server_ip}:80", f"{server_ip}:443 ssl http2"])
    for value in listens:
        assert not value.startswith(("80", "443", "[::]", "0.0.0.0", "*"))


def test_nginx_rate_limit_stays_per_client_address_single_zone():
    text = NGINX.read_text(encoding="utf-8")
    assert "limit_req_zone $binary_remote_addr zone=qit_pilot_limit:10m rate=5r/s;" in text
    assert "limit_req zone=qit_pilot_limit burst=10 nodelay;" in text
    assert "qit_cred_zone" not in text  # iki bölgeli örnek canlı şablona alınmaz


def test_nginx_dropin_requires_wireguard_unit():
    text = NGINX_DROPIN.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    assert lines == ["[Unit]", "Requires=wg-quick@wg0.service", "After=wg-quick@wg0.service"]


# ------------------------------------------------------------------------------
# Belgeler
# ------------------------------------------------------------------------------

def test_guide_documents_wireguard_section_backup_and_revocation():
    text = GUIDE.read_text(encoding="utf-8")
    assert "## 13. WireGuard ile Erişim" in text
    for needle in ("wg set wg0 peer", "wg syncconf wg0", "QIT_HC_WG_INTERFACE=wg0", "nft -c -f",
                   "qit-nft-rollback", "/etc/wireguard/wg0.conf /etc/nftables.conf", "**koşulmadı**",
                   "sağlayıcı", "`51820/UDP`", "**dışarıya kapalı**", "7461360184"):
        assert needle in text, needle
    # Sahip kararı (#409): SSH kopma riskine karşı sıra — konsol, tünelden SSH denemesi, geri alma zamanlayıcısı,
    # kural yükleme, yeni bağlantıyla doğrulama, zamanlayıcıyı iptal.
    sec = text[text.index("### 13.5"):text.index("### 13.6")]
    order = ["sudo nft list ruleset", "sudo ufw status", "command -v docker", "Sağlayıcı konsolu çalışıyor",
             "ssh <yonetici>@10.80.0.1 'echo", "sudo nft -c -f /etc/nftables.d/qit-wireguard.conf",
             "systemd-run --on-active=300", "sudo nft -f /etc/nftables.d/qit-wireguard.conf",
             "ssh -o ConnectTimeout=5 <yonetici>@<genel adres>", "systemctl stop qit-nft-rollback.timer",
             "sudo systemctl enable nftables"]
    pos = [sec.index(n) for n in order]
    assert pos == sorted(pos), "13.5 adım sırası bozuk"
    # İnceleme notu 1 (#415): /etc/nftables.conf `flush ruleset` ile başlar; elle yükleme ve geri alma yalnız QIT
    # dosyasıyla yapılır, /etc/nftables.conf yalnız açılış içindir ve --now ile etkinleştirilmez.
    commands = [ln.strip() for ln in sec.splitlines() if ln.strip().startswith("sudo ")]
    assert "sudo nft -f /etc/nftables.conf" not in commands
    assert not any("enable --now nftables" in c for c in commands)
    assert "flush ruleset" in sec and "ufw disable" in sec
    nft_header = NFT.read_text(encoding="utf-8").split("define ")[0]
    assert "nft -f /etc/nftables.d/qit-wireguard.conf" in nft_header and "enable --now" not in nft_header
    assert "Kurulumdan ÖNCE" in text[text.index("### 13.2"):text.index("### 13.3")]
    # Sunucu özel anahtarı düz yedek arşivine girmez.
    m = re.search(r"sudo tar .*?chmod 600", text, re.S)
    assert m, "yedek arşivi komutu yok"
    tar = m.group(0)
    assert "server.key" not in tar and "/etc/wireguard/wg0.conf" in tar


def test_user_setup_doc_covers_three_platforms_and_private_key_rule():
    text = USER_DOC.read_text(encoding="utf-8")
    for needle in ("## Windows", "## macOS", "## Linux", "Özel anahtarınızı hiç kimseye göndermeyin",
                   "AllowedIPs = 10.80.0.1/32", "10.80.0.1 pilot.example.internal", "telefonla", "7461360184"):
        assert needle in text, needle
    assert "karar bekliyor" not in text and "önerilen yol" not in text


def test_k2_k4_k5_documents_reflect_wireguard_architecture():
    life = (REPORTS / "K2_ACCOUNT_LIFECYCLE.md").read_text(encoding="utf-8")
    assert "wg set wg0 peer" in life and "7461360184" in life and "[KARAR: dağıtım yolu]" not in life
    notice = (REPORTS / "K2_ACCOUNT_OPENING_NOTICE_DRAFT.md").read_text(encoding="utf-8")
    assert "WireGuard" in notice and "KARAR (#409)" not in notice and "telefonda teyit" in notice
    k4 = (REPORTS / "K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md").read_text(encoding="utf-8")
    assert "Tek NAT IP'den 10 kullanıcı" not in k4
    assert "outside_wireguard_tcp_closed" in k4 and "s3_distinct_tunnel_addresses" in k4
    assert "WireGuard dışından TCP 22, 443 ve 8000 kapalı" in k4
    assert "DRAFT — NOT SEALED" in k4
    k5 = (REPORTS / "K5_PRODUCTION_THREAT_MODEL.md").read_text(encoding="utf-8")
    assert "### T-13 WireGuard erişim katmanı" in k5 and "sahip kararı bekliyor" not in k5.split("### T-13")[1].split("### T-12")[0]
    assert "Dışarıya yalnız UDP 51820 (WireGuard) açık" in k5
    paths = {e["path"] for e in json.loads((REPORTS / "k5/package_paths.json").read_text(encoding="utf-8"))["kayitlar"]}
    for p in (WG_SERVER, WG_CLIENT, NFT, NGINX_DROPIN, USER_DOC, Path(__file__)):
        rel = p.relative_to(ROOT).as_posix()
        assert rel in paths, rel
        assert (ROOT / rel).is_file()
