"""Build the scoped UBA v2.1 factor CSV from its official workbook."""

from __future__ import annotations

import argparse
import csv
import re
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from carbon_crew.factors import FACTOR_COLUMNS, load_factors

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "knowledge/factors/sources/uba_liste_ef_fuer_thg_bilanzierung_v2.1.xlsx"
SOURCE_URL = (
    "https://www.umweltbundesamt.de/system/files/document/"
    "uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx"
)
SHEETS = (
    "01_Stationäre_Verbrennung",
    "02_Mobile_Verbrennung",
    "05_Strom",
    "06_Wärme",
    "08_Dienstreisen_Arbeitswege_m.V",
)
FACTOR_ID = re.compile(r"\d{2}_\d{2}_\d{2}_\d{3}_\d{2}")


def _column_indexes(headers: tuple[Any, ...], sheet_name: str) -> dict[str, int]:
    indexes = {value: index for index, value in enumerate(headers) if value is not None}
    required = {"ID", "Scope", "Einheit", "kg CO2e", "Bezugsjahr", "Quelle"}
    missing = required - set(indexes)
    if missing:
        raise ValueError(f"{sheet_name} is missing source columns: {sorted(missing)}")
    return indexes


def _version(workbook: Any) -> str:
    sheet = workbook["Allgemeine_Hinweise"]
    for row in sheet.iter_rows(values_only=True):
        for value in row:
            if isinstance(value, str):
                match = re.fullmatch(r"\s*V\s*(\d+\.\d+)\s*", value)
                if match:
                    return match.group(1)
    raise ValueError("could not read a version from Allgemeine_Hinweise")


def _category(sheet_name: str, levels: list[str]) -> str:
    if sheet_name == "01_Stationäre_Verbrennung":
        return "fuel"
    if sheet_name == "02_Mobile_Verbrennung":
        if "nach Strecke/Fahrzeug" in levels:
            return "vehicle"
        if "Mobile Geräte" in levels:
            return "mobile_equipment"
        return "fuel"
    if sheet_name == "05_Strom":
        return "electricity"
    if sheet_name == "06_Wärme":
        return "district_heat" if any("Fernwärme" in level for level in levels) else "heat"
    if sheet_name == "08_Dienstreisen_Arbeitswege_m.V":
        return "business_travel_commuting"
    raise ValueError(f"unsupported factor sheet {sheet_name!r}")


def extract_factors(
    source: Path,
    *,
    retrieved_on: date,
) -> tuple[str, list[dict[str, str | int | float]]]:
    workbook = load_workbook(source, read_only=True, data_only=True)
    try:
        version = _version(workbook)
        gwp_basis = (
            "IPCC AR5, 100-year GWP (UBA general note: generally used; "
            "row-specific exceptions may apply)"
        )
        records: list[dict[str, str | int | float]] = []
        for sheet_name in SHEETS:
            sheet = workbook[sheet_name]
            rows = list(sheet.iter_rows(values_only=True))
            header_index = next(
                (index for index, row in enumerate(rows) if row and row[0] == "ID"),
                None,
            )
            if header_index is None:
                raise ValueError(f"could not find the ID header in {sheet_name}")
            indexes = _column_indexes(rows[header_index], sheet_name)

            for row_number, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
                if not row or not isinstance(row[0], str) or not FACTOR_ID.fullmatch(row[0]):
                    continue
                factor_id = row[indexes["ID"]]
                unit = row[indexes["Einheit"]]
                value = row[indexes["kg CO2e"]]
                year = row[indexes["Bezugsjahr"]]
                source_reference = row[indexes["Quelle"]]
                missing = [
                    name
                    for name, item in (
                        ("unit_in", unit),
                        ("value", value),
                        ("year", year),
                        ("source reference", source_reference),
                    )
                    if item is None or (isinstance(item, str) and not item.strip())
                ]
                if missing:
                    raise ValueError(
                        f"{sheet_name} row {row_number}, factor {factor_id}: "
                        f"missing {', '.join(missing)}"
                    )
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    raise TypeError(
                        f"{sheet_name} row {row_number}, factor {factor_id}: kg CO2e is not numeric"
                    )
                if not isinstance(year, int):
                    raise TypeError(
                        f"{sheet_name} row {row_number}, factor {factor_id}: "
                        "Bezugsjahr is not an integer"
                    )

                levels = [
                    str(row[indexes[f"Level {level}"]]).strip()
                    for level in range(1, 9)
                    if f"Level {level}" in indexes
                    if row[indexes[f"Level {level}"]] is not None
                    and str(row[indexes[f"Level {level}"]]).strip()
                    and not re.fullmatch(
                        r"Level \d+",
                        str(row[indexes[f"Level {level}"]]).strip(),
                    )
                ]
                activity = " > ".join([str(row[indexes["Scope"]]).strip(), *levels])
                records.append(
                    {
                        "factor_id": str(factor_id),
                        "category": _category(sheet_name, levels),
                        "activity": activity,
                        "value": float(value),
                        "unit_in": str(unit).strip(),
                        "unit_out": "kg CO2e",
                        "gwp_basis": gwp_basis,
                        "year": year,
                        "version": version,
                        "source_url": SOURCE_URL,
                        "sheet": sheet_name,
                        "retrieved_on": retrieved_on.isoformat(),
                    }
                )
        if not records:
            raise ValueError("no factor rows found in the selected UBA sheets")
        return version, records
    finally:
        workbook.close()


def build(source: Path, *, retrieved_on: date, output: Path | None = None) -> Path:
    version, records = extract_factors(source, retrieved_on=retrieved_on)
    target = output or ROOT / "knowledge/factors" / f"factors_v{version}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as factor_file:
        writer = csv.DictWriter(factor_file, fieldnames=FACTOR_COLUMNS)
        writer.writeheader()
        writer.writerows(records)
    load_factors(target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--retrieved-on",
        type=date.fromisoformat,
        required=True,
        help="ISO date when the source workbook was retrieved",
    )
    args = parser.parse_args()
    print(build(args.source, retrieved_on=args.retrieved_on, output=args.output))


if __name__ == "__main__":
    main()
