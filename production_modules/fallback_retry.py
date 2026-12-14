"""
Retry logic with exponential backoff and safe compliance fallback.
"""

import json
import logging
from typing import Optional

from openai import (
    APIConnectionError,
    APITimeoutError,
    LengthFinishReasonError,
    RateLimitError,
)
from pydantic import ValidationError
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from schema import BankDesk, BankIssueCategory, BankTriageResult, Priority, Sentiment
from production_modules.llm_config import get_default_model
from production_modules.prompt_versioning import get_active_prompt
from production_modules.structured_output import SIMPLE_SYSTEM_PROMPT, triage_with_json_mode
from production_modules.validate_response import validate_triage

logger = logging.getLogger(__name__)

SAFE_TRIAGE = BankTriageResult(
    issue_category=BankIssueCategory.OTHER,
    assigned_desk=BankDesk.RETAIL_SUPPORT,
    priority=Priority.HIGH,
    user_sentiment=Sentiment.NEUTRAL,
    regulatory_flag=False,
    estimated_amount_usd=None,
    confidence_score=0.0,
    reasoning="Automatic fallback: triage failed after retries; escalated to human analyst",
    requires_human_review=True,
)


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception_type((
        RateLimitError,
        APIConnectionError,
        APITimeoutError,
        LengthFinishReasonError,
        ValidationError,
        json.JSONDecodeError,
    )),
    before_sleep=before_sleep_log(logger, logging.WARNING),
)
def triage_with_retry(
    case_text: str,
    channel: str = "mobile_app",
    model: Optional[str] = None,
    provider: Optional[str] = None,
) -> tuple[BankTriageResult, dict[str, int] | None]:
    """Retry classification with simpler fallback prompt on subsequent attempts."""
    attempt = triage_with_retry.statistics.get("attempt_number", 1)
    resolved_model = model or get_default_model(provider)
    system_prompt = SIMPLE_SYSTEM_PROMPT if attempt > 1 else get_active_prompt()["template"]

    result, usage = triage_with_json_mode(
        case_text=case_text,
        system_prompt=system_prompt,
        channel=channel,
        model=resolved_model,
        provider=provider,
    )

    validation = validate_triage(result)
    if not validation.is_valid or validation.validated_result is None:
        raise ValidationError.from_exception_data(
            title="BankTriageResult",
            input_type="python",
            input=result.model_dump() if result else {},
        )
    return validation.validated_result, usage


def triage_with_fallback(
    case_text: str,
    channel: str = "mobile_app",
    model: Optional[str] = None,
    provider: Optional[str] = None,
) -> tuple[BankTriageResult, dict[str, int] | None]:
    """Return validated triage result or SAFE_TRIAGE if all retries fail."""
    try:
        return triage_with_retry(
            case_text=case_text,
            channel=channel,
            model=model,
            provider=provider,
        )
    except Exception as exc:
        logger.error("All triage retries exhausted (%s). Returning SAFE_TRIAGE.", exc)
        return SAFE_TRIAGE, None
