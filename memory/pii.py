"""PII detection and redaction before retaining memories in the shared global bank."""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4,5}(?!\d)"
)
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_UPI_RE = re.compile(r"\b[a-zA-Z0-9._-]{2,}@[a-zA-Z]{3,}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
_BEARER_TOKEN_RE = re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._+/=-]{8,}\b", re.IGNORECASE)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_API_KEY_RE = re.compile(
    r"\b(?:(?:sk|pk|rk|api|tok|gsk|hs|ghp)_[A-Za-z0-9_-]{10,}|xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16})\b",
    re.IGNORECASE,
)
_TENANT_ACCOUNT_RE = re.compile(
    r"\b(?:acct|account|tenant|org|cust|customer|client|workspace)[_-][A-Za-z0-9-]+\b",
    re.IGNORECASE,
)

# Single source of truth shared by redact_pii() and contains_pii().
# Order matters: emails precede UPI IDs; cards precede phone numbers;
# auth headers/JWTs/API keys precede generic identifier patterns.
_PII_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (_BEARER_TOKEN_RE, "[TOKEN_REDACTED]"),
    (_JWT_RE, "[TOKEN_REDACTED]"),
    (_API_KEY_RE, "[KEY_REDACTED]"),
    (_EMAIL_RE, "[EMAIL_REDACTED]"),
    (_UPI_RE, "[UPI_REDACTED]"),
    (_GSTIN_RE, "[GSTIN_REDACTED]"),
    (_PAN_RE, "[PAN_REDACTED]"),
    (_CARD_RE, "[CARD_REDACTED]"),
    (_PHONE_RE, "[PHONE_REDACTED]"),
    (_TENANT_ACCOUNT_RE, "[REDACTED:TENANT]"),
)


def _normalize_extra_terms(extra_terms: list[str] | None) -> list[str]:
    if not extra_terms:
        return []
    # Sort longest first so "Priya Sharma" is replaced before "Priya".
    return sorted({t.strip() for t in extra_terms if t and len(t.strip()) >= 2}, key=len, reverse=True)


def redact_pii(text: str, extra_terms: list[str] | None = None) -> str:
    """Strip personally identifiable and tenant-identifying information from text.

    Args:
        text: Raw problem/fix/outcome summary.
        extra_terms: Optional customer names, company names, IDs, or emails to strip.

    Returns:
        Anonymized text safe to store in ``supportmind-global-solutions``.
    """
    if not text:
        return ""

    cleaned = text
    for regex, placeholder in _PII_RULES:
        cleaned = regex.sub(placeholder, cleaned)

    for term in _normalize_extra_terms(extra_terms):
        pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
        cleaned = pattern.sub("[REDACTED:CUSTOMER]", cleaned)

    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def contains_pii(text: str, extra_terms: list[str] | None = None) -> bool:
    """Check whether any sensitive PII/secret/identifier pattern remains in text."""
    if not text:
        return False
    for regex, _ in _PII_RULES:
        if regex.search(text):
            return True
    for term in _normalize_extra_terms(extra_terms):
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE):
            return True
    return False
