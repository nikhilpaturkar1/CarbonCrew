"""Electricity and gas bill extraction. Readers return printed strings; code parses them."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict

from carbon_crew.ground import is_grounded, number_style, parse_date, parse_number
from carbon_crew.llm import LLMClient
from carbon_crew.prompting import format_untrusted_source
from carbon_crew.schemas import Extraction, Field, FieldStatus

PROMPT_VERSION = "bill-v2"


class Quoted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw: str  # the value exactly as printed, without unit
    quote: str  # the exact line of the document that contains it


class BillReading(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["electricity", "gas", "other"]
    period_start: Quoted | None
    period_end: Quoted | None
    energy_kwh: Quoted | None
    gas_volume_m3: Quoted | None
    conversion_kwh_per_m3: Quoted | None
    zustandszahl: Quoted | None
    energy_basis: Literal["brennwert", "heizwert"] | None
    energy_basis_quote: str | None


Reader = Callable[[str], BillReading]

# name on BillReading -> (unit, field name when electricity, field name when gas)
_NUMERIC = {
    "energy_kwh": ("kWh", "consumption_kwh", "energy_kwh"),
    "gas_volume_m3": ("m3", None, "gas_volume_m3"),
    "conversion_kwh_per_m3": ("kWh/m3", None, "conversion_kwh_per_m3"),
    "zustandszahl": (None, None, "zustandszahl"),
}


# Words a unit suffix may consist of; models often copy them into `raw` despite instructions.
_SUFFIX = re.compile(r"\s*(?:kWh/m(?:3|³)|kWh|m3|m³|date)$", re.IGNORECASE)
# A value for these fields only counts if its quoted line names the field.
_REQUIRED_LABEL = {"zustandszahl": r"zustandszahl|z-zahl"}


def _bare(raw: str) -> str:
    return _SUFFIX.sub("", raw.strip())


def to_extraction(reading: BillReading, doc_id: str, text: str, *, model: str) -> Extraction:
    """Parse and ground a reading. Anything unverifiable is marked ungrounded."""
    fields: list[Field] = []
    style = number_style(text)
    category = {"electricity": "electricity", "gas": "natural_gas"}.get(reading.kind)
    periods = {}

    def add(name: str, quoted: Quoted, value: object, unit: str | None) -> None:
        grounded = value is not None and is_grounded(quoted.raw, quoted.quote, text)
        label = _REQUIRED_LABEL.get(name)
        if label and not re.search(label, quoted.quote, re.IGNORECASE):
            grounded = False
        fields.append(
            Field(
                name=name,
                value=quoted.raw if value is None else value,
                unit=unit,
                source_quote=quoted.quote,
                source_location="document text",
                status=FieldStatus.OK if grounded else FieldStatus.UNGROUNDED,
                category=category,
            )
        )

    if category is not None:
        for name in ("period_start", "period_end"):
            quoted = getattr(reading, name)
            if quoted is None or quoted.raw.strip().casefold() in ("", "null"):
                continue
            parsed = parse_date(_bare(quoted.raw))
            add(name, quoted, parsed.isoformat() if parsed else None, "date")
            if parsed and fields[-1].status == FieldStatus.OK:
                periods[name] = parsed

        for attribute, (unit, electricity_name, gas_name) in _NUMERIC.items():
            quoted = getattr(reading, attribute)
            name = electricity_name if reading.kind == "electricity" else gas_name
            if quoted is None or name is None or quoted.raw.strip().casefold() in ("", "null"):
                continue
            number = parse_number(_bare(quoted.raw), style)
            add(name, quoted, None if number is None else float(number), unit)

        if reading.energy_basis and reading.energy_basis_quote:
            quote = reading.energy_basis_quote
            quoted = Quoted(raw=quote, quote=quote)
            # The quoted line must contain the very word the reader claims.
            stated = reading.energy_basis if reading.energy_basis in quote.casefold() else None
            add("energy_basis", quoted, stated, None)

    start, end = periods.get("period_start"), periods.get("period_end")
    if start and end and end < start:
        start = end = None
    return Extraction(
        doc_id=doc_id,
        fields=fields,
        period_start=start,
        period_end=end,
        model=model,
        prompt_version=PROMPT_VERSION,
    )


_DATE = r"(\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4})"
_NUM = r"(\d+(?:[.,]\d+)*)"
_RULES = {
    "period_start": rf"(?:Billing period start|Abrechnungsbeginn)\s*:\s*{_DATE}",
    "period_end": rf"(?:Billing period end|Abrechnungsende)\s*:\s*{_DATE}",
    "energy_kwh": (
        r"(?:Electricity consumption|Stromverbrauch|Gas consumption|Gasverbrauch|"
        rf"Billed energy|Abgerechnete Energie)\s*:\s*{_NUM}\s*kWh"
    ),
    "gas_volume_m3": rf"(?:Gas volume|Gasvolumen)\s*:\s*{_NUM}\s*m(?:3|³)",
    "conversion_kwh_per_m3": (
        rf"(?:Conversion value|Brennwert-Umrechnung|Brennwert)\s*:\s*{_NUM}\s*kWh/m(?:3|³)"
    ),
    "zustandszahl": rf"(?:Zustandszahl)\s*:\s*{_NUM}",
}


def rule_reader(text: str) -> BillReading:
    """Label-matching baseline. Tuned to the synthetic templates; not evidence about real bills."""
    values: dict[str, Quoted | None] = {name: None for name in _RULES}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for name, pattern in _RULES.items():
        for line in lines:
            if match := re.search(pattern, line, re.IGNORECASE):
                values[name] = Quoted(raw=match.group(1), quote=line)
                break

    lowered = text.casefold()
    if re.search(r"gas (?:volume|consumption|bill)|gasvolumen|gasverbrauch|gasrechnung", lowered):
        kind = "gas"
    elif re.search(r"electricity|stromverbrauch|stromrechnung", lowered):
        kind = "electricity"
    else:
        kind = "other"

    basis = basis_quote = None
    for line in lines:
        if kind == "gas" and (match := re.search(r"brennwert|heizwert", line, re.IGNORECASE)):
            basis, basis_quote = match.group(0).casefold(), line
            break
    return BillReading(kind=kind, energy_basis=basis, energy_basis_quote=basis_quote, **values)


_INSTRUCTIONS = """Read one utility bill (German or English) and report what is printed.

First set `kind`:
- "electricity" for an electricity bill (Stromrechnung, Stromverbrauch),
- "gas" for a natural gas bill (Gasrechnung, Gasverbrauch, Gasvolumen),
- "other" only if it is neither.

For each value give `raw` and `quote`.
`raw` is only the digits with their separators, or only the date: no unit, no words.
Example: for the line "Verbrauch: 4.321 kWh", raw is "4.321" and quote is the whole line.
`quote` is the exact line of the bill containing the value.

Use null (not the text "null") whenever the bill does not state a value. Most bills have no
Zustandszahl; never fill it from another line. `energy_kwh` is the billed energy or consumption
in kWh, not a meter reading. Do not convert units, calculate, or reformat anything.
`energy_basis` is set only if the bill itself says Brennwert or Heizwert, with that line in
`energy_basis_quote`.
"""


def llm_reader(client: LLMClient) -> Reader:
    def read(text: str) -> BillReading:
        prompt = f"{_INSTRUCTIONS}\n{format_untrusted_source(text)}"
        return client.generate(prompt, BillReading, prompt_version=PROMPT_VERSION)

    return read
