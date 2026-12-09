"""Locally redact sensitive text and barcodes from PDF and image documents."""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import tempfile
import webbrowser
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

Rect = tuple[float, float, float, float]

EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
IBAN_RE = re.compile(r"(?i)\b[A-Z]{2}\s?\d{2}(?:[\s-]?[A-Z0-9]){11,30}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+|00)?[0-9][0-9()\s./-]{6,}[0-9](?!\w)")
POSTAL_ADDRESS_RE = re.compile(
    r"(?i)\b\d{5}\s+[A-ZÄÖÜ][A-ZÄÖÜa-zäöüß-]+"
)
STREET_RE = re.compile(
    r"(?i)(?:straße|strasse|str\.|street|road|weg|allee|platz|lane|avenue|ave\.|"
    r"boulevard|blvd\.)\b"
)
ADDRESS_LABEL_RE = re.compile(r"(?i)\b(?:address|anschrift|adresse)\b")
IDENTIFIER_LABEL_RE = re.compile(
    r"(?i)\b(?:customer|contract|account|client|meter|kund(?:en)?|vertrags?|"
    r"zähler|zaehler)\s*(?:number|no\.?|nr\.?|nummer|id|#)\b"
)
NAME_LABEL_RE = re.compile(
    r"(?i)(?:\b(?:name|account holder|recipient|holder)\s*[:#]?\s*"
    r"[^\W\d_][\w-]*(?:\s+[^\W\d_][\w-]*)*|"
    r"\bcustomer(?!\s*(?:number|no\.?|nr\.?|id|#))\s*[:#]?\s*"
    r"[^\W\d_][\w-]*(?:\s+[^\W\d_][\w-]*)*|"
    r"\b(?:herr|frau|mr\.?|mrs\.?|ms\.?)\s+[^\W\d_][\w-]+)"
)

IMAGE_FORMATS = {
    ".bmp": "BMP",
    ".jpeg": "JPEG",
    ".jpg": "JPEG",
    ".png": "PNG",
    ".tif": "TIFF",
    ".tiff": "TIFF",
}


@dataclass(frozen=True)
class OcrLine:
    text: str
    rect: Rect


def _require_tools():
    try:
        import pypdfium2 as pdfium
        import pytesseract
        import zxingcpp
        from PIL import Image, ImageDraw
    except ImportError as error:
        raise RuntimeError(
            'Install local redaction packages with: python -m pip install -e ".[redact]"'
        ) from error

    if shutil.which("tesseract") is None:
        raise RuntimeError(
            "Tesseract OCR is required and must be installed locally (for example: brew install "
            "tesseract). Redaction does not send files to a service."
        )
    languages = set(pytesseract.get_languages(config=""))
    missing_languages = {"eng", "deu"} - languages
    if missing_languages:
        missing = ", ".join(sorted(missing_languages))
        raise RuntimeError(
            f"Tesseract language data is missing: {missing}. Install English and German data "
            "(for example: brew install tesseract-lang)."
        )
    return pdfium, pytesseract, zxingcpp, Image, ImageDraw


def _ocr_lines(data: dict[str, list[object]]) -> list[OcrLine]:
    grouped: dict[tuple[object, ...], list[tuple[str, Rect]]] = defaultdict(list)
    keys = ("page_num", "block_num", "par_num", "line_num")
    for index, raw_text in enumerate(data.get("text", [])):
        text = str(raw_text).strip()
        if not text:
            continue
        confidence = data.get("conf", [])
        if confidence and float(confidence[index]) < 0:
            continue
        x = float(data["left"][index])
        y = float(data["top"][index])
        width = float(data["width"][index])
        height = float(data["height"][index])
        key = tuple(data[key_name][index] for key_name in keys)
        grouped[key].append((text, (x, y, x + width, y + height)))

    lines: list[OcrLine] = []
    for words in grouped.values():
        left = min(rect[0] for _, rect in words)
        top = min(rect[1] for _, rect in words)
        right = max(rect[2] for _, rect in words)
        bottom = max(rect[3] for _, rect in words)
        lines.append(OcrLine(" ".join(word for word, _ in words), (left, top, right, bottom)))
    return lines


