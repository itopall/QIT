"""Offline, deterministic problem drafts above the Task-7 intake boundary.

This interpreter recognizes a deliberately small vocabulary. It is a fixture-grade
product boundary, not general natural-language understanding.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from qit_solver.intake import RA, SCHEDULING, RA_FIELDS, SCHED_FIELDS, intake

QUESTIONS = {
    "problem_id": "What identifier should this problem use?",
    "objective": "Which supported objective should be minimized?",
    "tasks": "Which tasks must be assigned?",
    "resources": "Which resources are available?",
    "capacities": "What capacity is available for each resource?",
    "cost_matrix": "What is the assignment cost of each task for each eligible resource?",
    "jobs": "Which jobs must be scheduled?",
    "machines": "Which machines are available?",
    "processing_times": "What is the processing time of each job on each eligible machine?",
    "problem_kind": "Is this resource allocation or parallel machine scheduling?",
}


class ProblemInterpreter(Protocol):
    def interpret(self, text: str, data: dict[str, Any] | None = None) -> "ProblemDraft": ...


@dataclass
class FieldEvidence:
    field: str
    value: Any
    origin: str
    source_excerpt: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return vars(self).copy()


@dataclass
class ProblemDraft:
    draft_id: str
    source_text: str
    structured_data: dict[str, Any]
    detected_family: str | None
    objective: str | None
    extracted_data: dict[str, Any]
    assumptions: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)
    ambiguities: list[str] = field(default_factory=list)
    unsupported_requirements: list[str] = field(default_factory=list)
    provenance: list[FieldEvidence] = field(default_factory=list)
    status: str = "INVALID"
    approval_status: str = "PENDING"
    verification: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {**{k: v for k, v in vars(self).items() if k != "provenance" and (k != "verification" or v is not None)},
                "provenance": [item.to_dict() for item in self.provenance]}


class DraftError(ValueError):
    pass


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.I) is not None


class DeterministicProblemInterpreter:
    """Recognize constrained examples and preserve uncertainty explicitly."""

    def interpret(self, text: str, data: dict[str, Any] | None = None) -> ProblemDraft:
        if not isinstance(text, str) or not text.strip() or data is not None and not isinstance(data, dict):
            raise DraftError("text must be nonempty and data must be an object")
        data = dict(data or {})
        digest = hashlib.sha256(json.dumps([text, data], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
        d = ProblemDraft("draft-" + digest, text, data, None, None, {})
        low = text.lower()
        ra_evidence = _has(r"\b(assign|assignment|allocat\w*)\b|\b(worker|resource)s?\b|\bcapacit\w*\b|işleri?\s+çalışanlara|çalışan\w*|kaynaklara|atama\s+maliyet", low)
        sched_evidence = _has(r"\b(schedul\w*|machin\w*|processing time|makespan)\b|makine\w*|üretim\s+iş\w*|planla", low)
        if ra_evidence and sched_evidence:
            d.ambiguities.append("Text contains both resource allocation and machine scheduling evidence")
        elif ra_evidence:
            d.detected_family = RA
            d.provenance.append(FieldEvidence("detected_family", RA, "INFERRED", "assignment/resource wording"))
        elif sched_evidence:
            d.detected_family = SCHEDULING
            d.provenance.append(FieldEvidence("detected_family", SCHEDULING, "INFERRED", "schedule/machine wording"))
        else:
            d.ambiguities.append("No supported problem family is identified")

        unsupported = []
        for pattern, label in ((r"sequence[- ]dependent|setup (?:time|cost)|cleaning setup|hazırlık\s+süre\w*|ürün\s+tipi\s+değiş", "sequence-dependent setup times"),
                               (r"energy consumption|energy cost", "energy consumption"),
                               (r"employee satisfaction|çalışan\s+memnuniyet", "employee satisfaction")):
            if _has(pattern, low):
                unsupported.append(label)
        d.unsupported_requirements = unsupported
        if _has(r"bakım|vardiya|çalışma\s+saat|takvim|maintenance|shift|machine\s+availability|calendar", low):
            d.unsupported_requirements.append("machine calendar or maintenance windows")
        ra_obj = _has(r"minimi[sz]e (?:total )?(?:assignment )?cost|lowest total cost|total assignment cost|minimi[sz]ing total cost|toplam\s+atama\s+maliyet\w*|atama\s+maliyet\w*\s+en\s+düşük", low)
        sched_obj = _has(r"makespan|finish (?:all )?jobs as early as possible|all jobs finish as early as possible|as quickly as possible|minimi[sz]e total schedule length|mümkün\s+olan\s+en\s+kısa\s+(?:toplam\s+)?süre\w*|tüm\s+işler\s+mümkün\s+olan\s+en\s+kısa\s+süre\w*|toplam\s+bitiş\s+süre\w*\s+en\s+aza", low)
        text_obj = "total_cost" if ra_obj and not sched_obj else "makespan" if sched_obj and not ra_obj else None
        if ra_obj and sched_obj:
            d.ambiguities.append("Text names both supported objectives")
        if text_obj:
            d.objective = text_obj
            d.provenance.append(FieldEvidence("objective", text_obj, "NORMALIZED", "supported objective wording"))

        declared = data.get("problem_kind", data.get("problem_type"))
        aliases = {RA: RA, "resource_allocation": RA, SCHEDULING: SCHEDULING, "scheduling": SCHEDULING}
        if "problem_kind" in data and "problem_type" in data and data["problem_kind"] != data["problem_type"]:
            left, right = data["problem_kind"], data["problem_type"]
            if not isinstance(left, str) or not isinstance(right, str) or aliases.get(left) != aliases.get(right):
                d.ambiguities.append("Structured problem_kind and problem_type conflict")
        if declared is not None:
            declared_family = aliases.get(declared) if isinstance(declared, str) else None
            if declared_family is None:
                d.unsupported_requirements.append(f"declared problem family: {declared!r}")
            elif d.detected_family and declared_family != d.detected_family:
                d.ambiguities.append("Text family conflicts with structured problem family")
            elif d.detected_family:
                d.provenance.append(FieldEvidence("detected_family", declared_family, "USER_STATED", "data.problem_kind or data.problem_type"))
            elif not d.detected_family:
                d.detected_family = declared_family
                d.provenance.append(FieldEvidence("detected_family", declared_family, "USER_STATED", "data.problem_kind"))
        if not d.detected_family and not d.ambiguities:
            d.missing_information.append("problem_kind")
        family = d.detected_family
        if family:
            mapping = RA_FIELDS if family == RA else SCHED_FIELDS
            opposite = SCHED_FIELDS if family == RA else RA_FIELDS
            opposite_only = set(opposite) - set(mapping)
            if set(data) & opposite_only:
                d.ambiguities.append("Structured data contains fields of the other family")
            unknown = set(data) - set(mapping) - {"problem_id", "objective", "problem_kind", "problem_type"}
            d.unsupported_requirements.extend(f"structured field: {key}" for key in sorted(unknown))
            for key, value in data.items():
                if key in mapping:
                    target = mapping[key]
                    if target in d.extracted_data and d.extracted_data[target] != value:
                        d.ambiguities.append(f"Conflicting aliases for {target}")
                    else:
                        d.extracted_data[target] = value
                        d.provenance.append(FieldEvidence(target, value, "USER_STATED" if key == target else "NORMALIZED", f"data.{key}"))
            raw_objective = data.get("objective")
            if raw_objective is not None:
                allowed = {"total_cost", "min_total_cost", "minimize_total_cost"} if family == RA else {"makespan", "min_makespan", "minimize_makespan"}
                if raw_objective not in allowed:
                    d.unsupported_requirements.append(f"objective: {raw_objective!r}")
                elif d.objective and d.objective != ("total_cost" if family == RA else "makespan"):
                    d.ambiguities.append("Text and structured objectives disagree")
                else:
                    d.objective = "total_cost" if family == RA else "makespan"
                    d.provenance.append(FieldEvidence("objective", d.objective, "USER_STATED" if raw_objective == d.objective else "NORMALIZED", "data.objective"))
            if d.objective and d.objective != ("total_cost" if family == RA else "makespan"):
                d.ambiguities.append("Objective is incompatible with detected family")
            # Extract only identifiers, never derive numeric optimization values from counts.
            entity = "tasks" if family == RA else "jobs"
            ids = list(dict.fromkeys(re.findall(r"\b(?:T\d+|J\d+)\b", text, re.I)))
            if ids and entity in d.extracted_data and set(ids) != set(d.extracted_data[entity]):
                d.ambiguities.append(f"Text and structured {entity} conflict")
            if entity not in d.extracted_data:
                if ids:
                    d.extracted_data[entity] = ids
                    d.provenance.append(FieldEvidence(entity, ids, "USER_STATED", ", ".join(ids)))
            resource = "resources" if family == RA else "machines"
            ids = list(dict.fromkeys(re.findall(r"\b(?:W\d+|R\d+|M\d+)\b", text, re.I)))
            if ids and resource in d.extracted_data and set(ids) != set(d.extracted_data[resource]):
                d.ambiguities.append(f"Text and structured {resource} conflict")
            if resource not in d.extracted_data:
                if ids:
                    d.extracted_data[resource] = ids
                    d.provenance.append(FieldEvidence(resource, ids, "USER_STATED", ", ".join(ids)))
            if "problem_id" in data:
                d.extracted_data["problem_id"] = data["problem_id"]
                d.provenance.append(FieldEvidence("problem_id", data["problem_id"], "USER_STATED", "data.problem_id"))
            else:
                d.extracted_data["problem_id"] = d.draft_id
                d.provenance.append(FieldEvidence("problem_id", d.draft_id, "DEFAULTED", "deterministic draft identifier"))
            if family == RA:
                for key, value in (("drop_enabled", True), ("drop_option", "DROP")):
                    if key not in d.extracted_data:
                        d.extracted_data[key] = value
                        d.provenance.append(FieldEvidence(key, value, "DEFAULTED", "Task-7 canonical default"))
                if "task_eligibility" not in d.extracted_data:
                    d.assumptions.append("Task-7 default eligibility permits every resource")
                    d.provenance.append(FieldEvidence("task_eligibility", None, "DEFAULTED", "Task-7 canonical default"))
            else:
                if "job_eligibility" not in d.extracted_data:
                    d.assumptions.append("Task-7 default eligibility permits every machine")
                    d.provenance.append(FieldEvidence("job_eligibility", None, "DEFAULTED", "Task-7 canonical default"))
                if "release_times" not in d.extracted_data:
                    d.assumptions.append("Task-7 default release time is zero for each job")
                    d.provenance.append(FieldEvidence("release_times", 0.0, "DEFAULTED", "SchedulingProblem.release default"))
            required = ("tasks", "resources", "capacities", "cost_matrix") if family == RA else ("jobs", "machines", "processing_times")
            d.missing_information = (["objective"] if d.objective is None else []) + [k for k in required if k not in d.extracted_data]
            if not d.ambiguities and not d.unsupported_requirements and not d.missing_information:
                candidate = {**d.extracted_data, "problem_kind": family, "objective": d.objective}
                result = intake(candidate, strict=True)
                if result.status != "READY":
                    if result.status == "NEEDS_CLARIFICATION":
                        d.missing_information.extend(k for k in result.missing_fields if k not in d.missing_information)
                    else:
                        d.ambiguities.extend(result.classification_reasons)
        d.clarification_questions = [QUESTIONS[k] for k in d.missing_information if k in QUESTIONS]
        d.status = ("INVALID" if any("conflict" in x.lower() or "other family" in x.lower() or "canonical validation" in x.lower() for x in d.ambiguities)
                    else "AMBIGUOUS" if d.ambiguities else "UNSUPPORTED" if d.unsupported_requirements
                    else "NEEDS_CLARIFICATION" if d.missing_information else "DRAFT_READY")
        return d


def preview(draft: ProblemDraft) -> str:
    labels = {RA: "Constrained Resource Allocation", SCHEDULING: "Parallel Machine Scheduling"}
    lines = [f"Problem type: {labels.get(draft.detected_family, draft.detected_family or 'Undetermined')}",
             f"Objective: {draft.objective or 'Undetermined'}"]
    for key in ("tasks", "resources", "jobs", "machines"):
        if key in draft.extracted_data:
            lines.append(f"{key.title()}: {', '.join(map(str, draft.extracted_data[key]))}")
    for key in ("capacities", "cost_matrix", "processing_times", "task_eligibility", "job_eligibility", "release_times", "due_dates"):
        if key in draft.extracted_data:
            lines.append(f"{key}: {json.dumps(draft.extracted_data[key], sort_keys=True)}")
    for label, values in (("Assumptions", draft.assumptions), ("Missing", draft.missing_information),
                          ("Ambiguities", draft.ambiguities), ("Unsupported", draft.unsupported_requirements)):
        if values:
            lines.append(f"{label}: {', '.join(values)}")
    lines.extend([f"Status: {draft.status}", f"Approval: {draft.approval_status}"])
    return "\n".join(lines)


def draft_to_intake(draft: ProblemDraft | dict[str, Any], *, approval: bool = False):
    """Reinterpret original input and compare every returned field before Task-7 intake."""
    if not approval:
        raise DraftError("Explicit approval is required")
    raw = draft.to_dict() if isinstance(draft, ProblemDraft) else draft
    if not isinstance(raw, dict) or raw.get("approval_status") not in ("PENDING", "APPROVED"):
        raise DraftError("Malformed draft approval state")
    verification = raw.get("verification")
    if verification is None:
        fresh = DeterministicProblemInterpreter().interpret(raw.get("source_text"), raw.get("structured_data"))
    else:
        from qit_solver.llm_interpreter import verify_llm_proposal
        if not isinstance(verification, dict) or set(verification) != {"interpreter", "provider", "proposal"} or verification["interpreter"] != "llm" or not isinstance(verification["provider"], str):
            raise DraftError("Malformed LLM verification representation")
        fresh = verify_llm_proposal(raw.get("source_text"), raw.get("structured_data"), verification["proposal"], provider=verification["provider"])
    expected = fresh.to_dict()
    received = dict(raw)
    received["approval_status"] = "PENDING"
    if received != expected:
        raise DraftError("Returned draft differs from its verified interpretation")
    if fresh.status != "DRAFT_READY":
        raise DraftError(f"Draft is {fresh.status}; complete, unambiguous draft required")
    candidate = {**fresh.extracted_data, "problem_kind": fresh.detected_family, "objective": fresh.objective}
    modeled = intake(candidate, strict=True)
    if modeled.status != "READY":
        raise DraftError(f"Task-7 intake rejected draft: {modeled.status}")
    return modeled


def solve_draft(draft: ProblemDraft | dict[str, Any], *, approval: bool = False, solver_id: str = "auto", quantum_config=None):
    modeled = draft_to_intake(draft, approval=approval)
    from qit_solver.service import solve
    return solve(modeled.canonical_problem, solver_id=solver_id, quantum_config=quantum_config)
