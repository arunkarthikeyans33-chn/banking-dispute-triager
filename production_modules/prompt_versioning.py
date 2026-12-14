"""Versioned prompt registry for the Banking Dispute, Fraud & Compliance Triager."""

import os
from dotenv import load_dotenv

load_dotenv()

PROMPT_REGISTRY: dict[str, dict] = {
    "v1": {
        "version_id": "v1",
        "created_at": "2026-12-14",
        "description": "Basic banking dispute and fraud classification prompt",
        "template": (
            "You are a banking operations triage specialist. Classify the customer submission "
            "into the exact schema categories, routing desk, priority, sentiment, and regulatory risk."
        ),
    },
    "v2": {
        "version_id": "v2",
        "created_at": "2026-12-14",
        "description": "Banking Reg E, fraud escalation, and channel-aware triage prompt",
        "template": """You are a senior banking dispute, fraud, and compliance triage specialist.

Evaluate the customer message step by step:
1. Identify the core banking issue (unauthorized transaction, card dispute, wire transfer, KYC lock, loan/EMI, fee dispute, phishing/scam, or other).
2. Route to the right bank desk:
   - unauthorized_transaction / phishing_scam_report -> fraud_ops
   - card_dispute -> chargeback_team
   - wire_transfer_issue -> wire_operations
   - kyc_account_lock -> kyc_compliance
   - loan_emi_issue -> lending_desk
   - fee_dispute / other -> retail_support
3. Set regulatory_flag=true if unauthorized electronic transfer (Reg E), phishing/scam, KYC/AML freeze, or compliance risk is involved.
4. Extract estimated_amount_usd as a float if a USD dollar amount is stated, otherwise null.
5. Flag requires_human_review=true for fraud, phishing, regulatory flags, or ambiguous details.""",
    },
}


def get_prompt(version: str) -> dict:
    if version not in PROMPT_REGISTRY:
        raise ValueError(f"Unknown prompt version: {version}. Available: {list(PROMPT_REGISTRY)}")
    return PROMPT_REGISTRY[version]


def get_active_version() -> str:
    return os.getenv("PROMPT_VERSION", "v2")


def get_active_prompt() -> dict:
    return get_prompt(get_active_version())


def list_versions() -> list[dict]:
    return [
        {
            "version_id": v["version_id"],
            "description": v["description"],
            "created_at": v["created_at"],
        }
        for v in PROMPT_REGISTRY.values()
    ]
