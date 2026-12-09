# Investigator (v1, 9 December 2026)

Cross-checks a set of bills for one organisation and period, then drafts a request for each gap.

## Who decides what

| Step | Done by | Why |
|---|---|---|
| Reading each bill | Reader: rules, local model, Claude API, or saved readings | Messy layouts need a model |
| Finding gaps, duplicates, corrections, overlaps, implausible amounts | Code (`carbon_crew/investigate.py`) | A finding must be reproducible and cannot be talked into or out of |
| Writing the request wording | Drafting agent: Claude API later, a template as fallback | Wording is where a language model helps |
| Accepting a draft | Code checks (`carbon_crew/requests.py`), then a person | Drafts must state the right dates and add nothing |
| Sending | A person | The project never sends anything |

## Checks

| Finding | Rule | Action |
|---|---|---|
| `missing_period` | Days of the reporting period no bill covers | Request |
| `missing_category` | An expected energy type has no bill at all | Request |
| `corrected_bill` | A bill names the invoice it replaces; the original is set aside | Info |
| `duplicate` | Same period, amount and invoice number; counted once | Info |
| `conflicting_versions` | Same invoice number, different content, no correction note | Review |
| `overlap` | Billing periods overlap without being duplicates | Review |
| `implausible_amount` | Daily use at least 5 times above or below the category median; not counted as evidence | Review |
| `long_period` | A billing period longer than 400 days | Review |
| `unreadable_document` | No emission could be calculated | Review |
| `correction_without_original` | A correction names an invoice that was not provided | Info |

A draft is rejected if it is not marked as a draft, does not state the missing period's start and
end dates, contains any number that is not part of those dates, contains an email address or link,
or does not name the energy type.

## Test year [measured-synthetic]

`synth/org_year.py` writes a fictional sports club's 2025 bills: 12 monthly electricity bills and 4
quarterly gas bills. The "planted" version hides five problems (two missing electricity months,
a forwarded duplicate, a corrected August bill, an October amount 1,000 times too high, the
missing fourth-quarter gas bill) and includes one scanned bill. The "clean" version has none.

| Scenario | Expected findings | Found | Missed | Unexpected | Grade after cleaning |
|---|---:|---:|---:|---:|---|
| Planted | 5 | 5 | 0 | 0 | C (electricity and gas each about 75% documented) |
| Clean | 0 | 0 | 0 | 0 | A |

The same people designed the problems and the checks, so this shows the checks work as intended,
not that they catch what real organisations get wrong.

## Drafting agent

The Claude drafting agent was simulated by a Claude Code subagent given only the brief the code
exports (`--export-brief`): the organisation, each gap's dates, energy type and likely holder. It
wrote four drafts (German and English for both gaps). All four passed the code checks. One German
greeting had a grammar slip ("der Fiktive Stadtwerke"), which the checks cannot catch: a person
still reviews every draft.

## Commands

```bash
python -m synth.org_year --out data/synthetic/org_year_2025_planted
python -m carbon_crew.pipeline data/synthetic/org_year_2025_planted --out runs/org --source-type synthetic
python -m carbon_crew.investigate runs/org/results.json --period 2025-01-01 2025-12-31 \
  --answers data/synthetic/org_year_2025_planted/expected_findings.json --out runs/org/investigation.json
python -m carbon_crew.requests runs/org/investigation.json --export-brief runs/org/brief.json
python -m carbon_crew.requests runs/org/investigation.json --drafts runs/org/drafts.json
```

Without `--drafts`, the template drafter is used.

## Not done yet

- Meter-reading continuity (one period's closing reading against the next one's opening reading).
- Reading documents out of mailboxes; harder test sets (more scans, real layouts, partial months).
- Guessing who holds a document beyond the supplier named on the other bills (for example a
  landlord when energy is included in the rent).
