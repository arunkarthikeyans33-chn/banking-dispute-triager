"""
Financial PII detection and redaction using regex + Luhn card validation.

Detects and redacts five entity types before external LLM calls:
  - EMAIL         -> [EMAIL REDACTED]
  - SSN           -> [SSN REDACTED]
  - CREDIT_CARD   -> [CREDIT CARD REDACTED]  (validated with Luhn check)
  - BANK_ACCOUNT  -> [ACCOUNT REDACTED]      (labeled account / routing / IBAN)
  - PHONE         -> [PHONE REDACTED]

Never logs raw PII values; logs only entity types and counts.
"""

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
    re.IGNORECASE,
)

_SSN_RE = re.compile(
    r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)",
)

_CC_RAW_RE = re.compile(
    r"(?<!\d)(?:\d[ \-]?){13,19}(?!\d)",
)

_ACCOUNT_RE = re.compile(
    r"\b(?:account|acct|routing|iban)\s*(?:#|no\.?|number|:)?\s*[A-Z0-9][A-Z0-9\-]{5,21}\b",
    re.IGNORECASE,
)

_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]?)?\d{3}[\s.\-]?\d{4}(?!\d)",
)


def _passes_luhn(digits_str: str) -> bool:
    """Validate candidate card numbers with the Luhn checksum."""
    digits = [int(c) for c in digits_str if c.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, d in enumerate(reversed(digits)):
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


@dataclass
class RedactionResult:
    redacted_text: str
    detected_entity_types: list[str] = field(default_factory=list)
    pii_detected: bool = False


def redact_pii(text: str) -> RedactionResult:
    """Scan `text` for financial/personal PII and replace with labelled placeholders."""
    spans: list[tuple[int, int, str, str]] = []

    def add_non_overlapping(start: int, end: int, label: str, entity: str) -> None:
        if any(not (end <= s or start >= e) for s, e, _, _ in spans):
            return
        spans.append((start, end, label, entity))

    for m in _EMAIL_RE.finditer(text):
        add_non_overlapping(m.start(), m.end(), "[EMAIL REDACTED]", "EMAIL")

    for m in _SSN_RE.finditer(text):
        add_non_overlapping(m.start(), m.end(), "[SSN REDACTED]", "SSN")

    for m in _CC_RAW_RE.finditer(text):
        if _passes_luhn(m.group()):
            add_non_overlapping(m.start(), m.end(), "[CREDIT CARD REDACTED]", "CREDIT_CARD")

    for m in _ACCOUNT_RE.finditer(text):
        add_non_overlapping(m.start(), m.end(), "[ACCOUNT REDACTED]", "BANK_ACCOUNT")

    for m in _PHONE_RE.finditer(text):
        digit_count = sum(c.isdigit() for c in m.group())
        if digit_count <= 12:
            add_non_overlapping(m.start(), m.end(), "[PHONE REDACTED]", "PHONE")

    if not spans:
        logger.info("PII scan complete — no financial PII detected.")
        return RedactionResult(redacted_text=text, pii_detected=False)

    spans.sort(key=lambda x: x[0], reverse=True)
    result = text
    detected: list[str] = []

    for start, end, label, entity in spans:
        result = result[:start] + label + result[end:]
        if entity not in detected:
            detected.append(entity)

    detected.reverse()
    logger.warning("PII redacted — %d item(s), types: %s", len(spans), ", ".join(detected))

    return RedactionResult(
        redacted_text=result,
        detected_entity_types=detected,
        pii_detected=True,
    )
