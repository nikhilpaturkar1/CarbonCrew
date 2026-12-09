"""Deterministic grounding: a value counts only if its quote is really in the document."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_GROUPED = {
    "de": re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"),
    "en": re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"),
}
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_GERMAN_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")


def normalize_space(text: str) -> str:
    return " ".join(text.split()).casefold()


def quote_in_text(quote: str, text: str) -> bool:
    """Whitespace- and case-insensitive match that cannot start or end inside a number or word."""
    needle = normalize_space(quote)
    if not needle:
        return False
    pattern = rf"(?<![\w.,]){re.escape(needle)}(?![\w]|[.,]\d)"
    return re.search(pattern, normalize_space(text)) is not None


def number_style(text: str) -> str | None:
    """Return 'de' or 'en' from two-digit decimals (money amounts), or None if unclear."""
    without_dates = _GERMAN_DATE.sub(" ", text)
    german = len(re.findall(r"\d,\d{2}(?![\d.,]\d|\d)", without_dates))
    english = len(re.findall(r"\d\.\d{2}(?![\d.,]\d|\d)", without_dates))
    if german == english:
        return None
    return "de" if german > english else "en"


def parse_number(raw: str, style: str | None) -> Decimal | None:
    """Parse one printed number. Ambiguous or malformed input returns None, never a guess."""
    token = raw.strip()
    if not _NUMBER.fullmatch(token):
        return None
    if token.isdigit():
        return Decimal(token)
    if style not in _GROUPED or not _GROUPED[style].fullmatch(token):
        return None
    if style == "de":
        return Decimal(token.replace(".", "").replace(",", "."))
    return Decimal(token.replace(",", ""))


def parse_date(raw: str) -> date | None:
    """Parse exactly one ISO or German (DD.MM.YYYY) date."""
    token = raw.strip()
    try:
        if match := _ISO_DATE.fullmatch(token):
            year, month, day = (int(part) for part in match.groups())
            return date(year, month, day)
        if match := _GERMAN_DATE.fullmatch(token):
            day, month, year = (int(part) for part in match.groups())
            return date(year, month, day)
    except ValueError:
        return None
    return None


def is_grounded(raw: str, quote: str, text: str) -> bool:
    """The quote is in the document and the raw value appears whole inside the quote."""
    return bool(raw.strip()) and quote_in_text(quote, text) and quote_in_text(raw, quote)
