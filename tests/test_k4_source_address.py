"""#418 — K4 yük aracı: sanal kullanıcı başına ayrı kaynak adres (WireGuard tünel adresi).

Gerçek ağ, sunucu veya WireGuard arayüzü yoktur: HTTP taşıma ve `bind` denetimi enjekte edilir; gerçek taşımanın
`source_address` aktarımı `http.client` bağlantı sınıfı değiştirilerek doğrulanır.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
from pathlib import Path
from typing import Any, Dict, List

import pytest

import scripts.analyze_k4 as ak
import scripts.run_k4_load as rk

REPO = Path(__file__).resolve().parents[1]
K4_DOCS = REPO / "docs" / "reports" / "k4"
RANGE = "10.80.0.200-10.80.0.215"
ENV = {rk.REAL_RUN_ENV_KEY: rk.REAL_RUN_ENV_VALUE}


def make_plan(tmp_path: Path, users: int = 3) -> Path:
    payload = tmp_path / "solve.json"
    payload.write_text('{"problem": "x"}', encoding="utf-8")
    sha = hashlib.sha256(payload.read_bytes()).hexdigest()
    plan = {
        "schema": rk.PLAN_SCHEMA,
        "scenario": "S3",
        "payloads": {"solve": {"path": "solve.json", "sha256": sha}},
        "users": [{"alias": f"u{i:02d}", "actions": [{"label": "page", "method": "GET", "path": "/"}]}
                  for i in range(users)],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def make_creds(tmp_path: Path, users: int = 3) -> Path:
    p = tmp_path / "creds.json"
    p.write_text(json.dumps({f"u{i:02d}": {"username": f"name{i}", "password": f"pw{i}"} for i in range(users)}),
                 encoding="utf-8")
    os.chmod(p, 0o600)
    return p


class RecordingTransport:
    """Eski 5 argümanlı imzayı korur; `source_address` yalnız atandığında ek anahtar sözcük gelir."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def __call__(self, method, url, headers, body, timeout, **kw):
        self.calls.append({"url": url, "kw": dict(kw), "auth": headers.get("Authorization")})
        return 200, [], b'{"status": "ok"}'


class LegacyTransport:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, method, url, headers, body, timeout):  # tam 5 argüman: adressiz koşuda çalışmalı
        self.calls += 1
        return 200, [], b'{"status": "ok"}'


def run_real(tmp_path: Path, extra: List[str], transport, probe=lambda a: None, users: int = 3) -> int:
    plan = make_plan(tmp_path, users)
    return rk.main(["--plan", str(plan), "--credentials-file", str(make_creds(tmp_path, users)), "--authorize-run",
                    "--confirm-real-run", "--base-url", "https://k4.test", "--out-dir", str(tmp_path / "run"),
                    "--expected-plan-sha256", rk.load_plan(plan).sha256, "--run-id", "k4-418", *extra],
                   transport=transport, environ=ENV, address_probe=probe)


