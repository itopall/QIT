"""K1 (#361): iki bölgeli hız sınırı örneği (VPN SNAT) söz diziminin gerçek nginx'te geçerli olduğunu doğrular."""
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "deploy/pilot/nginx-rate-limit-two-zones.example.conf"
LIVE = ROOT / "deploy/pilot/nginx-qit-pilot.conf"


def test_example_defines_two_zones_and_is_not_wired_into_live_template():
    text = EXAMPLE.read_text(encoding="utf-8")
    assert "zone=qit_cred_zone" in text and "zone=qit_ip_zone" in text
    assert "$http_authorization" in text and "$binary_remote_addr" in text
    assert "qit_cred_zone" not in LIVE.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("nginx") is None, reason="nginx yok")
def test_example_passes_nginx_syntax_check_with_both_limit_req_lines():
    with tempfile.TemporaryDirectory() as tmp:
        conf = Path(tmp) / "nginx.conf"
        conf.write_text(
            f"pid {tmp}/nginx.pid;\nerror_log {tmp}/error.log;\nevents {{}}\n"
            f"http {{\n  access_log off;\n  include {EXAMPLE};\n"
            "  server {\n    listen 127.0.0.1:18099;\n"
            "    limit_req zone=qit_cred_zone burst=10 nodelay;\n"
            "    limit_req zone=qit_ip_zone burst=100 nodelay;\n"
            "    location / { return 204; }\n  }\n}\n", encoding="utf-8")
        result = subprocess.run(["nginx", "-t", "-c", str(conf), "-p", tmp], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
