from __future__ import annotations

import json
from pathlib import Path

import pytest

from carbon_crew.schemas import Document, Extraction, SourceType
from synth.generate import build_document, format_number, generate_documents


def test_number_formatting_for_english_and_german() -> None:
    assert format_number(1234567.5, "en", 2) == "1,234,567.50"
    assert format_number(1234567.5, "de", 2) == "1.234.567,50"
    assert format_number(-12.5, "de", 1) == "-12,5"
    assert format_number(1200, "en", 0) == "1,200"
    with pytest.raises(ValueError, match="language"):
        format_number(1, "fr")


def test_seeded_ground_truth_validates_against_core_schemas() -> None:
    record = build_document(7, "gas_bill_m3", 42)
    repeated = build_document(7, "gas_bill_m3", 42)
    assert record.document.text == repeated.document.text
    assert record.extraction.model_dump(mode="json") == repeated.extraction.model_dump(mode="json")
    assert record.document.source_type == SourceType.SYNTHETIC
    assert record.extraction.period_start is not None
    assert record.extraction.period_end is not None
    assert record.extraction.period_start <= record.extraction.period_end
    assert all(field.source_quote in record.document.text for field in record.extraction.fields)

    document = Document.model_validate(record.document.model_dump(mode="json"))
    extraction = Extraction.model_validate(record.extraction.model_dump(mode="json"))
    fields = {field.name: field.value for field in extraction.fields}
    assert fields["energy_kwh"] == pytest.approx(
        fields["gas_volume_m3"] * fields["conversion_kwh_per_m3"], abs=0.01
    )
    assert document.doc_type == "gas_bill_m3"


def test_generator_writes_pdf_html_label_and_scan_contact_sheet(tmp_path: Path) -> None:
    output_dir = tmp_path / "synthetic"
    contact_sheet = tmp_path / "contact.png"
    paths = generate_documents(
        output_dir,
        count=1,
        seed=7,
        scanned_fraction=1,
        contact_sheet=contact_sheet,
    )

    assert len(paths) == 1
    assert paths[0].is_file() and paths[0].stat().st_size > 0
    source_html = paths[0].with_suffix(".html")
    assert source_html.is_file()
    source = source_html.read_text(encoding="utf-8")
    assert "FICTIONAL SAMPLE" in source or "FIKTIVES MUSTER" in source
    label = paths[0].with_suffix(".json")
    assert label.is_file()
    assert contact_sheet.is_file()
    contents = json.loads(label.read_text(encoding="utf-8"))
    document = Document.model_validate(contents["document"])
    extraction = Extraction.model_validate(
        {
            key: contents[key]
            for key in ("doc_id", "fields", "period_start", "period_end", "model", "prompt_version")
        }
    )
    assert document.source_type == SourceType.SYNTHETIC
    assert all(field.source_quote in document.text for field in extraction.fields)
    assert contents["rendering"]["scanned"] is True
    assert contents["rendering"]["rotation_degrees"] != 0
