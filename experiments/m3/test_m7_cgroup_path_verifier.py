"""Synthetic tests for the M7-a P-5 pure cgroup path verifier (M7A-T2).

All inputs are fixed synthetic ``/proc/<pid>/cgroup`` texts and path strings.
No test reads a real ``/proc`` file, reads a PID, starts or signals a process,
or creates, reads or modifies a cgroup.

- S-07: exact path match (positive and negative).
- Parse: ``/proc/<pid>/cgroup`` text parsing fails closed.
- Paths: shared path rules for observed and expected paths.
- Errors: error taxonomy and bounded error messages.
- Record: immutable, unbound observation record.
- P-5 static checks: AST inspection of the implementation module.
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from experiments.m3.m7_cgroup_path_verifier import (
    EVIDENCE_CLASS,
    IDENTITY_BINDING_NOT_ESTABLISHED,
    MAX_CGROUP_PATH_BYTES,
    MAX_COMPONENT_BYTES,
    MAX_PROC_CGROUP_CHARS,
    CgroupEvidenceUnavailableError,
    CgroupPathError,
    CgroupPathMismatchError,
    CgroupPathObservation,
    InvalidCgroupPathRequestError,
    parse_and_verify,
    parse_proc_cgroup,
    verify_exact_cgroup_path,
)
from experiments.m3.m7_errors import (
    CredentialMismatchError,
    EvidenceUnavailableError,
    InvalidCredentialRequestError,
    M7SecurityError,
)

WORKER_PATH = "/qit.slice/case-001/worker"
NESTED_PATH = "/user.slice/user-61001.slice/qit.slice/m3/case-001/attempt-01/worker"

# Path strings that break a path rule; shared by observed and expected checks.
_INVALID_PATHS: tuple[tuple[object, str], ...] = (
    ("", "empty"),
    ("qit.slice/case-001/worker", "relative"),
    ("./qit.slice", "relative-dot"),
    ("/qit.slice/./worker", "dot"),
    ("/qit.slice/../worker", "dotdot"),
    ("/..", "root-dotdot"),
    ("/.", "root-dot"),
    ("/qit.slice//worker", "double-slash"),
    ("//qit.slice", "leading-double-slash"),
    ("//", "double-root"),
    ("/qit.slice/worker/", "trailing-slash"),
    ("/qit.slice/wor\x00ker", "nul"),
    ("/qit.slice/wor\nker", "newline"),
    ("/qit.slice/wor\rker", "carriage-return"),
    ("/qit.slice/wor\tker", "tab"),
    ("/qit.slice/wor\x1bker", "escape"),
    ("/qit.slice/wor\x7fker", "del"),
    ("/qit.slice/wor\x85ker", "c1-nel"),
    ("/qit.slice/wor​ker", "zero-width-space"),
    ("/qit.slice/wor ker", "line-separator"),
    ("/qit.slice/wor ker", "paragraph-separator"),
    ("/qit.slice/wor\ud800ker", "lone-surrogate"),
    ("/qit.slice/worker (deleted)", "deleted-marker"),
    ("/" + "a" * (MAX_COMPONENT_BYTES + 1), "long-component"),
    ("/" + "é" * (MAX_COMPONENT_BYTES // 2 + 1), "long-component-utf8"),
    ("/" + "/".join(["a" * 200] * 21), "long-path"),
    ("/" + "/".join(["é" * 100] * 21), "long-path-utf8"),
    (None, "none"),
    (b"/qit.slice/worker", "bytes"),
    (42, "int"),
    (["/qit.slice"], "list"),
)
_INVALID_IDS = [label for _, label in _INVALID_PATHS]


class _StrSubclass(str):
    def __eq__(self, other: object) -> bool:  # pragma: no cover - must never be consulted
        return True

    __hash__ = str.__hash__


# ---------------------------------------------------------------- S-07 exact match


class TestS07ExactMatch:
    @pytest.mark.parametrize(
        "path",
        [WORKER_PATH, NESTED_PATH, "/", "/qit.slice", "/qit.slice/case-001/wörker", "/a b/c"],
        ids=["same", "nested", "root", "single", "non-ascii", "space"],
    )
    def test_identical_path_accepted(self, path: str) -> None:
        observation = verify_exact_cgroup_path(path, path)
        assert observation.observed_path == path
        assert observation.expected_path == path
        assert observation.exact_match is True
        assert observation.identity_binding == IDENTITY_BINDING_NOT_ESTABLISHED

    @pytest.mark.parametrize(
        "path",
        [WORKER_PATH, NESTED_PATH, "/"],
        ids=["same", "nested", "root"],
    )
    def test_parse_and_verify_accepts_exact_path(self, path: str) -> None:
        observation = parse_and_verify(f"0::{path}\n", path)
        assert observation.observed_path == path
        assert observation.exact_match is True

    @pytest.mark.parametrize(
        ("observed", "expected"),
        [
            ("/other.slice/case-001/worker", WORKER_PATH),
            ("/qit.slice/case-002/worker", WORKER_PATH),
            ("/worker", WORKER_PATH),
            (WORKER_PATH, "/worker"),
        ],
        ids=["same-leaf-other-root", "same-leaf-other-parent", "leaf-only-observed", "leaf-only-expected"],
    )
    def test_same_last_component_different_parent_rejected(self, observed: str, expected: str) -> None:
        with pytest.raises(CgroupPathMismatchError):
            verify_exact_cgroup_path(observed, expected)

    @pytest.mark.parametrize(
        ("observed", "expected"),
        [
            ("/qit.slice/case-001/worker2", WORKER_PATH),
            ("/qit.slice/case-001/work", WORKER_PATH),
            ("/qit.slice/case-0011/worker", WORKER_PATH),
            ("/qit.slice/case-001", WORKER_PATH),
            ("/qit.slice", WORKER_PATH),
            ("/", WORKER_PATH),
        ],
        ids=["string-prefix-longer", "string-prefix-shorter", "component-prefix", "ancestor", "grand-ancestor", "root"],
    )
    def test_prefix_or_ancestor_rejected(self, observed: str, expected: str) -> None:
        with pytest.raises(CgroupPathMismatchError):
            verify_exact_cgroup_path(observed, expected)

    @pytest.mark.parametrize(
        ("observed", "expected"),
        [
            (WORKER_PATH + "/child", WORKER_PATH),
            (WORKER_PATH + "/a/b", WORKER_PATH),
            ("/qit.slice", "/"),
        ],
        ids=["child", "grandchild", "child-of-root"],
    )
    def test_descendant_of_expected_rejected(self, observed: str, expected: str) -> None:
        with pytest.raises(CgroupPathMismatchError):
            verify_exact_cgroup_path(observed, expected)

    @pytest.mark.parametrize(
        "observed",
        ["/QIT.slice/case-001/worker", "/qit.slice/case-001/Worker", "/qit.slice/CASE-001/worker"],
        ids=["root-upper", "leaf-upper", "middle-upper"],
    )
    def test_case_difference_rejected(self, observed: str) -> None:
        with pytest.raises(CgroupPathMismatchError):
            verify_exact_cgroup_path(observed, WORKER_PATH)

    @pytest.mark.parametrize(
        "observed",
        [
            "/qit.slice/case-001/wörker",
            "/qit.slice/case-001/wörker",
            "/qit.slice/case_001/worker",
            "/qit.slice/case-001/worker ",
            "/qit.slice/case‐001/worker",
            "/qit.slice/case-001/wоrker",
        ],
        ids=["umlaut", "combining", "underscore", "trailing-space", "unicode-hyphen", "cyrillic-o"],
    )
    def test_different_character_rejected(self, observed: str) -> None:
        with pytest.raises(CgroupPathMismatchError):
            verify_exact_cgroup_path(observed, WORKER_PATH)

    def test_unicode_forms_are_not_normalised(self) -> None:
        composed = "/qit.slice/wörker"
        decomposed = "/qit.slice/wörker"
        with pytest.raises(CgroupPathMismatchError):
            verify_exact_cgroup_path(composed, decomposed)
        with pytest.raises(CgroupPathMismatchError):
            parse_and_verify(f"0::{decomposed}\n", composed)

    def test_parse_and_verify_rejects_same_leaf_other_parent(self) -> None:
        with pytest.raises(CgroupPathMismatchError):
            parse_and_verify("0::/other.slice/case-001/worker\n", WORKER_PATH)

    def test_parse_and_verify_rejects_descendant(self) -> None:
        with pytest.raises(CgroupPathMismatchError):
            parse_and_verify(f"0::{WORKER_PATH}/child\n", WORKER_PATH)

    def test_str_subclass_equality_is_not_trusted(self) -> None:
        with pytest.raises(InvalidCgroupPathRequestError):
            verify_exact_cgroup_path("/x", _StrSubclass("/y"))
        with pytest.raises(CgroupEvidenceUnavailableError):
            verify_exact_cgroup_path(_StrSubclass("/y"), "/x")


# ---------------------------------------------------------------- parsing


class TestParseProcCgroup:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (f"0::{WORKER_PATH}\n", WORKER_PATH),
            (f"0::{WORKER_PATH}", WORKER_PATH),
            ("0::/\n", "/"),
            (f"0::{NESTED_PATH}\n", NESTED_PATH),
            ("0::/a:b/c::d\n", "/a:b/c::d"),
        ],
        ids=["with-newline", "without-newline", "root", "nested", "colons-in-path"],
    )
    def test_valid_v2_line(self, text: str, expected: str) -> None:
        assert parse_proc_cgroup(text) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "12:memory:/qit.slice\n",
            "1:name=systemd:/qit.slice\n2:cpu,cpuacct:/qit.slice\n",
            "\n",
            "\n\n",
            "10::/qit.slice\n",
            "00::/qit.slice\n",
            " 0::/qit.slice\n",
        ],
        ids=["v1-only", "v1-multiple", "newline-only", "blank-lines", "other-id-empty-controllers", "zero-padded", "leading-space"],
    )
    def test_missing_v2_entry_rejected(self, text: str) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError, match="no cgroup v2 entry"):
            parse_proc_cgroup(text)

    @pytest.mark.parametrize(
        "text",
        [
            f"0::{WORKER_PATH}\n0::{WORKER_PATH}\n",
            f"0::{WORKER_PATH}\n0::/other.slice\n",
            f"0::{WORKER_PATH}\n12:memory:/x\n0::/y\n",
        ],
        ids=["identical-duplicate", "conflicting-duplicate", "duplicate-with-v1"],
    )
    def test_duplicate_v2_entry_rejected(self, text: str) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError, match="multiple cgroup v2 entries"):
            parse_proc_cgroup(text)

    @pytest.mark.parametrize(
        "text",
        [
            f"12:memory:/qit.slice\n0::{WORKER_PATH}\n",
            f"0::{WORKER_PATH}\n12:memory:/qit.slice\n",
            f"0::{WORKER_PATH}\n\n",
            f"\n0::{WORKER_PATH}\n",
            f"0::{WORKER_PATH}\nnot-a-cgroup-line\n",
            f"0::{WORKER_PATH}\n0:\n",
        ],
        ids=["hybrid-v1-before", "hybrid-v1-after", "trailing-blank-line", "leading-blank-line", "garbage-line", "truncated-line"],
    )
    def test_extra_lines_rejected(self, text: str) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError, match="unexpected non-v2 cgroup line"):
            parse_proc_cgroup(text)

    @pytest.mark.parametrize(
        "text",
        ["0:/qit.slice\n", "0:::/qit.slice\n", "0:memory:/qit.slice\n", "/qit.slice\n", "0", "0::"],
        ids=["two-fields", "four-fields", "v2-id-with-controller", "path-only", "id-only", "empty-path-no-newline"],
    )
    def test_malformed_field_structure_rejected(self, text: str) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError):
            parse_proc_cgroup(text)

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("0::qit.slice/worker\n", "not absolute"),
            ("0::\n", "empty"),
            ("0::/qit.slice/./worker\n", "dot component"),
            ("0::/qit.slice/../worker\n", "dot component"),
            ("0::/../../qit.slice\n", "dot component"),
            ("0::/qit.slice//worker\n", "empty component"),
            ("0::/qit.slice/worker/\n", "trailing separator"),
            ("0::/qit.slice/wor\x00ker\n", "control"),
            ("0::/qit.slice/worker\r\n", "control"),
            ("0::/qit.slice/wor\x01ker\n", "control"),
            ("0::/qit.slice/worker (deleted)\n", "deleted-cgroup marker"),
        ],
        ids=["relative", "empty", "dot", "dotdot", "outside-namespace", "double-slash", "trailing-slash", "nul", "crlf", "soh", "deleted"],
    )
    def test_invalid_path_rejected_as_evidence(self, text: str, message: str) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError, match=message):
            parse_proc_cgroup(text)

    def test_empty_text_rejected(self) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError, match="empty"):
            parse_proc_cgroup("")

    @pytest.mark.parametrize(
        "text",
        [None, b"0::/qit.slice\n", 0, ["0::/qit.slice"], _StrSubclass("0::/qit.slice\n")],
        ids=["none", "bytes", "int", "list", "str-subclass"],
    )
    def test_non_text_rejected(self, text: object) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError, match="not text"):
            parse_proc_cgroup(text)

    def test_oversized_text_rejected(self) -> None:
        text = "0::/" + "a" * MAX_PROC_CGROUP_CHARS
        with pytest.raises(CgroupEvidenceUnavailableError, match="exceeds size limit"):
            parse_proc_cgroup(text)

    def test_very_large_text_rejected_before_scanning(self) -> None:
        text = ("12:memory:/x\n" * 200_000) + "0::/qit.slice\n"
        with pytest.raises(CgroupEvidenceUnavailableError, match="exceeds size limit"):
            parse_proc_cgroup(text)

    def test_size_limit_boundary(self) -> None:
        # 16 components of "/" + 255 bytes is exactly PATH_MAX.
        path = "/" + "/".join(["a" * MAX_COMPONENT_BYTES] * 16)
        assert len(path) == MAX_CGROUP_PATH_BYTES
        text = f"0::{path}\n"
        assert len(text) == MAX_PROC_CGROUP_CHARS
        assert parse_proc_cgroup(text) == path
        assert verify_exact_cgroup_path(path, path).exact_match is True
        longer = path[:-2] + "/a"
        with pytest.raises(InvalidCgroupPathRequestError, match="exceeds size limit"):
            verify_exact_cgroup_path(path, longer + "a")
        with pytest.raises(CgroupEvidenceUnavailableError, match="exceeds size limit"):
            verify_exact_cgroup_path(longer + "a", path)
        with pytest.raises(CgroupEvidenceUnavailableError, match="exceeds size limit"):
            parse_proc_cgroup(f"0::{path}a\n")

    def test_component_size_boundary(self) -> None:
        assert parse_proc_cgroup("0::/" + "a" * MAX_COMPONENT_BYTES) == "/" + "a" * MAX_COMPONENT_BYTES
        with pytest.raises(CgroupEvidenceUnavailableError, match="component exceeds size limit"):
            parse_proc_cgroup("0::/" + "a" * (MAX_COMPONENT_BYTES + 1))

    def test_no_silent_repair(self) -> None:
        for text in ("0:: /qit.slice\n", "0::/qit.slice \n", "0::/qit.slice\t\n"):
            try:
                result = parse_proc_cgroup(text)
            except CgroupEvidenceUnavailableError:
                continue
            assert result == text[3:-1]


# ---------------------------------------------------------------- shared path rules


class TestPathRules:
    @pytest.mark.parametrize(("path", "label"), _INVALID_PATHS, ids=_INVALID_IDS)
    def test_invalid_expected_path_is_request_error(self, path: object, label: str) -> None:
        with pytest.raises(InvalidCgroupPathRequestError):
            verify_exact_cgroup_path(WORKER_PATH, path)

    @pytest.mark.parametrize(("path", "label"), _INVALID_PATHS, ids=_INVALID_IDS)
    def test_invalid_observed_path_is_evidence_error(self, path: object, label: str) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError):
            verify_exact_cgroup_path(path, WORKER_PATH)

    @pytest.mark.parametrize(("path", "label"), _INVALID_PATHS, ids=_INVALID_IDS)
    def test_identical_invalid_paths_never_match(self, path: object, label: str) -> None:
        with pytest.raises(InvalidCgroupPathRequestError):
            verify_exact_cgroup_path(path, path)

    @pytest.mark.parametrize(("path", "label"), _INVALID_PATHS, ids=_INVALID_IDS)
    def test_parse_and_verify_rejects_invalid_expected_before_parsing(self, path: object, label: str) -> None:
        with pytest.raises(InvalidCgroupPathRequestError):
            parse_and_verify("not evidence", path)

    def test_expected_error_takes_precedence_over_evidence_error(self) -> None:
        with pytest.raises(InvalidCgroupPathRequestError):
            verify_exact_cgroup_path("relative", "also-relative")
        with pytest.raises(InvalidCgroupPathRequestError):
            parse_and_verify(None, "")

    def test_valid_expected_with_bad_evidence_is_evidence_error(self) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError):
            parse_and_verify("12:memory:/qit.slice\n", WORKER_PATH)


# ---------------------------------------------------------------- error taxonomy


class TestErrors:
    def test_hierarchy(self) -> None:
        for cls in (InvalidCgroupPathRequestError, CgroupEvidenceUnavailableError, CgroupPathMismatchError):
            assert issubclass(cls, CgroupPathError)
            assert issubclass(cls, M7SecurityError)
        assert issubclass(CgroupPathError, M7SecurityError)

    def test_classes_are_disjoint(self) -> None:
        classes = (InvalidCgroupPathRequestError, CgroupEvidenceUnavailableError, CgroupPathMismatchError)
        for a in classes:
            for b in classes:
                assert a is b or not issubclass(a, b)

    def test_independent_of_p2_classes(self) -> None:
        p5 = (CgroupPathError, InvalidCgroupPathRequestError, CgroupEvidenceUnavailableError, CgroupPathMismatchError)
        p2 = (InvalidCredentialRequestError, EvidenceUnavailableError, CredentialMismatchError)
        for a in p5:
            for b in p2:
                assert not issubclass(a, b) and not issubclass(b, a)

    def test_no_direct_base_error_raised(self) -> None:
        source = (_M3_DIR / "m7_cgroup_path_verifier.py").read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                func = node.exc.func
                assert not (
                    isinstance(func, ast.Name) and func.id in {"CgroupPathError", "M7SecurityError"}
                ), node.lineno

    @pytest.mark.parametrize(
        "call",
        [
            lambda m: parse_proc_cgroup(f"0::/{m}\n0::/{m}\n"),
            lambda m: parse_proc_cgroup(f"0::/{m}\n12:memory:/{m}\n"),
            lambda m: parse_proc_cgroup(f"0::{m}\n"),
            lambda m: parse_proc_cgroup(f"0::/{m}/../x\n"),
            lambda m: parse_proc_cgroup(f"0::/{m}\x00\n"),
            lambda m: parse_proc_cgroup(f"0::/{m}" * 400),
            lambda m: verify_exact_cgroup_path(f"/{m}/a", f"/{m}/b"),
            lambda m: verify_exact_cgroup_path(f"/{m}", f"{m}"),
            lambda m: verify_exact_cgroup_path(f"{m}", f"/{m}"),
            lambda m: parse_and_verify(f"0::/{m}/a\n", f"/{m}/b"),
            lambda m: parse_and_verify(f"12:memory:/{m}\n", f"/{m}"),
            lambda m: verify_exact_cgroup_path("/" + m * 300, "/" + m * 300),
        ],
        ids=[
            "duplicate", "hybrid", "relative-observed", "dotdot", "nul", "oversized",
            "mismatch", "relative-expected", "relative-observed-verify", "mismatch-parse",
            "no-v2", "long-path",
        ],
    )
    def test_messages_never_echo_attacker_content(self, call) -> None:
        marker = "ATTACKERmarker0123456789"
        with pytest.raises(CgroupPathError) as info:
            call(marker)
        message = str(info.value)
        assert marker not in message
        assert "marker" not in message
        assert len(message) <= 128
        assert info.value.__cause__ is None


# ---------------------------------------------------------------- observation record


class TestObservationRecord:
    def test_fields(self) -> None:
        observation = parse_and_verify(f"0::{WORKER_PATH}\n", WORKER_PATH)
        assert dataclasses.asdict(observation) == {
            "observed_path": WORKER_PATH,
            "expected_path": WORKER_PATH,
            "exact_match": True,
            "evidence_class": EVIDENCE_CLASS,
            "identity_binding": "NOT_ESTABLISHED",
        }
        assert IDENTITY_BINDING_NOT_ESTABLISHED == "NOT_ESTABLISHED"

    def test_frozen(self) -> None:
        observation = verify_exact_cgroup_path(WORKER_PATH, WORKER_PATH)
        for field in ("observed_path", "expected_path", "exact_match", "identity_binding", "evidence_class"):
            with pytest.raises(dataclasses.FrozenInstanceError):
                setattr(observation, field, "/x")

    def test_cannot_claim_identity_binding(self) -> None:
        for value in ("ESTABLISHED", "KERNEL_ATTESTED", ""):
            with pytest.raises(CgroupEvidenceUnavailableError):
                CgroupPathObservation(WORKER_PATH, WORKER_PATH, identity_binding=value)

    def test_cannot_record_mismatch_as_observation(self) -> None:
        with pytest.raises(CgroupPathMismatchError):
            CgroupPathObservation("/qit.slice/a", "/qit.slice/b")
        with pytest.raises(CgroupPathMismatchError):
            CgroupPathObservation(WORKER_PATH, WORKER_PATH, exact_match=False)
        with pytest.raises(CgroupPathMismatchError):
            CgroupPathObservation(WORKER_PATH, WORKER_PATH, exact_match=1)  # type: ignore[arg-type]

    def test_cannot_change_evidence_class(self) -> None:
        with pytest.raises(CgroupEvidenceUnavailableError):
            CgroupPathObservation(WORKER_PATH, WORKER_PATH, evidence_class="KERNEL_CGROUP_IDENTITY")

    def test_cannot_construct_with_invalid_paths(self) -> None:
        with pytest.raises(InvalidCgroupPathRequestError):
            CgroupPathObservation("/a/../b", "/a/../b")
        with pytest.raises(CgroupEvidenceUnavailableError):
            CgroupPathObservation("/a//b", "/a/b")

    def test_hashable_and_equal_by_value(self) -> None:
        a = verify_exact_cgroup_path(WORKER_PATH, WORKER_PATH)
        b = parse_and_verify(f"0::{WORKER_PATH}", WORKER_PATH)
        assert a == b and hash(a) == hash(b)


# ---------------------------------------------------------------- P-5 static checks

_M3_DIR = Path(__file__).resolve().parent
_IMPLEMENTATION_FILE = _M3_DIR / "m7_cgroup_path_verifier.py"

_ALLOWED_IMPORTS = frozenset({"__future__", "dataclasses", "unicodedata", "experiments.m3.m7_errors"})
_FORBIDDEN_IDENTIFIERS = frozenset(
    {
        "open", "io", "os", "sys", "pathlib", "Path", "read_text", "read_bytes", "fdopen",
        "getpid", "getppid", "pidfd_open", "pidfd_send_signal", "pidfd_getfd",
        "subprocess", "Popen", "run", "call", "check_call", "check_output", "system", "popen",
        "fork", "forkpty", "posix_spawn", "posix_spawnp", "execv", "execve", "execvp", "execvpe",
        "execl", "execle", "execlp", "spawnv", "spawnve", "kill", "killpg", "signal",
        "setuid", "setgid", "seteuid", "setegid", "setreuid", "setregid", "setresuid", "setresgid",
        "setgroups", "initgroups", "setfsuid", "setfsgid", "setpriv", "prctl", "capset",
        "sudo", "pkexec", "polkit", "unshare", "setns", "mount",
        "write", "write_text", "write_bytes", "mkdir", "makedirs", "rmdir", "remove", "unlink",
        "chown", "chmod", "rename", "replace", "symlink", "link",
        "socket", "socketserver", "http", "urllib", "requests", "ssl", "asyncio", "select",
        "ctypes", "cffi", "multiprocessing", "threading", "mmap", "fcntl", "shutil", "tempfile",
        "normpath", "abspath", "realpath", "normalize", "casefold", "lower", "upper", "strip",
        "lstrip", "rstrip", "splitlines", "acquire_kernel_cgroup_identity",
    }
)
_FORBIDDEN_STRING_FRAGMENTS = (
    "/proc", "/sys", "cgroup.procs", "cgroup.subtree_control", "cgroup.kill", "sudo", "setpriv",
    "systemd-run", "polkit", "pidfd", "/dev/", "/run/",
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


class TestP5StaticChecks:
    def test_imports_are_allowlisted(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name in _ALLOWED_IMPORTS, alias.name
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0 and node.module in _ALLOWED_IMPORTS, node.module

    def test_no_io_process_privilege_network_or_normalising_identifiers(
        self, implementation_tree: ast.Module
    ) -> None:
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

    def test_no_system_path_or_privileged_string_literals(self, implementation_tree: ast.Module) -> None:
        docstrings = _docstring_nodes(implementation_tree)
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                lowered = node.value.lower()
                for fragment in _FORBIDDEN_STRING_FRAGMENTS:
                    assert fragment not in lowered, fragment

    def test_only_unicodedata_category_is_used(self, implementation_tree: ast.Module) -> None:
        for node in ast.walk(implementation_tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "unicodedata":
                assert node.attr == "category", node.attr

    def test_membership_verifier_not_created(self) -> None:
        assert not (_M3_DIR / "m7_membership_verifier.py").exists()

    def test_module_import_has_no_side_effects(self) -> None:
        source = _IMPLEMENTATION_FILE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in tree.body:
            allowed = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.AnnAssign, ast.Assign)
            if isinstance(node, ast.Expr):
                assert isinstance(node.value, ast.Constant), node.lineno  # module docstring only
            else:
                assert isinstance(node, allowed), node.lineno
