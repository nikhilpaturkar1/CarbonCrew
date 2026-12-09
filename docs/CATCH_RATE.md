# Catch rate (9 December 2026)

The proposal's reliability metric: inject errors on purpose and count how many the checks catch.

## Method [measured-synthetic]

`python -m eval.catch_rate --seed <n>` builds a clean fictional year (12 monthly electricity bills,
4 quarterly gas bills, one scanned) and injects one error at a time into one bill, 10 kinds of
error x 16 bills = 160 cases per year.

- **Reader errors** (the bill is right, the reader is wrong): an invented value; the invoice total
  in euros taken as kWh; the unit price taken as kWh; the issue date taken as the end date; start
  and end swapped.
- **Document errors** (the bill itself is wrong): an extra zero; the amount printed in MWh; a
  three-year period; the wrong year; the same bill sent twice.

An error is **caught** when the bill goes to review or the investigator raises any finding. The
clean year raises none, which is the false-alarm check. A missed error is **silent**: it would
reach the footprint.

## Results

| | Seed 1 (used to tune) | Seed 2 | Seed 3 |
|---|---:|---:|---:|
| Before fixes | 134/160 (84%) | not run | not run |
| After fixes | 157/160 (98%) | 157/160 (98%) | 156/160 (98%) |
| False alarm on the clean year | no | no | no |

Before the fixes, three errors slipped through:

| Silent error (seed 1, before) | Cases | Fix |
|---|---:|---|
| Invoice total in euros taken as kWh | 14 of 16 | A quantity counts only when its unit follows it on the quoted line |
| Extra zero on a low-use month | 9 of 16 | Plausibility threshold lowered from 10x to 5x the median |
| Three-year period on the year's last bill | 1 of 16 | Billing periods over 400 days go to review |

Still silent after the fixes (known limits):

- The issue date taken as the end date on the year's last bill (December, fourth-quarter gas):
  nothing follows it, so no overlap shows. Catching it would need a rule on period length that
  would also flag normal irregular bills.
- An extra zero on a low-season gas quarter: with only four quarters and strong seasonality, a
  tenfold summer quarter can still look like a winter one.

## Caveats

- The errors, the generator and the checks were written by the same team, and all three years
  come from the same generator. Seeds 2 and 3 were not used for tuning, but they are not
  independent data.
- The 5x threshold was chosen after seeing seed 1. A real organisation's seasonal pattern may
  cause false alarms that this synthetic year does not show.
- The stricter unit check did not reject any value on the eight real sample layouts (9 of 10
  sections still calculated).
