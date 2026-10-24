"""Task 27C-A import, session and decision acceptance gates."""
from __future__ import annotations

import csv
import asyncio
import hashlib
import io
import json
import os
import resource
import stat
import sys
import uuid
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from qit_solver.api import app
from qit_solver import api
from qit_solver.business.production_v2 import Budget, HEADERS, V2Error, import_v2, template_bytes_v2
from qit_solver.business.production_v2_snapshots import SnapshotError, SnapshotStore, canonical_bytes
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import SchedulingCandidate, ScheduledJob, validate_scheduling_candidate


@pytest.fixture(autouse=True)
def isolate_snapshot_store(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())


KINDS = ("machines", "jobs", "calendar", "metadata")


def csv_files():
    return {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in KINDS}


def http_files(files=None):
    return {kind: (name, data) for kind, (name, data) in (files or csv_files()).items()}


def xlsx_bytes(edit=None):
    book = load_workbook(io.BytesIO(template_bytes_v2("excel")))
    if edit:
        edit(book)
    out = io.BytesIO(); book.save(out)
    return out.getvalue()


def replace_csv(files, kind, rows):
    files = dict(files)
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\n").writerows(rows)
    files[kind] = (kind + ".csv", out.getvalue().encode())
    return files


def preview(client, files=None):
    return client.post("/v1/business/production/preview", files=http_files(files))


def approve(client, data):
    return client.post("/v1/business/production/approve", json={
        "preview_id": data["preview_id"], "canonical_sha256": data["canonical_sha256"]})


def test_a01_a03_csv_xlsx_canonical_equality_and_roundtrip():
    csv_data = import_v2(csv_files())
    xlsx_data = import_v2({"workbook": ("sample.xlsx", xlsx_bytes())})
    assert csv_data["canonical_problem"] == xlsx_data["canonical_problem"]
    problem = csv_data["canonical_problem"]
    assert problem["machine_calendars"]["M1"] == {"available": [[0, 10]], "maintenance": [[4, 5]]}
    assert problem["horizon"] == 10 and problem["time_unit"] == "minute"
    assert parse_problem_dict(problem).to_dict() == problem
    assert hashlib.sha256(canonical_bytes(problem)).digest() == hashlib.sha256(canonical_bytes(xlsx_data["canonical_problem"])).digest()


def test_a04_a05_a06_a21_a22_preview_approval_ownership_replay_and_stale():
    with TestClient(app, base_url="http://127.0.0.1") as client, TestClient(app, base_url="http://127.0.0.1") as other:
        first = preview(client); assert first.status_code == 200
        old = first.json()
        assert len(old["preview_id"]) >= 43 and len(old["canonical_sha256"]) == 64
        assert approve(other, old).json()["error"]["code"] == "PREVIEW_OWNER_MISMATCH"
        wrong = client.post("/v1/business/production/approve", json={
            "preview_id": old["preview_id"], "canonical_sha256": "0" * 64})
        assert wrong.status_code == 409 and wrong.json()["error"]["code"] == "PREVIEW_DIGEST_MISMATCH"
        second = preview(client); assert second.status_code == 200
        assert approve(client, old).json()["error"]["code"] == "PREVIEW_STALE"
        current = second.json()
        accepted = approve(client, current); assert accepted.status_code == 200
        assert approve(client, current).json()["error"]["code"] == "PREVIEW_USED"
        aid = accepted.json()["approval_id"]
        assert other.post("/v1/business/production/decision/solve", json={"approval_id": aid}).json()["error"]["code"] == "APPROVAL_OWNER_MISMATCH"
        solved = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": "exact_reference"})
        assert solved.status_code == 200
        assert solved.json()["problem"] == current["canonical_problem"]
        assert client.post("/v1/business/production/invalidate").status_code == 200
        assert client.post("/v1/business/production/decision/solve", json={"approval_id": aid}).json()["error"]["code"] == "APPROVAL_STALE"


def test_a05_initial_invalidate_establishes_session_before_first_preview():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/business/production/invalidate")
        assert response.status_code == 200
        assert "qit_production_v2" in client.cookies
        assert "httponly" in response.headers["set-cookie"].lower()
        assert "samesite=strict" in response.headers["set-cookie"].lower()
        first = preview(client).json()
        second = preview(client).json()
        assert approve(client, first).json()["error"]["code"] == "PREVIEW_STALE"
        assert approve(client, second).status_code == 200


def test_a05_a22_clock_expiry_restart_and_generation():
    now = [1000.0]
    store = SnapshotStore(clock=lambda: now[0])
    p = {"problem_type": "parallel_machine_scheduling", "jobs": ["J"], "machines": ["M"]}
    gen = store.invalidate("s")
    first = store.create("s", p, generation=gen)
    store.invalidate("s")
    with pytest.raises(SnapshotError, match="") as exc:
        store.create("s", p, generation=gen)
    assert exc.value.code == "PREVIEW_STALE"
    gen = store.invalidate("s")
    second = store.create("s", p, generation=gen)
    now[0] += 300
    with pytest.raises(SnapshotError) as exc:
        store.approve("s", second["preview_id"], second["canonical_sha256"])
    assert exc.value.code == "PREVIEW_EXPIRED"
    store2 = SnapshotStore(clock=lambda: now[0])
    with pytest.raises(SnapshotError) as exc:
        store2.approve("s", first["preview_id"], first["canonical_sha256"])
    assert exc.value.code == "PREVIEW_NOT_FOUND"
    third = store.create("s", p)
    approved = store.approve("s", third["preview_id"], third["canonical_sha256"])
    now[0] += 1800
    with pytest.raises(SnapshotError) as exc:
        store.approved("s", approved["approval_id"])
    assert exc.value.code == "APPROVAL_EXPIRED"


