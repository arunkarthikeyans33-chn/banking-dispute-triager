# Banking Dispute, Fraud & Compliance Triager

Production-oriented portfolio project demonstrating a safe LLM workflow for
banking cases. The model proposes a structured assessment; deterministic
guardrails and jurisdiction policy packs own the final routing and escalation.

## What is different from a generic ticket classifier?

- Banking PII is redacted before any external model call, with Luhn-validated
  cards and stable per-request tokens.
- Prompt injection is screened deterministically before the LLM judge.
- Policy is monotonic: it can increase review requirements, never reduce them.
- US, UK and EU policy packs add explainable obligations and citations.
- The API returns a rule trace so reviewers can see *why* a decision changed.

## Architecture and demo assets

- Architecture source: [`docs/architecture.md`](docs/architecture.md)
- Mermaid diagram source: [`docs/architecture.mmd`](docs/architecture.mmd)
- Full target architecture PDF: [`docs/architecture-target.pdf`](docs/architecture-target.pdf)
- LinkedIn-ready pipeline GIF: [`assets/triage-pipeline.gif`](assets/triage-pipeline.gif)
- Narrated product demo MP4: [`assets/banking-triager-ui-demo.mp4`](assets/banking-triager-ui-demo.mp4)

The GIF uses synthetic banking data and illustrates the five visible stages:
PII redaction, injection defense, LLM assessment, policy evaluation, and the
explainable final decision.

## Proposed target architecture

> This is a proposed target architecture, not a claim that every component is
> already implemented.

```mermaid
flowchart TB
    L1["Layer 1 — User Interaction<br/><br/>Customer UI · Analyst Dashboard<br/>Case Submission"]
    L2["Layer 2 — API & Security Gateway<br/><br/>FastAPI · Request Validation · Authentication<br/>Rate Limiting · Request ID"]
    L3["Layer 3 — Input Protection<br/><br/>PII Detection: Regex · Patterns · Tokenization<br/>Injection Defense: Rule Checks · Risk Assessment"]
    SAFE{"Safe request?"}
    REJECT["Safe rejection /<br/>human review path"]
    L4["Layer 4 — LangGraph Orchestration<br/><br/>Case Classification · Context Enrichment · LLM Assessment<br/>Output Validation · Retry / Fallback · Conditional Routing"]
    L5["Layer 5 — Deterministic Decision Engine<br/><br/>Risk Rules · Jurisdiction Policies<br/>Escalation Rules · Decision Validation"]
    L6["Layer 6 — Human-in-the-Loop<br/><br/>Analyst Review · Approve / Override / Escalate"]
    L7["Layer 7 — Output, Storage & Observability<br/><br/>Final Case Decision · Explainability · Audit Database<br/>Logs · Traces · Metrics"]

    L1 --> L2 --> L3 --> SAFE
    SAFE -->|yes| L4
    SAFE -->|no / suspicious| REJECT
    REJECT --> L6
    L4 --> L5
    L5 -->|review required| L6
    L5 -->|safe automated path| L7
    L6 --> L7
```

The central design principle is:

> **The LLM proposes. Policy disposes.**

Mandatory safeguards cannot be overridden by an LLM recommendation. The
system routes and escalates cases; it does not authorize refunds or release
funds.

> The regulatory rules are illustrative engineering examples, not legal advice
> or a compliance implementation. Obtain qualified review before real use.

## Run locally

```powershell
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Add an OPENROUTER_API_KEY or GROQ_API_KEY to .env
uvicorn main:app --reload --port 8001
```

Open http://localhost:8001. API documentation is at `/docs`.

Run the deterministic test suite:

```powershell
python -m pytest
```

## Compose

```powershell
docker compose up --build
```

The app is exposed on port 8001 and Postgres on port 5432. The current
vertical slice uses the existing FastAPI graph; persistence and the DB-backed
retry worker are the next milestone.

## Endpoint

`POST /triage`

```json
{
  "case_text": "I do not recognize a $1240 card transaction from Acme.",
  "channel": "mobile_app",
  "provider": "openrouter",
  "jurisdiction": "US"
}
```

The response includes the redacted case, detected PII, injection report,
applied policy rules, regulatory obligations and final human-review decision.

## Author

**Arun Karthikeyan S**  
Chennai, India
