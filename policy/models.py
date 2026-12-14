"""Policy catalog model types."""

from dataclasses import dataclass
from typing import Callable

from schema import LLMAssessment, Jurisdiction, TriageDecision


@dataclass(frozen=True)
class PolicyContext:
    assessment: LLMAssessment
    jurisdiction: Jurisdiction
    injection_blocked: bool = False
    credential_exposure: bool = False


PolicyAction = Callable[[TriageDecision, PolicyContext], tuple[TriageDecision, str]]


@dataclass(frozen=True)
class PolicyRule:
    rule_id: str
    title: str
    citation: str
    description: str
    applies: Callable[[PolicyContext], bool]
    apply: PolicyAction
