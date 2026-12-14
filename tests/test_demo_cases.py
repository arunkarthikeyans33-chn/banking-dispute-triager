import json
from pathlib import Path


def test_demo_library_has_unique_cases_for_each_category():
    cases = json.loads(
        (Path(__file__).parents[1] / "data" / "demo_cases.json").read_text(encoding="utf-8")
    )
    categories = [case["category"] for case in cases]
    assert len(categories) == len(set(categories))
    assert {
        "unauthorized_transaction", "card_dispute", "ach_dispute",
        "wire_transfer_issue", "kyc_account_lock", "loan_emi_issue",
        "fee_dispute", "phishing_scam_report", "account_takeover",
        "security_test",
    } == set(categories)
    assert all(case["message"].strip() for case in cases)
