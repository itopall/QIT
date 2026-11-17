"""P6/S5/S2-e (Issue #205) — Operatör ön kontrol listesi ve onay kapısı dokümanı için deterministik ağsız test.

Ağ, çözücü veya Uvicorn açılmaz; autouse fixture ağ/süreç erişimini engeller.
"""

from __future__ import annotations

import socket
import subprocess
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECKLIST_DOC = REPO / "docs" / "reports" / "P6_S5_S2E_OPERATOR_SMOKE_CHECKLIST_AND_APPROVAL_GATE.md"
GOLDEN_SHA = "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"
BASE_HEAD_SHA = "12c1d7e49b2ba28fdc2279341bcd10de5830904f"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("Bu testte ağ/süreç erişimi yasaktır (NO_REAL_HTTP)")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    monkeypatch.setattr(subprocess, "Popen", _blocked)


def test_checklist_doc_exists():
    assert CHECKLIST_DOC.exists(), f"Doküman bulunamadı: {CHECKLIST_DOC}"


def test_checklist_doc_contains_required_metadata_and_hashes():
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "AWAITING_EXPLICIT_SMALL_SMOKE_APPROVAL / NO_RUN" in txt
    assert GOLDEN_SHA in txt
    assert BASE_HEAD_SHA in txt
    assert "cra_n20_balanced_inst101" in txt
    assert "MAX_REQUESTS = 2" in txt or "Tam olarak 2" in txt


def test_checklist_doc_defines_all_security_gates_g0_through_g8():
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    for gate in ("G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"):
        assert gate in txt, f"Eksik güvenlik kapısı: {gate}"
    assert "QIT_ALLOW_REAL_SMOKE_P6_S5_S2D" in txt
    assert "--authorize-smoke" in txt
    assert "--confirm-smoke-run" in txt
    assert "--expected-head-sha" in txt


def test_checklist_doc_contains_halt_criteria():
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    for marker in (
        "HTTP 422",
        "504",
        "507",
        "SERVER_STARTUP_FAILED",
        "SERVER_CRASH",
        "MEMORY_PRESSURE",
        "ANTI_ELEVATION_VIOLATION",
        "INCONSISTENT_PROOF",
        "BLOCKED_BY_PREVIOUS_FAILURE",
    ):
        assert marker in txt, f"Eksik durdurma kriteri: {marker}"


def test_checklist_doc_contains_operator_checklist_and_approval_template():
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "Operatör Ön Kontrol Listesi" in txt
    assert "git status --porcelain" in txt
    assert "git rev-parse HEAD" in txt
    assert "İnsan Deney Onay Şablonu" in txt
    assert "108 koşuluk pilot" in txt
    assert "ayrı bir kapsam" in txt or "ayrıca onay" in txt or "ayrı onay" in txt


def test_checklist_doc_enforces_no_run_and_scientific_limits():
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "NO_REAL_HTTP" in txt
    assert "NO_REAL_SOLVER" in txt
    assert "NO_UVICORN_BENCHMARK" in txt
    assert "NO_AUTO_MERGE" in txt
    assert "NOT_MEASURED" in txt
    assert "QAOA" in txt and "NO_GO" in txt