def records(tmp_path: Path) -> List[Dict[str, Any]]:
    text = (tmp_path / "run" / "client" / "requests.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


# ---------------------------------------------------------------------------------------
# Adres ayrıştırma ve eşleme
# ---------------------------------------------------------------------------------------

def test_parse_range_list_and_order():
    got = rk.parse_source_addresses(RANGE)
    assert got[0] == "10.80.0.200" and got[-1] == "10.80.0.215" and len(got) == 16
    assert rk.parse_source_addresses("10.80.0.205, 10.80.0.201,10.80.0.202-10.80.0.203") == [
        "10.80.0.205", "10.80.0.201", "10.80.0.202", "10.80.0.203"]


def test_parse_from_file_with_comments(tmp_path):
    f = tmp_path / "addr.txt"
    f.write_text("# K4 yük istemcisi\n10.80.0.200-10.80.0.201  # ilk ikisi\n\n10.80.0.210\n", encoding="utf-8")
    assert rk.parse_source_addresses(str(f)) == ["10.80.0.200", "10.80.0.201", "10.80.0.210"]


@pytest.mark.parametrize("spec", ["", " , ", "10.80.0.999", "bir-iki", "10.80.0.5-10.80.0.1", "0.0.0.0",
                                  "224.0.0.1", "10.80.0.1,10.80.0.1", "10.80.0.1-10.80.0.3,10.80.0.2",
                                  "10.0.0.0-10.0.1.255", "fe80::1"])
def test_parse_rejects_bad_input(spec):
    with pytest.raises(rk.K4GateError):
        rk.parse_source_addresses(spec)


def test_map_is_one_to_one_in_plan_order_and_needs_enough_addresses(tmp_path):
    plan = rk.load_plan(make_plan(tmp_path, 3))
    assert rk.map_source_addresses(plan, rk.parse_source_addresses(RANGE)) == {
        "u00": "10.80.0.200", "u01": "10.80.0.201", "u02": "10.80.0.202"}
    with pytest.raises(rk.K4GateError, match="az"):
        rk.map_source_addresses(plan, ["10.80.0.200", "10.80.0.201"])


# ---------------------------------------------------------------------------------------
# Kuru koşu: eşleme görünür, ağ açılmaz
# ---------------------------------------------------------------------------------------

def test_dry_run_shows_mapping_and_opens_no_socket(tmp_path, monkeypatch, capsys):
    def refuse(*_a, **_k):
        raise AssertionError("kuru koşuda soket açılmamalıydı (bind denetimi dahil)")
    monkeypatch.setattr(socket, "socket", refuse)
    plan = make_plan(tmp_path)
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(make_creds(tmp_path)), "--dry-run",
                  "--source-addresses", RANGE], environ={})
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["mode"] == "DRY_RUN" and out["network"] == "NOT_OPENED"
    assert out["source_addresses"] == {"u00": "10.80.0.200", "u01": "10.80.0.201", "u02": "10.80.0.202"}


def test_dry_run_without_option_output_unchanged(tmp_path, capsys):
    plan = make_plan(tmp_path)
    rk.main(["--plan", str(plan), "--credentials-file", str(make_creds(tmp_path))], environ={})
    assert "source_addresses" not in json.loads(capsys.readouterr().out)


def test_too_few_addresses_refused_in_dry_run(tmp_path, capsys):
    plan = make_plan(tmp_path, 3)
    rc = rk.main(["--plan", str(plan), "--credentials-file", str(make_creds(tmp_path)), "--dry-run",
                  "--source-addresses", "10.80.0.200-10.80.0.201"], environ={})
    assert rc == 2 and "K4 kapısı reddetti" in capsys.readouterr().err


# ---------------------------------------------------------------------------------------
# Gerçek koşu (enjekte taşıma): her kullanıcı kendi adresiyle, kayıtta adres
# ---------------------------------------------------------------------------------------

