"""Keep fresh-checkout runtime setup discoverable for all public surfaces."""

from pathlib import Path
import subprocess
import sys


def test_declared_runtime_dependencies_cover_public_imports():
    root = Path(__file__).resolve().parents[1]
    requirements = (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
    names = {line.split(">=", 1)[0] for line in requirements if line and not line.startswith("#")}
    assert {"fastapi", "uvicorn", "qiskit", "qiskit-aer"} <= names
    completed = subprocess.run(
        [sys.executable, "-c", "import qit_solver; import qit_solver.api; import qit_solver.quantum_execution"],
        cwd=root, text=True, capture_output=True, timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
