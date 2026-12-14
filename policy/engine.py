"""Monotonic, deterministic policy engine.

Rules may add protections or increase review requirements. They never reduce
severity or grant a financial action.
"""

from dataclasses import replace

from schema import BankDesk, GuardrailReport, Priority, RuleTrace, TriageDecision

from policy.models import PolicyContext, PolicyRule


def _max_priority(current: Priority, proposed: Priority) -> Priority:
    return proposed if proposed.rank > current.rank else current


def evaluate(assessment, rules: list[PolicyRule], context: PolicyContext) -> TriageDecision:
    decision = TriageDecision(
        assessment=assessment,
        desk=assessment.suggested_desk,
        priority=assessment.priority,
        regulatory_flag=assessment.regulatory_hint,
        requires_human_review=False,
        allowed_actions=["route", "request_info", "hold", "notify_customer"],
        guardrails=GuardrailReport(
            injection_blocked=context.injection_blocked,
            credential_exposure=context.credential_exposure,
        ),
    )
    traces: list[RuleTrace] = []
    for rule in rules:
        if not rule.applies(context):
            traces.append(RuleTrace(
                rule_id=rule.rule_id, title=rule.title, outcome="skipped",
                reason="Trigger conditions not met", citation=rule.citation,
            ))
            continue
        decision, reason = rule.apply(decision, context)
        traces.append(RuleTrace(
            rule_id=rule.rule_id, title=rule.title, outcome="applied",
            reason=reason, citation=rule.citation,
        ))
    return decision.model_copy(update={"applied_rules": traces})


def escalate(decision: TriageDecision, priority: Priority, reason: str) -> tuple[TriageDecision, str]:
    updated = decision.model_copy(update={
        "priority": _max_priority(decision.priority, priority),
        "requires_human_review": True,
    })
    return updated, reason


def route(decision: TriageDecision, desk: BankDesk, reason: str) -> tuple[TriageDecision, str]:
    return decision.model_copy(update={"desk": desk}), reason


def flag(decision: TriageDecision, reason: str) -> tuple[TriageDecision, str]:
    return decision.model_copy(update={
        "regulatory_flag": True,
        "requires_human_review": True,
    }), reason


def add_obligation(decision: TriageDecision, obligation, regulation: str) -> tuple[TriageDecision, str]:
    obligations = [*decision.obligations]
    if obligation.code not in {item.code for item in obligations}:
        obligations.append(obligation)
    regulations = list(dict.fromkeys([*decision.regulations, regulation]))
    return decision.model_copy(update={"obligations": obligations, "regulations": regulations}), obligation.label