@pytest.mark.parametrize("kind,rows,code", [
    ("metadata", [["schema_version", "horizon", "time_unit"]], "INVALID_IMPORT_SCHEMA"),
    ("metadata", [["schema_version", "horizon", "time_unit"], ["3", "10", "minute"]], "INVALID_IMPORT_SCHEMA"),
    ("metadata", [["schema_version", "horizon", "time_unit"], ["2", "10", "minute"], ["2", "10", "minute"]], "INVALID_IMPORT_SCHEMA"),
    ("machines", [["name"], ["M1"], ["m1"]], "INVALID_IMPORT_CELL"),
    ("calendar", [["machine_id", "window_type", "start", "end"], ["X", "available", "0", "1"]], "INVALID_IMPORT_CELL"),
    ("calendar", [["machine_id", "window_type", "start", "end"], ["M1", "available", "0", "4"], ["M1", "available", "3", "5"]], "INVALID_IMPORT_CELL"),
    ("calendar", [["machine_id", "window_type", "start", "end"], ["M1", "maintenance", "4", "5"]], "INVALID_IMPORT_CELL"),
])
def test_a14_a16_invalid_records_are_atomic(kind, rows, code):
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = preview(client, replace_csv(csv_files(), kind, rows))
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == code and body["canonical_problem"] is None
        assert body["issues"][0]["file"]
        assert body["issues"][0]["row"] is not None or kind == "metadata"


@pytest.mark.parametrize("token", ["9007199254740992", "1.5", "1e3", "-1", "NaN", "Infinity", "01", "+1"])
def test_a19_csv_numeric_rejection(token):
    files = replace_csv(csv_files(), "metadata", [["schema_version", "horizon", "time_unit"], ["2", token, "minute"]])
    with pytest.raises(V2Error) as exc:
        import_v2(files)
    assert exc.value.code == "INVALID_IMPORT_CELL" and exc.value.issue["column"] == "horizon"


def test_a19_xlsx_numeric_precision_text_and_formula():
    def big_numeric(book): book["metadata"]["B2"] = 9007199254740991
    with pytest.raises(V2Error) as exc:
        import_v2({"workbook": ("x.xlsx", xlsx_bytes(big_numeric))})
    assert exc.value.code == "XLSX_NUMERIC_PRECISION"
    def big_text(book): book["metadata"]["B2"] = "9007199254740991"
    data = import_v2({"workbook": ("x.xlsx", xlsx_bytes(big_text))})
    assert data["canonical_problem"]["horizon"] == 9007199254740991
    csv_big = replace_csv(csv_files(), "metadata", [["schema_version", "horizon", "time_unit"],
                                                     ["2", "9007199254740991", "minute"]])
    assert import_v2(csv_big)["canonical_problem"] == data["canonical_problem"]
    def fifteen_digits(book): book["metadata"]["B2"] = 999999999999999
    assert import_v2({"workbook": ("x.xlsx", xlsx_bytes(fifteen_digits))})["canonical_problem"]["horizon"] == 999999999999999
    for value in (True, "=1+1", 1.5):
        def edit(book): book["calendar"]["C2"] = value
        with pytest.raises(V2Error):
            import_v2({"workbook": ("x.xlsx", xlsx_bytes(edit))})


def test_a09_a10_empty_calendar_and_independent_validator():
    files = replace_csv(csv_files(), "calendar", [["machine_id", "window_type", "start", "end"]])
    p = parse_problem_dict(import_v2(files)["canonical_problem"])
    assert all(not c["available"] for c in p.machine_calendars.values())
    original = parse_problem_dict(import_v2(csv_files())["canonical_problem"])
    report = validate_scheduling_candidate(original, SchedulingCandidate(
        [ScheduledJob("J1", "M1", 3, 5)], "independent", reported_makespan=5))
    assert report.validation_status != "VALID"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        d = preview(client, files).json(); aid = approve(client, d).json()["approval_id"]
        exact = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": "exact_reference"})
        heuristic = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": "classical_heuristic"})
        assert exact.status_code == heuristic.status_code == 422
        assert exact.json()["error"]["code"] == "NO_FEASIBLE_SCHEDULE"
        assert heuristic.json()["error"]["code"] == "HEURISTIC_NO_SCHEDULE"


def test_a13_duplicate_multipart_and_wrong_structure():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        files = [(k, (name, data)) for k, (name, data) in csv_files().items()]
        response = client.post("/v1/business/production/preview", files=files + [files[1]])
        assert response.status_code == 400 and response.json()["code"] == "INVALID_IMPORT"
        assert response.json()["issues"][0]["row"] is None


def test_a13_duplicate_jobs_in_handcrafted_raw_multipart():
    boundary = b"qit-27ca-acceptance-boundary"
    body = bytearray()
    for key, (filename, data) in [*csv_files().items(), ("jobs", csv_files()["jobs"])]:
        body.extend(b"--" + boundary + b"\r\n")
        body.extend(f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'.encode())
        body.extend(b"Content-Type: text/csv\r\n\r\n")
        body.extend(data + b"\r\n")
    body.extend(b"--" + boundary + b"--\r\n")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        result = client.post("/v1/business/production/preview", content=bytes(body),
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary.decode()})
        assert result.status_code == 400
        assert result.json()["code"] == "INVALID_IMPORT"
        assert result.json()["canonical_problem"] is None


