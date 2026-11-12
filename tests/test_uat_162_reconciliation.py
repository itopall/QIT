from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_uat_162_reconciliation_invariants() -> None:
    report_path = ROOT / "reports" / "p4_r4_uat_reconciliation_162.json"
    doc_path = ROOT / "docs" / "PILOT_UAT_RECONCILIATION_AND_GATE_162_TR.md"

    assert report_path.exists()
    assert doc_path.exists()

    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["issue"] == 162
    assert data["pilot_gate_status"] == "CONDITIONAL"
    assert data["issue_66_state"] == "OPEN"

    matrix = data["uat_matrix"]
    assert set(matrix.keys()) == {f"UAT-{i:02d}" for i in range(1, 18)}

    # Ensure automated and human statuses remain strictly separated.
    assert matrix["UAT-04"]["human"] == "OPERATOR_REPORTED"
    assert matrix["UAT-07"]["human"] == "PARTIAL_OPERATOR_REPORTED"
    assert matrix["UAT-10"]["human"] == "PARTIAL_OPERATOR_REPORTED"
    assert matrix["UAT-17"]["automated"] == "UNVERIFIED"
    assert matrix["UAT-17"]["human"] == "OPERATOR_REPORTED"
