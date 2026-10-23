"""A17/A18 source ceilings with real CSV/XLSX bytes and HTTP worker execution."""
from __future__ import annotations

import asyncio
import csv
import io
import os
import random
import sys
import zlib
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest
import httpx
from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.api import app
from qit_solver.business.production_v2 import (
    BODY_LIMIT, CELL_LIMIT, CSV_RECORD_LIMIT, FILE_LIMIT, HEADERS, ZIP_MEMBER_LIMIT, ZIP_MEMBERS_LIMIT,
    ZIP_RATIO_LIMIT, ZIP_TOTAL_LIMIT, V2Error, import_v2, template_bytes_v2,
)
from qit_solver.business.production_v2_snapshots import SnapshotStore
from qit_solver.business.production_v2_snapshots import canonical_bytes


def _xlsx_with_members(*payloads: bytes) -> bytes:
    source = template_bytes_v2("excel")
    out = io.BytesIO()
    with ZipFile(io.BytesIO(source)) as original, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in original.infolist():
            target.writestr(info.filename, original.read(info.filename))
        for i, payload in enumerate(payloads):
            target.writestr(f"padding/{i:02d}.bin", payload)
    return out.getvalue()


def _bounded_payload(size: int) -> bytes:
    # Compressible enough to stay under the 2 MB upload cap, but below 200:1.
    seed = random.Random(27).randbytes(20_000)
    return (seed * (size // len(seed) + 1))[:size]


def _http_xlsx(monkeypatch, data: bytes, expected_status: int, expected_code: str | None):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/business/production/preview",
                               files={"workbook": ("workbook.xlsx", data)})
        assert response.status_code == expected_status
        if expected_code:
            assert response.json()["code"] == expected_code
        else:
            assert response.json()["valid"] is True
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("size", [ZIP_MEMBER_LIMIT - 1, ZIP_MEMBER_LIMIT, ZIP_MEMBER_LIMIT + 1])
def test_a18_real_xlsx_member_boundary(size, monkeypatch):
    data = _xlsx_with_members(_bounded_payload(size))
    with ZipFile(io.BytesIO(data)) as archive:
        info = archive.getinfo("padding/00.bin")
        assert info.file_size == size and info.file_size <= info.compress_size * ZIP_RATIO_LIMIT
        assert sum(item.file_size for item in archive.infolist()) < ZIP_TOTAL_LIMIT
        assert len(archive.infolist()) < ZIP_MEMBERS_LIMIT
    assert len(data) < 2_000_000
    if size <= ZIP_MEMBER_LIMIT:
        assert import_v2({"workbook": ("workbook.xlsx", data)})["valid"]
        _http_xlsx(monkeypatch, data, 200, None)
    else:
        with pytest.raises(V2Error) as exc:
            import_v2({"workbook": ("workbook.xlsx", data)})
        assert (exc.value.status, exc.value.code) == (413, "IMPORT_ZIP_LIMIT")
        _http_xlsx(monkeypatch, data, 413, "IMPORT_ZIP_LIMIT")


@pytest.mark.parametrize("size", [ZIP_TOTAL_LIMIT - 1, ZIP_TOTAL_LIMIT, ZIP_TOTAL_LIMIT + 1])
def test_a18_real_xlsx_expanded_total_boundary(size, monkeypatch):
    source = template_bytes_v2("excel")
    with ZipFile(io.BytesIO(source)) as archive:
        base = sum(info.file_size for info in archive.infolist())
    added = size - base
    parts = (_bounded_payload(ZIP_MEMBER_LIMIT), _bounded_payload(added - ZIP_MEMBER_LIMIT))
    data = _xlsx_with_members(*parts)
    with ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        assert sum(info.file_size for info in infos) == size
        assert max(info.file_size for info in infos) <= ZIP_MEMBER_LIMIT
        assert all(info.file_size <= max(info.compress_size, 1) * ZIP_RATIO_LIMIT for info in infos)
        assert len(infos) < ZIP_MEMBERS_LIMIT
    assert len(data) < 2_000_000
    if size <= ZIP_TOTAL_LIMIT:
        assert import_v2({"workbook": ("workbook.xlsx", data)})["valid"]
        _http_xlsx(monkeypatch, data, 200, None)
    else:
        with pytest.raises(V2Error) as exc:
            import_v2({"workbook": ("workbook.xlsx", data)})
        assert (exc.value.status, exc.value.code) == (413, "IMPORT_ZIP_LIMIT")
        _http_xlsx(monkeypatch, data, 413, "IMPORT_ZIP_LIMIT")


def _ratio_payload(delta: int) -> bytes:
    seed = bytes(range(256)) * 8
    def gap(n):
        payload = seed + b"A" * n
        compressor = zlib.compressobj(level=6, wbits=-15)
        compressed = compressor.compress(payload) + compressor.flush()
        return len(payload) - ZIP_RATIO_LIMIT * len(compressed)
    low, high = 1, 6_000_000
    while low < high:
        mid = (low + high) // 2
        if gap(mid) < delta:
            low = mid + 1
        else:
            high = mid
    for n in range(max(1, low - 250), low + 250):
        if gap(n) == delta:
            return seed + b"A" * n
    raise AssertionError("exact ratio point unavailable")


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_a18_real_xlsx_ratio_boundary(delta, monkeypatch):
    payload = _ratio_payload(delta)
    data = _xlsx_with_members(payload)
    with ZipFile(io.BytesIO(data)) as archive:
        info = archive.getinfo("padding/00.bin")
        assert info.file_size - ZIP_RATIO_LIMIT * info.compress_size == delta
        assert info.file_size < ZIP_MEMBER_LIMIT
        assert sum(item.file_size for item in archive.infolist()) < ZIP_TOTAL_LIMIT
    assert len(data) < 2_000_000
    if delta <= 0:
        assert import_v2({"workbook": ("workbook.xlsx", data)})["valid"]
        _http_xlsx(monkeypatch, data, 200, None)
    else:
        with pytest.raises(V2Error) as exc:
            import_v2({"workbook": ("workbook.xlsx", data)})
        assert (exc.value.status, exc.value.code) == (413, "IMPORT_ZIP_LIMIT")
        _http_xlsx(monkeypatch, data, 413, "IMPORT_ZIP_LIMIT")


@pytest.mark.parametrize("variant", ["duplicate_casefold", "bad_crc", "truncated"])
def test_a18_adversarial_zip_http_rejection(variant, monkeypatch):
    source = template_bytes_v2("excel")
    out = io.BytesIO()
    with ZipFile(io.BytesIO(source)) as original, ZipFile(out, "w", ZIP_STORED) as target:
        for info in original.infolist():
            target.writestr(info.filename, original.read(info.filename))
        if variant == "duplicate_casefold":
            target.writestr("XL/workbook.xml", b"duplicate")
        elif variant == "bad_crc":
            target.writestr("padding/check.bin", b"CRC-PAYLOAD-27CA")
    data = out.getvalue()
    if variant == "bad_crc":
        data = data.replace(b"CRC-PAYLOAD-27CA", b"XRC-PAYLOAD-27CA", 1)
    elif variant == "truncated":
        data = data[:200]
    _http_xlsx(monkeypatch, data, 422, "INVALID_XLSX_ARCHIVE")


@pytest.mark.parametrize("count,expected", [(127, 200), (128, 200), (129, 413)])
def test_a18_zip_member_count_http_boundary(count, expected, monkeypatch):
    source = template_bytes_v2("excel")
    out = io.BytesIO()
    with ZipFile(io.BytesIO(source)) as original, ZipFile(out, "w", ZIP_DEFLATED) as target:
        members = [(info.filename, original.read(info.filename)) for info in original.infolist()]
        for name, data in members:
            target.writestr(name, data)
        for i in range(count - len(members)):
            target.writestr(f"padding/{i:03d}.bin", b"x")
    data = out.getvalue()
    with ZipFile(io.BytesIO(data)) as archive:
        assert len(archive.infolist()) == count
        assert sum(info.file_size for info in archive.infolist()) < ZIP_TOTAL_LIMIT
    assert len(data) < FILE_LIMIT
    _http_xlsx(monkeypatch, data, expected, "IMPORT_ZIP_LIMIT" if expected == 413 else None)


def test_a17_cell_ceiling_is_exact_shape_sum():
    maximum = sum((limit + 1) * len(HEADERS[kind]) for kind, limit in
                  (("machines", 128), ("jobs", 128), ("calendar", 2048), ("metadata", 1)))
    assert maximum == CELL_LIMIT == 8976
    # A 8977th CSV cell necessarily adds a row or column, so the schema/row
    # check can reject before the global Budget guard. That guard has its own
    # B+1 test in test_task27ca_v2.py.


def _csv_bytes(rows):
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode()


def _csv_package(machines, jobs, calendar, metadata=None):
    rows = {"machines": [list(HEADERS["machines"]), *machines],
            "jobs": [list(HEADERS["jobs"]), *jobs],
            "calendar": [list(HEADERS["calendar"]), *calendar],
            "metadata": [list(HEADERS["metadata"]), *(metadata if metadata is not None else [["2", "300", "minute"]])]}
    return {kind: (kind + ".csv", _csv_bytes(table)) for kind, table in rows.items()}


def _http_csv(monkeypatch, files, expected_status, expected_code=None):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/business/production/preview", files=files)
        assert response.status_code == expected_status, response.json()
        if expected_code:
            assert response.json()["code"] == expected_code
        else:
            assert response.json()["valid"] is True
        assert client.get("/health").status_code == 200
        return response.json()


@pytest.mark.parametrize("kind,count,expected", [
    ("machines", 127, 200), ("machines", 128, 200), ("machines", 129, 413),
    ("jobs", 127, 200), ("jobs", 128, 200), ("jobs", 129, 413),
    ("calendar", 2047, 200), ("calendar", 2048, 200), ("calendar", 2049, 413),
    ("metadata", 0, 422), ("metadata", 1, 200), ("metadata", 2, 422),
])
def test_a17_csv_row_boundaries(kind, count, expected, monkeypatch):
    machines = [[f"M{i:03d}"] for i in range(16 if kind == "calendar" else count if kind == "machines" else 1)]
    jobs = [[f"J{i:03d}", '{"M000":1}', "M000", "", ""] for i in range(count if kind == "jobs" else 1)]
    calendar = [[f"M{i // 128:03d}", "available", str(2 * (i % 128)), str(2 * (i % 128) + 1)]
                for i in range(count if kind == "calendar" else 1)]
    metadata = [["2", "300", "minute"] for _ in range(count if kind == "metadata" else 1)]
    files = _csv_package(machines, jobs, calendar, metadata)
    assert all(len(data) < 2_000_000 for _, data in files.values())
    code = ("IMPORT_ROW_LIMIT" if kind != "metadata" else "INVALID_IMPORT_SCHEMA") if expected != 200 else None
    _http_csv(monkeypatch, files, expected, code)


@pytest.mark.parametrize("size,expected", [(4095, 200), (4096, 200), (4097, 413)])
def test_a17_real_csv_cell_text_boundary(size, expected, monkeypatch):
    files = _csv_package([["M1"]], [["J" + " " * (size - 1), '{"M1":1}', "M1", "", ""]],
                         [["M1", "available", "0", "10"]])
    assert len(files["jobs"][1]) < 2_000_000
    _http_csv(monkeypatch, files, expected, "IMPORT_TEXT_LIMIT" if expected == 413 else None)


def _total_text_package(target):
    machines = [[f"M{i:03d}".ljust(4096)] for i in range(128)]
    jobs = [[f"J{i:03d}".ljust(4096), '{"M000":1}'.ljust(4096), "M000".ljust(4096), "", ""]
            for i in range(128)]
    calendar = []
    files = _csv_package(machines, jobs, calendar)
    def text_bytes(package):
        return sum(len(cell.encode()) for _, data in package.values()
                   for row in csv.reader(io.StringIO(data.decode())) for cell in row)
    excess = text_bytes(files) - target
    assert excess > 0
    for row in jobs:
        available = len(row[0]) - 4
        reduction = min(excess, available)
        row[0] = row[0][:-reduction] if reduction else row[0]
        excess -= reduction
        if not excess:
            break
    assert excess == 0
    files = _csv_package(machines, jobs, calendar)
    assert text_bytes(files) == target
    assert all(len(data) < 2_000_000 for _, data in files.values())
    return files


@pytest.mark.parametrize("size,expected", [(1_999_999, 200), (2_000_000, 200), (2_000_001, 413)])
def test_a17_real_csv_total_text_boundary(size, expected, monkeypatch):
    files = _total_text_package(size)
    _http_csv(monkeypatch, files, expected, "IMPORT_TEXT_LIMIT" if expected == 413 else None)


@pytest.mark.parametrize("size,expected", [(FILE_LIMIT - 1, 200), (FILE_LIMIT, 200), (FILE_LIMIT + 1, 413)])
def test_a17_real_csv_file_bytes_boundary(size, expected, monkeypatch):
    names = [f"M{i:02d}".ljust(950, "X") for i in range(16)]
    calendar = [[names[i // 128], "available", str(2 * (i % 128)), str(2 * (i % 128) + 1)]
                for i in range(2048)]
    files = _csv_package([[name] for name in names],
                         [["J1", '{"' + names[0] + '":1}', names[0], "", ""]], calendar)
    rows = [list(HEADERS["calendar"]), *calendar]
    out = io.StringIO(newline="")
    for i, row in enumerate(rows):
        csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="\r\n" if i < size - 1_999_177 else "\n").writerow(row)
    data = out.getvalue().encode()
    assert len(data) == size
    files["calendar"] = ("calendar.csv", data)
    total_text = sum(len(cell.encode()) for _, content in files.values()
                     for row in csv.reader(io.StringIO(content.decode())) for cell in row)
    assert total_text < 2_000_000
    assert len(data) < BODY_LIMIT and len(calendar) == 2048
    _http_csv(monkeypatch, files, expected, "IMPORT_FILE_LIMIT" if expected == 413 else None)


@pytest.mark.parametrize("size,expected", [(FILE_LIMIT - 1, 200), (FILE_LIMIT, 200), (FILE_LIMIT + 1, 413)])
def test_a17_real_xlsx_compressed_file_bytes_boundary(size, expected, monkeypatch):
    source = template_bytes_v2("excel")
    def build(padding):
        out = io.BytesIO()
        with ZipFile(io.BytesIO(source)) as original, ZipFile(out, "w", ZIP_DEFLATED) as target:
            for info in original.infolist():
                target.writestr(info.filename, original.read(info.filename))
            target.writestr("padding/stored.bin", b"X" * padding, compress_type=ZIP_STORED)
        return out.getvalue()
    overhead = len(build(0))
    data = build(size - overhead)
    assert len(data) == size
    with ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        assert len(infos) < ZIP_MEMBERS_LIMIT
        assert sum(info.file_size for info in infos) < ZIP_TOTAL_LIMIT
        assert max(info.file_size for info in infos) < ZIP_MEMBER_LIMIT
        assert all(info.file_size <= max(info.compress_size, 1) * ZIP_RATIO_LIMIT for info in infos)
    _http_xlsx(monkeypatch, data, expected, "IMPORT_ZIP_LIMIT" if expected == 413 else None)


def test_a17_valid_four_csv_cannot_fill_five_megabyte_body():
    maximum_rows_with_headers = 129 + 129 + 2049 + 2
    csv_upper = (2 * 2_000_000 + 2 * CELL_LIMIT + CELL_LIMIT +
                 2 * maximum_rows_with_headers + 4 * 3)
    # Worst case: every data byte is a quote and doubles when escaped, all
    # cells are quoted, every delimiter and CRLF is present, every file has BOM.
    assert csv_upper == 4_031_558
    tiny = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}
    request = httpx.Request("POST", "http://127.0.0.1/v1/business/production/preview", files=tiny)
    overhead = len(request.read()) - sum(len(data) for _, data in tiny.values())
    assert overhead < 10_000
    assert csv_upper + overhead < BODY_LIMIT


def test_a17_csv_physical_record_limit_is_shadowed_by_cell_shapes():
    # A valid jobs record has at most three 4096-byte text cells and two
    # 16-byte time cells. Even doubling every byte for CSV quote escaping
    # remains below the physical-record cap.
    bound = 2 * (3 * 4096 + 2 * 16) + 5 * 2 + 4 + 2
    assert bound < CSV_RECORD_LIMIT
    from qit_solver.business.production_v2 import Budget, _csv_table
    for size in (CSV_RECORD_LIMIT - 1, CSV_RECORD_LIMIT, CSV_RECORD_LIMIT + 1):
        data = b"x" * (size - 1) + b"\n"
        assert len(data) == size
        with pytest.raises(V2Error) as exc:
            _csv_table(data, "machines", Budget())
        if size <= CSV_RECORD_LIMIT:
            assert exc.value.code == "IMPORT_TEXT_LIMIT"  # cell cap runs after record check
        else:
            assert exc.value.code == "IMPORT_TEXT_LIMIT"
            assert "CSV kayıt" in exc.value.issue["message"]


@pytest.mark.parametrize("size", [BODY_LIMIT - 1, BODY_LIMIT, BODY_LIMIT + 1])
def test_a17_multipart_body_gate_exact_bytes(size, monkeypatch):
    parts = {kind: (kind + ".csv", b"x" * 1_200_000) for kind in HEADERS}
    request = httpx.Request("POST", "http://127.0.0.1/v1/business/production/preview", files=parts)
    overhead = len(request.read()) - 4 * 1_200_000
    last = size - overhead - 3 * 1_200_000
    assert 0 < last < FILE_LIMIT
    parts["metadata"] = ("metadata.csv", b"x" * last)
    request = httpx.Request("POST", "http://127.0.0.1/v1/business/production/preview", files=parts)
    body = request.read()
    assert len(body) == size
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/business/production/preview", content=body,
                               headers={"content-type": request.headers["content-type"]})
        if size <= BODY_LIMIT:
            assert (response.status_code, response.json()["code"]) == (413, "IMPORT_TEXT_LIMIT")
        else:
            assert (response.status_code, response.json()["code"]) == (413, "IMPORT_BODY_LIMIT")
        assert client.get("/health").status_code == 200


