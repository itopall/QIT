"""Synthetic tests for the M7-a membership evidence evaluator (M7A-T4).

All inputs are fixed synthetic ``/proc/<pid>/stat``, ``cgroup.procs`` and
``/proc/<pid>/cgroup`` texts. No test reads a real ``/proc`` or cgroup file,
reads a PID, starts or signals a process, or writes any file.

- Stat: ``/proc/<pid>/stat`` parsing (PID, comm, starttime) fails closed.
- Procs: ``cgroup.procs`` parsing fails closed; repeated PIDs are rejected.
- Evaluate: snapshot evaluation and the four result statuses.
- Request: invalid expected values.
- Record: immutable, unbound result record.
- T4 static checks: AST inspection of the implementation module.
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from experiments.m3.m7_membership_evidence import (
    CHECK_NAMES,
    EVIDENCE_CLASS,
    MAX_CGROUP_PROCS_CHARS,
    MAX_COMM_BYTES,
    MAX_PROC_STAT_CHARS,
    MAX_STAT_FIELDS,
    MIN_STAT_FIELDS,
    PID_MAX_LIMIT,
    STARTTIME_LIMIT,
    STATUS_INSUFFICIENT_EVIDENCE,
    STATUS_INVALID_EVIDENCE,
    STATUS_MISMATCH,
    STATUS_VERIFIED_SYNTHETIC,
    ExpectedMembership,
    InvalidMembershipRequestError,
    MembershipEvidenceError,
    MembershipEvidenceInsufficientError,
    MembershipEvidenceInvalidError,
    MembershipEvidenceResult,
    ProcStatRecord,
    SyntheticMembershipSnapshot,
    evaluate_membership_evidence,
    parse_cgroup_procs,
    parse_proc_stat,
)
from experiments.m3.m7_errors import M7SecurityError

WORKER_PID = 4242
WORKER_STARTTIME = 987654
WORKER_PATH = "/qit.slice/case-001/worker"


def _stat(
    pid: object = WORKER_PID,
    comm: str = "qit-worker",
    state: str = "S",
    starttime: object = WORKER_STARTTIME,
    field_count: int = MIN_STAT_FIELDS,
    newline: bool = True,
) -> str:
    """Build a synthetic stat line with ``field_count`` fields; field 22 is starttime."""
    fields = [str(pid), f"({comm})", state]
    for index in range(4, field_count + 1):
        fields.append(str(starttime) if index == 22 else str(index))
    return " ".join(fields) + ("\n" if newline else "")


VALID_STAT = _stat()
VALID_PROCS = f"17\n{WORKER_PID}\n9001\n"
VALID_CGROUP = f"0::{WORKER_PATH}\n"
EXPECTED = ExpectedMembership(WORKER_PID, WORKER_STARTTIME)
EXPECTED_WITH_PATH = ExpectedMembership(WORKER_PID, WORKER_STARTTIME, WORKER_PATH)


def _snapshot(
    stat: object = VALID_STAT, procs: object = VALID_PROCS, cgroup: object = None
) -> SyntheticMembershipSnapshot:
    return SyntheticMembershipSnapshot(proc_stat_text=stat, cgroup_procs_text=procs, proc_cgroup_text=cgroup)


def _checks(result: MembershipEvidenceResult) -> dict[str, str]:
    return dict(result.checks)


# ---------------------------------------------------------------- stat parsing


class TestParseProcStat:
    def test_valid_record(self) -> None:
        record = parse_proc_stat(VALID_STAT)
        assert record == ProcStatRecord(
            pid=WORKER_PID, comm="qit-worker", state="S", starttime_ticks=WORKER_STARTTIME, field_count=52
        )

    def test_without_trailing_newline(self) -> None:
        assert parse_proc_stat(_stat(newline=False)).starttime_ticks == WORKER_STARTTIME

    @pytest.mark.parametrize(
        "comm",
        [
            "my worker",
            " lead",
            "trail ",
            "a  b",
            "(x)",
            "a)b",
            "a) S 1 2 3",
            "((",
            "))",
            ") (",
            "",
            "kworker/u16:2-ev",
            "çalışan",
        ],
        ids=[
            "space", "leading-space", "trailing-space", "double-space", "parens", "close-paren",
            "fake-fields", "open-open", "close-close", "close-space-open", "empty", "slash-colon", "utf8",
        ],
    )
    def test_comm_with_spaces_and_parentheses(self, comm: str) -> None:
        record = parse_proc_stat(_stat(comm=comm))
        assert record.comm == comm
        assert record.pid == WORKER_PID
        assert record.starttime_ticks == WORKER_STARTTIME

    def test_comm_mimicking_fields_does_not_shift_starttime(self) -> None:
        comm = "x) R " + " ".join(["1"] * 10)
        record = parse_proc_stat(_stat(comm=comm[:MAX_COMM_BYTES]))
        assert record.starttime_ticks == WORKER_STARTTIME and record.state == "S"

    def test_comm_at_size_limit(self) -> None:
        assert parse_proc_stat(_stat(comm="a" * MAX_COMM_BYTES)).comm == "a" * MAX_COMM_BYTES

    @pytest.mark.parametrize(
        "comm",
        ["a" * (MAX_COMM_BYTES + 1), "é" * (MAX_COMM_BYTES // 2 + 1), "a\nb", "a\x00b", "a\tb", "a\x1bb",
         "a\x7fb", "a​b", "a b", "a\ud800b"],
        ids=["long", "long-utf8", "newline", "nul", "tab", "escape", "del", "zero-width", "line-sep",
             "surrogate"],
    )
    def test_invalid_comm(self, comm: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(_stat(comm=comm))

    @pytest.mark.parametrize("state", list("RSDZTtWXxKPI"))
    def test_all_state_letters(self, state: str) -> None:
        assert parse_proc_stat(_stat(state=state)).state == state

    @pytest.mark.parametrize("state", ["Q", "s", "1", "SS", "", "?"])
    def test_invalid_state(self, state: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(_stat(state=state))

    @pytest.mark.parametrize("field_count", [MIN_STAT_FIELDS, 53, MAX_STAT_FIELDS])
    def test_accepted_field_counts(self, field_count: int) -> None:
        assert parse_proc_stat(_stat(field_count=field_count)).field_count == field_count

    @pytest.mark.parametrize("field_count", [3, 21, 22, 44, MIN_STAT_FIELDS - 1, MAX_STAT_FIELDS + 1])
    def test_missing_or_excess_fields(self, field_count: int) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(_stat(field_count=field_count))

    @pytest.mark.parametrize(
        "text",
        [
            "4242",
            "4242 (qit-worker)",
            "4242 (qit-worker) S",
            "4242 (qit-worker",
            "4242 qit-worker S 1",
            "(qit-worker) S 1",
        ],
        ids=["pid-only", "no-fields", "state-only", "unclosed-comm", "no-parens", "no-pid"],
    )
    def test_truncated_records(self, text: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(text)

    @pytest.mark.parametrize(
        "pid",
        ["0", "-1", "+1", "04242", "4242.0", "0x10", "abc", "", " 4242", "4_242", "４２４２", "٤٢", "1e3",
         str(PID_MAX_LIMIT + 1), "99999999"],
        ids=["zero", "negative", "plus", "leading-zero", "float", "hex", "alpha", "empty", "padded",
             "underscore", "fullwidth", "arabic-indic", "exponent", "above-limit", "eight-digits"],
    )
    def test_invalid_pid(self, pid: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(_stat(pid=pid))

    def test_pid_at_limit(self) -> None:
        assert parse_proc_stat(_stat(pid=PID_MAX_LIMIT)).pid == PID_MAX_LIMIT

    @pytest.mark.parametrize(
        "starttime",
        ["-1", "-5", "+5", "007", "1.5", "0x1f", "abc", "", "１", "1_0", str(STARTTIME_LIMIT),
         "9" * 20, "9" * 21],
        ids=["minus-one", "negative", "plus", "leading-zero", "float", "hex", "alpha", "empty",
             "fullwidth", "underscore", "at-2^64", "20-nines", "21-digits"],
    )
    def test_invalid_starttime(self, starttime: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(_stat(starttime=starttime))

    @pytest.mark.parametrize("starttime", [0, 1, STARTTIME_LIMIT - 1])
    def test_starttime_bounds(self, starttime: int) -> None:
        assert parse_proc_stat(_stat(starttime=starttime)).starttime_ticks == starttime

    def test_negative_non_starttime_field_is_accepted(self) -> None:
        # Fields such as priority and nice are signed in the kernel format.
        text = VALID_STAT.replace(" 18 ", " -2 ", 1).replace(" 19 ", " -20 ", 1)
        assert parse_proc_stat(text).starttime_ticks == WORKER_STARTTIME

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda t: t.replace(" (", "  (", 1),
            lambda t: t.replace(") ", ")  ", 1),
            lambda t: t.replace(") ", ")", 1),
            lambda t: t.replace(" 5 ", "  5 ", 1),
            lambda t: t.replace(" 5 ", "\t5 ", 1),
            lambda t: t[:-1] + " \n",
            lambda t: t + "\n",
            lambda t: t[:-1] + "\r\n",
            lambda t: t + VALID_STAT,
            lambda t: " " + t,
            lambda t: "\n" + t,
            lambda t: t.replace(" 5 ", " -0 ", 1),
            lambda t: t.replace(" 5 ", " 05 ", 1),
            lambda t: t.replace(" 5 ", " x ", 1),
            lambda t: t.replace(" 5 ", " ) ", 1),
        ],
        ids=[
            "double-space-before-comm", "double-space-after-comm", "no-space-after-comm",
            "double-space-field", "tab-separator", "trailing-space", "double-newline", "crlf",
            "two-records", "leading-space", "leading-newline", "negative-zero", "leading-zero-field",
            "alpha-field", "paren-in-field",
        ],
    )
    def test_malformed_layout(self, mutate) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(mutate(VALID_STAT))

    @pytest.mark.parametrize("value", [None, b"4242 (x) S", 4242, ["4242"], bytearray(b"1")],
                             ids=["none", "bytes", "int", "list", "bytearray"])
    def test_non_text(self, value: object) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(value)

    def test_str_subclass_rejected(self) -> None:
        class _Str(str):
            pass

        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(_Str(VALID_STAT))

    def test_empty_is_insufficient(self) -> None:
        with pytest.raises(MembershipEvidenceInsufficientError):
            parse_proc_stat("")

    def test_oversized(self) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_proc_stat(VALID_STAT + " " * MAX_PROC_STAT_CHARS)

    @pytest.mark.parametrize(
        ("field", "value"),
        [("pid", 0), ("pid", True), ("pid", "1"), ("comm", 5), ("comm", "a\nb"), ("state", "Q"),
         ("state", ""), ("starttime_ticks", -1), ("starttime_ticks", 1.0), ("field_count", 51),
         ("field_count", MAX_STAT_FIELDS + 1)],
    )
    def test_record_rejects_invalid_fields(self, field: str, value: object) -> None:
        kwargs = dataclasses.asdict(parse_proc_stat(VALID_STAT))
        kwargs[field] = value
        with pytest.raises(MembershipEvidenceInvalidError):
            ProcStatRecord(**kwargs)


# ---------------------------------------------------------------- cgroup.procs parsing


class TestParseCgroupProcs:
    @pytest.mark.parametrize(
        ("text", "pids"),
        [
            ("1\n", (1,)),
            (f"{WORKER_PID}\n", (WORKER_PID,)),
            ("9001\n17\n4242\n", (9001, 17, 4242)),
            (f"{PID_MAX_LIMIT}\n", (PID_MAX_LIMIT,)),
        ],
        ids=["single", "worker", "unordered", "limit"],
    )
    def test_valid_lists(self, text: str, pids: tuple[int, ...]) -> None:
        assert parse_cgroup_procs(text) == pids

    def test_empty_is_insufficient(self) -> None:
        with pytest.raises(MembershipEvidenceInsufficientError):
            parse_cgroup_procs("")

    @pytest.mark.parametrize(
        "text",
        [
            "\n", "\n\n", "1\n\n2\n", "\n1\n", "1", "1\n2", "-1\n", "-4242\n", "0\n", "+1\n", "01\n",
            " 1\n", "1 \n", "1\t\n", "1\r\n", "1 2\n", "1,2\n", "abc\n", "1.0\n", "0x1\n", "１\n",
            "1_0\n", f"{PID_MAX_LIMIT + 1}\n", "99999999\n", "1\x00\n",
        ],
        ids=[
            "newline-only", "two-newlines", "blank-middle", "blank-first", "unterminated-single",
            "unterminated-last", "minus-one", "negative", "zero", "plus", "leading-zero", "leading-space",
            "trailing-space", "tab", "crlf", "two-per-line", "comma", "alpha", "float", "hex", "fullwidth",
            "underscore", "above-limit", "eight-digits", "nul",
        ],
    )
    def test_malformed(self, text: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_cgroup_procs(text)

    @pytest.mark.parametrize("text", ["1\n1\n", f"{WORKER_PID}\n17\n{WORKER_PID}\n", "5\n6\n7\n5\n"],
                             ids=["adjacent", "worker-repeated", "first-last"])
    def test_repeated_pid_rejected(self, text: str) -> None:
        with pytest.raises(MembershipEvidenceInvalidError, match="repeated PID"):
            parse_cgroup_procs(text)

    @pytest.mark.parametrize("value", [None, b"1\n", 1, ["1"], (1,)], ids=["none", "bytes", "int", "list", "tuple"])
    def test_non_text(self, value: object) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_cgroup_procs(value)

    def test_oversized(self) -> None:
        with pytest.raises(MembershipEvidenceInvalidError):
            parse_cgroup_procs("1\n" * (MAX_CGROUP_PROCS_CHARS // 2 + 1))


# ---------------------------------------------------------------- evaluation


class TestEvaluate:
    def test_all_conditions_verified_synthetic(self) -> None:
        result = evaluate_membership_evidence(_snapshot(), EXPECTED)
        assert result.status == STATUS_VERIFIED_SYNTHETIC and result.verified_synthetic
        assert _checks(result) == {
            "proc_stat_format": "PASS",
            "cgroup_procs_format": "PASS",
            "proc_cgroup_format": "NOT_REQUESTED",
            "pid_match": "PASS",
            "starttime_match": "PASS",
            "pid_in_cgroup_procs": "PASS",
            "cgroup_path_match": "NOT_REQUESTED",
        }
        assert result.identity_binding == "NOT_ESTABLISHED"
        assert result.kernel_membership == "UNVERIFIED"

    def test_all_conditions_with_cgroup_path_verified_synthetic(self) -> None:
        result = evaluate_membership_evidence(_snapshot(cgroup=VALID_CGROUP), EXPECTED_WITH_PATH)
        assert result.status == STATUS_VERIFIED_SYNTHETIC
        assert set(_checks(result).values()) == {"PASS"}

    def test_comm_with_parentheses_verified(self) -> None:
        result = evaluate_membership_evidence(_snapshot(stat=_stat(comm="a) (b c")), EXPECTED)
        assert result.status == STATUS_VERIFIED_SYNTHETIC

    def test_single_member_list(self) -> None:
        result = evaluate_membership_evidence(_snapshot(procs=f"{WORKER_PID}\n"), EXPECTED)
        assert result.status == STATUS_VERIFIED_SYNTHETIC

    def test_pid_mismatch(self) -> None:
        result = evaluate_membership_evidence(_snapshot(stat=_stat(pid=WORKER_PID + 1)), EXPECTED)
        assert result.status == STATUS_MISMATCH
        assert _checks(result)["pid_match"] == "FAIL"
        assert _checks(result)["pid_in_cgroup_procs"] == "PASS"

    @pytest.mark.parametrize("starttime", [WORKER_STARTTIME - 1, WORKER_STARTTIME + 1, 0])
    def test_starttime_mismatch(self, starttime: int) -> None:
        # Same PID, different starttime: the PID-reuse case at text level.
        result = evaluate_membership_evidence(_snapshot(stat=_stat(starttime=starttime)), EXPECTED)
        assert result.status == STATUS_MISMATCH
        assert _checks(result)["starttime_match"] == "FAIL"
        assert _checks(result)["pid_match"] == "PASS"

    @pytest.mark.parametrize("procs", ["17\n9001\n", "42\n", "4241\n4243\n", "42420\n", "424\n"],
                             ids=["others", "prefix", "neighbours", "superstring", "substring"])
    def test_membership_absent(self, procs: str) -> None:
        result = evaluate_membership_evidence(_snapshot(procs=procs), EXPECTED)
        assert result.status == STATUS_MISMATCH
        assert _checks(result)["pid_in_cgroup_procs"] == "FAIL"

    def test_stat_of_other_process_listed_in_procs(self) -> None:
        # Stat and procs agree with each other but not with the expected PID.
        other = 9001
        result = evaluate_membership_evidence(_snapshot(stat=_stat(pid=other), procs=f"{other}\n"), EXPECTED)
        assert result.status == STATUS_MISMATCH
        assert _checks(result)["pid_match"] == "FAIL" and _checks(result)["pid_in_cgroup_procs"] == "FAIL"

    def test_cgroup_path_mismatch(self) -> None:
        result = evaluate_membership_evidence(_snapshot(cgroup="0::/qit.slice/case-002/worker\n"), EXPECTED_WITH_PATH)
        assert result.status == STATUS_MISMATCH
        assert _checks(result)["cgroup_path_match"] == "FAIL"

    @pytest.mark.parametrize("cgroup", ["0::/qit.slice//worker\n", "1:cpu:/a\n0::/a\n", "garbage", 7],
                             ids=["double-slash", "hybrid", "garbage", "non-text"])
    def test_cgroup_text_invalid(self, cgroup: object) -> None:
        result = evaluate_membership_evidence(_snapshot(cgroup=cgroup), EXPECTED_WITH_PATH)
        assert result.status == STATUS_INVALID_EVIDENCE
        assert _checks(result)["proc_cgroup_format"] == "INVALID"
        assert _checks(result)["cgroup_path_match"] == "NOT_EVALUATED"

    def test_cgroup_text_required_when_path_expected(self) -> None:
        result = evaluate_membership_evidence(_snapshot(), EXPECTED_WITH_PATH)
        assert result.status == STATUS_INSUFFICIENT_EVIDENCE
        assert _checks(result)["proc_cgroup_format"] == "MISSING"

    def test_cgroup_text_not_evaluated_without_expected_path(self) -> None:
        result = evaluate_membership_evidence(_snapshot(cgroup="garbage"), EXPECTED)
        assert result.status == STATUS_VERIFIED_SYNTHETIC
        assert _checks(result)["proc_cgroup_format"] == "NOT_REQUESTED"

    def test_missing_snapshot(self) -> None:
        result = evaluate_membership_evidence(None, EXPECTED)
        assert result.status == STATUS_INSUFFICIENT_EVIDENCE
        assert not result.verified_synthetic
        assert _checks(result)["proc_stat_format"] == "MISSING"

    @pytest.mark.parametrize(
        "snapshot",
        [
            {"proc_stat_text": VALID_STAT, "cgroup_procs_text": VALID_PROCS},
            (VALID_STAT, VALID_PROCS),
            VALID_STAT,
            object(),
        ],
        ids=["dict", "tuple", "str", "object"],
    )
    def test_corrupt_snapshot_type(self, snapshot: object) -> None:
        result = evaluate_membership_evidence(snapshot, EXPECTED)
        assert result.status == STATUS_INVALID_EVIDENCE

    def test_snapshot_subclass_rejected(self) -> None:
        class _Snap(SyntheticMembershipSnapshot):
            pass

        result = evaluate_membership_evidence(_Snap(VALID_STAT, VALID_PROCS), EXPECTED)
        assert result.status == STATUS_INVALID_EVIDENCE

    @pytest.mark.parametrize(
        ("stat", "procs", "status"),
        [
            (None, VALID_PROCS, STATUS_INSUFFICIENT_EVIDENCE),
            (VALID_STAT, None, STATUS_INSUFFICIENT_EVIDENCE),
            ("", VALID_PROCS, STATUS_INSUFFICIENT_EVIDENCE),
            (VALID_STAT, "", STATUS_INSUFFICIENT_EVIDENCE),
            (None, None, STATUS_INSUFFICIENT_EVIDENCE),
            ("4242 (x", VALID_PROCS, STATUS_INVALID_EVIDENCE),
            (VALID_STAT, "4242", STATUS_INVALID_EVIDENCE),
            (VALID_STAT, "-4242\n", STATUS_INVALID_EVIDENCE),
            (VALID_STAT, f"{WORKER_PID}\n{WORKER_PID}\n", STATUS_INVALID_EVIDENCE),
            (b"4242 (x) S", VALID_PROCS, STATUS_INVALID_EVIDENCE),
            (VALID_STAT, [WORKER_PID], STATUS_INVALID_EVIDENCE),
            # Invalid outranks missing, and missing outranks mismatch.
            ("4242 (x", None, STATUS_INVALID_EVIDENCE),
            (_stat(pid=1), None, STATUS_INSUFFICIENT_EVIDENCE),
            (None, "17\n", STATUS_INSUFFICIENT_EVIDENCE),
            (_stat(starttime=1), "4242\n4242\n", STATUS_INVALID_EVIDENCE),
        ],
        ids=[
            "stat-missing", "procs-missing", "stat-empty", "procs-empty", "both-missing", "stat-truncated",
            "procs-unterminated", "procs-negative", "procs-repeated", "stat-bytes", "procs-list",
            "invalid-over-missing", "missing-over-mismatch", "missing-over-absent", "invalid-over-mismatch",
        ],
    )
    def test_incomplete_or_corrupt_components(self, stat: object, procs: object, status: str) -> None:
        result = evaluate_membership_evidence(_snapshot(stat=stat, procs=procs), EXPECTED)
        assert result.status == status
        assert not result.verified_synthetic

    def test_comparisons_not_evaluated_on_invalid_input(self) -> None:
        result = evaluate_membership_evidence(_snapshot(stat="bad", procs="bad"), EXPECTED)
        checks = _checks(result)
        assert checks["pid_match"] == checks["starttime_match"] == checks["pid_in_cgroup_procs"] == "NOT_EVALUATED"

    def test_never_raises_on_evidence_problems(self) -> None:
        for stat in (None, "", "x", 5, VALID_STAT):
            for procs in (None, "", "x", 5, VALID_PROCS):
                for cgroup in (None, "", "x", 5, VALID_CGROUP):
                    result = evaluate_membership_evidence(_snapshot(stat, procs, cgroup), EXPECTED_WITH_PATH)
                    verified = stat is VALID_STAT and procs is VALID_PROCS and cgroup is VALID_CGROUP
                    assert result.verified_synthetic is verified

    def test_deterministic(self) -> None:
        a = evaluate_membership_evidence(_snapshot(), EXPECTED)
        b = evaluate_membership_evidence(_snapshot(), EXPECTED)
        assert a == b and hash(a) == hash(b)


# ---------------------------------------------------------------- request validation


class TestRequest:
    @pytest.mark.parametrize(
        ("pid", "starttime"),
        [(0, 1), (-1, 1), (PID_MAX_LIMIT + 1, 1), (True, 1), ("4242", 1), (4242.0, 1), (None, 1),
         (1, -1), (1, STARTTIME_LIMIT), (1, False), (1, "1"), (1, 1.0), (1, None)],
    )
    def test_invalid_expected_values(self, pid: object, starttime: object) -> None:
        with pytest.raises(InvalidMembershipRequestError):
            ExpectedMembership(pid, starttime)  # type: ignore[arg-type]

    @pytest.mark.parametrize("path", ["", "relative", "/a/../b", "/a//b", "/a/", b"/a", 1],
                             ids=["empty", "relative", "dotdot", "double-slash", "trailing", "bytes", "int"])
    def test_invalid_expected_cgroup_path(self, path: object) -> None:
        with pytest.raises(InvalidMembershipRequestError):
            ExpectedMembership(WORKER_PID, WORKER_STARTTIME, path)  # type: ignore[arg-type]

    @pytest.mark.parametrize("expected", [None, (WORKER_PID, WORKER_STARTTIME), {"pid": WORKER_PID}, WORKER_PID])
    def test_expected_wrong_type(self, expected: object) -> None:
        with pytest.raises(InvalidMembershipRequestError):
            evaluate_membership_evidence(_snapshot(), expected)

    def test_tampered_expected_revalidated(self) -> None:
        expected = ExpectedMembership(WORKER_PID, WORKER_STARTTIME)
        object.__setattr__(expected, "pid", 0)
        with pytest.raises(InvalidMembershipRequestError):
            evaluate_membership_evidence(_snapshot(), expected)

    def test_request_error_before_evidence(self) -> None:
        expected = ExpectedMembership(WORKER_PID, WORKER_STARTTIME)
        object.__setattr__(expected, "starttime_ticks", -1)
        with pytest.raises(InvalidMembershipRequestError):
            evaluate_membership_evidence(None, expected)

    def test_expected_frozen(self) -> None:
        with pytest.raises(dataclasses.FrozenInstanceError):
            EXPECTED.pid = 1  # type: ignore[misc]


# ---------------------------------------------------------------- errors and record


class TestErrorsAndRecord:
    def test_error_hierarchy(self) -> None:
        for cls in (InvalidMembershipRequestError, MembershipEvidenceInvalidError, MembershipEvidenceInsufficientError):
            assert issubclass(cls, MembershipEvidenceError) and issubclass(cls, M7SecurityError)

    @pytest.mark.parametrize(
        ("call", "secret"),
        [
            (lambda: parse_proc_stat(_stat(comm="SECRETNAME", state="Q")), "SECRETNAME"),
            (lambda: parse_proc_stat(_stat(pid=31337, starttime="-31337")), "31337"),
            (lambda: parse_cgroup_procs("31337\n31337\n"), "31337"),
            (lambda: parse_cgroup_procs("31337x\n"), "31337"),
            (lambda: ExpectedMembership(31337, -1), "31337"),
            (lambda: ExpectedMembership(1, 1, "/SECRET/../x"), "SECRET"),
        ],
    )
    def test_messages_do_not_echo_values(self, call, secret: str) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(M7SecurityError) as info:
            call()
        assert secret not in str(info.value)

    def test_record_frozen(self) -> None:
        result = evaluate_membership_evidence(_snapshot(), EXPECTED)
        for field in ("status", "checks", "identity_binding", "kernel_membership", "evidence_class"):
            with pytest.raises(dataclasses.FrozenInstanceError):
                setattr(result, field, "x")

    def test_record_fields(self) -> None:
        result = evaluate_membership_evidence(_snapshot(), EXPECTED)
        data = dataclasses.asdict(result)
        assert data["evidence_class"] == EVIDENCE_CLASS == "SYNTHETIC_MEMBERSHIP_TEXT_CONSISTENCY"
        assert tuple(name for name, _ in result.checks) == CHECK_NAMES
        assert data["expected_pid"] == WORKER_PID and data["expected_starttime_ticks"] == WORKER_STARTTIME

    def _verified_kwargs(self) -> dict[str, object]:
        return dict(
            (f.name, getattr(evaluate_membership_evidence(_snapshot(), EXPECTED), f.name))
            for f in dataclasses.fields(MembershipEvidenceResult)
        )

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("identity_binding", "ESTABLISHED"),
            ("identity_binding", "KERNEL_ATTESTED"),
            ("kernel_membership", "VERIFIED"),
            ("evidence_class", "KERNEL_CGROUP_MEMBERSHIP"),
            ("status", "VERIFIED"),
            ("status", STATUS_MISMATCH),
            ("expected_pid", 0),
            ("expected_cgroup_path", WORKER_PATH),
            ("checks", ()),
            ("checks", [("proc_stat_format", "PASS")]),
        ],
    )
    def test_record_cannot_claim_more(self, field: str, value: object) -> None:
        kwargs = self._verified_kwargs()
        kwargs[field] = value
        with pytest.raises(MembershipEvidenceInvalidError):
            MembershipEvidenceResult(**kwargs)  # type: ignore[arg-type]

    def test_record_cannot_label_failed_checks_verified(self) -> None:
        kwargs = self._verified_kwargs()
        checks = dict(kwargs["checks"])  # type: ignore[arg-type]
        checks["starttime_match"] = "FAIL"
        kwargs["checks"] = tuple(checks.items())
        with pytest.raises(MembershipEvidenceInvalidError):
            MembershipEvidenceResult(**kwargs)  # type: ignore[arg-type]

    def test_record_cannot_skip_required_check(self) -> None:
        kwargs = self._verified_kwargs()
        checks = dict(kwargs["checks"])  # type: ignore[arg-type]
        checks["pid_in_cgroup_procs"] = "NOT_REQUESTED"
        kwargs["checks"] = tuple(checks.items())
        with pytest.raises(MembershipEvidenceInvalidError):
            MembershipEvidenceResult(**kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------- T4 static checks

_M3_DIR = Path(__file__).resolve().parent
_IMPLEMENTATION_FILE = _M3_DIR / "m7_membership_evidence.py"

_ALLOWED_IMPORTS = frozenset(
    {
        "__future__", "collections.abc", "dataclasses", "re", "typing", "unicodedata",
        "experiments.m3.m7_errors", "experiments.m3.m7_cgroup_path_verifier",
    }
)
_FORBIDDEN_IDENTIFIERS = frozenset(
    {
        "open", "io", "os", "sys", "pathlib", "Path", "read_text", "read_bytes", "fdopen",
        "getpid", "getppid", "pidfd_open", "pidfd_send_signal", "pidfd_getfd", "waitpid",
        "subprocess", "Popen", "run", "call", "check_call", "check_output", "system", "popen",
        "fork", "forkpty", "posix_spawn", "posix_spawnp", "execv", "execve", "execvp", "execvpe",
        "clone", "clone3", "kill", "killpg", "signal",
        "setuid", "setgid", "seteuid", "setegid", "setreuid", "setregid", "setresuid", "setresgid",
        "setgroups", "initgroups", "setfsuid", "setfsgid", "prctl", "capset",
        "unshare", "setns", "mount", "write", "write_text", "write_bytes", "mkdir", "makedirs",
        "rmdir", "remove", "unlink", "rename", "replace", "chown", "chmod",
        "socket", "ctypes", "cffi", "multiprocessing", "threading", "mmap", "fcntl", "shutil", "tempfile",
        "read_and_verify", "strip", "lstrip", "rstrip", "splitlines", "lower", "upper", "casefold",
    }
)
_FORBIDDEN_STRING_FRAGMENTS = (
    "/proc", "/sys", "cgroup.procs", "cgroup.kill", "sudo", "pidfd", "/dev/", "/run/",
)


def _docstring_nodes(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


@pytest.fixture(scope="module")
def implementation_tree() -> ast.Module:
    return ast.parse(_IMPLEMENTATION_FILE.read_text(encoding="utf-8"), filename=str(_IMPLEMENTATION_FILE))


class TestT4StaticChecks:
    def test_imports_are_allowlisted(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name in _ALLOWED_IMPORTS, alias.name
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0 and node.module in _ALLOWED_IMPORTS, node.module

    def test_no_io_process_or_privilege_identifiers(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Name):
                assert node.id not in _FORBIDDEN_IDENTIFIERS, node.id
            elif isinstance(node, ast.Attribute):
                assert node.attr not in _FORBIDDEN_IDENTIFIERS, node.attr
            elif isinstance(node, ast.alias):
                assert node.name not in _FORBIDDEN_IDENTIFIERS, node.name

    def test_no_dynamic_code_execution(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec", "compile", "__import__", "getattr", "globals"}, node.func.id

    def test_no_system_path_string_literals(self, implementation_tree: ast.Module) -> None:
        docstrings = _docstring_nodes(implementation_tree)
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                lowered = node.value.lower()
                for fragment in _FORBIDDEN_STRING_FRAGMENTS:
                    assert fragment not in lowered, fragment

    def test_module_import_has_no_side_effects(self, implementation_tree: ast.Module) -> None:
        allowed = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.AnnAssign, ast.Assign)
        for node in implementation_tree.body:
            if isinstance(node, ast.Expr):
                assert isinstance(node.value, ast.Constant), node.lineno  # module docstring only
            else:
                assert isinstance(node, allowed), node.lineno
