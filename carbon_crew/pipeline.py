"""Run the electricity/gas slice: document text (PDF or OCR) -> reading -> grounding -> calculation -> score."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from carbon_crew.calc import Result, calculate
from carbon_crew.extract import (
    Reader,
    llm_reader,
    load_readings,
    replay_reader,
    rule_reader,
    sections_of,
    to_extraction,
)
from carbon_crew.factors import load_factors
from carbon_crew.llm import LLMClient
from carbon_crew.ocr import SUPPORTED_SUFFIXES, OcrUnavailable, document_text, pdf_text_layer
from carbon_crew.schemas import Extraction
from eval.report import evaluate, render_markdown

ROOT = Path(__file__).resolve().parents[1]
FACTORS = ROOT / "knowledge/factors/factors_v2.1.csv"
BILL_TYPES = ("electricity_bill", "gas_bill_m3", "gas_bill_kwh")
SCORED = (
    "period_start",
    "period_end",
    "consumption_kwh",
    "energy_kwh",
    "gas_volume_m3",
    "conversion_kwh_per_m3",
)


def pdf_text(path: Path) -> str:
    """Return the PDF's text layer only (kept for callers that do not want OCR)."""
    return pdf_text_layer(path)


def _record(doc_id: str, source_type: str, fields: list[dict]) -> str:
    return json.dumps({"doc_id": doc_id, "source_type": source_type, "fields": fields}, indent=2)


