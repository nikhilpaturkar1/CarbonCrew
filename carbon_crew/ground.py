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
_GERMAN_SHORT_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{2})")
_GERMAN_MONTH_DATE = re.compile(r"(\d{1,2})\.\s*([A-Za-zÄÖÜäöü]+)\.?\s+(\d{4})")
_MONTHS = {
    "januar": 1, "jan": 1, "februar": 2, "feb": 2, "märz": 3, "maerz": 3, "mär": 3, "mrz": 3,
    "april": 4, "apr": 4, "mai": 5, "juni": 6, "jun": 6, "juli": 7, "jul": 7, "august": 8,
    "aug": 8, "september": 9, "sep": 9, "sept": 9, "oktober": 10, "okt": 10, "november": 11,
    "nov": 11, "dezember": 12, "dez": 12,
}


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


def _style_of(token: str) -> str | None:
    """Infer the format from the number itself, only where that is unambiguous."""
    if "." in token and "," in token:
        return "de" if token.rfind(",") > token.rfind(".") else "en"
    if token.count(".") > 1:
        return "de"  # 2.187.820: dots can only be thousands separators
    if token.count(",") > 1:
        return "en"
    return None


def parse_number(raw: str, style: str | None) -> Decimal | None:
    """Parse one printed number. Ambiguous or malformed input returns None, never a guess."""
    token = raw.strip()
    if not _NUMBER.fullmatch(token):
        return None
    if token.isdigit():
        return Decimal(token)
    if style is None:
        style = _style_of(token)
    if style not in _GROUPED or not _GROUPED[style].fullmatch(token):
        return None
    if style == "de":
        return Decimal(token.replace(".", "").replace(",", "."))
    return Decimal(token.replace(",", ""))


def parse_date(raw: str) -> date | None:
    """Parse exactly one date: ISO, DD.MM.YYYY, DD.MM.YY (read as 20YY) or "8. März 2019"."""
    token = raw.strip()
    try:
        if match := _ISO_DATE.fullmatch(token):
            year, month, day = (int(part) for part in match.groups())
            return date(year, month, day)
        if match := _GERMAN_DATE.fullmatch(token):
            day, month, year = (int(part) for part in match.groups())
            return date(year, month, day)
        if match := _GERMAN_SHORT_DATE.fullmatch(token):
            day, month, year = (int(part) for part in match.groups())
            return date(2000 + year, month, day)
        if match := _GERMAN_MONTH_DATE.fullmatch(token):
            month = _MONTHS.get(match.group(2).casefold())
            if month is None:
                return None
            return date(int(match.group(3)), month, int(match.group(1)))
    except ValueError:
        return None
    return None


def is_grounded(raw: str, quote: str, text: str) -> bool:
    """The quote is in the document and the raw value appears whole inside the quote."""
    return bool(raw.strip()) and quote_in_text(quote, text) and quote_in_text(raw, quote)
