"""
Pydantic schema validation and deterministic banking policy enforcement.
"""

from dataclasses import dataclass, field
from typing import Any, Optional
from pydantic import ValidationError

from schema import BankIssueCategory, BankTriageResult, Priority


@dataclass
class ValidationResult:
    is_valid: bool
    validated_result: Optional[BankTriageResult] = None
    error_details: list[str] = field(default_factory=list)
    policy_notes: list[str] = field(default_factory=list)


def enforce_banking_policies(triage: BankTriageResult) -> tuple[BankTriageResult, list[str]]:
    """
    Apply deterministic compliance & risk escalation rules so critical cases
    are never auto-closed by an LLM alone.
    """
    notes: list[str] = []
    updates: dict[str, Any] = {}

    if triage.issue_category in (
        BankIssueCategory.UNAUTHORIZED_TXN,
        BankIssueCategory.PHISHING_SCAM,
    ):
        if triage.priority in (Priority.LOW, Priority.MEDIUM):
            updates["priority"] = Priority.HIGH
            notes.append("Escalated priority to HIGH for fraud/phishing category")
        if not triage.regulatory_flag:
            updates["regulatory_flag"] = True
            notes.append("Enabled regulatory_flag for unauthorized/phishing case")
        if not triage.requires_human_review:
            updates["requires_human_review"] = True
            notes.append("Forced human review for fraud/phishing case")

    if triage.regulatory_flag and not triage.requires_human_review:
        updates["requires_human_review"] = True
        notes.append("Forced human review due to regulatory_flag=True")

    if triage.estimated_amount_usd is not None and triage.estimated_amount_usd >= 5000.0:
        if not triage.requires_human_review:
            updates["requires_human_review"] = True
            notes.append("Forced human review for high-value dispute (>= $5,000)")

    if triage.confidence_score < 0.7 and not triage.requires_human_review:
        updates["requires_human_review"] = True
        notes.append("Forced human review due to confidence_score < 0.70")

    if updates:
        return triage.model_copy(update=updates), notes
    return triage, notes


def validate_triage(raw: Any) -> ValidationResult:
    """Validate LLM output against BankTriageResult and apply banking policies."""
    if isinstance(raw, BankTriageResult):
        data = raw.model_dump()
    elif isinstance(raw, dict):
        data = raw
    else:
        return ValidationResult(
            is_valid=False,
            error_details=[f"Unexpected type: {type(raw).__name__}"],
        )

    try:
        triage = BankTriageResult.model_validate(data)
    except ValidationError as exc:
        errors = [
            f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        ]
        return ValidationResult(is_valid=False, error_details=errors)

    enforced, notes = enforce_banking_policies(triage)
    return ValidationResult(
        is_valid=True,
        validated_result=enforced,
        policy_notes=notes,
    )
