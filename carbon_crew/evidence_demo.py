"""A fictional office in 2025: show how the evidence grade reacts to what is provided."""

from __future__ import annotations

from datetime import date

from carbon_crew.calc import calculate
from carbon_crew.evidence import EvidenceGrade, Item, grade, item_from
from carbon_crew.extract import Quoted, rule_reader, to_extraction
from carbon_crew.factors import load_factors
from carbon_crew.pipeline import FACTORS

YEAR = (date(2025, 1, 1), date(2025, 12, 31))
EXPECTED = ("electricity", "natural_gas")


def electricity(start: str, end: str, kwh: str) -> str:
    return (f"Electricity bill\nBilling period start: {start}\nBilling period end: {end}\n"
            f"Electricity consumption: {kwh} kWh\nInvoice total: 1,234.56 EUR\n")


def gas(start: str, end: str, kwh: str, *, basis: bool) -> str:
    extra = "Energy basis: Brennwert\n" if basis else ""
    return (f"Gas bill\nBilling period start: {start}\nBilling period end: {end}\n"
            f"Gas consumption: {kwh} kWh\n{extra}Invoice total: 2,345.67 EUR\n")


H1 = electricity("2025-01-01", "2025-06-30", "4,200")
H2 = electricity("2025-07-01", "2025-12-31", "4,600")
GAS = gas("2025-01-01", "2025-12-31", "21,000", basis=True)
GAS_NO_BASIS = gas("2025-01-01", "2025-12-31", "21,000", basis=False)


def _item(doc_id: str, text: str) -> Item:
    extraction = to_extraction(rule_reader(text), doc_id, text, model="rules")
    factors = {f.factor_id: f for f in load_factors(FACTORS)}
    return item_from(extraction, calculate(extraction, factors))


def invented_item() -> Item:
    """A reader claims a value whose quote is not on the bill. The checks must reject it."""
    reading = rule_reader(H1).model_copy(update={
        "energy_kwh": Quoted(raw="9,999", quote="Electricity consumption: 9,999 kWh")})
    extraction = to_extraction(reading, "invented-h1", H1, model="made-up")
    factors = {f.factor_id: f for f in load_factors(FACTORS)}
    return item_from(extraction, calculate(extraction, factors))


def scenarios() -> dict[str, EvidenceGrade]:
    h1, h2 = _item("elec-h1", H1), _item("elec-h2", H2)
    gas_full, gas_nb = _item("gas", GAS), _item("gas-nobasis", GAS_NO_BASIS)
    cases = {
        "Complete, all checked": [h1, h2, gas_full],
        "Gas bill states no basis": [h1, h2, gas_nb],
        "Same invoice sent twice": [h1, h1, h2, gas_full],
        "Second-half electricity missing": [h1, gas_full],
        "Gas bill never provided": [h1, h2],
        "A model invents an electricity value": [invented_item(), h2, gas_full],
    }
    return {name: grade(items, *YEAR, expected=EXPECTED) for name, items in cases.items()}


def main() -> None:
    for name, result in scenarios().items():
        detail = "; ".join(f"{c.category} {c.coverage:.0%}" for c in result.categories)
        print(f"{result.overall}  {name:40s} {detail}")


if __name__ == "__main__":
    main()
