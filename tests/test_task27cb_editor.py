"""Calendar editor state, canonical and decision race gates."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import threading
import uuid

import pytest
from fastapi.testclient import TestClient

from qit_solver import api
from qit_solver.business.production_v2_snapshots import SnapshotStore, canonical_bytes
from qit_solver.business.production_v2 import template_bytes_v2
from qit_solver.model import parse_problem_dict
from qit_solver.scheduling import SchedulingCandidate, ScheduledJob, validate_scheduling_candidate


def tab():
    return {"X-QIT-Tab-ID": str(uuid.uuid4())}


def source():
    return {"kind": "manual", "manual_problem": {
        "problem_id": "editor-test", "jobs": ["J"], "machines": ["M"],
        "processing_times": {"J": {"M": "2"}}, "release_times": {"J": "1"},
        "due_dates": {"J": "9"}}}


def begin(client, headers):
    state = client.post("/v1/business/production/editor/state", json={}, headers=headers).json()
    response = client.post("/v1/business/production/editor/start",
                           json={"source": source(), "session_epoch": state["session_epoch"]},
                           headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def payload(start, intervals=None, *, revision=0, horizon="10"):
    if intervals is None:
        intervals = [(0, 8)]
    rows = [{"row_id": str(uuid.uuid4()), "start": str(a), "end": str(b)}
            for a, b in intervals]
    return {"edit_id": start["edit_id"], "session_epoch": start["session_epoch"],
            "editor_revision": revision, "horizon": horizon, "time_unit": "minute",
            "machine_calendars": {"M": {"available": rows, "maintenance": []}}}


def test_editor_adjacent_windows_and_independent_candidate_validation(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        initial = source()
        initial["manual_problem"]["release_times"]["J"] = "0"
        first = client.post("/v1/business/production/editor/start", json={
            "source": initial, "session_epoch": 0}, headers=h).json()
        wire = payload(first, [(0, 2), (2, 5)], horizon="5")
        wire["machine_calendars"]["M"]["maintenance"] = [
            {"row_id": str(uuid.uuid4()), "start": "2", "end": "4"}]
        response = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
        assert response.status_code == 200
        canonical = response.json()["canonical_problem"]
        assert canonical["machine_calendars"]["M"]["available"] == [[0, 2], [2, 5]]
        problem = parse_problem_dict(canonical)
        for start, expected in ((0, "VALID"), (1, "INVALID"), (2, "INVALID"), (4, "INVALID")):
            candidate = SchedulingCandidate([ScheduledJob("J", "M", start, start + 2)],
                                            "independent", reported_makespan=start + 2)
            assert validate_scheduling_candidate(problem, candidate).validation_status == expected
        epoch = client.post("/v1/business/production/editor/state", json={}, headers=h).json()["session_epoch"]
        manual = source()
        manual["manual_problem"]["processing_times"]["J"]["M"] = "3"
        manual["manual_problem"]["release_times"]["J"] = "0"
        second_response = client.post("/v1/business/production/editor/start", json={
            "source": manual, "session_epoch": epoch}, headers=h)
        assert second_response.status_code == 200
        second = second_response.json()
        wire = payload(second, [(0, 2), (2, 5)], horizon="5")
        response = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
        assert response.status_code == 200
        p = parse_problem_dict(response.json()["canonical_problem"])
        # A three-minute job cannot cross the [0,2)/[2,5) boundary.
        for start, expected in ((1, "INVALID"), (2, "VALID")):
            candidate = SchedulingCandidate([ScheduledJob("J", "M", start, start + 3)],
                                            "independent", reported_makespan=start + 3)
            assert validate_scheduling_candidate(p, candidate).validation_status == expected
        oracle_starts = [start for start in range(3) if any(
            left <= start and start + 3 <= right
            for left, right in response.json()["canonical_problem"]["machine_calendars"]["M"]["available"])]
        assert oracle_starts == [2]
        approved = client.post("/v1/business/production/approve", json={
            "preview_id": response.json()["preview_id"],
            "canonical_sha256": response.json()["canonical_sha256"],
            "session_epoch": response.json()["session_epoch"]}, headers=h).json()
        solved = client.post("/v1/business/production/decision/solve", json={
            "approval_id": approved["approval_id"], "canonical_sha256": approved["canonical_sha256"],
            "session_epoch": approved["session_epoch"], "solver": "exact_reference"}, headers=h)
        assert solved.status_code == 200
        plan = solved.json()["result"]["solution"]
        assert len(plan) == 1 and plan[0]["start_time"] == 2 and plan[0]["completion_time"] == 5
        epoch = client.post("/v1/business/production/editor/state", json={}, headers=h).json()["session_epoch"]
        manual["manual_problem"]["processing_times"]["J"]["M"] = "1"
        third = client.post("/v1/business/production/editor/start", json={
            "source": manual, "session_epoch": epoch}, headers=h).json()
        wire = payload(third, [(0, 2), (2, 5)], horizon="5")
        wire["machine_calendars"]["M"]["maintenance"] = [
            {"row_id": str(uuid.uuid4()), "start": "2", "end": "4"}]
        response = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
        assert response.status_code == 200
        candidate = SchedulingCandidate([ScheduledJob("J", "M", 4, 5)],
                                        "independent", reported_makespan=5)
        assert validate_scheduling_candidate(parse_problem_dict(response.json()["canonical_problem"]),
                                             candidate).validation_status == "VALID"


def test_editor_manual_422_retry_canonical_approval_and_old_ids(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        start = begin(client, h)
        invalid = payload(start, [(0, 5), (4, 8)])
        bad = client.post("/v1/business/production/editor/preview", json=invalid, headers=h)
        assert bad.status_code == 422
        issue = bad.json()["error"]["details"]["issues"][0]
        assert (issue["machine_id"], issue["kind"], issue["index"], issue["previous_index"]) == ("M", "available", 1, 0)
        assert api.v2_store.active[api.v2_store.owner(client.cookies["qit_production_v2"])]["status"] == "EDITING"
        unordered = payload(start, [(4, 8), (0, 3)])
        misplaced = client.post("/v1/business/production/editor/preview", json=unordered, headers=h)
        assert misplaced.status_code == 422
        assert misplaced.json()["error"]["details"]["issues"][0]["field"] == "start"
        invalid["machine_calendars"]["M"]["available"][1]["start"] = "5"
        good = client.post("/v1/business/production/editor/preview", json=invalid, headers=h)
        assert good.status_code == 200, good.text
        preview = good.json()
        problem = preview["canonical_problem"]
        assert problem["release_times"] == {"J": 1} and problem["due_dates"] == {"J": 9}
        assert problem["machine_calendars"]["M"]["available"] == [[0, 5], [5, 8]]
        replay = client.post("/v1/business/production/editor/preview", json=invalid, headers=h)
        assert replay.status_code == 409
        assert client.post("/v1/business/production/decision/solve",
                           json={"approval_id": preview["preview_id"]}, headers=h).status_code == 409
        approved = client.post("/v1/business/production/approve", json={
            "preview_id": preview["preview_id"], "canonical_sha256": preview["canonical_sha256"],
            "session_epoch": preview["session_epoch"]}, headers=h)
        assert approved.status_code == 200, approved.text
        approval = approved.json()
        canonical = client.post("/v1/business/production/editor/canonical", json={
            "approval_id": approval["approval_id"], "session_epoch": approval["session_epoch"]}, headers=h)
        assert canonical.status_code == 200
        assert canonical.headers["x-qit-canonical-sha256"] == approval["canonical_sha256"]
        solved = client.post("/v1/business/production/decision/solve", json={
            "approval_id": approval["approval_id"], "session_epoch": approval["session_epoch"],
            "canonical_sha256": approval["canonical_sha256"], "solver": "exact_reference"}, headers=h)
        assert solved.status_code == 200, solved.text
        assert solved.json()["problem"] == problem


def test_editor_two_tabs_epoch_and_old_approval(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        a, b = tab(), tab()
        start = begin(client, a)
        state_b = client.post("/v1/business/production/editor/state", json={}, headers=b).json()
        assert state_b["status"] == "EDITING" and state_b["tab_id_matches"] is False
        stolen = client.post("/v1/business/production/editor/preview",
                             json=payload(start), headers=b)
        assert stolen.status_code == 409 and stolen.json()["error"]["code"] == "EDITOR_TAB_MISMATCH"
        next_start = client.post("/v1/business/production/editor/start", json={
            "source": source(), "session_epoch": state_b["session_epoch"]}, headers=b)
        assert next_start.status_code == 200
        stale = client.post("/v1/business/production/editor/preview", json=payload(start), headers=a)
        assert stale.status_code == 409
        assert client.post("/v1/business/production/editor/state", json={}, headers=a).json()["tab_id_matches"] is False


def test_editor_concurrent_preview_same_revision_is_409(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    entered, release = threading.Event(), threading.Event()
    actual = api.preview_problem
    def delayed(source_data, body):
        entered.set()
        assert release.wait(5)
        return actual(source_data, body)
    monkeypatch.setattr(api, "preview_problem", delayed)
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        started = begin(client, h)
        wire = payload(started)
        result = {}
        thread = threading.Thread(target=lambda: result.setdefault("first", client.post(
            "/v1/business/production/editor/preview", json=wire, headers=h)))
        thread.start()
        assert entered.wait(5)
        second = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "EDIT_PREVIEW_IN_FLIGHT"
        release.set()
        thread.join(10)
        assert result["first"].status_code == 200


def test_editor_wire_limits_and_interval_boundaries(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        start = begin(client, h)
        base = payload(start)
        base["horizon"] = 10
        assert client.post("/v1/business/production/editor/preview", json=base, headers=h).status_code == 400
        base["horizon"] = True
        assert client.post("/v1/business/production/editor/preview", json=base, headers=h).status_code == 400
        for token in ("-1", "1.5", "1e3", "01", " 1", "", "9007199254740992", "9007199254740993"):
            invalid = payload(start, horizon=token)
            assert client.post("/v1/business/production/editor/preview", json=invalid, headers=h).status_code == 422
        safe_limit = payload(start, horizon="9007199254740991")
        assert client.post("/v1/business/production/editor/preview", json=safe_limit, headers=h).status_code == 200
        start = begin(client, h)
        rows = payload(start, [(2*i, 2*i+1) for i in range(129)], horizon="300")
        invalid = client.post("/v1/business/production/editor/preview", json=rows, headers=h)
        assert invalid.status_code == 422
        assert invalid.json()["error"]["details"]["issues"][0]["index"] == 128
        rows["machine_calendars"]["M"]["available"].pop()
        assert client.post("/v1/business/production/editor/preview", json=rows, headers=h).status_code == 200
        start = begin(client, h)
        rows = payload(start, [(2*i, 2*i+1) for i in range(127)], horizon="300")
        assert client.post("/v1/business/production/editor/preview", json=rows, headers=h).status_code == 200


def test_editor_body_limit_and_ttl(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(api, "v2_store", SnapshotStore(clock=lambda: now[0]))
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        start = begin(client, h)
        too_big = '{"x":"' + "a" * (2 * 1024 * 1024) + '"}'
        response = client.post("/v1/business/production/editor/preview", content=too_big,
                               headers={**h, "Content-Type": "application/json"})
        assert response.status_code == 413 and response.json()["error"]["code"] == "EDITOR_BODY_LIMIT"
        prefix, suffix = b'{"padding":"', b'"}'
        exact_body = prefix + b'a' * (2 * 1024 * 1024 - len(prefix) - len(suffix)) + suffix
        exact = client.post("/v1/business/production/editor/state", content=exact_body,
                            headers={**h, "Content-Type": "application/json"})
        assert exact.status_code == 400 and exact.json()["error"]["code"] == "INVALID_REQUEST"
        misleading = client.post("/v1/business/production/editor/state", content=exact_body + b' ',
                                  headers={**h, "Content-Type": "application/json", "Content-Length": "1"})
        assert misleading.status_code == 413
        assert misleading.json()["error"]["code"] == "EDITOR_BODY_LIMIT"
        now[0] = 1900.0
        expired = client.post("/v1/business/production/editor/preview", json=payload(start), headers=h)
        assert expired.status_code == 409 and expired.json()["error"]["code"] == "EDIT_EXPIRED"
        fresh = begin(client, h)
        preview = client.post("/v1/business/production/editor/preview", json=payload(fresh), headers=h).json()
        approved = client.post("/v1/business/production/approve", json={
            "preview_id": preview["preview_id"], "canonical_sha256": preview["canonical_sha256"],
            "session_epoch": preview["session_epoch"]}, headers=h).json()
        with TestClient(api.app, base_url="http://127.0.0.1") as other:
            wrong_owner = other.post("/v1/business/production/decision/solve", json={
                "approval_id": approved["approval_id"], "session_epoch": approved["session_epoch"],
                "canonical_sha256": approved["canonical_sha256"]}, headers=tab())
            assert wrong_owner.status_code == 409
            assert wrong_owner.json()["error"]["code"] == "APPROVAL_OWNER_MISMATCH"
        now[0] = 3699.0
        valid = client.post("/v1/business/production/editor/canonical", json={
            "approval_id": approved["approval_id"], "session_epoch": approved["session_epoch"]}, headers=h)
        assert valid.status_code == 200
        now[0] = 3700.0
        expired_approval = client.post("/v1/business/production/editor/canonical", json={
            "approval_id": approved["approval_id"], "session_epoch": approved["session_epoch"]}, headers=h)
        assert expired_approval.status_code == 409
        assert expired_approval.json()["error"]["code"] == "APPROVAL_EXPIRED"


@pytest.mark.parametrize("kind", ("solve", "compare", "scenario"))
def test_editor_late_decision_rechecked(monkeypatch, kind):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    entered = threading.Event()
    release = threading.Event()
    real_execute = api._execute
    async def delayed(request, kind, problem, **kwargs):
        if kind == "decision_" + decision_kind:
            entered.set()
            await asyncio.to_thread(release.wait, 5)
        return await real_execute(request, kind, problem, **kwargs)
    decision_kind = kind
    monkeypatch.setattr(api, "_execute", delayed)
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        start = begin(client, h)
        preview = client.post("/v1/business/production/editor/preview", json=payload(start), headers=h).json()
        approval = client.post("/v1/business/production/approve", json={
            "preview_id": preview["preview_id"], "canonical_sha256": preview["canonical_sha256"],
            "session_epoch": preview["session_epoch"]}, headers=h).json()
        result = {}
        def decision():
            body = {
                "approval_id": approval["approval_id"], "session_epoch": approval["session_epoch"],
                "canonical_sha256": approval["canonical_sha256"]}
            if kind != "compare":
                body["solver"] = "exact_reference"
            if kind == "scenario":
                body["operation"] = {"type": "machine_unavailable", "machine": "M"}
                body["operation_id"] = str(uuid.uuid4())
            result["response"] = client.post("/v1/business/production/decision/" + kind,
                                             json=body, headers=h)
        thread = threading.Thread(target=decision)
        thread.start()
        assert entered.wait(5)
        invalidated = client.post("/v1/business/production/invalidate",
                                  json={"session_epoch": approval["session_epoch"]}, headers=h)
        assert invalidated.status_code == 200
        release.set();thread.join(10)
        assert result["response"].status_code == 409


def test_editor_import_csv_xlsx_lossless_and_horizon(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        for files in (
            {kind: (kind + ".csv", template_bytes_v2(kind))
             for kind in ("machines", "jobs", "calendar", "metadata")},
            {"workbook": ("workbook.xlsx", template_bytes_v2("excel"))},
        ):
            imported = client.post("/v1/business/production/preview", files=files)
            assert imported.status_code == 200, imported.text
            old = imported.json()
            state = client.post("/v1/business/production/editor/state", json={}, headers=h).json()
            wrong_kind = client.post("/v1/business/production/editor/start", json={
                "source": {"kind": "import_approval", "id": old["preview_id"],
                           "canonical_sha256": old["canonical_sha256"]},
                "session_epoch": state["session_epoch"]}, headers=h)
            assert wrong_kind.status_code == 409
            started = client.post("/v1/business/production/editor/start", json={
                "source": {"kind": "import_preview", "id": old["preview_id"],
                           "canonical_sha256": old["canonical_sha256"]},
                "session_epoch": state["session_epoch"]}, headers=h)
            assert started.status_code == 200, started.text
            new = started.json()
            assert new["source_canonical"] == old["canonical_problem"]
            original = old["canonical_problem"]
            calendars = {}
            for machine, calendar in original["machine_calendars"].items():
                calendars[machine] = {kind: [
                    {"row_id": str(uuid.uuid4()), "start": str(a), "end": str(b)}
                    for a, b in calendar[kind]] for kind in ("available", "maintenance")}
            wire = {"edit_id": new["edit_id"], "session_epoch": new["session_epoch"],
                    "editor_revision": 0, "horizon": str(original["horizon"]),
                    "time_unit": "minute", "machine_calendars": calendars}
            preview = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
            assert preview.status_code == 200, preview.text
            assert preview.json()["canonical_problem"] == original
            assert preview.json()["canonical_sha256"] == old["canonical_sha256"]
            stale_source = client.post("/v1/business/production/approve", json={
                "preview_id": old["preview_id"], "canonical_sha256": old["canonical_sha256"]})
            assert stale_source.status_code == 409
            approved = client.post("/v1/business/production/approve", json={
                "preview_id": preview.json()["preview_id"],
                "canonical_sha256": preview.json()["canonical_sha256"],
                "session_epoch": preview.json()["session_epoch"]}, headers=h)
            assert approved.status_code == 200
            downloaded = client.post("/v1/business/production/editor/canonical", json={
                "approval_id": approved.json()["approval_id"],
                "session_epoch": approved.json()["session_epoch"]}, headers=h)
            assert downloaded.status_code == 200
            assert json.loads(downloaded.content) == original
            assert hashlib.sha256(downloaded.content).hexdigest() == old["canonical_sha256"]
            wire["horizon"] = "12"
            assert client.post("/v1/business/production/editor/preview", json=wire, headers=h).status_code == 409
            reopened = client.post("/v1/business/production/editor/start", json={
                "source": {"kind": "import_approval", "id": approved.json()["approval_id"],
                           "canonical_sha256": approved.json()["canonical_sha256"]},
                "session_epoch": approved.json()["session_epoch"]}, headers=h)
            assert reopened.status_code == 200
            updated = client.post("/v1/business/production/editor/preview", json={
                **wire, "edit_id": reopened.json()["edit_id"],
                "session_epoch": reopened.json()["session_epoch"]}, headers=h)
            assert updated.status_code == 200
            changed = updated.json()["canonical_problem"]
            assert changed == {**original, "horizon": 12}
            assert updated.json()["canonical_sha256"] != old["canonical_sha256"]
            new_approval = client.post("/v1/business/production/approve", json={
                "preview_id": updated.json()["preview_id"],
                "canonical_sha256": updated.json()["canonical_sha256"],
                "session_epoch": updated.json()["session_epoch"]}, headers=h)
            assert new_approval.status_code == 200
            current_json = client.post("/v1/business/production/editor/canonical", json={
                "approval_id": new_approval.json()["approval_id"],
                "session_epoch": new_approval.json()["session_epoch"]}, headers=h)
            assert current_json.status_code == 200
            assert current_json.content == canonical_bytes(parse_problem_dict(changed).to_dict())
            assert hashlib.sha256(current_json.content).hexdigest() == updated.json()["canonical_sha256"]
            old_json = client.post("/v1/business/production/editor/canonical", json={
                "approval_id": approved.json()["approval_id"],
                "session_epoch": approved.json()["session_epoch"]}, headers=h)
            assert old_json.status_code == 409


def test_editor_2048_2049_total_and_maintenance_129(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        machines = [f"M{i}" for i in range(16)]
        manual = {"kind": "manual", "manual_problem": {
            "problem_id": "large", "jobs": ["J"], "machines": machines,
            "processing_times": {"J": {m: "1" for m in machines}}}}
        epoch = client.post("/v1/business/production/editor/state", json={}, headers=h).json()["session_epoch"]
        started = client.post("/v1/business/production/editor/start",
                              json={"source": manual, "session_epoch": epoch}, headers=h).json()
        calendars = {m: {"available": [
            {"row_id": str(uuid.uuid4()), "start": str(2*i), "end": str(2*i+1)}
            for i in range(128)], "maintenance": []} for m in machines}
        wire = {"edit_id": started["edit_id"], "session_epoch": started["session_epoch"],
                "editor_revision": 0, "horizon": "300", "time_unit": "minute",
                "machine_calendars": calendars}
        extra = {"row_id": str(uuid.uuid4()), "start": "0", "end": "1"}
        calendars[machines[-1]]["maintenance"].append(extra)
        over = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
        assert over.status_code == 422
        assert over.json()["error"]["code"] == "EDITOR_INTERVAL_LIMIT"
        assert over.json()["error"]["details"]["issues"][0]["row_id"] == extra["row_id"]
        assert api.v2_store.active[api.v2_store.owner(client.cookies["qit_production_v2"])]["status"] == "EDITING"
        calendars[machines[-1]]["maintenance"].clear()
        accepted = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
        assert accepted.status_code == 200, accepted.text
        canonical = accepted.json()["canonical_problem"]
        assert sum(len(c["available"])+len(c["maintenance"])
                   for c in canonical["machine_calendars"].values()) == 2048
        for machine in machines:
            assert canonical["machine_calendars"][machine]["available"] == [
                [2*i, 2*i+1] for i in range(128)]
        assert hashlib.sha256(canonical_bytes(canonical)).hexdigest() == accepted.json()["canonical_sha256"]

        epoch = client.post("/v1/business/production/editor/state", json={}, headers=h).json()["session_epoch"]
        earlier = client.post("/v1/business/production/editor/start", json={
            "source": manual, "session_epoch": epoch}, headers=h)
        assert earlier.status_code == 200
        below = dict(wire, edit_id=earlier.json()["edit_id"],
                     session_epoch=earlier.json()["session_epoch"])
        below["machine_calendars"] = {m: {kind: list(rows) for kind, rows in calendar.items()}
                                      for m, calendar in calendars.items()}
        below["machine_calendars"][machines[-1]]["available"].pop()
        accepted_2047 = client.post("/v1/business/production/editor/preview", json=below, headers=h)
        assert accepted_2047.status_code == 200
        assert sum(len(c["available"])+len(c["maintenance"])
                   for c in accepted_2047.json()["canonical_problem"]["machine_calendars"].values()) == 2047

        second = begin(client, h)
        row = {"row_id": str(uuid.uuid4()), "start": "0", "end": "300"}
        maintenance = [{"row_id": str(uuid.uuid4()), "start": str(2*i), "end": str(2*i+1)}
                       for i in range(129)]
        many = {"edit_id": second["edit_id"], "session_epoch": second["session_epoch"],
                "editor_revision": 0, "horizon": "300", "time_unit": "minute",
                "machine_calendars": {"M": {"available": [row], "maintenance": maintenance}}}
        rejected = client.post("/v1/business/production/editor/preview", json=many, headers=h)
        assert rejected.status_code == 422
        assert rejected.json()["error"]["details"]["issues"][0]["index"] == 128
        assert api.v2_store.active[api.v2_store.owner(client.cookies["qit_production_v2"])]["status"] == "EDITING"
        maintenance.pop()
        accepted_128 = client.post("/v1/business/production/editor/preview", json=many, headers=h)
        assert accepted_128.status_code == 200
        assert len(accepted_128.json()["canonical_problem"]["machine_calendars"]["M"]["maintenance"]) == 128
        third = begin(client, h)
        maintenance.pop()
        many["edit_id"], many["session_epoch"] = third["edit_id"], third["session_epoch"]
        accepted_127 = client.post("/v1/business/production/editor/preview", json=many, headers=h)
        assert accepted_127.status_code == 200


def test_editor_operation_id_cannot_move_to_new_approval(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        first = begin(client, h)
        initial = client.post("/v1/business/production/editor/preview",
                              json=payload(first), headers=h).json()
        approved = client.post("/v1/business/production/approve", json={
            "preview_id": initial["preview_id"], "canonical_sha256": initial["canonical_sha256"],
            "session_epoch": initial["session_epoch"]}, headers=h).json()
        op = str(uuid.uuid4())
        baseline = {"approval_id": approved["approval_id"],
                    "session_epoch": approved["session_epoch"],
                    "canonical_sha256": approved["canonical_sha256"]}
        scenario = client.post("/v1/business/production/decision/scenario", json={
            **baseline, "solver": "exact_reference", "operation": {
                "type": "machine_unavailable", "machine": "M"}, "operation_id": op}, headers=h)
        assert scenario.status_code in (200, 422)
        reopened = client.post("/v1/business/production/editor/start", json={
            "source": {"kind": "import_approval", "id": approved["approval_id"],
                       "canonical_sha256": approved["canonical_sha256"]},
            "session_epoch": approved["session_epoch"]}, headers=h)
        assert reopened.status_code == 200
        second = reopened.json()
        next_preview = client.post("/v1/business/production/editor/preview",
                                   json=payload(second), headers=h).json()
        next_approval = client.post("/v1/business/production/approve", json={
            "preview_id": next_preview["preview_id"], "canonical_sha256": next_preview["canonical_sha256"],
            "session_epoch": next_preview["session_epoch"]}, headers=h).json()
        old_export = client.post("/v1/business/production/decision/export", json={
            "approval_id": next_approval["approval_id"], "session_epoch": next_approval["session_epoch"],
            "canonical_sha256": next_approval["canonical_sha256"],
            "scenario": True, "operation_id": op}, headers=h)
        assert old_export.status_code == 409
        assert old_export.json()["error"]["code"] == "SCENARIO_OPERATION_STALE"
        old_replay = client.post("/v1/business/production/decision/scenario", json={
            "approval_id": next_approval["approval_id"],
            "session_epoch": next_approval["session_epoch"],
            "canonical_sha256": next_approval["canonical_sha256"],
            "solver": "exact_reference", "operation": {
                "type": "machine_unavailable", "machine": "M"}, "operation_id": op}, headers=h)
        assert old_replay.status_code == 409
        assert old_replay.json()["error"]["code"] == "SCENARIO_OPERATION_STALE"


def test_editor_maintenance_empty_windows_and_horizon(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        for available, maintenance, expected_field in (
            ([(0, 10)], [(2, 5), (4, 6)], "start"),
            ([(0, 4), (6, 10)], [(3, 7)], "calendar"),
            ([(0, 4), (6, 10)], [(4, 6)], "calendar"),
        ):
            start = begin(client, h)
            wire = payload(start, available)
            wire["machine_calendars"]["M"]["maintenance"] = [
                {"row_id": str(uuid.uuid4()), "start": str(a), "end": str(b)}
                for a, b in maintenance]
            response = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
            assert response.status_code == 422
            issue = response.json()["error"]["details"]["issues"][0]
            assert issue["machine_id"] == "M" and issue["kind"] == "maintenance"
            assert issue["field"] == expected_field
            assert api.v2_store.active[api.v2_store.owner(client.cookies["qit_production_v2"])]["status"] == "EDITING"
            if expected_field == "start":
                wire["machine_calendars"]["M"]["maintenance"][1].update(start="5", end="6")
            else:
                wire["machine_calendars"]["M"]["maintenance"][0].update(start="1", end="2")
            repaired = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
            assert repaired.status_code == 200
        for available, maintenance in (([], []), ([(0, 8)], [(0, 8)])):
            start = begin(client, h)
            wire = payload(start, available)
            wire["machine_calendars"]["M"]["maintenance"] = [
                {"row_id": str(uuid.uuid4()), "start": str(a), "end": str(b)}
                for a, b in maintenance]
            preview = client.post("/v1/business/production/editor/preview", json=wire, headers=h)
            assert preview.status_code == 200
            calendar = preview.json()["canonical_problem"]["machine_calendars"]["M"]
            assert preview.json()["canonical_problem"]["horizon"] == 10
            assert preview.json()["canonical_problem"]["time_unit"] == "minute"
            assert not any(all(not (a <= t < b) for a, b in calendar["maintenance"])
                           for left, right in calendar["available"] for t in range(left, right))
            approval = client.post("/v1/business/production/approve", json={
                "preview_id": preview.json()["preview_id"],
                "canonical_sha256": preview.json()["canonical_sha256"],
                "session_epoch": preview.json()["session_epoch"]}, headers=h).json()
            base = {"approval_id": approval["approval_id"],
                    "session_epoch": approval["session_epoch"],
                    "canonical_sha256": approval["canonical_sha256"]}
            exact = client.post("/v1/business/production/decision/solve",
                                json={**base, "solver": "exact_reference"}, headers=h)
            heuristic = client.post("/v1/business/production/decision/solve",
                                    json={**base, "solver": "classical_heuristic"}, headers=h)
            assert exact.status_code == 422 and exact.json()["error"]["code"] == "NO_FEASIBLE_SCHEDULE"
            assert heuristic.status_code == 422 and heuristic.json()["error"]["code"] == "HEURISTIC_NO_SCHEDULE"
        start = begin(client, h)
        at_end = payload(start, [(0, 10)])
        at_end["horizon"] = "8"
        rejected = client.post("/v1/business/production/editor/preview", json=at_end, headers=h)
        assert rejected.status_code == 422
        assert rejected.json()["error"]["details"]["issues"][0]["field"] == "end"
        at_end["horizon"] = "0"
        zero = client.post("/v1/business/production/editor/preview", json=at_end, headers=h)
        assert zero.status_code == 422
        assert zero.json()["error"]["details"]["issues"][0]["field"] == "horizon"
        at_end["horizon"] = "8"
        at_end["machine_calendars"]["M"]["available"][0]["end"] = "8"
        first_preview = client.post("/v1/business/production/editor/preview", json=at_end, headers=h)
        assert first_preview.status_code == 200
        first_approval = client.post("/v1/business/production/approve", json={
            "preview_id": first_preview.json()["preview_id"],
            "canonical_sha256": first_preview.json()["canonical_sha256"],
            "session_epoch": first_preview.json()["session_epoch"]}, headers=h).json()
        reopened = client.post("/v1/business/production/editor/start", json={
            "source": {"kind": "import_approval", "id": first_approval["approval_id"],
                       "canonical_sha256": first_approval["canonical_sha256"]},
            "session_epoch": first_approval["session_epoch"]}, headers=h).json()
        at_end["edit_id"] = reopened["edit_id"]
        at_end["session_epoch"] = reopened["session_epoch"]
        at_end["horizon"] = "9"
        second_preview = client.post("/v1/business/production/editor/preview", json=at_end, headers=h)
        assert second_preview.status_code == 200
        assert second_preview.json()["canonical_sha256"] != first_approval["canonical_sha256"]
        old = client.post("/v1/business/production/decision/solve", json={
            "approval_id": first_approval["approval_id"],
            "canonical_sha256": first_approval["canonical_sha256"],
            "session_epoch": first_approval["session_epoch"]}, headers=h)
        assert old.status_code == 409


def test_editor_approved_solve_compare_scenario_export(monkeypatch):
    monkeypatch.setattr(api, "v2_store", SnapshotStore())
    with TestClient(api.app, base_url="http://127.0.0.1") as client:
        h = tab()
        files = {kind: (kind + ".csv", template_bytes_v2(kind))
                 for kind in ("machines", "jobs", "calendar", "metadata")}
        old = client.post("/v1/business/production/preview", files=files).json()
        epoch = client.post("/v1/business/production/editor/state", json={}, headers=h).json()["session_epoch"]
        started = client.post("/v1/business/production/editor/start", json={
            "source": {"kind": "import_preview", "id": old["preview_id"],
                       "canonical_sha256": old["canonical_sha256"]},
            "session_epoch": epoch}, headers=h).json()
        calendars = {machine: {kind: [
            {"row_id": str(uuid.uuid4()), "start": str(a), "end": str(b)}
            for a, b in old["canonical_problem"]["machine_calendars"][machine][kind]]
            for kind in ("available", "maintenance")}
            for machine in old["canonical_problem"]["machines"]}
        calendars["M1"]["maintenance"][0].update(start="2", end="3")
        preview = client.post("/v1/business/production/editor/preview", json={
            "edit_id": started["edit_id"], "session_epoch": started["session_epoch"],
            "editor_revision": 1, "horizon": "10", "time_unit": "minute",
            "machine_calendars": calendars}, headers=h).json()
        expected = copy.deepcopy(old["canonical_problem"])
        expected["machine_calendars"]["M1"]["maintenance"][0] = [2, 3]
        assert preview["canonical_problem"] == expected
        assert preview["canonical_sha256"] != old["canonical_sha256"]
        old_preview = client.post("/v1/business/production/approve", json={
            "preview_id": old["preview_id"], "canonical_sha256": old["canonical_sha256"]})
        assert old_preview.status_code == 409
        approval = client.post("/v1/business/production/approve", json={
            "preview_id": preview["preview_id"], "canonical_sha256": preview["canonical_sha256"],
            "session_epoch": preview["session_epoch"]}, headers=h).json()
        base = {"approval_id": approval["approval_id"], "session_epoch": approval["session_epoch"],
                "canonical_sha256": approval["canonical_sha256"]}
        solved = client.post("/v1/business/production/decision/solve",
                             json={**base, "solver": "exact_reference"}, headers=h)
        assert solved.status_code == 200, solved.text
        compared = client.post("/v1/business/production/decision/compare", json=base, headers=h)
        assert compared.status_code == 200, compared.text
        assert compared.json()["problem"] == solved.json()["problem"] == preview["canonical_problem"]
        operation_id = str(uuid.uuid4())
        scenario = client.post("/v1/business/production/decision/scenario", json={
            **base, "solver": "exact_reference",
            "operation": {"type": "machine_unavailable", "machine": "M1"},
            "operation_id": operation_id}, headers=h)
        assert scenario.status_code == 200, scenario.text
        assert scenario.json()["baseline"]["problem"] == preview["canonical_problem"]
        assert scenario.json()["scenario"]["problem"]["horizon"] == 10
        assert scenario.json()["scenario"]["problem"]["time_unit"] == "minute"
        assert "M1" not in scenario.json()["scenario"]["problem"]["machine_calendars"]
        exported = client.post("/v1/business/production/decision/export", json={
            **base, "scenario": True, "operation_id": operation_id}, headers=h)
        assert exported.status_code == 200
        assert exported.json() == scenario.json()
        downloaded = json.loads(exported.content)
        assert downloaded["operation_id"] == operation_id
        assert downloaded["baseline"]["problem"] == expected
        assert downloaded["scenario"]["problem"]["machine_calendars"].get("M2") == \
            expected["machine_calendars"]["M2"]
        assert downloaded["impact"]["outcome"] in ("FEASIBLE", "PROVEN_INFEASIBLE", "NO_SOLUTION_FOUND")
        problem = parse_problem_dict(downloaded["baseline"]["problem"])
        scheduled = [ScheduledJob(x["job_id"], x["machine_id"], x["start_time"], x["completion_time"])
                     for x in downloaded["baseline"]["result"]["solution"]]
        assert validate_scheduling_candidate(problem, SchedulingCandidate(
            scheduled, "independent", reported_makespan=downloaded["baseline"]["result"]["objective_value"]
        )).validation_status == "VALID"
