# Data sources

Retrieved and checked on **2026-11-26** [measured-synthetic]. The project keeps the downloaded
workbooks beside derived data so factors and labels can be traced to source
locations. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]
The mapping is an implementation aid, not a claim of compliance.

| Source | Version/date | License | Use |
|---|---|---|---|
| [UBA factors page](https://www.umweltbundesamt.de/themen/wirtschaft-konsum/wirtschaft-umwelt/umwelt-energiemanagement/emissionsfaktoren-zur-treibhausgasbilanzierung-von) and [version 2.1 workbook](https://www.umweltbundesamt.de/system/files/document/uba_liste_ef_f%C3%BCr_thg_bilanzierung_v2.1.xlsx) | v2.1, 2026-02-28; page updated 2026-03-25 | UBA page states `CC01.0` (CC0 1.0) for the emissions data | Source for `knowledge/factors/factors_v2.1.csv`; selected sheets 01, 02, 05, 06, and 08. [public-source(https://www.umweltbundesamt.de/themen/wirtschaft-konsum/wirtschaft-umwelt/umwelt-energiemanagement/emissionsfaktoren-zur-treibhausgasbilanzierung-von)] |
| [EFRAG VS Digital Template page](https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy) and [VS Digital Template v2.0.0 workbook](https://xbrl.efrag.org/downloads/vs/VS-Digital-Template-latest.xlsx) | v2.0.0, published 2026-11-04 | `Licence` worksheet states MIT License | Source for English/German B3 labels and workbook locations in `knowledge/vsme_b3/fields.json`. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)] |
| [VS XBRL Taxonomy v2.0.0 package](https://xbrl.efrag.org/downloads/vs/VS-XBRL-Taxonomy-November-2026-v2.0.0_gha-31.zip) | v2.0.0, published 2026-11-04 | EFRAG describes the taxonomy format as license-free/open; package contains no separate LICENSE file | Cross-check for B3 disclosure concepts and version. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)] |
| [EFRAG VSME Basic Module, Annex I, B3](https://knowledgehub.efrag.org/eng/interactive/vsme/vsme-standard-annex-i/2025-07-30-ec-rec/b3-energy-and-greenhouse-gas-emissions) | EC Recommendation 2025/1710, 2025 | Official EU recommendation | Historical VSME 1.3.0 reference used for comparison only, not the current mapping. [public-source(https://knowledgehub.efrag.org/eng/interactive/vsme/vsme-standard-annex-i/2025-07-30-ec-rec/b3-energy-and-greenhouse-gas-emissions)] |
| [EFRAG VSME Digital Template v1.3.0 workbook](https://xbrl.efrag.org/downloads/vsme/VSME-Digital-Template-1.3.0.xlsx) | v1.3.0, published 2026-06-11 | `Licence` worksheet states MIT License | Retained for the version comparison in `docs/VSME_VERSION_DECISION.md`; not used as the current mapping source. EFRAG now lists it as outdated. [public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)] |

The official UBA page lists version 2.1 dated 28 February 2026 as the newest
available workbook at retrieval time. [public-source(https://www.umweltbundesamt.de/themen/wirtschaft-konsum/wirtschaft-umwelt/umwelt-energiemanagement/emissionsfaktoren-zur-treibhausgasbilanzierung-von)]
The UBA workbook's `Allgemeine_Hinweise` tab says the factors' GWP values are
generally based on IPCC AR5 over 100 years, but allows exceptions; the CSV
records this caveat rather than asserting an AR5 basis for every row.

The project mapping is pinned to VS Digital Template and XBRL Taxonomy 2.0.0;
the decision and datapoint comparison are in
[`VSME_VERSION_DECISION.md`](VSME_VERSION_DECISION.md).
[public-source(https://www.efrag.org/en/vs-digital-template-and-xbrl-taxonomy)]
