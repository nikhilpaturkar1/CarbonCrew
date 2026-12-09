"""Generate fictional source documents, schema-checked labels, and a contact sheet."""

from __future__ import annotations

import argparse
import calendar
import html
import io
import json
import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import TypeAlias

from carbon_crew.schemas import Document, Extraction, Field, FieldStatus, SourceType

Number: TypeAlias = int | float | Decimal

TYPE_COUNTS = (
    ("electricity_bill", 12),
    ("gas_bill_m3", 9),
    ("gas_bill_kwh", 9),
    ("fuel_receipt", 10),
    ("fuel_card_statement", 10),
    ("train_confirmation", 8),
    ("flight_confirmation", 8),
    ("hotel_confirmation", 8),
    ("saas_invoice", 8),
    ("cloud_invoice", 9),
    ("llm_api_invoice", 9),
)
TYPE_SCHEDULE = tuple(doc_type for doc_type, quantity in TYPE_COUNTS for _ in range(quantity))
TITLE = {
    "electricity_bill": ("Stromrechnung", "Electricity bill"),
    "gas_bill_m3": ("Gasrechnung nach Volumen", "Gas bill by volume"),
    "gas_bill_kwh": ("Gasrechnung nach Energie", "Gas bill by energy"),
    "fuel_receipt": ("Tankbeleg", "Fuel receipt"),
    "fuel_card_statement": ("Tankkartenabrechnung", "Fuel card statement"),
    "train_confirmation": ("Bahnreisebestaetigung", "Train travel confirmation"),
    "flight_confirmation": ("Flugbestaetigung", "Flight confirmation"),
    "hotel_confirmation": ("Hotelbestaetigung", "Hotel confirmation"),
    "saas_invoice": ("Software-Abonnementrechnung", "Software subscription invoice"),
    "cloud_invoice": ("Cloud-Nutzungsrechnung", "Cloud usage invoice"),
    "llm_api_invoice": ("KI-API-Nutzungsrechnung", "AI API usage invoice"),
}
FONT_FAMILIES = (
    "Helvetica",
    "Times",
    "Courier",
)
THEMES = ("blue", "green", "warm", "plain", "slate")


@dataclass(frozen=True)
class SyntheticDocument:
    document: Document
    extraction: Extraction
    title: str
    provider: str
    customer: str
    reference: str
    issue_date: date
    tariff: str
    font_family: str
    theme: str


def format_number(value: Number, language: str, decimals: int = 2) -> str:
    """Format a number with deterministic German or English separators."""
    if language not in {"de", "en"}:
        raise ValueError("language must be 'de' or 'en'")
    if decimals < 0:
        raise ValueError("decimals must be non-negative")
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("value must be finite")
    rounded = number.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    rendered = f"{rounded:,.{decimals}f}"
    if language == "de":
        return rendered.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return rendered


def _scalar(value: Number | str) -> int | float | str:
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    return value


def _money(value: Number) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _localized(language: str, de: str, en: str) -> str:
    return de if language == "de" else en


def _period(rng: random.Random, *, monthly: bool = False) -> tuple[date, date]:
    year = rng.choice((2024, 2025, 2026))
    month = rng.randint(1, 12)
    months = 1 if monthly else rng.choice((1, 1, 2, 3, 6, 12))
    start_index = year * 12 + month - 1
    end_index = start_index + months - 1
    end_year, end_month_index = divmod(end_index, 12)
    end_month = end_month_index + 1
    start = date(year, month, 1)
    end = date(end_year, end_month, calendar.monthrange(end_year, end_month)[1])
    return start, end


