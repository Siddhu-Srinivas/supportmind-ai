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
_SECRET_TOKEN_RE = re.compile(
    r"\b(?:sk|pk|rk|api|tok|gsk|hs)_[A-Za-z0-9_-]{10,}\b|Bearer\s+[A-Za-z0-9._-]{10,}",
    re.IGNORECASE,
)
_INVOICE_TENANT_RE = re.compile(r"\b(?:acct|tenant|org|cust)_[A-Za-z0-9_-]+\b", re.IGNORECASE)


def redact_pii(text: str, extra_terms: list[str] | None = None) -> str:
    """Strip personally identifiable and tenant-identifying information from text.

    Args:
        text: Raw problem/fix/outcome summary.
        extra_terms: Optional customer names, company names, or emails to strip.

    Returns:
        Anonymized text safe to store in ``supportmind-global-solutions``.
    """
    if not text:
        return ""

    cleaned = text
    cleaned = _SECRET_TOKEN_RE.sub("[KEY_REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _UPI_RE.sub("[UPI_REDACTED]", cleaned)
    cleaned = _GSTIN_RE.sub("[GSTIN_REDACTED]", cleaned)
    cleaned = _PAN_RE.sub("[PAN_REDACTED]", cleaned)
    cleaned = _CARD_RE.sub("[CARD_REDACTED]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    cleaned = _INVOICE_TENANT_RE.sub("[TENANT_REDACTED]", cleaned)

    if extra_terms:
        # Sort longest first so "Priya Sharma" is replaced before "Priya".
        terms = sorted({t.strip() for t in extra_terms if t and len(t.strip()) >= 2}, key=len, reverse=True)
        for term in terms:
            pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
            cleaned = pattern.sub("[CUSTOMER_REDACTED]", cleaned)

    # Collapse redundant placeholders
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def contains_pii(text: str, extra_terms: list[str] | None = None) -> bool:
    """Check whether any obvious PII pattern remains in text."""
    if not text:
        return False
    for regex in (_EMAIL_RE, _CARD_RE, _PAN_RE, _GSTIN_RE, _SECRET_TOKEN_RE):
        if regex.search(text):
            return True
    if extra_terms:
        for term in extra_terms:
            if term and len(term.strip()) >= 2:
                if re.search(rf"(?<!\w){re.escape(term.strip())}(?!\w)", text, re.IGNORECASE):
                    return True
    return False
