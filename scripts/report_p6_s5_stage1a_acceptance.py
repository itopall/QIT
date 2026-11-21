"""Report the historical Stage 1A classification without host access."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qit_solver.p6_s5_stage1a_acceptance import historical_219


SCHEMA_VERSION = 1
BLOCKED_EXIT_CODE = 3


def build_report() -> dict:
    classification = historical_219()
    return {
        "schema_version": SCHEMA_VERSION,
        "report_type": "OFFLINE_REPORT_ONLY",
        "verdict": classification["verdict"],
        "stage1a": classification["stage1a"],
        "historical_attempt": classification["historical_attempt"],
        "retry": classification["retry"],
        "cleanup": "CLEANUP_INDETERMINATE_UNKNOWN",
        "global_host_claim": "GLOBAL_HOST_CLAIM_NOT_ENFORCED",
        "historical_evidence_ci": "CI_NOT_RUN",
        "observation_scope": "HISTORICAL_ISSUE_219_ONLY",
        "primary_artifacts_verified": False,
        "sources": [
            "https://github.com/itopall/QIT/issues/219#issuecomment-7023573111",
            "https://github.com/itopall/QIT/issues/219#issuecomment-7023945924",
        ],
        "checks": classification["checks"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Aşama 1A tarihsel çevrimdışı durum raporu")
    parser.add_argument("--fail-if-blocked", action="store_true", help="BLOCKED durumunda çıkış kodu 3")
    args = parser.parse_args(argv)
    report = build_report()
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return BLOCKED_EXIT_CODE if args.fail_if_blocked and report["verdict"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
