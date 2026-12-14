"""Context-aware banking PII redaction.

The redactor deliberately prefers false negatives over corrupting ordinary
language. Every replacement uses a stable token so repeated values remain
correlated inside one model request without exposing the original value.
"""

import hashlib
import ipaddress
import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

PATTERNS = {
    "EMAIL": re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I),
    "SSN": re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}[- ]\d{2}[- ](?!0000)\d{4}(?!\d)"),
    "EIN": re.compile(r"(?<!\d)\d{2}-\d{7}(?!\d)"),
    "PHONE": re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-])\d{3}[\s.-]\d{4}(?!\d)"),
    "IBAN": re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b", re.I),
    "SWIFT_BIC": re.compile(r"\b[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?\b", re.I),
    "SORT_CODE": re.compile(r"(?<!\d)\d{2}[- ]\d{2}[- ]\d{2}(?!\d)"),
    "IP_ADDRESS": re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])"),
    "JWT": re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
    "API_KEY": re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b"),
    "CRYPTO_WALLET": re.compile(r"\b0x[a-fA-F0-9]{40}\b"),
    "DOB": re.compile(r"\b(?:DOB|date of birth|born)\s*[:\-]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", re.I),
    "ZIP_CODE": re.compile(r"(?<!\d)\d{5}(?:-\d{4})?(?!\d)"),
}
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
ACCOUNT_RE = re.compile(
    r"\b(?:account|accoun|acct)\s*(?:number|no\.?|#|:)\s*#?:?\s*[A-Z0-9][A-Z0-9-]{5,24}\b", re.I
)
ROUTING_RE = re.compile(r"\b(?:routing|aba)\s*(?:number|no\.?|#|:)\s*\d{9}\b", re.I)
SECRET_RE = re.compile(r"\b(?:pin|otp|passcode|password)\s*(?:is|:|=)\s*\S+", re.I)
MOBILE_CONTEXT_RE = re.compile(
    r"\b(?:mobile|phone|telephone|cell)\s*(?:number|no\.?|#|:)?\s*(?:is|:|=)?\s*[:#-]?\s*[+]?\d[\d -]{6,14}\b", re.I
)
SSN_CONTEXT_RE = re.compile(
    r"\bssn\s*(?:is|:|#|-)?\s*\d[\d -]{8,12}\b", re.I
)


def _luhn(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = sum(
        (digit * 2 - 9 if digit * 2 > 9 else digit * 2) if index % 2 else digit
        for index, digit in enumerate(reversed(digits))
    )
    return total % 10 == 0


def _valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


@dataclass
class RedactionResult:
    redacted_text: str
    detected_entity_types: list[str] = field(default_factory=list)
    pii_detected: bool = False
    credential_exposure: bool = False
    token_map: dict[str, str] = field(default_factory=dict, repr=False)


def redact_pii(text: str) -> RedactionResult:
    candidates: list[tuple[int, int, str, str]] = []

    def add(match, entity: str, replacement: str | None = None):
        if any(not (match.end() <= start or match.start() >= end)
               for start, end, _, _ in candidates):
            return
        original = match.group()
        if entity == "CARD" and not _luhn(original):
            return
        if entity == "IP_ADDRESS" and not _valid_ip(original):
            return
        candidates.append((match.start(), match.end(), entity, replacement or original))

    # Context-rich patterns get first claim on overlapping spans. This is
    # important because generic ZIP/card shapes can otherwise consume pieces
    # of a contextual mobile number or SSN before we reach the safer match.
    for match in PATTERNS["DOB"].finditer(text):
        add(match, "DOB")
    for match in MOBILE_CONTEXT_RE.finditer(text):
        add(match, "PHONE")
    for match in SSN_CONTEXT_RE.finditer(text):
        add(match, "SSN")
    for match in ACCOUNT_RE.finditer(text):
        add(match, "BANK_ACCOUNT")
    for entity, pattern in PATTERNS.items():
        if entity == "DOB":
            continue
        for match in pattern.finditer(text):
            add(match, entity)
    for match in CARD_RE.finditer(text):
        add(match, "CARD")
    for match in ROUTING_RE.finditer(text):
        add(match, "ROUTING_NUMBER")
    for match in SECRET_RE.finditer(text):
        add(match, "CREDENTIAL")

    # ZIP, SWIFT and sort-code shapes are noisy; only retain them in a
    # relevant context. A date such as DOB: 12-34-56 must not become a
    # banking sort code merely because it has the same digit grouping.
    candidates = [
        item for item in candidates
        if item[2] not in {"ZIP_CODE", "SWIFT_BIC"}
        or re.search(r"(?i)(zip|postal|swift|bic)", text[max(0, item[0] - 25):item[1] + 25])
    ]
    candidates = [
        item for item in candidates
        if item[2] != "SORT_CODE"
        or (
            re.search(r"(?i)(sort\s*code|bank\s*code)", text[max(0, item[0] - 35):item[1] + 35])
            and not re.search(r"(?i)(dob|date\s+of\s+birth|born)", text[max(0, item[0] - 35):item[1] + 35])
        )
    ]

    counts: dict[str, int] = {}
    token_map: dict[str, str] = {}
    replacements: list[tuple[int, int, str, str]] = []
    for start, end, entity, original in candidates:
        digest = hashlib.sha256(original.encode()).hexdigest()[:8]
        key = f"{entity}:{digest}"
        if key not in token_map:
            counts[entity] = counts.get(entity, 0) + 1
            token_map[key] = f"[{entity}_{counts[entity]}]"
        replacements.append((start, end, entity, token_map[key]))

    result = text
    for start, end, entity, token in sorted(replacements, reverse=True):
        result = result[:start] + token + result[end:]
    detected = list(dict.fromkeys(entity for _, _, entity, _ in replacements))
    credential = "CREDENTIAL" in detected or "API_KEY" in detected or "JWT" in detected
    if detected:
        logger.warning("PII redacted; types=%s; count=%d", ",".join(detected), len(replacements))
    return RedactionResult(result, detected, bool(detected), credential, token_map)


# Existing imports remain valid during the migration.
_passes_luhn = _luhn
