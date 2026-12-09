import json
import subprocess
import sys
from pathlib import Path

import pytest

from eval.inject import (
    CORRUPTIONS,
    ValidatorCase,
    inject_corruption,
    score_validator,
)
from eval.report import evaluate, render_markdown

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DATA = PROJECT_ROOT / "eval" / "examples" / "data"


def test_bundled_examples_report_field_category_and_source_accuracy() -> None:
    result = evaluate(SAMPLE_DATA)

    assert result.per_field["electricity_consumption"].accuracy == 1
    assert result.per_field["flight_distance"].accuracy == 0
    assert result.per_category["energy"].total == 1
    assert result.per_source_type["synthetic"].total == 3
    assert any(item.issue == "unit" for item in result.mismatches)
    report = render_markdown(result, tolerance=0)
    assert "Per-source-type accuracy" in report
    assert "example-travel" in report


def test_numeric_tolerance_and_missing_fields_are_handled(tmp_path: Path) -> None:
    root = tmp_path / "data" / "synthetic"
    labels = root / "labels"
    preds = root / "preds"
    labels.mkdir(parents=True)
    preds.mkdir()
    label = {
        "doc_id": "tolerated",
        "source_type": "public",
        "fields": [{"name": "energy", "category": "energy", "value": 10, "unit": "kWh"}],
    }
    pred = {
        **label,
        "fields": [{"name": "energy", "category": "energy", "value": 10.05, "unit": "kWh"}],
    }
    (labels / "sample.json").write_text(json.dumps(label))
    (preds / "sample.json").write_text(json.dumps(pred))

    assert evaluate(tmp_path / "data", tolerance=0.1).per_field["energy"].accuracy == 1
    assert evaluate(tmp_path / "data", tolerance=0.01).per_field["energy"].accuracy == 0


def test_all_labeled_corruptions_change_only_a_copy() -> None:
    correct = {
        "period_start": "2024-01-01",
        "period_end": "2024-12-31",
        "fields": [
            {"name": "electricity", "value": 100, "unit": "kWh"},
            {"name": "line_item_1", "value": 40, "unit": "kWh"},
            {"name": "line_item_2", "value": 60, "unit": "kWh"},
            {"name": "energy_total", "value": 100, "unit": "kWh"},
        ],
    }
    results = {name: inject_corruption(correct, name) for name in CORRUPTIONS}

    assert set(results) == set(CORRUPTIONS)
    assert results["unit_swap"].extraction["fields"][0]["unit"] == "MWh"
    assert results["extra_zero"].extraction["fields"][0]["value"] == 1000
    assert results["three_year_period"].extraction["period_end"] == "2027-01-01"
    assert results["total_mismatch"].extraction["fields"][3]["value"] == 101
    assert results["swapped_dates"].extraction["period_start"] == "2024-12-31"
    assert correct["fields"][0]["value"] == 100


def test_validator_rates_and_invalid_corruption() -> None:
    score = score_validator(
        [
            ValidatorCase(corrupted=True, flagged=True),
            ValidatorCase(corrupted=True, flagged=False),
            ValidatorCase(corrupted=False, flagged=True),
            ValidatorCase(corrupted=False, flagged=False),
        ]
    )

    assert score.catch_rate == 0.5
    assert score.false_alarm_rate == 0.5
    with pytest.raises(ValueError, match="unknown corruption"):
        inject_corruption({"fields": []}, "invented")


def test_report_module_runs_without_arguments() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "eval.report"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Evaluation report" in completed.stdout
    assert completed.stdout.count("synthetic") >= 1
