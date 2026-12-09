"""Deterministic emissions for electricity and natural gas bills. No LLM is involved."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from carbon_crew.factors import EmissionFactor
from carbon_crew.schemas import Activity, Emission, Extraction, FieldStatus, Period

ELECTRICITY = "05_20_01_001_01"  # Scope 2, German grid mix, per kWh
GAS_BRENNWERT = "01_10_02_005_01"  # per kWh, gross calorific value
GAS_HEIZWERT = "01_10_02_004_01"  # per kWh, net calorific value
GAS_VOLUME = "01_10_02_004_05"  # per m3
DISTRICT_HEAT_FOSSIL = "06_20_01_008_01"  # Scope 2, fossil district-heat mix, per kWh
DISTRICT_HEAT_BIOMASS = "06_20_01_009_01"  # Scope 2, solid-biomass district heat, per kWh
HEATING_OIL = "01_10_02_002_01"  # Scope 1, light heating oil, per kWh
TOLERANCE = Decimal("0.01")  # billed kWh vs volume x conversion, and parts vs total
FACTOR_YEAR_GAP = 1  # a factor more than this many years from the billing year is an assumption


@dataclass(frozen=True)
class Result:
    emission: Emission | None
    review_reasons: tuple[str, ...]
    notes: tuple[str, ...] = ()  # facts that affect trust but not the number


def factor_year_note(factor_year: int, period_end_year: int) -> str | None:
    if abs(factor_year - period_end_year) > FACTOR_YEAR_GAP:
        return f"emission factor is for {factor_year}; the bill ends in {period_end_year}"
    return None


def calculate(extraction: Extraction, factors: Mapping[str, EmissionFactor]) -> Result:
    """Return an emission, or the reasons a human must look. Nothing is filled in by guessing."""
    fields = {field.name: field for field in extraction.fields}
    bad = sorted(name for name, field in fields.items() if field.status != FieldStatus.OK)
    if bad:
        return Result(None, (f"ungrounded fields: {', '.join(bad)}",))
    if extraction.period_start is None or extraction.period_end is None:
        return Result(None, ("missing or invalid billing period",))

    def number(name: str) -> Decimal | None:
        field = fields.get(name)
        return None if field is None else Decimal(str(field.value))

    def parts(base: str) -> list[str]:
        names = [name for name in fields if name.startswith(f"{base}_part_")]
        return sorted(names, key=lambda name: int(name.rsplit("_", 1)[1]))

    notes: list[str] = []
    totals: dict[str, Decimal | None] = {}
    part_refs: dict[str, list[str]] = {}
    for base in ("consumption_kwh", "energy_kwh"):
        total = number(base)
        names = parts(base)
        if names:
            summed = sum((number(name) for name in names), Decimal(0))
            if total is None:
                total = summed
                part_refs[base] = names
                notes.append(f"total of {len(names)} sub-period lines, added in code")
            elif abs(summed - total) > max(Decimal(1), TOLERANCE * total):
                message = f"sub-period lines add up to {summed} kWh, the bill's total says {total} kWh"
                return Result(None, (message,))
        totals[base] = total

    estimated = sum(name.startswith("estimated_reading_") for name in fields)
    if estimated:
        notes.append(f"{estimated} meter reading(s) marked on the bill as estimated or calculated")
    if "meter_change" in fields:
        notes.append("the meter was changed during the billing period")

    electricity = totals["consumption_kwh"]
    billed = totals["energy_kwh"]
    volume = number("gas_volume_m3")
    conversion = number("conversion_kwh_per_m3")
    state = number("zustandszahl")
    basis_field = fields.get("energy_basis")
    basis = None if basis_field is None else basis_field.value

    converted = None
    if volume is not None and conversion is not None:
        converted = volume * conversion * (state if state is not None else Decimal(1))
    both = billed is not None and converted is not None
    if both and abs(billed - converted) > TOLERANCE * billed:
        return Result(None, (f"billed {billed} kWh differs from volume x conversion",))

    high_id = low_id = None
    kind = next((f.category for f in extraction.fields if f.category), None)
    carrier_field = fields.get("carrier")
    carrier = str(carrier_field.value).casefold() if carrier_field is not None else ""
    if kind in ("district_heat", "heating_oil") and billed is not None:
        quantity, unit = billed, "kWh"
        refs = part_refs.get("energy_kwh", ["energy_kwh"])
        category = kind
        if kind == "heating_oil":
            scope, factor_id = "1", HEATING_OIL
            method = "light heating oil, UBA per-kWh factor; calorific basis not stated"
        elif "fossil" in carrier:
            scope, factor_id = "2", DISTRICT_HEAT_FOSSIL
            method = "district heat stated as fossil: UBA fossil district-heat mix"
        else:
            scope, factor_id, low_id = "2", DISTRICT_HEAT_FOSSIL, DISTRICT_HEAT_BIOMASS
            method = ("district heat mix not stated as fossil: UBA has no generic factor for it; "
                      "fossil mix used, lower bound uses biomass district heat")
    elif electricity is not None:
        category, scope, unit = "electricity", "2", "kWh"
        refs = part_refs.get("consumption_kwh", ["consumption_kwh"])
        quantity, factor_id = electricity, ELECTRICITY
        method = "location-based, German grid mix; uncertainty not quantified"
    elif billed is not None or converted is not None:
        category, scope, unit = "natural_gas", "1", "kWh"
        if billed is not None:
            quantity, refs = billed, part_refs.get("energy_kwh", ["energy_kwh"])
        else:
            quantity = converted
            refs = [n for n in ("gas_volume_m3", "conversion_kwh_per_m3", "zustandszahl")
                    if n in fields]
        if basis == "heizwert":
            factor_id, method = GAS_HEIZWERT, "net calorific value (Heizwert) stated on bill"
        elif basis == "brennwert":
            factor_id, method = GAS_BRENNWERT, "gross calorific value (Brennwert) stated on bill"
        else:
            factor_id, high_id = GAS_BRENNWERT, GAS_HEIZWERT
            method = "calorific basis not stated: Brennwert assumed, upper bound uses Heizwert"
    elif volume is not None:
        category, scope, unit, refs = "natural_gas", "1", "m3", ["gas_volume_m3"]
        quantity, factor_id = volume, GAS_VOLUME
        method = "UBA per-volume factor; uncertainty not quantified"
    else:
        return Result(None, ("no consumption quantity found",), tuple(notes))

    missing = [i for i in (factor_id, high_id, low_id) if i is not None and i not in factors]
    if missing:
        return Result(None, (f"MISSING_FACTOR: {', '.join(missing)}",))
    factor = factors[factor_id]
    if note := factor_year_note(factor.year, extraction.period_end.year):
        notes.append(note)
    value = quantity * Decimal(str(factor.value))
    high = value if high_id is None else quantity * Decimal(str(factors[high_id].value))
    low = value if low_id is None else quantity * Decimal(str(factors[low_id].value))
    emission = Emission(
        activity=Activity(
            category=category,
            quantity=float(quantity),
            unit=unit,
            period=Period(start=extraction.period_start, end=extraction.period_end),
            doc_id=extraction.doc_id,
            field_refs=refs,
        ),
        factor_id=factor_id,
        factor_version=factor.version,
        value_kgco2e=float(value),
        low=float(low),
        high=float(high),
        scope=scope,
        method=f"{method}; factor reference year {factor.year}",
    )
    return Result(emission, (), tuple(notes))
