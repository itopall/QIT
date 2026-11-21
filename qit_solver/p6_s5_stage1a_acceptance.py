"""Offline Stage 1A evidence classification. Never accesses the host or grants a live gate."""
from dataclasses import dataclass
from typing import Mapping

from qit_solver.p6_s5_stage1a_contract import HISTORICAL_ATTEMPT_CONSUMED, STAGE1A_NOT_PASSED, NO_RETRY

PRIMARY = "PRIMARY_ARTIFACT"
OPERATOR = "OPERATOR_REPORTED"
AGENT = "AGENT_REPORTED_HOST_OUTPUT"
MOCK = "MOCK_ONLY"
MISSING = "NOT_OBSERVED"
CONDITIONS = (
    "ledger_root", "marker_integrity", "atomic_host_claim", "historical_attempt",
    "unit_identity", "invocation_id", "control_group", "limit_profile",
    "stop_unit", "job_removed", "terminal_state", "leader_gone",
    "same_leaf_populated_zero", "collection_deadline", "artifact_completeness",
    "artifact_hashes",
)


@dataclass(frozen=True)
class Evidence:
    provenance: str = MISSING
    observed: bool = False
    source: str = ""


def evaluate(evidence: Mapping[str, Evidence]) -> dict:
    """Classify independent conditions; missing, reports and mock claims never certify PASS.

    The caller supplies already checked observations. This function performs no
    host I/O and cannot independently authenticate a claimed primary artifact.
    """
    if set(evidence) - set(CONDITIONS):
        raise ValueError("unknown acceptance condition")
    checks = {}
    for name in CONDITIONS:
        item = evidence.get(name, Evidence())
        if not isinstance(item, Evidence) or item.provenance not in (PRIMARY, OPERATOR, AGENT, MOCK, MISSING) or type(item.observed) is not bool:
            raise ValueError(f"invalid evidence: {name}")
        status = "PROVEN" if item.provenance == PRIMARY and item.observed and item.source else (
            "CONTRADICTED" if item.provenance != MISSING and item.observed is False and item.source else "UNKNOWN")
        checks[name] = {"status": status, "provenance": item.provenance, "source": item.source}
    # Offline evaluation never mints a real-host acceptance certificate.
    return {"checks": checks, "verdict": "BLOCKED", "stage1a": STAGE1A_NOT_PASSED,
            "historical_attempt": HISTORICAL_ATTEMPT_CONSUMED, "retry": NO_RETRY}


def historical_219() -> dict:
    """Only facts supported by the existing #219 issue discussion."""
    url = "https://github.com/itopall/QIT/issues/219#issuecomment-7023573111"
    review = "https://github.com/itopall/QIT/issues/219#issuecomment-7023945924"
    data = {name: Evidence() for name in CONDITIONS}
    for name in ("unit_identity", "invocation_id", "control_group", "limit_profile",
                 "stop_unit", "terminal_state", "leader_gone"):
        data[name] = Evidence(AGENT, True, url)
    data["historical_attempt"] = Evidence(AGENT, True, review)
    data["same_leaf_populated_zero"] = Evidence(AGENT, False, review)
    return evaluate(data)
