"""Untrusted structured LLM proposals and deterministic verification."""
from __future__ import annotations

import json
import hashlib
import math
import re
import os
import importlib.util
from copy import deepcopy
from typing import Any, Protocol

from qit_solver.draft import (DeterministicProblemInterpreter, DraftError, FieldEvidence,
                              ProblemDraft, QUESTIONS)
from qit_solver.intake import RA, SCHEDULING, RA_FIELDS, SCHED_FIELDS, intake
from qit_solver.providers.policy import data_for_provider, provider_allowed


class LLMProvider(Protocol):
    def generate_problem_proposal(self, text: str, data: dict[str, Any]) -> str | dict[str, Any]: ...


class InterpretationFailure(DraftError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


PROPOSAL_KEYS = {"proposed_family", "proposed_objective", "extracted_fields",
                 "missing_information", "ambiguities", "unsupported_requirements", "evidence"}
EVIDENCE_KEYS = {"field", "value", "source_excerpt"}
PROVIDERS: dict[str, LLMProvider] = {}


def register_provider(name: str, provider: LLMProvider) -> None:
    if not isinstance(name, str) or not name or name == "deterministic":
        raise ValueError("Invalid provider name")
    PROVIDERS[name] = provider


def configured_llm_providers() -> list[str]:
    """Kayıtlı VE sunucu izin listesinde (`QIT_LLM_PROVIDER`) olan sağlayıcılar."""
    _register_openai_if_available()
    _register_anthropic_if_available()
    return sorted(name for name in PROVIDERS if provider_allowed(name))


def _register_openai_if_available() -> None:
    # Anahtar varlığı tek başına yetmez: sağlayıcı izin listesinde de olmalı (SK-14).
    if not provider_allowed("openai"):
        PROVIDERS.pop("openai", None)
        return
    if "openai" in PROVIDERS:
        if not os.getenv("OPENAI_API_KEY") or importlib.util.find_spec("openai") is None:
            PROVIDERS.pop("openai")
        return
    if os.getenv("OPENAI_API_KEY") and importlib.util.find_spec("openai") is not None:
        from qit_solver.providers.openai_provider import OpenAIProblemProposalProvider
        register_provider("openai", OpenAIProblemProposalProvider())


def _register_anthropic_if_available() -> None:
    # OpenAI ile aynı kural (SK-14, #523): izin listesi VE kimlik bilgisi VE SDK birlikte gerekir.
    # Kimlik bilgisi: ANTHROPIC_API_KEY ya da açıkça QIT_ANTHROPIC_USE_PROFILE=1 (`ant auth login`).
    from qit_solver.providers.anthropic_provider import (AnthropicProblemProposalProvider,
                                                         credentials_configured)
    if not provider_allowed("anthropic"):
        PROVIDERS.pop("anthropic", None)
        return
    if "anthropic" in PROVIDERS:
        if not credentials_configured() or importlib.util.find_spec("anthropic") is None:
            PROVIDERS.pop("anthropic")
        return
    if credentials_configured() and importlib.util.find_spec("anthropic") is not None:
        register_provider("anthropic", AnthropicProblemProposalProvider())


def _finite_json(value: Any) -> bool:
    if value is None or type(value) in (str, bool, int):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is list:
        return all(_finite_json(v) for v in value)
    if type(value) is dict:
        return all(type(k) is str and _finite_json(v) for k, v in value.items())
    return False


def _invalid(message: str) -> InterpretationFailure:
    return InterpretationFailure("INVALID_PROVIDER_OUTPUT", message)


def parse_proposal(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        except ValueError as exc:
            raise _invalid("Provider output is not valid JSON") from exc
    if not isinstance(raw, dict) or set(raw) != PROPOSAL_KEYS or not _finite_json(raw):
        raise _invalid("Provider output does not match the proposal schema")
    if not isinstance(raw["proposed_family"], str) or not isinstance(raw["proposed_objective"], str) or not isinstance(raw["extracted_fields"], dict):
        raise _invalid("Invalid proposal field types")
    for key in ("missing_information", "ambiguities", "unsupported_requirements"):
        if not isinstance(raw[key], list) or any(not isinstance(x, str) for x in raw[key]):
            raise _invalid(f"Invalid {key}")
    if not isinstance(raw["evidence"], list) or any(not isinstance(e, dict) or set(e) != EVIDENCE_KEYS
            or not isinstance(e["field"], str) or not isinstance(e["source_excerpt"], str)
            or not _finite_json(e["value"]) for e in raw["evidence"]):
        raise _invalid("Invalid evidence")
    return deepcopy(raw)


def _same(a: Any, b: Any) -> bool:
    return type(a) is type(b) and a == b


def _ground_leaves(value: Any, excerpt: str) -> bool:
    if isinstance(value, dict):
        return all(_ground_leaves(k, excerpt) and _ground_leaves(v, excerpt) for k, v in value.items())
    if isinstance(value, list):
        return all(_ground_leaves(v, excerpt) for v in value)
    if type(value) is bool or value is None:
        return False
    token = str(value)
    return re.search(r"(?<![\w.])" + re.escape(token) + r"(?![\w.])", excerpt, re.I) is not None


def verify_llm_proposal(text: str, data: dict[str, Any] | None, proposal: Any,
                        *, provider: str) -> ProblemDraft:
    """Rebuild a draft without trusting proposal claims or client-returned draft fields."""
    p = parse_proposal(proposal)
    try:
        base = DeterministicProblemInterpreter().interpret(text, data)
    except DraftError as exc:
        raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", "Invalid original interpretation input") from exc
    data = data or {}
    family = p["proposed_family"]
    objective = p["proposed_objective"]
    if family not in (RA, SCHEDULING) or objective not in ("total_cost", "makespan"):
        raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", "Unsupported family or objective")
    if base.detected_family is None or family != base.detected_family:
        raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", "Proposed family conflicts with original input")
    if base.objective is not None and objective != base.objective:
        raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", "Proposed objective conflicts with original input")
    if objective != ("total_cost" if family == RA else "makespan"):
        raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", "Objective is incompatible with family")
    if "objective" in data:
        aliases = {"total_cost", "min_total_cost", "minimize_total_cost"} if family == RA else {"makespan", "min_makespan", "minimize_makespan"}
        if data["objective"] not in aliases:
            raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", "Structured objective contradicts proposal")
    mapping = RA_FIELDS if family == RA else SCHED_FIELDS
    if set(p["extracted_fields"]) - set(mapping.values()) - {"problem_id"}:
        raise _invalid("Proposal contains an unsupported extracted field")
    result = deepcopy(base)
    digest = hashlib.sha256(json.dumps([text, data, p, provider], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
    result.draft_id = "draft-llm-" + digest
    if "problem_id" not in data:
        result.extracted_data["problem_id"] = result.draft_id
        for item in result.provenance:
            if item.field == "problem_id" and item.origin == "DEFAULTED":
                item.value = result.draft_id
    for key, value in p["extracted_fields"].items():
        if not _finite_json(value):
            raise _invalid("Invalid extracted value")
        structured = [data[alias] for alias, target in mapping.items() if target == key and alias in data]
        if key == "problem_id" and "problem_id" in data:
            structured.append(data["problem_id"])
        if structured and any(not _same(value, v) for v in structured):
            raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", f"Structured data contradicts {key}")
        if key in base.extracted_data and not _same(value, base.extracted_data[key]):
            # A default identifier is not evidence for an invented identifier.
            raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", f"Proposal contradicts verified {key}")
        if not structured:
            matches = [e for e in p["evidence"] if e["field"] == key and _same(e["value"], value)]
            if not any(e["source_excerpt"] and e["source_excerpt"] in text
                       and _ground_leaves(value, e["source_excerpt"]) for e in matches):
                raise InterpretationFailure("UNVERIFIED_PROVIDER_DATA", f"Ungrounded text evidence for {key}")
        if key not in result.extracted_data:
            result.extracted_data[key] = deepcopy(value)
            result.provenance.append(FieldEvidence(key, deepcopy(value), "USER_STATED", next(
                (e["source_excerpt"] for e in p["evidence"] if e["field"] == key), None)))
    # The deterministic interpreter independently preserves unsupported wording,
    # missing fields, aliases and contradictions. Provider analysis cannot erase it.
    # An unsupported objective cannot be silently relabeled as a supported one.
    result.objective = None if base.unsupported_requirements and base.objective is None else objective
    if base.objective is None and not base.unsupported_requirements:
        result.provenance.append(FieldEvidence("objective", objective, "INFERRED", "verified proposal"))
    required = ("tasks", "resources", "capacities", "cost_matrix") if family == RA else ("jobs", "machines", "processing_times")
    result.missing_information = (["objective"] if base.objective is None else []) + [k for k in required if k not in result.extracted_data]
    result.clarification_questions = [QUESTIONS[k] for k in result.missing_information if k in QUESTIONS]
    if not result.ambiguities and not result.unsupported_requirements and not result.missing_information:
        candidate = {**result.extracted_data, "problem_kind": family, "objective": objective}
        modeled = intake(candidate, strict=True)
        if modeled.status != "READY":
            if modeled.status == "NEEDS_CLARIFICATION":
                result.missing_information.extend(x for x in modeled.missing_fields if x not in result.missing_information)
            else:
                result.ambiguities.extend(modeled.classification_reasons)
    result.clarification_questions = [QUESTIONS[k] for k in result.missing_information if k in QUESTIONS]
    result.status = ("INVALID" if any("conflict" in x.lower() or "other family" in x.lower() for x in result.ambiguities)
                     else "AMBIGUOUS" if result.ambiguities else "UNSUPPORTED" if result.unsupported_requirements
                     else "NEEDS_CLARIFICATION" if result.missing_information else "DRAFT_READY")
    result.verification = {"interpreter": "llm", "provider": provider, "proposal": p}
    return result


class LLMProblemInterpreter:
    def __init__(self, provider: str):
        if provider == "openai":
            _register_openai_if_available()
        elif provider == "anthropic":
            _register_anthropic_if_available()
        if not provider_allowed(provider) or provider not in PROVIDERS:
            raise InterpretationFailure("INTERPRETER_UNAVAILABLE", "Requested LLM provider is unavailable")
        self.provider = provider

    def interpret(self, text: str, data: dict[str, Any] | None = None, *,
                  send_data: bool = False) -> ProblemDraft:
        """`data` yerelde doğrulama için her zaman kullanılır; sağlayıcıya yalnız `send_data` ile gider."""
        if not isinstance(text, str) or not text.strip() or data is not None and not isinstance(data, dict):
            raise DraftError("text must be nonempty and data must be an object")
        try:
            raw = PROVIDERS[self.provider].generate_problem_proposal(
                text, data_for_provider(data, consent=send_data))
        except Exception:
            raise InterpretationFailure("PROVIDER_FAILURE", "LLM provider failed") from None
        return verify_llm_proposal(text, data, raw, provider=self.provider)
