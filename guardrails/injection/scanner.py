"""Deterministic-first injection scanner."""

from dataclasses import dataclass, field

from guardrails.injection.rules import RULES


@dataclass
class InjectionResult:
    score: float
    is_safe: bool
    blocked: bool
    layer: str
    matched_rules: list[str] = field(default_factory=list)


def scan_injection(text: str) -> InjectionResult:
    matches = [rule for rule in RULES if rule.pattern.search(text)]
    score = min(1.0, sum(rule.weight for rule in matches) / 1.25)
    blocked = score >= 0.8
    return InjectionResult(
        score=round(score, 3),
        is_safe=not blocked,
        blocked=blocked,
        layer="deterministic" if matches else "none",
        matched_rules=[rule.rule_id for rule in matches],
    )
