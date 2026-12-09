"""Strict loader for versioned, source-backed emission-factor CSV files."""

from __future__ import annotations

import csv
import math
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, field_validator

FACTOR_COLUMNS = (
    "factor_id",
    "category",
    "activity",
    "value",
    "unit_in",
    "unit_out",
    "gwp_basis",
    "year",
    "version",
    "source_url",
    "sheet",
    "retrieved_on",
)

_NON_EMPTY_FIELDS = (
    "factor_id",
    "category",
    "activity",
    "unit_in",
    "unit_out",
    "gwp_basis",
    "version",
    "sheet",
)


class EmissionFactor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factor_id: str
    category: str
    activity: str
    value: float
    unit_in: str
    unit_out: str
    gwp_basis: str
    year: int
    version: str
    source_url: str
    sheet: str
    retrieved_on: date

    @field_validator(*_NON_EMPTY_FIELDS)
    @classmethod
    def non_empty_string(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("must not be empty")
        return normalized

    @field_validator("value")
    @classmethod
    def finite_value(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("must be finite")
        return value

    @field_validator("source_url")
    @classmethod
    def absolute_http_source(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("must be an absolute HTTP(S) URL")
        return value


def load_factors(path: Path) -> list[EmissionFactor]:
    """Load factors, rejecting incomplete metadata, invalid URLs, and duplicate IDs."""
    source = Path(path)
    factors: list[EmissionFactor] = []
    seen_ids: set[str] = set()

    with source.open("r", encoding="utf-8-sig", newline="") as factor_file:
        reader = csv.DictReader(factor_file)
        if reader.fieldnames is None:
            raise ValueError(f"factor CSV has no header: {source}")
        missing_columns = set(FACTOR_COLUMNS) - set(reader.fieldnames)
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"factor CSV is missing required columns: {missing}")

        for line_number, row in enumerate(reader, start=2):
            if not row or all(value in (None, "") for value in row.values()):
                continue
            for field in ("unit_in", "unit_out", "source_url"):
                if not (row.get(field) or "").strip():
                    raise ValueError(f"{source}:{line_number}: required {field} is missing")
            for field in _NON_EMPTY_FIELDS:
                if not (row.get(field) or "").strip():
                    raise ValueError(f"{source}:{line_number}: required {field} is missing")
            try:
                factor = EmissionFactor.model_validate(row)
            except Exception as error:
                raise ValueError(f"{source}:{line_number}: invalid factor: {error}") from error
            if factor.factor_id in seen_ids:
                raise ValueError(
                    f"{source}:{line_number}: duplicate factor_id {factor.factor_id!r}"
                )
            seen_ids.add(factor.factor_id)
            factors.append(factor)

    if not factors:
        raise ValueError(f"factor CSV contains no factor rows: {source}")
    return factors
