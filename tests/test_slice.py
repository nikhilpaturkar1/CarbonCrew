from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from carbon_crew.calc import GAS_BRENNWERT, GAS_HEIZWERT, calculate
from carbon_crew.claude_backend import claude_backend
from carbon_crew.extract import BillReading, Quoted, rule_reader, to_extraction
from carbon_crew.factors import load_factors
from carbon_crew.ground import is_grounded, number_style, parse_date, parse_number
from carbon_crew.ollama_backend import ollama_backend
from carbon_crew.schemas import FieldStatus

ROOT = Path(__file__).resolve().parents[1]
FACTORS = {f.factor_id: f for f in load_factors(ROOT / "knowledge/factors/factors_v2.1.csv")}

GAS = """Gasrechnung
Abrechnungsbeginn: 01.01.2025
Abrechnungsende: 31.12.2025
Gasvolumen: 1.000 m3
Zustandszahl: 0,9500
Brennwert: 11,200 kWh/m3
Abgerechnete Energie: 10.640,00 kWh
Rechnungsbetrag: 1.234,56 EUR
"""


def _extract(text: str):
    return to_extraction(rule_reader(text), "doc", text, model="rules")


def test_number_and_date_parsing_never_guesses() -> None:
    assert parse_number("12.500", "de") == Decimal(12500)
    assert parse_number("12,500", "en") == Decimal(12500)
    assert parse_number("9,60", "de") == Decimal("9.60")
    assert parse_number("12.500", None) is None
    assert parse_number("1,2,3", "en") is None
    assert number_style("Summe 1.234,56 EUR") == "de"
    assert number_style("Total 1,234.56 EUR") == "en"
    assert parse_date("31.12.2025").isoformat() == "2025-12-31"
    assert parse_date("31.02.2025") is None


def test_grounding_rejects_invented_or_partial_values() -> None:
    text = "Stromverbrauch:   12.500 kWh"
    assert is_grounded("12.500", "Stromverbrauch: 12.500 kWh", text)
    assert not is_grounded("13.500", "Stromverbrauch: 13.500 kWh", text)
    assert not is_grounded("2.500", "Stromverbrauch: 12.500 kWh", text)
    assert not is_grounded("500", "Stromverbrauch: 12.500 kWh", text)


def test_gas_uses_brennwert_factor_and_zustandszahl() -> None:
    result = calculate(_extract(GAS), FACTORS)

    # 10,640 kWh (= 1,000 m3 x 0.95 x 11.2) on the gross-calorific-value factor.
    assert result.emission.factor_id == GAS_BRENNWERT
    assert result.emission.value_kgco2e == pytest.approx(10640 * FACTORS[GAS_BRENNWERT].value)
    assert result.emission.scope == "1"


def test_unstated_basis_widens_the_range_to_heizwert() -> None:
    text = "Gas bill\nBilling period start: 2025-01-01\nBilling period end: 2025-01-31\n"
    text += "Gas consumption: 1,000 kWh\nInvoice total: 99.00 EUR\n"
    emission = calculate(_extract(text), FACTORS).emission

    assert emission.low == pytest.approx(1000 * FACTORS[GAS_BRENNWERT].value)
    assert emission.high == pytest.approx(1000 * FACTORS[GAS_HEIZWERT].value)


def test_mismatched_energy_and_ungrounded_values_go_to_review() -> None:
    wrong = GAS.replace("10.640,00 kWh", "16.400,00 kWh")
    assert "differs" in calculate(_extract(wrong), FACTORS).review_reasons[0]

    invented = BillReading(
        kind="electricity",
        period_start=Quoted(raw="2025-01-01", quote="Start 2025-01-01"),
        period_end=Quoted(raw="2025-01-31", quote="End 2025-01-31"),
        energy_kwh=Quoted(raw="999", quote="Consumption 999 kWh"),
        gas_volume_m3=None,
        conversion_kwh_per_m3=None,
        zustandszahl=None,
        energy_basis=None,
        energy_basis_quote=None,
    )
    extraction = to_extraction(invented, "doc", "Start 2025-01-01\nEnd 2025-01-31", model="m")
    assert extraction.fields[-1].status == FieldStatus.UNGROUNDED
    result = calculate(extraction, FACTORS)
    assert result.emission is None and "ungrounded" in result.review_reasons[0]


def test_claude_backend_requests_structured_output_without_a_network_call() -> None:
    reading = rule_reader(GAS)
    seen = {}

    def parse(**kwargs):
        seen.update(kwargs)
        usage = SimpleNamespace(input_tokens=5, output_tokens=7)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=reading, usage=usage)

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    result, usage = claude_backend(client=client)("prompt", BillReading)

    assert result == reading and usage.output_tokens == 7
    assert seen["output_format"] is BillReading
    assert seen["model"] == "claude-opus-5-5"


def test_ollama_backend_parses_local_reply_and_rejects_cloud_models() -> None:
    reading = rule_reader(GAS)
    sent = {}

    def post(payload):
        sent.update(payload)
        content = reading.model_dump_json()
        return {"message": {"content": content}, "prompt_eval_count": 3, "eval_count": 4}

    result, usage = ollama_backend("local:1b", post=post)("prompt", BillReading)

    assert result == reading and usage.input_tokens == 3
    assert sent["format"] == BillReading.model_json_schema()
    assert sent["options"]["temperature"] == 0
    with pytest.raises(ValueError, match="cloud"):
        ollama_backend("big-model:cloud")


def test_model_mistakes_seen_in_local_runs_are_handled() -> None:
    reading = rule_reader(GAS).model_copy(
        update={
            "energy_kwh": Quoted(raw="10.640,00 kWh", quote="Abgerechnete Energie: 10.640,00 kWh"),
            "zustandszahl": Quoted(raw="1.234,56", quote="Rechnungsbetrag: 1.234,56 EUR"),
            "energy_basis": "heizwert",
            "energy_basis_quote": "Brennwert: 11,200 kWh/m3",
        }
    )
    fields = {f.name: f for f in to_extraction(reading, "doc", GAS, model="m").fields}

    assert fields["energy_kwh"].status == FieldStatus.OK and fields["energy_kwh"].value == 10640
    assert fields["zustandszahl"].status == FieldStatus.UNGROUNDED
    assert fields["energy_basis"].status == FieldStatus.UNGROUNDED
