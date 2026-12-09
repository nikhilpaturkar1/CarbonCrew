from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from tools import redact


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Email: person@example.invalid", "email"),
        ("IBAN DE89 3704 0044 0532 0130 00", "iban"),
        ("Phone: +49 511 12345678", "phone"),
        ("Customer number: ACCT-1842", "customer_or_contract_number"),
        ("Name: Fictional Person", "name"),
        ("Musterstraße 4", "address"),
        ("30159 Hannover", "address"),
    ],
)
def test_detects_common_sensitive_line_categories(text: str, expected: str) -> None:
    assert expected in redact._line_categories(text, ())


def test_customer_numbers_are_not_classified_as_names_or_phones() -> None:
    categories = redact._line_categories("Customer number: ACCT-1842", ())

    assert categories == {"customer_or_contract_number"}


def test_detects_user_supplied_term_case_insensitively() -> None:
    assert redact._line_categories("Account: SAMPLE-42", ("sample-42",)) == {
        "user_supplied_term"
    }


def test_redacts_sensitive_text_and_barcode_regions() -> None:
    class FakeImage:
        size = (200, 80)

    class FakeDraw:
        def __init__(self):
            self.rectangles = []

        def rectangle(self, bounds, *, fill):
            self.rectangles.append((bounds, fill))

    class FakeImageDraw:
        @staticmethod
        def Draw(image):
            return draw

    class FakeOcr:
        class Output:
            DICT = object()

        @staticmethod
        def image_to_data(image, **kwargs):
            assert kwargs["lang"] == "eng+deu"
            return {
                "text": ["Name:", "Alice"],
                "conf": ["90", "90"],
                "left": [10, 70],
                "top": [10, 10],
                "width": [50, 45],
                "height": [12, 12],
                "page_num": [1, 1],
                "block_num": [1, 1],
                "par_num": [1, 1],
                "line_num": [1, 1],
            }

    class Point:
        def __init__(self, x, y):
            self.x = x
            self.y = y

    class Position:
        top_left = Point(120, 20)
        top_right = Point(160, 20)
        bottom_left = Point(120, 60)
        bottom_right = Point(160, 60)

    class Barcode:
        position = Position()

    class FakeBarcodeReader:
        @staticmethod
        def read_barcodes(image):
            return [Barcode()]

    draw = FakeDraw()
    image = FakeImage()
    redacted, counts, regions = redact._redact_image(
        image,
        pytesseract=FakeOcr,
        zxingcpp=FakeBarcodeReader,
        ImageDraw=FakeImageDraw,
        terms=(),
    )

    assert redacted is image
    assert counts == {"name": 1, "barcode_or_qr": 1}
    assert regions == 2
    assert draw.rectangles == [
        ((7, 7, 118, 25), (0, 0, 0)),
        ((112, 12, 168, 68), (0, 0, 0)),
    ]


def test_ocr_words_are_grouped_by_line_with_bounding_boxes() -> None:
    data = {
        "text": ["Name:", "Fictional", "Person", "email@example.invalid"],
        "conf": ["90", "90", "90", "90"],
        "left": [1, 50, 110, 1],
        "top": [2, 2, 2, 30],
        "width": [40, 55, 45, 180],
        "height": [12, 12, 12, 12],
        "page_num": [1, 1, 1, 1],
        "block_num": [1, 1, 1, 1],
        "par_num": [1, 1, 1, 1],
        "line_num": [1, 1, 1, 2],
    }

    lines = redact._ocr_lines(data)

    assert lines[0].text == "Name: Fictional Person"
    assert lines[0].rect == (1, 2, 155, 14)
    assert lines[1].text == "email@example.invalid"


def test_cancelled_preview_writes_neither_copy_nor_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(b"synthetic source")
    output = tmp_path / "redacted.png"
    preview_paths = []
    image = object()

    monkeypatch.setattr(redact, "_require_tools", lambda: (None, None, None, None, None))
    monkeypatch.setattr(redact, "_load_pages", lambda *args, **kwargs: ([image], "image"))
    monkeypatch.setattr(
        redact,
        "_redact_image",
        lambda *args, **kwargs: (image, Counter({"email": 1}), 1),
    )
    monkeypatch.setattr(redact, "_encode_images", lambda images, fmt: b"preview-redacted")

    def show_preview(path: Path) -> None:
        assert path.is_file()
        preview_paths.append(path)

    result = redact.redact_file(
        source,
        output,
        terms=("secret",),
        confirm=lambda path, count: False,
        show_preview=show_preview,
    )

    assert result is None
    assert len(preview_paths) == 1
    assert not output.exists()
    assert not list(tmp_path.glob("*.redaction.json"))


def test_confirmed_redaction_writes_copy_and_non_sensitive_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(b"synthetic source")
    output = tmp_path / "redacted.png"
    image = object()

    monkeypatch.setattr(redact, "_require_tools", lambda: (None, None, None, None, None))
    monkeypatch.setattr(redact, "_load_pages", lambda *args, **kwargs: ([image], "image"))
    monkeypatch.setattr(
        redact,
        "_redact_image",
        lambda *args, **kwargs: (image, Counter({"email": 1, "barcode_or_qr": 1}), 2),
    )
    monkeypatch.setattr(redact, "_encode_images", lambda images, fmt: b"redacted-copy")

    result = redact.redact_file(
        source,
        output,
        terms=("private@example.invalid",),
        confirm=lambda preview, count: count == 2,
        show_preview=lambda preview: None,
    )

    assert result == output
    assert output.read_bytes() == b"redacted-copy"
    log_path = output.with_name(output.name + ".redaction.json")
    log = json.loads(log_path.read_text(encoding="utf-8"))
    assert log["preview_confirmed"] is True
    assert log["redacted_region_count"] == 2
    assert log["category_counts"] == {"barcode_or_qr": 1, "email": 1}
    assert log["user_supplied_term_count"] == 1
    assert "private@example.invalid" not in log_path.read_text(encoding="utf-8")
    assert log["raw_values_logged"] is False


def test_refuses_to_overwrite_existing_output(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(b"synthetic")
    output = tmp_path / "redacted.png"
    output.write_bytes(b"existing")

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        redact.redact_file(
            source,
            output,
            confirm=lambda preview, count: True,
            show_preview=lambda preview: None,
        )

    assert output.read_bytes() == b"existing"


def test_refuses_image_output_with_a_different_extension(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(b"synthetic")

    with pytest.raises(ValueError, match="same file extension"):
        redact.redact_file(
            source,
            tmp_path / "redacted.jpg",
            confirm=lambda preview, count: True,
            show_preview=lambda preview: None,
        )
