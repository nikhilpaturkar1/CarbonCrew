from decimal import Decimal
from pathlib import Path

import pytest

from carbon_crew.calc import (
    DISTRICT_HEAT_BIOMASS,
    DISTRICT_HEAT_FOSSIL,
    HEATING_OIL,
    calculate,
)
from carbon_crew.certificates import certificate_entries, summarise
from carbon_crew.extract import BillReading, Quoted, to_extraction
from carbon_crew.factors import load_factors
from carbon_crew.ground import parse_number

ROOT = Path(__file__).resolve().parents[1]
FACTORS = {f.factor_id: f for f in load_factors(ROOT / "knowledge/factors/factors_v2.1.csv")}

CERT = """Verbrauchserfassung - Heizung und Warmwasser
Zeitraum Energieträger Energieverbrauch [kWh]
Klimafaktor 1,09 1,13 1,19
01.01.2017 31.12.2017 Nah-/Fernwärme aus KWK, fossiler
452.000
01.01.2018 31.12.2018 Nah-/Fernwärme aus KWK, fossiler
448.500
01.01.2019 31.12.2019 Nah-/Fernwärme aus KWK, fossiler
471.200
01.01.2017 31.12.2019 Leerstandszuschlag 12.000
Verbrauchserfassung - Strom
01.01.2017 31.12.2017 allgemeiner Strommix 120.300
01.01.2018 31.12.2018 allgemeiner Strommix 118.900
01.01.2019 31.12.2019 allgemeiner Strommix 121.700
"""


def q(raw: str, line: str) -> Quoted:
    return Quoted(raw=raw, quote=line)


def row(kind: str, carrier: str, start: str, end: str, kwh: str, kwh_line: str | None = None):
    date_line = next(line for line in CERT.splitlines() if line.startswith(f"{start} {end}")
                     and carrier in line)
    return BillReading(
        kind=kind, carrier=q(carrier, date_line), period_start=q(start, date_line),
        period_end=q(end, date_line), energy_kwh=q(kwh, kwh_line or date_line),
        gas_volume_m3=None, conversion_kwh_per_m3=None, zustandszahl=None, energy_basis=None,
        energy_basis_quote=None, unit_quote="Zeitraum Energieträger Energieverbrauch [kWh]",
    )


def heat(year: int, kwh: str) -> BillReading:
    return row("district_heat", "Nah-/Fernwärme aus KWK, fossiler", f"01.01.{year}",
               f"31.12.{year}", kwh, kwh)


def power(year: int, kwh: str) -> BillReading:
    return row("electricity", "allgemeiner Strommix", f"01.01.{year}", f"31.12.{year}", kwh)


def test_numbers_without_a_document_hint_parse_only_when_unambiguous() -> None:
    assert parse_number("2.187.820", None) == Decimal(2187820)
    assert parse_number("847.797,0", None) == Decimal("847797.0")
    assert parse_number("1,234.5", None) == Decimal("1234.5")
    assert parse_number("1.234", None) is None


def test_district_heat_and_heating_oil_use_their_own_factors() -> None:
    fossil = calculate(to_extraction(heat(2017, "452.000"), "d", CERT, model="m"), FACTORS)
    assert fossil.emission.factor_id == DISTRICT_HEAT_FOSSIL
    assert fossil.emission.low == fossil.emission.high and fossil.emission.scope == "2"

    text = CERT + "01.01.2017 31.12.2017 Fernwärme SWM 452.000\n01.01.2017 31.12.2017 Heizöl EL 90.000\n"
    unstated = BillReading.model_validate({
        **heat(2017, "452.000").model_dump(),
        "carrier": {"raw": "Fernwärme SWM", "quote": "01.01.2017 31.12.2017 Fernwärme SWM 452.000"},
        "energy_kwh": {"raw": "452.000", "quote": "01.01.2017 31.12.2017 Fernwärme SWM 452.000"},
    })
    ranged = calculate(to_extraction(unstated, "d", text, model="m"), FACTORS).emission
    assert ranged.low < ranged.value_kgco2e == ranged.high
    assert ranged.low == pytest.approx(452_000 * FACTORS[DISTRICT_HEAT_BIOMASS].value)

    oil = BillReading.model_validate({
        **unstated.model_dump(), "kind": "heating_oil",
        "carrier": {"raw": "Heizöl EL", "quote": "01.01.2017 31.12.2017 Heizöl EL 90.000"},
        "energy_kwh": {"raw": "90.000", "quote": "01.01.2017 31.12.2017 Heizöl EL 90.000"},
    })
    oil_result = calculate(to_extraction(oil, "d", text, model="m"), FACTORS).emission
    assert oil_result.factor_id == HEATING_OIL and oil_result.scope == "1"


def test_a_certificate_is_checked_and_graded_as_a_secondary_source() -> None:
    sections = [heat(2017, "452.000"), heat(2018, "448.500"), heat(2019, "471.200"),
                power(2017, "120.300"), power(2018, "118.900"), power(2019, "121.700"),
                power(2019, "121.700")]  # the same row listed twice
    entries = certificate_entries("cert", CERT, sections, FACTORS)
    summary = summarise("cert", entries)

    assert summary["rows_calculated"] == 7
    findings = {f["type"] for f in summary["investigation"]["findings"]}
    assert findings == {"duplicate"}
    assert summary["by_category"]["electricity"]["kwh"] == 360_900  # duplicate counted once
    assert summary["investigation"]["grade_after_cleaning"]["overall"] == "B"


def test_a_per_area_header_does_not_count_as_kwh() -> None:
    text = "Energieverbrauchskennwert in kWh/(m²·a)\n01.01.2017 31.12.2017 Erdgas H 452.000\n"
    line = "01.01.2017 31.12.2017 Erdgas H 452.000"
    reading = BillReading(
        kind="gas", period_start=q("01.01.2017", line), period_end=q("31.12.2017", line),
        energy_kwh=q("452.000", line), gas_volume_m3=None, conversion_kwh_per_m3=None,
        zustandszahl=None, energy_basis=None, energy_basis_quote=None,
        unit_quote="Energieverbrauchskennwert in kWh/(m²·a)",
    )
    fields = {f.name: f for f in to_extraction(reading, "d", text, model="m").fields}
    assert fields["energy_kwh"].status == "ungrounded"