def build_document(index: int, doc_type: str, seed: int) -> SyntheticDocument:
    """Build deterministic source text and validate its core Pydantic models."""
    if doc_type not in TITLE:
        raise ValueError(f"unknown document type: {doc_type}")
    rng = random.Random(seed + index * 7919)
    language = rng.choice(("de", "en"))
    monthly = doc_type == "llm_api_invoice"
    period_start, period_end = _period(rng, monthly=monthly)
    issue_date = period_end + timedelta(days=rng.randint(2, 18))
    title = TITLE[doc_type][0 if language == "de" else 1]
    provider_kind = _localized(
        language,
        {
            "electricity_bill": "Fiktiver Energieversorger",
            "gas_bill_m3": "Fiktiver Gasversorger",
            "gas_bill_kwh": "Fiktiver Gasversorger",
            "fuel_receipt": "Fiktiver Tankstellenbetrieb",
            "fuel_card_statement": "Fiktiver Tankkartenanbieter",
            "train_confirmation": "Fiktiver Bahndienst",
            "flight_confirmation": "Fiktive Fluggesellschaft",
            "hotel_confirmation": "Fiktiver Hotelbetrieb",
            "saas_invoice": "Fiktiver Softwareanbieter",
            "cloud_invoice": "Fiktiver Cloudanbieter",
            "llm_api_invoice": "Fiktiver KI-API-Anbieter",
        }[doc_type],
        {
            "electricity_bill": "Fictional electricity provider",
            "gas_bill_m3": "Fictional gas provider",
            "gas_bill_kwh": "Fictional gas provider",
            "fuel_receipt": "Fictional fuel station",
            "fuel_card_statement": "Fictional fuel-card provider",
            "train_confirmation": "Fictional rail service",
            "flight_confirmation": "Fictional airline",
            "hotel_confirmation": "Fictional hotel operator",
            "saas_invoice": "Fictional software provider",
            "cloud_invoice": "Fictional cloud provider",
            "llm_api_invoice": "Fictional AI API provider",
        }[doc_type],
    )
    provider = f"{provider_kind} {index:03d} ({'FIKTIV' if language == 'de' else 'FICTIONAL'})"
    customer = _localized(
        language,
        f"Fiktiver Beispielbetrieb {index:03d}",
        f"Fictional demo organization {index:03d}",
    )
    reference = f"SYN-{seed:04d}-{index:03d}"
    fields: list[Field] = []
    category = {
        "electricity_bill": "electricity",
        "gas_bill_m3": "natural_gas",
        "gas_bill_kwh": "natural_gas",
        "fuel_receipt": "fuel",
        "fuel_card_statement": "fuel",
        "train_confirmation": "business_travel_train",
        "flight_confirmation": "business_travel_flight",
        "hotel_confirmation": "business_travel_hotel",
        "saas_invoice": "saas",
        "cloud_invoice": "cloud",
        "llm_api_invoice": "llm_api",
    }[doc_type]

    def add_field(
        name: str,
        value: Number | str,
        unit: str | None,
        label_de: str,
        label_en: str,
        *,
        decimals: int = 2,
    ) -> None:
        label = _localized(language, label_de, label_en)
        formatted = (
            format_number(value, language, decimals)
            if isinstance(value, (int, float, Decimal))
            else value
        )
        quote = f"{label}: {formatted}" + (f" {unit}" if unit else "")
        fields.append(
            Field(
                name=name,
                value=_scalar(value),
                unit=unit,
                source_quote=quote,
                source_location=f"page 1, line {len(fields) + 1}",
                status=FieldStatus.OK,
                category=category,
            )
        )

    add_field(
        "period_start",
        period_start.isoformat(),
        "date",
        "Abrechnungsbeginn",
        "Billing period start",
    )
    add_field(
        "period_end",
        period_end.isoformat(),
        "date",
        "Abrechnungsende",
        "Billing period end",
    )

    tariffs = {
        "electricity_bill": (
            ("Festpreis", "Festpreis"),
            ("Festpreis", "Fixed rate"),
            ("Zeit-Tarif", "Time of use"),
            ("Variabel", "Variable"),
        ),
        "gas_bill_m3": (
            ("Standard", "Standard"),
            ("Festpreis", "Fixed rate"),
            ("Flexibel", "Flexible"),
        ),
        "gas_bill_kwh": (
            ("Standard", "Standard"),
            ("Festpreis", "Fixed rate"),
            ("Flexibel", "Flexible"),
        ),
        "saas_invoice": (
            ("Monatlich", "Monthly"),
            ("Jaehrlich", "Annual"),
            ("Nutzungsbasiert", "Usage based"),
        ),
        "cloud_invoice": (
            ("On-Demand", "On demand"),
            ("Reserviert", "Reserved"),
            ("Nutzungsbasiert", "Usage based"),
        ),
        "llm_api_invoice": (("Tokenbasiert", "Token based"), ("Monatskonto", "Monthly usage")),
    }.get(doc_type, (("Standard", "Standard"), ("Business", "Business")))
    tariff_de, tariff_en = rng.choice(tariffs)
    tariff = _localized(language, tariff_de, tariff_en)

    if doc_type == "electricity_bill":
        consumption = Decimal(rng.randint(850, 18500))
        unit_price = Decimal(rng.choice(("0.21", "0.24", "0.29", "0.34", "0.39")))
        energy_charge = _money(consumption * unit_price)
        base_charge = _money(rng.randint(650, 2200) / 100)
        meter_start = rng.randint(10000, 80000)
        add_field("tariff_type", tariff, None, "Tarif", "Tariff")
        add_field(
            "consumption_kwh",
            consumption,
            "kWh",
            "Stromverbrauch",
            "Electricity consumption",
            decimals=0,
        )
        add_field(
            "meter_start_kwh",
            meter_start,
            "kWh",
            "Zaehlerstand Beginn",
            "Meter reading start",
            decimals=0,
        )
        add_field(
            "meter_end_kwh",
            meter_start + int(consumption),
            "kWh",
            "Zaehlerstand Ende",
            "Meter reading end",
            decimals=0,
        )
        add_field(
            "unit_price_eur_per_kwh",
            unit_price,
            "EUR/kWh",
            "Arbeitspreis",
            "Unit price",
            decimals=3,
        )
        add_field("energy_charge_eur", energy_charge, "EUR", "Energieentgelt", "Energy charge")
        add_field("base_charge_eur", base_charge, "EUR", "Grundpreis", "Standing charge")
        add_field(
            "invoice_total_eur",
            _money(energy_charge + base_charge),
            "EUR",
            "Rechnungsbetrag",
            "Invoice total",
        )

    elif doc_type == "gas_bill_m3":
        volume = Decimal(rng.randint(120, 3100))
        conversion = Decimal(rng.choice(("9.6", "10.1", "10.7", "11.2", "11.8")))
        energy = _money(volume * conversion)
        unit_price = Decimal(rng.choice(("0.075", "0.082", "0.096", "0.114")))
        energy_charge = _money(energy * unit_price)
        base_charge = _money(rng.randint(700, 2400) / 100)
        add_field("tariff_type", tariff, None, "Tarif", "Tariff")
        add_field("gas_volume_m3", volume, "m3", "Gasvolumen", "Gas volume", decimals=0)
        add_field(
            "conversion_kwh_per_m3",
            conversion,
            "kWh/m3",
            "Brennwert-Umrechnung",
            "Conversion value",
        )
        add_field("energy_kwh", energy, "kWh", "Abgerechnete Energie", "Billed energy")
        add_field("unit_price_eur_per_kwh", unit_price, "EUR/kWh", "Arbeitspreis", "Unit price")
        add_field("energy_charge_eur", energy_charge, "EUR", "Energieentgelt", "Energy charge")
        add_field("base_charge_eur", base_charge, "EUR", "Grundpreis", "Standing charge")
        add_field(
            "invoice_total_eur",
            _money(energy_charge + base_charge),
            "EUR",
            "Rechnungsbetrag",
            "Invoice total",
        )

    elif doc_type == "gas_bill_kwh":
        energy = Decimal(rng.randint(3200, 42000))
        unit_price = Decimal(rng.choice(("0.075", "0.082", "0.096", "0.114")))
        energy_charge = _money(energy * unit_price)
        base_charge = _money(rng.randint(700, 2400) / 100)
        add_field("tariff_type", tariff, None, "Tarif", "Tariff")
        add_field("energy_kwh", energy, "kWh", "Gasverbrauch", "Gas consumption", decimals=0)
        add_field("unit_price_eur_per_kwh", unit_price, "EUR/kWh", "Arbeitspreis", "Unit price")
        add_field("energy_charge_eur", energy_charge, "EUR", "Energieentgelt", "Energy charge")
        add_field("base_charge_eur", base_charge, "EUR", "Grundpreis", "Standing charge")
        add_field(
            "invoice_total_eur",
            _money(energy_charge + base_charge),
            "EUR",
            "Rechnungsbetrag",
            "Invoice total",
        )

    elif doc_type == "fuel_receipt":
        liters = Decimal(rng.randint(181, 687)) / 10
        unit_price = Decimal(rng.choice(("1.529", "1.619", "1.709", "1.829")))
        total = _money(liters * unit_price)
        product_de, product_en = rng.choice(
            (("Diesel", "Diesel"), ("Super", "Unleaded"), ("E10", "E10"))
        )
        add_field(
            "fuel_type",
            _localized(language, product_de, product_en),
            None,
            "Kraftstoff",
            "Fuel type",
        )
        add_field("fuel_volume_l", liters, "L", "Tankmenge", "Fuel volume")
        add_field(
            "unit_price_eur_per_l",
            unit_price,
            "EUR/L",
            "Literpreis",
            "Unit price",
            decimals=3,
        )
        add_field("fuel_total_eur", total, "EUR", "Kraftstoffbetrag", "Fuel charge")
        add_field("invoice_total_eur", total, "EUR", "Gesamtbetrag", "Invoice total")

    elif doc_type == "fuel_card_statement":
        transaction_count = rng.randint(3, 6)
        total_liters = Decimal(0)
        total_cost = Decimal(0)
        for line in range(1, transaction_count + 1):
            liters = Decimal(rng.randint(150, 720)) / 10
            price = Decimal(rng.choice(("1.529", "1.619", "1.709", "1.829")))
            charge = _money(liters * price)
            total_liters += liters
            total_cost += charge
            add_field(
                f"fuel_volume_{line}_l", liters, "L", f"Tankmenge {line}", f"Fuel volume {line}"
            )
            add_field(f"fuel_amount_{line}_eur", charge, "EUR", f"Betrag {line}", f"Charge {line}")
        add_field("fuel_total_l", total_liters, "L", "Gesamtmenge", "Total fuel volume")
        add_field(
            "invoice_total_eur", _money(total_cost), "EUR", "Rechnungsbetrag", "Invoice total"
        )

    elif doc_type in {"train_confirmation", "flight_confirmation"}:
        is_train = doc_type == "train_confirmation"
        origin, destination = rng.sample(
            ("Sampleton", "Exampleford", "Demoheim", "Fictionburg", "Testhaven", "Modelstadt"),
            2,
        )
        distance = rng.randint(55, 820) if is_train else rng.randint(280, 6400)
        base_fare = Decimal(rng.randint(1800, 24000)) / 100
        fee = Decimal(rng.randint(0, 7800)) / 100
        total = _money(base_fare + fee)
        route = f"{origin} - {destination}"
        add_field(
            "route",
            route,
            None,
            "Strecke",
            "Route",
        )
        add_field(
            "distance_km",
            distance,
            "km",
            "Reisedistanz",
            "Travel distance",
            decimals=0,
        )
        add_field(
            "travel_date",
            period_start.isoformat(),
            "date",
            "Reisedatum",
            "Travel date",
        )
        add_field(
            "fare_eur",
            base_fare,
            "EUR",
            "Fahrpreis" if is_train else "Flugpreis",
            "Fare" if is_train else "Flight fare",
        )
        add_field("booking_fee_eur", fee, "EUR", "Buchungsgebuehr", "Booking fee")
        add_field("invoice_total_eur", total, "EUR", "Gesamtbetrag", "Invoice total")

    elif doc_type == "hotel_confirmation":
        nights = rng.randint(1, 8)
        nightly_rate = Decimal(rng.randint(6400, 21900)) / 100
        room_total = _money(nightly_rate * nights)
        service_fee = _money(rng.randint(800, 4200) / 100)
        add_field("nights", nights, "nights", "Naechte", "Nights", decimals=0)
        add_field("nightly_rate_eur", nightly_rate, "EUR/night", "Preis pro Nacht", "Nightly rate")
        add_field("room_total_eur", room_total, "EUR", "Zimmerbetrag", "Room charge")
        add_field("service_fee_eur", service_fee, "EUR", "Servicegebuehr", "Service fee")
        add_field(
            "invoice_total_eur",
            _money(room_total + service_fee),
            "EUR",
            "Gesamtbetrag",
            "Invoice total",
        )

    elif doc_type == "saas_invoice":
        seats = rng.randint(3, 45)
        months = rng.choice((1, 1, 3, 12))
        rate = Decimal(rng.choice(("8.00", "12.50", "18.00", "24.00")))
        subscription = _money(seats * months * rate)
        add_field("subscription_plan", tariff, None, "Abonnement", "Subscription plan")
        add_field("seats", seats, "seats", "Lizenzen", "Seats", decimals=0)
        add_field(
            "subscription_months", months, "months", "Laufzeit", "Subscription period", decimals=0
        )
        add_field(
            "unit_price_eur_per_seat_month",
            rate,
            "EUR/seat/month",
            "Preis je Lizenz/Monat",
            "Price per seat/month",
        )
        add_field(
            "subscription_total_eur", subscription, "EUR", "Abonnementbetrag", "Subscription charge"
        )
        add_field("invoice_total_eur", subscription, "EUR", "Rechnungsbetrag", "Invoice total")

    elif doc_type == "cloud_invoice":
        compute_hours = Decimal(rng.randint(80, 1600))
        compute_rate = Decimal(rng.choice(("0.035", "0.048", "0.062", "0.081")))
        storage_gb = Decimal(rng.randint(80, 2800))
        storage_rate = Decimal(rng.choice(("0.018", "0.024", "0.031")))
        compute_cost = _money(compute_hours * compute_rate)
        storage_cost = _money(storage_gb * storage_rate)
        request_units = Decimal(rng.randint(2, 45))
        request_rate = Decimal("0.42")
        request_cost = _money(request_units * request_rate)
        total = _money(compute_cost + storage_cost + request_cost)
        add_field("compute_hours", compute_hours, "hours", "Rechenzeit", "Compute time", decimals=0)
        add_field("compute_charge_eur", compute_cost, "EUR", "Rechenentgelt", "Compute charge")
        add_field("storage_gb_month", storage_gb, "GB-month", "Speicher", "Storage", decimals=0)
        add_field("storage_charge_eur", storage_cost, "EUR", "Speicherentgelt", "Storage charge")
        add_field("request_million", request_units, "million requests", "Anfragen", "Requests")
        add_field("request_charge_eur", request_cost, "EUR", "Anfrageentgelt", "Request charge")
        add_field("invoice_total_eur", total, "EUR", "Rechnungsbetrag", "Invoice total")

    elif doc_type == "llm_api_invoice":
        total_cost = Decimal(0)
        for model_index, model_name in enumerate(("CrewText-S", "CrewText-M", "CrewEmbed-1"), 1):
            input_tokens = rng.randint(18000, 18_000_000)
            output_tokens = rng.randint(4000, 4_000_000)
            input_rate = Decimal(("0.18", "0.42", "0.07")[model_index - 1])
            output_rate = Decimal(("0.72", "1.68", "0.07")[model_index - 1])
            input_cost = _money(Decimal(input_tokens) / 1_000_000 * input_rate)
            output_cost = _money(Decimal(output_tokens) / 1_000_000 * output_rate)
            total_cost += input_cost + output_cost
            add_field(
                f"model_{model_index}_name",
                model_name,
                None,
                f"Modell {model_index}",
                f"Model {model_index}",
            )
            add_field(
                f"model_{model_index}_input_tokens",
                input_tokens,
                "tokens",
                f"Eingabe-Token Modell {model_index}",
                f"Model {model_index} input tokens",
                decimals=0,
            )
            add_field(
                f"model_{model_index}_output_tokens",
                output_tokens,
                "tokens",
                f"Ausgabe-Token Modell {model_index}",
                f"Model {model_index} output tokens",
                decimals=0,
            )
            add_field(
                f"model_{model_index}_input_charge_eur",
                input_cost,
                "EUR",
                f"Eingabekosten Modell {model_index}",
                f"Model {model_index} input charge",
            )
            add_field(
                f"model_{model_index}_output_charge_eur",
                output_cost,
                "EUR",
                f"Ausgabekosten Modell {model_index}",
                f"Model {model_index} output charge",
            )
        add_field(
            "invoice_total_eur", _money(total_cost), "EUR", "Rechnungsbetrag", "Invoice total"
        )

    add_field(
        "document_reference",
        reference,
        None,
        "Belegreferenz",
        "Document reference",
    )

    text_lines = [
        title,
        provider,
        customer,
        f"Reference: {reference}",
        f"Tariff: {tariff}",
        *(field.source_quote for field in fields),
        "Synthetic sample. Fictional provider and fictional customer.",
    ]
    document_id = f"{doc_type}-{seed:04d}-{index:03d}"
    relative_path = f"data/synthetic/{doc_type}/{document_id}.pdf"
    document = Document(
        id=document_id,
        path=relative_path,
        source_type=SourceType.SYNTHETIC,
        doc_type=doc_type,
        language=language,
        text="\n".join(text_lines),
        pages=1,
    )
    extraction = Extraction(
        doc_id=document_id,
        fields=fields,
        period_start=period_start,
        period_end=period_end,
        model="synthetic-ground-truth",
        prompt_version="synth-v1",
    )
    return SyntheticDocument(
        document=document,
        extraction=extraction,
        title=title,
        provider=provider,
        customer=customer,
        reference=reference,
        issue_date=issue_date,
        tariff=tariff,
        font_family=rng.choice(FONT_FAMILIES),
        theme=rng.choice(THEMES),
    )


