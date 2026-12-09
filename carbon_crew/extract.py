"""Electricity and gas bill extraction. Readers return printed strings; code parses them."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from carbon_crew.ground import is_grounded, number_style, parse_date, parse_number, quote_in_text
from carbon_crew.llm import LLMClient
from carbon_crew.prompting import format_untrusted_source
from carbon_crew.schemas import Extraction, Field, FieldStatus

PROMPT_VERSION = "bill-v3"


class Quoted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw: str  # the value exactly as printed, without unit
    quote: str  # the exact line of the document that contains it


class BillReading(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["electricity", "gas", "district_heat", "heating_oil", "other"]
    period_start: Quoted | None
    period_end: Quoted | None
    energy_kwh: Quoted | None
    gas_volume_m3: Quoted | None
    conversion_kwh_per_m3: Quoted | None
    zustandszahl: Quoted | None
    energy_basis: Literal["brennwert", "heizwert"] | None
    energy_basis_quote: str | None
    # Consumption lines for sub-periods, used when no single total is printed (code adds them).
    energy_kwh_parts: list[Quoted] = []
    # Meter readings the bill itself marks as estimated, calculated or extrapolated.
    estimated_readings: list[Quoted] = []
    # A line showing the meter was swapped during the period.
    meter_change: Quoted | None = None
    # Document facts the investigator uses to find duplicates and corrected bills.
    invoice_number: Quoted | None = None
    issue_date: Quoted | None = None
    corrects_invoice: Quoted | None = None  # the invoice number this bill replaces, if stated
    supplier: Quoted | None = None
    # The energy carrier as printed, e.g. "Nah-/Fernwärme aus KWK, fossiler Brennstoff".
    carrier: Quoted | None = None
    # A line stating the unit when the value's own line has none, e.g. a table header "[kWh]".
    unit_quote: str | None = None


class BillDocument(BaseModel):
    """One file can hold several bills, e.g. electricity and gas: one section per energy type."""

    model_config = ConfigDict(extra="forbid")

    sections: list[BillReading]


Reader = Callable[[str], BillReading | BillDocument]


def sections_of(result: BillReading | BillDocument) -> list[BillReading]:
    return list(result.sections) if isinstance(result, BillDocument) else [result]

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
# A quantity only counts if its unit follows it on the quoted line, so a euro amount, a price per
# kWh or a value printed in MWh cannot pass as kWh.
_UNIT_AFTER = {"kWh": r"kwh(?!\s*/)", "m3": r"m(?:3|³)\b", "kWh/m3": r"kwh\s*/\s*m"}


def _unit_in_header(unit: str | None, header: str | None, text: str) -> bool:
    """The unit may come from a header line, if that line is really in the document."""
    pattern = _UNIT_AFTER.get(unit or "")
    if pattern is None or not header:
        return False
    return quote_in_text(header, text) and re.search(pattern, header, re.IGNORECASE) is not None


def _unit_follows(raw: str, quote: str, unit: str | None) -> bool:
    pattern = _UNIT_AFTER.get(unit or "")
    if pattern is None:
        return True
    number = re.escape(" ".join(_bare(raw).split()))
    return re.search(rf"{number}\s*{pattern}", " ".join(quote.split()), re.IGNORECASE) is not None


def _bare(raw: str) -> str:
    return _SUFFIX.sub("", raw.strip())


def to_extraction(reading: BillReading, doc_id: str, text: str, *, model: str) -> Extraction:
    """Parse and ground a reading. Anything unverifiable is marked ungrounded."""
    fields: list[Field] = []
    style = number_style(text)
    category = {
        "electricity": "electricity",
        "gas": "natural_gas",
        "district_heat": "district_heat",
        "heating_oil": "heating_oil",
    }.get(reading.kind)
    periods = {}

    def add(name: str, quoted: Quoted, value: object, unit: str | None) -> None:
        grounded = value is not None and is_grounded(quoted.raw, quoted.quote, text)
        grounded = grounded and (_unit_follows(quoted.raw, quoted.quote, unit)
                                 or _unit_in_header(unit, reading.unit_quote, text))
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

        base = "consumption_kwh" if reading.kind == "electricity" else "energy_kwh"
        seen_quotes: set[str] = set()
        for index, quoted in enumerate(reading.energy_kwh_parts, 1):
            number = parse_number(_bare(quoted.raw), style)
            # The same line listed twice would be counted twice: only the first one counts.
            key = " ".join(quoted.quote.split()).casefold()
            add(f"{base}_part_{index}", quoted, None if number is None or key in seen_quotes
                else float(number), "kWh")
            seen_quotes.add(key)

        for index, quoted in enumerate(reading.estimated_readings, 1):
            add(f"estimated_reading_{index}", quoted, True, None)
        if reading.meter_change is not None:
            add("meter_change", reading.meter_change, True, None)

        for name in ("invoice_number", "corrects_invoice", "supplier", "carrier"):
            quoted = getattr(reading, name)
            if quoted is not None and quoted.raw.strip():
                add(name, quoted, quoted.raw.strip(), None)
        if reading.issue_date is not None:
            parsed = parse_date(_bare(reading.issue_date.raw))
            add("issue_date", reading.issue_date, parsed.isoformat() if parsed else None, "date")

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
_TEXT_RULES = {
    "invoice_number": r"(?:Rechnungsnummer|Invoice number)\s*:\s*([A-Za-z0-9][A-Za-z0-9/-]*)",
    "issue_date": rf"(?:Rechnungsdatum|Invoice date)\s*:\s*{_DATE}",
    "corrects_invoice": r"(?:Ersetzt Rechnung|Replaces invoice)\s*:?\s*([A-Za-z0-9][A-Za-z0-9/-]*)",
    "supplier": r"(?:Lieferant|Supplier)\s*:\s*(.+?)\s*$",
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

    extra: dict[str, Quoted | None] = {name: None for name in _TEXT_RULES}
    for name, pattern in _TEXT_RULES.items():
        for line in lines:
            if match := re.search(pattern, line, re.IGNORECASE):
                extra[name] = Quoted(raw=match.group(1), quote=line)
                break

    basis = basis_quote = None
    for line in lines:
        if kind == "gas" and (match := re.search(r"brennwert|heizwert", line, re.IGNORECASE)):
            basis, basis_quote = match.group(0).casefold(), line
            break
    return BillReading(
        kind=kind, energy_basis=basis, energy_basis_quote=basis_quote, **values, **extra
    )


_INSTRUCTIONS = """Read one utility bill (German or English) and report what is printed.