def test_a17_http_active_snapshot_count_7_8_9(monkeypatch):
    snapshots = SnapshotStore()
    monkeypatch.setattr(api, "v2_store", snapshots)
    files = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}
    clients = [TestClient(app, base_url="http://127.0.0.1") for _ in range(9)]
    try:
        for i, client in enumerate(clients):
            response = client.post("/v1/business/production/preview", files=files)
            if i < 8:
                assert response.status_code == 200
                assert len(snapshots.active) == i + 1
            else:
                assert (response.status_code, response.json()["code"]) == (413, "SNAPSHOT_CAPACITY")
                assert len(snapshots.active) == 8
            assert client.get("/health").status_code == 200
        assert clients[0].post("/v1/business/production/invalidate").status_code == 200
        assert len(snapshots.active) == 7
        recovered = clients[8].post("/v1/business/production/preview", files=files)
        assert recovered.status_code == 200 and len(snapshots.active) == 8
    finally:
        for client in clients:
            client.close()


def test_a17_http_tombstones_63_64_65(monkeypatch):
    snapshots = SnapshotStore()
    monkeypatch.setattr(api, "v2_store", snapshots)
    files = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        first = None
        for i in range(66):
            response = client.post("/v1/business/production/preview", files=files)
            assert response.status_code == 200
            if first is None:
                first = response.json()
            if i in (63, 64, 65):
                assert len(snapshots.tombstones) == min(i, 64)
            assert client.get("/health").status_code == 200
        old = client.post("/v1/business/production/approve", json={
            "preview_id": first["preview_id"], "canonical_sha256": first["canonical_sha256"]})
        assert (old.status_code, old.json()["error"]["code"]) == (409, "PREVIEW_NOT_FOUND")


