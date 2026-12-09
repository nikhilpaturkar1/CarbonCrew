# Energy certificates: real organisations' records (9 December 2026)

Consumption-based energy certificates list a building's energy use per year and carrier, taken from
its bills. Public bodies have released many of them through FragDenStaat. They are the closest
openly available thing to a real organisation's energy records.

## Data [measured-public]

12 certificates of public buildings (schools, ministries, courts, a district office, university
buildings), downloaded to the ignored `data/public/energy_certificates/` folder with their source
links in `SOURCES.json`. Years covered: 2005 to 2021. Electricity, natural gas and district heat.

## Who did what

| Step | Done by |
|---|---|
| Text from the PDFs (text layer, OCR where needed) | Code |
| Reading each consumption row with its quotes | A subagent acting as the Claude reading agent, given only the reading rules and the text files |
| Checking quotes, parsing numbers and dates, calculating | Code |
| Duplicates, overlaps, gaps, implausible years, grade | Code (investigator) |

Run it with:

```bash
python -m carbon_crew.certificates data/public/energy_certificates \
  --readings data/public/energy_certificates/readings_claude_agent.json --out runs/certificates
```

## Results

78 rows read from 12 certificates; all 78 passed the quote check and were calculated. The
investigator raised one issue: certificate 273682 lists two different gas rows for each year
(the reader took them to be two heating systems), so it flags them as possible double counting.

| Certificate | Period | Rows ok / read | Category | kWh | t CO2e (range) | Findings | Grade |
|---|---|---|---|---:|---|---|---|
| 142441_dena_Energieausweis | 2011-01-01 to 2013-12-31 | 6 / 6 | district_heat | 124,578,320 | 33,135.7 (492.2-33,135.7) | - | B |
|  |  |  | electricity | 64,493,890 | 23,964.9 |  |  |
| 142466_EA-10963-Berlin-Stresemannstrae94-NWG-Ve | 2014-01-01 to 2016-12-31 | 6 / 6 | district_heat | 5,900,100 | 1,569.3 (23.3-1,569.3) | - | B |
|  |  |  | electricity | 2,785,735 | 1,035.1 |  |  |
| 233525_0130behhamtsgpibetzdorf-15-04-2021 | 2017-01-01 to 2019-12-31 | 9 / 9 | district_heat | 243,764 | 64.8 | - | B |
|  |  |  | electricity | 593,173 | 220.4 |  |  |
|  |  |  | natural_gas | 428,142 | 78.5 (78.5-86.9) |  |  |
| 236088_ea-marktplatz7 | 2019-01-01 to 2021-12-31 | 6 / 6 | district_heat | 2,617,036 | 696.1 (10.3-696.1) | - | B |
|  |  |  | electricity | 1,271,832 | 472.6 |  |  |
| 236194_kreishausausweis | 2005-01-01 to 2007-12-31 | 6 / 6 | electricity | 1,412,398 | 524.8 | - | B |
|  |  |  | natural_gas | 3,746,337 | 686.5 (686.5-760.3) |  |  |
| 238355_999999-bpyhd-adenauer-allee-24-53115-bon | 2005-01-01 to 2007-12-31 | 6 / 6 | district_heat | 6,923,720 | 1,841.6 (27.4-1,841.6) | - | B |
|  |  |  | electricity | 2,915,440 | 1,083.3 |  |  |
| 273682_energieausweisbis05-05-2025_geschwaerzt | 2011-01-01 to 2013-12-31 | 9 / 9 | electricity | 2,382,321 | 885.2 | overlap | B |
|  |  |  | natural_gas | 2,125,859 | 389.6 (389.6-431.4) |  |  |
| 4273_5cdd2bd81a217_V56_NWG_Ausdruck_NW-2019-0 | 2015-01-01 to 2017-12-31 | 6 / 6 | electricity | 3,052,026 | 1,134.1 | - | B |
|  |  |  | natural_gas | 4,061,969 | 744.4 (744.4-824.3) |  |  |
| 7457_4161Energieausweis2019 | 2016-01-01 to 2018-12-31 | 6 / 6 | district_heat | 10,660,000 | 2,835.4 (42.1-2,835.4) | - | B |
|  |  |  | electricity | 6,653,980 | 2,472.5 |  |  |
| 7698_IFS_Anfrage_Luisengym | 2015-01-01 to 2017-12-31 | 6 / 6 | district_heat | 3,488,700 | 927.9 (13.8-927.9) | - | B |
|  |  |  | electricity | 1,281,000 | 476.0 |  |  |
| 7761_409540_GymnasiumSchlossNeuhaus | 2016-01-01 to 2018-12-31 | 6 / 6 | district_heat | 2,626,285 | 698.5 | - | B |
|  |  |  | electricity | 851,926 | 316.6 |  |  |
| 8668_201124_WE643_MWVLW_Energieausweis2020 | 2017-01-01 to 2019-12-31 | 6 / 6 | district_heat | 1,990,093 | 529.3 | - | B |
|  |  |  | electricity | 1,030,907 | 383.1 |  |  |

Every grade is B because certificate values are a secondary source (derived from bills, not the
bills themselves). Ranges come from district heat whose mix is not stated as fossil (biomass to
fossil mix) and from gas without a stated calorific basis.