Return one section per energy type. A file that bills both electricity and gas gets two
sections. In each section set `kind`:
- "electricity" for an electricity bill (Stromrechnung, Stromverbrauch),
- "gas" for a natural gas bill (Gasrechnung, Gasverbrauch, Gasvolumen),
- "district_heat" for district or local heating (Fernwärme, Nahwärme, Fernheizwasser),
- "heating_oil" for heating oil (Heizöl),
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

If the bill prints no single total but lists consumption per sub-period, put each sub-period
consumption line in `energy_kwh_parts` and leave `energy_kwh` null. Never list a subtotal
together with the lines it adds up.
In `estimated_readings`, list each meter-reading line the bill itself marks as estimated,
calculated or extrapolated (for example "geschätzt", "rechnerisch ermittelt", "Errechnet",
"Hochrechnung", "Ersatzwert"), with `raw` being the marker as printed on that line. Use the
bill's own legend to decide; if there is no legend, list nothing.
`meter_change` is a line showing the meter was swapped (e.g. "Wechsel", "Gerätewechsel"),
with `raw` being the marker on that line.
Also give, when printed: `invoice_number`, `issue_date`, `supplier` (the company that issued
the bill), and `corrects_invoice` (the invoice number a corrected bill says it replaces).
"""


def llm_reader(client: LLMClient) -> Reader:
    def read(text: str) -> BillDocument:
        prompt = f"{_INSTRUCTIONS}\n{format_untrusted_source(text)}"
        return client.generate(prompt, BillDocument, prompt_version=PROMPT_VERSION)

    return read


def text_key(text: str) -> str:
    """Stable key for a document text, used to match saved readings to documents."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_readings(path: Path) -> tuple[str, dict[str, BillDocument]]:
    """Load saved readings.

    Format: {"reader": name, "documents": {text_key: {"doc": ..., "sections": [...]}}}; a single
    "reading" instead of "sections" is also accepted.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    readings = {}
    for key, entry in data["documents"].items():
        sections = entry["sections"] if "sections" in entry else [entry["reading"]]
        readings[key] = BillDocument(sections=[BillReading.model_validate(s) for s in sections])
    return data["reader"], readings


def replay_reader(readings: dict[str, BillDocument]) -> Reader:
    """Return saved readings, for example from a model run elsewhere. Unknown texts fail loudly."""

    def read(text: str) -> BillDocument:
        key = text_key(text)
        if key not in readings:
            raise KeyError("no saved reading for this document text")
        return readings[key]

    return read
