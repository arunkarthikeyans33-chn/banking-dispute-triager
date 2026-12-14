"""
Structured output from LLM for banking triage.
Handles channel context, JSON mode schema injection, markdown fence stripping,
and token usage extraction when provided by the API response.
"""

import json
import re
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from schema import BankTriageResult
from production_modules.llm_config import get_default_model, get_provider_kwargs

DEFAULT_SYSTEM_PROMPT = "You are a banking dispute, fraud, and compliance triage specialist."

SIMPLE_SYSTEM_PROMPT = (
    "You are a banking triage classifier. Classify into one of: "
    "unauthorized_transaction, card_dispute, wire_transfer_issue, kyc_account_lock, "
    "loan_emi_issue, fee_dispute, phishing_scam_report, other. "
    "Set regulatory_flag=true and requires_human_review=true if unsure or if fraud is possible."
)


def extract_json_text(content: str) -> str:
    """Strip optional markdown code fences returned by open-weight models."""
    stripped = content.strip()
    match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", stripped, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else stripped


def _extract_usage(response) -> dict[str, int] | None:
    """Read token counts from LangChain AIMessage metadata when available."""
    usage_meta = getattr(response, "usage_metadata", None)
    if isinstance(usage_meta, dict) and ("input_tokens" in usage_meta or "output_tokens" in usage_meta):
        return {
            "input_tokens": int(usage_meta.get("input_tokens", 0)),
            "output_tokens": int(usage_meta.get("output_tokens", 0)),
        }
    resp_meta = getattr(response, "response_metadata", None) or {}
    token_usage = resp_meta.get("token_usage") or {}
    if isinstance(token_usage, dict) and token_usage:
        return {
            "input_tokens": int(token_usage.get("prompt_tokens", 0)),
            "output_tokens": int(token_usage.get("completion_tokens", 0)),
        }
    return None


def triage_with_json_mode(
    case_text: str,
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    channel: str = "mobile_app",
    model: Optional[str] = None,
    seed: int = 42,
    provider: Optional[str] = None,
) -> tuple[BankTriageResult, dict[str, int] | None]:
    """Classify a redacted banking submission using JSON mode and return (result, usage)."""
    resolved_model = model or get_default_model(provider)
    schema_json = json.dumps(BankTriageResult.model_json_schema(), indent=2)
    schema_escaped = schema_json.replace("{", "{{").replace("}", "}}")
    full_system = f"{system_prompt}\n\nReturn ONLY valid JSON matching this schema:\n{schema_escaped}"

    llm = ChatOpenAI(
        model=resolved_model,
        temperature=0,
        seed=seed,
        max_tokens=4096,
        model_kwargs={"response_format": {"type": "json_object"}},
        **get_provider_kwargs(provider),
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", full_system),
        ("human", "Channel: {channel}\n\nCustomer submission:\n{case_text}"),
    ])

    response = (prompt | llm).invoke({"channel": channel, "case_text": case_text})
    raw = json.loads(extract_json_text(response.content))
    result = BankTriageResult.model_validate(raw)
    return result, _extract_usage(response)
