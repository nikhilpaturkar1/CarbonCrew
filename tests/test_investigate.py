import json
from datetime import date
from pathlib import Path

import pytest

from carbon_crew.extract import rule_reader
from carbon_crew.investigate import investigate, score
from carbon_crew.pipeline import run
from carbon_crew.requests import DraftRequest, check_draft, needs_request, review, template_drafts
from synth.org_year import generate_year

YEAR = (date(2025, 1, 1), date(2025, 12, 31))


def entry(doc_id, start, end, kwh, *, category="electricity", invoice=None, corrects=None,
          readable=True):
    fields = []
    for name, value in (("invoice_number", invoice), ("corrects_invoice", corrects)):
        if value:
            fields.append({"name": name, "value": value, "status": "ok", "category": category})
    emission = None
    if readable:
        emission = {"activity": {"category": category, "quantity": kwh, "unit": "kWh",
                                 "period": {"start": start, "end": end}},
                    "low": kwh, "high": kwh}
    return {"doc_id": doc_id, "fields": fields, "emission": emission, "notes": [],
            "review_reasons": [] if readable else ["missing or invalid billing period"]}


def months(*numbers, kwh=800):
    import calendar

    return [entry(f"m{n:02d}", f"2025-{n:02d}-01",
                  f"2025-{n:02d}-{calendar.monthrange(2025, n)[1]:02d}", kwh, invoice=f"E{n}")
            for n in numbers]


def types(result):
    return [f.type for f in result.findings]


@pytest.mark.parametrize("scenario", ["planted", "clean"])
def test_finds_every_planted_problem_and_nothing_in_a_clean_year(tmp_path: Path, scenario) -> None:
    answers = generate_year(tmp_path / "docs", seed=1, scenario=scenario)
    run(tmp_path / "docs", tmp_path / "out", reader=rule_reader, model="rules",
        source_type="synthetic")
    entries = json.loads((tmp_path / "out/results.json").read_text())["documents"]

    result = investigate(entries, *YEAR, expected=["electricity", "natural_gas"])
    scored = score(result, json.loads(answers.read_text())["expected_findings"])

    assert scored["missed"] == [] and scored["unexpected"] == []
    assert result.grade_after_cleaning.overall == ("C" if scenario == "planted" else "A")


def test_correction_without_original_conflicts_overlaps_and_unreadable() -> None:
    entries = [
        *months(1, 2, 3, 4, 5, 6),
        entry("corr", "2025-07-01", "2025-07-31", 800, invoice="E7-K", corrects="E7"),
        entry("a", "2025-08-01", "2025-08-31", 800, invoice="E8"),
        entry("b", "2025-08-01", "2025-08-31", 900, invoice="E8"),
        entry("x", "2025-09-01", "2025-10-15", 800, invoice="E9"),
        entry("y", "2025-10-01", "2025-12-31", 800, invoice="E10"),
        entry("bad", None, None, None, readable=False),
    ]

    found = types(investigate(entries, *YEAR, expected=["electricity"]))

    for expected in ("correction_without_original", "conflicting_versions", "overlap",
                     "unreadable_document"):
        assert expected in found


def test_missing_category_asks_for_the_whole_period() -> None:
    result = investigate(months(*range(1, 13)), *YEAR, expected=["electricity", "natural_gas"])
    gas = [f for f in result.findings if f.category == "natural_gas"]

    assert [(f.type, f.action, f.start, f.end) for f in gas] == [
        ("missing_category", "request", *YEAR)]


def test_implausible_amount_is_flagged_and_not_counted_as_evidence() -> None:
    entries = months(*range(1, 13))
    entries[9]["emission"]["activity"]["quantity"] = 800_000
    result = investigate(entries, *YEAR, expected=["electricity"])

    assert types(result) == ["implausible_amount"]
    assert result.grade_after_cleaning.overall == "B"  # October no longer counts


def _gap():
    entries = months(1, 2, 5, 6, 7, 8, 9, 10, 11, 12)
    return needs_request(investigate(entries, *YEAR, expected=["electricity"]))[0]


def test_template_drafts_pass_the_checks() -> None:
    finding = _gap()
    assert (finding.start, finding.end) == (date(2025, 3, 1), date(2025, 4, 30))
    checked = review(template_drafts([finding]), [finding])
    assert [c["accepted"] for c in checked] == [True, True]


@pytest.mark.parametrize(("subject", "body", "problem"), [
    ("Bitte um Stromrechnung", "Zeitraum 01.03.2025 bis 30.04.2025", "not marked as a draft"),
    ("ENTWURF: Strom", "Zeitraum 01.03.2025 bis 31.03.2025", "start and end dates"),
    ("ENTWURF: Strom", "01.03.2025 bis 30.04.2025, Rechnung über 812 kWh", "figures"),
    ("ENTWURF: Strom", "01.03.2025 bis 30.04.2025, bitte an info@example.org", "email"),
    ("ENTWURF: Bitte", "Zeitraum 01.03.2025 bis 30.04.2025", "energy type"),
])
def test_drafts_with_problems_are_rejected(subject, body, problem) -> None:
    finding = _gap()
    draft = DraftRequest(finding_id=finding.id, language="de", to="X", subject=subject, body=body)
    assert any(problem in p for p in check_draft(draft, finding))


def test_unit_must_follow_the_number_on_the_quoted_line() -> None:
    from carbon_crew.extract import Quoted, to_extraction

    text = ("Stromrechnung\nAbrechnungsbeginn: 01.01.2025\nAbrechnungsende: 31.01.2025\n"
            "Stromverbrauch: 1,027 MWh\nArbeitspreis: 0,30 EUR/kWh\nRechnungsbetrag: 308,10 EUR\n")
    base = rule_reader(text)
    for raw, quote in (("308,10", "Rechnungsbetrag: 308,10 EUR"),
                       ("0,30", "Arbeitspreis: 0,30 EUR/kWh"),
                       ("1,027", "Stromverbrauch: 1,027 MWh")):
        reading = base.model_copy(update={"energy_kwh": Quoted(raw=raw, quote=quote)})
        fields = {f.name: f for f in to_extraction(reading, "d", text, model="m").fields}
        assert fields["consumption_kwh"].status == "ungrounded", raw


def test_a_billing_period_over_400_days_goes_to_review() -> None:
    entries = [entry("long", "2024-01-01", "2025-12-31", 20_000)]
    found = investigate(entries, *YEAR, expected=["electricity"])
    assert "long_period" in types(found)


def test_catch_rate_on_a_fresh_year_stays_high_without_false_alarms(tmp_path: Path) -> None:
    from eval.catch_rate import clean_year, measure

    result = measure(clean_year(tmp_path / "year", seed=4))
    assert result["clean_year_flagged"] is False
    assert result["overall_catch_rate"] >= 0.9