The large numbers for 142441 are plausible: it is a university campus in Düsseldorf with
258,754 m² of floor area (about 160 kWh/m² of heat and 80 kWh/m² of electricity a year).

## What this adds

- **Real organisations, real numbers.** For the first time the pipeline ran end to end on real
  organisations' consumption records, without consent problems, because the documents are public.
- **District heat and heating oil** are now calculated, with honest ranges where UBA has no fitting
  factor.
- **Units from table headers.** Certificates print "kWh" only in the column header. A value now
  counts when its own line or a header line in the document states the unit; a per-area unit such
  as kWh/(m²·a) does not count.
- **Number formats.** "2.187.820" and "847.797,0" are read even when the document gives no other
  hint; an ambiguous "452.000" still is not.

## Limits

- **Pairing by order is not verified.** Where a certificate prints dates and values in separate
  columns (142441, 238355), the reader matched them by order. The quote check proves each number is
  in the document, not which year it belongs to.
- These are buildings of public bodies, not small organisations, and the figures come from
  certificates, not bills.
- All factors are UBA 2024 values; the data is from 2005 to 2021.
- The reader's choices (skipping vacancy surcharges, treating 273682's two gas rows as two systems,
  copying garbled carrier names from scans) need a person's check.

## Check sheet (first row of each energy type per certificate; tick against the PDF)

| Certificate | Type | Period | kWh read | Correct? |
|---|---|---|---|---|
| [142441](https://fragdenstaat.de/dokumente/142441/) | district_heat | 01.01.2011 – 31.12.2011 | 36.834.720 | ☐ |
| [142441](https://fragdenstaat.de/dokumente/142441/) | electricity | 01.01.2011 – 31.12.2011 | 20.327.790 | ☐ |
| [142466](https://fragdenstaat.de/dokumente/142466/) | district_heat | 01.01.2014 – 31.12.2014 | 2170230 | ☐ |
| [142466](https://fragdenstaat.de/dokumente/142466/) | electricity | 01.01.2014 – 31.12.2014 | 840089 | ☐ |
| [233525](https://fragdenstaat.de/dokumente/233525/) | gas | 01.01.2017 – 31.12.2017 | 138632 | ☐ |
| [233525](https://fragdenstaat.de/dokumente/233525/) | district_heat | 01.01.2017 – 31.12.2017 | 87387 | ☐ |
| [233525](https://fragdenstaat.de/dokumente/233525/) | electricity | 01.01.2017 – 31.12.2017 | 204869 | ☐ |
| [236088](https://fragdenstaat.de/dokumente/236088/) | district_heat | 01.01.2019 – 31.12.2019 | 847.797,0 | ☐ |
| [236088](https://fragdenstaat.de/dokumente/236088/) | electricity | 01.01.2019 – 31.12.2019 | 436.093,4 | ☐ |
| [236194](https://fragdenstaat.de/dokumente/236194/) | gas | 01.01.2005 – 31.12.2005 | 1293313 | ☐ |
| [236194](https://fragdenstaat.de/dokumente/236194/) | electricity | 01.01.2005 – 31.12.2005 | 464.396 | ☐ |
| [238355](https://fragdenstaat.de/dokumente/238355/) | district_heat | 01.01.2005 – 31.12.2005 | 2.187.820 | ☐ |
| [238355](https://fragdenstaat.de/dokumente/238355/) | electricity | 01.01.2005 – 31.12.2005 | 919.634 | ☐ |
| [273682](https://fragdenstaat.de/dokumente/273682/) | gas | 01.01.2011 – 31.12.2011 | 353596 | ☐ |
| [273682](https://fragdenstaat.de/dokumente/273682/) | electricity | 01.01.2011 – 31.12.2011 | 785057 | ☐ |
| [4273](https://fragdenstaat.de/dokumente/4273/) | gas | 01.01.2015 – 31.12.2015 | 1280913 | ☐ |
| [4273](https://fragdenstaat.de/dokumente/4273/) | electricity | 01.01.2015 – 31.12.2015 | 1032998 | ☐ |
| [7457](https://fragdenstaat.de/dokumente/7457/) | district_heat | 01.01.2016 – 31.12.2016 | 3585000 | ☐ |
| [7457](https://fragdenstaat.de/dokumente/7457/) | electricity | 01.01.2016 – 31.12.2016 | 2302747 | ☐ |
| [7698](https://fragdenstaat.de/dokumente/7698/) | district_heat | 01.01.2015 – 31.12.2015 | 1041900 | ☐ |
| [7698](https://fragdenstaat.de/dokumente/7698/) | electricity | 01.01.2015 – 31.12.2015 | 416500 | ☐ |
| [7761](https://fragdenstaat.de/dokumente/7761/) | district_heat | 01.01.2016 – 31.12.2016 | 915190 | ☐ |
| [7761](https://fragdenstaat.de/dokumente/7761/) | electricity | 01.01.2016 – 31.12.2016 | 255555 | ☐ |
| [8668](https://fragdenstaat.de/dokumente/8668/) | district_heat | 01.01.2017 – 31.12.2017 | 667833 | ☐ |
| [8668](https://fragdenstaat.de/dokumente/8668/) | electricity | 01.01.2017 – 31.12.2017 | 346846 | ☐ |
