"""Energy certificates: check a building's consumption rows, calculate, investigate and grade it.

Consumption-based energy certificates (Energieverbrauchsausweise) list a building's energy use per
period and carrier, taken from its bills. A reader returns each row with its quotes; code checks
every quote, calculates, and runs the investigator. Values from a certificate are a secondary source
(derived from bills), so the grade cannot reach A.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from carbon_crew.calc import calculate
from carbon_crew.extract import BillReading, to_extraction
from carbon_crew.factors import load_factors
from carbon_crew.investigate import investigate
from carbon_crew.ocr import document_text
from carbon_crew.pipeline import FACTORS

SECONDARY_NOTE = "secondary source: energy certificate, values derived from bills"
_DEFAULTS = {
    "period_start": None, "period_end": None, "energy_kwh": None, "gas_volume_m3": None,
    "conversion_kwh_per_m3": None, "zustandszahl": None, "energy_basis": None,
    "energy_basis_quote": None,
}


def load_certificate_readings(path: Path) -> tuple[str, dict[str, list[BillReading]]]:
    """Readings keyed by certificate folder name: {"documents": {name: {"sections": [...]}}}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    readings = {
        name: [BillReading.model_validate({**_DEFAULTS, **section})
               for section in entry.get("sections", [])]
        for name, entry in data["documents"].items()
    }
    return data["reader"], readings


def kwh_header(text: str) -> str | None:
    """The first table header in the certificate that states values in [kWh]."""
    return next((line.strip() for line in text.splitlines()
                 if re.search(r"\[\s*kwh\s*\]", line, re.IGNORECASE)), None)


def certificate_entries(name: str, text: str, sections: list[BillReading], factors) -> list[dict]:
    entries = []
    header = kwh_header(text)
    for index, section in enumerate(sections, 1):
        if section.unit_quote is None and header is not None:
            section = section.model_copy(update={"unit_quote": header})
        part_id = f"{name}#{index:02d}-{section.kind}"
        extraction = to_extraction(section, part_id, text, model="certificate-reader")
        result = calculate(extraction, factors)
        entries.append({
            "doc_id": part_id,
            "fields": [f.model_dump(mode="json") for f in extraction.fields],
            "review_reasons": list(result.review_reasons),
            "notes": [*result.notes, SECONDARY_NOTE],
            "emission": result.emission.model_dump(mode="json") if result.emission else None,
        })
    return entries


def summarise(name: str, entries: list[dict]) -> dict:
    ok = [e for e in entries if e["emission"]]
    summary = {
        "certificate": name,
        "rows_read": len(entries),
        "rows_calculated": len(ok),
        "rows_for_review": len(entries) - len(ok),
        "investigation": None,
        "by_category": {},
    }
    if not ok:
        return summary
    from datetime import date

    starts = [date.fromisoformat(e["emission"]["activity"]["period"]["start"]) for e in ok]
    ends = [date.fromisoformat(e["emission"]["activity"]["period"]["end"]) for e in ok]
    categories = sorted({e["emission"]["activity"]["category"] for e in ok})
    result = investigate(entries, min(starts), max(ends), expected=categories)
    used = set(result.documents_used)
    totals: dict[str, dict] = defaultdict(lambda: {"kwh": 0.0, "low": 0.0, "value": 0.0, "high": 0.0})
    for entry in ok:
        if entry["doc_id"] not in used:
            continue
        emission = entry["emission"]
        row = totals[emission["activity"]["category"]]
        row["kwh"] += emission["activity"]["quantity"]
        for key, field in (("low", "low"), ("value", "value_kgco2e"), ("high", "high")):
            row[key] += emission[field]
    summary["by_category"] = dict(totals)
    summary["period"] = [min(starts).isoformat(), max(ends).isoformat()]
    summary["investigation"] = json.loads(result.model_dump_json())
    return summary


def run(folder: Path, readings_path: Path, out_dir: Path) -> list[dict]:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"output directory is not empty: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    factors = {f.factor_id: f for f in load_factors(FACTORS)}
    reader, readings = load_certificate_readings(readings_path)
    all_entries, summaries = [], []
    for directory in sorted(p for p in Path(folder).iterdir() if (p / "cert.pdf").is_file()):
        text, _ = document_text(directory / "cert.pdf")
        sections = readings.get(directory.name)
        if sections is None:
            summaries.append({"certificate": directory.name, "rows_read": 0,
                              "error": "no reading for this certificate"})
            continue
        entries = certificate_entries(directory.name, text, sections, factors)
        all_entries.extend(entries)
        summaries.append(summarise(directory.name, entries))
    (out_dir / "results.json").write_text(
        json.dumps({"reader": reader, "documents": all_entries}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    (out_dir / "certificates.json").write_text(
        json.dumps(summaries, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "summary.md").write_text(render(summaries), encoding="utf-8")
    return summaries


def render(summaries: list[dict]) -> str:
    lines = [
        "| Certificate | Period | Rows ok / read | Category | kWh | t CO2e (range) | Findings | Grade |",
        "|---|---|---|---|---:|---|---|---|",
    ]
    for s in summaries:
        inv = s.get("investigation")
        findings = ", ".join(sorted({f["type"] for f in inv["findings"]})) if inv else "-"
        grade = inv["grade_after_cleaning"]["overall"] if inv and inv["grade_after_cleaning"] else "-"
        period = " to ".join(s.get("period", [])) or "-"
        rows = f"{s.get('rows_calculated', 0)} / {s.get('rows_read', 0)}"
        if not s.get("by_category"):
            lines.append(f"| {s['certificate']} | {period} | {rows} | - | - | - | "
                         f"{s.get('error') or findings or '-'} | {grade} |")
            continue
        for index, (category, t) in enumerate(sorted(s["by_category"].items())):
            tonnes = (f"{t['value'] / 1000:,.1f}" if t["low"] == t["high"] else
                      f"{t['value'] / 1000:,.1f} ({t['low'] / 1000:,.1f}-{t['high'] / 1000:,.1f})")
            first = index == 0
            lines.append(
                f"| {s['certificate'] if first else ''} | {period if first else ''} | "
                f"{rows if first else ''} | {category} | {t['kwh']:,.0f} | {tonnes} | "
                f"{(findings or '-') if first else ''} | {grade if first else ''} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="folder with one sub-folder per certificate (cert.pdf)")
    parser.add_argument("--readings", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    summaries = run(args.folder, args.readings, args.out)
    print(render(summaries))


if __name__ == "__main__":
    main()