def _line_categories(text: str, terms: tuple[str, ...]) -> set[str]:
    categories: set[str] = set()
    if EMAIL_RE.search(text):
        categories.add("email")
    has_iban = IBAN_RE.search(text) is not None
    has_identifier_label = IDENTIFIER_LABEL_RE.search(text) is not None
    if has_iban:
        categories.add("iban")
    if PHONE_RE.search(text) and not (has_iban or has_identifier_label):
        categories.add("phone")
    if has_identifier_label:
        categories.add("customer_or_contract_number")
    if NAME_LABEL_RE.search(text):
        categories.add("name")
    if ADDRESS_LABEL_RE.search(text) or POSTAL_ADDRESS_RE.search(text) or STREET_RE.search(text):
        categories.add("address")
    if any(term.casefold() in text.casefold() for term in terms):
        categories.add("user_supplied_term")
    return categories


def _redact_image(
    image,
    *,
    pytesseract,
    zxingcpp,
    ImageDraw,
    terms: tuple[str, ...],
) -> tuple[object, Counter[str], int]:
    data = pytesseract.image_to_data(
        image,
        output_type=pytesseract.Output.DICT,
        lang="eng+deu",
    )
    lines = _ocr_lines(data)
    categories = Counter()
    sensitive: list[tuple[Rect, set[str]]] = []

    for index, line in enumerate(lines):
        found = _line_categories(line.text, terms)
        if found:
            sensitive.append((line.rect, found))
        if ADDRESS_LABEL_RE.search(line.text):
            for following_line in lines[index + 1 : index + 3]:
                sensitive.append((following_line.rect, {"address"}))

    for barcode in zxingcpp.read_barcodes(image):
        position = barcode.position
        points = (
            position.top_left,
            position.top_right,
            position.bottom_left,
            position.bottom_right,
        )
        sensitive.append(
            (
                (
                    min(point.x for point in points),
                    min(point.y for point in points),
                    max(point.x for point in points),
                    max(point.y for point in points),
                ),
                {"barcode_or_qr"},
            )
        )

    draw = ImageDraw.Draw(image)
    width, height = image.size
    for rect, found in sensitive:
        categories.update(found)
        padding = max(2, math.ceil((rect[3] - rect[1]) * 0.2))
        left = max(0, math.floor(rect[0] - padding))
        top = max(0, math.floor(rect[1] - padding))
        right = min(width - 1, math.ceil(rect[2] + padding))
        bottom = min(height - 1, math.ceil(rect[3] + padding))
        draw.rectangle((left, top, right, bottom), fill=(0, 0, 0))
    return image, categories, len(sensitive)


def _load_pages(input_path: Path, *, pdfium, Image) -> tuple[list[object], str]:
    if input_path.suffix.casefold() == ".pdf":
        document = pdfium.PdfDocument(str(input_path))
        try:
            if len(document) == 0:
                raise ValueError(f"PDF contains no pages: {input_path.name}")
            images = [page.render(scale=3).to_pil().convert("RGB") for page in document]
        finally:
            document.close()
        return images, "PDF"

    if input_path.suffix.casefold() not in IMAGE_FORMATS:
        raise ValueError("input must be a PDF or BMP, JPEG, PNG, or TIFF image")
    with Image.open(input_path) as source:
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError("animated or multi-frame images are not supported")
        return [source.convert("RGB")], "image"


def _encode_images(images: list[object], file_format: str) -> bytes:
    output = io.BytesIO()
    if file_format == "PDF":
        images[0].save(
            output,
            format="PDF",
            save_all=True,
            append_images=images[1:],
            resolution=216,
        )
    else:
        images[0].save(output, format=file_format)
    return output.getvalue()


