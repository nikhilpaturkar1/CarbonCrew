"""Catch rate: inject one error at a time into a clean year of bills and see whether the checks notice.

Two kinds of error are injected:
- reader errors: the bill is right but the reader returns a wrong value, line or date;
- document errors: the bill itself is wrong (extra zero, wrong unit, wrong year, sent twice).

An error counts as caught when the bill goes to review or the investigator raises any finding
(the clean year raises none). Anything else is a silent error that would reach the footprint.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from carbon_crew.calc import calculate
from carbon_crew.extract import BillReading, Quoted, rule_reader, to_extraction
from carbon_crew.factors import load_factors
from carbon_crew.investigate import investigate
from carbon_crew.ocr import document_text
from carbon_crew.pipeline import FACTORS
from eval.inject import ValidatorCase, score_validator
from synth.org_year import generate_year

YEAR = (date(2025, 1, 1), date(2025, 12, 31))
CATEGORIES = ["electricity", "natural_gas"]


@dataclass(frozen=True)
class Doc:
    doc_id: str
    text: str
    reading: BillReading


def _line(text: str, label: str) -> str:
    return next(line.strip() for line in text.splitlines() if line.strip().startswith(label))


def _with(reading: BillReading, **changes) -> BillReading:
    return reading.model_copy(update=changes)


def _energy_line(doc: Doc) -> str:
    return _line(doc.text, "Stromverbrauch" if doc.reading.kind == "electricity" else "Gasverbrauch")


def _reprint(doc: Doc, old: str, new: str) -> Doc:
    """The bill itself says something else: change the text and read it again with the rules."""
    text = doc.text.replace(old, new)
    return Doc(doc.doc_id, text, rule_reader(text))


def _de(number: float, decimals: int = 0) -> str:
    rendered = f"{number:,.{decimals}f}"
    return rendered.replace(",", "\0").replace(".", ",").replace("\0", ".")


# ---- reader errors (bill unchanged) ----
def invented_value(doc: Doc) -> Doc:
    raw = doc.reading.energy_kwh.raw.replace(".", "")
    wrong = _de(int(raw) * 1.37)
    return Doc(doc.doc_id, doc.text, _with(doc.reading, energy_kwh=Quoted(raw=wrong, quote=doc.reading.energy_kwh.quote)))


def value_from_invoice_total(doc: Doc) -> Doc:
    line = _line(doc.text, "Rechnungsbetrag")
    raw = re.search(r"([\d.]+,\d{2})", line).group(1)
    return Doc(doc.doc_id, doc.text, _with(doc.reading, energy_kwh=Quoted(raw=raw, quote=line)))


def value_from_unit_price(doc: Doc) -> Doc:
    line = _line(doc.text, "Arbeitspreis")
    raw = re.search(r"(\d+,\d+)", line).group(1)
    return Doc(doc.doc_id, doc.text, _with(doc.reading, energy_kwh=Quoted(raw=raw, quote=line)))


def end_from_issue_date(doc: Doc) -> Doc:
    line = _line(doc.text, "Rechnungsdatum")
    raw = re.search(r"(\d{2}\.\d{2}\.\d{4})", line).group(1)
    return Doc(doc.doc_id, doc.text, _with(doc.reading, period_end=Quoted(raw=raw, quote=line)))


def swapped_dates(doc: Doc) -> Doc:
    return Doc(doc.doc_id, doc.text,
               _with(doc.reading, period_start=doc.reading.period_end, period_end=doc.reading.period_start))


# ---- document errors (the bill itself is wrong) ----
def printed_extra_zero(doc: Doc) -> Doc:
    line = _energy_line(doc)
    raw = doc.reading.energy_kwh.raw
    return _reprint(doc, line, line.replace(raw, _de(int(raw.replace(".", "")) * 10)))


def printed_in_mwh(doc: Doc) -> Doc:
    """The bill states MWh; a model reader copies the number and quotes the MWh line."""
    line = _energy_line(doc)
    raw = doc.reading.energy_kwh.raw
    mwh = _de(int(raw.replace(".", "")) / 1000, 3)
    new_line = line.replace(f"{raw} kWh", f"{mwh} MWh")
    reprinted = _reprint(doc, line, new_line)
    return Doc(doc.doc_id, reprinted.text,
               _with(doc.reading, energy_kwh=Quoted(raw=mwh, quote=new_line)))


def printed_three_year_period(doc: Doc) -> Doc:
    line = _line(doc.text, "Abrechnungsende")
    old = re.search(r"(\d{2}\.\d{2}\.)(\d{4})", line)
    return _reprint(doc, line, line.replace(old.group(0), f"{old.group(1)}{int(old.group(2)) + 3}"))


def printed_wrong_year(doc: Doc) -> Doc:
    text = doc.text
    for label in ("Abrechnungsbeginn", "Abrechnungsende"):
        line = _line(text, label)
        text = text.replace(line, line.replace(".2025", ".2024"))
    return Doc(doc.doc_id, text, rule_reader(text))


READER_ERRORS: dict[str, Callable[[Doc], Doc]] = {
    "invented value": invented_value,
    "value from the invoice total (EUR)": value_from_invoice_total,
    "value from the unit price": value_from_unit_price,
    "end date from the issue date": end_from_issue_date,
    "start and end swapped": swapped_dates,
}
DOCUMENT_ERRORS: dict[str, Callable[[Doc], Doc]] = {
    "extra zero printed": printed_extra_zero,
    "printed in MWh": printed_in_mwh,
    "period printed three years long": printed_three_year_period,
    "wrong year printed": printed_wrong_year,
    "same bill sent twice": lambda doc: doc,  # handled specially: the copy is added
}


def _entries(docs: list[Doc], factors) -> list[dict]:
    entries = []
    for doc in docs:
        extraction = to_extraction(doc.reading, doc.doc_id, doc.text, model="rules")
        result = calculate(extraction, factors)
        entries.append({
            "doc_id": doc.doc_id,
            "fields": [f.model_dump(mode="json") for f in extraction.fields],
            "review_reasons": list(result.review_reasons),
            "notes": list(result.notes),
            "emission": result.emission.model_dump(mode="json") if result.emission else None,
        })
    return entries


def _flagged(entries: list[dict]) -> bool:
    if any(e["review_reasons"] for e in entries):
        return True
    return bool(investigate(entries, *YEAR, expected=CATEGORIES).findings)


def clean_year(directory: Path, seed: int = 1) -> list[Doc]:
    generate_year(directory, seed=seed, scenario="clean")
    docs = []
    for pdf in sorted(directory.glob("*.pdf")):
        text, _ = document_text(pdf)
        docs.append(Doc(pdf.stem, text, rule_reader(text)))
    return docs


def measure(docs: list[Doc]) -> dict:
    factors = {f.factor_id: f for f in load_factors(FACTORS)}
    baseline = _flagged(_entries(docs, factors))
    cases: list[ValidatorCase] = [ValidatorCase(corrupted=False, flagged=baseline)]
    by_type: dict[str, list[bool]] = defaultdict(list)
    silent: dict[str, list[str]] = defaultdict(list)
    for kind, errors in (("reader", READER_ERRORS), ("document", DOCUMENT_ERRORS)):
        for name, corrupt in errors.items():
            for index, doc in enumerate(docs):
                if name == "same bill sent twice":
                    variant = [*docs, Doc(f"{doc.doc_id}_copy", doc.text, doc.reading)]
                else:
                    variant = [*docs[:index], corrupt(doc), *docs[index + 1:]]
                caught = _flagged(_entries(variant, factors))
                cases.append(ValidatorCase(corrupted=True, flagged=caught))
                by_type[f"{kind}: {name}"].append(caught)
                if not caught:
                    silent[f"{kind}: {name}"].append(doc.doc_id)
    overall = score_validator(cases)
    return {
        "clean_year_flagged": baseline,
        "overall_catch_rate": overall.catch_rate,
        "caught": overall.caught,
        "injected": overall.corruptions,
        "by_type": {k: {"caught": sum(v), "injected": len(v)} for k, v in by_type.items()},
        "silent": dict(silent),
    }


def render(result: dict) -> str:
    lines = ["| Injected error | Caught | Rate |", "|---|---:|---:|"]
    for name, row in result["by_type"].items():
        lines.append(f"| {name} | {row['caught']}/{row['injected']} | {row['caught'] / row['injected']:.0%} |")
    lines.append(f"| **All** | **{result['caught']}/{result['injected']}** | "
                 f"**{result['overall_catch_rate']:.0%}** |")
    lines.append("")
    lines.append(f"Clean year flagged (false alarm): {'yes' if result['clean_year_flagged'] else 'no'}")
    for name, ids in result["silent"].items():
        lines.append(f"- Silent, {name}: {', '.join(ids)}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--json", type=Path, help="also write the result as JSON")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = measure(clean_year(Path(tmp), seed=args.seed))
    print(render(result))
    if args.json:
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
