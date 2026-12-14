"""Effective policy packs for US, UK and EU demonstrations.

These are illustrative portfolio rules and must receive legal/compliance review
before any production use.
"""

from schema import IssueCategory, Jurisdiction
from policy.engine import add_obligation, route
from policy.models import PolicyContext, PolicyRule
from schema import BankDesk, Obligation


def jurisdiction_rules(jurisdiction: Jurisdiction) -> list[PolicyRule]:
    rules = {
        Jurisdiction.US: [_us_unauthorized(), _us_card()],
        Jurisdiction.UK: [_uk_app()],
        Jurisdiction.EU: [_eu_psd2()],
    }
    return rules[jurisdiction]


def _us_unauthorized():
    return PolicyRule(
        "US-REG-E-001", "Unauthorized EFT handling", "US Regulation E",
        "Unauthorized electronic transfers receive a Reg E investigation clock",
        lambda c: c.jurisdiction == Jurisdiction.US and c.assessment.issue_category in {
            IssueCategory.UNAUTHORIZED_TXN, IssueCategory.ACH_DISPUTE},
        lambda d, _: add_obligation(
            d, Obligation(code="US-REG-E-10", label="Provisional credit review",
                          citation="Reg E §1005.11", deadline_days=10,
                          business_days=True), "Reg E",
        ),
    )


def _us_card():
    return PolicyRule(
        "US-REG-Z-001", "Card dispute routing", "US Regulation Z",
        "Card disputes route to chargeback operations",
        lambda c: c.jurisdiction == Jurisdiction.US and c.assessment.issue_category == IssueCategory.CARD_DISPUTE,
        lambda d, _: route(d, BankDesk.CHARGEBACK, "Card dispute routed to chargeback team"),
    )


def _uk_app():
    return PolicyRule(
        "UK-PSR-001", "APP fraud reimbursement path", "UK PSR APP fraud framework",
        "Authorized push-payment scam cases receive reimbursement review",
        lambda c: c.jurisdiction == Jurisdiction.UK and c.assessment.issue_category in {
            IssueCategory.PHISHING_SCAM, IssueCategory.UNAUTHORIZED_TXN},
        lambda d, _: add_obligation(
            d, Obligation(code="UK-PSR-5D", label="APP reimbursement review",
                          citation="UK PSR APP fraud framework", deadline_days=5,
                          business_days=True), "UK PSR",
        ),
    )


def _eu_psd2():
    return PolicyRule(
        "EU-PSD2-001", "PSD2 unauthorized payment review", "EU PSD2",
        "Unauthorized payment claims receive prompt refund review",
        lambda c: c.jurisdiction == Jurisdiction.EU and c.assessment.issue_category in {
            IssueCategory.UNAUTHORIZED_TXN, IssueCategory.ACH_DISPUTE},
        lambda d, _: add_obligation(
            d, Obligation(code="EU-PSD2-NBD", label="Next-business-day refund review",
                          citation="PSD2 Article 73", deadline_days=1,
                          business_days=True), "PSD2",
        ),
    )