def run(
    input_dir: Path,
    out_dir: Path,
    *,
    reader: Reader,
    model: str,
    source_type: str,
    use_ocr: bool = True,
) -> dict:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"output directory is not empty: {out_dir}")
    factors = {factor.factor_id: factor for factor in load_factors(FACTORS)}
    labels_dir, preds_dir = out_dir / "labels", out_dir / "preds"
    labels_dir.mkdir(parents=True)
    preds_dir.mkdir()

    documents, skipped_scans, labelled, files_processed = [], [], 0, 0
    paths = sorted(p for p in input_dir.rglob("*") if p.suffix.casefold() in SUPPORTED_SUFFIXES)
    stems = [p.stem for p in paths]
    for pdf in paths:
        # Use the file name, or the relative path when several files share a name.
        doc_id = pdf.stem if stems.count(pdf.stem) == 1 else "__".join(
            pdf.relative_to(input_dir).with_suffix("").parts
        )
        label_path = pdf.with_suffix(".json")
        label = json.loads(label_path.read_text("utf-8")) if label_path.is_file() else None
        if label and label.get("doc_type") and label["doc_type"] not in BILL_TYPES:
            continue
        if label and label.get("source_type", source_type) != source_type:
            raise ValueError(f"{label_path.name} is not source_type={source_type}")
        if pdf.suffix.casefold() != ".pdf" and pdf.with_suffix(".pdf").exists():
            continue  # an image rendered beside a PDF of the same document
        try:
            text, text_source = document_text(pdf, use_ocr=use_ocr)
        except OcrUnavailable:
            text, text_source = "", "none"
        if not text.strip():
            skipped_scans.append(doc_id)
            continue

        files_processed += 1
        try:
            sections = sections_of(reader(text))
            failure = None if sections else "reader returned nothing"
        except Exception as error:  # noqa: BLE001 - count a bad reading as missed, keep going
            sections, failure = [], f"reader failed: {type(error).__name__}"

        parts: list[tuple[str, Extraction | None, Result]] = []
        if failure:
            parts.append((doc_id, None, Result(None, (failure,))))
        kinds = [section.kind for section in sections]
        for index, section in enumerate(sections, 1):
            # One entry per energy type when a file bills several, e.g. "...#electricity".
            part_id = doc_id
            if len(sections) > 1:
                part_id = f"{doc_id}#{section.kind}"
                if kinds.count(section.kind) > 1:
                    part_id += f"-{index}"
            try:
                extraction = to_extraction(section, part_id, text, model=model)
                result = calculate(extraction, factors)
            except Exception as error:  # noqa: BLE001
                extraction, result = None, Result(None, (f"reader failed: {type(error).__name__}",))
            parts.append((part_id, extraction, result))

        for part_id, extraction, result in parts:
            if extraction is None:
                extraction = Extraction(doc_id=part_id, fields=[], model=model, prompt_version="-")
            entry = {
                "doc_id": part_id,
                "file": str(pdf.relative_to(input_dir)),
                "text_source": text_source,
                "fields": [field.model_dump(mode="json") for field in extraction.fields],
                "review_reasons": list(result.review_reasons),
                "notes": list(result.notes),
                "emission": None,
            }
            if result.emission:
                factor = factors[result.emission.factor_id]
                entry["emission"] = result.emission.model_dump(mode="json")
                entry["factor_source_url"] = factor.source_url
            documents.append(entry)

        if label and len(parts) == 1:
            labelled += 1
            keys = ("name", "value", "unit", "category")
            (labels_dir / f"{doc_id}.json").write_text(
                _record(doc_id, source_type,
                        [{k: f[k] for k in keys} for f in label["fields"] if f["name"] in SCORED])
            )
            (preds_dir / f"{doc_id}.json").write_text(
                _record(doc_id, source_type,
                        [{k: f[k] for k in keys} for f in entry["fields"] if f["name"] in SCORED])
            )

    summary = {
        "reader": model,
        "source_type": source_type,
        "files_processed": files_processed,
        "documents_processed": len(documents),
        "documents_with_emission": sum(d["emission"] is not None for d in documents),
        "documents_for_review": sum(d["emission"] is None for d in documents),
        "documents_via_ocr": sum(d["text_source"] == "ocr" for d in documents),
        "documents_skipped_no_text": len(skipped_scans),
        "documents_scored": labelled,
    }
    (out_dir / "results.json").write_text(
        json.dumps({"summary": summary, "documents": documents, "skipped": skipped_scans},
                   indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if labelled:
        (out_dir / "accuracy.md").write_text(
            render_markdown(evaluate(out_dir, tolerance=0.001), tolerance=0.001), encoding="utf-8"
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="new or empty output directory")
    parser.add_argument("--source-type", choices=("real", "public", "synthetic"), required=True)
    parser.add_argument("--reader", choices=("rules", "ollama", "claude", "replay"), default="rules")
    parser.add_argument("--readings", type=Path, help="saved readings JSON for --reader replay")
    parser.add_argument("--model", default="qwen3.5:9b", help="local model for --reader ollama")
    parser.add_argument("--no-ocr", action="store_true", help="skip documents without a text layer")
    parser.add_argument(
        "--redacted",
        action="store_true",
        help="confirm real documents were redacted and hand-checked before an external call",
    )
    args = parser.parse_args()

    if args.reader == "claude":
        if args.source_type == "real" and not args.redacted:
            parser.error("real documents need --redacted before text is sent to an external API")
        from carbon_crew.claude_backend import DEFAULT_MODEL, claude_backend

        client = LLMClient(
            claude_backend(),
            model=DEFAULT_MODEL,
            cache_dir=ROOT / ".cache/llm",
            usage_log_path=ROOT / "runs/token_usage.jsonl",
        )
        reader, model = llm_reader(client), DEFAULT_MODEL
    elif args.reader == "ollama":
        from carbon_crew.ollama_backend import ollama_backend

        client = LLMClient(
            ollama_backend(args.model),
            model=f"ollama/{args.model}",
            cache_dir=ROOT / ".cache/llm",
            usage_log_path=ROOT / "runs/token_usage.jsonl",
        )
        reader, model = llm_reader(client), f"ollama/{args.model}"
    elif args.reader == "replay":
        if args.readings is None:
            parser.error("--reader replay needs --readings")
        model, readings = load_readings(args.readings)
        reader = replay_reader(readings)
    else:
        reader, model = rule_reader, "rules-baseline"

    summary = run(
        args.input_dir,
        args.out,
        reader=reader,
        model=model,
        source_type=args.source_type,
        use_ocr=not args.no_ocr,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
