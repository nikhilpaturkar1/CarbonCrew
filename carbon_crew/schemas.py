"""Core typed data structures shared by the CarbonCrew pipeline."""

from datetime import date
from enum import StrEnum
from typing import TypeAlias

from pydantic import BaseModel, ConfigDict, model_validator
from pydantic import Field as PydanticField

Scalar: TypeAlias = str | int | float | bool | None


class SourceType(StrEnum):
    REAL = "real"
    PUBLIC = "public"
    SYNTHETIC = "synthetic"


class FieldStatus(StrEnum):
    OK = "ok"
    UNGROUNDED = "ungrounded"
    FLAGGED = "flagged"


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: date
    end: date

    @model_validator(mode="after")
    def end_not_before_start(self) -> "Period":
        if self.end < self.start:
            raise ValueError("period end must be on or after period start")
        return self


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    path: str
    source_type: SourceType
    doc_type: str
    language: str
    text: str
    pages: int | None = PydanticField(default=None, ge=1)


class Field(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    value: Scalar
    unit: str | None
    source_quote: str
    source_location: str
    status: FieldStatus
    category: str | None = None


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    fields: list[Field]
    period_start: date | None = None
    period_end: date | None = None
    model: str
    prompt_version: str

    @model_validator(mode="after")
    def period_end_not_before_start(self) -> "Extraction":
        if (
            self.period_start is not None
            and self.period_end is not None
            and self.period_end < self.period_start
        ):
            raise ValueError("period_end must be on or after period_start")
        return self


class Activity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    quantity: float
    unit: str
    period: Period
    doc_id: str
    field_refs: list[str]


class Emission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity: Activity
    factor_id: str
    factor_version: str
    value_kgco2e: float
    low: float
    high: float
    scope: str
    method: str

    @model_validator(mode="after")
    def uncertainty_contains_value(self) -> "Emission":
        if self.low > self.high:
            raise ValueError("low emission bound must not exceed high bound")
        if not self.low <= self.value_kgco2e <= self.high:
            raise ValueError("value_kgco2e must fall within the uncertainty range")
        return self