@pytest.mark.parametrize("duration,expected", [(10, 200), (100, 200), (1000, 413)])
def test_a17_real_csv_canonical_snapshot_bytes(duration, expected, monkeypatch):
    jobs = [[f"J{i:03d}".ljust(4089, "X"), '{"M1":' + str(duration if i == 0 else 1) + '}',
             "M1", "0", "10"] for i in range(128)]
    files = _csv_package([["M1"]], jobs, [["M1", "available", "0", "100"]])
    assert all(len(data) < FILE_LIMIT for _, data in files.values())
    parsed = import_v2(files)
    size = len(canonical_bytes(parsed["canonical_problem"]))
    assert size == 2 * 1024 * 1024 + ({10: -1, 100: 0, 1000: 1}[duration])
    _http_csv(monkeypatch, files, expected, "SNAPSHOT_CAPACITY" if expected == 413 else None)


@pytest.mark.parametrize("machine_count,expected", [(127, 200), (128, 200), (129, 413)])
def test_a17_real_csv_cell_shape_boundary(machine_count, expected, monkeypatch):
    machines = [[f"M{i:03d}"] for i in range(machine_count)]
    jobs = [[f"J{i:03d}", '{"M000":1}', "M000", "", ""] for i in range(128)]
    calendar = [[f"M{i % machine_count:03d}", "available", str(2 * (i // machine_count)), str(2 * (i // machine_count) + 1)]
                for i in range(2048)]
    files = _csv_package(machines, jobs, calendar)
    cells = sum(len(row) for _, data in files.values()
                for row in csv.reader(io.StringIO(data.decode())))
    assert cells == CELL_LIMIT + machine_count - 128
    assert all(len(data) < FILE_LIMIT for _, data in files.values())
    _http_csv(monkeypatch, files, expected, "IMPORT_ROW_LIMIT" if expected == 413 else None)


def test_a17_http_one_import_slot_and_busy_second(monkeypatch):
    from qit_solver.business import production_v2_execution as execution
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    actual_spawn = asyncio.create_subprocess_exec
    entered = asyncio.Event()
    release = asyncio.Event()
    workers = []

    async def observed_spawn(*args, **kwargs):
        worker = await actual_spawn(*args, **kwargs)
        workers.append(worker)
        entered.set()
        await release.wait()
        return worker

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", observed_spawn)
    files = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            assert (await client.post("/v1/business/production/invalidate")).status_code == 200
            first = asyncio.create_task(client.post("/v1/business/production/preview", files=files))
            await asyncio.wait_for(entered.wait(), 5)
            assert execution._active is True and len(workers) == 1
            second = await client.post("/v1/business/production/preview", files=files)
            assert (second.status_code, second.json()["code"]) == (429, "IMPORT_BUSY")
            assert (await client.get("/health")).status_code == 200
            release.set()
            done = await asyncio.wait_for(first, 10)
            # The second preview supersedes the first generation, even when
            # its worker slot is busy; no stale canonical becomes approvable.
            assert (done.status_code, done.json()["code"]) == (409, "PREVIEW_STALE")
            assert workers[0].returncode is not None and execution._active is False
            third = await client.post("/v1/business/production/preview", files=files)
            assert third.status_code == 200
            assert (await client.get("/health")).status_code == 200

    asyncio.run(run())


@pytest.mark.parametrize("workload", [
    "import time; start=time.process_time();\nwhile time.process_time()-start<4: pass",
    "import time; time.sleep(9)",
    "block=bytearray(400*1024*1024); del block",
])
def test_a18_real_worker_below_os_limits_and_exact_limit_configuration(workload, monkeypatch):
    from qit_solver.business import production_v2_execution as execution
    actual_spawn = asyncio.create_subprocess_exec
    probe = ("import resource; "
             "assert resource.getrlimit(resource.RLIMIT_CPU)==(5,6); "
             "assert resource.getrlimit(resource.RLIMIT_AS)==(512*1024*1024,)*2;\n"
             + workload + "\nfrom qit_solver.business.production_v2_worker import main; main()")
    workers = []

    async def observed_spawn(*_args, **kwargs):
        worker = await actual_spawn(sys.executable, "-c", probe, **kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", observed_spawn)
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    files = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/business/production/preview", files=files)
        assert response.status_code == 200, response.json()
        assert response.json()["valid"] is True
        assert client.get("/health").status_code == 200
    assert len(workers) == 1 and workers[0].returncode == 0
    assert execution._active is False


@pytest.mark.parametrize("workload", [
    "while True: pass",
    "import time; time.sleep(11)",
    "block=bytearray(600*1024*1024)",
])
def test_a18_real_worker_above_os_limits_http_and_reaped(workload, monkeypatch):
    from qit_solver.business import production_v2_execution as execution
    actual_spawn = asyncio.create_subprocess_exec
    probe = ("import resource; "
             "assert resource.getrlimit(resource.RLIMIT_CPU)==(5,6); "
             "assert resource.getrlimit(resource.RLIMIT_AS)==(512*1024*1024,)*2;\n"
             + workload + "\nfrom qit_solver.business.production_v2_worker import main; main()")
    workers = []

    async def observed_spawn(*_args, **kwargs):
        worker = await actual_spawn(sys.executable, "-c", probe, **kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(execution.asyncio, "create_subprocess_exec", observed_spawn)
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    files = {kind: (kind + ".csv", template_bytes_v2(kind)) for kind in HEADERS}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/v1/business/production/preview", files=files)
        assert (response.status_code, response.json()["code"]) == (413, "IMPORT_RESOURCE_LIMIT")
        assert client.get("/health").status_code == 200
    assert len(workers) == 1 and workers[0].returncode is not None
    with pytest.raises(ProcessLookupError):
        os.kill(workers[0].pid, 0)
    assert execution._active is False
