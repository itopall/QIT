"""Dependency-aware local launcher for the single-worker QIT web app."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

required = ('fastapi', 'uvicorn', 'qiskit', 'qiskit_aer', 'openpyxl', 'multipart', 'anthropic')
missing = [name for name in required if importlib.util.find_spec(name) is None]
if missing:
    print('Eksik Python bağımlılığı: ' + ', '.join(missing) + '. İzole ortamda "python -m pip install -r requirements.txt" çalıştırın.', file=sys.stderr)
    sys.exit(2)

from qit_solver.cli import main

sys.exit(main(['web', *sys.argv[1:]]))
