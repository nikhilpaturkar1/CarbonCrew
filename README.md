# CarbonCrew

A student prototype that turns a small organisation's own energy bills into a checkable
Scope 1 and 2 carbon footprint. Every number is tied to the line of the bill it came from,
all arithmetic happens in code (never in a language model), and each footprint gets an
evidence grade that says how much of it is backed by checked documents.

Built for the course *Frontier Systems* (Winter 2026/27) at Leibniz University Hannover,
theme "AI for Good". Team: Nikhil Paturkar and Vimal Subbiah.

> **Status: early prototype.** Tested on synthetic documents and on eight public sample bills
> (real layouts, invented values). No real organisation's bills have been run through it yet.

## What works today

| Area | What it does |
|---|---|
| Bill reading | Electricity and gas bills as PDFs or images. Text comes from the PDF text layer or, page by page, from local OCR (Tesseract). Three interchangeable readers: label-matching rules, a local model through Ollama, or the Claude API |
| Checks | Every value must appear in its quoted line of the bill; billed gas energy must match volume × conversion |
| Calculation | Emissions in code from the official German UBA factor table (v2.1). Gas uses the calorific basis the bill states, or a range when it does not |
| Investigator | Code checks a year of bills for gaps, duplicates, corrected bills, overlaps and implausible amounts, then a drafting agent writes a request for each gap; code rejects drafts with wrong dates or invented figures. See [docs/INVESTIGATOR.md](docs/INVESTIGATOR.md) |
| Real organisations' records | Reads released energy certificates of public buildings (electricity, gas, district heat), checks every value, calculates and grades each building. See [docs/ENERGY_CERTIFICATES.md](docs/ENERGY_CERTIFICATES.md) |
| Evidence grade | A / B / C by how much of the period is covered by checked documents, with gaps, duplicates and assumptions listed. Computed by code only |
| Test material | 100 synthetic bills across 11 document types, and a 300-email synthetic mailbox with duplicates, corrected bills and prompt-injection samples |
| Real-document prep | A local redaction tool and a bilingual consent kit |
| Reference data | UBA v2.1 emission factors and the EU voluntary standard (VS 2.0.0) field map for disclosure B3 |
| Tests | 89 tests (`pytest`) and lint (`ruff`) |

## Not built yet

| Planned | State |
|---|---|
| Investigator: meter-reading continuity, reading from mailboxes, harder test sets | Not started; v1 is built (see above) |
| Reading real bill layouts (sub-periods, meter tables, reading codes) | Not started: the rules reader finds nothing on real sample bills, see [docs/REAL_LAYOUT_TEST.md](docs/REAL_LAYOUT_TEST.md) |
| Ingestion from folders or mailboxes | Not started (`ingest` is a placeholder) |
| Fuel, travel and cloud/AI-usage calculations | Not started (`normalize`, `ai_usage` are placeholders) |
| Report in the voluntary standard's shape | Not started (`report` is a placeholder) |
| Agents that help run the project (channel and funder mapper, market and regulation tracker) | Proposed only |
| Evaluation on real documents | Waiting for consented documents |

## Quick start

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,synth]"
python -m pytest
```

See the evidence grade on a fictional office:

```bash
python -m carbon_crew.evidence_demo
```

Generate synthetic bills and run the electricity and gas pipeline on them (rules reader, no model needed):

```bash
python -m synth.generate
python -m carbon_crew.pipeline data/synthetic --out runs/slice --source-type synthetic
```

`--reader ollama --model <local-model>` uses a local model instead. `--reader claude` calls the
Claude API (install `".[claude]"` and set up credentials); real documents also require `--redacted`
after a manual check.

Optional extras: `data` (rebuild the factor table), `synth` (synthetic documents), `pdf` (reading PDFs), `ocr` (scans, with Tesseract installed),
`claude` (Claude API reader), `redact` (local redaction tool, also needs Tesseract).
Full commands are in [docs/USAGE.md](docs/USAGE.md).

## Results so far (synthetic only)

After one round of fixes, two small local models and the rules baseline each read 94 of 94 fields
correctly on 26 new synthetic bills built from the same templates. Simple rules matching the models
suggests reading templated bills is easy; the value is in the checks. This is not real-world accuracy.
On eight public sample bills with real layouts, the rules reader found nothing; with Claude as the reader,
every quote was found on its bill and 9 of 10 bill sections got an emission and an evidence grade
(readings not yet checked by a person).
See [docs/REAL_LAYOUT_TEST.md](docs/REAL_LAYOUT_TEST.md).

Catch rate: injecting 160 errors one at a time into a clean synthetic year, the checks catch 98%
(156-157 of 160 on three generated years) with no false alarm on the clean years. See
[docs/CATCH_RATE.md](docs/CATCH_RATE.md).

## Repository layout

```text
carbon_crew/   pipeline: schemas, readers, grounding, calculation, evidence grade, model backends
eval/          scoring harness and error-injection helpers
synth/         synthetic bill and mailbox generators
tools/         factor-table builder, local redaction tool
knowledge/     UBA emission factors and the VS 2.0.0 B3 field map, with source files
docs/          usage, data sources, project rules, donation kit, planning notes
tests/         pytest suite
```

Generated data (`data/`), run outputs (`runs/`) and model caches (`.cache/`) stay local and are not committed.

## Data and privacy

- Real documents stay on the owner's machine and are never committed.
- Personal data is redacted, and checked by hand, before any text goes to an external model.
- The project drafts requests but never sends messages.
- Reports are not audits or certifications and must not be used for "climate-neutral" or other green claims.

## Documentation

- [Usage details](docs/USAGE.md)
- [Project rules](docs/PROJECT_RULES.md), including the claims policy
- [Data sources and licences](docs/DATA_SOURCES.md), [factor gaps](docs/factor_gaps.md), [VS version decision](docs/VSME_VERSION_DECISION.md)
- [Donation and consent kit](docs/DONATION_KIT.md)


## Licence

No licence has been chosen yet, so the code is not open for reuse. Bundled reference data keeps its own
terms: see [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
