"""Compare labeled JSON fields with predictions and render a Markdown report."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Metric:
    correct: int
    total: int

    @property
    def accuracy(self) -> float | None:
        return self.correct / self.total if self.total else None


@dataclass(frozen=True)
class Mismatch:
    doc_id: str
    field: str
    issue: str
    expected: Any
    actual: Any


@dataclass(frozen=True)
class Evaluation:
    per_field: dict[str, Metric]
    per_category: dict[str, Metric]
    per_source_type: dict[str, Metric]
    mismatches: tuple[Mismatch, ...]


def _read_record(path: Path) -> dict[str, Any]:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"could not read JSON record {path}: {error}") from error
    if not isinstance(record, dict):
        raise TypeError(f"expected a JSON object in {path}")
    if not isinstance(record.get("doc_id"), str):
        raise TypeError(f"expected a string 'doc_id' in {path}")
    if record.get("source_type") not in {"real", "public", "synthetic"}:
        raise ValueError(f"invalid or missing 'source_type' in {path}")
    if not isinstance(record.get("fields"), list):
        raise TypeError(f"expected a 'fields' array in {path}")
    return record


def _field_map(record: dict[str, Any], path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    fields: dict[tuple[str, str], dict[str, Any]] = {}
    for item in record["fields"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise TypeError(f"each field in {path} must be an object with a string name")
        if "value" not in item:
            raise ValueError(f"each field in {path} must contain a 'value'")
        name = item["name"]
        category = item.get("category")
        if not isinstance(category, str):
            raise TypeError(f"field category must be a string in {path}")
        key = (name, category)
        if key in fields:
            raise ValueError(f"duplicate field {name!r} in category {category!r} in {path}")
        fields[key] = item
    return fields


def _same_value(expected: Any, actual: Any, tolerance: float) -> bool:
    numeric_types = (int, float)
    if (
        isinstance(expected, numeric_types)
        and not isinstance(expected, bool)
        and isinstance(actual, numeric_types)
        and not isinstance(actual, bool)
    ):
        return math.isclose(expected, actual, rel_tol=0.0, abs_tol=tolerance)
    return expected == actual


def _record_pair(label_path: Path, root: Path) -> tuple[dict[str, Any], Path]:
    label_parts = label_path.relative_to(root).parts
    if "labels" not in label_parts:
        raise ValueError(f"label path must include a 'labels' directory: {label_path}")
    index = label_parts.index("labels")
    prediction_parts = (*label_parts[:index], "preds", *label_parts[index + 1 :])
    return _read_record(label_path), root.joinpath(*prediction_parts)


def evaluate(data_dir: Path, *, tolerance: float = 0.0) -> Evaluation:
    """Evaluate every labels/*.json file against its paired preds/*.json file."""
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be a finite, non-negative number")

    root = Path(data_dir)
    field_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    category_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    source_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    mismatches: list[Mismatch] = []
    label_paths = sorted(path for path in root.rglob("*.json") if path.parent.name == "labels")
    paired_prediction_paths: set[Path] = set()

    for label_path in label_paths:
        label, prediction_path = _record_pair(label_path, root)
        doc_id = str(label.get("doc_id", label_path.stem))
        source_type = str(label.get("source_type", "unknown"))
        expected_fields = _field_map(label, label_path)
        paired_prediction_paths.add(prediction_path.resolve())

        if not prediction_path.is_file():
            actual_fields: dict[tuple[str, str], dict[str, Any]] = {}
            mismatches.append(
                Mismatch(doc_id, "*", "missing_prediction_file", "present", "missing")
            )
        else:
            prediction = _read_record(prediction_path)
            actual_fields = _field_map(prediction, prediction_path)
            if prediction.get("doc_id", prediction_path.stem) != label.get(
                "doc_id", label_path.stem
            ):
                mismatches.append(
                    Mismatch(
                        doc_id,
                        "*",
                        "document_id",
                        label.get("doc_id", label_path.stem),
                        prediction.get("doc_id", prediction_path.stem),
                    )
                )

        for key in sorted(expected_fields.keys() | actual_fields.keys()):
            name, category = key
            expected = expected_fields.get(key)
            actual = actual_fields.get(key)
            field_counts[name][1] += 1
            category_counts[category][1] += 1
            source_counts[source_type][1] += 1

            if expected is None:
                is_correct = False
                mismatches.append(Mismatch(doc_id, name, "unexpected_field", None, actual))
            elif actual is None:
                is_correct = False
                mismatches.append(Mismatch(doc_id, name, "missing_field", expected, None))
            else:
                same_unit = expected.get("unit") == actual.get("unit")
                same_value = _same_value(expected.get("value"), actual.get("value"), tolerance)
                is_correct = same_unit and same_value
                if not same_unit:
                    mismatches.append(
                        Mismatch(
                            doc_id,
                            name,
                            "unit",
                            expected.get("unit"),
                            actual.get("unit"),
                        )
                    )
                if not same_value:
                    mismatches.append(
                        Mismatch(
                            doc_id,
                            name,
                            "value",
                            expected.get("value"),
                            actual.get("value"),
                        )
                    )

            if is_correct:
                field_counts[name][0] += 1
                category_counts[category][0] += 1
                source_counts[source_type][0] += 1

    for prediction_path in sorted(
        path for path in root.rglob("*.json") if path.parent.name == "preds"
    ):
        if prediction_path.resolve() not in paired_prediction_paths:
            prediction = _read_record(prediction_path)
            mismatches.append(
                Mismatch(
                    str(prediction.get("doc_id", prediction_path.stem)),
                    "*",
                    "unexpected_prediction_file",
                    None,
                    str(prediction_path),
                )
            )

    def metrics(counts: dict[str, list[int]]) -> dict[str, Metric]:
        return {
            key: Metric(correct=values[0], total=values[1])
            for key, values in sorted(counts.items())
        }

    return Evaluation(
        per_field=metrics(field_counts),
        per_category=metrics(category_counts),
        per_source_type=metrics(source_counts),
        mismatches=tuple(mismatches),
    )


def _format_accuracy(metric: Metric) -> str:
    if metric.accuracy is None:
        return "n/a"
    return f"{metric.accuracy:.1%} ({metric.correct}/{metric.total})"


def _cell(value: Any) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return rendered.replace("|", "\\|").replace("\n", " ")


def render_markdown(result: Evaluation, *, tolerance: float) -> str:
    lines = [
        "# Evaluation report",
        "",
        f"Absolute numeric tolerance: `{tolerance}`. Units must match exactly.",
        "",
        "## Per-field accuracy",
        "",
        "| Field | Accuracy |",
        "|---|---:|",
    ]
    lines.extend(
        f"| `{key}` | {_format_accuracy(metric)} |" for key, metric in result.per_field.items()
    )
    if not result.per_field:
        lines.append("| _No labeled fields found_ | n/a |")

    lines.extend(["", "## Per-category accuracy", "", "| Category | Accuracy |", "|---|---:|"])
    lines.extend(
        f"| `{key}` | {_format_accuracy(metric)} |" for key, metric in result.per_category.items()
    )
    if not result.per_category:
        lines.append("| _No labeled fields found_ | n/a |")

    lines.extend(
        ["", "## Per-source-type accuracy", "", "| Source type | Accuracy |", "|---|---:|"]
    )
    lines.extend(
        f"| `{key}` | {_format_accuracy(metric)} |"
        for key, metric in result.per_source_type.items()
    )
    if not result.per_source_type:
        lines.append("| _No labeled fields found_ | n/a |")

    lines.extend(
        [
            "",
            "## Mismatches",
            "",
            "| Document | Field | Issue | Expected | Actual |",
            "|---|---|---|---|---|",
        ]
    )
    lines.extend(
        f"| `{item.doc_id}` | `{item.field}` | `{item.issue}` | "
        f"{_cell(item.expected)} | {_cell(item.actual)} |"
        for item in result.mismatches
    )
    if not result.mismatches:
        lines.append("| _None_ | | | | |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).parent / "examples" / "data",
        help="root containing **/labels/*.json and **/preds/*.json",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.0,
        help="absolute tolerance for numeric field values (default: 0)",
    )
    parser.add_argument("--output", type=Path, help="write the report to this file")
    args = parser.parse_args()

    report = render_markdown(
        evaluate(args.data_dir, tolerance=args.tolerance), tolerance=args.tolerance
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
