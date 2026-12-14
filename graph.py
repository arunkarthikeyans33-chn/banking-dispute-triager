"""
LangGraph pipeline for Banking Dispute, Fraud & Compliance Triage.

Flow:
  START -> pii_redact -> injection_check
                             |-- (blocked) -> cost_log -> END
                             '-- (safe)    -> classify -> validate
                                                             |-- (pass) -> cost_log -> END
                                                             '-- (fail) -> fallback -> cost_log -> END
"""

import logging
import os

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph

from schema import BankCaseState
from production_modules.cost_calculator import calculate_cost, count_tokens
from production_modules.fallback_retry import SAFE_TRIAGE, triage_with_fallback
from production_modules.llm_config import get_default_model, normalize_provider
from guardrails.pii.redactor import redact_pii
from production_modules.prompt_injection import check_injection
from production_modules.prompt_versioning import get_active_prompt, get_active_version
from production_modules.structured_output import triage_with_json_mode
from production_modules.validate_response import validate_triage
from guardrails.injection.scanner import scan_injection

load_dotenv()
logger = logging.getLogger(__name__)


def pii_redact_node(state: BankCaseState) -> dict:
    result = redact_pii(state["raw_case"])
    return {
        "redacted_case": result.redacted_text,
        "pii_detected": result.pii_detected,
        "detected_pii_types": result.detected_entity_types,
        "credential_exposure": result.credential_exposure,
    }


def injection_check_node(state: BankCaseState) -> dict:
    provider = state.get("provider", "openrouter")
    # Always inspect the redacted text so unmasked PII never leaves the boundary.
    case_text = state.get("redacted_case") or state["raw_case"]
    deterministic = scan_injection(case_text)
    if deterministic.blocked:
        logger.warning("Deterministic injection block: %s", deterministic.matched_rules)
        return {
            "injection_blocked": True,
            "injection_report": {
                "score": deterministic.score,
                "layer": deterministic.layer,
                "matched_rules": deterministic.matched_rules,
            },
            "error": f"Injection detected: {', '.join(deterministic.matched_rules)}",
            "triage_result": SAFE_TRIAGE,
            "validation_status": "blocked",
            "policy_notes": ["Blocked by deterministic injection guard; escalated to human review"],
        }
    # Clear inputs do not need a second LLM security call. This keeps the
    # guard cheap and lets ordinary cases proceed even when the judge provider
    # is temporarily unavailable. The ambiguous middle band is judged below.
    if deterministic.score <= 0.2:
        return {
            "injection_blocked": False,
            "injection_report": {
                "score": deterministic.score,
                "layer": "deterministic",
                "status": "passed",
                "matched_rules": [],
            },
        }
    check = check_injection(case_text, provider=provider)
    if not check.is_safe:
        logger.warning("Injection/override blocked: %s", check.detected_pattern)
        return {
            "injection_blocked": True,
            "injection_report": {
                "score": 1.0,
                "layer": "guard_error" if check.detected_pattern == "guard_error" else "llm_judge",
                "status": "guard_unavailable" if check.detected_pattern == "guard_error" else "blocked",
                "matched_rules": [check.detected_pattern or "llm_judge_flagged"],
            },
            "error": f"Injection detected: {check.detected_pattern}",
            "triage_result": SAFE_TRIAGE,
            "validation_status": "blocked",
            "policy_notes": ["Blocked by prompt injection guard; escalated to human review"],
        }
    return {
        "injection_blocked": False,
        "injection_report": {
            "score": deterministic.score,
            "layer": deterministic.layer,
            "status": "passed",
            "matched_rules": deterministic.matched_rules,
        },
    }


def route_after_injection(state: BankCaseState) -> str:
    return "cost_log" if state.get("injection_blocked") else "classify"


def classify_node(state: BankCaseState) -> dict:
    active = get_active_prompt()
    version = get_active_version()
    provider = state.get("provider", "openrouter")
    model = get_default_model(provider)
    case_text = state.get("redacted_case") or state["raw_case"]

    try:
        triage, usage = triage_with_json_mode(
            case_text=case_text,
            system_prompt=active["template"],
            channel=state.get("channel", "mobile_app"),
            model=model,
            provider=provider,
        )
        return {
            "triage_result": triage,
            "prompt_version": version,
            "api_usage": usage,
            "error": None,
        }
    except Exception as exc:
        logger.error("classify_node failed: %s", exc)
        return {
            "triage_result": None,
            "prompt_version": version,
            "api_usage": None,
            "error": str(exc),
        }