def render_html(record: SyntheticDocument) -> str:
    """Render a self-contained fictional invoice page with no external assets."""
    language = record.document.language
    is_german = language == "de"
    accent, tint = {
        "blue": ("#2867a5", "#eaf2f8"),
        "green": ("#397c64", "#eaf4ef"),
        "warm": ("#aa6743", "#f8efe9"),
        "plain": ("#343a40", "#f0f1f2"),
        "slate": ("#586b80", "#edf0f3"),
    }[record.theme]
    line_items = "\n".join(
        f'<div class="line"><span>{html.escape(field.source_quote)}</span></div>'
        for field in record.extraction.fields
    )
    labels = (
        ("Belegnummer", "Rechnungsdatum", "Kunde", "Tarif")
        if is_german
        else ("Reference", "Issue date", "Customer", "Plan")
    )
    status = (
        "FIKTIVES MUSTER · KEIN ECHTER ANBIETER"
        if is_german
        else "FICTIONAL SAMPLE · NO REAL PROVIDER"
    )
    return f"""<!doctype html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<title>{html.escape(record.title)} - {html.escape(record.reference)}</title>
<style>
@page {{ size: A4; margin: 14mm; }}
body {{ font-family: {record.font_family}; color: #18212b; font-size: 9pt; margin: 0; }}
.sheet {{ border-top: 8px solid {accent}; padding-top: 12px; }}
header {{ width: 100%; }}
header td {{ vertical-align: top; }}
.provider {{ font-size: 12pt; font-weight: bold; }}
.badge {{ color: {accent}; background-color: {tint}; padding: 5px 8px; font-size: 7pt; font-weight: bold; }}
h1 {{ font-size: 19pt; margin: 22px 0 12px; }}
.meta {{ width: 100%; margin: 10px 0 18px; }}
.meta td {{ width: 50%; padding: 8px; background-color: {tint}; }}
.meta b {{ font-size: 7pt; color: #526170; }}
.summary {{ margin: 14px 0 7px; color: {accent}; font-size: 10pt; font-weight: bold; }}
.line {{ border-bottom: 1px solid #dfe3e7; padding: 7px 4px; break-inside: avoid; }}
.line:nth-child(even) {{ background-color: #fafbfc; }}
.foot {{ margin-top: 18px; padding: 8px; border: 1px dashed #8995a0; color: #58616a; font-size: 7pt; }}
.reference {{ color: #58616a; font-size: 8pt; }}
</style>
</head>
<body>
<main class="sheet">
  <table><tr><td>
      <div class="provider">{html.escape(record.provider)}</div>
      <div class="reference">{html.escape(record.customer)}</div>
  </td><td align="right"><span class="badge">{status}</span></td></tr></table>
  <h1>{html.escape(record.title)}</h1>
  <table class="meta">
    <tr><td><b>{labels[0]}</b><br/>{html.escape(record.reference)}</td>
        <td><b>{labels[1]}</b><br/>{record.issue_date.isoformat()}</td></tr>
    <tr><td><b>{labels[2]}</b><br/>{html.escape(record.customer)}</td>
        <td><b>{labels[3]}</b><br/>{html.escape(record.tariff)}</td></tr>
  </table>
  <div class="summary">{"Einzelposten" if is_german else "Line items"}</div>
  {line_items}
  <div class="foot">{"Fiktives Dokument fuer Tests. Anbieter und Kunde existieren nicht." if is_german else "Fictional test document. Provider and customer do not exist."}</div>
</main>
</body>
</html>
"""


