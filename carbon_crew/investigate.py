"""Investigator: cross-check a set of bills for gaps, duplicates, corrections and implausible amounts.

Every finding comes from code, not from a model. A model may later write the request for a gap
(see carbon_crew.requests), but it never decides what is missing.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from carbon_crew.evidence import EvidenceGrade, Item, _ranges, grade, items_from_results

ENERGY_CATEGORIES = ("electricity", "natural_gas")
IMPLAUSIBLE_RATIO = 5  # daily use this many times above or below the median is flagged
MAX_PERIOD_DAYS = 400  # bills normally cover at most a year; longer periods are checked
MIN_DOCS_FOR_MEDIAN = 3


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: Literal[
        "missing_period", "missing_category", "duplicate", "corrected_bill",
        "conflicting_versions", "overlap", "implausible_amount", "unreadable_document", "long_period",
        "correction_without_original",
    ]
    category: str
    action: Literal["request", "review", "info"]
    start: date | None = None
    end: date | None = None
    documents: list[str] = []
    holder: str | None = None  # who probably has the missing document
    detail: str


class Investigation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: tuple[date, date]
    findings: list[Finding]
    documents_used: list[str]
    documents_set_aside: list[str]
    grade_after_cleaning: EvidenceGrade | None


@dataclass
class _Doc:
    entry: dict
    doc_id: str
    category: str
    start: date | None
    end: date | None
    kwh: float | None
    invoice: str | None
    corrects: str | None
    supplier: str | None
    readable: bool


def _value(fields: dict, name: str):
    field = fields.get(name)
    return field["value"] if field is not None and field["status"] == "ok" else None


def _doc(entry: dict) -> _Doc:
    fields = {f["name"]: f for f in entry["fields"]}
    emission = entry.get("emission")
    category = (emission["activity"]["category"] if emission else
                next((f["category"] for f in entry["fields"] if f.get("category")), "unknown"))
    start = end = kwh = None
    if emission:
        period = emission["activity"]["period"]
        start, end = date.fromisoformat(period["start"]), date.fromisoformat(period["end"])
        if emission["activity"]["unit"] == "kWh":
            kwh = emission["activity"]["quantity"]
    return _Doc(entry, entry["doc_id"], category, start, end, kwh, _value(fields, "invoice_number"),
                _value(fields, "corrects_invoice"), _value(fields, "supplier"), emission is not None)


def _days(doc: _Doc) -> set[int]:
    return set(range(doc.start.toordinal(), doc.end.toordinal() + 1))


def _german(day: date) -> str:
    return day.strftime("%d.%m.%Y")


def investigate(
    entries: list[dict], start: date, end: date, expected: list[str] | None = None
) -> Investigation:
    """Check pipeline results (results.json "documents") for one organisation and period."""
    findings: list[Finding] = []

    def add(**kwargs) -> None:
        findings.append(Finding(id=f"F{len(findings) + 1:02d}", **kwargs))

    docs = [_doc(entry) for entry in entries]
    for doc in docs:
        if not doc.readable:
            add(type="unreadable_document", category=doc.category, action="review",
                documents=[doc.doc_id],
                detail="no emission could be calculated: " + "; ".join(doc.entry["review_reasons"]))

    categories = sorted(set(expected or []) | {d.category for d in docs if d.readable})
    set_aside: set[str] = set()
    implausible: set[str] = set()
    for category in categories:
        current = sorted((d for d in docs if d.readable and d.category == category),
                         key=lambda d: (d.start, d.doc_id))
        suppliers = Counter(d.supplier for d in current if d.supplier)
        holder = suppliers.most_common(1)[0][0] if suppliers else "the energy supplier"

        if not current:
            add(type="missing_category", category=category, action="request", start=start,
                end=end, holder=holder,
                detail=f"no {category.replace('_', ' ')} bill was provided for the period")
            continue

        # Corrected bills replace the bill they name.
        for doc in [d for d in current if d.corrects]:
            originals = [o for o in current if o.invoice == doc.corrects and o is not doc]
            if originals:
                for original in originals:
                    set_aside.add(original.doc_id)
                add(type="corrected_bill", category=category, action="info",
                    documents=[*(o.doc_id for o in originals), doc.doc_id],
                    detail=f"{doc.doc_id} replaces invoice {doc.corrects}; the original is set aside")
            else:
                add(type="correction_without_original", category=category, action="info",
                    documents=[doc.doc_id],
                    detail=f"says it replaces invoice {doc.corrects}, which was not provided")
        current = [d for d in current if d.doc_id not in set_aside]

        # Exact duplicates: same period, amount and invoice number.
        groups: dict[tuple, list[_Doc]] = {}
        for doc in current:
            groups.setdefault((doc.start, doc.end, doc.kwh, doc.invoice), []).append(doc)
        for group in groups.values():
            if len(group) > 1:
                for extra in group[1:]:
                    set_aside.add(extra.doc_id)
                add(type="duplicate", category=category, action="info",
                    documents=[d.doc_id for d in group],
                    detail="identical bills; counted once")
        current = [d for d in current if d.doc_id not in set_aside]

        # Same invoice number with different content and no correction note.
        by_invoice: dict[str, list[_Doc]] = {}
        for doc in current:
            if doc.invoice:
                by_invoice.setdefault(doc.invoice, []).append(doc)
        for invoice, group in by_invoice.items():
            if len(group) > 1:
                add(type="conflicting_versions", category=category, action="review",
                    documents=[d.doc_id for d in group],
                    detail=f"invoice {invoice} appears with different content and no correction note")

        # Overlapping periods that are not duplicates.
        for index, doc in enumerate(current):
            for other in current[index + 1:]:
                if _days(doc) & _days(other):
                    add(type="overlap", category=category, action="review",
                        documents=[doc.doc_id, other.doc_id],
                        detail="billing periods overlap; check for double counting")

        for doc in current:
            days = len(_days(doc))
            if days > MAX_PERIOD_DAYS:
                add(type="long_period", category=category, action="review", documents=[doc.doc_id],
                    detail=f"the billing period is {days} days long; check the dates")

        # Daily use far from the median suggests a wrong unit or a missing digit.
        rates = {d.doc_id: d.kwh / len(_days(d)) for d in current if d.kwh is not None}
        if len(rates) >= MIN_DOCS_FOR_MEDIAN:
            median = statistics.median(rates.values())
            for doc_id, rate in rates.items():
                ratio = rate / median if median else 0
                if ratio >= IMPLAUSIBLE_RATIO or (0 < ratio <= 1 / IMPLAUSIBLE_RATIO):
                    implausible.add(doc_id)
                    add(type="implausible_amount", category=category, action="review",
                        documents=[doc_id],
                        detail=f"daily use is about {ratio:.3g} times the median of this category; "
                               "check the unit or a missing digit")

        # Gaps in the reporting period.
        period_days = set(range(start.toordinal(), end.toordinal() + 1))
        covered = set().union(*(_days(d) for d in current)) if current else set()
        for gap_start, gap_end in _ranges(period_days - covered):
            add(type="missing_period", category=category, action="request", start=gap_start,
                end=gap_end, holder=holder,
                detail=f"no bill covers {_german(gap_start)} to {_german(gap_end)}")

    used_entries = [d.entry for d in docs if d.readable and d.doc_id not in set_aside]
    items: list[Item] = []
    for item in items_from_results(used_entries):
        if item.doc_id in implausible:
            item = Item(item.doc_id, item.category, item.start, item.end, documented=False)
        items.append(item)
    graded = grade(items, start, end, expected=categories) if categories else None
    return Investigation(
        period=(start, end),
        findings=findings,
        documents_used=[e["doc_id"] for e in used_entries],
        documents_set_aside=sorted(set_aside),
        grade_after_cleaning=graded,
    )


def _key(item: dict) -> tuple:
    if item["type"] in ("missing_period", "missing_category"):
        return item["type"], item["category"], str(item.get("start")), str(item.get("end"))
    return item["type"], item["category"], tuple(sorted(item.get("documents", [])))


def score(investigation: Investigation, expected: list[dict]) -> dict:
    """Compare findings with an answer key. Info-only findings count as found findings too."""
    found = {_key(f.model_dump(mode="json")) for f in investigation.findings}
    wanted = {_key(item) for item in expected}
    hits = found & wanted
    return {
        "expected": len(wanted),
        "found": len(found),
        "matched": len(hits),
        "missed": sorted(map(str, wanted - found)),
        "unexpected": sorted(map(str, found - wanted)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, help="results.json from carbon_crew.pipeline")
    parser.add_argument("--period", nargs=2, type=date.fromisoformat, required=True,
                        metavar=("START", "END"))
    parser.add_argument("--expect", nargs="+", default=list(ENERGY_CATEGORIES))
    parser.add_argument("--answers", type=Path, help="expected_findings.json to score against")
    parser.add_argument("--out", type=Path, help="write the investigation as JSON")
    args = parser.parse_args()

    entries = json.loads(args.results.read_text("utf-8"))["documents"]
    result = investigate(entries, *args.period, expected=args.expect)
    for finding in result.findings:
        when = f" {finding.start}..{finding.end}" if finding.start else ""
        docs = f" {finding.documents}" if finding.documents else ""
        print(f"{finding.id} [{finding.action}] {finding.type} {finding.category}{when}{docs}")
    if result.grade_after_cleaning:
        print(result.grade_after_cleaning.statement)
    if args.answers:
        answers = json.loads(args.answers.read_text("utf-8"))["expected_findings"]
        print(json.dumps(score(result, answers), indent=2))
    if args.out:
        args.out.write_text(result.model_dump_json(indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
