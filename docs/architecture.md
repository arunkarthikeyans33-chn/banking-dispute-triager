# Banking Dispute, Fraud & Compliance Triager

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
    L4["Layer 4 — LangGraph Orchestration<br/><br/>Case Classification · Context Enrichment · LLM Assessment<br/>Output Validation · Retry / Fallback · Conditional Routing<br/><br/>Graph State · Node Transitions · Conditional Edges"]
    L5["Layer 5 — Deterministic Decision Engine<br/><br/>Risk Rules · Jurisdiction Policies<br/>Escalation Rules · Decision Validation<br/><br/>LLM recommendations cannot override mandatory safeguards"]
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

## Layer responsibilities

### Layer 1 — User Interaction

Customer UI, analyst dashboard, and case-submission surfaces.

### Layer 2 — API & Security Gateway

FastAPI request validation, authentication, rate limiting, and request ID
propagation.

### Layer 3 — Input Protection

PII detection uses regex, banking patterns, validation checks, and tokenization.
Injection defense uses deterministic rule checks and risk assessment. Blocked
or suspicious requests follow safe rejection or review paths.

### Layer 4 — LangGraph Orchestration

Coordinates case classification, context enrichment, LLM assessment, output
validation, retry/fallback behavior, and conditional routing using graph state,
node transitions, and conditional edges.

### Layer 5 — Deterministic Decision Engine

Applies risk rules, jurisdiction policies, escalation rules, and decision
validation. LLM recommendations cannot override mandatory safeguards.

### Layer 6 — Human-in-the-Loop

Analysts review, approve, override, or escalate cases requiring human judgment.

### Layer 7 — Output, Storage & Observability

Produces the final case decision and explainability trace, while supporting
audit storage, logs, traces, and metrics.