@pytest.mark.parametrize("kind", list(HEADERS))
@pytest.mark.parametrize("variant", ["missing", "extra", "reordered", "duplicate"])
def test_a14_each_table_header_shape(kind, variant):
    header = list(HEADERS[kind])
    if variant == "missing": header.pop()
    elif variant == "extra": header.append("extra")
    elif variant == "reordered": header = list(reversed(header)) if len(header) > 1 else ["other"]
    else: header = header + [header[0]]
    with TestClient(app, base_url="http://127.0.0.1") as client:
        result = preview(client, replace_csv(csv_files(), kind, [header]))
        assert result.status_code == 422
        assert result.json()["code"] == "INVALID_IMPORT_SCHEMA"
        assert result.json()["canonical_problem"] is None
        assert result.json()["issues"][0]["file"] == f"{kind}.csv"


def test_a17_a18_real_file_body_text_zip_member_limits():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        files = csv_files(); files["machines"] = ("machines.csv", b"x" * 2_000_001)
        assert preview(client, files).status_code == 413
        files = {k: (k + ".csv", b"x" * 1_300_000) for k in KINDS}
        r = preview(client, files)
        assert r.status_code == 413 and r.json()["code"] == "IMPORT_BODY_LIMIT"
    files = replace_csv(csv_files(), "machines", [["name"], ["X" * 4097]])
    with pytest.raises(V2Error) as exc: import_v2(files)
    assert exc.value.status == 413 and exc.value.code == "IMPORT_TEXT_LIMIT"
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as z:
        for i in range(129): z.writestr(f"x{i}", "a")
    with pytest.raises(V2Error) as exc: import_v2({"workbook": ("x.xlsx", data.getvalue())})
    assert exc.value.code == "IMPORT_ZIP_LIMIT"
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as z:
        z.writestr("x", "a"); z.writestr("x", "b")
    with pytest.raises(V2Error) as exc: import_v2({"workbook": ("x.xlsx", data.getvalue())})
    assert exc.value.code == "INVALID_XLSX_ARCHIVE"


