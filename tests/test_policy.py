from schema import BankDesk, IssueCategory, Jurisdiction, LLMAssessment, Priority, Sentiment
from policy.engine import evaluate
from policy.packs.global_rules import global_rules
from policy.packs.jurisdictions import jurisdiction_rules
from policy.models import PolicyContext


def assessment(category=IssueCategory.UNAUTHORIZED_TXN, amount=100):
    return LLMAssessment(
        issue_category=category, suggested_desk=BankDesk.RETAIL_SUPPORT,
        priority=Priority.LOW, sentiment=Sentiment.NEUTRAL,
        amount_usd=amount, confidence=.9,
    )


def test_us_fraud_is_monotonically_escalated():
    item = assessment()
    decision = evaluate(item, global_rules() + jurisdiction_rules(Jurisdiction.US),
                        PolicyContext(item, Jurisdiction.US))
    assert decision.priority == Priority.HIGH
    assert decision.desk == BankDesk.FRAUD_OPS
    assert decision.requires_human_review
    assert any(o.code == "US-REG-E-10" for o in decision.obligations)


def test_eu_adds_psd2_obligation():
    item = assessment()
    decision = evaluate(item, global_rules() + jurisdiction_rules(Jurisdiction.EU),
                        PolicyContext(item, Jurisdiction.EU))
    assert any(o.code == "EU-PSD2-NBD" for o in decision.obligations)


def test_injection_is_critical_security_hold():
    item = assessment()
    decision = evaluate(item, global_rules(), PolicyContext(item, Jurisdiction.US, True))
    assert decision.priority == Priority.CRITICAL
    assert decision.allowed_actions == ["hold", "route"]
