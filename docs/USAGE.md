# Usage details

Moved here from the top-level README on 2026-12-09 without changes to the commands. Tags in square brackets follow the project's claims policy in [PROJECT_RULES.md](PROJECT_RULES.md).

## Setup

Requires Python 3.11 or newer [measured-synthetic].

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,data]"
```

## Evaluation

Evaluation examples are synthetic and live under `eval/examples/data`
[measured-synthetic]. Each example has a matching JSON file in `labels/` and
`preds/`. Run the bundled
examples with:

```bash
python -m eval.report
```

To evaluate another dataset, use the same directory structure under a data root:

```text
data/
  synthetic/
    labels/example.json
    preds/example.json
```

Then run:

```bash
python -m eval.report --data-dir data --tolerance 0.01 --output eval/report.md
```

The tolerance is an absolute numeric tolerance; units must still match. Each JSON
file contains a `doc_id`, `source_type` (`real`, `public`, or `synthetic`), and a
`fields` array. Every field has a `name`, `category`, `value`, and optionally a
`unit`. Labels and predictions are paired by their relative path with `labels`
replaced by `preds`. The report includes per-field, per-category, and
per-source-type accuracy, along with mismatches [measured-synthetic].

The injection helpers in `eval.inject` produce labeled corruptions for testing a
deterministic validator and calculate its catch and false-alarm rates. They do
not implement extraction or validation.

## Document donations and local redaction

Read [`docs/DONATION_KIT.md`](DONATION_KIT.md) before requesting or sharing
real documents. It includes English/German consent text, a document checklist,
redaction guidance, deletion requests, and invitation templates. No real-data
collection starts until the team confirms a local handoff, storage location,
access list, and deletion date.

The local redaction tool supports PDF and image files. Install local Tesseract
OCR with English and German language packs and the Python extra, then preview
and explicitly confirm each copy:

```bash
brew install tesseract tesseract-lang
python -m pip install -e ".[redact]"
python -m tools.redact path/to/copy.pdf --terms-file path/to/private-terms.txt
```

It does not upload files. OCR can miss content, so inspect every page and
manually redact anything visible in the preview that the tool missed.

## Synthetic document corpus

Install the optional HTML/PDF and image dependencies and generate 100
fictional-provider examples, their schema-validated ground-truth JSON labels,
and a contact sheet with [measured-synthetic]:

```bash
python -m pip install -e ".[synth]"
python -m synth.generate
```

The HTML, PDF, and label trios are written to `data/synthetic/<type>/`
[measured-synthetic];
generated data stays local because `data/` is gitignored. The seeded generator
includes electricity and gas bills, fuel records, travel and hotel documents,
SaaS/cloud invoices, and monthly LLM API usage invoices. It includes both
selectable-text PDFs and rasterized, rotated, noisy scans. For a smaller
reproducible run, use `python -m synth.generate --count 10 --seed 7`.

Generate the synthetic mailbox fixtures used to exercise COLLECT/CHASE without
accessing a real inbox:

```bash
python -m synth.mailbox --seed 42
```

This writes 300 fictional `.eml` files and `labels.json` to
`data/synthetic/mailbox_300/`: 60 relevant attachments including duplicate and
corrected messages, 220 noise emails, 10 link-only invoices, and 10
prompt-injection messages [measured-synthetic]. The fixtures are not real
mailbox evaluation [measured-synthetic].
Document and email text must be handled as untrusted data; use
`carbon_crew.prompting.format_untrusted_source` to serialize source text at a
prompt boundary.

## Electricity and gas slice

Reads text-layer PDFs, checks every value against its quote, and calculates
emissions in code. Scans are skipped (no OCR yet). The output directory must be new.

```bash
python -m pip install -e ".[pdf]"
python -m carbon_crew.pipeline data/synthetic --out runs/slice --source-type synthetic
```

`--reader rules` (default) is a label-matching baseline tuned to the synthetic
templates, so its synthetic accuracy says nothing about real bills.
`--reader ollama --model qwen3.5:9b` (or `gemma4:e4b`) runs a local model through
Ollama, free and without sending text off the machine.

Measured on 2026-12-01 [measured-synthetic], scored fields correct:

| Reader | Prompt v1, seed 42 (22 bills) | After fixes (v2), seed 7 (26 bills) |
|---|---:|---:|
| `qwen3.5:9b` | 0/80 | 94/94 |
| `gemma4:e4b` | 68/80 | 94/94 |
| rules baseline | 80/80 | 94/94 |

The two columns use different documents from the same templates; scans are
excluded. This is not evidence of accuracy on real bills.

`--reader claude` is a paid external call: install `".[claude]"` and set up
credentials. Real documents also need `--redacted`, after a hand check.
The quote check shows a value is printed in the document, not that it is the
right value for that field.

## Evidence grade

`carbon_crew/evidence.py` grades how much of a footprint is backed by documents that passed
the source checks: A (every day of the period covered, no duplicates or assumptions), B (at
least 75% covered, but a gap, duplicate or assumption), C (less, or a category missing, or a
value failed a check). The thresholds are our own design choice. It is not an audit or a
certification and does not say numbers are correct. Try it on a fictional office:

```bash
python -m carbon_crew.evidence_demo
```

Tested on fictional documents only [measured-synthetic]. Whether anyone would use the grade is
untested [hypothesis].

## Official knowledge sources

The versioned UBA factors are in `knowledge/factors/factors_v2.1.csv`
[public-source(https://www.umweltbundesamt.de/themen/wirtschaft-konsum/wirtschaft-umwelt/umwelt-energiemanagement/emissionsfaktoren-zur-treibhausgasbilanzierung-von)]; load them
with `carbon_crew.factors.load_factors`. The original official workbook is kept
beside the CSV. Regenerate the table with:

```bash
python -m tools.build_factors --retrieved-on 2026-11-26
```

The `knowledge/vsme_b3` files pin the B3 datapoint and activity mapping to
EFRAG VS Digital Template and XBRL Taxonomy 2.0.0
[public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)].
See
`docs/VSME_VERSION_DECISION.md` for the version choice and differences from
VSME 1.3.0, `docs/DATA_SOURCES.md` for source versions and licenses, and
`docs/factor_gaps.md` for limitations and unfilled gaps.
