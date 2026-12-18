# From a SIDRA response to the earnings report

I keep one row per federal unit and quarter. The [Python pipeline](../src/income_pipeline.py) reads the [SIDRA response](../data/raw/ibge_sidra_6472.json), retains the original state names and adds English quarter and region labels in the [staging CSV](../data/staging/income_by_state_quarter.csv).

## Checks before writing files

The [SIDRA request](https://apisidra.ibge.gov.br/values/t/6472/n3/all/v/5933/p/last%2020?formato=json) asks for the latest 20 quarters of table 6472, variable 5933. A live run stops if the window comes back short. A local input can cover a shorter interval.

Every observation must identify variable 5933, the federal-unit level (`NC=3`, `NN=Unidade da Federação`) and reais (`MC=38`, `MN=Reais`). Before removing unavailable values I record every quarter present in the response. If all 27 estimates for a quarter are missing, the run stops even when it is the first or last quarter.

For each quarter I check for exactly one observation per federal unit, a matching IBGE code and region, and a positive, finite income. I also check the calendar for missing quarters between the first and last observations.

The code check matters because [SQLite](../dashboard/power-bi/df_ma_income_gap.sql) looks up Distrito Federal by code 53 and Maranhão by code 21, while the Python summary looks up their names. Swapping those codes in every quarter would still leave 27 distinct codes and 27 names, but the SQL result would have the opposite sign. The [pipeline tests](../tests/test_income_pipeline.py) cover that case.

## Provenance and forecasting

The [release register](../data/releases.json) records the download dates and SHA-256 hashes of each saved response and its staging CSV. The August raw file is available in the [archived commit](https://github.com/MauricioTaguchi/analise-renda-brasil/blob/5972e4d5f993527148253b3caa05b8088b765134/data/raw/ibge_sidra_6472.json). The current [manifest](../data/staging/income_by_state_quarter.manifest.json) also records the time span, observation count, source URL, unit and territorial level. Replaying an unregistered local file leaves its download date and URL unknown.

The pipeline hashes its saved UTF-8 JSON representation and the full CSV ordered by quarter and IBGE code with LF line endings. Before fitting the model, the command reconstructs observations from the saved response and checks both hashes. A standalone CSV is accepted only if it matches a registered panel. When using Python directly, call `load_staging(path)` before `backtest(frame)` to load a new release.

When a new input contains complete quarters matching the published panels, the pipeline checks that the matched quarters can all come from one download. Combining the first 18 overlapping quarters from August with the two new quarters from December still gives 540 valid keys. That splice would show a reduction of R$ 30 in the DF–MA gap instead of R$ 105. The [integrity tests](../tests/test_release_integrity.py) reproduce and reject that input.

These checks detect changes after extraction and known mixtures of complete quarters. They cannot authenticate an arbitrary JSON file or identify every edit made before ingestion. For a new release, save one complete SIDRA response and keep the raw file, CSV and manifest together.

## Publishing an edition

The pipeline treats the two CSVs in the release register as fixed references. It reads and verifies both on every validation. A missing or changed reference stops publication. This matters when replaying an older file, since the December CSV is needed to recognize quarters from that download in later runs.

Each run builds the full directory beside its destination, compares the files with the intended bytes and reloads the saved panel. A single directory rename makes the edition visible. Interrupted writes leave previously published directories untouched. The final path is printed after success. A replay with identical files reuses that path. For a different extract, omit `--root` to get a new path automatically.

Each generated `release.json` includes a SHA-256 digest for every artifact, the staging digest and the number of forecast quarters. With at least seven quarters, the [model](../src/forecast.py) trains on at least three and evaluates four. A shorter local panel produces a report with zero forecast quarters and no forecast CSV. The [publication tests](../tests/test_publication.py) check both sides of this cutoff, interrupted writes, two consecutive processes and the link between forecasts and observed earnings.

## Source revisions

On 15 December 2026 I downloaded Q4 2021 through Q3 2026. I compared those observations with the [15 August 2026 extract](../dashboard/power-bi/snapshot_q1_2026.csv), also available in the [earlier repository version](https://github.com/MauricioTaguchi/analise-renda-brasil/tree/5972e4d5f993527148253b3caa05b8088b765134). All 486 observations in the 18 overlapping quarters had changed.

I replaced the entire window in the current series and left Power BI on the August data. Appending only the two new quarters would mix different versions of the estimates.

| Download | Period | DF minus MA a year earlier | DF minus MA in period | Annual change |
| --- | --- | ---: | ---: | ---: |
| August | Q1 2026 | R$ 3,617 | R$ 4,480 | +R$ 863 |
| December | Q1 2026 | R$ 3,682 | R$ 4,564 | +R$ 882 |
| December | Q3 2026 | R$ 4,131 | R$ 4,026 | −R$ 105 |

The Q1 2026 gap changed by R$ 84 between downloads. The Q1 2025 baseline also changed, by R$ 65. That explains why the annual increase changed by only R$ 19. The [SQLite tests](../tests/test_df_ma_comparison.py) reproduce all three rows.

The two files do not identify the reference period for prices. Over the 18 shared quarters, the December-to-August ratio stayed close to 1.024 for DF and 1.035 for Maranhão. That pattern is consistent with a change in price basis. Establishing the cause would require the deflator and release notes for each download. I treat R$ 84 as a difference between files and use a single download to measure change over time.

## Reading the outputs

- The [ranking](../data/analytics/latest_income_ranking.csv) pairs each federal unit with the same calendar quarter a year earlier. The annual change stays blank when the earlier observation is unavailable.
- The [quarterly trend](../data/analytics/national_income_trend.csv) gives the 27 state-level estimates equal weight. A national earnings estimate for workers requires population weights.
- The [HTML report](../dashboard/index.html) and [summary](EXECUTIVE_SUMMARY.md) use the same ranking. The [forecast command](../src/forecast_backtest.py) can score the saved panel again. For a different forecast window, use `--test-quarters` and choose a new `--output` file outside the edition.

The differences compare survey estimates for populations. They cannot tell us how individual workers’ earnings changed or whether the differences are statistically significant.

## Annual exercises

The [SQL exercise](../sql/analysis.sql) and [exploratory notebook](../notebooks/02_eda.ipynb) use synthetic yearly data. Both require the same state in the preceding calendar year. If the previous year is absent, the SQL result has a null rate and the notebook omits the state from the growth chart. The [gap test](../tests/test_synthetic_growth.py) removes São Paulo in 2022 and compares the remaining 26 rates for 2023.
