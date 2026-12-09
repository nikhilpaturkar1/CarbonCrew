from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from carbon_crew.calc import GAS_BRENNWERT, GAS_HEIZWERT, calculate
from carbon_crew.claude_backend import claude_backend
from carbon_crew.extract import (
    BillReading,
    Quoted,
    load_readings,
    replay_reader,
    rule_reader,
    sections_of,
    to_extraction,
)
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


def test_replay_reader_returns_saved_readings_and_rejects_unknown_text(tmp_path: Path) -> None:
    import json as _json

    from carbon_crew.extract import load_readings, replay_reader, text_key

    reading = rule_reader(GAS)
    saved = tmp_path / "readings.json"
    saved.write_text(_json.dumps({
        "reader": "test-reader",
        "documents": {text_key(GAS): {"doc": "gas", "reading": reading.model_dump(mode="json")}},
    }))
    name, readings = load_readings(saved)
    read = replay_reader(readings)

    assert name == "test-reader" and sections_of(read(GAS)) == [reading]
    with pytest.raises(KeyError):
        read("some other bill")


def test_real_bill_date_formats_parse_and_nonsense_does_not() -> None:
    assert parse_date("01.02.25").isoformat() == "2025-02-01"
    assert parse_date("08. März 2019").isoformat() == "2019-03-08"
    assert parse_date("31. Dez. 2020").isoformat() == "2020-12-31"
    assert parse_date("TT.MM.JJ") is None
    assert parse_date("08. Mittwoch 2019") is None
    assert parse_date("31.02.25") is None


ELEC_PARTS = """Stromrechnung
Abrechnungszeitraum 01.01.2025 bis 31.12.2025
01.01.2025 - 30.06.2025 Arbeitspreis 1.000 kWh 30,00 Cent/kWh 300,00 EUR
01.07.2025 - 31.12.2025 Arbeitspreis 2.000 kWh 30,00 Cent/kWh 600,00 EUR
31.12.2025 Zählerstand 13.000 kWh R
R = rechnerisch ermittelt
"""


def _parts_reading(**overrides) -> BillReading:
    line = "Abrechnungszeitraum 01.01.2025 bis 31.12.2025"
    values = {
        "kind": "electricity",
        "period_start": Quoted(raw="01.01.2025", quote=line),
        "period_end": Quoted(raw="31.12.2025", quote=line),
        "energy_kwh": None, "gas_volume_m3": None, "conversion_kwh_per_m3": None, "zustandszahl": None,
        "energy_basis": None, "energy_basis_quote": None,
        "energy_kwh_parts": [
            Quoted(raw="1.000", quote="01.01.2025 - 30.06.2025 Arbeitspreis 1.000 kWh 30,00 Cent/kWh 300,00 EUR"),
            Quoted(raw="2.000", quote="01.07.2025 - 31.12.2025 Arbeitspreis 2.000 kWh 30,00 Cent/kWh 600,00 EUR"),
        ],
    }
    values.update(overrides)
    return BillReading(**values)


def _calc(reading: BillReading):
    return calculate(to_extraction(reading, "doc", ELEC_PARTS, model="m"), FACTORS)


def test_sub_period_lines_are_added_in_code_when_no_total_is_printed() -> None:
    result = _calc(_parts_reading())

    assert result.emission.activity.quantity == 3000
    assert result.emission.activity.field_refs == ["consumption_kwh_part_1", "consumption_kwh_part_2"]
    assert any("sub-period lines" in note for note in result.notes)


def test_parts_must_match_a_printed_total_and_cannot_repeat() -> None:
    wrong_total = _parts_reading(energy_kwh=Quoted(
        raw="1.000", quote="01.01.2025 - 30.06.2025 Arbeitspreis 1.000 kWh 30,00 Cent/kWh 300,00 EUR"))
    assert "add up to 3000" in _calc(wrong_total).review_reasons[0]

    first = _parts_reading().energy_kwh_parts[0]
    repeated = _parts_reading(energy_kwh_parts=[first, first])
    assert "ungrounded" in _calc(repeated).review_reasons[0]


def test_estimated_reading_and_old_factor_year_keep_the_grade_below_a() -> None:
    from datetime import date

    from carbon_crew.evidence import grade, item_from

    reading = _parts_reading(estimated_readings=[Quoted(raw="R", quote="31.12.2025 Zählerstand 13.000 kWh R")])
    extraction = to_extraction(reading, "doc", ELEC_PARTS, model="m")
    result = calculate(extraction, FACTORS)
    assert any("estimated" in note for note in result.notes)

    item = item_from(extraction, result)
    graded = grade([item], date(2025, 1, 1), date(2025, 12, 31), expected=["electricity"])
    assert item.estimated and graded.overall == "B"
    assert graded.categories[0].estimated_readings == 1

    old = ELEC_PARTS.replace("2025", "2015")
    old_reading = BillReading.model_validate_json(_parts_reading().model_dump_json().replace("2025", "2015"))
    old_result = calculate(to_extraction(old_reading, "doc", old, model="m"), FACTORS)
    assert any(note.startswith("emission factor is for") for note in old_result.notes)


def test_meter_change_is_recorded_but_does_not_change_the_number() -> None:
    plain = _calc(_parts_reading())
    changed = _calc(_parts_reading(meter_change=Quoted(raw="R", quote="31.12.2025 Zählerstand 13.000 kWh R")))

    assert changed.emission.value_kgco2e == plain.emission.value_kgco2e
    assert "the meter was changed during the billing period" in changed.notes


def test_a_file_with_two_energy_types_gives_two_entries(tmp_path: Path) -> None:
    import json as _json

    from carbon_crew.extract import text_key
    from carbon_crew.ocr import document_text
    from carbon_crew.pipeline import run
    from synth.generate import generate_documents

    pdf = generate_documents(tmp_path / "docs", count=1, seed=3, scanned_fraction=0.0)[0]
    text, _ = document_text(pdf)
    section = rule_reader(text).model_dump(mode="json")
    saved = tmp_path / "readings.json"
    saved.write_text(_json.dumps({"reader": "r", "documents": {
        text_key(text): {"doc": "x", "sections": [section, dict(section, kind="gas")]}}}))
    _, readings = load_readings(saved)

    summary = run(pdf.parent.parent, tmp_path / "out", reader=replay_reader(readings), model="r",
                  source_type="synthetic")
    docs = _json.loads((tmp_path / "out/results.json").read_text())["documents"]

    assert summary["files_processed"] == 1 and summary["documents_processed"] == 2
    assert [d["doc_id"].split("#")[1] for d in docs] == ["electricity", "gas"]
