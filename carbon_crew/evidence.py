"""Evidence grade: how much of a footprint is backed by checked documents. Pure code, no AI.

The grade is a data-quality label, not an audit, a certification, or a statement that the
numbers are correct. It can only be lowered by problems, never raised by a model's say-so.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from carbon_crew.calc import Result
from carbon_crew.schemas import Extraction, FieldStatus

# Design choices of this project, not an external standard.
FULL = 1.0
PARTIAL = 0.75
RANK = {"A": 0, "B": 1, "C": 2}  # higher is worse


@dataclass(frozen=True)
class Item:
    """One document's contribution. `documented` means every value passed the source checks."""

    doc_id: str
    category: str
    start: date | None
    end: date | None
    documented: bool
    assumption: bool = False
    estimated: bool = False  # part of the period rests on a reading the bill marks as estimated


class DateRange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: date
    end: date


class CategoryEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    grade: str
    coverage: float
    gaps: list[DateRange]
    overlaps: list[DateRange]
    documents_used: int
    documents_needing_review: int
    assumptions: int
    estimated_readings: int
    notes: list[str]


class EvidenceGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overall: str
    period: DateRange
    categories: list[CategoryEvidence]
    statement: str


def item_from(extraction: Extraction, result: Result) -> Item:
    """Build an item from one pipeline run. A document without an emission is not documented."""
    category = next((f.category for f in extraction.fields if f.category), None) or "unknown"
    emission = result.emission
    if emission is None:
        return Item(extraction.doc_id, category, extraction.period_start, extraction.period_end,
                    documented=False)
    return Item(
        extraction.doc_id,
        emission.activity.category,
        emission.activity.period.start,
        emission.activity.period.end,
        documented=all(f.status == FieldStatus.OK for f in extraction.fields),
        assumption=emission.low != emission.high or _factor_year_assumed(result.notes),
        estimated=any(f.name.startswith("estimated_reading_") for f in extraction.fields),
    )


def _factor_year_assumed(notes: Iterable[str]) -> bool:
    return any(note.startswith(("emission factor is for", "secondary source")) for note in notes)


def _ranges(days: Iterable[int]) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    run: list[int] = []
    for day in sorted(days):
        if run and day != run[-1] + 1:
            out.append((date.fromordinal(run[0]), date.fromordinal(run[-1])))
            run = []
        run.append(day)
    if run:
        out.append((date.fromordinal(run[0]), date.fromordinal(run[-1])))
    return out


def _category(category: str, items: list[Item], start: date, end: date) -> CategoryEvidence:
    period_days = set(range(start.toordinal(), end.toordinal() + 1))
    covered: dict[int, int] = defaultdict(int)
    used = review = assumptions = estimated = 0
    for item in items:
        if not item.documented or item.start is None or item.end is None:
            review += 1
            continue
        days = period_days & set(range(item.start.toordinal(), item.end.toordinal() + 1))
        if not days:
            continue
        used += 1
        assumptions += int(item.assumption)
        estimated += int(item.estimated)
        for day in days:
            covered[day] += 1

    covered_days = set(covered)
    overlap_days = {day for day, count in covered.items() if count > 1}
    coverage = len(covered_days) / len(period_days)
    notes: list[str] = []
    if not items:
        notes.append("no document provided for this category")
    if review:
        notes.append(f"{review} document(s) failed a check and are not counted")
    if overlap_days:
        notes.append("overlapping documents: possible duplicate, counted once")
    if assumptions:
        notes.append("an assumption was needed (for example the gas calorific basis or the factor year)")
    if estimated:
        notes.append("part of the period rests on meter readings the bill marks as estimated")

    if coverage >= FULL and not (review or overlap_days or assumptions or estimated):
        grade = "A"
    elif coverage >= PARTIAL:
        grade = "B"
    else:
        grade = "C"
    return CategoryEvidence(
        category=category,
        grade=grade,
        coverage=round(coverage, 4),
        gaps=[DateRange(start=a, end=b) for a, b in _ranges(period_days - covered_days)],
        overlaps=[DateRange(start=a, end=b) for a, b in _ranges(overlap_days)],
        documents_used=used,
        documents_needing_review=review,
        assumptions=assumptions,
        estimated_readings=estimated,
        notes=notes,
    )


def grade(
    items: Iterable[Item], start: date, end: date, expected: Iterable[str] | None = None
) -> EvidenceGrade:
    """Grade each expected category over the reporting period; overall is the worst grade."""
    if end < start:
        raise ValueError("period end must be on or after period start")
    items = list(items)
    by_category: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        by_category[item.category].append(item)
    names = sorted(set(expected) if expected is not None else by_category)
    if not names:
        raise ValueError("no categories to grade")
    categories = [_category(name, by_category.get(name, []), start, end) for name in names]
    overall = max((c.grade for c in categories), key=RANK.__getitem__)
    shares = "; ".join(f"{c.category} {c.coverage:.0%} documented" for c in categories)
    statement = (
        f"Grade {overall} for {start} to {end}: {shares}. Only the categories listed are graded. "
        "This describes how much is backed by checked documents. It is not an audit or a "
        "certification, and it does not say the numbers are correct."
    )
    return EvidenceGrade(
        overall=overall, period=DateRange(start=start, end=end), categories=categories,
        statement=statement,
    )


def items_from_results(documents: list[dict]) -> list[Item]:
    """Build items from a pipeline `results.json` document list."""
    items = []
    for doc in documents:
        emission = doc.get("emission")
        fields = {f["name"]: f for f in doc["fields"]}
        category = (emission["activity"]["category"] if emission else
                    next((f["category"] for f in doc["fields"] if f.get("category")), "unknown"))
        if emission:
            period = emission["activity"]["period"]
            start, end = date.fromisoformat(period["start"]), date.fromisoformat(period["end"])
        else:
            start = end = None
            dates = [fields.get(name) for name in ("period_start", "period_end")]
            if all(f is not None and f["status"] == "ok" for f in dates):
                start = date.fromisoformat(dates[0]["value"])
                end = date.fromisoformat(dates[1]["value"])
        notes = doc.get("notes", [])
        items.append(Item(
            doc["doc_id"], category, start, end,
            documented=emission is not None and all(f["status"] == "ok" for f in doc["fields"]),
            assumption=bool(emission) and (emission["low"] != emission["high"]
                                           or _factor_year_assumed(notes)),
            estimated=any(name.startswith("estimated_reading_") for name in fields),
        ))
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, help="results.json from carbon_crew.pipeline")
    parser.add_argument("--period", nargs=2, type=date.fromisoformat, required=True,
                        metavar=("START", "END"))
    parser.add_argument("--expect", nargs="+", help="categories the organisation should have")
    args = parser.parse_args()
    data = json.loads(args.results.read_text("utf-8"))
    result = grade(items_from_results(data["documents"]), *args.period, expected=args.expect)
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
