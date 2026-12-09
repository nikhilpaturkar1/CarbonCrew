# Real-layout test (9 December 2026)

What happens when the pipeline meets real German bill layouts instead of our own templates.

## Data (local only, in the ignored `data/public/` folder)

| Set | What it is | What is real |
|---|---|---|
| 8 utility sample bills | "Musterrechnung" PDFs published by Stadtwerke in Augsburg, Munich, Dinslaken, Nürtingen, Flensburg, Brandenburg an der Havel, Northeim and Herten | The layout. Values are invented, and most files are explanation brochures wrapped around a bill |
| University of Lübeck energy evaluations | 77 pages of annual building evaluations, 2014-2018, released through FragDenStaat (document 142329) | A real public organisation's consumption. Annual totals, not bills |

## Results [measured-public]

| Step | Synthetic bills (30) | Sample bills (8) |
|---|---|---|
| Text obtained | 30 of 30 (8 via OCR) | 8 of 8 (5 needed OCR on some or all pages) |
| Fields read correctly, rules reader | 108 of 108 | 0 usable values; every bill sent to review |
| Emissions calculated | 30 | 0 |

## What broke

1. **The bill hides behind a text layer.** Brochure text sits in the PDF's text layer while the bill itself is an image (Augsburg, Northeim) or drawn as vector outlines (Dinslaken, about 2,000 shapes per page). The old rule ("use the text layer if there is one") never ran OCR.
2. **Simple rules cannot read real layouts.** The 94/94 result on our templates came from matching our own labels. Real bills split consumption over several sub-periods with price changes, list meter readings in tables, and use reading-type codes.
3. **Explanation text is mistaken for the bill.** A sentence explaining "Brennwert" was read as the bill stating its gas basis (Dinslaken, Northeim).
4. **Duplicate document IDs.** Files with the same name (all `bill.pdf`) got the same ID.
5. **OCR noise.** Examples: "bis.31.12.2025", "m?" for m³, "Küowattstunden". Numbers mostly survive.

## Fixed today

- OCR now runs page by page: a page is checked when its text layer has few digits, contains images, or has more than 1,000 vector shapes. OCR is used when it finds clearly more numbers than the text layer.
- Document IDs use the relative path when file names repeat.

## Real-bill features the reader must handle next

- Consumption split into sub-periods (price changes inside one bill), with a total line such as "Summe Verbrauch ... in 183 Tagen 1.452 kWh".
- Meter-reading tables with high/low tariff (HT/NT) rows and reading-type codes, e.g. "13 = Verbrauchsberechnung" (calculated) and "9 = Zwischenablesung". Estimated or calculated readings should lower the evidence grade.
- Gas: volume in m³ times a per-reading conversion factor (e.g. 11,0567), summed to kWh.
- Brochure and legal text around the bill, which must not count as evidence.

## Conclusion

On real layouts, reading is not a commodity: the rules reader that matched the models on our templates found nothing here. Claude as the reader (below) got values from all of them; scoring needs hand-checked labels.

## Claude as the reader (same day)

Instead of a local model, Claude (in a Claude Code session, standing in for the Claude API reader)
read each bill's text and returned the values with the exact line they came from. The pipeline's
own code then checked every quote and did the arithmetic. Readings are saved locally and replayed
with `--reader replay --readings <file>`.

### What the reader and checks now handle

- **Two energy types in one file:** each becomes its own entry (`…#electricity`, `…#gas`).
- **Totals given only as sub-period lines:** the reader lists the lines and the code adds them.
  When a total is also printed, the lines must add up to it, or the bill goes to review.
  The same line listed twice counts once.
- **Estimated or calculated readings:** listed only where the bill's own legend says so. They are
  noted on the result and keep the evidence grade below A.
- **Meter changes:** recorded as a note; the number is unchanged.
- **Factor year:** an emission factor more than one year away from the billing year is noted and
  counts as an assumption, so the grade stays below A.
- **Dates** such as "01.02.25" and "08. März 2019".

### Results [measured-public]

| File | Section | kWh | kg CO2e | Grade (own period) | Why not A |
|---|---|---:|---:|---|---|
| Augsburg | electricity | 2,246 (sum of 6 lines) | 834.6 | A | — |
| Brandenburg | electricity | 435.3 | 161.8 | A | — |
| Dinslaken | electricity | 1,452 | 539.5 | B | extrapolated reading (code 4) |
| Dinslaken | gas | 55 | 10.1 | B | calculated reading (code 13) |
| Flensburg | electricity | 2,356 | 875.5 | B | calculated reading (R); 2024 factor for 2021 |
| Herten | electricity | 1,252 (5 lines match the total) | 465.2 | B | calculated and extrapolated readings (E, S); meter changed |
| Munich | electricity | 4,974 | 1,848.3 | B | 2024 factor for 2020 |
| Munich | gas | 11,941 | 2,188.2 (up to 2,423) | B | basis not stated; 2024 factor for 2020 |
| Northeim | electricity | 2,351 | 873.6 | B | 2024 factor for 2015 |
| Nürtingen | electricity | 1,357 | — | review | dates are placeholders ("TT.MM.JJ") |

Every quoted value was found on its bill. These are not accuracy figures: the same reader made
the readings and nobody has checked them yet. Also noticed, not yet checked by code: Flensburg's
2020 closing reading (6.121,100) and 2021 opening reading (6.120,100) differ by 1 kWh.

### Check sheet (tick each against the PDF)

| File | Section | Period | kWh | Line it came from | Also read | Correct? |
|---|---|---|---|---|---|---|
| augsburg_strom | electricity | 28.04.2022 – 05.05.2023 | 192 + 163 + 494 + 588 + 404 + 405 | `6 sub-period lines` | — | ☐ |
| brandenburg_energie | electricity | 01.02.25 – 26.03.25 | 435,3 | `Ihr Verbrauch It. vorliegender Abrechnung: 435,3 kWh` | — | ☐ |
| dinslaken_strom_gas | electricity | 02.07.2025 – 31.12.2025 | 1.452 | `Summe Verbrauch Wirkarbeit HT in 183 Tagen ® 1.452 kWh` | estimated: `4` | ☐ |
| dinslaken_strom_gas | gas | 22.11.2025 – 31.12.2025 | 55 | `Summe Verbrauch in 40 Tagen 55 kWh` | estimated: `13`; basis brennwert | ☐ |
| flensburg | electricity | 01.03.2020 – 30.06.2021 | 2.356 | `Ihr Stromverbrauch 2.356 kWh` | estimated: `kWhR` | ☐ |
| herten_strom | electricity | 01.01.2025 – 31.12.2025 | 1.252 | `Gesamtverbrauch Strom 01.01.2025 - 31.12.2025 1.252 kWh` | estimated: `E`, `S`; meter change `W` | ☐ |
| muenchen_strom_gas | electricity | 08. März 2019 – 31. März 2020 | 4.974 | `M-Strom 4.974 kWh 5.283kWh 1.499,30 Euro` | — | ☐ |
| muenchen_strom_gas | gas | 08. März 2019 – 31. März 2020 | 11.941 | `M-Erdgas 11.941 kWh 12.945 kWh 765,02 Euro` | — | ☐ |
| northeim | electricity | 01.01.2015 – 31.12.2015 | 2.351 | `Differenz: 2.351 kWh x Zählerfaktor 1 =` | — | ☐ |
| nuertingen_strom | electricity | — – — | 1.357 | `Ihr Verbrauch lt. vorliegender Abrechnung: 1.357 kWh` | meter change `10/11/22` | ☐ |
