"""Allow-listed environment for solver and import subprocesses (#381, threat model T-10).

Worker subprocesses parse user files and run solvers; they must not inherit service
secrets such as ``ANTHROPIC_API_KEY``. Only the variables below are copied from the
parent environment; callers add their own fixed overrides.
"""
from __future__ import annotations

import os
from typing import Mapping

# Exact names a Python worker may need to start and behave like its parent.
ALLOWED_NAMES = frozenset({
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "TZ", "TMPDIR",
    "PYTHONPATH", "PYTHONHASHSEED", "PYTHONDONTWRITEBYTECODE", "PYTHONIOENCODING", "PYTHONUTF8",
    "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS", "MALLOC_ARENA_MAX",
})
# Locale settings and QIT's own configuration (test hooks included).
ALLOWED_PREFIXES = ("LC_", "QIT_")
# A QIT_* name carrying one of these markers is treated as a secret and never copied.
SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL")


def _allowed(name: str) -> bool:
    if name in ALLOWED_NAMES:
        return True
    if not name.startswith(ALLOWED_PREFIXES):
        return False
    upper = name.upper()
    return not any(marker in upper for marker in SECRET_MARKERS)


def child_environment(overrides: Mapping[str, str] | None = None,
                      source: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return the allow-listed subset of ``source`` (default ``os.environ``) plus ``overrides``."""
    base = os.environ if source is None else source
    env = {name: value for name, value in base.items() if _allowed(name)}
    if overrides:
        env.update(overrides)
    return env
