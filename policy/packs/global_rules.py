"""Rules that apply regardless of jurisdiction."""

from schema import BankDesk, IssueCategory, Priority
from policy.engine import add_obligation, escalate, flag, route
from policy.models import PolicyContext, PolicyRule
from schema import Obligation


def global_rules() -> list[PolicyRule]:
    fraud = {IssueCategory.UNAUTHORIZED_TXN, IssueCategory.PHISHING_SCAM,
             IssueCategory.ACCOUNT_TAKEOVER, IssueCategory.ACH_DISPUTE}

    return [
        PolicyRule(
            "POL-001", "Fraud cases require escalation", "Internal fraud policy",
            "Fraud and phishing cannot be auto-closed",
            lambda c: c.assessment.issue_category in fraud,
            lambda d, _: _fraud_action(d),
        ),
        PolicyRule(
            "POL-002", "Regulatory flags require human review", "Internal control",
            "A regulatory signal cannot be handled by automation alone",
            lambda c: c.assessment.regulatory_hint,
            lambda d, _: (d.model_copy(update={"requires_human_review": True}),
                          "Human review forced by regulatory hint"),
        ),
        PolicyRule(
            "POL-003", "High-value disputes require review", "Internal risk policy",
            "Disputes at or above $5,000 require a human decision",
            lambda c: c.assessment.amount_usd is not None and c.assessment.amount_usd >= 5000,
            lambda d, _: escalate(d, Priority.HIGH, "High-value dispute (>= $5,000)"),
        ),
        PolicyRule(
            "POL-004", "Low confidence requires review", "Internal model-risk policy",
            "Low confidence is never an auto-close signal",
            lambda c: c.assessment.confidence < 0.70,
            lambda d, _: escalate(d, Priority.HIGH if d.priority.rank < 2 else d.priority,
                                   "Confidence below 0.70"),
        ),
        PolicyRule(
            "POL-005", "Injection or credential exposure is a security hold",
            "Internal security policy",
            "Potential attacks and exposed credentials are held",
            lambda c: c.injection_blocked or c.credential_exposure,
            lambda d, _: _security_action(d),
        ),
    ]


def _fraud_action(decision):
    updated = decision.model_copy(update={
        "regulatory_flag": True,
        "requires_human_review": True,
        "priority": Priority.HIGH if decision.priority.rank < Priority.HIGH.rank else decision.priority,
        "desk": BankDesk.FRAUD_OPS,
    })
    return updated, "Fraud/phishing category routed to fraud operations"


def _security_action(decision):
    return decision.model_copy(update={
        "priority": Priority.CRITICAL,
        "requires_human_review": True,
        "desk": BankDesk.FRAUD_OPS,
        "allowed_actions": ["hold", "route"],
    }), "Security hold: no automated customer response or money movement"
