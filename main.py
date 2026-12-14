"""
FastAPI entry point for the Banking Dispute, Fraud & Compliance Triager.
"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from graph import run_pipeline
from policy.engine import evaluate
from policy.models import PolicyContext
from policy.packs.global_rules import global_rules
from policy.packs.jurisdictions import jurisdiction_rules
from production_modules.cost_calculator import session_tracker
from production_modules.llm_config import get_default_model, list_providers, normalize_provider
from production_modules.prompt_versioning import get_active_version, list_versions

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)

UI_FILE = Path(__file__).parent / "demo_ui" / "index.html"
DEMO_CASES_FILE = Path(__file__).parent / "data" / "demo_cases.json"


class TriageRequest(BaseModel):
    case_text: str = Field(..., min_length=5, max_length=4000)
    channel: str = Field(default="mobile_app", pattern="^(mobile_app|email|branch_call)$")
    provider: str = Field(default="openrouter", pattern="^(openrouter|groq)$")
    jurisdiction: str = Field(default="US", pattern="^(US|UK|EU)$")


class TriageResponse(BaseModel):
    issue_category: str
    assigned_desk: str
    priority: str
    user_sentiment: str
    regulatory_flag: bool
    estimated_amount_usd: float | None
    confidence_score: float
    reasoning: str
    requires_human_review: bool
    policy_notes: list[str]
    pii_detected: bool
    detected_pii_types: list[str]
    redacted_case: str | None
    prompt_version: str | None
    cost_info: dict | None
    injection_blocked: bool
    provider: str
    jurisdiction: str = "US"
    injection_report: dict = {}
    regulations: list[str] = []
    obligations: list[dict] = []
    applied_rules: list[dict] = []
    pipeline_error: str | None = None


def print_banner() -> None:
    model = get_default_model()
    prompt_version = get_active_version()
    cost_tracking = os.getenv("LOG_COSTS", "true").lower() == "true"

    # Keep startup output ASCII-safe for Windows consoles using cp1252.
    banner = f"""
+----------------------------------------------------------+
|     Banking Dispute, Fraud & Compliance Triager          |
+----------------------------------------------------------+
|  Default Model  : {model:<38} |
|  Prompt Version : {prompt_version:<38} |
|  PII Redaction  : {'enabled (Luhn + SSN + Acct)':<38} |
|  Cost Tracking  : {'enabled' if cost_tracking else 'disabled':<38} |
+----------------------------------------------------------+
"""
    print(banner)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print_banner()
    yield
    summary = session_tracker.summary
    logger.info("Session ended. Total cost: $%.6f over %d calls", summary["total_cost_usd"], summary["calls"])


app = FastAPI(
    title="Banking Dispute, Fraud & Compliance Triager",
    description="LangGraph + FastAPI banking triage pipeline with financial PII redaction and policy enforcement",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def serve_ui():
    if UI_FILE.exists():
        return FileResponse(UI_FILE)
    return {"message": "Banking Dispute Triager API running. Visit /docs."}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/prompts")
async def get_prompts():
    return {"versions": list_versions(), "active": get_active_version()}


@app.get("/providers")
async def get_providers():
    return {"providers": list_providers(), "default": normalize_provider(None)}


@app.get("/demo/cases")
async def get_demo_cases():
    """Return sanitized, deterministic sample messages for demos and tests."""
    if not DEMO_CASES_FILE.exists():
        return {"cases": []}
    return {"cases": json.loads(DEMO_CASES_FILE.read_text(encoding="utf-8"))}


@app.post("/triage", response_model=TriageResponse)
async def triage_case(request: TriageRequest):
    try:
        state = await asyncio.to_thread(
            run_pipeline,
            request.case_text,
            request.channel,
            request.provider,
        )
    except Exception as exc:
        logger.exception("Pipeline error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))

    triage = state.get("triage_result")
    if triage is None:
        raise HTTPException(status_code=422, detail=state.get("error", "Triage failed"))

    # The legacy model output is converted into the new policy-owned boundary.
    from schema import LLMAssessment, BankDesk, IssueCategory, Jurisdiction, Sentiment
    assessment = LLMAssessment(
        issue_category=IssueCategory(triage.issue_category.value),
        suggested_desk=BankDesk(triage.assigned_desk.value),
        priority=triage.priority,
        sentiment=Sentiment(triage.user_sentiment.value),
        regulatory_hint=triage.regulatory_flag,
        amount_usd=triage.estimated_amount_usd,
        confidence=triage.confidence_score,
        reasoning=triage.reasoning,
    )
    policy_context = PolicyContext(
        assessment=assessment,
        jurisdiction=Jurisdiction(request.jurisdiction),
        injection_blocked=state.get("injection_blocked", False),
        credential_exposure="CREDENTIAL" in state.get("detected_pii_types", []),
    )
    decision = evaluate(
        assessment,
        global_rules() + jurisdiction_rules(Jurisdiction(request.jurisdiction)),
        policy_context,
    )

    return TriageResponse(
        issue_category=triage.issue_category.value,
        assigned_desk=decision.desk.value,
        priority=decision.priority.value,
        user_sentiment=triage.user_sentiment.value,
        regulatory_flag=decision.regulatory_flag,
        estimated_amount_usd=triage.estimated_amount_usd,
        confidence_score=triage.confidence_score,
        reasoning=triage.reasoning,
        requires_human_review=decision.requires_human_review,
        policy_notes=state.get("policy_notes", []) + [
            trace.reason for trace in decision.applied_rules if trace.outcome == "applied"
        ],
        pii_detected=state.get("pii_detected", False),
        detected_pii_types=state.get("detected_pii_types", []),
        redacted_case=state.get("redacted_case"),
        prompt_version=state.get("prompt_version"),
        cost_info=state.get("cost_info"),
        injection_blocked=state.get("injection_blocked", False),
        provider=state.get("provider", request.provider),
        jurisdiction=request.jurisdiction,
        injection_report=state.get("injection_report", {}),
        regulations=decision.regulations,
        obligations=[item.model_dump() for item in decision.obligations],
        applied_rules=[item.model_dump() for item in decision.applied_rules],
        pipeline_error=state.get("error"),
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