def redact_file(
    input_path: Path,
    output_path: Path,
    *,
    terms: tuple[str, ...] = (),
    confirm: Callable[[Path, int], bool],
    show_preview: Callable[[Path], None],
    log_path: Path | None = None,
) -> Path | None:
    """Preview and redact a local PDF/image; output is written only after confirmation."""
    input_path = Path(input_path).expanduser().resolve(strict=True)
    raw_output_path = Path(output_path).expanduser()
    if raw_output_path.is_symlink():
        raise ValueError("output path must not be a symlink")
    output_path = raw_output_path.resolve()
    if input_path == output_path:
        raise ValueError("input and output paths must differ")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {output_path}")
    normalized_terms = tuple(term.strip() for term in terms)
    if any(not term for term in normalized_terms):
        raise ValueError("user-supplied terms must not be empty")
    if input_path.suffix.casefold() == ".pdf":
        output_format = "PDF"
    else:
        try:
            output_format = IMAGE_FORMATS[input_path.suffix.casefold()]
        except KeyError as error:
            raise ValueError("output must use a supported input image format") from error
    if input_path.suffix.casefold() == ".pdf" and output_path.suffix.casefold() != ".pdf":
        raise ValueError("PDF input requires a PDF output")
    if input_path.suffix.casefold() != output_path.suffix.casefold():
        raise ValueError("use the same file extension for input and output")

    pdfium, pytesseract, zxingcpp, Image, ImageDraw = _require_tools()
    images, source_kind = _load_pages(input_path, pdfium=pdfium, Image=Image)
    counts: Counter[str] = Counter()
    region_count = 0
    redacted_images = []
    for image in images:
        redacted, page_counts, page_region_count = _redact_image(
            image,
            pytesseract=pytesseract,
            zxingcpp=zxingcpp,
            ImageDraw=ImageDraw,
            terms=normalized_terms,
        )
        redacted_images.append(redacted)
        counts.update(page_counts)
        region_count += page_region_count

    with tempfile.TemporaryDirectory(prefix="carboncrew-redact-preview-") as temp_dir:
        preview_path = Path(temp_dir) / "preview.pdf"
        preview_path.write_bytes(_encode_images(redacted_images, "PDF"))
        show_preview(preview_path)
        if not confirm(preview_path, region_count):
            return None

    output_path.parent.mkdir(parents=True, exist_ok=True)
    encoded_output = _encode_images(redacted_images, output_format)
    final_log = (
        Path(log_path).expanduser()
        if log_path is not None
        else output_path.with_name(output_path.name + ".redaction.json")
    )
    if final_log.is_symlink():
        raise ValueError("redaction log path must not be a symlink")
    final_log = final_log.resolve()
    if final_log in {input_path, output_path}:
        raise ValueError("redaction log path must differ from input and output")
    if final_log.exists():
        raise FileExistsError(f"refusing to overwrite existing redaction log: {final_log}")
    final_log.parent.mkdir(parents=True, exist_ok=True)
    log_record = {
        "created_at": datetime.now(UTC).isoformat(),
        "source_kind": source_kind,
        "page_count": len(images),
        "redacted_region_count": region_count,
        "category_counts": dict(sorted(counts.items())),
        "user_supplied_term_count": len(normalized_terms),
        "output_format": output_format,
        "preview_confirmed": True,
        "raw_values_logged": False,
    }
    created_output = False
    created_log = False
    try:
        with output_path.open("xb") as output_file:
            created_output = True
            output_file.write(encoded_output)
        with final_log.open("x", encoding="utf-8") as log_file:
            created_log = True
            log_file.write(json.dumps(log_record, indent=2, sort_keys=True) + "\n")
    except OSError:
        if created_output:
            output_path.unlink(missing_ok=True)
        if created_log:
            final_log.unlink(missing_ok=True)
        raise
    return output_path


def _open_preview(preview_path: Path) -> None:
    print(f"Review this local preview before confirming: {preview_path}")
    webbrowser.open(preview_path.as_uri())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Local PDF or image; never uploaded")
    parser.add_argument("--output", type=Path, help="Redacted output path (must not already exist)")
    parser.add_argument("--terms-file", type=Path, help="Local UTF-8 file, one extra term per line")
    parser.add_argument("--log", type=Path, help="Redaction log path")
    args = parser.parse_args()

    input_path = args.input
    output_path = args.output or input_path.with_name(
        f"{input_path.stem}.redacted{input_path.suffix}"
    )
    terms = ()
    if args.terms_file:
        terms = tuple(
            line.strip()
            for line in args.terms_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    answer = redact_file(
        input_path,
        output_path,
        terms=terms,
        confirm=lambda preview, count: input(
            f"Preview ready ({count} redaction regions). Write the redacted copy? [y/N] "
        )
        .strip()
        .casefold()
        == "y",
        show_preview=_open_preview,
        log_path=args.log,
    )
    if answer is None:
        print("Redaction cancelled; no output was written.")
    else:
        print(f"Redacted copy written locally: {answer}")


if __name__ == "__main__":
    main()
