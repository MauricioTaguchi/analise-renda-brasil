# From a SIDRA response to the earnings report

I keep one row per federal unit and quarter. The [Python pipeline](../src/income_pipeline.py) reads the [SIDRA response](../data/raw/ibge_sidra_6472.json) and retains the original state names and source labels. It adds English quarter and region labels in the [staging CSV](../data/staging/income_by_state_quarter.csv).

## Checks before writing files

The [SIDRA request](https://apisidra.ibge.gov.br/values/t/6472/n3/all/v/5933/p/last%2020?formato=json) asks for the latest 20 quarters of table 6472, variable 5933. A live run stops if the window comes back short. A local input can cover a shorter interval.

For each quarter I check for exactly one observation per federal unit, a matching IBGE code and region, and a positive, finite income. I also check the calendar for missing quarters between the first and last observations.

The code check matters because [SQLite](../dashboard/power-bi/df_ma_income_gap.sql) looks up Distrito Federal by code 53 and Maranhão by code 21, while the Python summary looks up their names. Swapping those codes in every quarter would still leave 27 distinct codes and 27 names, but the SQL result would have the opposite sign. The [pipeline tests](../tests/test_income_pipeline.py) cover that case.

## Source revisions

On 15 December 2026 I downloaded Q4 2021 through Q3 2026. I compared those observations with the [15 August 2026 extract](../dashboard/power-bi/snapshot_q1_2026.csv), also available in the [earlier repository version](https://github.com/MauricioTaguchi/analise-renda-brasil/tree/5972e4d5f993527148253b3caa05b8088b765134). All 486 observations in the 18 overlapping quarters had changed.

I replaced the entire window in the current series and left Power BI on the August data. Appending only the two new quarters would mix different versions of the estimates.

| Download | Period | DF minus MA a year earlier | DF minus MA in period | Annual change |
| --- | --- | ---: | ---: | ---: |
| August | Q1 2026 | R$ 3,617 | R$ 4,480 | +R$ 863 |
| December | Q1 2026 | R$ 3,682 | R$ 4,564 | +R$ 882 |
| December | Q3 2026 | R$ 4,131 | R$ 4,026 | −R$ 105 |

The Q1 2026 gap changed by R$ 84 between downloads. The Q1 2025 baseline also changed, by R$ 65. That explains why the annual increase changed by only R$ 19. The [SQLite tests](../tests/test_df_ma_comparison.py) reproduce all three rows.

## Reading the outputs

- The [ranking](../data/analytics/latest_income_ranking.csv) pairs each federal unit with the same calendar quarter a year earlier. The annual change stays blank when the earlier observation is unavailable.
- The [quarterly trend](../data/analytics/national_income_trend.csv) gives the 27 state-level estimates equal weight. A national earnings estimate for workers requires population weights.
- The [HTML report](../dashboard/index.html) and [summary](EXECUTIVE_SUMMARY.md) use the same ranking. The [forecast script](../src/forecast_backtest.py) reads the full staging panel in a separate step.

The differences compare survey estimates for populations. They cannot tell us how individual workers’ earnings changed or whether the differences are statistically significant.
