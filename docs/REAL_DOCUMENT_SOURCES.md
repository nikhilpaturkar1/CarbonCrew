# Where real documents can come from (searched 9 December 2026)

Real energy bills carry personal and commercial data, so no open collection of them exists. Even
research datasets of invoices are synthetic for that reason. What we found and what each source
is good for:

| Source | Real? | Values usable? | Use |
|---|---|---|---|
| Utility sample bills ("Musterrechnung") published by Stadtwerke; 8 downloaded, many more exist | Real layouts | Invented values | Testing reading on genuine formats (see REAL_LAYOUT_TEST.md) |
| Released FOI documents on FragDenStaat: heating and service-charge statements of a federal police room at Leer station, 2016 and 2017 (request 76747) | Real organisation, real statements | No: every quantity and total is blacked out | Shows the tenant case: the energy figures sit with the landlord. A request to the landlord is the right output |
| FragDenStaat: Bundestag answer on electricity use (request 288531) | Real | Only a percentage | Not usable |
| FragDenStaat: University of Lübeck building energy evaluations 2014-2018 (document 142329) | Real organisation | Yes, annual totals per building; values from incomplete data are marked | Testing the investigator and grade on a real organisation's records |
| Consumption-based energy certificates of public buildings released in the Klima-Gebäude-Check campaign (many on FragDenStaat) | Real organisations | Yes, consumption per period, derived from bills | A larger real test set; needs a reader for the certificate layout |
| Town energy reports (e.g. Göttingen, Speyer, Landkreis Harburg) | Real | Yes, per building and year | Plausibility ranges, seasonal patterns |
| FragDenStaat full-text search | — | — | Over 200 released pages match "Abrechnungszeitraum Zählerstand"; worth screening further |
| IDSEM (75,000 Spanish invoices) | Synthetic | — | Scale only |

## What this means

- No online source gives a small organisation's unredacted bills. Public releases redact exactly
  the quantities a footprint needs.
- Realistic plan: test reading on real layouts (sample bills), test the investigator and grade on
  real organisations' records (Lübeck, energy certificates), and keep asking for one consenting
  organisation.
- A freedom-of-information request (environmental information) to a public body for its energy
  invoices takes about a month and may also come back redacted.
- All downloaded files stay in the ignored `data/public/` folder and are not redistributed.
