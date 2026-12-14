"""Shared domain models for the banking triage service.

The important boundary is ``LLMAssessment`` versus ``TriageDecision``:
the model proposes an assessment; deterministic policy owns the final action.
"""

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field
from typing_extensions import TypedDict


class IssueCategory(str, Enum):
    UNAUTHORIZED_TXN = "unauthorized_transaction"
    CARD_DISPUTE = "card_dispute"
    ACH_DISPUTE = "ach_dispute"
    WIRE_TRANSFER = "wire_transfer_issue"
    KYC_LOCK = "kyc_account_lock"
    LOAN_EMI = "loan_emi_issue"
    FEE_DISPUTE = "fee_dispute"
    PHISHING_SCAM = "phishing_scam_report"
    ACCOUNT_TAKEOVER = "account_takeover"
    OTHER = "other"


BankIssueCategory = IssueCategory  # backwards-compatible import for existing modules


class BankDesk(str, Enum):
    FRAUD_OPS = "fraud_ops"
    CHARGEBACK = "chargeback_team"
    WIRE_OPS = "wire_operations"
    KYC_COMPLIANCE = "kyc_compliance"
    LENDING = "lending_desk"
    RETAIL_SUPPORT = "retail_support"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return {"low": 0, "medium": 1, "high": 2, "critical": 3}[self.value]


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"
    ANGRY = "angry"


class Jurisdiction(str, Enum):
    US = "US"
    UK = "UK"
    EU = "EU"


class CaseStatus(str, Enum):
    RECEIVED = "received"
    SCREENED = "screened"
    ASSESSED = "assessed"
    POLICED = "policed"
    DECIDED = "decided"
    HELD = "held"
    FAILED = "failed"


class LLMAssessment(BaseModel):
    issue_category: IssueCategory
    suggested_desk: BankDesk
    priority: Priority
    sentiment: Sentiment
    regulatory_hint: bool = False
    amount_usd: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)
    transaction_date: Optional[date] = None
    merchant: Optional[str] = Field(default=None, max_length=200)
    confidence: float = Field(ge=0, le=1)
    evidence: list[str] = Field(default_factory=list, max_length=8)
    missing_info: list[str] = Field(default_factory=list, max_length=12)
    reasoning: str = Field(default="", max_length=1000)


class Obligation(BaseModel):
    code: str
    label: str
    citation: str
    deadline_days: Optional[int] = Field(default=None, ge=0)
    business_days: bool = False
    basis: str = "case_open"


class RuleTrace(BaseModel):
    rule_id: str
    title: str
    outcome: str
    reason: str
    citation: Optional[str] = None


class GuardrailReport(BaseModel):
    pii_detected: bool = False
    detected_pii_types: list[str] = Field(default_factory=list)
    injection_score: float = Field(default=0, ge=0, le=1)
    injection_blocked: bool = False
    injection_layer: Optional[str] = None
    matched_rules: list[str] = Field(default_factory=list)
    credential_exposure: bool = False


class TriageDecision(BaseModel):
    assessment: LLMAssessment
    desk: BankDesk
    secondary_desk: Optional[BankDesk] = None
    priority: Priority
    regulatory_flag: bool
    regulations: list[str] = Field(default_factory=list)
    obligations: list[Obligation] = Field(default_factory=list)
    requires_human_review: bool
    allowed_actions: list[str] = Field(default_factory=list)
    applied_rules: list[RuleTrace] = Field(default_factory=list)
    guardrails: GuardrailReport = Field(default_factory=GuardrailReport)

    # Compatibility properties used by the original API/UI.
    @property
    def issue_category(self) -> IssueCategory:
        return self.assessment.issue_category

    @property
    def user_sentiment(self) -> Sentiment:
        return self.assessment.sentiment

    @property
    def estimated_amount_usd(self) -> Optional[float]:
        return self.assessment.amount_usd

    @property
    def confidence_score(self) -> float:
        return self.assessment.confidence

    @property
    def reasoning(self) -> str:
        return self.assessment.reasoning


class BankTriageResult(BaseModel):
    """Legacy LLM output shape retained while the graph is migrated."""

    issue_category: IssueCategory
    assigned_desk: BankDesk
    priority: Priority
    user_sentiment: Sentiment
    regulatory_flag: bool
    estimated_amount_usd: Optional[float] = Field(default=None, ge=0)
    confidence_score: float = Field(ge=0, le=1)
    reasoning: str
    requires_human_review: bool


class BankCaseState(TypedDict, total=False):
    raw_case: str
    channel: str
    provider: str
    jurisdiction: str
    redacted_case: Optional[str]
    pii_detected: bool
    detected_pii_types: list[str]
    credential_exposure: bool
    injection_blocked: bool
    injection_report: dict
    triage_result: Optional[BankTriageResult]
    assessment: Optional[LLMAssessment]
    decision: Optional[TriageDecision]
    validation_status: Optional[str]
    policy_notes: list[str]
    prompt_version: Optional[str]
    api_usage: Optional[dict]
    cost_info: Optional[dict]
    error: Optional[str]
    case_id: Optional[str]
    status: CaseStatus
    created_at: datetime
