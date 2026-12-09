"""Labeled corruption injection and validator scoring utilities."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True)
class InjectedCorruption:
    corruption: str
    extraction: dict[str, Any]


@dataclass(frozen=True)
class ValidatorCase:
    corrupted: bool
    flagged: bool


@dataclass(frozen=True)
class ValidatorScore:
    catch_rate: float | None
    false_alarm_rate: float | None
    caught: int
    corruptions: int
    false_alarms: int
    clean_cases: int


CORRUPTIONS = (
    "unit_swap",
    "extra_zero",
    "three_year_period",
    "total_mismatch",
    "swapped_dates",
)


def _fields(extraction: dict[str, Any]) -> list[dict[str, Any]]:
    fields = extraction.get("fields")
    if not isinstance(fields, list) or not all(isinstance(item, dict) for item in fields):
        raise ValueError("extraction must contain a 'fields' list of objects")
    return fields


def _select_field(
    fields: list[dict[str, Any]],
    field_name: str | None,
    predicate: Any,
    description: str,
) -> dict[str, Any]:
    for item in fields:
        if (field_name is None or item.get("name") == field_name) and predicate(item):
            return item
    raise ValueError(f"no {description} field found to corrupt")


def inject_corruption(
    extraction: Mapping[str, Any],
    corruption: str,
    *,
    field_name: str | None = None,
) -> InjectedCorruption:
    """Return a deep-copied extraction with one explicitly labeled corruption."""
    if corruption not in CORRUPTIONS:
        raise ValueError(f"unknown corruption {corruption!r}; choose from {CORRUPTIONS}")
    result = deepcopy(dict(extraction))
    fields = _fields(result)

    if corruption == "unit_swap":
        field = _select_field(
            fields,
            field_name,
            lambda item: item.get("unit") in {"kWh", "MWh"},
            "kWh or MWh",
        )
        field["unit"] = "MWh" if field["unit"] == "kWh" else "kWh"
    elif corruption == "extra_zero":
        field = _select_field(
            fields,
            field_name,
            lambda item: (
                isinstance(item.get("value"), (int, float))
                and not isinstance(item.get("value"), bool)
            ),
            "numeric",
        )
        field["value"] *= 10
    elif corruption == "three_year_period":
        start = result.get("period_start")
        end = result.get("period_end")
        if not isinstance(start, str):
            raise ValueError("three_year_period requires an ISO period_start")
        try:
            parsed_start = date.fromisoformat(start)
        except ValueError as error:
            raise ValueError("period_start must be an ISO date") from error
        try:
            parsed_end = date.fromisoformat(end) if isinstance(end, str) else parsed_start
        except ValueError as error:
            raise ValueError("period_end must be an ISO date") from error
        if (parsed_end - parsed_start).days >= 365 * 3:
            raise ValueError("period is already at least three years long")
        result["period_end"] = parsed_start.replace(year=parsed_start.year + 3).isoformat()
    elif corruption == "total_mismatch":
        total = _select_field(
            fields,
            field_name,
            lambda item: (
                "total" in str(item.get("name", "")).lower()
                and isinstance(item.get("value"), (int, float))
                and not isinstance(item.get("value"), bool)
            ),
            "numeric total",
        )
        line_items = [
            item
            for item in fields
            if "line_item" in str(item.get("name", "")).lower()
            and isinstance(item.get("value"), (int, float))
            and not isinstance(item.get("value"), bool)
        ]
        if not line_items:
            raise ValueError("total_mismatch requires numeric line_item fields")
        total["value"] = sum(item["value"] for item in line_items) + 1
    elif corruption == "swapped_dates":
        start = result.get("period_start")
        end = result.get("period_end")
        if not isinstance(start, str) or not isinstance(end, str):
            raise ValueError("swapped_dates requires ISO period_start and period_end")
        result["period_start"], result["period_end"] = end, start

    return InjectedCorruption(corruption=corruption, extraction=result)


def score_validator(cases: Iterable[ValidatorCase]) -> ValidatorScore:
    """Calculate catch rate and false-alarm rate from labeled validator outcomes."""
    caught = corruptions = false_alarms = clean_cases = 0
    for case in cases:
        if case.corrupted:
            corruptions += 1
            caught += int(case.flagged)
        else:
            clean_cases += 1
            false_alarms += int(case.flagged)
    return ValidatorScore(
        catch_rate=caught / corruptions if corruptions else None,
        false_alarm_rate=false_alarms / clean_cases if clean_cases else None,
        caught=caught,
        corruptions=corruptions,
        false_alarms=false_alarms,
        clean_cases=clean_cases,
    )
