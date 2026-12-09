from datetime import date

import pytest
from pydantic import ValidationError

from carbon_crew.schemas import (
    Activity,
    Document,
    Emission,
    Extraction,
    Field,
    FieldStatus,
    Period,
    SourceType,
)


def test_core_models_validate_source_and_period() -> None:
    document = Document(
        id="doc-1",
        path="invoice.pdf",
        source_type=SourceType.SYNTHETIC,
        doc_type="energy_bill",
        language="en",
        text="1,200 kWh",
    )
    assert document.source_type == SourceType.SYNTHETIC

    field = Field(
        name="electricity",
        value=1200,
        unit="kWh",
        source_quote="1,200 kWh",
        source_location="page 1",
        status=FieldStatus.OK,
        category="energy",
    )
    extraction = Extraction(
        doc_id=document.id,
        fields=[field],
        period_start=date(2025, 1, 1),
        period_end=date(2025, 12, 31),
        model="test",
        prompt_version="v1",
    )
    assert extraction.fields[0].value == 1200
    assert Period(start=date(2025, 1, 1), end=date(2025, 12, 31)).end.year == 2025


def test_invalid_period_and_emission_range_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Period(start=date(2025, 2, 1), end=date(2025, 1, 1))

    activity = Activity(
        category="electricity",
        quantity=100,
        unit="kWh",
        period=Period(start=date(2025, 1, 1), end=date(2025, 1, 31)),
        doc_id="doc-1",
        field_refs=["electricity"],
    )
    with pytest.raises(ValidationError):
        Emission(
            activity=activity,
            factor_id="factor-1",
            factor_version="2025.1",
            value_kgco2e=10,
            low=11,
            high=15,
            scope="2",
            method="location-based",
        )
