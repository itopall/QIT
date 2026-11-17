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


def test_s2e01_test_counts_and_agent_reported_evidence_distinction():
    """S2E-01: Test beklentisi güncel kaynakla uyumlu olmalı ve AGENT_REPORTED / CI_UNVERIFIED ayrımı belirtilmeli."""
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "101 test" in txt or "101" in txt
    assert "90 test" not in txt  # Bayat 90 sayısı kaldırılmış olmalı
    assert "50 passed" not in txt  # Bayat 50 sayısı kaldırılmış olmalı
    assert "AGENT_REPORTED" in txt
    assert "CI_UNVERIFIED" in txt
    assert "0 failed" in txt


def test_s2e02_duration_nonnegative_boundary_matches_runner():
    """S2E-02: Süre kriteri runner ile uyumlu: >= 0 sonlu süreler geçerli, < 0 veya nonfinite FAIL."""
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "sonlu ve" in txt
    assert "< 0" in txt
    assert "nonfinite" in txt or "NaN" in txt
    assert "<= 0" not in txt  # Hatalı <= 0 sınırı kaldırılmış olmalı


def test_s2e03_dynamic_port_allocation_no_hardcoded_8000():
    """S2E-03: Port 8000 zorunluluğu yok; dinamik loopback port tahsisi ve ek solve yasağı belgelenmiş olmalı."""
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "dinamik" in txt
    assert "Sabit 8000 portu zorunluluğu YOKTUR" in txt or "sabit port 8000 şartı yoktur" in txt
    assert "Port 8000 Boşluk Denetimi" not in txt  # Hatalı sabit port başlığı kaldırılmış olmalı
    assert "readiness solve" in txt


def test_s2e04_g0_g8_traceability_table_and_head_sha_measurement():
    """S2E-04: G0-G8 izlenebilirlik tablosunda PASS / BLOCKED / NOT_VERIFIED ve anlık HEAD ölçümü olmalı."""
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "PASS / BLOCKED / NOT_VERIFIED" in txt or "NOT_VERIFIED" in txt
    assert "G0–G8 Güvenlik Kapıları İzlenebilirlik Tablosu" in txt
    assert "git rev-parse HEAD ile anlık ölçülen" in txt or "deneyden hemen önce" in txt


def test_s2f_tcp_readiness_no_health_call_documented():
    """S2F: TCP-only readiness ve 0 HTTP /health çağrısı belgelenmiş olmalı."""
    txt = CHECKLIST_DOC.read_text(encoding="utf-8")
    assert "start_isolated_smoke_uvicorn_server" in txt
    assert "HTTP /health" in txt
    assert "TCP bağlanabilirlik" in txt
    assert "0 GET /health" in txt or "ilk solve öncesi HTTP istek sayısı" in txt
    assert "TCP readiness yalnız" in txt or "port bağlanabilirliğini" in txt
