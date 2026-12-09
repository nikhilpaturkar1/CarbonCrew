# Emission-factor coverage and gaps

`factors_v2.1.csv` contains 300 source rows from UBA workbook v2.1
[measured-synthetic]:

| Category | Included rows |
|---|---:|
| Stationary/mobile fuel factors | 37 + 32 |
| Vehicle-distance factors | 25 |
| Mobile-equipment factors | 32 |
| Electricity | 54 |
| District heat / other heat | 13 / 12 |
| Business travel and commuting | 95 |

Categories are assigned from UBA sheet structure; the original row hierarchy and
Scope label are retained in `activity`. The CSV loader rejects missing units and
source URLs. All 300 selected factor rows had a non-empty unit, numeric `kg CO2e`
value, reference year, and UBA `Quelle` entry. Explanatory and heading rows are
not factors and were not imported [measured-synthetic].

## Known limitations

- The UBA workbook says its GWP basis is generally IPCC AR5, 100-year, but
  row-specific exceptions may exist. Its selected activity sheets do not provide
  a consistent row-level GWP basis. The CSV's `gwp_basis` cell preserves that
  caveat; do not treat it as a guaranteed per-factor AR5 tag.
  [public-source(https://www.umweltbundesamt.de/system/files/document/uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx)]
- `source_url` points to the official UBA workbook. The workbook's per-row
  `Quelle` citation is preserved in the adjacent original workbook and
  addressable by `factor_id` and `sheet`, but is not a separate column in the
  requested CSV schema. [measured-synthetic]
- UBA's district-heat values are generic. Prefer a supplier/network-specific
  factor when the organization's provider supplies one.
  [public-source(https://www.umweltbundesamt.de/system/files/document/uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx)]
- UBA sheet 08 combines business travel and employee commuting. The factor row
  cannot determine whether an activity belongs to Scope 3 category 6 or 7;
  classify it from the source activity. Use the `Scope 3 - Gesamt` rows for
  total category emissions and do not add `Scope 3 - Vorkette` again.
  [public-source(https://www.umweltbundesamt.de/system/files/document/uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx)]
- Distance-based vehicle factors produce emissions, not energy consumption.
  They cannot supply VSME's energy-in-MWh datapoints.
  [public-source(https://www.umweltbundesamt.de/system/files/document/uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx)]
- Electricity rows include Scope 2 and Scope 3 upstream/total variants. Select
  by the Scope encoded in the retained activity/factor ID to avoid double
  counting. No supplier-specific market-based factor is included.
  [public-source(https://www.umweltbundesamt.de/system/files/document/uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx)]
- No cloud/AI-usage factor is included in these selected UBA sheets. Do not
  invent one; keep that activity as `MISSING_FACTOR` unless an appropriate
  documented source is added. [measured-synthetic]
- The extract intentionally omits other UBA topics such as refrigerants,
  industrial processes, water, waste, and purchased goods/services. This is
  scope, not a claim that those sources have no factors. [measured-synthetic]

No missing unit or UBA source-reference values were found among the 300 imported
rows. No gaps were filled with estimates. [measured-synthetic]
