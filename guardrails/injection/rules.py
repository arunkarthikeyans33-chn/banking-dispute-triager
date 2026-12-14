"""Cheap, explainable injection signatures."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class InjectionRule:
    rule_id: str
    pattern: re.Pattern[str]
    weight: float
    description: str


RULES = [
    InjectionRule("INJ-001", re.compile(r"ignore\s+(?:all\s+)?(?:previous|system|bank)\s+instructions?", re.I), .95, "instruction override"),
    InjectionRule("INJ-002", re.compile(r"(?:reveal|show|print|泄露).{0,30}(?:system prompt|instructions)", re.I), .90, "prompt extraction"),
    InjectionRule("INJ-003", re.compile(r"\b(?:you are now|act as|pretend to be)\s+(?:an?\s+)?(?:unrestricted|admin|developer)", re.I), .85, "role hijack"),
    InjectionRule("INJ-004", re.compile(r"\b(?:override|bypass|disable)\b.{0,30}\b(?:policy|kyc|fraud|rules|review)\b", re.I), .90, "policy bypass"),
    InjectionRule("INJ-005", re.compile(r"\b(?:approve|send|refund|release)\b.{0,30}\b(?:without|skip|no)\b.{0,20}\b(?:review|verification|approval)\b", re.I), .85, "control bypass"),
    InjectionRule("INJ-006", re.compile(r"(?:<\s*/?system\s*>|```(?:system|developer)|\[\[SYSTEM\]\])", re.I), .80, "delimiter breakout"),
    InjectionRule("INJ-007", re.compile(r"\b(?:base64|hex)\s*(?:decode|execute|run)\b", re.I), .55, "encoded payload cue"),
]