def test_each_user_sends_from_own_address_and_record_has_it(tmp_path):
    t = RecordingTransport()
    assert run_real(tmp_path, ["--source-addresses", RANGE], t) == 0
    assert sorted(c["kw"]["source_address"] for c in t.calls) == ["10.80.0.200", "10.80.0.201", "10.80.0.202"]
    by_user = {r["user"]: r["source_address"] for r in records(tmp_path)}
    assert by_user == {"u00": "10.80.0.200", "u01": "10.80.0.201", "u02": "10.80.0.202"}
    meta = json.loads((tmp_path / "run" / "client" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["source_addresses"] == by_user


def test_default_behaviour_unchanged_without_option(tmp_path):
    t = LegacyTransport()  # 5 argümanlı eski imza kırılmamalı
    assert run_real(tmp_path, [], t) == 0
    assert t.calls == 3
    assert {r["source_address"] for r in records(tmp_path)} == {None}
    meta = json.loads((tmp_path / "run" / "client" / "run_meta.json").read_text(encoding="utf-8"))
    assert "source_addresses" not in meta


def test_unbindable_address_stops_before_evidence_dir(tmp_path, capsys):
    def probe(addr: str) -> None:
        if addr == "10.80.0.201":
            raise rk.K4GateError(f"kaynak adres bu makinede tanımlı değil: {addr}")
    t = RecordingTransport()
    assert run_real(tmp_path, ["--source-addresses", RANGE], t, probe=probe) == 2
    assert t.calls == [] and not (tmp_path / "run").exists()
    assert "10.80.0.201" in capsys.readouterr().err


def test_probe_bind_rejects_foreign_address_without_connecting():
    # TEST-NET-1 (RFC 5737) bu makinede tanımlı olamaz: bind EADDRNOTAVAIL ile reddedilir, paket gitmez.
    with pytest.raises(rk.K4GateError, match="tanımlı değil"):
        rk.probe_bind("192.0.2.1")
    rk.probe_bind("127.0.0.1")  # yerel adres bağlanabilir


def test_real_transport_passes_source_address_to_connection(monkeypatch):
    seen: Dict[str, Any] = {}

    class FakeConn:
        def __init__(self, host, port, **kwargs):
            seen["kwargs"] = kwargs

        def request(self, *a, **k):
            pass

        def getresponse(self):
            class R:
                status = 200

                def read(self):
                    return b"{}"

                def getheaders(self):
                    return []
            return R()

        def close(self):
            pass

    monkeypatch.setattr(rk.http.client, "HTTPSConnection", FakeConn)
    tr = rk.make_http_transport()
    tr("GET", "https://k4.test/", {}, None, 5.0, source_address="10.80.0.203")
    assert seen["kwargs"]["source_address"] == ("10.80.0.203", 0)
    tr("GET", "https://k4.test/", {}, None, 5.0)
    assert "source_address" not in seen["kwargs"]


def test_secrets_not_in_new_fields(tmp_path):
    run_real(tmp_path, ["--source-addresses", RANGE], RecordingTransport())
    blob = (tmp_path / "run" / "client" / "requests.jsonl").read_text(encoding="utf-8")
    assert "pw0" not in blob and "name0" not in blob and "Authorization" not in blob


# ---------------------------------------------------------------------------------------
# analyze_k4: S3 kullanıcı ↔ adres bire bir
# ---------------------------------------------------------------------------------------

def rec(user: str, addr: Any, seq: int = 0) -> Dict[str, Any]:
    return {"scenario": "S3", "label": "page", "http_status": 200, "seq": seq, "latency_ms": 50.0,
            "t_start_mono": 0.0, "t_end_mono": 1.0, "user": user, "error_code": None, "result_status": None,
            "client_error": None, "source_address": addr}


def s3_check(recs):
    c = ak.s3_source_address_check(recs)
    assert c["check"] == "source_address_per_user"
    return c


def test_s3_one_to_one_passes():
    recs = [rec(f"u{i:02d}", f"10.80.0.{200 + i}", i) for i in range(10)] + [rec("u00", "10.80.0.200", 99)]
    c = s3_check(recs)
    assert c["verdict"] == "PASS" and c["detail"] == {"users": 10, "distinct_addresses": 10}


def test_s3_no_recorded_address_is_inconclusive():
    assert s3_check([rec(f"u{i:02d}", None, i) for i in range(10)])["verdict"] == "INCONCLUSIVE"
    assert s3_check([rec("u00", "", 0)])["verdict"] == "INCONCLUSIVE"
    assert s3_check([])["verdict"] == "INCONCLUSIVE"


def test_s3_one_missing_user_is_inconclusive():
    recs = [rec(f"u{i:02d}", f"10.80.0.{200 + i}", i) for i in range(9)] + [rec("u09", None, 9)]
    c = s3_check(recs)
    assert c["verdict"] == "INCONCLUSIVE" and c["detail"]["source_address_missing_for_users"] == ["u09"]


def test_s3_shared_address_or_multiple_addresses_inconclusive():
    shared = [rec("u00", "10.80.0.200", 0), rec("u01", "10.80.0.200", 1)]
    c = s3_check(shared)
    assert c["verdict"] == "INCONCLUSIVE" and c["detail"]["addresses_shared_by_users"] == ["10.80.0.200"]
    multi = [rec("u00", "10.80.0.200", 0), rec("u00", "10.80.0.201", 1)]
    c = s3_check(multi)
    assert c["verdict"] == "INCONCLUSIVE" and c["detail"]["users_with_multiple_addresses"] == ["u00"]


def test_s3_scenario_verdict_is_inconclusive_without_addresses_even_if_nginx_clean():
    th = json.loads((K4_DOCS / "thresholds.draft.json").read_text(encoding="utf-8"))
    recs = [rec(f"u{i:02d}", None, i) for i in range(10)]
    checks = ak.eval_s3(recs, [], [], [{"status": 200, "upstream_status": "200"}], th)
    by_name = {c["check"]: c["verdict"] for c in checks}
    assert by_name["source_address_per_user"] == "INCONCLUSIVE" and by_name["nginx_429"] == "PASS"


# ---------------------------------------------------------------------------------------
# nginx `$remote_addr` ↔ istemci `source_address` otomatik karşılaştırması (#372)
# ---------------------------------------------------------------------------------------

def rid_rec(user: str, addr: Any, seq: int) -> Dict[str, Any]:
    r = rec(user, addr, seq)
    r["request_id"] = f"rid{seq:03d}"
    return r


def nginx_row(seq: int, addr: Any) -> Dict[str, Any]:
    row: Dict[str, Any] = {"status": 200, "upstream_status": "200", "request_id": f"rid{seq:03d}"}
    if addr is not None:
        row["remote_addr"] = addr
    return row


def test_nginx_address_check_passes_when_every_request_matches_its_source():
    recs = [rid_rec(f"u{i:02d}", f"10.80.0.{200 + i}", i) for i in range(10)]
    nginx = [nginx_row(i, f"10.80.0.{200 + i}") for i in range(10)]
    c = ak.s3_nginx_address_check(recs, nginx)
    assert c["check"] == "nginx_remote_addr_matches_source"
    assert c["verdict"] == "PASS" and c["detail"] == {"checked": 10, "distinct_nginx_addresses": 10}


def test_nginx_address_check_fails_when_nat_collapses_addresses():
    recs = [rid_rec(f"u{i:02d}", f"10.80.0.{200 + i}", i) for i in range(3)]
    nginx = [nginx_row(i, "10.80.0.1") for i in range(3)]
    c = ak.s3_nginx_address_check(recs, nginx)
    assert c["verdict"] == "FAIL" and len(c["detail"]["mismatched"]) == 3


def test_nginx_address_check_fails_on_single_mismatch_even_with_incomplete_records():
    recs = [rid_rec("u00", "10.80.0.200", 0), rid_rec("u01", "10.80.0.201", 1), rid_rec("u02", None, 2)]
    nginx = [nginx_row(0, "10.80.0.200"), nginx_row(1, "10.80.0.250"), nginx_row(2, "10.80.0.202")]
    c = ak.s3_nginx_address_check(recs, nginx)
    assert c["verdict"] == "FAIL"
    assert c["detail"]["mismatched"] == [{"seq": 1, "source_address": "10.80.0.201", "remote_addr": "10.80.0.250"}]
    assert c["detail"]["source_address_missing_seq"] == [2]


@pytest.mark.parametrize("recs,nginx,key", [
    ([rid_rec("u00", "10.80.0.200", 0)], [], "not_in_nginx_seq"),
    ([rid_rec("u00", "10.80.0.200", 0)], [nginx_row(0, None)], "nginx_remote_addr_missing_seq"),
    ([rid_rec("u00", None, 0)], [nginx_row(0, "10.80.0.200")], "source_address_missing_seq"),
])
def test_nginx_address_check_is_inconclusive_when_evidence_is_incomplete(recs, nginx, key):
    c = ak.s3_nginx_address_check(recs, nginx)
    assert c["verdict"] == "INCONCLUSIVE" and c["detail"][key] == [0]


def test_nginx_address_check_missing_inputs():
    assert ak.s3_nginx_address_check([rid_rec("u00", "10.80.0.200", 0)], None)["verdict"] == "INCONCLUSIVE"
    assert ak.s3_nginx_address_check([rec("u00", "10.80.0.200", 0)], [])["verdict"] == "INCONCLUSIVE"


def test_text_log_parser_keeps_remote_addr(tmp_path: Path):
    log = tmp_path / "access.log"
    log.write_text('10.80.0.203 - u03 [05/Dec/2026:21:00:00 +0300] "GET / HTTP/1.1" 200 12 "-" "k4" '
                   'rt=0.004 us=200 rid=abc\n', encoding="utf-8")
    assert ak.parse_nginx_text(log)[0]["remote_addr"] == "10.80.0.203"


def test_s3_scenario_includes_nginx_address_check():
    th = json.loads((K4_DOCS / "thresholds.draft.json").read_text(encoding="utf-8"))
    recs = [rid_rec(f"u{i:02d}", f"10.80.0.{200 + i}", i) for i in range(10)]
    nginx = [nginx_row(i, f"10.80.0.{200 + i}") for i in range(10)]
    by_name = {c["check"]: c["verdict"] for c in ak.eval_s3(recs, [], [], nginx, th)}
    assert by_name["nginx_remote_addr_matches_source"] == "PASS"
    assert by_name["source_address_per_user"] == "PASS" and by_name["nginx_429"] == "PASS"
