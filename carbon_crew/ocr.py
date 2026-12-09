"""Get a document's text: the PDF text layer where it holds the content, otherwise local OCR.

Real bills often mix a text layer (explanations, footers) with the bill itself drawn as an
image or as vector shapes, so the choice is made page by page. OCR runs on this machine with
Tesseract (German and English); nothing is uploaded. Redacted copies from tools.redact are
images, so they always go through OCR.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
SUPPORTED_SUFFIXES = {".pdf", *IMAGE_SUFFIXES}
MIN_PAGE_DIGITS = 20  # a page with fewer digits in its text layer is checked with OCR
MIN_PAGE_PATHS = 1000  # vector shapes per page above which text may be drawn as outlines
RENDER_SCALE = 300 / 72  # render PDF pages at 300 dpi for OCR
LANGUAGES = "deu+eng"


class OcrUnavailable(RuntimeError):
    """Tesseract or its Python wrapper is not installed."""


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return shutil.which("tesseract") is not None


def _ocr_images(images) -> str:
    if not ocr_available():
        raise OcrUnavailable(
            'OCR needs Tesseract and pytesseract: brew install tesseract tesseract-lang; '
            'python -m pip install -e ".[ocr]"'
        )
    import pytesseract

    return "\n".join(pytesseract.image_to_string(image, lang=LANGUAGES) for image in images)


def pdf_text_layer(path: Path) -> str:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(path))
    try:
        return "\n".join(page.get_textpage().get_text_bounded() for page in document)
    finally:
        document.close()


def _digits(text: str) -> int:
    return len(re.findall(r"\d", text))


def _page_may_hide_text(page) -> bool:
    """True if the page has images, or so many vector shapes that text may be drawn as outlines."""
    from pypdfium2 import raw

    types = [obj.type for obj in page.get_objects()]
    return raw.FPDF_PAGEOBJ_IMAGE in types or types.count(raw.FPDF_PAGEOBJ_PATH) >= MIN_PAGE_PATHS


def choose_page_text(layer: str, ocr_text: str | None) -> tuple[str, str]:
    """Use OCR for a page when it finds clearly more numbers than the text layer."""
    if ocr_text is None:
        return layer, "text-layer"
    if _digits(ocr_text) > 1.5 * _digits(layer) + 10:
        return ocr_text, "ocr"
    return layer, "text-layer"


def _pdf_pages(path: Path, *, use_ocr: bool) -> list[tuple[str, str]]:
    import pypdfium2 as pdfium

    pages = []
    document = pdfium.PdfDocument(str(path))
    try:
        for page in document:
            layer = page.get_textpage().get_text_bounded()
            ocr_text = None
            if use_ocr and (_digits(layer) < MIN_PAGE_DIGITS or _page_may_hide_text(page)):
                image = page.render(scale=RENDER_SCALE).to_pil().convert("L")
                ocr_text = _ocr_images([image])
            pages.append(choose_page_text(layer, ocr_text))
    finally:
        document.close()
    return pages


def document_text(path: Path, *, use_ocr: bool = True) -> tuple[str, str]:
    """Return (text, source): source is "text-layer", "ocr", "mixed" or "none"."""
    path = Path(path)
    suffix = path.suffix.casefold()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"unsupported document type: {path.name}")
    if suffix == ".pdf":
        pages = _pdf_pages(path, use_ocr=use_ocr and ocr_available())
        if use_ocr and not ocr_available() and not any(_digits(text) for text, _ in pages):
            raise OcrUnavailable("this PDF has no usable text layer and OCR is not installed")
        text = "\n".join(text for text, _ in pages)
        if not text.strip():
            return "", "none"
        sources = {source for _, source in pages}
        return text, sources.pop() if len(sources) == 1 else "mixed"
    if not use_ocr:
        return "", "none"
    from PIL import Image

    with Image.open(path) as image:
        return _ocr_images([image.convert("L")]), "ocr"
