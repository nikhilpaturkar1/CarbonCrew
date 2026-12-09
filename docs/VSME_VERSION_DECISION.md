# EFRAG B3 mapping version decision

**Decision:** Pin the project's B3 field map to EFRAG VS Digital Template and
XBRL Taxonomy **2.0.0**, published **2026-11-04**. This changes the target from
the project's original VSME 1.3.0 mapping to the current Voluntary Standard
(VS); it is not a claim that the prototype is compliant with the full standard.
[public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]

## Why this version

EFRAG's official digital-template page identifies VS Digital Template 2.0.0
and its taxonomy package as published 2026-11-04. The same page places VSME
Digital Template 1.3.0 among outdated resources and says outdated versions
should not be used. The current workbook's `Introduction` sheet confirms
version 2.0.0 and publication date 2026-11-04; its `Licence` sheet contains
the MIT License. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]

The project adopts the current published version rather than retaining
VSME 1.3.0 solely to match the initial brief. Its legal/reporting basis is now
the Voluntary Standard, described by EFRAG as based on VSME and published in
the Official Journal on 2026-09-21. Keep the distinction visible in product
copy and generated reports. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]

## B3 datapoint comparison

The comparison uses EFRAG's v1.3.0 and v2.0.0 workbooks, the v2.0.0 taxonomy
package, and the published EFRAG version page. Workbook row references below
refer to `Environmental Disclosures`; locations are not paragraph numbers.
[public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]

| B3 area | VSME 1.3.0 | VS 2.0.0 | Mapping decision | Evidence |
|---|---|---|---|---|
| Energy total | Energy consumption in MWh; paragraph 29; workbook row 5 | Same unit and total; paragraph 32; workbook row 5 | Keep `energy_total_mwh`; update paragraph and pinned template source. | public-source(https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx); public-source(https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) |
| Energy breakdown | “If applicable”; paragraph 29; energy-breakdown question at row 10 | Paragraph 32; row 10 explicitly says breakdown is voluntary for undertakings with 10 employees or less. Row 12 electricity and row 13 self-generated electricity have total values; row 14 fuels has renewable, non-renewable, and total columns. | Keep eligibility and available-data gating. Clarify size applicability and do not invent renewable/non-renewable splits for electricity or self-generated electricity. | public-source(https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx); public-source(https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) |
| Scope 1 and location-based Scope 2 | Gross emissions; paragraph 30; workbook rows 22–23 | Within “Estimated Absolute Greenhouse Gas Emissions”; paragraph 33; rows 22–23 retain gross Scope 1 and location-based Scope 2 labels. | Keep fields and units; call them estimated absolute emissions in the report and preserve estimation method and uncertainty. | public-source(https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx); public-source(https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) |
| Market-based Scope 2 | Optional template disclosure; row 24 | Marked as stemming from EFRAG non-mandatory guidance; row 24 | Retain as non-mandatory guidance, not a required B3 datapoint. | public-source(https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx); public-source(https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) |
| Scope 3 | Entity-specific information at rows 29–47; paragraphs 50–53 | Entity-specific Scope 3 prompt at row 29 is voluntary for undertakings with 10 employees or less; category and total rows remain; paragraphs 49–52 | Retain category mapping and total fields; include the stated size-based voluntariness and preserve “where applicable” gating. | public-source(https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx); public-source(https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) |
| Energy / GHG intensity per turnover | VSME workbook contains an intensity section at rows 64–69, including location-based Scope 1+2; paragraph 31 in the VSME standard | No B3 intensity input section in the v2.0.0 workbook, and no energy-intensity disclosure in its B3 rows. B4 starts after the B3 disclosures. | Remove `ghg_intensity_per_turnover` from the v2.0.0 B3 field map. Do not silently calculate or present it as a v2.0.0 B3 datapoint. | public-source(https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx); public-source(https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) |

These are field-map differences, not a complete legal interpretation of the VS
[hypothesis].
The specific voluntary labels and paragraph references above are read from the
published template; validate applicability against the underlying standard
before presenting a disclosure as legally required for an individual
undertaking. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]

## Applied version pin

`knowledge/vsme_b3/fields.json` records template/taxonomy versions, publication
date, and official source URLs. `knowledge/vsme_b3/mapping.json` carries the
same pin; tests ensure both identify 2.0.0 and that mapped field IDs exist.
Workbook and taxonomy-package copies are stored under
`knowledge/vsme_b3/sources/` for reproducibility [measured-synthetic].

The taxonomy archive has no separate license file. EFRAG describes its format
as license-free/open; the downloaded workbook itself includes an MIT license
sheet. Do not infer the workbook license solely from the taxonomy statement.
[public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]
