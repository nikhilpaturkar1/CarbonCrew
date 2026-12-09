import json
from pathlib import Path

import pytest

from carbon_crew import ocr
from carbon_crew.extract import rule_reader
from carbon_crew.pipeline import run
from synth.generate import generate_documents


def _one_bill(tmp_path: Path, *, scanned: bool) -> Path:
    paths = generate_documents(
        tmp_path / "docs", count=1, seed=3, scanned_fraction=1.0 if scanned else 0.0
    )
    return paths[0]


def test_text_layer_is_used_without_ocr(tmp_path: Path, monkeypatch) -> None:
    pdf = _one_bill(tmp_path, scanned=False)
    monkeypatch.setattr(ocr, "_ocr_images", lambda images: pytest.fail("OCR should not run"))

    text, source = ocr.document_text(pdf)

    assert source == "text-layer"
    assert "Electricity" in text or "Strom" in text


def test_scan_without_text_layer_goes_to_ocr(tmp_path: Path, monkeypatch) -> None:
    pdf = _one_bill(tmp_path, scanned=True)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "_ocr_images", lambda images: "Verbrauch 01.01.2025 - 31.12.2025: 12.345 kWh")

    text, source = ocr.document_text(pdf)

    assert (text, source) == ("Verbrauch 01.01.2025 - 31.12.2025: 12.345 kWh", "ocr")
    assert ocr.document_text(pdf, use_ocr=False) == ("", "none")


def test_unsupported_files_are_rejected(tmp_path: Path) -> None:
    note = tmp_path / "note.txt"
    note.write_text("hello")
    with pytest.raises(ValueError, match="unsupported"):
        ocr.document_text(note)


def test_pipeline_skips_scans_when_ocr_is_missing(tmp_path: Path, monkeypatch) -> None:
    pdf = _one_bill(tmp_path, scanned=True)
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)

    summary = run(pdf.parent.parent, tmp_path / "out", reader=rule_reader, model="rules",
                  source_type="synthetic")

    assert summary["documents_skipped_no_text"] == 1 and summary["documents_via_ocr"] == 0


@pytest.mark.skipif(not ocr.ocr_available(), reason="Tesseract is not installed")
def test_real_ocr_reads_a_scanned_synthetic_bill(tmp_path: Path) -> None:
    pdf = _one_bill(tmp_path, scanned=True)
    label = json.loads(pdf.with_suffix(".json").read_text())
    quote = next(f["source_quote"] for f in label["fields"] if f["name"] == "consumption_kwh")
    number = quote.split(":")[1].split()[0]

    text, source = ocr.document_text(pdf)

    assert source == "ocr"
    assert number in text


def test_page_choice_prefers_ocr_only_when_it_finds_clearly_more_numbers() -> None:
    explanation = "Hier sehen Sie Ihren Verbrauch."  # text layer of a brochure page, no numbers
    bill = "28.04.2022 - 31.12.2022 Arbeitspreis 1.437 kWh 26,98 Cent/kWh 387,70 EUR"

    assert ocr.choose_page_text(explanation, bill) == (bill, "ocr")
    assert ocr.choose_page_text(bill, bill) == (bill, "text-layer")
    assert ocr.choose_page_text(bill, None) == (bill, "text-layer")
