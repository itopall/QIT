"""Synthetic tests for the M7-a P-2 reduced-credential verifier (M7A-T1).

All inputs are fixed synthetic ``/proc/<pid>/status`` texts or fake readers.
No test reads a real process status file, changes credentials, starts or
signals a process, or touches cgroups.

- S-01: a complete, valid reduced-credential status document is accepted.
- S-02: each policy violation is rejected with ``CredentialMismatchError``.
- S-03: missing or malformed evidence and invalid requests fail closed.
- R1: GATE-2 rework (F-1 bounded numerals, F-2 Groups separator, F-3 bounded
  duplicate message, D-1 root expectation rejected, D-2 request error class).
- P-2 static checks: AST inspection of the implementation modules.
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from experiments.m3 import m7_credential_verifier as verifier_module
from experiments.m3.m7_credential_verifier import (
    EVIDENCE_CLASS,
    IDENTITY_BINDING_NOT_ESTABLISHED,
    MAX_STATUS_BYTES,
    ProcStatusFields,
    _parse_id,
    VerifiedCredentialEvidence,
    parse_proc_status,
    read_and_verify,
    verify_reduced_credentials,
)
from experiments.m3.m7_errors import (
    CredentialMismatchError,
    EvidenceUnavailableError,
    InvalidCredentialRequestError,
    M7SecurityError,
)

WORKER_UID = 61001
WORKER_GID = 61002
SYNTHETIC_PID = 424242
CAP_BND_FULL = "000001ffffffffff"
ZERO_CAP = "0000000000000000"

_LINES: dict[str, str] = {
    "Uid": f"Uid:\t{WORKER_UID}\t{WORKER_UID}\t{WORKER_UID}\t{WORKER_UID}",
    "Gid": f"Gid:\t{WORKER_GID}\t{WORKER_GID}\t{WORKER_GID}\t{WORKER_GID}",
    "Groups": "Groups:\t",
    "CapInh": f"CapInh:\t{ZERO_CAP}",
    "CapPrm": f"CapPrm:\t{ZERO_CAP}",
    "CapEff": f"CapEff:\t{ZERO_CAP}",
    "CapBnd": f"CapBnd:\t{CAP_BND_FULL}",
    "CapAmb": f"CapAmb:\t{ZERO_CAP}",
    "NoNewPrivs": "NoNewPrivs:\t1",
}

_ORDER = (
    "Name:\tqit_worker_syn",
    "Umask:\t0077",
    "State:\tS (sleeping)",
    "Tgid:\t424242",
    "Pid:\t424242",
    "PPid:\t1",
    "TracerPid:\t0",
    "Uid",
    "Gid",
    "FDSize:\t64",
    "Groups",
    "VmRSS:\t   1024 kB",
    "CapInh",
    "CapPrm",
    "CapEff",
    "CapBnd",
    "CapAmb",
    "NoNewPrivs",
    "Seccomp:\t0",
    "Cpus_allowed_list:\t0-3",
    "voluntary_ctxt_switches:\t3",
)


def make_status(**overrides: str | None) -> str:
    """Build a synthetic status text; ``None`` removes a required line."""
    lines = []
    for entry in _ORDER:
        if entry in _LINES:
            value = overrides.get(entry, _LINES[entry])
            if value is not None:
                lines.append(value)
        else:
            lines.append(entry)
    return "\n".join(lines) + "\n"


VALID_STATUS = make_status()


@pytest.fixture(autouse=True)
def forbid_default_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    """Guarantee no test reaches the production ``/proc`` reader."""

    def _forbidden(pid: int) -> bytes:
        raise AssertionError("default /proc reader must not run in synthetic tests")

    monkeypatch.setattr(verifier_module, "_read_proc_status", _forbidden)


def _parse_and_verify(text: str) -> VerifiedCredentialEvidence:
    return verify_reduced_credentials(parse_proc_status(text), WORKER_UID, WORKER_GID)


# ---------------------------------------------------------------- S-01


class TestS01Positive:
    def test_valid_status_is_accepted(self) -> None:
        evidence = _parse_and_verify(VALID_STATUS)
        assert evidence.uid == (WORKER_UID,) * 4
        assert evidence.gid == (WORKER_GID,) * 4
        assert evidence.groups == ()
        assert (evidence.cap_inh, evidence.cap_prm, evidence.cap_eff, evidence.cap_amb) == (0, 0, 0, 0)
        assert evidence.cap_bnd == int(CAP_BND_FULL, 16)
        assert evidence.no_new_privs == 1
        assert evidence.expected_uid == WORKER_UID
        assert evidence.expected_gid == WORKER_GID
        assert evidence.evidence_class == EVIDENCE_CLASS
        assert evidence.identity_binding == IDENTITY_BINDING_NOT_ESTABLISHED

    def test_evidence_record_is_immutable(self) -> None:
        evidence = _parse_and_verify(VALID_STATUS)
        with pytest.raises(dataclasses.FrozenInstanceError):
            evidence.uid = (0, 0, 0, 0)  # type: ignore[misc]
        assert isinstance(evidence.uid, tuple)
        assert isinstance(evidence.groups, tuple)

    def test_parsed_fields_are_immutable(self) -> None:
        fields = parse_proc_status(VALID_STATUS)
        with pytest.raises(dataclasses.FrozenInstanceError):
            fields.no_new_privs = 1  # type: ignore[misc]

    @pytest.mark.parametrize("cap_bnd", [ZERO_CAP, CAP_BND_FULL, "ffffffffffffffff"])
    def test_cap_bnd_is_recorded_not_enforced(self, cap_bnd: str) -> None:
        evidence = _parse_and_verify(make_status(CapBnd=f"CapBnd:\t{cap_bnd}"))
        assert evidence.cap_bnd == int(cap_bnd, 16)

    def test_read_and_verify_with_fake_text_reader(self) -> None:
        calls: list[int] = []

        def reader(pid: int) -> str:
            calls.append(pid)
            return VALID_STATUS

        evidence = read_and_verify(SYNTHETIC_PID, WORKER_UID, WORKER_GID, reader=reader)
        assert calls == [SYNTHETIC_PID]
        assert evidence.identity_binding == IDENTITY_BINDING_NOT_ESTABLISHED

    def test_read_and_verify_with_fake_bytes_reader(self) -> None:
        evidence = read_and_verify(
            SYNTHETIC_PID, WORKER_UID, WORKER_GID, reader=lambda pid: VALID_STATUS.encode()
        )
        assert evidence.uid == (WORKER_UID,) * 4

    def test_space_separated_fields_and_no_trailing_newline(self) -> None:
        text = make_status(
            Uid=f"Uid: {WORKER_UID} {WORKER_UID} {WORKER_UID} {WORKER_UID} ",
            Groups="Groups:",
        ).rstrip("\n")
        assert _parse_and_verify(text).groups == ()


# ---------------------------------------------------------------- S-02


def _quad(values: list[int], key: str) -> str:
    return f"{key}:\t" + "\t".join(str(v) for v in values)


def _assert_mismatch(text: str, expected_label: str) -> None:
    with pytest.raises(CredentialMismatchError) as info:
        _parse_and_verify(text)
    message = str(info.value)
    assert expected_label in message
    assert "61999" not in message  # observed values never appear in messages


class TestS02Negative:
    @pytest.mark.parametrize("slot_index,slot", enumerate(["real", "effective", "saved", "filesystem"]))
    def test_wrong_uid_slot_rejected(self, slot_index: int, slot: str) -> None:
        values = [WORKER_UID] * 4
        values[slot_index] = 61999
        _assert_mismatch(make_status(Uid=_quad(values, "Uid")), f"Uid[{slot}]")

    @pytest.mark.parametrize("slot_index,slot", enumerate(["real", "effective", "saved", "filesystem"]))
    def test_wrong_gid_slot_rejected(self, slot_index: int, slot: str) -> None:
        values = [WORKER_GID] * 4
        values[slot_index] = 61999
        _assert_mismatch(make_status(Gid=_quad(values, "Gid")), f"Gid[{slot}]")

    def test_root_uid_with_nonroot_expectation_rejected(self) -> None:
        _assert_mismatch(make_status(Uid=_quad([0, 0, 0, 0], "Uid")), "Uid[real]")

    @pytest.mark.parametrize("groups", ["Groups:\t61999 ", "Groups:\t61002", "Groups:\t4 24 27 "])
    def test_non_empty_groups_rejected(self, groups: str) -> None:
        _assert_mismatch(make_status(Groups=groups), "Groups")

    @pytest.mark.parametrize("cap", ["CapInh", "CapPrm", "CapEff", "CapAmb"])
    @pytest.mark.parametrize("value", ["0000000000000001", "0000000000000080", "000001ffffffffff"])
    def test_non_zero_capability_rejected(self, cap: str, value: str) -> None:
        _assert_mismatch(make_status(**{cap: f"{cap}:\t{value}"}), cap)

    def test_no_new_privs_zero_rejected(self) -> None:
        _assert_mismatch(make_status(NoNewPrivs="NoNewPrivs:\t0"), "NoNewPrivs")

    def test_all_violations_are_named(self) -> None:
        text = make_status(Groups="Groups:\t27", CapEff=f"CapEff:\t{CAP_BND_FULL}", NoNewPrivs="NoNewPrivs:\t0")
        with pytest.raises(CredentialMismatchError) as info:
            _parse_and_verify(text)
        for label in ("Groups", "CapEff", "NoNewPrivs"):
            assert label in str(info.value)

    def test_mismatch_through_read_and_verify(self) -> None:
        with pytest.raises(CredentialMismatchError):
            read_and_verify(
                SYNTHETIC_PID,
                WORKER_UID,
                WORKER_GID,
                reader=lambda pid: make_status(NoNewPrivs="NoNewPrivs:\t0"),
            )

    def test_mismatch_is_not_evidence_unavailable(self) -> None:
        with pytest.raises(CredentialMismatchError) as info:
            _parse_and_verify(make_status(CapAmb="CapAmb:\t0000000000000001"))
        assert not isinstance(info.value, EvidenceUnavailableError)
        assert isinstance(info.value, M7SecurityError)


# ---------------------------------------------------------------- S-03


class TestS03MalformedEvidence:
    @pytest.mark.parametrize("field", sorted(_LINES))
    def test_missing_required_field_rejected(self, field: str) -> None:
        with pytest.raises(EvidenceUnavailableError, match=field):
            parse_proc_status(make_status(**{field: None}))

    @pytest.mark.parametrize("field", sorted(_LINES))
    def test_duplicate_required_field_rejected(self, field: str) -> None:
        text = VALID_STATUS + _LINES[field] + "\n"
        with pytest.raises(EvidenceUnavailableError, match="duplicate"):
            parse_proc_status(text)

    def test_duplicate_with_conflicting_value_rejected(self) -> None:
        # A later forged line must not override the first one.
        text = VALID_STATUS + "Uid:\t0\t0\t0\t0\n"
        with pytest.raises(EvidenceUnavailableError, match="duplicate"):
            parse_proc_status(text)

    def test_duplicate_non_required_field_rejected(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="duplicate"):
            parse_proc_status(VALID_STATUS + "Name:\tother\n")

    @pytest.mark.parametrize(
        "key,line",
        [
            ("Uid", "Uid:\t61001\t61001\t61001"),
            ("Uid", "Uid:\t61001\t61001\t61001\t61001\t61001"),
            ("Uid", "Uid:\t"),
            ("Gid", "Gid:\t61002\t61002\t61002"),
            ("Gid", "Gid:\t61002\t61002\t61002\t61002\t61002"),
        ],
    )
    def test_wrong_uid_gid_count_rejected(self, key: str, line: str) -> None:
        with pytest.raises(EvidenceUnavailableError, match=key):
            parse_proc_status(make_status(**{key: line}))

    @pytest.mark.parametrize(
        "key,line",
        [
            ("Uid", "Uid:\t61001\t-1\t61001\t61001"),
            ("Uid", "Uid:\t61001\t+61001\t61001\t61001"),
            ("Uid", "Uid:\t61001\t0x10\t61001\t61001"),
            ("Uid", "Uid:\t61001\t61_001\t61001\t61001"),
            ("Uid", "Uid:\t61001\t١\t61001\t61001"),
            ("Uid", "Uid:\t4294967295\t4294967295\t4294967295\t4294967295"),
            ("Uid", "Uid:\t99999999999\t61001\t61001\t61001"),
            ("Gid", "Gid:\tabc\t61002\t61002\t61002"),
            ("Gid", "Gid:\t61002,61002,61002,61002"),
            ("Groups", "Groups:\t4 x 27"),
            ("Groups", "Groups:\t-4"),
            ("NoNewPrivs", "NoNewPrivs:\t2"),
            ("NoNewPrivs", "NoNewPrivs:\tyes"),
            ("NoNewPrivs", "NoNewPrivs:\t"),
            ("NoNewPrivs", "NoNewPrivs:\t1 1"),
        ],
    )
    def test_invalid_decimal_rejected(self, key: str, line: str) -> None:
        with pytest.raises(EvidenceUnavailableError, match=key):
            parse_proc_status(make_status(**{key: line}))

    @pytest.mark.parametrize("cap", ["CapInh", "CapPrm", "CapEff", "CapAmb", "CapBnd"])
    @pytest.mark.parametrize(
        "value",
        [
            "",
            "0",
            "000000000000000",
            "00000000000000000",
            "000000000000000g",
            "0x00000000000000",
            "000000000000000A",
            "-000000000000001",
            "0000000000000000 0000000000000000",
        ],
    )
    def test_invalid_hexadecimal_rejected(self, cap: str, value: str) -> None:
        with pytest.raises(EvidenceUnavailableError, match=cap):
            parse_proc_status(make_status(**{cap: f"{cap}:\t{value}"}))

    @pytest.mark.parametrize("text", ["", "\n", "\n\n\n"])
    def test_empty_text_rejected(self, text: str) -> None:
        with pytest.raises(EvidenceUnavailableError):
            parse_proc_status(text)

    @pytest.mark.parametrize("value", [None, b"Uid:\t1", 42, ["Uid:"]])
    def test_non_text_rejected(self, value: object) -> None:
        with pytest.raises(EvidenceUnavailableError):
            parse_proc_status(value)

    @pytest.mark.parametrize(
        "line",
        ["no colon here", " Uid:\t61001\t61001\t61001\t61001", "Bad Key:\t1", ":\tvalue"],
    )
    def test_malformed_line_rejected(self, line: str) -> None:
        with pytest.raises(EvidenceUnavailableError, match="malformed"):
            parse_proc_status(VALID_STATUS + line + "\n")

    def test_crlf_line_endings_rejected(self) -> None:
        with pytest.raises(EvidenceUnavailableError):
            parse_proc_status(VALID_STATUS.replace("\n", "\r\n"))

    def test_oversized_text_rejected(self) -> None:
        text = VALID_STATUS + "Pad:\t" + "x" * MAX_STATUS_BYTES + "\n"
        with pytest.raises(EvidenceUnavailableError, match="size"):
            parse_proc_status(text)

    @pytest.mark.parametrize(
        "exc", [OSError("io"), FileNotFoundError("gone"), PermissionError("denied"), ProcessLookupError(), ValueError()]
    )
    def test_reader_error_fails_closed(self, exc: Exception) -> None:
        def reader(pid: int) -> str:
            raise exc

        with pytest.raises(EvidenceUnavailableError) as info:
            read_and_verify(SYNTHETIC_PID, WORKER_UID, WORKER_GID, reader=reader)
        assert info.value.__cause__ is None
        assert str(SYNTHETIC_PID) not in str(info.value)

    @pytest.mark.parametrize("payload", [None, 0, ["x"], b"\xff\xfe invalid utf-8", b"", ""])
    def test_reader_bad_payload_fails_closed(self, payload: object) -> None:
        with pytest.raises(EvidenceUnavailableError):
            read_and_verify(SYNTHETIC_PID, WORKER_UID, WORKER_GID, reader=lambda pid: payload)

    def test_reader_oversized_bytes_fails_closed(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="size"):
            read_and_verify(
                SYNTHETIC_PID, WORKER_UID, WORKER_GID, reader=lambda pid: b"x" * (MAX_STATUS_BYTES + 1)
            )

    @pytest.mark.parametrize("bad", [-1, -61001, 4294967295, 1 << 40, True, False, 1.0, "61001", None])
    def test_invalid_expected_uid_rejected(self, bad: object) -> None:
        fields = parse_proc_status(VALID_STATUS)
        with pytest.raises(InvalidCredentialRequestError):
            verify_reduced_credentials(fields, bad, WORKER_GID)
        with pytest.raises(InvalidCredentialRequestError):
            read_and_verify(SYNTHETIC_PID, bad, WORKER_GID, reader=lambda pid: VALID_STATUS)

    @pytest.mark.parametrize("bad", [-1, 4294967295, True, 2.5, "61002", None])
    def test_invalid_expected_gid_rejected(self, bad: object) -> None:
        fields = parse_proc_status(VALID_STATUS)
        with pytest.raises(InvalidCredentialRequestError):
            verify_reduced_credentials(fields, WORKER_UID, bad)
        with pytest.raises(InvalidCredentialRequestError):
            read_and_verify(SYNTHETIC_PID, WORKER_UID, bad, reader=lambda pid: VALID_STATUS)

    def test_expected_ids_validated_before_reading(self) -> None:
        def reader(pid: int) -> str:
            raise AssertionError("reader must not run for an invalid request")

        with pytest.raises(InvalidCredentialRequestError):
            read_and_verify(SYNTHETIC_PID, -1, WORKER_GID, reader=reader)

    @pytest.mark.parametrize("pid", [0, -1, True, 1.0, "1", None])
    def test_invalid_pid_rejected(self, pid: object) -> None:
        with pytest.raises(InvalidCredentialRequestError):
            read_and_verify(pid, WORKER_UID, WORKER_GID, reader=lambda p: VALID_STATUS)

    @pytest.mark.parametrize("fields", [None, {}, VALID_STATUS, object()])
    def test_unparsed_fields_object_rejected(self, fields: object) -> None:
        with pytest.raises(EvidenceUnavailableError):
            verify_reduced_credentials(fields, WORKER_UID, WORKER_GID)

    @pytest.mark.parametrize(
        "override",
        [
            {"uid": (WORKER_UID,) * 3},
            {"uid": [WORKER_UID] * 4},
            {"uid": (WORKER_UID, WORKER_UID, WORKER_UID, -1)},
            {"gid": (WORKER_GID, WORKER_GID, WORKER_GID, True)},
            {"groups": [1]},
            {"cap_eff": -1},
            {"cap_eff": 1 << 64},
            {"no_new_privs": True},
            {"no_new_privs": 2},
        ],
    )
    def test_hand_built_malformed_fields_rejected(self, override: dict) -> None:
        base = dataclasses.asdict(parse_proc_status(VALID_STATUS))
        base.update(override)
        with pytest.raises(EvidenceUnavailableError):
            ProcStatusFields(**base)

    def test_error_hierarchy(self) -> None:
        leaves = (CredentialMismatchError, EvidenceUnavailableError, InvalidCredentialRequestError)
        for leaf in leaves:
            assert issubclass(leaf, M7SecurityError)
            for other in leaves:
                if other is not leaf:
                    assert not issubclass(leaf, other)


# ---------------------------------------------------------------- R1 rework

_HUGE = "9" * 5000


class TestR1F1BoundedNumerals:
    def test_huge_uid_rejected(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="Uid"):
            parse_proc_status(make_status(Uid=f"Uid:\t{_HUGE}\t{WORKER_UID}\t{WORKER_UID}\t{WORKER_UID}"))

    def test_huge_gid_rejected(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="Gid"):
            parse_proc_status(make_status(Gid=f"Gid:\t{WORKER_GID}\t{WORKER_GID}\t{WORKER_GID}\t{_HUGE}"))

    def test_huge_groups_rejected(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="Groups"):
            parse_proc_status(make_status(Groups=f"Groups:\t{_HUGE}"))

    @pytest.mark.parametrize("key", ["Uid", "Gid", "Groups"])
    def test_huge_value_through_read_and_verify(self, key: str) -> None:
        line = {"Uid": f"Uid:\t{_HUGE}\t1\t1\t1", "Gid": f"Gid:\t1\t1\t1\t{_HUGE}", "Groups": f"Groups:\t{_HUGE}"}[key]
        with pytest.raises(EvidenceUnavailableError):
            read_and_verify(SYNTHETIC_PID, WORKER_UID, WORKER_GID, reader=lambda pid: make_status(**{key: line}))

    def test_eleven_digit_value_rejected(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="Uid"):
            parse_proc_status(make_status(Uid="Uid:\t10000000000\t1\t1\t1"))

    def test_largest_valid_id_parses(self) -> None:
        fields = parse_proc_status(make_status(Uid="Uid:\t4294967294\t4294967294\t4294967294\t4294967294"))
        assert fields.uid == (4294967294,) * 4

    @pytest.mark.parametrize("token", [_HUGE, "12345678901", "", "abc", "\u0661"])
    def test_parse_id_conversion_errors_are_classified(self, token: str) -> None:
        with pytest.raises(EvidenceUnavailableError):
            _parse_id(token, "Uid")


class TestR1F2GroupsFormat:
    @pytest.mark.parametrize("line", ["Groups:", "Groups:\t", "Groups:   ", "Groups:\t \t"])
    def test_empty_groups_accepted(self, line: str) -> None:
        assert _parse_and_verify(make_status(Groups=line)).groups == ()

    @pytest.mark.parametrize("line", ["Groups:7", "Groups:7 8", "Groups:7\t", "Groups:\t7,8", "Groups:\t7;8"])
    def test_adjacent_or_misseparated_groups_rejected(self, line: str) -> None:
        with pytest.raises(EvidenceUnavailableError, match="Groups"):
            parse_proc_status(make_status(Groups=line))

    @pytest.mark.parametrize("line", ["Groups:\t7", "Groups: 7 8 ", "Groups:\t7\t8"])
    def test_well_formed_non_empty_groups_mismatch(self, line: str) -> None:
        with pytest.raises(CredentialMismatchError, match="Groups"):
            _parse_and_verify(make_status(Groups=line))


class TestR1F3BoundedMessages:
    def test_long_duplicate_key_not_in_message(self) -> None:
        key = "K" * 5000
        with pytest.raises(EvidenceUnavailableError) as info:
            parse_proc_status(VALID_STATUS + f"{key}:\tx\n{key}:\tx\n")
        message = str(info.value)
        assert "KKKK" not in message
        assert len(message) <= 64

    def test_duplicate_required_key_still_named(self) -> None:
        with pytest.raises(EvidenceUnavailableError, match="duplicate status field: CapEff"):
            parse_proc_status(VALID_STATUS + _LINES["CapEff"] + "\n")


class TestR1D1RootExpectationRejected:
    @pytest.mark.parametrize("uid,gid", [(0, WORKER_GID), (WORKER_UID, 0), (0, 0)])
    def test_root_expectation_rejected_by_verify(self, uid: int, gid: int) -> None:
        fields = parse_proc_status(make_status(Uid=_quad([uid] * 4, "Uid"), Gid=_quad([gid] * 4, "Gid")))
        with pytest.raises(InvalidCredentialRequestError):
            verify_reduced_credentials(fields, uid, gid)

    @pytest.mark.parametrize("uid,gid,label", [(0, WORKER_GID, "UID"), (WORKER_UID, 0, "GID"), (0, 0, "UID")])
    def test_root_expectation_rejected_before_reading(self, uid: int, gid: int, label: str) -> None:
        def reader(pid: int) -> str:
            raise AssertionError("reader must not run for a root expectation")

        with pytest.raises(InvalidCredentialRequestError, match=label):
            read_and_verify(SYNTHETIC_PID, uid, gid, reader=reader)

    def test_observed_root_status_still_parses(self) -> None:
        fields = parse_proc_status(make_status(Uid=_quad([0] * 4, "Uid")))
        assert fields.uid == (0, 0, 0, 0)


class TestR1D2RequestErrorTaxonomy:
    def test_no_direct_base_error_raised(self) -> None:
        source = (_M3_DIR / "m7_credential_verifier.py").read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                func = node.exc.func
                assert not (isinstance(func, ast.Name) and func.id == "M7SecurityError"), node.lineno

    def test_request_error_is_not_evidence_or_mismatch(self) -> None:
        with pytest.raises(InvalidCredentialRequestError) as info:
            read_and_verify(0, WORKER_UID, WORKER_GID, reader=lambda pid: VALID_STATUS)
        assert not isinstance(info.value, (EvidenceUnavailableError, CredentialMismatchError))

    def test_evidence_is_marked_unbound_observation(self) -> None:
        evidence = _parse_and_verify(VALID_STATUS)
        assert evidence.identity_binding == "NOT_ESTABLISHED"
        assert "authorize" in (VerifiedCredentialEvidence.__doc__ or "")


# ---------------------------------------------------------------- P-2 static checks

_M3_DIR = Path(__file__).resolve().parent
_IMPLEMENTATION_FILES = (_M3_DIR / "m7_errors.py", _M3_DIR / "m7_credential_verifier.py")

_ALLOWED_IMPORTS = frozenset(
    {"__future__", "collections.abc", "dataclasses", "re", "typing", "experiments.m3.m7_errors"}
)
_FORBIDDEN_IDENTIFIERS = frozenset(
    {
        "setuid", "setgid", "seteuid", "setegid", "setreuid", "setregid", "setresuid",
        "setresgid", "setgroups", "initgroups", "setfsuid", "setfsgid", "setpriv", "prctl",
        "capset", "sudo", "pkexec", "polkit", "system", "popen", "fork", "forkpty", "kill",
        "killpg", "pidfd_open", "pidfd_send_signal", "posix_spawn", "posix_spawnp", "execv",
        "execve", "execvp", "execvpe", "execl", "execle", "execlp", "spawnv", "spawnve",
        "Popen", "run", "call", "check_call", "check_output", "unshare", "setns", "mount",
        "chown", "chmod", "write", "write_text", "write_bytes", "mkdir", "makedirs",
        "remove", "unlink", "rmdir", "subprocess", "os", "ctypes", "signal", "multiprocessing",
    }
)
_FORBIDDEN_STRING_FRAGMENTS = ("sudo", "setpriv", "cgroup", "/sys/fs", "systemd", "polkit")


def _docstring_nodes(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


@pytest.fixture(scope="module", params=_IMPLEMENTATION_FILES, ids=lambda p: p.name)
def implementation_tree(request: pytest.FixtureRequest) -> ast.Module:
    return ast.parse(request.param.read_text(encoding="utf-8"), filename=str(request.param))


class TestP2StaticChecks:
    def test_imports_are_allowlisted(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name in _ALLOWED_IMPORTS, alias.name
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0 and node.module in _ALLOWED_IMPORTS, node.module

    def test_no_privilege_process_or_write_identifiers(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Name):
                assert node.id not in _FORBIDDEN_IDENTIFIERS, node.id
            elif isinstance(node, ast.Attribute):
                assert node.attr not in _FORBIDDEN_IDENTIFIERS, node.attr

    def test_no_dynamic_code_execution(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec", "compile", "__import__"}, node.func.id

    def test_no_privileged_or_cgroup_string_literals(self, implementation_tree: ast.Module) -> None:
        docstrings = _docstring_nodes(implementation_tree)
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                lowered = node.value.lower()
                for fragment in _FORBIDDEN_STRING_FRAGMENTS:
                    assert fragment not in lowered, fragment

    def test_open_calls_are_read_only(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                assert len(node.args) == 2 and isinstance(node.args[1], ast.Constant), "mode must be literal"
                assert node.args[1].value in {"r", "rb"}
                assert not node.keywords

    def test_tests_never_call_read_and_verify_without_reader(self) -> None:
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "read_and_verify":
                assert any(k.arg == "reader" for k in node.keywords), node.lineno