def test_a17_2048_interval_and_8976_cell_boundary():
    machines = [f"M{i:03d}" for i in range(128)]
    rows = {
        "machines": [["name"]] + [[m] for m in machines],
        "jobs": [["name", "processing_times", "eligible_machines", "release_time", "due_date"]],
        "calendar": [["machine_id", "window_type", "start", "end"]],
        "metadata": [["schema_version", "horizon", "time_unit"], ["2", "100", "minute"]],
    }
    for i in range(128):
        rows["jobs"].append([f"J{i:03d}", json.dumps({m: 1 for m in machines}, separators=(",", ":")),
                             ",".join(machines), "0", ""])
    for i in range(2048):
        rows["calendar"].append([machines[i % 128], "available", str((i // 128) * 2), str((i // 128) * 2 + 1)])
    files = csv_files()
    for kind, table in rows.items():
        files = replace_csv(files, kind, table)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        result = preview(client, files)
        assert result.status_code == 200
        assert result.json()["counts"] == {"machines": 128, "jobs": 128, "calendar": 2048}
    rows["calendar"].append([machines[0], "available", "32", "33"])
    files = replace_csv(files, "calendar", rows["calendar"])
    with pytest.raises(V2Error) as exc:
        import_v2(files)
    assert exc.value.status == 413 and exc.value.code == "IMPORT_ROW_LIMIT"


def test_a17_snapshot_capacity_and_tombstone_ceiling():
    store = SnapshotStore()
    for i in range(7):
        store.create(f"session-{i}", {"value": i})
    assert len(store.active) == 7
    store.create("session-7", {"value": 7})
    assert len(store.active) == 8
    with pytest.raises(SnapshotError) as exc:
        store.create("session-8", {"value": 8})
    assert exc.value.status == 413 and exc.value.code == "SNAPSHOT_CAPACITY"
    for i in range(8): store.invalidate(f"session-{i}")
    for i in range(63):
        store.create("single", {"value": i}); store.invalidate("single")
    assert len(store.tombstones) == 64  # Eight previous sessions and 63 new records, oldest evicted.
    oldest = next(iter(store.tombstones))
    store.create("single", {"value": 63}); store.invalidate("single")
    assert len(store.tombstones) == 64 and oldest not in store.tombstones
    for i in range(80):
        store.create("single", {"value": i}); store.invalidate("single")
    assert len(store.tombstones) <= 64


def test_a18_zip_member_count_below_equal_above_with_real_xlsx():
    source = template_bytes_v2("excel")
    with ZipFile(io.BytesIO(source)) as original:
        members = [(info.filename, original.read(info.filename)) for info in original.infolist()]
    for count in (127, 128, 129):
        out = io.BytesIO()
        with ZipFile(out, "w", ZIP_STORED) as archive:
            for name, payload in members:
                archive.writestr(name, payload)
            for i in range(count - len(members)):
                archive.writestr(f"padding/{i}", b"x")
        assert len(out.getvalue()) < 2_000_000
        if count <= 128:
            assert import_v2({"workbook": ("x.xlsx", out.getvalue())})["valid"]
        else:
            with pytest.raises(V2Error) as exc:
                import_v2({"workbook": ("x.xlsx", out.getvalue())})
            assert exc.value.status == 413 and exc.value.code == "IMPORT_ZIP_LIMIT"


def test_a17_exact_cell_text_and_file_thresholds():
    budget = Budget()
    for _ in range(8976): budget.cell(None, {"file": "test"})
    assert budget.cells == 8976
    with pytest.raises(V2Error) as exc: budget.cell(None, {"file": "test"})
    assert exc.value.code == "IMPORT_CELL_LIMIT"
    budget = Budget(); budget.cell("x" * 4096, {"file": "test"})
    with pytest.raises(V2Error) as exc: budget.cell("x" * 4097, {"file": "test"})
    assert exc.value.code == "IMPORT_TEXT_LIMIT"
    budget = Budget()
    for _ in range(488): budget.cell("x" * 4096, {"file": "test"})
    assert budget.text == 1_998_848
    with pytest.raises(V2Error) as exc: budget.cell("x" * 4096, {"file": "test"})
    assert exc.value.code == "IMPORT_TEXT_LIMIT"
    for size, expected in ((1_999_999, None), (2_000_000, None), (2_000_001, "IMPORT_FILE_LIMIT")):
        files = csv_files(); files["machines"] = ("machines.csv", b"x" * size)
        with pytest.raises(V2Error) as exc: import_v2(files)
        assert exc.value.code == expected if expected else exc.value.code != "IMPORT_FILE_LIMIT"


def test_a18_expanded_zip_member_ratio_crc_and_fake_dimension():
    noise = os.urandom(100_000)
    for payloads in ((b"A" * 8_100_000 + noise,),
                     (b"A" * 6_100_000 + noise, b"B" * 6_100_000 + noise),
                     (b"A" * 500_000,)):
        out = io.BytesIO()
        with ZipFile(out, "w", ZIP_DEFLATED) as archive:
            for i, payload in enumerate(payloads): archive.writestr(f"p{i}", payload)
        with pytest.raises(V2Error) as exc: import_v2({"workbook": ("x.xlsx", out.getvalue())})
        assert exc.value.code == "IMPORT_ZIP_LIMIT"
    source = template_bytes_v2("excel")
    output = io.BytesIO()
    with ZipFile(io.BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as modified:
        for info in original.infolist():
            raw = original.read(info.filename)
            if info.filename == "xl/worksheets/sheet3.xml":
                raw = raw.replace(b'A1:D4', b'A1:D1000000')
            modified.writestr(info.filename, raw)
    with pytest.raises(V2Error) as exc: import_v2({"workbook": ("x.xlsx", output.getvalue())})
    assert exc.value.code in ("IMPORT_ROW_LIMIT", "INVALID_XLSX_ARCHIVE")


def test_a18_zip_crc_traversal_symlink_and_encryption_flags():
    for name, mode, encrypted in (("../escape", 0, False),
                                  ("link", stat.S_IFLNK | 0o777, False),
                                  ("encrypted", 0, True)):
        out = io.BytesIO()
        with ZipFile(out, "w", ZIP_STORED) as archive:
            info = ZipInfo(name)
            info.external_attr = mode << 16
            archive.writestr(info, b"payload")
        data = bytearray(out.getvalue())
        if encrypted:
            # General-purpose flag bit 0 in the local and central headers.
            for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
                pos = data.index(signature)
                data[pos + offset] |= 1
        with pytest.raises(V2Error) as exc:
            import_v2({"workbook": ("x.xlsx", bytes(data))})
        assert exc.value.code == "INVALID_XLSX_ARCHIVE"

    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_STORED) as archive:
        archive.writestr("crc-member", b"CRC-PAYLOAD")
    data = bytearray(out.getvalue())
    pos = data.index(b"CRC-PAYLOAD")
    data[pos] = ord("X")
    with pytest.raises(V2Error) as exc:
        import_v2({"workbook": ("x.xlsx", bytes(data))})
    assert exc.value.code == "INVALID_XLSX_ARCHIVE"


@pytest.mark.parametrize("program,expected", [
    ("import time;time.sleep(30)", "IMPORT_RESOURCE_LIMIT"),
    ("a=bytearray(600*1024*1024)", "IMPORT_RESOURCE_LIMIT"),
    ("while True: pass", "IMPORT_RESOURCE_LIMIT"),
])
def test_a18_real_worker_wall_memory_cpu_limits_keep_api_alive(monkeypatch, program, expected):
    from qit_solver.business import production_v2_execution as execution
    actual = asyncio.create_subprocess_exec
    workers = []

    async def replacement(*_args, **kwargs):
        worker = await actual(sys.executable, "-c", program, **kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", replacement)

    async def run():
        with pytest.raises(execution.ImportFailure) as exc:
            await execution.import_isolated({})
        assert exc.value.code == expected and exc.value.status == 413

    asyncio.run(run())
    assert len(workers) == 1 and workers[0].returncode is not None
    with pytest.raises(ProcessLookupError):
        os.kill(workers[0].pid, 0)
    assert execution._active is False
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health").status_code == 200


def test_a18_single_concurrent_import_slot(monkeypatch):
    from qit_solver.business import production_v2_execution as execution
    actual = asyncio.create_subprocess_exec

    async def replacement(*_args, **kwargs):
        return await actual(sys.executable, "-c", "import time;time.sleep(30)", **kwargs)

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", replacement)

    async def run():
        first = asyncio.create_task(execution.import_isolated({}))
        for _ in range(100):
            if execution._active: break
            await asyncio.sleep(.01)
        with pytest.raises(execution.ImportFailure) as exc:
            await execution.import_isolated({})
        assert exc.value.status == 429 and exc.value.code == "IMPORT_BUSY"
        first.cancel()
        await asyncio.gather(first, return_exceptions=True)
        assert not execution._active

    asyncio.run(run())


def test_a07_a08_a20_a24_decision_compare_scenario_export_and_model():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        d = preview(client).json(); aid = approve(client, d).json()["approval_id"]
        base = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": "exact_reference"})
        assert base.status_code == 200 and base.json()["analysis"]["validation_status"] == "VALID"
        problem = d["canonical_problem"]
        oracle = min(start + duration for machine, duration in problem["processing_times"]["J1"].items()
                     for start in range(problem["horizon"] - duration + 1)
                     if any(left <= start and start + duration <= right
                            for left, right in problem["machine_calendars"][machine]["available"])
                     and not any(start < right and left < start + duration
                                 for left, right in problem["machine_calendars"][machine]["maintenance"]))
        assert base.json()["analysis"]["objective_value"] == oracle == 2
        heuristic = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": "classical_heuristic"})
        assert heuristic.status_code == 200 and heuristic.json()["analysis"]["validation_status"] == "VALID"
        comp = client.post("/v1/business/production/decision/compare", json={"approval_id": aid})
        assert comp.status_code == 200 and comp.json()["problem"] == d["canonical_problem"]
        operation_id = str(uuid.uuid4())
        scenario = client.post("/v1/business/production/decision/scenario", json={"approval_id": aid,
            "operation_id": operation_id,
            "solver": "exact_reference", "operation": {"type": "machine_unavailable", "machine": "M2"}})
        assert scenario.status_code == 200 and scenario.json()["impact"]["outcome"] in ("FEASIBLE", "PROVEN_INFEASIBLE")
        exported = client.post("/v1/business/production/decision/export", json={"approval_id": aid, "scenario": True,
            "operation_id": operation_id})
        assert exported.status_code == 200 and exported.json()["baseline"]["problem"] == d["canonical_problem"]
        assert scenario.json()["operation_id"] == exported.json()["operation_id"] == operation_id
        assert parse_problem_dict(exported.json()["baseline"]["problem"]).to_dict() == d["canonical_problem"]
        bad = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "problem": {}})
        assert bad.status_code == 400


def test_a11_a12_a23_v1_is_unchanged_and_v2_does_not_downgrade():
    from qit_solver.business.production_import import template_bytes
    with TestClient(app, base_url="http://127.0.0.1") as client:
        files = {k: (k + ".csv", template_bytes(k)) for k in ("machines", "jobs")}
        result = client.post("/v1/business/production/import", files=files)
        assert result.status_code == 200 and "canonical_problem" not in result.json()
        assert client.get("/v1/business/production/template/machines").content == template_bytes("machines")
        workbook = load_workbook(io.BytesIO(client.get("/v1/business/production/template/excel").content))
        assert workbook.sheetnames == ["machines", "jobs"]
        v2 = client.post("/v1/business/production/import", files=http_files())
        assert v2.status_code in (400, 422)


def test_a09_maintenance_consumes_all_available_time():
    rows = [["machine_id", "window_type", "start", "end"],
            ["M1", "available", "0", "10"], ["M1", "maintenance", "0", "10"],
            ["M2", "available", "0", "10"], ["M2", "maintenance", "0", "10"]]
    files = replace_csv(csv_files(), "calendar", rows)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        data = preview(client, files)
        assert data.status_code == 200
        aid = approve(client, data.json()).json()["approval_id"]
        for solver, code in (("exact_reference", "NO_FEASIBLE_SCHEDULE"),
                             ("classical_heuristic", "HEURISTIC_NO_SCHEDULE")):
            result = client.post("/v1/business/production/decision/solve", json={"approval_id": aid, "solver": solver})
            assert result.status_code == 422 and result.json()["error"]["code"] == code


@pytest.mark.parametrize("rows,valid", [
    (["M1,available,0,2", "M1,available,2,5", "M1,maintenance,2,4", "M2,available,0,10"], True),
    (["M1,available,0,2", "M1,available,2,5", "M1,maintenance,1,3"], False),
    (["M1,available,0,2", "M1,available,0,2"], False),
    (["M1,available,2,5", "M1,available,0,2"], False),
    (["M1,available,-1,2"], False),
    (["M1,available,2,2"], False),
    (["M1,available,3,2"], False),
    (["M1,available,0,2", "M1,maintenance,2,4"], False),
])
def test_a10_a16_half_open_and_invalid_intervals(rows, valid):
    table = [["machine_id", "window_type", "start", "end"]] + [x.split(",") for x in rows]
    files = replace_csv(csv_files(), "calendar", table)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        result = preview(client, files)
        assert result.status_code == (200 if valid else 422)
        if valid:
            assert result.json()["canonical_problem"]["machine_calendars"]["M1"] == {
                "available": [[0, 2], [2, 5]], "maintenance": [[2, 4]]}
        else:
            assert result.json()["code"] == "INVALID_IMPORT_CELL"
            assert result.json()["canonical_problem"] is None
            if len(rows) == 2 and rows[0].startswith("M1,available") and rows[1].startswith("M1,available"):
                assert "satır: 2" in result.json()["issues"][0]["message"]


def test_a10_boundary_job_independent_candidate_validation():
    files = replace_csv(csv_files(), "calendar", [["machine_id", "window_type", "start", "end"],
        ["M1", "available", "0", "2"], ["M1", "available", "2", "5"],
        ["M1", "maintenance", "2", "4"], ["M2", "available", "0", "10"]])
    files = replace_csv(files, "jobs", [["name", "processing_times", "eligible_machines", "release_time", "due_date"],
        ["J1", '{"M1":1}', "M1", "0", ""]])
    problem = parse_problem_dict(import_v2(files)["canonical_problem"])
    for start, expected in ((1, "VALID"), (2, "INVALID"), (4, "VALID")):
        candidate = SchedulingCandidate([ScheduledJob("J1", "M1", start, start + 1)],
                                        "independent", reported_makespan=start + 1)
        report = validate_scheduling_candidate(problem, candidate)
        assert report.validation_status == expected


@pytest.mark.parametrize("kind,rows", [
    ("machines", [["name", "extra"], ["M1", "x"]]),
    ("machines", [["other"], ["M1"]]),
    ("jobs", [["name", "eligible_machines", "processing_times", "release_time", "due_date"]]),
    ("jobs", [["name", "name", "eligible_machines", "release_time", "due_date"]]),
    ("calendar", [["machine_id", "window_type", "start"]]),
    ("metadata", [["schema_version", "time_unit", "horizon"], ["2", "minute", "10"]]),
])
def test_a14_all_table_headers_are_atomic(kind, rows):
    with TestClient(app, base_url="http://127.0.0.1") as client:
        result = preview(client, replace_csv(csv_files(), kind, rows))
        assert result.status_code == 422
        assert result.json()["code"] == "INVALID_IMPORT_SCHEMA"
        assert result.json()["canonical_problem"] is None
        assert result.json()["issues"][0]["file"] == f"{kind}.csv"


@pytest.mark.parametrize("kind,rows,column", [
    ("machines", [["name"], ["M1"], [" m1 "]], "name"),
    ("calendar", [["machine_id", "window_type", "start", "end"], ["X", "available", "0", "1"]], "machine_id"),
    ("calendar", [["machine_id", "window_type", "start", "end"], ["M1", "unknown", "0", "1"]], "window_type"),
    ("jobs", [["name", "processing_times", "eligible_machines", "release_time", "due_date"], ["J1", '{"M1":2}', "M2", "0", "8"]], "processing_times"),
    ("jobs", [["name", "processing_times", "eligible_machines", "release_time", "due_date"], ["J1", '{"M1":2}', "X", "0", "8"]], "eligible_machines"),
])
def test_a15_cross_reference_issue_location(kind, rows, column):
    with TestClient(app, base_url="http://127.0.0.1") as client:
        result = preview(client, replace_csv(csv_files(), kind, rows))
        assert result.status_code == 422
        issue = result.json()["issues"][0]
        assert result.json()["canonical_problem"] is None
        assert issue["file"] == f"{kind}.csv" and issue["column"] == column


def test_a12_a13_http_structure_and_atomic_recovery():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        good = preview(client).json()
        v2_two_files = {k: csv_files()[k] for k in ("machines", "jobs")}
        assert client.post("/v1/business/production/preview", files=http_files(v2_two_files)).status_code == 400
        legacy_v2 = client.post("/v1/business/production/import", files=http_files(v2_two_files))
        assert legacy_v2.status_code in (400, 422)
        old_workbook = client.post("/v1/business/production/import", files={
            "workbook": ("production.xlsx", xlsx_bytes())})
        assert old_workbook.status_code in (400, 422)
        assert "canonical_problem" not in old_workbook.json()
        variants = [
            [(k, (n, b)) for k, (n, b) in csv_files().items() if k != "jobs"],
            [(k, (n, b)) for k, (n, b) in csv_files().items()] + [("extra", ("extra.csv", b"x"))],
            [("workbook", ("x.xlsx", xlsx_bytes())), ("jobs", csv_files()["jobs"])],
            [("workbook", ("x.csv", xlsx_bytes()))],
        ]
        for files in variants:
            result = client.post("/v1/business/production/preview", files=files)
            assert result.status_code == 400 and result.json()["canonical_problem"] is None
            assert approve(client, good).status_code == 409
        fields = [(k, (n, b)) for k, (n, b) in csv_files().items() if k != "machines"]
        wrong_type = client.post("/v1/business/production/preview", data={"machines": "text"}, files=fields)
        assert wrong_type.status_code == 400 and wrong_type.json()["canonical_problem"] is None
        assert preview(client).status_code == 200


def test_a19_raw_ooxml_numeric_token_precision_and_text_form():
    source = xlsx_bytes()
    def changed(token, cell_type=None, formula=False):
        out = io.BytesIO()
        with ZipFile(io.BytesIO(source)) as old, ZipFile(out, "w", ZIP_DEFLATED) as new:
            for info in old.infolist():
                raw = old.read(info.filename)
                if info.filename == "xl/worksheets/sheet4.xml":
                    import re
                    cell = b'<c r="B2"[^>]*>.*?</c>'
                    replacement = (f'<c r="B2"{f" t={chr(34)}{cell_type}{chr(34)}" if cell_type else ""}>'
                                   f'{"<f>1+1</f>" if formula else ""}<v>{token}</v></c>').encode()
                    raw, count = re.subn(cell, replacement, raw)
                    assert count == 1
                new.writestr(info, raw)
        return out.getvalue()
    for token in ("999999999999999", "900719925474099"):
        assert import_v2({"workbook": ("x.xlsx", changed(token))})["canonical_problem"]["horizon"] == int(token)
    for token in ("1000000000000000", "9007199254740992"):
        with pytest.raises(V2Error) as exc:
            import_v2({"workbook": ("x.xlsx", changed(token))})
        assert exc.value.code == "XLSX_NUMERIC_PRECISION"
    for token in ("9007199254740992", "9007199254740990"):
        with pytest.raises(V2Error) as exc:
            import_v2({"workbook": ("x.xlsx", changed(token, "str" if token.endswith("92") else None))})
        assert exc.value.code == ("INVALID_IMPORT_CELL" if token.endswith("92") else "XLSX_NUMERIC_PRECISION")
    for token in ("01", " 1", "1.5", "-1"):
        with pytest.raises(V2Error):
            import_v2({"workbook": ("x.xlsx", changed(token, "str"))})
    with pytest.raises(V2Error):
        import_v2({"workbook": ("x.xlsx", changed("2", formula=True))})
    with pytest.raises(V2Error) as exc:
        import_v2({"workbook": ("x.xlsx", changed("2", "e"))})
    assert exc.value.code in ("INVALID_IMPORT_CELL", "INVALID_XLSX_ARCHIVE")


def test_a05_a22_two_concurrent_http_previews_complete_out_of_order(monkeypatch):
    import httpx
    from qit_solver import api
    actual = api.import_isolated
    first_started = asyncio.Event()
    release_first = asyncio.Event()
    calls = 0

    async def delayed(files):
        nonlocal calls
        calls += 1
        if calls == 1:
            first_started.set()
            await release_first.wait()
        return await actual(files)

    monkeypatch.setattr(api, "import_isolated", delayed)

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            await client.post("/v1/business/production/invalidate")
            files = http_files()
            first = asyncio.create_task(client.post("/v1/business/production/preview", files=files))
            await asyncio.wait_for(first_started.wait(), 5)
            second = await client.post("/v1/business/production/preview", files=files)
            release_first.set()
            old = await first
            assert second.status_code == 200
            assert old.status_code == 409 and old.json()["code"] == "PREVIEW_STALE"
            approved = await client.post("/v1/business/production/approve", json={
                "preview_id": second.json()["preview_id"], "canonical_sha256": second.json()["canonical_sha256"]})
            assert approved.status_code == 200

    asyncio.run(run())


@pytest.mark.parametrize("limit", [8976, 4096, 2_000_000])
def test_a17_counter_boundaries_below_equal_above(limit):
    where = {"file": "counter.csv"}
    if limit == 8976:
        for count in (limit - 1, limit):
            budget = Budget()
            for _ in range(count): budget.cell(None, where)
            assert budget.cells == count
        with pytest.raises(V2Error) as exc: budget.cell(None, where)
        assert exc.value.status == 413 and exc.value.code == "IMPORT_CELL_LIMIT"
    elif limit == 4096:
        for size in (limit - 1, limit):
            budget = Budget(); budget.cell("x" * size, where)
            assert budget.text == size
        with pytest.raises(V2Error) as exc: Budget().cell("x" * (limit + 1), where)
        assert exc.value.status == 413 and exc.value.code == "IMPORT_TEXT_LIMIT"
    else:
        for size in (limit - 1, limit):
            budget = Budget()
            for _ in range(size // 4000): budget.cell("x" * 4000, where)
            budget.cell("x" * (size % 4000), where)
            assert budget.text == size
        budget = Budget()
        for _ in range((limit + 1) // 4000): budget.cell("x" * 4000, where)
        with pytest.raises(V2Error) as exc: budget.cell("x" * ((limit + 1) % 4000), where)
        assert exc.value.status == 413 and exc.value.code == "IMPORT_TEXT_LIMIT"


def test_a17_snapshot_canonical_bytes_below_equal_above():
    limit = 2 * 1024 * 1024
    overhead = len(canonical_bytes({"x": ""}))
    for size in (limit - 1, limit):
        store = SnapshotStore()
        problem = {"x": "a" * (size - overhead)}
        assert len(canonical_bytes(problem)) == size
        assert store.create("s", problem)["preview_id"]
    store = SnapshotStore()
    with pytest.raises(SnapshotError) as exc:
        store.create("s", {"x": "a" * (limit + 1 - overhead)})
    assert exc.value.status == 413 and exc.value.code == "SNAPSHOT_CAPACITY"
    assert not store.active


def test_a20_file_canonical_model_and_worker_errors_are_distinct(monkeypatch):
    from qit_solver import api
    from qit_solver.business.production_v2_execution import ImportFailure

    files = replace_csv(csv_files(), "calendar", [
        list(HEADERS["calendar"]), ["M1", "available", "0", "10"],
        ["M1", "maintenance", "4", "11"]])
    with TestClient(app, base_url="http://127.0.0.1") as client:
        invalid_file = preview(client, files)
        assert invalid_file.status_code == 422
        body = invalid_file.json()
        assert body["code"] == "INVALID_IMPORT_CELL" and body["canonical_problem"] is None
        assert {key: body["issues"][0][key] for key in ("file", "row", "column")} == {
            "file": "calendar.csv", "row": 3, "column": "end"}

        problem = import_v2(csv_files())["canonical_problem"]
        problem["processing_times"]["J1"] = {"X": 1}
        direct = client.post("/v1/solve", json={"problem": problem})
        modeled = client.post("/v1/solve-intake", json={"problem": problem})
        assert (direct.status_code, direct.json()["error"]["code"]) == (400, "INVALID_PROBLEM")
        assert (modeled.status_code, modeled.json()["error"]["code"]) == (422, "INTAKE_INVALID")

        async def failed_worker(_files):
            raise ImportFailure("INTERNAL_ERROR", 500)

        monkeypatch.setattr(api, "import_isolated", failed_worker)
        failed = preview(client)
        assert (failed.status_code, failed.json()["code"]) == (500, "INTERNAL_ERROR")
        assert failed.json()["canonical_problem"] is None
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("kind", ["available", "maintenance"])
@pytest.mark.parametrize("format", ["csv", "xlsx"])
def test_a20_model_interval_limit_has_real_source(kind, format, monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    def rows(count):
        available = [["M1", "available", 0, 4]] + [["M1", "available", 4 + 2 * i, 6 + 2 * i] for i in range(127)]
        maintenance = [["M1", "maintenance", 0, 1], ["M1", "maintenance", 2, 3]] + [
            ["M1", "maintenance", 4 + 2 * i, 5 + 2 * i] for i in range(127)]
        intervals = maintenance[:count] if kind == "maintenance" else [
            ["M1", "available", 2 * i, 2 * i + 1] for i in range(count)]
        return [list(HEADERS["calendar"]), *(available if kind == "maintenance" else []), *intervals]

    def files(count):
        base = replace_csv(csv_files(), "metadata", [list(HEADERS["metadata"]), ["2", "300", "minute"]])
        if format == "csv":
            return replace_csv(base, "calendar", rows(count))
        book = load_workbook(io.BytesIO(template_bytes_v2("excel")))
        sheet = book["calendar"]
        sheet.delete_rows(1, sheet.max_row)
        for row in rows(count):
            sheet.append(row)
        book["metadata"]["B2"] = 300
        out = io.BytesIO(); book.save(out)
        return {"workbook": ("limits.xlsx", out.getvalue())}

    with TestClient(app, base_url="http://127.0.0.1") as client:
        accepted = preview(client, files(128)) if format == "csv" else client.post(
            "/v1/business/production/preview", files=files(128))
        assert accepted.status_code == 200, accepted.json()
        rejected = preview(client, files(129)) if format == "csv" else client.post(
            "/v1/business/production/preview", files=files(129))
        assert (rejected.status_code, rejected.json()["code"]) == (422, "INVALID_IMPORT_CELL")
        issue = rejected.json()["issues"][0]
        expected_row = 258 if kind == "maintenance" else 130
        assert (issue["source"], issue["row"], issue["column"], issue["field"]) == (
            "calendar.csv" if format == "csv" else "workbook.xlsx:calendar", expected_row, "end", "calendar")
        assert "128" in issue["message"] and rejected.json()["canonical_problem"] is None
        stale = approve(client, accepted.json())
        assert (stale.status_code, stale.json()["error"]["code"]) == (409, "PREVIEW_STALE")


def test_a08_a24_scenario_operation_is_bound_to_export(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(app, base_url="http://127.0.0.1") as client, TestClient(app, base_url="http://127.0.0.1") as other:
        p = preview(client).json()
        aid = approve(client, p).json()["approval_id"]
        base = client.post("/v1/business/production/decision/solve", json={"approval_id": aid})
        assert base.status_code == 200
        op = str(uuid.uuid4())
        body = {"approval_id": aid, "operation_id": op,
                "operation": {"type": "machine_unavailable", "machine": "M2"}}
        result = client.post("/v1/business/production/decision/scenario", json=body)
        assert result.status_code == 200 and result.json()["operation_id"] == op
        packet = client.post("/v1/business/production/decision/export", json={
            "approval_id": aid, "scenario": True, "operation_id": op})
        assert packet.status_code == 200 and packet.json()["operation_id"] == op
        assert packet.json()["baseline"]["problem"] == base.json()["problem"] == p["canonical_problem"]
        replay = client.post("/v1/business/production/decision/scenario", json=body)
        assert (replay.status_code, replay.json()["error"]["code"]) == (409, "SCENARIO_OPERATION_USED")
        assert client.post("/v1/business/production/decision/export", json={
            "approval_id": aid, "scenario": True}).status_code == 400
        wrong_owner = other.post("/v1/business/production/decision/export", json={
            "approval_id": aid, "scenario": True, "operation_id": op})
        assert (wrong_owner.status_code, wrong_owner.json()["error"]["code"]) == (409, "APPROVAL_OWNER_MISMATCH")
        newer = str(uuid.uuid4())
        second = client.post("/v1/business/production/decision/scenario", json={
            **body, "operation_id": newer, "operation": {"type": "machine_unavailable", "machine": "M1"}})
        assert second.status_code == 200
        old = client.post("/v1/business/production/decision/export", json={
            "approval_id": aid, "scenario": True, "operation_id": op})
        assert (old.status_code, old.json()["error"]["code"]) == (409, "SCENARIO_OPERATION_STALE")
        replay_old = client.post("/v1/business/production/decision/scenario", json=body)
        assert (replay_old.status_code, replay_old.json()["error"]["code"]) == (409, "SCENARIO_OPERATION_USED")
        assert client.post("/v1/business/production/decision/compare", json={"approval_id": aid}).status_code == 200
        assert client.post("/v1/business/production/invalidate").status_code == 200
        expired = client.post("/v1/business/production/decision/export", json={
            "approval_id": aid, "scenario": True, "operation_id": newer})
        assert (expired.status_code, expired.json()["error"]["code"]) == (409, "APPROVAL_STALE")
        next_preview = preview(client).json()
        next_aid = approve(client, next_preview).json()["approval_id"]
        cross_baseline = client.post("/v1/business/production/decision/export", json={
            "approval_id": next_aid, "scenario": True, "operation_id": newer})
        assert (cross_baseline.status_code, cross_baseline.json()["error"]["code"]) == (409, "SCENARIO_OPERATION_STALE")


def test_a08_a24_scenario_operation_expires_with_baseline():
    now = [1000.0]
    store = SnapshotStore(clock=lambda: now[0])
    session = "owner"
    generation = store.invalidate(session)
    p = store.create(session, {"problem_type": "parallel_machine_scheduling"}, generation=generation)
    aid = store.approve(session, p["preview_id"], p["canonical_sha256"])["approval_id"]
    op = str(uuid.uuid4())
    store.begin_scenario(session, aid, op)
    store.save_packet(session, aid, {"operation_id": op}, scenario=True, operation_id=op)
    now[0] += 1800
    with pytest.raises(SnapshotError) as exc:
        store.export(session, aid, scenario=True, operation_id=op)
    assert exc.value.code == "APPROVAL_EXPIRED"