def _render_pdf(source_html: str) -> bytes:
    try:
        from xhtml2pdf import pisa
    except ImportError as error:
        raise RuntimeError(
            'Install PDF dependencies with: python -m pip install -e ".[synth]"'
        ) from error
    output = io.BytesIO()
    result = pisa.CreatePDF(source_html, dest=output, encoding="utf-8")
    if result.err:
        raise RuntimeError(f"HTML-to-PDF rendering failed with {result.err} error(s)")
    return output.getvalue()


def _scan_pdf(pdf_bytes: bytes, seed: int) -> tuple[bytes, float]:
    try:
        import pypdfium2 as pdfium
        from PIL import Image
    except ImportError as error:
        raise RuntimeError(
            'Install scan dependencies with: python -m pip install -e ".[synth]"'
        ) from error
    rng = random.Random(seed)
    rotation = round(rng.choice((-1, 1)) * rng.uniform(0.5, 2.0), 2)
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        image = pdf[0].render(scale=160 / 72).to_pil().convert("RGB")
    finally:
        pdf.close()
    image = image.rotate(
        rotation,
        resample=Image.Resampling.BICUBIC,
        expand=False,
        fillcolor=(255, 255, 255),
    )
    noise_rng = random.Random(seed ^ 0x5C4E)
    noise_size = (max(1, image.width // 4), max(1, image.height // 4))
    noise = (
        Image.frombytes(
            "L",
            noise_size,
            bytes(noise_rng.randrange(256) for _ in range(noise_size[0] * noise_size[1])),
        )
        .resize(image.size, Image.Resampling.BICUBIC)
        .convert("RGB")
    )
    image = Image.blend(image, noise, 0.035)
    output = io.BytesIO()
    image.save(output, format="PDF", resolution=160)
    return output.getvalue(), rotation


def _label_record(
    record: SyntheticDocument,
    *,
    seed: int,
    scanned: bool,
    rotation: float | None,
) -> dict[str, object]:
    return {
        "doc_id": record.document.id,
        "source_type": SourceType.SYNTHETIC.value,
        "doc_type": record.document.doc_type,
        "document": record.document.model_dump(mode="json"),
        **record.extraction.model_dump(mode="json"),
        "rendering": {
            "scanned": scanned,
            "rotation_degrees": rotation,
            "noise": scanned,
        },
        "generation_seed": seed,
    }


def _document_type(index: int, count: int) -> str:
    schedule_index = min(index * len(TYPE_SCHEDULE) // count, len(TYPE_SCHEDULE) - 1)
    return TYPE_SCHEDULE[schedule_index]


def _pdf_thumbnail(pdf_path: Path, width: int = 210):
    try:
        import pypdfium2 as pdfium
        from PIL import Image
    except ImportError as error:
        raise RuntimeError(
            'Install contact-sheet dependencies with: python -m pip install -e ".[synth]"'
        ) from error
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        image = pdf[0].render(scale=0.65).to_pil().convert("RGB")
    finally:
        pdf.close()
    height = round(image.height * width / image.width)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def create_contact_sheet(pdf_paths: list[Path], destination: Path, sample_size: int = 16) -> None:
    """Render a deterministic 4-column thumbnail sheet from the generated PDFs."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as error:
        raise RuntimeError(
            'Install contact-sheet dependencies with: python -m pip install -e ".[synth]"'
        ) from error
    selected = pdf_paths[:sample_size]
    if not selected:
        raise ValueError("cannot create a contact sheet without documents")
    columns = 4
    thumbnail_width = 210
    cell_width = 250
    cell_height = 340
    rows = (len(selected) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell_width, rows * cell_height), "#e8ebee")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for position, pdf_path in enumerate(selected):
        thumbnail = _pdf_thumbnail(pdf_path, thumbnail_width)
        column, row = position % columns, position // columns
        left = column * cell_width + (cell_width - thumbnail.width) // 2
        top = row * cell_height + 8
        sheet.paste(thumbnail, (left, top))
        draw.text(
            (column * cell_width + 8, row * cell_height + 314),
            pdf_path.stem[:34],
            fill="#18212b",
            font=font,
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, format="PNG", optimize=True)


def generate_documents(
    output_dir: Path,
    *,
    count: int = 100,
    seed: int = 42,
    scanned_fraction: float = 0.2,
    contact_sheet: Path | None = None,
) -> list[Path]:
    """Generate PDFs and adjacent HTML/label files without clearing existing data."""
    if count < 1:
        raise ValueError("count must be at least one")
    if not 0 <= scanned_fraction <= 1:
        raise ValueError("scanned_fraction must be between 0 and 1")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    scanned_count = round(count * scanned_fraction)
    if scanned_fraction > 0 and count > 0:
        scanned_count = max(1, scanned_count)
    scan_indices = set(random.Random(seed ^ 0x51A7).sample(range(count), scanned_count))
    pdf_paths: list[Path] = []
    for index in range(count):
        doc_type = _document_type(index, count)
        record = build_document(index + 1, doc_type, seed)
        type_dir = output_dir / doc_type
        type_dir.mkdir(parents=True, exist_ok=True)
        base_path = type_dir / record.document.id
        source_html = render_html(record)
        (base_path.with_suffix(".html")).write_text(source_html, encoding="utf-8")
        pdf_bytes = _render_pdf(source_html)
        scanned = index in scan_indices
        rotation: float | None = None
        if scanned:
            pdf_bytes, rotation = _scan_pdf(pdf_bytes, seed + index * 7919)
        pdf_path = base_path.with_suffix(".pdf")
        pdf_path.write_bytes(pdf_bytes)
        label = _label_record(record, seed=seed, scanned=scanned, rotation=rotation)
        (base_path.with_suffix(".json")).write_text(
            json.dumps(label, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        pdf_paths.append(pdf_path)
    if contact_sheet is not None:
        create_contact_sheet(pdf_paths, Path(contact_sheet))
    return pdf_paths


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100, help="number of documents to create")
    parser.add_argument("--seed", type=int, default=42, help="random seed (default: 42)")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "data" / "synthetic",
        help="root directory for generated files",
    )
    parser.add_argument(
        "--contact-sheet",
        type=Path,
        default=project_root / "synth" / "contact_sheet.png",
        help="output PNG contact sheet path",
    )
    parser.add_argument(
        "--scanned-fraction",
        type=float,
        default=0.2,
        help="fraction of PDFs rasterized as scanned documents (default: 0.2)",
    )
    args = parser.parse_args()
    paths = generate_documents(
        args.output_dir,
        count=args.count,
        seed=args.seed,
        scanned_fraction=args.scanned_fraction,
        contact_sheet=args.contact_sheet,
    )
    scanned_count = sum(
        json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))["rendering"]["scanned"]
        for path in paths
    )
    print(f"Generated {len(paths)} documents ({scanned_count} scanned) in {args.output_dir}")
    print(f"Contact sheet: {args.contact_sheet}")


if __name__ == "__main__":
    main()