def validate_node(state: BankCaseState) -> dict:
    raw = state.get("triage_result")
    if raw is None:
        return {"validation_status": "fail"}

    result = validate_triage(raw)
    return {
        "validation_status": "pass" if result.is_valid else "fail",
        "error": None if result.is_valid else "; ".join(result.error_details),
        "triage_result": result.validated_result if result.is_valid else raw,
        "policy_notes": result.policy_notes,
    }


def route_after_validate(state: BankCaseState) -> str:
    return "cost_log" if state.get("validation_status") == "pass" else "fallback"


def fallback_node(state: BankCaseState) -> dict:
    logger.warning("Entering fallback node — delegating to triage_with_fallback")
    case_text = state.get("redacted_case") or state["raw_case"]
    provider = state.get("provider", "openrouter")
    model = get_default_model(provider)

    triage, usage = triage_with_fallback(
        case_text=case_text,
        channel=state.get("channel", "mobile_app"),
        model=model,
        provider=provider,
    )
    recovered = triage.confidence_score > 0.0
    return {
        "triage_result": triage,
        "validation_status": "pass" if recovered else "fallback_safe",
        "api_usage": usage,
        "error": None if recovered else state.get("error"),
        "policy_notes": state.get("policy_notes", []) + (
            [] if recovered else ["Fallback safe escalation triggered"]
        ),
    }


def cost_log_node(state: BankCaseState) -> dict:
    case_text = state.get("redacted_case") or state["raw_case"]
    triage = state.get("triage_result")
    provider = state.get("provider", "openrouter")
    model = get_default_model(provider)
    usage = state.get("api_usage")

    if isinstance(usage, dict) and (usage.get("input_tokens") or usage.get("output_tokens")):
        input_tokens = int(usage.get("input_tokens", 0))
        output_tokens = int(usage.get("output_tokens", 0))
    else:
        input_tokens = count_tokens(case_text, model)
        output_tokens = count_tokens(triage.model_dump_json() if triage else "", model)

    cost_info = calculate_cost(model, input_tokens, output_tokens)

    if os.getenv("LOG_COSTS", "true").lower() == "true":
        logger.info(
            "Cost — provider: %s | model: %s | in: %d | out: %d | total: $%.6f",
            provider,
            cost_info.model,
            cost_info.input_tokens,
            cost_info.output_tokens,
            cost_info.total_cost_usd,
        )

    return {
        "cost_info": {
            "model": cost_info.model,
            "input_tokens": cost_info.input_tokens,
            "output_tokens": cost_info.output_tokens,
            "total_cost_usd": cost_info.total_cost_usd,
        }
    }


def build_graph():
    builder = StateGraph(BankCaseState)

    builder.add_node("pii_redact", pii_redact_node)
    builder.add_node("injection_check", injection_check_node)
    builder.add_node("classify", classify_node)
    builder.add_node("validate", validate_node)
    builder.add_node("fallback", fallback_node)
    builder.add_node("cost_log", cost_log_node)

    builder.add_edge(START, "pii_redact")
    builder.add_edge("pii_redact", "injection_check")
    builder.add_conditional_edges("injection_check", route_after_injection, {
        "cost_log": "cost_log",
        "classify": "classify",
    })
    builder.add_edge("classify", "validate")
    builder.add_conditional_edges("validate", route_after_validate, {
        "cost_log": "cost_log",
        "fallback": "fallback",
    })
    builder.add_edge("fallback", "cost_log")
    builder.add_edge("cost_log", END)

    return builder.compile()


graph = build_graph()


def run_pipeline(
    case_text: str,
    channel: str = "mobile_app",
    provider: str | None = None,
) -> BankCaseState:
    resolved_provider = normalize_provider(provider)
    initial_state: BankCaseState = {
        "raw_case": case_text,
        "channel": channel,
        "provider": resolved_provider,
        "redacted_case": None,
        "pii_detected": False,
        "detected_pii_types": [],
        "injection_blocked": False,
        "triage_result": None,
        "validation_status": None,
        "policy_notes": [],
        "prompt_version": None,
        "api_usage": None,
        "cost_info": None,
        "error": None,
    }
    return graph.invoke(initial_state)
