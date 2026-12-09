"""Generate one fictional organisation's year of bills, with known problems planted in it.

The "planted" scenario hides problems the investigator should find; the answer key is written to
expected_findings.json. The "clean" scenario has none, to measure false alarms.
"""

from __future__ import annotations

import argparse
import calendar
import html
import json
import math
import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

from synth.generate import _render_pdf, _scan_pdf, format_number

ORGANISATION = "Fiktiver Sportverein Beispielstadt e.V. (FIKTIV)"
SUPPLIER = "Fiktive Stadtwerke Beispielstadt (FIKTIV)"
YEAR = 2025


@dataclass(frozen=True)
class Bill:
    file: str
    kind: str  # "electricity" or "gas"
    start: date
    end: date
    kwh: int
    invoice: str
    corrects: str | None = None
    scanned: bool = False


def _german(day: date) -> str:
    return day.strftime("%d.%m.%Y")


def _month(month: int) -> tuple[date, date]:
    return date(YEAR, month, 1), date(YEAR, month, calendar.monthrange(YEAR, month)[1])


def _bills(seed: int) -> list[Bill]:
    rng = random.Random(seed)
    bills = []
    for month in range(1, 13):
        start, end = _month(month)
        winter = math.cos((month - 1) / 12 * 2 * math.pi)  # 1 in January, -1 in July
        kwh = round(800 + 250 * winter + rng.randint(-40, 40))
        bills.append(Bill(f"strom_{YEAR}_{month:02d}", "electricity", start, end, kwh,
                          f"SYN-E-{YEAR}-{month:02d}"))
    for quarter, base in enumerate((9000, 3200, 1500, 8200), 1):
        start = date(YEAR, 3 * quarter - 2, 1)
        end = _month(3 * quarter)[1]
        bills.append(Bill(f"gas_{YEAR}_q{quarter}", "gas", start, end, base + rng.randint(-300, 300),
                          f"SYN-G-{YEAR}-Q{quarter}"))
    return bills


def _html(bill: Bill) -> str:
    electricity = bill.kind == "electricity"
    price = 0.30 if electricity else 0.10
    label = "Stromverbrauch" if electricity else "Gasverbrauch"
    lines = [
        "Stromrechnung" if electricity else "Gasrechnung",
        f"Lieferant: {SUPPLIER}",
        f"Kunde: {ORGANISATION}",
        f"Rechnungsnummer: {bill.invoice}",
        f"Rechnungsdatum: {_german(bill.end + timedelta(days=10))}",
    ]
    if bill.corrects:
        lines.append(f"Korrigierte Rechnung. Ersetzt Rechnung: {bill.corrects}")
    lines += [
        f"Abrechnungsbeginn: {_german(bill.start)}",
        f"Abrechnungsende: {_german(bill.end)}",
        f"{label}: {format_number(bill.kwh, 'de', 0)} kWh",
    ]
    if not electricity:
        lines.append("Abrechnung nach Brennwert")
    lines += [
        f"Arbeitspreis: {format_number(price, 'de', 2)} EUR/kWh",
        f"Rechnungsbetrag: {format_number(bill.kwh * price, 'de', 2)} EUR",
        "Fiktives Dokument für Tests. Anbieter und Kunde existieren nicht.",
    ]
    body = "\n".join(f"<p>{html.escape(line)}</p>" for line in lines)
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"></head>'
            f"<body style=\"font-family: Helvetica; font-size: 10pt\">{body}</body></html>")


def _planted(bills: list[Bill]) -> tuple[list[Bill], list[dict]]:
    by_file = {bill.file: bill for bill in bills}
    expected: list[dict] = []
    keep = [b for b in bills if b.file not in {f"strom_{YEAR}_03", f"strom_{YEAR}_04", f"gas_{YEAR}_q4"}]
    expected.append({"type": "missing_period", "category": "electricity",
                     "start": f"{YEAR}-03-01", "end": f"{YEAR}-04-30"})
    expected.append({"type": "missing_period", "category": "natural_gas",
                     "start": f"{YEAR}-10-01", "end": f"{YEAR}-12-31"})

    june = by_file[f"strom_{YEAR}_06"]
    keep.append(replace(june, file=f"strom_{YEAR}_06_weitergeleitet"))
    expected.append({"type": "duplicate", "category": "electricity",
                     "documents": [june.file, f"strom_{YEAR}_06_weitergeleitet"]})

    august = by_file[f"strom_{YEAR}_08"]
    keep = [b for b in keep if b.file != august.file]
    keep.append(replace(august, kwh=august.kwh + 400))
    keep.append(replace(august, file=f"strom_{YEAR}_08_korrigiert", invoice=f"{august.invoice}-K",
                        corrects=august.invoice))
    expected.append({"type": "corrected_bill", "category": "electricity",
                     "documents": [august.file, f"strom_{YEAR}_08_korrigiert"]})

    october = by_file[f"strom_{YEAR}_10"]
    keep = [replace(b, kwh=b.kwh * 1000) if b.file == october.file else b for b in keep]
    expected.append({"type": "implausible_amount", "category": "electricity",
                     "documents": [october.file]})

    keep = [replace(b, scanned=True) if b.file == f"strom_{YEAR}_11" else b for b in keep]
    return sorted(keep, key=lambda b: b.file), expected


def generate_year(out_dir: Path, *, seed: int = 1, scenario: str = "planted") -> Path:
    if scenario not in {"planted", "clean"}:
        raise ValueError("scenario must be 'planted' or 'clean'")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bills = _bills(seed)
    expected: list[dict] = []
    if scenario == "planted":
        bills, expected = _planted(bills)
    for index, bill in enumerate(bills):
        pdf = _render_pdf(_html(bill))
        if bill.scanned:
            pdf, _ = _scan_pdf(pdf, seed + index)
        (out_dir / f"{bill.file}.pdf").write_bytes(pdf)
    answer = {
        "scenario": scenario,
        "organisation": ORGANISATION,
        "period": [f"{YEAR}-01-01", f"{YEAR}-12-31"],
        "expected_categories": ["electricity", "natural_gas"],
        "expected_findings": expected,
        "source_type": "synthetic",
    }
    path = out_dir / "expected_findings.json"
    path.write_text(json.dumps(answer, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--scenario", choices=("planted", "clean"), default="planted")
    args = parser.parse_args()
    print(generate_year(args.out, seed=args.seed, scenario=args.scenario))


if __name__ == "__main__":
    main()
