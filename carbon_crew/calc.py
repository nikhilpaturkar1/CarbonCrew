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
TOLERANCE = Decimal("0.01")  # billed kWh vs volume x conversion


@dataclass(frozen=True)
class Result:
    emission: Emission | None
    review_reasons: tuple[str, ...]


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

    electricity = number("consumption_kwh")
    billed = number("energy_kwh")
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

    high_id = None
    if electricity is not None:
        category, scope, unit, refs = "electricity", "2", "kWh", ["consumption_kwh"]
        quantity, factor_id = electricity, ELECTRICITY
        method = "location-based, German grid mix; uncertainty not quantified"
    elif billed is not None or converted is not None:
        category, scope, unit = "natural_gas", "1", "kWh"
        if billed is not None:
            quantity, refs = billed, ["energy_kwh"]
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
        return Result(None, ("no consumption quantity found",))

    missing = [i for i in (factor_id, high_id) if i is not None and i not in factors]
    if missing:
        return Result(None, (f"MISSING_FACTOR: {', '.join(missing)}",))
    factor = factors[factor_id]
    value = quantity * Decimal(str(factor.value))
    high = value if high_id is None else quantity * Decimal(str(factors[high_id].value))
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
        low=float(value),
        high=float(high),
        scope=scope,
        method=f"{method}; factor reference year {factor.year}",
    )
    return Result(emission, ())
