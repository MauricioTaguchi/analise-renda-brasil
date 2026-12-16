# Official Pipeline Architecture

```mermaid
flowchart LR
    A[SIDRA API / table 6472] --> B[Raw JSON snapshot]
    B --> C[Validation and normalization]
    C --> D[CSV staging layer]
    D --> E[Rankings and quarterly trend]
    E --> F[Static HTML dashboard]
    E --> G[Executive summary]
```

## Design decisions

- The original API response is preserved for auditing and deterministic reprocessing.
- The staging layer uses stable English field names and typed numeric values.
- Quarter labels and Brazilian macro-region categories are normalized to English.
- Before writing any outputs, validation checks the 27 federative units in each observed quarter and rejects gaps between the first and last quarter. The annual comparison matches each UF to the same calendar quarter one year earlier. A missing baseline leaves its annual change blank.
- Analytics outputs use plain CSV files so they can be consumed by Power BI, Excel, SQL, or notebooks.
- The dashboard is static and self-contained, so reviewers can open it without a server or additional dependencies.
- Raw SIDRA labels remain in their original language because altering source evidence would weaken traceability.

## Data layers

| Layer | Purpose | Main artifact |
|---|---|---|
| Raw | Immutable source evidence | `data/raw/ibge_sidra_6472.json` |
| Staging | Validated, normalized observations | `data/staging/income_by_state_quarter.csv` |
| Analytics | Ranking and trend datasets | `data/analytics/*.csv` |
| Presentation | Human-readable findings | `dashboard/index.html`, `docs/EXECUTIVE_SUMMARY.md` |

## Source revisions

The [SIDRA request](https://apisidra.ibge.gov.br/values/t/6472/n3/all/v/5933/p/last%2020?formato=json) returns a moving window. The December 15, 2026 download covers Q4 2021 through Q3 2026. Its [raw JSON](../data/raw/ibge_sidra_6472.json) and [staging CSV](../data/staging/income_by_state_quarter.csv) replace that window in full. The August 15, 2026 download remains available in the [earlier commit](https://github.com/MauricioTaguchi/analise-renda-brasil/tree/5972e4d5f993527148253b3caa05b8088b765134) and as a [separate CSV](../dashboard/power-bi/snapshot_q1_2026.csv) for Power BI.

All 486 state-quarter estimates shared by the two downloads changed. Compare quarters within one release to avoid mixing revised and earlier figures. The first two rows below hold the quarters constant. The last two hold the release constant.

| Source download | Comparison | Gap a year earlier | Latest gap | Change in gap |
| --- | --- | ---: | ---: | ---: |
| August | Q1 2025 to Q1 2026 | R$ 3,617 | R$ 4,480 | +R$ 863 |
| December | Q1 2025 to Q1 2026 | R$ 3,682 | R$ 4,564 | +R$ 882 |
| December | Q3 2025 to Q3 2026 | R$ 4,131 | R$ 4,026 | −R$ 105 |

The [SQL tests](../tests/test_df_ma_comparison.py) reproduce each comparison in a separate SQLite table. These survey estimates describe differences between populations. They do not track individual workers or establish statistical significance.

## Methodological limitation

The source indicator is an average for each federative unit and must not be aggregated as if it represented individual-level income. The dashboard's national value is a simple average across federative units. It supports exploratory comparison but does not replace the official population-weighted national aggregate published by IBGE.
