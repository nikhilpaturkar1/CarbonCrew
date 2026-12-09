import csv
import json
from pathlib import Path

import pytest

from carbon_crew.factors import FACTOR_COLUMNS, load_factors

ROOT = Path(__file__).resolve().parents[1]
FACTOR_FILE = ROOT / "knowledge/factors/factors_v2.1.csv"


def _write_factor(path: Path, **overrides: str) -> None:
    record = {
        "factor_id": "test-1",
        "category": "electricity",
        "activity": "Scope 2 > electricity",
        "value": "0.2",
        "unit_in": "kWh",
        "unit_out": "kg CO2e",
        "gwp_basis": "AR5, 100-year",
        "year": "2024",
        "version": "2.1",
        "source_url": "https://example.org/source.xlsx",
        "sheet": "05_Strom",
        "retrieved_on": "2026-11-26",
        **overrides,
    }
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FACTOR_COLUMNS)
        writer.writeheader()
        writer.writerow(record)


def test_official_factor_file_loads_with_source_units() -> None:
    factors = load_factors(FACTOR_FILE)

    assert len(factors) == 300
    assert {factor.version for factor in factors} == {"2.1"}
    assert all(factor.unit_in and factor.unit_out for factor in factors)
    assert all(factor.source_url.startswith("https://") for factor in factors)
    assert {factor.category for factor in factors} >= {
        "fuel",
        "vehicle",
        "electricity",
        "district_heat",
        "business_travel_commuting",
    }


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("unit_in", "unit_in"),
        ("unit_out", "unit_out"),
        ("source_url", "source_url"),
    ],
)
def test_loader_rejects_missing_units_and_sources(
    tmp_path: Path,
    field: str,
    message: str,
) -> None:
    factor_path = tmp_path / "factors.csv"
    _write_factor(factor_path, **{field: ""})

    with pytest.raises(ValueError, match=message):
        load_factors(factor_path)


def test_loader_rejects_duplicate_ids_and_invalid_source_urls(tmp_path: Path) -> None:
    path = tmp_path / "factors.csv"
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FACTOR_COLUMNS)
        writer.writeheader()
        row = {
            "factor_id": "same",
            "category": "fuel",
            "activity": "Scope 1 > fuel",
            "value": "1",
            "unit_in": "l",
            "unit_out": "kg CO2e",
            "gwp_basis": "AR5",
            "year": "2024",
            "version": "2.1",
            "source_url": "https://example.org/source.xlsx",
            "sheet": "01",
            "retrieved_on": "2026-11-26",
        }
        writer.writerow(row)
        writer.writerow(row)

    with pytest.raises(ValueError, match="duplicate factor_id"):
        load_factors(path)

    _write_factor(path, source_url="not-a-url")
    with pytest.raises(ValueError, match="invalid factor"):
        load_factors(path)


def test_vsme_mapping_references_existing_fields() -> None:
    # Keep the current EFRAG version pin and B3 field set under test.
    field_data = json.loads((ROOT / "knowledge/vsme_b3/fields.json").read_text())
    mapping = json.loads((ROOT / "knowledge/vsme_b3/mapping.json").read_text())
    field_ids = {item["id"] for item in field_data["fields"]}
    mapped_ids = {
        field_id
        for item in mapping["activity_category_mappings"].values()
        for field_id in item["field_ids"]
    }

    assert mapped_ids <= field_ids
    assert len(field_ids) == len(field_data["fields"])
    assert field_data["template_version"] == "2.0.0"
    assert field_data["taxonomy_version"] == "2.0.0"
    assert field_data["template_is_current"] is True
    assert mapping["template_version"] == field_data["template_version"]
    assert mapping["taxonomy_version"] == field_data["taxonomy_version"]
    assert "ghg_intensity_per_turnover" not in field_ids
    assert any("10 employees or less" in item["condition"] for item in field_data["fields"])
