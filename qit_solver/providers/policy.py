"""Sunucu tarafı LLM sağlayıcı izin listesi ve sağlayıcıya giden veri kuralı (#366 tasarım 8, SK-14).

- `QIT_LLM_PROVIDER` virgülle ayrılmış sağlayıcı adlarının tek izin listesidir. Tanımsız veya boşsa
  LLM kapalıdır: API anahtarının varlığı sağlayıcıyı açmaz.
- Sağlayıcıya varsayılan olarak yalnız kullanıcının metni gider. Yapılandırılmış `data` yalnız
  çağrıda açık onay verildiğinde ve yalnız tanınan problem alanlarıyla gider.
- Sağlayıcı çağrısına kullanıcı adı, çerez veya oturum kimliği taşıyan hiçbir girdi verilmez; bu
  modül kimlikle ilgili bir değer okumaz.
"""
from __future__ import annotations

import os
import re
from typing import Any

ENV_VAR = "QIT_LLM_PROVIDER"
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")
# Yorumlayıcı için gerekmeyen, serbest içerik taşıyabilen alan sağlayıcıya gitmez.
_NEVER_SENT = {"metadata"}


def llm_provider_allowlist() -> frozenset[str]:
    """Ortamdan izin listesini okur; geçersiz adlar sessizce atlanır, boş liste = LLM kapalı."""
    names = (token.strip() for token in os.environ.get(ENV_VAR, "").split(","))
    return frozenset(n for n in names if _NAME.fullmatch(n) and n != "deterministic")


def provider_allowed(name: Any) -> bool:
    return isinstance(name, str) and name in llm_provider_allowlist()


def data_for_provider(data: dict[str, Any] | None, *, consent: bool) -> dict[str, Any]:
    """Sağlayıcıya gidecek yapılandırılmış veri: onay yoksa boş, varsa yalnız tanınan alanlar."""
    if not consent or not data:
        return {}
    from qit_solver.intake import RA_FIELDS, SCHED_FIELDS
    known = (set(RA_FIELDS) | set(SCHED_FIELDS) | {"problem_id", "objective", "problem_kind",
                                                     "problem_type"}) - _NEVER_SENT
    return {key: value for key, value in data.items() if key in known}
